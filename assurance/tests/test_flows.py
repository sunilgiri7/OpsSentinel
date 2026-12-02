"""Regression tests for dead ends found while walking the product as a new customer."""
import json
from datetime import datetime, timezone as dt_tz

from django.contrib.auth import get_user_model
from django.test import TestCase

from assurance import evidence, finance, monitor
from assurance.models import Case, WorkOrder
from contracts import service as contracts
from contracts.models import ContractVersion
from documents.service import ingest
from foundation.models import Asset, Membership, Role, Site, SiteGrant, Vendor
from foundation.team import create_workspace


class FlowBase(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("owner-flows")
        self.ws = create_workspace(self.user, "Flows (synthetic)", "INR", "Asia/Kolkata")
        Membership.objects.create(workspace=self.ws, user=self.user, role=Role.FINANCE, all_sites=True)
        self.site = Site.objects.create(workspace=self.ws, name="Tower", timezone="Asia/Kolkata")
        self.asset = Asset.objects.create(workspace=self.ws, site=self.site, name="Unit 1", external_id="U1", equipment_type="AC")
        self.vendor = Vendor.objects.create(workspace=self.ws, name="Vendor X")

    def contract(self, reference, *, monthly=True, included=None, sla_hours=None, start="2026-01-01", end="2026-12-31"):
        doc, _ = ingest(self.ws, raw=f"Agreement {reference}".encode(), filename=f"{reference}.txt", kind="contract", actor=self.user)
        c = contracts.create(self.user, self.ws.pk, {"vendor_id": self.vendor.pk, "reference": reference, "title": reference, "document_ids": [str(doc.pk)]})
        draft = lambda: ContractVersion.objects.get(contract=c, status="draft")
        terms = {"effective_start": start, "effective_end": end, "fee_schedule": [{"period": "calendar_month", "amount": "10000"}]}
        if included:
            terms["included_items"] = [{"code": included, "description": "Included part"}]
        contracts.update_terms(self.user, self.ws.pk, c.pk, draft().revision, terms)
        if monthly:
            contracts.save_obligation(self.user, self.ws.pk, c.pk, draft().revision, {
                "key": "pm", "kind": "preventive_maintenance", "title": "Monthly service", "scope_kind": "asset",
                "schedule": {"kind": "calendar_month", "grace_days": 0}, "notes": "clause 2"})
        if sla_hours:
            contracts.save_obligation(self.user, self.ws.pk, c.pk, draft().revision, {
                "key": "sla", "kind": "breakdown_response", "title": "Response time", "scope_kind": "site",
                "sla": {"hours": sla_hours, "end_event": "arrived"}, "notes": "clause 4"})
        contracts.set_coverage(self.user, self.ws.pk, c.pk, draft().revision, [str(self.asset.pk)])
        contracts.approve(self.user, self.ws.pk, c.pk, draft().revision, f"k-{reference}", "2026-01-01")
        return c

    def invoice(self, number, lines, **extra):
        total = sum(float(l["amount"]) for l in lines)
        return finance.import_invoice(self.user, self.ws.pk, {
            "vendor_id": self.vendor.pk, "number": number, "currency": "INR", "period_start": "2026-03-01", "period_end": "2026-03-31",
            "subtotal": str(total), "tax": "0", "total": str(total), "lines": lines, **extra})[0]

    def api(self, path, method="get", body=None):
        self.client.force_login(self.user)
        url = f"/api/v1/workspaces/{self.ws.pk}/{path}"
        if method == "get":
            return self.client.get(url)
        return self.client.post(url, data=json.dumps(body or {}), content_type="application/json")


class ManualLinkTests(FlowBase):
    def test_unclear_report_can_be_linked_by_a_person_and_the_issue_closes(self):
        self.contract("C-1")
        rec = evidence.create_record(self.user, self.ws.pk, {"vendor_id": self.vendor.pk, "site_id": self.site.pk,
                                                             "service_date": "2026-03-10", "asset_refs": ["UNIT-ONE"]})
        self.assertEqual(rec.status, "needs_review")
        detail = self.api(f"evidence/{rec.pk}").json()
        choice = next(c for c in detail["choices"] if c["asset"] == "U1" and c["period"] == "2026-03")
        self.assertEqual(self.api(f"evidence/{rec.pk}/link", "post", {"occurrence_id": choice["id"], "asset_ref": "UNIT-ONE"}).status_code, 200)
        rec.refresh_from_db()
        self.assertEqual((rec.status, rec.match_notes), ("matched", []))
        self.assertEqual(self.api(f"evidence/{rec.pk}").json()["choices"] and 1, 1)


class FinanceFlowTests(FlowBase):
    def test_approved_extra_clears_the_included_part_issue(self):
        self.contract("C-2", included="PRT-1")
        inv = self.invoice("INV-1", [{"description": "Valve", "category": "part", "item_code": "PRT-1", "amount": "5000"}])
        self.assertTrue(Case.objects.filter(invoice=inv, rule_id="R-BILL-03", state__in=Case.ACTIVE).exists())
        response = self.api("authorizations", "post", {"vendor_id": str(self.vendor.pk), "reference": "PO-9", "item_code": "PRT-1",
                                                       "description": "Approved replacement", "amount": "5000", "currency": "INR",
                                                       "valid_from": "2026-01-01"})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Case.objects.filter(invoice=inv, rule_id="R-BILL-03", state__in=Case.ACTIVE).exists())

    def test_several_matching_contracts_are_never_guessed(self):
        self.contract("C-A")
        self.contract("C-B")
        inv = self.invoice("INV-2", [{"description": "Fee", "category": "base_fee", "amount": "10000"}])
        self.assertIsNone(inv.contract_id)
        case = Case.objects.get(invoice=inv, rule_id="R-BILL-02", state__in=Case.ACTIVE)
        self.assertEqual(case.title, "Choose which contract this invoice belongs to")
        detail = self.api(f"invoices/{inv.pk}").json()
        self.assertEqual({o["reference"] for o in detail["contract_options"]}, {"C-A", "C-B"})
        picked = next(o["id"] for o in detail["contract_options"] if o["reference"] == "C-B")
        self.assertEqual(self.api(f"invoices/{inv.pk}/contract", "post", {"contract_id": picked}).status_code, 200)
        case.refresh_from_db()
        self.assertEqual(case.state, "resolved_verified")

    def test_single_matching_contract_is_linked_automatically(self):
        self.contract("C-ONLY")
        self.assertEqual(self.invoice("INV-3", [{"description": "Fee", "category": "base_fee", "amount": "10000"}]).contract.reference, "C-ONLY")


