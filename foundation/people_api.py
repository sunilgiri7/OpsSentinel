from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from . import people
from .models import AccountProfile
from .session_api import endpoint


@endpoint(["GET", "POST"], throttled=True)
def team(request, data, workspace_id):
    """List the organisation's people, or add a person with roles and site access."""
    if request.method == "POST":
        user, password = people.add_person(request.user, workspace_id, data)
        return {"user_id": user.pk, "username": user.get_username(), "temporary_password": password,
                "existing_account": password is None, "people": people.people(request.user, workspace_id)}
    return {"people": people.people(request.user, workspace_id), "you": request.user.pk,
            "you_are_owner": people.is_owner(request.user, workspace_id)}


@endpoint(["POST"], throttled=True)
def access(request, data, workspace_id, user_id):
    people.set_access(request.user, workspace_id, user_id, data)
    return {"people": people.people(request.user, workspace_id)}


@endpoint(["POST"], throttled=True)
def remove(request, data, workspace_id, user_id):
    people.deactivate(request.user, workspace_id, user_id)
    return {"people": people.people(request.user, workspace_id)}


@endpoint(["POST"], throttled=True)
def reset(request, data, workspace_id, user_id):
    user, password = people.reset_password(request.user, workspace_id, user_id)
    return {"username": user.get_username(), "temporary_password": password}


@endpoint(["POST"], throttled=True)
def change_password(request, data):
    current, new = str(data.get("current_password", "")), str(data.get("new_password", ""))
    if not request.user.check_password(current):
        raise ValidationError("Your current password is incorrect.")
    if current == new:
        raise ValidationError("Choose a new password that is different from the current one.")
    validate_password(new, request.user)
    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)
    AccountProfile.objects.filter(user=request.user).update(must_change_password=False)
    return {"changed": True}
