from django.conf import settings
from django.db import models

from foundation.models import Record, Site, Workspace


class ActorType(models.TextChoices):
    HUMAN = "human", "Person"
    RULE = "rule", "Deterministic rule"
    MODEL = "model", "Model-assisted"
    SYSTEM = "system", "System"


class DomainEvent(Record):
    """Append-only activity/audit record. Doubles as the transactional outbox (published_at)."""
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    kind = models.CharField(max_length=64)
    actor_type = models.CharField(max_length=8, choices=ActorType.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    subject_type = models.CharField(max_length=32)
    subject_id = models.UUIDField()
    site = models.ForeignKey(Site, null=True, on_delete=models.PROTECT)
    summary = models.CharField(max_length=300)
    details = models.JSONField(default=dict)
    correlation_id = models.UUIDField(null=True)
    occurred_at = models.DateTimeField()
    published_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [
            models.Index(fields=("workspace", "-occurred_at"), name="activity_ws_time"),
            models.Index(fields=("workspace", "subject_type", "subject_id"), name="activity_subject"),
            models.Index(fields=("published_at",), name="activity_outbox",
                         condition=models.Q(published_at__isnull=True)),
        ]


class JobRun(Record):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    handler = models.CharField(max_length=64)
    dedupe_key = models.CharField(max_length=200)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    result = models.JSONField(default=dict)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "handler", "dedupe_key"),
                                               name="activity_job_dedupe")]
        indexes = [models.Index(fields=("workspace", "handler", "-created_at"), name="activity_job_recent")]


class AgentControl(Record):
    """Kill switches. Checked immediately before any outbound action (ACT-05)."""
    workspace = models.OneToOneField(Workspace, on_delete=models.PROTECT)
    outbound_paused = models.BooleanField(default=False)
    monitoring_paused = models.BooleanField(default=False)
    reason = models.CharField(max_length=300, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
