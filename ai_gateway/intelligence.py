"""Model-assisted capabilities. The model proposes; code validates; people approve.

Every function returns data that is (a) shown as a suggestion, (b) re-validated by deterministic code,
and (c) never written into approved terms, ledgers or outbound messages without a human decision.
"""
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .gateway import GatewayError, complete_json

MAX_CHARS = 60000
FORBIDDEN = re.compile(r"\b(penalt|legal action|lawsuit|sue\b|court|terminate|blacklist|fraud|breach of contract|"
                       r"withhold payment|deduct)", re.I)


def pages_text(pages, limit=MAX_CHARS):
    out, used = [], 0
    for number, text in pages:
        chunk = f"[page {number}]\n{text}\n"
        if used + len(chunk) > limit:
            out.append(f"[page {number}] (truncated: document exceeds model input budget)")
            break
        out.append(chunk)
        used += len(chunk)
    return "\n".join(out)


def verify_quote(pages, page, quote):
    """A citation is accepted only if the quoted text really appears on that page (spec §9.2)."""
    if not isinstance(quote, str) or len(quote.strip()) < 4:
        return False
    text = dict(pages).get(page)
    norm = lambda s: re.sub(r"\s+", " ", s).strip().casefold()
    return text is not None and norm(quote)[:160] in norm(text)


CONTRACT_PATHS = {
    "term.start": ("Term start", "ISO date YYYY-MM-DD"),
    "term.end": ("Term end (inclusive)", "ISO date YYYY-MM-DD"),
    "pm.frequency": ("Preventive maintenance frequency", 'object {"kind": one of calendar_week | calendar_month | calendar_quarter | every_n_months | annual, "months": int when every_n_months}'),
    "sla.breakdown": ("Breakdown response SLA", 'object {"hours": int, "clock": "elapsed" or "business", "end_event": "acknowledged" | "arrived" | "restored"}'),
    "price.annual": ("Annual contract value", "decimal string without currency symbols or commas"),
    "price.monthly": ("Monthly fee", "decimal string; only if the contract states a fee per month"),
    "price.quarterly": ("Quarterly fee", "decimal string; only if the contract states a fee per quarter (never convert a monthly fee)"),
    "renewal.notice_days": ("Renewal / termination notice", "integer days"),
    "proof.report_days": ("Service report deadline", "integer days after the visit"),
    "coverage.included_items": ("Included parts (Annexure B)", 'list of {"code": str, "description": str}'),
    "coverage.asset_codes": ("Equipment referenced", "list of asset identifier strings exactly as written"),
}


def normalize_contract_value(path, value):
    """Deterministic validation of model output types. Invalid → None (shown as needs review)."""
    try:
        if path in ("term.start", "term.end"):
            return date.fromisoformat(value).isoformat()
        if path in ("price.annual", "price.quarterly", "price.monthly"):
            amount = Decimal(str(value).replace(",", ""))
            return str(amount) if amount.is_finite() and amount >= 0 else None
        if path in ("renewal.notice_days", "proof.report_days"):
            return int(value) if 0 <= int(value) <= 730 else None
        if path == "pm.frequency":
            if value.get("kind") in ("calendar_week", "calendar_quarter", "calendar_month", "annual"):
                return {"kind": value["kind"]}
            if value.get("kind") == "every_n_months" and 1 <= int(value.get("months")) <= 24:
                return {"kind": "every_n_months", "months": int(value["months"])}
            return None
        if path == "sla.breakdown":
            hours = int(value["hours"])
            return {"hours": hours, "clock": "business" if value.get("clock") == "business" else "elapsed",
                    "end_event": value.get("end_event") if value.get("end_event") in ("acknowledged", "arrived", "restored") else "arrived"} if 0 < hours <= 720 else None
        if path == "coverage.included_items":
            items = [{"code": str(i["code"]).strip()[:40], "description": str(i.get("description", ""))[:200]}
                     for i in value if str(i.get("code", "")).strip()]
            return items or None
        if path == "coverage.asset_codes":
            return sorted({str(v).strip()[:60] for v in value if str(v).strip()}) or None
    except (TypeError, ValueError, KeyError, AttributeError, InvalidOperation):
        return None
    return None


