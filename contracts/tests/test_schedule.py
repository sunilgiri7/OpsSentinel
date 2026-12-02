"""MON-01 / T04: deterministic recurrence. Pure functions; no database."""
from datetime import date, datetime, timezone as dt_tz

from django.test import SimpleTestCase

from contracts import schedule


class ScheduleTests(SimpleTestCase):
    def test_calendar_quarter_is_not_90_days_and_clips_to_term(self):
        periods = schedule.periods({"kind": "calendar_quarter"}, "2026-02-15", "2027-01-31")
        self.assertEqual([p.key for p in periods], ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4", "2027-Q1"])
        self.assertEqual((periods[0].start, periods[0].due), (date(2026, 2, 15), date(2026, 3, 31)))
        self.assertEqual(periods[2].due, date(2026, 9, 30))
        self.assertEqual(periods[-1].due, date(2027, 1, 31))  # clipped at term end, not quarter end

    def test_every_three_months_from_jan_31_clamps_to_month_end_including_leap_year(self):
        periods = schedule.periods({"kind": "every_n_months", "months": 1, "anchor": "2028-01-31"}, "2028-01-31", "2028-05-30")
        self.assertEqual([p.start for p in periods],
                         [date(2028, 1, 31), date(2028, 2, 29), date(2028, 3, 31), date(2028, 4, 30), date(2028, 5, 31)][:4])
        self.assertEqual(periods[0].due, date(2028, 2, 28))  # day before the clamped next anchor (Feb 29)

    def test_quarterly_anchor_differs_from_calendar_quarter(self):
        anchored = schedule.periods({"kind": "every_n_months", "months": 3, "anchor": "2026-02-10"}, "2026-02-10", "2026-12-31")
        self.assertEqual([p.key.split(":")[1] for p in anchored], ["2026-02-10", "2026-05-10", "2026-08-10", "2026-11-10"])

    def test_dst_deadline_is_next_local_midnight(self):
        # US DST starts 8 March 2026: the day is 23 hours long; deadline is 9 March 00:00 EDT = 04:00 UTC.
        due = schedule.end_of_local_day(date(2026, 3, 8), "America/New_York")
        self.assertEqual(due, datetime(2026, 3, 9, 4, 0, tzinfo=dt_tz.utc))
        due = schedule.end_of_local_day(date(2026, 3, 31), "Asia/Kolkata")
        self.assertEqual(due, datetime(2026, 3, 31, 18, 30, tzinfo=dt_tz.utc))

    def test_grace_days_and_unknown_inputs(self):
        period = schedule.periods({"kind": "calendar_month", "grace_days": 5}, "2026-06-01", "2026-06-30")[0]
        due, grace = schedule.deadlines(period, {"grace_days": 5}, "Asia/Kolkata")
        self.assertEqual((grace - due).days, 5)
        self.assertIsNone(schedule.notice_deadline(date(2027, 3, 31), None))  # unknown stays unknown
        self.assertEqual(schedule.notice_deadline(date(2027, 3, 31), 90), date(2026, 12, 31))
        with self.assertRaises(schedule.ScheduleError):
            schedule.periods({"kind": "weekly"}, "2026-01-01", "2026-12-31")  # never guess a frequency
        with self.assertRaises(schedule.ScheduleError):
            schedule.end_of_local_day(date(2026, 1, 1), "Mars/Olympus")

    def test_fixed_dates_outside_term_are_ignored(self):
        periods = schedule.periods({"kind": "fixed_dates", "dates": ["2026-05-01", "2025-01-01", "2026-05-01"]},
                                   "2026-01-01", "2026-12-31")
        self.assertEqual([p.key for p in periods], ["2026-05-01"])


class WeeklyAndExtractionTests(SimpleTestCase):
    def test_weekly_schedule_uses_iso_weeks_clipped_to_term(self):
        periods = schedule.periods({"kind": "calendar_week"}, "2027-01-01", "2027-01-20")
        self.assertEqual([p.key for p in periods], ["2026-W53", "2027-W01", "2027-W02", "2027-W03"])
        self.assertEqual((periods[0].start, periods[0].due), (date(2027, 1, 1), date(2027, 1, 3)))  # Fri–Sun clipped
        self.assertEqual((periods[-1].start, periods[-1].due), (date(2027, 1, 18), date(2027, 1, 20)))  # Mon–Wed clipped

    def test_monthly_fee_and_weekly_inspection_are_extracted(self):
        from contracts import extraction
        text = ("Term: 1 January 2027 through 31 December 2027.\nThe monthly fee is INR 45,000 excluding applicable taxes.\n"
                "Brocco invoices monthly in arrears.\nBrocco will inspect common-area lighting weekly.")
        fields = {f["path"]: f for f in extraction.extract([text])}
        self.assertEqual(fields["price.monthly"]["normalized"], "45000")
        self.assertEqual(fields["price.quarterly"]["status"], "unknown")  # a monthly fee is never turned into a quarterly one
        self.assertEqual(fields["pm.frequency"]["normalized"], {"kind": "calendar_week"})

    def test_sentences_wrapped_across_pdf_lines_and_through_dates(self):
        from contracts import extraction
        text = ("Term: 1 January 2027 through 31 December 2027\nBrocco will inspect common-area lighting, visible plumbing, and access\n"
                "hardware weekly. Brocco will acknowledge urgent requests within two\nservice hours.")
        fields = {f["path"]: f for f in extraction.extract([text])}
        self.assertEqual(fields["pm.frequency"]["normalized"], {"kind": "calendar_week"})
        self.assertEqual((fields["term.start"]["normalized"], fields["term.end"]["normalized"]), ("2027-01-01", "2027-12-31"))
