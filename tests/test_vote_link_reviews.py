"""One-off drop and flag entries reach the store, the dossier and the bill page
(vote PR C2, docs/plans/vote-pr-c.md section 9; owner decision 2 in
docs/plans/vote-links-and-figures.md).

The fixture sitting 20/999 links vote 12345 to its TOP T1 ("TOP 1 Beratung
Testgesetz", page 101) by a printed Drucksache; T1 carries the bill vorgang-1.
"""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _site_store_fixture
import _support
import build_site as build
import derive
import persist_store as pulse_store
import reviewed_vote_links as reviewed
import vote_links
from _support import FIXTURES


def fixture_report() -> dict[str, Any]:
    return _support.stamp_reviewed(json.loads((FIXTURES / "report.json").read_text(encoding="utf-8")))


def entry(**fields: Any) -> reviewed.Entry:
    raw = {"protocol": "20/999", "vote_id": "12345", "top_id": "T1", "top_occurrence": 1,
           "heading_starts": "TOP 1 Beratung Testgesetz", "page_start": 101,
           "verdict": "wrong", "pattern": "-", "action": "drop", "note": "Die Abstimmung galt dem Antrag unter TOP 2.",
           "evidence": "test", "reviewer": "test", "source": "sheet 2026-11-22"}
    raw.update(fields)
    return reviewed.check({"entries": [raw]})[0]


LINK = "https://dserver.bundestag.de/btd/20/001/2000100.pdf"
FLAG = {"verdict": "right", "action": "flag", "note": "Der Aufruf nennt die Drucksache nicht."}


