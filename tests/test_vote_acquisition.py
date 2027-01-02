"""E4: a vote acquisition is `complete` only with full evidence.

The roll-call list is read newest first. A scan proves it saw every vote of a
sitting's date only when it passed that date; a page without entries, or every
--vote-scan-pages page used without passing it, proves nothing. These tests pin the state each ending produces, what a cached report
keeps, and that a failed scan does not delete the votes an earlier one found.
"""

from __future__ import annotations

import datetime
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _support  # noqa: F401
import build_site as build_site
import publication_state as publication
import validate_dip_protocol as dip

FIXTURES = Path(__file__).parent / "fixtures"


def list_page(*entries: tuple[str, str, str]) -> str:
    """One roll-call list page: (vote id, DD.MM.YYYY, document number) per entry."""
    return "".join(
        f"""
        <div class="col-xs-12 bt-slide">
          <canvas id="canvas-na-{vote_id}"></canvas>
          <span class="bt-date">{date}</span>
          <span class="bt-dachzeile">TOP</span>
          <h3>TOP Abstimmung {vote_id}</h3>
          <div class="bt-teaser-haupttext"><p>Drucksache {number}</p></div>
          <div data-chart-values="10,5,1,2"></div>
        </div>
        """
        for vote_id, date, number in entries
    )


def transient_error(message: str) -> "dip.DipError":
    """A DipError as _fetch_page raises it for a network or server failure."""
    error = dip.DipError(message)
    error.transient = True  # type: ignore[attr-defined]
    return error


def paged(pages: list[str]):
    """A fetch_html stand-in serving `pages` by offset; past the end it is empty."""
    requested: list[str] = []

    def fake(url: str) -> str:
        requested.append(url)
        offset = int(url.split("offset=")[1].split("&")[0])
        index = offset // 10
        return pages[index] if index < len(pages) else ""

    fake.requested = requested  # type: ignore[attr-defined]
    return fake


