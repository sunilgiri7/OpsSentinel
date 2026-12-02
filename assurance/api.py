"""REST endpoints for documents, contracts, obligations, evidence, invoices, cases, actions and insights.

Every handler resolves the workspace from the URL, checks membership and capability server-side, and
returns 404 for records outside the caller's scope (T01).
"""
import re
from datetime import date
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.utils import timezone

from activity.models import DomainEvent
from activity.service import control
from contracts import service as contracts
from contracts.models import ContractVersion, ObligationOccurrence
from documents import service as documents
from documents.models import Document
from foundation.capabilities import capability_map, filter_sites, require, require_member, site_scope
from foundation.models import VendorContact
from foundation.registry import Conflict
from foundation.session_api import endpoint, failure
from . import actions, cases, evidence, finance, insights, monitor, work_orders as orders
from ai_gateway import gateway, intelligence
from contracts.models import Contract
from .models import Case, InvoiceLine, ServiceRecord, WorkOrder


def paginate(rows, request, serialize):
    try:
        limit = int(request.GET.get("limit", 50))
        offset = int(request.GET.get("cursor") or 0)
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError
    except ValueError as exc:
        raise ValidationError("Invalid page size or cursor.") from exc
    items = list(rows[offset:offset + limit + 1])
    return {"items": [serialize(i) for i in items[:limit]],
            "next_cursor": str(offset + limit) if len(items) > limit else None, "as_of": timezone.now()}


def uuid_param(request, key):
    value = request.GET.get(key)
    if not value:
        return None
    try:
        return UUID(value)
    except ValueError as exc:
        raise ValidationError(f"Invalid {key}.") from exc


# ---------------- session-wide ----------------

@endpoint(["GET"])
def capabilities(request, data, workspace_id):
    require_member(request.user, workspace_id)
    return {"capabilities": capability_map(request.user, workspace_id)}


@endpoint(["GET"])
def overview(request, data, workspace_id):
    return insights.overview(request.user, workspace_id)


@endpoint(["GET"])
def search(request, data, workspace_id):
    require_member(request.user, workspace_id)
    return insights.search(request.user, workspace_id, request.GET.get("q", ""))


@endpoint(["GET"])
def activity(request, data, workspace_id):
    rows = insights.visible_events(request.user, workspace_id).select_related("actor").order_by("-occurred_at")
    if actor_type := request.GET.get("actor_type"):
        rows = rows.filter(actor_type=actor_type)
    if subject := uuid_param(request, "subject_id"):
        rows = rows.filter(subject_id=subject)
    return paginate(rows, request, insights.event_row)


AI_TASKS = {"contract_extraction": "Read a contract", "case_explanation": "Explained an issue", "followup_draft": "Drafted a vendor email",
            "interpret_service_report": "Read a service report", "interpret_invoice": "Read an invoice", "ask": "Answered a question"}


def ai_event(workspace_id, user, kind, subject, summary, site=None):
    """Make AI work visible in the activity feed (what was done, for whom — never the question or document text)."""
    from activity.service import record
    record(workspace_id, kind, subject, summary, actor=user, actor_type="model", site=site)


@endpoint(["GET", "POST"])
def agent(request, data, workspace_id):
    require_member(request.user, workspace_id)
    if request.method == "POST":
        actions.set_control(request.user, workspace_id, data)
    ctl = control(workspace_id)
    from datetime import timedelta
    from django.db.models import Count
    from activity.models import JobRun
    from ai_gateway.models import AgentRun
    runs = JobRun.objects.filter(workspace_id=workspace_id).order_by("-created_at")[:10]
    tasks = (AgentRun.objects.filter(workspace_id=workspace_id, status="succeeded", created_at__gte=timezone.now() - timedelta(days=30))
             .exclude(task="connection_test").values("task").annotate(n=Count("pk")).order_by("-n"))
    return {"ai": {"available": gateway.status(workspace_id)["ready"], "total": sum(t["n"] for t in tasks),
                   "tasks": [{"task": AI_TASKS.get(t["task"], "Other help"), "count": t["n"]} for t in tasks]},
            "outbound_paused": ctl.outbound_paused, "monitoring_paused": ctl.monitoring_paused, "reason": ctl.reason,
            "updated_at": ctl.updated_at, "updated_by": ctl.updated_by.get_username() if ctl.updated_by_id else None,
            "runs": [{"id": r.pk, "handler": r.handler, "status": r.status, "started_at": r.started_at,
                      "finished_at": r.finished_at, "result": r.result, "error": r.error} for r in runs],
            "outbound_provider": "sandbox", "model_provider": "none"}


@endpoint(["POST"])
def run_monitor(request, data, workspace_id):
    require(request.user, workspace_id, "agent.control")
    job = monitor.run(workspace_id, actor=request.user)
    return {"status": job.status if job else "skipped", "result": job.result if job else {}}


# ---------------- documents ----------------

def document_row(doc, pages=False):
    row = {"id": doc.pk, "title": doc.title, "kind": doc.kind, "status": doc.status, "mime": doc.mime,
           "size": doc.size, "sha256": doc.sha256, "page_count": doc.page_count, "error": doc.error,
           "synthetic": doc.synthetic, "created_at": doc.created_at,
           "receipts": [{"channel": r.channel, "filename": r.filename, "received_at": r.received_at}
                        for r in doc.receipts.order_by("received_at")]}
    if pages:
        row["pages"] = [{"number": p.number, "text": p.text} for p in doc.pages.all()]
    return row


