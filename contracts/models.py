from django.conf import settings
from django.db import models

from documents.models import Document
from foundation.models import Asset, Record, Site, Vendor, Workspace


class Contract(Record):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_REVIEW = "in_review", "In review"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        EXPIRED = "expired", "Expired"
        TERMINATED = "terminated", "Terminated"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    reference = models.CharField(max_length=80)
    title = models.CharField(max_length=200)
    trade = models.CharField(max_length=40, default="hvac")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    current_version = models.ForeignKey("ContractVersion", null=True, on_delete=models.PROTECT, related_name="+")
    synthetic = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "reference"), name="contracts_unique_reference")]


class ContractVersion(Record):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        SUPERSEDED = "superseded", "Superseded"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    revision = models.PositiveIntegerField(default=1)  # optimistic lock for draft edits
    effective_start = models.DateField(null=True)
    effective_end = models.DateField(null=True)  # inclusive civil date
    timezone = models.CharField(max_length=64)
    currency = models.CharField(max_length=3)
    annual_value = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    notice_days = models.PositiveIntegerField(null=True)  # null = unknown, never zero
    auto_renews = models.BooleanField(null=True)
    fee_schedule = models.JSONField(default=list)  # [{label, period: calendar_quarter, amount: "150000.00"}]
    included_items = models.JSONField(default=list)  # [{code, description, source_refs}]
    amendment_note = models.CharField(max_length=300, blank=True)
    documents = models.ManyToManyField(Document, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    approved_at = models.DateTimeField(null=True)
    monitoring_from = models.DateField(null=True)  # visits whose deadline is before this date are not checked
    approval_key = models.CharField(max_length=128, null=True)
    snapshot_hash = models.CharField(max_length=64, blank=True)
    snapshot = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("contract", "number"), name="contracts_unique_version")]


class ContractCoverage(Record):
    """Effective-dated scope (REG-03). Removal sets effective_to; history is never deleted once approved."""
    version = models.ForeignKey(ContractVersion, on_delete=models.PROTECT, related_name="coverage")
    site = models.ForeignKey(Site, on_delete=models.PROTECT)
    asset = models.ForeignKey(Asset, null=True, on_delete=models.PROTECT)
    effective_from = models.DateField(null=True)
    effective_to = models.DateField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("version", "site", "asset"), name="contracts_unique_coverage")]


class ObligationDefinition(Record):
    class Kind(models.TextChoices):
        PREVENTIVE = "preventive_maintenance", "Preventive maintenance"
        BREAKDOWN = "breakdown_response", "Breakdown response SLA"
        RENEWAL = "renewal_notice", "Renewal notice"
        OTHER = "other_reviewed", "Other (reviewed)"

    version = models.ForeignKey(ContractVersion, on_delete=models.PROTECT, related_name="obligations")
    key = models.CharField(max_length=60)  # stable lineage across amendments
    kind = models.CharField(max_length=24, choices=Kind.choices)
    title = models.CharField(max_length=200)
    scope_kind = models.CharField(max_length=10, default="asset")  # asset | site | contract
    schedule = models.JSONField(default=dict)
    sla = models.JSONField(default=dict)  # {hours, clock: elapsed, start_event, end_event}
    proof = models.JSONField(default=dict)  # {required: [...], site_confirmation_required, report_days}
    source_refs = models.JSONField(default=list)  # [{document_id, page, quote}]
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("version", "key"), name="contracts_unique_obligation_key")]


class ObligationOccurrence(Record):
    class State(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        DUE = "due", "Due"
        FULFILLED_DOCUMENTARY = "fulfilled_documentary", "Documented"
        FULFILLED_CONFIRMED = "fulfilled_confirmed", "Site confirmed"
        PARTIAL = "partial", "Partial"
        OVERDUE_UNVERIFIED = "overdue_unverified", "Overdue — no accepted proof"
        WAIVED = "waived", "Waived"
        CANCELLED = "cancelled", "Cancelled"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    definition = models.ForeignKey(ObligationDefinition, on_delete=models.PROTECT, related_name="occurrences")
    site = models.ForeignKey(Site, null=True, on_delete=models.PROTECT)
    asset = models.ForeignKey(Asset, null=True, on_delete=models.PROTECT)
    scope_key = models.CharField(max_length=80)
    period_key = models.CharField(max_length=40)
    window_start = models.DateField()
    due_date = models.DateField()
    due_at = models.DateTimeField()
    grace_until = models.DateTimeField()
    state = models.CharField(max_length=24, choices=State.choices, default=State.SCHEDULED)
    evidence_state = models.CharField(max_length=12, default="missing")  # missing|matched|confirmed|conflicting
    evaluated_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("workspace", "definition", "scope_key", "period_key"), name="contracts_unique_occurrence")]
        indexes = [models.Index(fields=("workspace", "state", "due_at"), name="contracts_occurrence_due"),
                   models.Index(fields=("workspace", "site", "due_at"), name="contracts_occurrence_site")]


class ExtractedField(Record):
    class Status(models.TextChoices):
        KNOWN = "known", "Found — review"
        UNKNOWN = "unknown", "Not found — review required"
        AMBIGUOUS = "ambiguous", "Conflicting values"
        ACCEPTED = "accepted", "Accepted"
        CORRECTED = "corrected", "Corrected by reviewer"

    version = models.ForeignKey(ContractVersion, on_delete=models.PROTECT, related_name="fields")
    path = models.CharField(max_length=80)
    label = models.CharField(max_length=120)
    raw_value = models.TextField(blank=True)
    normalized = models.JSONField(null=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    source_refs = models.JSONField(default=list)
    method = models.CharField(max_length=40)  # pattern | manual | model:<id>
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("version", "path"), name="contracts_unique_field")]
