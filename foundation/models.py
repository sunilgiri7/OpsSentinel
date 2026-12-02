import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models


def normalize_timezone(value):
    if not isinstance(value, str):
        raise ValidationError("Enter a valid IANA timezone.")
    # Some browsers return the IANA backward link even on hosts without legacy zone files.
    name = value.strip()
    return "Asia/Kolkata" if name == "Asia/Calcutta" else name


def validate_timezone(value):
    try:
        ZoneInfo(normalize_timezone(value))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationError("Enter a valid IANA timezone.") from exc


class Role(models.TextChoices):
    OWNER = "owner", "Owner"
    ADMIN = "admin", "Administrator"
    FACILITIES = "fm", "Facilities manager"
    VERIFIER = "verifier", "Site verifier"
    FINANCE = "finance", "Finance reviewer"
    VIEWER = "viewer", "Viewer"
    AUDITOR = "auditor", "Auditor"


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Workspace(Record):
    name = models.CharField(max_length=160)
    currency = models.CharField(
        max_length=3, validators=[RegexValidator(r"\A[A-Z]{3}\Z")]
    )
    timezone = models.CharField(max_length=64, validators=[validate_timezone])
    locale = models.CharField(max_length=35, default="en")
    working_calendar = models.JSONField(default=dict, blank=True)
    notification_policy = models.JSONField(default=dict, blank=True)


class Membership(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=16, choices=Role.choices)
    all_sites = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "user", "role"), name="foundation_unique_role"
            ),
            models.UniqueConstraint(
                fields=("workspace", "id"), name="foundation_membership_workspace_key"
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values), name="foundation_valid_role"
            ),
        ]


class RegistryRecord(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    name = models.CharField(max_length=160)
    external_id = models.CharField(max_length=160, blank=True)
    aliases = models.JSONField(default=list, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


class Site(RegistryRecord):
    timezone = models.CharField(max_length=64, validators=[validate_timezone])

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "id"), name="foundation_site_workspace_key"
            ),
            models.UniqueConstraint(
                fields=("workspace", "external_id"),
                condition=~models.Q(external_id=""),
                name="foundation_unique_site_external_id",
            )
        ]


class SiteGrant(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    membership = models.ForeignKey(Membership, on_delete=models.PROTECT)
    site = models.ForeignKey(Site, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("membership", "site"), name="foundation_unique_site_grant"
            )
        ]


class Vendor(RegistryRecord):
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "id"), name="foundation_vendor_workspace_key"
            ),
            models.UniqueConstraint(
                fields=("workspace", "external_id"),
                condition=~models.Q(external_id=""),
                name="foundation_unique_vendor_external_id",
            )
        ]


class VendorContact(RegistryRecord):
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    email = models.EmailField()
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("workspace", "id"), name="registry_vendorcontact_workspace_key"),
            models.UniqueConstraint(
                fields=("workspace", "vendor", "external_id"),
                condition=~models.Q(external_id=""),
                name="foundation_unique_contact_external_id",
            )
        ]


class Asset(RegistryRecord):
    site = models.ForeignKey(Site, on_delete=models.PROTECT)
    equipment_type = models.CharField(max_length=100)
    serial = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("workspace", "id"), name="registry_asset_workspace_key"),
            models.UniqueConstraint(
                fields=("workspace", "site", "external_id"),
                condition=~models.Q(external_id=""),
                name="foundation_unique_asset_external_id",
            )
        ]


class VerifiedEmail(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    email = models.EmailField(unique=True)


class Invitation(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    email = models.EmailField()
    role = models.CharField(max_length=16, choices=Role.choices)
    all_sites = models.BooleanField()
    site_ids = models.JSONField(default=list)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    accepted_at = models.DateTimeField(null=True)


class TeamEvent(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=64)
    subject = models.UUIDField()
    details = models.JSONField(default=dict)


class RegistryImport(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=16)
    file_hash = models.CharField(max_length=64)
    mapping_hash = models.CharField(max_length=64)
    plan = models.JSONField(default=list)
    errors = models.JSONField(default=list)
    expires_at = models.DateTimeField()
    committed_at = models.DateTimeField(null=True)
    commit_key = models.CharField(max_length=128, null=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=("workspace", "actor", "commit_key"), name="registry_unique_import_commit"
        )]


class ExternalMapping(Record):
    workspace = models.ForeignKey(Workspace, on_delete=models.PROTECT)
    source = models.SlugField(max_length=100)
    kind = models.CharField(max_length=16)
    external_id = models.CharField(max_length=160)
    site = models.ForeignKey(Site, null=True, on_delete=models.PROTECT)
    vendor = models.ForeignKey(Vendor, null=True, on_delete=models.PROTECT)
    asset = models.ForeignKey(Asset, null=True, on_delete=models.PROTECT)
    contact = models.ForeignKey(VendorContact, null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("workspace", "source", "kind", "external_id"),
                                    name="registry_mapping_key"),
            models.CheckConstraint(condition=(
                models.Q(kind="sites", site__isnull=False, vendor=None, asset=None, contact=None)
                | models.Q(kind="vendors", vendor__isnull=False, site=None, asset=None, contact=None)
                | models.Q(kind="assets", asset__isnull=False, site=None, vendor=None, contact=None)
                | models.Q(kind="contacts", contact__isnull=False, site=None, vendor=None, asset=None)
            ), name="registry_mapping_subject"),
        ]


class AccountProfile(Record):
    """Per-login settings. `home_workspace` is the customer that created the account; only that customer's
    administrators may reset its password, and only while it belongs to no other customer."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    must_change_password = models.BooleanField(default=False)
    home_workspace = models.ForeignKey(Workspace, null=True, on_delete=models.SET_NULL)
