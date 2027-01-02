"""Only a Gesetzgebung has a bill page (CONTEXT.md: Gesetzgebung, Gesetzesvorhaben):
the Vorgang's DIP Vorgangstyp decides, not a keyword in its title."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Callable

import _support  # noqa: F401
from _law_positions_fixture import LOBBYREGISTER, lobbyregister_entry  # in "tests/_law_positions_fixture.py"
from _page import Page
import _site_store_fixture
from _site_store_fixture import build_site_store, bulk_folder, dossier, persistable
import bill_rows
import build_site as build
from render.pages import daten
import derive
import paper_links
import persist_store as pulse_store
import render_html as html
from render.pages import bills as bills_page
from render.pages import puls as puls_page
import validate_dip_protocol as validator
from features.bills import COMPONENT as BILLS_COMPONENT
from render.pages import quellen


def position(vorgang_id: str, typ: str, title: str, number: str) -> dict:
    return {
        "id": f"pos-{vorgang_id}",
        "vorgang_id": vorgang_id,
        "vorgangstyp": typ,
        "vorgangsposition": "1. Beratung",
        "titel": title,
        "drucksache": number,
    }


def entry(positions: list[dict], docs: list[dict], number: str = "21/5", date: str = "2026-01-15") -> dict:
    # As DIP gives a step of a Vorgang: with an id of its own, and printed in the Protokoll.
    positions = [dict(listed, id=f"{listed['id']}-{number}", dokumentart="Plenarprotokoll", source={"dokumentnummer": number}) for listed in positions]
    return {
        "report": {
            "protocol": {"dokumentnummer": number, "datum": date, "titel": "Plenarprotokoll"},
            "agenda_items": [
                {
                    "index": 1,
                    "top_id": "TOP 1",
                    "heading": "Beratung",
                    "xml_speech_count": 0,
                    "api": {"positions": positions, "linked_drucksachen": docs},
                }
            ],
        },
        "page_path": Path(f"plenarprotokoll-{number.replace('/', '-')}.html"),
    }


def stored_bills(*entries: dict, **staged) -> list[dict]:
    """The bills of a store built from these sittings (``_site_store_fixture.bills``).
    A Rede in this file states only what a bill page shows; the rest is filled in."""
    entries = copy.deepcopy(entries)
    for sitting in entries:
        for item in sitting["report"]["agenda_items"]:
            for speech in item.get("xml_speakers") or []:
                speech.update({"text": "Rede", "paragraphs": ["Rede"], "paragraph_count": 1, **speech})
    return _site_store_fixture.bills(*entries, **staged)


GESETZ = position("100", "Gesetzgebung", "Entwurf eines Gesetzes zur Sache", "21/100")
ENTSCHLIESSUNG = position("200", "Entschließungsantrag", "Entschließung zum Gesetz zur Sache", "21/101")
ANTRAG = position("300", "Antrag", "Für eine gesetzliche Krankenversicherung, die trägt", "21/102")
VERORDNUNG = position("400", "Rechtsverordnung", "Verordnung nach dem Grundgesetz", "21/103")
WAHL = position("500", "Wahl", "Wahl des Bundeskanzlers (Art. 63 Grundgesetz)", "21/104")
DOCS = [
    {"vorgang_id": "100", "dokumentnummer": "21/100", "drucksachetyp": "Gesetzentwurf", "titel": "Entwurf eines Gesetzes"},
    {"vorgang_id": "200", "dokumentnummer": "21/101", "drucksachetyp": "Entschließungsantrag"},
    {"vorgang_id": "300", "dokumentnummer": "21/102", "drucksachetyp": "Antrag"},
]


def browser_fixture_bills() -> list[dict]:
    """Small deterministic publication covering paging, search and sort edges."""
    rows = []
    for i in range(41):
        year = (2022, 2024, 2026)[i % 3]
        rows.append({
            "slug": f"browser-{i:02}",
            "title": f"Gesetzesvorhaben {i:02}", "latest_date": f"{year}-06-{(i % 27) + 1:02}",
            "latest_step": "Erste Beratung", "documents": [{"dokumentnummer": f"21/{500+i}"}],
            "protocol_refs": [], "votes": [], "events": [], "speakers": [], "related": [],
            "primary_document": f"21/{500+i}", "vorgang_id": f"browser-{i:02}",
        })
    rows[0]["documents"].append({"dokumentnummer": "21/9876"})
    for row in rows[:21]:
        row["documents"].append({"dokumentnummer": "21/COHORT"})
    rows[1]["title"] = "Änderung des Gesetzes"
    rows[2]["title"] = "Änderung des Gesetzes"  # decomposed umlaut: German collation tie
    rows[3]["title"] = "Gesetz 03 für Straße Café ẞ"
    rows[40]["latest_date"] = None
    rows[40]["documents"] = [{"dokumentnummer": "22/777"}]
    return rows


def write_browser_fixture(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    bills = browser_fixture_bills()
    (directory / "index.html").write_text(bills_page.render_bills_index(bills), encoding="utf-8")
    detail_bill = dict(bills[0])
    detail_bill.update({
        "latest_date": "2026-06-01",
        "speakers": [
            {
                "name": f"Abgeordnete Person mit langem Namen {i:02}",
                "party": "Mitglied des Ausschusses für eine besonders ausführliche parlamentarische Zuständigkeit",
                "speech_count": i + 1,
                "char_count": 1200 + i,
            }
            for i in range(15)
        ],
        "events": [
            {"date": "2026-06-01", "kind": "Erste Beratung", "title": "Einbringung des Gesetzentwurfs", "source": "DIP-Vorgang", "url": "https://dip.bundestag.de/vorgang/100"},
            {"date": "2026-06-01", "kind": "Ausschussüberweisung", "title": "Überweisung an den federführenden Ausschuss", "source": "BT-PlPr. 21/1 · TOP 4", "url": "https://www.bundestag.de/protokolle/21/1"},
        ],
        "documents": [
            {"dokumentnummer": "21/500", "drucksachetyp": "Gesetzentwurf", "urheber": ["Bundesregierung"], "url": "https://dip.bundestag.de/drucksache/21/500"},
            {"dokumentnummer": "PlPr 21/1", "drucksachetyp": "Plenarprotokoll", "urheber": ["Deutscher Bundestag"], "url": "https://dip.bundestag.de/plenarprotokoll/21/1"},
            {"dokumentnummer": "557/25(B)", "herausgeber": "BR", "drucksachetyp": "Stellungnahme", "url": "https://dserver.bundestag.de/brd/2025/0557-25B.pdf"},
        ],
        "votes": [
            {"id": "100", "title": "Namentliche Abstimmung zum Gesetzesvorhaben", "description": "Änderungsantrag der Fraktion X zu dem Gesetzentwurf",
             "date": "2026-06-01", "protocol_number": "21/1", "application_result": "rejected", "result_source": "derived",
             "href": "../protocols/plenarprotokoll-21-1.html#vote-100"},
        ],
        "other_votes": [
            {"id": "101", "title": "Antrag am selben Tagesordnungspunkt", "date": "2026-06-01", "protocol_number": "21/1",
             "application_result": None, "href": "../protocols/plenarprotokoll-21-1.html#vote-101"},
        ],
        "protocol_refs": [
            {"protocol_number": "21/1", "protocol_date": "2026-06-01", "top_id": "TOP 4", "href": "https://www.bundestag.de/protokolle/21/1"},
        ],
    })
    for index in (0, 1):
        detail_bill["speakers"][index]["speeches"] = [
            {"href": f"../protocols/plenarprotokoll-21-1.html#speech-4-ID{sequence}",
             "protocol_number": "21/1", "protocol_date": "2026-06-01", "source_page": {"page": 123, "quadrant": "A"}}
            for sequence in range(index + 1)
        ]
    (directory / "detail.html").write_text(bills_page.render_bill_detail(detail_bill, {}), encoding="utf-8")
    (directory / "empty.html").write_text(bills_page.render_bills_index([]), encoding="utf-8")
    report = entry([], [], number="21/1")["report"]
    report["agenda_items"][0].update(
        index=4, top_id="TOP 4", xml_speech_count=2,
        xml_drucksachen=[{"dokumentnummer": "557/25", "url": "https://dserver.bundestag.de/brd/2025/0557-25.pdf"}],
        xml_speakers=[
            {"rede_id": f"ID{i}", "speaker": {"display_name": f"Person {i}", "fraktion": "SPD"},
             "text": f"Rede {i}", "char_count": 6}
            for i in range(2)
        ],
    )
    protocols = directory.parent / "protocols"
    protocols.mkdir(exist_ok=True)
    (protocols / "plenarprotokoll-21-1.html").write_text(dossier(report), encoding="utf-8")


class PredicateTests(unittest.TestCase):
    def test_only_the_vorgangstyp_gesetzgebung_is_legislation(self) -> None:
        self.assertTrue(derive.is_gesetzgebung(GESETZ))
        for other in (ENTSCHLIESSUNG, ANTRAG, VERORDNUNG, WAHL, {}):
            with self.subTest(other.get("vorgangstyp")):
                # The keyword test kept these through "Gesetz", "Grundgesetz" and
                # "gesetzliche Krankenversicherung" in a title.
                self.assertFalse(derive.is_gesetzgebung(other))


class EntschliessungsantragTests(unittest.TestCase):
    # Value: protects=an Entschließungsantrag belongs to the Gesetz its DIP title names, whatever else was debated with it: DIP inflects that title, can name two Gesetze, and keeps an older title of a Gesetz renamed since; where rival bills share the title, or it names no Gesetz, none is given; fails_when=every Gesetz in mitberaten is taken for the one it is on (23 of 58 pairs were rivals); why_new=mitberaten names all Vorgänge of the debate; seam=none
    def test_an_entschliessungsantrag_is_on_the_gesetz_its_title_names(self) -> None:
        haushalt = "über die Feststellung des Bundeshaushaltsplans für das Haushaltsjahr 2024 (Haushaltsgesetz 2024 - HG 2024)"
        nachtrag, paket = "Zweites Nachtragshaushaltsgesetz 2020", "Gesetz über begleitende Maßnahmen zur Umsetzung des Krisenbewältigungspakets"
        for title, laws, expected in (
            ("zum Zweiten Gesetz zur Änderung des Bundesnaturschutzgesetzes", ["Gesetz zum Wolfsmanagement", "Zweites Gesetz zur Änderung des Bundesnaturschutzgesetzes"], {"1"}),
            (f"zur dritten Beratung des Gesetzes {haushalt} hier: Einzelplan 11", ["Zweites Haushaltsfinanzierungsgesetz 2024", f"Gesetz {haushalt}"], {"1"}),
            (f"zum Zweiten Nachtragshaushaltsgesetz 2020 und zum {paket}", [nachtrag, paket, "Gesetz zur Änderung des Grundgesetzes"], {"0", "1"}),
            ("zum Haushaltsfinanzierungsgesetz 2024", ["Haushaltsfinanzierungsgesetz", "Haushaltsfinanzierungsgesetz 2024"], {"1"}),
            ("zum Integrationsgesetz", ["Integrationsgesetz", "Integrationsgesetz"], set()),
            ("zum Fünften Gesetz zur Änderung des Elften Buches Sozialgesetzbuch", ["Erstes Pflegestärkungsgesetz"], {"0"}),
            ("zum Fünften Gesetz zur Änderung des Elften Buches Sozialgesetzbuch", ["Erstes Pflegestärkungsgesetz", "Pflegezeitgesetz"], set()),
            ("zur Verkehrslärmschutzverordnung", ["Achtes Gesetz zur Änderung des Bundesfernstraßengesetzes"], set()),
            ("zum Gesetz zur Sache", [""], {"0"}),
            ("zum Gesetz zur Sache", [], set()),
        ):
            with self.subTest(title=title, laws=laws):
                beside = [{"id": str(index), "vorgangstyp": "Gesetzgebung", "titel": law} for index, law in enumerate(laws)]
                beside.append({"id": "9", "vorgangstyp": "Antrag", "titel": title})
                self.assertEqual(derive.entschliessungsantrag_laws({"titel": f"Entschließungsantrag {title}", "mitberaten": beside}), expected)
        self.assertEqual(derive.entschliessungsantrag_laws({"titel": None}), set())


class CollectTests(unittest.TestCase):
    def test_document_citations_keep_chamber_and_protocol_type(self) -> None:
        cases = [
            ({"herausgeber": "BT", "dokumentnummer": "21/100"}, "BT-Drs. 21/100"),
            ({"herausgeber": "BR", "dokumentnummer": "21/100"}, "BR-Drs. 21/100"),
            ({"dokumentnummer": "300/25", "url": "https://dserver.bundestag.de/brd/2025/0300-25.pdf"}, "BR-Drs. 300/25"),
            ({"dokumentnummer": "21/100", "url": "https://dserver.bundestag.de/btd/21/001/2100100.pdf"}, "BT-Drs. 21/100"),
            ({"herausgeber": "BT", "dokumentnummer": "PlPr 21/1", "drucksachetyp": "Plenarprotokoll"}, "BT-PlPr. 21/1"),
            ({"herausgeber": "BR", "dokumentnummer": "1050", "drucksachetyp": "Plenarprotokoll"}, "BR-PlPr. 1050"),
            ({"herausgeber": "BT", "dokumentnummer": "557/25(B)", "url": "https://dserver.bundestag.de/brd/2025/0557-25.pdf"}, "BT-Drs. 557/25(B)"),
        ]
        # The store keeps no Drucksache without its Herausgeber; the label says so where a record has none.
        for doc, expected in (({"dokumentnummer": "557/25(B)"}, "BR-Drs. 557/25(B)"),
                              ({"dokumentnummer": "21/100"}, "Drucksache 21/100 (Kammer nicht erfasst)"),
                              ({"dokumentnummer": "21/100", "url": "https://dip.bundestag.de/x?next=/brd/"}, "Drucksache 21/100 (Kammer nicht erfasst)")):
            self.assertEqual(bill_rows._document_citation(doc), expected)
        for doc, expected in cases:
            with self.subTest(expected=expected):
                doc = dict(doc, vorgang_id="100")
                original = copy.deepcopy(doc)
                bill = stored_bills(entry([GESETZ], [doc]))[0]
                event = next(event for event in bill["events"] if event["source"] == expected)
                markup = bills_page.render_bill_detail(bill)
                self.assertIn(html.esc(expected), markup)
                if doc.get("url"):
                    self.assertIn(f'href="{html.esc(doc["url"])}">{html.esc(expected)}</a>', markup)
                self.assertEqual(doc, original)
                self.assertEqual(bill["documents"][0]["dokumentnummer"], original["dokumentnummer"])
                self.assertIn('href="../protocols/plenarprotokoll-21-5.html#top-1">BT-PlPr. 21/5', markup)
                self.assertEqual(event["url"], doc.get("url"))

    def test_speech_links_match_dossier_anchors_and_count_each_speech_once_per_bill(self) -> None:
        other_bill = position("101", "Gesetzgebung", "Anderes Gesetz", "21/101")
        current = entry([GESETZ, dict(GESETZ, id="another-position"), other_bill], DOCS)
        current["report"]["protocol"]["id"] = "p1"
        current["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": "ID / 1", "speaker": {"display_name": "Ada Example", "fraktion": "SPD"}, "char_count": 10},
            {"rede_id": "ID / 1:2", "speaker": {"display_name": "Ada Example", "fraktion": "SPD"}, "char_count": 20},
        ]
        older = copy.deepcopy(current)
        for listed in older["report"]["agenda_items"][0]["api"]["positions"]:
            listed.update(id=f"{listed['id']}-older", source={"dokumentnummer": "21/4"})
        older["page_path"] = Path("plenarprotokoll-21-4.html")
        older["report"]["protocol"].update(id="p0", dokumentnummer="21/4", datum="2026-01-10")
        older["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": "ID / 1", "speaker": {"display_name": "Ada Example", "fraktion": "SPD"}, "char_count": 5},
        ]
        bills = stored_bills(older, current)
        self.assertEqual(len(bills), 2)
        for bill in bills:
            speaker = bill["speakers"][0]
            self.assertEqual((speaker["speech_count"], speaker["char_count"]), (3, 35))
            refs = speaker["speeches"]
            self.assertEqual([ref["protocol_date"] for ref in refs], ["2026-01-15", "2026-01-15", "2026-01-10"])
            self.assertEqual(len({ref["href"] for ref in refs}), 3)
            markup = bills_page.render_bill_detail(bill)
            self.assertIn("3 Reden ansehen", markup)
            for ref in refs:
                self.assertIn(f'href="{ref["href"]}"', markup)
                source = current if ref["protocol_number"] == "21/5" else older
                self.assertIn(f'id="{ref["href"].split("#")[1]}"', dossier(source["report"]))
        self.assertTrue(bills[0]["speakers"][0]["speeches"][1]["href"].endswith("#speech-1-ID-1-2"))
        # A single speech remains one direct link, and unsafe links fail publication.
        single = stored_bills(older)[0]
        single_markup = bills_page.render_bill_detail(single)
        self.assertIn("Rede lesen", single_markup)
        self.assertIn("BT-PlPr. 21/4", single_markup)
        self.assertNotIn('class="bill-speaker-speeches"', single_markup)
        single["speakers"][0]["speeches"][0]["href"] = "javascript:alert(1)"
        with self.assertRaises(build.publication.PublicationStateError):
            bills_page.render_bill_detail(single)

    # Value: protects=on a date tie the procedurally latest step is the bill's latest step whatever the insertion order: the sitting's Beratung over a Drucksache filed that day, the final Beratung over a same-day vote or Entschließungsantrag, a Gesetzesbeschluss over the 2. Beratung, and an unlisted Vorgangsposition over a same-day Drucksache; fails_when=the tie-break falls back to insertion order (documents first), so a Gesetzentwurf or Entschließungsantrag dated on the sitting day is shown as the latest step; why_new=the existing tie test dates its draft before the sitting, so the TODO's case was never exercised; seam=none; no_claim=the real DIP vocabulary beyond these kinds (measured on the cache separately)
    def test_same_day_ties_rank_by_procedural_step(self) -> None:
        def voted(sitting: dict) -> list[dict]:
            sitting["report"]["agenda_items"][0]["votes"] = [vote_on("701", "Gesetz zur Sache", "21/100", date="2026-01-15")]
            return stored_bills(sitting, vorgang_cache=vorgang_cache({"21/100": ["100"]}))

        def latest(vorgangsposition: str, doc_type: str, collect: Callable[[dict], list[dict]] = stored_bills) -> str:
            pos = dict(GESETZ, vorgangsposition=vorgangsposition)
            doc = {"vorgang_id": "100", "dokumentnummer": "21/100", "drucksachetyp": doc_type, "datum": "2026-01-15"}
            bill = collect(entry([pos], [doc]))[0]
            self.assertEqual(bill["latest_date"], "2026-01-15")
            return bill["latest_step"]

        self.assertEqual(latest("1. Beratung", "Gesetzentwurf"), "1. Beratung")
        self.assertEqual(latest("2. Beratung", "Gesetzesbeschluss"), "Gesetzesbeschluss")
        self.assertEqual(latest("2. Beratung", "Entschließungsantrag"), "2. Beratung")
        self.assertEqual(latest("2. Beratung", "Beschlussempfehlung und Bericht"), "2. Beratung")
        self.assertEqual(latest("Abschließende Beratungen ohne Aussprache", "Gesetzentwurf"), "Abschließende Beratungen ohne Aussprache")
        self.assertEqual(latest("Beratung", "Neuer Drucksachetyp"), "Beratung")
        self.assertEqual(latest("3. Beratung", "Beschlussempfehlung und Bericht", voted), "3. Beratung")
        # The order the timeline is published in, not only its head.
        pos = dict(GESETZ, vorgangsposition="3. Beratung")
        docs = [
            {"vorgang_id": "100", "dokumentnummer": "21/100", "drucksachetyp": "Gesetzentwurf", "datum": "2026-01-15"},
        ]
        kinds = [event["kind"] for event in voted(entry([pos], docs))[0]["events"]]
        self.assertEqual(kinds, ["3. Beratung", "Namentliche Abstimmung", "Gesetzentwurf"])

    # Value: protects=a same-day Plenarprotokoll document never becomes the latest step, and the published order matches the overview script's default (newest first, then German title order with numbers in numeric order); fails_when=date ties keep insertion order or titles sort Z-A/codepoint-wise, so the list reshuffles when the script runs; why_new=no collect test had same-date events or same-date bills; seam=none; no_claim=Intl.Collator parity beyond accents, case and digit runs
    def test_same_day_ties_pick_the_step_and_order_titles_like_the_overview_script(self) -> None:
        draft = dict(DOCS[0], datum="2026-01-02")
        first = entry([GESETZ], [draft])
        bill = stored_bills(first)[0]
        self.assertEqual((bill["latest_date"], bill["latest_step"]), ("2026-01-15", "1. Beratung"))
        self.assertEqual(bill["events"][0]["kind"], "1. Beratung")
        titles = ["Zollgesetz", "Gesetz 10", "Änderungsgesetz", "Gesetz 2", "Abgabengesetz", "Gesetz 2²"]
        same_day = entry([position(str(600 + i), "Gesetzgebung", t, f"21/{600 + i}") for i, t in enumerate(titles)], [
            {"vorgang_id": str(600 + i), "dokumentnummer": f"21/{600 + i}", "drucksachetyp": "Gesetzentwurf"} for i in range(len(titles))
        ])
        older = entry([position("700", "Gesetzgebung", "Aaa älter", "21/700")], [
            {"vorgang_id": "700", "dokumentnummer": "21/700", "drucksachetyp": "Gesetzentwurf"}
        ], number="21/4", date="2026-01-10")
        ordered = [b["title"] for b in stored_bills(older, same_day)]
        self.assertEqual(ordered, ["Abgabengesetz", "Änderungsgesetz", "Gesetz 2", "Gesetz 2²", "Gesetz 10", "Zollgesetz", "Aaa älter"])
        # The overview script breaks date ties by this published rank, not by its own collation.
        ranks = re.findall(r'data-rank="(\d+)"', bills_page.render_bills_index(stored_bills(older, same_day)))
        self.assertEqual(ranks, [str(i) for i in range(len(ordered))])

    # Value: protects=odd source data cannot crash or silently merge bill records: a very long digit run in a title, and two sittings whose reports lack a protocol id, each keep their own Plenarstelle; fails_when=the title key goes back to int() or the dedupe keys on protocol id; why_new=the order and dedupe tests used well-formed ids and short numbers; seam=none
    def test_long_digit_titles_and_id_less_sittings_neither_crash_nor_merge(self) -> None:
        long_number = "9" * 5000
        self.assertLess(bill_rows._title_sort_key("Gesetz 10"), bill_rows._title_sort_key(f"Gesetz {long_number}"))
        self.assertLess(bill_rows._title_sort_key("Gesetz 2"), bill_rows._title_sort_key("Gesetz 010"))
        first, second = entry([GESETZ], DOCS), entry([GESETZ], DOCS, number="21/6", date="2026-01-20")
        for sitting in (first, second):
            sitting["report"]["protocol"].pop("id", None)
        bill = stored_bills(first, second)[0]
        self.assertEqual(len(bill["protocol_refs"]), 2)

    # Value: protects=an interrupted debate is one Beratung im Plenum and one step of the Verlauf, with the Reden of both parts (21/21 Tagesordnungspunkt 7: 6 and 9 Reden, the label of the later part printed with a no-break space and no heading); fails_when=each part that holds the reading counts as a debate, or the raw label tells the two steps apart; why_new=only since every debated reading has its item do both parts hold it; seam=none; no_claim=a later part the XML labels otherwise (20/175 Zusatzpunkte 3 and 4)
    def test_an_interrupted_debate_is_one_beratung_with_the_reden_of_its_parts(self) -> None:
        def part(index: int, top_id: str, heading: str | None, reden: int) -> dict:
            speeches = [{"rede_id": f"ID{index}{n}", "speaker": {"display_name": f"Person {index}{n}"}, "char_count": 10} for n in range(reden)]
            return {"index": index, "top_id": top_id, "heading": heading, "xml_speech_count": reden, "xml_speakers": speeches,
                    "api": entry([GESETZ], DOCS[:1])["report"]["agenda_items"][0]["api"]}

        sitting = entry([], [])
        vote_between = {"index": 2, "top_id": "Zusatzpunkt 1", "heading": "Wahl", "xml_speech_count": 0, "api": {"positions": [], "linked_drucksachen": []}}
        sitting["report"]["agenda_items"] = [part(1, "Tagesordnungspunkt 7", "Erste Beratung", 6), vote_between, part(3, "Tagesordnungspunkt\xa07", None, 9)]
        [bill] = stored_bills(sitting)
        self.assertEqual([(ref["href"][-6:], ref["speech_count"]) for ref in bill["protocol_refs"]], [("#top-1", 15)])
        self.assertEqual([event["source"] for event in bill["events"] if event["kind"] == "1. Beratung"], ["BT-PlPr. 21/5 · Tagesordnungspunkt 7"])
        self.assertEqual(sum(speaker["speech_count"] for speaker in bill["speakers"]), 15)
        self.assertIn("1 Beratung im Plenum", Page(bills_page.render_bills_index([bill])).text())
        # The no-break space can stand in the label of the first part too.
        sitting["report"]["agenda_items"][0]["top_id"] = "Tagesordnungspunkt\xa07"
        [bill] = stored_bills(sitting)
        self.assertEqual([event["source"] for event in bill["events"] if event["kind"] == "1. Beratung"], ["BT-PlPr. 21/5 · Tagesordnungspunkt 7"])
        # Two debates of one label, each with a heading of its own, as in a budget week, stay two.
        sitting["report"]["agenda_items"][2]["heading"] = "Einzelplan 09"
        self.assertEqual([ref["speech_count"] for ref in stored_bills(sitting)[0]["protocol_refs"]], [6, 9])

    # Value: protects=an item that holds two steps of one Gesetz (zweite und dritte Beratung) counts its Reden once; fails_when=every step adds the Reden of its item to the Beratung; why_new=the Reden of a Beratung are summed over the parts of an item since 2026-12-28; seam=none
    def test_two_steps_of_a_gesetz_on_one_item_count_its_reden_once(self) -> None:
        steps = [dict(GESETZ, id=f"pos-{step}", vorgangsposition=f"{step}. Beratung") for step in (2, 3)]
        sitting = entry(steps, DOCS[:1])
        sitting["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": f"ID{n}", "speaker": {"display_name": f"Person {n}"}, "char_count": 10} for n in range(4)]
        [bill] = stored_bills(sitting)
        self.assertEqual([ref["speech_count"] for ref in bill["protocol_refs"]], [4])
        self.assertEqual({event["kind"] for event in bill["events"]} & {"2. Beratung", "3. Beratung"}, {"2. Beratung", "3. Beratung"})

    def test_search_metadata_folds_accents_and_sharp_s(self) -> None:
        bills = browser_fixture_bills()[:4]
        markup = bills_page.render_bills_index(bills)
        rows = Page(markup).select("[data-bill-row]")
        self.assertEqual([row.attrs["data-search"] for row in rows], [
            "gesetzesvorhaben 00 21/500 21/9876 21/cohort",
            "anderung des gesetzes 21/501 21/cohort",
            "anderung des gesetzes 21/502 21/cohort",
            "gesetz 03 fur strasse cafe ss 21/503 21/cohort",
        ])
        for row, bill in zip(rows, bills):
            self.assertEqual(row.attrs["data-title"], bill["title"])
            self.assertIn(bill["title"], [heading.text() for heading in row.select("h2")])

    # Value: protects=an agenda index written as "03" links the bill's TOP to the anchor the protocol page renders (top-3) and matches the same item across builds; fails_when=a consumer formats the raw index ("#top-03", "index:03"), leaving a dangling anchor and a missed cache hit; why_new=only int indexes reached the page; seam=none
    def test_a_text_index_links_the_rendered_anchor_and_the_cache_key(self) -> None:
        bill_entry = entry([GESETZ], DOCS)
        bill_entry["report"]["agenda_items"][0]["index"] = "03"
        (bill,) = stored_bills(bill_entry)
        self.assertTrue(all(ref["href"].endswith("#top-3") for ref in bill["protocol_refs"]), bill["protocol_refs"])
        self.assertTrue(bill["protocol_refs"])
        self.assertEqual(build.agenda_item_reuse_keys({"top_id": "TOP 1", "index": " 03 "}),
                         build.agenda_item_reuse_keys({"top_id": "TOP 1", "index": 3}))
        self.assertEqual(build.agenda_item_reuse_keys({"index": "03"}), ["index:3"])

    # Value: protects=a Gesetz a committee renamed goes by its newest title (340166 lost "sowie zur Änderung weiterer Gesetze"); fails_when=the title of the sitting stored last wins, which is the oldest; why_new=the report-built page took the newest reading; seam=store to record
    def test_a_renamed_gesetz_goes_by_the_title_of_its_newest_sitting(self) -> None:
        first = entry([position("100", "Gesetzgebung", "Gesetz zur Sache", "21/100")], [], "21/5", "2026-01-15")
        last = entry([position("100", "Gesetzgebung", "Gesetz zur Sache und zu weiteren Gesetzen", "21/100")], [], "21/9", "2026-02-20")
        for order in ((first, last), (last, first)):
            self.assertEqual([bill["title"] for bill in stored_bills(*order)], ["Gesetz zur Sache und zu weiteren Gesetzen"])

    # Value: protects=a Vorgangsposition DIP sends without the id of its Vorgang gets no page and stops no build; fails_when=the slug or the title is asked of no id; why_new=the store allows NULL there; seam=rebuilt store
    def test_a_position_without_a_vorgang_has_no_page(self) -> None:
        nameless = {**position("101", "Gesetzgebung", "Gesetz ohne Vorgang", "21/101"), "vorgang_id": None}
        stored = entry([GESETZ, nameless], DOCS)
        self.assertEqual(len(stored_bills(stored)), 1)

    # Value: protects=the page of a Gesetz names a speaker as the Protokoll of its own debate does, and "Unbekannt" where that names nobody; fails_when=it reads the name of the person's record, which the last stored sitting words (556 Reden show another spelling); why_new=the pages read the report until the port; seam=store to record
    def test_a_speaker_has_the_name_the_protokoll_of_the_debate_prints(self) -> None:
        def sitting(number: str, vorgang_id: str, name: str) -> dict:
            made = entry([position(vorgang_id, "Gesetzgebung", f"Gesetz {vorgang_id}", number)], [], number, "2024-05-02")
            made["report"]["agenda_items"][0]["xml_speakers"] = [
                {"rede_id": f"ID{vorgang_id}", "speaker": {"display_name": name, "fraktion": "SPD", "xml_redner_id": "11001234"}, "char_count": 10}]
            return made

        bills = {bill["vorgang_id"]: bill for bill in stored_bills(sitting("20/10", "100", "Ada Example"), sitting("20/11", "101", "Dr. Ada Example-Muster"))}
        self.assertEqual([[speaker["name"] for speaker in bills[key]["speakers"]] for key in ("100", "101")], [["Ada Example"], ["Dr. Ada Example-Muster"]])
        self.assertEqual(bills["100"]["speakers"][0]["person_id"], bills["101"]["speakers"][0]["person_id"])

    # Value: protects=the name of a speaker on the page of a Gesetz links to the page of that person, by the key the store gives both; fails_when=the record or the renderer loses person_id, so every name is plain text; why_new=the link was found by other keys until the port, and the tests of the page give no lookup; seam=store to page
    def test_a_speaker_links_to_the_page_of_the_person(self) -> None:
        sitting = entry([GESETZ], DOCS)
        sitting["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": "ID1", "speaker": {"display_name": "Ada Example", "fraktion": "SPD", "xml_redner_id": "11001234"}, "char_count": 4,
             "text": "Rede", "paragraphs": ["Rede"], "paragraph_count": 1}]
        with tempfile.TemporaryDirectory() as tmp:
            path = build_site_store(Path(tmp) / "site", persistable([sitting]))
            [bill] = build.read_bills(path)
            lookup = _site_store_fixture.store_people(path)[1]
        names = Page(bills_page.render_bill_detail(bill, lookup)).select(".bill-speaker-name")
        self.assertEqual([(name.text(), name.links()) for name in names], [("Ada Example", [f"../abgeordnete/{lookup[bill['speakers'][0]['person_id']]}.html"])])

    # Value: protects=the decision of the Bundesrat, not a motion of the same day, is the latest step of a Gesetz (307621 and nine more); fails_when=Beschluss loses its rank and ties with the papers of its day, so the lower number leads; why_new=the rule came with the port; seam=store to record
    def test_the_bundesrats_beschluss_leads_the_motions_of_its_day(self) -> None:
        papers = [{"vorgang_id": "100", "dokumentnummer": number, "herausgeber": "BR", "drucksachetyp": kind, "datum": "2026-02-20"}
                  for number, kind in (("70/26", "Antrag"), ("71/26(B)", "Beschluss"), ("72/26", "Gesetzesantrag"))]
        [bill] = stored_bills(entry([GESETZ], papers))
        self.assertEqual((bill["latest_date"], bill["latest_step"]), ("2026-02-20", "Beschluss"))

    # Value: protects=a law brought into both houses on one day names the paper of the Bundestag as its first (338317: 21/7300, not 450/26); fails_when=papers of one day stand in the order DIP or the store lists them; why_new=the order came with the port; seam=store to record
    def test_papers_of_one_day_stand_with_the_bundestags_first(self) -> None:
        papers = [{"vorgang_id": "100", "dokumentnummer": number, "herausgeber": house, "drucksachetyp": "Gesetzentwurf", "datum": "2026-01-10"}
                  for number, house in (("450/26", "BR"), ("21/7300", "BT"))]
        for listed in (papers, papers[::-1]):
            self.assertEqual(stored_bills(entry([GESETZ], listed))[0]["primary_document"], "21/7300")

    # Value: protects=under "Weitere Vorgänge" a companion names only its papers on the item it shares with the Gesetz; fails_when=every paper of the companion is listed, also one of a later sitting the Gesetz was not debated in; why_new=the store holds all papers of a Vorgang together, the report held those of the item; seam=store to record
    def test_a_companion_names_only_the_papers_of_the_shared_item(self) -> None:
        later = [{"vorgang_id": "200", "dokumentnummer": "21/150", "drucksachetyp": "Beschlussempfehlung"}]
        [bill] = stored_bills(entry([GESETZ, ENTSCHLIESSUNG], DOCS), entry([ENTSCHLIESSUNG], later, "21/9", "2026-02-20"))
        self.assertEqual([row["documents"] for row in bill["related"]], [["21/101"]])

    # Value: protects=a bill page tallies a reviewed occurrence of the shared Redner-ID 11005304 under its reviewed name, as the protocol page does; fails_when=the bill collector reads the raw printed speaker, so the garbled double name gets its own row and links to whichever occurrence came last; why_new=bill tests used clean names only; seam=none
    def test_a_reviewed_occurrence_is_tallied_under_its_reviewed_name(self) -> None:
        bill_entry = entry([GESETZ], DOCS)
        bill_entry["report"]["protocol"]["id"] = "5560"
        garbled = "Dirk-UlrichAlexander Mende Föhr"
        bill_entry["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": "ID209407600", "speaker": {"display_name": garbled, "fraktion": "SPD", "xml_redner_id": "11005304"}, "char_count": 10},
            {"rede_id": "ID209400000", "speaker": {"display_name": "Alexander Föhr", "fraktion": "CDU/CSU", "xml_redner_id": "11005304"}, "char_count": 10},
        ]
        speakers = {row["name"]: [ref["href"].split("-")[-1] for ref in row["speeches"]] for row in stored_bills(bill_entry)[0]["speakers"]}
        self.assertEqual(speakers, {"Dirk-Ulrich Mende": ["ID209407600"], "Alexander Föhr": ["ID209400000"]})

    # Value: protects=two persons who share a display name and party keep their own bill-page row, count and link; fails_when=the tally is keyed by name+party only, so their speeches are summed and linked to whichever spoke last; why_new=bill tests had one person per name; seam=none
    def test_namesakes_of_one_party_keep_their_own_rows(self) -> None:
        bill_entry = entry([GESETZ], DOCS)
        bill_entry["report"]["protocol"]["id"] = "p1"
        bill_entry["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": rede_id, "speaker": {"display_name": "Max Müller", "fraktion": "SPD", "xml_redner_id": xml}, "char_count": 10}
            for rede_id, xml in (("ID1", "1"), ("ID2", "2"), ("ID3", "1"))
        ]
        speakers = stored_bills(bill_entry)[0]["speakers"]
        self.assertEqual([[ref["href"][-3:] for ref in row["speeches"]] for row in speakers], [["ID1", "ID3"], ["ID2"]])
        self.assertEqual(len({row["person_id"] for row in speakers}), 2)

    def test_one_gesetzgebung_is_one_page_and_its_companions_are_listed_on_it(self) -> None:
        bills = stored_bills(entry([GESETZ, ENTSCHLIESSUNG, ANTRAG, VERORDNUNG, WAHL], DOCS))
        self.assertEqual([bill["vorgang_id"] for bill in bills], ["100"])
        related = {row["vorgang_id"]: row for row in bills[0]["related"]}
        self.assertEqual(set(related), {"200", "300", "400", "500"})
        self.assertEqual(related["200"]["type"], "Entschließungsantrag")
        self.assertEqual(related["200"]["documents"], ["21/101"])
        # A companion is not part of the Gesetzgebung's own documents.
        self.assertEqual({doc["dokumentnummer"] for doc in bills[0]["documents"]}, {"21/100", "21/5"})

    def test_an_item_without_a_gesetzgebung_yields_no_page(self) -> None:
        self.assertEqual(stored_bills(entry([ENTSCHLIESSUNG, ANTRAG, VERORDNUNG, WAHL], DOCS)), [])

    def test_the_same_gesetzgebung_over_two_sittings_stays_one_bill_with_one_companion_row(self) -> None:
        bills = stored_bills(
            entry([GESETZ, ENTSCHLIESSUNG], DOCS, "21/5", "2026-01-15"),
            entry([GESETZ, ENTSCHLIESSUNG], DOCS, "21/6", "2026-01-16"),
        )
        self.assertEqual(len(bills), 1)
        self.assertEqual([row["vorgang_id"] for row in bills[0]["related"]], ["200"])


class NeighbourItemTests(unittest.TestCase):
    # Value: protects=a decision stands under the Tagesordnungspunkt it was debated at, and a law's Reden, votes and Beratungen come from that one only; fails_when=the report's own list is read, which names a position under the next debate too when that begins on the page where the position ends (21/112: Einzelplan 06 ends and 07 begins on p. 14153; 21/110: the Haushaltsbegleitgesetz, 08 and 24 on p. 13928); why_new=49 decisions on five budget laws stood under the neighbouring Einzelplan too, and 338366 counted 69 Reden where the store has 51; seam=none
    def test_a_decision_stands_under_its_own_einzelplan_only(self) -> None:
        def budget(number: str, start: int, end: int, vorgang_id: str = "338317") -> tuple[dict, dict]:
            listed = {**position(vorgang_id, "Gesetzgebung", f"Gesetz {vorgang_id}", "21/112"), "id": f"p{number}", "vorgangsposition": "2. Beratung (Einzelpläne)", "dokumentart": "Plenarprotokoll"}
            listed["source"] = {"dokumentnummer": "21/112", "anfangsseite": start, "endseite": end}
            return listed, {"id": f"p{number}", "vorgang_id": vorgang_id, "vorgangstyp": "Gesetzgebung", "beschlussfassung": [
                {"beschlusstenor": "Annahme in Ausschussfassung", "abstimm_ergebnis_bemerkung": f"damit Annahme Epl {number}", "seite": str(end)}]}

        def item(index: int, number: str, start: int, end: int, *positions: dict) -> dict:
            return {"index": index, "top_id": f"Einzelplan {number}", "heading": f"hier: Einzelplan {number}", "xml_speech_count": 1,
                    "page_range": {"start": {"page": start}, "end": {"page": end}},
                    "xml_speakers": [{"rede_id": f"ID{number}", "char_count": 10, "speaker": {"display_name": f"Rede {number}", "last_name": f"Rede {number}"}}],
                    "api": {"positions": list(positions), "linked_drucksachen": []}}

        (ep06, raw06), (ep07, raw07) = budget("06", 14131, 14153), budget("07", 14153, 14174)
        beside, raw_beside = budget("99", 14131, 14153, "338366")
        sitting = entry([], [], number="21/112", date="2026-11-26")
        sitting["report"]["agenda_items"] = [item(2, "06", 14131, 14152, ep06, beside), item(3, "07", 14153, 14172, ep06, ep07, beside)]
        sitting["report"]["api_records"] = {"vorgangspositionen": [raw06, raw07, raw_beside]}
        sitting["report"]["protocol"]["id"] = "5900"
        sitting["report"]["agenda_items"][1]["votes"] = [vote_on("1", "Einzelplan 07", "21/7307", date="2026-11-26")]
        bills = {bill["vorgang_id"]: bill for bill in stored_bills(sitting)}

        verlauf = Page(bills_page.render_bill_detail(bills["338317"])).select('section[id="verlauf"]')[0]
        parts = [re.sub(r"\s+", " ", part.text()).strip() for part in verlauf.select(".bill-step-parts")[0].select("li")]
        self.assertEqual(parts, [
            f"Einzelplan {number} Beschluss laut DIP: Annahme in Ausschussfassung, damit Annahme Epl {number}, S. {page}" for number, page in (("06", 14153), ("07", 14174))])
        self.assertEqual([vote["id"] for vote in bills["338317"]["other_votes"]], ["1"])
        self.assertEqual([ref["top_id"] for ref in bills["338366"]["protocol_refs"]], ["Einzelplan 06"])
        self.assertEqual([speaker["name"] for speaker in bills["338366"]["speakers"]], ["Rede 06"])
        self.assertEqual(bills["338366"]["other_votes"], [])


class OneStepOneEntryTests(unittest.TestCase):
    def budget_day(self) -> dict:
        """A day of the Haushaltsgesetz as DIP gives it: one position for the whole day, one for each Einzelplan, and one no item lists."""
        def step(number: str, name: str, start: int, end: int, note: str) -> dict:
            return {**position("338317", "Gesetzgebung", "Haushaltsgesetz", "21/112"), "id": f"p{number}", "vorgangsposition": name, "dokumentart": "Plenarprotokoll",
                    "abstract": note, "source": {"dokumentnummer": "21/112", "anfangsseite": start, "endseite": end}}

        day = step("day", "2. Beratung", 14131, 14172, "Rednerlisten s. Einzelpläne")
        plans = [step(number, "2. Beratung (Einzelpläne)", start, end, f"Epl {number}") for number, start, end in (("06", 14131, 14152), ("07", 14153, 14172), ("32", 14180, 14180))]
        sitting = entry([], [], number="21/112", date="2026-11-26")
        sitting["report"]["agenda_items"] = [
            {"index": index, "top_id": f"Einzelplan {number}", "heading": f"hier: Einzelplan {number}", "xml_speech_count": 0,
             "page_range": {"start": {"page": start}, "end": {"page": end}}, "api": {"positions": [day, plan], "linked_drucksachen": []}}
            for index, number, start, end, plan in ((2, "06", 14131, 14152, plans[0]), (3, "07", 14153, 14172, plans[1]))]
        sitting["report"]["api_records"] = {"vorgangspositionen": [{**listed, "fundstelle": {**listed["source"], "pdf_url": "https://dserver.bundestag.de/btp/21/21112.pdf"}} for listed in (day, *plans)]}
        [bill] = stored_bills(sitting)
        return bill

    # Value: protects=a step stands once per day in the Verlauf, with every Einzelplan, its link and its note; fails-when=a budget day is printed once per Einzelplan, or an Einzelplan loses its note or link; why-this-layer=the record folds what DIP and the store give
    def test_a_budget_day_is_one_entry_per_step(self) -> None:
        bill = self.budget_day()
        self.assertEqual([event["kind"] for event in bill["events"]], ["2. Beratung", "2. Beratung (Einzelpläne)"])
        verlauf = Page(bills_page.render_bill_detail(bill)).select('section[id="verlauf"]')[0]
        whole, plans = verlauf.select(".bill-step-parts")
        page = "../protocols/plenarprotokoll-21-112.html"
        self.assertEqual([(link.text(), link.attrs["href"]) for link in whole.select("a")], [("Einzelplan 06", f"{page}#top-2"), ("Einzelplan 07", f"{page}#top-3")])
        self.assertEqual(whole.text().count("Rednerlisten s. Einzelpläne"), 1)
        self.assertEqual([re.sub(r"\s+", " ", part.text()).strip() for part in plans.select("li")], [
            "Einzelplan 06 Vermerk in DIP: Epl 06", "Einzelplan 07 Vermerk in DIP: Epl 07", "S. 14180 Vermerk in DIP: Epl 32"])
        self.assertEqual(verlauf.text().count("BT-PlPr. 21/112"), 2)

    # Value: protects=two positions on one Tagesordnungspunkt keep the link to it, in the Verlauf and at the top of the page; fails-when=several parts alone send the reader to the top of the sitting; why-this-layer=the record names the source of a step (72364: both parts on Tagesordnungspunkt 30)
    def test_two_parts_on_one_item_link_that_item(self) -> None:
        def listed(number: str, note: str) -> dict:
            return {**GESETZ, "id": f"p{number}", "vorgangsposition": "1. Beratung", "abstract": note}
        sitting = entry([listed("1", "Teil A"), listed("2", "Teil B")], DOCS)
        report = sitting["report"]
        report["api_records"] = {"vorgangspositionen": [dict(part) for part in report["agenda_items"][0]["api"]["positions"]]}
        [bill] = stored_bills(sitting)
        [step] = [event for event in bill["events"] if event["kind"] == "1. Beratung"]
        self.assertRegex(step["url"], r"#top-\d+$")
        self.assertRegex(step["source"], r"^BT-PlPr\. 21/5 · \S")
        self.assertEqual([(part.places, [detail.values for detail in part.details]) for part in step["parts"]], [((), [("Teil A",)]), ((), [("Teil B",)])])

    # Value: protects=pages no stored PDF belongs to stand on the page as text; fails-when=the build stops over one such step, or the page range is dropped; why-this-layer=pdf_url is nullable in the store and no stored sitting lacks it today
    def test_pages_without_a_stored_pdf_are_named_without_a_link(self) -> None:
        bill = self.budget_day()
        event = next(event for event in bill["events"] if event["kind"] == "2. Beratung (Einzelpläne)")
        event["parts"] = tuple(part._replace(places=tuple(place._replace(href=None) for place in part.places)) for part in event["parts"])
        [_whole, plans] = Page(bills_page.render_bill_detail(bill)).select(".bill-step-parts")
        self.assertIn("S. 14180", plans.text())
        self.assertEqual(plans.select("a"), [])

    # Value: protects=the Protokoll of a step is no step of its own; fails-when=every Beratung is followed by an entry "Plenarprotokoll" again, or its PDF is linked nowhere; why-this-layer=the record decides what an event is
    def test_the_protokoll_is_a_source_and_no_step(self) -> None:
        listed = {**GESETZ, "source": {"pdf_url": "https://dserver.bundestag.de/btp/21/21005.pdf"}}
        [bill] = stored_bills(entry([listed], DOCS))
        self.assertNotIn("Plenarprotokoll", [event["kind"] for event in bill["events"]])
        self.assertIn("21/5", [document["dokumentnummer"] for document in bill["documents"]])


class IndexCountTests(unittest.TestCase):
    # Value: protects=the list counts Drucksachen and never says 0 namentliche Abstimmungen; fails-when=a Protokoll counts as a Drucksache beside "Beratungen im Plenum", or a missing link reads as "no vote"; why-this-layer=the row words the record
    def test_a_row_counts_drucksachen_without_the_protokolle(self) -> None:
        [bill] = stored_bills(entry([GESETZ], DOCS))
        self.assertIn("21/5", [document["dokumentnummer"] for document in bill["documents"]])
        papers = [document for document in bill["documents"] if document["drucksachetyp"] != "Plenarprotokoll"]
        [row] = Page(bills_page.render_bills_index([bill])).select("[data-bill-row]")
        self.assertIn(f"{len(papers)} Drucksache", row.text())
        self.assertNotIn("Dokument", row.text())
        self.assertNotIn("namentliche", row.text())


def vote_on(vote_id: str, title: str, *numbers: str, date: str, description: str = "", result: str | None = None, source: str | None = None) -> dict:
    """A roll-call vote on the Drucksachen ``numbers``, as a report holds it."""
    return {"id": vote_id, "date": date, "title": title, "description": description, "document_numbers": list(numbers),
            "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={vote_id}",
            "result_raw": result, "result_source": source, "result_scope": "proposition",
            "total": {"yes": 10, "no": 5, "abstain": 0, "absent": 0}, "fractions": [], "members": []}


def vorgang_cache(numbers: dict[str, list[str]]) -> dict:
    """A Vorgang cache that names the Vorgänge of these Drucksachen and nothing else."""
    return {"version": 1, "vorgaenge": {}, "dokumentnummern": numbers}


def rival_bills_sitting() -> tuple[dict, dict]:
    """``(entry, Vorgang cache)`` of one TOP with two rival Gesetzentwürfe and an
    Antrag. Vote 703 is on an Änderungsantrag to the first: its only Drucksache is
    one no Vorgangsposition of the TOP names."""
    laws = [position("9001", "Gesetzgebung", "Gesetz zur Sache (Regierung)", "20/101"),
            position("9002", "Gesetzgebung", "Gesetz zur Sache (Opposition)", "20/102"),
            position("9003", "Antrag", "Antrag zur Sache", "20/104")]
    docs = [{"vorgang_id": law["vorgang_id"], "dokumentnummer": law["drucksache"], "herausgeber": "BT"} for law in laws]
    sitting = entry(laws, docs, number="20/500", date="2023-05-10")
    item = sitting["report"]["agenda_items"][0]
    item["heading"] = "Zweite und dritte Beratung des Gesetzes zur Sache"
    item["xml_drucksachen"] = [{"dokumentnummer": number} for number in ("20/101", "20/102", "20/104", "20/110")]
    item["votes"] = [
        vote_on(vote_id, title, *numbers, date="2023-05-10", description=description, result=result, source=source)
        for vote_id, title, description, numbers, result, source in (
            ("701", "Gesetz der Regierung", "Gesetzentwurf der Bundesregierung", ["20/101"], "accepted", "official"),
            ("702", "Gesetz der Opposition", "Gesetzentwurf der Fraktion X", ["20/102"], "rejected", "derived"),
            ("703", "Gesetz der Regierung", "Änderungsantrag der Fraktion X", ["20/110"], None, None),
            ("704", "Antrag zur Sache", "Antrag der Fraktion Y", ["20/104"], "rejected", "official"),
        )
    ]
    numbers = {"20/101": ["9001"], "20/102": ["9002"], "20/104": ["9003"], "20/110": ["9001"]}
    [sitting] = persistable([sitting])
    return sitting, vorgang_cache(numbers)


class VoteListTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        sitting, cache = rival_bills_sitting()
        cls.bills = {bill["vorgang_id"]: bill for bill in stored_bills(sitting, vorgang_cache=cache)}

    # Value: protects=a law page's main vote list is vote_proceedings for its Vorgang: a rival bill's vote on the same TOP is not in it, a vote whose Drucksache no Vorgangsposition of the TOP names is, and every other vote of the TOP stands in the second list; fails_when=the list is matched by Drucksache numbers of the TOP again; why_new=104 of 398 law-vote pairs on the pages belonged to another Vorgang and 50 were missing; seam=none
    def test_the_main_list_holds_the_votes_the_store_links_to_the_law(self) -> None:
        bills = self.bills
        self.assertEqual([vote["id"] for vote in bills["9001"]["votes"]], ["703", "701"])
        self.assertEqual([vote["id"] for vote in bills["9001"]["other_votes"]], ["704", "702"])
        self.assertEqual([vote["id"] for vote in bills["9002"]["votes"]], ["702"])
        self.assertEqual([vote["id"] for vote in bills["9002"]["other_votes"]], ["704", "703", "701"])

    # Value: protects=a law the Bundestag rejected does not show the vote that adopted its rival when one Beschlussempfehlung covers both: that vote stands in the second list; fails_when=a Drucksache number naming two laws puts the vote on both (31 law-vote pairs on 30 pages, "Angenommen" on 7 rejected laws); why_new=the main list claims every vote in it is on this law; seam=none
    def test_a_beschlussempfehlung_on_two_bills_puts_the_vote_on_its_own_bill_only(self) -> None:
        sitting, cache = rival_bills_sitting()
        cache["dokumentnummern"]["20/109"] = ["9001", "9002"]
        for vote in sitting["report"]["agenda_items"][0]["votes"]:
            if vote["id"] in ("701", "702"):
                vote["document_numbers"].append("20/109")
        bills = {bill["vorgang_id"]: bill for bill in stored_bills(sitting, vorgang_cache=cache)}
        self.assertEqual([(vote["id"], vote["application_result"]) for vote in bills["9002"]["votes"]], [("702", "rejected")])
        self.assertIn("701", [vote["id"] for vote in bills["9002"]["other_votes"]])
        self.assertEqual([vote["id"] for vote in bills["9001"]["votes"]], ["703", "701"])

    # Value: protects=a vote on an Entschließungsantrag to this Gesetz has a list of its own, also when it was called under another Tagesordnungspunkt, and the page says that no vote was on the Vorhaben itself, not that there was none; the rival debated with it keeps the vote under "nicht zugeordnet"; the Verlauf stays without it; fails_when=the vote stands under "nicht zugeordnet" on the page of its own Gesetz (30 of the 301 pairs) or on no page of it (5 votes); why_new=DIP books such a vote under the Antrag alone; seam=none
    def test_a_vote_on_an_entschliessungsantrag_stands_on_the_page_of_its_law(self) -> None:
        laws = [position("9001", "Gesetzgebung", "Zweites Gesetz zur Sache", "20/101"), position("9002", "Gesetzgebung", "Gesetz zur Sache (Opposition)", "20/102")]
        sitting = entry(laws, [], number="20/500", date="2023-05-10")
        sitting["report"]["protocol"]["id"] = "5900"
        sitting["report"]["api_records"] = {"vorgangspositionen": [
            {"id": f"pos-{vorgang_id}", "vorgang_id": vorgang_id, "vorgangstyp": kind, "titel": f"{kind} zum Zweiten Gesetz zur Sache",
             "mitberaten": [{"id": law["vorgang_id"], "vorgangstyp": law["vorgangstyp"], "titel": law["titel"]} for law in laws]}
            for vorgang_id, kind in (("9101", derive.ENTSCHLIESSUNGSANTRAG), ("9102", derive.ENTSCHLIESSUNGSANTRAG), ("9103", "Antrag"))]}
        first, second = sitting["report"]["agenda_items"][0], {"index": 2, "top_id": "TOP 2", "heading": "Weitere Abstimmungen", "xml_speech_count": 0, "api": {"positions": [], "linked_drucksachen": []}}
        sitting["report"]["agenda_items"].append(second)
        for item, vote_id, title, number in ((first, "801", "Zur Sache (Entschließungsantrag A)", "20/201"), (second, "802", "Zur Sache (Entschließungsantrag B)", "20/202"),
                                             (first, "803", "Gesetz der Opposition", "20/102"), (second, "804", "Zur Sache (Antrag)", "20/203")):
            item.setdefault("xml_drucksachen", []).append({"dokumentnummer": number})
            item.setdefault("votes", []).append(vote_on(vote_id, title, number, date="2023-05-10"))
        cache = vorgang_cache({"20/201": ["9101"], "20/202": ["9102"], "20/203": ["9103"], "20/102": ["9002"]})
        bills = {bill["vorgang_id"]: bill for bill in stored_bills(sitting, vorgang_cache=cache)}
        lists = {law: [[vote["id"] for vote in bill[field]] for field in ("votes", "entschliessung_votes", "other_votes")] for law, bill in bills.items()}
        self.assertEqual(lists, {"9001": [[], ["802", "801"], ["803"]], "9002": [["803"], [], ["801"]]})
        self.assertNotIn("Namentliche Abstimmung", [event["kind"] for event in bills["9001"]["events"]])

        section = Page(bills_page.render_bill_detail(bills["9001"])).select('section[id="abstimmungen"]')[0]
        self.assertEqual([heading.text() for heading in section.select("h3")],
                         ["Abstimmungen über Entschließungsanträge zu diesem Gesetz", "Weitere namentliche Abstimmungen am selben Tagesordnungspunkt"])
        self.assertEqual([vote_list.links() for vote_list in section.select("ul.bill-votes")],
                         [[f"../protocols/plenarprotokoll-20-500.html#vote-{vote_id}" for vote_id in ids] for ids in (("802", "801"), ("803",))])
        self.assertIn("Keine namentliche Abstimmung über dieses Vorhaben selbst in den erfassten Daten verknüpft.", section.text())
        self.assertNotIn("Keine namentliche Abstimmung in den erfassten Daten verknüpft.", section.text())
        overview = Page(bills_page.render_bills_index([bills["9001"], bills["9002"]])).select("article")
        self.assertIn("1 Beratung im Plenum · 2 Abstimmungen über Entschließungsanträge dazu", overview[0].text())
        self.assertNotIn("Entschließungsantr", overview[1].text())
        rival = Page(bills_page.render_bill_detail(bills["9002"])).select('section[id="abstimmungen"]')[0]
        self.assertEqual([heading.text() for heading in rival.select("h3")], ["Weitere namentliche Abstimmungen am selben Tagesordnungspunkt"])
        only_others = Page(bills_page.render_bill_detail({**bills["9002"], "votes": []})).select('section[id="abstimmungen"]')[0]
        self.assertIn("Keine namentliche Abstimmung über dieses Vorhaben selbst in den erfassten Daten verknüpft.", only_others.text())

    # Value: protects=a stored vote without a sitting (votes.protocol_id can be NULL) stands in the list without a link; fails_when=the reader drops it and the page crashes on the id vote_proceedings still names; why_new=the store deletes a vote with its sitting's refresh, not with the sitting; seam=none
    def test_a_vote_without_a_sitting_keeps_its_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sitting, cache = rival_bills_sitting()
            path = build_site_store(Path(tmp) / "site", [sitting], vorgang_cache=cache)
            conn = pulse_store.connect(path)
            with conn:
                conn.execute("UPDATE votes SET protocol_id = NULL WHERE id = '701'")
            conn.close()
            bills = {bill["vorgang_id"]: bill for bill in build.read_bills(path)}
        section = Page(bills_page.render_bill_detail(bills["9001"])).select('section[id="abstimmungen"]')[0]
        self.assertIn("BT-PlPr. ohne Nummer", section.text())
        self.assertNotIn("../protocols/plenarprotokoll-20-500.html#vote-701", section.links())
        [event] = [event for event in bills["9001"]["events"] if event.get("vote_id") == "701"]
        self.assertEqual((event["source"], event["url"]), ("", None))

    # Value: protects=the build writes the pages from the store it was given, with its votes and its Drucksachen; fails_when=the component reads the cached reports, or another store; why_new=the page tests call collect_bill_pages themselves; seam=none
    def test_the_build_component_reads_the_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sitting, cache = rival_bills_sitting()
            site = Path(tmp) / "site"
            listed = bulk_folder(Path(tmp) / "dip-bulk", {"vorgang_id": LOBBYREGISTER, "dokumentnummer": "19/22179", "herausgeber": "BT", "drucksachetyp": "Gesetzentwurf"})
            path = build_site_store(site, [sitting, lobbyregister_entry()], vorgang_cache=cache, dip_bulk_dir=listed)
            BILLS_COMPONENT.write_pages(site, {
                "database_path": path, "selection": build.publication_selection(),
                "coverage": build.sitting_coverage.UNKNOWN,
                "read_bills": build.read_bills,
            })
            self.assertIn("#vote-701", (site / "bills" / "bill-9001.html").read_text(encoding="utf-8"))
            self.assertIn("BT-Drs. 19/22179", (site / "bills" / f"bill-{LOBBYREGISTER}.html").read_text(encoding="utf-8"))

    # Value: protects=the timeline and the overview count carry the main list only, one entry per vote even where two votes of a day share a title; fails_when=a vote on a rival bill enters the timeline and "Zuletzt erfasst", or the Änderungsantrag and the final vote collapse into one entry; why_new=both used to read the TOP's votes; seam=none
    def test_the_timeline_and_the_count_use_the_main_list_only(self) -> None:
        bill = self.bills["9001"]
        events = [event for event in bill["events"] if event["kind"] == "Namentliche Abstimmung"]
        self.assertEqual([event["url"] for event in events],
                         [f"../protocols/plenarprotokoll-20-500.html#vote-{vote_id}" for vote_id in ("703", "701")])
        self.assertIn("2 namentliche Abstimmungen", Page(bills_page.render_bills_index([bill])).text())

    # Value: protects=each row of the vote lists names what was voted on, gives the outcome in words (also when there is none) and links to the vote's panel in the Dossier; fails_when=an Änderungsantrag titled like the law shows a bare "Abgelehnt", a missing outcome is silent, or the link leaves the site; why_new=the page gave title and date only; seam=none
    def test_the_vote_lists_give_subject_outcome_and_the_panel_link(self) -> None:
        markup = bills_page.render_bill_detail(self.bills["9001"])
        section = Page(markup).select('section[id="abstimmungen"]')[0]
        own, other = section.select("ul.bill-votes")
        self.assertEqual(own.links() + other.links(), [f"../protocols/plenarprotokoll-20-500.html#vote-{vote_id}" for vote_id in ("703", "701", "704", "702")])
        rows = [re.sub(r"\s+", " ", row.text()).strip() for row in own.select("li") + other.select("li")]
        self.assertEqual(rows, [
            "Gesetz der Regierung Änderungsantrag der Fraktion X 10.05.2023 · BT-PlPr. 20/500 · Kein Ergebnis verfügbar",
            "Gesetz der Regierung Gesetzentwurf der Bundesregierung 10.05.2023 · BT-PlPr. 20/500 · Angenommen",
            "Antrag zur Sache Antrag der Fraktion Y 10.05.2023 · BT-PlPr. 20/500 · Abgelehnt",
            "Gesetz der Opposition Gesetzentwurf der Fraktion X 10.05.2023 · BT-PlPr. 20/500 · Abgelehnt (berechnet)",
        ])
        self.assertIn("Weitere namentliche Abstimmungen am selben Tagesordnungspunkt", section.text())
        alone = bills_page.render_bill_detail(dict(self.bills["9001"], other_votes=[]))
        self.assertNotIn("Weitere namentliche Abstimmungen", alone)


class SourceDataTests(unittest.TestCase):
    """The page once ended in a dump of its raw records ("Erfasste Quelldaten")."""

    # Value: protects=no bill page and no row of data/bills.json carries the text of a Rede, least of all of a withheld one, or a single member's vote; fails_when=the raw agenda items come back into the page or the file; why_new=the dump held the text of 31 withheld Reden (scope review Q7); seam=none
    def test_neither_the_page_nor_bills_json_carries_raw_records(self) -> None:
        sitting = entry([GESETZ], DOCS)
        sitting["report"]["protocol"]["id"] = "p1"
        item = sitting["report"]["agenda_items"][0]
        item["xml_speakers"] = [{"rede_id": "ID1", "speaker": {"display_name": "Ada Example"}, "text": "GESPROCHEN", "char_count": 10}]
        item["xml_withheld"] = [{"rede_id": "ID2", "reason": "test", "reason_detail": "test", "would_be": "speech", "sequence": 2, "char_count": 15, "word_count": 1, "nested_word_count": 0, "text": "ZURUECKGEHALTEN"}]
        item["votes"] = [{"id": "1", "title": "x", "members": [{"name": "EINZELSTIMME", "vote": "yes"}]}]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "data").mkdir()
            bills_page.write_bill_pages(Path(tmp), stored_bills(sitting))
            written = {path.name: path.read_text(encoding="utf-8") for path in Path(tmp).rglob("*") if path.is_file()}
        self.assertEqual(set(written), {"bill-100.html", "index.html", "bills.json"})
        for name, text in written.items():
            for absent in ("GESPROCHEN", "ZURUECKGEHALTEN", "EINZELSTIMME", "raw-block", "Erfasste Quelldaten", '"raw"'):
                self.assertFalse(absent in text, f"{absent} in {name}")

    # Value: protects=what only the dump held and a reader needs stands in the Verlauf: DIP's decision with vote type, tally, Drucksachen and page, the committees of an Überweisung with the lead one and a withdrawn one marked, and DIP's note on the step; fails_when=a step loses one of them, or "Aufhebung der Überweisung" reads as an Überweisung; why_new=none of the three is on another page or in the release; seam=none
    def test_the_verlauf_gives_the_decision_the_committees_and_the_note_of_a_step(self) -> None:
        sitting = entry([GESETZ], DOCS)
        sitting["report"]["api_records"] = {"vorgangspositionen": [dict(
            sitting["report"]["agenda_items"][0]["api"]["positions"][0], abstract="Zusammengeführt mit 21/99",
            beschlussfassung=[
                {"beschlusstenor": "Ablehnung des Änderungsantrags", "abstimmungsart": "Namentliche Abstimmung",
                 "abstimm_ergebnis_bemerkung": "117:482:4", "dokumentnummer": "21/110", "seite": "24003B"},
                {"beschlusstenor": "Annahme <b>der</b> Vorlage", "mehrheit": "Zweidrittelmehrheit", "dokumentnummer": "21/100, 21/105"},
                {"beschlusstenor": "Überweisung"},
                None,
            ],
            ueberweisung=[
                {"ausschuss": "Innenausschuss", "ausschuss_kuerzel": "InnenA", "federfuehrung": True},
                {"ausschuss": "Haushaltsausschuss", "federfuehrung": False, "ueberweisungsart": "gemäß § 96 Geschäftsordnung BT"},
                {"ausschuss": "Rechtsausschuss", "federfuehrung": False, "ueberweisungsart": "Aufhebung der Überweisung"},
            ],
        ), None, "junk"]}
        [bill] = stored_bills(sitting)
        timeline = Page(bills_page.render_bill_detail(bill)).select('section[id="verlauf"]')[0]
        [step] = [row for row in timeline.select("li") if "1. Beratung" in row.text()]
        decisions, committees, note = step.select(".bill-step-fact")
        # The label stands once, however many decisions a step has.
        self.assertEqual(decisions.text().count("laut DIP"), 1)
        self.assertEqual([line.text() for line in decisions.select("li")], [
            "Ablehnung des Änderungsantrags, Namentliche Abstimmung, 117:482:4 (21/110), S. 24003 B",
            "Annahme <b>der</b> Vorlage, Zweidrittelmehrheit (21/100, 21/105)",
            "Überweisung",
        ])
        self.assertEqual(committees.text(), "Ausschüsse laut DIP: Innenausschuss (federführend); Haushaltsausschuss (gemäß § 96 Geschäftsordnung BT); "
                                            "Rechtsausschuss (Aufhebung der Überweisung)")
        self.assertEqual(note.text(), "Vermerk in DIP: Zusammengeführt mit 21/99")


class LawWithoutAgendaItemTests(unittest.TestCase):
    def lobbyregister(self, *entries: dict) -> dict:
        draft = {"vorgang_id": LOBBYREGISTER, "dokumentnummer": "19/22179", "drucksachetyp": "Gesetzentwurf", "datum": "2020-09-08",
                 "titel": "Lobbyregistergesetz", "herausgeber": "BT", "url": "https://dserver.bundestag.de/btd/19/221/1922179.pdf",
                 "urheber": ["Fraktion der CDU/CSU", "Fraktion der SPD"]}
        bills = stored_bills(*entries, drucksachen=[draft, dict(draft, vorgang_id="1", dokumentnummer="19/1")])
        return {bill["vorgang_id"]: bill for bill in bills}[LOBBYREGISTER]

    # Value: protects=a Gesetz DIP records in a stored sitting has a page also when no Tagesordnungspunkt lists it: title, each reading with date, sitting, pages and decision, a Nachtrag marked as one, and its Drucksachen from the staged DIP lists; fails_when=the page of the Lobbyregistergesetz (266665) is missing or loses one of them; why_new=906 of 2,420 Gesetze had no page; seam=none
    def test_a_law_without_an_agenda_item_has_a_page_with_its_readings(self) -> None:
        bill = self.lobbyregister(lobbyregister_entry())
        page = Page(bills_page.render_bill_detail(bill))
        self.assertIn("Lobbyregistergesetz - LobbyRG", page.select("h1")[0].text())
        self.assertEqual((bill["latest_date"], bill["latest_step"]), ("2021-03-25", "3. Beratung"))
        rows = [row for row in page.select('section[id="verlauf"]')[0].select("li") if row.select("strong")]
        steps = [(event["kind"], [line.text() for line in row.select("p")]) for event, row in zip(bill["events"], rows, strict=True)]
        decision = "Beschluss laut DIP: Annahme in Ausschussfassung (19/22179, 19/27922), S. 27602 B"
        self.assertEqual(steps, [
            ("3. Beratung", [decision, "BT-PlPr. 19/218, S. 27602 B"]),
            ("2. Beratung", ["S. 27594 A bis 27602 D", decision, "S. 27672 D bis 27677 A", "In DIP als Nachtrag geführt", "BT-PlPr. 19/218"]),
            ("Gesetzentwurf", ["BT-Drs. 19/22179"]),
        ])
        self.assertIn("https://dserver.bundestag.de/btp/19/19218.pdf#P.27594", page.links())
        self.assertIn("Fraktion der CDU/CSU, Fraktion der SPD", page.select('section[id="dokumente"]')[0].text())

    # Value: protects=the page names the missing Tagesordnungspunkt as the reason why no Reden stand there, never a count of 0, links the sitting's Dossier, and the overview row says the same; fails_when=a law with nine Reden reads "0 Reden", "Erfasste Personen: 0" or "Keine Reden"; why_new=an unassigned law used to have no page, so no text for it existed; seam=none
    def test_it_says_why_no_reden_are_listed_and_never_counts_zero(self) -> None:
        bill = self.lobbyregister(lobbyregister_entry())
        markup = bills_page.render_bill_detail(bill)
        page = Page(markup)
        speakers = page.select('section[id="redner"]')[0].text()
        self.assertIn("kein Tagesordnungspunkt zugeordnet. Reden sind deshalb hier nicht aufgeführt", speakers)
        for absent in ("0 Reden", "Personen: 0", "Keine Reden", "Ada Example"):
            self.assertNotIn(absent, page.text())
        debates = page.select('section[id="plenarstellen"]')[0]
        [row] = debates.select("li")
        self.assertEqual(re.sub(r"\s+", " ", row.text()).strip(),
                         "BT-PlPr. 19/218 25.03.2021 · 2. Beratung, 3. Beratung · S. 27594 A bis 27602 D · kein Tagesordnungspunkt zugeordnet")
        self.assertEqual(row.links(), ["../protocols/plenarprotokoll-19-218.html"])
        overview = Page(bills_page.render_bills_index([bill])).select("article")[0].text()
        self.assertIn("1 Beratung im Plenum · kein Tagesordnungspunkt zugeordnet", overview)

    # Value: protects=when a later run assigns the reading to a Tagesordnungspunkt, the page gains the link, the TOP and its Reden with no other change, and a third reading on the pages of the assigned second one is no separate Beratung; fails_when=the law keeps two entries for one debate or the note stays; why_new=the assignment of DIP positions is being extended; seam=none
    def test_a_later_assignment_turns_the_page_into_a_full_one(self) -> None:
        entry_ = lobbyregister_entry()
        report = entry_["report"]
        report["agenda_items"][0]["api"]["positions"] = [validator.compact_position(report["api_records"]["vorgangspositionen"][0])]
        bill = self.lobbyregister(entry_)
        page = Page(bills_page.render_bill_detail(bill))
        [row] = page.select('section[id="plenarstellen"]')[0].select("li")
        self.assertIn("../protocols/plenarprotokoll-19-218.html#top-7", row.links())
        self.assertIn("Ada Example", page.select('section[id="redner"]')[0].text())
        self.assertNotIn("kein Tagesordnungspunkt zugeordnet", page.text())
        self.assertEqual([event["kind"] for event in bill["events"] if event["kind"].endswith("Beratung")], ["3. Beratung", "2. Beratung"])
        self.assertEqual([place.label for part in bill["events"][1]["parts"] for place in part.places], ["Tagesordnungspunkt 10", "S. 27672 D bis 27677 A"])

    # Value: protects=a third reading DIP places after the counting of a roll call, pages behind the Tagesordnungspunkt that holds the second, is that debate and adds no Beratung, while its decision stays in the Verlauf; fails_when=only a page inside the item's range joins the two (30 laws, 283166 with 3 Beratungen for 2, and "Reden von dort können hier fehlen" about a debate whose Reden stand there); why_new=the result of a namentliche Abstimmung is announced after the next debate; seam=none
    def test_a_third_reading_printed_after_the_roll_call_is_no_second_debate(self) -> None:
        def sitting(second: str, *others: tuple[str, int, int]) -> tuple[dict, dict]:
            entry_ = lobbyregister_entry()
            report = entry_["report"]
            raw = report["api_records"]["vorgangspositionen"] = [report["api_records"]["vorgangspositionen"][0]]
            raw[0]["vorgangsposition"] = second
            raw += [{**raw[0], "id": f"other-{index}", "vorgangsposition": step, "beschlussfassung": [],
                     "fundstelle": {**raw[0]["fundstelle"], "anfangsseite": start, "endseite": end}}
                    for index, (step, start, end) in enumerate(others)]
            report["agenda_items"][0]["api"]["positions"] = [validator.compact_position(raw[0])]
            bill = self.lobbyregister(entry_)
            return bill, Page(bills_page.render_bill_detail(bill))

        bill, page = sitting("2. Beratung", ("3. Beratung", 27620, 27621))
        self.assertEqual(len(bill["protocol_refs"]), 1)
        self.assertNotIn("Reden von dort", page.text())
        self.assertIn("1 Beratung im Plenum", Page(bills_page.render_bills_index([bill])).text())
        self.assertIn("BT-PlPr. 19/218, S. 27620 A bis 27621 D", page.select('section[id="verlauf"]')[0].text())
        # The first reading of the same day is a debate of its own, and so is a
        # Haushaltsgesetz's third beside its Einzelpläne.
        for second, other in (("2. Beratung", ("1. Beratung", 27550, 27551)), ("2. Beratung (Einzelpläne)", ("3. Beratung", 27620, 27640))):
            with self.subTest(other=other):
                bill, page = sitting(second, other)
                self.assertEqual([ref.get("steps") for ref in bill["protocol_refs"]], [None, [other[0]]])
                self.assertIn("Bei 1 Beratung im Plenum ist kein Tagesordnungspunkt zugeordnet.", page.text())

    # Value: protects=a law with one reading on a Tagesordnungspunkt and one without keeps the Reden of the first and says that Reden of the other can be missing; fails_when=the second reading vanishes, or the list of speakers looks complete; why_new=634 laws with a page gain such a reading; seam=none
    def test_a_law_with_one_unassigned_reading_says_reden_can_be_missing(self) -> None:
        sitting = entry([dict(GESETZ, vorgang_id=LOBBYREGISTER)], DOCS, number="19/174", date="2020-09-11")
        sitting["report"]["agenda_items"][0].update(xml_speech_count=1, xml_speakers=[{"rede_id": "ID1", "speaker": {"display_name": "Bruno Beispiel"}, "char_count": 10}])
        page = Page(bills_page.render_bill_detail(self.lobbyregister(sitting, lobbyregister_entry())))
        self.assertEqual(len(page.select('section[id="plenarstellen"]')[0].select("li")), 2)
        speakers = page.select('section[id="redner"]')[0].text()
        self.assertIn("Bruno Beispiel", speakers)
        self.assertIn("Bei 1 Beratung im Plenum ist kein Tagesordnungspunkt zugeordnet. Reden von dort können hier fehlen.", speakers)

    # Value: protects=a Gesetz whose readings stand on a Tagesordnungspunkt by their printed paper alone keeps the Drucksachen and the Urheber of the staged DIP lists, and its own number is not that of the Protokoll; fails_when=the Protokoll page of a reading counts as a Drucksache, so the lists are not asked; why_new=587 of 2,420 pages lost their Drucksachen that way, and it raised no warning; seam=none
    def test_a_law_placed_by_its_paper_keeps_its_drucksachen(self) -> None:
        sitting = lobbyregister_entry()
        [item] = sitting["report"]["agenda_items"]
        item["page_range"] = {"start": {"page": 27594}, "end": {"page": 27602}}
        item["xml_drucksachen"] = [{"dokumentnummer": "19/22179", "url": None}]
        self.assertGreater(paper_links.place(sitting["report"], {LOBBYREGISTER: {"19/22179"}}), 0)
        bill = self.lobbyregister(sitting)
        self.assertIn("19/22179", [doc["dokumentnummer"] for doc in bill["documents"]])
        self.assertEqual(bill["primary_document"], "19/22179")

    # Value: protects=a law whose Drucksachen no staged DIP list names still has its page, and the overview counts no 0 documents for a law that has some; fails_when=the law without papers is left out, or its row says "0 Dokumente"; why_new=the lists are optional, gitignored and staged one month at a time (the build warns about Drucksachen without metadata: test_missing_metadata); seam=none
    def test_without_the_staged_lists_the_page_stands(self) -> None:
        for listed in ([], [{"vorgang_id": "1", "dokumentnummer": "19/1"}]):
            with self.subTest(listed=listed):
                [bill] = stored_bills(lobbyregister_entry(), drucksachen=listed)
                self.assertIn("Keine Dokumente in den erfassten Daten verknüpft.", bills_page.render_bill_detail(bill))
                self.assertNotIn("0 Drucksachen", bills_page.render_bills_index([bill]))

    # Value: protects=a Drucksache whose number DIP corrected between two downloads of the newest month stands once on the law's page; fails_when=the open list of that month, which the prefetch leaves beside the dated one, is read too; why_new=the newest month is staged twice; seam=collect_bill_pages
    def test_a_finished_month_replaces_its_open_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name, number in (("2020-09-01_open", "19/22178"), ("2020-09-01_2020-09-30", "19/22179")):
                (Path(tmp) / "wp19").mkdir(exist_ok=True)
                (Path(tmp) / "wp19" / f"drucksachen-{name}.json").write_text(json.dumps({"positions": [{"compact": {
                    "vorgang_id": LOBBYREGISTER, "dokumentnummer": number, "drucksachetyp": "Gesetzentwurf", "datum": "2020-09-08"}}]}))
            [bill] = build.read_bills(build_site_store(Path(tmp) / "site", [lobbyregister_entry()], dip_bulk_dir=Path(tmp)))
        self.assertEqual([doc["dokumentnummer"] for doc in bill["documents"]], ["19/22179"])


class SlugTests(unittest.TestCase):
    # Value: protects=the names the data pages link to are those of the pages the build writes, a law on no Tagesordnungspunkt among them; fails_when=read_bill_slugs and collect_bill_pages differ on which Vorgang is a Gesetz with a page, so a link is dead or missing; why_new=the export asks for the names alone; seam=none
    def test_the_slugs_are_those_of_the_pages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = build_site_store(Path(tmp) / "site", persistable([entry([GESETZ, ENTSCHLIESSUNG, WAHL], DOCS), lobbyregister_entry()]))
            self.assertEqual(build.read_bill_slugs(path), {"bill-100", f"bill-{LOBBYREGISTER}"})
            self.assertEqual({bill["slug"] for bill in build.read_bills(path)}, build.read_bill_slugs(path))
            self.assertEqual(build.read_bill_slugs(Path(tmp) / "none.sqlite"), set())


class PageTests(unittest.TestCase):
    # Value: protects=the bill detail page and the empty-archive Puls page each end in the Impressum/Datenschutz links with the prefix of their depth; fails_when=one of these footers loses the legal span (the demo build never renders them, so test_demo_site cannot see it); why_new=test_demo_site checks only the pages the demo builds, and these two footers were asserted nowhere; seam=render_bill_detail, render_pulse_shell; no_claim=other footer text; the Fakt-Woche page (test_facts) and the Daten page (test_daten_page)
    def test_pages_the_demo_does_not_build_still_link_the_legal_pages(self) -> None:
        bill = stored_bills(entry([GESETZ], DOCS))[0]
        pages = (
            ("bill detail", bills_page.render_bill_detail(bill), 1),
            ("empty Puls page", puls_page.render_pulse_shell(build.publication_selection(), "Es wurden noch keine Sitzungen erzeugt."), 0),
        )
        for label, markup, depth in pages:
            with self.subTest(label):
                prefix = "../" * depth
                footer = markup.split("<footer")[-1]
                self.assertIn(f'<span class="legal-links">&middot; <a href="{prefix}impressum.html">Impressum</a>', footer)
                self.assertNotRegex(footer, r"\.\s*<span class=\"legal-links\">")
                self.assertIn(f'<a href="{prefix}datenschutz.html">Datenschutz</a>', footer)

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = Path(tmp.name)
        (cls.out / "data").mkdir()
        cls.bills = stored_bills(entry([GESETZ, ENTSCHLIESSUNG, ANTRAG], DOCS))
        bills_page.write_bill_pages(cls.out, cls.bills)

    def test_the_gesetzgebung_has_a_page_its_companions_do_not(self) -> None:
        pages = sorted(path.name for path in (self.out / "bills").glob("bill-*.html"))
        self.assertEqual(pages, [f"{self.bills[0]['slug']}.html"])
        detail = (self.out / "bills" / pages[0]).read_text(encoding="utf-8")
        self.assertIn("Weitere Vorgänge zu diesem Tagesordnungspunkt", detail)
        self.assertNotIn("Begleitende Vorlagen", detail)
        self.assertIn("Entschließung zum Gesetz zur Sache", detail)
        self.assertIn("Entschließungsantrag", detail)
        self.assertIn("21/101", detail)
        self.assertNotIn(bill_rows.bill_slug("200"), detail)

    def test_a_link_to_a_vorgang_without_a_page_is_plain_text(self) -> None:
        slugs = {bill["slug"] for bill in self.bills}
        link = lambda vorgang: daten.resolve_entity_link(  # noqa: E731
            "proceeding", vorgang, mp_lookup={}, document_numbers=set(), bill_slugs=slugs
        )
        self.assertEqual(link("100"), f"bills/{self.bills[0]['slug']}.html")
        self.assertIsNone(link("200"))

    def test_no_generated_page_links_to_a_bill_page_that_does_not_exist(self) -> None:
        existing = {path.name for path in (self.out / "bills").glob("*.html")}
        for page in (self.out / "bills").glob("*.html"):
            for href in re.findall(r'href="(?:\.\./bills/|bills/)?(bill-[^"#]+\.html)"', page.read_text(encoding="utf-8")):
                self.assertIn(href, existing, f"{page.name} links to a missing {href}")

    def test_public_labels_say_gesetzesvorhaben(self) -> None:
        index = (self.out / "bills" / "index.html").read_text(encoding="utf-8")
        detail = (self.out / "bills" / f"{self.bills[0]['slug']}.html").read_text(encoding="utf-8")
        retired = re.compile(r"\b(Gesetze verfolgen|Alle Gesetze|Aktuelle Gesetze|Verfolgte Gesetze|Gefolgte Gesetze)\b|>Gesetze<")
        for markup in (index, detail):
            self.assertIn("Gesetzesvorhaben", markup)
            # assertIsNone, not assertNotIn: a failing assertNotIn prints the whole page.
            self.assertIsNone(retired.search(markup))
        self.assertIn("Gesetzesvorhaben", index)
        self.assertIn("Alle Gesetzesvorhaben", detail)
        self.assertNotIn("Folgen", index)
        header = html.render_global_header(depth=1, active="bills")
        self.assertIn(">Gesetzesvorhaben<", header)
        self.assertIsNone(re.search(r">Gesetze<", header))

    def test_generated_overview_is_readable_first_and_has_search_metadata(self) -> None:
        markup = bills_page.render_bills_index(browser_fixture_bills())
        page = Page(markup)
        controls = page.select(".bill-controls")
        self.assertEqual(len(controls), 1)
        self.assertEqual(controls[0].attrs.get("role"), "search")
        self.assertEqual(controls[0].attrs.get("aria-label"), "Gesetzesvorhaben finden")
        rows = [row.attrs for row in page.select("[data-bill-row]")]
        self.assertEqual(len(rows), 41)
        self.assertTrue(all("hidden" not in row for row in rows), "server-rendered rows must remain visible before enhancement")
        self.assertEqual(len({r["data-id"] for r in rows}), 41)
        self.assertTrue(all(r.get("data-search") and r.get("data-title") is not None for r in rows))
        self.assertTrue(any(r.get("data-date") == "" for r in rows))
        self.assertTrue(any("21/9876" in (r.get("data-search") or "") for r in rows))
        self.assertTrue(page.select("[data-bills-index]"))
        self.assertEqual(len(page.select("h2")), 41)
        for control in ("data-bill-search", "data-bill-year", "data-bill-sort"):
            found = page.select(f"[{control}]")
            self.assertEqual(len(found), 1, control)
            self.assertIn("disabled", found[0].attrs, control)
        self.assertTrue(any(e.attrs.get("tabindex") == "-1" for e in page.select("[data-bill-summary]")))
        for marker in ("data-bill-announcement", "data-bill-criteria", "data-bill-no-results", "data-bill-unavailable"):
            self.assertTrue(page.select(f"[{marker}]"), marker)

    def test_generated_empty_publication_offers_only_the_session_recovery(self) -> None:
        markup = bills_page.render_bills_index([])
        page = Page(markup)
        self.assertEqual(page.select(".bill-controls"), [])
        for control in ("data-bill-search", "data-bill-year", "data-bill-sort", "data-bill-reset", "data-bill-prev", "data-bill-next"):
            self.assertEqual(page.select(f"[{control}]"), [], control)
        self.assertIn("../overview.html", page.links())
        self.assertIn("Noch keine Gesetzesvorhaben verfügbar", page.text())

    def test_generated_detail_has_reading_order_and_expanded_speakers(self) -> None:
        bill = browser_fixture_bills()[0]
        bill["speakers"] = [
            {"name": f"Redner {i}", "party": "SPD", "speech_count": i + 1, "char_count": 100+i}
            for i in range(15)
        ]
        bill["documents"] = [
            {"dokumentnummer": "21/500", "drucksachetyp": "Gesetzentwurf", "urheber": ["A"],
             "url": "https://dip.bundestag.de/vorgang/1"},
            {"dokumentnummer": "PlPr 21/1", "drucksachetyp": "Plenarprotokoll", "urheber": ["B"]},
        ]
        markup = bills_page.render_bill_detail(bill, {})
        page = Page(markup)
        ids = [i for i in page.data("id") if i]
        expected = ["verlauf", "plenarstellen", "redner", "abstimmungen", "dokumente", "quellen"]
        positions = [ids.index(anchor) for anchor in expected]
        self.assertEqual(positions, sorted(positions))
        # Native details keeps the remaining names available without a script.
        self.assertGreaterEqual(len(page.select("details")), 1)
        text = page.text()
        self.assertIn("Weitere Rednerinnen und Redner", text)
        for speaker_class in (".bill-speaker-name", ".bill-speaker-role", ".bill-speaker-count"):
            self.assertGreaterEqual(len(page.select(speaker_class)), 15, speaker_class)
        self.assertIn("Dokumente", text)
        self.assertEqual(page.data("data-follow-id"), [])

    # Value: protects=a Gesetz says how many Sitzungen of its own Wahlperiode its Reden can come from; fails_when=another Wahlperiode's gap shows on it, a complete Wahlperiode gets a line, or a Gesetz without a Wahlperiode passes as complete while a Sitzung is missing; why_new=TODOS "Say when a count covers only Sitzungen mit Dossier"; seam=none
    def test_speaker_section_names_the_missing_sitzungen_of_its_wahlperiode(self) -> None:
        from test_build_site import coverage_of
        dossiers = {"20/1": "2021-10-26", "21/115": "2026-12-10", "21/116": "2026-12-11"}
        gap = coverage_of(dossiers, {"21/117": "2026-12-16"})
        complete = coverage_of(dossiers, {})
        note = "<p>Gezählt sind nur Sitzungen mit Dossier.</p>"
        figures = "<p>Ausgewertet sind 2 von 3 Sitzungen der 21. Wahlperiode (nur Sitzungen mit Dossier).</p>"
        speaker = {"name": "A", "party": "SPD", "speech_count": 1, "char_count": 10}

        def lines(numbers: list[str], speakers: list[dict], **kwargs) -> str:
            bill = browser_fixture_bills()[0]
            bill["protocol_refs"] = [{"protocol_number": number} for number in numbers]
            bill["speakers"] = speakers
            section = bills_page.render_bill_detail(bill, {}, **kwargs).split('id="redner"')[1].split("</section>")[0]
            return section.split("Nach Zahl der erfassten Reden.</p>")[1].split("<p>Angegeben ist")[0].strip()

        for speakers in ([speaker], []):
            for numbers, kwargs, expected in (
                (["21/115", "21/116"], {"coverage": gap}, figures),
                (["21/115"], {"coverage": complete}, ""),
                (["21/115"], {}, note),
                (["20/1"], {"coverage": gap}, ""),
                ([], {"coverage": gap}, note),
                ([], {"coverage": complete}, ""),
                ([], {}, note),
                (["20/1", "21/115"], {"coverage": gap}, note),
            ):
                with self.subTest(numbers=numbers, speakers=len(speakers), expected=expected):
                    self.assertEqual(lines(numbers, speakers, **kwargs), expected)

    def test_a_law_without_an_agenda_item_names_the_missing_sitzungen_too(self) -> None:
        # Its readings come from the sittings with a Dossier alone, so the page must say when one is missing.
        from test_build_site import coverage_of
        dossiers = {"21/115": "2026-12-10", "21/116": "2026-12-11"}
        bill = {**browser_fixture_bills()[0], "without_item": True, "speakers": [], "protocol_refs": [{"protocol_number": "21/115"}]}

        def section(coverage) -> str:
            return bills_page.render_bill_detail(bill, {}, coverage=coverage).split('id="redner"')[1].split("</section>")[0]

        self.assertIn("<p>Ausgewertet sind 2 von 3 Sitzungen der 21. Wahlperiode (nur Sitzungen mit Dossier).</p>",
                      section(coverage_of(dossiers, {"21/117": "2026-12-16"})))
        self.assertNotIn("Ausgewertet sind", section(coverage_of(dossiers, {})))

    def test_plenary_labels_count_and_link_every_reference_including_without_speeches(self) -> None:
        refs = [
            {"protocol_number": "21/1", "href": "../protocols/plenarprotokoll-21-1.html#top-1", "speech_count": 0},
            {"protocol_number": "21/2", "href": "../protocols/plenarprotokoll-21-2.html#top-2", "speech_count": 3},
            {"protocol_number": "21/3", "href": "../protocols/plenarprotokoll-21-3.html#top-3"},
        ]
        for count, label in ((0, "Beratungen im Plenum"), (1, "Beratung im Plenum"), (3, "Beratungen im Plenum")):
            with self.subTest(count=count):
                bill = browser_fixture_bills()[0]
                bill["protocol_refs"] = refs[:count]
                overview = bills_page.render_bills_index([bill])
                self.assertIn(f"{count} {label}", Page(overview).text())
                detail = bills_page.render_bill_detail(bill, {})
                self.assertIn('<a href="#plenarstellen">Beratungen im Plenum</a>', detail)
                self.assertIn('id="plenarstellen"><h2>Beratungen im Plenum</h2>', detail)
                self.assertIn('aria-label="Beratungen im Plenum und Beteiligte"', detail)
                section = detail.split('id="plenarstellen"')[1].split('id="redner"')[0]
                self.assertEqual(section.count("<li>"), count)
                for ref in refs[:count]:
                    self.assertIn(f'<a href="{ref["href"]}">BT-PlPr. {ref["protocol_number"]}</a>', section)
                text = Page(section).text()
                explained = self.assertIn if count else self.assertNotIn
                explained("einer Sitzung, an dem dieses Vorhaben behandelt wurde – auch ohne erfasste Rede.", text)
                explained("Ein gemeinsamer Tagesordnungspunkt kann mehrere Vorhaben betreffen.", text)
                self.assertNotIn('id="debatten"', detail)
                self.assertNotIn('href="#debatten"', detail)

    # Value: protects=every glossary link on bill pages lands on an id the sources page really renders; fails_when=a slug/prefix/alias drifts from the sources-page anchor; why_new=only the href string of single terms was asserted, never the target; seam=none; no_claim=tooltip JS and in-browser :target scrolling (static HTML only)
    def test_every_glossary_link_on_bill_pages_resolves_to_a_sources_page_anchor(self) -> None:
        sources = quellen.page()
        source_ids = {i for i in Page(sources).data("id") if i}
        for term, entry in html.PARLIAMENTARY_GLOSSARY.items():
            self.assertIn(f"parlament-{entry['slug']}", source_ids, term)
        self.assertIn("parlamentarische-begriffe", source_ids)
        for alias, canonical in html._PARLIAMENTARY_TERM_ALIASES.items():
            self.assertIn(canonical, html.PARLIAMENTARY_GLOSSARY, alias)
        bill = browser_fixture_bills()[0]
        bill.update(
            latest_step="1. Beratung",
            events=[{"date": "2026-06-01", "kind": "Beschlussempfehlung/Bericht", "title": "x", "source": "s"}],
            documents=[
                {"dokumentnummer": "21/1", "drucksachetyp": "Beschlussempfehlung und Bericht"},
                {"dokumentnummer": "PlPr 21/1", "drucksachetyp": "Plenarprotokoll"},
            ],
            protocol_refs=[{"protocol_number": "21/1", "protocol_date": "2026-06-01", "top_id": "TOP 4"}],
            speakers=[{"name": "A", "party": "SPD", "speech_count": 1, "char_count": 1}],
        )
        linked = 0
        for markup in (bills_page.render_bill_detail(bill, {}), bills_page.render_bills_index([bill])):
            for element in Page(markup).select("[data-bill-help]"):
                href = element.attrs["href"]
                fragment = href.split("#", 1)[1]
                self.assertTrue(href.startswith("../sources.html#"), href)
                self.assertIn(fragment, source_ids, href)
                linked += 1
        self.assertGreaterEqual(linked, 8)

    # Value: protects=Bundesrat papers on a bill page are not presented as Bundestag Drucksachen, and the Sprechrolle citation says what it is; fails_when=the (B)/brd check is dropped and the Bundestag Drucksache tooltip is attached to Bundesrat documents, or the sources page calls our own term an official Bundestag explanation; why_new=document labels were tested with Bundestag papers only; seam=none; no_claim=completeness of DIP's (B)//brd/ marking (real data: all 2,047 Bundesrat documents carry it)
    def test_bundesrat_documents_are_not_labelled_as_bundestag_drucksachen(self) -> None:
        bill = browser_fixture_bills()[0]
        bill["documents"] = [
            {"dokumentnummer": "557/25(B)", "drucksachetyp": "Stellungnahme", "url": "https://dserver.bundestag.de/brd/2025/0557-25B.pdf"},
            {"dokumentnummer": "300/25", "drucksachetyp": "Gesetzentwurf", "url": "https://dserver.bundestag.de/brd/2025/0300-25.pdf"},
            {"dokumentnummer": "21/500", "drucksachetyp": "Gesetzentwurf", "url": "https://dserver.bundestag.de/btd/21/005/2100500.pdf"},
        ]
        documents = bills_page.render_bill_detail(bill, {}).split('id="dokumente"')[1].split('id="quellen"')[0]
        items = re.findall(r"<li><strong>(.*?)</strong>", documents)
        self.assertEqual(len(items), 3)
        for item, number in zip(items[:2], ("557/25(B)", "300/25")):
            self.assertTrue(item.startswith("Bundesrat-Drucksache <a "), item)
            self.assertIn(f">{number}</a>", item)
            self.assertNotIn("data-bill-help", item)
        self.assertIn(">Drucksache</a>", items[2])
        self.assertNotIn("Bundesrat", items[2])
        self.assertIn("Bundesrat", html.PARLIAMENTARY_GLOSSARY["Stellungnahme"]["kurz"])
        sources = quellen.page()
        sprechrolle = sources.split('id="parlament-sprechrolle"')[1].split("</section>")[0]
        self.assertIn(">Plenarprotokolle, in denen die Rolle erfasst ist</a>", sprechrolle)
        self.assertNotIn("Erläuterung beim Deutschen Bundestag", sprechrolle)
        drucksache = sources.split('id="parlament-drucksache"')[1].split("</section>")[0]
        self.assertIn(">Erläuterung beim Deutschen Bundestag</a>", drucksache)

    # Value: protects=bill detail tooltips have unique ids paired with aria-describedby, the timeline groups by date with undated last, and unsafe source URLs fail publication; fails_when=ids collide, grouping/ordering regresses, or an off-allowlist/http link is emitted; why_new=detail tests covered speakers and section order only; seam=none; no_claim=visual layout and tooltip behavior in a browser
    def test_detail_tooltip_ids_timeline_grouping_and_unsafe_event_urls(self) -> None:
        bill = browser_fixture_bills()[0]
        title = bill["title"]
        bill.update(
            events=[
                {"date": "2026-06-01", "kind": "Erste Beratung", "title": title, "source": "DIP-Vorgang", "url": "https://dip.bundestag.de/vorgang/100"},
                {"date": "2026-06-01", "kind": "Ausschussüberweisung", "title": "Überweisung <b>an</b> den Ausschuss", "source": None, "url": None},
                {"date": "2025-12-01", "kind": "Erste Beratung", "title": title, "source": "Quelle B", "url": None},
                {"date": None, "kind": "Gesetzgebung", "title": title, "source": "Quelle C", "url": None},
            ],
            documents=[
                {"dokumentnummer": "PlPr 21/1", "drucksachetyp": "Plenarprotokoll"},
                {"dokumentnummer": "21/500", "drucksachetyp": "Gesetzentwurf"},
                {"dokumentnummer": "21/501", "drucksachetyp": "Antrag"},
            ],
            protocol_refs=[
                {"protocol_number": "21/1", "protocol_date": "2026-06-01", "top_id": "Tagesordnungspunkt 4"},
                {"protocol_number": "21/2", "protocol_date": "2026-06-02", "top_id": "TOP 7"},
                {"protocol_number": "21/3", "protocol_date": "2026-06-03", "top_id": "Zusatzpunkt 21"},
                {"protocol_number": "21/4", "protocol_date": "2026-06-04", "top_id": "Einzelplan 06"},
                {"protocol_number": "21/5", "protocol_date": "2026-06-05", "top_id": "Tagesordnungspunkt\xa09"},
                {"protocol_number": "21/6", "protocol_date": "2026-06-06", "top_id": "Tagesordnungspunkt"},
            ],
            latest_step="Erste Beratung", latest_date="2026-06-01",
            votes=[{"title": "Abstimmung A", "application_result": None, "date": "2026-06-01", "href": "../protocols/plenarprotokoll-21-1.html#vote-100"}],
        )
        markup = bills_page.render_bill_detail(bill, {})
        page = Page(markup)
        self.assertIn('<ul class="bill-votes"><li><strong><a href="../protocols/plenarprotokoll-21-1.html#vote-100">Abstimmung A</a>', markup)
        self.assertIn(' · <a href="https://dip.bundestag.de/vorgang/100">DIP-Vorgang</a>', markup)
        ids = [i for i in page.data("id") if i]
        self.assertEqual(len(ids), len(set(ids)), "duplicate ids break aria-describedby and anchors")
        helped = [e.attrs for e in page.select("[data-bill-help]")]
        self.assertGreaterEqual(len(helped), 8)
        for attrs in helped:
            self.assertEqual(attrs["aria-describedby"], attrs["data-bill-help"])
            self.assertIn(attrs["data-bill-help"], ids)
        dates = re.findall(r'<h3 class="bill-event-date">(.*?)</h3>', markup)
        self.assertEqual(len(dates), 3)
        self.assertIn('datetime="2026-06-01"', dates[0])
        self.assertIn('datetime="2025-12-01"', dates[1])
        self.assertEqual(dates[2], "Datum nicht erfasst")
        timeline = markup.split('id="verlauf"')[1].split('id="plenarstellen"')[0]
        self.assertNotIn(f"<p>{title}</p>", timeline, "an event title equal to the bill title is not repeated")
        self.assertIn("Überweisung &lt;b&gt;an&lt;/b&gt; den Ausschuss", timeline)
        self.assertIn("Quelle nicht verknüpft", timeline)
        self.assertIn('<a href="https://dip.bundestag.de/vorgang/100">DIP-Vorgang</a>', timeline)
        # Documents: Plenarprotokoll and Drucksache are glossary terms, anything else is plain.
        documents = markup.split('id="dokumente"')[1]
        self.assertIn(">Plenarprotokoll</a>", documents)
        self.assertIn(">Drucksache</a>", documents)
        self.assertIn("Dokument 21/501", documents)
        # A TOP id reads "Tagesordnungspunkt N" once; Zusatzpunkte and Einzelplaene keep their own label.
        debates = markup.split('id="plenarstellen"')[1].split('id="redner"')[0]
        visible = re.sub(r'<span class="bill-tooltip".*?</span>', "", debates)
        labels = [Page(row).text() for row in re.findall(r"<li>(.*?)</li>", visible, flags=re.S)]
        self.assertEqual([label.split(" · ", 1)[1] for label in labels], [
            "Tagesordnungspunkt 4", "Tagesordnungspunkt 7", "Zusatzpunkt 21", "Einzelplan 06",
            "Tagesordnungspunkt 9", "Tagesordnungspunkt nicht erfasst",
        ])
        for bad_url in ("http://dip.bundestag.de/vorgang/1", "https://evil.example/vorgang/1"):
            unsafe = copy.deepcopy(bill)
            unsafe["events"][0]["url"] = bad_url
            with self.assertRaises(build.publication.PublicationStateError, msg=bad_url):
                bills_page.render_bill_detail(unsafe, {})

    # Value: protects=the overview offers exactly the years present in the data (newest first), shows undated bills as "Datum nicht erfasst" without a <time>, and escapes titles; fails_when=year options or undated/escaping handling regress; why_new=index tests assert row metadata only; seam=none; no_claim=client-side year filtering (see bills_browser_check.js)
    def test_index_year_options_undated_row_and_title_escaping(self) -> None:
        bills = browser_fixture_bills()
        bills[3]["title"] = 'Gesetz <img src=x onerror="1"> & mehr'
        markup = bills_page.render_bills_index(bills)
        options = re.findall(r'<option value="(\d{4})">', markup)
        self.assertEqual(options, ["2026", "2024", "2022"])
        self.assertNotIn("<img", markup)
        self.assertIn("Gesetz &lt;img src=x onerror=&quot;1&quot;&gt; &amp; mehr", markup)
        undated = markup.split('data-id="browser-40"')[1].split("</article>")[0]
        self.assertIn("Datum nicht erfasst", undated)
        self.assertNotIn("<time", undated)
        self.assertIn('data-date=""', undated)
        dated = markup.split('data-id="browser-00"')[1].split("</article>")[0]
        self.assertIn('<time datetime="2022-06-01">', dated)

    # Value: protects=the related-Vorgaenge list renders each row's title, type and Drucksache numbers, falls back to "Ohne Titel", escapes markup and is absent when there are none; fails_when=a row field is dropped or unescaped, the fallback goes, or the heading is emitted for an empty list; why_new=only the heading string was asserted through write_bill_pages; seam=none; no_claim=which Vorgaenge collect_bill_pages selects as related (CollectTests)
    def test_related_vorgaenge_rows_render_title_type_numbers_and_escape(self) -> None:
        bill = browser_fixture_bills()[0]
        bill["related"] = [
            {"title": "Entschließung <script>x</script>", "type": "Entschließungsantrag",
             "documents": ["21/101", "21/102"]},
            {"title": None, "type": "Antrag", "documents": []},
        ]
        markup = bills_page.render_bill_detail(bill, {})
        self.assertIn("Weitere Vorgänge zu diesem Tagesordnungspunkt", markup)
        self.assertIn("Sie sind nicht automatisch Änderungen dieses Vorhabens.", markup)
        items = re.findall(r'<ul class="bill-related">(.*?)</ul>', markup, flags=re.S)
        self.assertEqual(len(items), 1)
        rows = re.findall(r"<li>(.*?)</li>", items[0], flags=re.S)
        self.assertEqual(rows, [
            "<strong>Entschließung &lt;script&gt;x&lt;/script&gt;</strong><p>Entschließungsantrag · 21/101, 21/102</p>",
            "<strong>Ohne Titel</strong><p>Antrag</p>",
        ])
        self.assertNotIn("<script>x", markup)
        bill["related"] = []
        empty = bills_page.render_bill_detail(bill, {})
        self.assertNotIn("Weitere Vorgänge", empty)
        self.assertNotIn("bill-related", empty.split("<style>")[0] + empty.split("</style>")[1])

    # Value: protects=a bill with no events, documents, speakers, debates, votes or title renders readable empty states instead of crashing, and the overview ships its scripts only when it has rows; fails_when=a missing-data fallback or the empty-list guard is removed, or the scripts are emitted for an empty overview; why_new=detail tests always supplied data and the empty-overview test checked controls only; seam=none; no_claim=script behavior (bills_browser_check.js)
    def test_bare_bill_detail_and_empty_overview_degrade_to_readable_states(self) -> None:
        bare = {"id": "bare", "slug": "bill-bare"}
        markup = bills_page.render_bill_detail(bare, {})
        text = Page(markup).text()
        for message in (
            "Unbenanntes Gesetzesvorhaben", "Datum nicht erfasst", "Erfasster Vorgang",
            "Keine Verlaufseinträge in den erfassten Daten.", "Keine Beratungen im Plenum in den erfassten Daten verknüpft.",
            "Keine Reden in den erfassten Daten zugeordnet.", "Keine namentliche Abstimmung in den erfassten Daten verknüpft.",
            "Keine Dokumente in den erfassten Daten verknüpft.",
            "DIP-Vorgang: nicht erfasst.",
        ):
            self.assertIn(message, text)
        self.assertIsNone(re.search(r'class="bill-(events|documents|speakers|votes|debates|related)"', markup.split("</style>")[1]))
        # Debates and votes without a link target keep a plain label.
        partial = browser_fixture_bills()[0]
        partial.update(
            protocol_refs=[{"protocol_number": None, "protocol_date": None, "top_id": None}],
            votes=[{"title": None, "date": None, "application_result": None}],
        )
        body = bills_page.render_bill_detail(partial, {}).split("</style>")[1]
        self.assertIn("<strong>BT-PlPr. ohne Nummer</strong>", body)
        self.assertIn("nicht erfasst</p>", body)
        self.assertIn("<strong>Namentliche Abstimmung</strong><p>Datum nicht erfasst · BT-PlPr. ohne Nummer · ", body)
        self.assertIn("Kein Ergebnis verfügbar", body)
        self.assertNotIn("<a href=\"None", body)
        # Scripts: only an overview with rows carries them; the empty overview and the detail do not need the list script.
        script = bills_page.render_bill_script()
        helper = bills_page.render_bill_help_script()
        full = bills_page.render_bills_index(browser_fixture_bills()[:2])
        empty = bills_page.render_bills_index([])
        self.assertEqual((full.count(script), full.count(helper)), (1, 1))
        self.assertEqual((empty.count(script), empty.count(helper)), (0, 0))
        detail = bills_page.render_bill_detail(partial, {})
        self.assertEqual((detail.count(helper), detail.count(script)), (1, 0))

    # Value: protects=each speech link label carries date, session number and source page in a fixed order, speeches ship in data/bills.json with the same shape the page reads; fails_when=source_page is dropped from the collected ref, the label parts reorder, or write_bill_pages stops serialising speakers[].speeches; why_new=the collector test asserted hrefs and counts, never labels or the written bills.json; seam=none; no_claim=how external consumers read bills.json (no consumer in repo)
    def test_speech_link_labels_and_written_bills_json_carry_the_same_speech_refs(self) -> None:
        current = entry([GESETZ], DOCS)
        current["report"]["protocol"]["id"] = "p1"
        current["report"]["agenda_items"][0]["xml_speakers"] = [
            {"rede_id": "ID1", "speaker": {"display_name": "Ada Example", "fraktion": "SPD"}, "char_count": 10,
             "source_page": {"page": 7, "quadrant": "B"}},
            {"rede_id": "ID2", "speaker": {"display_name": "Ada Example", "fraktion": "SPD"}, "char_count": 20},
        ]
        bills = stored_bills(current)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "data").mkdir()
            bills_page.write_bill_pages(out, bills)
            written = json.loads((out / "data" / "bills.json").read_text(encoding="utf-8"))
            page = (out / "bills" / f"{bills[0]['slug']}.html").read_text(encoding="utf-8")
        refs = written[0]["speakers"][0]["speeches"]
        self.assertEqual(refs, bills[0]["speakers"][0]["speeches"])
        self.assertEqual(
            sorted((ref["href"], ref["protocol_number"], ref["protocol_date"], ref["source_page"]) for ref in refs),
            [("../protocols/plenarprotokoll-21-5.html#speech-1-ID1", "21/5", "2026-01-15", {"page": 7, "quadrant": "B"}),
             ("../protocols/plenarprotokoll-21-5.html#speech-1-ID2", "21/5", "2026-01-15", None)],
        )
        labels = re.findall(r'<div class="bill-speech-links">(.*?)</div>', page, flags=re.S)[0]
        self.assertEqual(
            re.findall(r">([^<]+)</a>", labels),
            ["Rede 1 · 15.01.2026 · BT-PlPr. 21/5 · S. 7 B", "Rede 2 · 15.01.2026 · BT-PlPr. 21/5"],
        )


if __name__ == "__main__":
    if "--browser-fixture" in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("--browser-fixture", type=Path, required=True)
        write_browser_fixture(parser.parse_args().browser_fixture)
    else:
        unittest.main()
