from django.conf import settings
from django.db import models

from contracts.models import Contract, ObligationOccurrence
from documents.models import Document
from foundation.models import Asset, Record, Site, Vendor, VendorContact, Workspace

USER = settings.AUTH_USER_MODEL
MONEY = {"max_digits": 16, "decimal_places": 2, "null": True, "blank": True}


# ---------------- evidence ----------------

class WorkOrder(Record):
    """Breakdown work order with distinct SLA milestones (MON-03). Missing timestamps stay unknown.

    Status describes the job; it never changes the contract response result, which comes only from the milestones."""
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        AWAITING_VERIFICATION = "awaiting_verification", "Awaiting verification"
        VERIFIED = "verified", "Verified"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    site = models.ForeignKey(Site, on_delete=models.PROTECT)
    asset = models.ForeignKey(Asset, null=True, on_delete=models.PROTECT)
    reference = models.CharField(max_length=80)
    description = models.CharField(max_length=300, blank=True)
    reported_at = models.DateTimeField(null=True)
    acknowledged_at = models.DateTimeField(null=True)
    arrived_at = models.DateTimeField(null=True)
    restored_at = models.DateTimeField(null=True)
    source = models.CharField(max_length=16, default="manual")
    synthetic = models.BooleanField(default=False)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.OPEN)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    verified_at = models.DateTimeField(null=True)
    verified_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    status_note = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "vendor", "reference"), name="assurance_unique_wo")]
        indexes = [models.Index(fields=("workspace", "status"), name="assurance_wo_status")]


class ServiceRecord(Record):
    class Status(models.TextChoices):
        NEEDS_REVIEW = "needs_review", "Needs review"
        MATCHED = "matched", "Matched"
        PARTIAL = "partial", "Partially matched"
        REJECTED = "rejected", "Rejected"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    document = models.ForeignKey(Document, null=True, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    site = models.ForeignKey(Site, null=True, on_delete=models.PROTECT)
    service_date = models.DateField(null=True)
    asset_refs = models.JSONField(default=list)  # labels exactly as written in the report
    work_order_ref = models.CharField(max_length=80, blank=True)
    channel = models.CharField(max_length=16, default="upload")
    received_at = models.DateTimeField()
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.NEEDS_REVIEW)
    match_notes = models.JSONField(default=list)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)
    synthetic = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=("workspace", "status", "-received_at"), name="assurance_evidence_queue")]


class EvidenceLink(Record):
    class State(models.TextChoices):
        CANDIDATE = "candidate", "Suggested"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    class Level(models.TextChoices):
        DOCUMENTARY = "documentary", "Documentary"
        SITE_CONFIRMED = "site_confirmed", "Site confirmed"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    service_record = models.ForeignKey(ServiceRecord, on_delete=models.PROTECT, related_name="links")
    occurrence = models.ForeignKey(ObligationOccurrence, on_delete=models.PROTECT, related_name="links")
    asset_ref = models.CharField(max_length=160, blank=True)
    method = models.CharField(max_length=16)  # exact_id | alias | manual
    state = models.CharField(max_length=10, choices=State.choices)
    level = models.CharField(max_length=16, choices=Level.choices, default=Level.DOCUMENTARY)
    reason = models.CharField(max_length=300, blank=True)
    decided_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    confirmed_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("service_record", "occurrence"), name="assurance_unique_link")]


# ---------------- finance ----------------

class Authorization(Record):
    """Approved PO / change order that can make an otherwise-excluded charge valid."""
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    contract = models.ForeignKey(Contract, null=True, on_delete=models.PROTECT)
    reference = models.CharField(max_length=80)
    description = models.CharField(max_length=300)
    item_code = models.CharField(max_length=40, blank=True)
    amount = models.DecimalField(**MONEY)
    currency = models.CharField(max_length=3)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True)
    approved_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "vendor", "reference"), name="assurance_unique_auth")]


class Invoice(Record):
    class Status(models.TextChoices):
        IMPORTED = "imported", "Imported"
        REVIEW_REQUIRED = "review_required", "Review required"
        REVIEWED = "reviewed", "Reviewed"
        DISPUTED = "disputed", "Disputed"
        CREDIT_PENDING = "credit_pending", "Credit pending"
        CLOSED = "closed", "Closed"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    contract = models.ForeignKey(Contract, null=True, on_delete=models.PROTECT)
    site = models.ForeignKey(Site, null=True, on_delete=models.PROTECT)
    document = models.ForeignKey(Document, null=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, default="bill")  # bill | credit_note
    credit_for = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="credits")
    number = models.CharField(max_length=80)
    normalized_number = models.CharField(max_length=80)
    currency = models.CharField(max_length=3)
    issue_date = models.DateField(null=True)
    period_start = models.DateField(null=True)
    period_end = models.DateField(null=True)
    subtotal = models.DecimalField(**MONEY)
    tax = models.DecimalField(**MONEY)
    total = models.DecimalField(**MONEY)
    po_reference = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IMPORTED)
    content_hash = models.CharField(max_length=64)
    revision = models.PositiveIntegerField(default=1)
    imported_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)
    synthetic = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "content_hash"), name="assurance_invoice_hash")]
        indexes = [models.Index(fields=("workspace", "vendor", "normalized_number", "currency"), name="assurance_invoice_no")]