class StoreTests(unittest.TestCase):
    def persist(self, conn, entries: list[reviewed.Entry]) -> None:
        report = fixture_report()
        with reviewed.using(entries):
            vote_links.attribute_votes(report)
            with conn:
                pulse_store.persist_report(conn, report)

    def rows(self, conn) -> dict[str, list[tuple]]:
        return {
            "links": [tuple(row) for row in conn.execute(
                "SELECT ai.top_id, aiv.vote_id, aiv.basis, aiv.review_note FROM agenda_item_votes aiv "
                "JOIN agenda_items ai ON ai.id = aiv.agenda_item_id ORDER BY ai.item_index")],
            "reviews": [tuple(row) for row in conn.execute(
                "SELECT vote_id, protocol, top_id, top_occurrence, heading, action, note, reviewed_on FROM vote_link_reviews")],
            "steps": [tuple(row) for row in conn.execute("SELECT id, top_link_step FROM votes")],
        }

    # Value: protects=a flag keeps the link and stores its note on it and in vote_link_reviews, a drop removes the link and keeps its record, and an edited entry reaches the store on the next persist without a re-read (plan sections 4 and 9); fails_when=persist ignores the entries, keeps a stale note or review row, or leaves a dropped link; why_new=vote PR C2 fills the column and table C1 created empty; seam=reviewed_vote_links.using
    def test_flag_and_drop_reach_the_store_and_follow_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                self.persist(conn, [])
                self.assertEqual(self.rows(conn), {"links": [("T1", "12345", "drucksache_xml", None)], "reviews": [],
                                                   "steps": [("12345", "match")]})
                self.persist(conn, [entry(**FLAG)])
                self.assertEqual(self.rows(conn), {
                    "links": [("T1", "12345", "drucksache_xml", FLAG["note"])],
                    "reviews": [("12345", "20/999", "T1", 1, "TOP 1 Beratung Testgesetz", "flag", FLAG["note"], "2026-11-22")],
                    "steps": [("12345", "match")]})
                self.persist(conn, [entry()])
                self.assertEqual(self.rows(conn), {
                    "links": [],
                    "reviews": [("12345", "20/999", "T1", 1, "TOP 1 Beratung Testgesetz", "drop",
                                 "Die Abstimmung galt dem Antrag unter TOP 2.", "2026-11-22")],
                    "steps": [("12345", "none")]})
                sittings = reviewed.sittings_of_store(conn)
                self.assertEqual(reviewed.problems([entry()], sittings["20/999"]), [])
                self.assertEqual(reviewed.problems([], sittings["20/999"]),
                                 ["20/999 vote 12345 T1 #1: the store holds a reviewed drop, but no acting entry of the file names it"])
                self.persist(conn, [])
                self.assertEqual(self.rows(conn)["reviews"], [])
                self.assertEqual(self.rows(conn)["links"], [("T1", "12345", "drucksache_xml", None)])
            finally:
                conn.close()

    # Value: protects=the store gate names an unreviewed link that rests on a printed number alone, read from the tables persist writes, and none that DIP or a link in the XML proves too; fails_when=sittings_of_store passes no document rows or swaps their columns; why_new=TODOS item 55, only the CSV path of the release was tested; seam=sittings_of_store
    def test_the_store_gate_names_a_link_on_a_printed_number_alone(self) -> None:
        def refusals(*, url: str | None, dip: bool, printed: bool = True) -> list[str]:
            report = fixture_report()
            item = report["agenda_items"][0]
            shared = {derive.canonical_document_number(number) for number in item["votes"][0]["document_numbers"]}
            documents = [doc for doc in item["xml_drucksachen"] if derive.canonical_document_number(doc["dokumentnummer"]) in shared]
            self.assertTrue(documents)
            item["xml_drucksachen"] = [{**doc, "url": url} for doc in documents] if printed else []
            item["api"]["linked_drucksachen"] = [
                {"vorgang_id": "vorgang-1", "dokumentnummer": doc["dokumentnummer"], "herausgeber": "BT", "url": LINK}
                for doc in documents] if dip else []
            with tempfile.TemporaryDirectory() as tmp:
                conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
                try:
                    pulse_store.initialize(conn)
                    with reviewed.using([]), conn:
                        vote_links.attribute_votes(report)
                        pulse_store.persist_report(conn, report)
                    self.assertEqual([row[1] for row in self.rows(conn)["links"]], ["12345"])
                    return reviewed.gate([], reviewed.sittings_of_store(conn))["refusals"]
                finally:
                    conn.close()

        self.assertEqual(refusals(url=None, dip=False),
                         ["20/999 vote 12345 T1 #1: link on a printed Drucksache number alone has no reviewed entry"])
        self.assertEqual(refusals(url=LINK, dip=False), [])
        self.assertEqual(refusals(url=None, dip=True), [])
        self.assertEqual(refusals(url=None, dip=True, printed=False), [], "a link through DIP alone")

    # Value: protects=persist refuses a report placed before a drop entry took effect, so a cached placement cannot outlive the entry (choke point, plan section 7); fails_when=placement_errors ignores the entries; why_new=vote PR C2; seam=reviewed_vote_links.using
    def test_persist_refuses_a_placement_that_ignores_a_drop(self) -> None:
        report = fixture_report()
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                with reviewed.using([entry()]), self.assertRaisesRegex(ValueError, "vote 12345 sits under T1"):
                    pulse_store.persist_report(conn, report)
            finally:
                conn.close()

    # Value: protects=a stale drop stops the persist with the entry named (plan section 9: "a stale drop stops the run"); fails_when=the rebuild skips the entry and writes the rule's link; why_new=vote PR C2; seam=reviewed_vote_links.using
    def test_a_stale_drop_stops_the_rebuild(self) -> None:
        stale = entry(top_id="T2", heading_starts="TOP 2 Fragestunde", page_start=103)
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                with reviewed.using([stale]), self.assertRaisesRegex(
                        reviewed.ReviewedVoteLinksError, r"drop entry 20/999 vote 12345 T2 #1 no longer fits: the rule does not make this link"):
                    self.persist(conn, [stale])
            finally:
                conn.close()


