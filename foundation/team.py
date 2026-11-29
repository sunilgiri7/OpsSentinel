import hashlib
import secrets
from datetime import timedelta
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from .access import memberships
from .defaults import validate_defaults
from .models import Invitation, Membership, Role, Site, SiteGrant, TeamEvent, VerifiedEmail, Workspace, normalize_timezone


def event(actor, workspace, action, subject, **details):
    TeamEvent.objects.create(
        actor=actor, workspace=workspace, action=action, subject=subject.pk, details=details
    )


def require_owner(actor, workspace):
    if not memberships(actor, workspace.pk).filter(role=Role.OWNER, all_sites=True).exists():
        raise PermissionDenied


def locked_workspace(actor, workspace_id):
    workspace = Workspace.objects.select_for_update().filter(pk=workspace_id).first()
    if workspace is None or not memberships(actor, workspace_id).exists():
        raise Http404
    return workspace


def scope(workspace, role, all_sites, site_ids):
    if role not in Role.values or type(all_sites) is not bool or not isinstance(site_ids, list):
        raise ValidationError("Invalid role or scope.")
    try:
        ids = {UUID(str(value)) for value in site_ids}
    except ValueError as exc:
        raise ValidationError("Invalid site identifier.") from exc
    if all_sites == bool(ids) or (role == Role.OWNER and not all_sites):
        raise ValidationError("Select workspace-wide access or specific sites. Owners require workspace-wide access.")
    if Site.objects.filter(workspace=workspace, archived_at__isnull=True, pk__in=ids).count() != len(ids):
        raise ValidationError("One or more sites are unavailable.")
    return sorted(map(str, ids))


@transaction.atomic
def create_workspace(actor, name, currency, timezone_name, locale="en"):
    if not actor.is_authenticated or not get_user_model().objects.filter(pk=actor.pk, is_active=True).exists():
        raise PermissionDenied
    validate_defaults(currency, locale, {}, {})
    workspace = Workspace(name=name, currency=currency, timezone=normalize_timezone(timezone_name), locale=locale)
    workspace.full_clean()
    workspace.save()
    Membership.objects.create(workspace=workspace, user=actor, role=Role.OWNER, all_sites=True)
    event(actor, workspace, "workspace.created", workspace)
    return workspace


@transaction.atomic
def invite(actor, workspace_id, email, role, all_sites, site_ids):
    workspace = locked_workspace(actor, workspace_id)
    require_owner(actor, workspace)
    validate_email(email)
    if email.strip().casefold() == actor.email.strip().casefold():
        raise ValidationError("Invite a different team member.")
    ids = scope(workspace, role, all_sites, site_ids)
    token = secrets.token_urlsafe(32)
    invitation = Invitation.objects.create(
        workspace=workspace, issued_by=actor, email=email.strip().casefold(), role=role,
        all_sites=all_sites, site_ids=ids, expires_at=timezone.now() + timedelta(days=7),
        digest=hashlib.sha256(token.encode()).hexdigest(),
    )
    event(actor, workspace, "invite.created", invitation, role=role, all_sites=all_sites, sites=ids)
    return invitation, token


@transaction.atomic
def revoke_invite(actor, workspace_id, invitation_id):
    workspace = locked_workspace(actor, workspace_id)
    require_owner(actor, workspace)
    invitation = Invitation.objects.filter(workspace=workspace, pk=invitation_id).first()
    if invitation is None:
        raise Http404
    if invitation.accepted_at or invitation.revoked_at:
        raise ValidationError("Invitation already closed.")
    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=["revoked_at", "updated_at"])
    event(actor, workspace, "invite.revoked", invitation)


