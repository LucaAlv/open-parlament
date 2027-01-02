"""tests/dossier_content_check.py finds what a page lost; it runs by hand on all Dossiers, here on one."""
from __future__ import annotations

import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _dossier_fixture as fixture
import _site_store_fixture as store_fixture
import build_site
import dossier_content_check as content
from compare_page_content import read_tree
from render.common import dossier_path

LONG_LINE = "<p>Ein Absatz von Otto Wiese, den nur seine Rede hält und sonst niemand.</p>"
MEMBER = '<li>Acker, Ada <p class="cast v-ja" data-component="cast"><i class="swatch v-ja" aria-hidden="true"></i><span>Ja</span></p></li>'
DOCUMENT = '<li><a href="https://dserver.bundestag.de/btd/21/001/2100114.pdf">21/114</a></li>'


class DossierContentCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        sitting = fixture.sitting()
        sitting["agenda_items"][0]["xml_speakers"][0] = fixture.rede(1, 1, "Otto Wiese", "Erster Absatz von Otto Wiese.", "Zweiter Absatz von Otto Wiese.",
                                                                     LONG_LINE.removeprefix("<p>").removesuffix("</p>"))
        path = store_fixture.build_site_store(Path(tmp.name) / "site", store_fixture.persistable([{"report": sitting}]))
        [stored] = build_site.StoredDossiers(path).values()
        cls.page = str(build_site.dossier_page.page(stored))
        cls.store = path
        cls.conn = sqlite3.connect(path)
        cls.conn.row_factory = sqlite3.Row
        cls.addClassCleanup(contextlib.closing(cls.conn).__exit__, None, None, None)

    def problems(self, page: str) -> list[str]:
        return content.problems(self.conn, "5005", read_tree(page))

    # Value: protects=a Dossier written from the store says everything the store holds of its Sitzung; fails_when=a block, a paragraph, a count
    #   or an id of the page goes; why_new=the page compare cannot see a lost paragraph where blocks move; seam=dossier.page
    def test_the_page_of_a_full_sitting_has_everything(self) -> None:
        self.assertEqual(self.problems(self.page), [])

    # Value: protects=the check names each kind of loss, so a green run over all Dossiers means something; fails_when=one of these losses
    #   passes; why_new=the check is the only proof for a change that moves blocks; seam=dossier_content_check.problems
    def test_each_kind_of_loss_is_found(self) -> None:
        paragraph = "<p>Zweiter Absatz von Otto Wiese.</p>"
        for change, old, new, said in (
            ("a lost paragraph", paragraph, "", "Rede ID1: its text is not there whole"),
            ("a paragraph printed twice", paragraph, paragraph + paragraph, "Rede ID1: a paragraph stands there too often"),
            ("two paragraphs in the wrong order", "Erster Absatz von Nina Tann.", "Zweiter Absatz von Nina Tann. ", "Rede ID4"),
            ("a Beitrag under another id", 'id="speech-1-ID4"', 'id="speech-1-ID44"', "no element has the id speech-1-ID4"),
            ("an id that stands twice", 'id="speech-1-ID4"', 'id="speech-1-ID1"', "id speech-1-ID1 stands 2 times"),
            ("a word of a heading", "Wiesen schützen, Wälder nutzen", "Wiesen schützen", "item 1: its heading"),
            ("the address of a Drucksache", "https://dserver.bundestag.de/btd/21/001/2100114.pdf", "https://example.org/", "Drucksache 21/114"),
            ("a Stimme", "Dorn, Dirk", "Dorn, Dora", "1 Stimmen are missing"),
            ("a withheld name", "Ida Igel", "Ida", "withheld ID9"),
            ("a strange paragraph", paragraph, paragraph + "<p>Nie gesagt.</p>", "Rede ID1: it holds a paragraph that is not its own"),
            ("a Rede copied without its id", "</main>", f"<div>{LONG_LINE}</div></main>", "stands 2 times on the page, 1 times in the store"),
            ("another speaker", "Nina Tann<", "Nina Tanne<", "Rede ID4: Nina Tann is not named"),
            ("another page on the closed line", "S. 104 A", "S. 105 A", "Rede ID4: it gives S. 105 A, the store S. 104 A"),
            ("another page on the slip alone", "S.\N{NO-BREAK SPACE}104\N{NO-BREAK SPACE}A", "S. 105 A", "Rede ID4: it gives S. 105 A, the store S. 104 A"),
            ("the link of a Zwischenfrage to its Rede", 'href="#speech-1-ID1">Enthaltende Rede', 'href="#top-1">Enthaltende Rede', "zwischenfrage nested:ID1:3: no link leads to ID1"),
            ("the total of a vote", "<b>2</b> <span>Ja", "<b>999</b> <span>Ja", "vote 1001: it says 999 (yes)"),
            ("a Stimme under another Fraktion", "<h5>CDU/CSU</h5>", "<h5>AfD</h5>", "4 Stimmen are missing"),
            ("a Stimme printed twice", MEMBER, MEMBER + MEMBER, "1 Stimmen too many"),
            ("a Drucksache that only the vote names", '<li><a href="https://dserver.bundestag.de/btd/21/001/2100100.pdf"', '<li><a href="#"', "Drucksache 21/100 is not listed"),
            ("a Drucksache listed twice", DOCUMENT, DOCUMENT + DOCUMENT, "Drucksache 21/114 stands 2 times"),
        ):
            with self.subTest(change):
                self.assertIn(old, self.page)
                found = self.problems(self.page.replace(old, new))
                self.assertTrue(any(said in line for line in found), found)

    # Value: protects=an answer in the wrong Rede is found, though its text and id are on the page; fails_when=only its own element is read;
    #   why_new=the move is what PR 2 of plan dossier-restyle does to 2,950 of them; seam=dossier_content_check.problems
    def test_an_answer_in_another_rede_is_found(self) -> None:
        start = self.page.index('<section class="contribution"')
        end = self.page.index("</section>", start) + len("</section>")
        answer, rest = self.page[start:end], self.page[:start] + self.page[end:]
        other = "<p>Zweiter Absatz von Nina Tann.</p>"
        self.assertEqual(rest.count(other), 1)
        found = self.problems(rest.replace(other, other + answer))
        self.assertEqual(found, ["kurzintervention ID2: it stands in speech-1-ID4, not in ID1"])

    # Value: protects=a Rede under another Tagesordnungspunkt is found; fails_when=its id is looked for on the whole page alone;
    #   why_new=Greptile on #438: the card moved with its answers and no rule saw it; seam=dossier_content_check.problems
    def test_a_rede_under_another_item_is_found(self) -> None:
        start = self.page.index('<details class="speech f-cdu" id="speech-1-ID4"')
        end = self.page.index("</details>", start) + len("</details>")
        rest, other = self.page[:start] + self.page[end:], '<section class="item" id="top-2" data-component="item">'
        self.assertEqual(rest.count(other), 1)
        self.assertEqual(self.problems(rest.replace(other, other + self.page[start:end])), ["Rede ID4: it does not stand in top-1"])

    # Value: protects=a page the older build lacks is still read against the store; fails_when=the missing file ends the run; why_new=Greptile
    #   on #438; seam=dossier_content_check.check
    def test_a_page_the_older_build_lacks_is_still_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pages, before = Path(tmp) / "new", Path(tmp) / "old"
            before.mkdir()
            file = pages / Path(dossier_path("21/5")).name
            pages.mkdir()
            file.write_text(self.page.replace("Ida Igel", "Ida"), encoding="utf-8")
            _, found = content.check(self.store, pages, before, None, ("5005", "21/5"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("withheld ID9", found[0])

    # Value: protects=an id or a link other pages and readers use does not go unnoticed; fails_when=the comparison with the older page lets
    #   one pass that --gone does not name; why_new=about 154,000 links of the site point into Dossiers; seam=lost_since
    def test_an_id_or_link_that_went_is_named_unless_it_may_go(self) -> None:
        before = read_tree('<main><p id="a"><a href="x.html">x</a><a href="y.html">y</a></p></main>')
        after = read_tree('<main><p><a href="x.html">x</a></p></main>')
        self.assertEqual(sorted(content.lost_since(before, after, None)), ["id a", "link y.html"])
        self.assertEqual(sorted(content.lost_since(before, after, "^link y")), ["id a"])


if __name__ == "__main__":
    unittest.main()
