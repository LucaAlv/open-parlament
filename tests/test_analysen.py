"""The Politikfelder analysis: what of recipe r7 may be drawn, and the pages
that show it (docs/plans/analysen-politikfelder.md)."""
from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any, Sequence
from unittest import mock

import _support  # noqa: F401  diff-guard-ok: puts scripts/ on sys.path
import _analysen_fixture as fixture
import analyses
import build_site
import data_export
import politikfelder
import site_store
from _daten_fixture import seed_store
from _page import Page
from render import static
from render.components import charts


class DrawnAsALineTests(unittest.TestCase):
    """Which values the chart joins, marks or leaves to the table."""

    def setUp(self) -> None:
        self.analysis = analyses.politikfelder(fixture.rows(), seat_order=("SPD", "FDP", "Gruppe BSW"))
        self.topic = self.analysis.topic("Energie & Klima")

    def series(self, name: str) -> analyses.Series:
        return next(series for series in self.topic.groups if series.name == name)

    def test_periods_run_from_the_oldest_to_the_newest(self) -> None:
        self.assertEqual([(period.wahlperiode, period.year) for period in self.analysis.periods],
                         [(20, 2023), (20, 2024), (20, 2025), (21, 2025), (21, 2026), (21, 2027)])

    def test_a_line_joins_full_years_of_one_wahlperiode_only(self) -> None:
        # 2025 is short on both sides of the election: 6 and 7 Sitzungen.
        self.assertEqual([period.short for period in self.analysis.periods], [False, False, True, True, False, False])
        self.assertEqual(self.analysis.joins(self.topic.plenary), ((0, 1), (4, 5)))

    def test_nineteen_sittings_are_short_and_twenty_are_not(self) -> None:
        for sittings, short in ((19, True), (20, False)):
            rows = fixture.r7_rows([fixture.period(20, 2023, sitzungen=sittings)], {"Justiz": {"SPD": [(1.0, 500)]}}, {"Justiz": [1.0]})
            self.assertEqual(analyses.politikfelder(rows, ()).periods[0].short, short, sittings)

    def test_a_line_never_bridges_a_year_without_a_period(self) -> None:
        rows = fixture.r7_rows([fixture.period(20, 2022), fixture.period(20, 2024)], {"Justiz": {"SPD": [(1.0, 500), (2.0, 500)]}}, {"Justiz": [1.0, 2.0]})
        analysis = analyses.politikfelder(rows, ())
        self.assertEqual(analysis.joins(analysis.topic("Justiz").plenary), ())

    def test_a_group_without_a_rede_has_no_value_and_a_real_zero_is_one(self) -> None:
        self.assertEqual([None if value is None else value.share for value in self.series("FDP").values], [10.0, 15.0, 1.0, None, None, None])
        zero = self.series("Gruppe BSW").values[5]
        self.assertEqual((zero.share, zero.drawn), (0.0, True))

    def test_a_group_with_under_a_hundred_reden_is_listed_and_not_drawn(self) -> None:
        few, enough = self.series("Gruppe BSW").values[4:]
        self.assertEqual((few.share, few.group_reden, few.drawn), (20.0, 99, False))
        self.assertTrue(enough.drawn)

    def test_the_latest_value_is_of_a_full_period(self) -> None:
        # FDP: 2024, not its six sittings of 2025.
        self.assertEqual(self.analysis.latest(self.series("FDP")), 1)
        self.assertEqual(self.analysis.latest(self.topic.plenary), 5)

    def test_panels_follow_the_seats_then_the_bundesregierung(self) -> None:
        self.assertEqual([series.name for series in self.topic.panels], ["SPD", "FDP", "Gruppe BSW", "Bundesregierung"])
        self.assertEqual([series.name for series in self.topic.groups], ["SPD", "FDP", "Gruppe BSW", "Bundesregierung", "fraktionslos"])

    def test_topics_run_by_name_with_the_untagged_last(self) -> None:
        rows = fixture.r7_rows([fixture.period(20, 2023)], {name: {"SPD": [(25.0, 500)]} for name in ("untagged", "Verkehr", "Außenpolitik", "Justiz")},
                               {name: [25.0] for name in ("untagged", "Verkehr", "Außenpolitik", "Justiz")})
        self.assertEqual([topic.name for topic in analyses.politikfelder(rows, ()).topics], ["Außenpolitik", "Justiz", "Verkehr", "untagged"])

    def test_the_distance_counts_drawn_fraktionen_and_gruppen_of_full_periods_once(self) -> None:
        # Energie & Klima: SPD 0.0, 0.5, 0.0, 0.1; FDP 1.0, 2.5; BSW 9.9 in 2027. The Bundesregierung, the
        # fraktionslose, the short periods, the 99 Reden and the untagged share stay out.
        # Sorted 0.0 0.0 0.1 0.5 1.0 2.5 9.9: the middle one is 0.5, nine in ten need the seventh.
        self.assertEqual(self.analysis.distance, analyses.Distance(count=7, median=0.5, nine_in_ten=9.9))

    def test_without_seats_the_groups_run_by_name_and_the_bundesregierung_last(self) -> None:
        topic = analyses.politikfelder(fixture.rows(), ()).topic("Energie & Klima")
        self.assertEqual([series.name for series in topic.panels], ["FDP", "Gruppe BSW", "SPD", "Bundesregierung"])

    def test_no_rows_give_no_analysis(self) -> None:
        self.assertIsNone(analyses.politikfelder([], ()))


