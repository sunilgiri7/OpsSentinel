from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from foundation import team
from foundation.access import directory_records
from foundation.models import Membership, Role, Site, TeamEvent, VerifiedEmail


@override_settings(LOCAL_INVITES=True)
class WorkspaceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = get_user_model().objects.create_user("owner", password="demo-local-password")
        self.user = get_user_model().objects.create_user("verifier", email="verifier@example.invalid")
        self.workspace = team.create_workspace(self.owner, "Synthetic West", "INR", "Asia/Kolkata")
        self.site = Site.objects.create(workspace=self.workspace, timezone="UTC", name="Roof")
        self.prefix = f"/api/v1/workspaces/{self.workspace.pk}"

    def invite(self):
        return team.invite(self.owner, self.workspace.pk, self.user.email, Role.VERIFIER, False, [self.site.pk])

    def verify(self):
        VerifiedEmail.objects.create(user=self.user, email=self.user.email)

    def test_invitation_requires_matching_verified_identity_and_is_single_use(self):
        invite, token = self.invite()
        self.assertNotEqual(token, invite.digest)
        with self.assertRaises(ValidationError):
            team.accept(self.user, token)
        self.verify()
        with self.assertRaises(ValidationError):
            team.accept(self.owner, token)
        team.accept(self.user, token)
        with self.assertRaises(ValidationError):
            team.accept(self.user, token)
        self.assertTrue(directory_records(Site, user=self.user, workspace_id=self.workspace.pk).exists())
        self.assertEqual(TeamEvent.objects.filter(action="invite.accepted").count(), 1)

    def test_expired_revoked_and_foreign_site_denied(self):
        self.verify()
        invite, token = self.invite()
        invite.expires_at = timezone.now() - timedelta(seconds=1)
        invite.save()
        with self.assertRaises(ValidationError):
            team.accept(self.user, token)
        invite, token = self.invite()
        team.revoke_invite(self.owner, self.workspace.pk, invite.pk)
        with self.assertRaises(ValidationError):
            team.accept(self.user, token)
        other = team.create_workspace(self.owner, "Synthetic East", "USD", "UTC")
        with self.assertRaises(ValidationError):
            team.invite(self.owner, other.pk, self.user.email, Role.VERIFIER, False, [self.site.pk])

    def test_last_owner_and_revocation(self):
        member = Membership.objects.get(workspace=self.workspace)
        with self.assertRaises(ValidationError):
            team.disable_member(self.owner, self.workspace.pk, member.pk)
        self.verify()
        _, token = team.invite(self.owner, self.workspace.pk, self.user.email, Role.OWNER, True, [])
        team.accept(self.user, token)
        team.disable_member(self.user, self.workspace.pk, member.pk)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.prefix + "/team").status_code, 404)

    def test_settings_validation_and_authority(self):
        _, token = self.invite()
        self.verify()
        team.accept(self.user, token)
        with self.assertRaises(PermissionDenied):
            team.update_defaults(self.user, self.workspace.pk, {"currency": "EUR"})
        for change in ({"currency": "ZZZ"}, {"timezone": "Bogus/City"},
                       {"working_calendar": {"weekdays": [True]}}, {"locale": []},
                       {"notification_policy": {"weekly_digest": "yes"}}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                team.update_defaults(self.owner, self.workspace.pk, change)
        team.update_defaults(self.owner, self.workspace.pk, {"currency": "EUR"})
        self.workspace.refresh_from_db()
        self.assertEqual(self.workspace.currency, "EUR")

    def test_browser_session_csrf_switch_and_logout(self):
        browser = Client(enforce_csrf_checks=True)
        data = {"username": "owner", "password": "demo-local-password"}
        self.assertEqual(browser.post("/api/v1/login", data, content_type="application/json").status_code, 403)
        csrf = browser.get("/api/v1/me").json()["csrf_token"]
        response = browser.post("/api/v1/login", data, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
        rotated = response.json()["csrf_token"]
        self.assertEqual(browser.post(self.prefix + "/switch", HTTP_X_CSRFTOKEN=rotated,
                                     data={}, content_type="application/json").status_code, 200)
        self.assertEqual(browser.get("/api/v1/me").json()["workspace"], str(self.workspace.pk))
        self.assertEqual(browser.post("/api/v1/logout", data={}, content_type="application/json",
                                      HTTP_X_CSRFTOKEN=rotated).status_code, 200)
        self.assertEqual(browser.get(self.prefix + "/team").status_code, 401)

    def test_owner_can_replace_scope_and_member_cannot_escalate(self):
        self.verify()
        _, token = self.invite()
        team.accept(self.user, token)
        member = Membership.objects.get(user=self.user)
        route = self.prefix + f"/memberships/{member.pk}/scope"
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(route, {"all_sites": True}, content_type="application/json").status_code, 403)
        self.client.force_login(self.owner)
        second = Site.objects.create(workspace=self.workspace, name="Lobby", timezone="UTC")
        resp = self.client.post(route, {"all_sites": False, "site_ids": [str(second.pk)]},
                                content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertQuerySetEqual(directory_records(Site, user=self.user, workspace_id=self.workspace.pk),
                                 [second])

    def test_session_api_invite_accept_and_settings(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.prefix + "/invites", {"email": self.user.email, "role": "viewer",
                                    "all_sites": True}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.verify()
        self.client.force_login(self.user)
        payload = {"token": response.json()["local_token"]}
        self.assertEqual(self.client.post("/api/v1/invites/accept", payload, content_type="application/json").status_code, 200)
        self.assertEqual(self.client.get(self.prefix + "/settings").json()["currency"], "INR")
        self.assertEqual(self.client.get("/api/v1/workspaces?limit=0").status_code, 400)

    def test_browser_timezone_alias_on_workspace_and_site(self):
        self.client.force_login(self.owner)
        created = self.client.post("/api/v1/workspaces", {
            "name": "test", "timezone": "Asia/Calcutta", "currency": "INR",
        }, content_type="application/json")
        self.assertEqual(created.status_code, 200, created.content)
        workspace = "/api/v1/workspaces/" + created.json()["id"]
        self.assertEqual(self.client.get(workspace + "/settings").json()["timezone"], "Asia/Kolkata")
        updated = self.client.post(self.prefix + "/settings", {"timezone": "Asia/Calcutta"},
                                   content_type="application/json")
        self.assertEqual(updated.json()["timezone"], "Asia/Kolkata")
        site = self.client.post(workspace + "/sites", {"name": "HQ", "timezone": "Asia/Calcutta"},
                                content_type="application/json")
        self.assertEqual(site.json()["timezone"], "Asia/Kolkata")