@transaction.atomic
def accept(actor, token):
    invalid = ValidationError("Invitation is unavailable.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    pending = Invitation.objects.filter(digest=digest)
    workspace_id = pending.values_list("workspace_id", flat=True).first()
    if workspace_id is None:
        raise invalid
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    invitation = pending.select_for_update().get()
    verified = VerifiedEmail.objects.filter(
        user=actor, user__is_active=True, user__email__iexact=invitation.email,
        email=invitation.email,
    ).exists()
    if not verified or invitation.accepted_at or invitation.revoked_at or invitation.expires_at <= timezone.now():
        raise invalid
    require_owner(invitation.issued_by, workspace)
    ids = scope(workspace, invitation.role, invitation.all_sites, invitation.site_ids)
    member, created = Membership.objects.get_or_create(
        workspace=workspace, user=actor, role=invitation.role,
        defaults={"all_sites": invitation.all_sites},
    )
    if not created and member.active:
        raise ValidationError("This role is already active.")
    member.all_sites = invitation.all_sites
    member.active = True
    member.save()
    SiteGrant.objects.filter(membership=member).delete()
    SiteGrant.objects.bulk_create([
        SiteGrant(workspace=workspace, membership=member, site_id=site_id) for site_id in ids
    ])
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at", "updated_at"])
    event(actor, workspace, "invite.accepted", invitation, membership=str(member.pk))
    return workspace


@transaction.atomic
def disable_member(actor, workspace_id, membership_id):
    workspace = locked_workspace(actor, workspace_id)
    require_owner(actor, workspace)
    member = Membership.objects.filter(workspace=workspace, pk=membership_id, active=True).first()
    if member is None:
        raise Http404
    if member.role == Role.OWNER and not Membership.objects.filter(
        workspace=workspace, role=Role.OWNER, active=True, all_sites=True, user__is_active=True
    ).exclude(pk=member.pk).exists():
        raise ValidationError("Assign another workspace owner first.")
    member.active = False
    member.save(update_fields=["active", "updated_at"])
    # A previously issued invitation must not restore a deliberately revoked role.
    Invitation.objects.filter(
        workspace=workspace, email__iexact=member.user.email, role=member.role,
        accepted_at__isnull=True, revoked_at__isnull=True,
    ).update(revoked_at=timezone.now())
    event(actor, workspace, "membership.disabled", member)


@transaction.atomic
def update_defaults(actor, workspace_id, changes):
    workspace = locked_workspace(actor, workspace_id)
    if not memberships(actor, workspace_id).filter(role__in=(Role.OWNER, Role.ADMIN), all_sites=True).exists():
        raise PermissionDenied
    fields = {"currency", "timezone", "locale", "working_calendar", "notification_policy"}
    if not changes or changes.keys() - fields:
        raise ValidationError("Unknown or missing settings.")
    if "timezone" in changes:
        changes = {**changes, "timezone": normalize_timezone(changes["timezone"])}
    before = {key: getattr(workspace, key) for key in changes}
    for key, value in changes.items():
        setattr(workspace, key, value)
    validate_defaults(workspace.currency, workspace.locale, workspace.working_calendar, workspace.notification_policy)
    if not isinstance(workspace.timezone, str):
        raise ValidationError("Enter a timezone.")
    workspace.full_clean()
    workspace.save(update_fields=[*changes, "updated_at"])
    event(actor, workspace, "workspace.settings", workspace, before=before, after=changes)
    return workspace


@transaction.atomic
def change_scope(actor, workspace_id, membership_id, all_sites, site_ids):
    workspace = locked_workspace(actor, workspace_id)
    require_owner(actor, workspace)
    member = Membership.objects.filter(workspace=workspace, pk=membership_id, active=True).first()
    if member is None:
        raise Http404
    ids = scope(workspace, member.role, all_sites, site_ids)
    previous = list(SiteGrant.objects.filter(membership=member).values_list("site_id", flat=True))
    before = {"all_sites": member.all_sites, "site_ids": sorted(map(str, previous))}
    SiteGrant.objects.filter(membership=member).exclude(site_id__in=ids).delete()
    new_ids = set(ids) - set(before["site_ids"])
    SiteGrant.objects.bulk_create([
        SiteGrant(workspace=workspace, membership=member, site_id=site_id) for site_id in new_ids
    ])
    member.all_sites = all_sites
    member.save(update_fields=["all_sites", "updated_at"])
    event(actor, workspace, "membership.scope", member, before=before,
          after={"all_sites": all_sites, "site_ids": ids})