class ScanEndTests(unittest.TestCase):
    def fetch(self, pages: list[str], date: str, scan_pages: int, **kwargs):
        with mock.patch.object(dip, "fetch_html", side_effect=paged(pages)):
            return dip.fetch_roll_call_vote_candidates(
                date, scan_pages, include_diagnostics=True, **kwargs
            )

    def test_passing_the_sittings_date_ends_the_scan_as_date_passed(self) -> None:
        pages = [list_page(("1", "02.07.2026", "21/1")), list_page(("2", "01.07.2026", "21/2"), ("3", "30.06.2026", "21/3"))]
        result = self.fetch(pages, "2026-07-01", 5)
        self.assertEqual(result.scan_end, "date_passed")
        self.assertEqual([c["id"] for c in result.candidates], ["2"])

    # Value: protects=a list page without entries never proves that a sitting's votes were all seen: it may be a maintenance page, and no scan of the 813 sittings ever reached the list's end; fails_when=an empty page after page 1 ends the scan as finished; why_new=it did (list_end); seam=none
    def test_a_later_page_without_entries_proves_nothing(self) -> None:
        pages = [list_page(("1", "02.07.2026", "21/1")), "<html>Wartungsarbeiten</html>"]
        result = self.fetch(pages, "2026-07-01", 5)
        self.assertEqual((result.scan_end, result.selector_warning), ("no_entries", True))
        state = dip.vote_acquisition(dip.SittingVotes(5, result), "2026-07-01")
        self.assertEqual((state.acquisition_state.value, state.failure_reasons), ("failed", ("source_changed",)))

    # Value: protects=a vote on the page boundary is one candidate when the list shifts between two requests; fails_when=the scan keeps both entries, so the report counts a vote twice; why_new=the build-wide page cache makes the shift likely; seam=none
    def test_an_entry_repeated_on_the_next_page_is_one_candidate(self) -> None:
        pages = [list_page(("3", "02.07.2026", "21/3"), ("2", "01.07.2026", "21/2")),
                 list_page(("2", "01.07.2026", "21/2"), ("1", "30.06.2026", "21/1"))]
        self.assertEqual([vote["id"] for vote in self.fetch(pages, "2026-07-01", 5).candidates], ["2"])

    def test_using_every_page_without_reaching_the_date_is_budget_exhausted(self) -> None:
        pages = [list_page(("1", "05.07.2026", "21/1")), list_page(("2", "04.07.2026", "21/2")), list_page(("3", "03.07.2026", "21/3"))]
        result = self.fetch(pages, "2026-07-01", 2)
        self.assertEqual(result.scan_end, "budget_exhausted")
        self.assertEqual(result.pages_fetched, 2)

    def test_a_page_cache_shares_list_pages_between_sittings(self) -> None:
        pages = [list_page(("1", "05.07.2026", "21/1")), list_page(("2", "01.07.2026", "21/2"), ("3", "30.06.2026", "21/3"))]
        fake = paged(pages)
        cache: dict[str, str] = {}
        with mock.patch.object(dip, "fetch_html", side_effect=fake):
            first = dip.fetch_roll_call_vote_candidates("2026-07-01", 5, include_diagnostics=True, page_cache=cache)
            second = dip.fetch_roll_call_vote_candidates("2026-07-05", 5, include_diagnostics=True, page_cache=cache)
        self.assertEqual(len(fake.requested), 2)
        self.assertEqual((first.pages_fetched, first.pages_from_cache), (2, 0))
        self.assertEqual((second.pages_fetched, second.pages_from_cache), (0, 2))

    def test_a_failed_page_is_not_cached_as_a_page(self) -> None:
        cache: dict[str, str] = {}
        with mock.patch.object(dip, "fetch_html", side_effect=transient_error("boom")):
            with self.assertRaises(dip.DipError):
                dip.fetch_roll_call_vote_candidates("2026-07-01", 3, page_cache=cache)
        # Only the outage marker is remembered, never a page.
        self.assertEqual(list(cache), [dip.ROLL_CALL_OUTAGE_KEY])
        self.assertTrue(cache[dip.ROLL_CALL_OUTAGE_KEY].endswith("|boom"))

    def test_one_failed_list_page_stops_further_list_fetches_in_the_build(self) -> None:
        cache: dict[str, str] = {}
        opener = mock.Mock(side_effect=transient_error("boom"))
        with mock.patch.object(dip, "fetch_html", opener):
            with self.assertRaises(dip.DipError):
                dip.fetch_roll_call_vote_candidates("2026-07-01", 5, page_cache=cache)
            with self.assertRaisesRegex(dip.DipError, "unavailable earlier in this build"):
                dip.fetch_roll_call_vote_candidates("2026-07-02", 5, page_cache=cache)
        self.assertEqual(opener.call_count, 1)
        # Without a shared cache nothing is remembered.
        with mock.patch.object(dip, "fetch_html", opener):
            with self.assertRaises(dip.DipError):
                dip.fetch_roll_call_vote_candidates("2026-07-02", 5)
        self.assertEqual(opener.call_count, 2)

    def test_not_scanning_is_not_a_scan_end(self) -> None:
        result = dip.fetch_roll_call_vote_candidates("2026-07-01", 0, include_diagnostics=True)
        self.assertEqual(result.scan_end, "not_scanned")


class FakeClient:
    activities: list[dict[str, str]] = []

    def list_all(self, path: str, params: dict[str, str]) -> list[dict[str, str]]:
        return list(self.activities) if path == "/aktivitaet" else []


PROTOCOL = {"id": "p1", "dokumentnummer": "21/90", "datum": "2026-07-01"}


def agenda(*numbers: str) -> dict:
    return {
        "agenda_items": [
            {
                "index": index,
                "top_id": f"TOP {index}",
                "heading": f"Punkt {index}",
                "page_range": None,
                "question_formats": [],
                "drucksachen": [{"dokumentnummer": number}],
                "called_drucksachen": [], "heading_paragraphs": [],
                "speeches": [],
                "contributions": [],
            }
            for index, number in enumerate(numbers, start=1)
        ]
    }


def fake_detail(candidate: dict) -> dict:
    return {**candidate, "fractions": [], "members": [], "result_raw": None, "result_source": None}


def listed_vote(vote_id: str, number: str) -> dict:
    return {"id": vote_id, "date": "2026-07-01", "title": f"Abstimmung {vote_id}", "document_numbers": [number], "total": {}}


