import csv
import hashlib
import io
import json
import uuid
from datetime import timedelta
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from . import registry
from .models import RegistryImport
from .team import event

LIMIT = 10000
MAX_BYTES = 5 * 1024 * 1024


def reject_doctype(*_):
    raise ValidationError("XML document types are unsupported in workbooks.")


def file_rows(upload, options):
    if upload is None or upload.size > MAX_BYTES:
        raise ValidationError("Choose a CSV or XLSX file up to 5 MiB.")
    raw = upload.read()
    name = upload.name.lower()
    if name.endswith(".csv"):
        separator = options.get("delimiter", ",")
        if separator not in (",", ";", "\t"):
            raise ValidationError("Unsupported delimiter.")
        try:
            reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=separator, strict=True)
            table = bounded_table(reader)
        except (UnicodeError, csv.Error) as exc:
            raise ValidationError("Invalid UTF-8 CSV file.") from exc
    elif name.endswith(".xlsx"):
        from openpyxl import load_workbook
        from xml.parsers import expat
        from xml.etree.ElementTree import ParseError

        try:
            with ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()
                if len(entries) > 1000 or sum(i.file_size for i in entries) > 20 * 1024 * 1024:
                    raise ValidationError("Workbook exceeds unpacking limits.")
                if any("vbaproject" in i.filename.lower() or "externallinks/" in i.filename.lower()
                       for i in entries):
                    raise ValidationError("Use a workbook without macros or external links.")
                for entry in entries:
                    if entry.filename.lower().endswith((".xml", ".rels")):
                        parser = expat.ParserCreate()
                        parser.StartDoctypeDeclHandler = reject_doctype
                        with archive.open(entry) as xml:
                            parser.ParseFile(xml)
            workbook = load_workbook(io.BytesIO(raw), read_only=True, keep_links=False)
            try:
                sheet = workbook[options.get("sheet") or workbook.sheetnames[0]]
                if (sheet.max_column or 0) > 64 or (sheet.max_row or 0) > LIMIT + 1:
                    raise ValidationError("Worksheet exceeds row or column limits.")
                sheet.reset_dimensions()
                table = bounded_table(sheet.values)
            finally:
                workbook.close()
        except (BadZipFile, OSError, KeyError, IndexError, ValueError, ParseError, expat.ExpatError, RuntimeError) as exc:
            raise ValidationError("Invalid workbook or worksheet name.") from exc
    else:
        raise ValidationError("Choose a CSV or XLSX file.")
    if len(table) < 2 or any(not col for col in table[0]) or len(set(table[0])) != len(table[0]):
        raise ValidationError("Provide distinct named columns and at least one data row.")
    return hashlib.sha256(raw).hexdigest(), table


FRIENDLY_HEADERS = {
    "name": ("name",), "external_id": ("external_id", "external id", "id", "code", "asset id", "asset code"),
    "aliases": ("aliases", "also known as"), "timezone": ("timezone", "time zone"),
    "site_id": ("site", "site_id", "site name", "site id"), "vendor_id": ("vendor", "vendor_id", "vendor name"),
    "equipment_type": ("equipment_type", "equipment type", "type"), "serial": ("serial", "serial number"),
    "email": ("email", "email address"),
}


def default_mapping(model, headers):
    """Match columns by friendly header names (case-insensitive) so users never write a mapping by hand."""
    lowered = {h.strip().lower(): h for h in headers}
    mapping = {}
    for field in registry.FIELDS[model]:
        for candidate in FRIENDLY_HEADERS.get(field, (field,)):
            if candidate in lowered:
                mapping[field] = lowered[candidate]
                break
    return mapping


def resolve_parent(workspace, parent, value):
    """Accept the parent's name, external ID or internal ID; ambiguity is a row error, never a guess."""
    value = (value or "").strip()
    if not value:
        raise ValidationError("Enter the site or vendor this row belongs to.")
    rows = parent.objects.filter(workspace=workspace, archived_at__isnull=True)
    try:
        match = rows.filter(pk=uuid.UUID(value)).first()
        if match:
            return str(match.pk)
    except ValueError:
        pass
    matches = list(rows.filter(external_id__iexact=value)) or list(rows.filter(name__iexact=value))
    if len(matches) > 1:
        raise ValidationError(f"“{value}” matches more than one {parent._meta.verbose_name}; use its external ID.")
    if not matches:
        raise ValidationError(f"No active {parent._meta.verbose_name} called “{value}”.")
    return str(matches[0].pk)


