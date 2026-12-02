"""Scoped breakdown records and the shared contract response check."""
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from activity.service import control, record
from contracts.models import ContractVersion, ObligationDefinition
from foundation.capabilities import filter_sites, require, site_scope
from foundation.models import Asset, Site, Vendor, Workspace
from foundation.registry import Conflict
from . import cases, rules
from .models import Case, InvoiceLine, WorkOrder

MILESTONES = ("reported_at", "acknowledged_at", "arrived_at", "restored_at")
LIVE = (WorkOrder.Status.OPEN, WorkOrder.Status.IN_PROGRESS, WorkOrder.Status.AWAITING_VERIFICATION)
EVENTS = {"verify": "work_order.verified", "cancel": "work_order.cancelled", "reopen": "work_order.reopened"}
LOCKED = (WorkOrder.Status.VERIFIED, WorkOrder.Status.CANCELLED)


def match(workspace_id, vendor_id, reference):
    """The one work order a vendor reference names, or None. Never guess between several."""
    reference = (reference or "").strip()
    if not reference:
        return None
    found = list(WorkOrder.objects.filter(workspace_id=workspace_id, vendor_id=vendor_id, reference__iexact=reference)[:2])
    return found[0] if len(found) == 1 else None


def link_invoice_lines(order):
    """Invoice lines that quoted this reference before the work order was logged now point at it."""
    InvoiceLine.objects.filter(invoice__workspace_id=order.workspace_id, invoice__vendor_id=order.vendor_id,
                               work_order__isnull=True, work_order_ref__iexact=order.reference).update(work_order=order)


def derive_status(order):
    """Status of a live work order follows its recorded milestones. Verified and cancelled are set by people."""
    if order.restored_at:
        return WorkOrder.Status.AWAITING_VERIFICATION
    if order.arrived_at or order.acknowledged_at:
        return WorkOrder.Status.IN_PROGRESS
    return WorkOrder.Status.OPEN


def next_step(order, outcomes, open_issues):
    S = WorkOrder.Status
    if order.status == S.CANCELLED:
        return "Cancelled"
    if order.status == S.VERIFIED:
        return "Verified"
    if "breach" in outcomes:
        return "Review the late response"
    if open_issues:
        return "Resolve the open issue"
    if order.status == S.AWAITING_VERIFICATION:
        return "Confirm the work is complete"
    if not order.reported_at:
        return "Add the reported time"
    if not order.acknowledged_at and not order.arrived_at:
        return "Waiting for the vendor to respond"
    if not order.arrived_at:
        return "Waiting for the vendor to arrive"
    return "Waiting for service to be restored"


