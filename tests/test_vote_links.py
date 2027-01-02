"""One vote-link rule (scripts/vote_links.py) for the online run, the replay and
the carry-forward, and its basis in ``agenda_item_votes`` (vote plan part 1, PR B)."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import _support
import protocol_cut
import build_site as build
import facts
import speech_kinds
import validate_dip_protocol as dip
import xml.etree.ElementTree as ET
import persist_store as pulse_store
import vote_links
from _support import FIXTURES


def item(index: int, heading: str, printed: list[str] = (), linked: list[str] = (), titles: list[str] = (),
         mitberaten: list[str] = (), votes: list[dict] | None = None) -> dict[str, Any]:
    return {
        "index": index, "top_id": f"TOP {index}", "heading": heading,
        "xml_drucksachen": [{"dokumentnummer": number} for number in printed],
        "api": {
            "linked_drucksachen": [{"dokumentnummer": number, "herausgeber": "BT"} for number in linked],
            "positions": [{"titel": title, "mitberaten": [{"titel": other} for other in mitberaten]} for title in titles],
        },
        "votes": votes or [],
    }


def vote(vote_id: str, title: str, *numbers: str) -> dict[str, Any]:
    return {"id": vote_id, "title": title, "document_numbers": list(numbers)}


def report(items: list[dict], votes: list[dict]) -> dict[str, Any]:
    """A sitting whose votes the list page gave in this order, none placed yet."""
    return {"agenda_items": items, "sitting_votes": [],
            "api_records": {"roll_call_vote_candidates": [dict(v) for v in votes], "matched_roll_call_votes": votes}}


ITEMS = [
    item(1, "Beratung des Rentengesetzes", printed=["21/10"], linked=["21/11"]),
    item(2, "Beratung des Heizungsgesetzes", linked=["21/20", "21/21"], titles=["Gebäudeenergiegesetz"],
         mitberaten=["Wärmeplanungsgesetz"]),
    item(3, "Wahl der Bundeskanzlerin", titles=["Kanzlerwahl"]),
    item(4, "Vereinbarte Debatte zur Lage der Landwirtschaft"),
    item(5, "Aktuelle Stunde zur Lage der Landwirtschaft"),
]


def placed(index: int, top_id: str, pages: str | None, *, heading: str = "", printed: list[str] = (), dip: list[tuple] = ()) -> dict[str, Any]:
    """A TOP over ``pages`` ("230C-231A") with its DIP positions (id, pages, kind, note, decided papers, and
    what the Bundestag decided, by default "Annahme", and the page of that decision), as a report holds them: the
    compact list and DIP's raw records."""
    def point(text):
        return {"page": int(text[:-1]), "quadrant": text[-1]}
    ends = pages.split("-") if pages else [None, None]
    compact, raw = [], []
    for pid, span, kind, *rest in dip:
        note, papers, tenor, decided_on = (*rest, *("", "", "Annahme", None)[len(rest):])
        (start, end) = (point(text) for text in span.split("-"))
        compact.append({"id": pid, "vorgangsposition": kind,
                        "source": {"anfangsseite": start["page"], "endseite": end["page"]}})
        raw.append({"id": pid, "vorgangsposition": kind, "abstract": note,
                    "fundstelle": {"anfangsseite": start["page"], "anfangsquadrant": start["quadrant"],
                                   "endseite": end["page"], "endquadrant": end["quadrant"]},
                    "beschlussfassung": [{"dokumentnummer": papers, "beschlusstenor": tenor, "seite": decided_on}] if papers else []})
    return {"index": index, "top_id": top_id, "heading": heading,
            "page_range": {"start": pages and point(ends[0]), "end": pages and point(ends[1])},
            "xml_drucksachen": [{"dokumentnummer": number} for number in printed],
            "api": {"positions": compact, "raw": {"positions": raw}}}


def places(*items: dict[str, Any]) -> list[list[str]]:
    return [[position["id"] for position in positions] for positions in vote_links.item_positions(list(items))]


class RequestedDebateTests(unittest.TestCase):
    # Value: protects=the DIP position of an Aktuelle Stunde whose heading prints the rule it was asked for under (18/123);
    #   fails_when=the words between "Aktuelle Stunde" and its topic part it from DIP's title; why_new=the line is read now; seam=match
    def test_the_rule_an_aktuelle_stunde_was_asked_for_under_is_no_part_of_its_title(self):
        heading = ("Aktuelle Stunde auf Verlangen der Fraktion Die Linke gemäß Anlage 5 Nummer 1 Buchstabe b GO-BT "
                   "zu den Antworten der Bundesregierung auf die Frage 15 auf Drucksache 18/6019")
        title = ("Aktuelle Stunde zu den Antworten der Bundesregierung auf die Frage 15 auf Drucksache 18/6019 "
                 "[Thema: In Rüstungsexportberichten nicht erfasste Waffenlieferungen, insbes. an Mexiko im Jahr 2008]")
        self.assertTrue(vote_links.title_matches(heading, title))
        self.assertFalse(vote_links.title_matches(heading, title.replace("Frage 15", "Frage 42")))