def extract_contract(pages, workspace_id=None, subject=None):
    """pages: [(page_number, text)]. Returns candidates in the same shape as the pattern extractor."""
    spec = "\n".join(f'- "{p}": {label}; value type: {kind}' for p, (label, kind) in CONTRACT_PATHS.items())
    instructions = (
        "Extract these fields from the maintenance contract package:\n" + spec +
        '\nReturn {"fields": [{"path": str, "value": <typed value or null>, "status": "known" | "unknown" | "ambiguous", '
        '"citations": [{"page": int, "quote": "exact verbatim text copied from that page"}], "note": str}]}. '
        "Use null and status unknown when the document does not state a value. Use ambiguous when sources conflict, "
        "and cite every conflicting source. Quotes must be copied exactly; never paraphrase. "
        "Do not assume industry defaults (e.g. 'four visits per year' is NOT a calendar quarter unless stated)."
    )
    data, run = complete_json("contract_extraction", instructions, pages_text(pages), workspace_id=workspace_id,
                              subject=subject, max_tokens=4000)
    rows = data.get("fields")
    if not isinstance(rows, list):
        raise GatewayError("INVALID_OUTPUT", "The model did not return a field list; using deterministic extraction.")
    results = {}
    for row in rows:
        path = row.get("path") if isinstance(row, dict) else None
        if path not in CONTRACT_PATHS or path in results:
            continue
        refs, rejected = [], 0
        for cite in (row.get("citations") or [])[:6]:
            if isinstance(cite, dict) and verify_quote(pages, cite.get("page"), cite.get("quote")):
                refs.append({"page": cite["page"], "quote": str(cite["quote"])[:300]})
            else:
                rejected += 1
        status = row.get("status") if row.get("status") in ("known", "unknown", "ambiguous") else "unknown"
        value = normalize_contract_value(path, row.get("value")) if row.get("value") is not None else None
        if status == "known" and (value is None or not refs):
            status = "unknown" if value is None else "ambiguous"  # unsupported claims are never "known"
        results[path] = {
            "path": path, "label": CONTRACT_PATHS[path][0], "normalized": value if status == "known" else None,
            "raw_value": (refs[0]["quote"] if refs else str(row.get("note", ""))[:300]),
            "status": status, "source_refs": refs if status != "unknown" else [], "alternatives": [value] if status == "ambiguous" and value else [],
            "rejected_citations": rejected,
        }
    for path, (label, _) in CONTRACT_PATHS.items():
        results.setdefault(path, {"path": path, "label": label, "normalized": None, "raw_value": "",
                                  "status": "unknown", "source_refs": []})
    return list(results.values()), run


def explain_case(facts):
    instructions = (
        "Explain this OpsSentinel issue to a facility manager in plain language using only the supplied facts. "
        'Return {"headline": str (max 120 chars), "explanation": str (max 600 chars), '
        '"why_it_matters": str (max 300 chars), "next_steps": [str, max 4 items, each max 140 chars], '
        '"uncertainties": [str]}. Never claim service was not performed when only documents are missing. '
        "Never state amounts or dates that are not in the facts."
    )
    data, run = complete_json("case_explanation", instructions, json.dumps(facts, default=str)[:20000],
                              workspace_id=facts.get("workspace_id"), max_tokens=1200)
    clean = {
        "headline": str(data.get("headline", ""))[:120],
        "explanation": str(data.get("explanation", ""))[:600],
        "why_it_matters": str(data.get("why_it_matters", ""))[:300],
        "next_steps": [str(s)[:140] for s in (data.get("next_steps") or [])[:4]],
        "uncertainties": [str(s)[:200] for s in (data.get("uncertainties") or [])[:4]],
    }
    known_numbers = set(re.findall(r"\d[\d,.]*", json.dumps(facts, default=str)))
    invented = [n for n in re.findall(r"\d[\d,.]{2,}", clean["explanation"]) if n not in known_numbers]
    if invented:
        clean["uncertainties"].append("Some figures in the explanation could not be traced to case facts; rely on the evidence panel.")
    return clean, run


def draft_followup(facts):
    instructions = (
        "Write a short, courteous email from a facility team to a maintenance vendor requesting the documentation "
        "described in the facts. Include the case reference. State only facts provided. No accusations, threats, "
        "penalties, legal language, payment statements or deadlines that are not in the facts. "
        'Return {"subject": str (max 120 chars), "body": str (max 1500 chars)}.'
    )
    data, run = complete_json("followup_draft", instructions, json.dumps(facts, default=str)[:12000],
                              workspace_id=facts.get("workspace_id"), max_tokens=900)
    subject, body = str(data.get("subject", "")).strip()[:120], str(data.get("body", "")).strip()[:1500]
    if not subject or not body:
        raise GatewayError("INVALID_OUTPUT", "The model returned an empty draft; the template draft is still available.")
    if FORBIDDEN.search(subject + " " + body):
        raise GatewayError("POLICY_REJECTED", "The AI draft contained language outside the follow-up policy "
                                              "(penalties, legal or payment statements) and was discarded.")
    if f"#{facts.get('case_number')}" not in body + subject:
        body += f"\n\nReference: OpsSentinel #{facts.get('case_number')}"
    return {"subject": subject, "body": body}, run