class VotesAsDataTests(unittest.TestCase):
    """What follows the fetch takes the sitting's votes as plain data."""

    def enrich(self, votes: "dip.SittingVotes") -> dict:
        with mock.patch("sys.stderr", io.StringIO()):
            return dip.enrich_with_api(
                FakeClient(), PROTOCOL,  # type: ignore[arg-type]
                agenda("21/1", "21/2"), person_limit=0, votes=votes)

    # Value: protects=votes given as data are placed under their TOPs, and one whose details failed leaves the sitting partial with its reason; fails_when=enrich_with_api fetches from bundestag.de itself again, so a link test needs patched pages; why_new=every link test patched fetch_html and the detail fetch; seam=enrich_with_api(votes=...)
    def test_votes_given_as_data_are_placed_and_judged(self) -> None:
        listed = [listed_vote("1", "21/1"), listed_vote("2", "21/2"), listed_vote("3", "21/77")]
        scan = dip.RollCallCandidateFetch(listed, True, 4, False, scan_end="date_passed")
        votes = dip.SittingVotes(
            scan_pages=30, scan=scan, details={"1": fake_detail(listed[0]), "3": fake_detail(listed[2])},
            detail_errors=(("2", dip.DipError("timeout")),))
        enrichment = self.enrich(votes)
        self.assertEqual([[vote["id"] for vote in item["votes"]] for item in enrichment["agenda_items"]], [["1"], []])
        self.assertEqual([vote["id"] for vote in enrichment["sitting_votes"]], ["3"])
        self.assertEqual(enrichment["api_records"]["unmatched_roll_call_vote_ids"], ["3"])
        state = enrichment["acquisition"]["votes"]
        self.assertEqual((state["acquisition_state"], state["records"], state["failure_reasons"]), ("partial", 2, ["source_unavailable"]))

    def judged(self, days_ago: int, *, protocol_names_one: bool, dip_records_one: bool) -> tuple[str, tuple[str, ...]]:
        """The state of a sitting for which the list, whose newest entry is older, shows no vote."""
        day = dip.datetime.now(dip.timezone.utc).date() - datetime.timedelta(days=days_ago)
        scan = dip.RollCallCandidateFetch([], True, 10, False, scan_end="date_passed", newest_entry_date="2020-01-01")
        state = dip.vote_acquisition(dip.SittingVotes(30, scan), day.isoformat(),
                                     protocol_names_one=protocol_names_one, dip_records_one=dip_records_one)
        return state.acquisition_state.value, state.failure_reasons

    # Value: protects=a recent sitting whose Protokoll and DIP name no namentliche Abstimmung is verified as vote-free at once, and one where DIP records a ballot the list lacks is never a verified zero, however old; fails_when=the 14-day wait holds a vote-free week, or an old sitting with a missing vote reads as complete; why_new=the judgement knew only the dates; seam=vote_acquisition
    def test_protokoll_and_dip_decide_whether_a_sitting_without_a_listed_vote_has_a_gap(self) -> None:
        complete, stale = ("complete", ()), ("partial", ("source_stale",))
        for days_ago, protocol_names_one, dip_records_one, expected in (
            (2, False, False, complete), (2, True, False, stale), (2, True, True, stale),
            (30, True, False, complete), (30, False, True, stale),
        ):
            with self.subTest(days_ago=days_ago, protocol=protocol_names_one, dip=dip_records_one):
                self.assertEqual(self.judged(days_ago, protocol_names_one=protocol_names_one, dip_records_one=dip_records_one), expected)

    # Value: protects=a scan that ran out of pages names that as its reason, so the build asks for a larger --vote-scan-pages; fails_when=DIP's record of a ballot makes it source_stale too, as if the list lacked a vote it was never read for; why_new=DIP's record is a new input of the judgement; seam=vote_acquisition
    def test_a_scan_that_ran_out_of_pages_is_not_also_stale(self) -> None:
        scan = dip.RollCallCandidateFetch([], True, 10, False, scan_end="budget_exhausted", newest_entry_date="2026-12-01")
        state = dip.vote_acquisition(dip.SittingVotes(1, scan), "2026-07-01", dip_records_one=True)
        self.assertEqual((state.acquisition_state.value, state.failure_reasons), ("failed", ("scan_budget_exhausted",)))

    # Value: protects=the two proofs reach the judgement from the parsed Protokoll and from DIP's Beschlussfassungen; fails_when=enrich_with_api passes neither; why_new=new inputs; seam=enrich_with_api(votes=...)
    def test_the_proofs_come_from_the_protokoll_and_from_dip(self) -> None:
        day = (dip.datetime.now(dip.timezone.utc).date() - datetime.timedelta(days=2)).isoformat()
        scan = dip.RollCallCandidateFetch([], True, 10, False, scan_end="date_passed", newest_entry_date="2020-01-01")
        ballot = {"id": "9", "vorgang_id": "9", "beschlussfassung": [{"abstimmungsart": "Namentliche Abstimmung"}]}
        for named, positions, expected in ((False, [], "complete"), (True, [], "partial"), (False, [ballot], "partial")):
            client = mock.Mock()
            client.list_all.side_effect = lambda path, params, held=positions: list(held) if path == "/vorgangsposition" else []
            with self.subTest(named=named, positions=len(positions)), mock.patch("sys.stderr", io.StringIO()):
                enrichment = dip.enrich_with_api(
                    client, {"id": "p1", "dokumentnummer": "21/90", "datum": day},
                    {**agenda("21/1"), "names_roll_call_vote": named}, person_limit=0, votes=dip.SittingVotes(30, scan))
                self.assertEqual(enrichment["acquisition"]["votes"]["acquisition_state"], expected)

    # Value: protects=a first edition that stops partway proves no vote-free sitting: the ballot may come after the cut (E16); fails_when=its silence ends the wait for the list; why_new=22 of the cut files are of WP 21, where the wait applies; seam=enrich_with_api(votes=...)
    def test_a_first_edition_that_names_no_ballot_does_not_prove_there_was_none(self) -> None:
        day = (dip.datetime.now(dip.timezone.utc).date() - datetime.timedelta(days=2)).isoformat()
        scan = dip.RollCallCandidateFetch([], True, 10, False, scan_end="date_passed", newest_entry_date="2020-01-01")
        for first_edition, expected in ((None, "complete"), ({"announced": day, "last_rede": {}}, "partial")):
            with self.subTest(first_edition=bool(first_edition)), mock.patch("sys.stderr", io.StringIO()):
                enrichment = dip.enrich_with_api(
                    FakeClient(), {"id": "p1", "dokumentnummer": "21/90", "datum": day},  # type: ignore[arg-type]
                    {**agenda("21/1"), "names_roll_call_vote": False, "first_edition": first_edition}, person_limit=0,
                    votes=dip.SittingVotes(30, scan))
                self.assertEqual(enrichment["acquisition"]["votes"]["acquisition_state"], expected)

    # Value: protects=a malformed Beschlussfassung of DIP adds nothing, as in dip_decisions.vote_decisions; fails_when=one null in the list costs the sitting; why_new=new reader of the field; seam=dip_records_roll_call_vote
    def test_a_malformed_beschlussfassung_records_no_ballot(self) -> None:
        for recorded in (None, "x", [None], ["x"], [{}]):
            with self.subTest(recorded=recorded):
                self.assertFalse(dip.dip_records_roll_call_vote([{"beschlussfassung": recorded}]))

    # Value: protects=a sitting nobody scanned for votes is not_requested, never a verified zero; fails_when=the default SittingVotes reads as a finished scan; why_new=the default replaces vote_scan_pages=0; seam=enrich_with_api(votes=...)
    def test_votes_nobody_asked_for_are_not_requested(self) -> None:
        self.assertEqual(self.enrich(dip.SittingVotes())["acquisition"]["votes"]["acquisition_state"], "not_requested")