class ScaleTests(unittest.TestCase):
    def test_a_scale_starts_at_zero_and_holds_the_highest_value_in_at_most_five_labels(self) -> None:
        for highest, expected in ((0.0, (0, 1)), (4.0, (0, 1, 2, 3, 4)), (4.1, (0, 2, 4, 6)), (15.0, (0, 5, 10, 15)), (22.0, (0, 10, 20, 30)), (100.0, (0, 25, 50, 75, 100))):
            with self.subTest(highest):
                self.assertEqual(charts.steps(highest), expected)


#: What the three cut files of the fixture's 2024 lack.
MISSING = [fixture.r13_row(20, 2024, 42)]
#: The local store's Tagesordnungspunkte: id -> Sitzung and place in it.
PLACES = {f"{sitting}#{index}": (sitting, index) for sitting, index in (("20/150", 9), ("21/84", 3), ("21/93", 40))}


def manifest(rows: list[dict[str, Any]], *, tag: str = "local", first: tuple[str, str] = ("20/80", "2023-01-18"),
             last: tuple[str, str] = ("21/140", "2027-06-30"), missing: list[dict[str, Any]] = MISSING,
             debates: Sequence[dict[str, Any]] = ()) -> dict[str, Any]:
    """The parts of an export's manifest the analysis reads."""
    return {"tag": tag, "protocols": {"count": 9, "first": first[0], "from": first[1], "last": last[0], "to": last[1]},
            "recipes": [{"id": name, "rows": list(found)} for name, found in (
                ("r6-ausschuss", ()), ("r7-politikfelder-jahre", rows), ("r12-politikfelder-debatten", debates),
                ("r13-fehlende-reden", missing))]}


