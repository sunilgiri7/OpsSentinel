"""Customer team administration: owners and administrators manage their own organisation's people.

Guardrails (multi-tenant safety):
  * Only owners and workspace-wide administrators manage the team.
  * Administrators cannot grant, change or remove the owner role, and cannot edit their own access.
  * Passwords can be reset only for accounts this workspace created that belong to no other customer.
  * The last active owner can never be removed. Every change is recorded in the team history.
"""
import secrets
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import Http404

from .access import memberships
from .models import AccountProfile, Membership, Role, SiteGrant
from .registry import Conflict
from .team import event, locked_workspace, scope

User = get_user_model()
MANAGERS = (Role.OWNER, Role.ADMIN)


def is_owner(actor, workspace_id):
    return memberships(actor, workspace_id).filter(role=Role.OWNER, all_sites=True).exists()


def can_manage(actor, workspace_id):
    return memberships(actor, workspace_id).filter(role__in=MANAGERS, all_sites=True).exists()


def require_manager(actor, workspace_id):
    if not memberships(actor, workspace_id).exists():
        raise Http404
    if not can_manage(actor, workspace_id):
        raise PermissionDenied


def temporary_password():
    return f"{secrets.token_urlsafe(6)}-{secrets.token_urlsafe(6)}"


def managed_here(user, workspace_id):
    profile = getattr(user, "profile", None)
    if profile is None or profile.home_workspace_id != UUID(str(workspace_id)):
        return False
    return not Membership.objects.filter(user=user, active=True).exclude(workspace_id=workspace_id).exists()


def person_row(user, rows, workspace_id):
    grants = {}
    for grant in SiteGrant.objects.filter(membership__in=rows).select_related("site"):
        grants.setdefault(grant.membership_id, []).append({"id": str(grant.site_id), "name": grant.site.name})
    active = [m for m in rows if m.active]
    sites = {}
    for m in active:
        for site in grants.get(m.pk, []):
            sites[site["id"]] = site["name"]
    return {
        "user_id": user.pk, "name": user.get_full_name() or user.get_username(), "email": user.email,
        "username": user.get_username(), "last_login": user.last_login, "active": bool(active) and user.is_active,
        "roles": sorted({m.role for m in active}), "all_sites": any(m.all_sites for m in active),
        "sites": [{"id": k, "name": v} for k, v in sorted(sites.items(), key=lambda x: x[1])],
        "can_reset_password": managed_here(user, workspace_id),
        "must_change_password": bool(getattr(getattr(user, "profile", None), "must_change_password", False)),
    }


def people(actor, workspace_id):
    require_manager(actor, workspace_id)
    rows = Membership.objects.filter(workspace_id=workspace_id).select_related("user", "user__profile").order_by("user__first_name", "user__username")
    by_user = {}
    for m in rows:
        by_user.setdefault(m.user_id, (m.user, []))[1].append(m)
    result = [person_row(user, ms, workspace_id) for user, ms in by_user.values()]
    return sorted(result, key=lambda p: (not p["active"], p["name"].casefold()))


def clean_roles(actor, workspace, roles, all_sites, site_ids):
    if not isinstance(roles, list) or not roles or any(r not in Role.values for r in roles):
        raise ValidationError("Choose at least one role.")
    roles = sorted(set(roles))
    if Role.OWNER in roles and not is_owner(actor, workspace.pk):
        raise PermissionDenied
    ids = None
    for role in roles:
        ids = scope(workspace, role, Role.OWNER in roles or all_sites, [] if (Role.OWNER in roles or all_sites) else site_ids)
    return roles, (Role.OWNER in roles or all_sites), ids or []


def apply_access(workspace, user, roles, all_sites, site_ids):
    existing = {m.role: m for m in Membership.objects.filter(workspace=workspace, user=user)}
    for role in Role.values:
        member = existing.get(role)
        if role in roles:
            if member is None:
                member = Membership.objects.create(workspace=workspace, user=user, role=role, all_sites=all_sites)
            member.active, member.all_sites = True, all_sites
            member.save(update_fields=["active", "all_sites", "updated_at"])
            SiteGrant.objects.filter(membership=member).exclude(site_id__in=site_ids).delete()
            have = set(map(str, SiteGrant.objects.filter(membership=member).values_list("site_id", flat=True)))
            SiteGrant.objects.bulk_create([SiteGrant(workspace=workspace, membership=member, site_id=s)
                                           for s in site_ids if s not in have])
        elif member is not None and member.active:
            member.active = False
            member.save(update_fields=["active", "updated_at"])
    owners = Membership.objects.filter(workspace=workspace, role=Role.OWNER, active=True, all_sites=True, user__is_active=True)
    if not owners.exists():
        raise ValidationError("A workspace must keep at least one owner. Make someone else an owner first.")


