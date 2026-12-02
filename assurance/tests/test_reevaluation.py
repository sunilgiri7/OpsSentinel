"""Regression for a real test session: cases must follow contract changes and only count due visits."""
from datetime import datetime, timedelta, timezone as dt_tz

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from assurance import evidence, finance, monitor
from assurance.models import Case
from contracts import service as contracts
from contracts.models import ContractVersion, ExtractedField, ObligationOccurrence
from documents.service import ingest
from foundation.models import Asset, Membership, Role, Site, Vendor
from foundation.team import create_workspace

TEXT = ("Term: 1 January 2027 through 31 December 2027\nThe monthly fee is INR 45,000 excluding applicable taxes.\n"
        "Brocco will inspect common-area lighting weekly.\nEither party may terminate on 30 days' written notice.")


class ReevaluationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("owner-reeval")
        self.ws = create_workspace(self.user, "Lavish (synthetic)", "INR", "Asia/Kolkata")
        Membership.objects.create(workspace=self.ws, user=self.user, role=Role.FINANCE, all_sites=True)
        site = Site.objects.create(workspace=self.ws, name="Lotus", timezone="Asia/Kolkata")
        self.asset = Asset.objects.create(workspace=self.ws, site=site, name="Lobby", external_id="12123", equipment_type="Common area")
        self.vendor = Vendor.objects.create(workspace=self.ws, name="Brocco")
        doc, _ = ingest(self.ws, raw=TEXT.encode(), filename="lavish.txt", kind="contract", actor=self.user)
        self.contract = contracts.create(self.user, self.ws.pk, {"vendor_id": self.vendor.pk, "reference": "lavish-121",
                                                                 "title": "Common areas", "document_ids": [str(doc.pk)]})
        self.doc = doc

    def rev(self):
        return ContractVersion.objects.get(contract=self.contract, status="draft").revision

    def prepare(self, schedule_kind):
        contracts.run_extraction(self.user, self.ws.pk, self.contract.pk)
        version = ContractVersion.objects.get(contract=self.contract, status="draft")
        for field in version.fields.filter(status="known"):
            contracts.review_field(self.user, self.ws.pk, self.contract.pk, field.pk, "accept")
        contracts.save_obligation(self.user, self.ws.pk, self.contract.pk, self.rev(), {
            "key": "inspections", "kind": "preventive_maintenance", "title": "Common-area inspections", "scope_kind": "asset",
            "schedule": {"kind": schedule_kind, "grace_days": 0}, "notes": "Annexure A"})
        contracts.set_coverage(self.user, self.ws.pk, self.contract.pk, self.rev(), [str(self.asset.pk)])
        return ContractVersion.objects.get(contract=self.contract, status="draft")

    def import_january(self):
        return finance.import_invoice(self.user, self.ws.pk, {
            "vendor_id": self.vendor.pk, "number": "BROCCO-2027-001", "currency": "INR", "period_start": "2027-01-01",
            "period_end": "2027-01-31", "subtotal": "45000", "tax": "0", "total": "45000",
            "lines": [{"description": "January 2027 common-area maintenance", "category": "base_fee", "amount": "45000"}]})[0]

    def test_frequency_contradiction_blocks_approval(self):
        version = self.prepare("calendar_month")
        self.assertEqual(ExtractedField.objects.get(version=version, path="pm.frequency").normalized, {"kind": "calendar_week"})
        self.assertTrue(any("scheduled differently" in b for b in contracts.blockers(version)))

    def test_invoice_cases_follow_contract_approval_and_only_count_due_visits(self):
        invoice = self.import_january()  # before any approved fee
        self.assertTrue(Case.objects.filter(invoice=invoice, state__in=Case.ACTIVE).exists())
        version = self.prepare("calendar_week")
        self.assertEqual(version.fee_schedule, [{"label": "Monthly fee", "period": "calendar_month", "amount": "45000"}])
        contracts.approve(self.user, self.ws.pk, self.contract.pk, self.rev(), "approve-1")
        monitor.run(self.ws.pk)
        open_cases = list(Case.objects.filter(invoice=invoice, state__in=Case.ACTIVE).values_list("rule_id", "title", "summary"))
        self.assertEqual(open_cases, [])  # fee matches, visits not yet due
        # After January has passed with no service reports, the next check flags the billed visits.
        later = datetime(2027, 2, 10, tzinfo=dt_tz.utc)
        with self.settings(USE_TZ=True):
            from unittest import mock
            with mock.patch.object(timezone, "now", return_value=later):
                monitor.run(self.ws.pk, now=later)
        gap = Case.objects.get(invoice=invoice, rule_id="R-BILL-04", state__in=Case.ACTIVE)
        self.assertIn("of", gap.title)
        self.assertGreater(gap.evaluation["facts"]["gaps"], 0)