class BreakdownTests(FlowBase):
    def test_ticket_is_measured_against_the_contract_response_time(self):
        self.contract("C-3", monthly=False, sla_hours=8)
        body = {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk), "reference": "WO-1", "description": "Not cooling",
                "reported_at": "2026-03-10T03:30:00+00:00", "arrived_at": "2026-03-10T15:00:00+00:00"}
        self.assertEqual(self.api("work-orders", "post", body).status_code, 200)
        row = self.api("work-orders").json()["items"][0]
        self.assertEqual((row["sla"]["outcome"], row["sla"]["late_minutes"], row["sla"]["hours"]), ("breach", 210, 8))
        self.assertTrue(Case.objects.filter(work_order__reference="WO-1", state__in=Case.ACTIVE, rule_id="R-SLA-01").exists())
        # times that were never recorded stay unknown, not a breach
        self.api("work-orders", "post", {**body, "reference": "WO-2", "arrived_at": None, "reported_at": "2026-03-09T03:30:00+00:00"})
        later = {r["reference"]: r["sla"]["outcome"] for r in self.api("work-orders").json()["items"]}
        self.assertEqual(later["WO-2"], "unknown")

    def test_duplicate_reference_and_out_of_scope_updates_preserve_record(self):
        body = {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk), "reference": "WO-SCOPED",
                "description": "Original", "reported_at": "2026-03-10T03:30:00+00:00"}
        order = self.api("work-orders", "post", body).json()
        other = Site.objects.create(workspace=self.ws, name="Annex", timezone="Asia/Kolkata")
        verifier = get_user_model().objects.create_user("annex-verifier")
        grant = Membership.objects.create(workspace=self.ws, user=verifier, role=Role.VERIFIER, all_sites=False)
        SiteGrant.objects.create(workspace=self.ws, membership=grant, site=other)
        self.client.force_login(verifier)
        url = f"/api/v1/workspaces/{self.ws.pk}/work-orders"
        self.assertEqual(self.client.post(url, {**body, "site_id": str(other.pk)}, content_type="application/json").status_code, 409)
        self.assertEqual(self.client.get(f"{url}/{order['id']}").status_code, 404)
        self.assertEqual(self.client.patch(f"{url}/{order['id']}", {"description": "Changed", "revision": order["revision"]},
                                           content_type="application/json").status_code, 404)
        stored = WorkOrder.objects.get(pk=order["id"])
        self.assertEqual((stored.site_id, stored.description), (self.site.pk, "Original"))

    def test_revision_and_partial_milestone_updates(self):
        self.contract("C-PATCH", monthly=False, sla_hours=8)
        order = self.api("work-orders", "post", {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk),
            "reference": "WO-PATCH", "reported_at": "2026-03-10T03:30:17+00:00",
            "arrived_at": "2026-03-10T15:00:00+00:00"}).json()
        url = f"/api/v1/workspaces/{self.ws.pk}/work-orders/{order['id']}"
        change = {"revision": order["revision"], "arrived_at": "2026-03-10T10:00:00+00:00"}
        response = self.client.patch(url, change, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reported_at"], order["reported_at"])
        self.assertEqual(response.json()["response_checks"][0]["outcome"], "pass")
        self.assertEqual(len(response.json()["history"]), 2)
        self.assertEqual(len(response.json()["issues"]), 1)
        self.assertFalse(Case.objects.filter(work_order_id=order["id"], state__in=Case.ACTIVE).exists())
        self.assertEqual(self.client.patch(url, change, content_type="application/json").status_code, 409)
        invalid = {"revision": response.json()["revision"], "arrived_at": "2026-03-10T02:00:00+00:00"}
        self.assertEqual(self.client.patch(url, invalid, content_type="application/json").status_code, 400)

    def test_overlapping_contracts_show_review_without_guessing(self):
        self.contract("C-1", monthly=False, sla_hours=8)
        self.contract("C-2", monthly=False, sla_hours=4)
        response = self.api("work-orders", "post", {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk),
            "reference": "WO-AMBIGUOUS", "reported_at": "2026-03-10T03:30:00+00:00",
            "arrived_at": "2026-03-10T15:00:00+00:00"})
        self.assertEqual(response.status_code, 200)
        order = response.json()
        self.assertEqual((order["contract_match"], order["response_checks"]), ("ambiguous", []))
        monitor.run(self.ws.pk)
        self.assertFalse(Case.objects.filter(work_order_id=order["id"], state__in=Case.ACTIVE).exists())


