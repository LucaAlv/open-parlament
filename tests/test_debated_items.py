"""Every reader of an agenda item's DIP records reads those of its own debate
(``vote_links.debated_items``), not the wider list the report was matched with."""

from __future__ import annotations

import contextlib
import copy
import io
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

import _support  # noqa: F401
import _site_store_fixture
import build_site as build
import derive
import politikfelder
import render.pages.dossier as dossier_page
import reviewed_vote_links as reviewed
import vote_links
from _page import Page
from test_politikfelder import cache_of, fixture_report, vorgang
from test_vote_link_reviews import entry as reviewed_entry
from test_vote_links import placed

UNAMID, UNMISS = "Fortsetzung UNAMID", "Fortsetzung UNMISS"


def sitting() -> dict[str, Any]:
    """19/2 cut down: the debate on UNAMID ends on page 75, the one on UNMISS begins there, and the report
    lists the position and the paper of the first under both, since the titles are alike."""
    report = fixture_report()
    template = report["agenda_items"][0]
    positions = [{**template["api"]["positions"][0], "id": f"pos-{number}", "vorgang_id": number, "titel": title, "vorgangstyp": "Antrag",
                  "source": {"anfangsseite": start, "endseite": end}}
                 for number, title, start, end in (("unamid", UNAMID, "67", "75"), ("unmiss", UNMISS, "75", "82"))]
    papers = [{"dokumentnummer": number, "vorgang_id": of, "herausgeber": "BT", "drucksachetyp": "Antrag",
               "url": f"https://dserver.bundestag.de/btd/19/000/{number.replace('/', '000')}.pdf"}
              for number, of in (("20/11", "unamid"), ("20/22", "unmiss"))]
    speech = {"speaker": {"name": "A", "faction": "SPD"}, "text": "x", "paragraph_count": 1, "char_count": 1}
    report["agenda_items"] = [
        {"index": index, "top_id": f"Tagesordnungspunkt {index}", "heading": "Beratung des Antrags der Bundesregierung", "votes": [],
         "page_range": {"start": {"page": start}, "end": {"page": end}}, "xml_speech_count": 1,
         "xml_speakers": [{**speech, "rede_id": f"r{index}"}],
         "api": {"positions": positions[:index], "linked_drucksachen": papers[:index]}}
        for index, start, end in ((1, 67, 74), (2, 75, 82))]
    return report


CACHE = cache_of({"unamid": vorgang("Verkehr", typ="Antrag"), "unmiss": vorgang("Gesundheit", typ="Antrag")})


def lone_neighbour() -> dict[str, Any]:
    """``sitting()`` whose second debate has no DIP record but the neighbour's, and prints a Drucksache of its own."""
    report = sitting()
    second = report["agenda_items"][1]
    second["api"] = {"positions": second["api"]["positions"][:1], "linked_drucksachen": second["api"]["linked_drucksachen"][:1]}
    second["xml_drucksachen"] = [{"dokumentnummer": "20/33"}]
    return report


def moved_reading() -> dict[str, Any]:
    """20/42 cut down: the report lists the second reading of the budget, a Gesetzgebung, under the third alone."""
    report = sitting()
    law, paper = "Haushaltsgesetz 2022", {"dokumentnummer": "20/1627", "vorgang_id": "law", "herausgeber": "BT",
                                          "drucksachetyp": "Beschlussempfehlung", "url": "https://dserver.bundestag.de/btd/20/016/2001627.pdf"}
    tops = [placed(1, "Tagesordnungspunkt I", None, heading=f"hier: {law}", printed=["20/1000"]),
            placed(2, "Tagesordnungspunkt V", "4197A-4220D", heading=f"Dritte Beratung des Entwurfs eines Gesetzes … ({law})",
                   dip=[("612469", "4196A-4222A", "2. Beratung (Gesetzentwurf)", "", "20/1627", "Annahme in Ausschussfassung", "4196C")])]
    tops[1]["api"]["positions"][0].update(vorgang_id="law", vorgangstyp="Gesetzgebung", titel=law)
    tops[1]["api"]["linked_drucksachen"] = [paper]
    report["agenda_items"] = [{"votes": [], "xml_speech_count": 0, "xml_speakers": [], **top} for top in tops]
    return report


