from unittest import skipUnless

from django.contrib.auth.models import AnonymousUser
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from foundation.access import can_manage_registry, directory_records
from foundation.models import Asset, Membership, Role, Site, SiteGrant, Vendor, VendorContact, Workspace


class DirectoryIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("site-verifier")
        defaults = {"currency": "INR", "timezone": "Asia/Kolkata"}
        cls.workspace = Workspace.objects.create(name="Synthetic buyer A", **defaults)
        other = Workspace.objects.create(name="Synthetic buyer B", **defaults)
        cls.site = Site.objects.create(
            workspace=cls.workspace, name="A1", timezone="Asia/Kolkata"
        )
        cls.other_site = Site.objects.create(
            workspace=cls.workspace, name="A2", timezone="Asia/Kolkata"
        )
        cls.foreign_site = Site.objects.create(
            workspace=other, name="B1", timezone="Asia/Kolkata"
        )
        cls.membership = Membership.objects.create(
            workspace=cls.workspace, user=cls.user, role=Role.VERIFIER
        )
        SiteGrant.objects.create(
            workspace=cls.workspace, membership=cls.membership, site=cls.site
        )
        for site in (cls.site, cls.other_site, cls.foreign_site):
            Asset.objects.create(
                workspace=site.workspace, site=site, name="HVAC unit",
                external_id="HVAC-01", equipment_type="HVAC",
            )

    def records(self, workspace):
        return directory_records(Asset, user=self.user, workspace_id=workspace.pk)

    def test_site_grants_and_guessed_foreign_id(self):
        self.assertQuerySetEqual(
            self.records(self.workspace).values_list("site_id", flat=True),
            [self.site.pk],
        )
        foreign = Asset.objects.get(site=self.foreign_site)
        self.assertFalse(self.records(self.workspace).filter(pk=foreign.pk).exists())
        self.assertFalse(self.records(self.foreign_site.workspace).exists())

    def test_revocation_takes_effect_on_next_query(self):
        records = self.records(self.workspace)
        self.assertTrue(records.exists())
        Membership.objects.filter(pk=self.membership.pk).update(active=False)
        self.assertFalse(records.exists())

    def test_archive_reserves_external_id_and_preserves_history(self):
        asset = self.records(self.workspace).get()
        asset.archived_at = timezone.now()
        asset.save(update_fields=["archived_at"])
        self.assertFalse(self.records(self.workspace).exists())
        self.assertTrue(directory_records(
            Asset, user=self.user, workspace_id=self.workspace.pk, include_archived=True
        ).filter(pk=asset.pk).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Asset.objects.create(
                workspace=self.workspace, site=self.site, name="Duplicate",
                external_id=asset.external_id, equipment_type="HVAC",
            )

    def test_anonymous_and_inactive_actors_are_denied(self):
        for actor in (AnonymousUser(), self.user):
            with self.subTest(actor=actor):
                get_user_model().objects.filter(pk=self.user.pk).update(is_active=False)
                self.assertFalse(can_manage_registry(actor, self.workspace.pk))
                self.assertFalse(directory_records(
                    Asset, user=actor, workspace_id=self.workspace.pk
                ).exists())

    def test_role_and_workspace_wide_scope_must_be_on_same_membership(self):
        Membership.objects.create(workspace=self.workspace, user=self.user, role=Role.ADMIN)
        Membership.objects.create(
            workspace=self.workspace, user=self.user, role=Role.FINANCE, all_sites=True
        )
        self.assertFalse(can_manage_registry(self.user, self.workspace.pk))
        Membership.objects.filter(workspace=self.workspace, role=Role.ADMIN).update(
            all_sites=True
        )
        self.assertTrue(can_manage_registry(self.user, self.workspace.pk))

    def test_database_rejects_unknown_role(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.filter(pk=self.membership.pk).update(role="invalid")

    @skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL composite keys")
    def test_database_rejects_cross_workspace_relationships(self):
        foreign_workspace = self.foreign_site.workspace
        vendor = Vendor.objects.create(workspace=foreign_workspace, name="Synthetic vendor")
        asset = self.records(self.workspace).get()
        invalid_writes = {
            "asset site via update": lambda: Asset.objects.filter(pk=asset.pk).update(
                site=self.foreign_site
            ),
            "contact vendor via bulk create": lambda: VendorContact.objects.bulk_create([
                VendorContact(workspace=self.workspace, vendor=vendor, name="Contact")
            ]),
            "grant site": lambda: SiteGrant.objects.create(
                workspace=self.workspace, membership=self.membership, site=self.foreign_site
            ),
            "grant membership": lambda: SiteGrant.objects.create(
                workspace=foreign_workspace, membership=self.membership, site=self.foreign_site
            ),
        }
        for label, write in invalid_writes.items():
            with self.subTest(write=label):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    write()
