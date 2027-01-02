"""What a Dossier shows, as the store keeps it (A4 slice 5): the layout of a heading,
the warnings of the evaluation and why an item prints a <rede> but counts none."""
from __future__ import annotations

import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import data_export
import persist_store as pulse_store
import _site_store_fixture as store_fixture
import build_site
import speech_kinds

HEADING = [
    {"klasse": "T_NaS", "text": "\ta)\tErste Beratung des Entwurfs eines Gesetzes"},
    {"klasse": "T_fett", "text": "\t\tEntwurf eines Waldgesetzes"},
    {"klasse": "T_Drs", "text": "\t\tDrucksache 21/7"},
]


def report(**item: Any) -> dict[str, Any]:
    return {"protocol": {"id": "77", "dokumentnummer": "21/2", "datum": "2025-05-14", "titel": "Protokoll der 2. Sitzung"},
            "warnings": ["Zwei Punkte fehlen.", "Eine Abstimmung passt nicht."],
            "agenda_items": [{"index": 1, "top_id": "Tagesordnungspunkt 1", "heading": "Wald", **item},
                             {"index": 2, "top_id": "Tagesordnungspunkt 2", "heading": "Wiese"}]}


class DossierStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.conn = pulse_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(self.conn.close)

    def rows(self, sql: str) -> list[tuple]:
        return [tuple(row) for row in self.conn.execute(sql)]

    # Value: protects=the store keeps the heading as printed, paragraph by paragraph with its tabs, which the layout of a TOP title
    #   reads as columns; fails_when=whitespace is collapsed, the order is lost or a repersist doubles the rows;
    #   why_new=agenda_items.heading joins the paragraphs to one line; seam=persist_report
    def test_the_paragraphs_of_a_heading_are_stored_as_printed(self) -> None:
        for _ in range(2):
            pulse_store.persist_report(self.conn, report(heading_paragraphs=HEADING))
        self.assertEqual(
            self.rows("SELECT ai.item_index, h.rank, h.print_class, h.text FROM agenda_item_heading_paragraphs h "
                      "JOIN agenda_items ai ON ai.id = h.agenda_item_id ORDER BY 1, 2"),
            [(1, rank, line["klasse"], line["text"]) for rank, line in enumerate(HEADING, start=1)])

    # Value: protects=the notes of the evaluation under a Dossier's head come from the store, in their order, and one that no longer
    #   holds is gone; fails_when=they stay in the report or an old one survives a repersist; why_new=only the cached reports held them; seam=persist_report
    def test_the_warnings_of_a_sitting_are_replaced_as_a_whole(self) -> None:
        pulse_store.persist_report(self.conn, report())
        self.assertEqual(self.rows("SELECT protocol_id, rank, text FROM protocol_warnings ORDER BY rank"),
                         [("77", 1, "Zwei Punkte fehlen."), ("77", 2, "Eine Abstimmung passt nicht.")])
        pulse_store.persist_report(self.conn, {**report(), "warnings": ["Eine Abstimmung passt nicht."]})
        self.assertEqual(self.rows("SELECT rank, text FROM protocol_warnings"), [(1, "Eine Abstimmung passt nicht.")])
        pulse_store.persist_report(self.conn, {**report(), "warnings": None})
        self.assertEqual(self.rows("SELECT rank, text FROM protocol_warnings"), [])

    # Value: protects=a Rede whose speaker the Protokoll does not name has no name in the store, as the codebook says; fails_when=an
    #   empty or made-up name is stored, or the sitting is refused; why_new=every stored Rede of today has a name; seam=persist_report
    def test_a_rede_without_a_printed_speaker_has_no_name(self) -> None:
        speech = {"rede_id": "ID210200100", "sequence": 1, "speaker": {"display_name": " ", "role": " "}, "text": "Hallo",
                  "paragraphs": ["Hallo"], "paragraph_count": 1, "char_count": 5}
        pulse_store.persist_report(self.conn, report(xml_speakers=[speech]))
        self.assertEqual(self.rows("SELECT speaker_name, speaker_role FROM speeches"), [(None, None)])

    # Value: protects=an item whose <rede> elements are steps of a procedure (ADR 0004) says so instead of "Keine Reden im XML";
    #   fails_when=the store does not tell the two apart; why_new=only the parser's diagnostics in the report knew it; seam=persist_report
    def test_an_item_of_procedural_steps_is_marked(self) -> None:
        self.assertTrue(speech_kinds.has_procedural_rede({"xml_turn_diagnostics": [{"evidence": "procedural (reviewed): Eid"}]}))
        pulse_store.persist_report(self.conn, report(xml_turn_diagnostics=[{"evidence": "procedural (reviewed): Eid"}]))
        self.assertEqual(self.rows("SELECT item_index, has_procedural_rede FROM agenda_items ORDER BY 1"), [(1, 1), (2, 0)])
        self.assertTrue(speech_kinds.has_procedural_rede({"xml_turn_diagnostics": [{"evidence": "Sitzungsleitung (reviewed): Aufruf"}]}))
        for evidence in ("same asker, same exchange", "Sitzungsleitung: Präsidentin", "election acceptance: Nehmen Sie an?", None):
            with self.subTest(evidence):
                self.assertFalse(speech_kinds.has_procedural_rede({"xml_turn_diagnostics": [{"evidence": evidence}]}))

    # Value: protects=a reader of the release can tell a position DIP's pages put under an item from one placed by the Drucksache it prints,
    #   which votes, Politikfelder and the radar's names pass over; fails_when=both read alike, as 5,252 links did;
    #   why_new=only the cached reports held the mark; seam=persist_report
    def test_a_position_placed_by_its_paper_is_marked(self) -> None:
        positions = [{"id": "p1", "vorgang_id": "v1", "titel": "Waldgesetz", "vorgangstyp": "Gesetzgebung"},
                     {"id": "p2", "vorgang_id": "v2", "titel": "Wiesengesetz", "vorgangstyp": "Gesetzgebung", "by_paper": True}]
        pulse_store.persist_report(self.conn, report(api={"positions": positions}))
        self.assertEqual(self.rows("SELECT proceeding_position_id, placed_by_paper FROM agenda_item_positions ORDER BY rank"), [("p1", 0), ("p2", 1)])

    # Value: protects=the release says that the project, not DIP, placed a position by its paper; fails_when=the column falls
    #   through to the tag "dip", as at first; why_new=the licence layer allows both tags, so no check of the export saw it; seam=column_source
    def test_the_mark_of_a_position_placed_by_its_paper_is_the_projects_own(self) -> None:
        self.assertEqual(data_export.column_source("agenda_item_positions", "placed_by_paper"), "derived")

    # Value: protects=the note of a cut sitting names the place its file ends at, with the quadrant and DIP as its source where the
    #   table of contents gives none; fails_when=the page goes back to the last Rede's row, which has no quadrant for a Beitrag
    #   (19/55) and never says who gave the page (20/210); why_new=xml_last_rede_id only; seam=persist_report
    def test_the_place_a_cut_file_ends_at_is_stored(self) -> None:
        cut = {"announced": "2018-10-23", "last_rede_id": "ID195515200", "page": 6038, "quadrant": "A", "place_from": "dip",
               "unplaced_reden": 0, "entries": []}
        place = "SELECT xml_cut_page, xml_cut_page_quadrant, xml_cut_place_from FROM protocols"
        pulse_store.persist_report(self.conn, {**report(), "validation_summary": {"protocol_cut": cut}})
        self.assertEqual(self.rows(place), [(6038, "A", "dip")])
        printed = {**cut, "page": 27114, "quadrant": "D", "place_from": "inhaltsverzeichnis"}
        pulse_store.persist_report(self.conn, {**report(), "validation_summary": {"protocol_cut": printed}})
        self.assertEqual(self.rows(place), [(27114, "D", "inhaltsverzeichnis")])
        pulse_store.persist_report(self.conn, {**report(), "validation_summary": {"protocol_cut": {**cut, "page": None, "quadrant": None}}})
        self.assertEqual(self.rows(place), [(None, None, None)])
        pulse_store.persist_report(self.conn, report())
        self.assertEqual(self.rows(place), [(None, None, None)])

    # Value: protects=a store without these tables and the mark is refused with the repersist instruction; fails_when=initialize adds
    #   them empty and every Dossier loses its title layout and its notes; why_new=schema 27; seam=require_current_schema
    def test_an_older_store_is_refused(self) -> None:
        for change in ("DROP TABLE protocol_warnings", "DROP TABLE agenda_item_heading_paragraphs",
                       "ALTER TABLE agenda_items DROP COLUMN has_procedural_rede", "ALTER TABLE protocols DROP COLUMN xml_cut_page",
                       "ALTER TABLE agenda_item_positions DROP COLUMN placed_by_paper"):
            with self.subTest(change), tempfile.TemporaryDirectory() as tmp:
                conn = pulse_store.connect(Path(tmp) / "store.sqlite")
                pulse_store.initialize(conn)
                conn.execute(change)
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                    pulse_store.require_current_schema(conn)
                conn.close()


