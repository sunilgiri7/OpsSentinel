"""Deterministic recurrence engine (MON-01, T04). Pure functions: no ORM, no model, injected dates.

Supported schedule kinds (approved definitions only):
  calendar_week     ISO weeks (Monday–Sunday) clipped to the term.
  calendar_quarter  Jan-Mar, Apr-Jun, Jul-Sep, Oct-Dec windows clipped to the term. Never "90 days".
  calendar_month    Each civil month clipped to the term.
  every_n_months    Periods of n months from `anchor`; day overflow clamps to month end.
  annual            Yearly periods from `anchor`.
  fixed_dates       Explicit due dates listed in the contract.
Due is the end of the window's last local day; grace adds whole calendar days.
"""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

KINDS = ("calendar_week", "calendar_quarter", "calendar_month", "every_n_months", "annual", "fixed_dates")
FEE_PERIODS = ("calendar_month", "calendar_quarter", "annual")
MAX_PERIODS = 400


class ScheduleError(ValueError):
    """The definition cannot be scheduled without human review."""


@dataclass(frozen=True)
class Period:
    key: str
    start: date
    due: date


def add_months(day, months, anchor_day=None):
    """Add months, clamping to the last day when the target month is shorter (Jan 31 + 1 → Feb 28/29)."""
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    wanted = anchor_day or day.day
    return date(year, month, min(wanted, monthrange(year, month)[1]))


def parse_date(value, field):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ScheduleError(f"{field} must be an ISO date.") from exc


def validate(schedule):
    if not isinstance(schedule, dict) or schedule.get("kind") not in KINDS:
        raise ScheduleError("Choose a supported schedule kind; frequency is never assumed.")
    kind = schedule["kind"]
    if kind == "every_n_months":
        months = schedule.get("months")
        if type(months) is not int or not 1 <= months <= 24:
            raise ScheduleError("every_n_months needs 'months' between 1 and 24.")
        parse_date(schedule.get("anchor"), "anchor")
    if kind == "annual":
        parse_date(schedule.get("anchor"), "anchor")
    if kind == "fixed_dates":
        dates = schedule.get("dates")
        if not isinstance(dates, list) or not dates or len(dates) > MAX_PERIODS:
            raise ScheduleError("fixed_dates needs a list of dates.")
        for value in dates:
            parse_date(value, "dates")
    grace = schedule.get("grace_days", 0)
    if type(grace) is not int or not 0 <= grace <= 90:
        raise ScheduleError("grace_days must be a whole number from 0 to 90.")
    return schedule


def periods(schedule, term_start, term_end):
    """All periods overlapping the inclusive civil term [term_start, term_end]."""
    validate(schedule)
    term_start, term_end = parse_date(term_start, "term start"), parse_date(term_end, "term end")
    if term_end < term_start:
        raise ScheduleError("Term end is before term start.")
    kind, result = schedule["kind"], []

    def clip(key, start, end):
        if end >= term_start and start <= term_end:
            result.append(Period(key, max(start, term_start), min(end, term_end)))

    if kind == "calendar_week":
        cursor = term_start - timedelta(days=term_start.weekday())
        while cursor <= term_end:
            year, week, _ = cursor.isocalendar()
            clip(f"{year}-W{week:02d}", cursor, cursor + timedelta(days=6))
            cursor += timedelta(days=7)
    elif kind == "calendar_quarter":
        year, quarter = term_start.year, (term_start.month - 1) // 3
        while True:
            start = date(year, quarter * 3 + 1, 1)
            if start > term_end:
                break
            clip(f"{year}-Q{quarter + 1}", start, add_months(start, 3) - timedelta(days=1))
            quarter += 1
            if quarter == 4:
                year, quarter = year + 1, 0
    elif kind == "calendar_month":
        cursor = date(term_start.year, term_start.month, 1)
        while cursor <= term_end:
            clip(cursor.strftime("%Y-%m"), cursor, add_months(cursor, 1) - timedelta(days=1))
            cursor = add_months(cursor, 1)
    elif kind in ("every_n_months", "annual"):
        months = 12 if kind == "annual" else schedule["months"]
        anchor = parse_date(schedule["anchor"], "anchor")
        index = 0
        while True:
            start = add_months(anchor, months * index, anchor.day)
            if start > term_end:
                break
            end = add_months(anchor, months * (index + 1), anchor.day) - timedelta(days=1)
            clip(f"P{index + 1}:{start.isoformat()}", start, end)
            index += 1
            if index > MAX_PERIODS:
                raise ScheduleError("Schedule generates too many periods.")
    else:
        for value in sorted({parse_date(v, "dates") for v in schedule["dates"]}):
            if term_start <= value <= term_end:
                result.append(Period(value.isoformat(), value, value))
    if len(result) > MAX_PERIODS:
        raise ScheduleError("Schedule generates too many periods.")
    return result


def end_of_local_day(day, tz_name):
    """The instant the local civil day ends (exclusive), as an aware UTC datetime.

    Uses next local midnight so DST gaps/folds never produce a nonexistent deadline.
    """
    try:
        zone = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ScheduleError("Unknown timezone.") from exc
    local = datetime.combine(day + timedelta(days=1), time.min, zone)
    return local.astimezone(ZoneInfo("UTC"))


def deadlines(period, schedule, tz_name):
    due_at = end_of_local_day(period.due, tz_name)
    grace = schedule.get("grace_days", 0)
    grace_until = end_of_local_day(period.due + timedelta(days=grace), tz_name)
    return due_at, grace_until


def sla_deadline(start, hours):
    """Elapsed-hours SLA. Business-hour calendars are not approved yet and must be reviewed."""
    if start is None or hours is None:
        return None
    return start + timedelta(hours=hours)


def notice_deadline(term_end, notice_days):
    """Last civil date on which notice can be served. Unknown terms stay unknown (R-REN-01)."""
    if term_end is None or notice_days is None:
        return None
    return parse_date(term_end, "term end") - timedelta(days=notice_days)
