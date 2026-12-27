"""votes/index.html on the shared layer (docs/plans/render-layer-and-order.md, step 2)."""
from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _site_store_fixture
from _page import Page
from _support import FIXTURES

import build_site
from render import static
from render.shell import Sitting


def fixture_rows() -> list[dict[str, Any]]:
    report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
    return _site_store_fixture.archive_rows([{"report": report, "page_path": Path("plenarprotokoll-20-999.html")}])


def row(**changes: Any) -> dict[str, Any]:
    """The fixture's first vote as an archive row, with fields of the row or of its vote replaced."""
    base = copy.deepcopy(fixture_rows()[0])
    for key, value in changes.items():
        (base if key in base else base["vote"])[key] = value
    return base


def render(*rows: dict[str, Any], newest: Any = None) -> Page:
    return Page(_site_store_fixture.archive_page(list(rows), newest))


class FrameTests(unittest.TestCase):
    # Value: protects=the archive uses the shared stylesheet and script alone and marks itself in the navigation; fails_when=an inline style or a page script of its own comes back beside site.css, or the page loses its place in the nav; why_new=first page on the shared layer; seam=none
    def test_the_page_uses_the_shared_layer_and_carries_no_css_or_filter_script_of_its_own(self) -> None:
        page = render(row())
        self.assertEqual(page.select("style"), [])
        self.assertEqual(len(page.select('link[rel="stylesheet"]')), 1)
        self.assertRegex(page.select('link[rel="stylesheet"]')[0].attrs["href"], r"^\.\./assets/site\.[0-9a-f]{12}\.css$")
        self.assertEqual([link.text() for nav in page.select(".site-nav") for link in nav.select('a[aria-current="page"]')], ["Abstimmungen"])
        self.assertEqual([heading.text() for heading in page.select("h1")], ["Abstimmungen"])
        self.assertIn("nicht jede Sitzung des DIP", page.select("footer")[0].text())

    # Value: protects=the Stand line names the newest Sitzung of the store, which can be weeks after the newest vote; fails_when=it takes the newest vote's date, sorts 21/9 after 21/10, or a build without a store invents one; why_new=no page showed a Stand line before; seam=none
    def test_the_stand_line_names_the_newest_sitting_of_the_store_not_the_newest_vote(self) -> None:
        self.assertEqual(render(row(), newest=Sitting("21/116", "2026-12-11")).select(".stand")[0].text(),
                         "lokaler Build · neueste Sitzung 21/116 vom 11.12.2026")
        self.assertEqual(render(row()).select(".stand")[0].text(), "lokaler Build")

        def sitting(number: str, day: str) -> dict[str, Any]:
            return {"report": {"protocol": {"dokumentnummer": number, "datum": day}, "agenda_items": []}, "page_path": Path("x.html")}

        with tempfile.TemporaryDirectory() as tmp:
            store = _site_store_fixture.build_site_store(Path(tmp) / "site", _site_store_fixture.persistable(
                [sitting("21/10", "2026-06-11"), sitting("21/9", "2026-06-11"), sitting("20/200", "2024-01-01")]))
            self.assertEqual(build_site.read_sitting_rows(store, date(2026, 12, 22)).newest, Sitting("21/10", "2026-06-11"))
            self.assertIsNone(build_site.read_sitting_rows(Path(tmp) / "missing.sqlite", date(2026, 12, 22)).newest)

    # Value: protects=a protocol date with a time behind it does not stop the build at the Stand line; fails_when=SittingRows.newest hands on the raw value, which shell.stand_line refuses; why_new=the Stand line is the first reader that parses the stored date strictly; seam=none; no_claim=an unreadable date, which persist refuses
    def test_a_protocol_date_with_a_time_is_cut_to_its_day(self) -> None:
        entry = {"report": {"protocol": {"dokumentnummer": "21/2", "datum": "2026-06-11T00:00:00"}, "agenda_items": []}, "page_path": Path("x.html")}
        with tempfile.TemporaryDirectory() as tmp:
            store = _site_store_fixture.build_site_store(Path(tmp) / "site", _site_store_fixture.persistable([entry]))
            self.assertEqual(build_site.read_sitting_rows(store, date(2026, 12, 22)).newest, Sitting("21/2", "2026-06-11"))