def visible_documents(user, workspace_id):
    # Documents can contain any site's data; site-scoped users see documents linked to records they can see.
    scope = site_scope(user, workspace_id, "view")
    rows = Document.objects.filter(workspace_id=workspace_id)
    if scope == "all":
        return rows
    allowed = set(ServiceRecord.objects.filter(workspace_id=workspace_id, site_id__in=scope).values_list("document_id", flat=True))
    allowed |= set(ContractVersion.documents.through.objects.filter(
        contractversion__contract__in=contracts.visible_contracts(user, workspace_id)).values_list("document_id", flat=True))
    return rows.filter(pk__in=allowed)


@endpoint(["GET", "POST"], upload=True)
def document_list(request, data, workspace_id):
    if request.method == "POST":
        require(request.user, workspace_id, "evidence.add")
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError("Choose a file.")
        from foundation.models import Workspace
        doc, duplicate = documents.ingest(Workspace.objects.get(pk=workspace_id), raw=upload.read(),
                                          filename=upload.name, kind=data.get("kind", "other"), actor=request.user)
        return {**document_row(doc), "duplicate": duplicate}
    rows = visible_documents(request.user, workspace_id).order_by("-created_at")
    if kind := request.GET.get("kind"):
        rows = rows.filter(kind=kind)
    return paginate(rows, request, document_row)


@endpoint(["GET"])
def document_detail(request, data, workspace_id, pk):
    doc = visible_documents(request.user, workspace_id).filter(pk=pk).first()
    if doc is None:
        raise Http404
    return document_row(doc, pages=True)


def document_download(request, workspace_id, pk):
    if not request.user.is_authenticated:
        return failure("AUTH_REQUIRED", "Sign in to continue.", 401)
    try:
        doc = visible_documents(request.user, workspace_id).filter(pk=pk).first()
    except Http404:
        doc = None
    if doc is None:
        return failure("NOT_FOUND", "Record unavailable.", 404)
    response = FileResponse(doc.blob.open("rb"), as_attachment=True, filename=doc.title, content_type=doc.mime)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response


# ---------------- contracts ----------------

def version_row(version, today):
    return {
        "id": version.pk, "number": version.number, "status": version.status, "revision": version.revision,
        **{k: getattr(version, k) for k in contracts.TERM_FIELDS}, "monitoring_from": version.monitoring_from,
        "approved_by": version.approved_by.get_username() if version.approved_by_id else None,
        "approved_at": version.approved_at, "snapshot_hash": version.snapshot_hash,
        "documents": [document_row(d) for d in version.documents.order_by("created_at")],
        "obligations": [{"id": o.pk, "key": o.key, "kind": o.kind, "title": o.title, "scope_kind": o.scope_kind,
                         "schedule": o.schedule, "sla": o.sla, "proof": o.proof, "source_refs": o.source_refs,
                         "notes": o.notes} for o in version.obligations.order_by("kind", "key")],
        "coverage": [{"site_id": c.site_id, "site": c.site.name, "asset_id": c.asset_id,
                      "asset": c.asset.external_id or c.asset.name if c.asset_id else None,
                      "equipment_type": c.asset.equipment_type if c.asset_id else None,
                      "effective_from": c.effective_from, "effective_to": c.effective_to}
                     for c in version.coverage.select_related("site", "asset").order_by("site__name", "asset__external_id")],
        "fields": [{"id": f.pk, "path": f.path, "label": f.label, "raw_value": f.raw_value, "normalized": f.normalized,
                    "status": f.status, "status_label": f.get_status_display(), "source_refs": f.source_refs,
                    "method": f.method, "reviewed_by": f.reviewed_by.get_username() if f.reviewed_by_id else None}
                   for f in version.fields.order_by("path")],
        "renewal": contracts.renewal_info(version, today),
        "blockers": contracts.blockers(version) if version.status == "draft" else [],
        "preview": contracts.preview(version) if version.status == "draft" else [],
    }


def contract_row(contract, detail=False):
    version = contract.current_version
    row = {
        "id": contract.pk, "reference": contract.reference, "title": contract.title, "status": contract.status,
        "trade": contract.trade, "vendor_id": contract.vendor_id, "vendor": contract.vendor.name,
        "synthetic": contract.synthetic, "updated_at": contract.updated_at,
        "current_version": version.number if version else None,
        "term": {"start": version.effective_start, "end": version.effective_end} if version else None,
        "currency": version.currency if version else None,
        "annual_value": version.annual_value if version else None,
        "has_draft": contract.versions.filter(status="draft").exists(),
        "sites": sorted({c.site.name for c in (version.coverage.select_related("site") if version else [])}),
        "assets": version.coverage.filter(asset__isnull=False).count() if version else 0,
        "open_cases": Case.objects.filter(contract=contract, state__in=Case.ACTIVE).count(),
    }
    if version:
        row["renewal"] = contracts.renewal_info(version)
        occ = ObligationOccurrence.objects.filter(definition__version=version, grace_until__lte=timezone.now()).exclude(
            state__in=("cancelled", "waived"))
        row["coverage_stats"] = {"eligible": occ.count(),
                                 "documented": occ.filter(evidence_state__in=("matched", "confirmed")).count()}
    if detail:
        today = timezone.localdate()
        row["versions"] = [version_row(v, today) for v in contract.versions.order_by("-number")]
    return row