class ItemPositionsTests(unittest.TestCase):
    # Value: protects=a position under two one-page items keeps only the one whose quarter pages it covers; fails_when=whole pages are compared, so the Eidesleistung also lists the Wahl before it (18/4, 20/5); why_new=three wrong links the page rule cannot see; seam=vote_links.item_positions
    def test_two_items_of_one_page_are_told_apart_by_the_quarter_page(self) -> None:
        oath = ("119694", "230D-231A", "Vereidigung")
        self.assertEqual(places(placed(1, "Tagesordnungspunkt 1", "230C-230C", dip=[oath]),
                                placed(2, "Tagesordnungspunkt 2", "231A-231A", dip=[oath])), [[], ["119694"]])
        both = [("603802", "217B-218C", "Wahl"), ("603803", "218D-219A", "Vereidigung")]
        self.assertEqual(places(placed(1, "Tagesordnungspunkt 2", "218C-218C", dip=both),
                                placed(2, "Tagesordnungspunkt 3", "218D-218D", dip=both)), [["603802"], ["603803"]])

    # Value: protects=a decision taken before a debate stands under the item without Reden it belongs to; fails_when=the budgets of the Bundespräsident, Bundestag and Bundesrat are listed under the debate on the Finanzministerium that follows (20/149), or the second reading under the third (18/204); why_new=23 positions stood under the debate after them; seam=vote_links.item_positions
    def test_a_decision_before_the_debate_goes_to_the_item_that_names_it(self) -> None:
        reading = "2. Beratung (Einzelpläne)"
        self.assertEqual(places(
            placed(2, "Einzelplan 01", None, heading="hier: Einzelplan 01 Bundespräsident hier: Einzelplan 03 Bundesrat",
                   printed=["20/8601", "20/8661", "20/8662"]),
            placed(3, "Einzelplan 08", "18968C-18992C", heading="a) hier: Einzelplan 08 b) hier: Einzelplan 20", printed=["20/8661", "20/8662"],
                   dip=[("648242", "18968A-18968B", reading, "Epl 03 - Bundesrat", "20/8661, 20/8662"),
                        ("648243", "18968B-18992D", reading, "Epl 08 - Bundesministerium der Finanzen")])),
            [["648242"], ["648243"]])
        self.assertEqual(places(
            placed(4, "Tagesordnungspunkt I", None, heading="Haushaltsgesetz 2017", printed=["18/9825", "18/9826"]),
            placed(5, "Tagesordnungspunkt III", "20411C-20429D", heading="Dritte Beratung des Entwurfs eines Gesetzes … (Haushaltsgesetz 2017)", printed=["18/9200", "18/9825"],
                   dip=[("160321", "20411A-20411B", "2. Beratung (Gesetzentwurf)", "", "18/9200, 18/9825")])),
            [["160321"], []])
        # 21/25: the third reading stands as part c) of a joint heading, and the item that opens the week names the law too. The nearest wins.
        self.assertEqual(places(
            placed(1, "Tagesordnungspunkt I", None, heading="a) Zweite Beratung des Entwurfs … (Haushaltsgesetz 2025 HG 2025)", printed=["21/500", "21/501"]),
            placed(6, "Tagesordnungspunkt I", None, heading="hier: Einzelplan 32 Bundesschuld hier: Haushaltsgesetz 2025", printed=["21/1061"]),
            placed(7, "Tagesordnungspunkt II", "2658C-2677B", printed=["21/500"],
                   heading="a) Zweite und dritte Beratung des Haushaltsbegleitgesetzes 2025 c) Dritte Beratung des Entwurfs … (Haushaltsgesetz 2025 HG 2025)",
                   dip=[("676729", "2657D-2658A", "2. Beratung (Gesetzentwurf)", "", "21/500, 21/1061")])),
            [[], ["676729"], []])
        # 19/121: the paper of the report on the court case is printed by TOP 32 alone.
        self.assertEqual(places(
            placed(7, "Tagesordnungspunkt 32", None, printed=["19/14383"]),
            placed(8, "Tagesordnungspunkt 5", "14937D-14945A", printed=["19/13827"],
                   dip=[("548514", "14937A-14937A", "Beratung", "", "19/14383")])), [["548514"], []])

    # Value: protects=the part of a debate stands under the section of its Tagesordnungspunkt it was held in; fails_when=only the first section prints the heading and keeps the next part, which begins after it ended (20/11: "Bildung und Forschung", 581D); why_new=matching every sitting again gave 20/11 such a position; seam=vote_links.item_positions
    def test_a_part_of_a_debate_goes_to_the_section_of_its_item_it_was_held_in(self) -> None:
        name = "Tagesordnungspunkt 2"
        first = placed(1, name, "561D-581C", heading="Vereinbarte Debatte", dip=[
            ("604760", "561D-694D", "Aussprache"), ("604722", "561D-581D", "Aussprache"), ("604723", "581D-597C", "Aussprache")])
        second, third = placed(2, name, "581D-596D"), placed(3, name, "599C-615D")
        self.assertEqual(places(first, second, third), [["604760", "604722"], ["604723"], []])
        self.assertEqual(places(first, {**second, "top_id": "Zusatzpunkt 1"}, third)[0], ["604760", "604722", "604723"])
        self.assertEqual(places(first, second, placed(3, name, "597A-597C"))[0], ["604760", "604722", "604723"])
        # A section with a heading of its own is another debate under the same label, not a part of this one.
        self.assertEqual(places(first, {**second, "heading": "Wahl der Schriftführer"}, third)[0], ["604760", "604722", "604723"])
        # A section without pages is none the position reaches, and sections without a label are not parts of one item.
        self.assertEqual(places(first, second, placed(3, name, None)), [["604760", "604722"], ["604723"], []])
        self.assertEqual(places({**first, "top_id": ""}, {**second, "top_id": ""})[0], ["604760", "604722", "604723"])

    # Value: protects=a position before or after its item stays where nothing proves another one; fails_when=the rule reads the pages alone and moves a Geschäftsordnungsantrag off its debate, a bundle's papers off the bundle, or a budget the item itself names; why_new=most positions without overlap are right (19/118, 19/152); seam=vote_links.item_positions
    def test_a_position_outside_its_item_stays_without_proof_of_another(self) -> None:
        undebated = placed(1, "Tagesordnungspunkt 1", None, heading="Einzelplan 32", printed=["19/1"])
        for heading, printed, position in (
            ("", [], ("a", "9A-9B", "Geschäftsordnungsantrag auf Absetzung von der TO")),
            ("", ["19/1"], ("b", "9A-9A", "Beratung", "", "19/1")),
            ("", [], ("c", "9A-9A", "Beratung", "", "19/2")),
            ("", [], ("d", "9A-9A", "Beratung", "", "19/1", "Ablehnung des Änderungsantrags")),
            ("Einzelplan 32", [], ("e", "9A-9A", "2. Beratung (Einzelpläne)", "Epl 32 - Bundesschuld")),
            ("", [], ("f", "9A-10B", "Beratung", "", "19/1")),
        ):  # the last one ends in the quarter page where the item begins
            with self.subTest(position[0]):
                self.assertEqual(places(undebated, placed(2, "Tagesordnungspunkt 2", "10B-12D", heading=heading, printed=printed, dip=[position])),
                                 [[], [position[0]]])
        paper = ("g", "9A-9A", "Beratung", "", "19/1")
        with self.subTest("the item that prints the paper has Reden of its own"):
            self.assertEqual(places(placed(1, "Tagesordnungspunkt 1", "8A-8C", printed=["19/1"]),
                                    placed(2, "Tagesordnungspunkt 2", "10B-12D", dip=[paper])), [[], ["g"]])
        with self.subTest("two items list the position, as the budget law of a whole day"):
            self.assertEqual(places(undebated, placed(2, "Tagesordnungspunkt 2", "10B-12D", dip=[paper]),
                                    placed(3, "Tagesordnungspunkt 3", "13A-14D", dip=[paper])), [[], ["g"], ["g"]])


    # Value: protects=a paper decided before a debate stands under the item that prints it, also where DIP's page span reaches into the debate; fails_when=only the span is read, so the second reading of the Haushalt 2022 (decided on 4196 C, span to 4222) stands under the third (20/42), and two Sammelübersichten under the next one (18/94); why_new=the span hid three wrong places from the rule; seam=vote_links.item_positions
    def test_the_page_of_the_decision_counts_where_the_span_reaches_too_far(self) -> None:
        self.assertEqual(places(
            placed(6, "Tagesordnungspunkt I", None, heading="hier: Haushaltsgesetz 2022", printed=["20/1627", "20/1628"]),
            placed(8, "Tagesordnungspunkt V", "4197B-4220A", heading="– Dritte Beratung des Entwurfs … (Haushaltsgesetz 2022)", printed=["20/1000"],
                   dip=[("612469", "4196A-4222A", "2. Beratung (Gesetzentwurf)", "", "20/1627", "Annahme in Ausschussfassung", "4196C")])),
            [["612469"], []])
        overview = ("Beratung", "", "18/4207", "Annahme der Vorlage")
        printing = placed(6, "Tagesordnungspunkt 22", None, printed=["18/4207"])
        for case, decided_on, printed_here, expected in (
            ("decided before the item begins", "8952D", ["18/4209"], [["136753"], []]),
            ("the item prints the paper itself", "8952D", ["18/4207"], [[], ["136753"]]),
            ("decided on the item", "8953A", ["18/4209"], [[], ["136753"]]),
            ("no page of the decision", None, ["18/4209"], [[], ["136753"]]),
            ("a page that is none", "s. Anlage", ["18/4209"], [[], ["136753"]]),
        ):
            with self.subTest(case):
                self.assertEqual(places(printing, placed(8, "Tagesordnungspunkt 22", "8953A-8953A", printed=printed_here,
                                                         dip=[("136753", "8952C-8954A", *overview, decided_on)])), expected)

    # Value: protects=the second reading of a whole budget stands under the item of that name; fails_when=only DIP's label "2. Beratung (Gesetzentwurf)" counts, and 20/152 lists the reading DIP calls "2. Beratung" under the third; why_new=the one position of that label left under a third reading; seam=vote_links.item_positions
    def test_a_second_reading_dip_labels_shortly_goes_to_the_budget_law(self) -> None:
        self.assertEqual(places(
            placed(3, "Tagesordnungspunkt I", None, heading="hier: Haushaltsgesetz 2024", printed=["20/8662"]),
            placed(4, "Tagesordnungspunkt III, IV", "19410B-19434D", heading="III Zweite und dritte Beratung … IV Dritte Beratung des Entwurfs … (Haushaltsgesetz 2024)", printed=["20/7800"],
                   dip=[("648641", "19409A-19410A", "2. Beratung", "Rednerlisten und Beschlüsse s. Einzelpläne")])),
            [["648641"], []])

    # Value: protects=the two positions no rule can place follow what the Protokoll prints: the Befragung on a Bundeswehr mandate stands under the Befragung and not under the Antrag debated next, and a remark of the chair before the first item under none; fails_when=they keep the item whose heading or page they share (18/142, 19/5); why_new=read against the Protokoll on 2026-12-28; seam=vote_links.item_positions
    def test_a_position_read_against_the_protokoll_stands_where_it_says(self) -> None:
        self.assertEqual(places(
            placed(1, "Tagesordnungspunkt 1NEU", "13875C-13881D", heading="Befragung der Bundesregierung"),
            placed(2, "Zusatzpunkt 1", "13882C-13897B", dip=[("146006", "13875B-13882A", "Einleitender Bericht und Befragung der Bundesregierung")])),
            [["146006"], []])
        self.assertEqual(places(placed(1, "Tagesordnungspunkt 10", "327D-335C", heading="Befragung der Bundesregierung",
                                       dip=[("507144", "327B-327B", "Erklärung")])), [[]])
        self.assertEqual(places(placed(1, "Zusatzpunkt 4", "629C-644D", heading="Erste Beratung des von der Fraktion CDU/CSU eingebrachten Entwurfs",
                                       dip=[("507854", "629A-629A", "Überweisung")])), [[]])
        with self.subTest("a sitting without the item keeps the position"):
            self.assertEqual(places(placed(2, "Zusatzpunkt 1", "13882C-13897B", dip=[("146006", "13875B-13882A", "Befragung")])), [["146006"]])


class DebatedItemsTests(unittest.TestCase):
    """``vote_links.debated_items``: a report's items with the DIP records of their own debate."""

    def items(self) -> list[dict[str, Any]]:
        """20/149 cut down: the budget of the Bundesrat, passed without a debate, and the debate on the Finanzministerium
        after it, under which the report lists both and the papers of an Antrag that ended on its first page."""
        undebated = placed(2, "Einzelplan 03", None, heading="hier: Einzelplan 03 Bundesrat")
        before = placed(1, "Tagesordnungspunkt 1", "18960A-18967D", dip=[("7", "18960A-18968A", "Beratung")])
        debate = placed(3, "Einzelplan 08", "18968C-18992C", heading="hier: Einzelplan 08", dip=[
            ("7", "18960A-18968A", "Beratung"),
            ("648242", "18968A-18968B", "2. Beratung (Einzelpläne)", "Epl 03 - Bundesrat"),
            ("648243", "18968B-18992D", "2. Beratung (Einzelpläne)", "Epl 08 - Bundesministerium der Finanzen")])
        for item, vorgaenge in ((before, ["antrag"]), (debate, ["antrag", "bundesrat", "haushalt"])):
            for position, vorgang in zip(item["api"]["positions"], vorgaenge):
                position["vorgang_id"] = vorgang
        debate["api"]["positions"][2]["mitberaten"] = [{"id": "finanzplan"}]
        before["api"]["linked_drucksachen"] = [{"dokumentnummer": "20/1", "vorgang_id": "antrag"}]
        debate["api"]["linked_drucksachen"] = [{"dokumentnummer": number, "vorgang_id": vorgang} for number, vorgang in (
            ("20/1", "antrag"), ("20/2", "bundesrat"), ("20/3", "finanzplan"), ("20/4", "haushalt"))]
        undebated["api"]["linked_drucksachen"] = []
        return [before, undebated, debate]

    # Value: protects=every reader of an item's DIP records (Politikfelder, Drucksachen, the Dossier's Thema) sees those of its own debate, and a position that moved takes its papers along; fails_when=the positions are filtered and linked_drucksachen or the raw records keep the neighbour's; why_new=63 links and 41 stored rows of the neighbour's debate; seam=vote_links.debated_items
    def test_each_item_holds_the_positions_and_papers_of_its_own_debate(self) -> None:
        items = self.items()
        untouched = copy.deepcopy(items)
        found = vote_links.debated_items(items)
        self.assertEqual([[p["id"] for p in item["api"]["positions"]] for item in found], [["7"], ["648242"], ["648243"]])
        self.assertEqual([[p["id"] for p in item["api"]["raw"]["positions"]] for item in found], [["7"], ["648242"], ["648243"]])
        self.assertEqual([[d["dokumentnummer"] for d in item["api"]["linked_drucksachen"]] for item in found],
                         [["20/1"], ["20/2"], ["20/3", "20/4"]])
        self.assertEqual(items, untouched)  # the report is the evidence the vote links read
        self.assertIs(found[0], items[0])
        self.assertEqual(vote_links.debated_items(found), found)

    # Value: protects=a position that moves does not bring the papers of a motion decided in the debate it leaves; fails_when=every Vorgang beraten with it gives its papers; why_new=five Entschließungsanträge decided after the third reading of the Haushalt 2022 (20/42, 4221 C) stood under the second; seam=vote_links.debated_items
    def test_a_position_that_moved_leaves_the_papers_of_a_motion_that_stayed(self) -> None:
        second = placed(1, "Tagesordnungspunkt I", None, heading="hier: Haushaltsgesetz 2022", printed=["20/1627"])
        third = placed(2, "Tagesordnungspunkt V", "4197A-4220D", heading="Dritte Beratung des Entwurfs eines Gesetzes … (Haushaltsgesetz 2022)", printed=["20/1000"],
                       dip=[("612469", "4196A-4222A", "2. Beratung (Gesetzentwurf)", "", "20/1627", "Annahme in Ausschussfassung", "4196C"),
                            ("614686", "4196A-4222A", "Beratung", "", "20/2064", "Ablehnung der Vorlage", "4221D")])
        law, motion = third["api"]["positions"]
        law.update(vorgang_id="285457", mitberaten=[{"id": "288206", "vorgangstyp": "Entschließungsantrag BT"}, {"id": "300", "vorgangstyp": "Antrag"}])
        motion.update(vorgang_id="288206", mitberaten=[{"id": "285457"}])
        third["api"]["linked_drucksachen"] = [{"vorgang_id": of, "dokumentnummer": number}
                                              for of, number in (("285457", "20/1627"), ("288206", "20/2064"), ("300", "20/2060"))]
        found = vote_links.debated_items([second, third])
        self.assertEqual([[p["id"] for p in item["api"]["positions"]] for item in found], [["612469"], ["614686"]])
        self.assertEqual([d["dokumentnummer"] for d in found[0]["api"]["linked_drucksachen"]], ["20/1627", "20/2060"])
        self.assertIn("20/2064", [d["dokumentnummer"] for d in found[1]["api"]["linked_drucksachen"]])

    def test_items_without_dip_records_come_back_as_they_are(self) -> None:
        items = [{"index": 1, "heading": "Fragestunde"}, {"index": 2, "api": None}, {"index": 3, "api": {"positions": []}}]
        self.assertEqual(vote_links.debated_items(items), items)