class AiVisibilityTests(FlowBase):
    """AI work must be visible in the activity feed, and old log wording must read in plain language."""

    def test_ai_actions_appear_in_the_activity_feed_without_storing_questions(self):
        from types import SimpleNamespace
        from unittest import mock
        from activity.models import DomainEvent
        self.contract("C-AI")
        inv = self.invoice("INV-AI", [{"description": "Fee", "category": "base_fee", "amount": "99999"}])
        case = Case.objects.filter(invoice=inv, state__in=Case.ACTIVE).first()
        answer = ({"headline": "h", "explanation": "e", "why_it_matters": "w", "next_steps": [], "uncertainties": []}, SimpleNamespace(model="m"))
        with mock.patch("ai_gateway.intelligence.explain_case", return_value=answer):
            self.assertTrue(self.api(f"cases/{case.pk}/explain", "post", {}).json()["ok"])
        with mock.patch("ai_gateway.intelligence.answer_question", return_value=({"answer": "a", "citations": [], "confidence": "grounded"}, SimpleNamespace(model="m"))):
            self.assertTrue(self.api("ask", "post", {"question": "What is my secret question?"}).json()["ok"])
        events = list(DomainEvent.objects.filter(workspace=self.ws, actor_type="model").values_list("kind", "summary"))
        self.assertEqual({k for k, _ in events}, {"ai.explained", "ai.answered"})
        self.assertNotIn("secret", str(events))  # the question is never logged
        summary = self.api("agent").json()["ai"]
        self.assertIn("available", summary)

    def test_old_log_wording_is_shown_in_plain_language(self):
        from assurance.insights import plain
        self.assertEqual(plain("Version 4 approved; 14 obligation occurrence(s) scheduled"), "Version 4 approved. 14 service visits scheduled.")
        self.assertEqual(plain("Monitoring sweep: 0 case(s) opened or updated, 2 resolved"), "Automatic check: 0 issues opened or updated, 2 resolved")
        self.assertEqual(plain("Case #2 resolved: done"), "Issue #2 resolved: done")
        self.assertEqual(plain("Extracted 11 candidate terms from 1 document(s) for review"), "Read the contract and suggested 11 terms for review")


