"""How many Sitzungen of a range have a Dossier (scripts/sitting_coverage.py)."""

from __future__ import annotations

import unittest
from datetime import date

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
from sitting_coverage import UNKNOWN, SittingCoverage

TODAY = date(2026, 12, 22)


def row(number: str, day: str | None) -> tuple[str, int | None, date | None]:
    head = number.split("/")[0]
    return number, int(head) if head.isdigit() else None, date.fromisoformat(day) if day else None


def figures(share) -> tuple[int, int | None]:
    return share.dossiers, share.total


class SittingCoverageTests(unittest.TestCase):
    # KW 50/2026 has three Sitzungen, KW 51 three more; 18/20 is the excluded one.
    LISTED = [
        row("18/19", "2014-03-12"), row("18/20", "2014-03-13"),
        row("21/114", "2026-12-09"), row("21/115", "2026-12-10"), row("21/116", "2026-12-11"),
        row("21/117", "2026-12-16"),
    ]
    DOSSIERS = [LISTED[0], LISTED[2], LISTED[3], LISTED[4]]

    # Value: protects=a listed Sitzung without a Dossier, excluded or not yet processed, counts as missing in every range it belongs to; fails_when=a range takes its total from the Dossiers alone or a gap leaks into another Wahlperiode; why_new=no helper compared catalogue and Dossiers per range; seam=none
    def test_a_listed_sitzung_without_a_dossier_is_missing(self) -> None:
        coverage = SittingCoverage.build(self.DOSSIERS, self.LISTED, TODAY)
        self.assertEqual(figures(coverage.since(18)), (4, 6))
        self.assertEqual(figures(coverage.wahlperiode(18)), (1, 2))
        self.assertEqual(figures(coverage.wahlperiode(21)), (3, 4))
        self.assertEqual(figures(coverage.week((2026, 50))), (3, 3))
        self.assertEqual(figures(coverage.week((2026, 51))), (0, 1))
        self.assertEqual(
            [(number, figures(share)) for number, share in coverage.per_wahlperiode(18)],
            [(18, (1, 2)), (21, (3, 4))],
        )

    def test_a_complete_range_says_nothing(self) -> None:
        coverage = SittingCoverage.build(self.DOSSIERS, self.DOSSIERS, TODAY)
        self.assertEqual(figures(coverage.since(18)), (4, 4))
        self.assertEqual(coverage.since(18).sentence("seit der 18. Wahlperiode"), "")
        self.assertEqual(coverage.week((2026, 50)).sittings(3), "3 Sitzungen")
        self.assertEqual(coverage.incomplete_weeks((2014, 1), (2026, 52)), [])

    # Value: protects=a build without a catalogue names no total and never passes as complete; fails_when=UNKNOWN or listed=None yields a total or an empty sentence; why_new=an offline build fills its protocol list from the Dossiers and would read "N von N"; seam=none
    def test_without_a_catalogue_every_total_is_unknown(self) -> None:
        for coverage in (UNKNOWN, SittingCoverage.build(self.DOSSIERS, None, TODAY)):
            for share in (coverage.since(18), coverage.wahlperiode(21), coverage.week((2026, 50))):
                self.assertIsNone(share.total)
                self.assertEqual(share.sentence("seit der 18. Wahlperiode"), "Gezählt sind nur Sitzungen mit Dossier.")
                self.assertEqual(share.sittings(3), "3 Sitzungen (nur Sitzungen mit Dossier)")
            self.assertEqual(coverage.incomplete_weeks((2014, 1), (2026, 52)), [])
        self.assertEqual(SittingCoverage.build(self.DOSSIERS, None, TODAY).since(18).dossiers, 4)

    # Value: protects=a Sitzung DIP lists ahead of time is not called missing; fails_when=the date test uses <= or no date at all; why_new=DIP lists Sitzungen days before they take place; seam=none
    def test_a_sitzung_dated_today_or_later_is_not_missing_yet(self) -> None:
        for today, total in ((date(2026, 12, 15), 5), (date(2026, 12, 16), 5), (date(2026, 12, 17), 6)):
            with self.subTest(today=today):
                self.assertEqual(SittingCoverage.build(self.DOSSIERS, self.LISTED, today).since(18).total, total)
        # A pinned earlier build day hides no Dossier.
        self.assertEqual(figures(SittingCoverage.build(self.DOSSIERS, self.LISTED, date(2014, 3, 13)).since(18)), (4, 4))

    def test_other_wahlperioden_and_unnumbered_rows_stay_out(self) -> None:
        odd = [row("17/250", "2013-06-28"), row("SDr 1981", "1981-01-01"), row("", "2026-12-09")]
        coverage = SittingCoverage.build(self.DOSSIERS + odd[2:], self.LISTED + odd, TODAY)
        self.assertEqual(figures(coverage.since(18)), (4, 6))
        self.assertEqual([number for number, _share in coverage.per_wahlperiode(18)], [18, 21])
        self.assertEqual(figures(coverage.week((2026, 50))), (3, 3))
        # A range without a single known Sitzung proves nothing, so it is not complete.
        self.assertIsNone(coverage.wahlperiode(16).total)

    # Value: protects=N never exceeds M when DIP drops or moves a Sitzung that has a Dossier; fails_when=the total is the catalogue's own count; why_new=the plan's "4 von 3" case; seam=none
    def test_a_dossier_the_catalogue_drops_or_dates_differently_counts_once(self) -> None:
        listed = [row("21/114", "2026-12-16"), row("21/116", "2026-12-11")]
        dossiers = [row("21/114", "2026-12-09"), row("21/115", "2026-12-10"), row("21/116", "2026-12-11")]
        coverage = SittingCoverage.build(dossiers, listed, TODAY)
        self.assertEqual(figures(coverage.wahlperiode(21)), (3, 3))
        self.assertEqual(figures(coverage.week((2026, 50))), (3, 3))
        self.assertIsNone(coverage.week((2026, 51)).total)

    def test_an_undated_dossier_counts_in_its_wahlperiode_and_in_no_week(self) -> None:
        coverage = SittingCoverage.build([row("21/114", None), row("21/116", "2026-12-11")], self.LISTED[2:5], TODAY)
        self.assertEqual(figures(coverage.wahlperiode(21)), (2, 3))
        self.assertEqual(figures(coverage.week((2026, 50))), (1, 2))

    def test_incomplete_weeks_run_newest_first_across_a_year_boundary(self) -> None:
        # 2026 has an ISO week 53 (28 December to 3 January).
        listed = [row("21/1", "2026-12-18"), row("21/2", "2026-12-30"), row("21/3", "2027-01-01"),
                  row("21/4", "2027-01-05"), row("21/5", "2027-01-13"), row("21/6", "2027-01-20")]
        coverage = SittingCoverage.build([listed[1], listed[4]], listed, date(2027, 2, 1))
        self.assertEqual(
            [(week, figures(share)) for week, share in coverage.incomplete_weeks((2026, 53), (2027, 2))],
            [((2027, 1), (0, 1)), ((2026, 53), (1, 2))],
        )

    def test_the_wording(self) -> None:
        coverage = SittingCoverage.build(self.DOSSIERS, self.LISTED, TODAY)
        self.assertEqual(
            coverage.wahlperiode(21).sentence("der 21. Wahlperiode"),
            "Ausgewertet sind 3 von 4 Sitzungen der 21. Wahlperiode (nur Sitzungen mit Dossier).",
        )
        self.assertEqual(
            coverage.wahlperiode(18).sentence("der 18. Wahlperiode"),
            "Ausgewertet ist 1 von 2 Sitzungen der 18. Wahlperiode (nur Sitzungen mit Dossier).",
        )
        self.assertEqual(coverage.week((2026, 51)).ratio(), "0 von 1 Sitzung")
        many = [row(f"19/{number}", "2020-01-15") for number in range(1, 1202)]
        self.assertEqual(SittingCoverage.build(many[:-1], many, TODAY).since(18).ratio(), "1.200 von 1.201 Sitzungen")
        gap = SittingCoverage.build([self.LISTED[2], self.LISTED[4]], self.LISTED, TODAY).week((2026, 50))
        self.assertEqual(gap.sittings(2), "2 von 3 Sitzungen (nur Sitzungen mit Dossier)")


if __name__ == "__main__":
    unittest.main()
