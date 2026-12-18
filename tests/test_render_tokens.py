"""The tokens of site.css come from DESIGN.md's front matter; the stylesheet and
its fonts keep the rules DESIGN.md sets for them. No test here pins a colour or a
card size (DESIGN.md "Held Open Until the Reader Test")."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _support
from render import tokens

RENDER = _support.SCRIPTS / "render"
CSS_PATH = RENDER / "assets" / "site.css"
FONTS = RENDER / "assets" / "fonts"
DESIGN = (_support.ROOT / "DESIGN.md").read_text(encoding="utf-8")

#: The tokens as they stand; the tests below change one value at a time.
SMALL = tokens.front_matter(DESIGN)


def without_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


CSS = CSS_PATH.read_text(encoding="utf-8")
RULES = without_comments(CSS)


def declarations(selector: str) -> dict[str, str]:
    """The custom properties of every rule with exactly this selector."""
    found: dict[str, str] = {}
    for match in re.finditer(r"([^{};]+)\{([^{}]*)\}", RULES):
        if match.group(1).strip() == selector:
            found.update(re.findall(r"(--[\w-]+):\s*([^;]+);", match.group(2)))
    return found


class FrontMatterTests(unittest.TestCase):
    def parse(self, body: str) -> dict:
        return tokens.front_matter(f"---\n{body}\n---\n\n# Title\n")

    def test_reads_nested_maps_scalars_and_references(self) -> None:
        self.assertEqual(
            self.parse('# gstack: a comment\nname: A name, with a comma\ncolors:\n  ink: "#111111"\n\nparts:\n  slip:\n    color: "{colors.ink}"\n    size: clamp(1rem, 2vw, 3rem)'),
            {"name": "A name, with a comma", "colors": {"ink": "#111111"}, "parts": {"slip": {"color": "#111111", "size": "clamp(1rem, 2vw, 3rem)"}}},
        )

    def test_raises_on_yaml_it_does_not_read(self) -> None:
        rows = {
            "list": "a:\n  - b", "flow list": "a: [b]", "flow map": "a: {b: c}", "anchor": "a: &b c", "block text": "a: |\n  b",
            "single quotes": "a: 'b'", "open quote": 'a: "b', "escape": r'a: "b\n"', "trailing comment": "a: b # c",
            "comment after quotes": 'a: "b" # c', "tab": "a:\n\tb: c", "odd indentation": "a:\n   b: c", "skipped level": "a:\n    b: c",
            "indented without parent": "a: b\n  c: d", "duplicate key": "a: b\na: c", "no colon": "a", "empty map": "a:\nb: c",
            "unknown reference": 'a: "{b.c}"', "reference to a map": 'b:\n  c: d\na: "{b}"', "reference inside text": 'b:\n  c: d\na: "x {b.c}"',
        }
        for name, body in rows.items():
            with self.subTest(name), self.assertRaises(tokens.TokenError):
                self.parse(body)

    def test_raises_without_a_closed_front_matter(self) -> None:
        for text in ("# Title\n", "---\na: b\n", ""):
            with self.subTest(text), self.assertRaises(tokens.TokenError):
                tokens.front_matter(text)


class GeneratorTests(unittest.TestCase):
    def changed(self, path: str, value: object) -> dict:
        """DESIGN.md's tokens with one value set, or removed for None."""
        import copy

        design = copy.deepcopy(SMALL)
        *parents, last = path.split("/")
        node = design
        for key in parents:
            node = node[key]
        if value is None:
            del node[last]
        else:
            node[last] = value
        return design

    def test_anything_unmapped_or_unpaired_raises(self) -> None:
        rows = {
            "new group": ("shadows", {"a": "b"}),
            "new colour": ("colors/brand", "#123456"),
            "colour without dark": ("colors/text-dark", None),
            "dark without light": ("colors/text", None),
            "not a colour": ("colors/text", "red;}"),
            "new type property": ("typography/body/fontStyle", "italic"),
            "type without size": ("typography/body/fontSize", None),
            "unknown family": ("typography/body/fontFamily", "Arial"),
            "new spacing": ("spacing/5xl", "96px"),
            "missing spacing": ("spacing/xl", None),
            "new radius": ("rounded/pill", "99px"),
            "new component": ("components/pill", {"height": "1px"}),
            "new component property": ("components/slip/shadow", "1px"),
            "cards of different width": ("components/vote-card-no/width", "9px"),
            "value that closes the rule": ("spacing/xl", "1px;}"),
        }
        for name, (path, value) in rows.items():
            with self.subTest(name), self.assertRaises(tokens.TokenError):
                tokens.css(self.changed(path, value))

    def test_a_line_height_stated_twice_raises(self) -> None:
        # tokens.py states it for figure and reference, as long as the front matter does not.
        with self.assertRaises(tokens.TokenError):
            tokens.css(self.changed("typography/figure/lineHeight", "1.5"))

    def test_a_changed_value_reaches_the_stylesheet(self) -> None:
        self.assertIn("--s5: 25px;", tokens.css(self.changed("spacing/xl", "25px")))
        self.assertIn("--ink: #010203;", tokens.css(self.changed("colors/text", "#010203")))


