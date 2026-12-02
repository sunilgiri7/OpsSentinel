"""Customer team administration: create people with roles, edit access, reset passwords, guardrails."""
import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from foundation.models import Membership, Role, Site, SiteGrant
from foundation.team import create_workspace

User = get_user_model()


class TeamAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("owner@a.example", "owner@a.example", "synthetic-pass-1")
        cls.ws = create_workspace(cls.owner, "Customer A (synthetic)", "INR", "Asia/Kolkata")
        cls.site = Site.objects.create(workspace=cls.ws, name="Tower A", timezone="Asia/Kolkata")
        cls.other_owner = User.objects.create_user("owner@b.example", "owner@b.example", "synthetic-pass-2")
        cls.other = create_workspace(cls.other_owner, "Customer B (synthetic)", "INR", "Asia/Kolkata")

    def call(self, user, path, body=None, ws=None):
        self.client.force_login(user)
        url = f"/api/v1/workspaces/{(ws or self.ws).pk}/{path}"
        if body is None:
            return self.client.get(url)
        return self.client.post(url, data=json.dumps(body), content_type="application/json")

    def add(self, actor, email, roles, **scope):
        body = {"name": "Synthetic Person", "email": email, "roles": roles, "all_sites": scope.get("all_sites", True),
                "site_ids": scope.get("site_ids", [])}
        return self.call(actor, "people", body)

    def test_owner_creates_person_with_roles_and_first_login_requires_new_password(self):
        response = self.add(self.owner, "fm@a.example", ["fm", "verifier"], all_sites=False, site_ids=[str(self.site.pk)])
        self.assertEqual(response.status_code, 200, response.content)
        temp = response.json()["temporary_password"]
        person = User.objects.get(username="fm@a.example")
        self.assertEqual(set(Membership.objects.filter(user=person, active=True).values_list("role", flat=True)), {"fm", "verifier"})
        self.assertTrue(SiteGrant.objects.filter(membership__user=person, site=self.site).exists())
        self.client.logout()
        self.client.get("/api/v1/me")
        self.assertEqual(self.client.post("/api/v1/login", data=json.dumps({"username": "fm@a.example", "password": temp}),
                                          content_type="application/json").status_code, 200)
        self.assertTrue(self.client.get("/api/v1/me").json()["must_change_password"])
        weak = self.client.post("/api/v1/me/password", data=json.dumps({"current_password": temp, "new_password": "12345"}), content_type="application/json")
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post("/api/v1/me/password", data=json.dumps({"current_password": temp, "new_password": "Harbor-maintenance-42"}), content_type="application/json")
        self.assertEqual(ok.status_code, 200)
        self.assertFalse(self.client.get("/api/v1/me").json()["must_change_password"])

    def test_admin_cannot_escalate_or_touch_owners_and_others_cannot_manage(self):
        self.add(self.owner, "admin@a.example", ["admin"])
        admin = User.objects.get(username="admin@a.example")
        self.assertEqual(self.add(admin, "boss@a.example", ["owner"]).status_code, 403)
        self.assertEqual(self.call(admin, f"people/{admin.pk}/access", {"roles": ["admin", "finance"], "all_sites": True}).status_code, 403)
        self.assertEqual(self.call(admin, f"people/{self.owner.pk}/remove", {}).status_code, 403)
        self.assertEqual(self.add(admin, "worker@a.example", ["viewer"]).status_code, 200)  # admins can add workers
        self.add(self.owner, "viewer2@a.example", ["viewer"])
        viewer = User.objects.get(username="viewer2@a.example")
        self.assertEqual(self.call(viewer, "people").status_code, 403)
        self.assertEqual(self.call(self.other_owner, "people").status_code, 404)  # another customer

    def test_password_reset_cannot_take_over_another_customers_account(self):
        # Customer A adds someone who already has an account created by customer B.
        self.call(self.other_owner, "people", {"name": "Shared Person", "email": "shared@b.example", "roles": ["viewer"], "all_sites": True}, ws=self.other)
        shared = User.objects.get(username="shared@b.example")
        response = self.add(self.owner, "shared@b.example", ["viewer"])
        self.assertTrue(response.json()["existing_account"])
        self.assertIsNone(response.json()["temporary_password"])
        reset = self.call(self.owner, f"people/{shared.pk}/reset-password", {})
        self.assertEqual(reset.status_code, 400)  # not managed by customer A
        mine = self.add(self.owner, "own@a.example", ["viewer"]).json()
        self.assertEqual(self.call(self.owner, f"people/{mine['user_id']}/reset-password", {}).status_code, 200)

    def test_last_owner_is_protected_and_removal_is_immediate(self):
        self.assertEqual(self.call(self.owner, f"people/{self.owner.pk}/access", {"roles": ["admin"], "all_sites": True}).status_code, 400)
        self.add(self.owner, "temp@a.example", ["fm"])
        temp = User.objects.get(username="temp@a.example")
        self.assertEqual(self.call(self.owner, f"people/{temp.pk}/remove", {}).status_code, 200)
        self.assertEqual(self.call(temp, "overview").status_code, 404)