class TopLinksTests(unittest.TestCase):
    def links(self, *votes: dict) -> dict[str, dict[int, str]]:
        return {vote_id: link.tops for vote_id, link in vote_links.top_links(copy.deepcopy(ITEMS), votes).items()}

    def test_a_printed_number_is_drucksache_xml_and_wins_over_a_dip_number_of_the_same_top(self) -> None:
        self.assertEqual(self.links(vote("1", "Rente", "21/10", "21/11")), {"1": {0: "drucksache_xml"}})

    def test_a_number_read_off_a_news_site_url_is_not_a_printed_number(self) -> None:
        # A report cached before the host check keeps "21/10" read off a quoted URL
        # (derive.xml_drucksachen drops it, as persist and the dossier do).
        items = copy.deepcopy(ITEMS)
        items[3]["xml_drucksachen"] = [{"dokumentnummer": "21/10", "url": "https://euronews.com/2025/21/10"}]
        items[0]["xml_drucksachen"] = [{"dokumentnummer": "21/10", "url": "https://www.bundestag.de/dokument/21/10"}]
        self.assertEqual(vote_links.top_links(items, [vote("1", "Rente", "21/10")]), {"1": ({0: "drucksache_xml"}, "match")})

    def test_a_number_only_a_dip_vorgang_holds_is_drucksache_vorgang(self) -> None:
        self.assertEqual(self.links(vote("1", "Rente", "21/11")), {"1": {0: "drucksache_vorgang"}})
        # A mitberaten Vorgang's Drucksachen sit in linked_drucksachen like any other.
        self.assertEqual(self.links(vote("2", "Heizung", "21/21")), {"2": {1: "drucksache_vorgang"}})

    def test_a_vote_links_to_every_top_sharing_a_number(self) -> None:
        self.assertEqual(self.links(vote("1", "Omnibus", "21/10", "21/20")),
                         {"1": {0: "drucksache_xml", 1: "drucksache_vorgang"}})

    def test_a_unique_title_links_without_a_shared_number(self) -> None:
        self.assertEqual(self.links(vote("1", "Wahl der Bundeskanzlerin")), {"1": {2: "title"}})
        # Through a DIP position title and a mitberaten one too, and for a vote
        # whose numbers match no TOP.
        self.assertEqual(self.links(vote("2", "Gebäudeenergiegesetz", "21/99")), {"2": {1: "title"}})
        self.assertEqual(self.links(vote("3", "Wärmeplanungsgesetz")), {"3": {1: "title"}})

    def test_an_ambiguous_or_missing_title_links_nowhere(self) -> None:
        self.assertEqual(self.links(vote("1", "zur Lage der Landwirtschaft")), {"1": {}})
        self.assertEqual(self.links(vote("2", "Geschäftsordnungsantrag")), {"2": {}})

    def test_a_shared_number_anywhere_skips_the_title(self) -> None:
        # The title matches TOP 3, but a number matches TOP 1: only the number counts.
        self.assertEqual(self.links(vote("1", "Wahl der Bundeskanzlerin", "21/10")), {"1": {0: "drucksache_xml"}})

    # Value: protects=the links depend on the votes and TOPs, not on list order (checklist class 3); fails_when=the title fallback or a first-match rule reads list order; why_new=the inline rule had no order test; seam=none
    def test_shuffled_votes_give_the_same_links(self) -> None:
        votes = [vote("1", "Rente", "21/10"), vote("2", "Wahl der Bundeskanzlerin"), vote("3", "zur Lage der Landwirtschaft"),
                 vote("4", "Heizung", "21/20", "21/10")]
        expected = self.links(*votes)
        for seed in range(5):
            shuffled = votes[:]
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(self.links(*shuffled), expected)


def top(index: int, heading: str, *, printed: list[str] = (), docs: list[tuple] = (), positions: list[dict] = (),
        pages: tuple[int, int] | None = None, called: list[str] | None = None, speeches: int = 0) -> dict[str, Any]:
    """A TOP as the rule reads it. ``docs`` are (number, vorgang_id[, herausgeber]) DIP links;
    ``positions`` are DIP positions (``position``)."""
    return {
        "index": index, "top_id": f"TOP {index}", "heading": heading,
        "page_range": {"start": {"page": pages[0]}, "end": {"page": pages[1]}} if pages else {},
        "xml_speech_count": speeches,
        "xml_drucksachen": [{"dokumentnummer": number} for number in printed],
        **({"called_drucksachen": list(called)} if called is not None else {}),
        "api": {
            "linked_drucksachen": [{"dokumentnummer": d[0], "vorgang_id": d[1], "herausgeber": d[2] if len(d) > 2 else "BT"}
                                   for d in docs],
            "positions": list(positions),
        },
        "votes": [],
    }


def position(vorgang_id: str, kind: str = "Beratung", *, mitberaten: list[str] = (), pages: tuple[int, int] | None = None,
             title: str = "") -> dict[str, Any]:
    return {"vorgang_id": vorgang_id, "vorgangsposition": kind, "titel": title,
            "mitberaten": [{"id": other, "titel": ""} for other in mitberaten],
            "source": {"anfangsseite": pages[0], "endseite": pages[1]} if pages else {}}


def full_vote(vote_id: str, title: str, *numbers: str, description: str = "") -> dict[str, Any]:
    return {"id": vote_id, "title": title, "description": description, "document_numbers": list(numbers)}