class AmendmentRereadTests(FlowBase):
    def test_starting_an_amendment_and_adding_a_document_re_read_the_contract(self):
        c = self.contract("C-RE")
        self.assertEqual(self.api(f"contracts/{c.pk}/amend", "post", {"note": "fee change"}).status_code, 200)
        draft = ContractVersion.objects.get(contract=c, status="draft")
        self.assertGreater(draft.fields.count(), 0)  # fresh suggestions exist without anyone pressing "Read again"
        doc, _ = ingest(self.ws, raw=b"Amendment: the monthly fee is INR 12,000 excluding taxes.", filename="amendment.txt", kind="annexure", actor=self.user)
        before = draft.fields.filter(path="price.monthly").first()
        self.assertEqual(self.api(f"contracts/{c.pk}/documents", "post", {"document_ids": [str(doc.pk)]}).status_code, 200)
        fee = draft.fields.get(path="price.monthly")
        self.assertEqual((fee.status, fee.normalized), ("known", "12000"))
        self.assertTrue(draft.documents.filter(pk=doc.pk).exists())
        self.assertEqual(before.status, "unknown")  # not stated in the original contract, found in the new document


class WorkOrderLifecycleTests(FlowBase):
    def log(self, reference, **extra):
        body = {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk), "reference": reference,
                "reported_at": "2026-03-10T03:30:00+00:00", **extra}
        response = self.api("work-orders", "post", body)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def act(self, order, action, **body):
        return self.client.post(f"/api/v1/workspaces/{self.ws.pk}/work-orders/{order['id']}/{action}",
                               {"revision": order["revision"], **body}, content_type="application/json")

    def test_status_follows_recorded_times_and_verification_is_separate(self):
        self.contract("C-LIFE", monthly=False, sla_hours=8)
        order = self.log("WO-L1", priority="high")
        self.assertEqual((order["status"], order["priority"]), ("open", "high"))
        patch = lambda o, **b: self.client.patch(f"/api/v1/workspaces/{self.ws.pk}/work-orders/{o['id']}",
                                                 {"revision": o["revision"], **b}, content_type="application/json").json()
        order = patch(order, acknowledged_at="2026-03-10T04:00:00+00:00")
        self.assertEqual(order["status"], "in_progress")
        order = patch(order, arrived_at="2026-03-10T15:00:00+00:00", restored_at="2026-03-10T17:00:00+00:00")
        self.assertEqual((order["status"], order["response_checks"][0]["outcome"]), ("awaiting_verification", "breach"))
        self.assertEqual(self.act(order, "cancel", note="").status_code, 400)  # a reason is required
        verified = self.act(order, "verify", note="Checked on site").json()
        self.assertEqual((verified["status"], verified["verified_by"], verified["status_note"]), ("verified", "owner-flows", "Checked on site"))
        # verifying neither hides the late response nor closes its issue
        self.assertEqual(verified["response_checks"][0]["outcome"], "breach")
        self.assertTrue(Case.objects.filter(work_order_id=order["id"], state__in=Case.ACTIVE).exists())
        locked = self.client.patch(f"/api/v1/workspaces/{self.ws.pk}/work-orders/{order['id']}",
                                   {"revision": verified["revision"], "description": "x"}, content_type="application/json")
        self.assertEqual(locked.status_code, 400)
        self.assertEqual(self.act(verified, "verify").status_code, 400)
        reopened = self.act(verified, "reopen").json()
        self.assertEqual((reopened["status"], reopened["verified_by"]), ("awaiting_verification", None))
        self.assertEqual(len(self.api(f"work-orders/{order['id']}").json()["history"]), 5)

    def test_cancelling_closes_automatic_issues_and_stale_actions_conflict(self):
        self.contract("C-CAN", monthly=False, sla_hours=8)
        order = self.log("WO-L2", arrived_at="2026-03-10T15:00:00+00:00")
        self.assertTrue(Case.objects.filter(work_order_id=order["id"], state__in=Case.ACTIVE).exists())
        stale = dict(order, revision="2000-01-01T00:00:00+00:00")
        self.assertEqual(self.act(stale, "cancel", note="Duplicate").status_code, 409)
        cancelled = self.act(order, "cancel", note="Logged twice").json()
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertFalse(Case.objects.filter(work_order_id=order["id"], state__in=Case.ACTIVE).exists())
        self.assertEqual(self.act(cancelled, "reopen").json()["status"], "in_progress")

    def test_verifying_needs_a_verifier_role_and_tabs_filter_and_count(self):
        self.contract("C-TAB", monthly=False, sla_hours=8)
        late = self.log("WO-LATE", arrived_at="2026-03-10T15:00:00+00:00")
        done = self.log("WO-DONE", arrived_at="2026-03-10T05:00:00+00:00", restored_at="2026-03-10T06:00:00+00:00", priority="critical")
        self.log("WO-NEW", reported_at="2026-03-11T03:30:00+00:00", arrived_at="2026-03-11T05:00:00+00:00")
        data = self.api("work-orders?tab=attention").json()
        self.assertEqual({r["reference"] for r in data["items"]}, {"WO-LATE", "WO-DONE"})
        self.assertEqual(data["counts"], {"attention": 2, "open": 3, "all": 3})
        self.assertEqual(self.api("work-orders?tab=all&priority=critical").json()["items"][0]["reference"], "WO-DONE")
        self.assertEqual(self.api("work-orders?status=open").json()["counts"]["all"], 3)
        self.assertEqual([r["reference"] for r in self.api("work-orders?tab=all&status=awaiting_verification").json()["items"]], ["WO-DONE"])
        self.assertEqual(self.api("work-orders?tab=attention").json()["items"][0]["next_step"], "Review the late response")
        viewer = get_user_model().objects.create_user("auditor-wo")
        Membership.objects.create(workspace=self.ws, user=viewer, role=Role.AUDITOR, all_sites=True)
        self.client.force_login(viewer)
        self.assertEqual(self.act(done, "verify").status_code, 403)
        self.assertEqual(self.act(late, "cancel", note="x").status_code, 403)
        self.assertEqual(WorkOrder.objects.get(pk=done["id"]).status, "awaiting_verification")


