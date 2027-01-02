from __future__ import annotations

import copy
import json
import re
import unittest
from typing import Any

import html
import _support
import _dossier_fixture
import _site_store_fixture as store_fixture
from _page import Element, Page
import render_html as pulse_html
from render.pages import dossier as dossier_page
import validate_dip_protocol as dip


def figures_of(markup: str) -> list[tuple[str, str]]:
    """The label and the number of each figure at the head of a page."""
    return [(one.select("dt")[0].text(), one.select("dd")[0].text()) for one in Page(markup).select("dl.figures")[0].select("div")]


class DossierLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))

    @staticmethod
    def _item(markup: str) -> Element:
        item, = Page(markup).select('[id="top-1"]')
        return item

    def test_ranking_anchors_resolve_to_the_items(self) -> None:
        # A source index written as 1, "1" or " 01 " is one item and one
        # anchor (stable_ids.source_index); a malformed one is refused rather
        # than printed into an id.
        for index in (1, "1", " 01 "):
            with self.subTest(index=index):
                report = copy.deepcopy(self.report)
                report["agenda_items"][0]["index"] = index
                page = Page(store_fixture.dossier(report))
                targets = {item.attrs["id"] for item in page.select("section.item[id]")}
                links = [target[1:] for target in page.select(".ranking")[0].links()]
                self.assertTrue(links)
                self.assertTrue(set(links) <= targets)
                self.assertIn("top-1", targets)
        report = copy.deepcopy(self.report)
        report["agenda_items"][0]["index"] = '1"&<>'
        with self.assertRaises(ValueError):
            store_fixture.dossier(report)

    def test_protocol_dev_dump_follows_content_and_is_opt_in(self) -> None:
        normal = store_fixture.dossier(self.report)
        self.assertNotIn("dev-only", normal)
        dev = store_fixture.dossier(self.report, include_dev_view=True)
        self.assertGreater(dev.index('class="api-overview dev-only"'), dev.rindex('<section class="item"'))
        self.assertLess(dev.index('class="dev-only dev-top-details"'), dev.index('class="api-overview dev-only"'))

    def test_the_drucksachen_stand_above_the_shares_and_the_speakers(self) -> None:
        item = self._item(store_fixture.dossier(self.report))
        self.assertEqual([h3.text() for h3 in item.select("h3")], ["Drucksachen", "Namentliche Abstimmung", "Rednerinnen und Redner", "Reden"])
        papers, = item.select(".papers")
        self.assertEqual(papers.links(), ["https://www.bundestag.de/20-123.pdf", "https://www.bundestag.de/20-456.pdf"])
        self.assertIn("Zusammengestellt aus dem Protokoll und aus DIP.", item.text())

    def test_an_item_without_drucksachen_names_none(self) -> None:
        report = copy.deepcopy(self.report)
        report["agenda_items"][0]["xml_drucksachen"] = []
        report["agenda_items"][0]["api"]["linked_drucksachen"] = []
        item = self._item(store_fixture.dossier(report))
        self.assertFalse(item.select(".papers"))
        self.assertEqual([h3.text() for h3 in item.select("h3")], ["Rednerinnen und Redner", "Reden"])

    def test_a_drucksache_without_a_source_url_is_listed_without_a_link(self) -> None:
        report = copy.deepcopy(self.report)
        report["agenda_items"][0]["xml_drucksachen"] = [
            {"dokumentnummer": "20/123", "url": "https://www.bundestag.de/20-123.pdf"},
            {"dokumentnummer": "20/456", "url": None},
        ]
        report["agenda_items"][0]["api"]["linked_drucksachen"] = []
        papers, = self._item(store_fixture.dossier(report)).select(".papers")
        self.assertEqual([li.text() for li in papers.select("li")], ["20/123", "20/456"])
        self.assertEqual(papers.links(), ["https://www.bundestag.de/20-123.pdf"])

    # Value: protects=a TOP whose XML tags no Drucksache (every WP 18/19 protocol) lists the papers DIP links to it, one pill per document, and the header card counts exactly the distinct documents the TOP sections list; fails_when=the section or the card read the XML references alone (19/29 showed 0 while its TOPs link 37 papers), a number both sources name is listed twice or stays without the link DIP gives it, or a document two TOPs name counts twice; why_new=TODOS.md "Dossier header: the Drucksachen card counts only XML-tagged Drucksachen"; seam=none
    def test_top_documents_add_dip_papers_and_the_header_counts_what_the_page_lists(self) -> None:
        report = copy.deepcopy(self.report)
        first = report["agenda_items"][0]
        first["xml_drucksachen"] = []
        first["api"]["linked_drucksachen"] = [
            {"dokumentnummer": "20/456", "url": "https://dserver.bundestag.de/btd/20/004/2000456.pdf"},
            {"dokumentnummer": "20/0456", "url": "https://dserver.bundestag.de/btd/20/004/2000456.pdf"},
            {"dokumentnummer": "20/789", "url": None},
            {"dokumentnummer": "123/23", "herausgeber": "BR", "url": "https://dserver.bundestag.de/brd/2023/0123-23.pdf"},
        ]
        second = {**copy.deepcopy(first), "index": "2", "xml_speakers": [], "xml_contributions": [], "votes": []}
        second["xml_drucksachen"] = [{"dokumentnummer": "20/456", "url": "https://www.bundestag.de/20-456.pdf"}]
        second["api"]["linked_drucksachen"] = [{"dokumentnummer": "20/999", "url": None}]
        report["agenda_items"] = [first, second]
        papers, = self._item(store_fixture.dossier(report)).select(".papers")
        self.assertEqual([(li.text(), li.links()) for li in papers.select("li")], [
            ("20/456", ["https://dserver.bundestag.de/btd/20/004/2000456.pdf"]), ("20/789", []),
            ("BR-Drs. 123/23", ["https://dserver.bundestag.de/brd/2023/0123-23.pdf"])])
        # 20/456 (both TOPs), 20/789, BR 123/23, 20/999: four documents, whatever the XML count says.
        report["validation_summary"] = {**(report.get("validation_summary") or {}), "xml_drucksache_count": 0}
        markup = store_fixture.dossier(report)
        self.assertIn(("Drucksachen", "4"), figures_of(markup))
        self.assertEqual(
            [(key, label) for key, label, _href in pulse_html.top_documents(second)],
            [(("BT", "20/456"), "20/456"), (("BT", "20/999"), "20/999")],
        )
        # A DIP-only paper given zero-padded prints the canonical number, as the store and the archive do.
        padded = {"xml_drucksachen": [], "api": {"linked_drucksachen": [{"dokumentnummer": "21/06561", "url": None}]}}
        self.assertEqual([label for _key, label, _href in pulse_html.top_documents(padded)], ["21/6561"])
        # A number the Protokoll prints without a link takes the link DIP gives for the same paper, and stays one entry.
        link = "https://dserver.bundestag.de/btd/18/012/1801234.pdf"
        printed = {"xml_drucksachen": [{"dokumentnummer": "18/1234", "url": None}, {"dokumentnummer": "18/1235", "url": None}],
                   "api": {"linked_drucksachen": [{"dokumentnummer": "18/1234", "url": link}]}}
        self.assertEqual([(label, href) for _key, label, href in pulse_html.top_documents(printed)],
                         [("18/1234", link), ("18/1235", None)])

    # Value: protects=a sitting DIP gives no distribution date (every WP 18 sitting) prints no dangling "verteilt am"; fails_when=the subtitle or the overview card interpolate an empty verteildatum; why_new=TODOS.md "Dossier header" item, A3 spot checks; seam=none
    def test_no_verteilt_am_without_a_distribution_date(self) -> None:
        for value, expected in ((None, False), ("", False), (" ", False), ("2026-06-15", True)):
            with self.subTest(value=value):
                report = copy.deepcopy(self.report)
                report["protocol"] = {**report["protocol"], "verteildatum": value}
                markup = store_fixture.dossier(report)
                self.assertEqual("verteilt am" in markup, expected)
                self.assertEqual(" · verteilt am 15.06.2026 · Plenarprotokoll" in Page(markup).text(), expected)


class ParliamentaryGlossaryTests(unittest.TestCase):
    def test_known_term_escapes_tip_id(self) -> None:
        rendered = pulse_html.render_parliamentary_term("Drucksache", tip_id='tip"&')

        self.assertIn('href="../sources.html#parlament-drucksache"', rendered)
        self.assertIn('data-bill-help="tip&quot;&amp;" aria-describedby="tip&quot;&amp;"', rendered)
        self.assertIn(">Drucksache</a>", rendered)
        self.assertIn('role="tooltip" hidden>', rendered)
        self.assertNotIn("source_url", rendered)

    def test_aliases_are_case_insensitive_and_keep_original_label(self) -> None:
        rendered = pulse_html.render_parliamentary_term("1. beratung", tip_id="t1")
        self.assertIn("#parlament-erste-beratung", rendered)
        self.assertIn(">1. beratung</a>", rendered)
        combined = pulse_html.render_parliamentary_term("beschlussempfehlung/bericht", tip_id="t2")
        self.assertIn("#parlament-beschlussempfehlung-bericht", combined)
        self.assertIn(">beschlussempfehlung/bericht</a>", combined)
        plural = pulse_html.render_parliamentary_term("Namentliche Abstimmungen", tip_id="t3")
        self.assertIn("#parlament-namentliche-abstimmung", plural)
        self.assertIn(">Namentliche Abstimmungen</a>", plural)

    def test_unknown_term_is_escaped_plain_text(self) -> None:
        self.assertEqual(pulse_html.render_parliamentary_term("custom <term>", tip_id="t"), "custom &lt;term&gt;")

    def test_gesetzgebung_reuses_vorgangstyp_copy_and_anchor(self) -> None:
        rendered = pulse_html.render_parliamentary_term("Gesetzgebung", tip_id="g")
        entry = pulse_html.VORGANGSTYP_GLOSSARY["Gesetzgebung"]
        self.assertIn("#vorgangstyp-gesetzgebung", rendered)
        self.assertIn(f'>{entry["kurz"]}</span>', rendered)


