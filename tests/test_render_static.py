"""The site's static files: hashed names, what a build writes and deletes, and
which pages link them."""
from __future__ import annotations

import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support
import build_demo_site as demo
import build_site as site
import publication_state as publication
from render import static

ASSETS = _support.SCRIPTS / "render" / "assets"
STALE_CSS = "assets/site.0123456789ab.css"
STALE_JS = "assets/site.0123456789ab.js"
STALE_FONT = "assets/fonts/old-face.woff2"


def files(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def seed(root: Path, *relatives: str) -> None:
    for relative in relatives:
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_bytes(b"old")


class StaticFilesTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def test_names_carry_the_hash_of_the_bytes_written(self) -> None:
        names = static.names()
        static.write(self.out)
        written = files(self.out)
        for name, source in ((names.css, "site.css"), (names.js, "site.js")):
            digest = hashlib.sha256((ASSETS / source).read_bytes()).hexdigest()[:12]
            self.assertEqual(name, f"site.{digest}{Path(source).suffix}")
            self.assertEqual(written[f"assets/{name}"], (ASSETS / source).read_bytes())

    def test_write_copies_the_fonts_and_licences_and_nothing_else(self) -> None:
        static.write(self.out)
        fonts = {f"assets/fonts/{path.name}": path.read_bytes() for path in (ASSETS / "fonts").iterdir()}
        names = static.names()
        written = files(self.out)
        self.assertEqual(set(written), {*fonts, f"assets/{names.css}", f"assets/{names.js}"})
        self.assertEqual({name: written[name] for name in fonts}, fonts)

    def test_prune_leaves_the_tree_of_a_fresh_build(self) -> None:
        static.write(self.out)
        fresh = files(self.out)
        seed(self.out, STALE_CSS, STALE_JS, STALE_FONT, "assets/.site.0123456789ab.css.tmp")
        static.write(self.out)
        static.prune(self.out)
        self.assertEqual(files(self.out), fresh)

    def test_prune_keeps_files_it_did_not_write(self) -> None:
        static.write(self.out)
        mine = ("assets/logo.svg", "assets/site.css", "assets/site.0123.css", "site.0123456789ab.css")
        seed(self.out, *mine)
        static.prune(self.out)
        self.assertLessEqual(set(mine), set(files(self.out)))

    # Value: protects=a write that stops part-way (full disk, killed build) never leaves a cut file under a name pages link, and the next write and prune leave the tree of a fresh build; fails_when=write() writes the hashed or font name in place instead of through a temporary file; why_new=the prune test seeds a leftover .tmp, but no test makes a write fail; seam=none (Path.write_bytes patched to write half the bytes and raise, as a full disk would); no_claim=a crash inside os.replace itself
    def test_a_write_that_stops_part_way_leaves_no_cut_file_under_a_linked_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            static.write(Path(tmp))
            fresh = files(Path(tmp))
        real_write = Path.write_bytes

        def cut(path: Path, data: bytes) -> int:
            real_write(path, data[: len(data) // 2])
            raise OSError("disk full")

        with mock.patch.object(Path, "write_bytes", cut), self.assertRaises(OSError):
            static.write(self.out)
        left = files(self.out)
        self.assertTrue(left)
        for name in left:
            with self.subTest(name):
                self.assertTrue(name.endswith(".tmp"), "a cut file stands under a name pages link")
        static.write(self.out)
        static.prune(self.out)
        self.assertEqual(files(self.out), fresh)

    def test_prune_without_an_assets_directory_does_nothing(self) -> None:
        static.prune(self.out)
        self.assertEqual(files(self.out), {})


class BuildTests(unittest.TestCase):
    """The demo build runs the production writer (render_site)."""

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = Path(tmp.name) / "site"
        demo.build_demo(cls.out)
        cls.fresh_assets = {name: data for name, data in files(cls.out).items() if name.startswith("assets/")}

    def assets(self) -> dict[str, bytes]:
        return {name: data for name, data in files(self.out).items() if name.startswith("assets/")}

    def test_a_build_writes_the_assets(self) -> None:
        names = static.names()
        self.assertLessEqual({f"assets/{names.css}", f"assets/{names.js}"}, set(self.fresh_assets))

    def test_a_rebuild_leaves_the_assets_of_a_fresh_build_and_no_dev_page(self) -> None:
        seed(self.out, STALE_CSS, STALE_JS, STALE_FONT, "dev/komponenten.html")
        demo.build_demo(self.out)
        self.assertEqual(self.assets(), self.fresh_assets)
        self.assertFalse((self.out / "dev").exists())

    def test_a_failed_build_keeps_the_stylesheet_its_old_pages_link(self) -> None:
        seed(self.out, STALE_CSS)
        with mock.patch.object(site, "render_datenschutz_page", side_effect=RuntimeError("stop")), self.assertRaises(RuntimeError):
            demo.build_demo(self.out)
        self.assertIn(STALE_CSS, self.assets())
        (self.out / STALE_CSS).unlink()


class PageStyleTests(unittest.TestCase):
    """Both stylesheets set bare elements and share class names, so a page that
    loaded both would break (docs/plans/render-layer-and-order.md L2)."""

    def test_every_page_links_the_stylesheet_or_carries_its_own_css_never_both(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            demo.build_demo(out, include_dev_view=True)
            link = f"assets/{static.names().css}"
            pages = 0
            for path in sorted(out.rglob("*.html")):
                markup = path.read_text(encoding="utf-8")
                if 'http-equiv="refresh"' in markup:
                    continue
                pages += 1
                with self.subTest(path.relative_to(out).as_posix()):
                    self.assertNotEqual(link in markup, "<style" in markup)
            self.assertGreater(pages, 20)


class SpecimenTests(unittest.TestCase):
    def test_the_specimen_exists_only_with_the_dev_view_and_never_passes_publication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            page = out / "dev" / "komponenten.html"
            demo.build_demo(out, include_dev_view=True)
            specimen = page.read_bytes()
            demo.build_demo(out)
            self.assertFalse(page.parent.exists())
            publication.validate_publication_directory(out)
            page.parent.mkdir()
            page.write_bytes(specimen)
            findings = publication.validate_public_output(out)
            self.assertEqual([finding.split(": ")[1] for finding in findings], ["developer-feature"])


class LinkedAssetTests(unittest.TestCase):
    """A built page that links an ``assets/`` file that is not there fails the public-output check."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def missing(self) -> list[str]:
        return [finding for finding in publication.validate_public_output(self.root) if "missing-asset" in finding]

    def page(self, relative: str, markup: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(markup, encoding="utf-8")

    def test_a_demo_build_with_the_dev_view_links_only_files_that_exist(self) -> None:
        demo.build_demo(self.root, include_dev_view=True)
        self.assertEqual(self.missing(), [])

    def test_a_deleted_stylesheet_is_a_finding_for_each_page_that_links_it(self) -> None:
        demo.build_demo(self.root, include_dev_view=True)
        (self.root / "assets" / static.names().css).unlink()
        found = self.missing()
        self.assertTrue(any(finding.startswith("dev/komponenten.html:") for finding in found), found)
        self.assertIn(f"(../assets/{static.names().css})", " ".join(found))

    def test_a_path_that_does_not_reach_the_file_from_the_page_is_a_finding(self) -> None:
        static.write(self.root)
        css = static.names().css
        self.page("index.html", f'<link rel="stylesheet" href="assets/{css}">\n')
        self.page("protocols/a.html", f'<link rel="stylesheet" href="assets/{css}">\n')
        self.page("protocols/b.html", f'<link rel="stylesheet" href="../../x/assets/{css}">\n')
        self.page("protocols/c.html", f'<link rel="stylesheet" href="../assets/{css}">\n')
        self.page("protocols/d.html", '<img src="../assets/nothing.png">\n')
        found = self.missing()
        self.assertEqual(
            [finding.split(" (")[0] for finding in found],
            ["protocols/a.html:1: missing-asset", "protocols/b.html:1: missing-asset", "protocols/d.html:1: missing-asset"],
        )

    def test_what_is_no_link_to_a_local_file_is_no_finding(self) -> None:
        static.write(self.root)
        css = static.names().css
        self.page("index.html", "\n".join((
            '<link rel="stylesheet" href="https://cdn.example/assets/x.css">',
            '<script src="//cdn.example/assets/x.js"></script>',
            f'<link rel="stylesheet" href="assets/{css}?v=2#top">',
            '<p>&lt;a href=&quot;assets/gone.css&quot;&gt; links nothing</p>',
            '<p data-src="assets/gone.css">x</p>',
            '<a href="assets-of-all-kinds.html">x</a>',
            "<a href='other.html'>assets/ are listed on this page</a>",
        )))
        self.assertEqual(self.missing(), [])

    # Value: protects=the public-output check ends in findings, not a traceback; fails_when=a malformed link or an over-long name raises out of the asset check.
    def test_a_malformed_link_beside_an_asset_link_does_not_stop_the_check(self) -> None:
        for foreign in ("https://[broken", "//[x/assets/a.css", "https://a\u2100b.de/assets/a.css"):
            with self.subTest(foreign=foreign):
                self.page("index.html", f'<a href="{foreign}">x</a> <img src="assets/gone.png">\n')
                self.assertEqual(self.missing(), ["index.html:1: missing-asset (assets/gone.png)"])
        self.page("index.html", f'<img src="assets/{"a" * 5000}.png">\n')
        self.assertEqual(len(self.missing()), 1)

    def test_the_publication_check_refuses_a_site_with_a_missing_asset(self) -> None:
        demo.build_demo(self.root)
        publication.validate_publication_directory(self.root)
        index = self.root / "index.html"
        index.write_text(index.read_text(encoding="utf-8") + '\n<img src="assets/gone.png">\n', encoding="utf-8")
        with self.assertRaisesRegex(publication.PublicationStateError, "missing-asset"):
            publication.validate_publication_directory(self.root)


class ValidatorTests(unittest.TestCase):
    def test_a_denied_string_in_css_or_js_is_a_finding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            static.write(root)
            self.assertEqual(publication.validate_public_output(root), [])
            for name in ("assets/a.css", "assets/deep/b.js", "c.JS"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("/* x */\n/* /Users/someone/site.css */\nlet a = 'file:///x';\n", encoding="utf-8")
                with self.subTest(name):
                    self.assertEqual(publication.validate_public_output(root), [f"{name}:2: local-path", f"{name}:3: file-url"])
                path.unlink()


if __name__ == "__main__":
    unittest.main()
