"""Invoice assurance and exposure ledger (FIN-01..05). No payment action exists anywhere in this module."""
import hashlib
import json
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from activity.service import record
from contracts.models import Contract, ContractVersion, ObligationOccurrence
from documents.models import Document
from foundation.capabilities import filter_sites, require, site_scope
from foundation.defaults import CURRENCIES
from foundation.models import Site, Vendor
from foundation.registry import Conflict
from . import cases, rules, work_orders
from .models import Authorization, Case, ExposureEntry, Invoice, InvoiceLine

CATEGORIES = ("base_fee", "part", "labour", "extra", "other")


def visible_invoices(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    return filter_sites(Invoice.objects.filter(workspace_id=workspace_id), scope)


def dec(value, label, *, allow_none=True, negative=False):
    if value in (None, ""):
        if allow_none:
            return None
        raise ValidationError(f"{label} is required.")
    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValidationError(f"{label} must be a decimal string.") from exc
    if not amount.is_finite() or amount.as_tuple().exponent < -3 or (amount < 0 and not negative):
        raise ValidationError(f"{label} is not a valid amount.")
    return amount


def iso(value, label):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{label} must be an ISO date.") from exc


def normalize_number(number):
    return re.sub(r"[^A-Z0-9]", "", number.upper())


@transaction.atomic
def import_invoice(user, workspace_id, data, *, synthetic=False):
    vendor = Vendor.objects.filter(workspace_id=workspace_id, pk=data.get("vendor_id")).first()
    if vendor is None:
        raise ValidationError("Select the billing vendor.")
    site = Site.objects.filter(workspace_id=workspace_id, pk=data["site_id"]).first() if data.get("site_id") else None
    if data.get("site_id") and site is None:
        raise ValidationError("Select an active site.")
    if user is not None:
        require(user, workspace_id, "invoice.add", [site.pk if site else None])
    number = str(data.get("number", "")).strip()
    currency = data.get("currency")
    if not number or currency not in CURRENCIES:
        raise ValidationError("Enter the vendor invoice number and an ISO currency.")
    lines = data.get("lines") or []
    if not isinstance(lines, list) or not 1 <= len(lines) <= 500:
        raise ValidationError("Enter between 1 and 500 invoice lines.")
    clean_lines = []
    for index, line in enumerate(lines, 1):
        category = line.get("category", "other")
        if category not in CATEGORIES:
            raise ValidationError(f"Line {index}: unknown category.")
        clean_lines.append({
            "number": index, "description": str(line.get("description", "")).strip()[:300] or f"Line {index}",
            "category": category, "item_code": str(line.get("item_code", "")).strip()[:40],
            "quantity": dec(line.get("quantity"), f"Line {index} quantity"),
            "unit_rate": dec(line.get("unit_rate"), f"Line {index} rate"),
            "amount": dec(line.get("amount"), f"Line {index} amount"),
            "work_order_ref": str(line.get("work_order_ref") or "").strip()[:80],
        })
    header = {
        "kind": data.get("kind", "bill"), "number": number, "currency": currency,
        "issue_date": iso(data.get("issue_date"), "Issue date"),
        "period_start": iso(data.get("period_start"), "Period start"),
        "period_end": iso(data.get("period_end"), "Period end"),
        "subtotal": dec(data.get("subtotal"), "Subtotal"), "tax": dec(data.get("tax"), "Tax"),
        "total": dec(data.get("total"), "Total"), "po_reference": str(data.get("po_reference", ""))[:80],
    }
    if header["kind"] not in ("bill", "credit_note"):
        raise ValidationError("Kind must be bill or credit_note.")
    # A blank reference is left out so invoices imported before this field existed keep their duplicate-detection hash.
    hashed = [{k: v for k, v in line.items() if not (k == "work_order_ref" and not v)} for line in clean_lines]
    canonical = json.dumps({"vendor": str(vendor.pk), **header, "lines": hashed}, default=str, sort_keys=True)
    content_hash = hashlib.sha256(canonical.encode()).hexdigest()
    existing = Invoice.objects.filter(workspace_id=workspace_id, content_hash=content_hash).first()
    if existing:
        record(workspace_id, "invoice.duplicate_receipt", existing,
               f"Identical copy of invoice {number} received again; kept one record", actor=user)
        return existing, True
    contract = None
    if data.get("contract_id"):
        contract = Contract.objects.filter(workspace_id=workspace_id, pk=data["contract_id"], vendor=vendor).first()
        if contract is None:
            raise ValidationError("The contract does not belong to this vendor.")
    else:
        found = candidate_contracts(workspace_id, vendor, header["period_start"])
        contract = found[0] if len(found) == 1 else None  # never guess between several contracts
    document = None
    if data.get("document_id"):
        document = Document.objects.filter(workspace_id=workspace_id, pk=data["document_id"]).first()
    credit_for = None
    if header["kind"] == "credit_note" and data.get("credit_for_id"):
        credit_for = Invoice.objects.filter(workspace_id=workspace_id, pk=data["credit_for_id"], vendor=vendor).first()
    invoice = Invoice.objects.create(
        workspace_id=workspace_id, vendor=vendor, contract=contract, site=site, document=document,
        normalized_number=normalize_number(number), content_hash=content_hash, imported_by=user,
        credit_for=credit_for, synthetic=synthetic, **header)
    InvoiceLine.objects.bulk_create([
        InvoiceLine(invoice=invoice, work_order=work_orders.match(workspace_id, vendor.pk, line["work_order_ref"]), **line)
        for line in clean_lines])
    record(workspace_id, "invoice.imported", invoice, f"Invoice {number} from {vendor.name} imported",
           actor=user, site=site, total=str(header["total"]), currency=currency)
    if header["kind"] == "bill":
        evaluate(invoice)
    return invoice, False


def candidate_contracts(workspace_id, vendor, period_start):
    """Contracts of this vendor whose approved term covers the billing period. One means we can link it safely."""
    if period_start is None:
        return []
    return list(Contract.objects.filter(
        workspace_id=workspace_id, vendor=vendor, current_version__isnull=False,
        current_version__effective_start__lte=period_start, current_version__effective_end__gte=period_start))


@transaction.atomic
def link_contract(user, workspace_id, invoice_id, contract_id):
    invoice = visible_invoices(user, workspace_id).filter(pk=invoice_id).first()
    if invoice is None:
        raise Http404
    require(user, workspace_id, "invoice.add", [invoice.site_id])
    contract = Contract.objects.filter(workspace_id=workspace_id, pk=contract_id, vendor=invoice.vendor).first()
    if contract is None:
        raise ValidationError("Choose one of this vendor's contracts.")
    invoice.contract = contract
    invoice.save(update_fields=["contract", "updated_at"])
    evaluate(invoice)
    record(workspace_id, "invoice.contract_linked", invoice, f"Invoice {invoice.number} linked to contract {contract.reference}", actor=user)
    return invoice


def approved_version(invoice):
    if invoice.contract is None or invoice.period_start is None:
        return None
    return invoice.contract.versions.filter(
        status__in=(ContractVersion.Status.APPROVED, ContractVersion.Status.SUPERSEDED),
        effective_start__lte=invoice.period_start, effective_end__gte=invoice.period_start,
    ).order_by("-number").first()


def evaluate(invoice):
    """Run every invoice rule; upsert or resolve cases. Safe to re-run."""
    ws, opened = invoice.workspace_id, 0
    common = {"site": invoice.site, "vendor": invoice.vendor, "contract": invoice.contract, "invoice": invoice,
              "currency": invoice.currency}
    lines = list(invoice.lines.all())

    def apply(fingerprint, result, **extra):
        nonlocal opened
        if result.actionable:
            _, changed = cases.upsert(ws, fingerprint, result, **{**common, **extra})
            opened += changed
        else:
            cases.resolve_by_rule(ws, fingerprint, "Re-checked against the approved contract: this issue no longer applies.")

    apply(f"bill-arith|{invoice.pk}", rules.arithmetic(lines=[l.amount for l in lines], subtotal=invoice.subtotal,
                                                       tax=invoice.tax, total=invoice.total),
          kind="invoice", severity="medium", next_action="Ask the vendor for a corrected invoice")
    twins = Invoice.objects.filter(workspace_id=ws, vendor=invoice.vendor, normalized_number=invoice.normalized_number,
                                   currency=invoice.currency, kind="bill").exclude(pk=invoice.pk)
    if twins.exists():
        # Every invoice in the group evaluates this one finding, so it must read the same whichever one runs;
        # otherwise each sweep would rewrite it back and forth (and log an update every time).
        group = sorted([invoice, *twins], key=lambda i: (i.created_at, str(i.pk)))
        latest = group[-1]
        apply(f"bill-dup|{invoice.vendor_id}|{invoice.normalized_number}|{invoice.currency}",
              rules.Result("R-BILL-01", "review", f"Possible duplicate of invoice {latest.number}",
                           [f"{len(group)} invoices from {invoice.vendor.name} share number {latest.number} but have different content.",
                            "Exact repeats are deduplicated automatically; changed documents always need review."],
                           facts={"invoice_ids": [str(i.pk) for i in group]}),
              kind="invoice", severity="high", next_action="Compare both invoices and confirm which is valid")
    version = approved_version(invoice)
    if version is None:
        options = candidate_contracts(ws, invoice.vendor, invoice.period_start) if invoice.contract_id is None else []
        if len(options) > 1:
            result = rules.Result("R-BILL-02", "review", "Choose which contract this invoice belongs to",
                                  [f"{invoice.vendor.name} has {len(options)} contracts covering this period: "
                                   f"{', '.join(c.reference for c in options)}.",
                                   "The invoice can't be checked until you choose one."])
        else:
            result = rules.Result("R-BILL-02", "review", "No approved contract covers this billing period",
                                  ["Charges cannot be checked against approved terms. This is unknown exposure, not zero."])
        apply(f"bill-nocontract|{invoice.pk}", result, kind="invoice", severity="medium",
              next_action="Link the invoice to its contract" if options else "Approve a contract that covers this period")
    else:
        cases.resolve_by_rule(ws, f"bill-nocontract|{invoice.pk}",
                              f"The invoice is now checked against approved contract {invoice.contract.reference if invoice.contract else ''}.".replace(" .", "."))
        base_lines = [l for l in lines if l.category == "base_fee"]
        if base_lines and all(l.amount is not None for l in base_lines):
            approved, basis = rules.approved_fee(version.fee_schedule, invoice.period_start, invoice.period_end)
            result = rules.base_fee(billed=sum((l.amount for l in base_lines), Decimal("0")), approved=approved,
                                    period_ok=approved is not None or not version.fee_schedule,
                                    currency_ok=invoice.currency == version.currency, basis=basis)
            apply(f"bill-base|{invoice.pk}", result, kind="invoice", severity="high", invoice_line=base_lines[0],
                  exposure_group=f"line:{base_lines[0].pk}", next_action="Challenge the excess base fee")
        for line in lines:
            if line.category == "base_fee" or line.amount is None:
                continue
            auths = Authorization.objects.filter(
                workspace_id=ws, vendor=invoice.vendor, item_code__iexact=line.item_code,
                valid_from__lte=invoice.period_end or invoice.period_start).filter(
                Q(valid_to__isnull=True) | Q(valid_to__gte=invoice.period_start)) if line.item_code else Authorization.objects.none()
            result = rules.included_item(line_code=line.item_code, line_amount=line.amount,
                                         included=version.included_items,
                                         authorized_refs=list(auths.values_list("reference", flat=True)))
            result.facts.update({"line": line.number, "description": line.description})
            apply(f"bill-incl|{line.pk}", result, kind="invoice", severity="high", invoice_line=line,
                  exposure_group=f"line:{line.pk}", next_action="Request a credit note or justification")
        # Only visits whose deadline (including grace) has passed can lack proof; future visits are not gaps yet.
        occurrences = ObligationOccurrence.objects.filter(
            definition__version__contract=version.contract, definition__version__status__in=(ContractVersion.Status.APPROVED, ContractVersion.Status.SUPERSEDED),
            due_date__gte=invoice.period_start, due_date__lte=invoice.period_end, grace_until__lte=timezone.now(),
        ).exclude(state__in=("cancelled", "waived"))
        expected = occurrences.count()
        gaps = occurrences.filter(evidence_state__in=("missing", "conflicting")).count()
        apply(f"bill-proof|{invoice.pk}", rules.proof_for_period(gaps=gaps, expected=expected), kind="invoice",
              severity="medium", next_action="Hold the finance review until proof arrives")
    refresh_status(invoice)
    return opened


def reevaluate_open(workspace_id):
    """Re-check bills that are not closed, so contract approvals and passing deadlines update their cases."""
    changed = 0
    for invoice in (Invoice.objects.filter(workspace_id=workspace_id, kind="bill").exclude(status=Invoice.Status.CLOSED)
                    .select_related("vendor", "contract", "site")):
        if invoice.contract_id is None:
            found = candidate_contracts(workspace_id, invoice.vendor, invoice.period_start)
            if len(found) == 1:
                invoice.contract = found[0]
                invoice.save(update_fields=["contract", "updated_at"])
        changed += evaluate(invoice)
    return changed


def refresh_status(invoice):
    open_cases = Case.objects.filter(invoice=invoice, state__in=Case.ACTIVE).exists()
    decisions = set(invoice.lines.values_list("decision", flat=True))
    confirmed = ledger_for(Case.objects.filter(invoice=invoice))
    if "challenge" in decisions:
        status = Invoice.Status.DISPUTED
    elif any(v["confirmed"] > v["realized"] for v in confirmed.values()):
        status = Invoice.Status.CREDIT_PENDING
    elif "pending" not in decisions and not open_cases:
        status = Invoice.Status.CLOSED
    elif "pending" not in decisions:
        status = Invoice.Status.REVIEWED
    elif open_cases:
        status = Invoice.Status.REVIEW_REQUIRED
    else:
        status = Invoice.Status.IMPORTED
    if invoice.status != status:
        invoice.status = status
        invoice.save(update_fields=["status", "updated_at"])
    return invoice


@transaction.atomic
def decide_line(user, workspace_id, invoice_id, line_id, decision, reason, revision):
    invoice = visible_invoices(user, workspace_id).filter(pk=invoice_id).first()
    if invoice is None:
        raise Http404
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    require(user, workspace_id, "finance.review", [invoice.site_id])
    if str(revision) != str(invoice.revision):
        raise Conflict("This invoice changed. Reload before deciding.")
    line = invoice.lines.filter(pk=line_id).first()
    if line is None:
        raise Http404
    if decision not in InvoiceLine.Decision.values or decision == "pending":
        raise ValidationError("Choose a review decision.")
    if decision != "approve" and not reason.strip():
        raise ValidationError("Record the reason for this decision.")
    line.decision, line.decision_reason = decision, reason.strip()[:500]
    line.decided_by, line.decided_at = user, timezone.now()
    line.save()
    invoice.revision += 1
    invoice.save(update_fields=["revision", "updated_at"])
    refresh_status(invoice)
    record(workspace_id, "invoice.line_decided", invoice,
           f"Invoice {invoice.number}, line {line.number}: {line.get_decision_display().lower()}", actor=user,
           site=invoice.site_id, reason=line.decision_reason)
    return invoice


@transaction.atomic
def record_exposure(user, workspace_id, case_id, kind, amount, note, proof_document_id=None):
    case = cases.get_case(user, workspace_id, case_id)
    case = Case.objects.select_for_update().get(pk=case.pk)
    require(user, workspace_id, "finance.review", [case.site_id])
    if kind not in ("confirmed", "applied", "reversal") or not case.currency:
        raise ValidationError("Record a confirmed adjustment, applied credit or reversal on a financial case.")
    value = dec(amount, "Amount", allow_none=False)
    if value <= 0:
        raise ValidationError("Amount must be positive.")
    totals = ledger_for(Case.objects.filter(pk=case.pk)).get(case.currency, {"confirmed": 0, "realized": 0})
    applied = sum(e.amount for e in case.exposure.filter(kind="applied"))
    reversed_ = sum(e.amount for e in case.exposure.filter(kind="reversal"))
    proof = None
    if kind == "applied":
        proof = Document.objects.filter(workspace_id=workspace_id, pk=proof_document_id).first() if proof_document_id else None
        if proof is None:
            raise ValidationError("Realized value needs proof: attach the credit note or payment record.")
        if applied - reversed_ + value > totals["confirmed"]:
            raise ValidationError("Applied value cannot exceed the confirmed adjustment.")
    if kind == "reversal" and value > applied - reversed_:
        raise ValidationError("A reversal cannot exceed the applied value.")
    ExposureEntry.objects.create(workspace_id=workspace_id, case=case, invoice_line=case.invoice_line,
                                 group_key=f"line:{case.invoice_line_id or case.pk}", kind=kind, amount=value,
                                 currency=case.currency, note=str(note or "")[:300], proof_document=proof, actor=user)
    cases.event(case, f"exposure_{kind}", f"{ExposureEntry.Kind(kind).label}: {case.currency} {value}"
                + (f" — {note}" if note else ""), actor=user)
    record(workspace_id, f"exposure.{kind}", case, f"{ExposureEntry.Kind(kind).label} {case.currency} {value} on issue #{case.number}",
           actor=user, site=case.site_id)
    if case.invoice_id:
        refresh_status(case.invoice)
    return case


def ledger_for(case_rows):
    """Per-currency totals. Potential = open cases, max estimate per charge group (no double counting, T11)."""
    result = defaultdict(lambda: {"potential": Decimal("0"), "confirmed": Decimal("0"), "realized": Decimal("0"),
                                  "unknown": 0})
    entries = ExposureEntry.objects.filter(case__in=case_rows).select_related("case").order_by("created_at")
    estimates = {}
    for entry in entries:
        bucket = result[entry.currency]
        if entry.kind == "estimate":
            if entry.case.state in Case.ACTIVE:
                key = (entry.currency, entry.group_key, entry.case_id)
                estimates[key] = entry.amount  # latest estimate per case per group
        elif entry.kind == "confirmed":
            bucket["confirmed"] += entry.amount
        elif entry.kind == "applied":
            bucket["realized"] += entry.amount
        elif entry.kind == "reversal":
            bucket["realized"] -= entry.amount
    grouped = defaultdict(Decimal)
    for (currency, group, _), amount in estimates.items():
        grouped[(currency, group)] = max(grouped[(currency, group)], amount)
    for (currency, _), amount in grouped.items():
        result[currency]["potential"] += amount
    for case in case_rows.filter(state__in=Case.ACTIVE, kind="invoice", amount__isnull=True).exclude(rule_id="R-BILL-00"):
        result[case.currency or "?"]["unknown"] += 1
    return {k: v for k, v in result.items()}


@transaction.atomic
def create_authorization(user, workspace_id, data):
    require(user, workspace_id, "contract.edit")
    vendor = Vendor.objects.filter(workspace_id=workspace_id, pk=data.get("vendor_id")).first()
    if vendor is None or data.get("currency") not in CURRENCIES:
        raise ValidationError("Select a vendor and currency.")
    auth = Authorization.objects.create(
        workspace_id=workspace_id, vendor=vendor, reference=str(data.get("reference", "")).strip()[:80] or "PO",
        description=str(data.get("description", ""))[:300], item_code=str(data.get("item_code", "")).strip()[:40],
        amount=dec(data.get("amount"), "Amount"), currency=data["currency"],
        valid_from=iso(data.get("valid_from"), "Valid from") or timezone.localdate(),
        valid_to=iso(data.get("valid_to"), "Valid to"), approved_by=user,
        contract=Contract.objects.filter(workspace_id=workspace_id, pk=data.get("contract_id")).first()
        if data.get("contract_id") else None)
    record(workspace_id, "authorization.created", auth, f"Approved extra {auth.reference} recorded", actor=user)
    reevaluate_open(workspace_id)  # bills already flagged for this item are re-checked right away
    return auth