@endpoint(["GET", "POST"])
def contract_list(request, data, workspace_id):
    if request.method == "POST":
        return contract_row(contracts.create(request.user, workspace_id, data), detail=True)
    rows = contracts.visible_contracts(request.user, workspace_id).select_related("vendor", "current_version").order_by("reference")
    if status := request.GET.get("status"):
        rows = rows.filter(status=status)
    if q := request.GET.get("q"):
        from django.db.models import Q
        rows = rows.filter(Q(reference__icontains=q) | Q(title__icontains=q) | Q(vendor__name__icontains=q))
    return paginate(rows, request, contract_row)


@endpoint(["GET"])
def contract_detail(request, data, workspace_id, pk):
    return contract_row(contracts.get_contract(request.user, workspace_id, pk), detail=True)


def read_again(user, workspace_id, pk):
    """Re-read the draft's documents (AI when available, standard reading otherwise). Never blocks the action itself."""
    try:
        return contracts.run_extraction(user, workspace_id, pk)
    except (ValidationError, Conflict):
        return None


def contract_command(name):
    @endpoint(["POST"])
    def handle(request, data, workspace_id, pk):
        user, ws = request.user, workspace_id
        if name == "documents":
            result = contracts.add_documents(user, ws, pk, data.get("document_ids", []))
            result = read_again(user, ws, pk) or result  # new paperwork: re-read the contract for changes
        elif name == "extract":
            result = contracts.run_extraction(user, ws, pk)
        elif name == "terms":
            result = contracts.update_terms(user, ws, pk, data.get("revision"), data.get("changes") or {})
        elif name == "field":
            result = contracts.review_field(user, ws, pk, data.get("field_id"), data.get("decision"), data.get("value"))
        elif name == "obligation":
            result = contracts.save_obligation(user, ws, pk, data.get("revision"), data.get("obligation") or {})
        elif name == "obligation_delete":
            result = contracts.delete_obligation(user, ws, pk, data.get("revision"), data.get("key"))
        elif name == "coverage":
            result = contracts.set_coverage(user, ws, pk, data.get("revision"), data.get("asset_ids", []),
                                            data.get("effective_dates"))
        elif name == "approve":
            result = contracts.approve(user, ws, pk, data.get("revision"), request.headers.get("Idempotency-Key"),
                                       data.get("monitoring_from"))
            monitor.run(ws, actor=user)  # re-check obligations and invoices against the newly approved terms now
        elif name == "amend":
            result = contracts.amend(user, ws, pk, data.get("note", ""))
            result = read_again(user, ws, pk) or result  # an amendment starts with a fresh reading of the contract
        else:
            raise Http404
        return contract_row(result, detail=True)
    handle.__name__ = f"contract_{name}"
    return handle


# ---------------- obligations ----------------

def occurrence_row(occ):
    contract = occ.definition.version.contract
    return {"id": occ.pk, "title": occ.definition.title, "kind": occ.definition.kind, "period": occ.period_key,
            "window_start": occ.window_start, "due_date": occ.due_date, "due_at": occ.due_at,
            "grace_until": occ.grace_until, "state": occ.state, "state_label": occ.get_state_display(),
            "evidence_state": occ.evidence_state, "site": occ.site.name if occ.site_id else None,
            "site_id": occ.site_id, "asset": (occ.asset.external_id or occ.asset.name) if occ.asset_id else None,
            "asset_id": occ.asset_id, "contract_id": contract.pk, "contract": contract.reference,
            "vendor": contract.vendor.name,
            "confirmation_required": bool(occ.definition.proof.get("site_confirmation_required"))}


@endpoint(["GET"])
def obligation_list(request, data, workspace_id):
    rows = (insights.visible_occurrences(request.user, workspace_id)
            .select_related("definition__version__contract__vendor", "site", "asset").order_by("due_date", "site__name", "asset__external_id"))
    if state := request.GET.get("state"):
        rows = rows.filter(state__in=state.split(","))
    if evidence_state := request.GET.get("evidence"):
        rows = rows.filter(evidence_state__in=evidence_state.split(","))
    if contract := uuid_param(request, "contract_id"):
        rows = rows.filter(definition__version__contract_id=contract)
    if site := uuid_param(request, "site_id"):
        rows = rows.filter(site_id=site)
    if start := request.GET.get("from"):
        rows = rows.filter(due_date__gte=date.fromisoformat(start))
    if end := request.GET.get("to"):
        rows = rows.filter(due_date__lte=date.fromisoformat(end))
    return paginate(rows, request, occurrence_row)


@endpoint(["GET"])
def obligation_detail(request, data, workspace_id, pk):
    occ = insights.visible_occurrences(request.user, workspace_id).filter(pk=pk).first()
    if occ is None:
        raise Http404
    row = occurrence_row(occ)
    row["links"] = [link_row(l) for l in occ.links.select_related("service_record__vendor").order_by("created_at")]
    row["source_refs"] = occ.definition.source_refs
    row["proof"] = occ.definition.proof
    return row


