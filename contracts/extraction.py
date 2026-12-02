"""Source-cited candidate extraction without a language model (CTR-02).

Every candidate carries the page number and the exact quote it came from. Nothing here is
authoritative: all fields need human acceptance, unknowns stay unknown, conflicting values are
flagged ambiguous. A model-backed extractor can implement the same `extract(pages)` contract via
the AI gateway once a provider is approved by the founder.
"""
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

METHOD = "pattern:v1"
MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
DATE = rf"(\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\s*,?\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{4}})"
MONEY = r"(?:₹|rs\.?|inr|usd|\$)\s*([\d,]+(?:\.\d{1,2})?)"
CODE = r"\b([A-Z]{2,6}-[A-Z0-9]{1,6}(?:-[A-Z0-9]{1,6})?)\b"


def to_date(text):
    text = re.sub(r"(\d)(st|nd|rd|th)", r"\1", text.strip().replace(",", ""))
    for fmt in ("%d %B %Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text.title() if fmt == "%d %B %Y" else text, fmt).date()
        except ValueError:
            continue
    return None


def to_money(text):
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def sentences(pages):
    """Lines as written, plus whole sentences re-joined across PDF line wraps (deduplicated)."""
    for number, text in enumerate(pages, 1):
        seen = set()
        units = re.split(r"\n+", text) + re.split(r"(?<=[.;])\s+", " ".join(text.split()))
        for line in units:
            line = " ".join(line.split())
            if line and line not in seen:
                seen.add(line)
                yield number, line


def candidate(path, label, matches):
    """Collapse matches into one field; different normalized values → ambiguous, none → unknown."""
    if not matches:
        return {"path": path, "label": label, "raw_value": "", "normalized": None,
                "status": "unknown", "source_refs": []}
    values = {repr(m["normalized"]) for m in matches}
    first = matches[0]
    return {
        "path": path, "label": label, "raw_value": first["quote"][:500],
        "normalized": first["normalized"] if len(values) == 1 else None,
        "status": "known" if len(values) == 1 else "ambiguous",
        "source_refs": [{"page": m["page"], "quote": m["quote"][:300]} for m in matches[:4]],
        "alternatives": [m["normalized"] for m in matches] if len(values) > 1 else [],
    }


def extract(pages):
    found = {key: [] for key in ("start", "end", "frequency", "sla", "annual", "quarterly", "monthly",
                                 "notice", "report_days", "included", "assets")}
    annexure_b = False
    for page, line in sentences(pages):
        low = line.lower()
        hit = lambda key, value: found[key].append({"page": page, "quote": line, "normalized": value})
        dates = [d for d in (to_date(m) for m in re.findall(DATE, line, re.I)) if d]
        if dates and re.search(r"commenc|effective|start|from|\bterm\b", low):
            hit("start", dates[0].isoformat())
        if dates and re.search(r"expir|end|until|till|to\b|through|terminat", low):
            hit("end", dates[-1].isoformat())
        if re.search(r"(once|one\b[^.]{0,40}?)\s*(per|every|each|in a)\s*(calendar\s+)?quarter|\bquarterly\b", low) and re.search(r"visit|maintenance|service|pm\b", low):
            hit("frequency", {"kind": "calendar_quarter"})
        elif re.search(r"\bweekly\b|once (per|every|a) week|every week", low) and re.search(r"visit|maintenance|service|inspect", low):
            hit("frequency", {"kind": "calendar_week"})
        elif re.search(r"\bmonthly\b|once (per|every|a) month", low) and re.search(r"visit|maintenance|service|inspect", low) and not re.search(r"fee|invoice|pay", low):
            hit("frequency", {"kind": "calendar_month"})
        elif m := re.search(r"every\s+(\d{1,2})\s+months", low):
            hit("frequency", {"kind": "every_n_months", "months": int(m.group(1))})
        elif m := re.search(r"\b(four|4|two|2|twelve|12)\s+(?:preventive\s+)?(?:maintenance\s+)?visits?\s+(?:per|a|each)\s+year", low):
            # "Four visits per year" does not say calendar quarter vs every 3 months: flag for review.
            hit("frequency", {"kind": "needs_review", "visits_per_year": m.group(1)})
        if re.search(r"breakdown|response|attend|arriv", low) and (m := re.search(r"(\d{1,3})\s*(?:\(\w+\)\s*)?(?:elapsed\s+|clock\s+)?hours?", low)):
            hit("sla", {"hours": int(m.group(1)), "clock": "elapsed" if "business" not in low else "business"})
        amounts = [to_money(a) for a in re.findall(MONEY, line, re.I)]
        if amounts and amounts[0] is not None:
            if re.search(r"annual|per annum|contract value|amc (fee|value|charges)|total consideration", low):
                hit("annual", str(amounts[0]))
            if re.search(r"per quarter|quarterly (payment|fee|instal)|each quarter", low):
                hit("quarterly", str(amounts[0]))
            if re.search(r"per month|monthly (payment|fee|charge|instal)|each month|a month\b", low):
                hit("monthly", str(amounts[0]))
        if "notice" in low and (m := re.search(r"(\d{1,3})\s*(?:\(\w+\)\s*)?(?:calendar\s+)?days", low)):
            hit("notice", int(m.group(1)))
        if "report" in low and (m := re.search(r"within\s+(\d{1,2})\s*(?:\(\w+\)\s*)?(?:calendar\s+|working\s+)?days", low)):
            hit("report_days", int(m.group(1)))
        if re.search(r"annexure\s*[-–]?\s*b\b", low):
            annexure_b = True
        elif re.search(r"annexure\s*[-–]?\s*[c-z]\b", low):
            annexure_b = False
        if annexure_b and (m := re.match(rf"(?:[-•*]\s*|\d+[.)]\s*)?{CODE}\s*[-–:|]\s*(.+)", line)):
            hit("included", {"code": m.group(1), "description": m.group(2)[:200]})
        for code in re.findall(r"\b((?:HVAC|AHU|FCU|VRF|CH|CHL|DG|SPLIT)-[A-Z0-9-]{1,12})\b", line):
            found["assets"].append({"page": page, "quote": line, "normalized": code})

    included = found["included"]
    assets = sorted({m["normalized"] for m in found["assets"]})
    return [
        candidate("term.start", "Term start", found["start"][:1]),
        candidate("term.end", "Term end (inclusive)", found["end"][-1:]),
        candidate("pm.frequency", "Preventive maintenance frequency", dedupe(found["frequency"])),
        candidate("sla.breakdown", "Breakdown response SLA", dedupe(found["sla"])),
        candidate("price.annual", "Annual contract value", dedupe(found["annual"])),
        candidate("price.monthly", "Monthly fee", dedupe(found["monthly"])),
        candidate("price.quarterly", "Quarterly fee", dedupe(found["quarterly"])),
        candidate("renewal.notice_days", "Renewal / termination notice", dedupe(found["notice"])),
        candidate("proof.report_days", "Service report deadline", dedupe(found["report_days"])),
        {"path": "coverage.included_items", "label": "Included parts (Annexure B)",
         "raw_value": "; ".join(f"{i['normalized']['code']} {i['normalized']['description']}" for i in included)[:500],
         "normalized": [i["normalized"] for i in included] or None,
         "status": "known" if included else "unknown",
         "source_refs": [{"page": i["page"], "quote": i["quote"][:300]} for i in included[:12]]},
        {"path": "coverage.asset_codes", "label": "Equipment referenced",
         "raw_value": ", ".join(assets)[:500], "normalized": assets or None,
         "status": "known" if assets else "unknown",
         "source_refs": [{"page": m["page"], "quote": m["quote"][:300]} for m in found["assets"][:6]]},
    ]


def dedupe(matches):
    seen, result = set(), []
    for match in matches:
        marker = repr(match["normalized"])
        if marker not in seen:
            seen.add(marker)
            result.append(match)
        elif len(result) < 4:
            result.append(match)
    return result