class InvoiceWorkOrderLinkTests(FlowBase):
    def bill(self, number, ref, amount="4000"):
        return self.invoice(number, [{"description": "Compressor repair", "category": "extra", "amount": amount, "work_order_ref": ref}])

    def log(self, reference, **extra):
        body = {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk), "reference": reference,
                "reported_at": "2026-03-10T03:30:00+00:00", **extra}
        return self.api("work-orders", "post", body).json()

    def test_line_links_to_work_order_and_shows_what_it_says(self):
        self.contract("C-INV", monthly=False, sla_hours=8)
        order = self.log("WO-55", arrived_at="2026-03-10T15:00:00+00:00")
        invoice = self.bill("INV-WO", " wo-55 ")  # case and spacing differences still name the same job
        line = invoice.lines.get()
        self.assertEqual(line.work_order_id.hex, order["id"].replace("-", ""))
        detail = self.api(f"invoices/{invoice.pk}").json()["lines"][0]
        self.assertEqual((detail["work_order"]["reference"], detail["work_order"]["outcome"], detail["work_order"]["late_minutes"]),
                         ("WO-55", "breach", 210))
        self.assertEqual(detail["work_order"]["status"], "in_progress")
        seen = self.api(f"work-orders/{order['id']}").json()["invoice_lines"]
        self.assertEqual([(s["invoice"], s["amount"]) for s in seen], [("INV-WO", "4000.00")])

    def test_work_order_logged_after_the_bill_picks_up_the_line(self):
        invoice = self.bill("INV-LATE", "WO-77")
        line = invoice.lines.get()
        self.assertEqual((line.work_order_id, line.work_order_ref), (None, "WO-77"))
        self.assertIsNone(self.api(f"invoices/{invoice.pk}").json()["lines"][0]["work_order"])
        order = self.log("WO-77")
        line.refresh_from_db()
        self.assertEqual(str(line.work_order_id), order["id"])

    def test_same_bill_without_a_reference_keeps_its_duplicate_hash_and_hidden_orders_stay_hidden(self):
        first, again = self.bill("INV-H", ""), self.bill("INV-H", "")
        self.assertEqual(first.pk, again.pk)
        order = self.log("WO-HID")
        other = Site.objects.create(workspace=self.ws, name="Annex", timezone="Asia/Kolkata")
        invoice = self.invoice("INV-HID", [{"description": "Repair", "category": "extra", "amount": "4000", "work_order_ref": "WO-HID"}],
                               site_id=str(other.pk))
        finance_user = get_user_model().objects.create_user("fin-annex")
        member = Membership.objects.create(workspace=self.ws, user=finance_user, role=Role.FINANCE, all_sites=False)
        SiteGrant.objects.create(workspace=self.ws, membership=member, site=other)
        self.client.force_login(finance_user)
        url = f"/api/v1/workspaces/{self.ws.pk}/invoices/{invoice.pk}"
        # the invoice itself is workspace-wide, but a work order at a site this person cannot see is not exposed
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        line = response.json()["lines"][0]
        self.assertEqual((line["work_order_ref"], line["work_order"]), ("WO-HID", None))
        self.assertEqual(self.client.get(f"/api/v1/workspaces/{self.ws.pk}/work-orders/{order['id']}").status_code, 404)


