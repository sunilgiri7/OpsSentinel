from django.urls import path

from . import people_api
from . import session_api as api

workspace = "workspaces/<uuid:workspace_id>/"
urlpatterns = [
    path("me", api.session),
    path("login", api.sign_in),
    path("logout", api.sign_out),
    path("workspaces", api.workspaces),
    path(workspace + "switch", api.switch),
    path(workspace + "settings", api.defaults),
    path(workspace + "team", api.members),
    path(workspace + "invites", api.invite),
    path(workspace + "invites/<uuid:invitation_id>/revoke", api.revoke),
    path(workspace + "memberships/<uuid:membership_id>/scope", api.change_scope),
    path(workspace + "memberships/<uuid:membership_id>/disable", api.disable),
    path("invites/accept", api.accept),
    path("me/password", people_api.change_password),
    path(workspace + "people", people_api.team),
    path(workspace + "people/<int:user_id>/access", people_api.access),
    path(workspace + "people/<int:user_id>/remove", people_api.remove),
    path(workspace + "people/<int:user_id>/reset-password", people_api.reset),
]

from . import registry_api

urlpatterns += [
    path(workspace + "permissions", registry_api.permissions),
    path(workspace + "contacts/<uuid:pk>/verify", registry_api.verify_contact),
    path(workspace + "imports", registry_api.history),
    path(workspace + "imports/preview", registry_api.preview),
    path(workspace + "imports/<uuid:pk>/commit", registry_api.commit),
    path(workspace + "<slug:kind>/<uuid:pk>/mappings", registry_api.mappings),
    path(workspace + "<slug:kind>/template.csv", registry_api.download, {"template": True}),
    path(workspace + "<slug:kind>/export.csv", registry_api.download),
    path(workspace + "<slug:kind>", registry_api.directory),
    path(workspace + "<slug:kind>/<uuid:pk>", registry_api.detail),
    path(workspace + "<slug:kind>/<uuid:pk>/archive", registry_api.archive),
]
