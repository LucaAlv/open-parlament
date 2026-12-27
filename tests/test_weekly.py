"""The sitting weeks of scripts/weekly.py."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import weekly


class WeeklyTests(unittest.TestCase):
    # Value: protects=a page's week holds exactly the Sitzungen dated in it; fails_when=an undated one lands in a week, or
    #   1 January is counted by calendar year; why_new=a new module; seam=by_week
    def test_rows_are_grouped_by_iso_week_and_undated_ones_left_out(self) -> None:
        rows = [SimpleNamespace(date=day) for day in ("2027-01-01", None, "2026-12-30", "kein Datum", "2027-01-04")]
        self.assertEqual(weekly.by_week(rows), {(2026, 53): [rows[0], rows[2]], (2027, 1): [rows[4]]})

    # Value: protects=--week names a week that exists, else the newest is shown; fails_when=an unknown week renders an empty
    #   page; why_new=one rule for the landing page, puls.html and the command line; seam=select_week
    def test_the_newest_week_is_shown_unless_a_known_one_is_named(self) -> None:
        weeks = {(2026, 21): [], (2026, 9): [], (2025, 50): []}
        self.assertEqual(weekly.select_week(weeks), (2026, 21))
        self.assertEqual(weekly.select_week(weeks, (2026, 9)), (2026, 9))
        self.assertIsNone(weekly.select_week([]))
        with self.assertRaisesRegex(ValueError, "--week 2026-30 ist nicht im Archiv; vorhanden: 2025-50, 2026-09, 2026-21"):
            weekly.select_week(weeks, (2026, 30))
        with self.assertRaisesRegex(ValueError, "vorhanden: keine"):
            weekly.select_week([], (2026, 30))

    # Value: protects=no page promises a comparison across more than 12 weeks; fails_when=the gap or the direction is wrong;
    #   why_new=the rule stood in two page functions; seam=comparison_week
    def test_the_comparison_week_is_the_closest_earlier_one_within_twelve_weeks(self) -> None:
        self.assertEqual(weekly.comparison_week([(2026, 10), (2026, 12), (2026, 30)], (2026, 24)), (2026, 12))
        self.assertIsNone(weekly.comparison_week([(2026, 11), (2026, 30)], (2026, 24)))
        self.assertIsNone(weekly.comparison_week([], (2026, 24)))
