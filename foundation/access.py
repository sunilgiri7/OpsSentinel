from django.db.models import Exists, OuterRef, Q

from .models import Asset, Membership, Role, Site, SiteGrant, Vendor, VendorContact


WORKSPACE_ROLES = (Role.OWNER, Role.ADMIN)
REGISTRY_MODELS = (Site, Asset, Vendor, VendorContact)


def memberships(user, workspace_id):
    if not user.is_authenticated or not user.is_active:
        return Membership.objects.none()
    return Membership.objects.filter(
        workspace_id=workspace_id, user=user, user__is_active=True, active=True
    )


def can_manage_registry(user, workspace_id):
    return memberships(user, workspace_id).filter(
        role__in=WORKSPACE_ROLES, all_sites=True
    ).exists()


def directory_records(model, *, user, workspace_id, include_archived=False):
    if model not in REGISTRY_MODELS:
        raise ValueError("Unsupported directory model")
    records = model.objects.filter(workspace_id=workspace_id)
    if not include_archived:
        records = records.filter(archived_at__isnull=True)
    if model is Asset:
        records = records.filter(site__workspace_id=workspace_id)
        if not include_archived:
            records = records.filter(site__archived_at__isnull=True)
    if model is VendorContact:
        records = records.filter(vendor__workspace_id=workspace_id)
        if not include_archived:
            records = records.filter(vendor__archived_at__isnull=True)

    member_roles = memberships(user, workspace_id)
    all_sites = Exists(member_roles.filter(all_sites=True))
    if model in (Vendor, VendorContact):
        return records.filter(all_sites)
    site_field = "pk" if model is Site else "site_id"
    granted_site = Exists(SiteGrant.objects.filter(
        workspace_id=workspace_id,
        membership__in=member_roles,
        site_id=OuterRef(site_field),
    ))
    return records.alias(
        workspace_access=all_sites, site_access=granted_site
    ).filter(Q(workspace_access=True) | Q(site_access=True))