# ---------------- evidence ----------------

def link_row(link):
    occ = link.occurrence
    return {"id": link.pk, "state": link.state, "level": link.level, "method": link.method, "asset_ref": link.asset_ref,
            "reason": link.reason, "occurrence_id": occ.pk, "period": occ.period_key, "obligation": occ.definition.title,
            "asset": (occ.asset.external_id if occ.asset_id else None), "due_date": occ.due_date,
            "confirmed_at": link.confirmed_at, "service_record_id": link.service_record_id,
            "confirmed_by": link.confirmed_by.get_username() if link.confirmed_by_id else None}


def record_row(rec, detail=False, user=None):
    row = {"id": rec.pk, "vendor": rec.vendor.name, "vendor_id": rec.vendor_id,
           "site": rec.site.name if rec.site_id else None, "site_id": rec.site_id, "service_date": rec.service_date,
           "asset_refs": rec.asset_refs, "work_order_ref": rec.work_order_ref, "channel": rec.channel,
           "received_at": rec.received_at, "status": rec.status, "status_label": rec.get_status_display(),
           "match_notes": [{**n, "text": re.sub(r"\s*\(T\d{2}\)", "", n.get("text", ""))} for n in rec.match_notes],  # old notes carried an internal test ID
           "synthetic": rec.synthetic,
           "document": document_row(rec.document) if rec.document_id else None,
           "accepted": rec.links.filter(state="accepted").count(), "candidates": rec.links.filter(state="candidate").count()}
    if detail:
        row["choices"] = [{"id": o.pk, "label": f"{o.asset.external_id if o.asset_id else 'Whole contract'} · {o.definition.title}",
                           "period": o.period_key, "due_date": o.due_date, "site": o.site.name if o.site_id else None,
                           "asset": o.asset.external_id if o.asset_id else None, "evidence_state": o.evidence_state}
                          for o in evidence.choices(user, rec.workspace_id, rec)] if user is not None else []
        row["links"] = [link_row(l) for l in evidence.links_for(rec)]
        if rec.document_id:
            row["document"]["pages"] = [{"number": p.number, "text": p.text} for p in rec.document.pages.all()[:20]]
    return row


@endpoint(["GET", "POST"])
def evidence_list(request, data, workspace_id):
    if request.method == "POST":
        created = evidence.create_record(request.user, workspace_id, data)
        monitor.run(workspace_id, actor=request.user)  # matching reports close cases right away, not at the next sweep
        created.refresh_from_db()
        return record_row(created, detail=True, user=request.user)
    rows = evidence.visible_records(request.user, workspace_id).select_related("vendor", "site", "document").order_by("-received_at")
    if status := request.GET.get("status"):
        rows = rows.filter(status__in=status.split(","))
    return paginate(rows, request, record_row)


@endpoint(["GET"])
def evidence_detail(request, data, workspace_id, pk):
    rec = evidence.visible_records(request.user, workspace_id).filter(pk=pk).first()
    if rec is None:
        raise Http404
    return record_row(rec, detail=True, user=request.user)


@endpoint(["POST"])
def evidence_link(request, data, workspace_id, pk):
    evidence.manual_link(request.user, workspace_id, pk, data.get("occurrence_id"), data.get("asset_ref", ""))
    monitor.run(workspace_id)
    return record_row(ServiceRecord.objects.get(pk=pk), detail=True, user=request.user)


@endpoint(["POST"])
def link_decision(request, data, workspace_id, pk):
    link = evidence.decide_link(request.user, workspace_id, pk, data.get("decision"), str(data.get("reason", "")))
    monitor.run(workspace_id)
    return record_row(link.service_record, detail=True, user=request.user)


def work_order_row(order, visible_contract_ids, now):
    match, checks = orders.matching_checks(order, now)
    response_checks = [
        {"key": definition.key if definition.version.contract_id in visible_contract_ids else str(index),
         "title": definition.title if definition.version.contract_id in visible_contract_ids else "Vendor response",
         "version": definition.version.number if definition.version.contract_id in visible_contract_ids else None,
         "hours": result.facts["hours"], "end_event": result.facts["end_event"], "outcome": result.outcome,
         "deadline": result.facts.get("deadline"), "late_minutes": result.facts.get("late_minutes"),
         "contract": definition.version.contract.reference if definition.version.contract_id in visible_contract_ids else None,
         "contract_id": definition.version.contract_id if definition.version.contract_id in visible_contract_ids else None}
        for index, (definition, result) in enumerate(checks)
    ]
    open_issues = getattr(order, "open_issues", None)
    if open_issues is None:
        open_issues = Case.objects.filter(work_order=order, state__in=Case.ACTIVE).count()
    return {"id": order.pk, "reference": order.reference, "vendor": order.vendor.name, "vendor_id": order.vendor_id,
            "status": order.status, "status_label": order.get_status_display(),
            "priority": order.priority, "priority_label": order.get_priority_display(),
            "next_step": orders.next_step(order, {c["outcome"] for c in response_checks}, open_issues),
            "open_issues": open_issues, "status_note": order.status_note,
            "verified_at": order.verified_at, "verified_by": order.verified_by.get_username() if order.verified_by_id else None,
            "site": order.site.name, "site_id": order.site_id,
            "asset": (order.asset.external_id or order.asset.name) if order.asset_id else None,
            "asset_id": order.asset_id, "description": order.description, "reported_at": order.reported_at,
            "acknowledged_at": order.acknowledged_at, "arrived_at": order.arrived_at, "restored_at": order.restored_at,
            "source": order.source, "timezone": order.site.timezone, "revision": order.updated_at.isoformat(),
            "contract_match": match, "response_checks": response_checks,
            "sla": response_checks[0] if response_checks else None}