def agenda_motion(motion: str) -> dict[str, Any]:
    """20/109 cut down: a motion to put the Antrag on the Modernisierungsumlage on the agenda, which names the
    Gebäudeenergiegesetz and the Eisenbahngesetz too, then the debate on the first two."""
    report = sitting()
    item = report["agenda_items"][0]
    template = item["api"]["positions"][0]
    rent, heating, railway = ({"id": of, "titel": title, "vorgangstyp": "Antrag"} for of, title in (
        ("miete", "Abschaffung der Modernisierungsumlage"), ("heizung", "Gebäudeenergiegesetz"), ("eisenbahn", "Allgemeines Eisenbahngesetz")))
    item["api"] = {
        "positions": [{**template, "id": of, "vorgang_id": rent["id"], "titel": rent["titel"], "vorgangsposition": kind, "mitberaten": twins}
                      for of, kind, twins in (("motion", motion, [heating, railway]), ("debate", "Beratung", [heating]))],
        "linked_drucksachen": [{**item["api"]["linked_drucksachen"][0], "dokumentnummer": number, "vorgang_id": of,
                                "url": f"https://dserver.bundestag.de/btd/20/000/{number.replace('/', '000')}.pdf"}
                               for number, of in (("20/11", "miete"), ("20/22", "heizung"), ("20/33", "eisenbahn"))]}
    report["agenda_items"] = [item]
    return report


AGENDA_CACHE = cache_of({"miete": vorgang("Verkehr", typ="Antrag"), "heizung": vorgang("Gesundheit", typ="Antrag"),
                         "eisenbahn": vorgang("Verteidigung", typ="Antrag")})


def roll_call(*numbers: str) -> dict[str, Any]:
    return {**fixture_report()["agenda_items"][0]["votes"][0], "document_numbers": list(numbers)}