class CommandTests(unittest.TestCase):
    """The command runs by path, without scripts/ on the import path."""

    def run_tool(self, root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(root / "scripts" / "render" / "tokens.py"), *arguments],
            cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60,
        )

    def test_the_committed_block_is_current(self) -> None:
        result = self.run_tool(_support.ROOT, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_check_fails_on_a_stale_block_and_the_command_repairs_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts/render/assets").mkdir(parents=True)
            shutil.copy(RENDER / "tokens.py", root / "scripts/render/tokens.py")
            css = root / "scripts/render/assets/site.css"
            css.write_text(CSS, encoding="utf-8")
            (root / "DESIGN.md").write_text(DESIGN.replace("  xl: 24px", "  xl: 23px"), encoding="utf-8")
            stale = self.run_tool(root, "--check")
            self.assertEqual(stale.returncode, 1)
            self.assertIn("tokens.py", stale.stderr)
            self.assertEqual(css.read_text(encoding="utf-8"), CSS)
            self.assertEqual(self.run_tool(root).returncode, 0)
            self.assertEqual(self.run_tool(root, "--check").returncode, 0)
            self.assertEqual(css.read_text(encoding="utf-8"), CSS.replace("--s5: 24px;", "--s5: 23px;"))

    # Value: protects=a DESIGN.md the parser cannot read stops both modes with exit 2 and its message, and site.css stays as it was; fails_when=main lets the TokenError escape as a traceback, exits 1 as if only the block were stale, or writes site.css first; why_new=CommandTests ran only readable front matter; seam=none (runs the command by path on a copy); no_claim=which YAML forms count as unreadable (FrontMatterTests)
    def test_front_matter_it_cannot_read_exits_2_and_leaves_the_stylesheet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts/render/assets").mkdir(parents=True)
            shutil.copy(RENDER / "tokens.py", root / "scripts/render/tokens.py")
            css = root / "scripts/render/assets/site.css"
            css.write_text(CSS, encoding="utf-8")
            (root / "DESIGN.md").write_text(DESIGN.replace("  xl: 24px", "  xl: 24px # a trailing comment"), encoding="utf-8")
            for arguments in ((), ("--check",)):
                with self.subTest(arguments=arguments):
                    result = self.run_tool(root, *arguments)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("ERROR [design-tokens]", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(css.read_text(encoding="utf-8"), CSS)

    # Value: protects=site.css with its markers missing, doubled or out of order is refused with TokenError, which main reports as exit 2, never rewritten around the wrong span; fails_when=the count or order check in with_block is dropped, so a doubled marker loses the CSS between the pairs or a reversed pair raises IndexError past main; why_new=only a stylesheet without markers was tried; seam=none; no_claim=none
    def test_a_stylesheet_without_its_markers_is_refused(self) -> None:
        begin, end = tokens.BEGIN, tokens.END
        for stylesheet in (
            "body { margin: 0; }", f"{begin}\nbody {{}}\n", f"body {{}}\n{end}\n", f"{end}\n{begin}\n",
            f"{begin}\n{end}\n{begin}\n{end}\n", f"{begin}\n{begin}\n{end}\n",
        ):
            with self.subTest(stylesheet), self.assertRaises(tokens.TokenError):
                tokens.with_block(stylesheet, "x")


LIGHT = ":root"
DARK_SYSTEM = ':root:not([data-theme="light"])'
DARK_CHOSEN = ':root[data-theme="dark"]'


class StylesheetTests(unittest.TestCase):
    def test_both_dark_blocks_set_every_colour_the_light_one_sets(self) -> None:
        colour = re.compile(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?")
        light = {name for name, value in declarations(LIGHT).items() if colour.fullmatch(value)}
        self.assertGreater(len(light), 15)
        self.assertEqual(set(declarations(DARK_SYSTEM)), light)
        self.assertEqual(declarations(DARK_SYSTEM), declarations(DARK_CHOSEN))

    def test_dark_applies_to_screens_only_and_each_block_sets_its_scheme(self) -> None:
        squeezed = " ".join(RULES.split())
        self.assertIn(f"@media screen and (prefers-color-scheme: dark) {{ {DARK_SYSTEM} {{ color-scheme: dark;", squeezed)
        self.assertIn(f"@media screen {{ {DARK_CHOSEN} {{ color-scheme: dark;", squeezed)
        self.assertIn(":root { color-scheme: light;", squeezed)
        self.assertEqual(squeezed.count("color-scheme: dark;"), 2)

    def test_hex_colours_stand_in_the_generated_block_only(self) -> None:
        outside = CSS[: CSS.index(tokens.BEGIN)] + CSS[CSS.index(tokens.END):]
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", without_comments(outside)), [])

    def test_no_visited_rule_and_no_import(self) -> None:
        self.assertNotIn(":visited", RULES)
        self.assertNotIn("@import", RULES)

    def test_every_url_is_relative_and_its_file_exists(self) -> None:
        urls = re.findall(r"url\(\s*[\"']?([^\"')]+)", RULES)
        self.assertEqual(len(urls), 4)
        for url in urls:
            with self.subTest(url):
                self.assertRegex(url, r"^fonts/[\w.-]+\.woff2$")
                self.assertTrue((CSS_PATH.parent / url).is_file())
        self.assertEqual({Path(url).name for url in urls}, {path.name for path in FONTS.glob("*.woff2")})

    def test_every_variable_used_is_defined(self) -> None:
        defined = set(re.findall(r"(--[\w-]+)\s*:", RULES)) | SET_IN_MARKUP
        self.assertEqual(set(re.findall(r"var\((--[\w-]+)", RULES)) - defined, set())

    def test_a_rule_takes_a_type_token_with_its_letter_spacing(self) -> None:
        # The font shorthand cannot carry letter spacing, so a rule names both or a
        # spacing added to DESIGN.md later would not reach it.
        for match in re.finditer(r"([^{};]+)\{([^{}]*)\}", RULES):
            for name in re.findall(r"font:\s*var\(--t-([\w-]+)\)", match.group(2)):
                with self.subTest(match.group(1).strip()):
                    self.assertIn(f"letter-spacing: var(--ls-{name})", match.group(2))


#: Custom properties a component sets on the element: values, never colours.
SET_IN_MARKUP = {"--n", "--of"}


class FontTests(unittest.TestCase):
    LICENCES = {
        "D-DINCondensed-Bold.woff2": "D-DIN-OFL-1.1.txt",
        "atkinson-hyperlegible-next-latin-wght-normal.woff2": "atkinson-hyperlegible-next-LICENSE.txt",
        "atkinson-hyperlegible-next-latin-ext-wght-normal.woff2": "atkinson-hyperlegible-next-LICENSE.txt",
        "atkinson-hyperlegible-mono-latin-400-normal.woff2": "atkinson-hyperlegible-mono-LICENSE.txt",
    }

    def test_every_font_has_its_licence_beside_it(self) -> None:
        self.assertEqual({path.name for path in FONTS.glob("*.woff2")}, set(self.LICENCES))
        for font, licence in self.LICENCES.items():
            with self.subTest(font):
                self.assertIn("SIL OPEN FONT LICENSE Version 1.1", (FONTS / licence).read_text(encoding="utf-8"))

    def test_d_din_is_the_unmodified_file(self) -> None:
        # Its names are reserved (D-DIN-OFL-1.1.txt): a subset may not carry them.
        data = (FONTS / "D-DINCondensed-Bold.woff2").read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        self.assertEqual(blob, "72233b1abf8483a0ea1a23fb76eb6fe4e7e3c8b3")


def luminance(colour: str) -> float:
    channels = [int(colour[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one: str, other: str) -> float:
    lighter, darker = sorted((luminance(one), luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class ContrastTests(unittest.TestCase):
    """DESIGN.md "Measured limits", computed from the committed tokens."""

    def test_the_formula(self) -> None:
        self.assertAlmostEqual(contrast("#FFFFFF", "#000000"), 21.0)
        self.assertAlmostEqual(contrast("#777777", "#FFFFFF"), 4.48, places=2)

    def test_text_and_marks_meet_their_limits(self) -> None:
        for mode, values in (("light", declarations(LIGHT)), ("dark", declarations(DARK_CHOSEN))):
            fraktionen = [name for name in values if name.startswith("--f-")]
            self.assertEqual(len(fraktionen), 8)
            pairs = [(name, surface, 4.5) for name in ("--ink", "--ink-2") for surface in ("--ground", "--slip")]
            pairs += [(name, surface, 3.0) for name in [*fraktionen, "--edge", "--v-nein"] for surface in ("--ground", "--slip")]
            pairs += [(name, "--slip", 3.0) for name in ("--v-ja", "--v-abs", "--v-enth-line")]
            for mark, surface, limit in pairs:
                with self.subTest(mode=mode, mark=mark, surface=surface):
                    self.assertGreaterEqual(contrast(values[mark], values[surface]), limit)


if __name__ == "__main__":
    unittest.main()