@endpoint(["GET", "POST"])
def work_orders(request, data, workspace_id):
    visible_contract_ids = set(contracts.visible_contracts(request.user, workspace_id).values_list("pk", flat=True))
    if request.method == "POST":
        order = orders.save(request.user, workspace_id, data)
        return work_order_row(order, visible_contract_ids, timezone.now())
    rows = (orders.visible(request.user, workspace_id).select_related("vendor", "site", "asset", "verified_by")
            .annotate(open_issues=Count("case", filter=Q(case__state__in=Case.ACTIVE), distinct=True)))
    if query := request.GET.get("q", "").strip()[:100]:
        rows = rows.filter(Q(reference__icontains=query) | Q(description__icontains=query)
                           | Q(asset__name__icontains=query) | Q(asset__external_id__icontains=query))
    for key in ("site_id", "vendor_id"):
        if value := uuid_param(request, key):
            rows = rows.filter(**{key: value})
    if (priority := request.GET.get("priority")) in WorkOrder.Priority.values:
        rows = rows.filter(priority=priority)
    # Tab counts ignore the tab and status filter so each tab shows what it would contain.
    attention = Q(open_issues__gt=0) | Q(status=WorkOrder.Status.AWAITING_VERIFICATION)
    live = Q(status__in=orders.LIVE)
    counts = {"attention": rows.filter(live & attention).count(), "open": rows.filter(live).count(), "all": rows.count()}
    tab = request.GET.get("tab", "all")
    if tab == "attention":
        rows = rows.filter(live & attention)
    elif tab == "open":
        rows = rows.filter(live)
    if (status := request.GET.get("status")) in WorkOrder.Status.values:
        rows = rows.filter(status=status)
    order_by = ("-open_issues", "-reported_at", "pk") if tab in ("attention", "open") else ("-reported_at", "-created_at", "pk")
    now = timezone.now()
    page = paginate(rows.order_by(*order_by), request, lambda row: work_order_row(row, visible_contract_ids, now))
    return {**page, "counts": counts}


@endpoint(["GET", "PATCH"])
def work_order_detail(request, data, workspace_id, pk):
    order = (orders.save(request.user, workspace_id, data, pk) if request.method == "PATCH"
             else orders.get(request.user, workspace_id, pk))
    return work_order_payload(request, workspace_id, order)


@endpoint(["POST"])
def work_order_action(request, data, workspace_id, pk, action):
    return work_order_payload(request, workspace_id, orders.transition(request.user, workspace_id, pk, action, data))


def work_order_payload(request, workspace_id, order):
    visible_contract_ids = set(contracts.visible_contracts(request.user, workspace_id).values_list("pk", flat=True))
    issues = cases.visible_cases(request.user, workspace_id).filter(work_order=order).order_by("-opened_at")[:20]
    activity = DomainEvent.objects.filter(workspace_id=workspace_id, site_id=order.site_id, subject_type="workorder",
                                          subject_id=order.pk).select_related("actor").order_by("-occurred_at")[:20]
    reports = (ServiceRecord.objects.filter(workspace_id=workspace_id, vendor_id=order.vendor_id,
                                            work_order_ref__iexact=order.reference)
               .filter(Q(site_id=order.site_id) | Q(site__isnull=True)).select_related("document").order_by("-received_at")[:10])
    return {**work_order_row(order, visible_contract_ids, timezone.now()),
            "reports": [{"id": r.pk, "title": r.document.title if r.document_id else "Service report",
                         "service_date": r.service_date, "status": r.status, "status_label": r.get_status_display()}
                        for r in reports],
            "issues": [{"id": issue.pk, "number": issue.number, "title": issue.title,
                        "state": issue.get_state_display()} for issue in issues],
            "history": [{"id": event.pk, "summary": event.summary, "occurred_at": event.occurred_at,
                         "actor": event.actor.get_username() if event.actor_id else None}
                        for event in activity],
            "invoice_lines": [{"id": l.pk, "invoice_id": l.invoice_id, "invoice": l.invoice.number, "number": l.number,
                               "description": l.description, "amount": l.amount, "currency": l.invoice.currency,
                               "decision_label": l.get_decision_display()}
                              for l in InvoiceLine.objects.filter(work_order=order, invoice__in=finance.visible_invoices(request.user, workspace_id))
                              .select_related("invoice").order_by("-invoice__issue_date", "number")[:20]]}


# ---------------- invoices ----------------

def line_work_order(line, visible_orders):
    """What the vendor's work order says about a charged line. Shown only if the caller may see that work order."""
    order = line.work_order if line.work_order_id and visible_orders and line.work_order_id in visible_orders else None
    if order is None:
        return None
    match, checks = orders.matching_checks(order, timezone.now())
    first = checks[0][1] if checks else None
    return {"id": order.pk, "reference": order.reference, "status": order.status, "status_label": order.get_status_display(),
            "match": match, "outcome": first.outcome if first else None,
            "late_minutes": first.facts.get("late_minutes") if first else None,
            "hours": first.facts.get("hours") if first else None, "end_event": first.facts.get("end_event") if first else None}


