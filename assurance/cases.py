"""Case store and lifecycle (CAS-01..05). One active case per fingerprint; full append-only timeline."""
import hashlib
import json
from datetime import datetime

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Max
from django.http import Http404
from django.utils import timezone

from activity.service import record
from foundation.capabilities import can, filter_sites, require, site_scope
from foundation.models import Membership, Workspace
from foundation.registry import Conflict
from .models import Case, CaseEvent, ExposureEntry

ACTIVE = Case.ACTIVE
CLOSED = ("resolved_verified", "waived", "false_positive")


def digest(value):
    return hashlib.sha256(json.dumps(value, cls=DjangoJSONEncoder, sort_keys=True).encode()).hexdigest()[:16]


def visible_cases(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    return filter_sites(Case.objects.filter(workspace_id=workspace_id), scope)


def get_case(user, workspace_id, pk):
    case = visible_cases(user, workspace_id).filter(pk=pk).first()
    if case is None:
        raise Http404
    return case


def event(case, kind, message, *, actor=None, actor_type="human", **details):
    CaseEvent.objects.create(case=case, kind=kind, message=message, actor=actor,
                             actor_type=actor_type if actor is None else "human", details=details)


def upsert(workspace_id, fingerprint, result, *, site=None, vendor=None, contract=None, invoice=None,
           invoice_line=None, work_order=None, severity="medium", kind="", next_action="", due_at=None,
           currency="", exposure_group=None):
    """Create or refresh the active case for a deterministic finding. Never duplicates (T05)."""
    evaluation = {"rule": result.rule, "rule_version": 1, "outcome": result.outcome, "reasons": result.reasons,
                  "facts": json.loads(json.dumps(result.facts, cls=DjangoJSONEncoder)),
                  "evaluated_at": timezone.now().isoformat()}
    evaluation["digest"] = digest({**{k: evaluation[k] for k in ("rule", "outcome", "reasons", "facts")}, "title": result.title})
    with transaction.atomic():
        Workspace.objects.select_for_update().filter(pk=workspace_id).first()
        case = Case.objects.select_for_update().filter(
            workspace_id=workspace_id, fingerprint=fingerprint, state__in=ACTIVE).first()
        if case is None:
            # A person already resolved, waived or dismissed this exact finding: re-checks must not reopen it.
            # A new case opens only when the underlying facts change (different digest).
            decided = Case.objects.filter(workspace_id=workspace_id, fingerprint=fingerprint).exclude(
                state__in=ACTIVE).order_by("-closed_at").first()
            if decided and decided.evaluation.get("digest") == evaluation["digest"]:
                return decided, False
        if case:
            if case.evaluation.get("digest") == evaluation["digest"]:
                return case, False
            case.rule_id, case.title, case.severity, case.kind = result.rule, result.title[:200], severity, kind
            case.summary, case.evaluation, case.amount = "\n".join(result.reasons), evaluation, result.amount
            case.revision += 1
            case.save()
            event(case, "re_evaluated", f"Updated after a re-check: {result.title}", actor_type="rule",
                  reasons=result.reasons)
        else:
            number = (Case.objects.filter(workspace_id=workspace_id).aggregate(n=Max("number"))["n"] or 0) + 1
            case = Case.objects.create(
                workspace_id=workspace_id, number=number, fingerprint=fingerprint, rule_id=result.rule,
                kind=kind, title=result.title[:200], summary="\n".join(result.reasons), severity=severity,
                site=site, vendor=vendor, contract=contract, invoice=invoice, invoice_line=invoice_line,
                work_order=work_order, due_at=due_at, amount=result.amount, currency=currency,
                evaluation=evaluation, next_action=next_action, opened_at=timezone.now())
            event(case, "opened", "Opened automatically", actor_type="rule", reasons=result.reasons)
            record(workspace_id, "case.opened", case, f"Issue #{number} opened: {case.title}",
                   actor_type="rule", site=site, rule=result.rule, severity=severity)
        if result.amount is not None and exposure_group:
            latest = case.exposure.filter(kind=ExposureEntry.Kind.ESTIMATE, group_key=exposure_group).order_by("-created_at").first()
            if latest is None or latest.amount != result.amount:
                ExposureEntry.objects.create(workspace_id=workspace_id, case=case, invoice_line=invoice_line,
                                             group_key=exposure_group, kind=ExposureEntry.Kind.ESTIMATE,
                                             amount=result.amount, currency=currency, note=f"Estimate from {result.rule}")
        return case, True


def resolve_by_rule(workspace_id, fingerprint, message, *, outcome="pass"):
    """Close an issue when its deterministic finding passes or no longer applies."""
    with transaction.atomic():
        case = Case.objects.select_for_update().filter(
            workspace_id=workspace_id, fingerprint=fingerprint, state__in=ACTIVE).first()
        if case is None:
            return None
        case.state, case.closed_at = Case.State.RESOLVED, timezone.now()
        # digest cleared: if the same problem returns later, a new case must open (only human decisions are sticky)
        case.evaluation = {**case.evaluation, "outcome": outcome, "digest": None, "evaluated_at": timezone.now().isoformat()}
        case.next_action = ""
        case.revision += 1
        case.save()
        event(case, "resolved", message, actor_type="rule")
        record(workspace_id, "case.resolved", case, f"Issue #{case.number} resolved: {message}",
               actor_type="rule", site=case.site_id)
        return case


TRANSITIONS = {
    "investigate": ("investigating", ACTIVE),
    "await_vendor": ("awaiting_vendor", ACTIVE),
    "await_internal": ("awaiting_internal", ACTIVE),
    "dispute": ("disputed", ACTIVE),
    "resolve": ("resolved_verified", ACTIVE),
    "waive": ("waived", ACTIVE),
    "false_positive": ("false_positive", ACTIVE),
    "reopen": ("open", CLOSED),
}
NEEDS_REASON = {"dispute", "resolve", "waive", "false_positive", "reopen", "snooze"}


def authorize_case(user, case):
    sites = [case.site_id]
    if case.invoice_id and can(user, case.workspace_id, "finance.review", sites):
        return
    require(user, case.workspace_id, "case.manage", sites)


@transaction.atomic
def transition(user, workspace_id, pk, data):
    case = get_case(user, workspace_id, pk)
    case = Case.objects.select_for_update().get(pk=case.pk)
    authorize_case(user, case)
    if str(data.get("revision")) != str(case.revision):
        raise Conflict("This case changed. Reload to see the latest state.")
    action = data.get("action")
    reason = str(data.get("reason", "")).strip()[:1000]
    if action in NEEDS_REASON and not reason:
        raise ValidationError("Record a reason for this decision.")
    if action == "comment":
        if not reason:
            raise ValidationError("Write a comment.")
        event(case, "comment", reason, actor=user)
    elif action == "assign":
        owner_id = data.get("owner_id")
        owner = get_user_model().objects.filter(pk=owner_id).first() if owner_id else None
        if owner_id and (owner is None or not Membership.objects.filter(
                workspace_id=workspace_id, user=owner, active=True).exists()):
            raise ValidationError("Assign an active member of this workspace.")
        case.owner = owner
        event(case, "assigned", f"Assigned to {owner.get_username() if owner else 'nobody'}", actor=user)
    elif action == "snooze":
        try:
            until = datetime.fromisoformat(str(data.get("until")))
        except ValueError as exc:
            raise ValidationError("Choose when the snooze ends.") from exc
        if timezone.is_naive(until):
            until = timezone.make_aware(until)
        if until <= timezone.now() or (until - timezone.now()).days > 30:
            raise ValidationError("Snooze for up to 30 days.")
        case.snoozed_until = until
        event(case, "snoozed", f"Snoozed until {until:%d %b %Y %H:%M}: {reason}", actor=user)
    elif action == "unsnooze":
        case.snoozed_until = None
        event(case, "unsnoozed", "Snooze cleared", actor=user)
    elif action in TRANSITIONS:
        target, allowed = TRANSITIONS[action]
        if case.state not in allowed:
            raise ValidationError(f"Cannot {action.replace('_', ' ')} a case that is {case.get_state_display().lower()}.")
        if action == "resolve" and case.evaluation.get("outcome") not in ("pass",) and not (
                case.invoice_id and case.exposure.exclude(kind=ExposureEntry.Kind.ESTIMATE).exists()) \
                and not data.get("evidence_note"):
            raise ValidationError("Resolution needs evidence: the rule must pass on accepted proof, finance must "
                                  "record the adjustment, or cite the verifying evidence. Otherwise waive with a reason.")
        if action == "waive" and not can(user, workspace_id, "case.manage", [case.site_id]) and not case.invoice_id:
            raise PermissionDenied
        case.state = target
        case.closed_at = timezone.now() if target in CLOSED else None
        if target in CLOSED:
            case.snoozed_until = None
            case.next_action = ""
        message = f"{case.get_state_display()}" + (f": {reason}" if reason else "")
        if data.get("evidence_note"):
            message += f" (evidence: {str(data['evidence_note'])[:300]})"
        event(case, action, message, actor=user)
        record(workspace_id, f"case.{action}", case, f"Issue #{case.number}: {case.get_state_display().lower()}",
               actor=user, site=case.site_id, reason=reason)
    else:
        raise ValidationError("Unsupported case action.")
    case.revision += 1
    case.save()
    return case