class RowTests(unittest.TestCase):
    # Value: protects=a vote date prints as its day, whatever stands behind it, and an unreadable one as "ohne Datum"; fails_when=the row component gets the raw value and stops the build; why_new=the shared row parses the date strictly, the old page printed it; seam=none
    def test_an_odd_vote_date_prints_its_day_or_that_it_is_missing(self) -> None:
        timed, unreadable = render(row(date="2026-06-10T00:00:00"), row(date="2026-13-45")).select("[data-row]")
        self.assertEqual([(time.attrs["datetime"], time.text()) for time in timed.select("time")], [("2026-06-10", "10.06.2026")])
        self.assertIn("ohne Datum", unreadable.text())

    # Value: protects=source text in a title, type, Politikfeld, Fraktion name or document number prints as text; fails_when=a field reaches the page through trusted() or an unescaped attribute; why_new=the page moved to the markup kit; seam=none
    def test_hostile_source_text_stays_text(self) -> None:
        evil = '"\'><script>alert(1)</script>{x}'
        hostile = row(title=evil, procedure_type=evil, document_numbers=[evil], politikfelder=[evil], fraction_positions={evil: "yes"})
        page = render(hostile)
        self.assertEqual([script.text() for script in page.select("script") if "alert" in script.text()], [])
        self.assertEqual(page.select("h3.vrow-title")[0].select("a")[0].text(), evil)
        self.assertEqual(json.loads(page.data("data-fraktion-positions")[0]), {evil: "yes"})
        self.assertEqual(page.data("data-fraktion-chip"), [evil])
        self.assertEqual(page.select("[data-row]")[0].text().count(evil), 4)

    # Value: protects=every class the page prints is styled, the ones features.votes emits included; fails_when=a legacy helper gains or renames a class site.css does not know; why_new=converted pages no longer carry the helper's CSS (render plan L2); seam=none; no_claim=how the rule looks
    def test_every_class_has_a_rule_in_the_shared_stylesheet(self) -> None:
        css = (Path(static.SOURCE) / "site.css").read_text(encoding="utf-8")
        votes = [row(application_result="accepted", result_source="official"), row(application_result="rejected", result_source="derived"),
                 row(application_result=None, abweichler=3, politikfelder=["Verkehr"], document_numbers=["1/1"])]
        used = {name for value in render(*votes).data("class") for name in value.split()}
        # Read by scripts/compare_page_content.py, drawn like every result: the word carries it.
        # The list around the Drucksachen is no box: they run on in their sentence.
        unstyled = {"vote-result-accepted", "vote-result-rejected", "vote-result-derived", "doc-link-list"}
        self.assertLessEqual(unstyled, used)
        self.assertEqual({name for name in used - unstyled if not re.search(rf"\.{re.escape(name)}(?![\w-])", css)}, set())


class FilterTests(unittest.TestCase):
    # Value: protects=the reader is told what the list holds and how each filter counts, the inverted votes included; fails_when=the intro, a filter's label or a filter's note goes missing or loses its rule; why_new=nothing read these sentences; seam=none
    def test_the_intro_and_each_filter_say_what_they_count(self) -> None:
        page = render(row(politikfelder=["Verkehr"], fraction_positions={"SPD": "yes"}))
        self.assertIn("Jede namentliche Abstimmung der erfassten Sitzungen, neueste zuerst.", page.text())
        feld, fraktion = [group.text() for group in page.select(".filter")]
        self.assertIn("Nach Politikfeld", feld)
        # Outside the filters, which are gone without JavaScript and in print, while the rows keep their Politikfelder.
        self.assertNotIn("DIP-Sachgebiet", feld)
        self.assertIn("DIP-Sachgebiet des Vorgangs", page.text())
        self.assertNotIn("DIP-Sachgebiet", render(row(politikfelder=["untagged"], fraction_positions={"SPD": "yes"})).text())
        self.assertIn("Nach Fraktion (Ja-Mehrheit)", fraktion)
        self.assertIn("Bei Ablehnungsempfehlungen zählt stattdessen die Nein-Mehrheit als Unterstützung des Antrags.", fraktion)

    # Value: protects=a filter that matches nothing says so and offers a way back that works without script; fails_when=the note shows before a filter is set, or its link keeps the filter; why_new=DESIGN.md Gap table, "Filter matches nothing"; seam=none
    def test_no_match_is_a_gap_with_a_link_to_the_unfiltered_list(self) -> None:
        (empty,) = render(row()).select("[data-no-results]")
        self.assertIn("hidden", empty.attrs)
        self.assertIn("Keine Abstimmungen für die gewählte Auswahl", empty.text())
        self.assertEqual([(link.text(), link.attrs["href"]) for link in empty.select("a")], [("Auswahl aufheben", "index.html")])


if __name__ == "__main__":
    unittest.main()
