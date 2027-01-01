"""The pages of the term series (analysen/begriffe*.html), read back as a visitor's browser does."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import analyses
import build_revision
import build_site
import data_manifest
import terms
from _page import Element, Page
from render import static
from render.components import charts

LISTS = data_manifest.CODEBOOK_INPUT_FILES["terms"]
PLACES = {"ai-1": ("21/84", 3), "ai-2": ("21/93", 40)}
#: Wahlperiode, quarter, Sitzungen, cut files: a full one, a cut one, two short ones around the election, a gap, two full ones.
QUARTERS = ((20, "2024-Q3", 12, 0), (20, "2024-Q4", 19, 2), (20, "2025-Q1", 6, 0), (21, "2025-Q1", 1, 0), (21, "2025-Q3", 14, 0), (21, "2025-Q4", 22, 0))
#: (rate, hits, words of the group), None without a Rede.
SPD = ((5.0, 50, 100_000), (6.0, 60, 100_000), (1.0, 2, 20_000), (0.0, 0, 9_000), (7.25, 58, 80_000), (12.5, 100, 80_000))
FDP = ((3.0, 9, 30_000), (4.0, 12, 30_000), (2.0, 2, 10_000), None, None, None)
BSW = (None, (9.0, 9, 9_999), None, None, None, None)
RAT = ((1.0, 1, 10_000), None, None, None, None, (2.0, 2, 10_000))


def r14(thema: str = "Klima", groups: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    rows = []
    for index, (wahlperiode, quartal, sitzungen, cut) in enumerate(QUARTERS):
        for group, values in (groups or {"SPD": SPD, "FDP": FDP, "Gruppe BSW": BSW, "Bundesrat": RAT}).items():
            if values[index] is not None:
                rate, hits, words = values[index]
                rows.append({"wahlperiode": wahlperiode, "quartal": quartal, "thema": thema, "fraktion": group, "treffer": hits,
                             "je_10000_woerter": rate, "plenum_je_10000_woerter": 4.0 + index, "reden_mit_treffer": 3, "reden_gruppe": 40,
                             "woerter_gruppe": words, "wenig_text": int(words < 10_000), "duenn": int(cut > 0), "zurueckgehalten_prozent": 0.0,
                             "sitzungen_abgebrochen": cut, "sitzungen_ausgeschlossen": 0, "sitzungen": sitzungen})
    return list(reversed(rows))


def r15_row(fraktion: str, rang: int, key: str, treffer: int, **values: Any) -> dict[str, Any]:
    return {"wahlperiode": 21, "quartal": "2025-Q4", "thema": "Klima", "fraktion": fraktion, "rang": rang, "sitzung": "21/84", "datum": "2025-11-05",
            "position": 3, "bezeichnung": "Tagesordnungspunkt 3", "ueberschrift": f"Debatte {key}", "treffer": treffer,
            "anteil_an_treffern_prozent": 40.0, "tops_mit_treffern": 9, "agenda_item_id": key, **values}


def r16_row(fraktion: str, rang: int, wort: str, treffer: int, wahlperiode: int = 21) -> dict[str, Any]:
    return {"wahlperiode": wahlperiode, "thema": "Klima", "fraktion": fraktion, "rang": rang, "wort": wort, "treffer": treffer, "je_10000_woerter": 1.5,
            "anteil_an_treffern_prozent": 20.0, "wortformen": 40}


def manifest(*, lists: str | None = None) -> dict[str, Any]:
    rows = [row for topic in terms.parse(terms.PATH.read_text(encoding="utf-8")).topics for row in r14(topic.label)]
    recipes = {
        "r14-begriffe-quartal": rows,
        "r15-begriffe-debatten": [r15_row("SPD", 2, "ai-2", 30, sitzung="21/93"), r15_row("SPD", 1, "ai-1", 40, ueberschrift="Beratung des Antrags der Fraktion der AfD Versagen verhindern"), r15_row("FDP", 1, "ai-9", 4, ueberschrift=None)],
        "r16-begriffe-woerter": [r16_row("SPD", 2, "klimaschutz", 1200), r16_row("SPD", 1, "klimawandel", 1500), r16_row("FDP", 1, "co2", 300, 20), r16_row("SPD", 1, "klima", 900, 20)],
    }
    return {"tag": "local", "protocols": {"count": 9, "first": "20/180", "from": "2024-07-01", "last": "21/110", "to": "2025-12-18"},
            "codebook_inputs": {LISTS: lists or build_revision.text_sha256(terms.PATH.read_bytes())},
            "recipes": [{"id": name, "rows": found} for name, found in recipes.items()]}


class DrawnTests(unittest.TestCase):
    def setUp(self) -> None:
        analysis = analyses.begriffe(r14(), ("SPD", "FDP", "Gruppe BSW"))
        assert analysis is not None
        self.analysis, self.topic = analysis, analysis.topics[0]

    # Value: protects=a line joins neighbouring full quarters of one Wahlperiode; fails_when=it bridges a quarter without
    #   Sitzungen, an election or a quarter of six Sitzungen; why_new=quarters; seam=analyses.begriffe
    def test_a_line_joins_neighbouring_full_quarters_only(self) -> None:
        self.assertEqual([(q.wahlperiode, q.name, q.short, q.thin) for q in self.analysis.periods], [
            (20, "2024-Q3", False, False), (20, "2024-Q4", False, True), (20, "2025-Q1", True, False),
            (21, "2025-Q1", True, False), (21, "2025-Q3", False, False), (21, "2025-Q4", False, False)])
        self.assertEqual(self.analysis.joins(self.topic.groups[0]), ((0, 1), (4, 5)))

    def test_the_fourth_quarter_leads_to_the_first_of_the_next_year(self) -> None:
        def quarter(name: str | None, wahlperiode: int = 21) -> analyses.Quarter:
            return analyses.Quarter(wahlperiode, name, 20, False, 0.0, 0, 0)
        self.assertTrue(quarter("2026-Q1").follows(quarter("2025-Q4")))
        for later, earlier in (("2026-Q2", "2025-Q4"), ("2025-Q4", "2025-Q4"), (None, "2025-Q4")):
            self.assertFalse(quarter(later).follows(quarter(earlier)))
        self.assertFalse(quarter("2025-Q2", 21).follows(quarter("2025-Q1", 20)))

    # Value: protects=under 10,000 words a value is listed and not drawn, and a group nobody can draw has no panel;
    #   fails_when=a handful of Reden makes a peak; why_new=plan D8; seam=analyses.begriffe
    def test_little_text_is_listed_and_not_drawn(self) -> None:
        self.assertEqual([series.name for series in self.topic.panels], ["SPD", "FDP"])
        self.assertEqual([None if v is None else v.drawn for v in self.topic.groups[0].values], [True, True, True, False, True, True])
        self.assertEqual([series.name for series in self.topic.groups], ["SPD", "FDP", "Gruppe BSW", "Bundesrat"])


class PageTests(unittest.TestCase):
    def write(self, source: dict[str, Any] | None) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        build_site.write_analysen_pages(Path(directory.name), source, ("SPD", "FDP", "Gruppe BSW"), PLACES)
        return Path(directory.name) / "analysen"

    def page(self, source: dict[str, Any] | None, name: str = "begriffe-klima.html") -> Page:
        return Page((self.write(source) / name).read_text(encoding="utf-8"))

    # Value: protects=the pages are built and nothing leads to them until the owner's yes, and they say so; fails_when=the
    #   index, a Politikfeld page or the navigation links them; why_new=the pages are drafts; seam=write_analysen_pages
    def test_the_pages_are_built_and_no_other_page_leads_to_them(self) -> None:
        for source in (manifest(), None):
            root = self.write(source)
            built = {path.name for path in root.glob("begriffe*.html")}
            self.assertEqual(built, {"begriffe.html", *(f"begriffe-{t.id}.html" for t in terms.parse(terms.PATH.read_text(encoding="utf-8")).topics)})
            for path in root.glob("*.html"):
                links = Page(path.read_text(encoding="utf-8")).links()
                if path.name not in built:
                    self.assertEqual([link for link in links if "begriffe" in link], [], path.name)
                else:
                    self.assertIn("Entwurf", path.read_text(encoding="utf-8"))
                    for link in links:
                        target = link.partition("#")[0]
                        if target and "/" not in target:
                            self.assertTrue((root / target).exists(), f"{path.name} links {link}")

    def test_without_rows_every_page_says_what_is_missing(self) -> None:
        for path in self.write(None).glob("begriffe*.html"):
            page = Page(path.read_text(encoding="utf-8"))
            self.assertEqual((len(page.select('[data-component="gap"]')), page.select("svg")), (1, []), path.name)

    def text(self, page: Element, selector: str) -> str:
        return " ".join(" ".join(node.text().split()) for node in page.select(selector))

    def section(self, page: Page, name: str) -> Element:
        [found] = page.select(f'[id="{name}"]')
        return found

    def rows(self, page: Page, name: str) -> list[list[str]]:
        rows = [[" ".join(cell.text().split()) for cell in (*row.select("th"), *row.select("td"))] for row in self.section(page, name).select("tr")]
        return rows[1:]

    # Value: protects=the page's figures are r14's rows, with the star on little text and "keine" without a Rede; fails_when=a
    #   figure is rounded twice or stands under another group; why_new=page and recipe say the same; seam=the written page
    def test_the_table_holds_the_recipes_figures(self) -> None:
        page = self.page(manifest())
        rows = self.rows(page, "werte")
        self.assertEqual(rows[0], ["2025-Q4 (WP 21)", "9,00", "12,50", "keine", "keine", "2,00"])
        self.assertEqual(rows[2], ["2025-Q1 (WP 21)", "7,00", "0,00*", "keine", "keine", "keine"])
        self.assertEqual(rows[4], ["2024-Q4 (WP 20)", "5,00", "6,00", "4,00", "9,00*", "keine"])
        self.assertEqual(len(rows), len(QUARTERS))

    def test_the_chart_names_the_latest_value_and_its_unit(self) -> None:
        page = self.page(manifest())
        self.assertEqual(self.text(self.section(page, "anteile"), "h3"), "Ganzes Plenum SPD FDP")
        self.assertIn("12,5", self.text(page, ".panel-latest"))
        self.assertNotIn("%", self.text(page, "svg"))
        self.assertIn("je 10.000 Wörter", self.section(page, "anteile").text())

    # Value: protects=the words that carry a value stand before the comparison of the sides, most frequent first;
    #   fails_when=the split comes after the chart or in the store's order; why_new=neutrality review; seam=the written page
    def test_the_words_of_each_group_stand_before_the_chart(self) -> None:
        page = self.page(manifest())
        self.assertEqual([node.attrs["id"] for node in page.select("section") if "id" in node.attrs],
                         ["woerter", "anteile", "debatten", "werte", "liste", "abfrage"])
        self.assertEqual(self.rows(page, "woerter"), [
            ["SPD", "klimawandel (1.500), klimaschutz (1.200)"], ["Gruppe", "Wörter und Treffer"], ["SPD", "klima (900)"], ["FDP", "co2 (300)"]])
        self.assertEqual(self.text(self.section(page, "woerter"), "h3"), "21. Wahlperiode 20. Wahlperiode")
        self.assertEqual(["open" in fold.attrs for fold in self.section(page, "woerter").select("details")], [True, False])

    # Value: protects=each point leads to its own group's debates, linked only where this build has the TOP; fails_when=a link
    #   leads to another TOP or to none; why_new=plan D9; seam=the written page
    def test_the_debates_of_a_point_are_linked_by_their_key(self) -> None:
        page = self.page(manifest())
        links = [link for link in page.links() if "protocols/" in link]
        self.assertEqual(links, ["../protocols/plenarprotokoll-21-84.html#top-3", "../protocols/plenarprotokoll-21-93.html#top-40"])
        text = " ".join(self.section(page, "debatten").text().split())
        # The title is the wording of whoever tabled the Antrag, so the list says who that is.
        self.assertIn("Versagen verhindern (40) · Beratung des Antrags der Fraktion der AfD", text)
        self.assertLess(text.index("Versagen verhindern"), text.index("Debatte ai-2 (30)"))
        self.assertIn("Tagesordnungspunkt 3 (4)", text)

    # Value: protects=the list on the page is the one the figures were counted by; fails_when=a release counted by another
    #   list is shown with this checkout's; why_new=--data-manifest; seam=the written page
    def test_the_list_is_shown_only_if_the_figures_were_counted_by_it(self) -> None:
        self.assertIn("weltklima*", self.section(self.page(manifest()), "liste").text())
        other = self.section(self.page(manifest(lists="0" * 64)), "liste").text()
        self.assertNotIn("weltklima*", other)
        self.assertIn("term_patterns", other)

    # Value: protects=every sentence on how the words are counted agrees with the recipes; fails_when=the page denies the opening
    #   words of a Befragung, hides the CO 2 rule or blames an election for a quarter that has just begun; why_new=landing
    #   review, 2027-01-01; seam=the written pages
    def test_the_pages_say_how_the_recipes_count(self) -> None:
        overview = self.page(manifest(), "begriffe.html")
        counting = " ".join(self.section(overview, "zaehlung").text().split())
        self.assertIn("Die einleitenden Worte in einer Befragung der Bundesregierung zählen als Rede der Bundesregierung", counting)
        self.assertNotIn("Befragungen, Fragestunden", counting)
        self.assertIn("„CO 2“", counting)
        self.assertIn("durch Leerzeichen getrennt", counting)
        self.assertNotIn("längere Liste trifft öfter", overview.text())
        self.assertNotIn("um eine Wahl", overview.text())
        self.assertIn("unter 8 Sitzungen: nicht verbunden", " ".join(overview.text().split()))
        self.assertIn("höchstens zehn", self.section(self.page(manifest()), "woerter").text())

    def test_the_gaps_of_a_quarter_are_named(self) -> None:
        overview = self.page(manifest(), "begriffe.html")
        rows = [row for row in self.rows(overview, "zeitraeume") if row[0] in ("2024-Q3 (WP 20)", "2024-Q4 (WP 20)", "2025-Q1 (WP 21)")]
        self.assertEqual(rows, [["2025-Q1 (WP 21)", "1", "nur 1 Sitzung, einzelne Debatten bestimmen die Werte"],
                                ["2024-Q4 (WP 20)", "19", "2 Protokolldateien brechen vorzeitig ab"], ["2024-Q3 (WP 20)", "12", "nichts bekannt"]])
        self.assertIn("../database.html#recipe-r13-fehlende-reden-title", overview.links())

    # Value: protects=a figure reads the same in the chart and in the table; fails_when=r14's two decimals are rounded again, so
    #   6.254 (6.25 in r14) reads 6,2; why_new=landing review, 2027-01-01; seam=the written page
    def test_the_chart_gives_the_rate_as_the_table_does(self) -> None:
        source = manifest()
        source["recipes"][0]["rows"] = r14(groups={"SPD": (*SPD[:5], (6.25, 50, 80_000))})
        page = self.page(source)
        self.assertEqual(self.rows(page, "werte")[0][2], "6,25")
        self.assertIn("6,25", self.text(page, ".panel-latest"))
        self.assertIn("6,25 je 10.000", (self.write(source) / "begriffe-klima.html").read_text(encoding="utf-8"))

    def test_a_correction_note_is_no_title_of_a_debate(self) -> None:
        source = manifest()
        source["recipes"][1]["rows"] = [r15_row("SPD", 1, "ai-1", 3, ueberschrift="Berichtigung")]
        text = self.section(self.page(source), "debatten").text()
        self.assertNotIn("Berichtigung", text)
        self.assertIn("Tagesordnungspunkt 3", text)

    def test_a_topic_shows_no_words_or_debates_of_another(self) -> None:
        page = self.page(manifest(), "begriffe-rente.html")
        self.assertEqual((self.rows(page, "woerter") if self.section(page, "woerter").select("tr") else [], self.section(page, "debatten").select("tr")), ([], []))

    # Value: protects=a topic the owner cuts leaves the site with its list; fails_when=a rebuild into the same folder keeps the
    #   page and the next upload sends it; why_new=landing review, 2027-01-01; seam=write_analysen_pages
    def test_a_topic_cut_from_the_lists_loses_its_page(self) -> None:
        root = self.write(manifest())
        (root / "begriffe-gestrichen.html").write_text("alt", encoding="utf-8")
        build_site.write_analysen_pages(root.parent, manifest(), ("SPD",), PLACES)
        self.assertFalse((root / "begriffe-gestrichen.html").exists())
        self.assertTrue((root / "begriffe-klima.html").exists())
        self.assertTrue((root / "politikfelder.html").exists())

    # Value: protects=a long word form wraps inside its cell; fails_when=the words stand as bare text, which the stylesheet's rule
    #   for lists in cells does not reach, and a phone scrolls sideways; why_new=landing review, 2027-01-01; seam=the written page
    def test_the_words_take_the_wrapping_of_a_list_in_a_cell(self) -> None:
        self.assertEqual([len(cell.select(".prose")) for cell in self.section(self.page(manifest()), "woerter").select("td")], [1, 1, 1])
        gaps = self.section(self.page(manifest(), "begriffe.html"), "zeitraeume").select("td")
        self.assertEqual([len(cell.select(".prose")) for cell in gaps if cell.attrs.get("class") != "num"][:1], [1])

    def test_the_overview_has_a_panel_and_a_column_per_topic(self) -> None:
        page = self.page(manifest(), "begriffe.html")
        labels = "Digitalisierung Kernenergie Klima Migration und Asyl Rente Wohnen und Mieten"
        self.assertEqual(self.text(self.section(page, "anteile"), "h3"), labels)
        self.assertEqual(self.text(self.section(page, "werte"), "thead"), f"Quartal {labels}")
        self.assertIn("Gezählt sind Wörter, keine Haltungen", page.text())

    # Value: protects=a quarter with something missing is drawn hollow, a short one as a dash, and the key and the tooltip say so;
    #   fails_when=an incomplete quarter looks complete; why_new=plan D8; seam=the written page
    def test_the_marks_and_the_tooltip_tell_an_incomplete_quarter(self) -> None:
        source = manifest()
        page = self.page(source)
        self.assertEqual(page.select('[data-component="panel"]')[0].data("data-mark"), ["full", "thin", "short", "short", "full", "full"])
        key = " ".join(self.text(page, '[data-component="chart-key"]').split())
        self.assertIn("Quartal, von dem Teile fehlen", key)
        self.assertNotIn("Sitzungen, von denen Teile fehlen", key)
        markup = (self.write(source) / "begriffe-klima.html").read_text(encoding="utf-8")
        for reading in ("6,00 je 10.000 (unvollständig)", "1,00 je 10.000 (nur 6 Sitzungen)", "nur 9.000 Wörter, Wert in der Tabelle", "keine Rede"):
            self.assertIn(reading, markup)

    def test_what_a_quarter_lacks_is_named_in_the_right_number(self) -> None:
        for changes, expected in (
            ({"sitzungen_abgebrochen": 1}, "1 Protokolldatei bricht vorzeitig ab"),
            ({"sitzungen_ausgeschlossen": 1}, "1 Sitzung ist ausgeschlossen"),
            ({"sitzungen_ausgeschlossen": 2, "zurueckgehalten_prozent": 2.5}, "2 Sitzungen sind ausgeschlossen; 2,50 % der Wörter sind zurückgehalten"),
        ):
            source = manifest()
            source["recipes"][0]["rows"] = [{**row, **changes} if row["quartal"] == "2025-Q4" else row for row in source["recipes"][0]["rows"]]
            with self.subTest(expected):
                self.assertEqual(self.rows(self.page(source, "begriffe.html"), "zeitraeume")[0], ["2025-Q4 (WP 21)", "22", expected])

    # Value: protects=Sitzungen without a date, Reden of no named group and Reden without stored text; fails_when=one of them stops
    #   the build or reads as 0; why_new=r14 can give NULL in each; seam=the written page
    def test_rows_without_a_date_a_group_or_words_are_listed(self) -> None:
        source = manifest()
        [first] = [row for row in r14() if (row["quartal"], row["fraktion"]) == ("2025-Q4", "SPD")]
        source["recipes"][0]["rows"] = [
            first, {**first, "fraktion": None}, {**first, "quartal": None},
            {**first, "fraktion": "FDP", "je_10000_woerter": None, "treffer": 0, "woerter_gruppe": 0, "wenig_text": 1}]
        page = self.page(source)
        self.assertEqual([cell.text() for cell in self.section(page, "werte").select("th")][:5], ["Quartal", "Ganzes Plenum", "SPD", "FDP", "ohne Angabe"])
        self.assertEqual(self.rows(page, "werte"), [["2025-Q4 (WP 21)", "9,00", "12,50", "keine", "12,50"], ["ohne Datum (WP 21)", "9,00", "12,50", "keine", "keine"]])

    def test_a_topic_page_says_that_words_are_no_views_and_names_the_exceptions(self) -> None:
        page = self.page(manifest())
        self.assertIn("Gezählt sind Wörter, keine Haltungen", page.text())
        self.assertIn("Ausgenommen sind: klimaanlage*", self.section(page, "liste").text())
        self.assertNotIn("Ausgenommen", self.section(self.page(manifest(), "begriffe-kernenergie.html"), "liste").text())

    def test_the_query_on_a_topic_page_names_its_own_topic(self) -> None:
        for topic in terms.parse(terms.PATH.read_text(encoding="utf-8")).topics:
            self.assertIn(f"t.topic = '{topic.id}'", self.section(self.page(manifest(), f"begriffe-{topic.id}.html"), "abfrage").text())

    # Value: protects=the marks of a chart of 34 quarters do not touch, and the Politikfelder keep theirs; fails_when=the small
    #   size is lost or given to every chart; why_new=quarters; seam=charts.panels
    def test_marks_are_small_only_with_many_periods(self) -> None:
        for count, radius in ((charts.MANY_PERIODS, "3.5"), (charts.MANY_PERIODS + 1, "1.5")):
            axis = charts.Axis([str(index) for index in range(count)], [(0, "")], (0, 1))
            line = charts.Line([charts.Point(1.0, charts.FULL)] * count, ())
            drawn = charts.panels(axis, [charts.Panel(title="x", line=line, ghosts=(), latest=None, readings=["x"] * count, label="x", colour="f-none")])
            self.assertEqual({node.attrs["r"] for node in Page(str(drawn)).select("circle")}, {radius}, count)

    def test_a_scale_holds_rates_beyond_a_hundred(self) -> None:
        self.assertGreaterEqual(charts.steps(260)[-1], 260)


def write_browser_fixture(directory: Path) -> None:
    static.write(directory)
    build_site.write_analysen_pages(directory, manifest(), ["SPD", "FDP", "Gruppe BSW"], PLACES)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser-fixture":
        write_browser_fixture(Path(sys.argv[2]))
    else:
        unittest.main()