class RuleStepTests(unittest.TestCase):
    """The PR C steps (docs/plans/vote-pr-c.md section 2), each with its guard."""

    def link(self, items: list[dict], one_vote: dict) -> tuple[dict[int, str], str]:
        result = vote_links.top_links(copy.deepcopy(items), [one_vote])[one_vote["id"]]
        return result.tops, result.step

    # B. Procedural motions bring no Drucksachen.
    def test_a_procedural_motion_brings_none_of_the_vorgaenge_it_names(self) -> None:
        motion = top(1, "Zusatzpunkt 12", docs=[("19/1", "v-own"), ("19/50", "v-named")],
                     positions=[position("v-own", "Geschäftsordnungsantrag", mitberaten=["v-named"])])
        debate = top(2, "Antrag zum Klimaschutz", docs=[("19/50", "v-named")], positions=[position("v-named")])
        self.assertEqual(self.link([motion, debate], full_vote("1", "Klima", "19/50")), ({1: "drucksache_vorgang"}, "match"))
        # The TOP keeps its own position's Vorgang.
        self.assertEqual(self.link([motion, debate], full_vote("2", "Antrag", "19/1")), ({0: "drucksache_vorgang"}, "match"))
        other = top(1, "Zusatzpunkt 12", docs=[("19/50", "v-named")],
                    positions=[position("v-own", "Antrag zur Geschäftsordnung", mitberaten=["v-named"])])
        self.assertEqual(self.link([other, debate], full_vote("3", "Klima", "19/50")), ({1: "drucksache_vorgang"}, "match"))

    def test_a_section_62_report_keeps_its_mitberaten(self) -> None:
        report_top = top(1, "Bericht gemäß § 62", docs=[("19/50", "v-named")],
                         positions=[position("v-own", "Beratung über Bericht gemäß § 62 Abs. 2 Geschäftsordnung BT",
                                             mitberaten=["v-named"])])
        self.assertEqual(self.link([report_top], full_vote("1", "Gesetz", "19/50")), ({0: "drucksache_vorgang"}, "match"))

    def test_a_bundesrat_number_is_no_shared_number(self) -> None:
        items = [top(1, "Beratung A", docs=[("19/50", "v", "BR")]), top(2, "Beratung B", printed=["19/50"])]
        self.assertEqual(self.link(items, full_vote("1", "x", "19/50")), ({1: "drucksache_xml"}, "match"))

    def test_numbers_compare_without_leading_zeros(self) -> None:
        items = [top(1, "Beratung A", printed=["20/0301"]), top(2, "Beratung B", docs=[("20/0302", "v")])]
        self.assertEqual(self.link(items, full_vote("1", "x", "20/301")), ({0: "drucksache_xml"}, "match"))
        self.assertEqual(self.link(items, full_vote("2", "x", "20/00302")), ({1: "drucksache_vorgang"}, "match"))

    # Step 2 (D). The section where the chair calls the vote.
    def joint(self, **section: Any) -> list[dict]:
        return [top(1, "Beratung der Anträge A und B", docs=[("18/10", "a"), ("18/11", "b")], speeches=6),
                top(2, "", **{"called": ["18/11"], **section})]

    def test_the_headingless_section_the_chair_names_takes_the_vote(self) -> None:
        self.assertEqual(self.link(self.joint(), full_vote("1", "Antrag B", "18/11")), ({1: "drucksache_call"}, "call"))
        # A vote the section does not name stays on the joint debate.
        self.assertEqual(self.link(self.joint(), full_vote("2", "Antrag A", "18/10")), ({0: "drucksache_vorgang"}, "match"))

    def test_a_section_with_a_rede_does_not_take_the_vote(self) -> None:
        # A section that gains a Rede (a re-parse that wraps a turn in a Rede) stops taking it.
        self.assertEqual(self.link(self.joint(speeches=1), full_vote("1", "Antrag B", "18/11")),
                         ({0: "drucksache_vorgang"}, "match"))
        items = self.joint()
        items[1]["heading"] = "Abstimmung über den Antrag B"
        self.assertEqual(self.link(items, full_vote("1", "Antrag B", "18/11")), ({0: "drucksache_vorgang"}, "match"))

    def test_two_sections_naming_the_vote_take_none(self) -> None:
        items = [*self.joint(), top(3, "", called=["18/11"])]
        self.assertEqual(self.link(items, full_vote("1", "Antrag B", "18/11")), ({0: "drucksache_vorgang"}, "match"))

    def test_the_chair_text_yields_bundestag_numbers_only(self) -> None:
        self.assertEqual(vote_links.chair_numbers(
            "Abstimmung über den Antrag auf Drucksache 18/12639. Bundesrat Drucksache 447/26 und Drucksachen 18/1, 18/02 und 18/3"),
            ["18/12639", "18/1", "18/02", "18/3"])
        self.assertEqual(vote_links.chair_numbers("Drucksache 447/26; Drucksache 118/1234; ohne Drucksache"), [])

    def test_the_chair_text_scan_is_linear(self) -> None:
        import time
        hostile = "Drucksachen " + "18/1 , und , sowie " * 20000 + "x"
        started = time.perf_counter()
        vote_links.chair_numbers(hostile)
        vote_links.chair_numbers("Drucksache " + "1" * 50000)
        vote_links.einzelplan_numbers("Einzelplan " * 50000 + "1")
        vote_links._third_reading("–" * 100000 + " x")
        vote_links._third_reading("I " * 50000 + "Dritte")
        vote_links._third_reading("x " + "I" * 100000 + " Dritte")
        self.assertLess(time.perf_counter() - started, 2.0)  # gstack-timing-ok: a backtracking regex takes minutes here

    # Step 3 (A1). The Einzelplan.
    def budget(self, *, extra: list[dict] = ()) -> list[dict]:
        return [top(1, "Zweite Beratung des Haushaltsgesetzes 2019", docs=[("19/1", "h")]),
                top(2, "Einzelplan 04 Bundeskanzlerin und Bundeskanzleramt"),
                top(3, "Einzelplan 14 Bundesministerium der Verteidigung", docs=[("19/1", "h")]),
                *extra]

    def test_one_einzelplan_moves_the_vote_to_its_section(self) -> None:
        text = "Haushaltsgesetz 2019, Einzelplan 4, Geschäftsbereich der Bundeskanzlerin, zweiten Beratung"
        self.assertEqual(self.link(self.budget(), full_vote("1", "Bundeskanzleramt", "19/1", description=text)),
                         ({1: "einzelplan"}, "einzelplan"))
        # A vote with no TOP today is placed too.
        self.assertEqual(self.link(self.budget(), full_vote("2", "Geschäftsbereich der Bundeskanzlerin", description=text)),
                         ({1: "einzelplan"}, "einzelplan"))

    def test_the_third_reading_and_an_entschliessungsantrag_stay(self) -> None:
        third = "Haushaltsgesetz 2019, Einzelplan 14, dritten Beratung"
        self.assertEqual(self.link(self.budget(), full_vote("1", "Haushalt", "19/1", description=third)),
                         ({0: "drucksache_vorgang", 2: "drucksache_vorgang"}, "match"))
        motion = "Entschließungsantrag der Fraktion X zu der zweiten Beratung, Einzelplan 14"
        self.assertEqual(self.link(self.budget(), full_vote("2", "Haushalt", "19/1", description=motion)),
                         ({0: "drucksache_vorgang", 2: "drucksache_vorgang"}, "match"))

    def test_two_einzelplaene_or_two_sections_move_nothing(self) -> None:
        two = "Einzelplan 04 und Einzelplan 14, zweiten Beratung"
        self.assertEqual(self.link(self.budget(), full_vote("1", "Ausgaben", description=two)), ({}, "none"))
        twice = self.budget(extra=[top(4, "Einzelplan 04 Bundeskanzleramt (Fortsetzung)")])
        self.assertEqual(self.link(twice, full_vote("2", "Ausgaben", description="Einzelplan 04")), ({}, "none"))

    def test_an_einzelplan_vote_already_on_its_section_is_a_plain_match(self) -> None:
        items = [top(1, "Einzelplan 04 Bundeskanzleramt", printed=["19/4"]), top(2, "Einzelplan 14", printed=["19/5"])]
        self.assertEqual(self.link(items, full_vote("1", "Haushalt", "19/4", description="Einzelplan 04")),
                         ({0: "einzelplan"}, "match"))

    # Step 4 (A2). Drop the umbrella.
    def test_a_top_whose_shared_numbers_another_holds_is_dropped(self) -> None:
        items = [top(1, "Haushaltsgesetz", docs=[("19/1", "h")]), top(2, "Einzelplan 60", docs=[("19/1", "h"), ("19/2", "e")])]
        self.assertEqual(self.link(items, full_vote("1", "Haushalt", "19/1", "19/2")), ({1: "drucksache_vorgang"}, "narrowed"))

    def test_equal_shared_sets_are_both_kept(self) -> None:
        items = [top(1, "Beratung A", docs=[("19/1", "h")]), top(2, "Beratung B", docs=[("19/1", "h")])]
        self.assertEqual(self.link(items, full_vote("1", "x", "19/1")),
                         ({0: "drucksache_vorgang", 1: "drucksache_vorgang"}, "match"))

    def test_only_the_top_another_contains_is_dropped(self) -> None:
        # X {a, b} lies inside Y {a, b, c}; Z {c, d} lies inside nothing.
        items = [top(1, "X", docs=[("19/1", "a"), ("19/2", "b")]),
                 top(2, "Y", docs=[("19/1", "a"), ("19/2", "b"), ("19/3", "c")]),
                 top(3, "Z", docs=[("19/3", "c"), ("19/4", "d")])]
        self.assertEqual(self.link(items, full_vote("1", "x", "19/1", "19/2", "19/3", "19/4")),
                         ({1: "drucksache_vorgang", 2: "drucksache_vorgang"}, "narrowed"))

    # Step 5 (C). Drop the neighbour.
    def neighbours(self, *, printed: list[str] = ()) -> list[dict]:
        mission = position("minusma", pages=(3725, 3733))
        return [top(1, "MINUSMA", docs=[("18/9", "minusma")], positions=[mission], pages=(3725, 3732)),
                top(2, "Bundeswehr Irak", docs=[("18/9", "minusma")], positions=[mission], pages=(3733, 3740), printed=printed)]

    def test_a_top_the_position_touches_on_one_page_only_is_dropped(self) -> None:
        self.assertEqual(self.link(self.neighbours(), full_vote("1", "MINUSMA", "18/9")), ({0: "drucksache_vorgang"}, "narrowed"))

    def test_a_printed_number_keeps_the_boundary_top(self) -> None:
        self.assertEqual(self.link(self.neighbours(printed=["18/9"]), full_vote("1", "MINUSMA", "18/9")),
                         ({0: "drucksache_vorgang", 1: "drucksache_xml"}, "match"))

    # Value: protects=a vote keeps its Tagesordnungspunkt when a reading placed by its paper joins an item that names or touches its Vorgang; fails_when=step B or step 5 counts such a reading as proof that the item deals with the Vorgang; why_new=both read api.positions, where paper_links puts its readings; seam=top_links
    def test_a_reading_placed_by_its_paper_moves_no_vote(self) -> None:
        motion = top(1, "Zusatzpunkt 12", docs=[("18/9", "minusma")], positions=[position("own", "Geschäftsordnungsantrag", mitberaten=["minusma"])])
        debate = top(2, "MINUSMA", docs=[("18/9", "minusma")], positions=[position("minusma")])
        for name, items, index in (("step B", [motion, debate], 0), ("step 5", self.neighbours(), 1)):
            with self.subTest(name):
                before = self.link(items, full_vote("1", "MINUSMA", "18/9"))
                self.assertEqual(len(before[0]), 1)
                items = copy.deepcopy(items)
                items[index]["api"]["positions"].append({**position("minusma", "3. Beratung", pages=(3734, 3734)), "by_paper": True})
                self.assertEqual(self.link(items, full_vote("1", "MINUSMA", "18/9")), before)

    # Step 6 (A3). The third reading.
    def test_the_heading_that_begins_with_dritte_beratung_is_kept(self) -> None:
        items = [top(1, "Zweite Beratung des Haushaltsgesetzes", docs=[("21/1", "h")]),
                 top(2, "a) Dritte Beratung des Haushaltsgesetzes", docs=[("21/1", "h")]),
                 top(3, "Zweite und dritte Beratung des Begleitgesetzes", docs=[("21/1", "h")])]
        self.assertEqual(self.link(items, full_vote("1", "Haushalt", "21/1")), ({1: "drucksache_vorgang"}, "narrowed"))
        items[1]["heading"] = "– Dritte Beratung"
        self.assertEqual(self.link(items, full_vote("1", "Haushalt", "21/1"))[0], {1: "drucksache_vorgang"})
        items[1]["heading"] = "Zweite und dritte Beratung des Haushaltsgesetzes"
        self.assertEqual(self.link(items, full_vote("1", "Haushalt", "21/1"))[1], "match")

    # Value: protects=a section the chair calls for two TOPs together ("II und III") is kept when the second one is the third reading; fails_when=only the start of the heading is read, so the Schlussabstimmung also links to the Einzelpläne DIP files under the same Vorgang (vote 1048, 21/113); why_new=the first budget whose Begleitgesetz shares the third reading's section; seam=top_links
    def test_a_joint_section_whose_second_top_is_the_third_reading_is_kept(self) -> None:
        items = [top(1, "hier: Einzelplan 11 Bundesministerium für Arbeit und Soziales", docs=[("21/1", "h")]),
                 top(2, "II Zweite und dritte Beratung eines Haushaltsbegleitgesetzes 2027 III Dritte Beratung eines Gesetzes "
                        "über die Feststellung des Bundeshaushaltsplans", docs=[("21/1", "h")])]
        self.assertEqual(self.link(items, full_vote("1", "Haushaltsgesetz 2027", "21/1")), ({1: "drucksache_vorgang"}, "narrowed"))
        # Without a TOP number before it, the words are part of another title.
        items[1]["heading"] = "Antrag: Keine Dritte Beratung des Haushalts"
        self.assertEqual(self.link(items, full_vote("1", "Haushaltsgesetz 2027", "21/1"))[1], "match")

    # Value: protects=every step looks only at the vote and its sitting, so the links do not depend on list order (checklist class 3); fails_when=a step reads the first match or the order of TOPs or votes; why_new=PR C adds five steps; seam=none
    def test_shuffled_votes_give_the_same_links_through_every_step(self) -> None:
        items = [*self.budget(), *self.joint(), *self.neighbours()]
        votes = [full_vote("e", "Haushalt", "19/1", description="Einzelplan 04"), full_vote("c", "B", "18/11"),
                 full_vote("n", "MINUSMA", "18/9"), full_vote("m", "A", "18/10"), full_vote("u", "x", "19/1")]
        expected = vote_links.top_links(copy.deepcopy(items), votes)
        self.assertEqual({v: link.step for v, link in expected.items()},
                         {"e": "einzelplan", "c": "call", "n": "narrowed", "m": "match", "u": "match"})
        for seed in range(5):
            shuffled = votes[:]
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(vote_links.top_links(copy.deepcopy(items), shuffled), expected)

    def test_a_debate_on_the_agenda_takes_no_vote_on_the_matter_it_names(self):
        """18/44: the speakers want the Gesetz off the agenda; the vote is taken where it is debated."""
        agenda = {**top(1, "", docs=[("18/2", "law")], pages=(10, 14), speeches=3,
                        positions=[position("law", "Geschäftsordnungsantrag auf Absetzung von der TO", pages=(10, 14), title="Gesetz zum Mindestlohn")]),
                  "top_id": "Zur Geschäftsordnung"}
        vote = full_vote("v", "Gesetz zum Mindestlohn", "18/2")
        self.assertEqual(vote_links.top_links([agenda], [vote])["v"].tops, {})

    def test_a_debate_on_the_agenda_holds_no_paper_of_the_matter_it_names(self):
        """19/24: the speakers want Antrag 19/1376 on the agenda. The item keeps the link to the motion and takes no Politikfeld from the paper."""
        agenda = {**top(1, "", docs=[("19/1376", "233653")], pages=(2143, 2144), speeches=2,
                        positions=[position("233653", "Geschäftsordnungsantrag auf Aufsetzung auf die TO", pages=(2143, 2144))]),
                  "top_id": "Zur Geschäftsordnung"}
        [item] = vote_links.debated_items([agenda])
        self.assertEqual(item["api"]["linked_drucksachen"], [])
        self.assertEqual([held["vorgang_id"] for held in item["api"]["positions"]], ["233653"])