def invoice_row(inv, detail=False, visible_orders=None):
    row = {"id": inv.pk, "number": inv.number, "kind": inv.kind, "vendor": inv.vendor.name, "vendor_id": inv.vendor_id,
           "contract_id": inv.contract_id, "contract": inv.contract.reference if inv.contract_id else None,
           "site": inv.site.name if inv.site_id else None, "currency": inv.currency, "issue_date": inv.issue_date,
           "period_start": inv.period_start, "period_end": inv.period_end, "subtotal": inv.subtotal, "tax": inv.tax,
           "total": inv.total, "status": inv.status, "status_label": inv.get_status_display(),
           "revision": inv.revision, "synthetic": inv.synthetic, "created_at": inv.created_at,
           "open_cases": inv.case_set.filter(state__in=Case.ACTIVE).count(),
           "potential": inv.case_set.filter(state__in=Case.ACTIVE, amount__isnull=False).values_list("amount", flat=True).first()}
    ledger = finance.ledger_for(inv.case_set.all()).get(inv.currency)
    row["ledger"] = {k: (str(v) if k != "unknown" else v) for k, v in ledger.items()} if ledger else None
    if detail:
        case_by_line = {}
        for case in inv.case_set.select_related("site", "vendor", "owner").order_by("number"):
            case_by_line.setdefault(str(case.invoice_line_id), []).append(insights.case_row(case))
        row["lines"] = [{"id": l.pk, "number": l.number, "description": l.description, "category": l.category,
                         "item_code": l.item_code, "quantity": l.quantity, "unit_rate": l.unit_rate, "amount": l.amount,
                         "work_order_ref": l.work_order_ref, "work_order": line_work_order(l, visible_orders),
                         "decision": l.decision, "decision_label": l.get_decision_display(),
                         "decision_reason": l.decision_reason,
                         "decided_by": l.decided_by.get_username() if l.decided_by_id else None,
                         "cases": case_by_line.get(str(l.pk), [])} for l in inv.lines.all()]
        row["invoice_cases"] = case_by_line.get("None", [])
        version = finance.approved_version(inv)
        row["approved_terms"] = {"version": version.number, "fee_schedule": version.fee_schedule,
                                 "included_items": version.included_items, "currency": version.currency,
                                 "term": [version.effective_start, version.effective_end],
                                 "monitoring_from": version.monitoring_from} if version else None
        row["contract_options"] = [{"id": c.pk, "reference": c.reference, "title": c.title} for c in
                                   Contract.objects.filter(workspace_id=inv.workspace_id, vendor=inv.vendor, current_version__isnull=False).order_by("reference")]
        row["document"] = document_row(inv.document, pages=True) if inv.document_id else None
    return row


def visible_order_ids(user, workspace_id, invoice):
    ids = [l.work_order_id for l in invoice.lines.all() if l.work_order_id]
    return set(orders.visible(user, workspace_id).filter(pk__in=ids).values_list("pk", flat=True)) if ids else set()


@endpoint(["GET", "POST"])
def invoice_list(request, data, workspace_id):
    if request.method == "POST":
        invoice, duplicate = finance.import_invoice(request.user, workspace_id, data)
        return {**invoice_row(invoice, detail=True, visible_orders=visible_order_ids(request.user, workspace_id, invoice)),
                "duplicate": duplicate}
    rows = finance.visible_invoices(request.user, workspace_id).select_related("vendor", "contract", "site").order_by("-issue_date", "-created_at")
    if status := request.GET.get("status"):
        rows = rows.filter(status__in=status.split(","))
    return paginate(rows, request, invoice_row)


@endpoint(["GET"])
def invoice_detail(request, data, workspace_id, pk):
    inv = finance.visible_invoices(request.user, workspace_id).filter(pk=pk).first()
    if inv is None:
        raise Http404
    return invoice_row(inv, detail=True, visible_orders=visible_order_ids(request.user, workspace_id, inv))


@endpoint(["POST"])
def invoice_line_decision(request, data, workspace_id, pk, line_id):
    inv = finance.decide_line(request.user, workspace_id, pk, line_id, data.get("decision"),
                              str(data.get("reason", "")), data.get("revision"))
    return invoice_row(inv, detail=True, visible_orders=visible_order_ids(request.user, workspace_id, inv))


@endpoint(["POST"])
def invoice_contract(request, data, workspace_id, pk):
    inv = finance.link_contract(request.user, workspace_id, pk, data.get("contract_id"))
    return invoice_row(inv, detail=True, visible_orders=visible_order_ids(request.user, workspace_id, inv))


@endpoint(["GET", "POST"])
def authorizations(request, data, workspace_id):
    from .models import Authorization
    if request.method == "POST":
        auth = finance.create_authorization(request.user, workspace_id, data)
        return {"id": auth.pk, "reference": auth.reference}
    if site_scope(request.user, workspace_id, "view") != "all":
        raise PermissionDenied
    rows = Authorization.objects.filter(workspace_id=workspace_id).select_related("vendor").order_by("-valid_from")
    return paginate(rows, request, lambda a: {"id": a.pk, "reference": a.reference, "vendor": a.vendor.name,
                                              "description": a.description, "item_code": a.item_code,
                                              "amount": a.amount, "currency": a.currency, "valid_from": a.valid_from,
                                              "valid_to": a.valid_to})


