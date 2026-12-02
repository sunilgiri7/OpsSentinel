"""Overview, vendor performance and search (REP-01..03). Every number has a definition and denominator."""
import re
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Q
from django.utils import timezone

from activity.models import DomainEvent, JobRun
from activity.service import control
from contracts.models import ObligationOccurrence
from contracts.service import renewal_info, visible_contracts
from foundation.access import directory_records
from foundation.capabilities import ALL, filter_sites, site_scope
from foundation.models import Asset, Site, Vendor, Workspace
from . import cases as case_store
from . import work_orders as orders
from .evidence import visible_records
from .finance import ledger_for, visible_invoices
from .models import Case, WorkOrder

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
CLOSED_OCC = ("cancelled", "waived")


def visible_occurrences(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    return filter_sites(ObligationOccurrence.objects.filter(workspace_id=workspace_id), scope)


def visible_events(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    rows = DomainEvent.objects.filter(workspace_id=workspace_id)
    return rows if scope == ALL else rows.filter(site_id__in=scope)


def case_row(case):
    return {
        "id": case.pk, "number": case.number, "title": case.title, "kind": case.kind, "rule_id": case.rule_id,
        "severity": case.severity, "state": case.state, "state_label": case.get_state_display(),
        "site": case.site.name if case.site_id else None, "vendor": case.vendor.name if case.vendor_id else None,
        "amount": case.amount, "currency": case.currency or None, "owner": case.owner.get_username() if case.owner_id else None,
        "opened_at": case.opened_at, "due_at": case.due_at, "snoozed_until": case.snoozed_until,
        "next_action": case.next_action, "revision": case.revision,
    }


OLD_WORDING = [
    (re.compile(r"^Version (\d+) approved; (\d+) obligation occurrence\(s\) scheduled$"), r"Version \1 approved. \2 service visits scheduled."),
    (re.compile(r"^Extracted (\d+) candidate terms from \d+ document\(s\) for review.*$"), r"Read the contract and suggested \1 terms for review"),
    (re.compile(r"^Monitoring sweep: (\d+) case\(s\) opened or updated, (\d+) resolved$"), r"Automatic check: \1 issues opened or updated, \2 resolved"),
    (re.compile(r"^Case #(\d+) (opened|resolved)"), r"Issue #\1 \2"),
    (re.compile(r"^Case #(\d+) → (.+)$"), r"Issue #\1: \2"),
    (re.compile(r"^Obligation '(.+)' saved to draft$"), r"Requirement “\1” saved to the draft"),
    (re.compile(r"^Amendment draft v(\d+) started$"), r"Amendment started (version \1)"),
    (re.compile(r"^Coverage set to (\d+) asset\(s\)$"), r"Covered equipment set to \1 items"),
    (re.compile(r"^Service evidence from (.+) covering (\d+) asset reference\(s\)$"), r"Service report from \1 covering \2 units"),
    (re.compile(r"^Follow-up for case #"), "Follow-up for issue #"),
]


def plain(summary):
    for pattern, replacement in OLD_WORDING:
        if pattern.search(summary):
            return pattern.sub(replacement, summary)
    return summary


def event_row(event):
    return {"id": event.pk, "kind": event.kind, "actor_type": event.actor_type,
            "actor": event.actor.get_username() if event.actor_id else None, "summary": plain(event.summary),
            "subject_type": event.subject_type, "subject_id": event.subject_id, "occurred_at": event.occurred_at,
            "details": event.details}


def overview(user, workspace_id, now=None):
    now = now or timezone.now()
    workspace = Workspace.objects.get(pk=workspace_id)
    today = timezone.localtime(now, timezone=ZoneInfo(workspace.timezone)).date()
    all_cases = case_store.visible_cases(user, workspace_id).select_related("site", "vendor", "owner")
    active = all_cases.filter(state__in=Case.ACTIVE)
    snoozed = active.filter(snoozed_until__gt=now)
    awake = active.exclude(snoozed_until__gt=now)
    occurrences = visible_occurrences(user, workspace_id).exclude(state__in=CLOSED_OCC)
    due_soon = occurrences.filter(due_date__gte=today, due_date__lte=today + timedelta(days=7),
                                  evidence_state__in=("missing", "conflicting"))
    eligible = occurrences.filter(grace_until__lte=now)
    documented = eligible.filter(evidence_state__in=("matched", "confirmed")).count()
    confirmed = eligible.filter(evidence_state="confirmed").count()
    queue = sorted(awake, key=lambda c: (SEVERITY_RANK[c.severity], c.due_at or c.opened_at))[:8]

    upcoming = defaultdict(lambda: {"count": 0, "documented": 0})
    for occ in (occurrences.filter(due_date__gte=today, due_date__lte=today + timedelta(days=45))
                .select_related("definition__version__contract__vendor", "site")):
        key = (occ.due_date, occ.definition.title, occ.site.name if occ.site_id else "All sites",
               occ.definition.version.contract.vendor.name, occ.definition.version.contract_id)
        upcoming[key]["count"] += 1
        upcoming[key]["documented"] += occ.evidence_state in ("matched", "confirmed")
    upcoming_rows = [{"date": k[0], "title": k[1], "site": k[2], "vendor": k[3], "contract_id": k[4], "kind": "obligation",
                      **v} for k, v in sorted(upcoming.items())][:10]
    contracts = visible_contracts(user, workspace_id).filter(status="active").select_related("current_version", "vendor")
    for contract in contracts:
        info = renewal_info(contract.current_version, today)
        if info["notice_deadline"] and 0 <= info["days_left"] <= 120:
            upcoming_rows.append({"date": info["notice_deadline"], "title": f"Renewal notice — {contract.reference}",
                                  "site": None, "vendor": contract.vendor.name, "contract_id": contract.pk,
                                  "kind": "renewal", "count": 1, "documented": 0})
    upcoming_rows.sort(key=lambda r: r["date"])

    last_run = JobRun.objects.filter(workspace_id=workspace_id, handler="monitor").order_by("-created_at").first()
    last_evidence = visible_records(user, workspace_id).order_by("-received_at").values_list("received_at", flat=True).first()
    ctl = control(workspace_id)
    scope = site_scope(user, workspace_id, "view")
    return {
        "as_of": now, "today": today, "workspace": {"name": workspace.name, "currency": workspace.currency,
                                                     "timezone": workspace.timezone},
        "kpis": {
            "open_cases": {"value": awake.count(), "snoozed": snoozed.count(),
                           "by_severity": dict(awake.values_list("severity").annotate(n=Count("pk")).values_list("severity", "n")),
                           "definition": "Issues that still need action. Resolved, waived, dismissed and snoozed issues are not counted."},
            "due_7_days": {"value": due_soon.count(),
                           "definition": "Service visits due in the next 7 days where we have not yet received proof."},
            "evidence_coverage": {"numerator": documented, "confirmed": confirmed, "denominator": eligible.count(),
                                  "definition": "Of all service visits that are now due, how many have a vendor report or an on-site confirmation."},
            "exposure": {k: {kk: (str(vv) if kk != "unknown" else vv) for kk, vv in v.items()}
                         for k, v in ledger_for(all_cases).items()},
        },
        "queue": [case_row(c) for c in queue],
        "upcoming": upcoming_rows[:12],
        "activity": [event_row(e) for e in visible_events(user, workspace_id).select_related("actor").order_by("-occurred_at")[:12]],
        "vendors": vendor_performance(user, workspace_id, now),
        "work_orders": work_order_summary(user, workspace_id),
        "agent": {
            "last_run_at": last_run.finished_at if last_run else None,
            "last_run_status": last_run.status if last_run else None,
            "last_run_result": last_run.result if last_run else None,
            "monitoring_paused": ctl.monitoring_paused, "outbound_paused": ctl.outbound_paused,
            "contracts_monitored": contracts.count(), "last_evidence_at": last_evidence,
        },
        "setup": {
            "sites": directory_records(Site, user=user, workspace_id=workspace_id).count(),
            "vendors": Vendor.objects.filter(workspace_id=workspace_id, archived_at__isnull=True).count() if scope == ALL else None,
            "assets": directory_records(Asset, user=user, workspace_id=workspace_id).count(),
            "contracts": visible_contracts(user, workspace_id).count(),
            "active_contracts": contracts.count(),
            "evidence": visible_records(user, workspace_id).count(),
            "invoices": visible_invoices(user, workspace_id).count(),
        },
    }


def work_order_summary(user, workspace_id):
    """What needs a person on work orders: late or unclear responses, and work waiting to be verified."""
    S = WorkOrder.Status
    live = orders.visible(user, workspace_id).filter(status__in=orders.LIVE).annotate(
        open_issues=Count("case", filter=Q(case__state__in=Case.ACTIVE), distinct=True),
        late=Count("case", filter=Q(case__state__in=Case.ACTIVE, case__kind="sla", case__severity="high"), distinct=True))
    attention = live.filter(Q(open_issues__gt=0) | Q(status=S.AWAITING_VERIFICATION))
    top = attention.select_related("site", "vendor").order_by("-late", "-open_issues", "reported_at")[:4]
    return {"open": live.count(), "late": live.filter(late__gt=0).count(),
            "awaiting_verification": live.filter(status=S.AWAITING_VERIFICATION).count(), "attention": attention.count(),
            "items": [{"id": o.pk, "reference": o.reference, "site": o.site.name, "vendor": o.vendor.name,
                       "status_label": o.get_status_display(), "late": bool(o.late),
                       "next_step": orders.next_step(o, {"breach"} if o.late else set(), o.open_issues)} for o in top]}


def vendor_performance(user, workspace_id, now):
    occurrences = visible_occurrences(user, workspace_id).exclude(state__in=CLOSED_OCC).filter(grace_until__lte=now)
    rows = (occurrences.values("definition__version__contract__vendor_id", "definition__version__contract__vendor__name")
            .annotate(eligible=Count("pk"),
                      documented=Count("pk", filter=Q(evidence_state__in=("matched", "confirmed"))),
                      confirmed=Count("pk", filter=Q(evidence_state="confirmed"))))
    # A cancelled work order was not real work, so it never counts for or against a vendor.
    cases = case_store.visible_cases(user, workspace_id).exclude(work_order__status=WorkOrder.Status.CANCELLED)
    result = []
    for row in rows:
        vendor_id = row["definition__version__contract__vendor_id"]
        vc = cases.filter(vendor_id=vendor_id)
        result.append({
            "vendor_id": vendor_id, "vendor": row["definition__version__contract__vendor__name"],
            "eligible": row["eligible"], "documented": row["documented"], "confirmed": row["confirmed"],
            "sla_breaches": vc.filter(rule_id="R-SLA-01", evaluation__outcome="breach").count(),
            "sla_events": vc.filter(rule_id="R-SLA-01").count(),
            "open_cases": vc.filter(state__in=Case.ACTIVE).count(),
        })
    return sorted(result, key=lambda r: r["vendor"])


def search(user, workspace_id, query):
    query = query.strip()[:80]
    if len(query) < 2:
        return {"results": []}
    out = []
    for asset in directory_records(Asset, user=user, workspace_id=workspace_id).filter(
            Q(name__icontains=query) | Q(external_id__icontains=query) | Q(serial__icontains=query)).select_related("site")[:5]:
        out.append({"type": "asset", "id": asset.pk, "title": f"{asset.external_id or ''} {asset.name}".strip(),
                    "subtitle": asset.site.name, "href": f"/directory?tab=assets&q={asset.external_id or asset.name}"})
    for contract in visible_contracts(user, workspace_id).filter(
            Q(reference__icontains=query) | Q(title__icontains=query) | Q(vendor__name__icontains=query)).select_related("vendor")[:5]:
        out.append({"type": "contract", "id": contract.pk, "title": f"{contract.reference} · {contract.title}",
                    "subtitle": contract.vendor.name, "href": f"/contracts/{contract.pk}"})
    case_q = Q(title__icontains=query)
    if query.lstrip("#").isdigit():
        case_q |= Q(number=int(query.lstrip("#")))
    for case in case_store.visible_cases(user, workspace_id).filter(case_q).order_by("-opened_at")[:5]:
        out.append({"type": "case", "id": case.pk, "title": f"#{case.number} {case.title}",
                    "subtitle": case.get_state_display(), "href": f"/issues?id={case.pk}"})
    for invoice in visible_invoices(user, workspace_id).filter(
            Q(number__icontains=query) | Q(vendor__name__icontains=query)).select_related("vendor")[:5]:
        out.append({"type": "invoice", "id": invoice.pk, "title": f"Invoice {invoice.number}",
                    "subtitle": invoice.vendor.name, "href": f"/invoices/{invoice.pk}"})
    if site_scope(user, workspace_id, "view") == ALL:
        for vendor in Vendor.objects.filter(workspace_id=workspace_id, archived_at__isnull=True, name__icontains=query)[:5]:
            out.append({"type": "vendor", "id": vendor.pk, "title": vendor.name, "subtitle": "Vendor",
                        "href": f"/directory?tab=vendors&q={vendor.name}"})
    return {"results": out}

