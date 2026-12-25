from __future__ import annotations

import re
import unittest

import _support  # noqa: F401
from _support import split_media_screen
import build_site
import render_html as pulse_html
from render.pages import abgeordnete


class SplitMediaScreenTests(unittest.TestCase):
    # Value: protects=the matcher the dark-print test relies on removes exactly the screen blocks; fails_when=it stops at a nested brace or swallows the text after a block; why_new=a matcher that took too much would let the dark-print test pass on deleted rules; seam=none; no_claim=the site CSS
    def test_removes_each_screen_block_and_keeps_the_rest(self) -> None:
        css = "a{x:1} @media screen { b{y:2} @supports (z:1) { c{w:3} } } d{v:4} @media print { e{u:5} } @media screen { f{t:6} } g{s:7}"
        rest, blocks = split_media_screen(css)
        self.assertEqual(len(blocks), 2)
        self.assertIn("c{w:3}", blocks[0])
        self.assertIn("f{t:6}", blocks[1])
        for kept in ("a{x:1}", "d{v:4}", "@media print { e{u:5} }", "g{s:7}"):
            self.assertIn(kept, rest)
        for gone in ("b{y:2}", "c{w:3}", "f{t:6}"):
            self.assertNotIn(gone, rest)


class GlobalHeaderTests(unittest.TestCase):
    # Value: protects=a page read in the dark theme prints dark text on white paper, because no dark rule of the shared header or the vote result styles reaches print; fails_when=a [data-theme="dark"] rule of global_header_styles or the vote result styles stands outside an @media screen block; why_new=print kept the dark theme's light ink; seam=global_header_styles/VOTE_RESULT_BADGE_CSS; no_claim=the page-local dark rules
    def test_shared_dark_rules_are_screen_only(self) -> None:
        for name, css in (("global_header_styles", pulse_html.global_header_styles()), ("VOTE_RESULT_BADGE_CSS", pulse_html.VOTE_RESULT_BADGE_CSS)):
            with self.subTest(name=name):
                rest, blocks = split_media_screen(css)
                self.assertTrue(blocks)
                self.assertIn('[data-theme="dark"]', "".join(blocks))
                self.assertNotIn('[data-theme="dark"]', rest)

    # Value: protects=a page read in the dark theme prints in the light theme's colours, its own rules included; fails_when=a [data-theme="dark"] rule in the page's <style> stands outside an @media screen block; why_new=chips, tiles and borders of Abgeordnete and Sitzungen printed in dark-theme colours; seam=none; no_claim=site.css, the shared rules
    def test_page_local_dark_rules_are_screen_only(self) -> None:
        for name, markup in (
            ("Abgeordnete", abgeordnete.render_abgeordnete_index([])),
            ("Personenseite", abgeordnete.render_abgeordnete_detail({"name": "Ada Example"})),
            ("Sitzungen", build_site.render_overview([], [])),
            ("Quellen", build_site.render_sources_page([])),
            ("Start", build_site.render_landing_page([])),
            ("Dossier", pulse_html.render_html({"protocol": {}, "agenda_items": []})),
        ):
            with self.subTest(name):
                rest, blocks = split_media_screen("".join(re.findall(r"<style>(.*?)</style>", markup, re.S)))
                self.assertTrue(blocks)
                self.assertNotIn('[data-theme="dark"]', rest)

    # Value: protects=the Angenommen/Abgelehnt pill stays readable where the browser prints no backgrounds; fails_when=print keeps white text on the fill, or a pill loses its outline or its colour; why_new=both filled pills vanished on paper; seam=VOTE_RESULT_BADGE_CSS
    def test_filled_result_pills_print_as_outlines(self) -> None:
        printed = pulse_html.VOTE_RESULT_BADGE_CSS.split("@media print {", 1)[1]
        self.assertRegex(printed, r"\.vote-result \{ background:transparent; border:1px solid currentColor; padding:1px 7px; \}")
        self.assertIn(".vote-result-accepted { color:#0f766e; }", printed)
        self.assertIn(".vote-result-rejected { color:#b91c1c; }", printed)

    def test_shared_link_states_use_teal_and_visible_focus(self) -> None:
        css = pulse_html.global_header_styles()
        self.assertRegex(css, r"a:visited\s*\{\s*color:var\(--teal, #0f766e\);")
        self.assertRegex(css, r":is\(a, \.site-nav summary, \.theme-toggle\):focus-visible\s*\{[^}]*outline:2px solid var\(--blue\);[^}]*outline-offset:2px;")
        # The dark theme repaints every link blue with !important, which would
        # otherwise swamp the shared visited color; dark mode needs its own
        # higher-precedence visited rule so visited links stay teal there too.
        dark_all_links = css.index(':root[data-theme="dark"] a {')
        dark_visited = re.search(r':root\[data-theme="dark"\] a:visited\s*\{\s*color:var\(--teal\) !important;', css)
        self.assertIsNotNone(dark_visited, "dark-theme visited-link override not found")
        self.assertGreater(dark_visited.start(), dark_all_links)

    def test_dossier_heading_names_session_with_product_eyebrow(self) -> None:
        for protocol, title in (
            ({"titel": "Sitzung & Beratung", "dokumentnummer": "20/103"}, "Sitzung &amp; Beratung"),
            ({"dokumentnummer": "20/103"}, "20/103"),
            ({}, "Plenarsitzung"),
        ):
            with self.subTest(protocol=protocol):
                markup = pulse_html.render_html({"protocol": protocol, "agenda_items": []})
                self.assertRegex(markup, r'<span class="eyebrow">open-parlament</span>\s*<h1>' + re.escape(title) + r'</h1>')
                self.assertEqual(len(re.findall(r"<h1>", markup)), 1)

    def test_depth_prefixes_every_href(self) -> None:
        root = pulse_html.render_global_header(active="pulse")
        nested = pulse_html.render_global_header(depth=1, active="bills")
        root_hrefs = re.findall(r'href="([^"]+)"', root)
        nested_hrefs = re.findall(r'href="([^"]+)"', nested)
        self.assertTrue(all(not href.startswith("../") for href in root_hrefs))
        self.assertTrue(all(href.startswith("../") for href in nested_hrefs))

    def test_nested_header_has_exact_public_destinations(self) -> None:
        markup = pulse_html.render_global_header(depth=1, active="bills")
        self.assertIn('href="../abgeordnete/index.html"', markup)
        self.assertNotIn("bills/abgeordnete", markup)
        nav = re.search(r'<nav[^>]*>(.*?)</nav>', markup, re.S).group(1)
        self.assertEqual(nav.count("<a "), 8)
        for label in ("Wochenübersicht", "Sitzungen", "Gesetzesvorhaben", "Abgeordnete", "Abstimmungen", "Daten", "Quellen", "So arbeitet der Bundestag"):
            self.assertIn(label, nav)
        for retired in ("api-sitzungen.html", "settings.html", "fakt/", "Fakten", "data-feature"):
            self.assertNotIn(retired, markup)

    def test_one_registry_link_set_with_native_secondary_group(self) -> None:
        for depth in (0, 1, 2):
            for active in ("pulse", "overview", "bills", "votes", "sources", "bundestag"):
                with self.subTest(depth=depth, active=active):
                    markup = pulse_html.render_global_header(depth=depth, active=active)
                    self.assertEqual(markup.count("<nav "), 1)
                    nav = re.search(r'<nav[^>]*>(.*?)</nav>', markup, re.S).group(1)
                    hrefs = re.findall(r'href="([^"]+)"', nav)
                    self.assertEqual(hrefs, ["../" * depth + item.path for item in pulse_html.NAV_ITEMS])
                    self.assertEqual(len(set(hrefs)), 8)
                    primary, secondary = nav.split("<details", 1)
                    self.assertEqual(primary.count("<a "), 2)
                    self.assertEqual(secondary.count("<a "), 6)
                    self.assertIn("<summary>Weitere Bereiche</summary>", secondary)
                    self.assertNotRegex(secondary.split(">", 1)[0], r"\bopen\b")
                    self.assertEqual(nav.count('aria-current="page"'), 1)
                    current = re.search(r'<a href="([^"]+)" aria-current="page">', nav).group(1)
                    self.assertEqual(current, "../" * depth + next(item.path for item in pulse_html.NAV_ITEMS if item.key == active))
                    self.assertEqual("data-active" in secondary, active not in ("pulse", "overview"))
                    self.assertNotIn("Letzte Sitzung", nav)
                    self.assertNotIn('role="menu"', nav)

    def test_dark_theme_covers_the_radar_and_drops_retired_pulse_surfaces(self) -> None:
        # The dark palette is applied through hand-maintained selector lists,
        # so a new surface is invisible in dark mode until it is added by hand.
        # The radar row is deliberately NOT a panel (it is a hairline list item
        # with no background); its links, titles, bar track and who-stack get
        # dedicated rules, and the retired hero surfaces are gone.
        css = pulse_html.global_header_styles()
        panels = re.search(
            r':root\[data-theme="dark"\] :is\(\s*\.metric,(.*?)\)\s*\{', css, re.S
        )
        self.assertIsNotNone(panels, "dark-theme panel selector list not found")
        self.assertIn(".radar,", panels.group(1))
        self.assertNotRegex(panels.group(1), r"\.radar-row\b")
        for retired in (".lede-top", ".latest-panel", ".pulse-feature", ".feature-microgrid", ".pulse-actions"):
            self.assertNotIn(retired, css, msg=retired)
        self.assertIn(':root[data-theme="dark"] .radar-row a { color:var(--ink) !important; }', css)
        backgrounds = re.search(r':root\[data-theme="dark"\] :is\(\.bar, \.stack,(.*?)\)\s*\{', css, re.S)
        self.assertIsNotNone(backgrounds, "dark-theme bar-track selector list not found")
        self.assertIn(".radar-bar", backgrounds.group(1))
        self.assertIn(".who-stack", backgrounds.group(1))
        self.assertIn(':root[data-theme="dark"] .who-stack { outline:1px solid var(--line); }', css)
        self.assertRegex(css, r"\.radar-group-title[^{]*\)\s*\{\s*color:var\(--ink\) !important;")
        self.assertRegex(css, r"\.radar-summary\s*\)\s*\{\s*border-color:var\(--line\) !important;")

    def test_dark_theme_styles_the_vorgangstyp_bubble_and_glossary_target(self) -> None:
        # The Debattenprofil hover bubble and the glossary :target highlight are
        # coloured inline for light mode, so dark mode needs explicit overrides.
        css = pulse_html.global_header_styles()
        self.assertIn(':root[data-theme="dark"] a.week-label[data-tip]::after', css)
        self.assertIn(':root[data-theme="dark"] .method-list li:target', css)

    def test_theme_aware_party_colors_are_defined_in_both_themes(self) -> None:
        # Value: protects=a theme-aware PARTY_COLORS entry resolves in light and dark, so CDU/CSU stays visible on dark;
        # fails_when=the var(--x) is renamed, its light or dark definition is dropped from global_header_styles,
        # or its dark value equals its light value;
        # why_new=no test links PARTY_COLORS var() references to the header tokens; seam=none;
        # no_claim=rendered contrast or pixels (string check on emitted CSS only)
        css = pulse_html.global_header_styles()
        light = re.search(r"^\s*:root\s*\{([^}]*)\}", css, re.M)
        dark = re.search(r':root\[data-theme="dark"\]\s*\{([^}]*)\}', css)
        self.assertIsNotNone(light)
        self.assertIsNotNone(dark)
        referenced = {
            name
            for color in pulse_html.PARTY_COLORS.values()
            for name in re.findall(r"var\((--[\w-]+)", color)
        }
        self.assertIn("--party-cdu", referenced)
        for name in referenced:
            pattern = rf"{re.escape(name)}\s*:\s*(#[0-9a-fA-F]{{3,8}})"
            light_value = re.search(pattern, light.group(1))
            dark_value = re.search(pattern, dark.group(1))
            self.assertIsNotNone(light_value, name)
            self.assertIsNotNone(dark_value, name)
            self.assertNotEqual(light_value.group(1).lower(), dark_value.group(1).lower(), name)

    def test_database_nav_item_is_labelled_daten(self) -> None:
        for depth in (0, 1, 2):
            with self.subTest(depth=depth):
                markup = pulse_html.render_global_header(depth=depth)
                nav = re.search(r"<nav[^>]*>(.*?)</nav>", markup, re.S).group(1)
                self.assertIn(">Daten<", nav)
                self.assertNotIn("Datenbank<", nav)

    def test_accessibility_state_is_wired(self) -> None:
        markup = pulse_html.render_global_header(active="overview")
        self.assertEqual(markup.count('aria-current="page"'), 1)
        self.assertIn('aria-pressed="false"', markup)
        self.assertIn('aria-label="Globale Navigation"', markup)
        self.assertIn('aria-label="Dunkles Design aktivieren"', markup)


if __name__ == "__main__":
    unittest.main()