@transaction.atomic
def add_person(actor, workspace_id, data):
    workspace = locked_workspace(actor, workspace_id)
    require_manager(actor, workspace_id)
    email = str(data.get("email", "")).strip().lower()
    name = " ".join(str(data.get("name", "")).split())[:150]
    validate_email(email)
    if not name:
        raise ValidationError("Enter the person's name.")
    roles, all_sites, site_ids = clean_roles(actor, workspace, data.get("roles"), data.get("all_sites") is True, data.get("site_ids") or [])
    user = User.objects.filter(email__iexact=email).first() or User.objects.filter(username__iexact=email).first()
    password = None
    if user is not None:
        if user == actor:
            raise ValidationError("You are already in this workspace.")
        if Membership.objects.filter(workspace=workspace, user=user, active=True).exists():
            raise Conflict("This person is already in your team. Edit their access instead.")
    else:
        first, _, last = name.partition(" ")
        password = temporary_password()
        user = User.objects.create_user(username=email, email=email, password=password, first_name=first[:150], last_name=last[:150])
        AccountProfile.objects.create(user=user, must_change_password=True, home_workspace=workspace)
    apply_access(workspace, user, roles, all_sites, site_ids)
    event(actor, workspace, "team.person_added", UserRef(user), roles=roles, all_sites=all_sites, sites=site_ids,
          new_account=password is not None)
    return user, password


class UserRef:
    """TeamEvent stores a UUID subject; users have integer keys, so record a stable derived UUID."""
    def __init__(self, user):
        self.pk = UUID(int=user.pk)


def target(workspace, user_id):
    user = User.objects.filter(pk=user_id, membership__workspace=workspace).distinct().first()
    if user is None:
        raise Http404
    return user


@transaction.atomic
def set_access(actor, workspace_id, user_id, data):
    workspace = locked_workspace(actor, workspace_id)
    require_manager(actor, workspace_id)
    user = target(workspace, user_id)
    owner = is_owner(actor, workspace_id)
    if user == actor and not owner:
        raise PermissionDenied  # no self-escalation
    if Membership.objects.filter(workspace=workspace, user=user, role=Role.OWNER, active=True).exists() and not owner:
        raise PermissionDenied
    roles, all_sites, site_ids = clean_roles(actor, workspace, data.get("roles"), data.get("all_sites") is True, data.get("site_ids") or [])
    if "name" in data and managed_here(user, workspace_id):
        first, _, last = " ".join(str(data["name"]).split()).partition(" ")
        if first:
            user.first_name, user.last_name = first[:150], last[:150]
            user.save(update_fields=["first_name", "last_name"])
    apply_access(workspace, user, roles, all_sites, site_ids)
    event(actor, workspace, "team.access_changed", UserRef(user), roles=roles, all_sites=all_sites, sites=site_ids)
    return user


@transaction.atomic
def deactivate(actor, workspace_id, user_id):
    workspace = locked_workspace(actor, workspace_id)
    require_manager(actor, workspace_id)
    user = target(workspace, user_id)
    if user == actor:
        raise ValidationError("You can't remove yourself. Ask another owner.")
    if Membership.objects.filter(workspace=workspace, user=user, role=Role.OWNER, active=True).exists() and not is_owner(actor, workspace_id):
        raise PermissionDenied
    Membership.objects.filter(workspace=workspace, user=user).update(active=False)
    if not Membership.objects.filter(workspace=workspace, role=Role.OWNER, active=True, all_sites=True, user__is_active=True).exists():
        raise ValidationError("A workspace must keep at least one owner.")
    event(actor, workspace, "team.person_removed", UserRef(user))


@transaction.atomic
def reset_password(actor, workspace_id, user_id):
    workspace = locked_workspace(actor, workspace_id)
    require_manager(actor, workspace_id)
    user = target(workspace, user_id)
    if user == actor:
        raise ValidationError("Change your own password from your account menu.")
    if not managed_here(user, workspace_id):
        raise ValidationError("This person signs in with an account your organisation doesn't manage, so you can't reset it. "
                              "Ask them to reset it themselves.")
    if Membership.objects.filter(workspace=workspace, user=user, role=Role.OWNER, active=True).exists() and not is_owner(actor, workspace_id):
        raise PermissionDenied
    password = temporary_password()
    user.set_password(password)
    user.save(update_fields=["password"])  # signs the person out of existing sessions
    AccountProfile.objects.filter(user=user).update(must_change_password=True)
    event(actor, workspace, "team.password_reset", UserRef(user))
    return user, password

