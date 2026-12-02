"""Deterministic rule library (spec §6). Pure functions over plain values; testable without DB or LLM.

Results:
  pass | not_due | documentary_gap | partial | pending_confirmation | breach | unknown | review | mismatch
A missing report is an evidence gap, never an assertion that physical service did not happen.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

VERSION = 1
NOUN = {"arrived": "arrival", "acknowledged": "acknowledgement", "restored": "restoration"}


@dataclass
class Result:
    rule: str
    outcome: str
    title: str = ""
    reasons: list = field(default_factory=list)
    amount: Decimal | None = None
    facts: dict = field(default_factory=dict)

    @property
    def actionable(self):
        return self.outcome not in ("pass", "not_due")


# ---------- obligations ----------

def occurrence_state(*, now, window_start_at, grace_until, evidence_state):
    """Combined display state. Deadline, evidence level and source freshness are also kept separately."""
    if evidence_state == "confirmed":
        return "fulfilled_confirmed"
    if evidence_state == "matched":
        return "fulfilled_documentary"
    if now < window_start_at:
        return "scheduled"
    if now < grace_until:
        return "due"
    return "overdue_unverified"


def period_label(key):
    """Human period names: 2026-Q3 → Q3 2026, 2026-10 → Oct 2026, P2:2026-05-10 → period from 10 May 2026."""
    try:
        if "-Q" in key:
            year, quarter = key.split("-Q")
            return f"Q{quarter} {year}"
        if key.startswith("P") and ":" in key:
            return f"period from {date.fromisoformat(key.split(':', 1)[1]):%-d %b %Y}"
        if len(key) == 7:
            return date.fromisoformat(f"{key}-01").strftime("%b %Y")
        return date.fromisoformat(key).strftime("%-d %b %Y")
    except ValueError:
        return key


def pm_group(*, title, period, now, grace_until, items, confirmation_required, source_fresh=True):
    """R-PM-01 / R-PM-02 / R-PM-03 for one obligation × period × site group.

    items: [{"asset": label, "evidence": missing|matched|confirmed|conflicting}]
    """
    total = len(items)
    missing = [i["asset"] for i in items if i["evidence"] in ("missing", "conflicting")]
    unconfirmed = [i["asset"] for i in items if i["evidence"] == "matched"]
    facts = {"expected": total, "missing": missing, "unconfirmed": unconfirmed, "period": period_label(period)}
    period = period_label(period)
    if now < grace_until:
        return Result("R-PM-01", "not_due", facts=facts)
    if not source_fresh and missing:
        return Result("R-SYNC-01", "unknown", f"Evidence coverage degraded for {title}",
                      ["A required evidence source is stale, so missing proof cannot be treated as a gap."], facts=facts)
    if missing and len(missing) == total:
        return Result("R-PM-01", "documentary_gap", f"No service reports received — {title}, {period}",
                      [f"None of the {total} covered units has a service report, and the deadline has passed.",
                       "This means the paperwork is missing. It does not prove the service was skipped."],
                      facts=facts)
    if missing:
        return Result("R-PM-02", "partial", f"Service reports missing for {len(missing)} of {total} units — {title}, {period}",
                      [f"{total - len(missing)} of {total} units have a service report.",
                       f"No report yet for: {', '.join(missing[:12])}{'…' if len(missing) > 12 else ''}.",
                       "A report only counts for the units and period it lists."], facts=facts)
    if confirmation_required and unconfirmed:
        return Result("R-PM-03", "pending_confirmation", f"Waiting for on-site confirmation — {title}, {period}",
                      [f"The vendor reported {len(unconfirmed)} unit(s) as serviced, but your contract requires "
                       "someone on site to confirm the work."], facts=facts)
    return Result("R-PM-01", "pass", facts=facts)


def sla(*, hours, end_event, reported_at, end_at, now):
    """R-SLA-01 elapsed-hour clock. No inferred pauses; missing facts are unknown (T09)."""
    facts = {"hours": hours, "end_event": end_event, "reported_at": reported_at, "end_at": end_at}
    if reported_at is None:
        return Result("R-SLA-01", "unknown", "SLA clock cannot start — report time missing",
                      ["The ticket has no recorded report time, so the approved clock cannot be computed."], facts=facts)
    deadline = reported_at + timedelta(hours=hours)
    facts["deadline"] = deadline
    if end_at is not None:
        if end_at <= deadline:
            return Result("R-SLA-01", "pass", facts=facts)
        late = end_at - deadline
        facts["late_minutes"] = int(late.total_seconds() // 60)
        return Result("R-SLA-01", "breach", f"{NOUN.get(end_event, end_event).capitalize()} SLA missed by {fmt_duration(late)}",
                      [f"Approved clock: {hours} elapsed hours from report to {NOUN.get(end_event, end_event)}.",
                       f"Recorded {NOUN.get(end_event, end_event)} was {fmt_duration(late)} after the deadline."], facts=facts)
    if now <= deadline:
        return Result("R-SLA-01", "not_due", facts=facts)
    return Result("R-SLA-01", "unknown", f"No recorded {NOUN.get(end_event, end_event)} after SLA deadline",
                  [f"The {hours}-hour deadline has passed and no {NOUN.get(end_event, end_event)} time is recorded.",
                   "Missing timestamps are not treated as a breach; confirm the actual time with the vendor."],
                  facts=facts)


def renewal(*, term_end, notice_days, today, contract_label, lookahead_days=60):
    """R-REN-01. Exact civil-date arithmetic on approved terms; unknown terms route to review."""
    if term_end is None:
        return Result("R-REN-01", "not_due")
    days_to_end = (term_end - today).days
    if notice_days is None:
        if 0 <= days_to_end <= 180:
            return Result("R-REN-00", "review", f"Renewal notice term unknown — {contract_label}",
                          [f"The term ends on {term_end.isoformat()} ({days_to_end} days).",
                           "No approved notice period exists, so the notice deadline cannot be computed."],
                          facts={"term_end": term_end})
        return Result("R-REN-01", "not_due")
    deadline = term_end - timedelta(days=notice_days)
    days_left = (deadline - today).days
    facts = {"term_end": term_end, "notice_days": notice_days, "notice_deadline": deadline, "days_left": days_left}
    if days_left > lookahead_days or days_to_end < 0:
        return Result("R-REN-01", "not_due", facts=facts)
    when = f"in {days_left} days" if days_left >= 0 else f"{-days_left} days ago"
    return Result("R-REN-01", "review", f"Renewal notice deadline {when} — {contract_label}",
                  [f"Approved notice period: {notice_days} days before term end {term_end.isoformat()}.",
                   f"Last day to serve notice: {deadline.isoformat()}.",
                   "Prepare the renewal decision pack; OpsSentinel never renews or terminates automatically."],
                  facts=facts)


# ---------- invoices ----------

def arithmetic(*, lines, subtotal, tax, total):
    """FIN-01: reconcile with Decimal; never silently correct. Unknown components stay unknown."""
    amounts = [line for line in lines]
    if any(a is None for a in amounts) or subtotal is None:
        return Result("R-BILL-00", "unknown", facts={"note": "One or more amounts are missing."})
    line_sum = sum(amounts, Decimal("0"))
    reasons = []
    if line_sum != subtotal:
        reasons.append(f"Line amounts sum to {line_sum} but the stated subtotal is {subtotal}.")
    if tax is not None and total is not None and subtotal + tax != total:
        reasons.append(f"Subtotal {subtotal} + tax {tax} = {subtotal + tax}, but the stated total is {total}.")
    if reasons:
        return Result("R-BILL-00", "mismatch", "Invoice totals do not reconcile", reasons + [
            "Amounts are shown exactly as billed; nothing has been corrected."], facts={"line_sum": str(line_sum)})
    return Result("R-BILL-00", "pass")


def whole_periods(start, end, period):
    """How many whole calendar periods [start, end] spans for a fee period, or None if it doesn't align.
    Never pro-rates: a partial month/quarter/year is not comparable to an approved fee."""
    if start is None or end is None or end < start or start.day != 1:
        return None
    months = {"calendar_month": 1, "calendar_quarter": 3, "annual": 12}[period]
    if period == "calendar_quarter" and start.month not in (1, 4, 7, 10):
        return None
    if period == "annual" and start.month != 1:
        return None
    count, cursor = 0, start
    while cursor <= end:
        index = cursor.month - 1 + months
        nxt = date(cursor.year + index // 12, index % 12 + 1, 1)
        if nxt - timedelta(days=1) > end:
            return None
        count, cursor = count + 1, nxt
    return count or None


def approved_fee(fee_schedule, start, end):
    """(approved amount, description) for the billed period from the approved fee schedule, or (None, None)."""
    for fee in fee_schedule:
        count = whole_periods(start, end, fee["period"])
        if count:
            unit = {"calendar_month": "month", "calendar_quarter": "quarter", "annual": "year"}[fee["period"]]
            amount = Decimal(fee["amount"]) * count
            return amount, f"{fee['amount']} per {unit} × {count} {unit}{'s' if count > 1 else ''}"
    return None, None


def quarter_bounds(start, end):
    if start is None or end is None or start.day != 1 or start.month not in (1, 4, 7, 10):
        return False
    next_q = date(start.year + (start.month == 10), (start.month + 2) % 12 + 1, 1)
    return end == next_q - timedelta(days=1)


def base_fee(*, billed, approved, period_ok, currency_ok, basis=None):
    """R-BILL-02: approved periodic fee vs billed base fee for the matching period."""
    if not currency_ok:
        return Result("R-BILL-02", "review", "Invoice currency differs from the approved contract",
                      ["Amounts in different currencies are never compared or converted without an approved rate."])
    if not period_ok:
        return Result("R-BILL-02", "review", "Billing period does not match the contract fee",
                      ["The billed period doesn't cover whole months, quarters or years of the approved fee, so it can't be "
                       "compared. No pro-rating is applied without an approved clause."])
    if approved is None:
        return Result("R-BILL-02", "review", "No contract fee recorded",
                      ["The approved contract has no fee recorded, so the billed fee can't be checked."])
    if billed > approved:
        diff = billed - approved
        return Result("R-BILL-02", "mismatch", f"Contract fee billed {diff} above the agreed amount",
                      [f"Agreed fee for this period: {approved}" + (f" ({basis})." if basis else "."), f"Billed contract fee: {billed}."],
                      amount=diff)
    return Result("R-BILL-02", "pass")


def included_item(*, line_code, line_amount, included, authorized_refs):
    """R-BILL-03: extra charge for an item the approved contract includes, with no applicable authorization."""
    code = (line_code or "").strip().upper()
    match = next((i for i in included if i["code"].strip().upper() == code), None) if code else None
    if match is None:
        return Result("R-BILL-03", "pass")
    if authorized_refs:
        return Result("R-BILL-03", "pass", facts={"authorized_by": authorized_refs})
    return Result("R-BILL-03", "mismatch", f"Possible charge for included part {code}",
                  [f"Approved terms list {code} ({match['description']}) as included in the contract.",
                   "No approved PO or change order covers this item for the billed period.",
                   "Potential exposure is an estimate until finance confirms it."],
                  amount=line_amount, facts={"included": match})


def proof_for_period(*, gaps, expected):
    """R-BILL-04: recommend review when billed service lacks accepted proof. Never holds payment."""
    if not expected or not gaps:
        return Result("R-BILL-04", "pass")
    return Result("R-BILL-04", "review", f"Billed for visits without proof: {gaps} of {expected}",
                  [f"{gaps} of the {expected} service visits in this billing period have no service report yet.",
                   "Consider asking for the reports before approving this invoice. Payments are never changed automatically."],
                  facts={"gaps": gaps, "expected": expected})


def fmt_duration(delta):
    minutes = int(delta.total_seconds() // 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    parts = [f"{days}d" if days else "", f"{hours}h" if hours else "", f"{minutes}m" if minutes else ""]
    return " ".join(p for p in parts if p) or "0m"