# ---------------- cases & actions ----------------

def draft_row(draft):
    return {"id": draft.pk, "status": draft.status, "status_label": draft.get_status_display(), "to_email": draft.to_email,
            "contact": draft.contact.name, "contact_verified": draft.contact.verified_at is not None,
            "subject": draft.subject, "body": draft.body, "content_hash": draft.content_hash, "revision": draft.revision,
            "approved_by": draft.approved_by.get_username() if draft.approved_by_id else None,
            "approved_at": draft.approved_at, "approval_expires_at": draft.approval_expires_at, "sent_at": draft.sent_at,
            "provider_message_id": draft.provider_message_id, "generator": draft.generator,
            "attempts": [{"outcome": a.outcome, "detail": a.detail, "created_at": a.created_at}
                         for a in draft.attempts.order_by("created_at")]}


def case_detail_row(case):
    row = insights.case_row(case)
    row.update({
        "summary": case.summary, "evaluation": case.evaluation, "fingerprint": case.fingerprint,
        "contract_id": case.contract_id, "contract": case.contract.reference if case.contract_id else None,
        "invoice_id": case.invoice_id, "invoice": case.invoice.number if case.invoice_id else None,
        "vendor_id": case.vendor_id, "closed_at": case.closed_at,
        "timeline": [{"id": e.pk, "kind": e.kind, "actor_type": e.actor_type,
                      "actor": e.actor.get_username() if e.actor_id else None, "message": e.message,
                      "created_at": e.created_at} for e in case.events.select_related("actor")],
        "drafts": [draft_row(d) for d in case.drafts.select_related("contact", "approved_by").order_by("-created_at")],
        "contacts": [{"id": c.pk, "name": c.name, "email": c.email, "verified": c.verified_at is not None}
                     for c in VendorContact.objects.filter(vendor_id=case.vendor_id, archived_at__isnull=True)] if case.vendor_id else [],
        "exposure": [{"kind": e.kind, "label": e.get_kind_display(), "amount": e.amount, "currency": e.currency,
                      "note": e.note, "created_at": e.created_at,
                      "actor": e.actor.get_username() if e.actor_id else None} for e in case.exposure.order_by("created_at")],
        "occurrences": [],
    })
    ids = case.evaluation.get("facts", {}).get("occurrence_ids") or []
    if ids:
        occs = ObligationOccurrence.objects.filter(workspace_id=case.workspace_id, pk__in=ids).select_related(
            "definition__version__contract__vendor", "site", "asset")
        row["occurrences"] = [occurrence_row(o) for o in occs.order_by("asset__external_id")]
    if case.contract_id and case.contract.current_version_id:
        version = case.contract.current_version
        row["source_refs"] = [ref for ob in version.obligations.all() for ref in ob.source_refs][:6]
    return row


@endpoint(["GET"])
def case_list(request, data, workspace_id):
    rows = cases.visible_cases(request.user, workspace_id).select_related("site", "vendor", "owner")
    tab = request.GET.get("tab", "open")
    now = timezone.now()
    if tab == "open":
        rows = rows.filter(state__in=Case.ACTIVE).exclude(snoozed_until__gt=now)
    elif tab == "mine":
        rows = rows.filter(state__in=Case.ACTIVE, owner=request.user)
    elif tab == "awaiting":
        rows = rows.filter(state__in=("awaiting_vendor", "awaiting_internal"))
    elif tab == "snoozed":
        rows = rows.filter(state__in=Case.ACTIVE, snoozed_until__gt=now)
    elif tab == "closed":
        rows = rows.filter(state__in=cases.CLOSED)
    for key in ("severity", "kind"):
        if value := request.GET.get(key):
            rows = rows.filter(**{f"{key}__in": value.split(",")})
    if site := uuid_param(request, "site_id"):
        rows = rows.filter(site_id=site)
    if q := request.GET.get("q"):
        rows = rows.filter(title__icontains=q)
    from django.db.models import Case as When_, IntegerField, Value, When
    rank = When_(*[When(severity=s, then=Value(i)) for s, i in insights.SEVERITY_RANK.items()], output_field=IntegerField())
    rows = rows.annotate(rank=rank).order_by("rank", "due_at", "number") if tab != "closed" else rows.order_by("-closed_at")
    return paginate(rows, request, insights.case_row)


@endpoint(["GET"])
def case_detail(request, data, workspace_id, pk):
    return case_detail_row(cases.get_case(request.user, workspace_id, pk))


@endpoint(["POST"])
def case_transition(request, data, workspace_id, pk):
    return case_detail_row(cases.transition(request.user, workspace_id, pk, data))


@endpoint(["POST"])
def case_exposure(request, data, workspace_id, pk):
    case = finance.record_exposure(request.user, workspace_id, pk, data.get("kind"), data.get("amount"),
                                   data.get("note", ""), data.get("proof_document_id"))
    return case_detail_row(case)


