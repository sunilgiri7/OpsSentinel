from django.db import models

from foundation.models import Record, Workspace


class AgentRun(Record):
    """One model invocation: metadata and hashes only (no prompts, no hidden reasoning, no secrets)."""
    workspace = models.ForeignKey(Workspace, null=True, on_delete=models.PROTECT)
    task = models.CharField(max_length=40)
    model = models.CharField(max_length=120)
    provider = models.CharField(max_length=40)
    status = models.CharField(max_length=12)  # succeeded | failed | rejected
    error_code = models.CharField(max_length=40, blank=True)
    error = models.CharField(max_length=300, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, null=True)
    input_hash = models.CharField(max_length=64)
    output_hash = models.CharField(max_length=64, blank=True)
    subject_type = models.CharField(max_length=32, blank=True)
    subject_id = models.UUIDField(null=True)

    class Meta:
        indexes = [models.Index(fields=("workspace", "-created_at"), name="ai_run_recent")]