class OverviewWorkOrderTests(FlowBase):
    def log(self, reference, **extra):
        return self.api("work-orders", "post", {"vendor_id": str(self.vendor.pk), "site_id": str(self.site.pk), "reference": reference,
                                                "reported_at": "2026-03-10T03:30:00+00:00", **extra}).json()

    def test_overview_counts_what_needs_a_person_and_respects_cancellation_and_scope(self):
        self.contract("C-OV", monthly=False, sla_hours=8)
        late = self.log("WO-LATE", arrived_at="2026-03-10T15:00:00+00:00")
        self.log("WO-OK", arrived_at="2026-03-10T05:00:00+00:00")
        done = self.log("WO-DONE", arrived_at="2026-03-10T05:00:00+00:00", restored_at="2026-03-10T06:00:00+00:00")
        wo = self.api("overview").json()["work_orders"]
        self.assertEqual((wo["open"], wo["late"], wo["awaiting_verification"], wo["attention"]), (3, 1, 1, 2))
        self.assertEqual([(i["reference"], i["late"], i["next_step"]) for i in wo["items"]],
                         [("WO-LATE", True, "Review the late response"), ("WO-DONE", False, "Confirm the work is complete")])
        vendor = self.api("overview").json()["vendors"]
        cancel = self.client.post(f"/api/v1/workspaces/{self.ws.pk}/work-orders/{late['id']}/cancel",
                                  {"revision": late["revision"], "note": "Logged in error"}, content_type="application/json")
        self.assertEqual(cancel.status_code, 200)
        wo = self.api("overview").json()["work_orders"]
        self.assertEqual((wo["open"], wo["late"], wo["attention"]), (2, 0, 1))
        # a person limited to another site sees none of it
        other = Site.objects.create(workspace=self.ws, name="Annex", timezone="Asia/Kolkata")
        verifier = get_user_model().objects.create_user("annex-ov")
        grant = Membership.objects.create(workspace=self.ws, user=verifier, role=Role.VERIFIER, all_sites=False)
        SiteGrant.objects.create(workspace=self.ws, membership=grant, site=other)
        self.client.force_login(verifier)
        wo = self.client.get(f"/api/v1/workspaces/{self.ws.pk}/overview").json()["work_orders"]
        self.assertEqual((wo["open"], wo["attention"], wo["items"]), (0, 0, []))


class DuplicateInvoiceStabilityTests(FlowBase):
    def test_two_invoices_sharing_a_number_do_not_rewrite_the_issue_on_every_sweep(self):
        from assurance.models import CaseEvent
        self.invoice("INV/9", [{"description": "Fee", "category": "base_fee", "amount": "10000"}])
        self.invoice("INV-9", [{"description": "Fee revised", "category": "base_fee", "amount": "11000"}])
        case = Case.objects.get(rule_id="R-BILL-01", state__in=Case.ACTIVE)
        for _ in range(3):
            monitor.run(self.ws.pk)
        self.assertEqual(Case.objects.filter(rule_id="R-BILL-01").count(), 1)
        case.refresh_from_db()
        # at most the one rewrite that happened while the second invoice was first being imported
        self.assertLessEqual(CaseEvent.objects.filter(case=case, kind="re_evaluated").count(), 1)
        self.assertEqual(len(case.evaluation["facts"]["invoice_ids"]), 2)