class CalledDrucksachenParseTests(unittest.TestCase):
    """The parse field step 2 reads (docs/plans/vote-pr-c.md section 6)."""

    def sections(self) -> dict[str, ET.Element]:
        root = ET.parse(FIXTURES / "vote_links" / "chair-sections.xml").getroot()
        return {top.get("sitting"): top for top in root}

    def test_the_chair_section_of_18_237_names_its_drucksache(self) -> None:
        zp10 = self.sections()["18/237"]
        self.assertEqual(dip.called_drucksachen(zp10, heading="", speech_count=0), ["18/12639"])

    def test_a_section_with_reden_or_a_heading_stays_empty(self) -> None:
        # 19/197's headingless section filed under "Einzelplan 20" holds 15 Reden and names 19/24969.
        section = self.sections()["19/197"]
        self.assertEqual(dip.called_drucksachen(section, heading="", speech_count=15), [])
        self.assertEqual(dip.called_drucksachen(section, heading="", speech_count=0), ["19/24969"])
        self.assertEqual(dip.called_drucksachen(self.sections()["18/237"], heading="Zusatzpunkt 10", speech_count=0), [])

    def parsed(self) -> dict[str, Any]:
        xml = (FIXTURES / "protocol.xml").read_text(encoding="utf-8").replace(
            "  </sitzungsverlauf>",
            '    <tagesordnungspunkt top-id="Zusatzpunkt 3">\n      <p klasse="J">Zusatzpunkt 3. Abstimmung über den Antrag '
            'auf Drucksache 20/0777. <a href="https://dserver.bundestag.de/btd/20/001/2000124.pdf">20/124</a></p>\n'
            "    </tagesordnungspunkt>\n  </sitzungsverlauf>")
        return dip.parse_protocol_xml(xml)

    def test_the_parse_fills_the_field_for_every_item(self) -> None:
        parsed = self.parsed()
        fields = [dip.xml_top_fields(top) for top in parsed["agenda_items"]]
        self.assertEqual([item["called_drucksachen"] for item in fields], [[], [], ["20/0777"]])
        # The chair's numbers stay out of the printed Drucksachen.
        self.assertEqual([d["dokumentnummer"] for d in fields[2]["xml_drucksachen"]], ["20/124"])

    def test_the_parse_stamps_the_vote_inputs_version(self) -> None:
        summary = dip.contribution_summary(self.parsed()["agenda_items"])
        self.assertEqual(summary["vote_inputs_version"], vote_links.INPUTS_VERSION)


class VoteInputsStaleTests(unittest.TestCase):
    # Value: protects=a report parsed before the rule read called_drucksachen is re-read from its XML (cause "votes"), so step 2 never runs on a field the cached JSON lacks; fails_when=stale_causes ignores vote_inputs_version; why_new=PR C adds a parse field without a speech-rule bump (plan section 7); seam=stale_causes
    def test_a_report_without_the_vote_inputs_version_is_stale_for_votes(self) -> None:
        protocol = {"dokumentnummer": "21/7", "xml_url": "https://example.test/21-7.xml"}
        current = {"speech_kinds_version": speech_kinds.VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None, "vote_inputs_version": vote_links.INPUTS_VERSION}
        fresh = _support.stamp_reviewed({"protocol": dict(protocol), "validation_summary": dict(current)})
        self.assertEqual(build.stale_causes(fresh), ())
        for before in (None, 1):  # 1: parsed before a TOP's printed Drucksachen were read
            old = _support.stamp_reviewed({"protocol": dict(protocol), "validation_summary": {**current, "vote_inputs_version": before}})
            self.assertEqual(build.stale_causes(old), ("votes",), before)
        with self.assertRaises(build.CachedReportError) as caught:
            build.require_parsed_reports([{"report": old}])
        # pregate-literal: INPUTS_VERSION=1 the 1 is a count of reports; the version comes from the constant
        self.assertIn(f"1 predate the current inputs of the vote-link rule ({vote_links.INPUTS_VERSION}) (21/7)", str(caught.exception))  # pregate-literal: VERSION=21 the Wahlperiode of 21/7, not the speech rule
        self.assertNotIn("speech-counting rule", str(caught.exception))


class AttributeVotesTests(unittest.TestCase):
    def test_votes_go_under_their_tops_in_list_order_and_the_rest_to_the_sitting(self) -> None:
        votes = [vote("b", "Rente", "21/10"), vote("a", "Rente 2", "21/11"), vote("c", "Geschäftsordnungsantrag")]
        placed = vote_links.attribute_votes(report(copy.deepcopy(ITEMS), votes))
        self.assertEqual([v["id"] for v in placed["agenda_items"][0]["votes"]], ["b", "a"])
        self.assertEqual([v["id"] for v in placed["sitting_votes"]], ["c"])
        self.assertEqual(vote_links.placement_errors(placed), [])

    def test_a_stale_placement_moves_and_a_kept_copy_stays_the_same_object(self) -> None:
        stale = report(copy.deepcopy(ITEMS), [])
        kept = vote("1", "Rente", "21/10")
        wrong = vote("2", "Kanzlerwahl")
        stale["agenda_items"][0]["votes"] = [kept, wrong]  # 2 belongs under TOP 3 by its title
        self.assertEqual(vote_links.placement_errors(stale), [
            "vote 2 sits under TOP 1, which the rule does not link it to",
            "vote 2 is missing under TOP 3, which the rule links it to",
        ])
        vote_links.attribute_votes(stale)
        self.assertIs(stale["agenda_items"][0]["votes"][0], kept)
        self.assertEqual([v["id"] for v in stale["agenda_items"][0]["votes"]], ["1"])
        self.assertIs(stale["agenda_items"][2]["votes"][0], wrong)

    def test_a_fetched_vote_in_no_top_and_not_in_the_sitting_votes_is_named(self) -> None:
        lost = report(copy.deepcopy(ITEMS), [vote("c", "Geschäftsordnungsantrag")])
        self.assertEqual(vote_links.placement_errors(lost),
                         ["vote c is linked to no TOP and missing from sitting_votes"])
        self.assertEqual(vote_links.placement_errors(vote_links.attribute_votes(lost)), [])

    # Value: protects=persist's gate names a vote that sits in sitting_votes although the rule links it to a TOP (a reader of sitting_votes would show it twice); fails_when=placement_errors checks only what sitting_votes lacks; why_new=TODOS.md "Check that vote links are right" item 9; seam=none
    def test_a_linked_vote_that_also_sits_in_the_sitting_votes_is_named(self) -> None:
        both = report(copy.deepcopy(ITEMS), [])
        both["agenda_items"][0]["votes"] = [vote("1", "Rente", "21/10")]
        both["sitting_votes"] = [vote("1", "Rente", "21/10")]
        self.assertEqual(vote_links.placement_errors(both),
                         ["vote 1 is linked to a TOP and also sits in sitting_votes"])
        self.assertEqual(vote_links.placement_errors(vote_links.attribute_votes(both)), [])

    # Value: protects=one misplaced unlinked vote (held under a TOP, absent from sitting_votes) gives one error, so persist's first three errors cannot hide a third fault; fails_when=placement_errors names it as missing from sitting_votes and as sitting under the TOP; why_new=TODOS.md "Check that vote links are right" item 12; seam=none
    def test_one_misplaced_unlinked_vote_gives_one_error(self) -> None:
        misplaced = report(copy.deepcopy(ITEMS), [])
        misplaced["agenda_items"][0]["votes"] = [vote("c", "Geschäftsordnungsantrag")]
        self.assertEqual(vote_links.placement_errors(misplaced),
                         ["vote c sits under TOP 1, which the rule does not link it to"])

    def test_a_report_without_a_list_keeps_the_order_it_holds(self) -> None:
        carried = report(copy.deepcopy(ITEMS), [])
        carried["api_records"] = {}
        carried["agenda_items"][0]["votes"] = [vote("9", "Rente", "21/10"), vote("10", "Rente 2", "21/10")]
        vote_links.attribute_votes(carried)
        self.assertEqual([v["id"] for v in carried["agenda_items"][0]["votes"]], ["9", "10"])