def visible(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    return filter_sites(WorkOrder.objects.filter(workspace_id=workspace_id), scope)


def get(user, workspace_id, pk, *, lock=False):
    rows = visible(user, workspace_id)
    if lock:
        rows = rows.select_for_update()
    order = rows.filter(pk=pk).first()
    if order is None:
        raise Http404
    return order


def identifier(value, label):
    try:
        return UUID(str(value))
    except ValueError as exc:
        raise ValidationError(f"Choose a valid {label}.") from exc


def stamp(value, label):
    if value in ("", None):
        return None
    try:
        result = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Enter a valid {label}.") from exc
    if timezone.is_naive(result):
        raise ValidationError("Timestamps need an explicit UTC offset.")
    return result


@transaction.atomic
def save(user, workspace_id, data, pk=None):
    site_scope(user, workspace_id, "evidence.add")
    # Match the lock order used by the monitor and issue services.
    Workspace.objects.select_for_update().get(pk=workspace_id)
    order = get(user, workspace_id, pk, lock=True) if pk else WorkOrder(workspace_id=workspace_id)
    before = {}
    if pk:
        require(user, workspace_id, "evidence.add", [order.site_id])
        if data.get("revision") != order.updated_at.isoformat():
            raise Conflict("This work order changed. Reload it before saving.")
        if any(key in data for key in ("vendor_id", "site_id", "reference")):
            raise ValidationError("Site, vendor and reference are fixed after the work order is logged.")
        if order.status in LOCKED:
            raise ValidationError(f"This work order is {order.get_status_display().lower()}. Reopen it to make changes.")
        before = audit_values(order)
    else:
        order.site_id = identifier(data.get("site_id"), "site")
        order.vendor_id = identifier(data.get("vendor_id"), "vendor")
        require(user, workspace_id, "evidence.add", [order.site_id])
        if not Site.objects.filter(workspace_id=workspace_id, pk=order.site_id).exists():
            raise ValidationError("Choose a site in this workspace.")
        if not Vendor.objects.filter(workspace_id=workspace_id, pk=order.vendor_id).exists():
            raise ValidationError("Choose a vendor in this workspace.")
        order.reference = str(data.get("reference") or "").strip()
        if not order.reference or len(order.reference) > 80:
            raise ValidationError("Enter a work-order reference of up to 80 characters.")
    if "asset_id" in data:
        order.asset_id = identifier(data["asset_id"], "equipment record") if data["asset_id"] else None
        if order.asset_id and not Asset.objects.filter(
            workspace_id=workspace_id, site_id=order.site_id, pk=order.asset_id
        ).exists():
            raise ValidationError("Choose equipment at the selected site.")
    if "priority" in data:
        if data["priority"] not in WorkOrder.Priority.values:
            raise ValidationError("Choose a valid priority.")
        order.priority = data["priority"]
    if "description" in data:
        order.description = str(data["description"] or "").strip()
        if len(order.description) > 300:
            raise ValidationError("Use 300 characters or fewer for the description.")
    for key in MILESTONES:
        if key in data:
            setattr(order, key, stamp(data[key], key.replace("_", " ")))
    if not pk or any(key in data for key in MILESTONES):
        following = [getattr(order, key) for key in MILESTONES[1:]]
        if order.reported_at and any(value and value < order.reported_at for value in following):
            raise ValidationError("Vendor response times must be on or after the reported time.")
        if order.arrived_at and order.restored_at and order.restored_at < order.arrived_at:
            raise ValidationError("Restoration cannot be before arrival.")
    order.status = derive_status(order)
    try:
        with transaction.atomic():
            order.save(force_insert=not bool(pk))
    except IntegrityError as exc:
        if not pk and WorkOrder.objects.filter(
            workspace_id=workspace_id, vendor_id=order.vendor_id, reference=order.reference
        ).exists():
            raise Conflict("A work order already uses this vendor reference.") from exc
        raise
    if not pk:
        link_invoice_lines(order)
    after = audit_values(order)
    if before != after:
        record(workspace_id, "work_order.updated" if pk else "work_order.logged", order,
               f"Work order {order.reference} {'updated' if pk else 'logged'}", actor=user, site=order.site_id,
               changes={key: {"before": before.get(key), "after": value}
                        for key, value in after.items() if before.get(key) != value})
    if not control(workspace_id).monitoring_paused:
        evaluate(order, timezone.now())
    return order


def audit_values(order):
    return {
        "description": order.description, "priority": order.priority, "status": order.status, "equipment": str(order.asset_id) if order.asset_id else None,
        **{key: value.isoformat() if (value := getattr(order, key)) else None for key in MILESTONES},
    }


def matching_checks(order, now):
    """Return a matching state and every applicable check from one approved contract."""
    versions = ContractVersion.objects.filter(
        workspace_id=order.workspace_id, contract__workspace_id=order.workspace_id,
        contract__vendor_id=order.vendor_id,
        status__in=(ContractVersion.Status.APPROVED, ContractVersion.Status.SUPERSEDED),
    ).select_related("contract").prefetch_related("coverage", "obligations").order_by("contract_id", "-number")
    zone = ZoneInfo(order.site.timezone)
    reported = order.reported_at.astimezone(zone).date() if order.reported_at else None
    selected = {}
    for version in versions:
        if reported is None:
            if version.contract.current_version_id != version.pk:
                continue
        elif ((version.effective_start and reported < version.effective_start)
              or (version.effective_end and reported > version.effective_end)
              or (version.number > 1 and version.approved_at and order.reported_at < version.approved_at)):
            continue
        selected.setdefault(version.contract_id, version)

    matches = []
    for version in selected.values():
        coverage = [row for row in version.coverage.all()
                    if row.site_id == order.site_id
                    and (reported is None or (not row.effective_from or row.effective_from <= reported)
                         and (not row.effective_to or reported <= row.effective_to))]
        definitions = [
            definition for definition in version.obligations.all()
            if definition.kind == ObligationDefinition.Kind.BREAKDOWN
            and coverage
            and (definition.scope_kind != "asset" or (
                order.asset_id and any(row.asset_id == order.asset_id for row in coverage)))
        ]
        if definitions:
            matches.append(definitions)
    if len(matches) != 1:
        return ("ambiguous" if matches else "no_term"), []

    checks = []
    for definition in matches[0]:
        end_event = definition.sla.get("end_event", "arrived")
        result = rules.sla(hours=definition.sla["hours"], end_event=end_event,
                           reported_at=order.reported_at, end_at=getattr(order, f"{end_event}_at"), now=now)
        result.facts.update(work_order=order.reference, contract_version=definition.version.number)
        checks.append((definition, result))
    return "matched", checks


@transaction.atomic
def transition(user, workspace_id, pk, action, data):
    """Verify, cancel or reopen a work order. None of these rewrite recorded times or past response results."""
    Workspace.objects.select_for_update().get(pk=workspace_id)
    order = get(user, workspace_id, pk, lock=True)
    if data.get("revision") != order.updated_at.isoformat():
        raise Conflict("This work order changed. Reload it before saving.")
    note = str(data.get("note") or "").strip()
    if len(note) > 300:
        raise ValidationError("Use 300 characters or fewer for the note.")
    S = WorkOrder.Status
    before = order.status
    if action == "verify":
        require(user, workspace_id, "evidence.confirm", [order.site_id])
        if order.status != S.AWAITING_VERIFICATION:
            raise ValidationError("Only a work order that is awaiting verification can be verified.")
        order.status, order.verified_at, order.verified_by, order.status_note = S.VERIFIED, timezone.now(), user, note
        summary = f"Work order {order.reference} verified"
    elif action == "cancel":
        require(user, workspace_id, "evidence.add", [order.site_id])
        if order.status not in LIVE:
            raise ValidationError("This work order is already closed.")
        if not note:
            raise ValidationError("Say why this work order is being cancelled.")
        order.status, order.status_note = S.CANCELLED, note
        summary = f"Work order {order.reference} cancelled"
    elif action == "reopen":
        require(user, workspace_id, "evidence.add", [order.site_id])
        if order.status not in LOCKED:
            raise ValidationError("Only a verified or cancelled work order can be reopened.")
        order.verified_at = order.verified_by = None
        order.status_note = ""
        order.status = derive_status(order)
        summary = f"Work order {order.reference} reopened"
    else:
        raise Http404
    order.save()
    record(workspace_id, EVENTS[action], order, summary,
           actor=user, site=order.site_id,
           changes={"status": {"before": before, "after": order.status}, **({"note": {"before": None, "after": note}} if note else {})})
    if not control(workspace_id).monitoring_paused:
        evaluate(order, timezone.now())
    return order


def evaluate(order, now):
    if order.status == WorkOrder.Status.CANCELLED:
        # A cancelled work order was not real work: its automatic response issues close.
        resolved = 0
        for fingerprint in Case.objects.filter(workspace_id=order.workspace_id, work_order=order, kind="sla",
                                               state__in=Case.ACTIVE).values_list("fingerprint", flat=True):
            resolved += bool(cases.resolve_by_rule(order.workspace_id, fingerprint, "This work order was cancelled.", outcome="unknown"))
        return 0, resolved
    match, checks = matching_checks(order, now)
    opened = resolved = 0
    fingerprints = set()
    for definition, result in checks:
        # Preserve the existing fingerprint for this requirement across contract amendments.
        fingerprint = f"sla|{order.pk}|{definition.key}"
        fingerprints.add(fingerprint)
        active = Case.objects.filter(workspace_id=order.workspace_id, work_order=order, fingerprint=fingerprint,
                                     state__in=Case.ACTIVE)
        if active.exclude(contract_id=definition.version.contract_id).exists():
            resolved += bool(cases.resolve_by_rule(order.workspace_id, fingerprint, "The applicable contract changed.", outcome="unknown"))
        if result.actionable:
            _, changed = cases.upsert(
                order.workspace_id, fingerprint, result, site=order.site, vendor=order.vendor,
                contract=definition.version.contract, work_order=order, kind="sla",
                severity="high" if result.outcome == "breach" else "medium", due_at=result.facts.get("deadline"),
                next_action="Review the late response with the vendor" if result.outcome == "breach"
                else "Confirm the missing response time with the vendor")
            opened += changed
        elif cases.resolve_by_rule(order.workspace_id, fingerprint, "The response check no longer needs attention."):
            resolved += 1

    stale = Case.objects.filter(workspace_id=order.workspace_id, work_order=order, kind="sla",
                                state__in=Case.ACTIVE).exclude(fingerprint__in=fingerprints)
    for fingerprint in stale.values_list("fingerprint", flat=True):
        reason = ("Multiple contracts match. Review the applicable contract." if match == "ambiguous"
                  else "This response requirement no longer applies to the reported work.")
        resolved += bool(cases.resolve_by_rule(order.workspace_id, fingerprint, reason, outcome="unknown"))
    return opened, resolved


def evaluate_workspace(workspace_id, now):
    opened = resolved = 0
    order_ids = WorkOrder.objects.filter(workspace_id=workspace_id).values_list("pk", flat=True)
    for pk in order_ids.iterator():
        with transaction.atomic():
            Workspace.objects.select_for_update().get(pk=workspace_id)
            order = WorkOrder.objects.filter(workspace_id=workspace_id, pk=pk).first()
            if order:
                added, closed = evaluate(order, now)
                opened += added
                resolved += closed
    return opened, resolved