class DossierFromStoreTests(unittest.TestCase):
    """The page is written from the store: a cached report that says something else changes nothing."""

    def page(self, sitting: dict[str, Any], cached: dict[str, Any] | None = None, **options: Any) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            [entry] = store_fixture.persistable([{"report": sitting}])
            path = store_fixture.build_site_store(Path(tmp) / "site", [entry])
            [stored] = build_site.StoredDossiers(path).values()
        return build_site.dossier_page.page(stored, cached=cached, **options)

    # Value: protects=what a Dossier shows is what the release holds: labels, laid-out heading, Drucksachen, notes, Reden with
    #   printed name and office, Beiträge; fails_when=a part of the page reads the cached report again or the reader drops a field;
    #   why_new=the page read the report; seam=dossier.page
    def test_the_page_needs_no_cached_report(self) -> None:
        speaker = {"display_name": "Dr. Eva Waldmann", "first_name": "Eva", "last_name": "Waldmann", "xml_redner_id": "11009999",
                   "role": "Bundesministerin für Wald"}
        rede = {"rede_id": "ID1", "sequence": 1, "speaker": speaker, "source_page": {"page": 12, "quadrant": "B"}, "char_count": 21, "paragraph_count": 2,
                "paragraphs": ["Der Wald steht.", "Danke."], "text": "Der Wald steht.\nDanke."}
        frage = {"kind": "zwischenfrage", "rede_id": "nested:ID1:1", "parent_rede_id": "ID1", "sequence": 1, "char_count": 9,
                 "speaker": {"display_name": "Otto Wiese", "fraktion": "SPD"}, "source_page": {"page": 12}, "paragraphs": ["Wie lange?"], "text": "Wie lange?"}
        html = self.page(report(xml_speakers=[rede], xml_speech_count=1, xml_contributions=[frage], heading_paragraphs=HEADING,
                                page_range={"start": {"page": 12, "quadrant": "A"}, "end": {"page": 13, "quadrant": "C"}},
                                xml_drucksachen=[{"dokumentnummer": "21/7", "url": "https://dserver.bundestag.de/btd/21/000/2100007.pdf"}]))
        for shown in ("Tagesordnungspunkt 1 · S. 12 A bis 13 C", "Zwei Punkte fehlen. Eine Abstimmung passt nicht.", "Dr. Eva Waldmann",
                      "Bundesministerin für Wald · S. 12 B", "<p>Der Wald steht.</p><p>Danke.</p>", "Bundesregierung 1", "Otto Wiese",
                      ">Enthaltende Rede</a>", '2100007.pdf">21/7</a>'):
            with self.subTest(shown):
                self.assertIn(shown, html)

    # Value: protects=an item without a place in the table of contents says "keine Seitenangabe"; fails_when=the empty columns read as a
    #   page and it prints "None" (585 Dossiers of the baseline have such an item); why_new=the reader builds the range; seam=dossier.page
    def test_an_item_without_a_page_says_so(self) -> None:
        html = self.page(report())
        self.assertIn("Tagesordnungspunkt 2 · keine Seitenangabe", html)
        self.assertNotIn("None", html)

    # Value: protects=a Rede whose Inhaltsverzeichnis entry prints no page shows no page; fails_when=the empty column reads as a page and the card
    #   says "Seite None"; why_new=the reader builds source_page, where the report had none; seam=dossier.page
    def test_a_rede_without_a_page_names_none(self) -> None:
        rede = {"rede_id": "ID1", "sequence": 1, "speaker": {"display_name": "Otto Wiese", "fraktion": "SPD"}, "char_count": 5, "paragraph_count": 1,
                "paragraphs": ["Hallo"], "text": "Hallo", "source_page": None}
        html = self.page(report(xml_speakers=[rede]))
        self.assertIn('id="speech-1-ID1"', html)
        self.assertNotIn("None", html)

    # Value: protects=the figures, page references, Drucksachen and reasons a card or row prints are the stored ones, in their order;
    #   fails_when=the reader drops or swaps one: text read as removed on request that is only withheld, the Drucksachen of DIP before those
    #   of the Protokoll; why_new=the land review of 2027-01-01 changed each of them and no test failed; seam=dossier.page
    def test_figures_reasons_and_the_order_of_the_drucksachen_come_from_the_store(self) -> None:
        def rede(number: int, chars: int) -> dict[str, Any]:
            return {"rede_id": f"ID{number}", "sequence": 1, "speaker": {"display_name": "Otto Wiese", "fraktion": "SPD"}, "paragraph_count": 1,
                    "char_count": chars, "paragraphs": ["Hallo"], "text": "Hallo", "source_page": {"page": 12, "quadrant": "B"}}
        frage = {"kind": "kurzintervention", "rede_id": "K1", "parent_rede_id": "ID1", "sequence": 1, "char_count": 4, "source_page": {"page": 13},
                 "speaker": {"display_name": "Ada Acker", "fraktion": "SPD"}, "paragraphs": ["Kurz"], "text": "Kurz"}
        withheld = {"rede_id": "W1", "sequence": 2, "reason": "reviewed", "reason_detail": "test", "would_be": "beitrag", "source_page": None,
                    "speaker": {"display_name": "Ida Igel", "fraktion": "SPD"}, "char_count": 5, "word_count": 1, "nested_word_count": 2, "text": "Text.",
                    "nested_turns": [{"marker": 2, "would_be": "speech", "speaker": {"display_name": "Uwe Uhu", "fraktion": "SPD"},
                                      "char_count": 9, "word_count": 2, "text": "Zwei Wort"}]}
        sitting = report(xml_speakers=[rede(1, 30)], xml_speech_count=1, xml_contributions=[frage], xml_withheld=[withheld],
                         xml_drucksachen=[{"dokumentnummer": "21/9"}, {"dokumentnummer": "21/8"}],
                         api={"linked_drucksachen": [{"dokumentnummer": "21/5"}, {"dokumentnummer": "21/3"}]})
        sitting["protocol"]["pdf_url"] = "https://dserver.bundestag.de/btp/21/21002.pdf"
        sitting["agenda_items"][1].update(xml_speakers=[rede(2, 10)], xml_speech_count=1)
        html = self.page(sitting)
        self.assertEqual(re.findall(r"Zeichen, (\d+ %) des Redetextes", html), ["75 %", "25 %"])
        self.assertIn(">Originalprotokoll · S. 13</a>", html)
        papers = [html.index(f"21/{number}</") for number in (9, 8, 5, 3)]
        self.assertEqual(papers, sorted(papers))
        self.assertIn("Ida Igel (SPD): auf der geprüften Liste", html)
        self.assertIn("1 Einheit und 1 ganze Rede darin", html)
        self.assertIn("Uwe Uhu (SPD): ganze Rede in dieser Einheit", html)

    # Value: protects=a Dossier shows its own sitting only: its Reden, its notes, and the Beiträge and withheld Beiträge no Tagesordnungspunkt holds;
    #   fails_when=a query of the reader loses its sitting, or what stands outside every item is dropped; why_new=every other test persists one
    #   sitting alone, so a missing filter showed nowhere; seam=StoredDossiers
    def test_a_sitting_shows_nothing_of_another_one(self) -> None:
        def sitting(number: int, name: str) -> dict[str, Any]:
            speaker = {"display_name": name, "fraktion": "SPD"}
            rede = {"rede_id": f"ID{number}", "sequence": 1, "speaker": speaker, "char_count": 5, "paragraph_count": 1,
                    "paragraphs": [f"Rede {name}"], "text": f"Rede {name}", "source_page": {"page": 12}}
            beitrag = {"kind": "zu_protokoll", "rede_id": f"Z{number}", "sequence": 1, "speaker": speaker, "char_count": 5,
                       "paragraphs": [f"Beitrag {name}"], "text": f"Beitrag {name}", "source_page": {"page": 13}}
            return {**report(xml_speakers=[rede], xml_speech_count=1), "warnings": [f"Hinweis {name}"], "xml_contributions": [beitrag],
                    "protocol": {"id": str(number), "dokumentnummer": f"21/{number}", "datum": "2025-05-14", "titel": f"Protokoll der {number}. Sitzung"}}
        with tempfile.TemporaryDirectory() as tmp:
            path = store_fixture.build_site_store(
                Path(tmp) / "site", store_fixture.persistable([{"report": sitting(2, "Ada Acker")}, {"report": sitting(3, "Uwe Uhu")}]))
            stored = build_site.StoredDossiers(path)
            self.assertEqual((len(stored), sorted(stored)), (2, ["2", "3"]))
            pages = {number: build_site.dossier_page.page(stored[number]) for number in stored}
            with self.assertRaisesRegex(LookupError, "no sitting 4"):
                stored["4"]
        for number, own, other in (("2", "Ada Acker", "Uwe Uhu"), ("3", "Uwe Uhu", "Ada Acker")):
            with self.subTest(number):
                for shown in (f"Rede {own}", f"Beitrag {own}", f"Hinweis {own}"):
                    self.assertIn(shown, pages[number])
                self.assertNotIn(other, pages[number])

    # Value: protects=the two things only the cached report holds still reach the page: a KI-Zusammenfassung, on its Tagesordnungspunkt and in the
    #   list of the sitting, and the raw records of the development view; fails_when=page() hands the components the stored item, which has
    #   neither; why_new=the other tests call the components directly with an item of their own; seam=dossier.page
    def test_summaries_and_raw_records_come_from_the_cached_report(self) -> None:
        rede = {"rede_id": "ID1", "sequence": 1, "speaker": {"display_name": "Otto Wiese", "fraktion": "SPD"}, "char_count": 5, "paragraph_count": 1,
                "paragraphs": ["Hallo"], "text": "Hallo", "source_page": {"page": 12}}
        sitting = report(xml_speakers=[rede], xml_speech_count=1)
        raw = report(xml_speakers=[rede], xml_speech_count=1, api={"activities_count": 41},
                     llm_summary={"text": "Kurz gefasst.", "source_chunks": [{"id": "C1", "rede_id": "ID1"}]})
        raw["sampled_people"] = [{"nachname": "Stichprobe"}]
        html = self.page(sitting, cached=raw)
        self.assertEqual(html.count("<p>Kurz gefasst.</p>"), 2)
        self.assertNotIn("Kurz gefasst.", self.page(sitting))
        self.assertNotIn("41 Aktivitäten", html)
        development = self.page(sitting, cached=raw, include_dev_view=True)
        self.assertIn("41 Aktivitäten", development)
        self.assertIn("Stichprobe", development)

    # Value: protects=a speaker whose person has a profile on abgeordnetenwatch.de gets the link to it; fails_when=the reader does not look up the
    #   person's profile; why_new=the link came from the report, and no Rede of today has a person with a profile; seam=dossier.page
    def test_the_profile_link_of_a_speaker_comes_from_the_person(self) -> None:
        url = "https://www.abgeordnetenwatch.de/profile/otto-wiese"
        speaker = {"display_name": "Otto Wiese", "first_name": "Otto", "last_name": "Wiese", "fraktion": "SPD", "xml_redner_id": "11009998",
                   "abgeordnetenwatch": {"id": 7, "match": "ext_id", "url": url}}
        rede = {"rede_id": "ID1", "sequence": 1, "speaker": speaker, "char_count": 5, "paragraph_count": 1, "paragraphs": ["Hallo"], "text": "Hallo"}
        self.assertIn(f'href="{url}"', self.page(report(xml_speakers=[rede])))

    # Value: protects=the head of the page, the parts of a heading and the withheld texts stand as the store has them: title, dates,
    #   parts and units in the printed order, a paper of the Bundesrat under its issuer, and a Rede whose Protokoll names no Fraktion under the
    #   group of its person; fails_when=the reader drops or reorders one, or the page works the group out anew; why_new=each was changed for a
    #   moment when the PR was opened and no test near the reader failed; seam=dossier.page
    def test_the_head_the_heading_and_the_groups_come_from_the_store(self) -> None:
        def rede(number: int, **speaker: Any) -> dict[str, Any]:
            return {"rede_id": f"ID{number}", "sequence": number, "char_count": 5, "paragraph_count": 1, "paragraphs": ["Hallo"], "text": "Hallo",
                    "speaker": {"display_name": "Otto Wiese", "first_name": "Otto", "last_name": "Wiese", "xml_redner_id": "11009998", **speaker}}
        def withheld(number: int, name: str) -> dict[str, Any]:
            return {"rede_id": f"W{number}", "sequence": number, "reason": "reviewed", "reason_detail": "test", "would_be": "beitrag", "text": "Text.",
                    "speaker": {"display_name": name, "fraktion": "SPD"}, "char_count": 5, "word_count": 1, "nested_word_count": 0, "nested_turns": []}
        printed = [{"klasse": "T_fett", "text": "a)\tBeratung des Antrags Waldschutz"},
                   {"klasse": "T_fett", "text": "b)\tBeratung des Antrags Wiesenschutz"}]
        sitting = report(heading=" ".join(part["text"].replace("\t", " ") for part in printed), heading_paragraphs=printed, xml_speakers=[rede(1, fraktion="SPD"), rede(2)], xml_speech_count=2,
                         xml_withheld=[withheld(3, "Ida Igel"), withheld(4, "Uwe Uhu")],
                         api={"linked_drucksachen": [{"dokumentnummer": "12/25", "herausgeber": "BR"}]})
        sitting["protocol"]["verteildatum"] = "2025-05-15"
        html = self.page(sitting)
        for shown in ("<h1>Protokoll der 2. Sitzung</h1>", "Sitzung vom 14.05.2025 · verteilt am 15.05.2025", ">BR-Drs. 12/25</", "SPD 2"):
            with self.subTest(shown):
                self.assertIn(shown, html)
        self.assertNotIn("Unbekannt", html)
        self.assertRegex(html, r'<p class="top-subject">Beratung des Antrags Waldschutz</p>.*Beratung des Antrags Wiesenschutz</p>')
        self.assertLess(html.index("Ida Igel"), html.index("Uwe Uhu"))

    # Value: protects=a stale or edited cached report cannot put a figure or a name on the page the release does not hold;
    #   fails_when=page() takes its items from ``cached``; why_new=the cached report still comes along for the KI-Zusammenfassungen; seam=dossier.page
    def test_a_cached_report_that_differs_changes_nothing(self) -> None:
        other = report(xml_speakers=[{"rede_id": "ID9", "sequence": 1, "speaker": {"display_name": "Falsch"}, "char_count": 5, "paragraphs": ["Falsch"]}])
        self.assertEqual(self.page(report(), cached=other), self.page(report()))


if __name__ == "__main__":
    unittest.main()
