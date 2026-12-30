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

import _support  # noqa: F401
import _site_store_fixture
import build_site as build
import politikfelder
import render.pages.dossier as dossier_page
import vote_links
from _page import Page
from test_politikfelder import cache_of, fixture_report, vorgang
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
        page = Page(dossier_page.page(sitting(), vorgang_cache=CACHE))
        self.assertEqual([node.text() for node in page.select(".doc-link")], ["20/11", "20/22"])
        self.assertEqual([node.text() for node in page.select(".pf-tag")], ["Verkehr", "Gesundheit"])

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


if __name__ == "__main__":
    unittest.main()