class PageTests(unittest.TestCase):
    """The files a build writes for the analysis, read back as a visitor's browser does."""

    def write(self, source: dict[str, Any] | None, seat_order: tuple[str, ...] = ("SPD", "FDP", "Gruppe BSW")) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        output = Path(directory.name)
        build_site.write_analysen_pages(output, source, seat_order, PLACES)
        return output / "analysen"

    def page(self, root: Path, name: str) -> Page:
        return Page((root / name).read_text(encoding="utf-8"))

    def test_every_link_inside_the_analysis_leads_to_a_page_with_and_without_rows(self) -> None:
        for source in (manifest(fixture.rows()), manifest([]), None):
            root = self.write(source)
            names = {path.name for path in root.iterdir()}
            self.assertEqual(len(names), 2 + 14 + 7)
            for name in names:
                for link in self.page(root, name).links():
                    target = link.partition("#")[0]
                    if target and "/" not in target:
                        self.assertIn(target, names, f"{name} links {link}")

    def test_without_rows_every_page_says_what_is_missing(self) -> None:
        for source in (manifest([]), None):
            root = self.write(source)
            for path in root.glob("politikfelder*.html"):
                page = Page(path.read_text(encoding="utf-8"))
                self.assertEqual(len(page.select('[data-component="gap"]')), 1, path.name)
                self.assertEqual(page.select("svg"), [])

    def test_the_overview_has_a_panel_per_politikfeld_with_its_latest_full_year(self) -> None:
        page = self.page(self.write(manifest(fixture.rows())), "politikfelder.html")
        panels = page.select('[data-component="panel"]')
        self.assertEqual([panel.select("h3")[0].text() for panel in panels], ["Energie & Klima", "Ohne Politikfeld"])
        self.assertEqual(panels[0].select(".panel-latest")[0].text(), "9,9 % 2027")
        self.assertEqual(panels[0].links(), ["politikfelder-energie-klima.html"])

    def test_the_topic_page_has_the_plenary_and_a_panel_per_group(self) -> None:
        page = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html")
        self.assertEqual([(panel.select("h3")[0].text(), panel.select(".panel-latest")[0].text()) for panel in page.select('[data-component="panel"]')],
                         [("Ganzes Plenum", "9,9 % 2027"), ("SPD", "10,0 % 2027"), ("FDP", "15,0 % 2024 Plenum 12,5 %"), ("Gruppe BSW", "0,0 % 2027"),
                          ("Bundesregierung", "11,0 % 2027")])

    def test_incomplete_and_short_years_are_marked_in_words_beside_the_chart(self) -> None:
        text = self.page(self.write(manifest(fixture.rows())), "politikfelder.html").select('[id="zeitraeume"]')[0].text()
        self.assertIn("3 Protokolldateien brechen vorzeitig ab, dort fehlen 42 Reden vom Ende des Tages", text)
        self.assertIn("1 Sitzung ist ausgeschlossen", text)
        self.assertIn("nur 6 Sitzungen", text)

    def test_a_withheld_share_that_rounds_to_zero_does_not_read_as_none(self) -> None:
        def missing(percent: float) -> str:
            rows = fixture.r7_rows([fixture.period(20, 2023, zurueckgehalten=percent)], {"Soziales": {"SPD": [(10.0, 900)]}}, {"Soziales": [10.0]})
            return self.page(self.write(manifest(rows)), "politikfelder.html").select('[id="zeitraeume"]')[0].text()

        self.assertIn("0,04 % der Wörter sind zurückgehalten", missing(0.04))
        # r7's own two decimals: rounding 3.25 again gave 3,2 where the share is 3.251.
        self.assertIn("3,25 % der Wörter sind zurückgehalten", missing(3.25))
        self.assertIn("nichts bekannt", missing(0.0))

    def test_the_newest_year_says_how_many_reden_it_lacks_and_holds(self) -> None:
        rows = fixture.r7_rows([fixture.period(21, 2027, abgebrochen=1)], {"Soziales": {"SPD": [(10.0, 900)], "AfD": [(9.0, 1100)]}}, {"Soziales": [9.5]})
        text = self.page(self.write(manifest(rows, missing=[fixture.r13_row(21, 2027, 1)])), "politikfelder.html").select('[id="anteile"]')[0].text()
        self.assertIn("reicht bis zur Sitzung 21/140 vom 30.06.2027. "
                      "1 Protokolldatei bricht vorzeitig ab, dort fehlt 1 Rede vom Ende des Tages. Gezählt sind 2.000 Reden.", text)

    def test_a_count_dip_cannot_give_yet_is_a_floor_or_no_number(self) -> None:
        def note(missing: list[dict[str, Any]]) -> str:
            rows = fixture.r7_rows([fixture.period(21, 2027, abgebrochen=2)], {"Soziales": {"SPD": [(10.0, 900)]}}, {"Soziales": [10.0]})
            return self.page(self.write(manifest(rows, missing=missing)), "politikfelder.html").select('[id="zeitraeume"]')[0].text()

        self.assertIn("dort fehlen 38 Reden vom Ende des Tages", note([fixture.r13_row(21, 2027, 38)]))
        self.assertIn("dort fehlen mindestens 38 Reden vom Ende des Tages", note([fixture.r13_row(21, 2027, 38, mindestens=1)]))
        # No number at all: DIP has indexed no cut sitting.
        self.assertIn("dort fehlt das Ende des Tages", note([fixture.r13_row(21, 2027, None, mindestens=1)]))

    def test_the_page_names_the_query_behind_the_missing_reden(self) -> None:
        section = self.page(self.write(manifest(fixture.rows())), "politikfelder.html").select('[id="zeitraeume"]')[0]
        self.assertIn("../database.html#recipe-r13-fehlende-reden-title", section.links())

    def test_the_newest_year_ends_with_the_export_only_if_the_newest_sitting_lies_in_it(self) -> None:
        rows = fixture.r7_rows([fixture.period(20, 2024)], {"Soziales": {"SPD": [(10.0, 900)]}}, {"Soziales": [10.0]})
        text = self.page(self.write(manifest(rows, last=("21/1", "2025-03-25"))), "politikfelder.html").select('[id="anteile"]')[0].text()
        self.assertNotIn("2024 (WP 20) reicht bis", text)
        self.assertIn("Der neueste Zeitraum mit Reden ist 2024 (WP 20), der Datenexport reicht bis zur Sitzung 21/1 vom 25.03.2025.", text)

    def test_a_politikfeld_no_agenda_item_has_says_so_and_not_that_the_export_is_empty(self) -> None:
        text = self.page(self.write(manifest(fixture.rows())), "politikfelder-verkehr.html").text()
        self.assertIn("Kein Tagesordnungspunkt in diesem Datenexport hat dieses Politikfeld.", text)
        self.assertNotIn("enthält keine Reden", text)

    def test_the_chart_places_each_value_at_its_period_and_height(self) -> None:
        panel = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html").select('[data-component="panel"]')[1]
        # SPD on a scale to 15 %, from y 150 to y 12, six periods of 45.7 from x 52. Its two short years are not drawn: under 100 Reden.
        marks = [(float(mark.attrs["cx"]), float(mark.attrs["cy"])) for mark in panel.select("circle")]
        self.assertEqual(marks, [(74.8, 48.8), (120.5, 39.6), (257.5, 54.3), (303.2, 58.0)])

    def test_the_tooltip_leaves_a_share_of_few_reden_to_the_table(self) -> None:
        panel = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html").select('[data-component="panel"]')[3]
        self.assertEqual(json.loads(panel.attrs["data-readings"])[4:], ["nur 99 Reden, Wert in der Tabelle", "0,0 %"])

    def debates(self, *rows: dict[str, Any], name: str = "politikfelder-energie-klima.html") -> Any:
        return self.page(self.write(manifest(fixture.rows(), debates=list(rows))), name).select('[id="debatten"]')[0]

    # Value: protects=the way from a value to the debates behind it: each names what the recipe's row says and leads to its place
    #   in the Dossier; fails_when=the list loses a row, its order, or points at another agenda item; why_new=recipe r12; seam=page
    def test_a_topic_page_lists_the_largest_debates_of_each_period_with_their_dossiers(self) -> None:
        section = self.debates(
            fixture.r12_row("Energie & Klima", 21, 2026, 2, "21/93", 40, reden=1, anteil_am_politikfeld_prozent=4.8),
            fixture.r12_row("Energie & Klima", 21, 2026, 1, "21/84", 3, reden=17, anteil_am_politikfeld_prozent=5.3, bezeichnung="Zusatzpunkt 7",
                            ueberschrift="Beratung des Antrags der Fraktion der AfD Kernkraft jetzt"),
            fixture.r12_row("Energie & Klima", 20, 2024, 1, "20/150", 9, tops_im_zeitraum=1, anteil_am_politikfeld_prozent=100.0),
            fixture.r12_row("Verkehr", 21, 2026, 1, "21/84", 12))
        self.assertEqual([element.text() for element in section.select("summary")],
                         ["2026 (WP 21): die 2 größten von 38 Tagesordnungspunkten", "2024 (WP 20): 1 Tagesordnungspunkt"])
        self.assertEqual([link for link in section.links() if "protocols" in link], [
            "../protocols/plenarprotokoll-21-84.html#top-3", "../protocols/plenarprotokoll-21-93.html#top-40", "../protocols/plenarprotokoll-20-150.html#top-9"])
        first, second = section.select("details")[0].select(".vrow")
        for words in ("08.05.2026", "Kernkraft jetzt", "Beratung des Antrags der Fraktion der AfD", "Zusatzpunkt 7", "Sitzung 21/84", "17 Reden", "5,3 %"):
            self.assertIn(words, first.text())
        # An item without a heading goes by its label, once.
        self.assertEqual(second.text().count("Tagesordnungspunkt 40"), 1)
        self.assertIn("1 Rede ", second.text())

    def test_only_the_newest_period_of_the_debates_stands_open(self) -> None:
        section = self.debates(*(fixture.r12_row("Energie & Klima", wahlperiode, jahr, 1, "21/84", 3) for wahlperiode, jahr in ((20, 2024), (21, 2026), (20, 2025))))
        self.assertEqual(["open" in fold.attrs for fold in section.select("details")], [True, False, False])
        self.assertIn("2026 (WP 21): der größte von 38 Tagesordnungspunkten", section.select("summary")[0].text())

    def test_the_debates_name_their_own_query(self) -> None:
        links = self.debates(fixture.r12_row("Energie & Klima", 21, 2026, 1, "21/84", 3)).links()
        self.assertEqual([link for link in links if "#recipe-" in link], ["../database.html#recipe-r12-politikfelder-debatten-title"])

    # Value: protects=a link leads to the debate it names: --data-manifest can name a release in which the item stands at another
    #   place, or that this build does not have; fails_when=the place comes from the export, or such a debate is dropped;
    #   why_new=recipe r12; seam=page
    def test_a_debate_is_linked_by_its_key_and_only_if_this_build_has_it(self) -> None:
        section = self.debates(fixture.r12_row("Energie & Klima", 21, 2026, 1, "21/199", 1),
                               fixture.r12_row("Energie & Klima", 21, 2026, 2, "21/93", 39, agenda_item_id="21/93#40"))
        self.assertEqual([link for link in section.links() if "protocols" in link], ["../protocols/plenarprotokoll-21-93.html#top-40"])
        self.assertIn("Sitzung 21/199", section.text())

    def test_a_debate_with_a_time_in_its_date_or_none_is_listed(self) -> None:
        section = self.debates(fixture.r12_row("Energie & Klima", 21, 2026, 1, "21/84", 3, datum="2026-06-11T00:00:00"),
                               fixture.r12_row("Energie & Klima", 21, None, 1, "21/93", 40))
        self.assertIn("11.06.2026", section.text())
        self.assertIn("ohne Datum", section.text())

    # Value: protects=a row never says that a correction note was a year's largest debate (21/28, Einzelplan 30);
    #   fails_when=the note "Berichtigung" the XML prints after a sitting is the row's title; why_new=recipe r12; seam=page
    def test_a_debate_is_not_titled_by_a_correction_note(self) -> None:
        section = self.debates(fixture.r12_row("Energie & Klima", 21, 2026, 1, "21/84", 3, bezeichnung="Einzelplan 30", ueberschrift="Berichtigung"))
        self.assertIn("Einzelplan 30", section.text())
        self.assertNotIn("Berichtigung", section.text())

    # Value: protects=the untagged list says that a debate in it can have a Politikfeld in its other sections (20/169 TOP 7, "75 Jahre
    #   Europarat"); fails_when=the page calls every item in it one without a Politikfeld; why_new=recipe r12; seam=page
    def test_the_untagged_page_says_that_a_section_of_a_debate_can_have_a_politikfeld(self) -> None:
        text = self.debates(fixture.r12_row("untagged", 21, 2026, 1, "21/84", 3), name="politikfelder-ohne-politikfeld.html").text()
        self.assertIn("Tagesordnungspunkte, die ganz oder in einem Abschnitt kein Politikfeld haben", text)
        self.assertNotIn("Die Tagesordnungspunkte ohne Politikfeld", text)

    def test_a_topic_page_names_the_sachgebiete_behind_its_politikfeld(self) -> None:
        root = self.write(manifest(fixture.rows()))
        self.assertIn("Dazu zählen die DIP-Sachgebiete „Energie“ und „Umwelt“.", self.page(root, "politikfelder-energie-klima.html").text())
        self.assertIn("Aussprache zum Regierungsprogramm", self.page(root, "politikfelder-ohne-politikfeld.html").text())
        listed = {row.select("th")[0].text(): row.select("td")[0].text() for row in self.page(root, "politikfelder.html").select('[id="zaehlung"]')[0].select("tbody")[0].select("tr")}
        self.assertEqual(len(listed), 13)
        self.assertEqual(listed["Wirtschaft & Finanzen"],
                         "Wirtschaft; Öffentliche Finanzen, Steuern und Abgaben; Außenwirtschaft; Landwirtschaft und Ernährung")

    def test_the_example_of_a_budget_debate_is_what_the_rules_say(self) -> None:
        for wahlperiode in ("18", "19", "20", "21"):
            self.assertEqual(politikfelder.EINZELPLAN_TO_POLITIKFELDER[wahlperiode, "09"], ("Wirtschaft & Finanzen", "Energie & Klima"))
        self.assertIn("Der Haushalt des Wirtschaftsministeriums zählt zum Beispiel zu Wirtschaft & Finanzen und zu Energie & Klima.",
                      self.page(self.write(manifest(fixture.rows())), "politikfelder.html").text())

    def test_the_untagged_page_explains_its_own_counts_and_the_bundesregierung(self) -> None:
        text = self.page(self.write(manifest(fixture.rows())), "politikfelder-ohne-politikfeld.html").text()
        self.assertNotIn("in jedem Politikfeld ihres Tagesordnungspunkts ganz", text)
        self.assertIn("Gezählt sind hier Reden, nicht Zeichen", text)
        self.assertIn("Befragung der Bundesregierung", text)
        self.assertNotIn("Bundesregierung und Gruppen halten viel weniger Reden", text)

    def test_the_count_table_says_first_that_a_rede_counts_more_than_once(self) -> None:
        section = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html").select('[id="werte"]')[0].text()
        self.assertLess(section.index("eine Rede zählt in jedem Politikfeld ihres Tagesordnungspunkts ganz"), section.index("Reden zu Energie & Klima, von allen Reden"))

    def test_the_marks_of_the_plenary(self) -> None:
        page = self.page(self.write(manifest(fixture.rows())), "politikfelder.html")
        panel = page.select('[data-component="panel"]')[0]
        self.assertEqual(panel.data("data-mark"), ["full", "thin", "short", "short-thin", "full", "full"])
        # 2023 to 2024 is dashed, since 2024 lacks parts of three sittings.
        self.assertEqual(panel.data("data-join"), ["thin", "full"])

    # Value: protects=a period that is short and lacks parts says both; fails_when=one mark hides the other, as in 2013 and in 2025 of WP 20, whose missing parts no chart and no tooltip showed; why_new=review comment on PR 368; seam=the written pages; no_claim=what the marks look like, which a look at the page covers
    def test_a_short_period_with_missing_parts_carries_both_marks_in_chart_table_and_key(self) -> None:
        root = self.write(manifest(fixture.rows()))
        for name in ("politikfelder.html", "politikfelder-energie-klima.html"):
            page = self.page(root, name)
            plenary = page.select('[data-component="panel"]')[0]
            # One dash for each of the two short periods, one hollow dot for each of the two with missing parts.
            self.assertEqual((len(plenary.select(".mark.short")), len(plenary.select(".mark.thin"))), (2, 2), name)
            header = next(cell for cell in page.select('[id="werte"]')[0].select("th") if cell.text() == "2025 WP 21")
            self.assertEqual((len(header.select(".mark.short")), len(header.select(".mark.thin"))), (1, 1), name)
            self.assertIn("unter 20 Sitzungen, von denen Teile fehlen: nicht verbunden", page.select('[data-component="chart-key"]')[0].text())

    def test_the_time_axis_names_the_first_year_of_each_wahlperiode_at_its_start(self) -> None:
        panel = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html").select('[data-component="panel"]')[0]
        # Six periods of 45.7 from x 52: WP 20 starts at 52, WP 21 with the fourth period at 189.
        self.assertEqual([(label.text(), float(label.attrs["x"])) for label in panel.select(".year")], [("2023", 54.0), ("2025", 191.0)])
        self.assertEqual([float(line.attrs["x1"]) for line in panel.select(".part")], [189.0])
        self.assertEqual([label.text() for label in panel.select(".step")], ["0", "5", "10", "15 %"])

    def test_a_topic_panel_repeats_the_other_lines_as_ghosts_and_the_overview_has_none(self) -> None:
        root = self.write(manifest(fixture.rows()))
        topic, overview = self.page(root, "politikfelder-energie-klima.html"), self.page(root, "politikfelder.html")
        # Joined pairs: plenary 2, SPD 2, FDP 1, Gruppe BSW 0, Bundesregierung 2. Each panel shows those of the others.
        self.assertEqual([len(panel.select(".ghost")) for panel in topic.select('[data-component="panel"]')], [5, 5, 6, 7, 5])
        self.assertIn("die übrigen Linien dieser Seite zum Vergleich", topic.select('[data-component="chart-key"]')[0].text())
        self.assertEqual([len(panel.select(".ghost")) for panel in overview.select('[data-component="panel"]')], [0, 0])
        self.assertNotIn("die übrigen Linien", overview.select('[data-component="chart-key"]')[0].text())

    def test_each_panel_has_the_colour_of_its_fraktion(self) -> None:
        page = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html")
        self.assertEqual([panel.attrs["class"] for panel in page.select('[data-component="panel"]')],
                         ["panel f-none", "panel f-spd", "panel f-fdp", "panel f-bsw", "panel f-none"])

    def test_each_chart_names_the_table_that_holds_its_values(self) -> None:
        root = self.write(manifest(fixture.rows()))
        for name in ("politikfelder.html", "politikfelder-energie-klima.html"):
            page = self.page(root, name)
            captions = [caption.text() for caption in page.select("caption")]
            for drawing in page.select('svg[role="img"]'):
                self.assertIn(drawing.attrs["aria-label"].partition("in der Tabelle „")[2].removesuffix("“."), captions)

    def test_the_tooltip_says_what_limits_a_value(self) -> None:
        panels = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html").select('[data-component="panel"]')
        self.assertEqual(json.loads(panels[0].attrs["data-readings"]),
                         ["11,0 %", "12,5 % (unvollständig)", "0,8 % (nur 6 Sitzungen)", "7,7 % (nur 7 Sitzungen, unvollständig)", "10,4 %", "9,9 %"])
        self.assertEqual(json.loads(panels[2].attrs["data-readings"])[3:], ["keine Rede"] * 3)

    def test_the_pages_say_what_the_shares_do_not_show(self) -> None:
        root = self.write(manifest(fixture.rows()))
        overview, topic = self.page(root, "politikfelder.html").text(), self.page(root, "politikfelder-energie-klima.html").text()
        self.assertIn("Eigene Schwerpunkte einer Fraktion lassen sich aus diesen Anteilen kaum ablesen", overview)
        self.assertIn("nicht, dass eine Fraktion das Thema wichtiger nimmt", topic)
        for text in (overview, topic):
            self.assertIn("Wer ein Thema auf die Tagesordnung gesetzt hat, zeigen die Zahlen nicht.", text)
            self.assertIn("Jahr, von dem Teile fehlen", text)
            self.assertIn("unter 20 Sitzungen: nicht verbunden", text)

    def test_the_key_names_only_marks_the_charts_use(self) -> None:
        rows = fixture.r7_rows([fixture.period(20, 2023), fixture.period(20, 2024)], {"Soziales": {"SPD": [(10.0, 900), (9.0, 900)]}}, {"Soziales": [10.0, 9.0]})
        page = self.page(self.write(manifest(rows)), "politikfelder.html")
        self.assertEqual(page.select('[data-component="chart-key"]')[0].text(), "Jahr")

    def test_a_year_in_two_wahlperioden_is_explained_and_no_other(self) -> None:
        def method(*periods: dict[str, Any]) -> str:
            rows = fixture.r7_rows(periods, {"Soziales": {"SPD": [(10.0, 900)] * len(periods)}}, {"Soziales": [10.0] * len(periods)})
            return self.page(self.write(manifest(rows)), "politikfelder.html").select('[id="zaehlung"]')[0].text()

        self.assertIn("2025 liegt in zwei Wahlperioden und steht deshalb zweimal da.", method(fixture.period(20, 2025), fixture.period(21, 2025)))
        self.assertIn("2021 und 2025 liegen in zwei Wahlperioden und stehen deshalb zweimal da.",
                      method(*(fixture.period(*key) for key in ((19, 2021), (20, 2021), (20, 2025), (21, 2025)))))
        self.assertNotIn("zweimal", method(fixture.period(20, 2024), fixture.period(20, 2025)))

    def test_sittings_without_a_date_and_a_group_without_a_name_are_listed_and_not_joined(self) -> None:
        rows = fixture.r7_rows([fixture.period(20, None), fixture.period(20, 2024)], {"Soziales": {"SPD": [(8.0, 900), (9.0, 900)], None: [(7.0, 900), (6.0, 900)]}},
                               {"Soziales": [8.0, 9.0]})
        page = self.page(self.write(manifest(rows)), "politikfelder-soziales.html")
        table = page.select("table")[0]
        self.assertEqual([cell.text() for cell in table.select("thead")[0].select("th")], ["Gruppe", "2024 WP 20", "ohne Datum WP 20"])
        self.assertEqual([row.select("th")[0].text() for row in table.select("tbody")[0].select("tr")], ["Ganzes Plenum", "SPD", "ohne Angabe"])
        panels = page.select('[data-component="panel"]')
        self.assertEqual([panel.select("h3")[0].text() for panel in panels], ["Ganzes Plenum", "SPD"])
        self.assertEqual((panels[0].data("data-mark"), panels[0].data("data-join")), (["short", "full"], []))

    def test_the_page_names_the_export_its_rows_came_from(self) -> None:
        source = manifest(fixture.rows(), tag="2027-07-01", last=("21/139", "2027-06-24"))
        root = self.write(source)
        for name in ("politikfelder.html", "politikfelder-energie-klima.html"):
            page = self.page(root, name)
            self.assertIn("Release 2027-07-01 · neueste Sitzung 21/139 vom 24.06.2027", page.select(".stand")[0].text())
            self.assertIn("Release 2027-07-01, Sitzungen 20/80 bis 21/139", page.text())
            self.assertIn("../database.html#recipe-r7-politikfelder-jahre-title", page.links())

    def test_the_overview_says_how_little_the_groups_differ(self) -> None:
        text = self.page(self.write(manifest(fixture.rows())), "politikfelder.html").text()
        self.assertIn("im Median 0,5 Prozentpunkte, in neun von zehn Fällen höchstens 9,9", text)

    def test_an_absent_group_reads_keine_and_few_reden_carry_a_star(self) -> None:
        page = self.page(self.write(manifest(fixture.rows())), "politikfelder-energie-klima.html")
        cells = {row.select("th")[0].text(): [cell.text() for cell in row.select("td")] for row in page.select("table")[0].select("tbody")[0].select("tr")}
        # Newest first: 2027, 2026, 2025 (WP 21), 2025 (WP 20), 2024, 2023.
        self.assertEqual(cells["Gruppe BSW"], ["0,0", "20,0*", "keine", "keine", "keine", "keine"])
        self.assertEqual(cells["FDP"], ["keine", "keine", "keine", "1,0*", "15,0", "10,0"])

    def test_the_index_and_the_navigation_lead_to_the_analysis(self) -> None:
        root = self.write(manifest(fixture.rows()))
        page = self.page(root, "index.html")
        self.assertIn("politikfelder.html", page.links())
        self.assertEqual([link.text() for link in page.select('a[aria-current="page"]')], ["Analysen"])


