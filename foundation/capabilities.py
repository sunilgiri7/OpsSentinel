"""Capability-based authorization shared by every domain module.

A capability is granted by a role; its site scope comes from the *same* membership row
(blueprint §2.3). A finance/all-sites membership never widens an FM/site-A membership.
"""
from django.core.exceptions import PermissionDenied
from django.http import Http404

from .access import memberships
from .models import Role, SiteGrant

ALL = "all"
R = Role
CAPABILITIES = {
    "view": set(Role.values),
    "contract.edit": {R.OWNER, R.ADMIN, R.FACILITIES},
    "contract.approve": {R.OWNER, R.ADMIN, R.FACILITIES},
    "evidence.add": {R.OWNER, R.ADMIN, R.FACILITIES, R.VERIFIER},
    "evidence.confirm": {R.OWNER, R.FACILITIES, R.VERIFIER},
    "case.manage": {R.OWNER, R.ADMIN, R.FACILITIES},
    "finance.review": {R.FINANCE},
    "invoice.add": {R.OWNER, R.ADMIN, R.FACILITIES, R.FINANCE},
    "action.draft": {R.OWNER, R.ADMIN, R.FACILITIES, R.FINANCE},
    "action.approve": {R.OWNER, R.FACILITIES},
    "agent.control": {R.OWNER, R.ADMIN},
    "team.manage": {R.OWNER, R.ADMIN},
    "export": {R.OWNER, R.ADMIN, R.AUDITOR},
}


def require_member(user, workspace_id):
    """Any active membership; otherwise the workspace does not exist for this caller."""
    if not memberships(user, workspace_id).exists():
        raise Http404
    return True


def site_scope(user, workspace_id, capability):
    """Return ALL, or the frozenset of site IDs where `capability` applies.

    Raises PermissionDenied when the member holds no role granting the capability.
    Raises Http404 when the caller is not a member at all (no existence leak).
    """
    require_member(user, workspace_id)
    rows = memberships(user, workspace_id).filter(role__in=CAPABILITIES[capability])
    if not rows.exists():
        raise PermissionDenied
    if rows.filter(all_sites=True).exists():
        return ALL
    return frozenset(SiteGrant.objects.filter(
        workspace_id=workspace_id, membership__in=rows
    ).values_list("site_id", flat=True))


def can(user, workspace_id, capability, site_ids=()):
    try:
        scope = site_scope(user, workspace_id, capability)
    except (PermissionDenied, Http404):
        return False
    return covers(scope, site_ids)


def covers(scope, site_ids):
    """True when the scope includes every site. Site-less (workspace-level) subjects need ALL."""
    if scope == ALL:
        return True
    ids = [s for s in site_ids if s is not None]
    if len(ids) != len(list(site_ids)) or not ids:
        return False
    return set(ids) <= set(scope)


def require(user, workspace_id, capability, site_ids=()):
    scope = site_scope(user, workspace_id, capability)
    if not covers(scope, list(site_ids)):
        raise PermissionDenied
    return scope


def filter_sites(queryset, scope, field="site_id"):
    """Restrict a queryset to a site scope. Records without a site require workspace-wide scope."""
    if scope == ALL:
        return queryset
    return queryset.filter(**{f"{field}__in": scope})


def capability_map(user, workspace_id):
    result = {}
    for name in CAPABILITIES:
        try:
            scope = site_scope(user, workspace_id, name)
        except (PermissionDenied, Http404):
            result[name] = False
            continue
        result[name] = "all" if scope == ALL else sorted(map(str, scope))
    return result
