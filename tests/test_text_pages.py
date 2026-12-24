"""bundestag.html, impressum.html and datenschutz.html on the shared layer
(docs/plans/render-layer-and-order.md, step 4). What the legal pages say is
tested in tests/test_demo_site.py."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
from _page import Page
from test_demo_site import COMPLETE_OPERATOR

import build_demo_site as demo
import render_html
from render.pages import datenschutz

#: File, heading, and the name the footer marks it by.
PAGES = (
    ("bundestag.html", "So arbeitet der Bundestag"),
    ("impressum.html", "Impressum"),
    ("datenschutz.html", "Datenschutz"),
)


class TextPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        demo.build_demo(Path(tmp.name) / "site", operator=COMPLETE_OPERATOR)
        cls.markup = {name: (Path(tmp.name) / "site" / name).read_text(encoding="utf-8") for name, _ in PAGES}
        cls.pages = {name: Page(markup) for name, markup in cls.markup.items()}

    # Value: protects=the three text pages use the shared stylesheet and script at depth 0 and mark themselves in the footer, the only place that links them; fails_when=an inline style or a script of the old shell comes back beside site.css, or the reader cannot see which page this is; why_new=step 4 of the render plan, the first pages at depth 0; seam=build_demo with an operator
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


if __name__ == "__main__":
    unittest.main()
