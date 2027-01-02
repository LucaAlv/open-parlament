"""The page of the participation in namentliche Abstimmungen (analysen/praesenz.html), read back as a visitor's browser does."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import analyses
import build_site
from _page import Page
from render import static
from render.components import charts

RECIPE = "r17-beteiligung-sitzungen"
#: Only 21/3 has a Dossier in this build.
PLACES = {"ai-1": ("21/3", 1)}


def r17(wahlperiode: int, number: int, groups: dict[str, tuple[int, int, float]], *, votes: int = 1, date: str | None = "2031-03-01") -> list[dict[str, Any]]:
    """The rows of one Sitzung: group -> members with a Stimme, members, average."""
    return [{"wahlperiode": wahlperiode, "sitzung": f"{wahlperiode}/{number}", "datum": date, "fraktion": group, "abstimmungen": votes,
             "mitglieder": members, "mit_stimme": cast, "anteil_prozent": round(100 * cast / members, 1), "schnitt_10_sitzungen_prozent": average}
            for group, (cast, members, average) in groups.items()]


def rows() -> list[dict[str, Any]]:
    """WP 20 with twelve Sitzungen of the FDP and the SPD, WP 21 with three of the SPD and a Gruppe of ten."""
    found = []
    for number in range(1, 13):
        found += r17(20, number, {"FDP": (60, 80, 70.0 + number), "SPD": (160, 200, 80.0)}, date=f"2024-02-{number:02d}")
    found += r17(21, 3, {"SPD": (90, 120, 75.0), "Gruppe BSW": (1, 10, 10.0)}, date="2026-05-06")
    found += r17(21, 9, {"SPD": (120, 120, 87.5), "Gruppe BSW": (10, 10, 55.0)}, votes=4, date="2026-07-08T00:00:00")
    found += r17(21, 10, {"SPD": (118, 120, 91.1), "Gruppe BSW": (0, 10, 36.7)}, date=None)
    # A reader of the rows must not rely on their order.
    return list(reversed(found))


def manifest(found: list[dict[str, Any]]) -> dict[str, Any]:
    return {"tag": "local", "protocols": {"count": 9, "first": "20/1", "from": "2024-02-01", "last": "21/12", "to": "2026-07-10"},
            "recipes": [{"id": RECIPE, "rows": found}]}


class FiguresTests(unittest.TestCase):
    def setUp(self) -> None:
        found = analyses.beteiligung(rows(), ["SPD", "Gruppe BSW"])
        assert found is not None
        self.analysis = found
        self.groups = {group.name: group for group in found.groups}

    def test_sittings_run_by_number_from_the_oldest(self) -> None:
        self.assertEqual([sitting.number for sitting in self.analysis.sittings][-5:], ["20/11", "20/12", "21/3", "21/9", "21/10"])

    def test_groups_follow_the_seats_and_former_ones_by_name(self) -> None:
        self.assertEqual(list(self.groups), ["SPD", "Gruppe BSW", "FDP"])

    def test_the_average_starts_with_the_tenth_sitting_of_a_wahlperiode(self) -> None:
        averages = [None if value is None else value.average for value in self.groups["FDP"].values]
        self.assertEqual(averages, [None] * 9 + [80.0, 81.0, 82.0] + [None] * 3)
        self.assertEqual([value.average for value in self.groups["SPD"].values if value][-3:], [None] * 3)

    def test_a_whole_wahlperiode_weighs_members_and_not_sittings(self) -> None:
        self.assertEqual(self.groups["Gruppe BSW"].terms, {21: analyses.TermShare(36.7, 3)})
        self.assertEqual(self.groups["SPD"].terms, {20: analyses.TermShare(80.0, 12), 21: analyses.TermShare(91.1, 3)})

    def test_more_votes_in_a_sitting_are_compared_with_one(self) -> None:
        # One vote: 20/1 to 20/12, 21/3 and 21/10; three or more: 21/9.
        self.assertEqual(self.analysis.by_votes, (round(100 * (12 * 220 + 91 + 118) / (12 * 280 + 130 + 130), 1), 100.0))
        only_one = analyses.beteiligung(r17(21, 1, {"SPD": (1, 2, 50.0)}), [])
        assert only_one is not None
        self.assertIsNone(only_one.by_votes)

    def test_no_rows_give_no_analysis(self) -> None:
        self.assertIsNone(analyses.beteiligung([], ["SPD"]))


class CurveTests(unittest.TestCase):
    """A line over more periods than marks have room for."""

    def drawing(self, panel: charts.Panel) -> Page:
        return Page(charts.panels(charts.Axis(["a", "b", "c", "d"], [(0, "WP 20"), (2, "WP 21")], (0, 50, 100)), [panel]))

    def test_each_run_is_one_path_and_the_single_values_another(self) -> None:
        page = self.drawing(charts.Panel(
            "SPD", charts.Curve([(0, [50.0, 100.0]), (3, [0.0])]), [charts.Curve([(1, [50.0, 50.0])])], None, ["1", "2", "3", "4"], "Bild",
            dots=[100.0, None, 0.0, None]))
        x = [charts.LEFT + (index + 0.5) * (charts.WIDTH - charts.LEFT - charts.RIGHT) / 4 for index in range(4)]
        top, bottom = charts.TOP, charts.HEIGHT - charts.BOTTOM
        middle = (top + bottom) / 2
        at = lambda index, y: f"{charts._n(x[index])} {charts._n(y)}"
        self.assertEqual([path.attrs["d"] for path in page.select("path.line")], [f"M{at(0, middle)}L{at(1, top)}M{at(3, bottom)}h0"])
        self.assertEqual([path.attrs["d"] for path in page.select("path.ghost")], [f"M{at(1, middle)}L{at(2, middle)}"])
        self.assertEqual([path.attrs["d"] for path in page.select("path.dots")], [f"M{at(0, top)}h0M{at(2, bottom)}h0"])
        self.assertFalse(page.select("circle"))

    def test_a_value_per_period_or_none(self) -> None:
        for broken in ({"line": charts.Curve([(3, [1.0, 2.0])]), "dots": ()}, {"line": charts.Curve([]), "dots": [1.0]}):
            with self.subTest(broken), self.assertRaises(ValueError):
                self.drawing(charts.Panel("SPD", broken["line"], [], None, ["1", "2", "3", "4"], "Bild", dots=broken["dots"]))


class PageTests(unittest.TestCase):
    def write(self, source: dict[str, Any] | None) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        build_site.write_analysen_pages(Path(directory.name), source, ("SPD", "Gruppe BSW"), PLACES)
        return Path(directory.name) / "analysen"

    def page(self, source: dict[str, Any] | None) -> Page:
        return Page((self.write(source) / "praesenz.html").read_text(encoding="utf-8"))

    def test_the_index_leads_to_the_page(self) -> None:
        self.assertIn("praesenz.html", Page((self.write(manifest(rows())) / "index.html").read_text(encoding="utf-8")).links())

    def test_without_rows_the_page_says_what_is_missing(self) -> None:
        for source in (None, manifest([])):
            page = self.page(source)
            self.assertIn("Keine Zahlen in diesem Build", page.text())
            self.assertIn("../database.html", page.links())
            self.assertFalse(page.select("svg"))

    def test_the_page_says_first_what_a_stimme_is_not(self) -> None:
        text = self.page(manifest(rows())).text()
        for sentence in ("Eine Stimme ist keine Anwesenheit", "Sitzungen ohne namentliche Abstimmung haben keinen Punkt", "nicht abgerufen werden konnten"):
            self.assertLess(text.index(sentence), text.index("Sitzung für Sitzung"))

    def test_each_group_has_a_panel_with_its_whole_wahlperiode(self) -> None:
        panels = self.page(manifest(rows())).select("figure")
        self.assertEqual([panel.select("h3")[0].text() for panel in panels], ["SPD", "Gruppe BSW", "FDP"])
        self.assertEqual([" ".join(panel.select(".panel-latest")[0].text().split()) for panel in panels], [
            "91,1 % WP 21", "36,7 % WP 21", "75,0 % WP 20 letzte 10 Sitzungen: 82,0 %"])
        self.assertEqual(panels[0].attrs["class"], "panel f-spd")

    def test_the_tooltip_names_share_and_average(self) -> None:
        page = self.page(manifest(rows()))
        periods = json.loads(page.select("[data-periods]")[0].attrs["data-periods"])
        readings = [json.loads(panel.attrs["data-readings"]) for panel in page.select("figure")]
        self.assertEqual(periods[-4:], ["12.02.2024", "06.05.2026", "08.07.2026", "Sitzung 21/10"])
        self.assertEqual(readings[2][8:13], ["75,0 %", "75,0 %, Schnitt 80,0 %", "75,0 %, Schnitt 81,0 %", "75,0 %, Schnitt 82,0 %", "keine unter diesem Namen"])

    def test_the_tables_hold_every_value(self) -> None:
        page = self.page(manifest(rows()))
        terms, newest, older, averages = page.select("table")
        cells = lambda table: [[cell.text() for cell in [*row.select("th"), *row.select("td")]] for row in table.select("tbody")[0].select("tr")]
        self.assertEqual(cells(terms), [["SPD", "91,1", "80,0"], ["Gruppe BSW", "36,7", "keine"], ["FDP", "keine", "75,0"]])
        self.assertEqual(cells(newest), [
            ["21/10", "ohne Datum", "1", "98,3", "0,0"], ["21/9", "08.07.2026", "4", "100,0", "100,0"], ["21/3", "06.05.2026", "1", "75,0", "10,0"]])
        self.assertEqual(len(cells(older)), 12)
        # WP 21 has no tenth Sitzung yet, so only WP 20 has averages.
        self.assertEqual(cells(averages), [["20/12", "12.02.2024", "80,0", "82,0"], ["20/11", "11.02.2024", "80,0", "81,0"], ["20/10", "10.02.2024", "80,0", "80,0"]])
        self.assertEqual([link for link in newest.links() if "plenarprotokoll" in link], ["../protocols/plenarprotokoll-21-3.html"])

    def test_a_group_that_came_later_has_no_average_yet(self) -> None:
        found = []
        for number in range(1, 12):
            found += r17(20, number, {"SPD": (160, 200, 80.0), **({"Gruppe BSW": (5, 10, 50.0)} if number > 10 else {})})
        text = self.page(manifest(found)).select("table")[-1].select("tbody")[0].text()
        self.assertIn("noch keiner", text)

    def test_the_newest_wahlperiode_is_not_called_whole(self) -> None:
        text = self.page(manifest(rows())).text()
        self.assertNotIn("ganze", text.lower())
        self.assertIn("WP 21 bis zur Sitzung 21/10", text)

    def test_more_votes_are_said_to_help_only_where_they_did(self) -> None:
        found = r17(21, 1, {"SPD": (9, 10, 90.0)}) + r17(21, 2, {"SPD": (8, 10, 85.0)}, votes=3)
        self.assertNotIn("Mehr Abstimmungen", self.page(manifest(found)).text())

    def test_the_page_says_that_votes_can_be_missing(self) -> None:
        self.assertIn("nicht abgerufen werden konnten", self.page(manifest(rows())).text())

    def test_the_page_says_how_small_groups_and_many_votes_move_a_share(self) -> None:
        text = self.page(manifest(rows())).text()
        self.assertIn("In der Gruppe BSW mit 10 Mitgliedern macht eine Person 10 Prozentpunkte aus", text)
        self.assertIn("mit einer namentlichen Abstimmung gaben 78,7 % der Mitglieder eine Stimme ab, in Sitzungen mit drei oder mehr 100,0 %", text)

    def test_the_page_names_its_query_and_says_what_it_leaves_out(self) -> None:
        page = self.page(manifest(rows()))
        self.assertIn(f"../database.html#recipe-{RECIPE}-title", page.links())
        self.assertIn("wer entschuldigt war. Diese Liste wertet die Seite nicht aus", page.text())


def write_browser_fixture(directory: Path) -> None:
    """Four Wahlperioden at the size of the real ones, so the drawing and the tables are as full."""
    static.write(directory)
    names = {"CDU/CSU": 208, "AfD": 151, "SPD": 120, "BÜNDNIS 90/DIE GRÜNEN": 85, "Die Linke": 64}
    found = []
    for wahlperiode, count in ((18, 83), (19, 101), (20, 87), (21, 45)):
        groups = {**names, **({"FDP": 92, "Gruppe BSW": 10} if wahlperiode == 20 else {})}
        for number in range(1, count + 1):
            year, day = 2014 + 3 * (wahlperiode - 18) + number // 40, number % 28 + 1
            found += r17(wahlperiode, number, {name: (members - (number * 7 + index * 3) % (members // 3), members, 85.0 + (number + index) % 9)
                                               for index, (name, members) in enumerate(groups.items())}, votes=1 + number % 4, date=f"{year}-{number % 12 + 1:02d}-{day:02d}")
    build_site.write_analysen_pages(directory, manifest(found), list(names), PLACES)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser-fixture":
        write_browser_fixture(Path(sys.argv[2]))
    else:
        unittest.main()
