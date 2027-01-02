"""index.html, the door to both angles (``render/pages/home.py``)."""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: puts scripts/ on sys.path
import _analysen_fixture as fixture
import analyses
import test_build_site as page_tests
from _render_page import Element, parse
from _sittings import landing, sitting
from render import static
from render.pages.politikfelder import Source
from render.components import charts
from render.components.doors import Spark, sparks
from render.shell import Sitting
from test_build_site import coverage_of

ORDER = ("SPD", "FDP", "Gruppe BSW")
VOTE = {"vote": page_tests.WeekRadarPageTests.VOTE, "href": "../protocols/plenarprotokoll-21-83.html#vote-7"}
CALENDAR = {"version": 1, "years": {"2026": [["2026-12-07", "2026-12-11"], ["2026-12-14", "2026-12-18"]]}}


def home(rows: list[Any], **kwargs: Any) -> Element:
    return parse(landing(rows, **kwargs))


def latest(page: Element) -> list[str]:
    return [row.text() for row in page.one(id="zuletzt").all("li", class_="vrow")]


class DoorTests(unittest.TestCase):
    # Value: protects=the two doors come first and alike, each with its link, one sentence and one piece of what stands behind it; fails_when=a third door, a list of all areas or the latest rows stand above them, or a door loses its link; why_new=DESIGN.md "Home" weights both angles equally; seam=home.page
    def test_two_equal_doors_then_the_latest_rows(self) -> None:
        page = home([sitting("21/84")], newest_vote=VOTE, analysis=analyses.politikfelder(fixture.rows(), ORDER))
        doors = page.one(data_component="doors").all("section", class_="door")
        self.assertEqual([(door.one("h2").text(), door.one("h2").one("a")["href"]) for door in doors],
                         [("Aktuell", "puls.html"), ("Analysen", "analysen/index.html")])
        self.assertEqual([len(door.all("p", class_="door-what")) for door in doors], [1, 1])
        lead = doors[0].one(data_component="vote-lead")
        self.assertIn("Letzte namentliche Abstimmung: 11.06.2026 Angenommen", lead.text())
        self.assertEqual(lead.one("a")["href"], "protocols/plenarprotokoll-21-83.html#vote-7")
        self.assertEqual([heading.text() for heading in page.all("h2")], ["Aktuell", "Analysen", "Zuletzt"])

    # Value: protects=the question names the Politikfeld with the largest share of the newest full year, and every Fraktion with a value of that year stands beside it with the share its own page shows; fails_when=a fixed or hand-picked field, a group of an earlier Bundestag or the Bundesregierung stands there, or a year is another than the one printed; why_new=one Fraktion or one topic of our choice would pick a side on the start page; seam=home.page
    def test_the_analysis_shows_the_largest_politikfeld_for_every_fraktion(self) -> None:
        analysis = analyses.politikfelder(fixture.rows(), ORDER)
        last = analysis.latest(analysis.topics[0].plenary)
        largest = max((topic for topic in analysis.topics if topic.name != "untagged" and topic.plenary.values[last] is not None),
                      key=lambda topic: topic.plenary.values[last].share)
        door = home([sitting("21/84")], analysis=analysis).one(data_component="doors").all("section", class_="door")[1]
        self.assertIn(f"Anteil von {largest.name} an den Reden jeder Fraktion", door.one("h3").text())
        self.assertRegex(door.one("h3").one("a")["href"], r"^analysen/politikfelder-[a-z-]+\.html$")
        shown = [item.text() for item in door.one(data_component="sparks").all("li")]
        expected = [f"{series.name} {series.values[last].share:.1f} % {analysis.periods[last].year}".replace(".", ",")
                    for series in largest.panels if series.name != "Bundesregierung" and analysis.latest(series) == last]
        self.assertTrue(expected)
        self.assertEqual(shown, expected)
        self.assertNotIn("FDP", door.text())

    def test_without_a_vote_or_figures_each_door_says_so(self) -> None:
        for analysis in (None, analyses.politikfelder([], ORDER)):
            doors = home([], analysis=analysis).one(data_component="doors").all("section", class_="door")
            self.assertIn("Keine namentliche Abstimmung", doors[0].text())
            self.assertIn("Keine Zahlen in diesem Build", doors[1].text())

    def test_lines_share_a_scale_from_zero_and_break_where_the_analysis_does(self) -> None:
        full = lambda value: charts.Point(value, charts.FULL)  # noqa: E731
        drawn = parse(sparks([
            Spark("SPD", charts.Line([full(10.0), full(20.0), None, full(5.0)], [(0, 1)]), "5,0 %", "2026"),
            Spark("AfD", charts.Line([full(0.0), full(10.0), None, None], [(0, 1)]), "10,0 %", "2026"),
        ]))
        self.assertEqual([[(line["x1"], line["y1"], line["x2"], line["y2"]) for line in item.all("line")] for item in drawn.all("li")],
                         [[("12.5", "12.0", "37.5", "1.0")], [("12.5", "23.0", "37.5", "12.0")]])


    # Value: protects=the field is the one with the largest share of the newest year with enough Sitzungen, compared within that one year; fails_when=the smallest or first field is taken, or a field without a Rede in that year wins with an older value; why_new=the shared fixture holds one field, so any choice passed; seam=home.page
    def test_the_fields_are_compared_within_the_newest_year(self) -> None:
        def lead(**plenary: list[float | None]) -> str:
            shares = {name: {"SPD": [None if value is None else (value, 500) for value in values]} for name, values in plenary.items()}
            rows = fixture.r7_rows((fixture.period(21, 2026), fixture.period(21, 2027)), shares, plenary)
            return home([], analysis=analyses.politikfelder(rows, ORDER)).one("h3", class_="door-lead").text()
        self.assertIn("Anteil von Soziales", lead(Inneres=[20.0, 9.0], Soziales=[10.0, 15.0], Verkehr=[5.0, 7.0]))
        self.assertIn("Anteil von Soziales", lead(Inneres=[40.0, None], Soziales=[10.0, 15.0]))

    # Value: protects=the note under the lines is true: the years it names are the years drawn, it says how far the figures reach and from which release they are, and that parts are missing; fails_when=a short first year that no line shows opens the range, a running year reads as a whole one, or figures of a release stand under the newest Sitzung of the local store without a word; why_new=landing review, 2027-01-02: "2013 bis 2026" over lines from 2014; seam=home.page
    def test_the_note_names_the_years_drawn_and_how_far_the_figures_reach(self) -> None:
        def note(source: Source | None, periods: Any = fixture.PERIODS) -> str:
            rows = [row for row in fixture.rows() if (row["wahlperiode"], row["jahr"]) in {(p["wahlperiode"], p["jahr"]) for p in periods}]
            door = home([sitting("21/141", "2027-07-02")], analysis=analyses.politikfelder(rows, ORDER), analysis_source=source)
            return door.one(data_component="doors").all("p", class_="note")[-1].text()
        local = Source("lokaler Export", "20/80", "21/140", "2027-06-30", local=True)
        text = note(local)
        self.assertIn("Textlänge der eigenen Reden, 2023 bis 2027.", text)
        self.assertIn("Die Zahlen reichen bis zur Sitzung 21/140 vom 30.06.2027.", text)
        self.assertIn("Von einigen Jahren fehlen Teile", text)
        self.assertIn("bis zur Sitzung 21/140 vom 30.06.2027 (Release 2027.07.01).", note(local._replace(label="Release 2027.07.01", local=False)))
        # 2025 has 7 Sitzungen in this Wahlperiode, so no line starts there.
        self.assertIn("eigenen Reden, 2026 bis 2027.", note(local, fixture.PERIODS[3:]))
        self.assertIn("eigenen Reden, 2027.", note(local, fixture.PERIODS[5:]))
        self.assertNotIn("fehlen Teile", note(local, fixture.PERIODS[4:]))
        # The first Sitzungen of 2028 are in the export, but a year is shown from 20 Sitzungen on.
        early, newer = local._replace(last="21/142", last_day="2028-01-14"), "Neuere Sitzungen sind noch nicht gezeigt: Ein Jahr zählt ab 20 Sitzungen einer Wahlperiode."
        self.assertIn(newer, note(early))
        self.assertNotIn("reichen bis", note(early))
        self.assertIn(f"{newer} Stand der Zahlen: Release 2028.01.15.", note(early._replace(label="Release 2028.01.15", local=False)))
        # An election year: the old Wahlperiode is shown, the new one has 7 Sitzungen in the same year.
        rows = fixture.r7_rows((fixture.period(20, 2025), fixture.period(21, 2025, sitzungen=7)), {"Soziales": {"SPD": [(10.0, 500), (9.0, 500)]}}, {"Soziales": [10.0, 9.0]})
        elected = home([], analysis=analyses.politikfelder(rows, ORDER), analysis_source=local._replace(last="21/7", last_day="2025-06-05"))
        self.assertIn(newer, elected.one(data_component="doors").all("p", class_="note")[-1].text())

    # Value: protects=a small store says why the question has no answer; fails_when=it denies figures that the analysis page shows; why_new=landing review, 2027-01-02; seam=home.page
    def test_without_a_year_of_enough_sitzungen_the_door_says_so(self) -> None:
        rows = [row for row in fixture.rows() if (row["wahlperiode"], row["jahr"]) == (21, 2025)]
        door = home([], analysis=analyses.politikfelder(rows, ORDER)).one(data_component="doors").all("section", class_="door")[1]
        self.assertIn("mindestens 20 Sitzungen", door.text())
        self.assertNotIn("keine Zahlen", door.text().lower())
        self.assertEqual(door.one("div", class_="gap").one("a")["href"], "analysen/politikfelder.html")