class MonitoringStartTests(TestCase):
    """A contract uploaded mid-term must not flood the customer with alarms for history, and amendments keep proof."""

    def setUp(self):
        self.user = get_user_model().objects.create_user("owner-start")
        self.ws = create_workspace(self.user, "Mid-term (synthetic)", "INR", "Asia/Kolkata")
        site = Site.objects.create(workspace=self.ws, name="Tower", timezone="Asia/Kolkata")
        self.assets = [Asset.objects.create(workspace=self.ws, site=site, name=f"Unit {i}", external_id=f"U{i}", equipment_type="AC") for i in (1, 2, 3)]
        self.site, self.vendor = site, Vendor.objects.create(workspace=self.ws, name="Vendor X")
        doc, _ = ingest(self.ws, raw=b"Monthly service of each unit.", filename="c.txt", kind="contract", actor=self.user)
        self.contract = contracts.create(self.user, self.ws.pk, {"vendor_id": self.vendor.pk, "reference": "C-1", "title": "AMC", "document_ids": [str(doc.pk)]})

    def draft(self):
        return ContractVersion.objects.get(contract=self.contract, status="draft")

    def approve(self, key, monitoring_from=None, terms=None):
        contracts.update_terms(self.user, self.ws.pk, self.contract.pk, self.draft().revision,
                               terms or {"effective_start": "2026-01-01", "effective_end": "2026-12-31"})
        if not self.draft().obligations.exists():
            contracts.save_obligation(self.user, self.ws.pk, self.contract.pk, self.draft().revision, {
                "key": "pm", "kind": "preventive_maintenance", "title": "Monthly service", "scope_kind": "asset",
                "schedule": {"kind": "calendar_month", "grace_days": 0}, "notes": "clause 2"})
            contracts.set_coverage(self.user, self.ws.pk, self.contract.pk, self.draft().revision, [str(a.pk) for a in self.assets])
        contracts.approve(self.user, self.ws.pk, self.contract.pk, self.draft().revision, key, monitoring_from)

    NOW = datetime(2026, 12, 2, 10, tzinfo=dt_tz.utc)

    def test_default_monitoring_starts_today_so_history_raises_no_alarms(self):
        from unittest import mock
        with mock.patch("django.utils.timezone.localdate", return_value=self.NOW.date()):
            self.approve("k1")
        monitor.run(self.ws.pk, now=self.NOW)
        self.assertEqual(Case.objects.filter(workspace=self.ws, state__in=Case.ACTIVE, kind="evidence").count(), 0)
        self.assertEqual(self.contract.versions.get().monitoring_from, self.NOW.date())

    def test_choosing_an_earlier_date_reviews_history(self):
        self.approve("k1", monitoring_from="2026-10-01")
        monitor.run(self.ws.pk, now=self.NOW)
        titles = list(Case.objects.filter(workspace=self.ws, state__in=Case.ACTIVE, kind="evidence").values_list("title", flat=True))
        self.assertEqual(len(titles), 2)  # October and November are overdue; August/September were never checked
        self.assertTrue(all("Oct 2026" in t or "Nov 2026" in t for t in titles))

    def test_amendment_keeps_visits_that_already_have_reports(self):
        self.approve("k1", monitoring_from="2026-10-01")
        evidence.create_record(self.user, self.ws.pk, {"vendor_id": self.vendor.pk, "site_id": self.site.pk,
                                                       "service_date": "2026-11-10", "asset_refs": ["U1", "U2", "U3"]})
        contracts.amend(self.user, self.ws.pk, self.contract.pk, "fee change")
        contracts.update_terms(self.user, self.ws.pk, self.contract.pk, self.draft().revision, {"annual_value": "120000"})
        contracts.approve(self.user, self.ws.pk, self.contract.pk, self.draft().revision, "k2", "2026-10-01")
        monitor.run(self.ws.pk, now=self.NOW)
        november = ObligationOccurrence.objects.filter(workspace=self.ws, period_key="2026-11").exclude(state="cancelled")
        self.assertEqual(sorted(o.evidence_state for o in november), ["matched"] * 3)  # no duplicate "missing" visits
        self.assertFalse(Case.objects.filter(workspace=self.ws, state__in=Case.ACTIVE, title__contains="Nov 2026").exists())
        # Late reports can still be matched to a visit scheduled by the earlier version.
        evidence.create_record(self.user, self.ws.pk, {"vendor_id": self.vendor.pk, "site_id": self.site.pk,
                                                       "service_date": "2026-10-20", "asset_refs": ["U1", "U2", "U3"]})
        monitor.run(self.ws.pk, now=self.NOW + timedelta(seconds=1))
        self.assertFalse(Case.objects.filter(workspace=self.ws, state__in=Case.ACTIVE, kind="evidence").exists())


    def test_renewal_issue_is_single_per_contract_and_closes_when_the_terms_are_fixed(self):
        from unittest import mock
        with mock.patch("django.utils.timezone.localdate", return_value=self.NOW.date()):
            self.approve("k1", monitoring_from="2026-10-01")  # term ends 31 Dec with no notice period stated
        monitor.run(self.ws.pk, now=self.NOW)
        contracts.amend(self.user, self.ws.pk, self.contract.pk, "same terms")
        contracts.update_terms(self.user, self.ws.pk, self.contract.pk, self.draft().revision, {"annual_value": "120000"})
        contracts.approve(self.user, self.ws.pk, self.contract.pk, self.draft().revision, "k2", "2026-10-01")
        monitor.run(self.ws.pk, now=self.NOW + timedelta(seconds=1))
        open_renewals = Case.objects.filter(workspace_id=self.ws.pk, kind="renewal", state__in=Case.ACTIVE)
        self.assertEqual(open_renewals.count(), 1)  # not one per version
        contracts.amend(self.user, self.ws.pk, self.contract.pk, "notice period added")
        contracts.update_terms(self.user, self.ws.pk, self.contract.pk, self.draft().revision,
                               {"notice_days": 30, "effective_end": "2027-12-31"})
        contracts.approve(self.user, self.ws.pk, self.contract.pk, self.draft().revision, "k3", "2026-10-01")
        monitor.run(self.ws.pk, now=self.NOW + timedelta(seconds=2))
        self.assertEqual(Case.objects.filter(workspace_id=self.ws.pk, kind="renewal", state__in=Case.ACTIVE).count(), 0)
