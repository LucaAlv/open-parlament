from __future__ import annotations

import argparse
import copy
import html
import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

import _support  # noqa: F401
import _daten_fixture
import build_site as b
import data_export
import member_rows
import data_manifest
import data_recipes
from render.pages import daten
import persist_store as pulse_store
from features import all_selection



#: Where the files of a data release lie, flat, as GitHub serves them.
RELEASE = "https://github.com/LucaAlv/open-parlament/releases/download/data-2026.12.20/"


class _ScrollRegionFinder(HTMLParser):
    """Collects every .table-scroll tag and every pre inside #loslegen, whatever the attribute order."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[dict] = []
        self._in_loslegen = False

    def handle_starttag(self, tag, attrs):
        attrs = {k: (v or "") for k, v in attrs}
        if tag == "section" and attrs.get("id") == "loslegen":
            self._in_loslegen = True
        if "table-scroll" in attrs.get("class", "").split() or (tag == "pre" and self._in_loslegen):
            self.found.append({"tag": tag, "attrs": attrs})

    def handle_endtag(self, tag):
        if tag == "section":
            self._in_loslegen = False


def _scroll_regions(markup: str) -> list[dict]:
    finder = _ScrollRegionFinder()
    finder.feed(markup)
    return finder.found


READINESS = {"votes": "ready", "aw-profiles": "unavailable", "mp-roster": "ready"}


def build_manifest(tmp: Path) -> tuple[dict, dict]:
    db_path = tmp / "pulse.sqlite"
    ids = _daten_fixture.seed_store(db_path)
    conn = pulse_store.connect(db_path)
    try:
        mps, lookup = member_rows.collect_abgeordnete(conn)
    finally:
        conn.close()
    manifest = data_export.export_distribution_data(
        db_path,
        tmp / "exports",
        readiness=READINESS,
        commit="abc123",
    )
    return manifest, lookup


class DatenPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)
        self.addCleanup(self._tmpdir.cleanup)
        self.manifest, self.lookup = build_manifest(self.tmp)
        self.html = daten.render_database_page(
            self.manifest,
            data_base_url=RELEASE,
            mp_lookup=self.lookup,
            document_numbers={"20/100", "20/101"},
            bill_slugs={"bill-vg-1"},
            features=all_selection(),
        )

    # Value: protects=a reader who sees a suffixed revision is told what it means, and a bare one carries no such note; fails_when=-dirty-/-unverified revisions render without an explanation or a clean one gets one, or a short or upper-case id without a hyphen is taken for a release; why_new=the suffix was explained only in DATA.md; seam=render_database_page; no_claim=wording
    def test_a_suffixed_revision_is_explained_next_to_the_commit(self) -> None:
        def provenance(commit: str) -> str:
            html = daten.render_database_page(
                dict(self.manifest, commit=commit),
                data_base_url=RELEASE,
                mp_lookup=self.lookup,
                document_numbers=set(),
                bill_slugs=set(),
                features=all_selection(),
            )
            return re.search(r'<p class="provenance-line">(.*?)</p>', html, re.S).group(1)

        self.assertNotIn("Änderungen", provenance("abc123def456"))
        self.assertRegex(provenance("abc123def456-dirty-0123abcd"), r"Commit abc123def456-dirty-0123abcd.*Änderungen")
        self.assertRegex(provenance("abc123def456-unverified-0123abcd"), r"Commit abc123def456-unverified-0123abcd.*nicht prüfen")
        for odd in ("abc123", "ABC123DEF456"):  # not a bare 12-digit id, with no hyphen: still no release revision
            with self.subTest(odd=odd):
                self.assertRegex(provenance(odd), rf"Commit {odd}.*Änderungen")

    # Value: protects=the download panel shows the manifest's licence string with its "LICENSE-DATA.md" mention linked to the release's copy and keeps the sources.html#lizenz link, and a manifest without a licence shows only the placeholder pointer; fails_when=the string is dropped, the file link points at the repository or another release, or the placeholder shows beside a real string; why_new=step 4 of the Impressum/licence plan; seam=render_daten_downloads; no_claim=the string's content
    def test_the_licence_line_links_the_release_licence_file(self) -> None:
        def licence_line(manifest, base=RELEASE) -> str:
            html = daten.render_daten_downloads(manifest, data_base_url=base)
            return re.search(r'<p class="licence-line">(.*?)</p>', html, re.S).group(1)

        short = b.default_license_text()
        for base in ("https://example.org/data-2026.11.01/", RELEASE):
            with self.subTest(base=base):
                line = licence_line(dict(self.manifest, license=short), base)
                href = f"{base}LICENSE-DATA.md"
                self.assertIn(f'Details in <a href="{href}">LICENSE-DATA.md</a>.', line)
                self.assertIn('<a href="sources.html#lizenz">', line)
                self.assertNotIn("siehe Quellen und Methode", line)
        custom = licence_line(dict(self.manifest, license="CC BY 4.0 <b>"))
        self.assertIn("CC BY 4.0 &lt;b&gt; (<a href=", custom)
        self.assertEqual(licence_line(dict(self.manifest, license="")), '<a href="sources.html#lizenz">Lizenzhinweis: siehe Quellen und Methode</a>')

    def test_no_sample_table_or_search_box(self) -> None:
        # The shared dark-theme stylesheet still lists .sample-table in an
        # unrelated selector (harmless, unrelated to this page); this page
        # itself must have no such element or the old filter box.
        self.assertNotIn('class="sample-table"', self.html)
        self.assertNotIn("data-table-search", self.html)

    # Value: protects=a keyboard reader sees which wide table or code block on Daten has the focus; fails_when=either selector is missing from every rule that draws the outline; why_new=a second .table-scroll:focus-visible rule with only a radius let the old check pass without any ring; seam=_daten_page_styles; no_claim=the ring as drawn
    def test_every_scroll_region_kind_carries_a_focus_ring(self) -> None:
        ringed = [
            selector.strip()
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", daten._daten_page_styles())
            if "outline:2px solid var(--blue)" in body
            for selector in selectors.split(",")
        ]
        self.assertIn(".table-scroll:focus-visible", ringed)
        self.assertIn(".loslegen pre:focus-visible", ringed)

    def test_every_recipe_title_present(self) -> None:
        for recipe in data_recipes.RECIPES:
            with self.subTest(recipe=recipe["id"]):
                self.assertIn(recipe["title"], self.html)

    def test_eyebrow_and_lede_count_the_recipes(self) -> None:
        word = {7: "sieben", 8: "acht", 9: "neun", 10: "zehn", 11: "elf", 12: "zwölf", 13: "dreizehn", 14: "vierzehn", 15: "fünfzehn", 16: "sechzehn", 17: "siebzehn", 18: "achtzehn"}[len(data_recipes.RECIPES)]
        self.assertIn(f'<span class="eyebrow">{word.capitalize()} Abfragen</span>', self.html)
        self.assertIn(f"Diese {word} SQL-Abfragen", self.html)

    def test_sha256_is_present_full_length(self) -> None:
        self.assertIsNotNone(re.search(r"[0-9a-f]{64}", self.html))

    def test_sizes_come_from_the_manifest(self) -> None:
        expected = data_manifest.format_size_de(self.manifest["files"][0]["bytes"])
        self.assertIn(expected, self.html)

    def test_german_number_formatting_never_bare_thousands(self) -> None:
        total = self.manifest["total_rows"]
        self.assertIn(b.pulse_html.format_int(total), self.html)

    def test_null_cell_renders_em_dash_not_none(self) -> None:
        self.assertNotIn(">None<", self.html)

    def test_mp_link_resolves_for_a_canonical_person(self) -> None:
        ada_cid = self.lookup["dip:ada"]
        self.assertIn(f'href="abgeordnete/{ada_cid}.html"', self.html)

    def test_mp_link_is_plain_text_when_the_identity_key_does_not_resolve(self) -> None:
        # Vera Stimme's identity_key is profile:..., never registered in the
        # lookup (she gets no page), so R3 must render her name unlinked.
        self.assertIn("Vera Stimme", self.html)
        cell = re.search(r"<td>[^<]*Vera Stimme[^<]*</td>", self.html)
        self.assertIsNotNone(cell)
        self.assertNotIn("<a ", cell.group(0))

    def test_document_link_resolves_when_document_number_known(self) -> None:
        self.assertIn("protocols/plenarprotokoll-20-100.html", self.html)

    def test_document_link_absent_when_document_number_unknown(self) -> None:
        html = daten.render_database_page(
            self.manifest,
            data_base_url=RELEASE,
            mp_lookup=self.lookup,
            document_numbers=set(),
            bill_slugs=set(),
            features=all_selection(),
        )
        self.assertNotIn("protocols/plenarprotokoll-20-100.html", html)

    def test_proceeding_link_resolves_when_slug_known(self) -> None:
        self.assertIn("bills/bill-vg-1.html", self.html)

    def test_proceeding_link_absent_when_slug_unknown(self) -> None:
        html = daten.render_database_page(
            self.manifest,
            data_base_url=RELEASE,
            mp_lookup=self.lookup,
            document_numbers={"20/100", "20/101"},
            bill_slugs=set(),
            features=all_selection(),
        )
        self.assertNotIn("bills/bill-vg-1.html", html)

    def test_no_hex_colours_in_the_page_specific_css(self) -> None:
        css = daten._daten_page_styles()
        root_end = css.index("}", css.index(":root")) + 1
        after_root = css[root_end:]
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,6}\b", after_root), [])

    def test_print_media_block_present(self) -> None:
        self.assertIn("@media print", daten._daten_page_styles())

    def test_schema_anchor_is_not_inside_a_details_element(self) -> None:
        # id="table-speeches" must sit on a visible element, not inside a
        # collapsed <details>, so #table-speeches resolves even when closed.
        match = re.search(r'<div class="table-row" id="table-speeches">', self.html)
        self.assertIsNotNone(match)
        self.assertEqual(self.html.count('<summary>Spalten'), len(self.manifest["tables"]))

    def test_result_tables_have_caption_and_scoped_headers(self) -> None:
        self.assertIn('<caption class="visually-hidden">', self.html)
        self.assertIn('<th scope="col">', self.html)

    # Value: protects=a keyboard reader can reach every Daten scrolling region, the wide tables and the three code blocks, and hear what each holds, as DESIGN.md (Accessibility) asks; fails_when=a table-scroll or a loslegen pre renders without tabindex="0" or role="region", with an empty or repeated aria-label, a label equal to a recipe title, or a code-block label that omits its caption; why_new=the code blocks had no tabindex and the recipe results carried their section's own name; seam=render_daten_recipes/render_database_page; no_claim=the wording of the table labels
    def test_every_scroll_region_is_focusable_and_named(self) -> None:
        regions = _scroll_regions(self.html)
        tables = [r for r in regions if r["tag"] == "div"]
        pres = [r for r in regions if r["tag"] == "pre"]
        self.assertTrue(tables, "expected at least one table-scroll region")
        self.assertEqual(len(pres), 3)
        labels: list[str] = []
        for region in regions:
            attrs = region["attrs"]
            self.assertEqual(attrs.get("tabindex"), "0", attrs)
            self.assertEqual(attrs.get("role"), "region", attrs)
            self.assertTrue((attrs.get("aria-label") or "").strip(), f"aria-label must not be empty: {attrs}")
            labels.append(attrs["aria-label"])
        self.assertEqual(len(labels), len(set(labels)), f"labels must be unique: {labels}")
        titles = {html.unescape(t) for t in re.findall(r"<h3 id=\"recipe-[^\"]*\">(.*?)</h3>", self.html)}
        self.assertTrue(titles)
        self.assertFalse(titles & set(labels), "a region must not share its section's title")
        for pre, caption in zip(pres, ("Shell (sqlite3)", "Python (stdlib)", "Pandas")):
            self.assertIn(caption, pre["attrs"]["aria-label"])

    # Value: protects=the scroll-region finder in this file does not skip a region whose class is not its first attribute; fails_when=the finder reads only class-first tags; why_new=the earlier regex skipped such a tag, so a region without tabindex could pass; seam=none; no_claim=the page
    def test_the_scroll_region_finder_ignores_attribute_order(self) -> None:
        found = _scroll_regions('<div aria-label="x" class="a table-scroll"><table></table></div><div class="table-scroll-not"></div>')
        self.assertEqual([r["attrs"].get("aria-label") for r in found], ["x"])

    # Value: protects=a screen-reader user who enters the collapsed relationships table hears how many rows it really holds, and the two relationship tables together hold every foreign key; fails_when=the region's label counts the rows of the table above it too, or a foreign key is in neither table; why_new=the label said "Alle Beziehungen (52)" on a table of 44 rows; seam=render_daten_schema; no_claim=the wording of the visible summary
    def test_the_collapsed_relationships_label_counts_its_own_rows(self) -> None:
        _chips, _tables, block = daten.render_daten_schema(self.manifest)
        regions = re.findall(r'<div class="table-scroll"[^>]*aria-label="([^"]*)"[^>]*>(.*?)</div>', block, re.S)
        self.assertEqual(len(regions), 2, "the fixture must have more foreign keys than the first table shows")
        rows = [len(re.findall(r"<tr>\s*<td>", body)) for _label, body in regions]
        self.assertEqual(sum(rows), sum(len(table["foreign_keys"]) for table in self.manifest["tables"]))
        self.assertEqual(regions[1][0], f"Weitere Beziehungen ({rows[1]})")

    # Value: protects=both relationship tables name their columns, with the same words in the same order; fails_when=the collapsed table has no header row, or one that differs from the table above; why_new=the collapsed rows stood without column names; seam=none
    def test_the_collapsed_relationships_repeat_the_column_headers(self) -> None:
        _chips, _tables, block = daten.render_daten_schema(self.manifest)
        heads = [re.findall(r'<th scope="col">(.*?)</th>', table) for table in re.findall(r"<table>(.*?)</table>", block, re.S)]
        self.assertEqual(heads, [["Tabelle", "Spalte", "Ziel", "Löschen"]] * 2)

    # Value: protects=a screen-reader user who opens the collapsed relationships table is told by the visible summary how many rows it holds, the number its region label gives; fails_when=the summary counts rows the region does not hold; why_new=the summary said "Alle 52 Beziehungen" over a table of 44 rows; seam=render_daten_schema; no_claim=the first table
    def test_the_relationships_summary_names_the_rows_it_holds(self) -> None:
        _chips, _tables, block = daten.render_daten_schema(self.manifest)
        details = re.search(r"<details><summary>(.*?)</summary>(.*?)</details>", block, re.S)
        self.assertIsNotNone(details)
        rows = len(re.findall(r"<tr>\s*<td>", details.group(2)))
        self.assertEqual(details.group(1), f"Weitere Beziehungen ({rows})")
        self.assertEqual(re.search(r'aria-label="([^"]*)"', details.group(2)).group(1), details.group(1))

    def r7_block(self, page: str) -> str:
        return re.search(r'id="recipe-r7-politikfelder-jahre-title"(.*?)</section>', page, re.S).group(1)

    # Value: protects=the Daten page shows r7 as an excerpt and says so with the totals of the data: five rows, seven of 17
    #   columns, the year without a thousands separator, the caveat a reader needs beside it, and the CSV named only where
    #   the page links one; fails_when=2,000 rows reach the page, the excerpt passes for the whole result, or the year reads
    #   "2.024"; why_new=r7 is the first recipe without LIMIT 5; seam=render_database_page; no_claim=layout
    def test_r7_is_shown_as_an_excerpt_that_names_the_whole(self) -> None:
        block = self.r7_block(self.html)
        self.assertEqual(re.findall(r'<th scope="col">(.*?)</th>', block), [
            "wahlperiode", "jahr", "fraktion", "politikfeld", "anteil_zeichen_prozent", "plenum_zeichen_prozent", "duenn"])
        rows = re.findall(r"<tr>(<td.*?)</tr>", block, re.S)
        self.assertEqual(len(rows), 5)
        self.assertEqual(re.findall(r">([^<]+)</td>", rows[1]), ["20", "2024", "SPD", "Soziales", "60,0", "69,0", "0"])
        self.assertIn("Auszug: 5 von 6 Zeilen, 7 von 17 Spalten. Die CSV enthält alle.", block)
        self.assertIn(html.escape(data_recipes.RECIPES_BY_ID["r7-politikfelder-jahre"]["caveat"]), block)
        self.assertIn("Auszug: 5 von 6 Zeilen, 7 von 17 Spalten.</p>", self.r7_block(daten.render_database_page(self.manifest)))
        many = copy.deepcopy(self.manifest)
        recipe = many["recipes"][6]
        recipe["rows"] = recipe["rows"] * 400
        self.assertIn("Auszug: 5 von 2.400 Zeilen, 7 von 17 Spalten.", self.r7_block(daten.render_database_page(many)))
        self.assertEqual(self.html.count("Auszug: "), sum("excerpt" in data_recipes.RECIPES_BY_ID[r["id"]] and bool(r["rows"]) for r in self.manifest["recipes"]))

    def test_recipe_sql_shown_verbatim(self) -> None:
        for recipe in data_recipes.RECIPES:
            with self.subTest(recipe=recipe["id"]):
                self.assertIn(f"<pre><code>{html.escape(recipe['sql'], quote=True)}</code></pre>", self.html)

    def test_artifact_links_use_the_release_address_and_table_count(self) -> None:
        self.assertIs(data_manifest.validate_manifest(self.manifest, "fixture"), self.manifest)
        for base in ("https://example.org/data-2026.11.01/", RELEASE):
            with self.subTest(base=base):
                page = daten.render_database_page(self.manifest, data_base_url=base)
                artifacts = [file for file in self.manifest["files"] if file["kind"] in ("codebook", "license", "recipe_csv")]
                self.assertEqual(len(artifacts), 20)
                for file in artifacts:
                    self.assertIn(f'href="{base}{file["name"]}"', page)
                    self.assertTrue((self.tmp / "exports" / self.manifest["generation"] / file["name"]).is_file())
                table_count = sum(file["kind"] == "table_csv" for file in self.manifest["files"])
                self.assertIn(f"CSV-Tabellen ({table_count})", page)
                self.assertEqual(page.count("Ergebnis als CSV"), len(data_recipes.RECIPES))
        r5_block = re.search(r'id="recipe-r5-vorgaenge-meiste-reden-title"(.*?)</section>', self.html, re.S).group(1)
        self.assertEqual(re.findall(r'<th scope="col">(.*?)</th>', r5_block), ["wahlperiode", "title", "typ", "erste_drucksache", "reden", "sitzungen"])
        self.assertIn("BT-PlPr. 20/100", r5_block)

    def test_manifest_of_another_export_format_is_rejected(self) -> None:
        # Pre-release: no older manifest shape is rendered (CLAUDE.md).
        for export_format in (data_manifest.EXPORT_FORMAT - 1, data_manifest.EXPORT_FORMAT + 1):
            with self.subTest(export_format=export_format):
                manifest = dict(copy.deepcopy(self.manifest), export_format=export_format)
                with self.assertRaisesRegex(RuntimeError, "not the current format"):
                    data_manifest.validate_manifest(manifest, "old")

    def test_non_list_files_fails_with_named_error(self) -> None:
        manifest = dict(copy.deepcopy(self.manifest), files={"0": self.manifest["files"][0]})
        with self.assertRaisesRegex(RuntimeError, "files is not list"):
            data_manifest.validate_manifest(manifest, "dict files")

    # Value: protects=a manifest that is not a JSON object is refused naming the --data-manifest source, or the exporter's own subject when it validates its output; fails_when=the subject default drops the flag and source or the object check is removed; why_new=the problem-list errors are pinned but the not-an-object branch was never reached; seam=none; no_claim=the manifest the operator supplied can be read
    def test_manifest_that_is_not_an_object_names_its_source(self) -> None:
        with self.assertRaisesRegex(RuntimeError, r"^error: --data-manifest remote\.json is not a JSON object$"):
            data_manifest.validate_manifest([self.manifest], "remote.json")
        with self.assertRaisesRegex(RuntimeError, r"^error: the export's new datenstand\.json is not a JSON object$"):
            data_manifest.validate_manifest(None, "new export", subject="the export's new datenstand.json")

    # Value: protects=a --data-manifest with a bad sqlite size, repeated recipe id or table CSV list that does not match the tables is refused before rendering links to absent files; fails_when=those inventory checks are dropped; why_new=extends the table of inventory faults, which omitted these branches; seam=none; no_claim=remote fetch
    def test_new_manifest_rejects_missing_mistyped_or_malformed_inventory(self) -> None:
        def codebook(manifest):
            return next(file for file in manifest["files"] if file["kind"] == "codebook")

        def recipe_file(manifest):
            return next(file for file in manifest["files"] if file["kind"] == "recipe_csv")

        def licence(manifest):
            return next(file for file in manifest["files"] if file["kind"] == "license")

        cases = [
            ("missing codebook", "codebook", lambda m: m["files"].remove(codebook(m))),
            ("mistyped codebook", "codebook", lambda m: codebook(m).update(kind="table_csv")),
            ("missing licence file", "license needs exactly one", lambda m: m["files"].remove(licence(m))),
            ("two licence files", "license needs exactly one", lambda m: m["files"].append({**licence(m), "name": "LICENSE-DATA-2.md"})),
            ("misnamed licence file", "license needs exactly one", lambda m: licence(m).update(name="LICENSE.md")),
            ("missing recipe", "recipe_csv reference", lambda m: m["files"].remove(recipe_file(m))),
            ("mistyped recipe", "recipe_csv reference", lambda m: recipe_file(m).update(kind="table_csv")),
            ("missing kind", "kind unsupported", lambda m: codebook(m).pop("kind")),
            ("unsupported kind", "kind unsupported", lambda m: codebook(m).update(kind="html")),
            ("duplicate filename", "duplicate files name", lambda m: m["files"].append(dict(codebook(m)))),
            ("dangling reference", "recipe_csv reference", lambda m: m["recipes"][0].update(file="absent.csv")),
            ("wrong reference kind", "recipe_csv reference", lambda m: m["recipes"][0].update(file="DATA.md")),
            ("duplicate reference", "duplicate recipe_csv reference", lambda m: m["recipes"][1].update(file=m["recipes"][0]["file"])),
            ("orphan inventory", "dangling recipe_csv", lambda m: m["files"].append({**recipe_file(m), "name": "extra.csv"})),
            ("wrong bytes", "bytes must", lambda m: codebook(m).update(bytes=True)),
            ("negative bytes", "bytes must", lambda m: codebook(m).update(bytes=-1)),
            ("wrong rows", "rows must", lambda m: recipe_file(m).update(rows=True)),
            ("wrong hash", "sha256 must", lambda m: codebook(m).update(sha256="invalid")),
            ("missing table", "table_csv inventory", lambda m: m["files"].remove(next(f for f in m["files"] if f["kind"] == "table_csv"))),
            ("sqlite must be first", "sqlite, first", lambda m: m["files"].reverse()),
            ("row count mismatch", "rows mismatch", lambda m: recipe_file(m).update(rows=999)),
            ("duplicate columns", "unique column", lambda m: m["recipes"][0].update(columns=["id", "id"])),
            ("bad unpacked bytes", "unpacked_bytes must", lambda m: m["files"][0].update(unpacked_bytes=-1)),
            ("duplicate recipe id", "duplicate recipe id", lambda m: m["recipes"][1].update(id=m["recipes"][0]["id"])),
            ("extra table csv", "table_csv inventory", lambda m: m["files"].append({**next(f for f in m["files"] if f["kind"] == "table_csv"), "name": "nosuch-local.csv.gz"})),
            ("table csv not gzipped", "table_csv inventory", lambda m: next(f for f in m["files"] if f["kind"] == "table_csv").update(name="speeches-local.csv")),
        ]
        for bad_name in ("../DATA.md", "sub/DATA.md", "sub\\DATA.md", ".", "..", "", "DATA.md?query", "DATA.md#fragment", "bad\x00.md"):
            cases.append((bad_name, "plain file name", lambda m, name=bad_name: codebook(m).update(name=name)))
        for label, error, mutate in cases:
            with self.subTest(label=label):
                manifest = copy.deepcopy(self.manifest)
                mutate(manifest)
                with self.assertRaisesRegex(RuntimeError, error):
                    data_manifest.validate_manifest(manifest, label)

    # Value: protects=a --data-manifest whose coverage, counts or Stammdaten the page cannot read is refused by name; fails_when=it passes the check and the Daten page, a recipe caveat or the Analysen pages end in a traceback, or a missing list reads as "nothing excluded"; why_new=only three coverage keys were checked, for presence; seam=validate_manifest; no_claim=that the figures are right
    def test_a_manifest_the_datenstand_cannot_read_is_refused(self) -> None:
        excluded = {"document_number": "18/20", "date": None, "reason": "source_defect", "reason_detail": "Grund"}
        cut_sitting = {"document_number": "19/55", "date": "2018-10-11", "reden": 41, "zu_protokoll": 0, "unplaced_reden": 0}
        unindexed = {**cut_sitting, "reden": None, "zu_protokoll": None, "unplaced_reden": None}
        cut_period = {"wp": "19", "sittings": 1, "unindexed": 0, "reden": 41, "unplaced_reden": 0}
        cut_group = {"wp": "19", "reden_stored": 5, "reden_missing": 1}
        good = copy.deepcopy(self.manifest)
        good["coverage"]["excluded"] = [excluded]
        good["coverage"]["withheld"]["by_year"] = [{"reden_withheld": 1, "words_withheld": 2, "words_stored": 3}]
        good["coverage"]["cut_protocols"] = {
            "by_sitting": [cut_sitting, unindexed],
            "by_wahlperiode": [cut_period, {**cut_period, "wp": "21", "unindexed": 1}],
            "by_zusammenschluss": [cut_group, {**cut_group, "wp": "21", "reden_missing": None}]}
        good["stammdaten"] = {"stand": "2026-04-29T08:03:03+00:00", "sha256": "0" * 64}
        daten.render_database_page(data_manifest.validate_manifest(good, "good"))
        with tempfile.TemporaryDirectory() as tmp:
            b.write_analysen_pages(Path(tmp), good, [], {})
        coverage_cases = [
            ("excluded", None), ("excluded", {"18/20": "x"}), ("excluded", ["18/20"]), ("excluded", [{**excluded, "reason": 5}]),
            ("excluded", [{**excluded, "document_number": " "}]), ("excluded", [{"document_number": "18/20", "reason": "source_defect"}]),
            ("dossier_count", "813"), ("dossier_count", True), ("dossier_count", -1), ("catalog_count", "4696"),
            ("bausteine", ["votes"]), ("bausteine", {"unbekannt": "erfasst"}), ("bausteine", {"votes": 1}),
            ("withheld", None), ("withheld", {"by_year": 5}), ("withheld", {"by_year": [{"reden_withheld": 1}]}),
            ("cut_protocols", []), ("cut_protocols", {**good["coverage"]["cut_protocols"], "by_sitting": [{}]}),
            ("cut_protocols", {**good["coverage"]["cut_protocols"], "by_sitting": [{**cut_sitting, "reden": None}]}),
            *(("cut_protocols", {**good["coverage"]["cut_protocols"], "by_sitting": [row]}) for row in (
                {key: value for key, value in cut_sitting.items() if key != "document_number"}, {**cut_sitting, "document_number": "x/55"},
                {key: value for key, value in cut_sitting.items() if key != "date"}, {**cut_sitting, "date": 5}, {**cut_sitting, "date": "gestern"})),
            *(("cut_protocols", {**good["coverage"]["cut_protocols"], "by_sitting": [row]}) for row in (
                *({name: value for name, value in unindexed.items() if name != key} for key in ("reden", "zu_protokoll")),
                {**unindexed, "reden": "41"}, {**unindexed, "reden": 41})),
            ("cut_protocols", {**good["coverage"]["cut_protocols"], "by_wahlperiode": [{"wp": "19"}]}),
            ("cut_protocols", {**good["coverage"]["cut_protocols"], "by_zusammenschluss": [{**cut_group, "reden_missing": None}]}),
        ]
        cases = [(f"coverage.{key}", lambda m, key=key, value=value: m["coverage"].update({key: value})) for key, value in coverage_cases]
        cases += [(f"coverage.{key}", lambda m, key=key: m["coverage"].pop(key)) for key in ("excluded", "withheld", "cut_protocols")]
        cases += [(f"protocols.{key}", lambda m, key=key: m["protocols"].pop(key)) for key in ("first", "last", "to")]
        cases += [(f"protocols.{key}", lambda m, key=key: m["protocols"].update({key: 5})) for key in ("first", "last", "to")]
        cases += [("protocols.count", lambda m: m["protocols"].update(count="813")), ("votes.count", lambda m: m["votes"].update(members=None))]
        cases += [("stammdaten", lambda m, value=value: m.update(stammdaten=value)) for value in (
            "2026-04-29", {"stand": "gestern", "sha256": "0" * 64}, {"stand": 5, "sha256": "0" * 64}, {"stand": "2026-04-29T08:03:03+00:00"})]
        for number, (named, mutate) in enumerate(cases):
            with self.subTest(number=number, named=named):
                manifest = copy.deepcopy(good)
                mutate(manifest)
                with self.assertRaisesRegex(RuntimeError, f"is not a usable Daten manifest: .*{re.escape(named)}"):
                    data_manifest.validate_manifest(manifest, "bad")

    def test_recipe_copy_button_present_once_per_recipe(self) -> None:
        # Rendered hidden without JS - no dead button when the script did not
        # run - and revealed by recipe_copy_runtime_script().
        button = '<button type="button" class="recipe-copy" aria-live="polite" hidden>Kopieren</button>'
        self.assertEqual(self.html.count(button), len(data_recipes.RECIPES))
        recipe_sql = re.search(r'<div class="recipe-sql">(.*?)</div>', self.html, re.S).group(1)
        self.assertLess(recipe_sql.index("</pre>"), recipe_sql.index(button))

    def test_recipe_copy_script_writes_clipboard_with_selection_fallback(self) -> None:
        script = daten.recipe_copy_runtime_script()
        self.assertIn("navigator.clipboard.writeText(code.textContent).then(", script)
        self.assertIn('if (copy === latestCopy) flash("Kopiert");', script)
        self.assertIn("range.selectNodeContents(code);", script)
        self.assertIn('flash("Markiert – mit ⌘C/Strg+C kopieren");', script)
        self.assertNotIn("document.execCommand(", script)
        self.assertIn("button.hidden = false;", script)
        self.assertIn("!!(navigator.clipboard && window.isSecureContext)", script)

    def test_recipe_copy_script_is_emitted_once_after_page_scripts(self) -> None:
        self.assertEqual(self.html.count('document.querySelectorAll(".recipe-copy")'), 1)
        self.assertLess(self.html.index("open-parlament-ai-summaries-v1"), self.html.rindex("recipe-copy"))
        self.assertNotIn("file://", self.html)

    def test_recipe_copy_button_follows_pre_in_every_recipe_block(self) -> None:
        # The single-recipe check above only proves the first block; every
        # recipe's button must sit after its own </pre>, not just the first.
        button = '<button type="button" class="recipe-copy" aria-live="polite" hidden>Kopieren</button>'
        for block in re.findall(r'<div class="recipe-sql">(.*?)</div>', self.html, re.S):
            with self.subTest(block=block[:40]):
                self.assertLess(block.index("</pre>"), block.index(button))

    def test_recipe_copy_button_hidden_without_js_by_author_css(self) -> None:
        # [hidden] alone is not display:none once any author rule sets
        # display on the element (.recipe-copy sets display:inline-flex);
        # this rule is what actually keeps the button invisible until the
        # runtime script clears the attribute.
        self.assertIn(".recipe-copy[hidden] { display:none; }", daten._daten_page_styles())

    def test_recipe_copy_hidden_in_print_alongside_site_chrome(self) -> None:
        css = daten._daten_page_styles()
        print_block_start = css.index("@media print")
        print_block = css[print_block_start:css.index("}", print_block_start) + 1]
        self.assertIn(".recipe-copy", print_block)

    def test_recipe_copy_script_guards_before_reading_clipboard_state(self) -> None:
        script = daten.recipe_copy_runtime_script()
        guard = "if (!buttons.length) return;"
        self.assertIn(guard, script)
        self.assertLess(script.index(guard), script.index("clipboardAvailable"))

    def test_recipe_copy_per_button_guard_precedes_wiring_and_reveal(self) -> None:
        # A recipe row with no <code> block (markup drifted) must skip that
        # button rather than wire a handler onto a null reference, and the
        # click handler must be attached before the button is ever revealed.
        script = daten.recipe_copy_runtime_script()
        code_guard = script.index("if (!code) return;")
        wire = script.index('button.addEventListener("click", () => {')
        reveal = script.index("button.hidden = false;")
        self.assertLess(code_guard, wire)
        self.assertLess(wire, reveal)

    def test_late_clipboard_failure_never_overrides_a_newer_click_or_selection(self) -> None:
        # A rejection that settles after another copy click, or after the
        # reader selected something else, must not re-select its own SQL.
        script = daten.recipe_copy_runtime_script()
        self.assertIn("let latestCopy = 0;", script)
        self.assertLess(script.index("let latestCopy = 0;"), script.index("buttons.forEach("))
        click = script[script.index('button.addEventListener("click"'):script.index("button.hidden = false;")]
        self.assertLess(click.index("const copy = ++latestCopy;"), click.index("if (!clipboardAvailable)"))
        self.assertIn("const selectionAtClick = Array.from(", click)
        self.assertIn("return [range.startContainer, range.startOffset, range.endContainer, range.endOffset];", click)
        rejected = click[click.index('flash("Kopiert");'):]
        self.assertIn("if (copy !== latestCopy) return;", rejected)
        self.assertIn("(current ? current.rangeCount : 0) === selectionAtClick.length", rejected)
        self.assertIn("selectionAtClick.every(", rejected)
        self.assertNotIn("String(window.getSelection()", script)
        self.assertLess(rejected.index("if (copy !== latestCopy) return;"), rejected.index("const untouched ="))
        self.assertLess(rejected.index("const untouched ="), rejected.index("if (untouched) selectFallback();"))
        self.assertLess(rejected.index("if (untouched) selectFallback();"), rejected.index('else flash("Nicht kopiert");'))

    def test_recipe_copy_click_falls_back_before_touching_the_clipboard(self) -> None:
        # Without a secure context, selectFallback runs directly and returns
        # -- writeText is never reached from that branch.
        script = daten.recipe_copy_runtime_script()
        branch = script.index("if (!clipboardAvailable) {")
        direct_call = script.index("selectFallback();")
        write = script.index("navigator.clipboard.writeText(")
        self.assertLess(branch, direct_call)
        self.assertLess(direct_call, write)
        self.assertIn("if (selection) {", script)

    def test_recipe_copy_flash_clears_pending_timer_before_rescheduling(self) -> None:
        # Covers the rapid-double-click case: a second click while the first
        # "Kopiert" flash is still showing must cancel the first timer, not
        # stack a second one that later stomps the label back too early.
        script = daten.recipe_copy_runtime_script()
        clear = script.index("if (resetTimer) window.clearTimeout(resetTimer);")
        schedule = script.index("window.setTimeout(() => {")
        self.assertLess(clear, schedule)
        self.assertIn("button.textContent = defaultLabel;", script)

    def test_footer_issues_link_only_for_allowed_schemes(self) -> None:
        for url, expected in (
            ("https://example.org/issues", True),
            ("mailto:daten@example.org", True),
            ("javascript:alert(1)", False),
            ("", False),
        ):
            with self.subTest(url=url):
                manifest = dict(self.manifest, issues_url=url)
                html = daten.render_database_page(manifest, mp_lookup=self.lookup, features=all_selection())
                self.assertEqual(">Datenfehler melden" in html, expected)
                self.assertNotIn("javascript:", html)

    # Value: protects=the footer link says "(GitHub)" only where it goes to github.com, so a mailto: or site-relative --data-issues-url is not labelled as GitHub; fails_when=the label is fixed again or a look-alike host (github.com.evil.example, notgithub.com, an http:// or userinfo URL) is labelled GitHub; why_new=--data-issues-url accepts mailto: and a leading /, but the link always read "(GitHub)"; seam=none
    def test_footer_issues_link_says_github_only_for_github(self) -> None:
        github = "https://github.com/LucaAlv/open-parlament/issues/new?template=datenfehler.yml"
        for url, expected in (
            (github, True),
            ("https://GitHub.com/LucaAlv/open-parlament/issues", True),
            ("mailto:daten@example.org", False),
            ("/kontakt.html", False),
            ("https://example.org/issues", False),
            ("https://github.com.evil.example/issues", False),
            ("https://notgithub.com/issues", False),
            ("https://github.com@evil.example/issues", False),
            ("http://github.com/LucaAlv/open-parlament/issues", False),
            ("https://[::1/issues", False),  # urlsplit raises ValueError on the open bracket
        ):
            with self.subTest(url=url):
                manifest = dict(self.manifest, issues_url=url)
                html = daten.render_database_page(manifest, mp_lookup=self.lookup, features=all_selection())
                self.assertIn(">Datenfehler melden", html)
                self.assertEqual(">Datenfehler melden (GitHub)</a>" in html, expected)

    # Value: protects=the documented GitHub form URL (template and seite query) reaches the Daten footer as one href with the & escaped, so the report link opens the Datenfehler form with the page filled in; fails_when=safe_issues_url drops the query string or the href is not escaped; why_new=the footer test only used query-free URLs; seam=none
    def test_footer_issues_link_keeps_the_prefill_query(self) -> None:
        url = "https://github.com/LucaAlv/open-parlament/issues/new?template=datenfehler.yml&seite=database.html"
        manifest = dict(self.manifest, issues_url=url)
        html = daten.render_database_page(manifest, mp_lookup=self.lookup, features=all_selection())
        self.assertIn(
            '<a href="https://github.com/LucaAlv/open-parlament/issues/new?template=datenfehler.yml&amp;seite=database.html">Datenfehler melden (GitHub)</a>',
            html,
        )

    def test_release_state_line_is_escaped_exactly_once(self) -> None:
        manifest = dict(self.manifest, tag="release & <preview>")
        html = daten.render_daten_downloads(manifest, data_base_url="https://example.org/d/")
        self.assertIn("Rohdaten &middot; Release release &amp; &lt;preview&gt;", html)
        self.assertNotIn("&amp;amp;", html)


class DatenUnavailablePageTests(unittest.TestCase):
    def test_default_fallback_says_no_export_ran_and_names_no_removed_flag(self) -> None:
        html = daten.render_database_unavailable_page(all_selection())
        self.assertIn("keine SQLite-Datei exportiert", html)
        self.assertNotIn("--no-persist", html)

    def test_a_failed_export_is_named_instead_of_the_default(self) -> None:
        html = daten.render_database_unavailable_page(all_selection(), export_failed=True)
        self.assertIn("Der Datenexport dieses Builds ist fehlgeschlagen", html)
        self.assertNotIn("keine SQLite-Datei exportiert", html)


class ReleaseLinkTests(unittest.TestCase):
    """What the pages link to with the address of a data release, and without one."""

    def pages(self, base: str | None, tag: str) -> dict[str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            (output_dir / "data").mkdir(parents=True)
            manifest, lookup = build_manifest(Path(tmp))
            names = json.dumps(manifest["files"]).replace("-local.", f"-{tag}.")
            recipes = json.dumps(manifest["recipes"]).replace("-local.", f"-{tag}.")
            manifest = {**manifest, "tag": tag, "files": json.loads(names), "recipes": json.loads(recipes)}
            self.names = [file["name"] for file in manifest["files"]]
            self.tables = sum(file["kind"] == "table_csv" for file in manifest["files"])
            b.render_site(output_dir=output_dir, database_path=Path(tmp) / "pulse.sqlite", protocols=[], entries=[],
                          abg_mps=[], mp_lookup=lookup, manifest=manifest, data_base_url=base)
            return {path.name: path.read_text(encoding="utf-8") for path in output_dir.glob("*.html")}

    # Value: protects=every download link names a file as GitHub serves it, directly under the release's address; fails_when=a link, the curl line or the Python example carries the g-<hash> folder, a file of the release has no link, or an example names a "-local" file; why_new=release assets are flat, so every link with the folder was a 404; seam=the pages render_site writes; no_claim=that the release exists
    def test_with_a_release_every_file_is_linked_flat(self) -> None:
        pages = self.pages(RELEASE, "2026.12.20")
        links = set(re.findall(r'href="(https://github\.com/[^"]*/releases/[^"]*)"', pages["database.html"]))
        self.assertEqual(links, {RELEASE + name for name in self.names})
        self.assertIn(f"curl -LO {RELEASE}open-parlament-2026.12.20.sqlite.gz", pages["database.html"])
        self.assertIn(f'url = "{RELEASE}open-parlament-2026.12.20.sqlite.gz"', pages["database.html"])
        self.assertIn('pd.read_csv("speeches-2026.12.20.csv.gz"', pages["database.html"])
        self.assertIn("Rohdaten &middot; Release 2026.12.20", pages["database.html"])
        self.assertIn(f'href="{RELEASE}open-parlament-2026.12.20.sqlite.gz"', pages["sources.html"])
        self.assertIn('ist auf der Seite <a href="database.html">Daten</a> verlinkt', pages["sources.html"])
        self.assertIn("werden als SQLite-Datei veröffentlicht", pages["sources.html"])
        self.assertIn("Zum Datensatz: Downloads und SQL-Abfragen", pages["index.html"])
        for name, page in pages.items():
            with self.subTest(page=name):
                self.assertNotIn("-local.", page)
                self.assertNotRegex(page, r'href="(?:\./)?data/')

    # Value: protects=without a release no page links to, or describes how to fetch, a file that is nowhere online, and the Daten page says when the files come; fails_when=a link into data/, a "-local" file name, a download example or the word "herunterladen" remains, or the page loses coverage, recipes or schema with them; why_new=data/ is never uploaded, so every such link was dead on the public site; seam=the pages render_site writes; no_claim=wording beyond the sentence on the first release
    def test_without_a_release_no_page_offers_a_file(self) -> None:
        pages = self.pages(None, "local")
        for name, page in pages.items():
            with self.subTest(page=name):
                for promise in ('href="data/', "-local.", "curl -LO", "#loslegen", "herunterl", "Ergebnis als CSV", "Zum Datensatz: Downloads", "SQLite-Datei enthält",
                                'Daten</a> verlinkt'):
                    self.assertNotIn(promise, page)
        self.assertIn("Zum Datensatz: Tabellen und SQL-Abfragen", pages["index.html"])
        daten = pages["database.html"]
        self.assertIn(f"erscheinen mit der ersten Datenveröffentlichung: eine SQLite-Datei, {self.tables} CSV-Tabellen und", daten)
        self.assertNotIn("als SQLite-Datei und als CSV", daten)
        self.assertIn("erscheinen als SQLite-Datei mit der ersten Datenveröffentlichung", pages["sources.html"])
        for kept in ("Plenarprotokolle", 'id="recipe-r1-', "Beziehungen", 'href="sources.html#lizenz"'):
            self.assertIn(kept, daten)


class RenderSiteDatenWiringTests(unittest.TestCase):
    def test_render_site_writes_daten_page_from_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_dir = tmp_path / "site"
            output_dir.mkdir()
            (output_dir / "data").mkdir()
            manifest, lookup = build_manifest(tmp_path)
            database_path = tmp_path / "pulse.sqlite"
            b.render_site(
                output_dir=output_dir,
                database_path=database_path,
                protocols=[],
                entries=[],
                abg_mps=[],
                mp_lookup=lookup,
                manifest=manifest,
                data_base_url=RELEASE,
            )
            content = (output_dir / "database.html").read_text(encoding="utf-8")
            self.assertIn(manifest["files"][0]["sha256"], content)
            index_content = (output_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn(">Daten<", index_content)
            self.assertNotIn("Datenbank erkunden", index_content)


    # Value: protects=a build with a manifest writes the real Daten page with the legal links in its footer, and render_site hands the build's --data-base-url and operator values to datenschutz.html and impressum.html; fails_when=the Daten page footer loses the legal span (the demo only builds the "nicht erzeugt" page), or render_site passes the default base so the privacy page says downloads stay on this server while they leave it, or drops operator=; why_new=no other test renders database.html from a manifest through render_site and reads the legal pages it writes; seam=render_site; no_claim=wording of the legal pages
    def test_render_site_gives_the_daten_page_legal_links_and_the_legal_pages_their_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_dir = tmp_path / "site"
            (output_dir / "data").mkdir(parents=True)
            manifest, lookup = build_manifest(tmp_path)
            b.render_site(
                output_dir=output_dir, database_path=tmp_path / "pulse.sqlite", protocols=[], entries=[],
                abg_mps=[], mp_lookup=lookup, manifest=manifest, data_base_url="https://cdn.example.net/releases/",
                operator={"name": "Erika Muster", "email": "impressum@example.org"},
            )
            database = (output_dir / "database.html").read_text(encoding="utf-8")
            impressum = (output_dir / "impressum.html").read_text(encoding="utf-8")
            datenschutz = (output_dir / "datenschutz.html").read_text(encoding="utf-8")
        footer = database.split("<footer")[-1]
        self.assertIn('<span class="legal-links">&middot; <a href="impressum.html">Impressum</a>', footer)
        self.assertIn('<a href="datenschutz.html">Datenschutz</a>', footer)
        self.assertIn("Die Datendownloads der Seite „Daten“ liegen auf cdn.example.net;", datenschutz)
        self.assertIn("Erika Muster", impressum)
        self.assertIn('<a href="mailto:impressum@example.org">', impressum)
        self.assertNotIn('data-operator-missing="name"', impressum)

    # Value: protects=a build without a manifest (no store, a failed export) offers no downloads, so datenschutz.html names no download host even for a remote --data-base-url; fails_when=render_site hands the base to the privacy page unconditionally and it describes downloads that do not exist; why_new=/ship red-team review 2026-11-01, the manifest test above only covers a build with downloads; seam=render_site; no_claim=the Daten unavailable page's own text
    def test_without_a_manifest_the_privacy_page_names_no_download_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_dir = tmp_path / "site"
            (output_dir / "data").mkdir(parents=True)
            b.render_site(
                output_dir=output_dir, database_path=tmp_path / "pulse.sqlite", protocols=[], entries=[],
                abg_mps=[], mp_lookup={}, manifest=None, data_base_url="https://cdn.example.net/releases/",
                data_export_error="no store",
            )
            datenschutz = (output_dir / "datenschutz.html").read_text(encoding="utf-8")
        self.assertNotIn("Die Datendownloads der Seite", datenschutz)
        self.assertNotIn("cdn.example.net", datenschutz)


def write_browser_fixture(output: Path) -> None:
    block = '<div class="recipe-sql"><pre><code>SELECT 1; SELECT 1;</code></pre><button type="button" class="recipe-copy" hidden>Kopieren</button></div>'
    output.write_text(
        '<!doctype html><meta charset="utf-8">' + block * 2 + daten.recipe_copy_runtime_script(),
        encoding="utf-8",
    )
    # The full page, for the scrolling and print checks: recipes.html stays a snippet for the copy check.
    with tempfile.TemporaryDirectory() as tmp:
        manifest, lookup = build_manifest(Path(tmp))
        page = daten.render_database_page(
            manifest,
            data_base_url=RELEASE,
            mp_lookup=lookup,
            document_numbers={"20/100", "20/101"},
            bill_slugs={"bill-vg-1"},
            features=all_selection(),
        )
    (output.parent / "daten.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    if "--browser-fixture" in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("--browser-fixture", type=Path, required=True)
        write_browser_fixture(parser.parse_args().browser_fixture)
    else:
        unittest.main()
