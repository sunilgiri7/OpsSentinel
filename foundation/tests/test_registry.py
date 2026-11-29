from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from foundation import team
from foundation.models import Asset, Membership, Role, Site, SiteGrant, VendorContact
from foundation.registry import save


class RegistryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner")
        cls.viewer = users.create_user("viewer")
        cls.workspace = team.create_workspace(cls.owner, "West", "INR", "UTC")
        other = team.create_workspace(cls.owner, "East", "INR", "UTC")
        cls.foreign = save(cls.owner, other.pk, Site, {"name": "East", "timezone": "UTC"})
        cls.site = save(cls.owner, cls.workspace.pk, Site, {"name": "West", "timezone": "UTC"})
        cls.member = Membership.objects.create(workspace=cls.workspace, user=cls.viewer, role=Role.VIEWER)
        SiteGrant.objects.create(workspace=cls.workspace, membership=cls.member, site=cls.site)
        cls.base = f"/api/v1/workspaces/{cls.workspace.pk}/"

    def setUp(self):
        self.client.force_login(self.owner)

    def post(self, route, data, **kw):
        return self.client.post(self.base + route, data, content_type="application/json", **kw)

    def asset(self, site):
        return {"name": "Roof unit", "external_id": "AHU-1", "aliases": ["West fan"],
                "equipment_type": "AHU", "site_id": str(site.pk)}

    def test_scope_search_archive_and_conflict(self):
        self.assertEqual(self.post("assets", self.asset(self.foreign)).status_code, 400)
        created = self.post("assets", self.asset(self.site)).json()
        route = "assets/" + created["id"]
        self.assertEqual(self.post("assets", self.asset(self.site)).status_code, 400)
        self.assertEqual(self.client.get(self.base + "assets?q=west").json()["items"][0]["id"], created["id"])
        edited = self.client.patch(self.base + route, {"name": "Roof AHU", "version": created["version"]},
                                   content_type="application/json").json()
        self.assertEqual(self.post(route + "/archive", {"version": created["version"]}).status_code, 409)
        site_route = f"sites/{self.site.pk}/archive"
        self.assertEqual(self.post(site_route, {"version": self.site.updated_at.isoformat()}).status_code, 409)
        self.assertEqual(self.post(route + "/archive", {"version": edited["version"]}).status_code, 200)
        self.assertEqual(self.client.get(self.base + "assets").json()["items"], [])
        self.assertEqual(self.client.get(self.base + route).json()["name"], "Roof AHU")

    def test_foreign_and_read_only_paths(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.base + f"sites/{self.foreign.pk}").status_code, 404)
        self.assertEqual(self.post("assets", self.asset(self.site)).status_code, 403)
        self.assertEqual(self.client.get(self.base + "sites").json()["items"][0]["id"], str(self.site.pk))
        self.assertEqual(self.client.get(self.base + "vendors").json()["items"], [])

    def test_contact_cannot_set_verified_flag(self):
        vendor = self.post("vendors", {"name": "AC Service"}).json()
        data = {"name": "Dev", "email": "dev@example.invalid", "vendor_id": vendor["id"]}
        self.assertEqual(self.post("contacts", {**data, "verified_at": "today"}).status_code, 400)
        self.assertEqual(self.post("contacts", data).status_code, 200)
        self.assertIsNone(VendorContact.objects.get().verified_at)

    def preview(self, content, **options):
        return self.client.post(self.base + "imports/preview", {
            "kind": "sites", "file": SimpleUploadedFile("sites.csv", content.encode()), **options})

    def commit(self, batch):
        return self.post("imports/" + batch["id"] + "/commit", {}, HTTP_IDEMPOTENCY_KEY=batch["id"])

    def test_preview_commit_replay_and_archive_reservation(self):
        batch = self.preview("name,external_id,timezone\nLobby,L1,UTC").json()
        self.assertFalse(Site.objects.filter(external_id="L1").exists())
        self.assertFalse(batch["errors"])
        self.assertEqual(self.commit(batch).status_code, 200)
        self.assertEqual(self.commit(batch).status_code, 200)
        self.assertEqual(Site.objects.filter(external_id="L1").count(), 1)
        self.assertEqual(self.client.get(self.base+"imports").json()["items"][0]["id"],batch["id"])

    def test_stale_import_rolls_back_earlier_rows(self):
        batch = self.preview("name,external_id,timezone\nLobby,L1,UTC\nAtrium,A1,UTC").json()
        self.post("sites", {"name": "Other", "external_id": "A1", "timezone": "UTC"})
        self.assertEqual(self.commit(batch).status_code, 409)
        self.assertFalse(Site.objects.filter(external_id="L1").exists())

    def test_invalid_rows_and_revoked_authority(self):
        batch = self.preview("name,external_id,timezone\nLobby,L1,UTC\nAgain,L1,UTC").json()
        self.assertEqual(batch["errors"][0]["row"], 3)
        self.assertEqual(self.commit(batch).status_code, 409)
        batch = self.preview("name,external_id,timezone\nLobby,L1,UTC").json()
        Membership.objects.filter(workspace=self.workspace,user=self.owner).update(active=False)
        self.assertEqual(self.commit(batch).status_code, 404)

    def test_workbook_mapping_and_update(self):
        from io import BytesIO
        from openpyxl import Workbook

        batch = self.preview("name,external_id,timezone\nBefore,L1,UTC").json()
        self.assertEqual(self.commit(batch).status_code, 200)
        file = BytesIO()
        book = Workbook()
        sheet = book.create_sheet("Sites")
        sheet.append(["Building", "Code", "Zone"])
        sheet.append(["After", "L1", "UTC"])
        book.save(file)
        resp = self.client.post(self.base + "imports/preview", {
            "kind": "sites", "duplicates": "update", "sheet": "Sites",
            "mapping": '{"name":"Building","external_id":"Code","timezone":"Zone"}',
            "file": SimpleUploadedFile("directory.xlsx", file.getvalue()),
        })
        batch = resp.json()
        self.assertEqual(batch["rows"][0]["action"], "update")
        self.assertEqual(self.commit(batch).status_code, 200)
        self.assertEqual(Site.objects.get(external_id="L1").name, "After")

    def test_export_uses_scope_of_export_role(self):
        self.post("sites", {"name": "Private", "timezone": "UTC"})
        Membership.objects.create(user=self.viewer, workspace=self.workspace, role=Role.FINANCE, all_sites=True)
        auditor = Membership.objects.create(user=self.viewer, workspace=self.workspace, role=Role.AUDITOR)
        SiteGrant.objects.create(membership=auditor, workspace=self.workspace, site=self.site)
        self.client.force_login(self.viewer)
        response = self.client.get(self.base + "sites/export.csv")
        self.assertContains(response, "West")
        self.assertNotContains(response, "Private")

    def test_mapping_reassignment_requires_expected_target(self):
        first = f"sites/{self.site.pk}/mappings"
        second = self.post("sites", {"name": "South", "timezone": "UTC"}).json()
        other = f"sites/{second['id']}/mappings"
        payload = {"source": "local-import", "external_id": "S-001"}
        self.assertEqual(self.post(first, payload).status_code, 200)
        self.assertEqual(self.post(other, payload).status_code, 409)
        self.assertEqual(self.post(other, {**payload, "previous_target": str(self.site.pk)}).status_code, 200)
        self.assertEqual(self.client.get(self.base+first).json()["items"], [])

    def test_contact_verification_invalidated_on_email_change(self):
        vendor = self.post("vendors", {"name": "Vendor"}).json()
        contact = self.post("contacts", {"name": "Pat", "vendor_id": vendor["id"], "email": "pat@example.invalid"}).json()
        route = f"contacts/{contact['id']}"
        verified = self.post(route+"/verify", {"version": contact["version"], "method": "phone_callback"}).json()
        self.assertIsNotNone(verified["verified_at"])
        edited = self.client.patch(self.base+route, {"email": "new@example.invalid", "version": verified["version"]},
                                   content_type="application/json").json()
        self.assertIsNone(edited["verified_at"])