class LatestTests(unittest.TestCase):
    # Value: protects=the counts of a Sitzung whose Protokolldatei stops early are marked as such; fails_when=they stand there as those of the whole Sitzung; why_new=landing review, 2027-01-02: 21/118 read "147 Reden", 62 later ones were missing; seam=home.page
    def test_a_cut_protokoll_marks_its_counts(self) -> None:
        note = "Die Protokolldatei endet vorzeitig; was danach kam, ist nicht mitgezählt."
        for cut in (True, False):
            with self.subTest(cut=cut):
                self.assertEqual(note in latest(home([sitting("21/118", items=[("1", "x", 2)], cut=cut)]))[1], cut)

    def test_the_week_and_the_sitting_stand_with_their_date_first(self) -> None:
        page = home([sitting("21/70", "2026-05-20"), sitting("21/83", "2026-06-11"), sitting("21/84", items=[("1", "x", 2), ("2", "y", 1)])],
                    coverage=coverage_of({"21/83": "2026-06-11", "21/84": "2026-06-12"}, {}), newest=Sitting("21/84", "2026-06-12"))
        self.assertEqual(latest(page), [
            "12.06.2026 Letzte Sitzungswoche: KW 24/2026 2 Sitzungen · 11.–12. Juni 2026",
            "12.06.2026 Letzte Sitzung: 21/84 2 Tagesordnungspunkte · 3 Reden"])
        self.assertEqual([row.one("h3").one("a")["href"] for row in page.one(id="zuletzt").all("li", class_="vrow")],
                         ["puls.html", "protocols/plenarprotokoll-21-84.html"])
        self.assertIn("neueste Sitzung 21/84 vom 12.06.2026", page.text())

    def test_without_a_dated_sitting_no_week_is_promised(self) -> None:
        self.assertIn("Noch keine Sitzung", home([]).one(id="zuletzt").text())
        for day in (None, "invalid"):
            with self.subTest(day=day):
                page = home([sitting("21/85", day)])
                [row] = latest(page)
                self.assertIn("Letzte Sitzung: 21/85", row)
                self.assertNotIn("Sitzungswoche:", page.one(id="zuletzt").text())
                self.assertIn("1 Sitzung ohne Datum zählt zu keiner Sitzungswoche.", page.text())
                with self.assertRaises(ValueError):
                    landing([sitting("21/85", day)], week=(2026, 1))

    def test_a_week_over_new_year_keeps_its_own_number(self) -> None:
        rows = [sitting("21/100", "2027-01-01"), sitting("21/101", None)]
        page = home(rows, coverage=coverage_of({"21/100": "2027-01-01"}, {}))
        self.assertIn("Letzte Sitzungswoche: KW 53/2026 1 Sitzung · 1. Januar 2027", latest(page)[0])
        self.assertIn("1 Sitzung ohne Datum zählt zu keiner Sitzungswoche.", page.text())

    # Value: protects=the start page's week line names the week's missing Sitzungen; fails_when=an incomplete week, or a build without a catalogue, prints the bare count, or a gap in another week reaches the line; why_new=TODOS "Sitzungen without a Dossier" part 3; seam=home.page
    def test_the_week_names_its_missing_sitzungen(self) -> None:
        week = {"21/115": "2026-12-10", "21/116": "2026-12-11"}  # KW 50
        gap, elsewhere = {"21/114": "2026-12-09"}, {"21/113": "2026-12-03"}
        only = "(nur Sitzungen mit Dossier)"
        for today, missing, expected in (
            (date(2026, 12, 22), gap, f"2 von 3 Sitzungen {only}"),
            (date(2026, 12, 22), None, f"2 Sitzungen {only}"),
            (date(2026, 12, 22), elsewhere, "2 Sitzungen"),
            (date(2026, 12, 13), gap, f"2 von 3 Sitzungen {only}"),
            (date(2026, 12, 13), {}, "2 Sitzungen"),
        ):
            with self.subTest(today=today, missing=missing):
                page = home([sitting(number, day) for number, day in week.items()], coverage=coverage_of(week, missing, today))
                self.assertIn(f"KW 50/2026 {expected} · 10.", latest(page)[0])

    # Value: protects=the start page says so when its week is planned to go on; fails_when=an unfinished week stands there as a whole one, a finished one or a build without a calendar claims a plan, or one of the five words of DESIGN.md "Aktuell never promises today" comes back; why_new="bisher erfasst" and "Woche läuft" marked the state by the build date; seam=home.page
    def test_an_unfinished_week_says_what_is_planned(self) -> None:
        week = {"21/115": "2026-12-09", "21/116": "2026-12-10"}  # KW 50
        note = "Geplant ist die Sitzungswoche bis 11. Dezember 2026, die neueste ausgewertete Sitzung ist vom 10.12.2026."
        finished = {**week, "21/117": "2026-12-11"}
        for days, cache, expected in ((week, CALENDAR, True), (finished, CALENDAR, False), (week, None, False)):
            with self.subTest(days=len(days), calendar=bool(cache)):
                text = home([sitting(number, day) for number, day in days.items()], coverage=coverage_of(days, {}), sitzungskalender_cache=cache).text()
                self.assertEqual(note in text, expected)
                self.assertEqual("Geplant ist" in text, expected)
                self.assertNotRegex(text, r"(?i)\b(heute|gerade|jetzt|läuft|bisher)\b")

    # Value: protects=the start page and Aktuell head a week chosen with --week alike; fails_when=the newest week, named with --week, is "Ausgewählte" on one page and "Letzte" on the other; why_new=README states one rule for both; seam=home.page
    def test_the_newest_week_is_the_last_one_even_when_chosen(self) -> None:
        rows = [sitting("21/84", "2026-06-12"), sitting("21/115", "2026-12-10")]
        for week, heading in ((None, "Letzte Sitzungswoche: KW 50/2026"), ((2026, 50), "Letzte Sitzungswoche: KW 50/2026"),
                              ((2026, 24), "Ausgewählte Sitzungswoche: KW 24/2026")):
            with self.subTest(week=week):
                self.assertIn(heading, latest(home(rows, week=week))[0])

    # Value: protects=the next planned week and the weeks that are not evaluated stand on the start page too; fails_when=a store whose newest planned week has no Dossier shows its last one without a word; why_new=TODOS "Aktuell and the start page", item 3; seam=home.page
    def test_the_next_planned_week_and_the_dataset_follow_the_rows(self) -> None:
        rows = [sitting("21/84", "2026-12-04")]
        part = home(rows, today=date(2026, 12, 13), sitzungskalender_cache=CALENDAR, database_page_href="database.html").one(id="zuletzt")
        self.assertIn("Nächste geplante Sitzungswoche: 14.–18. Dezember 2026 (KW 51), laut Sitzungskalender. "
                      "Seit KW 49 ist 1 geplante Sitzungswoche vergangen, die hier noch nicht ausgewertet ist.", part.text())
        self.assertEqual(part.all("a")[-1]["href"], "database.html")
        self.assertNotIn("database.html", [link["href"] for link in home(rows).one(id="zuletzt").all("a")])


def write_browser_fixture(output: Path) -> None:
    static.write(output)
    analysis = analyses.politikfelder(fixture.rows(), ORDER)
    for name, markup in (
        ("full", landing([sitting("21/83", "2026-12-10"), sitting("21/84", "2026-12-11")], newest_vote=VOTE, analysis=analysis,
                         newest=Sitting("21/84", "2026-12-11"), sitzungskalender_cache=CALENDAR, database_page_href="database.html")),
        ("empty", landing([])),
    ):
        (output / f"{name}.html").write_text(markup, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser-fixture":
        write_browser_fixture(Path(sys.argv[2]))
    else:
        unittest.main()
