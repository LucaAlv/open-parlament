"""bundestag.html, impressum.html, datenschutz.html and sources.html on the shared layer
(docs/plans/render-layer-and-order.md, steps 4 and 9). What the legal pages say is
tested in tests/test_demo_site.py."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
from _page import Element, Page
from test_demo_site import COMPLETE_OPERATOR

import build_demo_site as demo
import render_html
from render.pages import datenschutz, quellen
from render.shell import Sitting

#: File, heading, and the name the footer marks it by.
PAGES = (
    ("bundestag.html", "So arbeitet der Bundestag"),
    ("impressum.html", "Impressum"),
    ("datenschutz.html", "Datenschutz"),
    ("sources.html", "Quellen und Methode"),
)


class TextPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.site = Path(tmp.name) / "site"
        demo.build_demo(cls.site, operator=COMPLETE_OPERATOR)
        cls.markup = {name: (cls.site / name).read_text(encoding="utf-8") for name, _ in PAGES}
        cls.pages = {name: Page(markup) for name, markup in cls.markup.items()}

    # Value: protects=the text pages use the shared stylesheet and script at depth 0 and mark themselves in the footer, the only place that links them; fails_when=an inline style or a script of the old shell comes back beside site.css, or the reader cannot see which page this is; why_new=step 4 of the render plan, the first pages at depth 0; seam=build_demo with an operator
    def test_the_pages_use_the_shared_layer_and_mark_themselves_in_the_footer(self) -> None:
        for name, heading in PAGES:
            with self.subTest(name):
                page = self.pages[name]
                self.assertEqual(page.select("style") + page.select("[style]"), [])
                (stylesheet,) = page.select('link[rel="stylesheet"]')
                self.assertRegex(stylesheet.attrs["href"], r"^assets/site\.[0-9a-f]{12}\.css$")
                (script,) = page.select("script[src]")
                self.assertRegex(script.attrs["src"], r"^assets/site\.[0-9a-f]{12}\.js$")
                self.assertEqual([title.text() for title in page.select("h1")], [heading])
                self.assertEqual(page.select("title")[0].text(), f"open-parlament · {heading}")
                self.assertEqual([link.text() for link in page.select('a[aria-current="page"]')], [heading])
                self.assertEqual([link.text() for link in page.select("footer")[0].select('a[aria-current="page"]')], [heading])

    # Value: protects=every link from a text page to this site leads to a page of the built site and to a place on it; fails_when=a page or an id one of them links is renamed; why_new=TODOS "No test follows the links from the text pages to other pages"; seam=build_demo; no_claim=links to other sites
    def test_every_link_within_the_site_leads_to_a_file_and_an_id(self) -> None:
        ids: dict[str, list[str]] = {}
        followed = 0
        for name, _ in PAGES:
            for link in self.pages[name].select("main")[0].links():
                target = urlsplit(link)
                if target.scheme:
                    continue
                with self.subTest(name, link=link):
                    path = target.path or name
                    self.assertTrue((self.site / path).is_file(), f"no file {path}")
                    if target.fragment:
                        if path not in ids:
                            ids[path] = Page((self.site / path).read_text(encoding="utf-8")).data("id")
                        self.assertIn(target.fragment, ids[path])
                followed += 1
        self.assertGreater(followed, 12)

    # Value: protects=every section of the explainer names its legal basis with a working GG or GOBT link, the contents list leads to each section in page order, and the page links back to the glossary; fails_when=a section is added without a citation or a contents entry, an anchor that sources.html or a vote links is renamed, or a citation link points outside the allowlisted law sources; why_new=bundestag.html is the first prose page that states rules rather than data (TODOS "So arbeitet der Bundestag"); seam=build_demo
    def test_every_section_of_the_explainer_is_listed_and_cites_its_legal_basis(self) -> None:
        page = self.pages["bundestag.html"]
        sections = page.select("section")
        self.assertEqual([section.attrs["id"] for section in sections], ["vorlagen", "sitzungen", "abstimmen", "mandat", "gesetzgebung"])
        (listed,) = page.select('[data-component="contents"]')
        self.assertEqual(
            [(link.attrs["href"], link.text()) for link in listed.select("a")],
            [(f"#{section.attrs['id']}", section.select("h2")[0].text()) for section in sections],
        )
        for section in sections:
            with self.subTest(section=section.attrs["id"]):
                (basis,) = section.select('[data-component="legal-basis"]')
                self.assertRegex(basis.text(), r"^Rechtsgrundlage: .+")
                self.assertTrue(basis.links())
                for href in basis.links():
                    self.assertRegex(href, r"^https://www\.(gesetze-im-internet\.de/gg/art_\d+\.html|bundestag\.de/parlament/aufgaben/rechtsgrundlagen/go_btg)$")
        self.assertIn("bis zum Beginn der Sitzung", page.text())  # § 52 GOBT, as worded
        self.assertIn(f"sources.html#{render_html.VORGANGSTYP_GLOSSARY_ANCHOR}", page.links())

    # Value: protects=the explainer says which wording of the laws it follows, below the text; fails_when=the footer loses the two sources or the date they were read; why_new=the note moved from a footer of its own into the shell's; seam=build_demo
    def test_the_explainer_says_when_its_laws_were_read(self) -> None:
        self.assertIn(
            "Grundgesetz nach gesetze-im-internet.de, Geschäftsordnung nach bundestag.de, beide abgerufen am 30.10.2026.",
            self.pages["bundestag.html"].select("footer")[0].text(),
        )

    # Value: protects=the product's name never breaks at its hyphen in running text (DESIGN.md Header); fails_when=a sentence prints it as plain text; why_new=the explainer is the first page on the shared layer that names the product in a sentence; seam=build_demo; no_claim=the line break itself, tests/text_pages_browser_check.js
    def test_the_product_name_in_a_sentence_is_kept_on_one_line(self) -> None:
        main = self.pages["bundestag.html"].select("main")[0]
        named = [span.text() for span in main.select("span.product")]
        self.assertEqual(named, ["open-parlament"] * main.text().count("open-parlament"))
        self.assertEqual(len(named), 2)

    # Value: protects=the two settings the site stores are a list of their own under the sentence that introduces them; fails_when=the markup drops back to running text; why_new=no other page on the shared layer has a list among its paragraphs; seam=build_demo; no_claim=the wording, tests/test_demo_site.py
    def test_the_stored_settings_are_a_list(self) -> None:
        (listed,) = self.pages["datenschutz.html"].select("main")[0].select("ul")
        self.assertEqual([len(item.select("code")) for item in listed.select("li")], [1] * len(datenschutz.STORAGE_KEYS))


def _manifest(generated_at: str = "2026-12-30T20:32:52Z", **domains: dict[str, str]) -> dict:
    """``data/features.json`` as far as the page reads it."""
    return {"generated_at": generated_at, "domains": domains}


class SourcesPageTests(unittest.TestCase):
    """What sources.html says of its sources and how fresh they are."""

    @staticmethod
    def _datenstand(manifest: dict | None) -> Element:
        (section,) = Page(quellen.page(publication_manifest=manifest)).select('[id="datenstand"]')
        return section

    # Value: protects=other pages' links to a section, a rule or a term of this page, and a contents list that names each section in page order; fails_when=an id is renamed or given twice, or a section is added without an entry; why_new=the terms moved from list items to subsections; seam=quellen.page
    def test_every_place_other_pages_link_keeps_its_id(self) -> None:
        main = Page(quellen.page()).select("main")[0]
        sections = [section for section in main.select("section") if section.select("h2")]
        self.assertEqual(
            [section.attrs["id"] for section in sections],
            ["datenstand", "quellen", "methode", "lizenz", "vorgangstypen", "parlamentarische-begriffe", "nicht-genutzt"])
        (listed,) = main.select('[data-component="contents"]')
        self.assertEqual(
            [(link.attrs["href"], link.text()) for link in listed.select("a")],
            [(f"#{section.attrs['id']}", section.select("h2")[0].text()) for section in sections])
        titled = {part.attrs["id"]: part.select("h3")[0].text() for part in main.select('[data-component="subsection"]') if "id" in part.attrs}
        self.assertEqual(titled, {
            "ki-zusammenfassungen": "KI-Zusammenfassungen",
            **{render_html.vorgangstyp_anchor(kind): kind for kind in render_html.VORGANGSTYP_GLOSSARY},
            **{f"parlament-{entry['slug']}": term for term, entry in render_html.PARLIAMENTARY_GLOSSARY.items()},
        })
        ids = Page(quellen.page()).data("id")
        self.assertEqual(len(ids), len(set(ids)))

    # Value: protects=the rule on the SQLite file stands only in a build that has something to link, and says whether the file is out yet; fails_when=it is printed without a link, or promises a file this build lacks; why_new=ported with the page; seam=quellen.page
    def test_the_sqlite_rule_follows_what_the_build_offers(self) -> None:
        def rule(**links: str) -> list[tuple[str, list[str]]]:
            return [(part.text(), part.links()) for part in Page(quellen.page(**links)).select('[data-component="subsection"]') if "SQLite-Graph" in part.text()]

        self.assertEqual(rule(), [])
        ((text, links),) = rule(database_page_href="database.html")
        self.assertIn("erscheinen als SQLite-Datei mit der ersten Datenveröffentlichung; Daten.", text)
        self.assertEqual(links, ["database.html"])
        ((text, links),) = rule(database_page_href="database.html", database_href="https://downloads.example.org/x.sqlite")
        self.assertIn("werden als SQLite-Datei veröffentlicht; Daten · SQLite herunterladen.", text)
        self.assertEqual(links, ["database.html", "https://downloads.example.org/x.sqlite"])

    # Value: protects=the Datenstand says when the page was made and when each source was fetched, in Berlin time, winter and summer; fails_when=a raw ISO time is printed, the oldest of many fetches reads as the only one, or the roster's single fetch reads as the oldest; why_new=the page printed 2026-12-17T21:45:42Z; seam=quellen.page
    def test_the_datenstand_gives_german_times_and_keeps_the_exact_one(self) -> None:
        section = self._datenstand(_manifest(
            votes={"presentation_state": "ready", "acquired_at": "2026-12-17T21:45:42Z"},
            roster={"presentation_state": "ready", "acquired_at": "2026-07-01T10:00:00Z", "source_updated_at": "2026-06-30T22:30:00Z"},
        ))
        text = section.text()
        self.assertIn("Erzeugt: 30.12.2026, 21:32 MEZ. Optionale Quellen werden getrennt ausgewiesen", text)
        self.assertIn("Abstimmungen Verfügbar Quelle: Bundestag Ältester Abruf: 17.12.2026, 22:45 MEZ · Kein Quellstand von der Quelle angegeben", text)
        self.assertIn("Abgeordnetenkader Verfügbar Quelle: Bundestag DIP Abgerufen: 01.07.2026, 12:00 MESZ · Quellstand: 01.07.2026, 00:30 MESZ", text)
        self.assertEqual(
            section.data("datetime"), ["2026-12-30T20:32:52Z", "2026-12-17T21:45:42Z", "2026-07-01T10:00:00Z", "2026-06-30T22:30:00Z"])
        self.assertEqual(section.links(), [])

    # Value: protects=a source fetched Sitzung by Sitzung gives its oldest fetch as the oldest, and the roster its only one; fails_when=one of the three loses the word "Ältester"; why_new=only votes and roster were read; seam=quellen.page
    def test_each_source_names_the_kind_of_fetch_it_gives(self) -> None:
        fetched = {"presentation_state": "ready", "acquired_at": "2026-12-17T21:45:42Z"}
        rows = self._datenstand(_manifest(**{key: fetched for key in ("votes", "profiles", "roster", "summaries")})).text()
        self.assertEqual(rows.count("Ältester Abruf: 17.12.2026, 22:45 MEZ"), 3)
        self.assertIn("Quelle: Bundestag DIP Abgerufen: 17.12.2026, 22:45 MEZ", rows)

    # Value: protects=every state is a word, and the last attempt stands only where the data may be incomplete; fails_when=a state prints its code, an unknown one prints nothing, or a complete source shows a failed attempt; why_new=the coloured pills go, so the word carries the state alone; seam=quellen.page
    def test_each_state_is_a_word_and_only_a_gap_names_the_last_attempt(self) -> None:
        for state, word, attempted in (
            ("ready", "Verfügbar", False), ("domain_empty", "Keine passenden Daten", False), ("partial", "Teilweise verfügbar", True),
            ("unavailable", "Nicht verfügbar", True), ("omitted", "Nicht veröffentlicht", False), ("unheard-of", "Nicht verfügbar", False),
        ):
            with self.subTest(state):
                text = self._datenstand(_manifest(profiles={"presentation_state": state, "attempted_at": "2026-12-18T08:00:00Z"})).text()
                self.assertIn(f"Profilverknüpfungen {word} Quelle: abgeordnetenwatch.de", text)
                self.assertEqual("Letzter Versuch: 18.12.2026, 09:00 MEZ" in text, attempted)

    # Value: protects=a build without a manifest says each source is unavailable and claims no time; fails_when=an empty <time> or "Erzeugt: ." is printed; why_new=the old page printed both; seam=quellen.page
    def test_without_a_manifest_no_time_is_printed(self) -> None:
        for manifest in (None, {}):
            section = self._datenstand(manifest)
            self.assertEqual(section.select("time"), [])
            self.assertNotIn("Erzeugt", section.text())
            self.assertIn("Optionale Quellen werden getrennt ausgewiesen", section.text())
            self.assertEqual(section.text().count("Nicht verfügbar"), 4)

    # Value: protects=the page names the leading source and the MdB-Stammdaten among its sources; fails_when=either drops out, or abgeordnetenwatch.de is called a primary source again; why_new=the page uses the Stammdaten and named them only under the licence; seam=quellen.page
    def test_the_sources_name_the_leading_protocol_and_the_stammdaten(self) -> None:
        page = Page(quellen.page())
        self.assertIn("Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung.", page.text())
        # A store without the Stammdaten is a supported build, so the entry may not promise what they give.
        self.assertIn("Enthält der Datenstand die MdB-Stammdaten des Bundestages, stammen daraus die Mandate und Zugehörigkeiten der Abgeordneten, ihr Wahlkreis und ihre Landesliste, Geburtsjahr, Geschlecht und Beruf.", page.text())
        self.assertIn("MdB-Stammdaten beim Bundestag", [link.text() for link in page.select('a[href="https://www.bundestag.de/services/opendata"]')])
        self.assertNotIn("Primärquellen", page.select("main")[0].text())
        self.assertIn("Quellenlinks führen zu Bundestag, DIP und abgeordnetenwatch.de.", page.select("footer")[0].text())

    # Value: protects=the page says which Sitzung it reaches, not that it was made then; fails_when="Zuletzt erzeugt" returns or a build without a store names a Sitzung; why_new=the box gave the newest Sitzung as the time of the build; seam=quellen.page
    def test_the_stand_line_names_the_newest_sitzung(self) -> None:
        for newest, expected in ((Sitting("21/116", "2026-12-11"), "lokaler Build · neueste Sitzung 21/116 vom 11.12.2026"), (None, "lokaler Build")):
            page = Page(quellen.page(newest=newest))
            self.assertEqual([line.text() for line in page.select('[data-component="stand"]')], [expected])
            self.assertNotIn("Zuletzt erzeugt", page.text())

    # Value: protects=the licence section says that the data are changed and what the DIP terms forbid, and names the Daten page only in a build that offers the file; fails_when=the paragraph on the changes is dropped, or a build without a database points to a link that is not there; why_new=landing review, no test noticed either edit; seam=quellen.page; no_claim=the wording of the layers
    def test_the_licence_section_names_the_changes_and_links_daten_only_with_a_database(self) -> None:
        for database, linked in ((None, []), ("https://downloads.example.org/x.sqlite", ["database.html"])):
            with self.subTest(database=database):
                (section,) = Page(quellen.page(database_href=database, database_page_href="database.html")).select('[id="lizenz"]')
                self.assertIn("Die Daten sind aufbereitet und verändert", section.text())
                self.assertIn("nicht in einem entstellenden Zusammenhang", section.text())
                self.assertIn("LICENSE-DATA.md liegt jedem Export bei", section.text())
                self.assertEqual([link for link in section.links() if link == "database.html"], linked)

    # Value: protects=each source leads to its own address; fails_when=an address is swapped with another or lost; why_new=landing review, no test noticed another address; seam=quellen.page; no_claim=what the address shows
    def test_each_source_links_its_own_address(self) -> None:
        (section,) = Page(quellen.page()).select('[id="quellen"]')
        self.assertEqual({part.select("h3")[0].text(): part.links() for part in section.select('[data-component="subsection"]')}, {
            "Bundestag Plenarprotokoll XML": ["https://search.dip.bundestag.de/api/v1/plenarprotokoll"],
            "DIP-API-Datensätze": ["https://search.dip.bundestag.de/api/v1"],
            "Drucksachen und PDFs": ["https://dip.bundestag.de"],
            "Namentliche Abstimmungen": ["https://www.bundestag.de/parlament/plenum/abstimmung"],
            "abgeordnetenwatch.de": ["https://www.abgeordnetenwatch.de/api"],
            "MdB-Stammdaten": ["https://www.bundestag.de/services/opendata"],
        })

    # Value: protects=the page says that a checked link proves neither correctness nor balance of an AI summary, and which kinds of source it leaves out; fails_when=either statement is cut; why_new=landing review, no test noticed either edit; seam=quellen.page
    def test_the_page_keeps_its_limits_on_summaries_and_sources(self) -> None:
        page = Page(quellen.page())
        (rule,), (unused,) = page.select('[id="ki-zusammenfassungen"]'), page.select('[id="nicht-genutzt"]')
        self.assertIn("Diese Linkprüfung beweist weder sachliche Richtigkeit noch Ausgewogenheit oder Vollständigkeit.", rule.text())
        self.assertIn("keine Nachrichtenartikel, Umfrage-Aggregatoren, Wahlkampfmaterialien, Social-Media-Posts oder redaktionellen Kommentare", unused.text())

    # Value: protects=what closes a glossary stands above its terms, where it cannot read as part of the last one; fails_when=the sentence moves back below; why_new=DESIGN.md Subsections; seam=quellen.page
    def test_the_remark_on_a_glossary_stands_above_its_terms(self) -> None:
        page = Page(quellen.page())
        for anchor, remark, first in (
            ("vorgangstypen", "Wer welche Vorlagen einbringen kann", next(iter(render_html.VORGANGSTYP_GLOSSARY.values()))["lang"]),
            ("parlamentarische-begriffe", "Wie der Bundestag Vorlagen berät", next(iter(render_html.PARLIAMENTARY_GLOSSARY.values()))["lang"]),
        ):
            (section,) = page.select(f'[id="{anchor}"]')
            self.assertLess(section.text().index(remark), section.text().index(first))


if __name__ == "__main__":
    unittest.main()