class InvoiceLine(Record):
    class Decision(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVE = "approve", "Recommend approval"
        CHALLENGE = "challenge", "Challenge"
        NEEDS_EVIDENCE = "needs_evidence", "Needs evidence"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    number = models.PositiveIntegerField()
    description = models.CharField(max_length=300)
    category = models.CharField(max_length=12, default="other")  # base_fee | part | labour | extra | other
    item_code = models.CharField(max_length=40, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=3, null=True)
    unit_rate = models.DecimalField(**MONEY)
    amount = models.DecimalField(**MONEY)  # net
    work_order_ref = models.CharField(max_length=80, blank=True)  # exactly as printed on the invoice
    work_order = models.ForeignKey("WorkOrder", null=True, on_delete=models.PROTECT, related_name="invoice_lines")
    decision = models.CharField(max_length=16, choices=Decision.choices, default=Decision.PENDING)
    decision_reason = models.CharField(max_length=500, blank=True)
    decided_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("invoice", "number"), name="assurance_unique_line")]
        ordering = ("number",)


# ---------------- cases ----------------

class Case(Record):
    class State(models.TextChoices):
        OPEN = "open", "Open"
        INVESTIGATING = "investigating", "Investigating"
        AWAITING_VENDOR = "awaiting_vendor", "Awaiting vendor"
        AWAITING_INTERNAL = "awaiting_internal", "Awaiting internal"
        DISPUTED = "disputed", "Disputed"
        RESOLVED = "resolved_verified", "Resolved — verified"
        WAIVED = "waived", "Waived"
        FALSE_POSITIVE = "false_positive", "False positive"

    class Severity(models.TextChoices):
        CRITICAL = "critical", "Critical"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    fingerprint = models.CharField(max_length=200)
    rule_id = models.CharField(max_length=20)
    rule_version = models.PositiveIntegerField(default=1)
    kind = models.CharField(max_length=32)
    title = models.CharField(max_length=200)
    summary = models.TextField()
    severity = models.CharField(max_length=8, choices=Severity.choices)
    state = models.CharField(max_length=20, choices=State.choices, default=State.OPEN)
    site = models.ForeignKey(Site, null=True, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, null=True, on_delete=models.PROTECT)
    contract = models.ForeignKey(Contract, null=True, on_delete=models.PROTECT)
    invoice = models.ForeignKey(Invoice, null=True, on_delete=models.PROTECT)
    invoice_line = models.ForeignKey(InvoiceLine, null=True, on_delete=models.PROTECT)
    work_order = models.ForeignKey(WorkOrder, null=True, on_delete=models.PROTECT)
    owner = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    due_at = models.DateTimeField(null=True)
    snoozed_until = models.DateTimeField(null=True)
    amount = models.DecimalField(**MONEY)  # potential exposure estimate; null = unknown / not financial
    currency = models.CharField(max_length=3, blank=True)
    evaluation = models.JSONField(default=dict)  # latest rule result: reasons, refs, inputs digest
    next_action = models.CharField(max_length=200, blank=True)
    opened_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True)
    revision = models.PositiveIntegerField(default=1)

    ACTIVE = ("open", "investigating", "awaiting_vendor", "awaiting_internal", "disputed")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("workspace", "fingerprint"), name="assurance_active_fingerprint",
                                    condition=models.Q(state__in=("open", "investigating", "awaiting_vendor",
                                                                  "awaiting_internal", "disputed"))),
            models.UniqueConstraint(fields=("workspace", "number"), name="assurance_case_number"),
        ]
        indexes = [models.Index(fields=("workspace", "state", "severity"), name="assurance_case_queue")]


class CaseEvent(Record):
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="events")
    kind = models.CharField(max_length=32)
    actor_type = models.CharField(max_length=8)
    actor = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)
    message = models.TextField()
    details = models.JSONField(default=dict)

    class Meta:
        ordering = ("created_at",)


class ExposureEntry(Record):
    """Immutable ledger (FIN-05). Potential ≠ confirmed ≠ realized; one group per distinct charge."""
    class Kind(models.TextChoices):
        ESTIMATE = "estimate", "Potential (estimate)"
        CONFIRMED = "confirmed", "Confirmed adjustment"
        APPLIED = "applied", "Applied credit / avoided payment"
        REVERSAL = "reversal", "Reversal"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="exposure")
    invoice_line = models.ForeignKey(InvoiceLine, null=True, on_delete=models.PROTECT)
    group_key = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3)
    note = models.CharField(max_length=300, blank=True)
    proof_document = models.ForeignKey(Document, null=True, on_delete=models.PROTECT)
    actor = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)


# ---------------- actions ----------------

class ActionDraft(Record):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        SENT = "sent", "Sent (sandbox)"
        UNKNOWN = "unknown", "Delivery unknown"
        BLOCKED = "blocked", "Blocked by policy"
        CANCELLED = "cancelled", "Cancelled"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="drafts")
    contact = models.ForeignKey(VendorContact, on_delete=models.PROTECT)
    to_email = models.EmailField()
    subject = models.CharField(max_length=200)
    body = models.TextField()
    content_hash = models.CharField(max_length=64)
    revision = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    generator = models.CharField(max_length=40, default="template:v1")
    created_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    approved_hash = models.CharField(max_length=64, blank=True)
    approved_at = models.DateTimeField(null=True)
    approval_expires_at = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True)
    provider_message_id = models.CharField(max_length=120, blank=True)
    block_reason = models.CharField(max_length=300, blank=True)


class SendAttempt(Record):
    draft = models.ForeignKey(ActionDraft, on_delete=models.PROTECT, related_name="attempts")
    idempotency_key = models.CharField(max_length=128, unique=True)
    payload_hash = models.CharField(max_length=64)
    provider = models.CharField(max_length=20)
    outcome = models.CharField(max_length=10)  # accepted | unknown | rejected | blocked
    provider_message_id = models.CharField(max_length=120, blank=True)
    detail = models.CharField(max_length=300, blank=True)