class PageTests(unittest.TestCase):
    def html(self, entries: list[reviewed.Entry]) -> str:
        report = fixture_report()
        with reviewed.using(entries):
            vote_links.attribute_votes(report)
            return _site_store_fixture.dossier(report)

    # Value: protects=the vote panel says a review flagged its TOP as unsure, with the note and the review date (decision 2); fails_when=a flagged link renders like any other; why_new=vote PR C2; seam=reviewed_vote_links.using
    def test_a_flag_shows_its_note_on_the_vote_panel(self) -> None:
        self.assertNotIn("vote-link-review", self.html([]))
        text = self.html([entry(**FLAG)])
        self.assertIn('<p class="vote-state-note vote-link-review">', text)
        self.assertIn("Die Zuordnung zu T1 ist nicht sicher geprüft (Prüfung vom 22.11.2026): "
                      "Der Aufruf nennt die Drucksache nicht.", text)

    # Value: protects=a dropped link is gone from the TOP's panel, the vote moves to the sitting's votes, and its panel says which TOP a review removed and why (decision 2); fails_when=the dropped vote still renders under its TOP or the line is missing; why_new=vote PR C2; seam=reviewed_vote_links.using
    def test_a_drop_moves_the_vote_off_its_top_and_says_so(self) -> None:
        text = self.html([entry()])
        self.assertIn("Ein Abgleich verband diese Abstimmung mit T1; die Prüfung vom 22.11.2026 ergab, dass sie nicht "
                      "dazu gehört: Die Abstimmung galt dem Antrag unter TOP 2.", text)
        self.assertNotIn("Zuordnung zu T1", text)
        report = fixture_report()
        with reviewed.using([entry()]):
            vote_links.attribute_votes(report)
        self.assertEqual(report["agenda_items"][0].get("votes") or [], [])

    # Value: protects=a drop on one of a vote's TOPs says the vote also sat under the dropped one, and each review gets its own line; fails_when=the linked wording is lost or a second review overwrites the first; why_new=fixtures link one TOP, so the linked branch never renders; seam=none; no_claim=the full page (calls the line renderer)
    def test_a_drop_on_a_vote_that_keeps_another_top_says_also(self) -> None:
        from features import votes

        drop, flag = reviewed.Review(entry(), 0), reviewed.Review(entry(**FLAG), 1)
        kept = votes._link_review_html([drop, flag], True, [{"top_id": "T1"}, {"top_id": "T2"}])
        self.assertEqual(kept.count("vote-link-review"), 2)
        self.assertIn("verband diese Abstimmung auch mit T1;", kept)
        self.assertNotIn("auch mit", votes._link_review_html([drop], False, []))
        self.assertEqual(votes._link_review_html([], True, []), "")

    # Value: protects=a drop or flag on a TOP id the sitting repeats names the sub-item, by its ordinal and heading, so a drop on sub-item b does not read as one on 16 a (TODOS item 43); fails_when=the line names the TOP id only, shows an empty pair of quotes for a headingless section, leaves a heading unescaped or names a TOP id that occurs once any differently; why_new=item 43; seam=none; no_claim=the full page (calls the line renderer)
    def test_a_repeated_top_id_names_the_sub_item(self) -> None:
        from features import votes

        items = [{"top_id": "Tagesordnungspunkt 16", "heading": "a) Erste Beratung des Gesetzentwurfs"},
                 {"top_id": "Tagesordnungspunkt 16", "heading": "b) Zweite und dritte Beratung des Entwurfs eines Gesetzes über eine sehr lange Sache"},
                 {"top_id": "Tagesordnungspunkt 16", "heading": ""},
                 {"top_id": "Tagesordnungspunkt 16", "heading": "<b>c)</b> & mehr"},
                 {"top_id": "Tagesordnungspunkt 17", "heading": "Fragestunde"}]

        def line(position: int, **fields: Any) -> str:
            top = items[position]
            entry_ = entry(top_id=top["top_id"], top_occurrence=position + 1, heading_starts=reviewed.heading_start(top["heading"]),
                           page_start=None, **fields)
            return votes._link_review_html([reviewed.Review(entry_, position)], True, items)

        drop = line(1)
        self.assertIn("verband diese Abstimmung auch mit Tagesordnungspunkt 16 (Abschnitt 2 von 4: „b) Zweite und dritte Beratung des Entwurfs eines Gesetzes ü…“);", drop)
        self.assertNotEqual(line(0), drop)
        self.assertIn("(Abschnitt 1 von 4: „a) Erste Beratung des Gesetzentwurfs“)", line(0))
        self.assertIn("Die Zuordnung zu Tagesordnungspunkt 16 (Abschnitt 1 von 4: „a) Erste Beratung des Gesetzentwurfs“) ist nicht sicher geprüft",
                      line(0, **FLAG))
        headingless = line(2)
        self.assertIn("mit Tagesordnungspunkt 16 (Abschnitt 3 von 4);", headingless)
        self.assertNotIn("„“", headingless)
        hostile = line(3)
        self.assertNotIn("<b>", hostile)
        self.assertIn("&lt;b&gt;c)&lt;/b&gt; &amp; mehr", hostile)

    # Value: protects=a repeated TOP id reaches the vote panel through render_html, which hands the report's items to the line; fails_when=the caller omits agenda_items so the panel names the TOP id alone; why_new=item 43; seam=reviewed_vote_links.using
    def test_the_vote_panel_names_a_repeated_top_id_through_render_html(self) -> None:
        report = fixture_report()
        report["agenda_items"][1]["top_id"] = "T1"
        with reviewed.using([entry(**FLAG)]):
            vote_links.attribute_votes(report)
            text = _site_store_fixture.dossier(report)
        self.assertIn("Die Zuordnung zu T1 (Abschnitt 1 von 2: „TOP 1 Beratung Testgesetz“) ist nicht sicher geprüft", text)

    # Value: protects=a plain --offline build places the votes of a report that still waits for its re-parse, though a reviewed drop fits only what the current parse reads; fails_when=the entries are looked up strictly, so the first build after an update stops on 18/42 and 19/154 and tells the operator to delete a right entry; why_new=Greptile found the stop in the ship review of the printed Drucksachen; seam=reviewed_vote_links.using; no_claim=the page (it shows what the store holds, and the store refuses such a report)
    def test_a_report_that_waits_for_its_re_parse_is_placed_without_the_drop_that_does_not_fit_yet(self) -> None:
        early = entry(top_id="T2", heading_starts="TOP 2 Fragestunde", page_start=103)
        report = fixture_report()
        with reviewed.using([early, entry(**FLAG)]):
            with self.assertRaisesRegex(reviewed.ReviewedVoteLinksError, "no longer fits"):
                vote_links.attribute_votes(copy.deepcopy(report))
            report["validation_summary"]["vote_inputs_version"] = vote_links.INPUTS_VERSION - 1  # pregate-literal: INPUTS_VERSION=1 one before the current version, whatever that is
            build.place_cached_votes(report)
        self.assertEqual([vote["id"] for vote in report["agenda_items"][0]["votes"]], ["12345"])

    # Value: protects=a sitting fetched without all its votes (--no-votes, an old sitting beyond the scanned list pages, a failed detail page) is built, though a reviewed entry names a vote it lacks; fails_when=such an entry reads as stale, so fetching 18/42 or 19/154 ends the whole run and tells the operator to delete a right entry, or an incomplete fetch hides an entry that does not fit a vote the report holds; why_new=the ship review found the stop: votes 282 and 666 are the first entries that act; seam=reviewed_vote_links.using; no_claim=a live roll-call list
    def test_an_entry_waits_for_its_vote_only_while_the_votes_are_incomplete(self) -> None:
        def place_and_render(state: str | None, *entries: reviewed.Entry) -> str:
            report = fixture_report()
            if state:
                report.setdefault("acquisition", {}).setdefault("votes", {})["acquisition_state"] = state
            with reviewed.using(entries):
                vote_links.attribute_votes(report)
                self.assertEqual(vote_links.placement_errors(report), [])
                return _site_store_fixture.dossier(report)

        missing, misfit = entry(vote_id="999"), entry(heading_starts="Ein ganz anderer Titel")
        for state in ("not_requested", "partial", "failed"):
            with self.subTest(state):
                self.assertEqual(place_and_render(state, missing, entry(**FLAG)).count("vote-state-note vote-link-review"), 1)
                with self.assertRaisesRegex(reviewed.ReviewedVoteLinksError, "heading starts"):
                    place_and_render(state, misfit)
        for state in ("complete", None):
            with self.subTest(state), self.assertRaisesRegex(reviewed.ReviewedVoteLinksError, "holds no vote 999"):
                place_and_render(state, missing)

    # Value: protects=a dropped link leaves the bill page of the TOP's Vorgang (plan section 9); fails_when=the bill page reads the vote from a placement the drop did not reach; why_new=vote PR C2; seam=reviewed_vote_links.using
    def test_a_drop_removes_the_vote_from_the_bill_page(self) -> None:
        for entries, expected in (([], ["12345"]), ([entry()], [])):
            report = fixture_report()
            with tempfile.TemporaryDirectory() as tmp, reviewed.using(entries):
                path = Path(tmp) / "store.sqlite"
                conn = pulse_store.connect(path)
                pulse_store.persist_report(conn, vote_links.attribute_votes(report))
                conn.close()
                votes = build.read_law_votes(path)
            [bill] = build.collect_bill_pages([{"report": copy.deepcopy(report), "page_path": Path("p.html")}], votes=votes)
            # Without a Vorgang cache the store knows the vote's TOP, not its Vorgang.
            self.assertEqual([vote["id"] for vote in bill["other_votes"]], expected)


