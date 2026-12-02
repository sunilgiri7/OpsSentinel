"""Golden synthetic demo workspace (spec §4.1, §15). Every record is labelled synthetic.

Built only through the public service layer, so seeding is itself an end-to-end exercise of
contract → obligations → evidence → cases → invoices → ledger → approved follow-up.
"""
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from assurance import actions, cases, evidence, finance, monitor
from assurance import work_orders
from assurance.models import Case, EvidenceLink, WorkOrder
from contracts import service as contracts
from contracts.models import ContractVersion, ExtractedField
from documents.service import ingest
from foundation.models import Asset, Membership, Role, Site, SiteGrant, Vendor, VendorContact, Workspace
from foundation.team import create_workspace

IST = ZoneInfo("Asia/Kolkata")
BANNER = "SYNTHETIC DEMO DOCUMENT — NOT A REAL AGREEMENT. All parties, figures and equipment are fictional."

CONTRACT_PAGES = [
    f"""{BANNER}
ANNUAL MAINTENANCE CONTRACT — CA-AMC-2026
Between Harbor Facilities Pvt Ltd (the Client) and CoolAir Services (the Contractor).
This Agreement commences on 1 April 2026 and expires on 31 March 2027.
The annual contract value is ₹6,00,000 (Rupees Six Lakh only), exclusive of applicable taxes.
Payment: ₹1,50,000 per quarter against a valid tax invoice.""",
    f"""{BANNER}
Clause 4 — Scope of services
4.1 The Contractor shall maintain the equipment listed in Annexure A at Tower A and Tower B.
4.2 The Contractor shall perform one preventive maintenance visit per calendar quarter for each covered unit.
4.3 A service report signed by the technician shall be submitted within 5 (five) calendar days of each visit.
4.4 Breakdown response: the Contractor shall attend site within 8 (eight) elapsed hours of a breakdown being reported.
Clause 9 — Term and renewal
9.2 Either party may decline renewal by giving 90 (ninety) days written notice before expiry.""",
    f"""{BANNER}
ANNEXURE A — COVERED EQUIPMENT
Tower A: """ + ", ".join(f"HVAC-A{i:02d}" for i in range(1, 13)) + """
Tower B: """ + ", ".join(f"HVAC-B{i:02d}" for i in range(1, 9)),
    f"""{BANNER}
ANNEXURE B — PARTS INCLUDED IN THE CONTRACT PRICE
PRT-CTR-01 – Compressor contactor
PRT-FLT-02 – Filter set (pre and fine)
PRT-CAP-03 – Run capacitor
Parts not listed in Annexure B are chargeable only against an approved purchase order.""",
]


def report_text(vendor, site, date, assets):
    return (f"{BANNER}\nSERVICE REPORT — {vendor}\nSite: {site}\nVisit date: {date}\n"
            "Units serviced: " + ", ".join(assets) + "\nTechnician signature: [synthetic]\n")