def fixture_report() -> dict[str, Any]:
    """The fixture sitting: TOP 1 prints 20/123 and links 20/456; its vote 12345 shares 20/123."""
    return json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))


class TextCleanerTests(unittest.TestCase):
    # Value: protects=vote_links reads derive's public text cleaner, not a private name; fails_when=vote_links.py mentions derive._clean again; why_new=TODOS.md "Check that vote links are right" item 13; seam=none
    def test_vote_links_uses_no_private_name_of_derive(self) -> None:
        source = (Path(vote_links.__file__)).read_text(encoding="utf-8")
        self.assertNotIn("derive._", source)
        self.assertEqual(vote_links.norm_title("  Entwurf\xa0eines  Gesetzes! "), "entwurf eines gesetzes")


class PathsTests(unittest.TestCase):
    """Every path that places votes runs the rule (checklist class 1 and 2)."""

    def test_a_replay_without_xml_corrects_a_stale_placement(self) -> None:
        stale = fixture_report()
        moved = stale["agenda_items"][0]["votes"].pop()
        stale["agenda_items"][1]["votes"] = [moved]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            build.reparse_cached_xml(Path(tmp), [{"report": stale}])
        self.assertEqual([v["id"] for v in stale["agenda_items"][0]["votes"]], ["12345"])
        self.assertEqual(stale["agenda_items"][1]["votes"], [])

    # Value: protects=a vote cached with the misread number of "20/20/123" gets the Drucksache meant in every copy, and with it its TOP, by a replay alone; fails_when=only the list page parser is corrected, or the votes are placed before the correction; why_new=no replay corrected a vote's numbers; seam=none
    def test_a_replay_corrects_a_number_cached_with_its_wahlperiode_twice(self) -> None:
        report = fixture_report()
        [cached] = report["agenda_items"][0]["votes"]
        cached.update(document_numbers=["20/20", "20/999"], description="Antrag (Drucksache 20/20/123)")
        report["agenda_items"][0]["votes"] = []
        report["sitting_votes"] = [cached]
        records = report.setdefault("api_records", {})
        for key in ("roll_call_vote_candidates", "matched_roll_call_votes", "sitting_votes"):
            records[key] = [json.loads(json.dumps(cached))]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            self.assertIn("numbers", build.stale_causes(report))
            build.reparse_cached_xml(Path(tmp), [{"report": report}])
        self.assertNotIn("numbers", build.stale_causes(report))  # the misprint itself stays in the description
        [placed] = report["agenda_items"][0]["votes"]
        self.assertEqual(report["sitting_votes"], [])
        for copy_ in [placed, *(records[key][0] for key in ("roll_call_vote_candidates", "matched_roll_call_votes", "sitting_votes"))]:
            self.assertEqual(copy_["document_numbers"], ["20/123", "20/999"])

    # Value: protects=a misread number is corrected in a vote that already hangs on a TOP, the copy the vote links and the store read first; fails_when=_misread_votes walks only sitting_votes and api_records; why_new=the other E24 tests hold the vote in sitting_votes; seam=none
    def test_a_replay_corrects_a_misread_number_of_a_vote_under_its_top(self) -> None:
        report = fixture_report()
        [cached] = report["agenda_items"][0]["votes"]
        cached.update(document_numbers=["20/20"], description="Antrag (Drucksache 20/20/123)")
        self.assertIn("numbers", build.stale_causes(report))
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            build.reparse_cached_xml(Path(tmp), [{"report": report}])
        self.assertEqual([v["document_numbers"] for v in report["agenda_items"][0]["votes"]], [["20/123"]])

    # Value: protects=an online build judges the votes of every sitting it keeps by today's outcome rule, not only those it fetches; fails_when=stale_causes has no cause for the rule, so a store from before v0.49.37.0 exports 25 votes without an outcome; why_new=the rule had no version; seam=stale_causes, unparsed_reports with reparse_cached_xml (what the online build runs)
    def test_a_vote_judged_by_an_older_outcome_rule_is_judged_again(self) -> None:
        report = fixture_report()
        with contextlib.redirect_stderr(io.StringIO()):
            build.reparse_cached_xml(Path("/nonexistent"), [{"report": report}])
        self.assertNotIn("outcome", build.stale_causes(report))
        [vote] = report["agenda_items"][0]["votes"]
        judged = vote["result_raw"], vote["result_source"]
        self.assertNotIn(None, judged)
        for version in (None, dip.VOTE_OUTCOME_VERSION + 1):
            with self.subTest(version=version):
                report["validation_summary"]["vote_outcome_version"] = version
                vote.update(result_raw=None, result_source=None)
                self.assertIn("outcome", build.stale_causes(report))
                with contextlib.redirect_stderr(io.StringIO()):
                    build.reparse_cached_xml(Path("/nonexistent"), build.unparsed_reports([{"report": report}]))
                self.assertEqual((vote["result_raw"], vote["result_source"]), judged)
                self.assertNotIn("outcome", build.stale_causes(report))
        # A sitting without a vote has nothing to judge.
        report["validation_summary"]["vote_outcome_version"] = None
        report["agenda_items"][0]["votes"], report["sitting_votes"] = [], []
        report["api_records"] = {}
        self.assertNotIn("outcome", build.stale_causes(report))

    # Value: protects=the offline warning names the older outcome rule and the sitting as the reason a report is stale; fails_when=stale_clauses has no text for the "outcome" cause, so the warning gives no reason; why_new=stale_causes gained a cause and stale_clauses keeps its own list; seam=none
    def test_an_older_outcome_rule_is_named_in_the_stale_warning(self) -> None:
        report = fixture_report()  # has no version at all
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            build.warn_unparsed_reports([{"report": report}])
        self.assertIn(f"1 hold votes judged by an older rule for the outcome ({dip.VOTE_OUTCOME_VERSION}) ({report['protocol']['dokumentnummer']})", stderr.getvalue())

    # Value: protects=a misprint that stands only in a vote's topic or title is corrected too; fails_when=_misread_votes reads the description alone; why_new=every E24 test printed it in the description; seam=none
    def test_a_misprint_in_the_topic_or_the_title_alone_is_corrected(self) -> None:
        for field in ("topic", "title"):
            with self.subTest(field):
                report = fixture_report()
                [cached] = report["agenda_items"][0]["votes"]
                cached.update({"topic": "", "title": "", "description": "", "document_numbers": ["20/20"], field: "Antrag (Drucksache 20/20/123)"})
                dip.correct_listed_numbers(report)
                self.assertEqual(cached["document_numbers"], ["20/123"])

    # Value: protects=vote 532 names the Haushaltsgesetz 2018 (19/1700) and not the Kleine Anfrage 19/1077 the list misprints, read online or replayed, and no other vote loses 19/1077; fails_when=the misprint is not listed, or is applied to every vote; why_new=E24 read only a doubled Wahlperiode; seam=none
    def test_the_misprinted_number_of_vote_532_is_corrected(self) -> None:
        listed = (Path(__file__).parent / "fixtures" / "roll_call_list.html").read_text(encoding="utf-8").replace("20/123 und 20/456.", "19/1077, 19/1701.")
        for vote_id, meant in (("532", "19/1700"), ("12345", "19/1077")):
            with self.subTest(vote_id):
                numbers = dip.parse_roll_call_list_page(listed.replace("canvas-na-12345", f"canvas-na-{vote_id}"))[0]["document_numbers"]
                self.assertIn(meant, numbers)
                self.assertEqual(len({"19/1077", "19/1700"} & set(numbers)), 1)
                report = fixture_report()
                report["agenda_items"][0]["votes"][0].update(
                    id=vote_id, topic="", title="", document_numbers=["19/1077", "19/1701"], description="Einzelplan 14 (Drucksachen 19/1077, 19/1701)")
                self.assertEqual("numbers" in build.stale_causes(report), vote_id == "532")
                dip.correct_listed_numbers(report)
                self.assertEqual(report["agenda_items"][0]["votes"][0]["document_numbers"], [meant, "19/1701"])
                self.assertNotIn("numbers", build.stale_causes(report))

    # Value: protects=vote 611 names the Antrag 19/9956 the list prints as "19//9956", read online or replayed; fails_when=a number with a doubled slash is dropped, so the vote's Drucksachen lack it and DIP's decision on it proves no direction; why_new=E24 covered a doubled Wahlperiode and a wrong number, not a number the pattern does not see; seam=none
    def test_a_number_printed_with_a_doubled_slash_is_read(self) -> None:
        listed = (Path(__file__).parent / "fixtures" / "roll_call_list.html").read_text(encoding="utf-8").replace("20/123 und 20/456.", "19//9956 und 19/10722.")
        numbers = dip.parse_roll_call_list_page(listed)[0]["document_numbers"]
        self.assertLessEqual({"19/9956", "19/10722"}, set(numbers))
        report = fixture_report()
        report["agenda_items"][0]["votes"][0].update(
            topic="", title="", document_numbers=["19/10722"], description="UNIFIL (Drucksachen 19//9956 und 19/10722)")
        self.assertIn("numbers", build.stale_causes(report))
        dip.correct_listed_numbers(report)
        self.assertEqual(report["agenda_items"][0]["votes"][0]["document_numbers"], ["19/10722", "19/9956"])
        self.assertNotIn("numbers", build.stale_causes(report))

    # Value: protects=the offline warning names the misread vote number and its sitting as the reason a report is stale; fails_when=stale_clauses has no text for the "numbers" cause, so the warning gives no reason; why_new=stale_causes gained a cause and stale_clauses keeps its own list; seam=none
    def test_a_misread_number_is_named_in_the_stale_warning(self) -> None:
        report = fixture_report()
        report["agenda_items"][0]["votes"][0].update(document_numbers=["20/20"], description="Antrag (Drucksache 20/20/123)")
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            build.warn_unparsed_reports([{"report": report}])
        self.assertIn(f"1 hold a vote's Drucksache number misread (docs/source-errors.md, E24) ({report['protocol']['dokumentnummer']})", stderr.getvalue())

    # Value: protects=a re-parse that adds a TOP places a vote under it when the rule links it there (step 2 reads the parse field of the added TOP); fails_when=reparse_cached_xml attributes before the re-parse adds the TOP, or the added TOP lacks called_drucksachen; why_new=TODOS "Check that vote links are right" item 8; seam=none
    def test_a_reparse_that_adds_a_top_places_the_vote_under_it(self) -> None:
        import test_reden_outside_tops as outside

        xml = outside.source("18-49")
        cached = outside.report_before_adoption(xml)  # only "Einzelplan 07"; the re-parse adopts three TOPs before it
        for item in cached["agenda_items"]:
            item["votes"] = []
        budget = vote("v", "Haushaltsgesetz 2015")
        cached["sitting_votes"] = [budget]
        self.assertEqual(vote_links.links(cached)["v"], ({}, "none"))
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            path = build.xml_cache_path(Path(tmp), "18/49")
            path.parent.mkdir(parents=True)
            path.write_text(xml, encoding="utf-8")
            self.assertEqual(build.reparse_cached_xml(Path(tmp), [{"report": cached}]), 1)
        self.assertEqual(cached["agenda_items"][0]["top_id"], "Tagesordnungspunkt 1")
        self.assertEqual([[v["id"] for v in item["votes"]] for item in cached["agenda_items"]], [["v"], [], [], []])
        self.assertEqual(cached["sitting_votes"], [])
        self.assertEqual(vote_links.placement_errors(cached), [])

    # Value: protects=a carried-forward TOP cannot restore a link the rule no longer makes; fails_when=reuse_existing_dossier_enrichments copies previous["votes"] and nothing re-attributes; why_new=checklist class 2 named this path in the plan; seam=none
    def test_the_carry_forward_cannot_restore_a_link_the_rule_no_longer_makes(self) -> None:
        cached = fixture_report()
        fresh = fixture_report()
        fresh["agenda_items"][0]["votes"] = []
        # This run's TOP 1 no longer prints or links the vote's Drucksache.
        fresh["agenda_items"][0]["xml_drucksachen"] = []
        fresh["agenda_items"][0]["api"]["linked_drucksachen"] = []
        build.reuse_existing_dossier_enrichments(fresh, cached, votes=True, profiles=False)
        self.assertEqual(fresh["agenda_items"][0]["votes"], [])
        self.assertEqual([v["id"] for v in fresh["sitting_votes"]], ["12345"])


