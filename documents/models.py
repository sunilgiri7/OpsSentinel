from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models

from foundation.models import Record, Workspace


def private_storage():
    # Never served by Django static/media handlers; downloads go through authorized views only.
    return FileSystemStorage(location=settings.PRIVATE_STORAGE_ROOT, base_url=None)


def blob_path(instance, filename):
    return f"{instance.workspace_id}/{instance.sha256[:2]}/{instance.sha256}"


class Document(Record):
    class Kind(models.TextChoices):
        CONTRACT = "contract", "Contract"
        ANNEXURE = "annexure", "Annexure"
        SERVICE_REPORT = "service_report", "Service report"
        INVOICE = "invoice", "Invoice"
        WORK_ORDER = "work_order", "Work order"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        PARSED = "parsed", "Parsed"
        NEEDS_MANUAL = "needs_manual", "Needs manual review"
        REJECTED = "rejected", "Rejected"

    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECEIVED)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    mime = models.CharField(max_length=100)
    blob = models.FileField(storage=private_storage, upload_to=blob_path, max_length=200)
    page_count = models.PositiveIntegerField(default=0)
    parser = models.CharField(max_length=40, blank=True)
    error = models.CharField(max_length=300, blank=True)
    synthetic = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("workspace", "sha256"), name="documents_unique_hash")]
        indexes = [models.Index(fields=("workspace", "kind", "-created_at"), name="documents_recent")]


class DocumentReceipt(Record):
    """Every independent arrival is preserved even when the bytes deduplicate (T06)."""
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="receipts")
    channel = models.CharField(max_length=16)  # upload | email | csv | sample
    filename = models.CharField(max_length=200)
    sender = models.CharField(max_length=200, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    received_at = models.DateTimeField()


class DocumentPage(Record):
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="pages")
    number = models.PositiveIntegerField()
    text = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=("document", "number"), name="documents_unique_page")]
        ordering = ("number",)
