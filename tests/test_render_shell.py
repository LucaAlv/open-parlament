"""The page shell every restyled page goes through (scripts/render/shell.py)."""
from __future__ import annotations

import posixpath
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _support
import build_demo_site as demo
import render_html
from _render_page import Element, parse
from render import shell, static
from render.markup import Html, trusted
from test_demo_site import storage_keys

HOSTILE = "\"><script>alert('x')</script>"
BODY = trusted("<p>Inhalt</p>", "test")


def page(**changes: object) -> Html:
    values: dict = {"title": "Titel", "heading": "Überschrift", "body": BODY}
    return shell.page(**{**values, **changes})


def focusable(root: Element) -> list[Element]:
    return [element for element in root.walk() if element.tag in {"a", "button", "input", "select", "summary"}]


class ShellTests(unittest.TestCase):
    def test_document_language_title_and_landmarks(self) -> None:
        markup = page()
        root = parse(markup)
        self.assertTrue(markup.startswith("<!doctype html>"))
        self.assertEqual(root.one("html")["lang"], "de")
        self.assertEqual(root.one("title").text(), "Titel")
        self.assertEqual(root.one("main").one("h1").text(), "Überschrift")
        for landmark in ("header", "nav", "main", "footer"):
            root.one(landmark) if landmark != "nav" else self.assertTrue(root.one("header").one("nav")["aria-label"])
        self.assertTrue(root.one("footer").one("nav")["aria-label"])

    def test_the_skip_link_comes_first_and_leads_to_main(self) -> None:
        root = parse(page())
        first = focusable(root)[0]
        self.assertEqual(first["href"], "#" + root.one("main")["id"])

    def test_nav_order_and_current_page(self) -> None:
        nav = parse(page(active="votes")).one("header").one("nav")
        self.assertEqual([link.text() for link in nav.all("a")],
                         ["Aktuell", "Sitzungen", "Abstimmungen", "Gesetzesvorhaben", "Abgeordnete", "Analysen", "Daten"])
        self.assertEqual([link.text() for link in nav.all("a", aria_current="page")], ["Abstimmungen"])
        self.assertEqual(parse(page()).all(aria_current="page"), [])

    def test_a_footer_page_is_marked_in_the_footer(self) -> None:
        root = parse(page(active="sources"))
        self.assertEqual([link.text() for link in root.all("a", aria_current="page")], ["Quellen und Methode"])

    def test_an_unknown_page_key_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            page(active="abstimmungen")

    def test_footer_carries_the_key_the_note_and_four_links(self) -> None:
        footer = parse(page(data_note="Quelle: DIP.")).one("footer")
        self.assertIn(
            "Blatt mit Rand: steht so in der Quelle, die das Blatt oben nennt. "
            "Offene Fläche: von dieser Website berechnet oder zusammengestellt.",
            footer.text(),
        )
        self.assertIn("Quelle: DIP.", footer.text())
        self.assertEqual(
            [link.text() for link in footer.all("a")],
            ["Quellen und Methode", "So arbeitet der Bundestag", "Impressum", "Datenschutz"],
        )

    def test_page_head_order(self) -> None:
        root = parse(page(
            back=("Alle Abstimmungen", "votes/index.html"),
            stand=shell.stand_line(None),
            zitieren=trusted("<p>Zitieren: x</p>", "test"),
            gap=trusted("<p>Nicht aktuell</p>", "test"),
        ))
        self.assertEqual(
            root.one("main").text(), "Alle Abstimmungen Überschrift lokaler Build Zitieren: x Nicht aktuell Inhalt",
        )

    def test_absent_parts_leave_nothing_behind(self) -> None:
        self.assertEqual(parse(page()).one("main").text(), "Überschrift Inhalt")

    def test_no_inline_style_and_one_hashed_stylesheet_and_script(self) -> None:
        for depth in (0, 1):
            root = parse(page(depth=depth))
            prefix = "../" * depth
            self.assertEqual(root.all("style"), [])
            self.assertEqual([link["href"] for link in root.all("link")], [f"{prefix}assets/{static.names().css}"])
            external = [script for script in root.all("script") if script.get("src")]
            self.assertEqual([script["src"] for script in external], [f"{prefix}assets/{static.names().js}"])
            self.assertIn("defer", external[0].attributes)

    def test_hostile_text_is_escaped_everywhere(self) -> None:
        markup = page(title=HOSTILE, heading=HOSTILE, data_note=HOSTILE, back=(HOSTILE, "index.html"))
        self.assertNotIn("<script>alert", markup)
        root = parse(markup)
        self.assertEqual(root.one("title").text(), HOSTILE)
        self.assertEqual(root.one("h1").text(), HOSTILE)

    def test_only_the_dev_page_is_marked(self) -> None:
        self.assertIn("data-dev-view", parse(page(dev=True)).one("body").attributes)
        self.assertNotIn("data-dev-view", page())

    def test_every_relative_target_exists_in_a_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            demo.build_demo(out)
            for depth, directory in ((0, ""), (1, "votes")):
                root = parse(page(depth=depth, back=("Start", "index.html")))
                targets = [element.get("href") or element.get("src") for element in root.walk()]
                targets = [target for target in targets if target and not target.startswith("#")]
                self.assertEqual(len(targets), 15)
                for target in targets:
                    with self.subTest(depth=depth, target=target):
                        self.assertTrue((out / posixpath.normpath(posixpath.join(directory, target))).is_file())


