from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import ActorType, AgentControl, DomainEvent, JobRun


def record(workspace, kind, subject, summary, *, actor=None, actor_type=None, site=None, **details):
    """Write an activity/audit event in the caller's transaction."""
    if actor_type is None:
        actor_type = ActorType.HUMAN if actor is not None else ActorType.SYSTEM
    workspace_id = getattr(workspace, "pk", workspace)
    return DomainEvent.objects.create(
        workspace_id=workspace_id, kind=kind, actor=actor, actor_type=actor_type,
        subject_type=type(subject).__name__.lower(), subject_id=subject.pk,
        site_id=getattr(site, "pk", site), summary=summary[:300], details=details,
        occurred_at=timezone.now(),
    )


def control(workspace_id, lock=False):
    rows = AgentControl.objects.select_for_update() if lock else AgentControl.objects
    try:
        with transaction.atomic():
            obj, _ = rows.get_or_create(workspace_id=workspace_id)
    except IntegrityError:
        obj = rows.get(workspace_id=workspace_id)
    return obj


def start_job(workspace_id, handler, dedupe_key):
    """Claim a durable job record. Returns None if this logical job already succeeded."""
    job, created = JobRun.objects.get_or_create(
        workspace_id=workspace_id, handler=handler, dedupe_key=dedupe_key,
    )
    if not created and job.status == JobRun.Status.SUCCEEDED:
        return None
    job.status = JobRun.Status.RUNNING
    job.attempts += 1
    job.started_at = timezone.now()
    job.save(update_fields=["status", "attempts", "started_at", "updated_at"])
    return job


def finish_job(job, result=None, error=""):
    job.status = JobRun.Status.FAILED if error else JobRun.Status.SUCCEEDED
    job.finished_at = timezone.now()
    job.result = result or {}
    job.error = error[:300]
    job.save(update_fields=["status", "finished_at", "result", "error", "updated_at"])
    return job