class OnlineReplayParityTests(unittest.TestCase):
    """One sitting built online, and its report from before printed numbers were read, replayed."""

    XML = (FIXTURES / "protocol.xml").read_text(encoding="utf-8").replace(
        "  </sitzungsverlauf>",
        '    <tagesordnungspunkt top-id="Zusatzpunkt 3">\n      <p klasse="T_NaS">Beratung des Antrags</p>\n'
        '      <p klasse="T_Drs">Drucksachen 20/777, 20/778</p>\n    </tagesordnungspunkt>\n  </sitzungsverlauf>')

    def online(self, *numbers: str, vote_scan_pages: int = 5) -> dict[str, Any]:
        """The sitting as an online build makes it, with one listed vote per number."""
        from argparse import Namespace
        from test_vote_acquisition import FakeClient, fake_detail, list_page, paged

        pages = [list_page(*((str(index), "15.05.2024", number) for index, number in enumerate(numbers, 1)),
                           ("99", "14.05.2024", "20/1"))]
        protocol = {"id": "x", "dokumentnummer": "20/999", "datum": "2024-05-15",
                    "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/20/20999.xml"}}
        with mock.patch.object(dip, "load_local_env"), mock.patch.object(dip, "ApiClient", return_value=FakeClient()), \
                mock.patch.object(dip, "fetch_text", return_value=self.XML), \
                mock.patch.object(dip, "fetch_html", side_effect=paged(pages)), \
                mock.patch.object(dip, "fetch_roll_call_vote_detail", side_effect=fake_detail), \
                contextlib.redirect_stderr(io.StringIO()):
            return dip.build_report(Namespace(api_key="k", sleep=0, person_limit=0, limit_tops=None, vote_scan_pages=vote_scan_pages), protocol)

    def before_the_change(self, *numbers: str) -> dict[str, Any]:
        with mock.patch.object(dip, "top_drucksachen", side_effect=lambda top, sitting: dip.extract_drucksachen(top)), \
                mock.patch.object(vote_links, "INPUTS_VERSION", 1):  # pregate-literal: INPUTS_VERSION=1 the old version this report was parsed with, on purpose
            return json.loads(json.dumps(self.online(*numbers)))

    def replay(self, cached: dict[str, Any]) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            path = build.xml_cache_path(Path(tmp), "20/999")
            path.parent.mkdir(parents=True)
            path.write_text(self.XML, encoding="utf-8")
            self.assertEqual(build.reparse_cached_xml(Path(tmp), [{"report": cached}]), 1)
        return cached

    # Value: protects=a replay that has the sitting's cached XML corrects a misread vote number before it places the vote (vote 746 has its XML); fails_when=correct_listed_numbers runs only in the no-XML branch, or after attribute_votes; why_new=both E24 replay tests run without cached XML; seam=none
    def test_a_replay_with_xml_corrects_a_misread_number_before_placing_the_vote(self) -> None:
        cached = json.loads(json.dumps(self.online("20/777")))
        records = cached["api_records"]
        copies = [*(v for top in cached["agenda_items"] for v in top["votes"]), *cached["sitting_votes"],
                  *records["roll_call_vote_candidates"], *records["matched_roll_call_votes"], *(records.get("sitting_votes") or [])]
        for copy_ in copies:
            copy_.update(document_numbers=["20/20"], description="Antrag (Drucksache 20/20/777)")
        vote_links.attribute_votes(cached)
        self.assertEqual([v["id"] for v in cached["sitting_votes"]], ["1"])
        self.replay(cached)
        [placed] = cached["agenda_items"][-1]["votes"]
        self.assertEqual((placed["id"], placed["document_numbers"]), ("1", ["20/777"]))
        self.assertEqual(cached["sitting_votes"], [])
        self.assertNotIn("numbers", build.stale_causes(cached))

    def stated(self, sitting: dict[str, Any]) -> dict[str, Any]:
        summary = sitting["validation_summary"]
        return {
            "links": vote_links.links(sitting),
            "placed": [[v["id"] for v in top["votes"]] for top in sitting["agenda_items"]],
            "sitting": [v["id"] for v in sitting["sitting_votes"]],
            "drucksachen": (summary["xml_drucksache_count"], summary["tops_with_xml_drucksachen"]),
            "unmatched": (summary["unmatched_roll_call_vote_count"], sitting["api_records"]["unmatched_roll_call_vote_ids"]),
            "warnings": sitting["warnings"],
            "votes complete": facts.completeness_from_reports([sitting])["20/999"]["votes"] is None,
        }

    # Value: protects=a replay says of a sitting's votes what an online build says, the links and every figure derived from them; fails_when=reparse_cached_xml keeps the unmatched count, ids and warning (18/115 showed its linked votes and still said none matched) or the Drucksachen count of the old parse; why_new=printed numbers move links on a replay; seam=build_report, reparse_cached_xml
    def test_a_replay_of_an_old_report_states_what_an_online_build_states(self) -> None:
        for numbers, unmatched, complete in ((("20/777",), [], True), (("20/777", "20/4000"), ["2"], False),
                                             (("20/4000", "20/4001"), ["1", "2"], False)):
            with self.subTest(numbers=numbers):
                online = self.stated(self.online(*numbers))
                old = self.before_the_change(*numbers)
                self.assertEqual(old["validation_summary"]["unmatched_roll_call_vote_count"], len(numbers))
                self.assertEqual(self.stated(self.replay(old)), online)
                self.assertEqual(online["unmatched"], (len(unmatched), unmatched))
                self.assertEqual(online["drucksachen"], (2, 1))
                self.assertEqual(online["votes complete"], complete)
        self.assertEqual(online["links"]["1"], ({}, "none"))
        self.assertEqual(self.stated(self.online("20/777"))["links"]["1"], ({2: "drucksache_xml"}, "match"))

    def test_a_carried_report_without_a_candidate_list_restates_from_its_votes(self) -> None:
        old = self.before_the_change("20/777", "20/4000")
        old["api_records"]["roll_call_vote_candidates"] = []
        stated = self.stated(self.replay(old))
        self.assertEqual(stated["unmatched"], (1, ["2"]))
        self.assertEqual([w for w in stated["warnings"] if "passte" in w],
                         ["1 von 2 namentlichen Abstimmungen dieses Sitzungsdatums passten per Drucksachennummer oder Titel zu keinem TOP."])

    # Value: protects=an online build without a vote scan says of the votes it carries what a replay says; fails_when=the prior unmatched count is copied over votes this run placed again, so facts call a linked sitting incomplete until the next --repersist; why_new=printed numbers link carried votes; seam=reuse_existing_dossier_enrichments, annotate_report_acquisition
    def test_a_build_without_a_scan_restates_the_votes_it_carries(self) -> None:
        for numbers, unmatched in ((("20/777",), []), (("20/777", "20/4000"), ["2"])):
            with self.subTest(numbers=numbers):
                old = self.before_the_change(*numbers)
                fresh = self.online(*numbers, vote_scan_pages=0)
                build.reuse_existing_dossier_enrichments(fresh, old, votes=True, profiles=False)
                build.annotate_report_acquisition(fresh, old, vote_scan_pages=0, profile_resolver=None, summary_mode="off")
                stated = self.stated(fresh)
                self.assertEqual(stated["unmatched"], (len(unmatched), unmatched))
                self.assertEqual(stated, self.stated(self.replay(json.loads(json.dumps(old)))))

    # Value: protects=a replay restates the unmatched votes of a sitting whose XML is not cached too; fails_when=only the re-parsed branch of reparse_cached_xml restates them; why_new=sibling path of the replay; seam=reparse_cached_xml
    def test_a_replay_without_a_cached_xml_restates_the_votes_too(self) -> None:
        report = json.loads(json.dumps(self.online("20/777")))
        report["validation_summary"]["unmatched_roll_call_vote_count"] = 1
        report["api_records"]["unmatched_roll_call_vote_ids"] = ["1"]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build.reparse_cached_xml(Path(tmp), [{"report": report}]), 0)
        self.assertEqual(self.stated(report)["unmatched"], (0, []))

    # Value: protects=a listed vote whose details could not be fetched stays matched on a replay, as online; fails_when=the replay counts only the votes placed under a TOP; why_new=restate_unmatched_votes reads the placement; seam=restate_unmatched_votes
    def test_a_listed_vote_without_details_counts_by_the_rule(self) -> None:
        old = self.before_the_change("20/777", "20/4000")
        for holder in (old, old["api_records"]):
            holder["sitting_votes"] = []
        old["api_records"]["matched_roll_call_votes"] = []
        self.assertEqual(self.stated(self.replay(old))["unmatched"], (1, ["2"]))


