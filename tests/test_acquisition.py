"""acquisition: what a cached report proves about each component of its Sitzung,
as one typed gap per component."""
from __future__ import annotations

import unittest
from unittest import mock

import _support  # noqa: F401
import acquisition
import build_site as build
import protocol_cut
import validate_dip_protocol as dip
from publication_state import AcquisitionState, Gap, GapReason

STAMP = "2026-09-28T10:00:00Z"


def report(votes: dict | None = None, *, header: dict | None = None, **summary) -> dict:
    """A cached report every component of which is complete, unless told otherwise."""
    return {
        "protocol": {"dokumentnummer": "21/90",
                     "xml_header": {"sitzung_start": "09:00", "sitzung_end": "14:08"} if header is None else header},
        "validation_summary": {
            "xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, "protocol_cut": None,
            "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "roll_call_scan_end": "date_passed", **summary},
        "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": STAMP} if votes is None else votes},
        "api_records": {"aktivitaeten": [{"id": "1"}]},
    }


class VoteGapTests(unittest.TestCase):
    def gap(self, *args, **kwargs) -> Gap | None:
        return acquisition.report_gaps(report(*args, **kwargs))["votes"]

    def test_votes_with_a_stamp_and_a_scan_that_reached_its_end_have_no_gap(self) -> None:
        self.assertIsNone(self.gap(roll_call_scan_end="date_passed"))

    def test_each_missing_proof_has_its_own_reason(self) -> None:
        cases = (
            ({}, {}, GapReason.NOT_RECORDED),
            ({"acquisition_state": "not_requested"}, {}, GapReason.NOT_REQUESTED),
            ({"acquisition_state": "complete", "acquired_at": None}, {}, GapReason.NO_ACQUIRED_AT),
            (None, {"unmatched_roll_call_vote_count": 2}, GapReason.VOTES_WITHOUT_ITEM),
            (None, {"roll_call_scan_end": "not_scanned"}, GapReason.NO_SCAN_END),
            (None, {"roll_call_scan_end": "no_entries"}, GapReason.NO_SCAN_END),
        )
        for votes, summary, reason in cases:
            with self.subTest(reason):
                self.assertIs(self.gap(votes, **summary).reason, reason)

    # Value: protects=of several failure codes the one that decides whether a rescan can help stands, whatever their
    #   order in the report; fails_when=a scan out of pages reads as a source error and the backfill fetches the sitting
    #   again at the same budget on every run
    def test_the_deciding_failure_code_stands(self) -> None:
        for codes, reason in (
            (["source_unavailable", "scan_budget_exhausted"], GapReason.SCAN_BUDGET_EXHAUSTED),
            (["scan_budget_exhausted", "unmatched_candidate"], GapReason.VOTES_WITHOUT_ITEM),
            (["source_stale"], GapReason.SOURCE_STALE),
            (["source_stale", "source_changed"], GapReason.SOURCE_CHANGED),
            (["a_code_this_build_does_not_know"], GapReason.PARTIAL_FETCH),
            ([], GapReason.PARTIAL_FETCH),
        ):
            with self.subTest(codes):
                gap = self.gap({"acquisition_state": "partial", "failure_reasons": codes}, roll_call_scan_pages=30)
                self.assertEqual((gap.reason, gap.state), (reason, AcquisitionState.PARTIAL))
                self.assertEqual(gap.scan_pages, 30 if reason is GapReason.SCAN_BUDGET_EXHAUSTED else None)

    # Value: protects=a page budget the report does not hold as a number is unknown; fails_when=the backfill compares
    #   the budget asked for now with a text or a zero, and ends in a traceback or skips the sitting for good
    def test_a_page_budget_that_is_no_count_is_unknown(self) -> None:
        for pages in ("30", 0, -1, True, None):
            with self.subTest(pages=pages):
                gap = self.gap({"acquisition_state": "partial", "failure_reasons": ["scan_budget_exhausted"]},
                               roll_call_scan_pages=pages)
                self.assertEqual(gap, Gap(GapReason.SCAN_BUDGET_EXHAUSTED, AcquisitionState.PARTIAL))
                self.assertFalse(build._structural_gap({"gaps": {"votes": gap}}, 30))

    def test_a_state_this_build_does_not_know_is_a_gap(self) -> None:
        self.assertIs(self.gap({"acquisition_state": "someday"}).reason, GapReason.NOT_RECORDED)


class GapTextTests(unittest.TestCase):
    # Value: protects=the build log prints a reason as the README's table lists it ("Backfill incomplete sittings");
    #   fails_when=a skipped scan reads "not_requested (not_requested)", or a failed one loses its state or its pages
    def test_the_build_log_names_a_gap_as_the_readme_does(self) -> None:
        for gap, text in (
            (Gap(GapReason.NOT_REQUESTED, AcquisitionState.NOT_REQUESTED), "not_requested"),
            (Gap(GapReason.SOURCE_UNAVAILABLE, AcquisitionState.FAILED), "failed (source_unavailable)"),
            (Gap(GapReason.SCAN_BUDGET_EXHAUSTED, AcquisitionState.PARTIAL, 30),
             "partial (scan_budget_exhausted after 30 pages)"),
            (Gap(GapReason.NO_ACQUIRED_AT, AcquisitionState.COMPLETE), "cached without acquired_at"),
            (Gap(GapReason.CUT_PROTOCOL), "cut_protocol"),
        ):
            with self.subTest(text):
                self.assertEqual(gap.text, text)


class BackfillDecisionTests(unittest.TestCase):
    # Value: protects=whether a backfill takes a sitting follows from the gap's reason alone; fails_when=rewording what
    #   a gap prints changes which sittings are fetched again (the text was parsed back until 2026-12-28)
    def test_the_text_of_a_gap_decides_nothing(self) -> None:
        class Reworded(Gap):
            text = "etwas ganz anderes (egal)"

        used = {"date": "2026-06-11", "gaps": {"votes": Reworded(
            GapReason.SCAN_BUDGET_EXHAUSTED, AcquisitionState.PARTIAL, scan_pages=30)}}
        self.assertTrue(build._structural_gap(used, 30))
        self.assertFalse(build._structural_gap(used, 60))
        self.assertFalse(build._structural_gap(used, None))


class VoteScanBudgetTests(unittest.TestCase):
    # Value: protects=the default page budget of a vote scan has one home; fails_when=the validator's own
    #   --vote-scan-pages repeats the number, so raising the default leaves it behind
    def test_the_validators_flag_takes_the_shared_default(self) -> None:
        with mock.patch.object(dip, "DEFAULT_VOTE_SCAN_PAGES", 7), mock.patch("sys.argv", ["validate_dip_protocol.py"]):
            self.assertEqual(dip.parse_args().vote_scan_pages, 7)


if __name__ == "__main__":
    unittest.main()
