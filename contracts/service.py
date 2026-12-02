import hashlib
import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import Http404
from django.utils import timezone

from activity.service import record
from ai_gateway import gateway, intelligence
from documents.models import Document
from foundation.capabilities import ALL, require, site_scope
from foundation.defaults import CURRENCIES
from foundation.models import Asset, Vendor, Workspace
from foundation.registry import Conflict
from . import extraction, schedule
from .models import (Contract, ContractCoverage, ContractVersion, ExtractedField, ObligationDefinition,
                     ObligationOccurrence)

TERM_FIELDS = ("effective_start", "effective_end", "timezone", "currency", "annual_value", "notice_days",
               "auto_renews", "fee_schedule", "included_items", "amendment_note")
HORIZON_DAYS = 120
FEE_LABELS = {"calendar_month": "Monthly fee", "calendar_quarter": "Quarterly fee", "annual": "Annual fee"}
FEE_FIELDS = {"price.monthly": "calendar_month", "price.quarterly": "calendar_quarter"}
TERM_LABELS = {"effective_start": "term start", "effective_end": "term end", "timezone": "time zone", "currency": "currency",
               "annual_value": "annual value", "notice_days": "notice period", "auto_renews": "auto-renewal",
               "fee_schedule": "fee schedule", "included_items": "included parts", "amendment_note": "amendment note"}
OPEN_STATES = (ObligationOccurrence.State.SCHEDULED, ObligationOccurrence.State.DUE)


# ---------- visibility ----------