@endpoint(["POST"])
def case_draft(request, data, workspace_id, pk):
    draft = actions.create_draft(request.user, workspace_id, pk, data.get("contact_id"), use_ai=data.get("use_ai") is True)
    return case_detail_row(draft.case)


@endpoint(["PATCH"])
def draft_edit(request, data, workspace_id, pk):
    draft = actions.edit_draft(request.user, workspace_id, pk, data.get("revision"), data.get("subject", ""), data.get("body", ""))
    return case_detail_row(draft.case)


@endpoint(["POST"])
def draft_approve(request, data, workspace_id, pk):
    draft = actions.approve_draft(request.user, workspace_id, pk, data.get("revision"))
    return case_detail_row(draft.case)


@endpoint(["POST"])
def draft_send(request, data, workspace_id, pk):
    draft = actions.send_draft(request.user, workspace_id, pk, request.headers.get("Idempotency-Key"))
    return case_detail_row(Case.objects.get(pk=draft.case_id))



# ---------------- AI gateway ----------------

def ai_failure(exc):
    return {"ok": False, "code": exc.code, "message": exc.message, "retryable": exc.retryable}


@endpoint(["GET"])
def ai_status(request, data, workspace_id):
    """Customer view: is the AI assistant available. Configuration belongs to OpsSentinel, not customers."""
    require_member(request.user, workspace_id)
    return gateway.status(workspace_id)


@endpoint(["POST"], throttled=True)
def case_explain(request, data, workspace_id, pk):
    case = cases.get_case(request.user, workspace_id, pk)
    cached = case.evaluation.get("explanation")
    if cached and cached.get("digest") == case.evaluation.get("digest") and not data.get("refresh"):
        return {"ok": True, **cached}
    try:
        result, run = intelligence.explain_case(actions.case_facts(case))
    except gateway.GatewayError as exc:
        return ai_failure(exc)
    explanation = {**result, "model": run.model, "digest": case.evaluation.get("digest"),
                   "generated_at": timezone.now().isoformat()}
    Case.objects.filter(pk=case.pk).update(evaluation={**case.evaluation, "explanation": explanation})
    ai_event(workspace_id, request.user, "ai.explained", case, f"AI explained issue #{case.number} in plain language", site=case.site_id)
    return {"ok": True, **explanation}


@endpoint(["POST"], throttled=True)
def document_interpret(request, data, workspace_id, pk):
    doc = visible_documents(request.user, workspace_id).filter(pk=pk).first()
    if doc is None:
        raise Http404
    require(request.user, workspace_id, "evidence.add") if data.get("kind") == "service_report" else \
        require(request.user, workspace_id, "invoice.add")
    pages = [(p.number, p.text) for p in doc.pages.all()]
    if not any(t.strip() for _, t in pages):
        return {"ok": False, "code": "NO_TEXT", "message": "This document has no machine-readable text to interpret."}
    try:
        result, run = intelligence.interpret_document(pages, data.get("kind"), workspace_id, doc)
    except gateway.GatewayError as exc:
        return ai_failure(exc)
    ai_event(workspace_id, request.user, "ai.read_document", doc,
             f"AI read {'the service report' if data.get('kind') == 'service_report' else 'the invoice'} “{doc.title}” and suggested form values")
    return {"ok": True, "model": run.model, "suggestion": result}


@endpoint(["POST"], throttled=True)
def ask(request, data, workspace_id):
    question = str(data.get("question", "")).strip()
    if len(question) < 3:
        raise ValidationError("Ask a question about your contracts, issues or invoices.")
    snapshot = insights.overview(request.user, workspace_id)  # already scoped to the caller's sites
    open_cases = [insights.case_row(c) | {"summary": c.summary[:400]}
                  for c in cases.visible_cases(request.user, workspace_id).filter(state__in=Case.ACTIVE)
                  .select_related("site", "vendor", "owner").order_by("-opened_at")[:40]]
    metrics = snapshot["kpis"]
    coverage = metrics["evidence_coverage"]
    context = {
        "Workspace": snapshot["workspace"]["name"],
        "As of": snapshot["today"],
        "Issues needing attention": metrics["open_cases"],
        "Visits due in the next 7 days without proof": metrics["due_7_days"],
        "Service visit documentation": (
            {"Visits due": coverage["denominator"], "Visits with documentation": coverage["numerator"],
             "Visits confirmed on site": coverage["confirmed"]} if coverage["denominator"]
            else "No visits are due for review yet."
        ),
        "Financial exposure by currency": metrics["exposure"] or "No amounts recorded.",
        "Open issues": open_cases or "No open issues visible.",
        "Upcoming visits and renewals": snapshot["upcoming"] or "No upcoming visits or renewals listed.",
        "Vendor performance": snapshot["vendors"] or "No vendor performance records available.",
        "Contracts": [contract_row(c) for c in contracts.visible_contracts(request.user, workspace_id)
                      .select_related("vendor", "current_version")[:25]] or "No contracts visible.",
    }
    try:
        result, run = intelligence.answer_question(question, context, workspace_id=workspace_id)
    except gateway.GatewayError as exc:
        return ai_failure(exc)
    from foundation.models import Workspace
    ai_event(workspace_id, request.user, "ai.answered", Workspace.objects.get(pk=workspace_id), "AI answered a question about the workspace")
    return {"ok": True, "model": run.model, **result}
