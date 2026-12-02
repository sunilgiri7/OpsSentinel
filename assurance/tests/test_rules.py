"""Pure rule-library tests (spec §6, T07, T09, T10, T12)."""
from datetime import date, datetime, timedelta, timezone as dt_tz
from decimal import Decimal

from django.test import SimpleTestCase

from assurance import rules

NOW = datetime(2026, 11, 30, 12, tzinfo=dt_tz.utc)


class EvidenceRuleTests(SimpleTestCase):
    def group(self, evidence, **kw):
        items = [{"asset": f"A{i}", "evidence": e} for i, e in enumerate(evidence)]
        return rules.pm_group(title="PM", period="2026-Q3", now=NOW, grace_until=NOW - timedelta(days=1),
                              items=items, confirmation_required=kw.get("confirm", False),
                              source_fresh=kw.get("fresh", True))

    def test_partial_evidence_names_only_missing_assets(self):
        result = self.group(["matched"] * 18 + ["missing"] * 2)
        self.assertEqual((result.rule, result.outcome), ("R-PM-02", "partial"))
        self.assertEqual(result.facts["missing"], ["A18", "A19"])
        self.assertIn("2 of 20 units", result.title)

    def test_missing_proof_is_a_documentation_gap_not_a_failed_service(self):
        result = self.group(["missing"] * 3)
        self.assertEqual(result.outcome, "documentary_gap")
        self.assertTrue(any("does not prove the service was skipped" in r for r in result.reasons))

    def test_stale_source_is_unknown_not_a_gap(self):
        self.assertEqual(self.group(["missing"], fresh=False).outcome, "unknown")

    def test_confirmation_policy(self):
        self.assertEqual(self.group(["matched"], confirm=True).outcome, "pending_confirmation")
        self.assertEqual(self.group(["confirmed"], confirm=True).outcome, "pass")
        self.assertEqual(self.group(["matched"]).outcome, "pass")

    def test_not_due_before_grace(self):
        result = rules.pm_group(title="PM", period="Q", now=NOW, grace_until=NOW + timedelta(hours=1),
                                items=[{"asset": "A", "evidence": "missing"}], confirmation_required=False)
        self.assertFalse(result.actionable)


class SlaRuleTests(SimpleTestCase):
    start = datetime(2026, 11, 18, 4, 30, tzinfo=dt_tz.utc)

    def test_breach_measured_exactly(self):
        result = rules.sla(hours=8, end_event="arrived", reported_at=self.start,
                           end_at=self.start + timedelta(hours=11, minutes=30), now=NOW)
        self.assertEqual(result.outcome, "breach")
        self.assertEqual(result.facts["late_minutes"], 210)

    def test_missing_facts_are_unknown_never_breach(self):
        self.assertEqual(rules.sla(hours=8, end_event="arrived", reported_at=None, end_at=None, now=NOW).outcome, "unknown")
        self.assertEqual(rules.sla(hours=8, end_event="arrived", reported_at=self.start, end_at=None, now=NOW).outcome, "unknown")
        self.assertEqual(rules.sla(hours=8, end_event="arrived", reported_at=NOW, end_at=None, now=NOW).outcome, "not_due")


class FinanceRuleTests(SimpleTestCase):
    included = [{"code": "PRT-CTR-01", "description": "Compressor contactor"}]

    def test_included_part_flagged_only_without_authorization(self):
        flagged = rules.included_item(line_code="prt-ctr-01", line_amount=Decimal("18500"), included=self.included,
                                      authorized_refs=[])
        self.assertEqual((flagged.outcome, flagged.amount), ("mismatch", Decimal("18500")))
        allowed = rules.included_item(line_code="PRT-CTR-01", line_amount=Decimal("18500"), included=self.included,
                                      authorized_refs=["PO-1"])
        self.assertEqual(allowed.outcome, "pass")
        self.assertEqual(rules.included_item(line_code="PRT-VLV-09", line_amount=Decimal("5000"),
                                             included=self.included, authorized_refs=[]).outcome, "pass")

    def test_totals_never_silently_corrected(self):
        bad = rules.arithmetic(lines=[Decimal("100.00"), Decimal("50.00")], subtotal=Decimal("150.00"),
                               tax=Decimal("27.00"), total=Decimal("178.00"))
        self.assertEqual(bad.outcome, "mismatch")
        self.assertEqual(rules.arithmetic(lines=[None], subtotal=Decimal("1"), tax=None, total=None).outcome, "unknown")

    def test_currency_and_period_guards(self):
        self.assertEqual(rules.base_fee(billed=Decimal("1"), approved=Decimal("1"), period_ok=True,
                                        currency_ok=False).outcome, "review")
        self.assertEqual(rules.base_fee(billed=Decimal("160"), approved=Decimal("150"), period_ok=False,
                                        currency_ok=True).outcome, "review")  # no pro-rating
        excess = rules.base_fee(billed=Decimal("155000"), approved=Decimal("150000"), period_ok=True, currency_ok=True)
        self.assertEqual(excess.amount, Decimal("5000"))
        self.assertTrue(rules.quarter_bounds(date(2026, 7, 1), date(2026, 9, 30)))
        self.assertTrue(rules.quarter_bounds(date(2026, 10, 1), date(2026, 12, 31)))
        self.assertFalse(rules.quarter_bounds(date(2026, 7, 1), date(2026, 9, 29)))

    def test_renewal_unknown_notice_requires_review(self):
        result = rules.renewal(term_end=date(2027, 3, 31), notice_days=None, today=date(2026, 11, 30), contract_label="C")
        self.assertEqual(result.rule, "R-REN-00")
        result = rules.renewal(term_end=date(2027, 3, 31), notice_days=90, today=date(2026, 11, 30), contract_label="C")
        self.assertEqual(result.facts["notice_deadline"], date(2026, 12, 31))


class FeeScheduleTests(SimpleTestCase):
    monthly = [{"period": "calendar_month", "amount": "45000.00"}]

    def test_monthly_fee_matches_monthly_and_multi_month_invoices(self):
        self.assertEqual(rules.approved_fee(self.monthly, date(2027, 3, 1), date(2027, 3, 31))[0], Decimal("45000.00"))
        self.assertEqual(rules.approved_fee(self.monthly, date(2027, 1, 1), date(2027, 3, 31))[0], Decimal("135000.00"))
        self.assertEqual(rules.approved_fee(self.monthly, date(2027, 2, 1), date(2027, 2, 28))[0], Decimal("45000.00"))

    def test_partial_periods_are_never_prorated(self):
        self.assertEqual(rules.approved_fee(self.monthly, date(2027, 3, 1), date(2027, 3, 15)), (None, None))
        self.assertEqual(rules.approved_fee(self.monthly, date(2027, 3, 5), date(2027, 4, 4)), (None, None))
        quarterly = [{"period": "calendar_quarter", "amount": "150000"}]
        self.assertEqual(rules.approved_fee(quarterly, date(2027, 2, 1), date(2027, 4, 30)), (None, None))
        result = rules.base_fee(billed=Decimal("50000"), approved=None, period_ok=False, currency_ok=True)
        self.assertEqual(result.outcome, "review")

    def test_overbilled_monthly_fee_is_flagged_with_basis(self):
        approved, basis = rules.approved_fee(self.monthly, date(2027, 3, 1), date(2027, 3, 31))
        result = rules.base_fee(billed=Decimal("50000"), approved=approved, period_ok=True, currency_ok=True, basis=basis)
        self.assertEqual((result.outcome, result.amount), ("mismatch", Decimal("5000.00")))
        self.assertIn("per month", result.reasons[0])
