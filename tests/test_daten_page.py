from __future__ import annotations

import argparse
import copy
import html
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import _daten_fixture
import build_site as b
import data_export
import data_manifest
import data_recipes
import member_rows
import persist_store as pulse_store
import publish_release
import publication_state
from published_releases import PublishedRelease
from render import static
from render.components.releases import code
from render.pages import daten

#: Where the files of a data release lie, flat, as GitHub serves them.
RELEASE = "https://github.com/LucaAlv/open-parlament/releases/download/data-2026.12.20/"
TAG = "2026.12.20"
OLDER = "2026.09.13"


def build_manifest(tmp: Path) -> tuple[dict, dict]:
    db_path = tmp / "pulse.sqlite"
    _daten_fixture.seed_store(db_path)
    conn = pulse_store.connect(db_path)
    try:
        _mps, lookup = member_rows.collect_abgeordnete(conn)
    finally:
        conn.close()
    return data_export.export_distribution_data(db_path, tmp / "exports", commit="abc123"), lookup


def tagged(manifest: dict, tag: str) -> dict:
    """The manifest as an export under ``tag`` writes it."""
    return {**manifest, "tag": tag, **{key: json.loads(json.dumps(manifest[key]).replace(f"-{manifest['tag']}.", f"-{tag}.")) for key in ("files", "recipes")}}


def correction(number: int = 1, old: object = 312, new: object = 310) -> dict:
    return {"table": "speeches", "key": f"ID2110{number:04}", "column": "word_count", "old": old, "new": new, "reason": "Ein Zwischenruf zählte mit."}


def published(manifest: dict, *, stable: str | None = None, corrections: list[dict] | None = None, base: str = RELEASE) -> tuple[PublishedRelease, ...]:
    """Two releases, the newer one being ``manifest``'s. ``stable`` names the reviewed one."""
    def item(version: str, released: str, summary: str, moved: list[dict]) -> PublishedRelease:
        return PublishedRelease(
            version, base.replace(TAG, version), {"released": released, "summary": summary, "corrections": moved, "previous_version": None},
            tagged(manifest, version) if version in (TAG, stable) else None, "2026-10-04" if version == stable else None)

    return (item(TAG, "2026-12-20", "Sitzungen bis 20/101.", corrections or []), item(OLDER, "2026-09-13", "Erste Veröffentlichung.", []))