class StandLineTests(unittest.TestCase):
    def test_names_the_newest_sitting_and_its_date(self) -> None:
        for value in ("2026-11-13", date(2026, 11, 13)):
            root = parse(shell.stand_line(shell.Sitting("21/109", value)))
            self.assertEqual(root.text(), "lokaler Build · neueste Sitzung 21/109 vom 13.11.2026")
            moment = root.one("time")
            self.assertEqual(moment["datetime"], "2026-11-13")
            self.assertIn("data-age", moment.attributes)

    def test_without_a_sitting_only_the_build_stands(self) -> None:
        self.assertEqual(parse(shell.stand_line(None)).text(), "lokaler Build")

    def test_an_unreadable_sitting_is_refused(self) -> None:
        for number, value in (("21/109", "2026-02-31"), ("21/109", ""), ("21/109", None), ("", "2026-11-13"), (None, "2026-11-13")):
            with self.subTest(number=number, value=value), self.assertRaises((ValueError, TypeError)):
                shell.stand_line(shell.Sitting(number, value))


class ThemeTests(unittest.TestCase):
    def test_the_control_names_its_action_and_has_no_pressed_state(self) -> None:
        control = parse(page()).one("button", data_theme_toggle="")
        self.assertEqual(control.text(), "Dunkel")
        self.assertTrue(control["aria-label"].startswith("Dunkel"))
        self.assertNotIn("aria-pressed", control.attributes)

    # Value: protects=no text from a page's data is ever read as markup by the shared script, the calendar line's included; fails_when=site.js builds an element from a string; why_new=the calendar line's script moved into site.js and nothing held it to text (2027-01-02); seam=source text
    def test_the_shared_script_builds_no_markup_from_strings(self) -> None:
        script = (_support.SCRIPTS / "render" / "assets" / "site.js").read_text(encoding="utf-8")
        self.assertNotRegex(script, r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b")

    def test_old_and_new_toggle_share_the_stored_choice(self) -> None:
        script = (_support.SCRIPTS / "render" / "assets" / "site.js").read_text(encoding="utf-8")
        keys = storage_keys(script)
        self.assertEqual(len(keys), 1)
        self.assertEqual(keys, storage_keys(render_html.theme_bootstrap_script()))
        self.assertEqual(keys, storage_keys(render_html.theme_runtime_script()))


if __name__ == "__main__":
    unittest.main()
