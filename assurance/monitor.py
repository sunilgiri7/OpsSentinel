"""Always-on deterministic monitor (MON-01..04). No LLM is involved in any deadline or calculation.

`run()` is idempotent: replaying it (e.g. after a worker restart, T05) produces the same occurrences
and at most one active case per fingerprint. Scheduled by Celery Beat every minute in deployment,
and runnable on demand via `manage.py run_monitor` or the API.
"""
from collections import defaultdict
from datetime import timedelta

from django.utils import timezone

from activity.service import control, finish_job, record, start_job
from contracts import schedule
from contracts.models import Contract, ObligationOccurrence
from contracts.service import materialize
from foundation.models import Workspace
from . import cases, rules, work_orders
from .models import Case

SKIP_STATES = (ObligationOccurrence.State.CANCELLED, ObligationOccurrence.State.WAIVED)


def run(workspace_id, now=None, actor=None):
    now = now or timezone.now()
    job = start_job(workspace_id, "monitor", now.strftime("%Y%m%dT%H%M%S.%f"))
    if job is None:
        return None
    if control(workspace_id).monitoring_paused:
        return finish_job(job, {"skipped": "monitoring paused by an administrator"})
    try:
        stats = sweep(workspace_id, now)
    except Exception as exc:  # recorded for the activity view; re-raised for the worker's retry policy
        finish_job(job, error=f"{type(exc).__name__}: {exc}")
        raise
    finish_job(job, stats)
    if stats["opened"] or stats["resolved"]:
        record(workspace_id, "monitor.run", Workspace.objects.get(pk=workspace_id),
               f"Automatic check: {stats['opened']} issue{'s' if stats['opened'] != 1 else ''} opened or updated, {stats['resolved']} resolved",
               actor=actor, actor_type="system" if actor is None else "human", **stats)
    return job


def sweep(workspace_id, now):
    stats = {"occurrences_created": 0, "occurrences_updated": 0, "opened": 0, "resolved": 0, "contracts": 0}
    contracts = list(Contract.objects.filter(workspace_id=workspace_id, status=Contract.Status.ACTIVE,
                                             current_version__isnull=False)
                     .select_related("current_version", "vendor"))
    for contract in contracts:
        version = contract.current_version
        local_today = now.astimezone(schedule.ZoneInfo(version.timezone)).date()
        stats["occurrences_created"] += materialize(version, today=local_today)
        stats["contracts"] += 1
        stats["occurrences_updated"] += update_states(contract, now)
        tally(stats, evaluate_pm(contract, version, now))
        tally(stats, evaluate_renewal(contract, version, local_today))
    tally(stats, work_orders.evaluate_workspace(workspace_id, now))
    from . import finance  # invoices are re-checked too: contract approvals and passed deadlines change their results
    before = Case.objects.filter(workspace_id=workspace_id, kind="invoice", state__in=Case.ACTIVE).count()
    stats["opened"] += finance.reevaluate_open(workspace_id)
    stats["resolved"] += max(0, before - Case.objects.filter(workspace_id=workspace_id, kind="invoice", state__in=Case.ACTIVE).count())
    return stats


def tally(stats, pair):
    stats["opened"] += pair[0]
    stats["resolved"] += pair[1]


def update_states(contract, now):
    """Deadline states for every visit of the contract, including visits scheduled by earlier versions."""
    changed = 0
    occurrences = (ObligationOccurrence.objects.filter(definition__version__contract=contract)
                   .exclude(state__in=SKIP_STATES).select_related("definition__version"))
    for occ in occurrences:
        start_at = schedule.end_of_local_day(occ.window_start - timedelta(days=1), occ.definition.version.timezone)
        state = rules.occurrence_state(now=now, window_start_at=start_at, grace_until=occ.grace_until,
                                       evidence_state=occ.evidence_state)
        if state != occ.state:
            occ.state, occ.evaluated_at = state, now
            occ.save(update_fields=["state", "evaluated_at", "updated_at"])
            changed += 1
    return changed


def evaluate_pm(contract, version, now):
    opened = resolved = 0
    groups = defaultdict(list)
    for occ in (ObligationOccurrence.objects.filter(definition__version__contract=contract, grace_until__lte=now)
                .exclude(state__in=SKIP_STATES).select_related("asset", "definition", "site").order_by("-definition__version__number")):
        groups[(occ.definition.key, occ.period_key, occ.site)].append(occ)  # same requirement across versions = one group
    for (_key, period, site), items in groups.items():
        definition = items[0].definition
        items.sort(key=lambda o: (o.asset.external_id or o.asset.name) if o.asset else "")
        fingerprint = f"pm|{contract.pk}|{definition.key}|{period}|{site.pk if site else '-'}"
        result = rules.pm_group(
            title=definition.title, period=period, now=now, grace_until=max(o.grace_until for o in items),
            items=[{"asset": o.asset.external_id or o.asset.name if o.asset else "contract", "evidence": o.evidence_state}
                   for o in items],
            confirmation_required=bool(definition.proof.get("site_confirmation_required")))
        if result.actionable:
            missing = len(result.facts["missing"])
            severity = ("low" if result.outcome == "pending_confirmation"
                        else "high" if missing * 4 >= len(items) or (now - items[0].grace_until).days > 14 else "medium")
            result.facts["occurrence_ids"] = [str(o.pk) for o in items if o.evidence_state != "confirmed"][:50]
            result.facts["site"] = site.name if site else None
            _, changed = cases.upsert(
                contract.workspace_id, fingerprint, result, site=site, vendor=contract.vendor, contract=contract,
                severity=severity, kind="evidence", due_at=items[0].grace_until,
                next_action="Confirm on site" if result.outcome == "pending_confirmation"
                else "Request the missing service reports from the vendor")
            opened += changed
        elif cases.resolve_by_rule(contract.workspace_id, fingerprint,
                                   f"All {len(items)} assets now have accepted evidence for {period}."):
            resolved += 1
    return opened, resolved


def evaluate_renewal(contract, version, today):
    """One renewal issue per contract (not per version). It closes when the current terms no longer need attention."""
    result = rules.renewal(term_end=version.effective_end, notice_days=version.notice_days, today=today,
                           contract_label=contract.reference)
    fingerprint = f"renewal|{contract.pk}"
    resolved = 0
    for stale in (Case.objects.filter(workspace_id=contract.workspace_id, kind="renewal", contract=contract, state__in=Case.ACTIVE)
                  .exclude(fingerprint=fingerprint)):  # issues opened for an earlier version of the same contract
        resolved += bool(cases.resolve_by_rule(contract.workspace_id, stale.fingerprint,
                                               "Replaced by the contract's current renewal terms."))
    if not result.actionable:
        resolved += bool(cases.resolve_by_rule(contract.workspace_id, fingerprint,
                                               "The current contract terms no longer need a renewal decision yet."))
        return 0, resolved
    days_left = result.facts.get("days_left")
    severity = "low" if days_left is None else "high" if days_left <= 14 else "medium" if days_left <= 30 else "low"
    _, changed = cases.upsert(contract.workspace_id, fingerprint, result, vendor=contract.vendor, contract=contract,
                              kind="renewal", severity=severity, next_action="Prepare the renewal decision pack")
    return changed, resolved


def run_all(now=None):
    for workspace_id in Workspace.objects.values_list("pk", flat=True):
        run(workspace_id, now)