class OnlineFetchTests(unittest.TestCase):
    """The online fetch places the votes it listed this run; cached votes come
    back only later, so an entry whose vote the scan did not list must wait."""

    # Value: protects=an acting entry does not abort an online refresh whose vote scan is skipped or failed (cached votes are carried forward after enrich_with_api); fails_when=enrich_with_api checks the entries against this run's listed votes only; why_new=Codex found the abort in the C2 ship review; seam=none; no_claim=a live roll-call list (scan skipped)
    def test_a_skipped_vote_scan_does_not_read_as_a_stale_entry(self) -> None:
        import contextlib
        import io

        import validate_dip_protocol as dip

        class NoRecords:
            def list_all(self, path, params):
                return []

        protocol = {"id": "fixture-21-43", "dokumentnummer": "21/43", "datum": "2025-12-10"}
        parsed = dip.parse_protocol_xml((FIXTURES / "offline-v5" / "plenarprotokoll-21-43.xml").read_text(encoding="utf-8"))

        def enrich() -> dict[str, Any]:
            with contextlib.redirect_stderr(io.StringIO()):
                return dip.enrich_with_api(NoRecords(), protocol, copy.deepcopy(parsed), person_limit=0, vote_scan_pages=0)

        first = enrich()["agenda_items"][0]
        drop = entry(protocol="21/43", vote_id="999", top_id=first["top_id"], heading_starts=reviewed.heading_start(first["heading"]),
                     page_start=reviewed.page_of(first["page_range"]["start"]))
        with reviewed.using([drop]):
            self.assertIn(first["top_id"], [item["top_id"] for item in enrich()["agenda_items"]])
            with self.assertRaisesRegex(reviewed.ReviewedVoteLinksError, "holds no vote 999"):
                vote_links.apply_reviews("21/43", [first], {})

    # Value: protects=an acting entry whose vote this run's roll-call list names, but whose TOP or heading the sitting lacks, still stops the refresh, and one that fits takes the link away; fails_when=listed_only drops every entry, so a stale entry passes once a scan lists its vote, or a dropped vote still counts as matched; why_new=OnlineFetchTests covered only a skipped scan, where no vote is listed (TODOS item 49); seam=dip.fetch_roll_call_vote_candidates patched; no_claim=a live roll-call list
    def test_a_listed_vote_with_a_stale_entry_stops_the_online_fetch(self) -> None:
        import contextlib
        import io
        from unittest import mock

        import validate_dip_protocol as dip

        class NoRecords:
            def list_all(self, path, params):
                return []

        protocol = {"id": "fixture-21-43", "dokumentnummer": "21/43", "datum": "2025-12-10"}
        parsed = dip.parse_protocol_xml((FIXTURES / "offline-v5" / "plenarprotokoll-21-43.xml").read_text(encoding="utf-8"))
        first = parsed["agenda_items"][0]
        listed = dip.RollCallCandidateFetch([{"id": "999", "title": first["heading"], "document_numbers": []}], True, 1, False,
                                            scan_end="list_end")

        def enrich() -> dict[str, Any]:
            with contextlib.redirect_stderr(io.StringIO()), \
                    mock.patch.object(dip, "fetch_roll_call_vote_candidates", return_value=listed), \
                    mock.patch.object(dip, "fetch_roll_call_vote_detail", side_effect=dip.DipError("offline in this test")):
                return dip.enrich_with_api(NoRecords(), protocol, copy.deepcopy(parsed), person_limit=0, vote_scan_pages=1)

        page_start = reviewed.page_of(first["page_range"]["start"])
        stale = {
            "a TOP the sitting lacks": entry(protocol="21/43", vote_id="999", top_id="Tagesordnungspunkt 404", heading_starts="",
                                             page_start=None),
            "a heading the sitting lacks": entry(protocol="21/43", vote_id="999", top_id=first["top_id"],
                                                 heading_starts="Ein ganz anderer Titel", page_start=page_start),
        }
        for name, drop in stale.items():
            with self.subTest(name), reviewed.using([drop]):
                with self.assertRaisesRegex(reviewed.ReviewedVoteLinksError, "no longer fits"):
                    enrich()
        # An entry that fits takes the vote's only link away, and the report then counts the vote as unmatched.
        fitting = entry(protocol="21/43", vote_id="999", top_id=first["top_id"],
                        heading_starts=reviewed.heading_start(first["heading"]), page_start=page_start)
        for entries, unmatched in (([], []), ([fitting], ["999"])):
            with self.subTest(entries=len(entries)), reviewed.using(entries):
                self.assertEqual(enrich()["api_records"]["unmatched_roll_call_vote_ids"], unmatched)


if __name__ == "__main__":
    unittest.main()