class Command(BaseCommand):
    help = "Create the synthetic demo workspace (local development only)."

    def add_arguments(self, parser):
        parser.add_argument("--name", default="Harbor Facilities (synthetic demo)")
        parser.add_argument("--password", default="demo-synthetic-only")

    def handle(self, *args, name, password, **options):
        if not settings.DEBUG:
            raise CommandError("Demo seeding is disabled when DJANGO_DEBUG is false.")
        if Workspace.objects.filter(name=name).exists():
            self.stdout.write(f"'{name}' already exists. Use --name to create another copy.")
            return
        users = get_user_model().objects
        user = users.filter(username="demo").first() or users.create_user("demo", "demo@example.invalid", password)
        verifier = users.filter(username="verifier").first() or users.create_user("verifier", "verifier@example.invalid", password)
        for account, first, last in ((user, "Arjun", "Mehta"), (verifier, "Kavya", "Nair")):
            if not account.first_name:
                account.first_name, account.last_name = first, last
                account.save(update_fields=["first_name", "last_name"])
        with transaction.atomic():
            ws = self.build(user, verifier, name)
            from foundation import people
            for person_name, email, roles in (("Rahul Iyer", "rahul.finance@harbor.example.invalid", ["finance"]),
                                              ("Meera Das", "meera.fm@harbor.example.invalid", ["fm"])):
                if not get_user_model().objects.filter(username=email).exists():
                    people.add_person(user, ws.pk, {"name": person_name, "email": email, "roles": roles, "all_sites": True})
        self.stdout.write(self.style.SUCCESS(
            f"Created '{ws.name}'. Sign in as demo / {password} (owner + finance) or verifier / {password} (Tower A only)."))

    def build(self, user, verifier, name):
        ws = create_workspace(user, name, "INR", "Asia/Kolkata")
        Membership.objects.create(workspace=ws, user=user, role=Role.FINANCE, all_sites=True)
        towers = {k: Site.objects.create(workspace=ws, name=f"Tower {k}", external_id=f"SITE-{k}", timezone="Asia/Kolkata")
                  for k in "AB"}
        hub = Site.objects.create(workspace=ws, name="Logistics Hub", external_id="SITE-HUB", timezone="Asia/Kolkata")
        vm = Membership.objects.create(workspace=ws, user=verifier, role=Role.VERIFIER)
        SiteGrant.objects.create(workspace=ws, membership=vm, site=towers["A"])
        coolair = Vendor.objects.create(workspace=ws, name="CoolAir Services (synthetic)", external_id="V-COOLAIR")
        polar = Vendor.objects.create(workspace=ws, name="Polar Chillers (synthetic)", external_id="V-POLAR")
        desk = VendorContact.objects.create(workspace=ws, vendor=coolair, name="CoolAir service desk",
                                            email="service-desk@coolair.example.invalid")
        from django.utils import timezone
        desk.verified_at = timezone.now()
        desk.save(update_fields=["verified_at"])
        VendorContact.objects.create(workspace=ws, vendor=polar, name="Polar accounts", email="accounts@polar.example.invalid")
        hvac = []
        for tower, count in (("A", 12), ("B", 8)):
            for i in range(1, count + 1):
                hvac.append(Asset.objects.create(workspace=ws, site=towers[tower], name=f"Split AC {tower}{i:02d}",
                                                 external_id=f"HVAC-{tower}{i:02d}", equipment_type="HVAC split unit",
                                                 serial=f"SYN-{tower}{i:04d}"))
        for tower in "AB":  # same label at two sites: drives the ambiguity case (T08)
            Asset.objects.create(workspace=ws, site=towers[tower], name=f"Air handling unit {tower}", external_id="AHU-01",
                                 equipment_type="AHU")
        chillers = [Asset.objects.create(workspace=ws, site=hub, name=f"Chiller {i}", external_id=f"CH-0{i}",
                                         equipment_type="Chiller", serial=f"SYN-CH{i}") for i in (1, 2, 3)]

        # ---- Contract 1: CoolAir HVAC AMC, built through extraction → review → approval ----
        doc, _ = ingest(ws, raw="\f".join(CONTRACT_PAGES).encode(), filename="CA-AMC-2026 signed contract (synthetic).txt",
                        kind="contract", actor=user, synthetic=True)
        contract = contracts.create(user, ws.pk, {"vendor_id": coolair.pk, "reference": "CA-AMC-2026",
                                                  "title": "HVAC annual maintenance — Towers A & B", "document_ids": [str(doc.pk)],
                                                  "synthetic": True})
        contracts.run_extraction(user, ws.pk, contract.pk)
        version = ContractVersion.objects.get(contract=contract, number=1)
        for field in version.fields.exclude(status__in=("unknown", "ambiguous")):
            contracts.review_field(user, ws.pk, contract.pk, field.pk, "accept")
        rev = lambda: ContractVersion.objects.get(pk=version.pk).revision
        contracts.update_terms(user, ws.pk, contract.pk, rev(), {
            "auto_renews": False,
            "fee_schedule": [{"label": "Quarterly AMC fee", "period": "calendar_quarter", "amount": "150000.00"}]})
        ref = lambda page, quote: [{"document_id": str(doc.pk), "page": page, "quote": quote}]
        contracts.save_obligation(user, ws.pk, contract.pk, rev(), {
            "key": "pm-quarterly", "kind": "preventive_maintenance", "title": "Quarterly preventive maintenance",
            "scope_kind": "asset", "schedule": {"kind": "calendar_quarter", "grace_days": 5},
            "proof": {"required": ["asset_id", "service_date", "technician_signature"],
                      "site_confirmation_required": False, "report_days": 5},
            "source_refs": ref(2, "4.2 The Contractor shall perform one preventive maintenance visit per calendar quarter")})
        contracts.save_obligation(user, ws.pk, contract.pk, rev(), {
            "key": "breakdown-arrival", "kind": "breakdown_response", "title": "Breakdown arrival within 8 hours",
            "scope_kind": "site", "sla": {"hours": 8, "end_event": "arrived"},
            "source_refs": ref(2, "4.4 Breakdown response: the Contractor shall attend site within 8 (eight) elapsed hours")})
        contracts.set_coverage(user, ws.pk, contract.pk, rev(), [str(a.pk) for a in hvac])
        contracts.approve(user, ws.pk, contract.pk, rev(), f"seed-{uuid.uuid4()}", monitoring_from="2026-04-01")  # demo backfills history

        # ---- Contract 2: Polar chillers, monthly PM, site confirmation required, notice term unknown ----
        doc2, _ = ingest(ws, raw=f"{BANNER}\nCHILLER MAINTENANCE AGREEMENT PC-AMC-2026\nMonthly preventive maintenance of "
                         "chillers CH-01, CH-02 and CH-03 at the Logistics Hub. Each visit must be confirmed by the site "
                         "supervisor.\nTerm: 1 July 2026 to 30 June 2027.".encode(),
                         filename="PC-AMC-2026 chiller agreement (synthetic).txt", kind="contract", actor=user, synthetic=True)
        chiller = contracts.create(user, ws.pk, {"vendor_id": polar.pk, "reference": "PC-AMC-2026",
                                                 "title": "Chiller maintenance — Logistics Hub", "document_ids": [str(doc2.pk)],
                                                 "synthetic": True})
        v2 = ContractVersion.objects.get(contract=chiller, number=1)
        r2 = lambda: ContractVersion.objects.get(pk=v2.pk).revision
        contracts.update_terms(user, ws.pk, chiller.pk, r2(), {"effective_start": "2026-07-01", "effective_end": "2027-06-30",
                                                                "annual_value": "300000"})
        contracts.save_obligation(user, ws.pk, chiller.pk, r2(), {
            "key": "pm-monthly", "kind": "preventive_maintenance", "title": "Monthly chiller PM",
            "scope_kind": "asset", "schedule": {"kind": "calendar_month", "grace_days": 5},
            "proof": {"required": ["asset_id", "service_date"], "site_confirmation_required": True},
            "source_refs": [{"document_id": str(doc2.pk), "page": 1, "quote": "Monthly preventive maintenance of chillers"}]})
        contracts.set_coverage(user, ws.pk, chiller.pk, r2(), [str(a.pk) for a in chillers])
        contracts.approve(user, ws.pk, chiller.pk, r2(), f"seed-{uuid.uuid4()}", monitoring_from="2026-07-01")

        # ---- Evidence ----
        def report(vendor, site, day, labels, received_days=2, upload_twice=False):
            raw = report_text(vendor.name, site.name if site else "not stated", day, labels).encode()
            d, _ = ingest(ws, raw=raw, filename=f"Service report {vendor.external_id} {day}.txt", kind="service_report",
                          actor=user, channel="email", sender="reports@vendor.example.invalid", synthetic=True)
            if upload_twice:  # same bytes by upload: one document, two receipts (T06)
                ingest(ws, raw=raw, filename=f"Service report {day} (re-upload).txt", kind="service_report", actor=user,
                       synthetic=True)
            received = datetime.fromisoformat(day).replace(hour=18, tzinfo=IST) + timedelta(days=received_days)
            return evidence.create_record(user, ws.pk, {"vendor_id": coolair.pk if vendor == coolair else polar.pk,
                                                        "site_id": site.pk if site else None, "service_date": day,
                                                        "asset_refs": labels, "document_id": d.pk, "received_at": received},
                                          synthetic=True, channel="email")
        a_labels = [f"HVAC-A{i:02d}" for i in range(1, 13)]
        b_labels = [f"HVAC-B{i:02d}" for i in range(1, 9)]
        report(coolair, towers["A"], "2026-05-14", a_labels)
        report(coolair, towers["B"], "2026-05-16", b_labels)
        report(coolair, towers["A"], "2026-08-12", a_labels, upload_twice=True)
        report(coolair, towers["B"], "2026-08-19", b_labels[:6])  # 6 of 8: two units without evidence (T07)
        report(coolair, towers["A"], "2026-11-21", a_labels[:5], received_days=1)  # Q4 in progress
        report(coolair, None, "2026-11-22", ["AHU-01"], received_days=1)  # no site + label at two sites (T08)
        for month in ("2026-07-15", "2026-08-14", "2026-09-15", "2026-10-15", "2026-11-14"):
            rec = report(polar, hub, month, ["CH-01", "CH-02", "CH-03"])
            if month < "2026-10-01":
                for link in rec.links.filter(state=EvidenceLink.State.ACCEPTED):
                    evidence.decide_link(user, ws.pk, link.pk, "confirm", "Site supervisor checked the log book (synthetic).")

        # ---- Breakdown tickets (SLA) ----
        at = lambda s: datetime.fromisoformat(s).replace(tzinfo=IST)
        WorkOrder.objects.create(workspace=ws, vendor=coolair, site=towers["A"], asset=hvac[2], reference="WO-7702",
                                 description="Unit not cooling", reported_at=at("2026-10-09T09:15"),
                                 arrived_at=at("2026-10-09T13:40"), restored_at=at("2026-10-09T16:00"), synthetic=True)
        WorkOrder.objects.create(workspace=ws, vendor=coolair, site=towers["B"], asset=hvac[14], reference="WO-7781",
                                 description="Water leakage from indoor unit", reported_at=at("2026-11-18T10:00"),
                                 arrived_at=at("2026-11-18T21:30"), synthetic=True)
        WorkOrder.objects.create(workspace=ws, vendor=coolair, site=towers["A"], asset=hvac[7], reference="WO-7795",
                                 description="Tripping compressor", reported_at=at("2026-11-26T09:00"), synthetic=True)
        for order in WorkOrder.objects.filter(workspace=ws):
            order.status = work_orders.derive_status(order)
            order.priority = "high" if order.reference == "WO-7795" else "normal"
            order.save()

        # ---- Finance ----
        finance.create_authorization(user, ws.pk, {"vendor_id": coolair.pk, "contract_id": contract.pk,
                                                    "reference": "PO-CHG-118", "item_code": "PRT-VLV-09",
                                                    "description": "Expansion valve replacement, HVAC-B03 (approved change order)",
                                                    "amount": "5000", "currency": "INR", "valid_from": "2026-08-01"})
        q2 = {"vendor_id": coolair.pk, "contract_id": contract.pk, "currency": "INR", "issue_date": "2026-07-05",
              "period_start": "2026-04-01", "period_end": "2026-06-30", "po_reference": "PO-AMC-2026"}
        finance.import_invoice(user, ws.pk, {**q2, "number": "CA/2026/Q2-087", "subtotal": "150000", "tax": "27000",
                                              "total": "177000", "lines": [{"description": "Quarterly AMC fee Q2",
                                                                            "category": "base_fee", "amount": "150000"}]}, synthetic=True)
        revised, _ = finance.import_invoice(user, ws.pk, {**q2, "number": "CA-2026-Q2-087", "issue_date": "2026-07-20",
                                                           "subtotal": "155000", "tax": "27900", "total": "182900",
                                                           "lines": [{"description": "Quarterly AMC fee Q2 (revised)",
                                                                      "category": "base_fee", "amount": "155000"}]}, synthetic=True)
        q3 = {"vendor_id": coolair.pk, "contract_id": contract.pk, "currency": "INR", "number": "CA/2026/Q3-118",
              "issue_date": "2026-10-04", "period_start": "2026-07-01", "period_end": "2026-09-30",
              "subtotal": "173500", "tax": "31230", "total": "204730", "po_reference": "PO-AMC-2026",
              "lines": [{"description": "Quarterly AMC fee Q3", "category": "base_fee", "amount": "150000"},
                        {"description": "Compressor contactor replaced — HVAC-A04", "category": "part",
                         "item_code": "PRT-CTR-01", "quantity": "1", "unit_rate": "18500", "amount": "18500"},
                        {"description": "Expansion valve replacement — HVAC-B03", "category": "part",
                         "item_code": "PRT-VLV-09", "quantity": "1", "unit_rate": "5000", "amount": "5000",
                         "work_order_ref": "WO-7781"}]}
        finance.import_invoice(user, ws.pk, q3, synthetic=True)
        finance.import_invoice(user, ws.pk, q3, synthetic=True)  # exact duplicate → deduplicated (R-BILL-01)

        monitor.run(ws.pk)

        # Finance confirms and realizes the ₹5,000 excess on the revised Q2 invoice (with credit-note proof).
        excess = Case.objects.get(workspace=ws, invoice=revised, rule_id="R-BILL-02")
        finance.record_exposure(user, ws.pk, excess.pk, "confirmed", "5000", "Vendor agreed the revised fee was an error.")
        credit_doc, _ = ingest(ws, raw=f"{BANNER}\nCREDIT NOTE CN-2026-031 against CA-2026-Q2-087: INR 5,000.00".encode(),
                               filename="Credit note CN-2026-031 (synthetic).txt", kind="invoice", actor=user, synthetic=True)
        finance.record_exposure(user, ws.pk, excess.pk, "applied", "5000", "Credit note CN-2026-031 applied.", credit_doc.pk)
        excess.refresh_from_db()
        cases.transition(user, ws.pk, excess.pk, {"action": "resolve", "revision": excess.revision,
                                                   "reason": "Credit note received and applied to the payable."})

        # Follow-ups: one awaiting vendor (sandbox send), one draft awaiting approval.
        unknown_sla = Case.objects.get(workspace=ws, work_order__reference="WO-7795")
        draft = actions.create_draft(user, ws.pk, unknown_sla.pk, desk.pk)
        actions.approve_draft(user, ws.pk, draft.pk, draft.revision)
        actions.send_draft(user, ws.pk, draft.pk, f"seed-{uuid.uuid4()}")
        partial = Case.objects.get(workspace=ws, rule_id="R-PM-02")
        actions.create_draft(user, ws.pk, partial.pk, desk.pk)
        partial.refresh_from_db()
        cases.transition(user, ws.pk, partial.pk, {"action": "assign", "owner_id": user.pk, "revision": partial.revision})

        # A second tenant with an overlapping asset ID, to demonstrate isolation (T01).
        other_owner = get_user_model().objects.filter(username="buyer-b").first() or \
            get_user_model().objects.create_user("buyer-b", "buyer-b@example.invalid", uuid.uuid4().hex)
        other = create_workspace(other_owner, f"Synthetic buyer B ({ws.pk.hex[:6]})", "INR", "Asia/Kolkata")
        other_site = Site.objects.create(workspace=other, name="Other campus", timezone="Asia/Kolkata")
        Asset.objects.create(workspace=other, site=other_site, name="Other HVAC", external_id="HVAC-A01", equipment_type="HVAC")
        assert ExtractedField.objects.filter(version=version).exists()
        return ws