def text_of(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def part(page: str, anchor: str) -> str:
    """The section with the id ``anchor``."""
    return re.search(rf'<section [^>]*id="{anchor}".*?</section>', page, re.S).group(0)


def recipe(page: str, recipe_id: str) -> str:
    return re.search(rf'<details [^>]*id="recipe-{recipe_id}-title".*?</details>', page, re.S).group(0)


class DatenPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        cls.local, cls.lookup = build_manifest(cls.tmp)
        cls.manifest = tagged(cls.local, TAG)
        cls.links = {"mp_lookup": cls.lookup, "document_numbers": {"20/100", "20/101"}, "bill_slugs": {"bill-vg-1"}}

    def page(self, releases: tuple[PublishedRelease, ...] = (), manifest: dict | None = None, **links) -> str:
        return daten.page(manifest or (self.manifest if releases else self.local), releases=releases, **{**self.links, **links})

    # -- the releases ------------------------------------------------------

    def primary(self, page: str) -> list[str]:
        return re.findall(r'<a class="ctl primary" href="([^"]+)"', page)

    # Value: protects=a reader who cites gets the reviewed release first and as the one main download, with the day a person reviewed it, and the newest one beside it; fails_when=the order, the primary control, the date or a file of the other release is mixed up; why_new=the page knew one release; seam=daten.page; no_claim=wording
    def test_an_older_stable_release_stands_first_and_is_the_one_main_download(self) -> None:
        page = self.page(published(self.manifest, stable=OLDER))
        self.assertLess(page.index(f'id="stable-{OLDER}"'), page.index(f'id="main-{TAG}"'))
        old, new = RELEASE.replace(TAG, OLDER), RELEASE
        self.assertEqual(self.primary(page), [f"{old}open-parlament-{OLDER}.sqlite.gz"])
        self.assertIn(f'<a class="ctl" href="{new}open-parlament-{TAG}.sqlite.gz"', page)
        self.assertIn("Von Hand geprüft am 04.10.2026", text_of(page))
        self.assertIn("Der laufende Stand enthält neuere Sitzungen und Korrekturen.", page)
        self.assertNotIn("zugleich der stabile", page)
        citation = text_of(part(page, "zitieren"))
        self.assertIn(f"Release {OLDER}", citation)
        self.assertIn(f"https://github.com/LucaAlv/open-parlament/releases/tag/data-{OLDER}", citation)
        self.assertNotIn(TAG, citation)
        self.assertIn("Ist eine Sitzung noch nicht im stabilen Stand, den laufenden Stand mit seinem Datum zitieren.", citation)

    def test_main_alone_keeps_the_outline_control_and_is_the_cited_release(self) -> None:
        page = self.page(published(self.manifest))
        self.assertEqual(self.primary(page), [])  # the primary control is stable's (DESIGN.md, "Daten.")
        self.assertIn(f'<a class="ctl" href="{RELEASE}open-parlament-{TAG}.sqlite.gz"', page)
        self.assertLess(page.index(f'id="main-{TAG}"'), page.index("Noch kein stabiler Stand"))
        self.assertNotIn("Von Hand geprüft am", page)
        self.assertIn(f"releases/tag/data-{TAG}", part(page, "zitieren"))
        self.assertNotIn("nicht im stabilen Stand", page)

    def test_the_newest_release_can_be_both(self) -> None:
        page = self.page(published(self.manifest, stable=TAG))
        self.assertIn(f'id="stable-{TAG}"', page)
        self.assertIn(f'id="main-{TAG}"', page)
        self.assertIn("Zurzeit ist er zugleich der stabile.", page)
        self.assertNotIn("enthält neuere Sitzungen", page)
        self.assertNotIn("nicht im stabilen Stand", page)
        self.assertEqual(len(self.primary(page)), 1)

    # Value: protects=before the first release, and in any local build, the page offers no file, no citation and no promise of a date, and does not claim that no release exists, which it cannot know; fails_when=a link into data/, a "-local" name or a download control remains, or coverage and recipes go with them; why_new=data/ is never uploaded; seam=daten.page; no_claim=wording
    def test_a_local_export_offers_no_file_and_keeps_coverage_and_recipes(self) -> None:
        page = self.page()
        for promise in ("-local.", "ctl primary", "herunterladen (", "Ergebnis als CSV", "Noch kein", 'data-component="citation"', 'data-component="changes"'):
            self.assertNotIn(promise, page)
        tables = sum(file["kind"] == "table_csv" for file in self.local["files"])
        self.assertIn(f"{tables} CSV-Tabellen und DATA.md", page)
        self.assertIn("lokaler Build", page)
        self.assertIn("Sitzungen je Jahr", part(page, "abdeckung"))
        self.assertEqual(page.count('<details class="fold" id="recipe-'), len(data_recipes.RECIPES))
        self.assertIn('href="sources.html#lizenz"', page)

    # Value: protects=the reviewer of a candidate (--data-tag without an address) is not told that the named release is a local build; fails_when=the texts ask only whether releases are listed; why_new=the Stand line said "Release X" above "lokaler Build"; seam=daten.page; no_claim=wording
    def test_a_release_without_an_address_is_not_called_a_local_build(self) -> None:
        page = self.page(manifest=self.manifest)
        self.assertNotIn("lokale", page)
        self.assertNotIn("gehört zu keiner", page)
        self.assertEqual(text_of(page).count(f"Release {TAG}"), 3)  # Stand line, releases, citation
        self.assertNotIn("herunterladen (", page)

    def test_the_sections_follow_the_order_of_design_md(self) -> None:
        page = self.page(published(self.manifest, stable=OLDER))
        marks = ['class="stand"', 'class="lead"', 'class="releases"', "Der laufende Stand enthält", 'id="zitieren"', 'id="abdeckung"', 'id="aenderungen"', 'id="rezepte"', 'id="schema"']
        places = [page.index(mark) for mark in marks]
        self.assertEqual(places, sorted(places))

    # Value: protects=with an older stable first, the reader learns that coverage and recipe rows are the newer release's; fails_when=the page promises the same rows from any SQLite file it offers; why_new=the page holds two files since the restyle; seam=daten.page; no_claim=wording
    def test_coverage_and_recipe_rows_name_the_release_they_come_from(self) -> None:
        page = self.page(published(self.manifest, stable=OLDER))
        for anchor in ("abdeckung", "rezepte"):
            self.assertIn(f"laufenden Stands {TAG}", text_of(part(page, anchor)))
            self.assertNotIn("laufenden Stands", part(self.page(), anchor))

    def test_no_state_names_a_doi(self) -> None:
        for releases in ((), published(self.manifest), published(self.manifest, stable=OLDER)):
            self.assertNotIn("DOI", self.page(releases))

    # Value: protects=every file of the release has one link under the release's own address, with its size, and the full checksum of the database; fails_when=a file has no link, a link carries the g-<hash> folder, or a size or checksum is another file's; why_new=release assets are flat; seam=daten.page; no_claim=that the release exists
    def test_every_file_of_the_release_is_linked_flat_with_its_size(self) -> None:
        page = self.page(published(self.manifest))
        links = set(re.findall(r'href="(https://github\.com/[^"]*/releases/download/[^"]*)"', page))
        self.assertEqual(links, {RELEASE + name for name in (*publish_release.RELEASE_FILES, *(file["name"] for file in self.manifest["files"]))})
        self.assertIn(f'<a href="{RELEASE}SHA256SUMS">', re.search(r'<article class="release".*?</article>', page, re.S).group(0))
        database, *_ = self.manifest["files"]
        self.assertIn(f"<code>{database['sha256']}</code>", page)
        self.assertIn(f"herunterladen ({data_manifest.format_size_de(database['bytes'])})", page)
        listed = [file for file in self.manifest["files"] if file["kind"] in ("table_csv", "recipe_csv")]
        self.assertIn(f"{len(listed)} CSV-Dateien, {data_manifest.format_size_de(sum(file['bytes'] for file in listed))}", page)
        for file in listed:
            self.assertIn(f'">{file["name"]}</a> <span>{data_manifest.format_size_de(file["bytes"])}</span>', page)

    # Value: protects=the list of changes gives each release its day, kind and summary, and a corrected value its old and new one, readable where both print alike, and never hides how many it leaves out; fails_when=a correction loses a value, "1" and 1 read the same, or the 11th and later vanish in silence; why_new=readers saw no changes on the site; seam=daten.page
    def test_changes_give_old_and_new_values(self) -> None:
        section = part(self.page(published(self.manifest, stable=OLDER, corrections=[correction(), correction(2, "1", 1), correction(3, None, "a|b <i>")])), "aenderungen")
        self.assertEqual(re.findall(r'<span class="rel-kind">(\w+)</span>', section), ["main", "stable"])
        self.assertIn('<time datetime="2026-12-20">20.12.2026</time>', section)
        shown = text_of(section)
        self.assertIn("speeches.word_count, ID21100001: alter Wert 312, neuer Wert 310. Ein Zwischenruf zählte mit.", shown)
        self.assertIn("alter Wert 1 (Text), neuer Wert 1 (Zahl)", shown)
        self.assertIn("alter Wert leer, neuer Wert a|b <i>.", shown)
        self.assertIn(f'href="https://github.com/LucaAlv/open-parlament/releases/tag/data-{TAG}"', section)
        for count, left_out in ((10, None), (11, "1 weitere Korrektur in CHANGES.md"), (1210, "1.200 weitere Korrekturen in CHANGES.md")):
            with self.subTest(count=count):
                shown = text_of(part(self.page(published(self.manifest, corrections=[correction(n) for n in range(count)])), "aenderungen"))
                self.assertEqual(shown.count("alter Wert 312"), 10)
                self.assertEqual("weitere Korrektur" in shown, left_out is not None)
                self.assertIn(left_out or "", shown)

    def test_a_release_elsewhere_links_its_own_files(self) -> None:
        page = self.page(published(self.manifest, base=f"https://example.org/data-{TAG}/"))
        self.assertIn(f'href="https://example.org/data-{TAG}/CHANGES.md"', part(page, "aenderungen"))
        self.assertIn(f"https://example.org/data-{TAG}/<", part(page, "zitieren"))

    def test_markup_in_a_release_is_shown_as_text(self) -> None:
        releases = published(self.manifest, corrections=[{**correction(), "reason": "<script>x</script>"}])
        page = self.page(releases, manifest={**self.manifest, "license": "<script>x</script>"})
        self.assertNotIn("<script>x", page)

    # -- coverage ----------------------------------------------------------

    # Value: protects=the coverage table counts the sittings of each year and the ones left out of it, newest first, a year with nothing but exclusions included; fails_when=an excluded sitting lands in another year or its year has no row; why_new=the page gave one total; seam=daten.page
    def test_coverage_per_year_includes_what_was_left_out(self) -> None:
        manifest = copy.deepcopy(self.local)
        manifest["coverage"]["withheld"]["by_year"] = [{"year": year, "sittings": n, "reden_withheld": 0, "words_withheld": 0, "words_stored": 10}
                                                       for year, n in (("2013", 7), ("2024", 60), ("unbekannt", 1))]
        reason = {"reason": "source_defect", "reason_detail": "Grund"}
        manifest["coverage"]["excluded"] = [{"document_number": "18/84", "date": "2024-02-01", **reason}, {"document_number": "18/85", "date": "2015-02-01", **reason},
                                            {"document_number": "18/86", "date": None, **reason}]
        section = part(self.page(manifest=manifest), "abdeckung")
        rows = [re.findall(r"<t[hd][^>]*>([^<]*)</t[hd]>", row) for row in re.findall(r"<tr ?>(.*?)</tr>", section, re.S)]
        self.assertEqual(rows, [["Jahr", "Erfasst", "Ausgeschlossen"], ["ohne Datum", "1", "1"], ["2024", "60", "1"], ["2015", "0", "1"], ["2013", "7", "0"]])
        self.assertIn('href="overview.html"', section)
        # A sitting DIP lists and the store lacks is not excluded, so no zero may say that none is missing.
        self.assertNotIn("Nicht erfasst", section)

    # Value: protects=a reader who sees a suffixed revision is told what it means, and a bare one carries no such note; fails_when=-dirty-/-unverified revisions render without an explanation or a clean one gets one; why_new=the suffix was explained only in DATA.md; seam=daten.page; no_claim=wording
    def test_a_suffixed_revision_is_explained_next_to_the_commit(self) -> None:
        def origin(commit: str) -> str:
            return text_of(daten.coverage_facts({**self.local, "commit": commit})).split("Herkunft", 1)[1]

        self.assertNotIn("Änderungen", origin("abc123def456"))
        self.assertRegex(origin("abc123def456-dirty-0123abcd"), r"Commit abc123def456-dirty-0123abcd.*Änderungen")
        self.assertRegex(origin("abc123def456-unverified-0123abcd"), r"Commit abc123def456-unverified-0123abcd.*nicht prüfen")
        for odd in ("abc123", "ABC123DEF456"):  # not a bare 12-digit id, with no hyphen: still no release revision
            with self.subTest(odd=odd):
                self.assertRegex(origin(odd), rf"Commit {odd}.*Änderungen")

    # -- recipes -----------------------------------------------------------

    # Value: protects=the analyses' links to a recipe open it: the id stands on the <details>, which is what site.js opens; fails_when=the id moves to the heading or an id changes; why_new=the recipes were open sections; seam=daten.page; no_claim=the script, which the browser check covers
    def test_every_recipe_is_a_closed_group_under_the_id_the_analyses_link(self) -> None:
        page = self.page()
        for item in data_recipes.RECIPES:
            with self.subTest(recipe=item["id"]):
                block = recipe(page, item["id"])
                self.assertIn(f"<h3>{html.escape(item['title'])}</h3>", block)
                self.assertIn(f"<code>{html.escape(item['sql'], quote=True)}</code></pre>", block)
                self.assertNotIn(" open", block.split(">", 1)[0])
                self.assertLess(block.index("<table") if "<table" in block else 0, block.index("<pre"))
        self.assertIn(f"{data_recipes.recipe_count_word().capitalize()} SQL-Abfragen", page)

    def test_entities_are_linked_only_where_this_build_has_their_page(self) -> None:
        page = self.page()
        self.assertIn(f'href="abgeordnete/{self.lookup["dip:ada"]}.html"', page)
        self.assertIn('href="protocols/plenarprotokoll-20-100.html"', page)
        self.assertIn('href="bills/bill-vg-1.html"', page)
        # Vera Stimme's identity_key is profile:..., never registered in the lookup (she gets no page).
        self.assertRegex(page, r"<t[dh][^>]*>[^<]*Vera Stimme")
        page = part(self.page(mp_lookup={}, document_numbers=set(), bill_slugs=set()), "rezepte")
        for absent in ('href="abgeordnete/', 'href="protocols/', 'href="bills/'):
            self.assertNotIn(absent, page)

    # Value: protects=the page shows r7 as an excerpt and says so with the totals of the data: five rows, seven of 17 columns, the year without a thousands separator, the caveat a reader needs beside it, and the CSV named only where the page links one; fails_when=2,000 rows reach the page, the excerpt passes for the whole result, or the year reads "2.024"; why_new=r7 is the first recipe without LIMIT 5; seam=daten.page; no_claim=layout
    def test_r7_is_shown_as_an_excerpt_that_names_the_whole(self) -> None:
        name = "r7-politikfelder-jahre"
        with_release = self.page(published(self.manifest))
        block = recipe(with_release, name)
        self.assertEqual([name.replace("<wbr>", "") for name in re.findall(r'<th scope="col"[^>]*>(.*?)</th>', block)], [
            "wahlperiode", "jahr", "fraktion", "politikfeld", "anteil_zeichen_prozent", "plenum_zeichen_prozent", "duenn"])
        rows = re.findall(r"<tr ?>(<th scope=\"row\".*?)</tr>", block, re.S)
        self.assertEqual(len(rows), 5)
        self.assertEqual(re.findall(r">([^<]+)</t[dh]>", rows[1]), ["20", "2024", "SPD", "Soziales", "60,0", "69,0", "0"])
        self.assertIn("Auszug: 5 von 6 Zeilen, 7 von 17 Spalten. Die CSV enthält alle.", block)
        self.assertIn(html.escape(data_recipes.RECIPES_BY_ID[name]["caveat"]), block)
        self.assertIn("Auszug: 5 von 6 Zeilen, 7 von 17 Spalten.</caption>", recipe(self.page(), name))
        many = copy.deepcopy(self.local)
        many["recipes"][6]["rows"] *= 400
        self.assertIn("Auszug: 5 von 2.400 Zeilen, 7 von 17 Spalten.", recipe(self.page(manifest=many), name))
        self.assertEqual(with_release.count("Auszug: "), sum("excerpt" in data_recipes.RECIPES_BY_ID[r["id"]] and bool(r["rows"]) for r in self.manifest["recipes"]))

    def test_recipe_results_link_their_csv_and_read_as_text(self) -> None:
        page = self.page(published(self.manifest))
        for item in self.manifest["recipes"]:
            self.assertIn(f'href="{RELEASE}{item["file"]}">Ergebnis als CSV', recipe(page, item["id"]))
        self.assertIn("BT-PlPr. 20/100", recipe(page, "r5-vorgaenge-meiste-reden"))
        self.assertNotIn(">None<", page)
        empty = copy.deepcopy(self.local)
        empty["recipes"][0].update(rows=[], empty_reason="Grund <b>")
        self.assertIn("<p>Grund &lt;b&gt;</p>", recipe(self.page(manifest=empty), data_recipes.RECIPES[0]["id"]))

    # Value: protects=a value the data does not hold reads as such, not as 0, an empty cell or a link; fails_when=NULL is printed as None or 0, or ends the page in an error; why_new=the component refuses None, so the page has to word it; seam=daten.page
    def test_a_missing_value_in_a_result_is_put_into_words(self) -> None:
        manifest = copy.deepcopy(self.local)
        (row, *_), item = manifest["recipes"][0]["rows"], data_recipes.RECIPES[0]
        manifest["recipes"][0]["rows"] = [dict.fromkeys(row)]
        cells = re.findall(r"<t[dh](?! scope=\"col\")[^>]*>([^<]*)</t[dh]>", recipe(self.page(manifest=manifest), item["id"]))
        self.assertEqual(cells, ["kein Wert"] * sum(not column.get("hidden") for column in item["columns"]))

    # Value: protects=a screen reader can tell the 17 result tables apart; fails_when=each scrolling region is called "Ergebnis"; why_new=every caption but the excerpts' is the same word; seam=daten.page
    def test_every_result_names_its_recipe(self) -> None:
        page = self.page()
        for item in self.local["recipes"]:
            if item["rows"]:
                self.assertIn(f'aria-label="Ergebnis: {html.escape(data_recipes.RECIPES_BY_ID[item["id"]]["title"])}"', recipe(page, item["id"]))

    # Value: protects=a long heading the page shows nowhere else stands whole, and one with a page of its own is a preview; fails_when=an unlinked title is cut to four lines with no way to the rest; why_new=the debate recipes name headings of up to 839 characters without a link; seam=daten.page
    def test_only_a_title_with_its_own_page_is_cut(self) -> None:
        with_page = recipe(self.page(), "r5-vorgaenge-meiste-reden")
        self.assertRegex(with_page, r'<a href="bills/[^"]+"><span class="official[^"]* clamp"')
        self.assertNotIn("clamp", recipe(self.page(bill_slugs=set()), "r5-vorgaenge-meiste-reden"))
        self.assertNotIn("clamp", recipe(self.page(), "r15-begriffe-debatten"))

    # -- codebook, licence, contact ----------------------------------------

    # Value: protects=the page shows the manifest's licence string with its "LICENSE-DATA.md" mention linked to the release's copy and keeps the sources.html#lizenz link; fails_when=the string is dropped, or the file link points at another release; why_new=step 4 of the Impressum/licence plan; seam=daten.page; no_claim=the string's content
    def test_the_licence_names_the_release_copy(self) -> None:
        def licence(text: str, releases=()) -> str:
            return part(self.page(releases, manifest={**self.manifest, "license": text}), "schema")

        short = b.default_license_text()
        self.assertIn(f'Details in <a href="{RELEASE}LICENSE-DATA.md">LICENSE-DATA.md</a>.', licence(short, published(self.manifest)))
        self.assertIn(html.escape(short), licence(short))
        self.assertIn('CC BY 4.0 &lt;b&gt; (<a href="', licence("CC BY 4.0 <b>", published(self.manifest)))
        for text in (short, "CC BY 4.0", ""):
            for releases in ((), published(self.manifest)):
                self.assertIn(' href="sources.html#lizenz">', licence(text, releases))

    # Value: protects=the error link only goes where a browser can follow it, keeps its query, and says "(GitHub)" only for github.com; fails_when=a javascript: or broken address is linked or ends the build, or a look-alike host is labelled GitHub; why_new=--data-issues-url accepts mailto: and a leading /; seam=daten.page
    def test_the_error_link(self) -> None:
        form = "https://github.com/LucaAlv/open-parlament/issues/new?template=datenfehler.yml&seite=database.html"
        for url, label in (
            (form, "Datenfehler melden (GitHub)"), ("https://GitHub.com/LucaAlv/open-parlament/issues", "Datenfehler melden (GitHub)"),
            ("mailto:daten@example.org", "Datenfehler melden"), ("/kontakt.html", "Datenfehler melden"), ("https://example.org/issues", "Datenfehler melden"),
            ("https://github.com.evil.example/issues", "Datenfehler melden"), ("https://notgithub.com/issues", "Datenfehler melden"),
            ("http://github.com/LucaAlv/open-parlament/issues", "Datenfehler melden"),
            ("https://github.com@evil.example/issues", None), ("https://[::1/issues", None), ("javascript:alert(1)", None), ("", None),
        ):
            with self.subTest(url=url):
                section = part(self.page(manifest={**self.local, "issues_url": url}), "schema")
                if label is None:
                    self.assertNotIn("Datenfehler melden", section)
                else:
                    self.assertIn(f'<a class="alone" href="{html.escape(url)}">{label}</a>', section)

    # -- what a manifest must hold -----------------------------------------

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
        year = {"year": "2024", "sittings": 4, "reden_withheld": 1, "words_withheld": 2, "words_stored": 3}
        good["coverage"]["withheld"]["by_year"] = [year]
        good["coverage"]["cut_protocols"] = {
            "by_sitting": [cut_sitting, unindexed],
            "by_wahlperiode": [cut_period, {**cut_period, "wp": "21", "unindexed": 1}],
            "by_zusammenschluss": [cut_group, {**cut_group, "wp": "21", "reden_missing": None}]}
        good["stammdaten"] = {"stand": "2026-04-29T08:03:03+00:00", "sha256": "0" * 64}
        daten.page(data_manifest.validate_manifest(good, "good"))
        with tempfile.TemporaryDirectory() as tmp:
            b.write_analysen_pages(Path(tmp), good, [], {})
        coverage_cases = [
            ("excluded", None), ("excluded", {"18/20": "x"}), ("excluded", ["18/20"]), ("excluded", [{**excluded, "reason": 5}]),
            ("excluded", [{**excluded, "document_number": " "}]), ("excluded", [{"document_number": "18/20", "reason": "source_defect"}]), ("excluded", [{**excluded, "date": "gestern"}]),
            ("excluded", [{key: value for key, value in excluded.items() if key != "date"}]),
            ("dossier_count", "813"), ("dossier_count", True), ("dossier_count", -1), ("catalog_count", "4696"),
            ("bausteine", ["votes"]), ("bausteine", {"unbekannt": "erfasst"}), ("bausteine", {"votes": 1}),
            ("withheld", None), ("withheld", {"by_year": 5}), ("withheld", {"by_year": [{"reden_withheld": 1}]}),
            *(("withheld", {"by_year": [{key: value for key, value in year.items() if key != gone}]}) for gone in year),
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


class DatenUnavailablePageTests(unittest.TestCase):
    def test_a_build_without_an_export_says_so(self) -> None:
        page = daten.unavailable_page()
        self.assertIn("keine SQLite-Datei exportiert", page)
        self.assertNotIn(publication_state.FAILED_EXPORT_MARK, page)

    def test_a_failed_export_is_named_instead(self) -> None:
        page = daten.unavailable_page(export_failed=True)
        self.assertIn("Der Datenexport dieses Builds ist fehlgeschlagen", page)
        self.assertNotIn("keine SQLite-Datei exportiert", page)
        self.assertIn(f"<div {publication_state.FAILED_EXPORT_MARK}>", page)


class RenderSiteTests(unittest.TestCase):
    """What the pages of a build link to, with a data release and without one."""

    def pages(self, *, release: bool, manifest: bool = True, **more) -> dict[str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            (output_dir / "data").mkdir(parents=True)
            local, lookup = build_manifest(Path(tmp))
            described = tagged(local, TAG) if release else local
            b.render_site(
                output_dir=output_dir, database_path=Path(tmp) / "pulse.sqlite", protocols=[], entries=[], abg_mps=[], mp_lookup=lookup,
                manifest=described if manifest else None, data_base_url=RELEASE if release else None,
                data_releases=published(described) if release and manifest else (), **more)
            return {path.name: path.read_text(encoding="utf-8") for path in output_dir.glob("*.html")}

    def test_with_a_release_the_pages_link_its_files(self) -> None:
        pages = self.pages(release=True, operator={"name": "Erika Muster", "email": "impressum@example.org"})
        self.assertIn(f'href="{RELEASE}open-parlament-{TAG}.sqlite.gz"', pages["database.html"])
        self.assertIn(f"Release {TAG}", pages["database.html"])
        self.assertIn('href="impressum.html"', pages["database.html"])
        self.assertIn(f'href="{RELEASE}open-parlament-{TAG}.sqlite.gz"', pages["sources.html"])
        self.assertIn('ist auf der Seite <a href="database.html">Daten</a> verlinkt', pages["sources.html"])
        self.assertIn("werden als SQLite-Datei veröffentlicht", pages["sources.html"])
        self.assertIn("Downloads, Datenstand", pages["index.html"])
        self.assertIn("Die Datendownloads der Seite „Daten“ liegen auf github.com;", pages["datenschutz.html"])
        self.assertIn("Erika Muster", pages["impressum.html"])
        for name, page in pages.items():
            with self.subTest(page=name):
                self.assertNotIn("-local.", page)
                self.assertNotRegex(page, r'href="(?:\./)?data/')

    # Value: protects=without a release no page links to, or describes how to fetch, a file that is nowhere online; fails_when=a link into data/, a "-local" file name or the word "herunterladen" as an offer remains; why_new=data/ is never uploaded, so every such link was dead on the public site; seam=the pages render_site writes
    def test_without_a_release_no_page_offers_a_file(self) -> None:
        pages = self.pages(release=False)
        for name, page in pages.items():
            with self.subTest(page=name):
                for promise in ('href="data/', "-local.", "herunterladen (", "Ergebnis als CSV", "Downloads, Datenstand", "SQLite-Datei enthält", 'Daten</a> verlinkt'):
                    self.assertNotIn(promise, page)
        self.assertIn("erscheinen als SQLite-Datei mit der ersten Datenveröffentlichung", pages["sources.html"])
        # The start page names what the Daten page holds then; the schema is in DATA.md alone.
        self.assertIn("<p>Datenstand, Abdeckung und ", pages["index.html"])

    # Value: protects=a build without a manifest (no store, a failed export) offers no downloads, so datenschutz.html names no download host even for a remote --data-base-url; fails_when=render_site hands the base to the privacy page unconditionally; why_new=/ship red-team review 2026-11-01; seam=render_site
    def test_without_a_manifest_the_privacy_page_names_no_download_host(self) -> None:
        pages = self.pages(release=True, manifest=False, data_export_error="no store")
        self.assertNotIn("Die Datendownloads der Seite", pages["datenschutz.html"])
        self.assertIn(publication_state.FAILED_EXPORT_MARK, pages["database.html"])


#: The states of the page, each a file the browser check opens.
def write_browser_fixture(output: Path) -> None:
    folder = output.parent
    static.write(folder)
    block = code("SELECT 1; SELECT 1;", label="SQL")
    output.write_text(f'<!doctype html><meta charset="utf-8">{block}{block}<script src="/{static.DIRECTORY}/{static.names().js}"></script>', encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        local, lookup = build_manifest(Path(tmp))
    manifest = tagged(local, TAG)
    links = {"mp_lookup": lookup, "document_numbers": {"20/100", "20/101"}, "bill_slugs": {"bill-vg-1"}}
    moved = [correction(n) for n in range(12)]
    for name, text in (
        ("daten", daten.page(manifest, releases=published(manifest, stable=OLDER, corrections=moved), **links)),
        ("daten-main", daten.page(manifest, releases=published(manifest), **links)),
        ("daten-beide", daten.page(manifest, releases=published(manifest, stable=TAG), **links)),
        ("daten-lokal", daten.page(local, **links)),
        ("daten-fehlt", daten.unavailable_page(export_failed=True)),
    ):
        (folder / f"{name}.html").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    if "--browser-fixture" in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("--browser-fixture", type=Path, required=True)
        write_browser_fixture(parser.parse_args().browser_fixture)
    else:
        unittest.main()