class AttentionRankingTests(unittest.TestCase):
    """„Meiste Reden“, the ranking at the head of a Dossier, and the head of each Tagesordnungspunkt."""

    @staticmethod
    def _item(index: int, speech_count: int, fractions: tuple[str, ...] = ("SPD",)) -> dict:
        return {
            "index": index,
            "top_id": f"TOP {index}",
            "heading": f"Beratung des Antrags {index}",
            "xml_speech_count": speech_count,
            "xml_speakers": [
                {"speaker": {"fraktion": fractions[number % len(fractions)]}, "char_count": 1000}
                for number in range(speech_count)
            ],
        }

    @classmethod
    def _render(cls, items: list[dict]) -> str:
        return store_fixture.dossier(
            {
                "protocol": {"dokumentnummer": "21/1", "titel": "Protokoll 21/1"},
                "validation_summary": {},
                "agenda_items": items,
            }
        )

    @staticmethod
    def _ranking(markup: str) -> Element:
        section, = Page(markup).select('[id="aufmerksamkeitsrang"]')
        return section

    def _rows(self, markup: str) -> list[Element]:
        return self._ranking(markup).select(".ranking")[0].select("li")

    def _targets(self, markup: str) -> list[str]:
        """The item each row goes to; every one is on the page, and every item leads back to the ranking."""
        targets = [row.links()[0][1:] for row in self._rows(markup)]
        items = Page(markup).select("section.item[id]")
        self.assertLessEqual(set(targets), {item.attrs["id"] for item in items})
        for item in items:
            self.assertEqual(item.links()[0], "#aufmerksamkeitsrang")
        return [target.removeprefix("top-") for target in targets]

    def test_the_rows_are_sorted_by_reden_and_go_to_their_item(self) -> None:
        # The counts do not rise or fall in agenda order, so this holds only if the page sorts.
        counts = {1: 2, 2: 9, 3: 4, 4: 7, 5: 1, 6: 8, 7: 5}
        markup = self._render([self._item(i, counts[i]) for i in counts])
        self.assertEqual(self._targets(markup), ["2", "6", "4", "7", "3", "1", "5"])
        self.assertEqual([h2.text() for h2 in self._ranking(markup).select("h2")], ["Meiste Reden"])
        self.assertIn("Nach Anzahl der Reden sortiert", self._ranking(markup).text())
        self.assertEqual(self._rows(markup)[0].select(".share-text")[0].text(), "9 von 36 Reden (25 %)")

    # Value: protects=the Dossier counts and ranks an interrupted and resumed Tagesordnungspunkt once, with the Reden of all its parts, and each
    #   part's card says that its Reden are a part; fails_when=20/11 lists one debate eight times, the tile disagrees with the Sitzungen page, or
    #   the row goes to a part without a Rede; seam=dossier.page
    def test_a_resumed_item_is_one_row_and_one_tagesordnungspunkt(self) -> None:
        def part(index: int, label: str, heading: str | None, count: int) -> dict[str, Any]:
            return {**self._item(index, count), "top_id": label, "heading": heading}

        markup = self._render([part(1, "TOP 7", "Rente", 0), part(2, "TOP 8", "Wald", 5), part(3, "TOP 7", None, 2), part(4, "TOP 7", None, 4)])
        self.assertEqual(self._targets(markup), ["3", "2"])
        self.assertIn("6 von 11 Reden (55 %)", self._rows(markup)[0].text())
        self.assertIn(("Tagesordnungspunkte", "2"), figures_of(markup))
        said = [item.select(".share-text")[0].text() for item in Page(markup).select("section.item[id]")]
        self.assertEqual(said, ["0 von 11 Reden der Sitzung (0 %) · 0 in diesem Teil, 6 im ganzen Tagesordnungspunkt",
                                "5 von 11 Reden der Sitzung (45 %)",
                                "2 von 11 Reden der Sitzung (18 %) · 2 in diesem Teil, 6 im ganzen Tagesordnungspunkt",
                                "4 von 11 Reden der Sitzung (36 %) · 4 in diesem Teil, 6 im ganzen Tagesordnungspunkt"])

    def test_a_row_names_the_subject_and_what_the_item_was_on_for(self) -> None:
        topic = ('zur "Sicherung & Zukunft" <Thema> mit einem sehr langen ergänzenden Abschnitt, '
                 "der die sichtbare Zeile über ihre maximale Länge hinaus verlängert")
        item = self._item(1, 1)
        item["heading"] = f"  Beratung des Antrags der Abgeordneten\nNicole Höchst und der Fraktion der CDU/CSU {topic}  "
        row, = self._rows(self._render([item]))
        self.assertEqual(row.select("a")[0].text(), f"TOP 1 {topic}")
        self.assertIn("Beratung des Antrags der Fraktion der CDU/CSU", row.select(".note")[0].text())

    # Value: protects=every „Meiste Reden“ row has a title, and a label that serves as the title stands there once; fails_when=a blank heading leaves the title empty, repeats the label above it, or strips the label like a heading; why_new=419 rows on 181 sitting pages had no title; seam=render_html; no_claim=the item card
    def test_a_row_without_a_heading_is_titled_by_its_label(self) -> None:
        long = "50. Jahrestag der Mitgliedschaft von Herrn Dr. Wolfgang Schäuble im Deutschen Bundestag"  # 20/76
        for heading in (None, "", " \n "):
            for label, title in (("Zusatzpunkt\xa0<1> ", "Zusatzpunkt <1>"), (long, long), (" ", "Tagesordnungspunkt ohne Bezeichnung"), (None, "Tagesordnungspunkt ohne Bezeichnung")):
                with self.subTest(heading=heading, label=label):
                    row, = self._rows(self._render([{**self._item(1, 1), "heading": heading, "top_id": label}]))
                    self.assertEqual(row.select("a")[0].text(), title)

    def test_a_sitting_without_a_ranking_says_why_and_keeps_the_anchor(self) -> None:
        for items, words in (([], "Keine Tagesordnungspunkte im XML-Protokoll gefunden."),
                             ([self._item(i, 0, ()) for i in range(1, 4)], "Keine Reden im XML extrahiert – kein Ranking möglich.")):
            with self.subTest(words=words):
                markup = self._render(items)
                self.assertEqual(self._ranking(markup).text(), f"Meiste Reden {words}")
                # No ranking, so nothing for the items to lead back to.
                self.assertNotIn('href="#aufmerksamkeitsrang"', markup)
        missing = store_fixture.dossier({"protocol": {"dokumentnummer": "21/1"}, "validation_summary": {}})
        self.assertIn("Keine Tagesordnungspunkte im XML-Protokoll gefunden.", self._ranking(missing).text())

    # Value: protects=no agenda item on a sitting page has an empty <h2>, and its label shows once; fails_when=a blank heading renders <h2></h2>, the label stands in the line below and the heading, that line begins with a separator, or text is not escaped; why_new=181 of 806 sitting pages held an empty <h2>; seam=render_html; no_claim=the Meiste-Reden rows, the Sitzungen cards
    def test_an_item_is_titled_by_its_heading_or_its_label_and_names_the_label_once(self) -> None:
        for heading in ("Beratung <x> & \"y\"", None, "", "  \n "):
            for label in ("TOP 7 <a> & \"b\"", None, "", "  "):
                with self.subTest(heading=heading, label=label):
                    item, = Page(self._render([{**self._item(1, 1), "heading": heading, "top_id": label}])).select('[id="top-1"]')
                    title, line = item.select("h2")[0].text(), item.select(".note")[0].text()
                    clean = (label or "").strip()
                    if heading and heading.strip():
                        self.assertEqual((title, line), (heading, f"{clean} · keine Seitenangabe · 1 Rede" if clean else "keine Seitenangabe · 1 Rede"))
                    else:
                        self.assertEqual((title, line), (clean or "Tagesordnungspunkt ohne Bezeichnung", "keine Seitenangabe · 1 Rede"))

    def test_a_long_heading_stands_whole(self) -> None:
        heading = ("Lang " * (pulse_html.RADAR_TITLE_CHARS // 2)).strip()
        item, = Page(self._render([{**self._item(1, 1), "heading": heading}])).select('[id="top-1"]')
        self.assertEqual(item.select("h2")[0].text(), heading)

    def test_thirty_items_are_all_rows_and_ties_keep_the_order_of_the_agenda(self) -> None:
        markup = self._render([self._item(i, 3 if i % 2 else 2) for i in range(1, 31)])
        self.assertEqual(self._targets(markup), [str(i) for i in range(1, 31, 2)] + [str(i) for i in range(2, 31, 2)])

    # Value: protects=a #speech-<top>-<id> link finds the closed Rede, which the site's script opens; fails_when=the id moves off the <details>; seam=dossier.page; no_claim=the opening (dossier_browser_check.js)
    def test_a_rede_has_its_anchor_on_the_part_that_opens(self) -> None:
        item = self._item(1, 1)
        item["xml_speakers"][0]["rede_id"] = "ID 7"
        speech, = Page(self._render([item])).select("details.speech")
        self.assertEqual(speech.attrs["id"], "speech-1-ID-7")
        self.assertNotIn("open", speech.attrs)


class TopWordingTests(unittest.TestCase):
    """The heading of a Tagesordnungspunkt, laid out in the paragraphs the Protokoll prints."""

    #: 21/114, Tagesordnungspunkt 3, sub-items a and b.
    ORGANSPENDE = (
        ("T_NaS", "\t\ta)\t–\tZweite und dritte Beratung des Entwurfs eines Transplantationsgesetzes – Einführung einer Widerspruchsregelung"),
        ("T_Drs", "\t\t\t\tDrucksache 21/7570"),
        ("T_NaS", "\t\t\t\tBeschlussempfehlung und Bericht des Ausschusses für Gesundheit (14. Ausschuss)"),
        ("T_NaS", "\t\t\t–\tBericht des Haushaltsausschusses (8. Ausschuss) gemäß § 96 der Geschäftsordnung"),
        ("T_NaS", "\t\tb)\tBeratung der Beschlussempfehlung zu dem Antrag weiterer Abgeordneter"),
        ("T_fett", "\t\t\tFreiwilligkeit der Organspende sichern"),
        ("T_Drs", "\t\t\tDrucksachen 21/8050, 21/9225"),
    )

    @staticmethod
    def _head(paragraphs, *, heading=None, label="Tagesordnungspunkt 3"):
        """The item of a Dossier whose one TOP prints ``paragraphs``; its heading is the one the parser joins."""
        item = AttentionRankingTests._item(1, 1)
        item["top_id"] = label
        if paragraphs is not None:
            item["heading_paragraphs"] = [{"klasse": klasse, "text": text} for klasse, text in paragraphs]
        item["heading"] = heading if heading is not None else dip.joined_heading(item["heading_paragraphs"])
        head, = Page(AttentionRankingTests._render([item])).select('[id="top-1"]')
        return head, item["heading"]

    # Value: protects=a TOP with sub-items shows each a), b) and each – as its own part, titled by its label, with the subject title marked; fails_when=the heading goes back into one <h2>, a marker sticks to its text, or a part swallows its neighbour; why_new=3,246 of 8,309 headings were one bold block; seam=render_html; no_claim=the look (browser)
    def test_a_top_with_sub_items_shows_each_as_its_own_part(self) -> None:
        head, heading = self._head(self.ORGANSPENDE)
        self.assertEqual([h2.text() for h2 in head.select("h2")], ["Tagesordnungspunkt 3"])
        self.assertEqual(head.select(".note")[0].text(), "keine Seitenangabe · 1 Rede")
        self.assertEqual([m.text() for m in head.select(".top-marker")], ["a)", "–", "–", "b)"])
        first = ("Zweite und dritte Beratung des Entwurfs eines Transplantationsgesetzes – Einführung einer Widerspruchsregelung "
                 "Beschlussempfehlung und Bericht des Ausschusses für Gesundheit (14. Ausschuss)")
        second = "Bericht des Haushaltsausschusses (8. Ausschuss) gemäß § 96 der Geschäftsordnung"
        self.assertEqual([part.text() for part in head.select(".top-part")], [
            f"– {first} – {second}", first, second,
            "Beratung der Beschlussempfehlung zu dem Antrag weiterer Abgeordneter Freiwilligkeit der Organspende sichern"])
        self.assertEqual([p.text() for p in head.select(".top-subject")], ["Freiwilligkeit der Organspende sichern"])
        self.assertIn(heading, head.text())

    # Value: protects=a heading read from the deeper classes of Wahlperiode 18 (18/10, 18/54 and ten more) marks its bold subject; fails_when=only T_fett counts as a subject; why_new=the rule joins two branches, and neither had both halves; seam=none
    def test_a_subject_of_a_deeper_level_is_marked(self) -> None:
        head, _ = self._head((("T_NaS_NaS", "a) Beratung des Antrags der Abgeordneten"), ("T_E_fett", "Kündigung des Atomabkommens"),
                              ("T_E_Drs", "Drucksache 18/2610"), ("T_NaS_NaS", "b) Beratung der Unterrichtung")))
        self.assertEqual([p.text() for p in head.select(".top-subject")], ["Kündigung des Atomabkommens"])
        self.assertEqual([m.text() for m in head.select(".top-marker")], ["a)", "b)"])

    # Value: protects=a line that makes no part of the heading stays out although its class does elsewhere (18/115 Tagesordnungspunkt 36, 18/159 Zusatzpunkt 4: the Drucksache printed in the class of the heading), and it still ends its item; fails_when=top_parts picks lines by class; why_new=as above; seam=none
    def test_a_drucksache_in_the_class_of_the_heading_is_left_out_and_ends_its_item(self) -> None:
        wahl = "Wahl der vom Deutschen Bundestag zu benennenden Mitglieder des Kuratoriums " + "des Deutschen Instituts " * 4
        head, heading = self._head((("T_Drs", wahl), ("T_Drs", "Drucksache 18/7703")))
        self.assertEqual([part.text() for part in head.select(".top-part")], [heading])
        self.assertNotIn("18/7703", head.text())
        head, _ = self._head((("T_NaS_NaS", "a) Erste Beratung des Entwurfs eines Gesetzes"), ("T_E_fett", "Drucksache 18/5219"),
                              ("T_ohne_NaS_NaS", "Beratung des Antrags der Fraktion")))
        self.assertEqual([part.text() for part in head.select(".top-part")],
                         ["Erste Beratung des Entwurfs eines Gesetzes", "Beratung des Antrags der Fraktion"])

    # Value: protects=a report parsed before heading_paragraphs keeps its heading as it was; fails_when=the layout reads the key unguarded or drops the heading; why_new=the demo fixture and older reports lack the key; seam=render_html
    def test_a_top_without_heading_paragraphs_keeps_its_heading_in_one_title(self) -> None:
        heading = "a) Beratung des Antrags " + "der Abgeordneten " * 20 + "b) Zweite Beratung"
        head, _ = self._head(None, heading=heading)
        self.assertEqual([h2.text() for h2 in head.select("h2")], [heading])
        self.assertEqual(head.select(".note")[0].text(), "Tagesordnungspunkt 3 · keine Seitenangabe · 1 Rede")
        self.assertFalse(head.select(".top-parts"))

    # Value: protects=paragraphs outside the heading (Drucksachen, the closing line) never appear as one; fails_when=a TOP with an empty heading gets an empty parts block; why_new=57 TOPs print T_ paragraphs and have no heading; seam=render_html
    def test_a_top_whose_paragraphs_make_no_heading_is_titled_by_its_label(self) -> None:
        head, _ = self._head((("T_Beratung", "(Schluss: 18.36 Uhr)"), ("T_Drs", "Drucksache 21/1")))
        self.assertEqual([h2.text() for h2 in head.select("h2")], ["Tagesordnungspunkt 3"])
        self.assertFalse(head.select(".top-parts"))
        self.assertNotIn("Schluss", head.text())

    # Value: protects=a heading of one paragraph over 140 characters is set in body, a shorter one stays the title; fails_when=the length rule goes, or a short heading leaves the h2; why_new=626 of 1,607 one-paragraph headings are longer; seam=render_html
    def test_one_long_paragraph_is_set_in_body_and_a_short_one_stays_the_title(self) -> None:
        long_text = "Beratung der Beschlussempfehlung des Ausschusses " + "für Recht " * 20 + "ohne Betreff"
        head, _ = self._head((("T_NaS", long_text),))
        self.assertEqual([h2.text() for h2 in head.select("h2")], ["Tagesordnungspunkt 3"])
        self.assertEqual([p.text() for p in head.select(".top-part")[0].select("p")], [long_text])
        self.assertFalse(head.select(".top-marker"))
        head, _ = self._head((("T_NaS", "\t\tBefragung der Bundesregierung"),))
        self.assertEqual([h2.text() for h2 in head.select("h2")], ["Befragung der Bundesregierung"])
        self.assertFalse(head.select(".top-parts"))

    @staticmethod
    def _parts(head):
        return [part.text() for part in head.select(".top-part")]

    # Value: protects=items the Protokoll prints without a marker are told apart, and a title whose opener the heading leaves out is not shown under the item before it; fails_when=an unmarked paragraph always joins the part above; why_new=19/236 has no marker at all, and 21/114 TOP 4 prints "ZP 2 Beratung …" outside the heading; seam=render_html
    def test_an_item_without_a_marker_starts_its_own_part(self) -> None:
        head, _ = self._head((
            ("T_NaS", "Beratung des Antrags der Fraktion der SPD"), ("T_fett", "Industriekultur fördern"),
            ("T_fett", "hier: Verhaltenskodex"), ("T_Drs", "Drucksache 19/30982"),
            ("T_NaS", "Beratung des Antrags der Fraktion der FDP"), ("T_fett", "Bosnien und Herzegowina"),
        ), label="Tagesordnungspunkte 45, 14 und Zusatzpunkt 6")
        self.assertEqual(self._parts(head), [
            "Beratung des Antrags der Fraktion der SPD Industriekultur fördern hier: Verhaltenskodex",
            "Beratung des Antrags der Fraktion der FDP Bosnien und Herzegowina"])
        printed = (
            ("T_NaS", "\t\tb)\tBeratung des Antrags der Fraktion Die Linke"), ("T_fett", "\t\t\tFreie Kulturorte stärken"),
            ("T_ZP_NaS", "\tZP 2\tBeratung des Antrags der Fraktion der SPD"), ("T_fett", "\t\tRundfunk stärken"))
        for paragraphs in (printed, [(klasse, " ".join(text.split())) for klasse, text in printed]):
            with self.subTest(tabs="\t" in paragraphs[0][1]):
                head, _ = self._head(paragraphs)
                self.assertEqual(self._parts(head), [
                    "Beratung des Antrags der Fraktion Die Linke Freie Kulturorte stärken",
                    "Beratung des Antrags der Fraktion der SPD Rundfunk stärken"])
                self.assertEqual([m.text() for m in head.select(".top-marker")], ["b)", "ZP 2"])

    # Value: protects=an item printed without a marker is not shown inside the item before it, whose Drucksache ended it, while a report on the same bill stays; fails_when=only a bold title ends an item; why_new=18/158 TOP 26 showed seven Sammelübersichten under "a)", 19/218 five motions under "28"; seam=render_html
    def test_a_drucksache_ends_an_item_and_a_report_on_it_does_not_start_one(self) -> None:
        head, _ = self._head((
            ("T_NaS", "a) Beratung des Antrags der Fraktion DIE LINKE"), ("T_NaS", "Voreilige Neuzulassung von Glyphosat stoppen"),
            ("T_Drs", "Drucksache 18/7675"),
            ("T_NaS", "Beratung der Beschlussempfehlung des Petitionsausschusses"), ("T_NaS", "Sammelübersicht 282 zu Petitionen"),
            ("T_Drs", "Drucksache 18/7552"),
            ("T_NaS", "Zweite und dritte Beratung des Entwurfs eines Steuergesetzes"), ("T_Drs", "Drucksache 18/7553"),
            ("T_NaS", "Beschlussempfehlung und Bericht des Finanzausschusses"), ("T_Drs", "Drucksache 18/7554"),
            ("T_NaS", "Bericht des Haushaltsausschusses gemäß § 96 der Geschäftsordnung"), ("T_Drs", "Drucksache 18/7555"),
            ("T_fett", "Wahl der Mitglieder des Beirats"), ("T_Drs", "Drucksache 18/7556"),
            ("T_fett", "Wahl der Mitglieder des Kuratoriums"), ("T_Drs", "Drucksache 18/7557"),
            ("T_NaS", "(Schluss: 22.23 Uhr)")))
        self.assertEqual([m.text() for m in head.select(".top-marker")], ["a)"])
        self.assertEqual(self._parts(head), [
            "Beratung des Antrags der Fraktion DIE LINKE Voreilige Neuzulassung von Glyphosat stoppen",
            "Beratung der Beschlussempfehlung des Petitionsausschusses Sammelübersicht 282 zu Petitionen",
            "Zweite und dritte Beratung des Entwurfs eines Steuergesetzes "
            "Beschlussempfehlung und Bericht des Finanzausschusses "
            "Bericht des Haushaltsausschusses gemäß § 96 der Geschäftsordnung",
            "Wahl der Mitglieder des Beirats", "Wahl der Mitglieder des Kuratoriums"])

    # Value: protects=what belongs to an item stays in its part after a Drucksache, under a heading line or below its list; fails_when=a branch of the rule goes; why_new=20/149 (hier: Einzelplan 02), 19/233 (Stellungnahme), 19/58 (Ausschuss für …), 18/60 (Tagesordnungspunkt 28 g:), 19/184 (report on two bills); seam=render_html
    def test_what_goes_on_with_an_item_stays_in_its_part(self) -> None:
        cases = (
            ((("T_NaS", "Zweite Beratung des Entwurfs"), ("T_Drs", "Drucksache 20/1"), ("T_fett", "Drucksache 20/2"),
              ("T_NaS", "hier: Einzelplan 02"), ("T_Drs", "Drucksache 20/3"), ("T_fett", "Stellungnahme des Beirats"),
              ("T_Drs", "Drucksache 20/4"), ("T_NaS", "Ausschuss für Tourismus")),
             ["Zweite Beratung des Entwurfs Drucksache 20/2 hier: Einzelplan 02 Stellungnahme des Beirats Ausschuss für Tourismus"]),
            ((("T_NaS", "Tagesordnungspunkt 28 g:"), ("T_NaS", "Beratung der Beschlussempfehlung"),
              ("T_NaS", "– Zweite Beratung des Entwurfs")),
             ["Tagesordnungspunkt 28 g: Beratung der Beschlussempfehlung – Zweite Beratung des Entwurfs",
              "Zweite Beratung des Entwurfs"]),
            ((("T_NaS", "– zu dem Antrag"), ("T_NaS", "– zu der Unterrichtung"), ("T_fett", "Bericht der Bundesregierung"),
              ("T_Drs", "Drucksache 19/1"), ("T_fett", "Beschlussempfehlung und Bericht des Finanzausschusses")),
             ["– zu dem Antrag – zu der Unterrichtung Bericht der Bundesregierung Beschlussempfehlung und Bericht des Finanzausschusses",
              "zu dem Antrag", "zu der Unterrichtung Bericht der Bundesregierung"]),
        )
        for paragraphs, parts in cases:
            with self.subTest(first=parts[0]):
                self.assertEqual(self._parts(self._head(paragraphs)[0]), parts)

    # Value: protects=the weight of a subject title is for titles alone; fails_when=a bold "und" or a KOM number stands at 600, or losing it
    #   the line leaves its part; why_new=24 bold lines are only "und", "mit" or "sowie", 22 a KOM number (18/103 Zusatzpunkt 4); seam=top_parts
    def test_a_bold_line_that_names_no_subject_has_the_weight_of_the_text(self) -> None:
        for line in ("und", "mit", "sowie", "KOM(2014) 212 endg.; Ratsdok. 8842/14", "KOM (2014)180 endg."):
            with self.subTest(line):
                head, _ = self._head((("T_NaS", "Beratung des Antrags der Fraktion der SPD"), ("T_fett", "Meere schützen"), ("T_fett", line), ("T_fett", "Flüsse schützen")))
                self.assertEqual(self._parts(head), [f"Beratung des Antrags der Fraktion der SPD Meere schützen {line} Flüsse schützen"])
                self.assertEqual([p.text() for p in head.select(".top-subject")], ["Meere schützen", "Flüsse schützen"])

    # Value: protects=the title of a dash entry stands in the entry; fails_when=a second tab after the dash counts as its column, so the title falls
    #   out to the left; why_new=20/119 TOP 6, 20/194 TOP 32; seam=top_parts
    def test_a_title_below_a_dash_with_two_tabs_stays_in_its_entry(self) -> None:
        head, _ = self._head((("T_NaS", "\t\tBeratung der Beschlussempfehlung"), ("T_NaS", "\t\t–\tzu dem Antrag"), ("T_fett", "\t\t\tEntlastung"),
                              ("T_NaS", "\t\t–\t\tzu der Unterrichtung"), ("T_fett", "\t\t\tBemerkungen 2023")))
        self.assertEqual(self._parts(head), ["Beratung der Beschlussempfehlung – zu dem Antrag Entlastung – zu der Unterrichtung Bemerkungen 2023",
                                             "zu dem Antrag Entlastung", "zu der Unterrichtung Bemerkungen 2023"])

    # Value: protects=a number the Protokoll sets in a column of its own is a marker; fails_when=it sticks to the text, or a number inside a
    #   text becomes one; why_new=21/77 item 7, 21/91 item 1, which showed two Eidesleistungen as one; seam=top_parts
    def test_a_number_before_a_tab_is_a_marker(self) -> None:
        head, _ = self._head((("T_NaS", "\t1\tEidesleistung des Bundesministers für Verkehr"), ("T_NaS", "\t2\tEidesleistung des Bundesministers für Gesundheit")))
        self.assertEqual([m.text() for m in head.select(".top-marker")], ["1", "2"])
        self.assertEqual(self._parts(head), ["Eidesleistung des Bundesministers für Verkehr", "Eidesleistung des Bundesministers für Gesundheit"])
        head, _ = self._head((("T_NaS", "\tVereinbarte Debatte"), ("T_fett", "\t70 Jahre NATO")))
        self.assertEqual(head.select(".top-marker"), [])

    # Value: protects=a title printed bold stays text; fails_when=it reaches the page as markup; why_new=no test failed without the escape; seam=parts_as_printed
    def test_a_hostile_title_stays_text(self) -> None:
        head, _ = self._head((("T_NaS", "Beratung des Antrags"), ("T_fett", "<script>alert(1)</script>")))
        self.assertEqual(head.select("script"), [])
        self.assertIn("<script>alert(1)</script>", head.text())

    # Value: protects=where a heading stops being a title; fails_when=TOP_TITLE_CHARS moves; why_new=120 and 200 passed every test; seam=top_parts
    def test_a_heading_of_140_characters_is_a_title_and_one_of_141_is_not(self) -> None:
        for length, titles in ((140, 0), (141, 1)):
            with self.subTest(length):
                head, _ = self._head((("T_NaS", "x" * length),))
                self.assertEqual(len(head.select(".top-parts")), titles)

    # Value: protects=the bold note that the lead committee of a referral is disputed stays with the item it is about, at normal weight, and the next item still starts a part; fails_when=the note opens a part, is set as a subject, or hides that the Drucksache ended the item; why_new=18/167 Zusatzpunkt 5 and 19/20 TOP 15 showed it as an item of its own; seam=render_html
    def test_a_disputed_lead_committee_is_a_note_on_the_item_above_it(self) -> None:
        head, _ = self._head((
            ("T_NaS", "a) Beratung des Antrags der Fraktion der FDP"), ("T_fett", "Getrennt leben"), ("T_Drs", "Drucksache 19/1175"),
            ("T_NaS", "b) Beratung des Antrags der Fraktion DIE LINKE"), ("T_fett", "Wohl des Kindes"), ("T_Drs", "Drucksache 19/1172"),
            ("T_Ueberweisung", "Überweisungsvorschlag: Ausschuss für Recht (f) Ausschuss für Familie (f)"),
            ("T_fett", "Federführung strittig"), ("T_fett", "Wahl der Mitglieder des Beirats")))
        self.assertEqual(self._parts(head), [
            "Beratung des Antrags der Fraktion der FDP Getrennt leben",
            "Beratung des Antrags der Fraktion DIE LINKE Wohl des Kindes Federführung strittig",
            "Wahl der Mitglieder des Beirats"])
        self.assertEqual([p.text() for p in head.select(".top-subject")], [
            "Getrennt leben", "Wohl des Kindes", "Wahl der Mitglieder des Beirats"])

    # Value: protects=text that continues an item after its bold title stays with that item; fails_when=every plain paragraph after a bold one opens a part; why_new=19/107 showed each KOM number over the next proposal, 20/63 the § 96 Bericht outside a), 320 an Aktuelle Stunde as two items, and 19/68 TOP 29 the title of f) under a false b); seam=render_html
    def test_text_after_a_bold_title_stays_with_its_item(self) -> None:
        cases = (
            ((("T_NaS", "Beratung der Beschlussempfehlung"), ("T_fett", "zu dem Vorschlag zum Kraftverkehr"), ("T_NaS", "KOM(2017) 281 endg."),
              ("T_fett", "und zu dem Vorschlag zu Fahrtenschreibern"), ("T_NaS", "KOM(2017) 277 endg.")),
             ["Beratung der Beschlussempfehlung zu dem Vorschlag zum Kraftverkehr KOM(2017) 281 endg. "
              "und zu dem Vorschlag zu Fahrtenschreibern KOM(2017) 277 endg."]),
            ((("T_NaS", "a) Zweite und dritte Beratung des Entwurfs"), ("T_fett", "Drucksache 20/4095"),
              ("T_NaS", "Bericht des Haushaltsausschusses"), ("T_NaS", "b) Beratung der Unterrichtung"),
              ("T_fett", "Alterssicherungsbericht"), ("T_NaS", "und"), ("T_fett", "Gutachten des Sozialbeirats")),
             ["Zweite und dritte Beratung des Entwurfs Drucksache 20/4095 Bericht des Haushaltsausschusses",
              "Beratung der Unterrichtung Alterssicherungsbericht und Gutachten des Sozialbeirats"]),
            ((("T_fett", "Aktuelle Stunde"), ("T_NaS", "auf Verlangen der Fraktion der AfD"), ("T_fett", "Industriepolitik")),
             ["Aktuelle Stunde auf Verlangen der Fraktion der AfD Industriepolitik"]),
            ((("T_NaS", "f) Beratung des Antrags"), ("T_fett", "zu dem Vorschlag für eine Richtlinie"), ("T_fett", "hier: a) Stellungnahme"),
              ("T_fett", "b) Politischer Dialog"), ("T_fett", "Mehr Verbraucherschutz"), ("T_Drs", "Drucksache 19/6105"),
              ("T_NaS", "ZP 9 a) Beratung des Antrags"), ("T_fett", "Tiefenprüfung"), ("T_Drs", "Drucksache 19/6063"), ("T_fett", "b) Einzelplan 19")),
             ["Beratung des Antrags zu dem Vorschlag für eine Richtlinie hier: a) Stellungnahme b) Politischer Dialog Mehr Verbraucherschutz",
              "Beratung des Antrags Tiefenprüfung", "Einzelplan 19"]),
            ((("T_NaS", "– zu dem Antrag"), ("T_fett", "Entlastung"), ("T_NaS", "– zu der Unterrichtung"), ("T_fett", "Bemerkungen"),
              ("T_NaS", "– Weitere Prüfungsergebnisse –")),
             ["– zu dem Antrag Entlastung – zu der Unterrichtung Bemerkungen – Weitere Prüfungsergebnisse –",
              "zu dem Antrag Entlastung", "zu der Unterrichtung Bemerkungen – Weitere Prüfungsergebnisse –"]),
            ((("T_NaS", "– Zweite Beratung"), ("T_fett", "– Änderung der Geschäftsordnung"), ("T_NaS", "hinsichtlich der Anlage 1"),
              ("T_fett", "Verhaltensregeln"), ("T_NaS", "Beschlussempfehlung und Bericht des Ausschusses")),
             ["– Zweite Beratung – Änderung der Geschäftsordnung hinsichtlich der Anlage 1 Verhaltensregeln "
              "Beschlussempfehlung und Bericht des Ausschusses",
              "Zweite Beratung", "Änderung der Geschäftsordnung hinsichtlich der Anlage 1 Verhaltensregeln"]),
        )
        for paragraphs, parts in cases:
            with self.subTest(first=parts[0]):
                self.assertEqual(self._parts(self._head(paragraphs)[0]), parts)

    # Value: protects=a reading the chair calls later in the sitting is not shown as the title of the item printed before it; fails_when=the bold line "Dritte Beratung" joins an item or is set as a subject; why_new=198 readings in 141 TOPs and the "Schlussabstimmung" of 18/200 TOP 36, 18/183 TOP 18 showed one under an Antrag that has no third reading; seam=render_html
    def test_a_reading_called_later_is_no_title_of_the_item_before_it(self) -> None:
        for before in (("T_Drs", "Drucksache 18/9036"), ("T_NaS", "Regulierung vorlegen")):
            with self.subTest(before=before[0]):
                head, _ = self._head((
                    ("T_NaS", "a) Zweite und dritte Beratung des Entwurfs"), ("T_Drs", "Drucksache 18/8556"),
                    ("T_NaS", "b) Beratung der Beschlussempfehlung"), ("T_NaS", "– zu dem Antrag der Fraktion"), ("T_fett", "Prostitution"),
                    before, ("T_fett", "Zweite Beratung"), ("T_fett", "dritten Beratung"), ("T_fett", "Schlussabstimmung"),
                    ("T_NaS", "Beratung des nächsten Antrags"), ("T_fett", "Dritte Beratung der Eingabe")))
                rest = "" if before[0] == "T_Drs" else " Regulierung vorlegen"
                self.assertEqual(self._parts(head), [
                    "Zweite und dritte Beratung des Entwurfs",
                    f"Beratung der Beschlussempfehlung – zu dem Antrag der Fraktion Prostitution{rest}",
                    f"zu dem Antrag der Fraktion Prostitution{rest}",
                    "Zweite Beratung", "dritten Beratung", "Schlussabstimmung",
                    "Beratung des nächsten Antrags Dritte Beratung der Eingabe"])
                self.assertEqual([p.text() for p in head.select(".top-subject")], ["Prostitution", "Dritte Beratung der Eingabe"])

    # Value: protects=a correction the Protokoll prints after the closing line does not stand in the heading of the last item; fails_when=heading_lines reads on after it; why_new=26 items showed "Berichtigung" as a part or as their title (21/28); seam=render_html
    def test_a_correction_at_the_end_of_a_sitting_is_no_part_of_the_last_item(self) -> None:
        head, _ = self._head((("T_NaS", "Beratung des Antrags"), ("T_fett", "Berichtigung des Haushaltsplans"), ("T_Drs", "Drucksache 18/9202"),
                              ("T_Beratung", "(Schluss: 16.51 Uhr)"), ("T_fett", "Berichtigung"), ("T_NaS", "202. Sitzung, Seite 20240 D, ist wie folgt zu lesen")))
        self.assertIn("Berichtigung des Haushaltsplans", head.text())
        self.assertNotIn("202. Sitzung", head.text())
        self.assertNotIn("Schluss", head.text())
        head, _ = self._head((("T_fett", "Berichtigung"),))
        self.assertEqual([h2.text() for h2 in head.select("h2")], ["Tagesordnungspunkt 3"])

    # Value: protects=an unmarked item that is itself a list of dash entries is not shown as an entry of the item before it; fails_when=every dash joins the open part; why_new=in 19 places of the store, such as 21/37 TOP 37, a bill stood as a – entry of the bill before it; seam=render_html
    def test_a_list_of_bills_after_an_item_without_one_starts_its_own_part(self) -> None:
        head, _ = self._head((
            ("T_NaS", "Zweite Beratung und Schlussabstimmung des Entwurfs A"), ("T_Drs", "Drucksache 21/1854"),
            ("T_NaS", "– Bericht zu A gemäß § 96"), ("T_Drs", "Drucksache 21/2596"),
            ("T_NaS", "Beratung des Antrags"), ("T_Drs", "Drucksache 21/2597"),
            ("T_NaS", "– Zweite und dritte Beratung des Entwurfs B"), ("T_Drs", "Drucksache 21/1864"),
            ("T_NaS", "– Zweite und dritte Beratung des Entwurfs C"), ("T_Drs", "Drucksache 21/2627"), ("T_fett", "Dritte Beratung"),
            ("T_NaS", "– Zweite und dritte Beratung des Entwurfs D")))
        self.assertEqual(self._parts(head), [
            "Zweite Beratung und Schlussabstimmung des Entwurfs A – Bericht zu A gemäß § 96", "Bericht zu A gemäß § 96",
            "Beratung des Antrags",
            "– Zweite und dritte Beratung des Entwurfs B – Zweite und dritte Beratung des Entwurfs C",
            "Zweite und dritte Beratung des Entwurfs B", "Zweite und dritte Beratung des Entwurfs C",
            "Dritte Beratung", "– Zweite und dritte Beratung des Entwurfs D", "Zweite und dritte Beratung des Entwurfs D"])

    # Value: protects=the tabs the Protokoll prints decide what stands under a – or an a); fails_when=an unmarked paragraph stays in the entry before it although it is printed further left; why_new=37 of 5,987 unmarked paragraphs in tabbed TOPs stand elsewhere without them, and every newer protocol prints tabs; seam=render_html
    def test_the_printed_tabs_decide_what_belongs_to_an_entry(self) -> None:
        head, _ = self._head((
            ("T_NaS", "\t\ta)\t–\tErste Beratung"), ("T_NaS", "\t\t\tBericht zu a)"),
            ("T_NaS", "\t\t\t–\tZweite Beratung"), ("T_NaS", "\t\t\t–\tDritte Beratung"),
            ("T_NaS", "\t\t\t\tBericht zur dritten"), ("T_NaS", "\t\tBericht zu allem")))
        self.assertEqual(self._parts(head), [
            "– Erste Beratung Bericht zu a) – Zweite Beratung – Dritte Beratung Bericht zur dritten",
            "Erste Beratung", "Zweite Beratung", "Dritte Beratung Bericht zur dritten", "Bericht zu allem"])

    # Value: protects=without tabs a paragraph after two entries, or after an entry's title, is not shown as the last entry's own; fails_when=every unmarked paragraph joins the open entry; why_new=2,332 TOPs of Wahlperiode 18 and most of 19 print no tab; seam=render_html
    def test_without_tabs_a_report_on_several_entries_stands_below_them(self) -> None:
        head, _ = self._head((
            ("T_NaS", "– Zweite Beratung"), ("T_NaS", "Bericht zur zweiten"), ("T_NaS", "– Dritte Beratung"),
            ("T_NaS", "Bericht zu beiden")))
        self.assertEqual(self._parts(head), [
            "– Zweite Beratung Bericht zur zweiten – Dritte Beratung Bericht zu beiden",
            "Zweite Beratung Bericht zur zweiten", "Dritte Beratung"])
        head, _ = self._head((
            ("T_NaS", "– zu dem Antrag"), ("T_fett", "Organspende"), ("T_NaS", "Beratung des nächsten Antrags"),
            ("T_fett", "Alkoholprävention")))
        self.assertEqual(self._parts(head), [
            "– zu dem Antrag Organspende", "zu dem Antrag Organspende", "Beratung des nächsten Antrags Alkoholprävention"])

    # Value: protects=only an item's own number, letter or dash is set off, never a number or dash of the wording; fails_when=the marker pattern widens; why_new=titles in the store open with "17. Juni 1953", "20-Jahres-Bilanz" and "– Einzelplan 20 –"; seam=render_html
    def test_only_an_items_own_number_letter_or_dash_is_a_marker(self) -> None:
        cases = (
            ("T_NaS", "35. b) Erste Beratung", "35. b)"), ("T_NaS", "30b)Beratung des Antrags", "30b)"),
            ("T_NaS", "\tZP 4\ta)\tBeratung des Antrags", "ZP 4 a)"), ("T_NaS", "ZP 3 Erste Beratung", "ZP 3"),
            ("T_NaS", "22 Beratung der Unterrichtung", "22"), ("T_NaS", "III. a) Erste Beratung", "III. a)"),
            ("T_NaS", "51 cccc) Zweite Beratung", "51 cccc)"), ("T_NaS", "–zu dem Antrag", "–"),
            ("T_NaS", "- zu dem Antrag", "-"), ("T_fett", "b) Einzelplan 19", "b)"),
            ("T_NaS", "17. Juni 1953 – Für Freiheit", None), ("T_fett", "15. Entwicklungspolitischer Bericht", None),
            ("T_fett", "20-Jahres-Bilanz der Bahnreform", None), ("T_fett", "– Einzelplan 20 –", None),
            ("T_NaS", "– Zweite und dritte Beratung des Entwurfs – Einziehung von Taterträgen –", "–"),
            ("T_NaS", "\t\thier:\tEinzelplan 08", None),
        )
        for klasse, text, marker in cases:
            with self.subTest(text=text):
                head, heading = self._head(((klasse, text), ("T_fett", "Betreff")))
                self.assertEqual([m.text() for m in head.select(".top-marker")], [marker] if marker else [])
                self.assertEqual("".join(head.select(".top-parts")[0].text().split()), "".join(heading.split()))

    # Value: protects=the wording is shown only when its paragraphs add up to the heading the report states, and is escaped; fails_when=the layout trusts paragraphs that drop a word, or prints source text raw; why_new=the page must not lose a word of the heading; seam=render_html
    def test_paragraphs_that_do_not_add_up_to_the_heading_are_not_laid_out(self) -> None:
        paragraphs = (("T_NaS", "Beratung des Antrags <b> & Co"), ("T_fett", "Organspende"))
        head, _ = self._head(paragraphs, heading="Beratung des Antrags <b> & Co Organspende stärken")
        self.assertEqual([h2.text() for h2 in head.select("h2")], ["Beratung des Antrags <b> & Co Organspende stärken"])
        self.assertFalse(head.select(".top-parts"))
        head, _ = self._head(paragraphs)
        self.assertEqual(self._parts(head), ["Beratung des Antrags <b> & Co Organspende"])

    # Value: protects=only a subject title carries the emphasis; fails_when=a Drucksache printed in T_fett is set like a title; why_new=1,668 of 17,082 T_fett paragraphs hold only a Drucksache (19/236, "Drucksache 19/31069"); seam=render_html
    def test_a_drucksache_printed_bold_is_not_a_subject_title(self) -> None:
        head, _ = self._head((
            ("T_NaS", "Beschlussempfehlung und Bericht des Ausschusses für Gesundheit"), ("T_fett", "Drucksache 19/31069"),
            ("T_NaS", "Beratung der Beschlussempfehlung"), ("T_fett", "Drucksachenwesen reformieren")))
        self.assertEqual([p.text() for p in head.select(".top-subject")], ["Drucksachenwesen reformieren"])
        self.assertEqual(self._parts(head), [
            "Beschlussempfehlung und Bericht des Ausschusses für Gesundheit Drucksache 19/31069",
            "Beratung der Beschlussempfehlung Drucksachenwesen reformieren"])


class WeekRadarHelperTests(unittest.TestCase):
    """Pure helpers behind the puls.html week radar (build order §1-2)."""

    @staticmethod
    def _position(vorgang_id: str, titel: str, typ: str = "Antrag", stage: str = "Beratung", twins=()):
        return {
            "id": f"pos-{vorgang_id}",
            "vorgang_id": vorgang_id,
            "titel": titel,
            "vorgangstyp": typ,
            "vorgangsposition": stage,
            "mitberaten": [
                {"id": tid, "titel": ttitel, "vorgangstyp": ttyp, "vorgangsposition": tstage}
                for tid, ttitel, ttyp, tstage in twins
            ],
        }

    @staticmethod
    def _item(positions, heading="Beratung des Antrags der Abgeordneten X", top_id="Tagesordnungspunkt 8", index=8):
        return {"index": index, "top_id": top_id, "heading": heading, "api": {"positions": positions}}

    # -- dates and counts ---------------------------------------------------

    def test_date_helpers_use_a_fixed_german_weekday_table(self) -> None:
        self.assertEqual(pulse_html.format_sitting_date("2026-06-12"), "Fr 12.06.")
        self.assertEqual(pulse_html.format_date("2026-06-12"), "12.06.2026")
        self.assertEqual(pulse_html.format_date("2026-06-12T09:00:00"), "12.06.2026")
        self.assertEqual(pulse_html.format_sitting_date(None), "")
        self.assertEqual(pulse_html.format_date("12.06.2026"), "")
        self.assertEqual(pulse_html.format_date("2026-13-40"), "")

    def test_format_count_picks_singular_and_thousands_separator(self) -> None:
        self.assertEqual(pulse_html.format_count(1, "Rede", "Reden"), "1 Rede")
        self.assertEqual(pulse_html.format_count(1234, "Rede", "Reden"), "1.234 Reden")
        self.assertEqual(pulse_html.format_count(0, "Wortmeldung", "Wortmeldungen"), "0 Wortmeldungen")

    def test_question_format_is_a_prefix_match_on_the_normalised_heading(self) -> None:
        self.assertTrue(pulse_html.is_question_format({"question_formats": ["befragung"]}))
        self.assertTrue(pulse_html.is_question_format({"question_formats": ["befragung", "fragestunde"]}))
        self.assertFalse(pulse_html.is_question_format({"question_formats": []}))
        self.assertFalse(pulse_html.is_question_format({}))

    # Value: protects=a pre-A1 report (no question_formats key) keeps Befragung and Fragestunde out of the ranking by heading; the parser's key wins when present;
    #   fails_when=the heading fallback is dropped, or the heading overrides an explicit empty question_formats;
    #   why_new=the existing test only covers the key and the empty item, never the heading; seam=none
    def test_question_format_falls_back_to_the_heading_only_without_the_parsers_key(self) -> None:
        for heading in ("Befragung der Bundesregierung", "Fragestunde"):
            with self.subTest(heading=heading):
                self.assertTrue(pulse_html.is_question_format({"heading": heading}))
        self.assertFalse(pulse_html.is_question_format({"heading": "Beratung des Antrags der Abgeordneten X"}))
        self.assertFalse(pulse_html.is_question_format({}))
        # The parser looked at the item (a continuation, say) and found no format: its key wins.
        self.assertFalse(pulse_html.is_question_format({"heading": "Befragung der Bundesregierung", "question_formats": []}))

    # Value: protects=an item with only Beiträge says so instead of claiming no speech content, and an item with nothing keeps the plain wording;
    #   fails_when=the xml_contributions branch of no_reden is removed or applies to items without Beiträge;
    #   why_new=no test rendered the no-cards text; seam=none
    def test_an_item_with_only_beitraege_says_so_and_an_empty_one_says_no_reden(self) -> None:
        only_questions = {"index": 1, "heading": "Befragung der Bundesregierung",
                          "xml_contributions": [{"kind": "befragung_frage"}]}
        nothing = {"index": 2, "heading": "Aktuelle Stunde"}
        self.assertEqual(dossier_page.no_reden(only_questions, dossier_page.places(only_questions)), "Keine Reden; weitere Beiträge siehe oben")
        self.assertIn("Keine Reden im XML", dossier_page.no_reden(nothing, dossier_page.places(nothing)))

    # Value: protects=a Rede's card never passes off other text as its printed paragraphs: the whole wording run
    #   together, or the snippet's first 240 characters as the whole Rede; fails_when=either fallback returns;
    #   why_new=no test rendered a record without paragraphs; seam=none
    def test_a_rede_without_paragraphs_shows_no_text_of_its_own_making(self) -> None:
        for record in ({"text": "Erster Absatz.\nZweiter Absatz.", "snippet": "Erster Absatz."},
                       {"snippet": "Erster Absatz."}):
            with self.subTest(record=sorted(record)):
                item = {"index": 1, "heading": "Aktuelle Stunde",
                        "xml_speakers": [{"rede_id": "R1", "sequence": 1, "speaker": {"display_name": "A B"}, **record}]}
                markup = _dossier_fixture.spoken(item)[1]
                self.assertIn("Das Protokoll druckt zu dieser Rede keinen Text.", markup)
                self.assertNotIn("Absatz.", markup)

    # Value: protects=a Beitrag's card never shows its whole wording as one paragraph; fails_when=the text fallback
    #   returns; why_new=the Rede's card is another function; seam=none
    def test_a_beitrag_without_paragraphs_shows_no_text_of_its_own_making(self) -> None:
        item = {"index": 1, "xml_contributions": [
            {"kind": "befragung_frage", "rede_id": "R1", "sequence": 1, "speaker": {"display_name": "A B"},
             "text": "Erster Absatz.\nZweiter Absatz.", "snippet": "Erster Absatz."}]}
        markup = _dossier_fixture.listed_cards(item, {"id": "1"})
        self.assertEqual(len(Page(markup).select("details")), 1)
        self.assertNotIn("Absatz.", markup)

    # Value: protects=no two cards share an HTML id, which would send a parent link to the wrong card; fails_when=a repeated card key (equal, or equal after whitespace folding) in one TOP, across TOPs or with the sitting-level list renders; why_new=TODOS "Two Beiträge with whitespace-equal rede ids share one card id"; seam=none
    def test_two_beitraege_with_one_card_key_are_refused(self) -> None:
        def contribution(rede_id, sequence):
            return {"kind": "befragung_frage", "rede_id": rede_id, "sequence": sequence, "speaker": {"display_name": "A B"}}
        def report(*tops, sitting=()):
            return {"protocol": {"id": "18/7"}, "xml_contributions": list(sitting),
                    "agenda_items": [{"index": n, "xml_contributions": list(top)} for n, top in enumerate(tops, start=1)]}
        for name, bad in (
            ("one TOP", report([contribution("R1", 1), contribution("R1", 2)])),
            ("one TOP, whitespace", report([contribution("R 1", 1), contribution(" R\xa01", 2)])),
            ("two TOPs", report([contribution("R 1", 1)], [contribution("R\xa01", 1)])),
            ("TOP and sitting list", report([contribution("R1", 1)], sitting=[contribution(" R1", 1)])),
        ):
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, r"18/7.*'R ?1'"):
                    dossier_page.refuse_repeated_card_keys(bad, bad["protocol"])
        fine = report([contribution("R1", 1), contribution("R2", 2)], [contribution("R3", 1)], sitting=[contribution("R4", 1)])
        dossier_page.refuse_repeated_card_keys(fine, fine["protocol"])

    def test_a_top_says_what_was_said_there_that_is_no_rede(self) -> None:
        item = {"xml_contributions": [{"kind": "befragung_frage"}] * 2 + [{"kind": "befragung_antwort"}]}
        markup = dossier_page.top_contributions(item)
        self.assertIn("Weitere Beiträge, keine Reden und nicht mitgezählt: ", markup)
        self.assertIn("2 Fragen in der Befragung der Bundesregierung, 1 Antwort in der Befragung der Bundesregierung.", markup)
        self.assertEqual(dossier_page.top_contributions({}), "")
        self.assertEqual(dossier_page.top_contributions({"xml_contributions": []}), "")

    def test_format_question_counts_leaves_out_zeros(self) -> None:
        counts = {"befragung_frage": 61, "befragung_antwort": 60}
        self.assertEqual(pulse_html.format_question_counts(2, counts), "2 Reden, 61 Fragen, 60 Antworten")
        self.assertEqual(pulse_html.format_question_counts(0, {"fragestunde_frage": 1, "fragestunde_antwort": 1}), "1 Frage, 1 Antwort")

    def test_safe_href_allows_only_allowlisted_https_sources(self) -> None:
        self.assertEqual(pulse_html.safe_href("https://dserver.bundestag.de/x.pdf"), "https://dserver.bundestag.de/x.pdf")
        self.assertIsNone(pulse_html.safe_href(" HTTP://example.test/a "))
        self.assertIsNone(pulse_html.safe_href("https://example.test/a"))
        self.assertIsNone(pulse_html.safe_href("javascript:alert(1)"))
        self.assertIsNone(pulse_html.safe_href("data:text/html,hi"))
        self.assertIsNone(pulse_html.safe_href(""))
        self.assertIsNone(pulse_html.safe_href(None))

    # -- party stack ---------------------------------------------------------

    def test_party_stack_exact_widths_and_own_class_for_the_radar(self) -> None:
        counter = pulse_html.Counter({"CDU/CSU": 18, "fraktionslos": 1})
        markup = pulse_html.render_party_stack(counter, 19, min_width=0.0, class_name="who-stack")
        self.assertIn('<div class="who-stack">', markup)
        self.assertIn('width:5.26%', markup)
        self.assertIn('title="fraktionslos: 1"', markup)
        self.assertEqual(pulse_html.render_party_stack(pulse_html.Counter(), 0, class_name="who-stack"), '<div class="who-stack empty"></div>')

    def test_party_stack_default_call_keeps_the_dossier_contract(self) -> None:
        counter = pulse_html.Counter({"CDU/CSU": 99, "fraktionslos": 1})
        markup = pulse_html.render_party_stack(counter, 100)
        self.assertIn('<div class="stack">', markup)
        self.assertIn('width:4.00%', markup)  # the 4% floor still applies by default
        self.assertEqual(pulse_html.render_party_stack(pulse_html.Counter(), 0), '<div class="stack empty"></div>')

    # -- topic identity -----------------------------------------------------

    # Value: protects=a text index (" 03 ") renders the same speech anchor and fallback TOP label as the int; fails_when=speech_anchor or topic_identity formats the raw index (id "speech- 03 -ID1", "Tagesordnungspunkt  03 "); why_new=anchors and labels were tested with int indexes only; seam=none
    def test_a_text_index_renders_the_int_anchor_and_label(self) -> None:
        self.assertEqual(pulse_html.speech_anchor({"index": " 03 "}, {"rede_id": "ID1"}, 0), "speech-3-ID1")
        self.assertEqual(pulse_html.speech_anchor({"index": 3}, {}, 4), "speech-3-5")
        self.assertEqual(pulse_html.topic_identity({"index": " 03 "})["lead_title"], "Tagesordnungspunkt 3")


    def test_gesetzgebung_position_leads_a_mixed_group(self) -> None:
        item = self._item([
            self._position("A1", "Antrag eins"),
            self._position("G1", "Gesetz zur Sache", "Gesetzgebung", "1. Beratung"),
            self._position("A2", "Antrag zwei"),
        ])
        identity = pulse_html.topic_identity(item)
        self.assertEqual(identity["lead_title"], "Gesetz zur Sache")
        self.assertFalse(identity["equal_weight"])
        self.assertEqual(identity["titles"], ["Antrag eins", "Gesetz zur Sache", "Antrag zwei"])
        self.assertEqual(identity["vorgang_ids"], ["A1", "G1", "A2"])
        self.assertEqual(pulse_html.type_label(identity), "Gesetzgebung · 1. Beratung · mit 2 Anträgen")

    def test_a_gesetzgebung_twin_leads_even_when_every_position_is_an_antrag(self) -> None:
        item = self._item([
            self._position("A1", "Antrag eins", twins=[("G1", "Gebäudeenergiegesetz", "Gesetzgebung", "1. Beratung")]),
        ])
        identity = pulse_html.topic_identity(item)
        self.assertEqual(identity["lead_title"], "Gebäudeenergiegesetz")
        self.assertEqual(identity["vorgang_ids"], ["A1", "G1"])
        self.assertEqual(pulse_html.type_label(identity), "Gesetzgebung · 1. Beratung · mit 1 Antrag")

    def test_antrag_only_group_with_several_titles_is_equal_weight(self) -> None:
        # Real shape: every position lists the other three as mitberaten twins.
        ids = [("A1", "Bildung bezahlbar machen"), ("A2", "Zukunftsinvestitionen statt Kürzungen"),
               ("A3", "Bildung darf nicht vom Einkommen abhängen"), ("A4", "BAföG stärken")]
        positions = [
            self._position(vid, titel, twins=[(oid, otitel, "Antrag", "Beratung") for oid, otitel in ids if oid != vid])
            for vid, titel in ids
        ]
        identity = pulse_html.topic_identity(item := self._item(positions))
        self.assertTrue(identity["equal_weight"])
        self.assertIsNone(identity["lead_title"])
        self.assertEqual(len(identity["procedures"]), 4)  # twins must not double-count
        self.assertEqual(identity["titles"], [titel for _, titel in ids])
        self.assertEqual(pulse_html.type_label(identity), "Antrag · Beratung · 4 Anträge gemeinsam")
        self.assertNotIn(item["heading"], identity["titles"])

    def test_identical_titles_under_different_ids_stay_two_procedures(self) -> None:
        item = self._item([self._position("A1", "Gleicher Titel"), self._position("A2", "Gleicher  Titel ")])
        identity = pulse_html.topic_identity(item)
        self.assertEqual(len(identity["procedures"]), 2)
        self.assertEqual(identity["titles"], ["Gleicher Titel"])  # whitespace variant collapsed for display
        self.assertFalse(identity["equal_weight"])  # one distinct title, so a lead
        self.assertEqual(identity["lead_title"], "Gleicher Titel")
        self.assertEqual(pulse_html.type_label(identity), "Antrag · Beratung · 2 Anträge gemeinsam")

    def test_single_antrag_has_a_plain_label(self) -> None:
        identity = pulse_html.topic_identity(self._item([self._position("A1", "Nur einer")]))
        self.assertEqual(identity["lead_title"], "Nur einer")
        self.assertEqual(pulse_html.type_label(identity), "Antrag · Beratung")

    def test_mixed_non_gesetzgebung_remainder_uses_the_neutral_noun(self) -> None:
        item = self._item([
            self._position("G1", "Gesetz", "Gesetzgebung", "2. Beratung"),
            self._position("A1", "Antrag", "Antrag"),
            self._position("E1", "Entschließung", "Entschließungsantrag"),
        ])
        self.assertEqual(pulse_html.type_label(pulse_html.topic_identity(item)), "Gesetzgebung · 2. Beratung · mit 2 weiteren Vorlagen")

    def test_fallback_chain_applies_only_without_titles(self) -> None:
        heading = "Abgabe einer Regierungserklärung durch den Bundeskanzler"
        identity = pulse_html.topic_identity(self._item([], heading=heading))
        self.assertEqual(identity["lead_title"], heading)
        self.assertFalse(identity["equal_weight"])
        self.assertEqual(pulse_html.type_label(identity), "")
        self.assertEqual(pulse_html.topic_identity(self._item([], heading="", top_id="Einzelplan 17"))["lead_title"], "Einzelplan 17")
        self.assertEqual(pulse_html.topic_identity(self._item([], heading="", top_id="", index=3))["lead_title"], "Tagesordnungspunkt 3")
        long_heading = "x" * 300
        self.assertLessEqual(len(pulse_html.topic_identity(self._item([], heading=long_heading))["lead_title"]), pulse_html.RADAR_TITLE_CHARS)

    def test_positions_without_titles_still_yield_procedures(self) -> None:
        item = self._item([self._position("A1", ""), self._position("A2", "")], heading="Beratung ohne Titel")
        identity = pulse_html.topic_identity(item)
        self.assertEqual(identity["vorgang_ids"], ["A1", "A2"])
        self.assertEqual(identity["titles"], [])
        self.assertEqual(identity["lead_title"], "Beratung ohne Titel")
        self.assertFalse(identity["equal_weight"])


class SessionSummaryReceiptTests(unittest.TestCase):
    """Characterization of the dossier's KI-Zusammenfassung receipts, taken before the
    receipt construction is shared with the puls.html week radar (build order §5)."""

    @staticmethod
    def _item(index: int, chunks, rede_ids=("r-1", "r-2", "r-3", "r-4", "r-5", "r-6")) -> dict:
        speakers = [
            {"rede_id": rid, "char_count": 100, "speaker": {"fraktion": "SPD", "display_name": f"P{rid}"}}
            for rid in rede_ids
        ]
        return {
            "index": index,
            "top_id": f"Tagesordnungspunkt {index}",
            "heading": "Erste Beratung <b>x</b>",
            "xml_speakers": speakers,
            "xml_speech_count": len(speakers),
            "llm_summary": {"text": "Zusammenfassung & <Test>", "source_chunks": chunks},
        }

    @classmethod
    def _render(cls, items, pdf_url="https://dserver.bundestag.de/pp.pdf") -> str:
        stats = {item["index"]: pulse_html.item_stats(item) for item in items}
        protocol = {"pdf_url": pdf_url} if pdf_url else {}
        return pulse_html.render_session_llm_summary(items, stats, {"enabled": True}, protocol)

    def test_receipts_link_resolved_chunks_and_cap_at_four(self) -> None:
        chunks = [{"id": f"C{i}", "rede_id": f"r-{i}", "source_page": {"page": 100 + i, "quadrant": "A"}} for i in range(1, 7)]
        markup = self._render([self._item(1, chunks)])
        sources = re.search(r'<div class="session-summary-sources">(.*?)</div>', markup, re.S).group(1)
        self.assertEqual(sources.count("<a "), 5)  # 4 chunks + Originalprotokoll
        self.assertIn('<a href="#speech-1-r-1">C1 · S. 101A</a>', sources)
        self.assertIn('<a href="#speech-1-r-4">C4 · S. 104A</a>', sources)
        self.assertNotIn("C5", sources)
        self.assertIn('<a href="https://dserver.bundestag.de/pp.pdf">Originalprotokoll</a>', sources)

    def test_unresolved_chunk_degrades_to_a_span_and_missing_pdf_drops_the_link(self) -> None:
        chunks = [{"id": "C9", "rede_id": "r-missing", "source_page": {"page": 7}}, {"id": "C1", "rede_id": "r-1"}]
        markup = self._render([self._item(1, chunks)], pdf_url=None)
        sources = re.search(r'<div class="session-summary-sources">(.*?)</div>', markup, re.S).group(1)
        self.assertIn("<span>C9 · S. 7</span>", sources)
        self.assertIn('<a href="#speech-1-r-1">C1</a>', sources)
        self.assertNotIn("Originalprotokoll", sources)

    def test_summary_text_and_heading_are_escaped(self) -> None:
        markup = self._render([self._item(1, [{"id": "C1", "rede_id": "r-1"}])])
        self.assertIn("<p>Zusammenfassung &amp; &lt;Test&gt;</p>", markup)
        self.assertIn("<h3>Erste Beratung &lt;b&gt;x&lt;/b&gt;</h3>", markup)

    # Value: protects=a summary of an item without a heading has a named heading that still links the item, and shows the label once; fails_when=a blank heading renders <h3></h3>, or the label stands beside itself; why_new=the block printed an empty <h3>; seam=render_session_llm_summary
    def test_a_summary_without_a_heading_is_titled_by_its_label(self) -> None:
        for heading in (None, " "):
            with self.subTest(heading=heading):
                item = {**self._item(1, [{"id": "C1", "rede_id": "r-1"}]), "heading": heading, "top_id": "Aktuelle <Stunde>"}
                head = re.search(r'<div class="session-summary-item-head">(.*?)</div>', self._render([item]), re.S).group(1)
                self.assertEqual(head, '<h3><a class="top-jump" href="#top-1">Aktuelle &lt;Stunde&gt;</a></h3>')

    def test_section_shape_is_stable(self) -> None:
        markup = self._render([self._item(1, [{"id": "C1", "rede_id": "r-1"}]), self._item(2, [])])
        # Only the item with chunks is summarised; the count label reflects it.
        self.assertIn('>1 TOP-Zusammenfassung · Methode</a>', markup)
        self.assertEqual(markup.count('<article class="session-summary-item">'), 1)
        self.assertIn('<a class="top-jump" href="#top-1">Tagesordnungspunkt 1</a>', markup)

    def test_render_receipts_prefixes_a_dossier_href_and_refuses_unsafe_pdf_urls(self) -> None:
        item = self._item(3, [{"id": "C1", "rede_id": "r-1"}, {"id": "C2", "rede_id": "r-9"}])
        stats = pulse_html.item_stats(item)
        markup = pulse_html.render_receipts(
            item, stats, item["llm_summary"], dossier_href="protocols/plenarprotokoll-21-84.html", pdf_url="javascript:alert(1)"
        )
        self.assertIn('<a href="protocols/plenarprotokoll-21-84.html#speech-3-r-1">C1</a>', markup)
        self.assertIn("<span>C2</span>", markup)
        self.assertNotIn("Originalprotokoll", markup)
        self.assertNotIn("javascript:", markup)
        capped = pulse_html.render_receipts(
            item, stats, {"source_chunks": [{"id": f"C{i}", "rede_id": "r-1"} for i in range(9)]}, limit=2
        )
        self.assertEqual(capped.count("<a "), 2)

    def test_receipts_label_chunks_without_page_or_id_and_tolerate_a_summary_without_chunks(self) -> None:
        item = self._item(4, [])
        stats = pulse_html.item_stats(item)
        chunks = [{"id": "C7", "rede_id": "r-2"}, {"rede_id": "r-3"}, {}]
        markup = pulse_html.render_receipts(item, stats, {"source_chunks": chunks}, pdf_url="https://dserver.bundestag.de/pp.pdf")
        self.assertEqual(
            markup,
            '<a href="#speech-4-r-2">C7</a>'
            '<a href="#speech-4-r-3">Quelle</a>'
            "<span>Quelle</span>"
            '<a href="https://dserver.bundestag.de/pp.pdf">Originalprotokoll</a>',
        )
        self.assertEqual(pulse_html.render_receipts(item, stats, {}), "")
        self.assertEqual(
            pulse_html.render_receipts(
                item,
                stats,
                {"source_chunks": None},
                pdf_url=" https://dserver.bundestag.de/p.pdf ",
            ),
            '<a href="https://dserver.bundestag.de/p.pdf">Originalprotokoll</a>',
        )

    def test_dossier_summary_drops_a_non_http_pdf_link(self) -> None:
        # The dossier page shares render_receipts, so a scheme-less or scripted
        # pdf_url from a cached protocol no longer becomes an Originalprotokoll link.
        for url in ("javascript:alert(1)", "dserver.bundestag.de/pp.pdf", "data:text/html,x"):
            markup = self._render([self._item(1, [{"id": "C1", "rede_id": "r-1"}])], pdf_url=url)
            sources = re.search(r'<div class="session-summary-sources">(.*?)</div>', markup, re.S).group(1)
            self.assertEqual(sources, '<a href="#speech-1-r-1">C1</a>', url)
        markup = self._render([self._item(1, [{"id": "C1", "rede_id": "r-1"}])], pdf_url="HTTPS://dserver.bundestag.de/pp.pdf")
        self.assertIn('<a href="HTTPS://dserver.bundestag.de/pp.pdf">Originalprotokoll</a>', markup)


class WeekRadarLabelEdgeTests(unittest.TestCase):
    """type_label / topic_identity branches not reached by the mainline groups."""

    _position = staticmethod(WeekRadarHelperTests._position)
    _item = staticmethod(WeekRadarHelperTests._item)

    def _label(self, positions) -> str:
        return pulse_html.type_label(pulse_html.topic_identity(self._item(positions)))

    def test_remainder_wording_by_type_count_and_case(self) -> None:
        self.assertEqual(
            self._label([
                self._position("G1", "Erstes Gesetz", "Gesetzgebung", "1. Beratung"),
                self._position("G2", "Zweites Gesetz", "Gesetzgebung", "1. Beratung"),
                self._position("G3", "Drittes Gesetz", "Gesetzgebung", "1. Beratung"),
            ]),
            "Gesetzgebung · 1. Beratung · 3 Gesetzentwürfe gemeinsam",
        )
        self.assertEqual(
            self._label([
                self._position("E1", "Entschließung eins", "Entschließungsantrag"),
                self._position("E2", "Entschließung zwei", "Entschließungsantrag"),
            ]),
            "Entschließungsantrag · Beratung · 2 Entschließungsanträge gemeinsam",
        )
        # A type without a plural table entry, repeated: the neutral noun.
        self.assertEqual(
            self._label([
                self._position("U1", "Bericht eins", "Unterrichtung"),
                self._position("U2", "Bericht zwei", "Unterrichtung"),
            ]),
            "Unterrichtung · Beratung · 2 Vorlagen gemeinsam",
        )
        # Mixed remainders of one known type take the dative plural or the singular.
        self.assertEqual(
            self._label([
                self._position("A1", "Antrag", "Antrag"),
                self._position("E1", "Entschließung eins", "Entschließungsantrag"),
                self._position("E2", "Entschließung zwei", "Entschließungsantrag"),
            ]),
            "Antrag · Beratung · mit 2 Entschließungsanträgen",
        )
        self.assertEqual(
            self._label([
                self._position("A1", "Antrag", "Antrag"),
                self._position("E1", "Entschließung", "Entschließungsantrag"),
            ]),
            "Antrag · Beratung · mit 1 Entschließungsantrag",
        )
        self.assertEqual(
            self._label([
                self._position("A1", "Antrag", "Antrag"),
                self._position("G1", "Gesetz", "Gesetzgebung", "2. Beratung"),
                self._position("G2", "Gesetz zwei", "Gesetzgebung", "2. Beratung"),
            ]),
            # The first Gesetzgebung leads even when listed second; the remainder
            # (an Antrag and a second Gesetzentwurf) is mixed, hence the neutral noun.
            "Gesetzgebung · 2. Beratung · mit 2 weiteren Vorlagen",
        )

    def test_unknown_single_remainder_and_untyped_remainders_use_the_neutral_singular(self) -> None:
        self.assertEqual(
            self._label([
                self._position("G1", "Gesetz", "Gesetzgebung", "1. Beratung"),
                self._position("U1", "Bericht", "Unterrichtung"),
            ]),
            "Gesetzgebung · 1. Beratung · mit 1 weiteren Vorlage",
        )
        self.assertEqual(
            self._label([
                self._position("A1", "Antrag", "Antrag"),
                self._position("X1", "Ohne Typ", ""),
                self._position("X2", "Auch ohne Typ", ""),
            ]),
            "Antrag · Beratung · mit 2 weiteren Vorlagen",
        )
        # Empty ids never become procedures; a lead without a title borrows the first title.
        identity = pulse_html.topic_identity(self._item([
            self._position("", "Verwaist", "Antrag"),
            self._position("G1", "", "Gesetzgebung", "1. Beratung"),
            self._position("A1", "Antrag mit Titel", "Antrag"),
        ]))
        self.assertEqual(identity["vorgang_ids"], ["G1", "A1"])
        self.assertEqual(identity["lead"]["vorgang_id"], "G1")
        self.assertEqual(identity["lead_title"], "Antrag mit Titel")
        self.assertFalse(identity["equal_weight"])
        self.assertEqual(pulse_html.type_label(identity), "Gesetzgebung · 1. Beratung · mit 1 Antrag")


class DossierSourceLinkTests(unittest.TestCase):
    """The dossier's own source links share safe_href with the receipts."""

    def test_position_and_activity_titles_link_only_to_http_pdfs(self) -> None:
        item = {
            "api": {
                "positions": [
                    {"titel": "Gesetz A", "vorgangsposition": "1. Beratung", "vorgang_id": "V1",
                     "source": {"pdf_url": "https://dserver.bundestag.de/btp/21/21082.pdf"}},
                    {"titel": "Gesetz B", "vorgangsposition": "1. Beratung", "vorgang_id": "V2",
                     "source": {"pdf_url": "javascript:alert(1)"}},
                    {"titel": "Gesetz C", "vorgangsposition": "1. Beratung", "vorgang_id": "V3"},
                ],
                "activities": [
                    {"titel": "Rede A", "aktivitaetsart": "Rede", "pdf_url": "https://dserver.bundestag.de/btp/21/21082.pdf"},
                    {"titel": "Rede B", "aktivitaetsart": "Rede", "pdf_url": "data:text/html,x"},
                ],
            }
        }
        positions = pulse_html.render_positions(item)
        self.assertIn('<a href="https://dserver.bundestag.de/btp/21/21082.pdf">Gesetz A</a>', positions)
        self.assertNotIn("javascript:", positions)
        self.assertIn("Gesetz B", positions)
        self.assertIn("Gesetz C", positions)
        self.assertEqual(positions.count("<a "), 1)
        activities = pulse_html.render_activities(item)
        self.assertIn('<a href="https://dserver.bundestag.de/btp/21/21082.pdf">Rede A</a>', activities)
        self.assertNotIn("data:", activities)
        self.assertIn("Rede B", activities)
        self.assertEqual(activities.count("<a "), 1)

    # Value: protects=a dossier cached before the parser checked the link host shows no Drucksache read off a news URL, and the build does not abort on it; fails_when=render_source_links or top_documents read xml_drucksachen without derive.xml_drucksachen, so 88/739016 shows as a Drucksache that persist never stored; why_new=TODOS "A Drucksache reference can be a URL fragment"; seam=none
    def test_a_drucksache_reference_with_a_foreign_host_is_dropped_instead_of_aborting(self) -> None:
        # Real case: 20/206's XML yields a "Drucksache" 88/739016 whose URL is a
        # syriahr.com article, and one such reference used to abort the build.
        item = {
            "xml_drucksachen": [
                {"dokumentnummer": "20/1", "url": "https://dserver.bundestag.de/btd/20/000/2000001.pdf"},
                {"dokumentnummer": "88/739016", "url": "https://www.syriahr.com/artikel/739016/"},
                {"dokumentnummer": "20/2", "url": "javascript:alert(1)"},
                {"dokumentnummer": "20/3"},
            ]
        }
        links = pulse_html.render_source_links(item)
        self.assertIn('<a class="doc-link" href="https://dserver.bundestag.de/btd/20/000/2000001.pdf">20/1</a>', links)
        self.assertIn('<span class="doc-link muted">20/3</span>', links)
        for text in ("88/739016", "syriahr", "20/2", "javascript:"):
            self.assertNotIn(text, links)
        self.assertEqual(links.count("<a "), 1)
        # A TOP whose only reference is such a fragment has no Drucksachen section.
        only_foreign = {"xml_drucksachen": [item["xml_drucksachen"][1]]}
        self.assertEqual(pulse_html.top_documents(only_foreign), [])
        self.assertEqual([label for _key, label, _href in pulse_html.top_documents(item)], ["20/1", "20/3"])

    def test_dev_details_pdf_source_links_only_to_http(self) -> None:
        def details(url: str) -> str:
            item = {"index": 1, "api": {"positions": [{"titel": "X", "source": {"pdf_url": url}}]}}
            return pulse_html.render_top_dev_details(item)
        self.assertIn('<a href="https://dserver.bundestag.de/btp/21/21082.pdf">PDF-Quelle</a>', details("https://dserver.bundestag.de/btp/21/21082.pdf"))
        unsafe = details("javascript:alert(1)")
        self.assertNotIn("javascript:", unsafe)
        self.assertIn("Keine direkte PDF-Verknüpfung", unsafe)

    def test_per_top_summary_offers_the_original_only_for_http_pdfs(self) -> None:
        item = SessionSummaryReceiptTests._item(1, [{"id": "C1", "rede_id": "r-1", "speaker": {"display_name": "P", "fraktion": "SPD"}}])
        stats = pulse_html.item_stats(item)
        with_pdf = pulse_html.render_llm_summary(item, stats, {"enabled": True}, {"pdf_url": "https://dserver.bundestag.de/pp.pdf"})
        self.assertIn('<a href="https://dserver.bundestag.de/pp.pdf">Originalprotokoll (PDF)</a>', with_pdf)
        without = pulse_html.render_llm_summary(item, stats, {"enabled": True}, {"pdf_url": "javascript:alert(1)"})
        self.assertNotIn("Originalprotokoll (PDF)", without)
        self.assertNotIn("javascript:", without)
        self.assertEqual(without, pulse_html.render_llm_summary(item, stats, {"enabled": True}, {}))


class AgendaTopicTests(unittest.TestCase):
    """agenda_topic() resolves an agenda item to a readable topic (plan D22)."""

    # The four shapes an agenda item can have. Real rows from the store built
    # 2026-09-19; the Haushaltsgesetz heading and its Vorgang title are the
    # same item.
    HAUSHALT_HEADING = (
        "1 a) Erste Beratung des von der Bundesregierung eingebrachten Entwurfs "
        "eines Gesetzes über die Feststellung des Bundeshaushaltsplans für das "
        "Haushaltsjahr 2027 (Haushaltsgesetz 2027 - HG 2027)"
    )

    def test_a_proceeding_title_wins_over_the_heading(self) -> None:
        self.assertEqual(
            pulse_html.agenda_topic("Haushaltsgesetz 2027", self.HAUSHALT_HEADING),
            "Haushaltsgesetz 2027",
        )

    def test_a_boilerplate_heading_loses_its_procedural_opener(self) -> None:
        self.assertEqual(
            pulse_html.agenda_topic(None, self.HAUSHALT_HEADING),
            "Gesetz über die Feststellung des Bundeshaushaltsplans für das "
            "Haushaltsjahr 2027 (Haushaltsgesetz 2027 - HG 2027)",
        )
        self.assertEqual(
            pulse_html.agenda_topic(
                "",
                "Beratung des Antrags der Abgeordneten Schahina Gambir, Dr. Ophelia Nick, "
                "weiterer Abgeordneter und der Fraktion BÜNDNIS 90/DIE GRÜNEN "
                "Ernährungssouveränität herstellen",
            ),
            "Ernährungssouveränität herstellen",
        )
        self.assertEqual(
            pulse_html.agenda_topic(
                None,
                "Aktuelle Stunde auf Verlangen der Fraktionen der CDU/CSU und SPD "
                "Ungarn nach der Wahl – Neue Chance für Europa",
            ),
            "Ungarn nach der Wahl – Neue Chance für Europa",
        )

    def test_a_plain_heading_is_returned_unchanged(self) -> None:
        self.assertEqual(pulse_html.agenda_topic(None, "Fragestunde"), "Fragestunde")
        self.assertEqual(
            pulse_html.agenda_topic(None, "  Befragung der\n Bundesregierung "),
            "Befragung der Bundesregierung",
        )

    def test_neither_a_title_nor_a_heading_yields_no_topic(self) -> None:
        self.assertIsNone(pulse_html.agenda_topic(None, None))
        self.assertIsNone(pulse_html.agenda_topic("", "   "))

    def test_the_gesetzentwurf_rule_restores_the_nominative(self) -> None:
        cases = {
            "Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines "
            "Infrastruktur-Zukunftsgesetzes": "Infrastruktur-Zukunftsgesetz",
            "14 a) – Zweite und dritte Beratung des von den Fraktionen SPD, "
            "BÜNDNIS 90/DIE GRÜNEN und FDP eingebrachten Entwurfs eines "
            "Steuerentlastungsgesetzes 2022": "Steuerentlastungsgesetz 2022",
            "a) – Zweite und dritte Beratung des von der Bundesregierung eingebrachten "
            "Entwurfs eines Dreizehnten Gesetzes zur Änderung des Zweiten Buches "
            "Sozialgesetzbuch": "Dreizehntes Gesetz zur Änderung des Zweiten Buches Sozialgesetzbuch",
        }
        for heading, expected in cases.items():
            with self.subTest(heading=heading[:40]):
                self.assertEqual(pulse_html.strip_heading_boilerplate(heading), expected)

    def test_committee_and_regierungserklaerung_openers_are_stripped(self) -> None:
        self.assertEqual(
            pulse_html.strip_heading_boilerplate(
                "Beratung der Beschlussempfehlung des Ausschusses für Wahlprüfung, Immunität "
                "und Geschäftsordnung (1. Ausschuss) Antrag auf Genehmigung zur Durchführung "
                "eines Strafverfahrens"
            ),
            "Antrag auf Genehmigung zur Durchführung eines Strafverfahrens",
        )
        self.assertEqual(
            pulse_html.strip_heading_boilerplate(
                "Abgabe einer Regierungserklärung durch den Bundeskanzler: Zur Lage in der Ukraine"
            ),
            "Zur Lage in der Ukraine",
        )

    def test_the_beschlussempfehlung_zu_dem_antrag_opener_is_stripped(self) -> None:
        # Distinct from the "(N. Ausschuss)" variant above: no parenthetical
        # committee marker, the opener instead runs through "... zu dem
        # Antrag der Fraktion X <Thema>".
        self.assertEqual(
            pulse_html.strip_heading_boilerplate(
                "Beratung der Beschlussempfehlung und des Berichts des Haushaltsausschusses "
                "zu dem Antrag der Fraktion der AfD Rente mit 63 sofort abschaffen"
            ),
            "Rente mit 63 sofort abschaffen",
        )

    def test_an_unrecognised_opener_leaves_the_heading_intact(self) -> None:
        heading = "hier: Einzelplan 30 Bundesministerium für Bildung und Forschung"
        self.assertEqual(pulse_html.strip_heading_boilerplate(heading), heading)
        self.assertEqual(pulse_html.strip_heading_boilerplate(""), "")

    def test_a_bundled_heading_keeps_the_first_sub_items_topic(self) -> None:
        # A joint agenda item files an Antrag under a) and a Gesetzentwurf
        # under b). The Gesetzentwurf rule's opener has no fixed starting
        # phrase, so matched against the whole heading it can skip past a)
        # entirely and surface b)'s topic instead, hiding a)'s.
        self.assertEqual(
            pulse_html.strip_heading_boilerplate(
                "a) Beratung des Antrags der Fraktion der AfD Rente mit 63 "
                "sofort abschaffen b) Erste Beratung des von der "
                "Bundesregierung eingebrachten Entwurfs eines Gesetzes zur "
                "Änderung des Rentenrechts"
            ),
            "Rente mit 63 sofort abschaffen",
        )

    # Value: protects="Meiste Reden" names an item by its subject; fails_when=the row of a Zusatzpunkt opens with "ZP 2 Beratung des Antrags …"
    #   and is cut before the subject, or names the law of the item after it; why_new=headings hold the opener of a Zusatzpunkt since 2026-12-31;
    #   seam=strip_heading_boilerplate
    def test_an_items_number_is_no_part_of_its_subject(self) -> None:
        for heading, expected in (
            # 18/179 ZP 2, 19/98 TOP 4, 20/30 TOP 4, 18/43 TOP VIII
            ("ZP 2 Beratung des Antrags der Fraktionen der CDU/CSU und SPD Versöhnung, Partnerschaft, Zusammenarbeit",
             "Versöhnung, Partnerschaft, Zusammenarbeit"),
            ("4. Beratung des Antrags der Abgeordneten Sandra Weeser, Nicola Beer und der Fraktion der FDP Energiepolitik europäisch denken",
             "Energiepolitik europäisch denken"),
            ("4. a) Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Änderung des Grundgesetzes (Artikel 87a) "
             "b) Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Errichtung eines Sondervermögens",
             "Gesetz zur Änderung des Grundgesetzes (Artikel 87a)"),
            ("VIII a) Beratung des von der Bundesregierung eingebrachten Entwurfs eines Achten Gesetzes zur Änderung des Weingesetzes",
             "Achtes Gesetz zur Änderung des Weingesetzes"),
            # 20/175 ZP 3, printed without its spaces
            ("ZP 3–Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Modernisierung des Postrechts "
             "ZP 4Beratung des Antrags der Fraktion der CDU/CSU Deutschlands Postmärkte der Zukunft", "Gesetz zur Modernisierung des Postrechts"),
            # A number that is not the item's stays. 18/243 TOP 35
            ("2. Untersuchungsausschuss", "2. Untersuchungsausschuss"),
            ("35 Beratung des Antrags der Fraktion DIE LINKE Ausstieg und Umstieg bei dem Bahnprojekt Stuttgart 21 Beratung des Antrags der Fraktion "
             "DIE LINKE Anderes", "Ausstieg und Umstieg bei dem Bahnprojekt Stuttgart 21"),
        ):
            with self.subTest(heading[:30]):
                self.assertEqual(pulse_html.strip_heading_boilerplate(heading), expected)

    def test_rare_openers_are_no_part_of_the_subject(self) -> None:
        for place, heading, expected in (
            ("18/23 TOP 20", "Beratung der Beschlussempfehlungen und Berichte des Ausschusses für Wirtschaft und Energie (9. Ausschuss) "
             "– zu dem Antrag der Fraktion der SPD Gründungsstandort Deutschland stärken", "Gründungsstandort Deutschland stärken"),
            ("18/63 TOP 5", "5 a) – Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfseines Gesetzes zur Umsetzung der "
             "Richtlinie 2014/59/EU", "Gesetz zur Umsetzung der Richtlinie 2014/59/EU"),
            ("18/121 TOP 1", "ZP 1 Weitere Überweisung im vereinfachten Verfahren Erste Beratung des von der Bundesregierung eingebrachten Entwurfs "
             "eines Gesetzes zu dem Luftverkehrsabkommen", "Gesetz zu dem Luftverkehrsabkommen"),
            ("19/153 ZP 19", "ZP 19 – Erste sowie zweite und dritte Beratung des von den Fraktionen der CDU/CSU und SPD eingebrachten Entwurfs eines "
             "Gesetzes zur Verbesserung des Kurzarbeitergeldes", "Gesetz zur Verbesserung des Kurzarbeitergeldes"),
            ("19/236 TOP 26", "Beschlussempfehlung und Bericht des Ausschusses für Wahlprüfung, Immunität und Geschäftsordnung Änderung der "
             "Geschäftsordnung des Deutschen Bundestages", "Änderung der Geschäftsordnung des Deutschen Bundestages"),
            ("20/152 ZP 2", "ZP 2 Beratung der Beschlussempfehlung und des Berichts des Ältestenrates Anerkennung und Rechtsstellung der Gruppe BSW",
             "Anerkennung und Rechtsstellung der Gruppe BSW"),
            ("20/210 ZP 8", "ZP 8 Beratung des Antrags der Abgeordneten Carmen Wegge, Stefan Seidler und weiterer Abgeordneter Antrag auf Entscheidung "
             "des Deutschen Bundestages", "Antrag auf Entscheidung des Deutschen Bundestages"),
            ("20/60 TOP 11", "11 Wahlvorschläge der Fraktionen SPD, CDU/CSU und AfD Wahl der Mitglieder des Kuratoriums",
             "Wahl der Mitglieder des Kuratoriums"),
            ("21/53 TOP 10", "10 Wahlvorschläge der Fraktionen der CDU/CSU, AfD und SPD sowie der Fraktion BÜNDNIS 90/DIE GRÜNEN Wahl der Mitglieder "
             "des Verwaltungsrates", "Wahl der Mitglieder des Verwaltungsrates"),
            ("21/50 TOP 11", "11 Wahlvorschläge der Fraktionen der CDU/CSU, AfD und SPD, der Fraktion BÜNDNIS 90/DIE GRÜNEN und der Fraktion Die "
             "Linke Wahl der Mitglieder des Kuratoriums", "Wahl der Mitglieder des Kuratoriums"),
            ("20/185 ZP 7", "ZP 7 Wahlvorschlag der Fraktion der AfD Wahl eines Stellvertreters der Präsidentin",
             "Wahl eines Stellvertreters der Präsidentin"),
            ("20/210 ZP 8, had a Fraktion tabled it too", "Beratung des Antrags der Abgeordneten Carmen Wegge und weiterer Abgeordneter und der "
             "Fraktion der SPD Mehr Zeit", "Mehr Zeit"),
        ):
            with self.subTest(place):
                self.assertEqual(pulse_html.strip_heading_boilerplate(heading), expected)

    def test_a_further_item_ends_the_subject_before_its_number(self) -> None:
        antrag = "Beratung des Antrags der Fraktion der FDP "
        for place, heading, expected in (
            ("19/177 ZP 22", f"ZP 22 {antrag}Nord Stream 2 stoppen 7 f) {antrag}Anderes", "Nord Stream 2 stoppen"),
            ("19/107 TOP 18", f"ZP 11 {antrag}Nein zum Krieg gegen den Iran 18. a) {antrag}Anderes", "Nein zum Krieg gegen den Iran"),
            ("19/14 TOP 19", f"19 {antrag}Konsulargesetz ZP 2 a) {antrag}Anderes", "Konsulargesetz"),
            ("20/178 TOP 32", f"32 a) {antrag}IT-Staatsvertrag b)Beratung des Antrags der Fraktion der SPD Anderes", "IT-Staatsvertrag"),
            # The number ends the title: 19/17 TOP 18, 19/189 TOP 36, 20/169 TOP 31, 19/175 TOP 4
            ("19/17 TOP 18", f"18 b) {antrag}Umstieg bei dem Bahnprojekt Stuttgart 21 c) {antrag}Anderes", "Umstieg bei dem Bahnprojekt Stuttgart 21"),
            ("20/194 TOP 32", f"32 l) {antrag}Rechnung für das Haushaltsjahr 2023 – Einzelplan 20 – {antrag}Anderes",
             "Rechnung für das Haushaltsjahr 2023 – Einzelplan 20"),
            ("19/189 TOP 36", f"36 g) {antrag}Wahlrecht ab 16 h) {antrag}Anderes", "Wahlrecht ab 16"),
            ("20/169 TOP 31", f"31 e) {antrag}Bundeskanzler in § 97 Absatz 1 Satz 2 f) {antrag}Anderes", "Bundeskanzler in § 97 Absatz 1 Satz 2"),
            ("19/175 TOP 4", f"4 b) {antrag}Nuklearenergie der Generation IV c) {antrag}Anderes", "Nuklearenergie der Generation IV"),
        ):
            with self.subTest(place):
                self.assertEqual(pulse_html.strip_heading_boilerplate(heading), expected)

    def test_the_procedure_ends_before_a_fused_article(self) -> None:
        # 18/63 TOP 5
        heading = "5 a) – Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfseines Gesetzes zur Umsetzung der Richtlinie"
        self.assertEqual(pulse_html.split_heading(heading).procedure, "Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs")

    def test_each_wahlvorschlag_is_an_item_of_its_own(self) -> None:
        # 19/156 TOP 11, 20/44 TOP 11
        for heading, subject, procedure in (
            ("11 Wahlvorschläge der Fraktionen der CDU/CSU und SPD Wahl vom Deutschen Bundestag zu benennender Mitglieder des Deutschen Ethikrats "
             "Wahlvorschlag der Fraktion der FDP Wahl eines vom Deutschen Bundestag zu benennenden Mitglieds",
             "Wahl vom Deutschen Bundestag zu benennender Mitglieder des Deutschen Ethikrats", "Wahlvorschläge der Fraktionen der CDU/CSU und SPD"),
            ("11 Wahlvorschlag der Fraktion der AfD Wahl eines Stellvertreters der Präsidentin (2. Wahlgang) 12 Wahlvorschlag der Fraktion der AfD "
             "Wahl eines Mitglieds", "Wahl eines Stellvertreters der Präsidentin (2. Wahlgang)", "Wahlvorschlag der Fraktion der AfD"),
        ):
            with self.subTest(subject):
                self.assertEqual(pulse_html.strip_heading_boilerplate(heading), subject)
                self.assertEqual(pulse_html.split_heading(heading), pulse_html.HeadingParts(subject, procedure, True))

    def test_the_law_of_the_next_zusatzpunkt_is_not_this_items_subject(self) -> None:
        # 19/163 ZP 9: an Antrag, then a Gesetzentwurf under its own number.
        self.assertEqual(
            pulse_html.strip_heading_boilerplate(
                "ZP 9 Beratung des Antrags der Abgeordneten Stephan Thomae, Benjamin Strasser und der Fraktion der FDP "
                "Reform der Nachrichtendienste ZP 10 Erste Beratung des von den Abgeordneten Stephan Thomae und der Fraktion der FDP "
                "eingebrachten Entwurfs eines Gesetzes zur Stärkung der parlamentarischen Kontrolle der Nachrichtendienste"
            ),
            "Reform der Nachrichtendienste",
        )

    # Value: protects=a title is not cut at a letter inside brackets; fails_when="(Artikel 91 b)" is read as the start of sub-item b), so
    #   18/58 names an article that does not exist, or a sub-item after "§ 45" is no longer found; why_new=18/58 and 21/96; seam=none
    def test_a_letter_inside_brackets_starts_no_sub_item(self) -> None:
        opener = "a) Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines "
        for heading, expected in (
            ("… Gesetzes zur Änderung des Grundgesetzes (Artikel 91 b) b) Beratung des Antrags der Fraktion DIE LINKE Anderes",
             "… Gesetzes zur Änderung des Grundgesetzes (Artikel 91 b)"),
            ("Gesetzes zur Neufassung des § 45 b) Beratung des Antrags der Fraktion der SPD Anderes", "Gesetz zur Neufassung des § 45"),
            ("Gesetzes zur Reform (Reformgesetz) b) Beratung des Antrags der Fraktion der SPD Anderes", "Gesetz zur Reform (Reformgesetz)"),
        ):
            with self.subTest(heading):
                self.assertEqual(pulse_html.strip_heading_boilerplate(opener + heading), expected)


class SplitHeadingTests(unittest.TestCase):
    """split_heading() parts what an agenda item is about from the procedure it is on for."""

    # Value: protects=a list shows the subject and still says who tabled it; fails_when=an Antrag's own words stand without its Fraktion, or
    #   the subject opens with fifteen names; why_new=the lists show both parts; seam=split_heading
    def test_the_subject_and_the_procedure_come_apart(self) -> None:
        for heading, subject, procedure in (
            ("12. Beratung des Antrags der Abgeordneten Dr. Petra Sitte, Anke Domscheit-Berg, weiterer Abgeordneter und der Fraktion DIE LINKE "
             "Uploadfilter verhindern",
             "Uploadfilter verhindern", "Beratung des Antrags der Fraktion DIE LINKE"),
            ("ZP 6 Beratung des Antrags der Abgeordneten Christian Görke, Ina Latendorf, weiterer Abgeordneter und der Gruppe Die Linke "
             "Schuldenbremse reformieren",
             "Schuldenbremse reformieren", "Beratung des Antrags der Gruppe Die Linke"),
            ("Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines Zweiten Gesetzes zur Änderung des Vereinsgesetzes",
             "Zweites Gesetz zur Änderung des Vereinsgesetzes", "Erste Beratung des von der Bundesregierung eingebrachten Entwurfs"),
            ("Beratung der Beschlussempfehlung und des Berichts des Haushaltsausschusses (8. Ausschuss) zu dem Antrag der Fraktion der AfD "
             "Rente mit 63 sofort abschaffen",
             "Rente mit 63 sofort abschaffen", "Beratung der Beschlussempfehlung zu dem Antrag der Fraktion der AfD"),
            ("ZP 8 – Erste Beratung des von den Abgeordneten Katja Keul, Luise Amtsberg, weiteren Abgeordneten und der Fraktion "
             "BÜNDNIS 90/DIE GRÜNEN eingebrachten Entwurfs eines Gesetzes zur Reform des Prozessrechts",
             "Gesetz zur Reform des Prozessrechts", "Erste Beratung des von der Fraktion BÜNDNIS 90/DIE GRÜNEN eingebrachten Entwurfs"),
            ("Beratung der Beschlussempfehlung und des Berichts des Verteidigungsausschusses (12. Ausschuss) zu der Unterrichtung durch den "
             "Wehrbeauftragten Jahresbericht 2015 (57. Bericht)",
             "Jahresbericht 2015 (57. Bericht)", "Beratung der Beschlussempfehlung zu der Unterrichtung durch den Wehrbeauftragten"),
            ("Beratung des Antrags der Abgeordneten Ute Muster, Eva Beispiel, weiterer Abgeordneter und der Fraktion der CDU/CSU sowie der "
             "Abgeordneten Karl Muster, weiterer Abgeordneter und der Fraktion der SPD Musik fördern",
             "Musik fördern", "Beratung des Antrags der Fraktion der CDU/CSU sowie der Fraktion der SPD"),
            ("Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines … Gesetzes zur Änderung des Strafgesetzbuches",
             "Gesetz zur Änderung des Strafgesetzbuches", "Erste Beratung des von der Bundesregierung eingebrachten Entwurfs"),
            ("Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines Haushaltsbegleitgesetzes 2027 "
             "Beschlussempfehlung und Bericht des Haushaltsausschusses (8. Ausschuss)",
             "Haushaltsbegleitgesetz 2027", "Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs"),
            ("Beratung des Antrags der Fraktion der AfD Solarstrom Zweite Beschlussempfehlung und Zweiter Bericht des Ausschusses für "
             "Klimaschutz und Energie (25. Ausschuss)",
             "Solarstrom", "Beratung des Antrags der Fraktion der AfD"),
            ("Aktuelle Stunde auf Verlangen der Fraktionen der CDU/ CSU und SPD: Zur Lage am Arbeitsmarkt",
             "Zur Lage am Arbeitsmarkt", "Aktuelle Stunde auf Verlangen der Fraktionen der CDU/ CSU und SPD"),
            ("Beratung der Antwort der Bundesregierung auf die Große Anfrage der Abgeordneten Enrico Muster, Eva Beispiel, weiterer Abgeordneter "
             "und der Fraktion der AfD Folgen der Transformation",
             "Folgen der Transformation", "Beratung der Antwort der Bundesregierung auf die Große Anfrage der Fraktion der AfD"),
            # The source also writes the two readings out (20/109).
            ("Zweite Beratung und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Reform des Wahlrechts",
             "Gesetz zur Reform des Wahlrechts", "Zweite Beratung und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs"),
            # The Haushaltsausschuss reports on the cost of the same bill: no further item (18/100).
            ("Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines Kleinanlegerschutzgesetzes Beschlussempfehlung und "
             "Bericht des Finanzausschusses (7. Ausschuss) – Bericht des Haushaltsausschusses (8. Ausschuss) gemäß § 96 der Geschäftsordnung",
             "Kleinanlegerschutzgesetz", "Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs"),
        ):
            with self.subTest(heading[:50]):
                self.assertEqual(pulse_html.split_heading(heading), (subject, procedure, False))

    # Value: protects=a title does not run on into the report or the next item; fails_when=a committee's report or a second Antrag reads as
    #   part of the subject, or is dropped without a word; why_new=8.262 Reden carry such a tail; seam=split_heading
    def test_the_report_goes_and_further_items_are_marked(self) -> None:
        for heading, subject, bundled in (
            ("Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Beschleunigung des Wohnungsbaus "
             "Beschlussempfehlung und Bericht des Ausschusses für Wohnen, Stadtentwicklung und Kommunen (24. Ausschuss)",
             "Gesetz zur Beschleunigung des Wohnungsbaus", False),
            ("a) Beratung des Antrags der Fraktion der AfD Rente mit 63 sofort abschaffen b) Erste Beratung des von der Bundesregierung "
             "eingebrachten Entwurfs eines Gesetzes zur Änderung des Rentenrechts",
             "Rente mit 63 sofort abschaffen", True),
            ("Beratung des Antrags der Fraktion der AfD Vorsorge schützen Beratung der Beschlussempfehlung und des Berichts des "
             "Finanzausschusses (7. Ausschuss) zu dem Antrag der Fraktion der FDP Haftpflicht einführen",
             "Vorsorge schützen", True),
            ("Beratung der Beschlussempfehlung und des Berichts des Ausschusses für Kultur und Medien (22. Ausschuss) zu dem Antrag der "
             "Fraktionen der CDU/CSU und SPD Koloniales Erbe aufarbeiten – zu dem Antrag der Fraktion der FDP Sammlungsgut aufarbeiten",
             "Koloniales Erbe aufarbeiten", True),
            # A dash can stand before the first Antrag too (20/160).
            ("Beratung der Beschlussempfehlung und des Berichts des Ausschusses für Bildung, Forschung und Technikfolgenabschätzung "
             "(18. Ausschuss) – zu dem Antrag der Fraktion der CDU/CSU Hochschulen öffnen – zu dem Antrag der Fraktion der AfD Hochschulen schützen",
             "Hochschulen öffnen", True),
        ):
            with self.subTest(heading[:50]):
                parts = pulse_html.split_heading(heading)
                self.assertEqual((parts.subject, parts.bundled), (subject, bundled))

    # Value: protects=what no rule knows stays as printed; fails_when=a number that is part of the subject is cut, or a heading that is
    #   only a report loses its text; why_new="20 Jahre EU-Osterweiterung" begins like an item number; seam=split_heading
    def test_what_no_rule_knows_stays_as_printed(self) -> None:
        for heading, subject in (
            ("70 Jahre Volksaufstand vom 17. Juni 1953", "70 Jahre Volksaufstand vom 17. Juni 1953"),
            ("9. November – Ein deutscher Tag", "9. November – Ein deutscher Tag"),
            ("Beschlussempfehlung und Bericht des Ausschusses für Recht und Verbraucherschutz (6. Ausschuss)",
             "Beschlussempfehlung und Bericht des Ausschusses für Recht und Verbraucherschutz (6. Ausschuss)"),
            ("hier: Einzelplan 30 Bundesministerium für Forschung", "Einzelplan 30 Bundesministerium für Forschung"),
            ("Befragung der\n Bundesregierung", "Befragung der Bundesregierung"),
            (None, ""),
        ):
            with self.subTest(heading):
                self.assertEqual(pulse_html.split_heading(heading), (subject, "", False))


class PartyColorTests(unittest.TestCase):
    # Value (plan 2.8): protects=every Zusammenschluss of WP 18-21 gets its own colour
    # instead of the grey fallback; fails_when=FDP or a Gruppe falls back to grey;
    # seam=PARTY_COLORS (renderer data).
    def test_every_zusammenschluss_of_wp18_to_21_has_its_own_colour(self) -> None:
        fallback = "#6b7280"
        names = ("CDU/CSU", "SPD", "AfD", "BÜNDNIS 90/DIE GRÜNEN", "Die Linke", "FDP", "Gruppe Die Linke",
                 "Gruppe BSW", "fraktionslos")
        colours = [pulse_html.PARTY_COLORS.get(name, fallback) for name in names]
        self.assertNotIn(fallback, colours)
        self.assertEqual(len(set(colours)), len(colours))


if __name__ == "__main__":
    unittest.main()