def interpret_document(pages, kind, workspace_id=None, subject=None):
    if kind == "service_report":
        instructions = (
            'Read this vendor service report. Return {"service_date": "YYYY-MM-DD" or null, '
            '"asset_refs": [asset identifiers exactly as written, one per serviced unit], '
            '"work_order_ref": str or null, "vendor_name": str or null, "site_name": str or null, '
            '"citations": [{"page": int, "quote": "exact text"}], "notes": str}. '
            "List only units the report states were serviced."
        )
    elif kind == "invoice":
        instructions = (
            'Read this vendor invoice. Return {"number": str, "issue_date": "YYYY-MM-DD"|null, '
            '"period_start": "YYYY-MM-DD"|null, "period_end": "YYYY-MM-DD"|null, "currency": ISO code|null, '
            '"subtotal": decimal string|null, "tax": decimal string|null, "total": decimal string|null, '
            '"po_reference": str|null, "lines": [{"description": str, "item_code": str, "category": '
            'base_fee|part|labour|extra|other, "quantity": decimal string|null, "unit_rate": decimal string|null, '
            '"amount": net decimal string|null, "work_order_ref": the vendor work-order or job number quoted on that line or null}], "citations": [{"page": int, "quote": str}]}. '
            "Copy amounts exactly as printed (no arithmetic, no tax inference). Unknown values are null."
        )
    else:
        raise GatewayError("UNSUPPORTED", "Only service reports and invoices can be interpreted.")
    data, run = complete_json(f"interpret_{kind}", instructions, pages_text(pages, 30000),
                              workspace_id=workspace_id, subject=subject, max_tokens=3000)
    cites = [c for c in (data.get("citations") or [])[:8]
             if isinstance(c, dict) and verify_quote(pages, c.get("page"), c.get("quote"))]
    if kind == "service_report":
        result = {"service_date": iso(data.get("service_date")),
                  "asset_refs": [str(a).strip()[:160] for a in (data.get("asset_refs") or []) if str(a).strip()][:500],
                  "work_order_ref": str(data.get("work_order_ref") or "")[:80],
                  "vendor_name": data.get("vendor_name"), "site_name": data.get("site_name")}
    else:
        result = {"number": str(data.get("number") or "")[:80], "issue_date": iso(data.get("issue_date")),
                  "period_start": iso(data.get("period_start")), "period_end": iso(data.get("period_end")),
                  "currency": data.get("currency") if re.fullmatch(r"[A-Z]{3}", str(data.get("currency"))) else None,
                  "subtotal": money(data.get("subtotal")), "tax": money(data.get("tax")), "total": money(data.get("total")),
                  "po_reference": str(data.get("po_reference") or "")[:80],
                  "lines": [{"description": str(l.get("description", ""))[:300], "item_code": str(l.get("item_code") or "")[:40],
                             "category": l.get("category") if l.get("category") in ("base_fee", "part", "labour", "extra", "other") else "other",
                             "quantity": money(l.get("quantity")), "unit_rate": money(l.get("unit_rate")),
                             "amount": money(l.get("amount")), "work_order_ref": str(l.get("work_order_ref") or "")[:80]} for l in (data.get("lines") or [])[:200] if isinstance(l, dict)]}
    result["citations"] = cites
    result["note"] = "AI suggestion — verify every value against the source before saving."
    return result, run


def readable_records(value):
    if isinstance(value, list):
        return [readable_records(item) for item in value]
    if isinstance(value, dict):
        return {key.replace("_", " "): readable_records(item) for key, item in value.items()
                if key != "id" and not key.endswith("_id") and key != "revision"}
    return value


def answer_question(question, context, *, workspace_id):
    sources = [name for name in context if name not in ("Workspace", "As of")]
    for case in context["Open issues"] if isinstance(context["Open issues"], list) else []:
        sources.append(f"Issue #{case['number']}")
    for contract in context["Contracts"] if isinstance(context["Contracts"], list) else []:
        sources.append(f"Contract {contract['reference']}")
    instructions = (
        "Answer the question using only the supplied workspace records. Use the workspace name, issue numbers "
        "and contract references. Write for a facilities manager in everyday language. Lead with what needs "
        "attention. Explain missing information in words. Never print field paths, IDs, JSON or empty lists. "
        "An empty vendor performance list does not tell you whether vendors have been registered. "
        "If the records cannot answer the question, say what is missing. You cannot take actions. "
        "For citations, copy only the relevant labels from the supplied source list, exactly as written. "
        'Return {"answer": str (max 1200 chars), "citations": [str], "confidence": "grounded" | "partial" | "not_in_context"}.'
    )
    payload = json.dumps({"question": question[:500], "sources": sources, "records": readable_records(context)}, default=str)[:40000]
    data, run = complete_json("ask", instructions, payload, workspace_id=workspace_id, max_tokens=1500)
    citations = data.get("citations")
    labels = [label for label in citations if isinstance(label, str) and label in sources] if isinstance(citations, list) else []
    return {"answer": str(data.get("answer", ""))[:1200],
            "citations": list(dict.fromkeys(labels))[:10],
            "confidence": data.get("confidence") if data.get("confidence") in ("grounded", "partial", "not_in_context") else "partial"}, run


def iso(value):
    try:
        return date.fromisoformat(str(value)).isoformat() if value else None
    except ValueError:
        return None


def money(value):
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value).replace(",", ""))
        return str(amount) if amount.is_finite() else None
    except InvalidOperation:
        return None
