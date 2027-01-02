"""A reading DIP's pages place on no Tagesordnungspunkt, placed by the Drucksache it is about."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _site_store_fixture as store_fixture
import _support  # noqa: F401
import build_site as build
import derive
import paper_links
import politikfelder as pf
import validate_dip_protocol as dip
import vote_links


def position(number: str, *, step: str = "3. Beratung", typ: str = "Gesetzgebung", pages: tuple[int, int] = (111, 111), vorgang: str = "") -> dict[str, Any]:
    return {"id": f"p{number}", "vorgang_id": vorgang or f"v{number}", "vorgangstyp": typ, "vorgangsposition": step, "titel": f"Gesetz {number}",
            "fundstelle": {"dokumentnummer": "20/9", "anfangsseite": pages[0], "endseite": pages[1]}}


def item(index: int, *numbers: str, reden: int = 4, pages: tuple[int, int] | None = (100, 110), held: tuple[dict[str, Any], ...] = ()) -> dict[str, Any]:
    return {"index": index, "top_id": f"Tagesordnungspunkt {index}", "heading": f"TOP {index}", "xml_speech_count": reden,
            "page_range": {"start": {"page": pages[0]}, "end": {"page": pages[1]}} if pages else {"start": None, "end": None},
            "xml_drucksachen": [{"dokumentnummer": number, "url": None} for number in numbers],
            "api": {"positions": list(held), "linked_drucksachen": [], "raw": {"positions": list(held), "activities": []}}}


def rede(name: str, page: int, quadrant: str = "B") -> dict[str, Any]:
    """A stored Rede of an item."""
    return {"source_page": {"page": page, "quadrant": quadrant}, "speaker": {"display_name": f"Dr. {name}"}}


def named(name: str, page: int, quadrant: str = "B") -> dict[str, Any]:
    """The same Rede as DIP lists it with the position."""
    return {"aktivitaetsart": "Rede", "titel": f"Dr. {name}, MdB, CDU/CSU", "seite": f"{page}{quadrant}", "anfangsseite": page, "anfangsquadrant": quadrant}


def report(items: list[dict[str, Any]], *positions: dict[str, Any]) -> dict[str, Any]:
    return {"protocol": {"dokumentnummer": "20/9", "datum": "2022-01-20"}, "agenda_items": items, "api_records": {"vorgangspositionen": list(positions)}}


def placed(entry: dict[str, Any], papers: dict[str, set[str]]) -> dict[int, list[str]]:
    paper_links.place(entry, papers)
    return {top["index"]: [p["id"] for p in top["api"]["positions"]] for top in entry["agenda_items"] if top["api"]["positions"]}


class PlaceTests(unittest.TestCase):
    # Value: protects=the third reading that ends a debate, and a reading of an item nobody spoke to, stand on the Tagesordnungspunkt that prints their own paper, so the page of a Gesetz links to its debate; fails_when=only shared pages count, which leaves 1,004 third readings and 1,863 readings without Reden on no item; why_new=898 of 2,420 Gesetze stood on no item; seam=none
    def test_a_reading_goes_to_the_only_item_that_prints_its_paper(self) -> None:
        entry = report([item(1, "20/1"), item(2, "20/2", reden=0, pages=None), item(3, "20/3")],
                       position("1"), position("2", step="Beratung", typ="Antrag", pages=(300, 300)), position("9"))
        self.assertEqual(placed(entry, {"v1": {"20/1"}, "v2": {"20/2"}, "v9": {"20/9"}}), {1: ["p1"], 2: ["p2"]})
        self.assertTrue(entry["agenda_items"][0]["api"]["positions"][0]["by_paper"])

    def test_a_debate_on_the_agenda_does_not_take_a_reading_from_the_item_that_prints_its_paper(self) -> None:
        """21/109: DIP names the second part of the second reading, with its votes, for the speakers on the agenda."""
        reading = position("1", step="2. Beratung")
        agenda = {**item(2, held=(reading,), pages=(111, 112)), "top_id": "Zur Geschäftsordnung", "heading": ""}
        self.assertEqual(placed(report([item(1, "20/1"), agenda], reading), {"v1": {"20/1"}}), {1: ["p1"], 2: ["p1"]})

    # Value: protects=no Rede is counted for a Vorgang it was not about; fails_when=a reading far from the item's Reden, one before them, or one whose paper two items print is placed; why_new=in 19/236 one item with one Rede prints 265 papers; seam=none
    def test_a_reading_away_from_the_reden_or_with_two_items_stays_out(self) -> None:
        entry = report([item(1, "20/1", "20/2", "20/3", "20/4"), item(2, "20/4", reden=0)],
                       position("1", pages=(112, 112)), position("2", pages=(113, 113)), position("3", pages=(99, 99)), position("4"))
        self.assertEqual(placed(entry, {f"v{n}": {f"20/{n}"} for n in range(1, 5)}), {1: ["p1"]})

    # Value: protects=no page of a Gesetz or Antrag counts Reden on another subject: where the speakers DIP names for a reading spoke at another item, the printed paper does not decide; fails_when=the only item that prints the paper takes the reading all the same; why_new=18/89 printed the paper of the Institut für Menschenrechte under the GVVG debate, 18/33 an Antrag one Zusatzpunkt early; seam=none
    def test_an_item_loses_a_reading_whose_speakers_spoke_elsewhere(self) -> None:
        for typ in ("Gesetzgebung", "Antrag"):
            for reden in (4, 0):
                with self.subTest(typ=typ, reden=reden):
                    printing, spoken = item(1, "20/1", reden=reden), {**item(2, pages=(111, 115)), "speeches": [rede("Strässer", 112)]}
                    reading = {**position("1", step="Beratung", typ=typ, pages=(110, 115)), "aktivitaet_anzeige": [named("Strässer", 112)]}
                    self.assertEqual(placed(report([printing, spoken], reading), {"v1": {"20/1"}}), {})
                    printing["speeches"] = [rede("Strässer", 112)]
                    self.assertEqual(placed(report([printing, item(2)], reading), {"v1": {"20/1"}}), {1: ["p1"]})
        unknown = {**position("1"), "aktivitaet_anzeige": [named("Nirgends", 112)]}
        self.assertEqual(placed(report([item(1, "20/1"), {**item(2), "speeches": [rede("Strässer", 112)]}], unknown), {"v1": {"20/1"}}), {1: ["p1"]})

    # Value: protects=no page of a Gesetz or Antrag counts the Reden of a collective item that DIP names for other Vorgänge only; fails_when=a reading right after such Reden is placed, or one of a joint debate is refused because DIP cut the Rede's list after four Vorgänge; why_new=20/188 TOP 40 gave the page of a Passgesetz three speakers on a supervisory board and a petition, six links in three sittings; seam=none
    def test_reden_on_other_vorgaenge_only_keep_a_reading_out(self) -> None:
        def entry(*steps: str, count: int | None = None) -> dict[str, Any]:
            activity = {"aktivitaetsart": "Rede", "titel": "Dr. Strässer, MdB, SPD", "fundstelle": {"anfangsseite": 105, "anfangsquadrant": "B", "seite": "105B"},
                        "vorgangsbezug": [{"id": step, "vorgangsposition": "Beratung"} for step in steps], "vorgangsbezug_anzahl": count or len(steps)}
            entry = report([{**item(1, "20/1", "20/2"), "speeches": [rede("Strässer", 105), rede("Nirgends", 107)]}], position("1"))
            entry["api_records"]["aktivitaeten"] = [activity]
            return entry
        papers = {"v1": {"20/1"}}
        self.assertEqual(placed(entry("v2"), papers), {})
        self.assertEqual(placed(entry("v2", "v1"), papers), {1: ["p1"]})
        self.assertEqual(placed(entry("v2", "v3", "v4", "v5", count=6), papers), {1: ["p1"]})
        self.assertEqual(placed(entry(), papers), {1: ["p1"]})

    # Value: protects=a motion on the agenda and a changed referral are no debate of the Gesetz they name, and the decision on one Einzelplan is not that on the whole budget; fails_when=every kind of position is placed; why_new=a Geschäftsordnungsantrag prints the numbers of the item it asks for, and 20/39 put Einzelplan 01 to 03 on the Haushaltsgesetz; seam=none
    def test_only_a_beratung_is_placed(self) -> None:
        steps = ("Geschäftsordnungsantrag zur Beratung", "Änderung der Ausschussüberweisung", None)
        entry = report([item(1, "20/1")], *({**position("1", step=step), "id": str(step)} for step in steps), position("1", typ="Kleine Anfrage"))
        self.assertEqual(placed(entry, {"v1": {"20/1"}}), {})
        einzelplan = {**position("1", step="2. Beratung (Einzelpläne)"), "abstract": "Epl 01 - Bundespräsident und Bundespräsidialamt"}
        self.assertEqual(placed(report([item(1, "20/1", reden=0)], einzelplan), {"v1": {"20/1"}}), {})
        referred = report([item(1, "20/1", reden=0)], position("1", step="Ausschussüberweisung", typ="Antrag"))
        self.assertEqual(placed(referred, {"v1": {"20/1"}}), {1: ["p1"]})

    # Value: protects=a position DIP's pages place keeps its item, and a second run, or a run whose lists changed, leaves no link behind; fails_when=the pass adds to its own result; why_new=the pass runs at every build over reports that already hold its links; seam=none
    def test_a_second_run_starts_over(self) -> None:
        held = position("1", pages=(100, 105))
        entry = report([item(1, held=(held,)), item(2, "20/1", "20/2")], held, position("2"))
        papers = {"v1": {"20/1"}, "v2": {"20/2"}}
        self.assertEqual(placed(entry, papers), {1: ["p1"], 2: ["p2"]})
        before = copy.deepcopy(entry)
        self.assertEqual((placed(entry, papers), entry), ({1: ["p1"], 2: ["p2"]}, before))
        self.assertEqual(placed(entry, {}), {1: ["p1"]})

    # Value: protects=a sitting says on every replay that an item got no position by its pages, also when the last build placed one there by its paper; fails_when=the count of the page matching reads the placed positions; why_new=48 of 813 sittings lost the warning on their second replay; seam=rematch_dip_records, which each replay runs before the pass
    def test_a_second_replay_states_the_same_warnings(self) -> None:
        spoken = {**item(1, "20/1"), "speeches": [rede("Strässer", 105)]}
        entry = report([spoken, item(2, "20/2", reden=0, pages=None)], position("2", step="Beratung", typ="Antrag"),
                       {**position("1", step="2. Beratung", pages=(100, 110)), "aktivitaet_anzeige": [named("Strässer", 105)]},
                       {**position("1"), "id": "p1-3"})
        for top in entry["agenda_items"]:
            top["api"].update(activities_count=1)
        states = []
        for _replay in range(2):
            dip.rematch_dip_records(entry, [(top, top) for top in entry["agenda_items"]], {})
            self.assertEqual(placed(entry, {"v1": {"20/1"}, "v2": {"20/2"}}), {1: ["p1", "p1-3"], 2: ["p2"]})
            states.append((entry["warnings"], dict(entry["validation_summary"])))
        self.assertEqual(states[0][0], [dip.NO_POSITION_WARNING, dip.NO_ACTIVITY_WARNING])
        self.assertEqual(states[1], states[0])

    # Value: protects=a reading whose Reden DIP names is a debated one also where its paper placed it first, so votes and Politikfelder read it; fails_when=the report counts as up to date, or the replay keeps the mark of the paper link; why_new=the pages of 10 readings' Reden still await correction, and a corrected one turns a paper link into a debated reading; seam=rematch_dip_records, which each replay runs before the pass
    def test_a_reading_with_its_reden_loses_the_mark_of_the_paper_link(self) -> None:
        reading = {**position("1", step="2. Beratung", pages=(100, 110)), "aktivitaet_anzeige": [named("Strässer", 105)]}
        entry = report([{**item(1, "20/1"), "speeches": [rede("Strässer", 107)]}], reading)
        [top] = entry["agenda_items"]
        top["api"].update(activities_count=1)
        self.assertEqual(placed(entry, {"v1": {"20/1"}}), {1: ["p1"]})
        self.assertFalse(dip.lacks_spoken_readings(entry))
        top["speeches"] = [rede("Strässer", 105)]
        self.assertTrue(dip.lacks_spoken_readings(entry))
        dip.rematch_dip_records(entry, [(top, top)], {})
        self.assertEqual(placed(entry, {"v1": {"20/1"}}), {1: ["p1"]})
        self.assertEqual([p["id"] for p in derive.matched_positions(top)], ["p1"])
        self.assertFalse(dip.lacks_spoken_readings(entry))

    # Value: protects=the links move no vote and no Politikfeld, which read the printed numbers themselves; fails_when=agenda_procedures or the vote rule reads a placed position; why_new=both read api.positions; seam=none
    def test_votes_and_politikfelder_do_not_read_the_link(self) -> None:
        entry = report([item(1, "20/1")], position("1"))
        vote = {"id": "7", "title": "Gesetz 1", "description": "", "document_numbers": []}
        before = (derive.agenda_procedures(entry["agenda_items"][0]), vote_links.top_links(entry["agenda_items"], [vote]))
        placed(entry, {"v1": {"20/1"}})
        self.assertEqual((derive.agenda_procedures(entry["agenda_items"][0]), vote_links.top_links(entry["agenda_items"], [vote])), before)
        self.assertEqual([[p["id"] for p in positions] for positions in vote_links.item_positions(entry["agenda_items"])], [["p1"]])


class OwnPaperTests(unittest.TestCase):
    # Value: protects=the paper of a Vorgang is its own Antrag or Gesetzentwurf from the DIP lists, and for a sitting the lists do not reach the number cache answers; fails_when=a Beschlussempfehlung on many Anträge counts as the paper of each although the lists name their own, or a new sitting gets no link until the lists are staged; why_new=two sources; seam=the staged lists on disk
    def test_the_lists_name_the_own_paper_and_the_number_cache_fills_in(self) -> None:
        cache = pf.empty_cache()
        cache["dokumentnummern"] = {"20/1": ["v1"], "20/5": ["v1", "v3"], "20/3": ["v3"]}
        entry = report([item(1)], position("1"), position("2", typ="Antrag"), position("3", typ="Antrag"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "wp20"
            folder.mkdir()
            rows = [("v1", "20/1", "Gesetzentwurf", "BT"), ("v1", "7/22", "Gesetzentwurf", "BR"), ("v1", "20/5", "Beschlussempfehlung", "BT"), ("v2", "20/2", "Antrag", "BT")]
            (folder / "drucksachen-2022-01-01_2022-01-31.json").write_text(json.dumps({"positions": [
                {"compact": {"vorgang_id": vorgang, "dokumentnummer": number, "drucksachetyp": kind, "herausgeber": issuer}} for vorgang, number, kind, issuer in rows]}))
            self.assertEqual(paper_links.own_papers([entry], Path(tmp), cache), {"v1": {"20/1"}, "v2": {"20/2"}, "v3": {"20/3", "20/5"}})
        self.assertEqual(paper_links.own_papers([entry], None, None), {})


class RebuildTests(unittest.TestCase):
    # Value: protects=every build writes the paper links to the download, after the positions the pages match, and says how many it placed; fails_when=the rebuild skips the pass, or drops the staged DIP lists or the Vorgang cache on the way to it; why_new=the rule was tested on reports only; seam=rebuild_database_from_entries
    def test_a_rebuild_stores_the_links_after_the_matched_positions(self) -> None:
        held = position("8", pages=(100, 105))
        entry = report([item(1, "20/1", "20/3", held=(held,))], position("1"), position("3"), held)
        cache = pf.empty_cache()
        cache["dokumentnummern"] = {"20/3": ["v3"]}
        with tempfile.TemporaryDirectory() as tmp:
            database = store_fixture.store_path(Path(tmp) / "site")
            folder = Path(tmp) / "bulk" / "wp20"
            folder.mkdir(parents=True)
            (folder / "drucksachen-2022-01-01_2022-01-31.json").write_text(json.dumps({"positions": [
                {"compact": {"vorgang_id": "v1", "dokumentnummer": "20/1", "drucksachetyp": "Gesetzentwurf", "herausgeber": "BT"}}]}))
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                build.rebuild_database_from_entries(database, store_fixture.persistable([{"report": entry}]), vorgang_cache=cache, dip_bulk_dir=folder.parent)
            with contextlib.closing(sqlite3.connect(database)) as store:
                links = store.execute("SELECT proceeding_position_id FROM agenda_item_positions ORDER BY rank").fetchall()
        self.assertEqual(links, [("p8",), ("p1",), ("p3",)])
        self.assertIn("[positions] 2 readings placed", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
