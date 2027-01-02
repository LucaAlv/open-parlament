"""The week figures of puls.html come from the store, and a published query gives the same ones."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _site_store_fixture as store_fixture
import data_recipes
import persist_store as pulse_store
import render_html
import speech_kinds
import stored_report

DEBATE = "Beratung des Antrags: Wald"


def rede(number: int, text: str) -> dict[str, Any]:
    return {"rede_id": f"ID{number}", "sequence": number, "speaker": {"display_name": f"Person {number}", "fraktion": "SPD"},
            "paragraphs": [text], "paragraph_count": 1, "text": text, "char_count": len(text)}


def item(index: int, top_id: str, heading: str, *reden: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"index": index, "top_id": top_id, "heading": heading, "xml_speakers": list(reden), **more}


def sitting(number: str, day: str, *items: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"protocol": {"id": number.replace("/", "0"), "dokumentnummer": number, "datum": day}, "agenda_items": list(items), **more}


class WeekFigureTests(unittest.TestCase):
    def store(self, *reports: dict[str, Any]) -> sqlite3.Connection:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = pulse_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        for entry in store_fixture.persistable([{"report": report} for report in reports]):
            pulse_store.persist_report(conn, entry["report"])
        return conn

    # Value: protects=a reader who runs the published query gets the Reden, Tagesordnungspunkte and characters puls.html shows for a week;
    #   fails_when=a resumed item counts twice, a week at the turn of the year lands in the wrong year, or an item or a Sitzung without a Rede is left out;
    #   why_new=no query stated the week figures; seam=RECIPES r19 against week_stats over stored_report.sittings
    def test_the_published_query_gives_the_week_figures_of_puls(self) -> None:
        conn = self.store(
            sitting("20/99", "2024-12-30", item(1, "Tagesordnungspunkt 1", DEBATE, rede(1, "abc"))),
            sitting("20/100", "2025-01-02", item(1, "Tagesordnungspunkt 1", DEBATE, rede(2, "abcd"), rede(3, "ab")),
                    item(2, "Tagesordnungspunkt 2", "Fragestunde"),
                    item(3, "Tagesordnungspunkt 1", DEBATE, rede(4, "a"))),
            sitting("20/101", "2027-01-03", item(1, "Tagesordnungspunkt 1", DEBATE, rede(5, "abcde"))),
            sitting("20/102", "2027-02-03", item(1, "Tagesordnungspunkt 1", DEBATE)),  # no Rede, as 18/223
        )
        cursor = conn.cursor()
        cursor.row_factory = sqlite3.Row
        rows = [dict(row) for row in cursor.execute(data_recipes.RECIPES_BY_ID["r19-sitzungswochen"]["sql"])]
        self.assertEqual([tuple(row.values()) for row in rows], [
            (20, "2027", 5, "20/102", "20/102", 1, 0, 1, 0),
            # 3 January 2027 is the Sunday of week 53 of 2026; 30 December 2024 is the Monday of week 1 of 2025.
            (20, "2026", 53, "20/101", "20/101", 1, 1, 1, 5),
            (20, "2025", 1, "20/99", "20/100", 2, 4, 3, 10),
        ])
        weeks = render_html.group_entries_by_week([{"report": report} for report in stored_report.sittings(conn)])
        shown = {week: render_html.week_stats(week, entries) for week, entries in weeks.items()}
        self.assertEqual({(int(row["jahr"]), int(row["kalenderwoche"])): (row["sitzungen"], row["reden"], row["tagesordnungspunkte"], row["zeichen"]) for row in rows},
                         {week: (stats["sitting_count"], stats["speech_count"], stats["top_count"], stats["total_chars"]) for week, stats in shown.items()})

    # Value: protects=a week of two Wahlperioden is two rows that add up to what puls.html shows, and a Sitzung without a date is in no week;
    #   fails_when=the query groups by week alone, or a row without year and week appears; why_new=no stored week is of this kind, so the
    #   comparison with the reference store cannot show it; seam=RECIPES r19 against week_stats
    def test_the_query_splits_a_week_by_wahlperiode_and_leaves_out_an_undated_sitting(self) -> None:
        conn = self.store(
            sitting("20/214", "2025-03-25", item(1, "Tagesordnungspunkt 1", DEBATE, rede(1, "abc"))),
            sitting("21/1", "2025-03-27", item(1, "Tagesordnungspunkt 1", DEBATE, rede(2, "abcd"), rede(3, "ab"))),
            sitting("21/2", None, item(1, "Tagesordnungspunkt 1", DEBATE, rede(4, "a"))),
        )
        rows = conn.execute(data_recipes.RECIPES_BY_ID["r19-sitzungswochen"]["sql"]).fetchall()
        self.assertEqual([tuple(row) for row in rows], [(21, "2025", 13, "21/1", "21/1", 1, 2, 1, 6), (20, "2025", 13, "20/214", "20/214", 1, 1, 1, 3)])
        weeks = render_html.group_entries_by_week([{"report": report} for report in stored_report.sittings(conn)])
        self.assertEqual(list(weeks), [(2025, 13)])
        stats = render_html.week_stats((2025, 13), weeks[2025, 13])
        self.assertEqual((stats["sitting_count"], stats["speech_count"], stats["top_count"], stats["total_chars"]), (2, 3, 2, 9))

    # Value: protects=Puls reads every sitting without loading the wording of 61,787 Reden; fails_when=sittings brings the paragraphs
    #   or leaves out a figure; why_new=the Dossier reads one sitting with its wording; seam=stored_report.sittings
    def test_all_sittings_come_by_date_and_without_their_wording(self) -> None:
        conn = self.store(sitting("20/100", "2025-01-02", item(1, "Tagesordnungspunkt 1", DEBATE, rede(2, "abcd"))),
                          sitting("20/99", "2024-12-30", item(1, "Tagesordnungspunkt 1", DEBATE, rede(1, "abc"))))
        sittings = stored_report.sittings(conn)
        self.assertEqual([entry["protocol"]["dokumentnummer"] for entry in sittings], ["20/99", "20/100"])
        [spoken] = sittings[1]["agenda_items"][0]["xml_speakers"]
        self.assertNotIn("paragraphs", spoken)
        self.assertEqual((spoken["char_count"], spoken["group"]), (4, "SPD"))
        self.assertIn("paragraphs", stored_report.sitting(conn, sittings[1]["protocol"]["id"])["agenda_items"][0]["xml_speakers"][0])

    # Value: protects=the links at the top of puls.html name two Sitzungen of one day in the order they took place (18/223, 18/224);
    #   fails_when=sittings of one day come as they were written, newest first; why_new=the one change on the 278 week pages; seam=stored_report.sittings
    def test_two_sittings_of_one_day_come_in_their_order(self) -> None:
        conn = self.store(sitting("18/224", "2017-03-22", item(1, "Tagesordnungspunkt 1", DEBATE)),
                          sitting("18/223", "2017-03-22", item(1, "Tagesordnungspunkt 1", DEBATE)))
        self.assertEqual([entry["protocol"]["dokumentnummer"] for entry in stored_report.sittings(conn)], ["18/223", "18/224"])

    # Value: protects=what the radar names an item after and traces as "Fortgesetzt": the DIP positions of the item, the mark of those a
    #   printed Drucksache placed, and the place and decided papers of every position of the sitting; fails_when=one of them is lost on the
    #   way through the store; why_new=Puls read them from the cached reports; seam=stored_report.sitting
    def test_the_positions_of_an_item_and_of_the_sitting_come_from_the_store(self) -> None:
        def position(key: str, **more: Any) -> dict[str, Any]:
            return {"id": f"p{key}", "vorgang_id": f"v{key}", "titel": f"Gesetz {key}", "vorgangstyp": "Gesetzgebung", "vorgangsposition": "2. Beratung",
                    "mitberaten": [{"id": "v9", "titel": "Antrag 9", "vorgangstyp": "Antrag"}], **more}

        raw = {**position("1"), "fundstelle": {"seite": "12", "anfangsseite": 12}, "beschlussfassung": [{"beschlusstenor": "Annahme", "dokumentnummer": "20/7"}]}
        conn = self.store(sitting("20/99", "2024-12-30", item(
            1, "Tagesordnungspunkt 1", DEBATE, rede(1, "abc"),
            api={"positions": [{**position("2"), "by_paper": True}, {**position("1"), "source": {"seite": "12", "anfangsseite": 12}}], "raw": {"positions": [raw]}})))
        [stored] = stored_report.sittings(conn)
        positions = stored["agenda_items"][0]["api"]["positions"]
        self.assertEqual([(p["vorgang_id"], p["titel"], p["vorgangstyp"], p["vorgangsposition"], p["by_paper"], [twin["id"] for twin in p["mitberaten"]]) for p in positions],
                         [("v2", "Gesetz 2", "Gesetzgebung", "2. Beratung", True, ["v9"]), ("v1", "Gesetz 1", "Gesetzgebung", "2. Beratung", False, ["v9"])])
        [first] = [p for p in stored["api_records"]["vorgangspositionen"] if p["id"] == "p1"]
        self.assertEqual((str(first["fundstelle"]["anfangsseite"]), [d["dokumentnummer"] for d in first["beschlussfassung"]], [twin["id"] for twin in first["mitberaten"]]),
                         ("12", ["20/7"], ["v9"]))

    # Value: protects=a DIP position on the cut's own page is shown to lie after the cut; fails_when=the store hands on its page without the
    #   quarter, so "Fortgesetzt" would miss a reading called there (21/89: page 11020 D, cut at 11020 B); why_new=the reports Puls read before
    #   held the quarter; seam=stored_report.sittings against render_html.positions_after_cut
    def test_a_position_keeps_the_quarter_of_its_page(self) -> None:
        listed = [{"id": f"p{quarter}", "vorgang_id": f"v{quarter}", "titel": "Gesetz", "vorgangstyp": "Gesetzgebung", "vorgangsposition": "1. Beratung",
                   "fundstelle": {"anfangsseite": 12, "anfangsquadrant": quarter}} for quarter in "ABD"]
        conn = self.store(sitting("21/89", "2026-07-10", item(1, "Tagesordnungspunkt 1", DEBATE, rede(1, "abc"), api={
            "positions": [{**position, "source": position["fundstelle"]} for position in listed], "raw": {"positions": listed}})))
        [stored] = stored_report.sittings(conn)
        cut = {**stored, "validation_summary": {"protocol_cut": {"page": 12, "quadrant": "B", "last_rede_id": "ID1"}}}
        self.assertEqual([found["id"] for found in render_html.positions_after_cut(cut)], ["pD"])

    # Value: protects=the second part of a Befragung, printed without a heading (20/209), is a question format on Puls and no topic;
    #   fails_when=only the heading decides; why_new=the report marked it while parsing, the store holds the kinds of its Beiträge; seam=stored_report.sitting
    def test_an_item_without_heading_is_a_question_format_by_its_beitraege(self) -> None:
        question = {"rede_id": "ID7", "sequence": 1, "kind": speech_kinds.BEFRAGUNG_FRAGE, "speaker": {"display_name": "Person 7", "fraktion": "SPD"},
                    "paragraphs": ["Warum?"], "text": "Warum?", "char_count": 6}
        conn = self.store(sitting("20/209", "2024-12-18", item(1, "Tagesordnungspunkt 2", "", xml_contributions=[question]),
                                  item(2, "Tagesordnungspunkt 3", "Fragestunde"), item(3, "Tagesordnungspunkt 4", DEBATE)))
        [stored] = stored_report.sittings(conn)
        self.assertEqual([entry["question_formats"] for entry in stored["agenda_items"]], [[speech_kinds.BEFRAGUNG], [speech_kinds.FRAGESTUNDE], []])

    # Value: protects=the badge "namentlich abgestimmt" of a radar row and has_votes in its feed; fails_when=the reader drops the votes of
    #   an item, or gives them to its neighbour; why_new=Puls read the votes from the cached reports; seam=stored_report.sittings
    def test_the_votes_of_an_item_come_from_the_store(self) -> None:
        vote = {"id": "912", "document_numbers": ["20/7"], "yes": 300, "no": 200, "abstain": 5, "absent": 10, "members": []}
        conn = self.store(sitting("20/99", "2024-12-30",
                                  item(1, "Tagesordnungspunkt 1", DEBATE, rede(1, "abc"), xml_drucksachen=[{"dokumentnummer": "20/7"}], votes=[vote]),
                                  item(2, "Tagesordnungspunkt 2", DEBATE, rede(2, "abc"), xml_drucksachen=[{"dokumentnummer": "20/8"}])))
        [stored] = stored_report.sittings(conn)
        radar = render_html.week_topic_rows([{"report": stored, "page_path": Path("x.html")}], {}, total=2, dossier_href_for=lambda entry: "x.html")
        self.assertEqual({row["item"]["index"]: row["has_votes"] for row in radar["rows"]}, {1: True, 2: False})


if __name__ == "__main__":
    unittest.main()