class EnrichWithApiVoteStateTests(unittest.TestCase):
    def enrich(self, pages: list[str], date: str, numbers: tuple[str, ...], scan_pages: int = 30, activities=()):
        stderr = io.StringIO()
        client = FakeClient()
        client.activities = list(activities)
        protocol = {"id": "p1", "dokumentnummer": "21/90", "datum": date}
        with mock.patch.object(dip, "fetch_html", side_effect=paged(pages)), mock.patch.object(
            dip, "fetch_roll_call_vote_detail", side_effect=fake_detail
        ), mock.patch("sys.stderr", stderr):
            enrichment = dip.enrich_with_api(
                client,  # type: ignore[arg-type]
                protocol,
                agenda(*numbers),
                person_limit=0,
                votes=dip.fetch_sitting_votes(protocol, scan_pages),
            )
        return enrichment, stderr.getvalue()

    def test_a_verified_zero_vote_sitting_is_complete_and_stamped(self) -> None:
        # The list reaches an older date, so the sitting's date was fully read:
        # no vote that day is a fact, not a gap.
        pages = [list_page(("1", "05.07.2026", "21/1"), ("2", "30.06.2026", "21/2"))]
        enrichment, _ = self.enrich(pages, "2026-07-01", ("21/9",))
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual(votes["acquisition_state"], "complete")
        self.assertEqual(votes["records"], 0)
        self.assertTrue(votes["acquired_at"])
        self.assertEqual(votes["failure_reasons"], [])
        self.assertEqual(enrichment["api_totals"]["roll_call_scan_end"], "date_passed")

    # Value: protects=DIP activities of art Kurzintervention are cross-checked against the XML count and a gap surfaces as warning and mismatch record; fails_when=enrich_with_api stops running dip_mismatches or drops its warning; why_new=the mismatch was only tested offline via reparse; seam=none
    def test_a_dip_kurzintervention_the_xml_lacks_is_a_warning_and_a_mismatch(self) -> None:
        pages = [list_page(("1", "05.07.2026", "21/1"), ("2", "30.06.2026", "21/2"))]
        activities = [{"id": "a1", "aktivitaetsart": "Kurzintervention"}]
        enrichment, _ = self.enrich(pages, "2026-07-01", ("21/9",), activities=activities)
        self.assertIn("Die XML zählt 0 Kurzinterventionen, DIP 1.", enrichment["warnings"])
        # build_report copies api_totals into the report's validation_summary.
        self.assertEqual(
            enrichment["api_totals"]["contribution_dip_mismatches"],
            [{"kind": "kurzintervention", "xml": 0, "dip": 1}],
        )

    def test_matched_votes_make_a_complete_acquisition(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/1"), ("2", "30.06.2026", "21/2"))]
        enrichment, _ = self.enrich(pages, "2026-07-01", ("21/1",))
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual((votes["acquisition_state"], votes["records"]), ("complete", 1))
        self.assertEqual(enrichment["api_totals"]["unmatched_roll_call_vote_count"], 0)

    def test_an_unmatched_candidate_is_logged_and_recorded(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/1"), ("2", "01.07.2026", "21/77"), ("3", "30.06.2026", "21/3"))]
        enrichment, stderr = self.enrich(pages, "2026-07-01", ("21/1",))
        self.assertEqual(enrichment["api_totals"]["unmatched_roll_call_vote_count"], 1)
        self.assertEqual(enrichment["api_records"]["unmatched_roll_call_vote_ids"], ["2"])
        self.assertEqual([vote["id"] for vote in enrichment["sitting_votes"]], ["2"])
        self.assertIn("roll-call vote 2", stderr)
        self.assertIn("matched no TOP", stderr)
        self.assertTrue(any("1 von 2" in warning for warning in enrichment["warnings"]))
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual((votes["acquisition_state"], votes["failure_reasons"]), ("complete", []))
        self.assertEqual(votes["records"], 2)
        self.assertEqual(enrichment["api_totals"]["roll_call_scan_end"], "date_passed")

    def test_no_candidate_matching_any_top_keeps_the_existing_warning(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/77"), ("2", "30.06.2026", "21/2"))]
        enrichment, _ = self.enrich(pages, "2026-07-01", ("21/1",))
        self.assertTrue(any("keine passte" in warning for warning in enrichment["warnings"]))
        self.assertEqual(enrichment["api_totals"]["unmatched_roll_call_vote_count"], 1)

    def test_budget_exhaustion_with_some_votes_is_partial_with_its_own_reason(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/1")), list_page(("2", "01.07.2026", "21/2"))]
        enrichment, stderr = self.enrich(pages, "2026-07-01", ("21/1", "21/2"), scan_pages=2)
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual(votes["acquisition_state"], "partial")
        self.assertEqual(votes["failure_reasons"], ["scan_budget_exhausted"])
        self.assertEqual(votes["records"], 2)
        self.assertEqual(votes["rejected"], 0)
        self.assertIn("raise --vote-scan-pages", stderr)

    def test_budget_exhaustion_without_votes_is_failed_not_complete(self) -> None:
        pages = [list_page(("1", "05.07.2026", "21/1")), list_page(("2", "04.07.2026", "21/2"))]
        enrichment, _ = self.enrich(pages, "2026-07-01", ("21/1",), scan_pages=2)
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual(votes["acquisition_state"], "failed")
        self.assertEqual(votes["failure_reasons"], ["scan_budget_exhausted"])
        self.assertEqual(votes["presentation_state"], "unavailable")
        self.assertIsNone(votes["acquired_at"])

    def test_a_failed_list_fetch_fails_the_votes_not_the_dossier(self) -> None:
        stderr = io.StringIO()
        with mock.patch.object(dip, "fetch_html", side_effect=dip.DipError("boom")), mock.patch("sys.stderr", stderr):
            enrichment = dip.enrich_with_api(
                FakeClient(),  # type: ignore[arg-type]
                PROTOCOL,
                agenda("21/1"),
                person_limit=0,
                votes=dip.fetch_sitting_votes(PROTOCOL, 3),
            )
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual((votes["acquisition_state"], votes["failure_reasons"]), ("failed", ["source_unavailable"]))
        self.assertEqual(enrichment["agenda_items"][0]["votes"], [])
        self.assertIn("roll-call list unavailable", stderr.getvalue())

    def test_a_failing_vote_detail_makes_the_acquisition_partial(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/1"), ("2", "01.07.2026", "21/2"), ("3", "30.06.2026", "21/3"))]

        def detail(candidate: dict) -> dict:
            if candidate["id"] == "2":
                raise dip.DipError("timeout")
            return fake_detail(candidate)

        stderr = io.StringIO()
        with mock.patch.object(dip, "fetch_html", side_effect=paged(pages)), mock.patch.object(
            dip, "fetch_roll_call_vote_detail", side_effect=detail
        ), mock.patch("sys.stderr", stderr):
            enrichment = dip.enrich_with_api(
                FakeClient(),  # type: ignore[arg-type]
                PROTOCOL,
                agenda("21/1", "21/2"),
                person_limit=0,
                votes=dip.fetch_sitting_votes(PROTOCOL, 3),
            )
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual((votes["acquisition_state"], votes["records"]), ("partial", 1))
        self.assertEqual(votes["failure_reasons"], ["source_unavailable"])

    def test_a_failed_vote_request_does_not_stop_later_candidate_fetches(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/1"), ("2", "01.07.2026", "21/2"), ("3", "30.06.2026", "21/3"))]
        calls: list[str] = []

        def detail(candidate: dict) -> dict:
            calls.append(candidate["id"])
            if candidate["id"] == "1":
                raise dip.DipError("timeout")
            return fake_detail(candidate)

        stderr = io.StringIO()
        with mock.patch.object(dip, "fetch_html", side_effect=paged(pages)), mock.patch.object(
            dip, "fetch_roll_call_vote_detail", side_effect=detail
        ), mock.patch("sys.stderr", stderr):
            enrichment = dip.enrich_with_api(
                FakeClient(),  # type: ignore[arg-type]
                PROTOCOL,
                agenda("21/1", "21/2"),
                person_limit=0,
                votes=dip.fetch_sitting_votes(PROTOCOL, 3),
            )
        # Each candidate is attempted once even after the first detail failure,
        # and the later successful detail is retained.
        self.assertEqual(calls, ["1", "2"])
        votes = enrichment["acquisition"]["votes"]
        self.assertEqual((votes["acquisition_state"], votes["records"]), ("partial", 1))
        self.assertEqual(votes["failure_reasons"], ["source_unavailable"])
        self.assertIn("vote 1 details unavailable", stderr.getvalue())
        self.assertEqual(enrichment["agenda_items"][1]["votes"][0]["id"], "2")
        self.assertEqual(enrichment["api_totals"]["roll_call_vote_detail_fetch_error_count"], 1)
        self.assertNotIn("matched no TOP", stderr.getvalue())
        self.assertFalse(any("keinem TOP" in warning for warning in enrichment["warnings"]))

    def test_the_progress_log_counts_the_requests_the_vote_scan_made(self) -> None:
        pages = [list_page(("1", "01.07.2026", "21/1"), ("2", "01.07.2026", "21/77"), ("3", "30.06.2026", "21/3"))]
        lines: list[str] = []
        with mock.patch.object(dip, "fetch_html", side_effect=paged(pages)), mock.patch.object(
            dip, "fetch_roll_call_vote_detail", side_effect=fake_detail
        ), mock.patch("sys.stderr", io.StringIO()):
            dip.enrich_with_api(
                FakeClient(),  # type: ignore[arg-type]
                PROTOCOL,
                agenda("21/1"),
                person_limit=0,
                votes=dip.fetch_sitting_votes(PROTOCOL, 30, progress=lines.append),
            )
        self.assertIn("Roll-call scan ended by date_passed: 1 list page(s) fetched, 0 reused from this build.", lines)
        self.assertIn("Roll-call details: 2 vote(s) fetched (4 requests).", lines)

    def test_a_vote_without_an_xlsx_link_or_official_result_is_still_complete(self) -> None:
        # The Namenslisten endpoint only serves a rolling window, so an older
        # vote normally has neither; only the votes themselves count.
        pages = [list_page(("1", "01.07.2026", "21/1"), ("2", "30.06.2026", "21/2"))]
        enrichment, _ = self.enrich(pages, "2026-07-01", ("21/1",))
        vote = enrichment["agenda_items"][0]["votes"][0]
        self.assertIsNone(vote.get("xlsx_url"))
        self.assertEqual(vote.get("result_source"), "derived")
        self.assertEqual(enrichment["acquisition"]["votes"]["acquisition_state"], "complete")

    def test_no_scan_is_not_requested(self) -> None:
        enrichment, _ = self.enrich([], "2026-07-01", ("21/1",), scan_pages=0)
        self.assertEqual(enrichment["acquisition"]["votes"]["acquisition_state"], "not_requested")

    # Value: protects=the sittings of one build share the list pages, read with the build's own list id and page budget; fails_when=build_report drops the cache, the id or the budget on the way to fetch_sitting_votes, so every sitting reads the list from the top; why_new=the fetch moved out of enrich_with_api; seam=build_report
    def test_the_sittings_of_a_build_share_the_list_pages(self) -> None:
        xml = (FIXTURES / "protocol.xml").read_text(encoding="utf-8")
        pages = paged([list_page(("1", "05.07.2026", "21/1")), list_page(("2", "14.05.2024", "20/1"))])
        args = SimpleNamespace(api_key="k", sleep=0, person_limit=0, vote_scan_pages=2, roll_call_list_id="999999-999999",
                               roll_call_page_cache={}, limit_tops=None)
        protocol = {"id": "p1", "dokumentnummer": "20/999", "datum": "2024-05-15", "fundstelle": {"xml_url": "https://example.test/p.xml"}}
        with mock.patch.object(dip, "fetch_text", return_value=xml), mock.patch.object(dip, "ApiClient", return_value=FakeClient()), \
                mock.patch.object(dip, "fetch_html", side_effect=pages), mock.patch("sys.stderr", io.StringIO()):
            ends = [dip.build_report(args, protocol)["validation_summary"]["roll_call_scan_end"] for _ in range(2)]
        self.assertEqual(ends, ["date_passed", "date_passed"])
        self.assertEqual(len(pages.requested), 2)
        self.assertTrue(all("999999-999999" in url for url in pages.requested))

    def test_build_report_refuses_to_claim_a_requested_scan_without_evidence(self) -> None:
        # enrich_with_api always reports its own state; a caller that gets none
        # back must not turn "requested" into "complete".
        protocol = {"id": "5805", "dokumentnummer": "21/87", "fundstelle": {"xml_url": "https://example.test/p.xml"}}
        args = mock.Mock(api_key="k", sleep=0, person_limit=0, vote_scan_pages=30, roll_call_list_id=None, limit_tops=None, xml_cache_path=None)
        enrichment = {"agenda_items": [], "api_totals": {}, "warnings": [], "sampled_people": [], "api_records": {}}
        with mock.patch.object(dip, "fetch_text", return_value="<xml />"), mock.patch.object(
            dip, "parse_protocol_xml", return_value={"xml_protocol": {}, "agenda_items": []}
        ), mock.patch.object(dip, "enrich_with_api", return_value=enrichment), mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(dip.DipError):
                dip.build_report(args, protocol=protocol)


def votes_facts(state: str, *, records: int = 0, reasons: tuple[str, ...] = (), acquired_at: str | None = None,
                attempted_at: str | None = None) -> dict:
    return publication.DomainFacts(
        domain="votes",
        acquisition_state=state,
        source="bundestag-roll-call",
        records=records,
        failure_reasons=reasons,
        acquired_at=acquired_at,
        attempted_at=attempted_at,
        attempted=attempted_at is not None,
    ).as_dict()


def report_with(votes: int, acquisition: dict | None) -> dict:
    report: dict = {
        "protocol": {"dokumentnummer": "21/90"},
        "agenda_items": [
            {"top_id": "TOP 1", "index": 1, "votes": [{"id": str(n), "title": f"V{n}", "date": "2026-07-10"} for n in range(votes)]}
        ],
    }
    if acquisition is not None:
        report["acquisition"] = {"votes": acquisition}
    return report


class CachedVoteStateTests(unittest.TestCase):
    def annotate(self, report: dict, existing: dict | None, scan_pages: int) -> dict:
        build_site.annotate_report_acquisition(
            report, existing, vote_scan_pages=scan_pages, profile_resolver=None, summary_mode="off"
        )
        return report["acquisition"]["votes"]

    def test_reusing_a_cached_partial_report_keeps_its_partial_state(self) -> None:
        prior = votes_facts("partial", records=3, reasons=("scan_budget_exhausted",),
                            acquired_at="2026-09-01T10:00:00Z", attempted_at="2026-09-01T10:00:00Z")
        votes = self.annotate(report_with(3, None), report_with(3, prior), scan_pages=0)
        self.assertEqual(votes["acquisition_state"], "partial")
        self.assertEqual(votes["failure_reasons"], ["scan_budget_exhausted"])
        self.assertEqual(votes["acquired_at"], "2026-09-01T10:00:00Z")
        self.assertEqual((votes["records"], votes["reused"]), (3, 3))

    def test_reusing_a_cached_failed_report_keeps_the_failure(self) -> None:
        prior = votes_facts("failed", reasons=("source_unavailable",), attempted_at="2026-09-01T10:00:00Z")
        votes = self.annotate(report_with(0, None), report_with(0, prior), scan_pages=0)
        self.assertEqual((votes["acquisition_state"], votes["failure_reasons"]), ("failed", ["source_unavailable"]))

    def test_reusing_a_verified_zero_vote_sitting_keeps_it_complete(self) -> None:
        prior = votes_facts("complete", acquired_at="2026-09-01T10:00:00Z", attempted_at="2026-09-01T10:00:00Z")
        votes = self.annotate(report_with(0, None), report_with(0, prior), scan_pages=0)
        self.assertEqual(votes["acquisition_state"], "complete")
        self.assertEqual(votes["acquired_at"], "2026-09-01T10:00:00Z")

    def test_cached_votes_from_a_report_without_metadata_have_no_acquired_at(self) -> None:
        votes = self.annotate(report_with(2, None), report_with(2, None), scan_pages=0)
        self.assertEqual(votes["acquisition_state"], "complete")
        self.assertIsNone(votes["acquired_at"])

    def test_no_votes_and_no_history_is_not_requested(self) -> None:
        votes = self.annotate(report_with(0, None), None, scan_pages=0)
        self.assertEqual(votes["acquisition_state"], "not_requested")

    def test_a_complete_scan_replaces_cached_votes(self) -> None:
        prior = votes_facts("complete", records=2, acquired_at="2026-09-01T10:00:00Z", attempted_at="2026-09-01T10:00:00Z")
        fresh = report_with(0, votes_facts("complete", acquired_at="2026-09-28T10:00:00Z", attempted_at="2026-09-28T10:00:00Z"))
        build_site.reuse_existing_dossier_enrichments(fresh, report_with(2, prior), votes=False, profiles=True)
        votes = self.annotate(fresh, report_with(2, prior), scan_pages=30)
        self.assertEqual(fresh["agenda_items"][0]["votes"], [])
        self.assertEqual((votes["acquisition_state"], votes["records"]), ("complete", 0))


if __name__ == "__main__":
    unittest.main()
