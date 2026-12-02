"""Human-approved vendor follow-ups (ACT-01..05).

Only the sandbox provider exists: it records the send locally and never contacts a mail service.
A live provider requires a founder decision (verified sender domain, consent, retention).
"""
import hashlib
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from activity.service import control, record
from foundation.capabilities import require
from foundation.models import VendorContact
from foundation.registry import Conflict
from . import cases
from .models import ActionDraft, Case, SendAttempt

APPROVAL_TTL = timedelta(hours=72)


def content_hash(to_email, subject, body):
    return hashlib.sha256("\x1f".join((to_email.casefold(), subject, body)).encode()).hexdigest()


def template(case):
    """Deterministic, polite, fact-only request. No allegations, penalties or annexure content."""
    facts = case.evaluation.get("facts", {})
    lines = [f"Hello {case.vendor.name if case.vendor else ''} team,".replace("  ", " "), ""]
    if case.kind == "evidence":
        missing = facts.get("missing") or facts.get("unconfirmed") or []
        lines += [f"We are reconciling service documentation for {facts.get('period', 'the current period')}"
                  + (f" at {facts['site']}" if facts.get("site") else "") + ".",
                  f"We have not yet received the required service report for: {', '.join(missing[:20]) or 'the listed equipment'}.",
                  "Could you please share the service reports (with asset ID, service date and checklist) for these units?"]
    elif case.kind == "sla":
        lines += [f"For work order {facts.get('work_order', '')}, could you please confirm the recorded "
                  f"{facts.get('end_event', 'arrival')} time and share the job sheet?"]
    elif case.kind == "invoice":
        lines += [f"We are reviewing invoice {case.invoice.number if case.invoice else ''}.",
                  "Could you please share supporting details for the line(s) under review, or a corrected invoice / credit note if applicable?"]
    else:
        lines += ["Could you please share the supporting documentation for the item referenced below?"]
    lines += ["", f"Reference: OpsSentinel #{case.number}", "", "Thank you."]
    subject = f"Documentation request — ref #{case.number}"
    return subject, "\n".join(lines)


def get_draft(user, workspace_id, pk, lock=False):
    rows = ActionDraft.objects.select_for_update() if lock else ActionDraft.objects
    draft = rows.filter(workspace_id=workspace_id, pk=pk).first()
    if draft is None or not cases.visible_cases(user, workspace_id).filter(pk=draft.case_id).exists():
        raise Http404
    return draft


def case_facts(case):
    """Minimum necessary facts for a model: no annexure text, no other vendors, no internal notes."""
    return {"workspace_id": str(case.workspace_id), "case_number": case.number, "kind": case.kind,
            "title": case.title, "vendor": case.vendor.name if case.vendor_id else None,
            "site": case.site.name if case.site_id else None, "reasons": case.evaluation.get("reasons", []),
            "facts": case.evaluation.get("facts", {}), "rule": case.rule_id,
            "amount": str(case.amount) if case.amount is not None else None, "currency": case.currency or None}


def create_draft(user, workspace_id, case_id, contact_id, use_ai=False):
    case = cases.get_case(user, workspace_id, case_id)
    require(user, workspace_id, "action.draft", [case.site_id])
    if case.state not in Case.ACTIVE:
        raise ValidationError("Follow-ups are only drafted for active cases.")
    contact = VendorContact.objects.filter(workspace_id=workspace_id, pk=contact_id, vendor_id=case.vendor_id,
                                           archived_at__isnull=True).first()
    if contact is None:
        raise ValidationError("Choose an active contact of this case's vendor.")
    generator = "template:v1"
    if use_ai:
        from ai_gateway.gateway import GatewayError
        from ai_gateway.intelligence import draft_followup
        try:
            text, run = draft_followup(case_facts(case))
        except GatewayError as exc:
            raise ValidationError(f"AI draft unavailable: {exc.message} You can use the standard template instead.") from exc
        subject, body, generator = text["subject"], text["body"], f"model:{run.model}"
        record(workspace_id, "ai.drafted", case, f"AI drafted a vendor email for issue #{case.number}", actor=user, actor_type="model", site=case.site_id)
    else:
        subject, body = template(case)
    with transaction.atomic():
        draft = ActionDraft.objects.create(workspace_id=workspace_id, case=case, contact=contact, to_email=contact.email,
                                           subject=subject, body=body, created_by=user, generator=generator,
                                           content_hash=content_hash(contact.email, subject, body))
        cases.event(case, "draft_created", f"Follow-up drafted to {contact.email} "
                    f"({'AI-assisted' if use_ai else 'template'}; not sent, needs approval)", actor=user)
    return draft


@transaction.atomic
def edit_draft(user, workspace_id, pk, revision, subject, body):
    draft = get_draft(user, workspace_id, pk, lock=True)
    require(user, workspace_id, "action.draft", [draft.case.site_id])
    if draft.status not in (ActionDraft.Status.DRAFT, ActionDraft.Status.APPROVED):
        raise ValidationError("Sent or cancelled messages cannot be edited.")
    if str(revision) != str(draft.revision):
        raise Conflict("This draft changed. Reload before editing.")
    subject, body = str(subject).strip()[:200], str(body).strip()[:5000]
    if not subject or not body:
        raise ValidationError("Subject and body are required.")
    invalidated = draft.status == ActionDraft.Status.APPROVED
    draft.subject, draft.body = subject, body
    draft.content_hash = content_hash(draft.to_email, subject, body)
    draft.status, draft.approved_by, draft.approved_hash, draft.approved_at = ActionDraft.Status.DRAFT, None, "", None
    draft.revision += 1
    draft.save()
    if invalidated:
        cases.event(draft.case, "approval_invalidated", "The draft was edited after approval, so it needs to be approved again.", actor=user)
    return draft