def visible_contracts(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    rows = Contract.objects.filter(workspace_id=workspace_id)
    if scope == ALL:
        return rows
    coverage = ContractCoverage.objects.filter(version__contract=OuterRef("pk"))
    return rows.filter(Exists(coverage), ~Exists(coverage.exclude(site_id__in=scope)))


def contract_sites(contract):
    return set(ContractCoverage.objects.filter(version__contract=contract).values_list("site_id", flat=True))


def get_contract(user, workspace_id, pk, lock=False):
    rows = visible_contracts(user, workspace_id)
    contract = rows.filter(pk=pk).first()
    if contract is None:
        raise Http404
    if lock:
        contract = Contract.objects.select_for_update().get(pk=contract.pk)
    return contract


def draft_version(contract):
    version = contract.versions.filter(status=ContractVersion.Status.DRAFT).order_by("-number").first()
    if version is None:
        raise Conflict("No draft version. Start an amendment to change approved terms.")
    return version


def authorize_edit(user, contract, capability="contract.edit"):
    sites = contract_sites(contract)
    if sites:
        require(user, contract.workspace_id, capability, sites)
    else:
        require(user, contract.workspace_id, capability)


# ---------- create & extract ----------

@transaction.atomic
def create(user, workspace_id, data):
    require(user, workspace_id, "contract.edit")
    workspace = Workspace.objects.get(pk=workspace_id)
    vendor = Vendor.objects.filter(workspace=workspace, pk=data.get("vendor_id"), archived_at__isnull=True).first()
    if vendor is None:
        raise ValidationError("Select an active vendor in this workspace.")
    reference, title = str(data.get("reference", "")).strip(), str(data.get("title", "")).strip()
    if not reference or not title or len(reference) > 80 or len(title) > 200:
        raise ValidationError("Enter a contract reference and title.")
    if Contract.objects.filter(workspace=workspace, reference=reference).exists():
        raise Conflict("A contract with this reference already exists.")
    contract = Contract.objects.create(workspace=workspace, vendor=vendor, reference=reference, title=title,
                                       owner=user, synthetic=bool(data.get("synthetic", False)))
    version = ContractVersion.objects.create(workspace=workspace, contract=contract, number=1,
                                             timezone=workspace.timezone, currency=workspace.currency)
    attach(version, data.get("document_ids", []))
    record(workspace, "contract.created", contract, f"Draft contract {reference} created", actor=user)
    return contract


def attach(version, document_ids):
    if not isinstance(document_ids, list):
        raise ValidationError("document_ids must be a list.")
    docs = list(Document.objects.filter(workspace_id=version.workspace_id, pk__in=document_ids))
    if len(docs) != len(set(map(str, document_ids))):
        raise ValidationError("One or more documents are unavailable.")
    version.documents.add(*docs)


@transaction.atomic
def add_documents(user, workspace_id, pk, document_ids):
    contract = get_contract(user, workspace_id, pk, lock=True)
    authorize_edit(user, contract)
    version = draft_version(contract)
    attach(version, document_ids)
    bump(version)
    return contract


def run_extraction(user, workspace_id, pk):
    # Read and call the model outside any row lock; never hold a DB lock across a network call.
    contract = get_contract(user, workspace_id, pk)
    authorize_edit(user, contract)
    version = draft_version(contract)
    revision = version.revision
    documents = list(version.documents.order_by("created_at"))
    if not documents:
        raise ValidationError("Attach the signed contract and annexures first.")
    pages, refs = [], []
    for document in documents:
        for page in document.pages.all():
            pages.append(page.text)
            refs.append((document, page.number))
    method, fallback_reason = extraction.METHOD, None
    candidates = None
    if gateway.status(workspace_id)["ready"]:
        try:
            candidates, run = intelligence.extract_contract(list(enumerate(pages, 1)), workspace_id, contract)
            method = f"model:{run.model}"
        except gateway.GatewayError as exc:
            fallback_reason = exc.message
    if candidates is None:
        candidates = extraction.extract(pages)
    with transaction.atomic():
        contract = get_contract(user, workspace_id, pk, lock=True)
        version = draft_version(contract)
        if version.revision != revision:
            raise Conflict("The draft changed during extraction. Run extraction again.")
        return save_candidates(contract, version, candidates, refs, documents, pages, method, fallback_reason)


def save_candidates(contract, version, candidates, refs, documents, pages, method, fallback_reason):
    created = 0
    for item in candidates:
        sources = []
        for source in item["source_refs"]:
            document, number = refs[source["page"] - 1]
            sources.append({"document_id": str(document.pk), "document": document.title,
                            "page": number, "quote": source["quote"]})
        existing = ExtractedField.objects.filter(version=version, path=item["path"]).first()
        if existing and existing.status in (ExtractedField.Status.ACCEPTED, ExtractedField.Status.CORRECTED):
            continue  # re-extraction never overwrites a reviewer decision
        ExtractedField.objects.update_or_create(version=version, path=item["path"], defaults={
            "label": item["label"], "raw_value": item["raw_value"], "normalized": item["normalized"],
            "status": item["status"], "source_refs": sources, "method": method, "reviewed_by": None,
        })
        created += 1
    record(contract.workspace_id, "contract.extracted", contract,
           f"Read the contract and suggested {created} term{'s' if created != 1 else ''} for review"
           + (" (AI was unavailable, so standard reading was used)" if fallback_reason else ""),
           actor_type="model" if method.startswith("model:") else "system", method=method, pages=len(pages),
           fallback_reason=fallback_reason)
    return contract


# ---------- review: fields, terms, obligations, coverage ----------

def bump(version):
    version.revision += 1
    version.save(update_fields=["revision", "updated_at"])


def check_revision(version, revision):
    if str(version.revision) != str(revision):
        raise Conflict("This draft changed. Reload to review the latest version.")


def clean_terms(version, changes):
    if not changes or set(changes) - set(TERM_FIELDS):
        raise ValidationError("Unknown or missing contract terms.")
    for key, value in changes.items():
        if key in ("effective_start", "effective_end"):
            value = None if value in (None, "") else schedule.parse_date(value, key)
        elif key == "timezone":
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
                raise ValidationError("Enter a valid IANA timezone.") from exc
        elif key == "currency" and value not in CURRENCIES:
            raise ValidationError("Unknown currency.")
        elif key == "annual_value":
            value = money(value, "Annual value")
        elif key == "notice_days":
            if value not in (None, "") and (type(value) is not int or not 0 <= value <= 730):
                raise ValidationError("Notice days must be a whole number up to 730, or unknown.")
            value = None if value == "" else value
        elif key == "auto_renews" and value not in (None, True, False):
            raise ValidationError("Auto-renewal must be yes, no or unknown.")
        elif key == "fee_schedule":
            if not isinstance(value, list) or len(value) > 24:
                raise ValidationError("Fee schedule must be a list.")
            if any(f.get("period") not in schedule.FEE_PERIODS for f in value):
                raise ValidationError("A fee must be billed every month, quarter or year.")
            if len({f["period"] for f in value}) != len(value):
                raise ValidationError("Record one fee per billing period.")
            value = [{"label": str(f.get("label") or FEE_LABELS[f["period"]])[:80], "period": f["period"],
                      "amount": str(money(f.get("amount"), "Fee amount"))} for f in value if f.get("amount") not in (None, "")]
        elif key == "included_items":
            if not isinstance(value, list) or len(value) > 200:
                raise ValidationError("Included items must be a list.")
            value = [{"code": str(i.get("code", "")).strip()[:40], "description": str(i.get("description", ""))[:200],
                      "source_refs": i.get("source_refs", [])} for i in value]
            if any(not i["code"] for i in value):
                raise ValidationError("Each included item needs a code.")
        elif key == "amendment_note":
            value = str(value or "")[:300]
        setattr(version, key, value)
    if version.effective_start and version.effective_end and version.effective_end < version.effective_start:
        raise ValidationError("Term end must be on or after term start.")


def money(value, label):
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValidationError(f"{label} must be a decimal amount.") from exc
    if not amount.is_finite() or amount < 0 or amount.as_tuple().exponent < -2:
        raise ValidationError(f"{label} must be a positive amount with at most 2 decimals.")
    return amount


@transaction.atomic
def update_terms(user, workspace_id, pk, revision, changes):
    contract = get_contract(user, workspace_id, pk, lock=True)
    authorize_edit(user, contract)
    version = draft_version(contract)
    check_revision(version, revision)
    clean_terms(version, changes)
    version.save()
    bump(version)
    record(workspace_id, "contract.terms_edited", contract, "Draft terms updated: " + ", ".join(TERM_LABELS.get(k, k) for k in sorted(changes)),
           actor=user, fields=sorted(changes))
    return contract


FIELD_TERMS = {
    "term.start": lambda v: {"effective_start": v},
    "term.end": lambda v: {"effective_end": v},
    "renewal.notice_days": lambda v: {"notice_days": v},
    "price.annual": lambda v: {"annual_value": v},
    "coverage.included_items": lambda v: {"included_items": v or []},
}


@transaction.atomic
def review_field(user, workspace_id, pk, field_id, decision, value=None):
    contract = get_contract(user, workspace_id, pk, lock=True)
    authorize_edit(user, contract)
    version = draft_version(contract)
    field = ExtractedField.objects.filter(version=version, pk=field_id).first()
    if field is None:
        raise Http404
    if decision == "accept":
        if field.status in (ExtractedField.Status.UNKNOWN, ExtractedField.Status.AMBIGUOUS):
            raise ValidationError("Enter the correct value; unknown or conflicting values cannot be accepted as-is.")
        field.status = ExtractedField.Status.ACCEPTED
    elif decision == "correct":
        field.normalized, field.status = value, ExtractedField.Status.CORRECTED
    else:
        raise ValidationError("Choose accept or correct.")
    field.reviewed_by = user
    field.save()
    if field.path in FEE_FIELDS and field.normalized is not None:
        period = FEE_FIELDS[field.path]  # accepting a fee term updates the matching entry in the fee schedule
        fees = [f for f in version.fee_schedule if f["period"] != period]
        clean_terms(version, {"fee_schedule": fees + [{"period": period, "amount": field.normalized}]})
        version.save()
    elif field.path in FIELD_TERMS and field.normalized is not None:
        terms = FIELD_TERMS[field.path](field.normalized)
        if "included_items" in terms:
            terms["included_items"] = [{**item, "source_refs": field.source_refs[:1]} for item in terms["included_items"]]
        clean_terms(version, terms)
        version.save()
    bump(version)
    record(workspace_id, "contract.field_reviewed", contract, f"{field.label}: {'corrected' if field.status == 'corrected' else 'accepted'}",
           actor=user, path=field.path)
    return contract


def clean_obligation(version, data):
    kind = data.get("kind")
    if kind not in ObligationDefinition.Kind.values:
        raise ValidationError("Choose an obligation type.")
    key, title = str(data.get("key", "")).strip(), str(data.get("title", "")).strip()
    if not key or not title or len(key) > 60:
        raise ValidationError("Each obligation needs a key and title.")
    scope_kind = data.get("scope_kind", "asset")
    if scope_kind not in ("asset", "site", "contract"):
        raise ValidationError("Scope must be asset, site or contract.")
    sched, sla, proof = data.get("schedule") or {}, data.get("sla") or {}, data.get("proof") or {}
    if kind == ObligationDefinition.Kind.PREVENTIVE:
        try:
            schedule.validate(sched)
        except schedule.ScheduleError as exc:
            raise ValidationError(str(exc)) from exc
    if kind == ObligationDefinition.Kind.BREAKDOWN:
        if type(sla.get("hours")) is not int or not 1 <= sla["hours"] <= 720:
            raise ValidationError("Breakdown SLA needs whole hours.")
        if sla.get("clock", "elapsed") != "elapsed":
            raise ValidationError("Business-hour clocks need an approved calendar; use elapsed hours for now.")
        if sla.get("start_event", "reported") not in ("reported",) or sla.get("end_event", "arrived") not in ("acknowledged", "arrived", "restored"):
            raise ValidationError("Choose a supported SLA start and end milestone.")
        sla = {"hours": sla["hours"], "clock": "elapsed", "start_event": "reported", "end_event": sla.get("end_event", "arrived")}
    if not isinstance(proof, dict) or set(proof) - {"required", "site_confirmation_required", "report_days"}:
        raise ValidationError("Invalid proof policy.")
    if "report_days" in proof and proof["report_days"] is not None and (type(proof["report_days"]) is not int or not 0 <= proof["report_days"] <= 60):
        raise ValidationError("Report deadline must be 0–60 days.")
    refs = data.get("source_refs") or []
    valid_docs = {str(d.pk): d for d in version.documents.all()}
    for ref in refs:
        document = valid_docs.get(str(ref.get("document_id")))
        if document is None or not document.pages.filter(number=ref.get("page")).exists():
            raise ValidationError("A source reference points to a page that is not in this contract package.")
    notes = str(data.get("notes", "")).strip()[:500]
    if not refs and not notes:
        raise ValidationError("Cite the contract clause, or record a rationale for a manually added obligation.")
    return {"kind": kind, "title": title[:200], "scope_kind": scope_kind, "schedule": sched, "sla": sla,
            "proof": proof, "source_refs": refs, "notes": notes}, key


@transaction.atomic
def save_obligation(user, workspace_id, pk, revision, data):
    contract = get_contract(user, workspace_id, pk, lock=True)
    authorize_edit(user, contract)
    version = draft_version(contract)
    check_revision(version, revision)
    values, key = clean_obligation(version, data)
    ObligationDefinition.objects.update_or_create(version=version, key=key, defaults=values)
    bump(version)
    record(workspace_id, "contract.obligation_saved", contract, f"Requirement “{values['title']}” saved to the draft", actor=user)
    return contract


@transaction.atomic
def delete_obligation(user, workspace_id, pk, revision, key):
    contract = get_contract(user, workspace_id, pk, lock=True)
    authorize_edit(user, contract)
    version = draft_version(contract)
    check_revision(version, revision)
    deleted, _ = ObligationDefinition.objects.filter(version=version, key=key).delete()
    if not deleted:
        raise Http404
    bump(version)
    return contract


@transaction.atomic
def set_coverage(user, workspace_id, pk, revision, asset_ids, effective_dates=None):
    contract = get_contract(user, workspace_id, pk, lock=True)
    version = draft_version(contract)
    check_revision(version, revision)
    if not isinstance(asset_ids, list) or len(asset_ids) > 2000:
        raise ValidationError("asset_ids must be a list.")
    assets = list(Asset.objects.filter(workspace_id=workspace_id, pk__in=asset_ids, archived_at__isnull=True)
                  .select_related("site"))
    if len(assets) != len(set(map(str, asset_ids))):
        raise ValidationError("One or more assets are unavailable or archived.")
    sites = {a.site_id for a in assets} | contract_sites(contract)
    require(user, workspace_id, "contract.edit", sites or [None])
    dates = effective_dates or {}
    keep = set()
    for asset in assets:
        window = dates.get(str(asset.pk), {})
        start = schedule.parse_date(window["from"], "from") if window.get("from") else version.effective_start
        end = schedule.parse_date(window["to"], "to") if window.get("to") else None
        ContractCoverage.objects.update_or_create(version=version, site=asset.site, asset=asset,
                                                  defaults={"effective_from": start, "effective_to": end})
        keep.add(asset.pk)
    ContractCoverage.objects.filter(version=version).exclude(asset_id__in=keep).delete()
    bump(version)
    record(workspace_id, "contract.coverage_set", contract, f"Covered equipment set to {len(assets)} item{'s' if len(assets) != 1 else ''}", actor=user)
    return contract


# ---------- preview, approval, amendment ----------

def blockers(version):
    problems = []
    if version.effective_start is None or version.effective_end is None:
        problems.append("Term start and end dates are required.")
    obligations = list(version.obligations.all())
    if not obligations:
        problems.append("Add at least one approved obligation.")
    if not version.documents.exists():
        problems.append("Attach the signed contract package.")
    for field in version.fields.filter(status=ExtractedField.Status.AMBIGUOUS):
        problems.append(f"Resolve conflicting values for {field.label}.")
    has_coverage = version.coverage.exists()
    accepted = version.fields.filter(path="pm.frequency", status__in=(ExtractedField.Status.ACCEPTED, ExtractedField.Status.CORRECTED)).first()
    preventive = [ob for ob in obligations if ob.kind == ObligationDefinition.Kind.PREVENTIVE]
    if accepted and isinstance(accepted.normalized, dict) and len(preventive) == 1 \
            and preventive[0].schedule.get("kind") != accepted.normalized.get("kind"):
        problems.append(f"'{preventive[0].title}' is scheduled differently from the accepted maintenance frequency. "
                        "Edit the obligation's schedule, or correct the accepted frequency.")
    for ob in obligations:
        if ob.scope_kind == "asset" and not has_coverage:
            problems.append(f"'{ob.title}' is asset-scoped but no assets are covered.")
    previous = version.contract.versions.filter(status=ContractVersion.Status.APPROVED).first()
    if previous and version.effective_start:
        for ob in obligations:
            if ob.kind != ObligationDefinition.Kind.PREVENTIVE:
                continue
            try:
                for period in schedule.periods(ob.schedule, previous.effective_start, previous.effective_end):
                    if period.start < version.effective_start <= period.due:
                        problems.append(
                            f"Amendment starts mid-period ({period.key}) for '{ob.title}'. Choose an effective "
                            f"date on a period boundary; OpsSentinel never prorates without an approved rule.")
                        break
            except schedule.ScheduleError as exc:
                problems.append(f"'{ob.title}': {exc}")
    return problems


def preview(version, limit=8):
    """Occurrences the approved version would generate, without writing anything."""
    result = []
    for ob in version.obligations.all():
        item = {"key": ob.key, "title": ob.title, "kind": ob.kind, "periods": [], "scope_count": 0, "error": None}
        if ob.kind == ObligationDefinition.Kind.PREVENTIVE and version.effective_start and version.effective_end:
            try:
                grace = timedelta(days=int(ob.schedule.get("grace_days", 0) or 0))
                floor = version.monitoring_from or timezone.localdate()  # drafts preview from today, the approval default
                periods = [p for p in schedule.periods(ob.schedule, version.effective_start, version.effective_end)
                           if p.due + grace >= floor]
                item["periods"] = [{"key": p.key, "start": p.start, "due": p.due} for p in periods[:limit]]
                item["period_count"] = len(periods)
                item["scope_count"] = len(scopes(version, ob))
            except schedule.ScheduleError as exc:
                item["error"] = str(exc)
        result.append(item)
    return result


def snapshot(version):
    data = {
        "terms": {k: getattr(version, k) for k in TERM_FIELDS},
        "obligations": list(version.obligations.order_by("key").values(
            "key", "kind", "title", "scope_kind", "schedule", "sla", "proof", "source_refs", "notes")),
        "coverage": list(version.coverage.order_by("asset_id").values("site_id", "asset_id", "effective_from", "effective_to")),
        "documents": sorted(version.documents.values_list("sha256", flat=True)),
        "monitoring_from": version.monitoring_from,
    }
    text = json.dumps(data, cls=DjangoJSONEncoder, sort_keys=True)
    return json.loads(text), hashlib.sha256(text.encode()).hexdigest()


def monitoring_start(version, value, today=None):
    """Date from which visits are checked. Default: today (never judge history the customer has not asked for)."""
    today = today or timezone.localdate()
    if value in (None, ""):
        start = today
    else:
        start = schedule.parse_date(value, "Start checking from")
    if version.effective_start and start < version.effective_start:
        start = version.effective_start
    if version.effective_end and start > version.effective_end:
        raise ValidationError("Choose a date inside the contract term to start checking from.")
    return start


@transaction.atomic
def approve(user, workspace_id, pk, revision, key, monitoring_from=None):
    if not key or len(key) > 128:
        raise ValidationError("Provide an Idempotency-Key.")
    contract = get_contract(user, workspace_id, pk, lock=True)
    replay = contract.versions.filter(approval_key=key).first()
    if replay:
        return contract  # same request replayed
    version = draft_version(contract)
    sites = contract_sites(contract)
    require(user, workspace_id, "contract.approve", sites or [None])
    check_revision(version, revision)
    if problems := blockers(version):
        raise ValidationError(problems)
    version.monitoring_from = monitoring_start(version, monitoring_from)
    data, digest = snapshot(version)
    previous = contract.versions.filter(status=ContractVersion.Status.APPROVED).first()
    cancelled = 0
    if previous:
        previous.status = ContractVersion.Status.SUPERSEDED
        previous.save(update_fields=["status", "updated_at"])
        # Only upcoming visits without proof are replaced; visits that already have reports stay as they are.
        cancelled = ObligationOccurrence.objects.filter(
            definition__version=previous, state__in=OPEN_STATES, evidence_state="missing",
            due_date__gte=version.monitoring_from,
        ).update(state=ObligationOccurrence.State.CANCELLED, updated_at=timezone.now())
    version.status = ContractVersion.Status.APPROVED
    version.approved_by, version.approved_at = user, timezone.now()
    version.approval_key, version.snapshot, version.snapshot_hash = key, data, digest
    version.save()
    contract.current_version = version
    contract.status = Contract.Status.ACTIVE
    contract.save(update_fields=["current_version", "status", "updated_at"])
    created = materialize(version)
    record(workspace_id, "contract.approved", contract,
           f"Version {version.number} approved. {created} service visit{'s' if created != 1 else ''} scheduled "
           f"from {version.monitoring_from:%-d %b %Y}.",
           actor=user, version=version.number, snapshot_hash=digest,
           superseded=previous.number if previous else None, cancelled_future=cancelled)
    return contract


@transaction.atomic
def amend(user, workspace_id, pk, note):
    contract = get_contract(user, workspace_id, pk, lock=True)
    authorize_edit(user, contract)
    if contract.versions.filter(status=ContractVersion.Status.DRAFT).exists():
        raise Conflict("An amendment draft is already open.")
    current = contract.current_version
    if current is None:
        raise Conflict("Approve the first version before amending.")
    draft = ContractVersion.objects.create(
        workspace_id=workspace_id, contract=contract, number=current.number + 1,
        **{k: getattr(current, k) for k in TERM_FIELDS if k != "amendment_note"},
        amendment_note=str(note or "")[:300])
    draft.documents.set(current.documents.all())
    for ob in current.obligations.all():
        ObligationDefinition.objects.create(version=draft, key=ob.key, kind=ob.kind, title=ob.title,
                                            scope_kind=ob.scope_kind, schedule=ob.schedule, sla=ob.sla,
                                            proof=ob.proof, source_refs=ob.source_refs, notes=ob.notes)
    ContractCoverage.objects.bulk_create([
        ContractCoverage(version=draft, site_id=c.site_id, asset_id=c.asset_id,
                         effective_from=c.effective_from, effective_to=c.effective_to)
        for c in current.coverage.all()])
    record(workspace_id, "contract.amendment_started", contract, f"Amendment started (version {draft.number})",
           actor=user, note=draft.amendment_note)
    return contract


# ---------- occurrence generation (idempotent; T05) ----------

def scopes(version, obligation):
    coverage = list(version.coverage.all())
    if obligation.scope_kind == "asset":
        return [(f"asset:{c.asset_id}", c.site_id, c.asset_id, c.effective_from, c.effective_to)
                for c in coverage if c.asset_id]
    if obligation.scope_kind == "site":
        return [(f"site:{s}", s, None, None, None) for s in sorted({c.site_id for c in coverage}, key=str)]
    return [("contract", None, None, None, None)]


def materialize(version, today=None):
    """Create occurrence rows up to the horizon. Safe to replay: unique constraint + ignore_conflicts."""
    today = today or timezone.localdate()
    horizon = today + timedelta(days=HORIZON_DAYS)
    rows = []
    # A visit already scheduled by an earlier version of this contract is one logical visit: never duplicate it.
    taken = set(ObligationOccurrence.objects.filter(definition__version__contract=version.contract)
                .exclude(definition__version=version).exclude(state=ObligationOccurrence.State.CANCELLED)
                .values_list("definition__key", "scope_key", "period_key"))
    for ob in version.obligations.filter(kind=ObligationDefinition.Kind.PREVENTIVE):
        targets = scopes(version, ob)
        grace = timedelta(days=int(ob.schedule.get("grace_days", 0) or 0))
        for period in schedule.periods(ob.schedule, version.effective_start, version.effective_end):
            if period.start > horizon:
                break
            if version.monitoring_from and period.due + grace < version.monitoring_from:
                continue  # before monitoring started: not checked, so no false alarms for history
            due_at, grace_until = schedule.deadlines(period, ob.schedule, version.timezone)
            for scope_key, site_id, asset_id, start, end in targets:
                if (start and period.due < start) or (end and period.start > end):
                    continue  # REG-03: asset not covered during this period
                if (ob.key, scope_key, period.key) in taken:
                    continue
                rows.append(ObligationOccurrence(
                    workspace_id=version.workspace_id, definition=ob, site_id=site_id, asset_id=asset_id,
                    scope_key=scope_key, period_key=period.key, window_start=period.start,
                    due_date=period.due, due_at=due_at, grace_until=grace_until))
    before = ObligationOccurrence.objects.filter(definition__version=version).count()
    ObligationOccurrence.objects.bulk_create(rows, ignore_conflicts=True, batch_size=500)
    return ObligationOccurrence.objects.filter(definition__version=version).count() - before


def renewal_info(version, today=None):
    today = today or timezone.localdate()
    deadline = schedule.notice_deadline(version.effective_end, version.notice_days)
    return {
        "term_end": version.effective_end, "notice_days": version.notice_days, "auto_renews": version.auto_renews,
        "notice_deadline": deadline, "days_left": (deadline - today).days if deadline else None,
    }