class DebatedItemsReadersTests(unittest.TestCase):
    # Value: protects=the store gives an item the Drucksachen and Politikfelder of its own debate; fails_when=persist_agenda_documents or persist_politikfelder reads the report's unfiltered list again; why_new=41 rows of agenda_item_documents and the tags of eleven items came from the debate beside them; seam=persist_report to SQL
    def test_the_store_holds_no_paper_and_no_politikfeld_of_the_neighbour(self) -> None:
        report = sitting()
        before = copy.deepcopy(report)
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            (output_dir / "data").mkdir(parents=True)
            entry = {"report": report}
            store = _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable([entry]), vorgang_cache=CACHE)
            with contextlib.closing(sqlite3.connect(store)) as conn:
                rows = conn.execute("SELECT ai.item_index, d.document_number FROM agenda_item_documents aid JOIN agenda_items ai ON ai.id = aid.agenda_item_id "
                                    "JOIN documents d ON d.id = aid.document_id WHERE aid.source = 'api' ORDER BY 1, 2").fetchall()
                tags = conn.execute("SELECT ai.item_index, t.politikfeld FROM agenda_item_politikfelder t JOIN agenda_items ai ON ai.id = t.agenda_item_id ORDER BY 1, 2").fetchall()
        self.assertEqual(rows, [(1, "20/11"), (2, "20/22")])
        self.assertEqual(tags, [(1, "Verkehr"), (2, "Gesundheit")])
        self.assertEqual([item["api"] for item in report["agenda_items"]], [item["api"] for item in before["agenda_items"]])

    # Value: protects=an item gets no Drucksache and no Politikfeld of a matter that a motion on the agenda only names beside its own; fails_when=the store or agenda_procedures counts every Vorgang DIP lists as beraten with a Geschäftsordnungsantrag; why_new=ZP 14 of 20/109 (Modernisierungsumlage) held ten papers of the Eisenbahngesetz, ZP 12 of 19/105 the papers of eleven other matters; seam=persist_report to SQL
    def test_the_store_holds_nothing_of_a_matter_only_a_procedural_motion_names(self) -> None:
        for motion in ("Geschäftsordnungsantrag auf Aufsetzung auf die TO", "Antrag zur Geschäftsordnung"):
            with self.subTest(motion), tempfile.TemporaryDirectory() as tmp:
                report = agenda_motion(motion)
                output_dir = Path(tmp) / "site"
                (output_dir / "data").mkdir(parents=True)
                store = _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable([{"report": report}]), vorgang_cache=AGENDA_CACHE)
                with contextlib.closing(sqlite3.connect(store)) as conn:
                    papers = conn.execute("SELECT d.document_number FROM agenda_item_documents aid JOIN documents d ON d.id = aid.document_id "
                                          "WHERE aid.source = 'api' ORDER BY 1").fetchall()
                    tags = conn.execute("SELECT politikfeld FROM agenda_item_politikfelder ORDER BY 1").fetchall()
                    twins = conn.execute("SELECT mitberaten_json FROM proceeding_positions WHERE id = 'motion'").fetchone()[0]
            self.assertEqual(papers, [("20/11",), ("20/22",)])
            self.assertEqual(tags, [("Gesundheit",), ("Verkehr",)])
            self.assertIn("eisenbahn", twins)  # what DIP says of the position stays as it is

    # Value: protects=a matter the item debated keeps its papers though a motion on the agenda named it too; fails_when=every twin of a procedural motion is dropped; why_new=the Gebäudeenergiegesetz was named by the motion and debated under ZP 14 of 20/109; seam=vote_links.debated_items
    def test_a_procedural_motion_takes_nothing_from_the_debate_it_opened(self) -> None:
        report = agenda_motion("Geschäftsordnungsantrag auf Aufsetzung auf die TO")
        untouched = copy.deepcopy(report)
        [item] = vote_links.debated_items(report["agenda_items"])
        self.assertEqual([p["vorgang_id"] for p in derive.agenda_procedures(item)[0]], ["miete", "heizung"])
        self.assertEqual([p["id"] for p in item["api"]["positions"]], ["motion", "debate"])
        self.assertEqual(report, untouched)
        [again] = vote_links.debated_items([item])
        self.assertIs(again, item)

    # Value: protects=a motion on the agenda that moves to another item brings its own papers only; fails_when=the papers a moved position brings are read from every Vorgang it names; why_new=the branch for moved positions had no test with such a motion; seam=vote_links.debated_items
    def test_a_procedural_motion_that_moved_brings_only_its_own_papers(self) -> None:
        vote = placed(1, "Tagesordnungspunkt 1", None, printed=["20/11"])
        debate = placed(2, "Tagesordnungspunkt 2", "10B-12D",
                        dip=[("motion", "9A-9A", "Geschäftsordnungsantrag auf Aufsetzung auf die TO", "", "20/11")])
        debate["api"]["positions"][0].update(vorgang_id="miete", mitberaten=[{"id": "eisenbahn", "vorgangstyp": "Antrag"}])
        debate["api"]["linked_drucksachen"] = [{"dokumentnummer": "20/11", "vorgang_id": "miete"}, {"dokumentnummer": "20/33", "vorgang_id": "eisenbahn"}]
        found = [([position["id"] for position in item["api"]["positions"]], [doc["dokumentnummer"] for doc in item["api"]["linked_drucksachen"]])
                 for item in vote_links.debated_items([vote, debate])]
        self.assertEqual(found, [(["motion"], ["20/11"]), ([], [])])

    # Value: protects=an item gets no Politikfeld from a motion decided in another debate; fails_when=a position that moved counts every Vorgang DIP lists as beraten with it; why_new=an Entschließungsantrag on Bürgerräte, rejected after the third reading of the Haushalt 2022 (20/42), gave the second reading "Staat & Demokratie"; seam=vote_links.debated_items to politikfelder.tags_for_agenda_item
    def test_a_position_that_moved_brings_no_politikfeld_of_a_motion_that_stayed(self) -> None:
        second = placed(1, "Tagesordnungspunkt I", None, heading="hier: Haushaltsgesetz 2022", printed=["20/1627"])
        third = placed(2, "Tagesordnungspunkt V", "4197A-4220D", heading="Dritte Beratung des Entwurfs eines Gesetzes … (Haushaltsgesetz 2022)", printed=["20/1000"],
                       dip=[("612469", "4196A-4222A", "2. Beratung (Gesetzentwurf)", "", "20/1627", "Annahme in Ausschussfassung", "4196C"),
                            ("614687", "4196A-4222A", "Beratung", "", "20/2065", "Ablehnung der Vorlage", "4221D")])
        law, motion = third["api"]["positions"]
        law.update(vorgang_id="law", vorgangstyp="Gesetzgebung", mitberaten=[{"id": "motion", "vorgangstyp": "Entschließungsantrag BT"}])
        motion.update(vorgang_id="motion", vorgangstyp="Entschließungsantrag BT", mitberaten=[{"id": "law", "vorgangstyp": "Gesetzgebung"}])
        cache = cache_of({"law": vorgang("Öffentliche Finanzen, Steuern und Abgaben"),
                          "motion": vorgang("Politisches Leben, Parteien", typ="Entschließungsantrag BT")})
        found = vote_links.debated_items([second, third])
        self.assertEqual([politikfelder.tags_for_agenda_item(item, cache, wahlperiode="20")[0] for item in found],
                         [["Wirtschaft & Finanzen"], ["Wirtschaft & Finanzen", "Staat & Demokratie"]])
        # What DIP says of the position stays as it is.
        self.assertEqual(found[0]["api"]["positions"], [law])

    # Value: protects=the Dossier shows a debate its own Drucksachen and Politikfelder, as the store holds them; fails_when=page() reads the report's unfiltered list; why_new=19/2 TOP 6 showed the paper of the debate before; seam=dossier.page
    def test_the_dossier_shows_no_paper_and_no_politikfeld_of_the_neighbour(self) -> None:
        page = Page(_site_store_fixture.dossier(sitting(), vorgang_cache=CACHE))
        self.assertEqual([node.text() for papers in page.select(".papers") for node in papers.select("li")], ["20/11", "20/22"])
        self.assertEqual([node.text() for node in page.select(".tags")], ["Politikfelder: Verkehr", "Politikfelder: Gesundheit"])

    # Value: protects=the week radar names a debate after its own Vorgang; fails_when=render_site hands the pages the report's unfiltered list, so the second debate has two titles and no lead; why_new=the Thema of eleven items came from the debate beside them; seam=render_site
    def test_the_front_page_names_each_debate_after_its_own_vorgang(self) -> None:
        report = sitting()
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("data", "protocols", "bills", "abgeordnete"):
                (output_dir / name).mkdir(parents=True)
            report_path, page_path, slug = build.report_paths(output_dir, report["protocol"]["dokumentnummer"])
            entry = {"report": report, "report_path": report_path, "page_path": page_path, "slug": slug}
            store = _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable([entry]), vorgang_cache=CACHE)
            with contextlib.redirect_stderr(io.StringIO()):
                build.render_site(output_dir=output_dir, database_path=store, protocols=[report["protocol"]], entries=[entry],
                                  abg_mps=[], mp_lookup={}, today=date(2026, 9, 15), vorgang_cache=CACHE)
            radar = Page((output_dir / "puls.html").read_text(encoding="utf-8")).select(".radar-list")[0].text()
        self.assertEqual((radar.count(UNAMID), radar.count(UNMISS)), (1, 1))

    # Value: protects=the store keeps the links and the step the vote-link rule finds on the report's wide lists; fails_when=persist_report narrows the DIP records before it reads the vote links, so a vote that rests on step 5 is stored as a plain match and needs no review before a release (vote 493 in 19/5), or gets a second TOP (vote 961 in 21/25); why_new=the order of the two calls had no test; seam=persist_report to SQL
    def test_the_store_weighs_a_vote_on_the_wide_list(self) -> None:
        report = sitting()
        report["agenda_items"][0]["votes"] = [roll_call("20/11")]
        vote_links.attribute_votes(report)
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            (output_dir / "data").mkdir(parents=True)
            store = _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable([{"report": report}]), vorgang_cache=CACHE)
            with contextlib.closing(sqlite3.connect(store)) as conn:
                self.assertEqual(conn.execute("SELECT ai.item_index, v.top_link_step FROM votes v JOIN agenda_item_votes aiv ON aiv.vote_id = v.id "
                                              "JOIN agenda_items ai ON ai.id = aiv.agenda_item_id").fetchall(), [(1, "narrowed")])

    # Value: protects=the Dossier reads the reviewed drops against the list the rule linked by; fails_when=the store narrows the DIP records first, so a drop on the TOP a position left no longer fits: the build stops, or on a report that waits for its re-parse the panel loses the line; why_new=the order of the two calls had no test; seam=reviewed_vote_links.using
    def test_the_dossier_finds_a_reviewed_drop_on_the_wide_list(self) -> None:
        report = moved_reading()
        report["agenda_items"][1]["votes"] = [roll_call("20/1627")]
        drop = reviewed_entry(top_id="Tagesordnungspunkt V", page_start=4197,
                              heading_starts=reviewed.heading_start(report["agenda_items"][1]["heading"]))
        with reviewed.using([drop]):
            vote_links.attribute_votes(report)
            text = _site_store_fixture.dossier(report)
        self.assertIn("verband diese Abstimmung mit Tagesordnungspunkt V", text)

    # Value: protects=an online build asks DIP for the printed Drucksache of a debate whose only DIP record was the neighbour's; fails_when=refresh_vorgang_cache reads the wide list, which gives that debate a Vorgang, and the store leaves it not_fetched on every build; why_new=the call had no test; seam=dip client faked
    def test_the_fetch_asks_for_what_the_own_debate_needs(self) -> None:
        asked: list[Any] = []

        class Client:
            def list_all(self, path: str, params: dict[str, Any], *, page_pause: float = 0.0) -> list[dict[str, Any]]:
                asked.append(params.get("f.dokumentnummer"))
                return []

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0), contextlib.redirect_stderr(io.StringIO()):
            build.refresh_vorgang_cache(Client(), [{"report": lone_neighbour()}], copy.deepcopy(CACHE), Path(tmp))
        self.assertIn("20/33", str(asked))

    # Value: protects=a replay is refused when the cache lost what a debate's own tag rests on; fails_when=require_vorgang_cache_for_tags reads the wide list, finds the neighbour's Vorgang there and lets the known tag turn into not_fetched; why_new=the call had no test; seam=none
    def test_the_replay_guard_reads_the_own_debate(self) -> None:
        full = {**copy.deepcopy(CACHE), "dokumentnummern": {"20/33": ["unmiss"]}}
        entries = _site_store_fixture.persistable([{"report": lone_neighbour()}])
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            (output_dir / "data").mkdir(parents=True)
            store = _site_store_fixture.build_site_store(output_dir, entries, vorgang_cache=full)
            build.require_vorgang_cache_for_tags(store, full, output_dir, entries)
            with self.assertRaisesRegex(build.DatabaseRebuildError, "leave 1 previously known TOPs"):
                build.require_vorgang_cache_for_tags(store, copy.deepcopy(CACHE), output_dir, entries)

    # Value: protects=a law's page lists the papers of a reading that moved to another TOP; fails_when=the papers are read from the TOP the reading moved to, which prints none, so the page names no Drucksache for it; why_new=the call had no test; seam=collect_bill_pages
    def test_a_laws_page_keeps_the_papers_of_a_reading_that_moved(self) -> None:
        (bill,) = _site_store_fixture.bills({"report": moved_reading()})
        self.assertEqual([ref["top_id"] for ref in bill["protocol_refs"]], ["Tagesordnungspunkt I"])
        self.assertEqual([doc["dokumentnummer"] for doc in bill["documents"] if doc["drucksachetyp"] != "Plenarprotokoll"], ["20/1627"])


if __name__ == "__main__":
    unittest.main()