def bounded_table(reader):
    result = []
    for row in reader:
        if len(result) > LIMIT or len(row) > 64:
            raise ValidationError("Limit the import to 10,000 rows and 64 columns.")
        result.append(["" if cell is None else str(cell).strip() for cell in row])
    return result


@transaction.atomic
def preview(actor, workspace_id, options, upload):
    workspace = registry.manager(actor, workspace_id)
    model = registry.model_for(options.get("kind"))
    file_hash, table = file_rows(upload, options)
    headers = table[0]
    try:
        mapping = json.loads(options["mapping"]) if options.get("mapping") else default_mapping(model, headers)
    except ValueError as exc:
        raise ValidationError("Invalid column mapping.") from exc
    mode = options.get("duplicates", "create")
    if mode not in ("create", "skip", "update") or not isinstance(mapping, dict) or not mapping:
        raise ValidationError("Choose a duplicate policy and column mapping.")
    if mapping.keys() - set(registry.FIELDS[model]) or any(col not in headers for col in mapping.values()):
        raise ValidationError("Unknown column mapping.")
    plan, errors, seen = [], [], set()
    for index, row in enumerate(table[1:], 2):
        try:
            if len(row) != len(headers):
                raise ValidationError("Column count differs from header.")
            changes = {field: row[headers.index(col)] for field, col in mapping.items()}
            if "aliases" in changes:
                changes["aliases"] = [s.strip() for s in changes["aliases"].split("|") if s.strip()]
            external = changes.get("external_id", "")
            if not external:
                raise ValidationError("Imports require an external ID.")
            key = {"external_id": external}
            if model in registry.PARENTS:
                field, parent = registry.PARENTS[model]
                changes[field] = resolve_parent(workspace, parent, changes.get(field))
                key[field] = changes[field]
            marker = tuple(key.values())
            if marker in seen:
                raise ValidationError("Repeated key within this file.")
            seen.add(marker)
            existing = model.objects.filter(workspace=workspace, **key).first()
            action = mode if existing else "create"
            if existing and (mode == "create" or existing.archived_at):
                raise ValidationError("External ID already exists or is archived.")
            record = existing or model(workspace=workspace)
            if action != "skip":
                registry.validate(record, changes)
            plan.append({"row": index, "action": action, "values": changes,
                         "id": str(existing.pk) if existing else None,
                         "version": existing.updated_at.isoformat() if existing else None})
        except ValidationError as exc:
            errors.append({"row": index, "message": " ".join(exc.messages)})
    fingerprint = json.dumps([mapping, mode, options.get("sheet"), options.get("delimiter")], sort_keys=True)
    return RegistryImport.objects.create(
        workspace=workspace, actor=actor, kind=options["kind"], plan=plan, errors=errors,
        file_hash=file_hash, mapping_hash=hashlib.sha256(fingerprint.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(hours=1),
    )


@transaction.atomic
def commit(actor, workspace_id, pk, key):
    workspace = registry.manager(actor, workspace_id)
    if not key or len(key) > 128:
        raise ValidationError("Provide an Idempotency-Key of up to 128 characters.")
    imports = RegistryImport.objects.filter(workspace=workspace, actor=actor)
    batch = imports.filter(pk=pk).first()
    if batch is None:
        raise Http404
    previous = imports.filter(commit_key=key).first()
    if previous and previous.pk == pk:
        return previous
    if previous or batch.committed_at or batch.errors or batch.expires_at <= timezone.now():
        raise registry.Conflict("Preview is invalid, expired, or already committed.")
    model = registry.model_for(batch.kind)
    for item in batch.plan:
        try:
            if item["action"] == "skip":
                existing = model.objects.filter(workspace=workspace, pk=item["id"], archived_at__isnull=True).first()
                if not existing or existing.updated_at.isoformat() != item["version"]:
                    raise registry.Conflict("Record changed.")
            else:
                registry.save(actor, workspace_id, model, item["values"], item["id"], item["version"])
        except (Http404, ValidationError) as exc:
            raise registry.Conflict(f"Row {item['row']} changed. Preview the import again.") from exc
    batch.committed_at = timezone.now()
    batch.commit_key = key
    batch.save(update_fields=["committed_at", "commit_key", "updated_at"])
    event(actor, workspace, "registry.imported", batch, rows=len(batch.plan))
    return batch
