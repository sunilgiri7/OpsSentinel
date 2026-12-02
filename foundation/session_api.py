import json
from functools import wraps
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.cache import never_cache

from . import team
from .registry import Conflict
from .access import memberships
from .models import Membership, Workspace


def failure(code, message, status):
    return JsonResponse({
        "code": code, "message": message, "field_errors": {},
        "request_id": str(uuid4()), "retryable": status == 429,
    }, status=status)


def csrf_failure(request, reason=""):
    return failure("CSRF_FAILED", "Refresh the session and retry.", 403)


def endpoint(methods, *, public=False, throttled=False, upload=False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def handle(request, **kwargs):
            if request.method not in methods:
                response = failure("METHOD", "Unsupported method.", 405)
                response["Allow"] = ", ".join(methods)
                return response
            if not public and not request.user.is_authenticated:
                return failure("AUTH_REQUIRED", "Sign in to continue.", 401)
            if throttled and request.method == "POST":
                key = f"team-api:{view.__name__}:{request.user.pk or request.META.get('REMOTE_ADDR')}"
                cache.add(key, 0, timeout=60)
                try:
                    attempts = cache.incr(key)
                except ValueError:  # The window expired between add and increment.
                    attempts = 1
                if attempts > 20:
                    return failure("RATE_LIMIT", "Try again in one minute.", 429)
            try:
                data = {}
                if request.method in ("POST", "PATCH"):
                    data = request.POST.dict() if upload else json.loads(request.body or b"{}")
                    if not isinstance(data, dict):
                        raise ValidationError("Expected a JSON object.")
                result = view(request, data, **kwargs)
                return JsonResponse(result)
            except (KeyError, UnicodeError, json.JSONDecodeError):
                return failure("INVALID", "Check the request fields.", 400)
            except Conflict as exc:
                return failure("CONFLICT", " ".join(exc.messages), 409)
            except ValidationError as exc:
                return failure("INVALID", " ".join(exc.messages), 400)
            except PermissionDenied:
                return failure("FORBIDDEN", "Insufficient access.", 403)
            except Http404:
                return failure("NOT_FOUND", "Record unavailable.", 404)
        return handle
    return decorate


def string(data, key):
    value = data[key]
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"Enter a value for {key}.")
    return value


@endpoint(["GET"], public=True)
def session(request, data):
    result = {"csrf_token": get_token(request), "authenticated": request.user.is_authenticated}
    if request.user.is_authenticated:
        selected = request.session.get("workspace")
        result["workspace"] = selected if selected and memberships(request.user, selected).exists() else None
        result["username"] = request.user.get_username()
        result["user_id"] = request.user.pk
        result["name"] = request.user.get_full_name() or request.user.get_username()
        profile = getattr(request.user, "profile", None)
        result["must_change_password"] = bool(profile and profile.must_change_password)
    return result


@endpoint(["POST"], public=True, throttled=True)
def sign_in(request, data):
    user = authenticate(request, username=string(data, "username"), password=string(data, "password"))
    if user is None:
        raise PermissionDenied
    login(request, user)
    return {"csrf_token": get_token(request)}


@endpoint(["POST"])
def sign_out(request, data):
    logout(request)
    return {"authenticated": False}


def page(rows, request, fields):
    try:
        limit = int(request.GET.get("limit", 50))
        if not 1 <= limit <= 100:
            raise ValueError
        if cursor := request.GET.get("cursor"):
            rows = rows.filter(pk__gt=UUID(cursor))
    except ValueError as exc:
        raise ValidationError("Invalid page size or cursor.") from exc
    items = list(rows.order_by("pk").values(*fields)[:limit + 1])
    return {
        "items": items[:limit],
        "next_cursor": str(items[limit - 1]["id"]) if len(items) > limit else None,
        "as_of": timezone.now(),
    }


@endpoint(["GET", "POST"])
def workspaces(request, data):
    if request.method == "GET":
        rows = Workspace.objects.filter(
            membership__active=True, membership__user=request.user
        ).distinct().order_by("name", "pk")
        return page(rows, request, ("id", "name"))
    workspace = team.create_workspace(
        request.user, string(data, "name"), string(data, "currency"),
        string(data, "timezone"), data.get("locale", "en"),
    )
    request.session["workspace"] = str(workspace.pk)
    return {"id": workspace.pk, "name": workspace.name}


@endpoint(["POST"])
def switch(request, data, workspace_id):
    if not memberships(request.user, workspace_id).exists():
        raise Http404
    request.session["workspace"] = str(workspace_id)
    return {"workspace": workspace_id}


@endpoint(["GET"])
def members(request, data, workspace_id):
    if not memberships(request.user, workspace_id).exists():
        raise Http404
    workspace = Workspace.objects.get(pk=workspace_id)
    team.require_owner(request.user, workspace)
    rows = Membership.objects.filter(workspace=workspace).order_by("pk")
    return page(rows, request, ("id", "role", "all_sites", "active", "user__username"))


@endpoint(["POST"], throttled=True)
def invite(request, data, workspace_id):
    if not settings.LOCAL_INVITES:
        raise ValidationError("Local invitation delivery is disabled.")
    invitation, token = team.invite(
        request.user, workspace_id, string(data, "email"), string(data, "role"),
        data["all_sites"], data.get("site_ids", []),
    )
    return {"id": invitation.pk, "expires_at": invitation.expires_at, "local_token": token}


@endpoint(["POST"], throttled=True)
def accept(request, data):
    workspace = team.accept(request.user, string(data, "token"))
    request.session["workspace"] = str(workspace.pk)
    return {"workspace": workspace.pk}


@endpoint(["POST"])
def revoke(request, data, workspace_id, invitation_id):
    team.revoke_invite(request.user, workspace_id, invitation_id)
    return {"revoked": True}


@endpoint(["POST"])
def disable(request, data, workspace_id, membership_id):
    team.disable_member(request.user, workspace_id, membership_id)
    return {"active": False}


@endpoint(["GET", "POST"])
def defaults(request, data, workspace_id):
    if not memberships(request.user, workspace_id).exists():
        raise Http404
    workspace = (
        team.update_defaults(request.user, workspace_id, data)
        if request.method == "POST" else Workspace.objects.get(pk=workspace_id)
    )
    return {key: getattr(workspace, key) for key in (
        "timezone", "locale", "currency", "working_calendar", "notification_policy"
    )}


@endpoint(["POST"])
def change_scope(request, data, workspace_id, membership_id):
    team.change_scope(request.user, workspace_id, membership_id, data["all_sites"], data.get("site_ids", []))
    return {"id": membership_id, "all_sites": data["all_sites"], "site_ids": data.get("site_ids", [])}
