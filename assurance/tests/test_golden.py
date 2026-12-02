"""Golden synthetic scenario (spec §15) plus isolation, replay, immutability and action-safety tests.

Runs the real seed through the service layer, then asserts exact outcomes. PostgreSQL-specific
assertions (triggers) are skipped on SQLite.
"""
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, InternalError, ProgrammingError, connection, transaction
from django.test import TestCase, override_settings

from activity.models import AgentControl, DomainEvent
from assurance import actions, evidence, monitor
from assurance.finance import ledger_for
from assurance.models import ActionDraft, Case, Invoice, SendAttempt
from contracts import service as contracts
from contracts.models import Contract, ContractVersion, ObligationOccurrence
from documents.models import Document
from foundation.models import Workspace
from foundation.registry import Conflict


class GoldenScenarioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            call_command("seed_demo", "--name", "Golden", stdout=open("/dev/null", "w"))
        cls.ws = Workspace.objects.get(name="Golden")
        users = get_user_model().objects
        cls.demo, cls.verifier, cls.outsider = users.get(username="demo"), users.get(username="verifier"), users.get(username="buyer-b")

    def api(self, user, path, method="get", body=None, **headers):
        self.client.force_login(user)
        call = getattr(self.client, method)
        url = f"/api/v1/workspaces/{self.ws.pk}/{path}"
        if method == "get":
            return call(url)
        return call(url, data=json.dumps(body or {}), content_type="application/json", **headers)

    @mock.patch("ai_gateway.intelligence.complete_json")
    def test_ask_uses_workspace_name_and_readable_sources(self, complete):
        complete.return_value = ({"answer": "Review the issues in Golden.", "confidence": "grounded",
                                  "citations": ["Open issues", "kpis.open_issues (value 0)", "vendors: []",
                                                "Open issues", "Contract invented"]}, SimpleNamespace(model="synthetic"))
        response = self.api(self.demo, "ask", "post", {"question": "What needs attention?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["citations"], ["Open issues"])
        payload = complete.call_args.args[2]
        self.assertEqual(json.loads(payload)["records"]["Workspace"], self.ws.name)
        self.assertNotIn(str(self.ws.pk), payload)
        self.assertEqual(str(complete.call_args.kwargs["workspace_id"]), str(self.ws.pk))

    def case(self, rule, **kw):
        return Case.objects.get(workspace=self.ws, rule_id=rule, **kw)

    # ---------- worked example outcomes ----------
    def test_expected_findings_and_ledger(self):
        rules = sorted(Case.objects.filter(workspace=self.ws).values_list("rule_id", flat=True))
        self.assertEqual(rules, ["R-BILL-01", "R-BILL-02", "R-BILL-03", "R-BILL-04", "R-PM-02", "R-PM-03",
                                 "R-REN-01", "R-SLA-01", "R-SLA-01"])
        included = self.case("R-BILL-03")
        self.assertEqual((included.amount, included.invoice_line.item_code), (Decimal("18500.00"), "PRT-CTR-01"))
        self.assertFalse(Case.objects.filter(workspace=self.ws, invoice_line__item_code="PRT-VLV-09").exists())  # T10
        partial = self.case("R-PM-02")
        self.assertEqual(partial.evaluation["facts"]["missing"], ["HVAC-B07", "HVAC-B08"])  # T07
        ledger = ledger_for(Case.objects.filter(workspace=self.ws))["INR"]
        self.assertEqual((ledger["potential"], ledger["confirmed"], ledger["realized"]),
                         (Decimal("18500.00"), Decimal("5000.00"), Decimal("5000.00")))  # T11
        self.assertEqual(Invoice.objects.filter(workspace=self.ws, number="CA/2026/Q3-118").count(), 1)  # exact dup
        breach = Case.objects.get(workspace=self.ws, work_order__reference="WO-7781")
        unknown = Case.objects.get(workspace=self.ws, work_order__reference="WO-7795")
        self.assertEqual((breach.evaluation["outcome"], unknown.evaluation["outcome"]), ("breach", "unknown"))  # T09

    def test_duplicate_evidence_keeps_receipts_and_ambiguous_asset_routes_to_review(self):
        doc = Document.objects.get(workspace=self.ws, title__contains="2026-08-12")
        self.assertEqual(doc.receipts.count(), 2)  # T06
        ambiguous = self.ws.servicerecord_set.get(asset_refs=["AHU-01"])
        self.assertEqual(ambiguous.status, "needs_review")
        self.assertFalse(ambiguous.links.exists())  # T08: no auto-linkage

    # ---------- T05: replay / restart ----------
    def test_monitor_replay_is_idempotent(self):
        cases, occurrences = Case.objects.count(), ObligationOccurrence.objects.count()
        monitor.run(self.ws.pk)
        monitor.run(self.ws.pk)
        self.assertEqual((Case.objects.count(), ObligationOccurrence.objects.count()), (cases, occurrences))

    # ---------- CAS-04: new evidence re-evaluates and closes on accepted proof ----------
    def test_late_reports_resolve_the_partial_case(self):
        partial = self.case("R-PM-02")
        vendor = partial.vendor
        evidence.create_record(self.demo, self.ws.pk, {"vendor_id": vendor.pk, "site_id": partial.site_id,
                                                       "service_date": "2026-09-25", "asset_refs": ["HVAC-B07", "HVAC-B08"]})
        monitor.run(self.ws.pk)
        partial.refresh_from_db()
        self.assertEqual(partial.state, "resolved_verified")
        self.assertTrue(partial.events.filter(kind="resolved", actor_type="rule").exists())

    # ---------- T01: tenant and site isolation through the HTTP API ----------
    def test_cross_tenant_guessed_ids_return_404(self):
        case = self.case("R-BILL-03")
        contract = Contract.objects.get(workspace=self.ws, reference="CA-AMC-2026")
        doc = Document.objects.filter(workspace=self.ws).first()
        for path in (f"cases/{case.pk}", f"contracts/{contract.pk}", f"invoices/{case.invoice_id}",
                     f"documents/{doc.pk}", f"documents/{doc.pk}/download", "overview", "cases", "search?q=HVAC"):
            self.assertEqual(self.api(self.outsider, path).status_code, 404, path)
        response = self.api(self.outsider, f"cases/{case.pk}/transitions", "post", {"action": "comment", "reason": "x"})
        self.assertEqual(response.status_code, 404)

    def test_site_scoped_verifier_sees_only_their_site(self):
        response = self.api(self.verifier, "cases?tab=open")
        sites = {row["site"] for row in response.json()["items"]}
        self.assertEqual(sites, {"Tower A"})  # Tower B and workspace-level (site-less) cases hidden
        tower_b = self.case("R-PM-02")
        self.assertEqual(self.api(self.verifier, f"cases/{tower_b.pk}").status_code, 404)
        contract = Contract.objects.get(workspace=self.ws, reference="CA-AMC-2026")  # covers Tower A and B
        self.assertEqual(self.api(self.verifier, f"contracts/{contract.pk}").status_code, 404)
        self.assertEqual(self.api(self.verifier, "agent/run", "post").status_code, 403)

    # ---------- CTR-04: immutability ----------
    @skipUnless(connection.vendor == "postgresql", "PostgreSQL trigger")
    def test_database_rejects_changes_to_approved_terms(self):
        version = ContractVersion.objects.get(contract__reference="CA-AMC-2026", contract__workspace=self.ws, number=1)
        with self.assertRaises((InternalError, ProgrammingError, IntegrityError)), transaction.atomic():
            ContractVersion.objects.filter(pk=version.pk).update(notice_days=10)
        with self.assertRaises((InternalError, ProgrammingError, IntegrityError)), transaction.atomic():
            version.obligations.update(title="changed")
        with self.assertRaises((InternalError, ProgrammingError, IntegrityError)), transaction.atomic():
            DomainEvent.objects.filter(workspace=self.ws).update(summary="rewritten")

    def test_amendment_starting_mid_period_is_blocked(self):  # T03
        contract = Contract.objects.get(workspace=self.ws, reference="CA-AMC-2026")
        contracts.amend(self.demo, self.ws.pk, contract.pk, "Add units")
        draft = contract.versions.get(status="draft")
        contracts.update_terms(self.demo, self.ws.pk, contract.pk, draft.revision, {"effective_start": "2026-11-15"})
        draft.refresh_from_db()
        self.assertTrue(any("mid-period" in b for b in contracts.blockers(draft)))
        with self.assertRaises(Exception):
            contracts.approve(self.demo, self.ws.pk, contract.pk, draft.revision, "k1")
        self.assertEqual(contract.versions.get(number=1).status, "approved")  # history unchanged

    # ---------- ACT: approval binding, pause, replay ----------
    def test_edit_after_approval_invalidates_and_pause_blocks(self):
        draft = ActionDraft.objects.get(case=self.case("R-PM-02"), status="draft")
        actions.approve_draft(self.demo, self.ws.pk, draft.pk, draft.revision)
        draft.refresh_from_db()
        actions.edit_draft(self.demo, self.ws.pk, draft.pk, draft.revision, draft.subject, draft.body + " Thanks.")
        with self.assertRaises(Conflict):  # T14
            actions.send_draft(self.demo, self.ws.pk, draft.pk, "k-edit")
        draft.refresh_from_db()
        actions.approve_draft(self.demo, self.ws.pk, draft.pk, draft.revision)
        AgentControl.objects.filter(workspace=self.ws).update(outbound_paused=True)
        with self.assertRaises(Conflict):  # T16
            actions.send_draft(self.demo, self.ws.pk, draft.pk, "k-paused")
        self.assertEqual(SendAttempt.objects.get(idempotency_key=f"{self.ws.pk}:k-paused").outcome, "blocked")
        AgentControl.objects.filter(workspace=self.ws).update(outbound_paused=False)
        actions.send_draft(self.demo, self.ws.pk, draft.pk, "k-ok")
        actions.send_draft(self.demo, self.ws.pk, draft.pk, "k-ok")  # replay → no second send (ACT-03)
        self.assertEqual(SendAttempt.objects.filter(draft=draft, outcome="accepted").count(), 1)

    def test_finance_capability_is_explicit(self):
        case = self.case("R-BILL-03")
        response = self.api(self.verifier, f"cases/{case.pk}/exposure", "post", {"kind": "confirmed", "amount": "1"})
        self.assertIn(response.status_code, (403, 404))
        response = self.api(self.demo, f"cases/{case.pk}/exposure", "post",
                            {"kind": "applied", "amount": "100"})
        self.assertEqual(response.status_code, 400)  # applied value needs proof and a confirmed adjustment

    def test_overview_metrics_have_denominators(self):
        data = self.api(self.demo, "overview").json()
        coverage = data["kpis"]["evidence_coverage"]
        self.assertGreater(coverage["denominator"], 0)
        self.assertLessEqual(coverage["numerator"], coverage["denominator"])
        self.assertEqual(data["kpis"]["exposure"]["INR"]["potential"], "18500.00")
        self.assertTrue(all(isinstance(r["vendor"], str) for r in data["vendors"]))