class CarryForwardRepeatedTopTests(unittest.TestCase):
    # Value: protects=a no-scan run keeps every cached vote of a sitting whose TOP id repeats (20/152 "Tagesordnungspunkt I" twice); fails_when=the carry-forward keys cached TOPs by top_id, so the last occurrence wins and the first one's votes are lost; why_new=TODOS "Check that vote links are right" item 4; seam=none
    def test_the_votes_of_both_occurrences_of_a_top_id_carry_forward(self) -> None:
        def sitting() -> dict[str, Any]:
            first = {**item(1, "Zweite Beratung Haushalt", printed=["20/1"]), "top_id": "Tagesordnungspunkt I"}
            second = {**item(2, "Dritte Beratung Haushalt", printed=["20/2"]), "top_id": "Tagesordnungspunkt I"}
            return {"agenda_items": [first, second], "sitting_votes": [], "api_records": {}}
        cached = sitting()
        cached["agenda_items"][0]["votes"] = [vote("a", "Haushalt", "20/1")]
        cached["agenda_items"][1]["votes"] = [vote("b", "Haushalt", "20/2")]
        fresh = sitting()
        build.reuse_existing_dossier_enrichments(fresh, cached, votes=True, profiles=False)
        self.assertEqual([[v["id"] for v in it["votes"]] for it in fresh["agenda_items"]], [["a"], ["b"]])
        self.assertEqual(fresh["sitting_votes"], [])
        self.assertEqual(vote_links.placement_errors(fresh), [])


class ChokePointTests(unittest.TestCase):
    # Value: protects=a kept report whose cached placement predates the rule persists with the rule's placement instead of stopping the build (deferred item 1); fails_when=rebuild_database_from_entries persists entries as loaded; why_new=PR C changes the rule, and an online run re-reads only stale reports; seam=rebuild_database_from_entries
    def test_a_kept_report_with_an_old_placement_persists_the_rule_s(self) -> None:
        stale = _support.stamp_reviewed(fixture_report())
        stale.setdefault("validation_summary", {})["speech_kinds_version"] = speech_kinds.VERSION
        stale.setdefault("validation_summary", {})["cut_rule_version"] = protocol_cut.CUT_RULE_VERSION
        stale.setdefault("validation_summary", {}).setdefault("protocol_cut", None)
        stale["agenda_items"][1]["votes"] = stale["agenda_items"][0]["votes"]
        stale["agenda_items"][0]["votes"] = []
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            path = Path(tmp) / "pulse.sqlite"
            build.rebuild_database_from_entries(path, [{"report": stale}])
            conn = sqlite3.connect(path)
            try:
                rows = conn.execute("SELECT ai.item_index, aiv.vote_id FROM agenda_item_votes aiv "
                                    "JOIN agenda_items ai ON ai.id = aiv.agenda_item_id").fetchall()
            finally:
                conn.close()
        self.assertEqual(rows, [(1, "12345")])

    # Value: protects=a dossier rendered from the cached JSON without a persist shows the rule's placement, as the store does (plan section 7, item 3); fails_when=load_existing_detail_entries hands on the cached placement; why_new=the offline render without --repersist only warns about stale reports; seam=load_existing_detail_entries
    def test_a_loaded_report_carries_the_rule_s_placement(self) -> None:
        stale = fixture_report()
        stale["agenda_items"][1]["votes"] = stale["agenda_items"][0]["votes"]
        stale["agenda_items"][0]["votes"] = []
        number = stale["protocol"]["dokumentnummer"]
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            data.mkdir()
            (data / f"plenarprotokoll-{number.replace('/', '-')}.json").write_text(json.dumps(stale), encoding="utf-8")
            [entry] = build.load_existing_detail_entries(Path(tmp), [{"dokumentnummer": number}])
        self.assertEqual([[v["id"] for v in it["votes"]] for it in entry["report"]["agenda_items"]], [["12345"], []])


class PersistBasisTests(unittest.TestCase):
    def store(self, built: dict[str, Any]) -> list[tuple]:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                with conn:
                    pulse_store.persist_report(conn, built)
                return [tuple(row) for row in conn.execute(
                    "SELECT ai.item_index, aiv.vote_id, aiv.basis FROM agenda_item_votes aiv "
                    "JOIN agenda_items ai ON ai.id = aiv.agenda_item_id ORDER BY ai.item_index, aiv.vote_id")]
            finally:
                conn.close()

    def test_each_basis_is_persisted(self) -> None:
        built = fixture_report()
        base = built["agenda_items"][0]["votes"][0]
        built["agenda_items"][0]["votes"].append({**copy.deepcopy(base), "id": "v-dip", "document_numbers": ["20/456"]})
        built["agenda_items"][1]["votes"] = [{**copy.deepcopy(base), "id": "v-title", "document_numbers": [], "title": "Fragestunde"}]
        self.assertEqual(self.store(built), [(1, "12345", "drucksache_xml"), (1, "v-dip", "drucksache_vorgang"),
                                             (2, "v-title", "title")])

    def test_the_deciding_step_is_persisted_per_vote(self) -> None:
        built = fixture_report()
        base = built["agenda_items"][0]["votes"][0]
        built["sitting_votes"] = [{**copy.deepcopy(base), "id": "v-none", "document_numbers": [], "title": "Nichts"}]
        built["agenda_items"][1]["heading"] = "Einzelplan 04 Bundeskanzleramt"
        built["agenda_items"][1]["votes"] = [{**copy.deepcopy(base), "id": "v-plan", "document_numbers": [],
                                              "title": "Haushalt", "description": "Einzelplan 04"}]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                with conn:
                    pulse_store.persist_report(conn, built)
                steps = dict(conn.execute("SELECT id, top_link_step FROM votes"))
                bases = dict(conn.execute("SELECT vote_id, basis FROM agenda_item_votes"))
            finally:
                conn.close()
        self.assertEqual(steps, {"12345": "match", "v-none": "none", "v-plan": "einzelplan"})
        self.assertEqual(bases, {"12345": "drucksache_xml", "v-plan": "einzelplan"})

    def test_the_step_check_refuses_another_value_and_the_new_bases_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                table = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'agenda_item_votes'").fetchone()[0]
                self.assertIn("'einzelplan', 'drucksache_call'", table)
                with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK"):
                    conn.execute("INSERT INTO votes(id, top_link_step, created_at, updated_at) VALUES ('v', 'moved', 'x', 'x')")
                # C2's columns exist, empty (docs/plans/vote-pr-c.md section 9).
                self.assertIn("review_note", {row[1] for row in conn.execute("PRAGMA table_info(agenda_item_votes)")})
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM vote_link_reviews").fetchone()[0], 0)
            finally:
                conn.close()

    def test_a_schema_14_store_without_the_step_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                conn.execute("ALTER TABLE votes DROP COLUMN top_link_step")
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema"):
                    pulse_store.require_current_schema(conn)
            finally:
                conn.close()
        self.assertEqual(pulse_store.SCHEMA_VERSION, 27)

    def test_persist_refuses_a_placement_the_rule_does_not_make(self) -> None:
        built = fixture_report()
        built["agenda_items"][1]["votes"] = built["agenda_items"][0]["votes"]
        with self.assertRaisesRegex(ValueError, "vote 12345 sits under .*Fragestunde|vote 12345 sits under"):
            self.store(built)

    def test_a_store_without_the_basis_column_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                conn.execute("ALTER TABLE agenda_item_votes DROP COLUMN basis")
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema"):
                    pulse_store.require_current_schema(conn)
            finally:
                conn.close()

    def test_the_basis_check_refuses_another_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK"):
                    conn.execute("INSERT INTO agenda_item_votes(agenda_item_id, vote_id, basis) VALUES ('a', 'v', 'placed')")
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
