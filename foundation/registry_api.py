from django.http import Http404

from . import registry, registry_import
from .session_api import endpoint, page


@endpoint(["GET", "POST"])
def directory(request, data, workspace_id, kind):
    model = registry.model_for(kind)
    if request.method == "POST":
        return registry.snapshot(registry.save(request.user, workspace_id, model, data))
    records = registry.rows(request.user, workspace_id, model,
                            request.GET.get("archived") == "1", request.GET.get("q", ""))
    if site := request.GET.get("site_id"):
        if kind == "assets":
            records = records.filter(site_id=site)
        elif kind == "sites":
            records = records.filter(pk=site)
        else:
            records = records.none()
    result = page(records, request, ("id", "archived_at", "updated_at", *registry.FIELDS[model]))
    for item in result["items"]:
        item["version"] = item.pop("updated_at").isoformat()
    return result


@endpoint(["GET", "PATCH"])
def detail(request, data, workspace_id, kind, pk):
    model = registry.model_for(kind)
    if request.method == "PATCH":
        record = registry.save(request.user, workspace_id, model, data, pk, data.pop("version", None))
    else:
        record = registry.rows(request.user, workspace_id, model, True).filter(pk=pk).first()
        if record is None:
            raise Http404
    return registry.snapshot(record)


@endpoint(["POST"])
def archive(request, data, workspace_id, kind, pk):
    record = registry.archive(request.user, workspace_id, registry.model_for(kind), pk, data.get("version"))
    return registry.snapshot(record)


@endpoint(["POST"], upload=True)
def preview(request, data, workspace_id):
    batch = registry_import.preview(request.user, workspace_id, data, request.FILES.get("file"))
    return {"id": batch.pk, "rows": batch.plan, "errors": batch.errors, "expires_at": batch.expires_at}


@endpoint(["POST"])
def commit(request, data, workspace_id, pk):
    batch = registry_import.commit(request.user, workspace_id, pk, request.headers.get("Idempotency-Key"))
    return {"id": batch.pk, "committed_at": batch.committed_at, "rows": len(batch.plan)}


@endpoint(["GET"])
def history(request, data, workspace_id):
    from .access import can_manage_registry
    from django.core.exceptions import PermissionDenied

    if not can_manage_registry(request.user, workspace_id):
        raise PermissionDenied
    records = registry_import.RegistryImport.objects.filter(workspace_id=workspace_id, actor=request.user)
    return page(records, request, ("id", "kind", "created_at", "expires_at", "committed_at", "file_hash"))


@endpoint(["GET"])
def permissions(request, data, workspace_id):
    from .access import can_manage_registry, memberships
    from .models import Role

    roles = memberships(request.user, workspace_id)
    if not roles.exists():
        raise Http404
    return {"manage": can_manage_registry(request.user, workspace_id),
            "export": roles.filter(role__in=(Role.OWNER, Role.ADMIN, Role.AUDITOR)).exists(),
            "team": roles.filter(role=Role.OWNER, all_sites=True).exists(),
            "all_sites": roles.filter(all_sites=True).exists()}


@endpoint(["POST"])
def verify_contact(request, data, workspace_id, pk):
    from .session_api import string
    method = string(data, "method")
    return registry.snapshot(registry.verify_contact(request.user, workspace_id, pk, data.get("version"), method))


def download(request, workspace_id, kind, template=False):
    import csv
    from django.http import HttpResponse
    from .session_api import failure
    from .access import memberships
    from .models import Role

    if request.method != "GET":
        return failure("METHOD", "Use GET.", 405)
    if not request.user.is_authenticated:
        return failure("AUTH_REQUIRED", "Sign in to continue.", 401)
    model = registry.model_for(kind)
    roles = memberships(request.user, workspace_id)
    if not roles.exists():
        raise Http404
    fields = registry.FIELDS[model]
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Cache-Control"] = "private, no-store"
    response["Content-Disposition"] = f'attachment; filename="{kind}.csv"'
    writer = csv.writer(response)
    if template:
        writer.writerow([{"site_id": "site", "vendor_id": "vendor"}.get(f, f) for f in fields])
        return response
    writer.writerow(fields)
    # Limit exported rows to the scope of the role that grants export.
    exporting = roles.filter(role__in=[Role.OWNER, Role.ADMIN, Role.AUDITOR])
    if not exporting.exists():
        return failure("FORBIDDEN", "Export access required.", 403)
    records = registry.rows(request.user, workspace_id, model,
                            archived=request.GET.get("archived") == "1", query=request.GET.get("q", ""))
    if site_id := request.GET.get("site_id"):
        from uuid import UUID
        try:
            site_id = UUID(site_id)
        except ValueError:
            return failure("INVALID", "Invalid site filter.", 400)
        if kind == "assets":
            records = records.filter(site_id=site_id)
        elif kind == "sites":
            records = records.filter(pk=site_id)
        else:
            records = records.none()
    if not exporting.filter(all_sites=True).exists():
        from .models import SiteGrant, Site, Asset
        if model not in (Site, Asset):
            records = records.none()
        else:
            grants = SiteGrant.objects.filter(workspace_id=workspace_id, membership__in=exporting)
            key = "pk__in" if model is Site else "site_id__in"
            records = records.filter(**{key: grants.values("site_id")})
    for row in records.order_by("pk").values_list(*fields).iterator():
        cells = []
        for value in row:
            text = "|".join(value) if isinstance(value, list) else str(value or "")
            cells.append("'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text)
        writer.writerow(cells)
    from .models import TeamEvent
    TeamEvent.objects.create(workspace_id=workspace_id, actor=request.user, subject=workspace_id,
                             action="registry.exported", details={"kind": kind})
    return response


@endpoint(["GET", "POST"])
def mappings(request, data, workspace_id, kind, pk):
    from django.db import transaction
    from .models import ExternalMapping
    from .team import event

    model = registry.model_for(kind)
    field = {"sites": "site", "assets": "asset", "vendors": "vendor", "contacts": "contact"}[kind]
    with transaction.atomic():
        workspace = registry.manager(request.user, workspace_id)
        target = registry.rows(request.user, workspace_id, model, request.method == "GET").filter(pk=pk).first()
        if target is None:
            raise Http404
        links = ExternalMapping.objects.filter(workspace=workspace, kind=kind)
        if request.method == "GET":
            return page(links.filter(**{field: target}), request, ("id", "source", "external_id", "updated_at"))
        from .session_api import string
        source = string(data,"source").strip()
        external_id = string(data,"external_id").strip()
        link = links.filter(source=source, external_id=external_id).first()
        before = None
        if link:
            before = str(getattr(link, field + "_id"))
            if before == str(target.pk):
                return {"id": link.pk, "target": target.pk}
            if data.get("previous_target") != before:
                raise registry.Conflict("Mapping changed. Confirm the previous target to reassign.")
        else:
            link = ExternalMapping(workspace=workspace, source=source, external_id=external_id, kind=kind)
        setattr(link, field, target)
        link.full_clean(exclude=[name for name in ("site","vendor","asset","contact") if name != field])
        link.save()
        event(request.user, workspace, "registry.mapping", link, source=source, external_id=external_id,
              previous=before, target=str(pk), kind=kind)
        return {"id": link.pk, "target": target.pk}
