import json

from django.core.serializers.json import DjangoJSONEncoder
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from .access import can_manage_registry, directory_records, memberships
from .models import Asset, Site, Vendor, VendorContact, normalize_timezone
from .team import event, locked_workspace

KINDS = {"sites": Site, "vendors": Vendor, "assets": Asset, "contacts": VendorContact}
COMMON = ("name", "external_id", "aliases")
FIELDS = {
    Site: COMMON + ("timezone",), Vendor: COMMON,
    Asset: COMMON + ("site_id", "equipment_type", "serial"),
    VendorContact: COMMON + ("vendor_id", "email"),
}
PARENTS = {Asset: ("site_id", Site), VendorContact: ("vendor_id", Vendor)}


class Conflict(ValidationError):
    pass


def model_for(kind):
    if kind not in KINDS:
        raise Http404
    return KINDS[kind]


def manager(actor, workspace_id):
    workspace = locked_workspace(actor, workspace_id)
    if not can_manage_registry(actor, workspace_id):
        raise PermissionDenied
    return workspace


def rows(actor, workspace_id, model, archived=False, query=""):
    if not memberships(actor, workspace_id).exists():
        raise Http404
    result = directory_records(model, user=actor, workspace_id=workspace_id, include_archived=archived)
    if query:
        result = result.filter(Q(name__icontains=query) | Q(external_id__icontains=query) | Q(aliases__icontains=query))
    return result


def snapshot(record):
    fields = ("id", "archived_at", *FIELDS[type(record)])
    values = {key: getattr(record, key) for key in fields}
    if isinstance(record, VendorContact):
        values["verified_at"] = record.verified_at
    values["version"] = record.updated_at.isoformat()
    return json.loads(json.dumps(values, cls=DjangoJSONEncoder))


def validate(record, changes):
    model = type(record)
    if not changes or changes.keys() - set(FIELDS[model]):
        raise ValidationError("Unknown or missing registry fields.")
    for key, value in changes.items():
        if key == "aliases":
            if not isinstance(value, list) or len(value) > 32 or any(
                not isinstance(item, str) or not 0 < len(item.strip()) <= 160 for item in value
            ):
                raise ValidationError("Enter up to 32 aliases of 1–160 characters.")
            value = list(dict.fromkeys(item.strip() for item in value))
        else:
            if not isinstance(value, str):
                raise ValidationError(f"Enter text for {key}.")
            value = value.strip()
        if model is Site and key == "timezone":
            value = normalize_timezone(value)
        setattr(record, key, value)
    if model in PARENTS:
        field, parent = PARENTS[model]
        if not parent.objects.filter(workspace_id=record.workspace_id, pk=getattr(record, field),
                                     archived_at__isnull=True).exists():
            raise ValidationError("Select an active parent in this workspace.")
    record.full_clean()
    return record


@transaction.atomic
def save(actor, workspace_id, model, changes, pk=None, version=None):
    workspace = manager(actor, workspace_id)
    if pk:
        record = rows(actor, workspace_id, model).filter(pk=pk).first()
        if record is None:
            raise Http404
        if record.updated_at.isoformat() != version:
            raise Conflict("Record changed. Reload before editing.")
    else:
        record = model(workspace=workspace)
    before = snapshot(record) if pk else {}
    validate(record, changes)
    if isinstance(record, VendorContact) and pk and (
        before["email"] != record.email or before["vendor_id"] != str(record.vendor_id)
    ):
        record.verified_at = None
    record.save()
    event(actor, workspace, "registry.updated" if pk else "registry.created", record,
          kind=model.__name__, changed=list(changes),
          before={key: before.get(key) for key in changes if key != "email"},
          after={key: snapshot(record)[key] for key in changes if key != "email"})
    return record


def dependents(record):
    if isinstance(record, Site):
        return record.asset_set.filter(archived_at__isnull=True).count()
    if isinstance(record, Vendor):
        return record.vendorcontact_set.filter(archived_at__isnull=True).count()
    return 0


@transaction.atomic
def archive(actor, workspace_id, model, pk, version):
    workspace = manager(actor, workspace_id)
    record = rows(actor, workspace_id, model).filter(pk=pk).first()
    if record is None:
        raise Http404
    if record.updated_at.isoformat() != version:
        raise Conflict("Record changed. Reload before archiving.")
    if count := dependents(record):
        raise Conflict(f"Resolve {count} active dependent records before archiving.")
    record.archived_at = timezone.now()
    record.save(update_fields=["archived_at", "updated_at"])
    event(actor, workspace, "registry.archived", record, kind=model.__name__)
    return record


@transaction.atomic
def verify_contact(actor, workspace_id, pk, version, method):
    workspace = manager(actor, workspace_id)
    contact = rows(actor, workspace_id, VendorContact).filter(pk=pk).first()
    if contact is None:
        raise Http404
    if contact.updated_at.isoformat() != version:
        raise Conflict("Contact changed. Review the current contact.")
    if method not in ("phone_callback", "in_person"):
        raise ValidationError("Confirm the contact by phone callback or in person.")
    contact.verified_at = timezone.now()
    contact.save(update_fields=["verified_at", "updated_at"])
    event(actor, workspace, "contact.verified", contact, method=method)
    return contact