@transaction.atomic
def approve_draft(user, workspace_id, pk, revision):
    draft = get_draft(user, workspace_id, pk, lock=True)
    require(user, workspace_id, "action.approve", [draft.case.site_id])
    if draft.status != ActionDraft.Status.DRAFT or str(revision) != str(draft.revision):
        raise Conflict("Review the latest draft before approving.")
    contact = draft.contact
    if contact.verified_at is None or contact.email.casefold() != draft.to_email.casefold() or contact.archived_at:
        raise ValidationError("The recipient must be a verified, active vendor contact.")
    draft.status, draft.approved_by, draft.approved_at = ActionDraft.Status.APPROVED, user, timezone.now()
    draft.approved_hash, draft.approval_expires_at = draft.content_hash, timezone.now() + APPROVAL_TTL
    draft.save()
    cases.event(draft.case, "draft_approved", f"Message to {draft.to_email} approved", actor=user,
                content_hash=draft.content_hash)
    record(workspace_id, "action.approved", draft.case, f"Follow-up for issue #{draft.case.number} approved",
           actor=user, site=draft.case.site_id)
    return draft


def send_draft(user, workspace_id, pk, idempotency_key):
    """Policy re-check immediately before the provider call; replay-safe via a unique send attempt."""
    if not idempotency_key or len(idempotency_key) > 128:
        raise ValidationError("Provide an Idempotency-Key.")
    with transaction.atomic():
        draft = get_draft(user, workspace_id, pk, lock=True)
        previous = SendAttempt.objects.filter(idempotency_key=f"{workspace_id}:{idempotency_key}").first()
        if previous:
            if previous.draft_id != draft.pk:
                raise Conflict("This idempotency key was used for another message.")
            if previous.outcome == "blocked":
                raise Conflict(f"This send attempt was blocked: {previous.detail} Start a new send after resolving it.")
            return draft  # replay: never sends twice (ACT-03)
        require(user, workspace_id, "action.approve", [draft.case.site_id])
        problem = None
        ctl = control(workspace_id)
        if ctl.outbound_paused:
            problem = f"Outbound actions are paused: {ctl.reason or 'no reason recorded'}"
        elif draft.status != ActionDraft.Status.APPROVED or draft.approved_hash != draft.content_hash:
            problem = "The exact content is not approved."
        elif draft.approval_expires_at <= timezone.now():
            problem = "The approval expired; approve the message again."
        elif draft.contact.verified_at is None or draft.contact.email.casefold() != draft.to_email.casefold():
            problem = "The recipient is no longer a verified contact."
        elif draft.case.state not in Case.ACTIVE:
            problem = "The case is closed."
        if settings.OPSSENTINEL_OUTBOUND != "sandbox":
            problem = "Only the sandbox outbound provider is enabled in this build."
        try:
            attempt = SendAttempt.objects.create(
                draft=draft, idempotency_key=f"{workspace_id}:{idempotency_key}", payload_hash=draft.content_hash,
                provider="sandbox", outcome="blocked" if problem else "accepted",
                provider_message_id="" if problem else f"sandbox-{uuid.uuid4()}", detail=problem or "Recorded locally; not delivered.")
        except IntegrityError as exc:
            raise Conflict("A send with this key is already in progress.") from exc
        if problem:
            cases.event(draft.case, "send_blocked", f"Not sent: {problem}", actor_type="system")
            record(workspace_id, "action.blocked", draft.case, f"Follow-up for issue #{draft.case.number} not sent: {problem}",
                   actor_type="system", site=draft.case.site_id)
        else:
            draft.status, draft.sent_at, draft.provider_message_id = ActionDraft.Status.SENT, timezone.now(), attempt.provider_message_id
            draft.save(update_fields=["status", "sent_at", "provider_message_id", "updated_at"])
            case = Case.objects.select_for_update().get(pk=draft.case_id)
            case.state, case.next_action = Case.State.AWAITING_VENDOR, "Wait for the vendor's documentation"
            case.revision += 1
            case.save(update_fields=["state", "next_action", "revision", "updated_at"])
            cases.event(case, "sent", f"Message to {draft.to_email} recorded. Email delivery is in test mode, so nothing was delivered.", actor=user,
                        message_id=attempt.provider_message_id)
            record(workspace_id, "action.sent", case, f"Follow-up for issue #{case.number} recorded (test mode)", actor=user,
                   site=case.site_id)
    if problem:
        raise Conflict(problem)
    return draft


@transaction.atomic
def set_control(user, workspace_id, data):
    require(user, workspace_id, "agent.control")
    ctl = control(workspace_id, lock=True)
    changed = []
    for key in ("outbound_paused", "monitoring_paused"):
        if key in data:
            if type(data[key]) is not bool:
                raise ValidationError(f"{key} must be true or false.")
            if getattr(ctl, key) != data[key]:
                setattr(ctl, key, data[key])
                changed.append(f"{key.replace('_', ' ')} {'on' if data[key] else 'off'}")
    if not changed:
        return ctl
    reason = str(data.get("reason", "")).strip()[:300]
    if not reason:
        raise ValidationError("Record why the agent controls changed.")
    ctl.reason, ctl.updated_by = reason, user
    ctl.save()
    record(workspace_id, "agent.control", ctl, f"Automatic work settings changed: {', '.join(changed)} — {reason}", actor=user)
    return ctl
