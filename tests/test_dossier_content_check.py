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


class DossierContentCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        path = store_fixture.build_site_store(Path(tmp.name) / "site", store_fixture.persistable([{"report": fixture.sitting()}]))
        [stored] = build_site.StoredDossiers(path).values()
        cls.page = str(build_site.dossier_page.page(stored))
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
        ):
            with self.subTest(change):
                self.assertIn(old, self.page)
                found = self.problems(self.page.replace(old, new))
                self.assertTrue(any(said in line for line in found), found)

    # Value: protects=an id or a link other pages and readers use does not go unnoticed; fails_when=the comparison with the older page lets
    #   one pass that --gone does not name; why_new=about 154,000 links of the site point into Dossiers; seam=lost_since
    def test_an_id_or_link_that_went_is_named_unless_it_may_go(self) -> None:
        before = read_tree('<main><p id="a"><a href="x.html">x</a><a href="y.html">y</a></p></main>')
        after = read_tree('<main><p><a href="x.html">x</a></p></main>')
        self.assertEqual(sorted(content.lost_since(before, after, None)), ["id a", "link y.html"])
        self.assertEqual(sorted(content.lost_since(before, after, "^link y")), ["id a"])


if __name__ == "__main__":
    unittest.main()