class AgreesWithTheRecipeTests(unittest.TestCase):
    """Every share and count in the tables is a row of r7 as the export wrote it."""

    def test_every_figure_of_the_tables_is_the_recipes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "data" / "open-parlament.sqlite"
            store.parent.mkdir()
            seed_store(store)
            with contextlib.redirect_stderr(io.StringIO()):
                exported = data_export.export_distribution_data(store, Path(tmp) / "data" / "exports")
                with contextlib.closing(build_site.facts.open_readonly(store)) as conn:
                    order = tuple(site_store.seat_order(conn))
                self.assertTrue(order)
                self.assertEqual(build_site.read_sitting_rows(store, date(2026, 12, 28)).seat_order, order)
                with mock.patch.object(build_site.home, "page", wraps=build_site.home.page) as start_page:
                    build_site.render_site(output_dir=Path(tmp), database_path=store, protocols=[], entries=[], abg_mps=[], mp_lookup={},
                                           manifest=exported, today=date(2026, 12, 28))
            # The start page gets the same analysis, its export, the newest vote and the newest Sitzung.
            given = start_page.call_args.kwargs
            self.assertTrue(given["analysis"].topics)
            self.assertEqual(given["analysis_source"].last, exported["protocols"]["last"])
            self.assertEqual(given["newest"].number, exported["protocols"]["last"])
            self.assertEqual(given["newest_vote"], build_site.votes_feature.newest_vote(build_site.votes_archive_rows(store)))
            pages = {path.name: Page(path.read_text(encoding="utf-8")) for path in (Path(tmp) / "analysen").iterdir()}
        rows = next(recipe["rows"] for recipe in exported["recipes"] if recipe["id"] == "r7-politikfelder-jahre")
        self.assertTrue(rows)

        def german(value: float) -> str:
            return f"{value:.1f}".replace(".", ",")

        def table(page: Page, index: int) -> dict[tuple[str, str], str]:
            """(row name, period as its column names it) -> cell."""
            found = page.select("table")[index]
            head = [cell.text() for cell in found.select("thead")[0].select("th")][1:]
            return {(row.select("th")[0].text(), column): cell.text()
                    for row in found.select("tbody")[0].select("tr") for column, cell in zip(head, row.select("td"), strict=True)}

        names = {"untagged": "Ohne Politikfeld"}
        overview = table(pages["politikfelder.html"], 0)
        topics = {"Wirtschaft & Finanzen": "politikfelder-wirtschaft-finanzen.html", "Soziales": "politikfelder-soziales.html",
                  "untagged": "politikfelder-ohne-politikfeld.html"}
        self.assertEqual({row["politikfeld"] for row in rows}, set(topics))
        for row in rows:
            column = f"{row['jahr']} WP {row['wahlperiode']}"
            shares, counts = (table(pages[topics[row["politikfeld"]]], index) for index in (0, 1))
            with self.subTest(politikfeld=row["politikfeld"], fraktion=row["fraktion"], zeitraum=column):
                self.assertEqual(overview[names.get(row["politikfeld"], row["politikfeld"]), column], german(row["plenum_zeichen_geteilt_prozent"]))
                self.assertEqual(shares["Ganzes Plenum", column], german(row["plenum_zeichen_geteilt_prozent"]))
                self.assertEqual(shares[row["fraktion"], column].rstrip("*"), german(row["anteil_zeichen_geteilt_prozent"]))
                self.assertEqual(counts[row["fraktion"], column], f"{row['reden']} von {row['reden_gruppe']}")
                same = [other for other in rows if (other["politikfeld"], other["wahlperiode"], other["jahr"]) == (row["politikfeld"], row["wahlperiode"], row["jahr"])]
                self.assertEqual(counts["Ganzes Plenum", column], f"{sum(other['reden'] for other in same)} von {sum(other['reden_gruppe'] for other in same)}")
        # And nothing beyond r7: every other cell says that the group gave no Rede.
        groups = {(row["fraktion"], f"{row['jahr']} WP {row['wahlperiode']}") for row in rows}
        for cell, text in table(pages["politikfelder-soziales.html"], 0).items():
            if cell[0] != "Ganzes Plenum" and cell not in groups:
                self.assertEqual(text, "keine", cell)

    def test_the_seats_order_the_groups_of_the_newest_wahlperiode_first(self) -> None:
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript("""
            CREATE TABLE parties(id TEXT, name TEXT); CREATE TABLE party_seats(party_id TEXT, wahlperiode INT, valid_from TEXT, seats INT);
            INSERT INTO parties VALUES ('a','AfD'),('f','FDP'),('s','SPD');
            INSERT INTO party_seats VALUES ('s',20,'2021-10-26',206),('a',20,'2021-10-26',83),('f',20,'2021-10-26',92),
                ('a',21,'2025-03-25',152),('s',21,'2025-03-25',120);""")
        self.assertEqual(site_store.seat_order(conn), ["AfD", "SPD", "FDP"])


def write_browser_fixture(directory: Path) -> None:
    static.write(directory)
    title = "Beratung des Antrags der Fraktion der AfD Donaudampfschifffahrtsgesellschaftskapitänsmützenverordnung und weitere Vorhaben ohne Aufschub"
    debates = [fixture.r12_row("Energie & Klima", 21, 2026, rang, "21/84", rang, ueberschrift=title) for rang in range(1, 6)]
    build_site.write_analysen_pages(directory, manifest(fixture.rows(), debates=debates), ["SPD", "FDP", "Gruppe BSW"], PLACES)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser-fixture":
        write_browser_fixture(Path(sys.argv[2]))
    else:
        unittest.main()
