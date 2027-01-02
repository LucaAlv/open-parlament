from __future__ import annotations

import argparse
import contextlib
import csv
import dataclasses
import gzip
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import tempfile
import traceback
import unittest
from collections import Counter
from datetime import date
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import antrag_text
import person_registry
import publication_state as publication
import sqlite_open
import _daten_fixture
import build_site as b
import data_export
import member_rows
import data_manifest
import data_recipes
import derive
from render.pages import daten
import facts
import persist_store as pulse_store
import prefetch_dip_bulk
import publish_release as publish
import release_changes
import reviewed_vote_links
import validate_dip_protocol as dip
from stable_ids import stable_key
from render.pages import quellen



def _r2_limited_to_4() -> tuple[dict, ...]:
    return tuple({**r, "sql": r["sql"].replace("LIMIT 5", "LIMIT 4")} if r["id"] == "r2-textanteil-fraktion" else r for r in data_recipes.RECIPES)


def authored(field: str) -> Path:
    return data_manifest.REPO_ROOT / data_manifest.CODEBOOK_INPUT_FILES[field]


class ExportHelpersTests(unittest.TestCase):
    # Value: protects=the export's authored codebook inputs point at committed files; fails_when=an input is renamed or moved without updating CODEBOOK_INPUT_FILES, which would fail every export run; why_new=other tests read the inputs through the mapping; seam=none; no_claim=input content
    def test_codebook_inputs_are_committed_files(self) -> None:
        for field in data_manifest.CODEBOOK_INPUT_FILES:
            self.assertTrue(authored(field).is_file(), field)

    # Value: protects=DATA.md names the codes the store actually holds; fails_when=result_scope is documented with German labels instead of its codes; why_new=the definition was wrong until the 2026-10-30 review; seam=none; no_claim=other columns' wording
    def test_codebook_matches_stored_codes(self) -> None:
        dictionary = json.loads(authored("dictionary").read_text())["tables"]
        scope = dictionary["votes"]["columns"]["result_scope"]
        for code in ("application", "proposition"):
            self.assertIn(code, scope["unit"])
            self.assertIn(code, scope["meaning"])
        self.assertIn("vor Einführung des Felds", scope["unit"])
        self.assertIn("chancellor_election", dictionary["votes"]["columns"]["procedure_type"]["unit"])

    # Value: protects=a column the project computes is licensed and tagged as our own work, not as source data; fails_when=a derived column (result_scope, procedure_type, person_id, aw_match) falls back to its table's source tag or layer; why_new=the layer guard sees only tag-layer contradictions, and these columns were tagged as source until the 2026-10-30 review; seam=none; no_claim=columns whose source text does not start with Projektableitung
    def test_project_derived_columns_carry_our_own_layer_and_tag(self) -> None:
        dictionary = json.loads(authored("dictionary").read_text())["tables"]
        for table, column in (("votes", "result_scope"), ("votes", "procedure_type"), ("mps", "person_id"), ("mps", "aw_match")):
            with self.subTest(column=f"{table}.{column}"):
                self.assertEqual(data_export.column_source(table, column), "derived")
                self.assertEqual(dictionary[table]["columns"][column]["license"], "eigene-auswertung")
        for table, entry in dictionary.items():
            for column, definition in entry["columns"].items():
                if definition["source"].startswith("Projektableitung"):
                    with self.subTest(derived=f"{table}.{column}"):
                        self.assertTrue(definition["license"].startswith("eigene-"), definition["license"])
        for column in ("display_name", "party_id"):
            self.assertEqual(dictionary["mps"]["columns"][column]["license"], "dip-oder-bundestag-abstimmungen")

    # Value: protects=definitions corrected against the real store (source kind, unit, created_at semantics) and the methods doc quoting CONTEXT.md/ADRs verbatim; fails_when=a correction is reverted (e.g. created_at of re-persisted tables called a first-ingest time) or a quotation drifts from its source; why_new=completeness checks cannot see wrong content; seam=none; no_claim=every other definition is true
    def test_authored_definitions_distinguish_sources_units_and_exact_quotations(self) -> None:
        dictionary = json.loads(authored("dictionary").read_text())["tables"]
        # replace_protocol deletes and re-inserts a sitting's rows; and every
        # store rebuild (online build, --repersist) stages a fresh store, so no
        # created_at is a first-ingest time.
        for table in ("agenda_items", "speeches", "contributions"):
            self.assertIn("gleich updated_at", dictionary[table]["columns"]["created_at"]["meaning"])
        created = {name: entry["columns"]["created_at"]["meaning"] for name, entry in dictionary.items() if "created_at" in entry["columns"]}
        self.assertGreaterEqual(len(created), 10)
        for table, meaning in created.items():
            with self.subTest(table=table):
                self.assertNotIn("erstmals", meaning)
                self.assertIn("kein Zeitpunkt der ersten Erfassung", meaning)
        self.assertIn("neu auf", created["protocols"])
        self.assertIn("DIP-API", dictionary["proceedings"]["columns"]["title"]["source"])
        self.assertIn("XML", dictionary["speeches"]["columns"]["text"]["source"])
        self.assertIn("UTC", dictionary["speeches"]["columns"]["created_at"]["unit"])
        self.assertIn("nicht aus einer externen Quelle", dictionary["speeches"]["columns"]["created_at"]["source"])
        self.assertIn("Bundestag", dictionary["mps"]["columns"]["profile_url"]["source"])
        for table in dictionary.values():
            for column in table["columns"].values():
                self.assertNotIn("übernommen oder berechnet gemäß", column["meaning"])
        root = Path(b.__file__).resolve().parent.parent
        sources = "\n".join((root / path).read_text() for path in ("CONTEXT.md", "docs/adr/0001-count-speeches-by-sprechrolle.md", "docs/adr/0002-kurzinterventionen-are-not-reden.md"))
        quotes = re.findall("“([^“”]+)”", authored("methods").read_text())
        self.assertGreaterEqual(len(quotes), 10)
        for quote in quotes:
            self.assertIn(quote, sources)

    # Value: protects=an embedded document's code block keeps its "#" lines while real headings move down a level; fails_when=demotion ignores fences and a shell comment becomes a DATA.md heading; why_new=the embedded docs had no code block, so no test held one; seam=none; no_claim=other Markdown block types
    def test_heading_demotion_leaves_fenced_code_alone(self) -> None:
        text = "## Teil\n```sh\n# Kommentar\n```\n~~~~\n# auch Code\n~~~\n# noch Code\n~~~~\n### Unterteil\n"
        self.assertEqual(
            data_export._demote_headings(text).split("\n"),
            ["### Teil", "```sh", "# Kommentar", "```", "~~~~", "# auch Code", "~~~", "# noch Code", "~~~~", "#### Unterteil"],
        )

    # Value: protects=a fence closes only on a bare marker and may be indented by up to three spaces (CommonMark), so a code line
    #   that looks like a heading stays code; fails_when="```text" inside an open fence ends it; seam=none; no_claim=setext headings
    def test_heading_demotion_closes_a_fence_only_on_a_bare_marker(self) -> None:
        text = "```\n```text\n# Code\n```\n## Teil\n  ~~~sh\n# Code\n   ~~~\n## Teil"
        self.assertEqual(data_export._demote_headings(text).split("\n"),
                         ["```", "```text", "# Code", "```", "### Teil", "  ~~~sh", "# Code", "   ~~~", "### Teil"])

    # Value: protects=a heading written with an underline moves down a level like any other, so DATA.md keeps one H1 and
    #   lists the section; fails_when="Titel\n===" stays a level-1 heading; seam=_demote_headings; no_claim=underlined
    #   headings inside lists and quotes, which CommonMark reads as parts of those
    def test_heading_demotion_knows_underlined_headings(self) -> None:
        cases = {
            "Titel\n===": "## Titel",
            "Teil\n---\nText": "### Teil\nText",
            "Text\n\nZwei\n  Zeilen  \n ---  \n": "Text\n\n### Zwei Zeilen",
            # None of these is a heading: a rule, a list, a quote, a table, code, a rule after a heading.
            **{same: same for same in ("Text\n\n---\nText", "- Punkt\n---", "1. Punkt\n---", "> Zitat\n---", "| a |\n| --- |\n| b |",
                                       "```\nTitel\n===\n```", "    Code\n---", "***\n---", "- Punkt\n\n  Absatz\n---", "<!-- x -->\n---", "Text\n--- x", "===")},
            "## Teil\n---": "### Teil\n---",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(data_export._demote_headings(text), expected)

    # Value: protects=documents.id is described as the project key docs/stable-ids.md defines, not a DIP id; fails_when=the dictionary source again calls it a DIP-API id; why_new=the adversarial review found the stale text on 2026-10-30; seam=none; no_claim=other id columns
    def test_documents_id_source_names_the_project_key(self) -> None:
        source = json.loads(authored("dictionary").read_text())["tables"]["documents"]["columns"]["id"]["source"]
        self.assertIn("Herausgeber", source)
        self.assertNotIn("DIP-API: id", source)

    def test_recipes_hash_ignores_html_only_column_keys(self) -> None:
        display_only = tuple(
            {**recipe, "columns": tuple({**column, "align": "text", "truncate": 5, "hidden": False} for column in recipe["columns"])}
            for recipe in data_recipes.RECIPES
        )
        self.assertEqual(data_export._recipes_hash(display_only), data_export._recipes_hash(data_recipes.RECIPES))
        renamed = ({**data_recipes.RECIPES[0], "columns": ({**data_recipes.RECIPES[0]["columns"][0], "meaning": "anders"},) + data_recipes.RECIPES[0]["columns"][1:]},)
        self.assertNotEqual(data_export._recipes_hash(renamed + data_recipes.RECIPES[1:]), data_export._recipes_hash(data_recipes.RECIPES))

    def test_recipe_csv_counts_unencodable_characters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recipe.csv"
            self.assertEqual(data_export._write_recipe_csv(path, ["a", "b"], [{"a": "x\udc80", "b": None}, {"a": 1, "b": "ok"}]), 1)
            self.assertEqual(path.read_text(encoding="utf-8"), "a,b\nx?,\n1,ok\n")

    # Value: protects=a bare CR in a CSV cell is quoted so a reader does not see a row break, on every Python patch level; fails_when=_write_csv_row stops quoting rows that hold a CR or csv.writer's own quoting is relied on for it; why_new=csv.writer with lineterminator LF quotes CR only on newer Python patch levels, and DATA.md promises line breaks stay unchanged; seam=none; no_claim=other cell conventions
    def test_csv_writers_quote_a_bare_carriage_return_on_every_python(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recipe.csv"
            rows = [{"a": "x\ry", "b": 'q"\r\n'}, {"a": "plain", "b": "1,2"}]
            data_export._write_recipe_csv(path, ["a", "b"], rows)
            raw = path.read_bytes().decode("utf-8")
            self.assertEqual(raw, 'a,b\n"x\ry","q""\r\n"\nplain,"1,2"\n')
            back = list(csv.reader(io.StringIO(raw, newline="")))
            self.assertEqual(back, [["a", "b"], ["x\ry", 'q"\r\n'], ["plain", "1,2"]])
        with tempfile.TemporaryDirectory() as tmp:
            conn = sqlite3.connect(":memory:")
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
            conn.execute("INSERT INTO t VALUES (1, ?)", ("a\rb",))
            path = Path(tmp) / "t.csv.gz"
            columns = [{"name": "id", "pk": 1}, {"name": "v", "pk": 0}]
            data_export._write_csv(conn, "t", columns, path)
            text = gzip.decompress(path.read_bytes()).decode("utf-8")
            self.assertEqual(text, 'id,v\n1,"a\rb"\n')

    # Value: protects=a BLOB stops the export instead of writing b'...' text; fails_when=_csv_cell_text no longer refuses it; why_new=it was silent wrong output, though no stored column or recipe triggers it today; seam=none; no_claim=where main() reports the error
    def test_recipe_csv_refuses_blobs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recipe.csv"
            with self.assertRaisesRegex(RuntimeError, "BLOB"):
                data_export._write_recipe_csv(path, ["a"], [{"a": b"\x00"}])
            # The stored-table writer refuses a BLOB the same way (no b'...' repr in a CSV).
            conn = sqlite3.connect(":memory:")
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v BLOB)")
            conn.execute("INSERT INTO t VALUES (1, ?)", (b"\x00",))
            with self.assertRaisesRegex(RuntimeError, "BLOB"):
                data_export._write_csv(conn, "t", [{"name": "id", "pk": 1}, {"name": "v", "pk": 0}], Path(tmp) / "t.csv.gz")

    # Value: protects=a CR or CRLF from an edited input stays inside its DATA.md table cell; fails_when=_md_cell escapes only LF, leaving a CR that ends the table row in some renderers; why_new=only LF and the pipe were tested; seam=none; no_claim=other markdown escaping
    def test_md_cell_turns_every_line_break_form_into_br(self) -> None:
        self.assertEqual(data_export._md_cell("a|b\r\nc\rd\ne"), "a\\|b<br>c<br>d<br>e")

    # Value: protects=DATA.md's licence line prints one full stop after the operator text, also when the text already ends in one; fails_when=_license_line_text appends a stop unconditionally, printing two dots after the real short string; why_new=the real string ends in a stop and printed two; seam=none; no_claim=the licence wording
    def test_licence_line_ends_in_exactly_one_full_stop(self) -> None:
        self.assertEqual(data_export._license_line_text("CC BY 4.0. Details in LICENSE-DATA.md."), "CC BY 4.0. Details in LICENSE-DATA.md.")
        self.assertEqual(data_export._license_line_text("CC BY 4.0"), "CC BY 4.0.")

    def test_recipe_output_definitions_name_no_other_recipe(self) -> None:
        for recipe in data_recipes.RECIPES:
            for column in recipe["columns"]:
                with self.subTest(recipe=recipe["id"], column=column["name"]):
                    self.assertIsNone(re.search(r"\br\d+\b", column["meaning"]))

    def test_format_size_de_uses_german_decimal_comma(self) -> None:
        self.assertEqual(data_manifest.format_size_de(512), "512 B")
        self.assertEqual(data_manifest.format_size_de(47_200_000), "45,0 MB")

    def test_resolve_data_base_url_accepts_https_http_and_leading_slash(self) -> None:
        self.assertEqual(b.resolve_data_base_url("data/exports"), "data/exports/")
        self.assertEqual(b.resolve_data_base_url("https://example.org/x"), "https://example.org/x/")
        self.assertEqual(b.resolve_data_base_url("http://example.org/x/"), "http://example.org/x/")
        self.assertEqual(b.resolve_data_base_url("/data/"), "/data/")
        # What a browser reads correctly stays accepted: relative steps, a scheme in
        # capitals, a real or empty port, an IPv6 host, a colon after a path segment.
        for good in ("./data", "../exports/", "https://example.org", "HTTPS://Example.org/x", "https://example.org:8443/x",
                     "https://example.org:/x", "https://[::1]:8443/x", "data/exports:v2"):
            with self.subTest(good=good):
                self.assertEqual(b.resolve_data_base_url(good), good if good.endswith("/") else good + "/")

    # A host the Datenschutz page cannot parse ended the build in a traceback
    # after every other page was written; it is refused up front instead.
    def test_resolve_data_base_url_rejects_other_schemes_and_malformed_hosts(self) -> None:
        # /ship review 2026-11-01: a backslash-led base left the site with no  # pregate-literal: SCHEMA_VERSION=11 a review date (2026-11-01), not the schema
        # host named on datenschutz.html.
        for bad in ("javascript://x", "ftp://example.org/x", "https://[::1/", "https:///no-host/", "///no-host/",
                    "/\\evil.example/x/", "data\\exports/"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    b.resolve_data_base_url(bad)

    # pregate-literal: SCHEMA_VERSION=11 an unrelated number (date, count or id), not the constant
    # Value: protects=a base a browser reads as another URL than the one named (a scheme without "//", a port that is no number, whitespace a browser strips, a query or fragment the download paths would land inside) stops the build at the flag; fails_when=any of these is returned as the prefix of every download href, or the checks run only on the "https://" branch so a leading space skips the host checks; why_new=TODOS "Impressum/licence branch: deferred /gstack-ship findings" item 11; seam=none; no_claim=the host exists
    def test_resolve_data_base_url_rejects_what_a_browser_reads_differently(self) -> None:
        for bad in ("javascript:x", "data:text/plain,x", "mailto:x@example.org", "https:/example.org/", "https:example.org",
                    "http:/example.org/", "JavaScript:x", "https://h:abc/", "https://h:99999/", "https://h:-1/",
                    "https://h x/", " //host/x", "\t//host/x", "//host/x\n", "https://h/\x00", "https://h/\u2028x", "https://h/\u00a0x",
                    "https://h/?x", "https://h/#f", "data/exports?x", "/data/#f", "//host/x?y"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    b.resolve_data_base_url(bad)

    # Value: protects=a base without a scheme ("//host/") stops the build at the flag; fails_when=it is accepted, and the build ends in a MarkupError while it writes sources.html, whose links refuse it; why_new=Codex review of the restyle of Quellen und Methode; seam=resolve_data_base_url
    def test_resolve_data_base_url_rejects_a_host_without_a_scheme(self) -> None:
        for bad in ("//cdn.example.org/data-2026.12.20/", "//cdn.example.org:80/x"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "names no scheme"):
                b.resolve_data_base_url(bad)

    # Value: protects=the credential refusal's promise not to echo the value, in every branch that can see one; fails_when=a message prints the userinfo or host of a refused URL (also when the URL is refused for another reason, such as a query), which would reach CI logs; why_new=TODOS "Impressum/licence branch: deferred /gstack-ship findings" item 12; seam=none; no_claim=other rows, which echo the value on purpose
    def test_resolve_data_base_url_never_echoes_credentials(self) -> None:
        # The credential URLs are split so the pre-push scanner skips the fakes.
        for bad in ("https://u:p" + "@dl.example.org/x/", "//u" + "@dl.example.org/x/", "https://u:p" + "@dl.example.org/x/?y",
                    "https://u:p" + "@dl.example.org:abc/x/", "javascript://u:p" + "@dl.example.org/x/",
                    # urlsplit's own error quotes the whole netloc for a character whose NFKC form is a separator.
                    "https://u:p" + "@dl.example.org／/",
                    # Value: protects=a token in a query or fragment, or credentials behind a full-width at-sign (no
                    # ASCII "@" and urlsplit quotes the netloc), stays out of the refusal; fails_when=the guard keys on
                    # "@" alone again; why_new=every row above has an ASCII "@"; seam=none
                    "https://dl.example.org/x/?token=u:p", "https://dl.example.org/x/#u:p", "https://u:p" + "＠dl.example.org/x/"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as caught:
                    b.resolve_data_base_url(bad)
                message = str(caught.exception)
                # Value: protects=the refusal drops urlsplit's own error, which quotes the netloc with its credentials, from the exception chain too, so a traceback in a CI log carries none; fails_when=`from None` becomes `from exc` (the full-width slash row then leaks u:p in the chained error); why_new=the loop checked str(exception) only, which the chain does not appear in; seam=none; no_claim=other rows, which echo the value on purpose
                chain = "".join(traceback.format_exception(caught.exception))
                for secret in ("u:p", "dl.example.org"):
                    self.assertNotIn(secret, message)
                    self.assertNotIn(secret, chain)

    def test_is_url(self) -> None:
        self.assertTrue(b.is_url("https://example.org/datenstand.json"))
        self.assertTrue(b.is_url("http://example.org/datenstand.json"))
        self.assertFalse(b.is_url("data/exports/datenstand.json"))

    def test_surrogate_count(self) -> None:
        self.assertEqual(data_export._surrogate_count("plain text"), 0)
        self.assertEqual(data_export._surrogate_count("a\udcffb\udcfe"), 2)

    def test_data_table_name_regex(self) -> None:
        self.assertTrue(data_export.DATA_TABLE_NAME_RE.match("speeches"))
        self.assertTrue(data_export.DATA_TABLE_NAME_RE.match("mp_canonical"))
        self.assertFalse(data_export.DATA_TABLE_NAME_RE.match("bad;name"))
        self.assertFalse(data_export.DATA_TABLE_NAME_RE.match("bad name"))


class ExportDistributionDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.db_path = self.tmp / "pulse.sqlite"
        self.exports_dir = self.tmp / "exports"
        self.ids = _daten_fixture.seed_store(self.db_path)
        conn = pulse_store.connect(self.db_path)
        try:
            self.mps, self.lookup = member_rows.collect_abgeordnete(conn)
        finally:
            conn.close()
        # A release export checks the real checkout's authored inputs; these tests
        # do not depend on whether the developer has committed them.
        patcher = mock.patch.object(b.build_revision, "authored_inputs_problem", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def export(self, *, excluded_sittings=None, **overrides):
        """``excluded_sittings``: entries of the exclusion record the store is to hold for this export."""
        if excluded_sittings is not None:
            rows = b.exclusion_rows(excluded_sittings)
            conn = pulse_store.connect(self.db_path)
            try:
                with conn:
                    conn.execute("DELETE FROM coverage_exclusions")
                    pulse_store.persist_coverage_exclusions(conn, rows)
            finally:
                conn.close()
        kwargs = dict(
            license_text="",
            commit="abc123",
        )
        kwargs.update(overrides)
        return data_export.export_distribution_data(self.db_path, self.exports_dir, **kwargs)

    # Value: protects=the exported DATA.md states the vote-link review's figures from the committed review file;
    #   fails_when=the marker reaches readers as a comment, or the paragraph is built from other entries; seam=none
    def test_the_exported_codebook_holds_the_vote_link_review(self) -> None:
        manifest = self.export()
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        self.assertNotIn(data_export.VOTE_LINK_REVIEW_MARKER, codebook)
        self.assertIn(data_export.vote_link_review_paragraph(reviewed_vote_links.load()), codebook)

    # Value (R4, ADR 0005): protects=a withheld Rede travels parse -> store -> export (CSV, manifest, DATA.md coverage) ->
    #   changelog -> release cap; fails_when=one layer drops or renames what the next reads; why_new=the real store holds
    #   no withheld Rede until T4; seam=none; no_claim=a real release directory (publish's own tests cover it)
    def test_a_withheld_rede_reaches_the_export_and_the_changelog(self) -> None:
        import test_withholding as tw
        parsed = dip.parse_protocol_xml(tw.sitting(tw.rede("R1"), tw.rede("R2", "Zwei", tw.REFUSED)), reviewed=[])
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tw.report(parsed))
        finally:
            conn.close()
        manifest = self.export()
        self.assertEqual(manifest["withheld_reden"], [{"document_number": "18/7", "rede_id": "R2", "reason": "refused_nested_contribution",
                                                       "would_be": "speech"}])
        year = next(row for row in manifest["coverage"]["withheld"]["by_year"] if row["year"] == "2015")
        self.assertEqual((year["reden_withheld"], year["words_withheld"]), (1, 3))
        self.assertEqual([row["document_number"] for row in manifest["coverage"]["withheld"]["by_sitting"]], ["18/7"])
        self.assertEqual([(r["year"], r["fraktion"], r["reden_withheld"], r["words_withheld"], r["words_stored"]) for r in manifest["coverage"]["withheld"]["by_fraktion"]],
                         [("2015", "SPD", 1, 3, 3)])
        gen_dir = self.exports_dir / manifest["generation"]
        with gzip.open(gen_dir / "withheld_units-local.csv.gz", "rt", encoding="utf-8") as handle:
            self.assertEqual(len(handle.read().strip().splitlines()), 2)
        codebook = (gen_dir / "DATA.md").read_text(encoding="utf-8")
        self.assertIn("## Abdeckung nach Jahr und zurückgehaltene Reden", codebook)
        # A withheld Rede keeps its sitting incomplete; the codebook names no
        # weekly Fakt, since the site no longer publishes one (surface cuts).
        self.assertIn("Eine Sitzung mit einer zurückgehaltenen Einheit, gleich was sie wäre, ist für Reden nicht "
                      "vollständig erfasst", codebook)
        # N9 defines the unit and says how many would be Reden (owner decision 2026-12-14).
        self.assertIn("**Zurückgehaltene Einheit:**", codebook)
        self.assertIn("Dieser Datenbestand hält 1 Einheit zurück, davon 1 Rede.", codebook)
        # A nested Rede is no unit of its own, so the headline counts it apart (the 2026-12-09 store: 99 units, 68 of
        # them Reden, and 4 whole Reden nested in them), never as if 72 of the 99 units were Reden.
        self.assertEqual((manifest["coverage"]["withheld"]["unit_count"], manifest["coverage"]["withheld"]["unit_rede_count"]), (1, 1))
        def headline(units, unit_reden, reden):
            text = "\n".join(data_export._codebook_withheld({"withheld": {
                "unit_count": units, "unit_rede_count": unit_reden, "by_year": [{"year": "2013", "sittings": 1, "reden_stored": 5, "reden_withheld": reden, "words_stored": 50,
                             "words_withheld": 5, "share": 0.1}],
                "by_fraktion": [], "by_sitting": []}}))
            return re.search(r"Dieser Datenbestand hält [^.]*\.", text).group(0)
        self.assertEqual(headline(3, 2, 4),
                         "Dieser Datenbestand hält 3 Einheiten zurück, davon 2 Reden, dazu 2 ganze Reden anderer Redner darin.")
        self.assertEqual(headline(1, 1, 2),
                         "Dieser Datenbestand hält 1 Einheit zurück, davon 1 Rede, dazu 1 ganze Rede eines anderen Redners darin.")
        self.assertNotIn("**Zurückgehaltene Rede:** eine Rede", codebook)
        self.assertNotIn("Erste Reden", codebook)
        self.assertNotIn("sind keiner Person zugeordnet", codebook)
        self.assertIn("| 18/7 | 2015-04-23 | 1 | 3 |", codebook)
        self.assertIn("1 Rede zurückgehalten (3 Wörter,", daten.coverage_facts(manifest))
        # A Rede nested in a withheld unit counts there too, and its text is in
        # withheld_turns (owner decision 2026-12-14), so the line names both tables.
        self.assertIn("nicht mitgezählt, Text in withheld_units und withheld_turns, soweit nicht auf Verlangen entfernt)",
                      daten.coverage_facts(manifest))
        previous = {**manifest, "tag": "2026.11.01", "withheld_reden": []}
        changes = release_changes.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest={**manifest, "tag": "2026.11.02"},  # pregate-literal: SCHEMA_VERSION=11 an unrelated number (date, count or id), not the constant
                                           previous_manifest=previous, authored={"summary": "Test."})
        self.assertEqual([u["rede_id"] for u in changes["withheld_reden_added"]], ["R2"])
        self.assertIsNone(publish.withheld_cap_problem(changes, []))

    # Value: protects=each manifest withheld_reden entry carries the stored withheld_units.would_be, which publish
    #   reconciles and the changelog compares; fails_when=_withheld_coverage writes a constant or reads another column;
    #   why_new=every other export test stores "speech"; seam=none; no_claim=publish reconciliation (test_publish_release)
    def test_the_manifest_carries_the_stored_would_be(self) -> None:
        import test_withholding as tw
        parsed = dip.parse_protocol_xml(tw.sitting(tw.rede("R1"), tw.rede("R2", "Zwei", tw.REFUSED)), reviewed=[])
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tw.report(parsed))
            conn.execute("UPDATE withheld_units SET would_be = 'beitrag'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual([unit["would_be"] for unit in self.export()["withheld_reden"]], ["beitrag"])

    # Value: protects=TODOS "Withheld Reden and nested readings" item 14: the manifest lists each nested turn that counts
    #   as a withheld Rede, by its unit's Rede-ID and marker, so the next release can say which joined or left; with the
    #   units that would be Reden the list accounts for every withheld Rede the coverage counts; fails_when=a turn read
    #   as a Beitrag or as own_words, or an unread one, is listed, or a counting one is left out; why_new=the manifest
    #   listed units only; seam=export; no_claim=publish reconciliation (test_publish_release)
    def test_the_manifest_lists_the_nested_reden_that_count(self) -> None:
        import reviewed_units
        import test_withholding as tw
        # Markers of R2: 1 Zwei, 2 Gast, 3 Dritt, 4 Gast. R3 holds a turn its entry does not read.
        read = tw.by("R2", "11000002", "Zwei", tw.ASKER + "<p>Eine ganze Rede von Gast.</p>" + tw.THIRD + "<p>Kurz dazu.</p>"
                       + tw.ASKER + "<p>Und noch etwas.</p>")
        unread = tw.by("R3", "11000003", "Drei", tw.ASKER + "<p>Eine andere Rede von Gast.</p>")
        reviewed_units.use([
            {**tw.entry("R2", "11000002"), "reads_as": "rede", "turns": {"2": "rede", "3": "zwischenfrage", "4": "own_words"}},
            {**tw.entry("R3", "11000003"), "reads_as": "rede"}])
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tw.report(dip.parse_protocol_xml(tw.sitting(tw.rede("R1"), read, unread))))
            self.assertEqual(
                [tuple(row) for row in conn.execute("SELECT w.rede_id, t.marker, t.would_be FROM withheld_turns t "
                                                    "JOIN withheld_units w ON w.id = t.withheld_unit_id ORDER BY 1, 2")],
                [("R2", 2, "speech"), ("R2", 3, "beitrag"), ("R2", 4, "own_words"), ("R3", 2, None)])
        finally:
            conn.close()
        manifest = self.export()
        self.assertEqual(manifest["withheld_nested_reden"], [{"document_number": "18/7", "rede_id": "R2", "marker": 2}])
        withheld = manifest["coverage"]["withheld"]
        self.assertNotIn("nested_reden", withheld)
        self.assertEqual(withheld["unit_rede_count"], 2)
        self.assertEqual(sum(row["reden_withheld"] for row in withheld["by_year"]), 3)

    def sqlite_copy(self, manifest: dict) -> contextlib.closing:
        """The unpacked SQLite file of the release, open for reading."""
        path = self.tmp / f"{manifest['generation']}.sqlite"
        path.write_bytes(gzip.decompress((self.exports_dir / manifest["generation"] / manifest["files"][0]["name"]).read_bytes()))
        return contextlib.closing(sqlite3.connect(path))

    # Value: protects=the release records which codes each coded column holds, so the next one can name a new code
    #   (release_changes.code_changes); fails_when=a code the rows hold is missing, NULL or an uncoded column is listed, or
    #   the list depends on row order; why_new=v0.49.37.0 gave votes.result_source the code `dip` and no file of the export
    #   said so in a form the next release can read; seam=export
    def test_the_manifest_lists_the_codes_each_coded_column_holds(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            votes = [row[0] for row in conn.execute("SELECT id FROM votes ORDER BY id")]
            self.assertGreaterEqual(len(votes), 2)
            conn.execute("UPDATE votes SET result_source = NULL")
            conn.execute("UPDATE votes SET result_source = 'official' WHERE id = ?", (votes[0],))
            conn.execute("UPDATE votes SET result_source = 'dip' WHERE id = ?", (votes[1],))
            conn.commit()
        finally:
            conn.close()
        columns = {(table["name"], column["name"]): column for table in self.export()["tables"] for column in table["columns"]}
        self.assertEqual(columns["votes", "result_source"]["codes"], ["dip", "official"])
        self.assertEqual(columns["vote_link_reviews", "action"]["codes"], [])
        for column in ("id", "title", "yes_count"):
            self.assertNotIn("codes", columns["votes", column])

    # Value: protects=a code stands once in the list, and a row without one (NULL or '') adds none, so the next release names
    #   no "None" or blank code; fails_when=_held_codes loses its DISTINCT or its NULL and '' filter; why_new=the test above
    #   gives every vote its own code; seam=export
    def test_a_code_is_listed_once_and_a_row_without_one_adds_none(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            speeches = [row[0] for row in conn.execute("SELECT id FROM speeches ORDER BY id")]
            self.assertGreaterEqual(len(speeches), 4)
            for speech, quadrant in zip(speeches, ("B", "B", "", None)):
                conn.execute("UPDATE speeches SET page_quadrant = ? WHERE id = ?", (quadrant, speech))
            conn.commit()
        finally:
            conn.close()
        [speeches] = [table for table in self.export()["tables"] if table["name"] == "speeches"]
        self.assertEqual([column["codes"] for column in speeches["columns"] if column["name"] == "page_quadrant"], [["B"]])

    # Value: protects=a column is coded if its unit says so or its schema holds it to a list of texts, so a new Politikfeld,
    #   whose unit says Label, is named too; fails_when=one of the two signs is dropped, or a number list (inverted IN (0, 1))
    #   counts; why_new=as above; seam=coded_columns over the real dictionary and schema
    def test_a_coded_column_is_named_by_its_unit_or_held_to_a_list_of_texts(self) -> None:
        dictionary = json.loads(authored("dictionary").read_text())["tables"]
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        tables = [{"name": name, "sql": sql} for name, sql in conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'")]
        coded = data_export.coded_columns(dictionary, tables)
        self.assertLessEqual({("votes", "result_source"), ("vote_politikfelder", "politikfeld"), ("withheld_units", "would_be"),
                              ("mps", "aw_match"), ("coverage_exclusions", "reason"), ("speeches", "page_quadrant"),
                              ("unprinted_contributions", "page_quadrant"), ("withheld_units", "page_quadrant"),
                              ("agenda_item_heading_paragraphs", "print_class"), ("protocols", "xml_cut_place_from")}, coded)
        self.assertFalse({("votes", "inverted"), ("votes", "title"), ("vote_members", "abweichung")} & coded)
        # The closed vocabularies DIP and the MdB-Stammdaten assign are codes too ...
        self.assertLessEqual({("proceeding_positions", "position_type"), ("proceeding_positions", "proceeding_type"),
                              ("proceeding_positions", "document_kind"), ("proceedings", "proceeding_type"), ("proceedings", "status"),
                              ("proceeding_promulgations", "kind"), ("position_decisions", "vote_method"), ("position_decisions", "majority"),
                              ("position_referrals", "referral_type"), ("documents", "document_type"), ("mdb_angaben", "gender"),
                              ("mdb_mandate", "mandatsart"), ("mdb_mandate", "wahlkreis_land"), ("mdb_mandate", "landesliste")}, coded)
        # ... names and wordings DIP writes freely are not.
        self.assertFalse({("position_decisions", "tenor"), ("position_referrals", "committee"), ("votes", "topic")} & coded)

    # Value: protects=the second release can name every sitting whose withheld words moved, because the first one's manifest
    #   holds them per sitting: a turn read as own_words adds its words, although no list names the turn; fails_when=
    #   by_sitting leaves the sitting out or counts by another rule; why_new="A nested reading changed to or from own_words"
    #   (TODOS) held that the first manifest leaves this out; seam=export
    def test_the_manifest_holds_the_withheld_words_a_nested_own_words_reading_moves(self) -> None:
        import reviewed_units
        import test_withholding as tw
        turns = tw.by("R2", "11000002", "Zwei", tw.ASKER + "<p>Eine ganze Rede von Gast.</p>" + tw.THIRD + "<p>Kurz dazu.</p>"
                      + tw.ASKER + "<p>Und noch etwas.</p>")
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        words = {}
        for reading in ("zwischenfrage", "own_words"):
            reviewed_units.use([{**tw.entry("R2", "11000002"), "reads_as": "rede", "turns": {"2": "rede", "3": "zwischenfrage", "4": reading}}])
            conn = pulse_store.connect(self.db_path)
            try:
                pulse_store.persist_report(conn, tw.report(dip.parse_protocol_xml(tw.sitting(tw.rede("R1"), turns))))
            finally:
                conn.close()
            manifest = self.export(force=True)
            self.assertEqual(manifest["withheld_nested_reden"], [{"document_number": "18/7", "rede_id": "R2", "marker": 2}])
            [row] = [row for row in manifest["coverage"]["withheld"]["by_sitting"] if row["document_number"] == "18/7"]
            words[reading] = row["words_withheld"]
        self.assertEqual(words["own_words"] - words["zwischenfrage"], 3)

    def sitting_coverage(self, manifest: dict) -> dict[str, tuple]:
        """document_number -> (protocol_id, date, words_stored, words_withheld, excluded), from the unpacked release file."""
        with self.sqlite_copy(manifest) as conn:
            return {row[0]: row[1:] for row in conn.execute(
                "SELECT document_number, protocol_id, date, words_stored, words_withheld, excluded FROM sitting_coverage")}

    # Value (N9, ADR 0005): protects=the release holds, per sitting, the stored and withheld words the thin mark of a period
    #   is computed from: a nested turn read as a Rede counts, a unit or turn that would be a Beitrag and an unread turn do
    #   not, a sitting with nothing withheld has 0; fails_when=the table counts by another rule than N9 or leaves out a
    #   complete sitting; why_new=the counts existed only per year and per affected sitting, in the manifest; seam=export
    def test_sitting_coverage_holds_the_words_of_every_stored_sitting(self) -> None:
        import reviewed_units
        import test_withholding as tw
        read = tw.by("R2", "11000002", "Zwei", tw.ASKER + "<p>Eine ganze Rede von Gast.</p>" + tw.THIRD + "<p>Kurz dazu.</p>"
                       + tw.ASKER + "<p>Und noch etwas.</p>")
        unread = tw.by("R3", "11000003", "Drei", tw.ASKER + "<p>Eine andere Rede von Gast.</p>")
        beitrag = tw.by("R4", "11000004", "Vier", "<p>Das wäre nur ein Beitrag.</p>")
        reviewed_units.use([
            {**tw.entry("R2", "11000002"), "reads_as": "rede", "turns": {"2": "rede", "3": "zwischenfrage", "4": "own_words"}},
            {**tw.entry("R3", "11000003"), "reads_as": "rede"}, {**tw.entry("R4", "11000004"), "reads_as": "rede"}])
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tw.report(dip.parse_protocol_xml(tw.sitting(tw.rede("R1"), read, unread, beitrag))))
            conn.execute("UPDATE withheld_units SET would_be = 'beitrag' WHERE rede_id = 'R4'")
            conn.commit()
            old_id, old_date = conn.execute("SELECT id, date FROM protocols WHERE document_number = '18/7'").fetchone()
        finally:
            conn.close()
        manifest = self.export()
        # R1 "Rede von Name." is stored (3). Withheld: R2's own words 3, Gast's Rede 5 and its rest 3, R3's own words 3.
        self.assertEqual(self.sitting_coverage(manifest), {
            "18/7": (old_id, old_date, 3, 14, 0),
            "20/100": ("5801", "2024-05-15", 10, 0, 0),
            "20/101": ("5802", "2024-05-22", 6, 0, 0),
        })
        # The per-sitting list fills the table only; the manifest keeps the sittings with something withheld.
        self.assertNotIn("sittings", manifest["coverage"]["withheld"])
        self.assertEqual([row["document_number"] for row in manifest["coverage"]["withheld"]["by_sitting"]], ["18/7"])

    # Value (N9): protects=an excluded sitting is a row of the release, with no protocol and no word counts (unknown, not 0),
    #   and a hand-written date that is no real day is absent instead of placing the sitting in a wrong year;
    #   fails_when=the row is missing, counts 0 words, or carries "" or "13.03.2014" as its date; why_new=excluded sittings
    #   stood only in the manifest, out of a query's reach; seam=export
    def test_sitting_coverage_lists_an_excluded_sitting_without_counts(self) -> None:
        for given, stored in (("2014-03-13", "2014-03-13"), ("", None), (None, None), ("13.03.2014", None),
                              ("2014-02-30", None), ("20140313", None), (20140313, None)):
            with self.subTest(date=given):
                manifest = self.export(excluded_sittings=[self.excluded("18/20", given)])
                self.assertEqual(self.sitting_coverage(manifest)["18/20"], (None, stored, None, None, 1))
                self.assertEqual(manifest["coverage"]["excluded"][0]["date"], stored)
        without = self.excluded("18/20", None)
        del without["date"]
        self.assertIsNone(self.sitting_coverage(self.export(excluded_sittings=[without]))["18/20"][1])

    # Value: protects=correcting only the date in coverage-exclusions.json reaches the release; fails_when=the skip rule
    #   ignores the date and serves the old generation; why_new=the date became part of the export; seam=export
    def test_correcting_an_exclusion_date_re_exports(self) -> None:
        first = self.export(excluded_sittings=[self.excluded("18/20", "2014-03-13")])
        second = self.export(excluded_sittings=[self.excluded("18/20", "2014-03-14")])
        self.assertNotEqual(first["generation"], second["generation"])
        self.assertEqual(self.sitting_coverage(second)["18/20"][1], "2014-03-14")

    # Value: protects=a sitting listed twice, or listed and stored, is refused by its number; fails_when=the export ends in a
    #   primary-key error or publishes one of two contradicting rows; why_new=the record is hand-editable; seam=export
    def test_a_sitting_excluded_twice_or_also_stored_is_refused_by_name(self) -> None:
        with self.assertRaisesRegex(b.CoverageExclusionsError, "coverage-exclusions.json lists sitting 18/20 twice"):
            self.export(excluded_sittings=[self.excluded("18/20", "2014-03-13"), self.excluded(" 18/20 ", "2014-03-13")])
        with self.assertRaisesRegex(RuntimeError, "coverage-exclusions.json lists sitting 20/100, which the store holds"):
            self.export(excluded_sittings=[self.excluded("20/100", "2024-05-15")])
        self.assertFalse((self.exports_dir / "datenstand.json").exists())

    @staticmethod
    def excluded(number: str, day: object) -> dict:
        return {"document_number": number, "date": day, "reason": "source_defect", "reason_detail": "Die Datei enthält eine andere Sitzung."}

    # Value (ADR 0007): protects=an erased Rede and erased Beiträge reach the export with no text in any shipped file
    #   (the SQLite bytes, every CSV, DATA.md), and the export refuses a store whose erased row holds text, since the
    #   export never runs the gate; fails_when=the guard is dropped or reads another query than the gate; why_new=erase kind;
    #   seam=none; no_claim=the site pages (test_render_html)
    def test_erased_units_reach_the_export_without_text_and_text_refuses_it(self) -> None:
        import reviewed_units
        import test_erase as te
        xml = te.mixed_sitting()
        reviewed_units.use(te.mixed_entries(xml))
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, te.report(dip.parse_protocol_xml(xml), "18/30"))
        finally:
            conn.close()
        manifest = self.export()
        gen_dir = self.exports_dir / manifest["generation"]
        shipped = b"".join(path.read_bytes() if path.suffix != ".gz" else gzip.decompress(path.read_bytes())
                           for path in sorted(gen_dir.iterdir()) if path.is_file())
        for passage in ("Ein Lied", "Antwort von Meier", "Rede von Meier", "ob das wirklich stimmt"):
            self.assertNotIn(passage.encode("utf-8"), shipped)
        self.assertIn(b"withheld_contributions", shipped)
        # D10: the manifest names each erased unit, and publish reconciles the lists with the exported rows.
        self.assertEqual(manifest["withheld_reden"], [{"document_number": "18/30", "rede_id": "ID1", "reason": "erased", "would_be": "speech"}])
        self.assertEqual(manifest["withheld_beitraege"],
                         [{"document_number": "18/30", "rede_id": "N2", "reason": "erased"},
                          {"document_number": "18/30", "rede_id": "nested:ID2:2", "reason": "erased"}])
        self.assertIsNone(publish.withheld_export_problem(manifest, gen_dir))
        tampered = {**manifest, "withheld_beitraege": manifest["withheld_beitraege"][:1]}
        self.assertIn("only in the export: 18/30 nested:ID2:2", publish.withheld_export_problem(tampered, gen_dir))
        # A Beitrag's reason is compared too: the manifest says another reason than the exported row.
        reworded = {**manifest, "withheld_beitraege": [manifest["withheld_beitraege"][0],
                                                       {**manifest["withheld_beitraege"][1], "reason": "refused_nested_contribution"}]}
        problem = publish.withheld_export_problem(reworded, gen_dir)
        self.assertIn("withheld_beitraege", problem)
        self.assertIn("18/30 nested:ID2:2: reason refused_nested_contribution in the manifest, erased in the export", problem)
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE withheld_contributions SET text = 'Ein Lied' WHERE rede_id = 'N2'")
        conn.commit()
        conn.close()
        with self.assertRaisesRegex(RuntimeError, "erased.*withheld_contributions 18/30 N2"):
            self.export()

    # Value: protects=TODOS (i), ADR 0007: the export refuses a store whose erased Beitrag is also stored in
    #   contributions with its text, which only the gate checked and the export never runs; fails_when=_run_export
    #   skips the gate's duplicate query; why_new=the text guard reads only the erased tables; seam=export; no_claim=the
    #   by-place branch (test_erase's gate tests run the same query)
    def test_the_export_refuses_an_erased_beitrag_also_stored_with_its_text(self) -> None:
        import reviewed_units
        import test_erase as te
        xml = te.mixed_sitting()
        reviewed_units.use(te.mixed_entries(xml))
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, te.report(dip.parse_protocol_xml(xml), "18/30"))
        finally:
            conn.close()
        conn = sqlite3.connect(self.db_path)
        conn.execute("INSERT INTO contributions(id, protocol_id, agenda_item_id, kind, rede_id, sequence, text, created_at, updated_at) "
                     "SELECT 'c1', protocol_id, agenda_item_id, kind, rede_id, sequence, 'Ein Lied', 'x', 'x' "
                     "FROM withheld_contributions WHERE rede_id = 'nested:ID2:2'")
        conn.commit()
        conn.close()
        with self.assertRaisesRegex(RuntimeError, "erased Beitr.*18/30 nested:ID2:2"):
            self.export()

    # Value: protects=TODOS (v), ADR 0005, ADR 0007, owner decision 2026-12-06: the export refuses a store in which any
    #   withheld Rede (erased or not) is also stored as counted, in speeches or contributions, and in which an erased
    #   Beitrag is also in speeches; fails_when=_run_export reads only the Beitrag-in-contributions query, so the words of
    #   an erased unit ship in a counted table (the gate, which the export never runs, saw only some of them);
    #   why_new=(i) shared one of the gate's two queries; seam=export; no_claim=a build path that writes such a store
    #   (none known)
    def test_the_export_refuses_any_withheld_unit_also_stored_as_counted(self) -> None:
        import reviewed_units
        import test_erase as te
        xml = te.mixed_sitting()
        copy_speech = ("CREATE TEMP TABLE dup AS SELECT * FROM speeches WHERE rede_id = 'ID2'; "
                       "UPDATE dup SET id = 'dup', rede_id = '{key}', sequence = 999, text = 'Wortlaut'; "
                       "INSERT INTO speeches SELECT * FROM dup; DROP TABLE dup;")
        copy_contribution = ("INSERT INTO contributions(id, protocol_id, agenda_item_id, kind, rede_id, sequence, text, created_at, "
                             "updated_at) SELECT 'dup', protocol_id, agenda_item_id, 'zwischenfrage', rede_id, 999, 'Wortlaut', 'x', 'x' "
                             "FROM withheld_units WHERE rede_id = '{key}';")
        withhold = [te.GUEST, te.withhold("ID1", "11000001", "18/30")]
        for label, entries, sql, refusal in (
                ("an erased Rede also in speeches", te.mixed_entries(xml), copy_speech.format(key="ID1"),
                 "withheld Reden are also stored as counted.*18/30 ID1"),
                ("an erased Rede also in contributions", te.mixed_entries(xml), copy_contribution.format(key="ID1"),
                 "withheld Reden are also stored as counted.*18/30 ID1"),
                ("an erased Beitrag also in speeches", te.mixed_entries(xml), copy_speech.format(key="N2"),
                 "erased Beitr.*also stored as counted.*18/30 N2"),
                ("a reviewed withheld Rede also in speeches", withhold, copy_speech.format(key="ID1"),
                 "withheld Reden are also stored as counted.*18/30 ID1")):
            with self.subTest(label):
                reviewed_units.use(entries)
                self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
                conn = pulse_store.connect(self.db_path)
                try:
                    pulse_store.persist_report(conn, te.report(dip.parse_protocol_xml(xml), "18/30"))
                finally:
                    conn.close()
                conn = sqlite3.connect(self.db_path)
                conn.executescript(sql)
                conn.commit()
                conn.close()
                try:
                    with self.assertRaisesRegex(RuntimeError, refusal):
                        self.export()
                finally:
                    conn = sqlite3.connect(self.db_path)
                    conn.executescript("DELETE FROM speeches WHERE id = 'dup'; DELETE FROM contributions WHERE id = 'dup';")
                    conn.commit()
                    conn.close()

    # Value: protects=a real export (DATA.md with the authored inputs, datenstand.json) passes the public-output validator that now scans both; fails_when=authored text or the manifest holds a denylisted pattern, which would turn CI red on every build; why_new=validate_public_output started scanning data/exports documents; seam=none; no_claim=other surfaces
    def test_a_real_export_passes_the_public_output_validator(self) -> None:
        self.exports_dir = self.tmp / "site" / "data" / "exports"
        self.export()
        self.assertTrue((self.exports_dir / "datenstand.json").is_file())
        self.assertEqual(publication.validate_public_output(self.tmp / "site"), [])

    def test_every_recipe_has_at_least_one_row_on_the_fixture(self) -> None:
        manifest = self.export()
        for recipe in manifest["recipes"]:
            with self.subTest(recipe=recipe["id"]):
                self.assertGreaterEqual(len(recipe["rows"]), 1, recipe["empty_reason"])

    def test_recipe_csvs_replay_the_distribution_snapshot_in_sql_order(self) -> None:
        manifest = self.export(tag="v-test", commit="abc123def456")
        gen_dir = self.exports_dir / manifest["generation"]
        snapshot = self.tmp / "recipe-replay.sqlite"
        snapshot.write_bytes(gzip.decompress((gen_dir / manifest["files"][0]["name"]).read_bytes()))
        inventory = {entry["name"]: entry for entry in manifest["files"]}
        with contextlib.closing(sqlite3.connect(snapshot)) as conn:
            conn.row_factory = sqlite3.Row
            for recipe in manifest["recipes"]:
                with self.subTest(recipe=recipe["id"]):
                    original = data_recipes.RECIPES_BY_ID[recipe["id"]]
                    self.assertEqual(recipe["sql"], original["sql"])
                    # A recipe shown as an excerpt keeps every row in its CSV: a cut series or matrix would hide periods or pairs.
                    if original.get("excerpt"):
                        self.assertNotRegex(recipe["sql"], r"LIMIT \d+;$")
                    else:
                        self.assertTrue(recipe["sql"].endswith("LIMIT 5;"))
                    cursor = conn.execute(recipe["sql"])
                    columns = [column[0] for column in cursor.description]
                    rows = [dict(row) for row in cursor.fetchall()]
                    self.assertEqual(recipe["columns"], columns)
                    self.assertEqual(recipe["rows"], rows)
                    path = gen_dir / recipe["file"]
                    with path.open(encoding="utf-8", newline="") as handle:
                        csv_rows = list(csv.reader(handle))
                    self.assertEqual(csv_rows, [columns] + [["" if row[name] is None else str(row[name]) for name in columns] for row in rows])
                    entry = inventory[recipe["file"]]
                    self.assertEqual(entry["kind"], "recipe_csv")
                    self.assertEqual(entry["rows"], len(rows))
                    self.assertEqual(entry["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                    self.assertEqual(entry["bytes"], path.stat().st_size)
        r5 = manifest["recipes"][4]
        self.assertEqual(r5["columns"], ["proceeding_id", "wahlperiode", "title", "typ", "reden", "sitzungen", "erste_drucksache"])
        with (gen_dir / r5["file"]).open(newline="", encoding="utf-8") as handle:
            self.assertEqual(list(csv.reader(handle))[1][4:], ["7", "2", "20/100"])

    def test_recipe_csv_keeps_quotes_newlines_unicode_formula_text_and_nulls(self) -> None:
        text = '=1,"Grüße"\nzweite Zeile'
        columns = tuple(column for column in data_recipes.RECIPES[0]["columns"] if column["name"] in ("display_name", "fraktion", "mp_id"))
        changed = ({**data_recipes.RECIPES[0], "columns": columns, "sql": "SELECT " + "'" + text + "' AS display_name, NULL AS fraktion, '' AS mp_id;"},)
        manifest = self.export(recipes=changed)
        recipe = manifest["recipes"][0]
        with (self.exports_dir / manifest["generation"] / recipe["file"]).open(encoding="utf-8", newline="") as handle:
            self.assertEqual(list(csv.reader(handle)), [["display_name", "fraktion", "mp_id"], [text, "", ""]])
        self.assertIsNone(recipe["rows"][0]["fraktion"])
        self.assertEqual(recipe["rows"][0]["mp_id"], "")

    # Value: protects=DATA.md says which recipe results are cut by their LIMIT and which hold every row, read from the SQL;
    #   fails_when=it again says that every query keeps LIMIT 5, so a reader takes r7's series for a top list, or calls the
    #   columns the page leaves out link ids; why_new=r7 is the first recipe without LIMIT; seam=export
    def test_the_codebook_says_which_recipes_are_cut(self) -> None:
        manifest = self.export()
        intro = (self.exports_dir / manifest["generation"] / "DATA.md").read_text().split("## Veröffentlichte SQL-Rezepte\n\n")[1].split("\n")[0]
        self.assertIn("Mit einem SQL-`LIMIT` enden r1-meiste-reden, r2-textanteil-fraktion, r3-abweichler, "
                      "r4-knappste-abstimmungen, r5-vorgaenge-meiste-reden, r6-ausschuss:", intro)
        self.assertIn("Alle Zeilen ihrer Abfrage enthält die CSV von r7-politikfelder-jahre, r8-gleiches-mehrheitsvotum, "
                      "r9-einheitliche-stimmen, r10-mehrheitsvotum-und-ergebnis, r11-ausgang, r12-politikfelder-debatten, r13-fehlende-reden, r14-begriffe-quartal, r15-begriffe-debatten, r16-begriffe-woerter, r17-beteiligung-sitzungen, r19-sitzungswochen, r20-frauenanteil.", intro)
        self.assertNotIn("Alle Abfragen", intro)
        self.assertNotIn("Link-IDs", intro)

    @staticmethod
    def citation_block(codebook: str) -> str:
        return codebook.split("\n## Diesen Export zitieren\n")[1].split("\n## ")[0]

    @staticmethod
    def repository_code() -> str:
        match = re.search(r'^repository-code:\s*"([^"]+)"', (data_manifest.REPO_ROOT / "CITATION.cff").read_text(encoding="utf-8"), flags=re.MULTILINE)
        assert match, "CITATION.cff has no repository-code"
        return match[1]

    # Value: protects=the DATA.md of a release export names the release it is and where it is published, instead of saying no release reference exists; fails_when=the citation block keeps the "nicht mitgegeben" sentence for a release tag, or names another tag/repository than the one release script and CITATION.cff give; why_new=TODOS release-pipeline item 11 (the first release's DATA.md would say something false about itself); seam=the manifest tag -> release_version.tag_for -> CITATION.cff repository-code; no_claim=that the release already exists at export time (it is created from this export afterwards)
    def test_release_export_names_its_release_tag_and_repository(self) -> None:
        manifest = self.export(tag="2026.11.01", commit="abc123def456")
        block = self.citation_block((self.exports_dir / manifest["generation"] / "DATA.md").read_text())
        self.assertIn("Release 2026.11.01", block)
        self.assertIn("`data-2026.11.01`", block)
        self.assertIn(f"„Daten 2026.11.01“", block)
        self.assertIn(self.repository_code(), block)
        self.assertIn("keinen Versions-DOI", block)
        for stale in ("nicht mitgegeben", "Downloadreferenz", "Release-Referenz ergänzen"):
            self.assertNotIn(stale, block)
        # docs/release-policy.md: nothing technically stops an edit of a GitHub release or a
        # moved tag, so the text states the project's rule and a release that is still to be made.
        self.assertIn("Regel des Projekts", block)
        for overstated in ("Unveränderliche Referenz", "wird nicht nachträglich geändert", "veröffentlicht die Dateien"):
            self.assertNotIn(overstated, block)

    # Value: protects=DATA.md says where its reader finds datenstand.json: beside it in a release, whose files lie in one
    #   folder, and one level up in a local export; fails_when=a release's DATA.md sends the reader to a folder the
    #   release does not have; why_new=the sentence said "eine Ebene darüber" for both; seam=none; no_claim=the wording
    def test_datamd_says_where_the_manifest_lies(self) -> None:
        for tag, place in (("2026.11.01", "liegt im Release neben ihnen"), ("local", "liegt eine Ebene darüber")):
            with self.subTest(tag):
                manifest = self.export(tag=tag, commit="abc123def456")
                codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text(encoding="utf-8")
                (line,) = [line for line in codebook.splitlines() if line.startswith("Alle folgenden Dateien gehören zu dieser Generation.")]
                self.assertIn(f"`datenstand.json` {place} und", line)

    # Value: protects=a local export still says it carries no immutable reference and points at no repository release; fails_when=the release sentence leaks into a local export, which has no tag to cite; why_new=the release branch is new; seam=none; no_claim=wording beyond these anchors
    def test_local_export_keeps_the_no_reference_sentence(self) -> None:
        manifest = self.export()
        block = self.citation_block((self.exports_dir / manifest["generation"] / "DATA.md").read_text())
        self.assertIn("Eine unveränderliche Downloadreferenz wurde diesem Export nicht mitgegeben", block)
        self.assertIn("keinen Versions-DOI", block)
        self.assertNotIn("data-", block)
        self.assertNotIn(self.repository_code(), block)

    # Value: protects=DATA.md, which every export carries, names the confidential route for a person in the data and leaves the citation block alone; fails_when=the codebook drops the section, or puts it inside the citation block; why_new=DATA.md said text is removed on request but not where to ask; seam=DATA.md of an export; no_claim=that GitHub keeps the form reachable
    def test_codebook_names_the_confidential_route(self) -> None:
        for tag in ("local", "2026.11.01"):
            with self.subTest(tag=tag):
                manifest = self.export(**({} if tag == "local" else {"tag": tag, "commit": "abc123def456"}))
                codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
                section = codebook.split("\n## Vertrauliche Anfragen\n")[1].split("\n## ")[0]
                self.assertIn(f"({self.repository_code()}/security/advisories/new)", section)
                self.assertIn("kein öffentliches Issue", section)
                self.assertNotIn("Vertrauliche Anfragen", self.citation_block(codebook))

    # Value: protects=a release export refuses to write a DATA.md without a repository to cite; fails_when=a CITATION.cff without an https repository-code gives a release sentence naming nothing; why_new=the repository comes from CITATION.cff, a new codebook input; seam=none; no_claim=other CITATION.cff fields
    def test_release_export_refuses_a_citation_without_repository(self) -> None:
        inputs = data_export._read_codebook_inputs()
        for text in ("title: x\n", 'repository-code: "git@github.com:a/b.git"\n'):
            with self.subTest(text=text), mock.patch.object(data_export, "_read_codebook_inputs", return_value=dataclasses.replace(inputs, citation=text)):
                with self.assertRaisesRegex(RuntimeError, "repository-code"):
                    self.export(tag="2026.11.01", commit="abc123def456")

    def test_empty_store_has_header_only_recipes_and_explicit_empty_coverage(self) -> None:
        database = self.tmp / "empty.sqlite"
        conn = pulse_store.connect(database)
        pulse_store.initialize(conn)
        conn.close()
        manifest = data_export.export_distribution_data(database, self.exports_dir)
        gen_dir = self.exports_dir / manifest["generation"]
        codebook = (gen_dir / "DATA.md").read_text()
        self.assertEqual(manifest["coverage"]["wahlperioden"], [])
        self.assertIn("Leerer Datenbestand", codebook)
        self.assertIn("lokaler Export", codebook)
        self.assertIn("Revision unbekannt", codebook)
        self.assertIn("keinen Versions-DOI", codebook)
        self.assertNotIn("https://github.com/", codebook.split("## Diesen Export zitieren")[1])
        snapshot = self.tmp / "empty-replay.sqlite"
        snapshot.write_bytes(gzip.decompress((gen_dir / manifest["files"][0]["name"]).read_bytes()))
        with contextlib.closing(sqlite3.connect(snapshot)) as conn:
            for recipe in manifest["recipes"]:
                with self.subTest(recipe=recipe["id"]):
                    cursor = conn.execute(recipe["sql"])
                    columns = [column[0] for column in cursor.description]
                    self.assertEqual(cursor.fetchall(), [])
                    self.assertEqual(recipe["columns"], columns)
                    with (gen_dir / recipe["file"]).open(encoding="utf-8", newline="") as handle:
                        self.assertEqual(list(csv.reader(handle)), [columns])
                    self.assertEqual(recipe["rows"], [])
                    # The whole line, so a reason that ends in a period does not get a second one.
                    self.assertIn(f"Leeres Ergebnis: {recipe['empty_reason'].rstrip('.')}.\n", codebook)
                    entry = next(file for file in manifest["files"] if file["name"] == recipe["file"])
                    self.assertEqual(entry["rows"], 0)
                    self.assertEqual(entry["sha256"], data_manifest.hash_file(gen_dir / recipe["file"]))

    def test_codebook_describes_all_real_columns_and_snapshot_coverage(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE protocols SET document_number = '21/101', date = '2025-05-22' WHERE id = '5802'")
            conn.execute("UPDATE votes SET protocol_id = CASE id WHEN 'v1' THEN '5801' ELSE '5802' END")
        b.run_facts_engine(self.db_path, self.facts_catalog())
        manifest = self.export(tag="v-test", commit="abc123def456")
        codebook_path = self.exports_dir / manifest["generation"] / "DATA.md"
        codebook = codebook_path.read_text()
        self.assertIn("Release v-test", codebook)
        self.assertIn("`abc123def456`", codebook)
        self.assertIn(f"Store-Schema: {pulse_store.SCHEMA_VERSION}", codebook)
        self.assertIn(f"Schlüsselversion: {data_export.KEY_VERSION}", codebook)
        payload = json.loads(authored("dictionary").read_text())
        dictionary = payload["tables"]
        for table in manifest["tables"]:
            self.assertIn(f"### `{table['name']}`", codebook)
            self.assertIn(dictionary[table["name"]]["meaning"], codebook)
            for column in table["columns"]:
                meta = dictionary[table["name"]]["columns"][column["name"]]
                meta = {**meta, "license": payload["licenses"][meta["license"]]}
                for key in ("meaning", "unit", "source", "license"):
                    self.assertTrue(meta[key].strip())
                    self.assertIn(meta[key].replace("|", "\\|").replace("\n", "<br>"), codebook)
                self.assertNotEqual(column["name"], "paragraphs_json")
        observed = manifest["coverage"]["wahlperioden"]
        self.assertEqual([(row["wp"], row["sittings"], row["speeches"], row["agenda_items"], row["votes"], row["vote_members"]) for row in observed], [("20", 1, 4, 1, 1, 1), ("21", 1, 3, 1, 1, 1)])
        self.assertEqual(observed[0]["date_from"], "2024-05-15")
        self.assertEqual(observed[1]["date_to"], "2025-05-22")
        self.assertIn("Erwerbsvollständigkeit je Wahlperiode: **unbekannt**", codebook)
        self.assertIn("Katalog unbekannt, Dossiers 2", codebook)
        self.assertIn("Bausteine: Namentliche Abstimmungen erfasst; abgeordnetenwatch-Profile erfasst; MdB-Kader erfasst.", codebook)
        self.assertNotIn("{'", codebook)
        self.assertIn("Aliasauflösung: `canonical_id` verweist auf `persons.id`", codebook)
        self.assertIn("Aliasauflösung: entfällt", codebook)
        self.assertIn("Sitzung mit Dossier", codebook)
        self.assertIn("docs/adr/0001-count-speeches-by-sprechrolle.md", codebook)
        self.assertIn("keine Lizenz zur Weiterverbreitung", payload["licenses"]["bundestag-stammdaten"])
        self.assertNotIn("werden vor einer Veröffentlichung geklärt", codebook)
        self.assertEqual(re.findall(r"^# .*", codebook, flags=re.MULTILINE), ["# DATA — Datenwörterbuch dieses Exports"])
        self.assertIn("## Datenstand und Auswertungsmethoden", codebook)
        self.assertIn("### Short string", codebook)
        self.assertIn("wörtlich ab seinem ersten Abschnitt („Short string“), Überschriften eine Ebene tiefer", codebook)
        self.assertNotIn("Status: decided", codebook)
        self.assertNotIn("not yet wired into the build", codebook)
        self.assertNotIn("Die sechs Rezept-CSV-Dateien", codebook)
        self.assertIn("open-parlament, Release v-test, Revision", codebook)
        self.assertNotIn("Arbeitstitel", codebook)
        # The distribution SQLite a reader downloads names the project and the release.
        self.assertEqual("open-parlament-v-test.sqlite.gz", manifest["files"][0]["name"])
        self.assertIn("open-parlament-v-test.sqlite.gz", codebook)
        self.assertNotIn("Einzelstimme", codebook)
        for path in data_manifest.CODEBOOK_INPUT_FILES.values():
            self.assertIn(f"- `{path}`: `{manifest['codebook_inputs'][path]}`", codebook)
        for recipe in manifest["recipes"]:
            self.assertIn(recipe["sql"], codebook)
            self.assertIn(recipe["file"], codebook)
            self.assertEqual(recipe["method"], data_recipes.RECIPES_BY_ID[recipe["id"]]["method"])
            self.assertIn(recipe["method"], codebook)
        entry = next(file for file in manifest["files"] if file["kind"] == "codebook")
        self.assertEqual(entry["sha256"], data_manifest.hash_file(codebook_path))
        self.assertNotIn(entry["sha256"], codebook)
        # O3: every generation carries the licence file DATA.md's short string
        # points to, as the bytes the codebook input hashed.
        self.assertNotIn("docs/data-license.md", codebook)
        self.assertNotIn("This file states the terms", codebook)
        self.assertIn("Die vollständige Datei liegt diesem Export als `LICENSE-DATA.md` bei", codebook)
        (licence,) = [file for file in manifest["files"] if file["kind"] == "license"]
        licence_path = codebook_path.parent / "LICENSE-DATA.md"
        self.assertEqual(licence["name"], "LICENSE-DATA.md")
        self.assertEqual(licence["bytes"], licence_path.stat().st_size)
        self.assertEqual(licence["sha256"], data_manifest.hash_file(licence_path))
        self.assertEqual(licence["sha256"], manifest["codebook_inputs"]["LICENSE-DATA.md"])
        self.assertEqual(licence_path.read_bytes(), (data_manifest.REPO_ROOT / "LICENSE-DATA.md").read_bytes().replace(b"\r\n", b"\n"))

    def test_missing_dictionary_entries_fail_by_name_and_preserve_publication(self) -> None:
        self.export()
        before = {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}
        inputs = data_export._read_codebook_inputs()

        def export_with(dictionary, message):
            changed = dataclasses.replace(inputs, dictionary=json.dumps(dictionary))
            # Before the store is copied, which takes minutes: the store is asked whether it holds erased words, then the copy is.
            with mock.patch.object(data_export, "_read_codebook_inputs", return_value=changed), \
                    mock.patch.object(pulse_store, "erased_rows_with_text", side_effect=[[], AssertionError("the store was copied first")]):
                with self.assertRaisesRegex(RuntimeError, message):
                    self.export(force=True)
            self.assertEqual({path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}, before)

        for table, column in (("speeches", None), ("speeches", "meaning"), ("speeches", "text"), ("mp_canonical", "has_page"), ("datenstand", "tag")):
            dictionary = json.loads(inputs.dictionary)
            if column == "meaning":
                del dictionary["tables"][table]["meaning"]
            elif column:
                del dictionary["tables"][table]["columns"][column]
            else:
                del dictionary["tables"][table]
            with self.subTest(table=table, column=column):
                export_with(dictionary, re.escape(table + ("." + column if column else "")))
        cases = {
            "unknown licence layer 'no-such-layer' for speeches.text": lambda d: d["tables"]["speeches"]["columns"]["text"].update(license="no-such-layer"),
            "missing speeches.text.license": lambda d: d["tables"]["speeches"]["columns"]["text"].pop("license"),
            "placeholder text at speeches.text.unit": lambda d: d["tables"]["speeches"]["columns"]["text"].update(unit="TODO"),
            "placeholder text at speeches.text.meaning": lambda d: d["tables"]["speeches"]["columns"]["text"].update(meaning="Text der Rede, TBD"),
            "placeholder text at licenses.dip": lambda d: d["licenses"].update(dip="?"),
            "same meaning": lambda d: d["tables"]["speeches"]["columns"]["text"].update(meaning=d["tables"]["speeches"]["columns"]["id"]["meaning"]),
            "describes tables no export has: removed_table": lambda d: d["tables"].update(removed_table={"meaning": "Entfernte Tabelle.", "columns": {}}),
            # The store's facts tables ship no more, so the codebook may not describe them either.
            "describes tables no export has: facts": lambda d: d["tables"].update(facts={"meaning": "Berechnete Kennzahlenwerte.", "columns": {}}),
            "describes speeches columns the export lacks: paragraphs_json": lambda d: d["tables"]["speeches"]["columns"].update(paragraphs_json=d["tables"]["speeches"]["columns"]["text"]),
            # DATA.md and datenstand.json must not give one column different terms.
            "licence layer eigene-auswertung for speeches.text contradicts its manifest source tag dip": lambda d: d["tables"]["speeches"]["columns"]["text"].update(license="eigene-auswertung"),
            "licence layer bundestag-abstimmungen for vote_fractions.leading_vote contradicts its manifest source tag derived": lambda d: d["tables"]["vote_fractions"]["columns"]["leading_vote"].update(license="bundestag-abstimmungen"),
            "licence layers without allowed source tags: neue-schicht": lambda d: d["licenses"].update({"neue-schicht": "Neue Lizenzschicht ohne Zuordnung."}),
        }
        for message, change in cases.items():
            dictionary = json.loads(inputs.dictionary)
            change(dictionary)
            with self.subTest(message=message):
                export_with(dictionary, re.escape(message))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("CREATE TABLE future_table (new_field TEXT)")
        with self.assertRaisesRegex(RuntimeError, "future_table"):
            self.export()

    def test_a_table_without_a_safe_csv_name_fails_the_export(self) -> None:
        self.export()
        before = (self.exports_dir / "datenstand.json").read_bytes()
        inputs = data_export._read_codebook_inputs()
        # A trailing newline passes a $-anchored re.match, so the check must be a full match.
        for name in ("bad-name", "trailing\n"):
            with self.subTest(name=name):
                with sqlite3.connect(self.db_path) as conn:
                    conn.execute(f'CREATE TABLE "{name}" (id TEXT PRIMARY KEY)')
                dictionary = json.loads(inputs.dictionary)
                dictionary["tables"][name] = {"meaning": "Tabelle mit unsicherem Namen.", "columns": {"id": dictionary["tables"]["speeches"]["columns"]["id"]}}
                with mock.patch.object(data_export, "_read_codebook_inputs", return_value=dataclasses.replace(inputs, dictionary=json.dumps(dictionary))):
                    with self.assertRaisesRegex(RuntimeError, re.escape(f"{name!r} has no safe CSV file name")):
                        self.export()
                self.assertEqual((self.exports_dir / "datenstand.json").read_bytes(), before)
                with sqlite3.connect(self.db_path) as conn:
                    conn.execute(f'DROP TABLE "{name}"')

    def authored_copy(self) -> Path:
        root = self.tmp / "repo"
        for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_bytes((data_manifest.REPO_ROOT / relative).read_bytes())
        return root

    def test_each_authored_input_revision_and_recipe_metadata_invalidate_cache(self) -> None:
        root = self.authored_copy()
        with mock.patch.object(data_manifest, "REPO_ROOT", root):
            first = self.export()
            self.assertEqual(first, self.export())
            self.assertEqual(set(first["codebook_inputs"]), set(data_manifest.CODEBOOK_INPUT_FILES.values()))
            for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
                path = root / relative
                with self.subTest(input=relative):
                    original = path.read_bytes()
                    path.write_bytes(original + b"\n")
                    changed = self.export()
                    self.assertNotEqual(changed["generation"], first["generation"])
                    self.assertEqual(changed["codebook_inputs"][relative], hashlib.sha256(path.read_bytes()).hexdigest())
                    path.write_bytes(original)
            for field in ("title", "caveat", "method", "columns"):
                recipe = dict(data_recipes.RECIPES[0])
                recipe[field] = ([{**column, "meaning": column["meaning"] + " Zusatz"} for column in recipe[field]]
                                 if field == "columns" else str(recipe[field]) + " Zusatz")
                with self.subTest(field=field):
                    changed = self.export(recipes=(recipe,) + data_recipes.RECIPES[1:])
                    self.assertNotEqual(first["generation"], changed["generation"])
                    self.assertIn("Zusatz", (self.exports_dir / changed["generation"] / "DATA.md").read_text())
            self.assertNotEqual(first["generation"], self.export(commit="def456")["generation"])

    def test_codebook_hashing_and_rendering_use_one_capture(self) -> None:
        root = self.authored_copy()
        path = root / data_manifest.CODEBOOK_INPUT_FILES["methods"]
        before = f"Methoden vorher\n{data_export.VOTE_LINK_REVIEW_MARKER}\n"
        path.write_text(before)
        read_bytes = Path.read_bytes
        reads = []

        def changing_read(file):
            content = read_bytes(file)
            if file == path:
                reads.append(file)
                file.write_text("Methoden nachher")
            return content

        with mock.patch.object(data_manifest, "REPO_ROOT", root), mock.patch.object(Path, "read_bytes", changing_read):
            manifest = self.export()
        self.assertEqual(len(reads), 1)
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        self.assertIn("Methoden vorher", codebook)
        self.assertNotIn("Methoden nachher", codebook)
        self.assertEqual(manifest["codebook_inputs"][data_manifest.CODEBOOK_INPUT_FILES["methods"]], hashlib.sha256(before.encode()).hexdigest())

    def test_missing_or_truncated_new_assets_trigger_regeneration(self) -> None:
        manifest = self.export()
        for name in ("DATA.md", "LICENSE-DATA.md", manifest["recipes"][0]["file"]):
            for damage in ("missing", "truncated", "same size, altered"):
                with self.subTest(name=name, damage=damage):
                    path = self.exports_dir / manifest["generation"] / name
                    if damage == "truncated":
                        path.write_bytes(b"short")
                    elif damage == "same size, altered":
                        original = path.read_bytes()
                        path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
                    else:
                        path.unlink()
                    rebuilt = self.export()
                    entry = next(file for file in rebuilt["files"] if file["name"] == name)
                    self.assertEqual(path.stat().st_size, entry["bytes"])
                    self.assertEqual(data_manifest.hash_file(path), entry["sha256"])
                    self.assertNotEqual(rebuilt["generated_at"], manifest["generated_at"])
                    manifest = rebuilt

    # Value: protects=a stray file in the export's folder (a Finder .DS_Store) is gone after the next build, so the store
    #   gate, whose replay is such a build, does not fail on it after hours; fails_when=the reuse check accepts a file the
    #   manifest does not list; why_new=the gate refuses such a file; seam=export_distribution_data
    def test_a_file_the_manifest_does_not_list_triggers_regeneration(self) -> None:
        manifest = self.export()
        (self.exports_dir / manifest["generation"] / ".DS_Store").write_bytes(b"x")
        rebuilt = self.export()
        self.assertEqual(data_manifest.open_export(self.exports_dir).file_problems(), [])
        self.assertEqual(self.export(), rebuilt)  # the clean export is reused

    # Value: protects=an unchanged build stays quick: its reuse check reads the small files, not the SQLite copy and the
    #   table CSVs; fails_when=the reuse check hashes every kind (or, for the small ones, see the test above, too few);
    #   why_new=nothing pinned that _manifest_reusable passes _REUSE_HASHED_KINDS on; seam=export_distribution_data
    def test_the_reuse_check_does_not_hash_the_large_files(self) -> None:
        manifest = self.export()
        folder = self.exports_dir / manifest["generation"]
        hashed = []
        hash_file = data_manifest.hash_file

        def recording(path):
            if path.parent == folder:
                hashed.append(path.name)
            return hash_file(path)

        with mock.patch.object(data_manifest, "hash_file", recording):
            self.assertEqual(self.export(), manifest)
        small = {entry["name"] for entry in manifest["files"] if entry["kind"] not in ("sqlite", "table_csv")}
        self.assertEqual(set(hashed), small)

    # Value: protects=an edit to the exporter code re-exports even without a git revision, and the operator licence text cannot add lines to DATA.md; fails_when=exporter_sha256 leaves the cache key, the licence text is written raw, or an empty one leaves a blank licence line; why_new=commit was the only code identity and None without git, and no test read the empty-licence default; seam=none; no_claim=which edits matter
    def test_exporter_code_and_licence_text_reach_the_codebook_safely(self) -> None:
        first = self.export(commit=None)
        # No operator licence text (the default): DATA.md says so instead of leaving the line blank.
        first_codebook = (self.exports_dir / first["generation"] / "DATA.md").read_text()
        self.assertIn("sofern `--data-license` oder `$OPEN_PARLAMENT_DATA_LICENSE` keinen anderen setzt): keiner; es gelten die geschichteten Quellenbedingungen unter „Quellen, Bedingungen und Transformationen“.", first_codebook)
        self.assertIn("\n## Quellen, Bedingungen und Transformationen\n", first_codebook)
        self.assertIn("beim bloßen Öffnen per Doppelklick", first_codebook)
        self.assertIn("entschärfen solchen Quelltext nicht", first_codebook)
        with mock.patch.object(data_export, "exporter_sha256", return_value="0" * 64):
            second = self.export(commit=None)
        self.assertNotEqual(first["generation"], second["generation"])
        manifest = self.export(commit=None, license_text="CC BY 4.0\n## Gefälschter Abschnitt\n")
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        self.assertIn("Lizenzhinweis (der Kurzstring aus `LICENSE-DATA.md`, sofern `--data-license` oder `$OPEN_PARLAMENT_DATA_LICENSE` keinen anderen setzt): CC BY 4.0 ## Gefälschter Abschnitt.", codebook)
        self.assertNotIn("\n## Gefälschter Abschnitt", codebook)

    # Value: protects=a recipe whose SQL gives two columns one name is refused by name, not written with one value lost;
    #   fails_when=the check sees the rows only after they are dicts, or is gone; seam=export_distribution_data
    def test_a_recipe_that_repeats_a_column_name_is_refused(self) -> None:
        recipe = {**data_recipes.RECIPES[0], "id": "r99-doppelt", "sql": "SELECT 1 AS a, 2 AS a", "columns": ({"name": "a", "meaning": "Ein Wert."},)}
        with self.assertRaisesRegex(RuntimeError, "recipe r99-doppelt repeats the column name 'a'"):
            self.export(recipes=(recipe,))

    # Value: protects=DATA.md names both Bundestag sources for which explicit redistribution permission is missing; fails_when=_codebook_sources_and_citation drops either source from the notice; why_new=only the roll-call data was named although the seat tables and Stammdaten-derived rows ship; seam=none; no_claim=the wording of the rest of the paragraph
    def test_codebook_names_both_bundestag_sources_without_explicit_permission(self) -> None:
        manifest = self.export()
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        self.assertIn("layer `bundestag-stammdaten`", codebook)
        self.assertIn(
            "Für die Weiterverbreitung der namentlichen Abstimmungsdaten und der MdB-Stammdaten "
            "liegt keine ausdrückliche Erlaubnis des Bundestages vor", codebook,
        )

    # Value: protects=a published datenstand.json the validator now rejects is rebuilt, not reused; fails_when=_manifest_reusable stops calling validate_manifest; why_new=the truncated-asset test covers only file sizes; seam=none; no_claim=which validator rule fired
    def test_cached_manifest_with_invalid_inventory_is_regenerated(self) -> None:
        manifest = self.export()
        path = self.exports_dir / "datenstand.json"
        cached = json.loads(path.read_text())
        cached["files"] = [file for file in cached["files"] if file["kind"] != "codebook"]
        path.write_text(json.dumps(cached))
        rebuilt = self.export()
        self.assertNotEqual(rebuilt["generated_at"], manifest["generated_at"])
        self.assertEqual([file["name"] for file in rebuilt["files"] if file["kind"] == "codebook"], ["DATA.md"])

    # Value: protects=an export the site's own validator would refuse is never published, and a tag that cannot be a file name fails before any work; fails_when=the pre-publish validate_manifest call or the tag check is removed; why_new=only cached and remote manifests were validated; seam=none; no_claim=every validator rule
    def test_an_export_its_validator_rejects_is_not_published(self) -> None:
        for tag in ("v1/2", "v 1", ".hidden", ""):
            with self.subTest(tag=tag), self.assertRaisesRegex(RuntimeError, "cannot be part of a file name"):
                self.export(tag=tag)
        self.assertFalse(self.exports_dir.exists())
        for commit in ("abc123def456-dirty-0123abcd", "abc123def456-unverified", "abc123def456-unverified-0123abcd", "abc123", None):
            with self.subTest(commit=commit), self.assertRaisesRegex(RuntimeError, "needs a clean, known build revision"):
                self.export(tag="v-test", commit=commit)
        # git may be what fails: the refusal stays one line
        stuck = subprocess.TimeoutExpired("git", 10)
        with mock.patch.object(b.build_revision, "unwatched_files", side_effect=stuck), self.assertRaisesRegex(RuntimeError, "needs a clean, known build revision"):
            self.export(tag="v-test", commit="abc123def456-unverified")
        # git was told not to look at a file: the refusal names it and the command that undoes it
        with mock.patch.object(b.build_revision, "unwatched_files", return_value=["scripts/x y.py"]), self.assertRaisesRegex(
                RuntimeError, r"got abc123def456-unverified-0123abcd\): git was told not to look for edits in scripts/x y\.py; run git update-index --no-assume-unchanged -- 'scripts/x y\.py'"):
            self.export(tag="v-test", commit="abc123def456-unverified-0123abcd")
        self.assertFalse(self.exports_dir.exists())
        with mock.patch.object(b.build_revision, "authored_inputs_problem", return_value="not tracked by git: docs/data-methods.md"):
            with self.assertRaisesRegex(RuntimeError, "authored input.*not tracked by git: docs/data-methods.md"):
                self.export(tag="v-test", commit="abc123def456")
            self.assertFalse(self.exports_dir.exists())
            self.export(tag="local", commit=None)  # a local export never asks
        shutil.rmtree(self.exports_dir)
        self.export()
        before = {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}
        # A real validator rule: the new manifest's recipe CSV rows disagree with the file.
        real_run_export = data_export._run_export

        def miscounted(**kwargs):
            manifest = real_run_export(**kwargs)
            next(file for file in manifest["files"] if file["kind"] == "recipe_csv")["rows"] += 1
            return manifest

        with mock.patch.object(data_export, "_run_export", side_effect=miscounted), self.assertRaisesRegex(RuntimeError, "the export's new datenstand.json is not a usable Daten manifest: .*rows mismatch"):
            self.export(force=True)
        self.assertEqual({path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}, before)
        self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])

    # Value: protects=a first export or a new generation the pre-publish validator refuses leaves nothing new published; fails_when=publication runs before validate_manifest on those paths; why_new=the test above covers only a forced re-export of the same generation; seam=none; no_claim=rename failures after validation (deferred)
    def test_a_rejected_first_or_new_generation_export_publishes_nothing(self) -> None:
        real_run_export = data_export._run_export

        def miscounted(**kwargs):
            manifest = real_run_export(**kwargs)
            next(file for file in manifest["files"] if file["kind"] == "recipe_csv")["rows"] += 1
            return manifest

        def published():
            return {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}

        with mock.patch.object(data_export, "_run_export", side_effect=miscounted), self.assertRaisesRegex(RuntimeError, "rows mismatch"):
            self.export()
        self.assertEqual(published(), {})
        self.export()
        before = published()
        changed = _r2_limited_to_4()
        with mock.patch.object(data_export, "_run_export", side_effect=miscounted), self.assertRaisesRegex(RuntimeError, "rows mismatch"):
            self.export(recipes=changed)
        self.assertEqual(published(), before)
        self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])

    # Value: protects=an export's own manifest is checked against the recipes it ran, so unchanged custom recipes reuse it and a cached manifest whose recipe SQL differs is rebuilt; fails_when=recipes= is dropped from the reuse check (every custom export re-exports) or the reuse check stops comparing SQL; why_new=reuse tests use only the default RECIPES; seam=none; no_claim=the --data-manifest page path
    def test_custom_recipes_reuse_and_a_cached_sql_change_rebuilds(self) -> None:
        changed = _r2_limited_to_4()
        first = self.export(recipes=changed)
        self.assertEqual(self.export(recipes=changed)["generated_at"], first["generated_at"])
        path = self.exports_dir / "datenstand.json"
        cached = json.loads(path.read_text())
        cached["recipes"][0]["sql"] += " "
        path.write_text(json.dumps(cached))
        self.assertNotEqual(self.export(recipes=changed)["generated_at"], first["generated_at"])

    # Value: protects=equal inputs give equal DATA.md bytes, and DATA.md names the latest stored sitting instead of the build time; fails_when=generated_at or another clock value enters DATA.md; why_new=a forced rebuild was only checked for a new generated_at; seam=none; no_claim=the sqlite and CSV bytes
    def test_forced_rebuild_gives_byte_identical_codebook(self) -> None:
        first = self.export()
        codebook = (self.exports_dir / first["generation"] / "DATA.md").read_bytes()
        second = self.export(force=True)
        self.assertNotEqual(first["generated_at"], second["generated_at"])
        self.assertEqual((self.exports_dir / second["generation"] / "DATA.md").read_bytes(), codebook)
        latest = max(row["date_to"] for row in first["coverage"]["wahlperioden"] if row["date_to"])
        self.assertIn(f"letzte gespeicherte Sitzung: {latest}.", codebook.decode())
        self.assertNotIn(first["generated_at"], codebook.decode())

    def test_new_writer_failures_preserve_published_assets_and_clean_staging(self) -> None:
        self.export()
        before = {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}
        real_write_text = Path.write_text

        def fail_codebook_write(path, *args, **kwargs):
            if path.name == "DATA.md":
                raise OSError("disk full")
            return real_write_text(path, *args, **kwargs)

        # A revision that moves alone writes the codebook anew but no recipe CSV.
        for writer, changed in (("recipe CSV", {"license_text": "Andere Lizenz"}), ("codebook", {"commit": "newrevision"})):
            for kwargs in ({"force": True}, changed):
                failure = (mock.patch.object(data_export, "_write_recipe_csv", side_effect=OSError("disk full"))
                           if writer == "recipe CSV" else mock.patch.object(Path, "write_text", fail_codebook_write))
                with self.subTest(writer=writer, kwargs=kwargs), failure:
                    with self.assertRaisesRegex(OSError, "disk full"):
                        self.export(**kwargs)
                self.assertEqual({path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}, before)
                self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])

    # Value: protects=a sitting whose protocol number names no Wahlperiode is counted under unbekannt, listed after the numbered WPs (numeric order), and no record is lost or double counted; fails_when=protocol_wahlperiode returns no "unbekannt", the sort turns textual, or unknown rows drop out; why_new=the fixture has only WP 20/21 and the empty store has no rows; seam=none; no_claim=wording of the cells
    def test_snapshot_coverage_lists_unknown_wahlperiode_last_and_loses_no_record(self) -> None:
        now = "2024-06-01T00:00:00+00:00"
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE protocols SET document_number = 'Sondersitzung', date = '' WHERE id = '5802'")
            conn.execute(
                "INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at) "
                "VALUES ('5700', '9/1', '1980-01-01', 'Alte Sitzung', '{}', ?, ?)", (now, now))
            conn.execute("INSERT INTO speech_rule_inputs(protocol_id, version, reviewed_digest, cut_rule_version) VALUES ('5700', ?, ?, ?)", (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
            conn.execute("UPDATE votes SET protocol_id = CASE id WHEN 'v1' THEN '5801' ELSE '5802' END")
            totals = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                      for table in ("agenda_items", "speeches", "contributions", "votes", "vote_members")}
        manifest = self.export()
        rows = manifest["coverage"]["wahlperioden"]
        self.assertEqual([row["wp"] for row in rows], ["9", "20", "unbekannt"])
        unknown = rows[-1]
        self.assertEqual((unknown["sittings"], unknown["date_from"], unknown["date_to"], unknown["agenda_items"], unknown["votes"]), (1, None, None, 1, 1))
        for table, total in totals.items():
            with self.subTest(table=table):
                self.assertEqual(sum(row[table] for row in rows), total)
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        self.assertRegex(codebook, r"(?m)^\| unbekannt \| 1 \| unbekannt \| unbekannt \| 1 \|")

    # Value: protects=a Wahlperiode with several sittings sums them across protocol numbers, with the earliest and latest date and empty dates ignored; fails_when=the min/max comparison flips, an empty date wins, or one sitting overwrites another; why_new=every existing coverage fixture has one sitting per WP; seam=none; no_claim=counts of the other tables
    def test_snapshot_coverage_merges_the_sittings_of_one_wahlperiode(self) -> None:
        now = "2024-06-01T00:00:00+00:00"
        with sqlite3.connect(self.db_path) as conn:
            for protocol_id, number, date in (("5701", "20/10", ""), ("5702", "20/99", "2024-03-01"), ("5703", "20/98", "2024-09-30")):
                conn.execute(
                    "INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, 'Weitere Sitzung', '{}', ?, ?)", (protocol_id, number, date, now, now))
            conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols", (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
        (row,) = [row for row in self.export()["coverage"]["wahlperioden"] if row["wp"] == "20"]
        self.assertEqual((row["wp"], row["sittings"], row["date_from"], row["date_to"]), ("20", 5, "2024-03-01", "2024-09-30"))

    # Value: protects=votes without a protocol, and their members, are counted under unbekannt instead of dropping out of the per-WP totals; fails_when=a coverage join becomes inner or a NULL protocol_id raises; why_new=the unknown-WP test only has votes whose protocol exists but has no number; seam=none; no_claim=agenda_items/speeches
    def test_snapshot_coverage_counts_a_vote_without_protocol_as_unbekannt(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE votes SET protocol_id = CASE id WHEN 'v1' THEN NULL ELSE '5801' END")
            totals = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("votes", "vote_members")}
        rows = {row["wp"]: row for row in self.export()["coverage"]["wahlperioden"]}
        self.assertEqual(list(rows), ["20", "unbekannt"])
        self.assertEqual((rows["unbekannt"]["votes"], rows["unbekannt"]["vote_members"], rows["unbekannt"]["sittings"]), (1, 1, 0))
        self.assertEqual((rows["unbekannt"]["date_from"], rows["unbekannt"]["date_to"]), (None, None))
        for table, total in totals.items():
            with self.subTest(table=table):
                self.assertEqual(sum(row[table] for row in rows.values()), total)

    # Value: protects=a pipe or line break inside an authored column definition stays inside its DATA.md table cell; fails_when=_md_cell stops escaping, splitting the row into extra columns or ending the table; why_new=no authored text holds a pipe or newline, so the escape assertion elsewhere is vacuous; seam=none; no_claim=table meanings
    def test_codebook_cell_text_cannot_break_the_table_row(self) -> None:
        inputs = data_export._read_codebook_inputs()
        dictionary = json.loads(inputs.dictionary)
        dictionary["tables"]["speeches"]["columns"]["text"]["meaning"] = "Volltext a | b\nzweite Zeile"
        with mock.patch.object(data_export, "_read_codebook_inputs", return_value=dataclasses.replace(inputs, dictionary=json.dumps(dictionary))):
            manifest = self.export()
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        (row,) = re.findall(r"(?m)^\| `text` \| Volltext .*$", re.search(r"(?ms)^### `speeches`\n(.*?)(?=^### )", codebook).group(1))
        self.assertIn("Volltext a \\| b<br>zweite Zeile", row)
        self.assertEqual(len(re.split(r"(?<!\\)\|", row.strip())) - 2, 9)

    # Value: protects=DATA.md's file table lists every file of the generation except itself, with the manifest's kind, rows, bytes and SHA-256; fails_when=a file kind drops out, rows or bytes shift a column, or a hash is not the file's; why_new=readers verify downloads from this table, and only the manifest was compared; seam=none; no_claim=wording
    def test_codebook_file_table_matches_the_manifest_files(self) -> None:
        manifest = self.export()
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        table = re.search(r"(?ms)^\| Datei \| Art .*?\n\| --- .*?\n(.*?)(?=\n\n)", codebook).group(1).split("\n")
        listed = [[cell.strip(" `") for cell in line.strip("| ").split(" | ")] for line in table]
        files = [file for file in manifest["files"] if file["kind"] != "codebook"]
        self.assertEqual(
            [[cells[0].split("](")[0].lstrip("["), *cells[1:]] for cells in listed],
            [[file["name"], file["kind"], str(file.get("rows", "\u2014")), str(file["bytes"]), file["sha256"]] for file in files],
        )
        self.assertEqual({file["kind"] for file in files}, {"sqlite", "table_csv", "recipe_csv", "guide", "license"})
        for file in files:
            self.assertEqual(data_manifest.hash_file(self.exports_dir / manifest["generation"] / file["name"]), file["sha256"])

    # Value: protects=every link in DATA.md, including those in the embedded methods and licence documents, resolves for a reader of the published generation; fails_when=an embedded doc gains a repo-relative link (e.g. research/...md) that is dead beside DATA.md; why_new=the embedded docs are authored for the repository, not the release folder; seam=none; no_claim=that the absolute URLs are reachable
    def test_codebook_links_resolve_inside_the_generation_or_are_absolute(self) -> None:
        manifest = self.export()
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()
        names = {file["name"] for file in manifest["files"]}
        targets = re.findall(r"\]\(([^)\s]+)\)", codebook)
        self.assertTrue(targets)
        # A link within DATA.md needs the heading whose GitHub anchor it names: lower case, spaces as hyphens, punctuation dropped.
        prose = re.sub(r"(?ms)^```.*?^```$", "", codebook)
        anchors = {"#" + "".join(char for char in heading.lower().replace(" ", "-") if char.isalnum() or char in "-_")
                   for heading in re.findall(r"(?m)^#+ (.+)$", prose)}
        relative = [target for target in targets
                    if not re.match(r"https?://|mailto:", target) and target not in names and target not in anchors]
        self.assertEqual(relative, [])

    # Value: protects=a datenstand.json that is valid JSON but not an object is treated like any other unusable manifest and re-exported; fails_when=_read_previous_manifest returns the list and _source_sha256 calls .get on it; why_new=only unparsable and missing manifests were covered; seam=none; no_claim=other damaged manifest shapes
    def test_a_previous_manifest_that_is_not_an_object_is_re_exported(self) -> None:
        self.export()
        (self.exports_dir / "datenstand.json").write_text("[1]\n", encoding="utf-8")
        manifest = self.export()
        self.assertEqual(json.loads((self.exports_dir / "datenstand.json").read_text(encoding="utf-8"))["generation"], manifest["generation"])
        self.assertTrue((self.exports_dir / manifest["generation"] / "DATA.md").is_file())

    # Value: protects=a broken authored input (unreadable, not UTF-8, bad JSON, wrong shape, licence doc without a "## " section) fails the export with a named RuntimeError and leaves the published generation untouched; fails_when=a raw OSError/UnicodeDecodeError/JSON error escapes or a half-written generation replaces the published one; why_new=only dictionary content errors were pinned, not file or shape errors; seam=none; no_claim=message wording beyond the cause
    def test_unreadable_or_malformed_authored_inputs_fail_by_name_and_preserve_publication(self) -> None:
        root = self.authored_copy()
        with mock.patch.object(data_manifest, "REPO_ROOT", root):
            self.export()
            before = {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}
            dictionary, methods, license_doc = (root / data_manifest.CODEBOOK_INPUT_FILES[field] for field in ("dictionary", "methods", "license"))
            originals = {path: path.read_bytes() for path in (dictionary, methods, license_doc)}
            cases = [
                ("missing licence file", license_doc, None, "codebook input .*LICENSE-DATA.md"),
                ("not UTF-8", methods, b"\xff\xfe\x00", "codebook input .*data-methods.md"),
                ("empty methods", methods, b"", "data-methods.md is empty"),
                ("whitespace-only methods", methods, b" \n\t\n", "data-methods.md is empty"),
                ("invalid JSON", dictionary, b"{", "data dictionary is not valid JSON"),
                ("no tables object", dictionary, b'{"licenses": {}}', 'needs "licenses" and "tables" objects'),
                ("no licenses object", dictionary, b'{"tables": {}}', 'needs "licenses" and "tables" objects'),
                ("licence doc without section", license_doc, b"# Titel\nnur Betreiberhinweise\n", 'has no "## " section'),
            ]
            for label, path, content, message in cases:
                with self.subTest(label=label):
                    try:
                        if content is None:
                            path.unlink()
                        else:
                            path.write_bytes(content)
                        # Before the store is copied: that copy and the CSVs take many minutes on the full store.
                        with mock.patch.object(data_export, "_run_export", side_effect=AssertionError("the store was copied first")), \
                                self.assertRaisesRegex(RuntimeError, message):
                            self.export()
                    finally:
                        path.write_bytes(originals[path])
                    self.assertEqual({p.relative_to(self.exports_dir): p.read_bytes() for p in self.exports_dir.rglob("*") if p.is_file()}, before)
                    self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])

    # Value: protects=DATA.md tells readers per table how to resolve retired person ids (alias list, persons, one or several person columns, none); fails_when=_codebook_alias_line swaps or drops a branch so a join guidance is wrong for a table; why_new=only canonical_id and the "entfällt" case were asserted; seam=none; no_claim=German wording beyond the key phrases
    def test_codebook_alias_guidance_is_specific_to_each_kind_of_table(self) -> None:
        manifest = self.export()
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text()

        def section(table):
            return re.search(rf"(?ms)^### `{table}`\n(.*?)(?=^##)", codebook).group(1)

        self.assertIn("diese Tabelle ist die Aliasliste", section("person_aliases"))
        self.assertIn("eine zurückgezogene Kennung bleibt hier als Zeile stehen", section("persons"))
        self.assertIn("`person_id`, `home_person_id` verweisen auf `persons.id`", section("person_records"))
        self.assertIn("`person_id` verweist auf `persons.id`", section("person_bindings"))
        self.assertIn("entfällt, keine Spalte verweist auf `persons.id`", section("speeches"))
        for table in ("person_aliases", "persons", "speeches"):
            self.assertNotIn("früher ausgestellte Kennungen vor generationsübergreifenden Joins", section(table))

    # Value: protects=a recipe whose SQL selects a column without an authored definition fails the export before publishing, so no undocumented CSV column ships; fails_when=the missing-definition check is removed or only checks declared columns; why_new=the fixture recipes are all fully defined; seam=none; no_claim=other recipe failure modes
    def test_recipe_column_without_definition_fails_and_preserves_publication(self) -> None:
        self.export()
        before = {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}
        undocumented = ({**data_recipes.RECIPES[0], "sql": "SELECT '1' AS mp_id, 2 AS zusatz_b, 3 AS zusatz_a;"},) + data_recipes.RECIPES[1:]
        with self.assertRaisesRegex(RuntimeError, "recipe r1-meiste-reden missing output definitions: zusatz_a, zusatz_b"):
            self.export(recipes=undocumented)
        self.assertEqual({path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()}, before)
        self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])

    # Value: protects=DATA.md defines no recipe column the CSV lacks; fails_when=a column leaves the SQL and its definition stays; seam=none
    def test_recipe_definition_without_a_column_fails(self) -> None:
        stale = ({**data_recipes.RECIPES[0], "columns": (*data_recipes.RECIPES[0]["columns"], {"name": "alt", "meaning": "Eine Spalte, die es nicht mehr gibt."})},) + data_recipes.RECIPES[1:]
        with self.assertRaisesRegex(RuntimeError, "recipe r1-meiste-reden defines columns its SQL does not select: alt"):
            self.export(recipes=stale)

    def test_r1_pools_the_consolidated_mp_like_the_profile_page(self) -> None:
        manifest = self.export()
        ada = next(mp for mp in self.mps if mp["name"] == "Ada Lovelace")
        r1 = next(r for r in manifest["recipes"] if r["id"] == "r1-meiste-reden")
        ada_row = next(row for row in r1["rows"] if row["display_name"].startswith("Ada"))
        self.assertEqual(ada_row["reden"], ada["speech_count"])

    def test_r3_counts_the_vote_only_person_who_never_gets_a_page(self) -> None:
        manifest = self.export()
        r3 = next(r for r in manifest["recipes"] if r["id"] == "r3-abweichler")
        names = {row["display_name"] for row in r3["rows"]}
        self.assertIn("Vera Stimme", names)
        vera_row = next(row for row in r3["rows"] if row["display_name"] == "Vera Stimme")
        # Vera has no aw:/dip:/xml: key in the lookup, so her identity_key
        # (profile:...) must not resolve to a page.
        self.assertNotIn(vera_row["mp_id"], self.lookup)

    def test_r2_groups_by_speech_time_fraktion_not_current_party(self) -> None:
        # switcher_mp's seeded Rede carries speeches.fraktion = 'SPD' even
        # though their mps.party_id is CDU/CSU today (D18/T8: a Fraktionswechsel
        # must not rewrite history). Without the switch, CDU/CSU would read 4
        # Reden and SPD 2; with it, both read 3.
        manifest = self.export()
        r2 = next(r for r in manifest["recipes"] if r["id"] == "r2-textanteil-fraktion")
        spd_row = next(row for row in r2["rows"] if row["fraktion"] == "SPD")
        cdu_row = next(row for row in r2["rows"] if row["fraktion"] == "CDU/CSU")
        self.assertEqual(spd_row["reden"], 3)
        self.assertEqual(cdu_row["reden"], 3)

    def _add_speech(self, conn, protocol_id: str, rede_id: str, *, fraktion: str | None = None, sprechrolle: str | None = None) -> None:
        now = pulse_store.utc_now()
        agenda_item_id = conn.execute("SELECT id FROM agenda_items WHERE protocol_id = ?", (protocol_id,)).fetchone()[0]
        conn.execute(
            "INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, char_count, text, fraktion,"
            " sprechrolle, created_at, updated_at) VALUES (?, ?, ?, ?, 90, ?, 50, 'Zusatz', ?, ?, ?, ?)",
            (stable_key("speech", protocol_id, rede_id), protocol_id, agenda_item_id, rede_id, self.ids["other_mp"],
             fraktion, sprechrolle, now, now),
        )

    def _r2_seat_shares(self) -> dict:
        manifest = self.export()
        r2 = next(r for r in manifest["recipes"] if r["id"] == "r2-textanteil-fraktion")
        return {(row["wahlperiode"], row["fraktion"]): row["sitzanteil_prozent"] for row in r2["rows"]}

    # Value: protects=R2's sitzanteil_prozent is the group's seats summed over the WP's sitting dates over
    #   the summed Bundestag size, with every seated group in the denominator, including fraktionslos
    #   without a Rede; fails_when=the denominator is only R2's own groups (57.1/42.9), the seats are read
    #   on one date, or a later Fraktion change rewrites the earlier sittings; why_new=C1 step 7 (D2);
    #   seam=export_distribution_data
    def test_r2_sitzanteil_is_the_mean_seat_share_over_the_sitting_dates(self) -> None:
        # Fixture: 2024-05-15 SPD 2 / CDU/CSU 2; 2024-05-22 SPD 2 / CDU/CSU 1 / fraktionslos 1.
        self.assertEqual(self._r2_seat_shares(), {(20, "SPD"): 50.0, (20, "CDU/CSU"): 37.5})
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                self._add_speech(conn, "5802", "R-fl", fraktion="fraktionslos")
        finally:
            conn.close()
        shares = self._r2_seat_shares()
        self.assertEqual(shares, {(20, "SPD"): 50.0, (20, "CDU/CSU"): 37.5, (20, "fraktionslos"): 12.5})
        self.assertAlmostEqual(sum(shares.values()), 100.0, places=6)

    # Value: protects=a sitting after the Stammdaten's Stand counts with the composition at the Stand
    #   (D6 (a), the open rows), and a sitting date with no seat count at all leaves the WP's column
    #   empty instead of averaging over the dates that have one; fails_when=open rows stop covering later
    #   dates, or an uncovered sitting date is skipped; why_new=C1 step 7; seam=export_distribution_data
    def test_r2_sitzanteil_carries_the_stand_forward_and_needs_every_sitting_date(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                now = pulse_store.utc_now()
                # After the fixture's Stand (2024-06-30): SPD 1 / CDU/CSU 2 / fraktionslos 1 since 2024-06-01.
                conn.execute("INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                             " VALUES ('5803', '20/102', '2024-07-03', 'Dritte Sitzung', '{}', ?, ?)", (now, now))
                conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)"
                             " VALUES ('ai-5803', '5803', 1, 'T1', 'TOP 1', ?, ?)", (now, now))
                self._add_speech(conn, "5803", "R-late", fraktion="fraktionslos")
                conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                             (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
        finally:
            conn.close()
        # (2+2+1)/12, (2+1+2)/12, (0+1+1)/12.
        self.assertEqual(self._r2_seat_shares(), {(20, "SPD"): 41.7, (20, "CDU/CSU"): 41.7, (20, "fraktionslos"): 16.7})
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                # A sitting before the first Mandat in the fixture's Stammdaten has no seat count.
                now = pulse_store.utc_now()
                conn.execute("INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                             " VALUES ('5701', '20/1', '2021-10-25', 'Vor dem Mandat', '{}', ?, ?)", (now, now))
                conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                             (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
        finally:
            conn.close()
        self.assertEqual(set(self._r2_seat_shares().values()), {None})

    # Value: protects=the Sprechrollen get no seat share while the groups beside them keep theirs;
    #   fails_when=a Sprechrolle label matches a seated group or the role rows take a share; why_new=C1
    #   step 7; seam=export_distribution_data
    def test_r2_sitzanteil_is_empty_for_a_sprechrolle(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                self._add_speech(conn, "5801", "R-reg", sprechrolle="bundesregierung")
        finally:
            conn.close()
        self.assertEqual(self._r2_seat_shares(), {(20, "SPD"): 50.0, (20, "CDU/CSU"): 37.5, (20, "Bundesregierung"): None})

    # Value: protects=R2's caveat names the Stammdaten's Stand and the carry-forward after it (D6), or says
    #   the column is empty without a file, the same on the Daten page as in the manifest/DATA.md;
    #   fails_when=one surface keeps the static text or the two dates differ; why_new=C1 step 7;
    #   seam=export_distribution_data + render_daten_recipes
    def test_r2_caveat_names_the_stammdaten_stand_on_both_surfaces(self) -> None:
        for loaded in (True, False):
            with self.subTest(loaded=loaded):
                if not loaded:
                    conn = pulse_store.connect(self.db_path)
                    try:
                        with conn:
                            for table in ("mdb_zugehoerigkeiten", "party_seats", "mdb_stammdaten_stand"):
                                conn.execute(f"DELETE FROM {table}")
                    finally:
                        conn.close()
                manifest = self.export()
                caveat = next(r for r in manifest["recipes"] if r["id"] == "r2-textanteil-fraktion")["caveat"]
                if loaded:
                    self.assertIn("MdB-Stammdaten, Stand 30.06.2024", caveat)
                    self.assertIn("gilt für spätere Sitzungstage die Zusammensetzung am Stand", caveat)
                else:
                    self.assertIn("sitzanteil_prozent ist leer: keine MdB-Stammdaten geladen", caveat)
                page = daten.recipes(manifest, mp_lookup=self.lookup, document_numbers=set(), bill_slugs=set())
                self.assertIn(b.pulse_html.esc(caveat), page)
                self.assertIn(caveat, "\n".join(data_export._codebook_recipes(manifest)))

    def r7(self, **overrides) -> list[dict]:
        return next(r for r in self.export(**overrides)["recipes"] if r["id"] == "r7-politikfelder-jahre")["rows"]

    def change_store(self, *statements: str) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            for statement in statements:
                conn.execute(statement)

    def add_sitting(self, number: str, day: str | None, *, fraktion: str = "SPD") -> None:
        """A sitting with one TOP, which has no tag row at all, and one Rede of 50 Zeichen on it."""
        protocol_id = "p-" + number.replace("/", "-")
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            now = pulse_store.utc_now()
            conn.execute("INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                         " VALUES (?, ?, ?, 'Zusatz', '{}', ?, ?)", (protocol_id, number, day, now, now))
            conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)"
                         " VALUES (?, ?, 1, 'T1', 'TOP 1', ?, ?)", ("ai-" + protocol_id, protocol_id, now, now))
            self._add_speech(conn, protocol_id, "R-" + protocol_id, fraktion=fraktion)
            conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                         (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))

    R7_SHARES = ("anteil_zeichen_prozent", "anteil_zeichen_geteilt_prozent", "anteil_reden_prozent", "plenum_zeichen_prozent",
                 "plenum_zeichen_geteilt_prozent")

    # Value: protects=r7's shares: a TOP with two Politikfelder counts fully in each and half in each in the split share, a
    #   TOP without one stands in "untagged" inside the denominator, and a Sprechrolle has rows of its own that count in the
    #   plenary; fails_when=a tag join multiplies a denominator, untagged Reden leave it, or a group without a Rede on a
    #   Politikfeld loses its 0 row; why_new=r7; seam=export; no_claim=the real store's figures
    def test_r7_shares_of_a_top_with_two_politikfelder_an_untagged_one_and_a_sprechrolle(self) -> None:
        # ai-5801 (Wirtschaft & Finanzen, Soziales): SPD 240, CDU/CSU 100 + 150. ai-5802 (untagged): SPD 90 + 70, CDU/CSU 60.
        # SPD 400 in all, the plenary 710.
        def shares(rows, fraktion):
            return {row["politikfeld"]: tuple(row[name] for name in self.R7_SHARES) for row in rows
                    if (row["wahlperiode"], row["jahr"], row["fraktion"]) == (20, 2024, fraktion)}

        rows = self.r7()
        self.assertEqual(shares(rows, "SPD"), {
            "Wirtschaft & Finanzen": (60.0, 30.0, 33.3, 69.0, 34.5), "Soziales": (60.0, 30.0, 33.3, 69.0, 34.5),
            "untagged": (40.0, 40.0, 66.7, 31.0, 31.0)})
        self.assertEqual([(row["fraktion"], row["politikfeld"], row["reden"], row["zeichen"]) for row in rows], [
            ("CDU/CSU", "Soziales", 2, 250), ("SPD", "Soziales", 1, 240),
            ("CDU/CSU", "Wirtschaft & Finanzen", 2, 250), ("SPD", "Wirtschaft & Finanzen", 1, 240),
            ("SPD", "untagged", 2, 160), ("CDU/CSU", "untagged", 1, 60)])
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            self._add_speech(conn, "5801", "R-reg", sprechrolle="bundesregierung")
        rows = self.r7()
        self.assertEqual(shares(rows, "Bundesregierung"), {
            "Wirtschaft & Finanzen": (100.0, 50.0, 100.0, 71.1, 35.5), "Soziales": (100.0, 50.0, 100.0, 71.1, 35.5),
            "untagged": (0.0, 0.0, 0.0, 28.9, 28.9)})
        [zero] = [row for row in rows if (row["fraktion"], row["politikfeld"]) == ("Bundesregierung", "untagged")]
        self.assertEqual((zero["reden"], zero["zeichen"], zero["reden_gruppe"]), (0, 0, 1))
        self.assertEqual(shares(rows, "SPD")["Soziales"][:3], (60.0, 30.0, 33.3))

    # Value: protects=the split shares are a partition: with one, two and three Politikfelder and a TOP without a tag row
    #   they add up to 100 % per group and for the plenary, and reden_gruppe is r2's count; fails_when=the integer split
    #   loses a remainder, a missing tag row drops its Reden, or r7 counts other Reden than r2; why_new=r7; seam=export
    def test_r7_split_shares_add_up_and_the_groups_are_r2s(self) -> None:
        self.add_sitting("20/102", "2024-06-05")
        self.add_sitting("20/103", "2024-06-06", fraktion="CDU/CSU")
        self.change_store(*(f"INSERT INTO agenda_item_politikfelder VALUES ('ai-p-20-103', '{name}', {rank}, 'sachgebiet')"
                            for rank, name in enumerate(("Bildung", "Digitales", "Verkehr"), 1)))
        manifest = self.export()
        rows = {r["id"]: r["rows"] for r in manifest["recipes"]}
        r7 = rows["r7-politikfelder-jahre"]
        for fraktion in ("SPD", "CDU/CSU"):
            for column in ("anteil_zeichen_geteilt_prozent", "plenum_zeichen_geteilt_prozent"):
                with self.subTest(fraktion=fraktion, column=column):
                    of_group = [row[column] for row in r7 if row["fraktion"] == fraktion]
                    self.assertEqual(len(of_group), 6)
                    self.assertAlmostEqual(sum(of_group), 100.0, delta=0.05 * len(of_group))
        # The SPD Rede in 20/102, whose TOP has no tag row: 160 + 50 of 450 Zeichen.
        [spd] = [row for row in r7 if (row["fraktion"], row["politikfeld"]) == ("SPD", "untagged")]
        self.assertEqual((spd["reden"], spd["zeichen"], spd["anteil_zeichen_prozent"]), (3, 210, 46.7))
        # A third of 50 of 360 Zeichen: 4.63 %.
        [cdu] = [row for row in r7 if (row["fraktion"], row["politikfeld"]) == ("CDU/CSU", "Verkehr")]
        self.assertEqual((cdu["anteil_zeichen_prozent"], cdu["anteil_zeichen_geteilt_prozent"]), (13.9, 4.6))
        self.assertEqual({row["fraktion"]: row["reden_gruppe"] for row in r7},
                         {row["fraktion"]: row["reden"] for row in rows["r2-textanteil-fraktion"]})

    # Value: protects=a year two Wahlperioden share gives a period each, newest first, and an undated sitting keeps its rows
    #   with an empty year; fails_when=2025 pools WP 20 with WP 21, or NULL never joins NULL and the rows vanish;
    #   why_new=r7; seam=export
    def test_r7_periods_are_the_years_within_a_wahlperiode(self) -> None:
        self.add_sitting("20/110", "2025-02-11")
        self.add_sitting("21/1", "2025-03-25")
        self.add_sitting("20/111", None)
        rows = self.r7()
        periods = list(dict.fromkeys((row["wahlperiode"], row["jahr"]) for row in rows))
        self.assertEqual(periods, [(21, 2025), (20, 2025), (20, 2024), (20, None)])
        for period in ((21, 2025), (20, 2025), (20, None)):
            with self.subTest(period=period):
                [row] = [row for row in rows if (row["wahlperiode"], row["jahr"], row["politikfeld"]) == (*period, "untagged")]
                self.assertEqual((row["reden"], row["zeichen"], row["reden_gruppe"], row["sitzungen"], row["anteil_zeichen_prozent"],
                                  row["plenum_zeichen_prozent"]), (1, 50, 1, 1, 100.0, 100.0))

    def recipe_rows(self, recipe: str) -> list[dict]:
        return next(r for r in self.export()["recipes"] if r["id"] == recipe)["rows"]

    # Value: protects=r12 explains r7: a TOP with two Politikfelder counts half in each, a TOP without one stands under
    #   untagged, and a cell's text is r7's; fails_when=the debates behind a share add up to another share, or other Reden
    #   count; why_new=recipe r12; seam=export; no_claim=the real store's figures
    def test_r12_splits_a_debate_as_r7_does(self) -> None:
        # ai-5801 (Wirtschaft & Finanzen, Soziales) holds 490 Zeichen. A second TOP of Soziales alone holds 50.
        self.add_sitting("20/102", "2024-06-05")
        self.change_store("INSERT INTO agenda_item_politikfelder VALUES ('ai-p-20-102', 'Soziales', 1, 'sachgebiet')")
        rows = self.recipe_rows("r12-politikfelder-debatten")
        found = [(row["politikfeld"], row["rang"], row["agenda_item_id"], row["reden"], row["anteil_am_politikfeld_prozent"], row["tops_im_zeitraum"]) for row in rows]
        self.assertEqual(found, [
            ("Soziales", 1, "ai-5801", 3, 83.1, 2), ("Soziales", 2, "ai-p-20-102", 1, 16.9, 2),  # 245 and 50 of 295
            ("Wirtschaft & Finanzen", 1, "ai-5801", 3, 100.0, 1), ("untagged", 1, "ai-5802", 3, 100.0, 1)])

    # Value: protects=five debates per Politikfeld and period, the earlier sitting first at a tie and 20/99 before 20/100;
    #   fails_when=a sixth appears, or the order hangs on the rows' order in the store; why_new=recipe r12; seam=export
    def test_r12_stops_at_five_and_orders_a_tie_by_sitting(self) -> None:
        for number in ("20/206", "20/205", "20/99", "20/204", "20/203", "20/207"):
            self.add_sitting(number, "2025-06-05")
        rows = [row for row in self.recipe_rows("r12-politikfelder-debatten") if row["jahr"] == 2025]
        self.assertEqual([(row["rang"], row["sitzung"]) for row in rows], [(1, "20/99"), (2, "20/203"), (3, "20/204"), (4, "20/205"), (5, "20/206")])
        self.assertEqual({row["tops_im_zeitraum"] for row in rows}, {6})

    # Value: protects=the order at a tie: the earlier day first although its number is higher, then the earlier place in the Sitzung;
    #   fails_when=datum or position leaves r12's order, and the place hangs on the number or the rows' order in the store;
    #   why_new=recipe r12, both survived when broken on purpose (2026-12-31); seam=export
    def test_r12_orders_a_tie_by_date_then_by_place_in_the_sitting(self) -> None:
        self.add_sitting("20/301", "2025-06-06")
        self.add_sitting("20/302", "2025-06-05")
        now = pulse_store.utc_now()
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            # Called up first, but stored later and under a key that sorts last.
            conn.execute("UPDATE agenda_items SET item_index = 2 WHERE id = 'ai-p-20-302'")
            conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)"
                         " VALUES ('ai-z', 'p-20-302', 1, 'T0', 'TOP 0', ?, ?)", (now, now))
            conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, char_count, text, created_at, updated_at)"
                         " SELECT 's-first', protocol_id, 'ai-z', 'R-first', 99, mp_id, char_count, 'x', ?, ? FROM speeches WHERE agenda_item_id = 'ai-p-20-302'", (now, now))
        rows = [row for row in self.recipe_rows("r12-politikfelder-debatten") if row["jahr"] == 2025]
        self.assertEqual([(row["rang"], row["sitzung"], row["position"]) for row in rows], [(1, "20/302", 1), (2, "20/302", 2), (3, "20/301", 1)])

    # Value: protects=r20 counts each MdB once per Zusammenschluss of a Wahlperiode, and each Rede held as MdB for the Zusammenschluss the
    #   Protokoll names, by the gender of the MdB-Stammdaten; fails_when=an MdB without a stated gender, a Rede in a Sprechrolle or by a
    #   guest counts in either share, a switch counts in one Zusammenschluss only, or fraktionslos gets a row; why_new=recipe r20; seam=export
    def test_r20_gives_the_share_of_women_in_mandate_and_reden(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            now = pulse_store.utc_now()
            for mdb_id, name, other in (("11002", "Karl Marx", "other_mp"), ("11003", "Petra Wechsel", "switcher_mp")):
                speaker = pulse_store.upsert_mp(conn, now=now, display_name=name, party_id=None, identity_key=f"xml:{mdb_id}",
                                                occurrence_id=f"fixture:xml:{mdb_id}", xml_redner_id=mdb_id)
                person_registry.merge(conn, [conn.execute("SELECT person_id FROM mps WHERE id = ?", (mp_id,)).fetchone()[0]
                                             for mp_id in (self.ids[other], speaker)])
            conn.execute("UPDATE speeches SET sprechrolle = 'bundesregierung' WHERE rede_id = 'R5'")
            # Karl Marx left the CDU/CSU and came back: two stretches, one MdB.
            conn.execute("INSERT INTO mdb_zugehoerigkeiten(mdb_id, name, wahlperiode, party_id, valid_from, valid_until)"
                         " SELECT mdb_id, name, wahlperiode, party_id, '2021-10-01', '2021-10-02' FROM mdb_zugehoerigkeiten WHERE mdb_id = '11002'")
        def rows() -> list[tuple]:
            return [tuple(row.values()) for row in self.recipe_rows("r20-frauenanteil")]
        # Petra Wechsel spoke for the SPD and is in both; Otto Austritt (divers) was in the CDU/CSU first.
        self.assertEqual(rows(), [(20, "CDU/CSU", 3, 1, 33.3, 3, 0, 0.0), (20, "SPD", 2, 2, 100.0, 2, 2, 100.0)])
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE mdb_angaben SET gender = NULL WHERE mdb_id IN ('11002', '11003')")
        self.assertEqual(rows(), [(20, "CDU/CSU", 1, 0, 0.0, 0, 0, None), (20, "SPD", 1, 1, 100.0, 1, 1, 100.0)])

    # Value: protects=a period whose Reden under a Politikfeld hold no character has no share to explain; fails_when=r12 gives such
    #   debates a NULL percent, which stops the page; why_new=recipe r12; seam=export
    def test_r12_leaves_out_a_period_without_text(self) -> None:
        self.add_sitting("20/301", "2025-06-06")
        self.change_store("UPDATE speeches SET char_count = 0 WHERE agenda_item_id = 'ai-p-20-301'")
        self.assertEqual({row["jahr"] for row in self.recipe_rows("r12-politikfelder-debatten")}, {2024})

    # Value: protects=the two halves of an election year are two periods, as in r7; fails_when=r12 ranks or totals a calendar
    #   year across Wahlperioden; why_new=recipe r12, both survived when broken on purpose (2026-12-31); seam=export
    def test_r12_keeps_the_two_wahlperioden_of_a_year_apart(self) -> None:
        self.add_sitting("20/210", "2025-02-11")
        self.add_sitting("21/1", "2025-03-25")
        rows = [(row["wahlperiode"], row["sitzung"], row["rang"], row["anteil_am_politikfeld_prozent"], row["tops_im_zeitraum"])
                for row in self.recipe_rows("r12-politikfelder-debatten") if row["jahr"] == 2025]
        self.assertEqual(rows, [(21, "21/1", 1, 100.0, 1), (20, "20/210", 1, 100.0, 1)])

    # Value: protects=an interrupted and resumed TOP is one debate (derive.resumed_parts): ranked and counted once, under its first
    #   section's name, while each section keeps its own Politikfelder, and the key is that of the first section whose Reden count here;
    #   fails_when=its sections stand in the list as several debates and push another out, or the key names a section without the
    #   counted Reden (21/94 TOP 3 led to a card with 0 of its 18); why_new=recipe r12 (reviews, 2026-12-30 and 31); seam=export
    def test_r12_counts_a_resumed_top_once(self) -> None:
        blocks = [("T2", "Aussprache"), ("T2", None), ("T9", "Anderes"), ("T2", "Aussprache (Fortsetzung der Aussprache)"), ("T2", "Neues Thema"),
                  ("T2", ""), ("T2", "Aussprache"), (None, "Ohne Bezeichnung"), (None, "Ohne Bezeichnung"), ("T7", None), ("T7", None)]
        parts = derive.resumed_parts(blocks)
        self.assertEqual(parts, [[0, 1, 3, 6], [2], [4, 5], [7], [8], [9, 10]])
        now = pulse_store.utc_now()
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                         " VALUES ('px', '21/4', '2025-05-14', 'Zusatz', '{}', ?, ?)", (now, now))
            conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                         (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
            mp = conn.execute("SELECT mp_id FROM speeches WHERE mp_id IS NOT NULL").fetchone()[0]
            for index, (label, heading) in enumerate(blocks):
                conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)"
                             " VALUES (?, 'px', ?, ?, ?, ?, ?)", (f"x{index}", index + 1, label, heading, now, now))
                if index == 4:  # "Neues Thema" is called up and debated only after an interruption.
                    continue
                # Of different lengths, so that every place in the list is settled.
                conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, char_count, text, created_at, updated_at)"
                             " VALUES (?, 'px', ?, ?, 1, ?, ?, 'x', ?, ?)", (f"sx{index}", f"x{index}", f"Rx{index}", mp, 100 + index, now, now))
            # The second section of the first TOP alone has a Politikfeld.
            conn.execute("INSERT INTO agenda_item_politikfelder VALUES ('x1', 'Verkehr', 1, 'sachgebiet')")
        rows = [row for row in self.recipe_rows("r12-politikfelder-debatten") if row["sitzung"] == "21/4"]
        [verkehr] = [row for row in rows if row["politikfeld"] == "Verkehr"]
        self.assertEqual((verkehr["agenda_item_id"], verkehr["position"], verkehr["ueberschrift"], verkehr["reden"]), ("x1", 2, "Aussprache", 1))
        untagged = [(row["agenda_item_id"], row["ueberschrift"], row["reden"]) for row in rows if row["politikfeld"] == "untagged"]
        self.assertEqual(untagged, [("x0", "Aussprache", 3), ("x9", None, 2), ("x8", "Ohne Bezeichnung", 1), ("x7", "Ohne Bezeichnung", 1), ("x5", "Neues Thema", 1)])
        self.assertEqual({row["tops_im_zeitraum"] for row in rows if row["politikfeld"] == "untagged"}, {6})

    # Value: protects=the number of missing Reden a page prints: only kind = 'rede', a whole period is 0, a count DIP cannot
    #   settle is marked or empty; fails_when=an unknown count reads as 0 or as exact; why_new=recipe r13; seam=export
    def test_r13_counts_the_missing_reden_and_never_calls_an_open_count_exact(self) -> None:
        for number, day in (("20/110", "2025-02-11"), ("20/111", "2025-02-12"), ("21/1", "2025-03-25")):
            self.add_sitting(number, day)
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            now = pulse_store.utc_now()
            for index, (protocol, kind) in enumerate((("p-20-110", "rede"), ("p-20-110", "rede"), ("p-20-110", "zu_protokoll"))):
                conn.execute("INSERT INTO unprinted_contributions(id, protocol_id, dip_activity_id, kind, speaker, created_at, updated_at)"
                             " VALUES (?, ?, ?, ?, 'N.', ?, ?)", (f"u{index}", protocol, f"a{index}", kind, now, now))

        def rows() -> dict[tuple[int, int], tuple]:
            return {(row["wahlperiode"], row["jahr"]): (row["sitzungen"], row["sitzungen_abgebrochen"], row["reden_fehlend"], row["mindestens"])
                    for row in self.recipe_rows("r13-fehlende-reden")}

        cut = "UPDATE protocols SET xml_cut = 1, xml_cut_unplaced_reden = {} WHERE id = '{}'"
        self.change_store(cut.format(0, "p-20-110"))
        self.assertEqual(rows(), {(21, 2025): (1, 0, 0, 0), (20, 2025): (2, 1, 2, 0), (20, 2024): (2, 0, 0, 0)})
        self.change_store(cut.format(3, "p-20-110"))
        self.assertEqual(rows()[20, 2025], (2, 1, 2, 1))
        self.change_store(cut.format(0, "p-20-110"), cut.format("NULL", "p-20-111"), cut.format("NULL", "p-21-1"))
        self.assertEqual(rows()[20, 2025], (2, 2, 2, 1))
        self.assertEqual(rows()[21, 2025], (1, 1, None, 1))

    def r7_marks(self, wahlperiode: int, jahr: int, **overrides) -> tuple:
        [mark] = {(row["duenn"], row["zurueckgehalten_prozent"], row["sitzungen_abgebrochen"], row["sitzungen_ausgeschlossen"], row["sitzungen"])
                  for row in self.r7(**overrides) if (row["wahlperiode"], row["jahr"]) == (wahlperiode, jahr)}
        return mark

    # Value (N9, ADR 0006): protects=a period with a cut or an excluded sitting is marked thin and its columns say why, and
    #   an exclusion without a usable date marks every year of its Wahlperiode rather than none; fails_when=a gap leaves its
    #   period unmarked, or marks another year; why_new=no analysis applied the mark before; seam=export
    def test_r7_marks_a_period_with_a_cut_or_an_excluded_sitting(self) -> None:
        self.add_sitting("20/110", "2025-02-11")
        self.assertEqual(self.r7_marks(20, 2024), (0, 0.0, 0, 0, 2))
        for day, marked in (("2024-06-05", (2024,)), ("2023-06-05", ()), (None, (2024, 2025)), ("", (2024, 2025)),
                            ("13.03.2014", (2024, 2025))):
            for year, sittings in ((2024, 2), (2025, 1)):
                with self.subTest(date=day, year=year):
                    thin = int(year in marked)
                    self.assertEqual(self.r7_marks(20, year, excluded_sittings=[self.excluded("20/102", day)]), (thin, 0.0, 0, thin, sittings))
        self.assertEqual(self.r7_marks(20, 2024, excluded_sittings=[self.excluded("19/102", None)]), (0, 0.0, 0, 0, 2))
        self.change_store("UPDATE protocols SET xml_cut = 1 WHERE id = '5802'")
        self.assertEqual(self.r7_marks(20, 2024), (1, 0.0, 1, 0, 2))
        self.assertEqual(self.r7_marks(20, 2025), (0, 0.0, 0, 0, 1))

    # Value (N9): protects=the 98 % minimum itself: 2 % withheld is complete, anything above is thin, compared before
    #   rounding; fails_when=the comparison is >=, reads the rounded share, or the share's denominator leaves out the
    #   withheld words; why_new=N9 had no analysis; seam=export
    def test_r7_marks_a_period_above_two_percent_withheld_words(self) -> None:
        import test_withholding as tw
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            pulse_store.persist_report(conn, tw.report(dip.parse_protocol_xml(
                tw.sitting(tw.rede("R1"), tw.rede("R2", "Zwei", tw.REFUSED)), reviewed=[])))
        # Three words are withheld (R2's own); R1 is the only stored Rede: 3 of 150, then 3 of 149, then 30 of 1,499.
        for stored, withheld, mark in ((147, 3, (0, 2.0, 0, 0, 1)), (146, 3, (1, 2.01, 0, 0, 1)), (1469, 30, (1, 2.0, 0, 0, 1))):
            with self.subTest(stored=stored):
                self.change_store(f"UPDATE speeches SET text = '{'wort ' * stored}' WHERE protocol_id = '18/7'",
                                  f"UPDATE withheld_units SET word_count = {withheld}")
                self.assertEqual(self.r7_marks(18, 2015), mark)

    # Value (Fraktion stopgap, plan 2.7): protects=no Daten recipe blends Wahlperioden while
    # parties stay keyed by name; fails_when=a recipe row lacks its Wahlperiode, or r2 pools
    # an SPD of WP 18 with the SPD of WP 20 in one share; seam=export_distribution_data.
    def test_every_recipe_row_names_its_wahlperiode_and_r2_shares_are_per_wahlperiode(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                now = pulse_store.utc_now()
                conn.execute("INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                             " VALUES ('1805', '18/5', '2013-12-18', 'Alt', '{}', ?, ?)", (now, now))
                conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)"
                             " VALUES ('ai-1805', '1805', 1, 'T1', 'TOP 1', ?, ?)", (now, now))
                mp_id = conn.execute("SELECT mp_id FROM speeches WHERE fraktion = 'SPD' LIMIT 1").fetchone()[0]
                conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, char_count,"
                             " text, fraktion, created_at, updated_at) VALUES ('s-1805', '1805', 'ai-1805', 'R1805', 1, ?,"
                             " 500, 'Alt', 'SPD', ?, ?)", (mp_id, now, now))
                conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                             (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
        finally:
            conn.close()
        manifest = self.export()
        self.assertEqual(manifest["export_format"], data_manifest.EXPORT_FORMAT)
        for recipe in manifest["recipes"]:
            with self.subTest(recipe=recipe["id"]):
                self.assertIn("wahlperiode", recipe["columns"])
                self.assertTrue(all(isinstance(row["wahlperiode"], int) for row in recipe["rows"]), recipe["rows"])
        r2 = next(r for r in manifest["recipes"] if r["id"] == "r2-textanteil-fraktion")
        self.assertIn("Textanteil (`textanteil_prozent`", (data_manifest.REPO_ROOT / "docs/data-methods.md").read_text(encoding="utf-8"))
        spd = {row["wahlperiode"]: row for row in r2["rows"] if row["fraktion"] == "SPD"}
        self.assertEqual((spd[18]["reden"], spd[18]["textanteil_prozent"]), (1, 100.0))
        self.assertEqual(spd[20]["reden"], 3)
        # The fixture's Stammdaten cover WP 20 only: the WP 18 share is empty, WP 20's is its own.
        self.assertEqual((spd[18]["sitzanteil_prozent"], spd[20]["sitzanteil_prozent"]), (None, 50.0))

    # Value (rule 5, 6c): protects=a Rede the parser split out of the <rede> it was printed
    # in is counted in the manifest like a synthetic id; fails_when=the split id goes uncounted
    # or is taken for a synthetic one; seam=export_distribution_data.
    def test_a_split_rede_id_is_counted_in_the_manifest(self) -> None:
        before = self.export(force=True)["coverage"]
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                now = pulse_store.utc_now()
                row = conn.execute("SELECT protocol_id, agenda_item_id, mp_id FROM speeches LIMIT 1").fetchone()
                conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, char_count,"
                             " text, fraktion, created_at, updated_at) VALUES ('s-split', ?, ?, 'ID1801002600:2', 99, ?,"
                             " 500, 'Geteilt', 'SPD', ?, ?)", (*row, now, now))
        finally:
            conn.close()
        after = self.export(force=True)["coverage"]
        self.assertEqual(after["split_rede_ids"], before["split_rede_ids"] + 1)
        self.assertEqual(after["synthetic_rede_ids"], before["synthetic_rede_ids"])

    # Value (cut-protocols step 8): protects=the cut Protokoll files travel store -> manifest (coverage.cut_protocols)
    #   -> DATA.md tables -> Daten line, generated from the store, so no figure is typed into DATA.md;
    #   fails_when=a release names a stale count of cut files or none; why_new=step 8; seam=export
    def test_cut_protocol_files_reach_the_manifest_the_codebook_and_the_daten_page(self) -> None:
        import test_cut_protocols as tc
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tc.cut_report(), None)
        finally:
            conn.close()
        manifest = self.export()
        self.assertEqual(manifest["export_format"], data_manifest.EXPORT_FORMAT)
        cut = manifest["coverage"]["cut_protocols"]
        self.assertEqual(cut["by_wahlperiode"], [{"wp": "20", "sittings": 1, "unindexed": 0, "reden": 1, "zu_protokoll": 1,
                                                  "unplaced_reden": 0}])
        self.assertEqual([{key: row[key] for key in ("document_number", "announced", "last_rede_id", "reden", "zu_protokoll",
                                                      "unplaced_reden", "sitting_end_corrected")} for row in cut["by_sitting"]],
                         [{"document_number": "20/999", "announced": "2026-10-13", "last_rede_id": "R3", "reden": 1,
                           "zu_protokoll": 1, "unplaced_reden": 0, "sitting_end_corrected": None}])
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text(encoding="utf-8")
        self.assertIn("### Abgebrochene Protokolldateien", codebook)
        self.assertIn("| 20 | 1 | 1 | 1 |", codebook)
        self.assertIn("| 20/999 |", codebook)
        self.assertIn("| R3 | 1 | 1 | 2026-10-13 | – |", codebook)
        html = daten.coverage_facts(manifest)
        self.assertIn("1 Protokolldatei endet vorzeitig (laut DIP 1 Rede und 1 zu Protokoll gegebene Rede nicht gedruckt; "
                      "nicht mitgezählt, Liste in unprinted_contributions)", html)
        empty = self.export(force=True)
        self.assertNotIn("vorzeitig", daten.coverage_facts({**empty, "coverage": {**empty["coverage"], "cut_protocols": {
            "by_wahlperiode": [], "by_sitting": []}}}))

    # Value (download for newcomers, PR 2): protects=a reader who compares Fraktionen sees how many of each one's Reden
    #   the cut files leave out, in the manifest, DATA.md and the caveat of every recipe that counts Reden, the same
    #   text on the Daten page; fails_when=counts across Fraktionen are published without the size of the gap, or a
    #   Rede given in an office counts for a Fraktion; seam=export
    def test_the_reden_missing_after_a_cut_are_counted_per_zusammenschluss(self) -> None:
        import test_cut_protocols as tc
        extra = [{**tc.CUT["entries"][0], "dip_activity_id": f"y{index}", "dip_person_id": None, "speaker": speaker}
                 for index, speaker in enumerate(("Fritz Fern, MdB, SPD", "Gerda Groß, Bundesmin., Bundesministerium der Finanzen"))]
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tc.cut_report({**tc.CUT, "entries": [*tc.CUT["entries"], *extra]}), None)
        finally:
            conn.close()
        manifest = self.export()
        rows = {(row["wp"], row["zusammenschluss"]): (row["reden_stored"], row["reden_missing"])
                for row in manifest["coverage"]["cut_protocols"]["by_zusammenschluss"]}
        self.assertEqual({key[1]: missing for key, (_stored, missing) in rows.items() if missing},
                         {"Gruppe Die Linke": 1, "SPD": 1, None: 1})
        # r2 counts the same Reden with its own SQL.
        stored = {row["fraktion"]: row["reden"] for recipe in manifest["recipes"] if recipe["id"] == "r2-textanteil-fraktion"
                  for row in recipe["rows"]}
        self.assertEqual(rows["20", "SPD"], (stored["SPD"], 1))
        self.assertEqual({row["missing_percent"] for row in manifest["coverage"]["cut_protocols"]["by_zusammenschluss"]
                          if row["zusammenschluss"] == "SPD"}, {round(100 / (stored["SPD"] + 1), 1)})
        # One Rede of the fixture has no speaker record, so r2 leaves it out; it is a Rede all the same.
        self.assertEqual((sum(row[0] for row in rows.values()), sum(stored.values())), (10, 9))
        total = 10 + 3
        sentence = f"laut DIP 3 von {total} (" + f"{300 / total:.1f}".replace(".", ",") + " %) in der 20. Wahlperiode"
        caveats = {recipe["id"]: recipe["caveat"] or "" for recipe in manifest["recipes"]}
        self.assertEqual({key for key, caveat in caveats.items() if sentence in caveat},
                         {"r1-meiste-reden", "r2-textanteil-fraktion", "r5-vorgaenge-meiste-reden", "r16-begriffe-woerter", "r19-sitzungswochen", "r20-frauenanteil"})
        self.assertEqual(daten.recipes(manifest, mp_lookup={}, document_numbers=set(), bill_slugs=set()).count(sentence), 6)
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text(encoding="utf-8")
        self.assertIn(f"| 20 | SPD | {stored['SPD']} | 1 |", codebook)
        self.assertIn(f"| 20 | alle Reden | 10 | 3 |", codebook)

    # Value: protects=a missing Rede counts for the group its speaker belonged to on the day of the sitting, as a stored one does;
    #   fails_when=DIP prints a later Fraktion beside the name and the Rede counts for that one; seam=export
    def test_a_missing_rede_counts_for_the_group_of_its_day(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            # Ada Lovelace changes from the SPD to the CDU/CSU on the day of the second sitting; DIP prints the other group each time.
            conn.execute("UPDATE mdb_zugehoerigkeiten SET valid_until = '2024-05-22' WHERE mdb_id = '11001'")
            conn.execute("INSERT INTO mdb_zugehoerigkeiten(mdb_id, name, wahlperiode, party_id, valid_from, valid_until) "
                         "SELECT '11001', 'Ada Lovelace', 20, id, '2024-05-22', NULL FROM parties WHERE name = 'CDU/CSU'")
            conn.execute("UPDATE protocols SET xml_cut = 1, xml_cut_unplaced_reden = 0")
            conn.executemany(
                "INSERT INTO unprinted_contributions(id, protocol_id, dip_activity_id, kind, mp_id, speaker, created_at, updated_at) "
                "VALUES (?, ?, ?, 'rede', ?, ?, '', '')",
                [("u1", "5801", "a1", self.ids["speaker_mp"], "Ada Lovelace, MdB, CDU/CSU"),
                 ("u2", "5801", "a2", self.ids["speaker_mp"], "Ada Lovelace, MdB, CDU/CSU"),
                 ("u3", "5802", "a3", self.ids["speaker_mp"], "Ada Lovelace, MdB, SPD")])
        groups = self.export()["coverage"]["cut_protocols"]["by_zusammenschluss"]
        self.assertEqual({row["zusammenschluss"]: row["reden_missing"] for row in groups if row["reden_missing"]},
                         {"SPD": 2, "CDU/CSU": 1})

    # Value: protects=an unknown gap is not printed as a size; fails_when=a sitting DIP has not indexed yields "0 von N"
    #   in a caveat, or a floor reads as the exact count; seam=recipe_caveat
    def test_the_caveat_says_when_the_size_of_the_gap_is_a_floor_or_unknown(self) -> None:
        recipe = {"caveat": None, "cut_caveat": True}
        group = [{"wp": "21", "zusammenschluss": "SPD", "reden_stored": 90, "reden_missing": 10}]
        cell = {"wp": "21", "sittings": 2, "unindexed": 0, "reden": 10, "zu_protokoll": 0, "unplaced_reden": 0}

        def caveat(**changes):
            missing = changes.get("reden", 10)
            return data_recipes.recipe_caveat(recipe, None, {"by_wahlperiode": [{**cell, **changes}], "by_sitting": [],
                                                  "by_zusammenschluss": [{**group[0], "reden_missing": missing}]})
        self.assertIn("laut DIP 10 von 100 (10,0 %) in der 21. Wahlperiode", caveat())
        self.assertIn("laut DIP mindestens 10 in der 21. Wahlperiode", caveat(unplaced_reden=1))
        self.assertIn("laut DIP mindestens 10 in der 21. Wahlperiode", caveat(unindexed=1))
        self.assertIn("wie viele in der 21. Wahlperiode, hat DIP noch nicht erfasst", caveat(unindexed=2, reden=0))
        self.assertIsNone(data_recipes.recipe_caveat(recipe, None, {"by_wahlperiode": [], "by_sitting": [], "by_zusammenschluss": []}))
        # DATA.md has the table per Fraktion for exact counts only, so no text promises it for the others.
        for changes in ({}, {"unplaced_reden": 1}, {"unindexed": 2, "reden": 0}):
            self.assertIn("steht für jede Wahlperiode, deren Zahl feststeht, in DATA.md", caveat(**changes))
        self.assertEqual(data_export._codebook_cut_groups({"by_wahlperiode": [{**cell, "unplaced_reden": 1}], "by_zusammenschluss": group}), [])
        for language, condition in (("de", "Wo die Zahl feststeht, zeigt `DATA.md`"), ("en", "Where the number is exact, `DATA.md` shows")):
            self.assertIn(condition, (data_manifest.REPO_ROOT / f"docs/start-guide.{language}.md").read_text(encoding="utf-8"))

    # Value (code review of steps 7 to 10, findings 1 and 2): protects=a cut sitting DIP has not indexed exports as
    #   "offen", not as 0, and one whose count is a floor as "mindestens", in the manifest, DATA.md and the Daten line,
    #   as the dossier and the Puls week say it; fails_when=the release reviewer reads 0 for a count nobody knows;
    #   seam=export
    def test_an_unindexed_cut_sitting_has_no_count_and_a_floor_says_mindestens(self) -> None:
        import test_cut_protocols as tc
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tc.cut_report({**tc.CUT, "unplaced_reden": None, "entries": []}), None)
        finally:
            conn.close()
        manifest = self.export()
        cut = manifest["coverage"]["cut_protocols"]
        self.assertEqual(cut["by_wahlperiode"], [{"wp": "20", "sittings": 1, "unindexed": 1, "reden": 0, "zu_protokoll": 0,
                                                  "unplaced_reden": 0}])
        self.assertEqual({key: cut["by_sitting"][0][key] for key in ("reden", "zu_protokoll", "unplaced_reden")},
                         {"reden": None, "zu_protokoll": None, "unplaced_reden": None})
        self.assertEqual({(row["reden_missing"], row["missing_percent"]) for row in cut["by_zusammenschluss"]}, {(None, None)})
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text(encoding="utf-8")
        self.assertIn("| 20 | 1 (1 von DIP noch nicht erfasst) | offen | offen |", codebook)
        self.assertIn("| R3 | offen | offen | 2026-10-13 | – |", codebook)
        self.assertIn("1 Protokolldatei endet vorzeitig (was fehlt, hat DIP noch nicht erfasst; nicht mitgezählt",
                      daten.coverage_facts(manifest))
        # Beside an indexed sitting, an unindexed one turns the sums into floors.
        self.assertIn("| 20 | 2 (1 von DIP noch nicht erfasst) | mindestens 3 | mindestens 4 |", data_export._codebook_cut({"cut_protocols": {
            "by_wahlperiode": [{"wp": "20", "sittings": 2, "unindexed": 1, "reden": 3, "zu_protokoll": 4, "unplaced_reden": 0}],
            "by_sitting": cut["by_sitting"]}}))
        self.assertIn("(laut DIP mindestens 3 Reden und mindestens 4 zu Protokoll gegebene Reden nicht gedruckt, 1 Sitzung "
                      "von DIP noch nicht erfasst;", daten.coverage_facts({**manifest, "coverage": {
                          **manifest["coverage"], "cut_protocols": {"by_wahlperiode": [], "by_sitting": [
                              *cut["by_sitting"], {**cut["by_sitting"][0], "reden": 3, "zu_protokoll": 4,
                                                   "unplaced_reden": 0}]}}}))
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.persist_report(conn, tc.cut_report({**tc.CUT, "unplaced_reden": 2}), None)
        finally:
            conn.close()
        manifest = self.export(force=True)
        cut = manifest["coverage"]["cut_protocols"]
        self.assertEqual(cut["by_wahlperiode"], [{"wp": "20", "sittings": 1, "unindexed": 0, "reden": 1, "zu_protokoll": 1,
                                                  "unplaced_reden": 2}])
        codebook = (self.exports_dir / manifest["generation"] / "DATA.md").read_text(encoding="utf-8")
        self.assertIn("| 20 | 1 | mindestens 1 | 1 |", codebook)
        # A floor is a number without a share.
        self.assertEqual({(row["zusammenschluss"], row["reden_missing"]) for row in cut["by_zusammenschluss"] if row["reden_missing"]},
                         {("Gruppe Die Linke", 1)})
        self.assertEqual({row["missing_percent"] for row in cut["by_zusammenschluss"]}, {None})
        self.assertIn("| R3 | mindestens 1 | 1 | 2026-10-13 | – |", codebook)
        self.assertIn("(laut DIP mindestens 1 Rede und 1 zu Protokoll gegebene Rede nicht gedruckt;",
                      daten.coverage_facts(manifest))

    # Value (D2): protects=a sitting kept out by the reviewed exclusion list is a visible,
    # counted coverage gap on the Daten page; fails_when=the export forgets it or the page
    # does not name it; seam=export_distribution_data + daten.coverage_facts.
    def test_an_excluded_sitting_is_counted_as_not_covered(self) -> None:
        manifest = self.export(excluded_sittings=[{"document_number": "18/84", "reason": "source_defect", "reason_detail": "Die Datei enthält eine andere Sitzung."}])
        self.assertEqual(manifest["coverage"]["excluded"], [{"document_number": "18/84", "date": None, "reason": "source_defect", "reason_detail": "Die Datei enthält eine andere Sitzung."}])
        self.assertNotIn("source_rejected", manifest["coverage"])
        html = daten.coverage_facts(manifest)
        # Gate step 4: the page says why the sitting is missing, not just that it is.
        self.assertIn("<dt>Ausgeschlossen</dt><dd>18/84 (Fehler der Quelle, der die ganze Sitzung betrifft: "
                      "Die Datei enthält eine andere Sitzung.)</dd>", html)
        self.assertNotIn("<dt>Ausgeschlossen<", daten.coverage_facts(self.export(excluded_sittings=[])))

    # Value (A3): protects=the Daten page states the v1 scope beside the measured
    # range, so a reader can tell a gap inside the scope from history outside it;
    # fails_when=the line is dropped or names another first Wahlperiode;
    # seam=daten.coverage_facts.
    def test_datenstand_states_the_v1_scope(self) -> None:
        html = daten.coverage_facts(self.export(force=True))
        self.assertIn(f"ab der {b.V1_FIRST_WAHLPERIODE}. Wahlperiode", html)
        self.assertNotIn("bis auf die ausgeschlossenen", html)

    # Value (A3): protects=the scope line stays true when sittings are excluded,
    # by pointing at the exclusion list that renders below it; fails_when=the line
    # claims every sitting or the pointer shows with nothing excluded;
    # seam=daten.coverage_facts.
    def test_datenstand_scope_line_names_the_exclusions(self) -> None:
        html = daten.coverage_facts(self.export(excluded_sittings=[{"document_number": "18/84", "reason": "source_defect", "reason_detail": "Die Datei enthält eine andere Sitzung."}]))
        scope = html.index("XML-Protokoll führt, bis auf die ausgeschlossenen Sitzungen.")
        self.assertGreater(html.index("<dt>Ausgeschlossen</dt>"), scope)

    def test_recipe_sql_error_fails_the_export_naming_the_recipe(self) -> None:
        broken = tuple(
            {**recipe, "sql": "SELECT * FROM speeches_does_not_exist LIMIT 5;"}
            if recipe["id"] == "r2-textanteil-fraktion"
            else recipe
            for recipe in data_recipes.RECIPES
        )
        with self.assertRaises(RuntimeError) as ctx:
            self.export(recipes=broken)
        self.assertIn("r2-textanteil-fraktion", str(ctx.exception))

    # Value: protects=the release says of its own rows how completely each source was fetched; fails_when=the states come from anything but the store it copies, so a page and a release of one store differ; why_new=page building handed them in; seam=export_distribution_data
    def test_the_states_of_the_sources_come_from_the_store(self) -> None:
        self.assertEqual(self.export()["coverage"]["bausteine"],
                         {"votes": "erfasst", "aw-profiles": "erfasst", "mp-roster": "erfasst"})
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE protocol_acquisition SET state = 'partial', gap = 'source_unavailable' "
                         "WHERE component = 'votes' AND protocol_id = '5802'")
        self.assertEqual(self.export()["coverage"]["bausteine"]["votes"], "teilweise erfasst")

    def test_recipe_on_empty_votes_table_yields_empty_reason_not_a_failure(self) -> None:
        # A separate, narrower store: dossiers exist (so R1/R2/R5 have rows)
        # but no roll-call vote was ever recorded, the way a build without
        # --enrich votes looks.
        no_votes_db = self.tmp / "no-votes.sqlite"
        conn = pulse_store.connect(no_votes_db)
        pulse_store.initialize(conn)
        now = pulse_store.utc_now()
        with conn:
            party_id = pulse_store.upsert_party(conn, "SPD", now)
            mp_id = pulse_store.upsert_mp(
                conn, now=now, display_name="Ada Lovelace", party_id=party_id,
                identity_key="dip:ada",
                occurrence_id="fixture:dip:ada", dip_person_id="ada", is_mdb=True,
            )
            conn.execute(
                """INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)
                   VALUES ('5900', '20/200', '2024-06-01', 't', '{}', ?, ?)""",
                (now, now),
            )
            conn.execute(
                """INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)
                   VALUES ('ai-5900', '5900', 1, 'T1', 'TOP', ?, ?)""",
                (now, now),
            )
            ai = conn.execute("SELECT id FROM agenda_items").fetchone()["id"]
            conn.execute(
                """INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, page,
                   paragraph_count, char_count, text, snippet, created_at, updated_at)
                   VALUES ('speech-5900', '5900', ?, 'R1', 1, ?, 1, 1, 50, 'x', 'x', ?, ?)""",
                (ai, mp_id, now, now),
            )
        conn.execute("INSERT INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols", (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
        person_registry.reconcile(conn)
        conn.commit()
        conn.close()

        manifest = data_export.export_distribution_data(
            no_votes_db, self.tmp / "no-votes-exports",
        )
        r3 = next(r for r in manifest["recipes"] if r["id"] == "r3-abweichler")
        r4 = next(r for r in manifest["recipes"] if r["id"] == "r4-knappste-abstimmungen")
        r1 = next(r for r in manifest["recipes"] if r["id"] == "r1-meiste-reden")
        self.assertEqual(r3["rows"], [])
        self.assertEqual(r4["rows"], [])
        self.assertIn("nicht erfasst", r3["empty_reason"])
        self.assertIn("--enrich votes", r3["empty_reason"])
        self.assertGreaterEqual(len(r1["rows"]), 1)
        # Neither was fetched; the one person is a member, so the roster was.
        self.assertEqual(manifest["coverage"]["bausteine"],
                         {"votes": "nicht erfasst", "aw-profiles": "nicht erfasst", "mp-roster": "erfasst"})

        # The same rows after a scan that ended and found no vote: nothing is missing.
        with contextlib.closing(pulse_store.connect(no_votes_db)) as conn, conn:
            conn.execute("INSERT INTO protocol_acquisition(protocol_id, component, state, gap, acquired_at, attempted_at) "
                         "VALUES ('5900', 'votes', 'complete', NULL, ?, ?)", (now, now))
        manifest = data_export.export_distribution_data(no_votes_db, self.tmp / "no-votes-exports")
        r3 = next(r for r in manifest["recipes"] if r["id"] == "r3-abweichler")
        self.assertEqual((r3["rows"], r3["empty_reason"]), ([], "keine Daten in diesem Build"))
        self.assertEqual(manifest["coverage"]["bausteine"]["votes"], "erfasst")

    def test_unmigrated_store_exports_without_paragraphs_json(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("ALTER TABLE speeches ADD COLUMN paragraphs_json TEXT NOT NULL DEFAULT '[]'")
        self.test_distribution_copy_has_no_paragraphs_json_and_keeps_row_counts()
        with sqlite3.connect(self.db_path) as conn:
            self.assertIn("paragraphs_json", {row[1] for row in conn.execute("PRAGMA table_info(speeches)")})

    def test_distribution_copy_has_no_paragraphs_json_and_keeps_row_counts(self) -> None:
        manifest = self.export()
        conn = sqlite3.connect(self.exports_dir / manifest["generation"] / manifest["files"][0]["name"])
        # The file on disk is gzipped; unpack it to a temp file to inspect.
        gz_path = self.exports_dir / manifest["generation"] / manifest["files"][0]["name"]
        raw_path = self.tmp / "unpacked.sqlite"
        with gzip.open(gz_path, "rb") as src, raw_path.open("wb") as dst:
            dst.write(src.read())
        dist_conn = sqlite3.connect(raw_path)
        columns = {row[1] for row in dist_conn.execute("PRAGMA table_info(speeches)")}
        self.assertNotIn("paragraphs_json", columns)
        speech_count = dist_conn.execute("SELECT COUNT(*) FROM speeches").fetchone()[0]
        build_conn = sqlite3.connect(self.db_path)
        build_speech_count = build_conn.execute("SELECT COUNT(*) FROM speeches").fetchone()[0]
        self.assertEqual(speech_count, build_speech_count)
        dist_conn.close()
        build_conn.close()
        conn.close()

    def exported_has_page(self) -> dict[str, tuple[str, int]]:
        """``mp_id`` -> person and ``has_page`` of a fresh export, after checking that
        its persons with a page are those the page list of the store names."""
        manifest = self.export()
        raw_path = self.tmp / "unpacked2.sqlite"
        with gzip.open(self.exports_dir / manifest["generation"] / manifest["files"][0]["name"], "rb") as src, raw_path.open("wb") as dst:
            dst.write(src.read())
        conn = sqlite3.connect(raw_path)
        rows = {row[0]: (row[1], row[2]) for row in conn.execute("SELECT mp_id, canonical_id, has_page FROM mp_canonical")}
        conn.close()
        store = facts.open_readonly(self.db_path)
        people = member_rows.collect_abgeordnete(store)[0]
        store.close()
        self.assertEqual({person for person, has_page in rows.values() if has_page}, {mp["id"] for mp in people if mp["has_page"]})
        return rows

    def test_mp_canonical_covers_every_mps_row_including_the_vote_only_person(self) -> None:
        rows = self.exported_has_page()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[self.ids["roster_mp"]][0], rows[self.ids["speaker_mp"]][0])
        self.assertEqual(rows[self.ids["vote_only_mp"]][1], 0)
        self.assertEqual(rows[self.ids["roster_mp"]][1], 1)

    # Value: protects=has_page is what the store and the registry say, the same as the Personenseiten: 1 for a person who only voted once a whole roll call proves the Mandat; fails_when=the export needs the renderer's link map again, or applies a rule of its own (who spoke, whom DIP lists); why_new=has_page was read off mp_lookup, so a build without pages exported 0 for everyone; seam=data_export.export_distribution_data
    def test_has_page_follows_a_mandat_proven_by_a_roll_call_alone(self) -> None:
        conn = pulse_store.connect(self.db_path)
        with conn:  # the whole list of v2 is Vera Stimme's one Stimme
            conn.execute("UPDATE votes SET protocol_id = '5802', yes_count = 0, no_count = 1 WHERE id = 'v2'")
            conn.execute("UPDATE vote_fractions SET yes_count = 0, no_count = 1, total_count = 1, leading_vote = 'no' WHERE vote_id = 'v2'")
        conn.close()
        self.assertEqual(self.exported_has_page()[self.ids["vote_only_mp"]][1], 1)

    def test_manifest_file_sha256_matches_the_file_on_disk(self) -> None:
        manifest = self.export()
        gen_dir = self.exports_dir / manifest["generation"]
        for file_info in manifest["files"]:
            with self.subTest(file=file_info["name"]):
                digest = hashlib.sha256((gen_dir / file_info["name"]).read_bytes()).hexdigest()
                self.assertEqual(digest, file_info["sha256"])

    # Value: protects=the release holds no Fakt der Woche table or file while the build store keeps all three with their rows (Q5, export format 29); fails_when=the copy ships one again, or the drop reaches the store the Fakt pages render from; why_new=the tests pinned the opposite; seam=none; no_claim=real-store size
    def test_the_release_holds_no_facts_table_and_the_store_keeps_them(self) -> None:
        names = ("fact_metrics", "facts", "fact_sources")

        def store_rows() -> dict[str, int]:
            conn = sqlite_open.open_readonly(self.db_path)
            try:
                return {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in names}
            finally:
                conn.close()

        b.run_facts_engine(self.db_path, self.facts_catalog())
        before = store_rows()
        # The seeded store yields no receipts, so fact_sources is empty here.
        self.assertGreater(before["fact_metrics"], 0)
        self.assertGreater(before["facts"], 0)
        manifest = self.export()

        gen_dir = self.exports_dir / manifest["generation"]
        copy_path = self.tmp / "release.sqlite"
        copy_path.write_bytes(gzip.decompress((gen_dir / manifest["files"][0]["name"]).read_bytes()))
        conn = sqlite_open.open_readonly(copy_path)
        try:
            # Tables and their indexes alike.
            shipped = {row[0] for row in conn.execute("SELECT tbl_name FROM sqlite_schema")}
        finally:
            conn.close()
        self.assertIn("speeches", shipped)
        self.assertEqual(shipped & set(names), set())
        self.assertEqual({table["name"] for table in manifest["tables"]} & set(names), set())
        listed = {f["name"] for f in manifest["files"]}
        on_disk = {path.name for path in gen_dir.iterdir()}
        for name in names:
            with self.subTest(file=name):
                self.assertNotIn(f"{name}-local.csv.gz", listed | on_disk)
        self.assertEqual(store_rows(), before)

    # Value (download for newcomers, PR 3): protects=government or opposition on a day is a join, not a list to copy out of
    #   r10's SQL: every period with its source, by the name the other tables use, in a store without a row for the FDP too;
    #   fails_when=a period is left out, or the table needs a party the store does not have; seam=export
    def test_the_government_periods_are_a_table(self) -> None:
        manifest = self.export()
        with self.sqlite_copy(manifest) as conn:
            rows = [tuple(row) for row in conn.execute(
                "SELECT wahlperiode, zusammenschluss, valid_from, valid_until FROM regierungsfraktionen ORDER BY valid_from, zusammenschluss")]
            self.assertEqual(rows[:2], [(18, "CDU/CSU", "2013-12-17", None), (18, "SPD", "2013-12-17", None)])
            self.assertIn((20, "FDP", "2021-12-08", "2024-11-07"), rows)
            self.assertNotIn((20, "FDP", "2024-11-07", None), rows)
            self.assertEqual(rows[-2:], [(21, "CDU/CSU", "2025-05-06", None), (21, "SPD", "2025-05-06", None)])
            self.assertEqual(len(rows), 11)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM parties WHERE name = 'FDP'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM regierungsfraktionen WHERE source_url NOT LIKE 'https://www.bundestag.de/%'").fetchone()[0], 0)
        r10 = next(recipe for recipe in manifest["recipes"] if recipe["id"] == "r10-mehrheitsvotum-und-ergebnis")
        self.assertIn("regierungsfraktionen", r10["sql"])
        self.assertNotIn("2013-12-17", r10["sql"])

    def test_every_csv_named_and_headered(self) -> None:
        manifest = self.export()
        csv_files = [f["name"] for f in manifest["files"] if f["name"].endswith(".csv.gz")]
        self.assertEqual(len(csv_files), 57)
        for name in (
            "agenda_item_politikfelder-local.csv.gz", "vote_politikfelder-local.csv.gz",
            "vote_proceedings-local.csv.gz", "vote_passages-local.csv.gz",
            "mdb_zugehoerigkeiten-local.csv.gz", "party_seats-local.csv.gz", "mdb_stammdaten_stand-local.csv.gz",
            "mdb_angaben-local.csv.gz", "mdb_mandate-local.csv.gz",
            "withheld_units-local.csv.gz", "withheld_turns-local.csv.gz", "withheld_contributions-local.csv.gz",
            "vote_link_reviews-local.csv.gz", "sitting_coverage-local.csv.gz", "person_overview-local.csv.gz", "speech_overview-local.csv.gz",
            "vote_member_overview-local.csv.gz", "proceeding_overview-local.csv.gz", "regierungsfraktionen-local.csv.gz",
            "sittings-local.csv.gz", "sitting_catalog_stand-local.csv.gz", "coverage_exclusions-local.csv.gz",
            "protocol_acquisition-local.csv.gz", "protocol_warnings-local.csv.gz", "agenda_item_heading_paragraphs-local.csv.gz",
        ):
            with self.subTest(name=name):
                self.assertIn(name, csv_files)
        gen_dir = self.exports_dir / manifest["generation"]
        speeches_csv = gen_dir / "speeches-local.csv.gz"
        with gzip.open(speeches_csv, "rt", encoding="utf-8", newline="") as handle:
            header = handle.readline().strip().split(",")
        self.assertIn("mp_id", header)
        self.assertNotIn("paragraphs_json", header)

    # Value: protects=no shipped file names a table the release does not hold; fails_when=a DATA.md sentence, a licence line, a codebook meaning or a caption points at facts.withheld or a facts table again; why_new=the withheld_units texts and the licence named them and nothing scanned the output; seam=none; no_claim=prose about the site's Fakten, which names no table
    def test_no_shipped_text_names_a_facts_table(self) -> None:
        b.run_facts_engine(self.db_path, self.facts_catalog())
        manifest = self.export()
        gen_dir = self.exports_dir / manifest["generation"]
        shipped = {name: (gen_dir / name).read_text(encoding="utf-8") for name in ("DATA.md", data_manifest.LICENSE_FILE_NAME)}
        shipped["datenstand.json"] = (self.exports_dir / "datenstand.json").read_text(encoding="utf-8")
        for name, text in shipped.items():
            with self.subTest(text=name):
                # A column after the dot: prose ending in "facts." names no table.
                found = re.search(r".{0,60}(?:fact_metrics|fact_sources|`facts`|\bfacts\.(?!py\b)[a-z_]+).{0,60}", text)
                self.assertIsNone(found, found and found.group(0))

    # Value: protects=the export carries vote context, the Bundestag report source URL and the quoted Antrag passage through downloads and captions; fails_when=a source column is dropped or its caption is generic; why_new=B4 adds the fields; seam=none
    def test_vote_context_debate_url_and_passage_round_trip_with_captions(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            conn.execute("UPDATE proceedings SET abstract = ? WHERE id = 'vg-1'", ("Erster Absatz\n\nZweiter",))
            conn.execute("UPDATE votes SET context_state = CASE id WHEN 'v1' THEN 'resolved' ELSE 'not_fetched' END")
            conn.execute("UPDATE votes SET debate_url = ? WHERE id = 'v1'", ("https://www.bundestag.de/dokumente/textarchiv/2024/kw11-debatte-123456",))
            conn.execute("INSERT INTO vote_proceedings(vote_id, proceeding_id, rank, fetched) VALUES ('v1', 'vg-1', 1, 1)")
            document_id = pulse_store.upsert_document(conn, now="2024-01-01T00:00:00Z", document_number="20/1234", herausgeber="BT")
            conn.execute(
                "UPDATE documents SET forderung = ?, forderung_state = 'extracted', forderung_version = ? WHERE id = ?",
                ("Der Deutsche Bundestag fordert die Bundesregierung auf,\n\n1. zu handeln.", antrag_text.EXTRACTOR_VERSION, document_id),
            )
            conn.execute("INSERT INTO vote_passages(vote_id, document_id, proceeding_id, rank) VALUES ('v1', ?, 'vg-1', 1)", (document_id,))
            conn.execute("UPDATE votes SET passage_state = CASE id WHEN 'v1' THEN 'extracted' ELSE 'not_applicable' END")
            conn.commit()
        finally:
            conn.close()
        manifest = self.export()
        self.assertEqual(manifest["export_format"], 60)
        gen_dir = self.exports_dir / manifest["generation"]

        def read(table):
            with gzip.open(gen_dir / f"{table}-local.csv.gz", "rt", encoding="utf-8", newline="") as handle:
                return list(csv.DictReader(handle))

        self.assertEqual([(r["vote_id"], r["proceeding_id"], r["rank"]) for r in read("vote_proceedings")], [("v1", "vg-1", "1")])
        self.assertEqual({r["id"]: r["context_state"] for r in read("votes")}, {"v1": "resolved", "v2": "not_fetched"})
        self.assertEqual({r["id"]: r["debate_url"] for r in read("votes")}['v1'], "https://www.bundestag.de/dokumente/textarchiv/2024/kw11-debatte-123456")
        self.assertEqual({r["id"]: r["debate_url"] for r in read("votes")}['v2'], "")
        self.assertEqual(data_export.column_source("votes", "debate_url"), "bundestag.de")
        self.assertEqual({r["id"]: r["abstract"] for r in read("proceedings")}["vg-1"], "Erster Absatz\n\nZweiter")
        self.assertEqual({r["id"]: r["passage_state"] for r in read("votes")}, {"v1": "extracted", "v2": "not_applicable"})
        self.assertEqual([(r["vote_id"], r["proceeding_id"], r["rank"]) for r in read("vote_passages")], [("v1", "vg-1", "1")])
        quoted = {r["document_number"]: r for r in read("documents")}["20/1234"]
        self.assertEqual((quoted["forderung"], quoted["forderung_state"]), (
            "Der Deutsche Bundestag fordert die Bundesregierung auf,\n\n1. zu handeln.", "extracted"))
        self.assertEqual(data_export.column_source("documents", "forderung"), "derived")

    def test_dash_leading_text_is_exported_verbatim(self) -> None:
        manifest = self.export()
        gen_dir = self.exports_dir / manifest["generation"]
        with gzip.open(gen_dir / "speeches-local.csv.gz", "rt", encoding="utf-8", newline="") as handle:
            content = handle.read()
        self.assertIn("-beginnt mit Bindestrich", content)

    def test_null_mp_id_becomes_empty_csv_cell(self) -> None:
        manifest = self.export()
        gen_dir = self.exports_dir / manifest["generation"]
        with gzip.open(gen_dir / "speeches-local.csv.gz", "rt", encoding="utf-8", newline="") as handle:
            import csv as csv_module

            rows = list(csv_module.DictReader(handle))
        null_row = next(row for row in rows if row["rede_id"] == "R3")
        self.assertEqual(null_row["mp_id"], "")

    def test_tables_carry_column_provenance_and_fk_targets(self) -> None:
        manifest = self.export()
        mps_table = next(t for t in manifest["tables"] if t["name"] == "mps")
        mp_columns = {c["name"]: c for c in mps_table["columns"]}
        self.assertEqual({name for name, column in mp_columns.items() if column["source"] == "abgeordnetenwatch"}, {"aw_politician_id", "profile_url"})
        for table in ("mdb_angaben", "mdb_mandate"):
            [columns] = [t["columns"] for t in manifest["tables"] if t["name"] == table]
            self.assertEqual({column["source"] for column in columns}, {"bundestag.de"})
        speeches_table = next(t for t in manifest["tables"] if t["name"] == "speeches")
        mp_id_column = next(c for c in speeches_table["columns"] if c["name"] == "mp_id")
        self.assertEqual(mp_id_column["fk"], "mps.id")

    def test_skip_rule_reuses_unchanged_export(self) -> None:
        first = self.export()
        second = self.export()
        self.assertEqual(first["generation"], second["generation"])
        self.assertEqual(first["inputs_hash"], second["inputs_hash"])

    # T5/D1A: the Fakt der Woche engine runs on every build, right before the
    # export. Two builds on an unchanged store must leave the store's mtime
    # alone, or the export's (mtime, size) rehash guard trips and a 291 MB
    # store is re-hashed and re-exported for nothing.
    def facts_catalog(self) -> facts.SittingCatalog:
        """The catalog DIP would list for exactly the sittings this store holds."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            return facts.sitting_catalog(facts.load_protocols(conn), authoritative=True)
        finally:
            conn.close()

    def test_engine_twice_leaves_the_store_unchanged_and_the_export_reused(self) -> None:
        first_run = b.run_facts_engine(self.db_path, self.facts_catalog())
        self.assertTrue(first_run["written"])
        first = self.export()
        before = self.db_path.stat().st_mtime_ns
        second_run = b.run_facts_engine(self.db_path, self.facts_catalog())
        self.assertFalse(second_run["written"])
        self.assertEqual(self.db_path.stat().st_mtime_ns, before)
        second = self.export()
        self.assertEqual(first["generation"], second["generation"])
        self.assertEqual(first["inputs_hash"], second["inputs_hash"])

    # Value: protects=the standalone facts engine never writes the published store in place: while the snapshot is written no -journal/-wal/-shm sits beside the store, the store is swapped in as a new file with the same mode and the same facts an in-place write gives, and an unchanged snapshot keeps the file; fails_when=run_facts_engine writes through a writable connection to the store again; why_new=handoff 05 left the facts engine's rollback journal beside the published store; seam=write_snapshot wrapped
    def test_engine_writes_a_staged_copy_never_the_published_store(self) -> None:
        reference = self.tmp / "in-place.sqlite"
        import shutil as _shutil
        _shutil.copyfile(self.db_path, reference)
        conn = pulse_store.connect(reference)
        try:
            facts.compute_and_store(conn, facts.ALL_REGISTRY, facts.stored_completeness(conn),
                                    catalog=self.facts_catalog(), built=facts.built_sources(conn), out=io.StringIO())
            conn.commit()
        finally:
            conn.close()
        os.chmod(self.db_path, 0o640)
        inode = self.db_path.stat().st_ino
        real_write = facts.write_snapshot
        beside = []

        def watching_write(conn, snapshot):
            # Looked at inside the write transaction, while a rollback journal exists.
            def look(statement):
                if statement.startswith("INSERT INTO fact_sources"):
                    beside.extend(path.name for path in self.db_path.parent.iterdir()
                                  if path.name.startswith(self.db_path.name + "-"))
            conn.set_trace_callback(look)
            try:
                real_write(conn, snapshot)
            finally:
                conn.set_trace_callback(None)

        with mock.patch.object(facts, "write_snapshot", side_effect=watching_write) as write:
            self.assertTrue(b.run_facts_engine(self.db_path, self.facts_catalog())["written"])
        write.assert_called_once()
        self.assertEqual(beside, [])
        self.assertNotEqual(self.db_path.stat().st_ino, inode)
        self.assertEqual(self.db_path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(list(person_registry.private_dir(self.db_path).glob("*.tmp*")), [])

        def facts_rows(path):
            snapshot = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                return {table: snapshot.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall() for table in facts.FACTS_TABLES}
            finally:
                snapshot.close()

        self.assertEqual(facts_rows(self.db_path), facts_rows(reference))
        inode = self.db_path.stat().st_ino
        self.assertFalse(b.run_facts_engine(self.db_path, self.facts_catalog())["written"])
        self.assertEqual(self.db_path.stat().st_ino, inode)

    # Value: protects=an exported distribution SQLite (user_version or datenstand table) given as --database-path is refused by the facts engine before anything is computed or staged, and the file stays byte for byte as it was; fails_when=run_facts_engine checks only the schema again and writes changed facts into a downloaded release; why_new=v0.19.0.0 ship review (1): the build-store guard lived only in pulse_store.connect; seam=run_facts_engine
    def test_engine_refuses_a_distribution_copy_and_leaves_it_untouched(self) -> None:
        for marker in ("PRAGMA user_version = 1", "CREATE TABLE datenstand (tag TEXT)"):
            with self.subTest(marker=marker):
                copy = self.tmp / "distribution.sqlite"
                shutil.copyfile(self.db_path, copy)
                conn = sqlite3.connect(copy)
                conn.execute(marker)
                conn.commit()
                conn.close()
                before = copy.read_bytes()
                with mock.patch.object(facts, "compute_and_store") as compute:
                    with self.assertRaisesRegex(RuntimeError, "distribution copy"):
                        b.run_facts_engine(copy, self.facts_catalog())
                compute.assert_not_called()
                self.assertEqual(copy.read_bytes(), before)
                self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith(copy.name + "-")], [])
                copy.unlink()

    # Value: protects=the export refuses an exported distribution SQLite as its source up front, so an export of an export never starts; fails_when=export_distribution_data checks the schema only; why_new=A.2 follow-up (1): only the write paths called require_build_store; seam=export_distribution_data
    def test_export_refuses_a_distribution_copy_as_its_source(self) -> None:
        for marker in ("PRAGMA user_version = 1", "CREATE TABLE datenstand (tag TEXT)"):
            with self.subTest(marker=marker):
                copy = self.tmp / "distribution.sqlite"
                shutil.copyfile(self.db_path, copy)
                conn = sqlite3.connect(copy)
                conn.execute(marker)
                conn.commit()
                conn.close()
                with self.assertRaisesRegex(RuntimeError, "distribution copy"):
                    data_export.export_distribution_data(
                        copy, self.tmp / "exports-of-copy",
                        license_text="", commit="abc123",
                    )
                copy.unlink()

    # Value: protects=a rebuild (online build or --offline --repersist) given an exported distribution SQLite as --database-path refuses before staging and leaves the file byte for byte as it was; fails_when=the rebuild probe checks only that the store reads and replaces the downloaded release with a fresh build store; why_new=/ship QA probes 004/005 (2026-10-31): user_version 1 became 0 with a new inode; seam=none
    def test_rebuild_refuses_a_distribution_copy_and_leaves_it_untouched(self) -> None:
        for upgrade in (False, True):
            with self.subTest(upgrade=upgrade):
                copy = self.tmp / "distribution.sqlite"
                shutil.copyfile(self.db_path, copy)
                conn = sqlite3.connect(copy)
                conn.execute("PRAGMA user_version = 1")
                conn.commit()
                conn.close()
                before, inode = copy.read_bytes(), copy.stat().st_ino
                with self.assertRaisesRegex(b.DatabaseRebuildError, "distribution copy"):
                    b.rebuild_database_from_entries(copy, [], upgrade=upgrade)
                self.assertEqual(copy.read_bytes(), before)
                self.assertEqual(copy.stat().st_ino, inode)
                copy.unlink()

    # Value: protects=a facts write that fails midway leaves the published store byte for byte as it was and no staged copy (full speech text) behind; fails_when=_write_facts_staged stops removing its temp file or swaps in before the write succeeded; why_new=only the successful staged write was pinned; seam=write_snapshot raises
    def test_a_failing_facts_write_keeps_the_store_and_leaves_no_staged_copy(self) -> None:
        before = self.db_path.read_bytes()
        with mock.patch.object(facts, "write_snapshot", side_effect=sqlite3.OperationalError("database or disk is full")):
            with self.assertRaisesRegex(sqlite3.OperationalError, "disk is full"):
                b.run_facts_engine(self.db_path, self.facts_catalog())
        self.assertEqual(self.db_path.read_bytes(), before)
        self.assertEqual(list(person_registry.private_dir(self.db_path).glob("*.tmp*")), [])
        self.assertEqual([p.name for p in self.db_path.parent.iterdir() if p.name.startswith(self.db_path.name + "-")], [])

    # Value: protects=the standalone facts engine computes for the build date it is given, with the votes the store holds; fails_when=run_facts_engine drops today or computes with a constant built set; why_new=third ship round (12) today forwarding: only run_data_pipeline's hop into run_facts_engine was pinned; seam=compute_and_store spy
    def test_engine_forwards_the_build_date_and_the_built_set(self) -> None:
        from datetime import date

        with mock.patch.object(facts, "compute_and_store", wraps=facts.compute_and_store) as engine:
            b.run_facts_engine(self.db_path, self.facts_catalog(), today=date(2026, 7, 1))
        self.assertEqual(engine.call_args.kwargs["today"], date(2026, 7, 1))
        self.assertEqual(engine.call_args.kwargs["built"], {"votes"})

    # Value: protects=schema_hash describes the exported schema only, so a facts schema change is no data schema change in a release's changelog; fails_when=the tables are dropped after the hash is taken; why_new=no test related the hash to the exported tables; seam=none; no_claim=the hash of any other schema change
    def test_the_schema_hash_ignores_the_facts_engine(self) -> None:
        without = self.export()["schema_hash"]
        b.run_facts_engine(self.db_path, self.facts_catalog())
        self.assertEqual(self.export()["schema_hash"], without)

    # Value: protects=the export reads a table whose name only looks like SQLite's reserved prefix (sqliteXguard: LIKE reads the underscore of 'sqlite_%' as a wildcard): iter_tables lists it (the export then refuses it as undescribed) and its CREATE text moves the schema_hash written into the copy; fails_when=iter_tables or the schema-hash query filters with NOT LIKE 'sqlite_%'; why_new=TODOS.md "The store digest's DDL entry" item 1; seam=iter_tables spy reading datenstand.schema_hash off the copy; no_claim=a table SQLite itself reserves (persist cannot create one)
    def test_a_table_named_like_the_sqlite_prefix_is_exported_and_hashed(self) -> None:
        without = self.export()["schema_hash"]
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("CREATE TABLE sqliteXguard (a TEXT)")
        stat = self.db_path.stat()
        os.utime(self.db_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        hashes: list[str] = []
        real = data_export.iter_tables

        def spy(conn):
            hashes.append(conn.execute("SELECT schema_hash FROM datenstand").fetchone()[0])
            return real(conn)

        with mock.patch.object(data_export, "iter_tables", spy):
            with self.assertRaisesRegex(RuntimeError, "data dictionary missing sqliteXguard"):
                self.export()
        self.assertEqual(len(hashes), 1)
        self.assertNotEqual(without, hashes[0])

    def test_skip_rule_reexports_when_store_changes(self) -> None:
        first = self.export()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE mps SET display_name = 'Ada Lovelace Renamed' WHERE id = ?", (self.ids["roster_mp"],))
        # Push the mtime a full second ahead so the (mtime, size) rehash guard
        # trips on every filesystem, including ones with 1 s resolution.
        stat = self.db_path.stat()
        os.utime(self.db_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        second = self.export()
        self.assertNotEqual(first["source_sha256"], second["source_sha256"])
        self.assertNotEqual(first["generation"], second["generation"])

    def test_skip_rule_reexports_when_recipes_change(self) -> None:
        first = self.export()
        changed = tuple(
            {**r, "sql": r["sql"].replace("LIMIT 5", "LIMIT 4")} if r["id"] == "r2-textanteil-fraktion" else r
            for r in data_recipes.RECIPES
        )
        second = self.export(recipes=changed)
        self.assertNotEqual(first["generation"], second["generation"])

    def test_skip_rule_reexports_when_export_format_bumps(self) -> None:
        first = self.export()
        with mock.patch.object(data_manifest, "EXPORT_FORMAT", first["export_format"] + 1):
            second = self.export()
        self.assertNotEqual(first["generation"], second["generation"])
        self.assertEqual(second["export_format"], first["export_format"] + 1)

    # Value: protects=the export regenerates when the store schema or the key version changes while the source bytes stay equal; fails_when=store_schema or key_version is dropped from _inputs_hash so a key-format change reuses stale CSVs; why_new=the skip tests vary only export_format, recipes and store content; seam=none
    def test_skip_rule_reexports_when_store_schema_or_key_version_changes(self) -> None:
        first = self.export()
        with mock.patch.object(b.pulse_store, "SCHEMA_VERSION", b.pulse_store.SCHEMA_VERSION + 1):
            schema = self.export()
        self.assertNotEqual(first["generation"], schema["generation"])
        with mock.patch.object(data_export, "KEY_VERSION", data_export.KEY_VERSION + 1):
            keys = self.export()
        self.assertNotEqual(first["generation"], keys["generation"])

    # Value: protects=an export that fails midway leaves the published tree byte for byte as it was (the same manifest, the same generation, nothing new), for a new generation and for a forced re-export of the published one; fails_when=the generation is built inside exports_dir or the published one is removed before the new one is complete; why_new=handoff 05 left the export building inside the published tree; seam=_write_csv fails on its second table
    def test_a_failed_export_leaves_the_published_tree_as_it_was(self) -> None:
        def tree():
            return {path.relative_to(self.exports_dir).as_posix(): path.read_bytes() if path.is_file() else None
                    for path in self.exports_dir.rglob("*")}

        self.export()
        before = tree()
        real_write = data_export._write_csv
        calls = []

        def failing_write(*args, **kwargs):
            calls.append(args[1])
            if len(calls) == 2:
                self.assertEqual(tree(), before, "nothing appears in the published tree while the export runs")
                raise OSError("disk full")
            return real_write(*args, **kwargs)

        changed = tuple({**r, "sql": r["sql"] + " "} if r["id"] == "r2-textanteil-fraktion" else r for r in data_recipes.RECIPES)
        for label, kwargs in (("new generation", {"recipes": changed}), ("forced re-export", {"force": True})):
            with self.subTest(label), mock.patch.object(data_export, "_write_csv", side_effect=failing_write):
                calls.clear()
                with self.assertRaises(OSError):
                    self.export(**kwargs)
                self.assertEqual(tree(), before)
                self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])
        # A forced re-export failing between setting the published generation
        # aside and renaming the new one in puts the published one back.
        real_replace = Path.replace

        def failing_rename_in(path, target):
            if Path(target).parent == self.exports_dir and Path(target).name.startswith("g-") and path.name.startswith("g-") and path.parent.name.startswith("export-"):
                raise OSError("rename failed")
            return real_replace(path, target)

        with mock.patch.object(Path, "replace", failing_rename_in), self.assertRaises(OSError):
            self.export(force=True)
        self.assertEqual(tree(), before)

    # Value: protects=a rename that fails while the export is being published (the generation going in, or datenstand.json after it) leaves the published tree byte-for-byte as it was: nothing at all for a first export, the previous generation and manifest otherwise; fails_when=the set-aside generation is deleted, the new generation stays beside the old manifest, or the old manifest sits over new files; why_new=the five cells (first and new-generation rename-in, first/new-generation/forced manifest rename) were untested and the manifest-rename ones lost the previous generation; seam=none; no_claim=failures of the validator or the file writes
    def test_a_rename_failure_while_publishing_restores_the_published_tree(self) -> None:
        def tree():
            return {path.relative_to(self.exports_dir): path.read_bytes() for path in self.exports_dir.rglob("*") if path.is_file()} if self.exports_dir.exists() else {}

        def inodes():
            # Byte-identical regenerated files would pass a content comparison: the
            # published files themselves, not copies, must be the ones that remain.
            return {path.relative_to(self.exports_dir): path.stat().st_ino for path in self.exports_dir.rglob("*") if path.is_file()} if self.exports_dir.exists() else {}

        real_replace = Path.replace

        def failing(step):
            def replace(path, target):
                target = Path(target)
                into_tree = target.parent == self.exports_dir
                generation_in = into_tree and target.name.startswith("g-") and path.name.startswith("g-") and path.parent.name.startswith("export-")
                manifest_in = into_tree and target.name == "datenstand.json"
                if (step == "generation" and generation_in) or (step == "manifest" and manifest_in):
                    raise OSError(f"{step} rename failed")
                return real_replace(path, target)
            return replace

        changed = _r2_limited_to_4()
        cases = (
            ("first export, generation rename", "generation", False, {}),
            ("first export, manifest rename", "manifest", False, {}),
            ("new generation, generation rename", "generation", True, {"recipes": changed}),
            ("new generation, manifest rename", "manifest", True, {"recipes": changed}),
            ("forced re-export, manifest rename", "manifest", True, {"force": True}),
        )
        for label, step, has_previous, kwargs in cases:
            with self.subTest(label):
                shutil.rmtree(self.exports_dir, ignore_errors=True)
                if has_previous:
                    self.export()
                before, before_inodes = tree(), inodes()
                self.assertEqual(bool(before), has_previous)
                with mock.patch.object(Path, "replace", failing(step)), self.assertRaisesRegex(OSError, f"{step} rename failed"):
                    self.export(**kwargs)
                self.assertEqual(tree(), before)
                self.assertEqual(inodes(), before_inodes)
                self.assertEqual(list(data_export.export_work_dir(self.exports_dir).iterdir()), [])
                if has_previous:
                    # the restored publication is still the one the next run reuses
                    self.assertEqual(self.export()["generation"], json.loads((self.exports_dir / "datenstand.json").read_text())["generation"])

    def test_force_reexports_even_when_unchanged(self) -> None:
        first = self.export()
        second = self.export(force=True)
        self.assertEqual(first["inputs_hash"], second["inputs_hash"])
        self.assertNotEqual(first["generated_at"], second["generated_at"])

    def test_corrupt_manifest_triggers_a_reexport(self) -> None:
        self.export()
        # The last two are read as JSON until the parser gives up with another error than JSONDecodeError.
        for damage in ("{not json", "[" * 200_000, '{"n": ' + "9" * 5000 + "}"):
            with self.subTest(damage[:9]):
                (self.exports_dir / "datenstand.json").write_text(damage, encoding="utf-8")
                manifest = self.export()
                self.assertEqual(json.loads((self.exports_dir / "datenstand.json").read_text())["generation"], manifest["generation"])

    def test_missing_named_file_triggers_a_reexport(self) -> None:
        first = self.export()
        gen_dir = self.exports_dir / first["generation"]
        (gen_dir / first["files"][0]["name"]).unlink()
        second = self.export()
        self.assertTrue((gen_dir / second["files"][0]["name"]).exists())

    # Value: protects=a start guide changed on disk is written anew, not shipped beside a checksum it no longer matches;
    #   fails_when=guides leave _REUSE_HASHED_KINDS, because the size alone still fits; seam=none
    def test_a_guide_changed_on_disk_triggers_a_reexport(self) -> None:
        guide = self.exports_dir / self.export()["generation"] / "README.en.md"
        written = guide.read_bytes()
        guide.write_bytes(written.swapcase())
        second = self.export()
        self.assertEqual((self.exports_dir / second["generation"] / "README.en.md").read_bytes(), written)

    def test_stale_generation_directory_is_removed_after_a_reexport(self) -> None:
        first = self.export()
        first_gen_dir = self.exports_dir / first["generation"]
        self.assertTrue(first_gen_dir.exists())
        changed = tuple(
            {**r, "sql": r["sql"].replace("LIMIT 5", "LIMIT 4")} if r["id"] == "r2-textanteil-fraktion" else r
            for r in data_recipes.RECIPES
        )
        self.export(recipes=changed)
        self.assertFalse(first_gen_dir.exists())

    # Value: protects=a crashed export's scratch (a store copy, a half-written generation) is swept from the private work directory, and the published tree only ever holds the manifest and complete generations; fails_when=the sweep stops or the export builds inside exports_dir again; why_new=handoff 05 left the export's work files in the published tree; seam=none
    def test_stale_work_files_are_swept_and_none_left_behind(self) -> None:
        work = data_export.export_work_dir(self.exports_dir)
        crashed = work / "export-crashed" / "g-000000000000"
        crashed.mkdir(parents=True)
        (crashed / "partial.csv.gz.tmp").write_text("stale")
        (work / "export-crashed" / "dist-x.sqlite").write_text("stale")
        manifest = self.export()
        self.assertEqual(sorted(path.name for path in work.iterdir()), [])
        published = {path.relative_to(self.exports_dir).as_posix() for path in self.exports_dir.rglob("*")}
        self.assertEqual(published, {"datenstand.json", manifest["generation"]}
                         | {f"{manifest['generation']}/{file['name']}" for file in manifest["files"]})

    def test_concurrent_export_is_refused_while_the_lock_is_held(self) -> None:
        # The recorded pid is this very process, so the holder is alive.
        lock_path = data_export.export_work_dir(self.exports_dir) / ".lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode("utf-8"))
        os.close(fd)
        try:
            with self.assertRaises(RuntimeError) as ctx:
                self.export()
            self.assertIn(str(os.getpid()), str(ctx.exception))
            self.assertTrue(lock_path.exists())
        finally:
            lock_path.unlink(missing_ok=True)

    def test_lock_left_by_a_dead_process_is_cleared_and_the_export_proceeds(self) -> None:
        lock_path = data_export.export_work_dir(self.exports_dir) / ".lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(os, "kill", side_effect=ProcessLookupError):
            lock_path.write_text("4242", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                manifest = self.export()
        self.assertIn("clearing stale", stderr.getvalue())
        self.assertIn("4242", stderr.getvalue())
        self.assertEqual(manifest["export_format"], data_manifest.EXPORT_FORMAT)
        self.assertFalse(lock_path.exists())

    def test_lock_with_an_unreadable_pid_is_treated_as_held(self) -> None:
        lock_path = data_export.export_work_dir(self.exports_dir) / ".lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text("not-a-pid", encoding="utf-8")
        try:
            with self.assertRaises(RuntimeError):
                self.export()
            self.assertTrue(lock_path.exists())
        finally:
            lock_path.unlink(missing_ok=True)

    def test_refused_export_never_sweeps_the_lock_holders_temp_files(self) -> None:
        # The stale-temp sweep runs only under the lock: a build that loses the
        # lock race must leave the winner's in-flight manifest temp file alone.
        lock_path = data_export.export_work_dir(self.exports_dir) / ".lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        in_flight = lock_path.parent / "export-inflight" / "datenstand.json"
        in_flight.parent.mkdir()
        in_flight.write_text("{}", encoding="utf-8")
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        try:
            with self.assertRaises(RuntimeError):
                self.export()
            self.assertTrue(in_flight.exists())
        finally:
            lock_path.unlink(missing_ok=True)

    def test_sqlite_errors_during_the_copy_become_runtime_errors(self) -> None:
        # sqlite3.Connection is immutable, so fail opening the fresh
        # distribution file, the copy's first SQLite step, instead.
        locked = sqlite3.OperationalError("database is locked")
        with mock.patch.object(b.sqlite_open, "create_database", side_effect=locked):
            with self.assertRaises(RuntimeError) as ctx:
                self.export()
        self.assertIn("distribution copy failed", str(ctx.exception))
        self.assertIn("database is locked", str(ctx.exception))
        self.assertEqual([p.name for p in self.exports_dir.glob("g-*")], [])

    # Value: protects=every manifest input the page renders from re-exports when it changes (tag, licence; what else it states is in the store, whose hash is one) and the same inputs reuse the generation; fails_when=one of them is dropped from _inputs_hash, so a stale manifest keeps the old tag in its file names or the old counts on the page; why_new=A.2 test follow-ups: only source, recipes, format, schema/key version and issues URL were pinned; seam=none
    def test_skip_rule_reexports_when_any_rendered_input_changes(self) -> None:
        first = self.export()
        self.assertEqual(self.export()["generation"], first["generation"])
        changes = {
            "tag": {"tag": "v1", "commit": "abc123def456"},
            "license": {"license_text": "CC BY 4.0"},
        }
        for label, override in changes.items():
            with self.subTest(label):
                self.assertNotEqual(self.export(**override)["generation"], first["generation"])
        self.assertEqual(self.export()["generation"], first["generation"])

    # Value: protects=the manifest names each table's stable key exactly: its declared primary-key columns in key order; fails_when=stable_keys lists other columns or drops one of a composite key (no composite key of this schema declares its columns out of table order, so key order is not distinguishable here); why_new=registry follow-ups (3): the manifest test checked only that the list is not empty; seam=none
    # Value: protects=the export says which MdB-Stammdaten file the seat counts came from (Stand and
    #   sha256 in the manifest, the Stand on the Daten page), and says plainly when there are none; fails_when=the
    #   manifest drops the provenance, or a build without the file shows no notice; why_new=C1 step 4;
    #   seam=export_distribution_data + daten.coverage_facts
    def test_the_stammdaten_stand_reaches_the_manifest_and_the_daten_page(self) -> None:
        manifest = self.export()
        self.assertEqual(manifest["stammdaten"], self.ids["stammdaten"])
        line = daten.coverage_facts(manifest)
        self.assertIn("<dt>Sitzzahlen</dt><dd>MdB-Stammdaten des Bundestages, Stand 30.06.2024", line)
        # A build without a cached file writes none of the three tables.
        conn = pulse_store.connect(self.db_path)
        try:
            for table in ("mdb_zugehoerigkeiten", "party_seats", "mdb_stammdaten_stand"):
                conn.execute(f"DELETE FROM {table}")
            conn.commit()
        finally:
            conn.close()
        manifest = self.export()
        self.assertIsNone(manifest["stammdaten"])
        line = daten.coverage_facts(manifest)
        self.assertIn("<dt>Sitzzahlen</dt><dd>keine (MdB-Stammdaten nicht geladen)", line)
        self.assertIn("jede Stimme zählt, wo die Abstimmungsseite das Mitglied führt", line)

    # Value: protects=a release never goes out without the MdB-Stammdaten, where the seat tables are empty and
    #   every E4 Stimme is back under the page's wrong group while DATA.md describes the correction, and the
    #   refusal names the fix; a local export still runs; fails_when=a tagged export of a store with no Stand row
    #   is written; why_new=E4 made the file decide published vote figures; seam=export_distribution_data
    def test_a_release_refuses_a_store_without_the_stammdaten(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            for table in ("mdb_zugehoerigkeiten", "party_seats", "mdb_stammdaten_stand"):
                conn.execute(f"DELETE FROM {table}")
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(RuntimeError, r"release v-test needs the MdB-Stammdaten.*--enrich mdb-stammdaten.*--offline --repersist"):
            self.export(tag="v-test", commit="abc123def456")
        self.assertFalse(self.exports_dir.exists())
        self.assertIsNone(self.export(tag="local", commit=None)["stammdaten"])

    # Value: protects=a release never goes out with a roll-call the seat cross-check calls misfiled, whose Stimmen the
    #   re-filing left under the page's group while DATA.md says they are corrected; a local export still runs;
    #   fails_when=a tagged export ignores the cross-check; why_new=TODOS E4 /gstack-review item 8, the refused vote
    #   was a warning of the build only; seam=export_distribution_data, the cross-check's result is given
    def test_a_release_refuses_a_roll_call_misfiled_between_groups(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            real = b.stammdaten.crosscheck(conn)
        finally:
            conn.close()
        self.assertEqual([row for row in real.disagreements if row["cause"] == "shift_between_groups"], [])
        row = {"vote_id": "v1", "cause": "shift_between_groups"}
        misfiled = dataclasses.replace(real, disagreements=[row, dict(row), {"vote_id": "v2", "cause": "near_stand"}])
        with mock.patch.object(b.stammdaten, "crosscheck", return_value=misfiled):
            with self.assertRaisesRegex(RuntimeError, r"release v-test holds 1 roll-call\(s\) with Stimmen shifted between groups.*\(v1\)"):
                self.export(tag="v-test", commit="abc123def456")
            self.assertFalse(self.exports_dir.exists())
            self.export(tag="local", commit=None)

    # Value: protects=a release never goes out with the empty Drucksachen types of a build that had no complete DIP
    #   list of a stored Wahlperiode, and the refusal names it; a Wahlperiode no sitting is stored of
    #   and a local export never ask; fails_when=a tagged export of a store with untyped Drucksachen and no
    #   finished staging folder is written, or the lists are looked for beside a store kept elsewhere (--database-path);
    #   why_new=a store built from nothing without the lists has about 6,200
    #   Drucksachen without type and date and passed the gate; seam=export_distribution_data
    def test_a_release_refuses_untyped_drucksachen_of_a_wahlperiode_without_its_lists(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            [wahlperiode] = {row[0].split("/")[0] for row in conn.execute("SELECT document_number FROM protocols")}
            for number in (f"{wahlperiode}/99999", "9/5"):
                conn.execute("INSERT INTO documents(id, herausgeber, document_number, created_at, updated_at) VALUES (?, 'BT', ?, 't', 't')", (number, number))
            conn.commit()
        finally:
            conn.close()
        refusal = rf"release v-test needs the DIP lists of WP {wahlperiode}\b"
        # As with --database-path: the lists are staged in OUTPUT_DIR/data, not beside the store.
        self.exports_dir = self.tmp / "site" / "data" / "exports"
        folder = self.exports_dir.parent / "dip-bulk" / f"wp{wahlperiode}"
        with self.assertRaisesRegex(RuntimeError, refusal):
            self.export(tag="v-test", commit="abc123def456")
        folder.mkdir(parents=True)
        (folder / "drucksachen-2026-01-01_open.json").write_text('{"positions": []}', encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, refusal):  # staged half-way
            self.export(tag="v-test", commit="abc123def456")
        self.assertFalse(self.exports_dir.exists())
        self.export(tag="local", commit=None)
        (folder / "vorgaenge.json").write_text("[]", encoding="utf-8")
        self.export(tag="v-test", commit="abc123def456")

    # Value: protects=whoever copies the commands of that refusal fills the lists of the site at hand and rebuilds the
    #   store at hand; fails_when=a printed command lacks an option its script requires, names another output
    #   directory, store or Wahlperiode, breaks at a space in a path, or leaves out --overlap-only, without which a
    #   prefetch caches half of a Vorgang two Wahlperioden share; why_new=the refusal named the script without
    #   --output-dir and --wahlperiode, so its parser stopped (review comment on PR 369); seam=the printed commands,
    #   read by the two scripts' own parsers
    def test_the_refusal_without_dip_lists_prints_commands_that_run(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            [wahlperiode] = {int(row[0].split("/")[0]) for row in conn.execute("SELECT document_number FROM protocols")}
            conn.execute("INSERT INTO documents(id, herausgeber, document_number, created_at, updated_at) VALUES ('d', 'BT', ?, 't', 't')", (f"{wahlperiode}/99999",))
            conn.commit()
        finally:
            conn.close()
        site = self.tmp / "my site"
        self.exports_dir = site / "data" / "exports"

        def printed_commands() -> list[list[str]]:
            with self.assertRaises(RuntimeError) as refused:
                self.export(tag="v-test", commit="abc123def456")
            commands = [shlex.split(command) for command in re.findall(r"`([^`]+)`", str(refused.exception))]
            self.assertEqual([command[:2] for command in commands],
                             [["python3", "scripts/prefetch_dip_bulk.py"], ["python3", "scripts/build_site.py"]])
            return [command[2:] for command in commands]

        def rebuild_of(arguments: list[str]) -> argparse.Namespace:
            with mock.patch("sys.argv", ["build_site.py", *arguments]):
                return b.parse_args()

        prefetch, rebuild = printed_commands()
        with (mock.patch.dict(os.environ, {"DIP_API_KEY": "test"}), mock.patch.object(dip, "load_local_env"),
              mock.patch.object(prefetch_dip_bulk, "prefetch_drucksachen", return_value=prefetch_dip_bulk.DrucksachenResult(wahlperiode, 0, 0)) as fetch,
              contextlib.redirect_stdout(io.StringIO())):
            prefetch_dip_bulk.main(prefetch)
        self.assertEqual(fetch.call_args.args[1:], (site, wahlperiode))
        self.assertTrue(fetch.call_args.kwargs["overlap_only"])
        args = rebuild_of(rebuild)
        self.assertEqual((args.output_dir, args.database_path, args.offline, args.repersist), (site, self.db_path, True, True))

        # The store in its usual place needs no --database-path.
        (site / sqlite_open.STORE_RELATIVE).parent.mkdir(parents=True)
        shutil.move(self.db_path, site / sqlite_open.STORE_RELATIVE)
        self.db_path = site / sqlite_open.STORE_RELATIVE
        args = rebuild_of(printed_commands()[1])
        self.assertEqual((args.output_dir, args.database_path), (site, None))

    # Value: protects=the exported party_seats recount exactly from the exported mdb_zugehoerigkeiten
    #   under the lookup rule (the plan's traceability claim), with an open stretch exported as an empty
    #   valid_until and fraktionslos as its parties row; fails_when=the CSVs drop or reorder rows, write
    #   NULL as something other than empty, or the seat rows stop matching the stretches; why_new=C1 step 6,
    #   the fixture had no seat rows; seam=export_distribution_data
    def test_exported_seat_counts_recount_from_the_exported_zugehoerigkeiten(self) -> None:
        manifest = self.export()
        gen_dir = self.exports_dir / manifest["generation"]

        def read(table):
            with gzip.open(gen_dir / f"{table}-local.csv.gz", "rt", encoding="utf-8", newline="") as handle:
                return list(csv.DictReader(handle))

        stretches, seats = read("mdb_zugehoerigkeiten"), read("party_seats")
        party_names = {row["id"]: row["name"] for row in read("parties")}

        def covers(row, day):
            return row["valid_from"] <= day and (row["valid_until"] == "" or day < row["valid_until"])

        compositions = {}
        for day in ("2024-05-15", "2024-05-22", "2024-06-01"):
            counted = {party_names[s["party_id"]]: int(s["seats"]) for s in seats if s["wahlperiode"] == "20" and covers(s, day)}
            recounted = Counter(party_names[z["party_id"]] for z in stretches if z["wahlperiode"] == "20" and covers(z, day))
            self.assertEqual(counted, dict(recounted), day)
            compositions[day] = counted
        self.assertEqual(compositions, {
            "2024-05-15": {"SPD": 2, "CDU/CSU": 2},
            "2024-05-22": {"SPD": 2, "CDU/CSU": 1, "fraktionslos": 1},
            "2024-06-01": {"SPD": 1, "CDU/CSU": 2, "fraktionslos": 1},
        })
        self.assertEqual(sum(row["valid_until"] == "" for row in seats), 3)
        self.assertEqual(read("mdb_stammdaten_stand"), [self.ids["stammdaten"]])

    def test_manifest_stable_keys_are_the_declared_primary_keys(self) -> None:
        manifest = self.export()
        keys = {table["name"]: table["stable_keys"] for table in manifest["tables"]}
        self.assertEqual(keys, {
            "agenda_item_documents": ["agenda_item_id", "document_id", "source"],
            "agenda_item_heading_paragraphs": ["agenda_item_id", "rank"],
            "agenda_item_politikfelder": ["agenda_item_id", "politikfeld"],
            "agenda_item_positions": ["agenda_item_id", "proceeding_position_id"],
            "agenda_item_votes": ["agenda_item_id", "vote_id"],
            "agenda_items": ["id"], "contributions": ["id"], "coverage_exclusions": ["document_number"], "datenstand": ["tag"], "documents": ["id"],
            "mdb_angaben": ["mdb_id"], "mdb_mandate": ["mdb_id", "wahlperiode"],
            "mdb_stammdaten_stand": ["sha256"], "mdb_zugehoerigkeiten": ["mdb_id", "wahlperiode", "valid_from"],
            "mp_canonical": ["mp_id"], "mps": ["id"], "parties": ["id"],
            "party_seats": ["party_id", "wahlperiode", "valid_from"], "person_aliases": ["id"],
            "person_bindings": ["id"], "person_overview": ["person_id"], "person_records": ["id"], "persons": ["id"],
            "position_decisions": ["proceeding_position_id", "rank"], "position_referrals": ["proceeding_position_id", "rank"],
            "proceeding_documents": ["proceeding_id", "document_id"], "proceeding_overview": ["proceeding_id"], "proceeding_effective_dates": ["proceeding_id", "rank"], "proceeding_promulgations": ["proceeding_id", "rank"],
            "proceeding_positions": ["id"], "proceedings": ["id"], "protocols": ["id"],
            "regierungsfraktionen": ["wahlperiode", "zusammenschluss", "valid_from"],
            "protocol_acquisition": ["protocol_id", "component"], "protocol_warnings": ["protocol_id", "rank"],
            "schema_migrations": ["version"], "sitting_catalog_stand": ["fetched_at"], "sitting_coverage": ["document_number"],
            "sittings": ["id"], "speech_overview": ["speech_id"], "speech_words": ["speech_id"],
            "term_mentions": ["speech_id", "topic", "word"], "term_patterns": ["topic", "pattern"], "speech_rule_inputs": ["protocol_id"], "speeches": ["id"],
            "unprinted_contributions": ["id"],
            "vote_documents": ["vote_id", "document_id"], "vote_fractions": ["vote_id", "party_id"],
            "vote_link_reviews": ["vote_id", "protocol", "top_id", "top_occurrence"],
            "vote_member_overview": ["vote_id", "person_id"], "vote_members": ["vote_id", "mp_id"], "vote_passages": ["vote_id", "document_id"],
            "vote_politikfelder": ["vote_id", "politikfeld"],
            "vote_proceedings": ["vote_id", "proceeding_id"], "votes": ["id"],
            "withheld_contributions": ["id"], "withheld_turns": ["id"], "withheld_units": ["id"],
        })

    def _export_acting_after_copy(self, act):
        """Export with ``act()`` run right after the build store was copied into
        the distribution copy (the window another build's swap could hit)."""
        real_connect = sqlite3.connect

        class ActAfterBackup(sqlite3.Connection):
            def backup(self, target, *args, **kwargs):
                super().backup(target, *args, **kwargs)
                act()

        def connect(*args, **kwargs):
            if kwargs.get("uri"):
                kwargs["factory"] = ActAfterBackup
            return real_connect(*args, **kwargs)

        with mock.patch.object(b.sqlite3, "connect", side_effect=connect):
            return self.export()

    # Value: protects=a store replaced while the export copies it is refused instead of published under the hash of the file it replaced; fails_when=the stat comparison after backup() is dropped; why_new=export snapshot/swap guards had no test; seam=the read-only source connection's backup() touches the store's mtime after copying
    def test_a_store_changed_during_the_copy_is_refused(self) -> None:
        def touch():
            stat = self.db_path.stat()
            os.utime(self.db_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

        with self.assertRaisesRegex(RuntimeError, "changed while it was copied"):
            self._export_acting_after_copy(touch)
        self.assertEqual([p.name for p in self.exports_dir.glob("g-*")], [])
        self.assertFalse((self.exports_dir / "datenstand.json").exists())

    def overview(self, manifest: dict, table: str) -> list[dict[str, str]]:
        """The rows of a shipped CSV, as a reader without SQL opens it."""
        with gzip.open(self.exports_dir / manifest["generation"] / f"{table}-local.csv.gz", "rt", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    # Value: protects=person_overview has one row per human being, by name, with the counts of all their records, one for a Mandat alone, and none for an office record without a Rede, Beitrag, Stimme or Mandat;
    #   fails_when=a roll-call name or a roster record gets a row of its own, a count misses one of a person's records, a DIP office record lists a minister twice (43 hold only a Rede the Protokoll does not print), an MdB without a Rede or Stimme is dropped, or the CSV is sorted by key;
    #   why_new=a reader counted 6,435 mps rows as people, and speeches and vote_members share no mp_id; seam=export
    def test_person_overview_has_one_row_per_person_with_their_counts(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            now = pulse_store.utc_now()
            pulse_store.upsert_mp(conn, now=now, display_name="Ada Lovelace, Bundesmin., Bundesministerium der Finanzen", party_id=None,
                                  identity_key="dip:900", occurrence_id="fixture:dip:900", dip_person_id="900", is_mdb=False)
            conn.execute("INSERT INTO unprinted_contributions(id, protocol_id, dip_activity_id, kind, mp_id, speaker, created_at, updated_at) "
                         "SELECT 'u1', '5802', 'a1', 'rede', id, display_name, ?, ? FROM mps WHERE identity_key = 'dip:900'", (now, now))
            pulse_store.upsert_mp(conn, now=now, display_name="Otto Austritt, MdB, CDU/CSU", party_id=None, identity_key="xml:11004",
                                  occurrence_id="fixture:xml:11004", xml_redner_id="11004", is_mdb=True)
            # A roll call is a record of its own, printed "surname, given name", on the same person.
            party = conn.execute("SELECT party_id FROM mps WHERE id = ?", (self.ids["other_mp"],)).fetchone()[0]
            voter = pulse_store.upsert_mp(conn, now=now, display_name="Marx, Karl", party_id=party, identity_key="vote:marx",
                                          occurrence_id="fixture:vote:marx", is_mdb=False)
            conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, vote, abweichung) VALUES ('v2', ?, ?, 'absent', 0)", (voter, party))
            conn.execute("INSERT INTO contributions(id, protocol_id, agenda_item_id, kind, rede_id, sequence, mp_id, char_count, created_at, updated_at) "
                         "VALUES ('c1', '5801', 'ai-5801', 'kurzintervention', 'K1', 90, ?, 12, ?, ?)", (self.ids["other_mp"], now, now))
            conn.execute("UPDATE speeches SET sprechrolle = 'bundesregierung' WHERE rede_id = 'R6'")
            person_registry.merge(conn, [conn.execute("SELECT person_id FROM mps WHERE id = ?", (mp_id,)).fetchone()[0]
                                         for mp_id in (self.ids["other_mp"], voter)])
        rows = self.overview(self.export(), "person_overview")
        shown = ("name", "zusammenschluss", "mdb_id", "wahlperioden", "gender", "birth_year", "speeches", "speeches_in_sprechrolle", "contributions",
                 "votes_cast", "votes_absent", "abweichungen", "first_date", "last_date")
        self.assertEqual([tuple(row[column] for column in shown) for row in rows], [
            ("Ada Lovelace", "SPD", "11001", "20", "weiblich", "1970", "2", "0", "0", "1", "0", "1", "2024-05-15", "2024-05-22"),
            ("Karl Marx", "CDU/CSU", "", "", "", "", "3", "1", "1", "0", "1", "0", "2024-05-15", "2024-05-22"),
            ("Otto Austritt", "fraktionslos", "11004", "20", "divers", "1990", "0", "0", "0", "0", "0", "0", "", ""),
            ("Petra Wechsel", "CDU/CSU", "", "", "", "", "1", "0", "0", "0", "0", "0", "2024-05-22", "2024-05-22"),
            ("Vera Stimme", "CDU/CSU", "", "", "", "", "0", "0", "0", "1", "0", "1", "2024-05-22", "2024-05-22"),
        ])

    # Value: protects=speech_overview reads without a join: day, sitting, page, agenda item, speaker, both party readings, in the order of the sitting, no text;
    #   fails_when=a minister's Rede counts for a Fraktion or loses the minister's own Zugehörigkeit, the Zugehörigkeit of another day is shown, a heading outgrows an Excel cell, a Rede without a speaker is dropped, rows are sorted by hash or 20/101 before 20/99, or the first Reden of all Tagesordnungspunkte come before the second ones;
    #   why_new=speeches holds no name, date or party name, and 3,004 Reden in a Sprechrolle looked partyless; seam=export
    def test_speech_overview_reads_without_a_join(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE speeches SET sprechrolle = 'bundesregierung' WHERE rede_id = 'R5'")
            conn.execute("UPDATE protocols SET document_number = '20/99' WHERE id = '5801'")
            # The sequence of a Rede starts again at 1 in every Tagesordnungspunkt.
            conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at) "
                         "SELECT 'ai-5801-2', protocol_id, item_index + 1, 'T2', 'TOP 2 Rente', created_at, updated_at FROM agenda_items WHERE protocol_id = '5801'")
            conn.execute("UPDATE speeches SET agenda_item_id = 'ai-5801-2', sequence = sequence - 2 WHERE rede_id IN ('R3', 'R4')")
            conn.execute("UPDATE agenda_items SET top_id = 'Einzelplan 12', heading = ? WHERE id = 'ai-5802'", ("W" * 40_000,))
            # Ada Lovelace changes from the SPD to the CDU/CSU on the day of the second sitting.
            conn.execute("UPDATE mdb_zugehoerigkeiten SET valid_until = '2024-05-22' WHERE mdb_id = '11001'")
            conn.execute("INSERT INTO mdb_zugehoerigkeiten(mdb_id, name, wahlperiode, party_id, valid_from, valid_until) "
                         "SELECT '11001', 'Ada Lovelace', 20, id, '2024-05-22', NULL FROM parties WHERE name = 'CDU/CSU'")
            speech_ids = {row["rede_id"]: row["id"] for row in conn.execute("SELECT rede_id, id FROM speeches")}
            ada = conn.execute("SELECT person_id FROM mps WHERE id = ?", (self.ids["speaker_mp"],)).fetchone()[0]
        rows = self.overview(self.export(), "speech_overview")
        self.assertEqual(list(rows[0]), [
            "date", "wahlperiode", "document_number", "page", "top_id", "heading", "name", "zusammenschluss", "zugehoerigkeit",
            "sprechrolle", "char_count", "person_id", "agenda_item_id", "speech_id"])
        cut = "W" * 299 + "…"
        self.assertEqual([tuple(row.values())[:11] for row in rows], [
            ("2024-05-15", "20", "20/99", "100", "T1", "TOP 1 Haushalt", "Ada Lovelace", "SPD", "SPD", "", "240"),
            ("2024-05-15", "20", "20/99", "101", "T1", "TOP 1 Haushalt", "Karl Marx", "CDU/CSU", "", "", "100"),
            ("2024-05-15", "20", "20/99", "102", "T2", "TOP 2 Rente", "", "", "", "", "80"),
            ("2024-05-15", "20", "20/99", "103", "T2", "TOP 2 Rente", "Karl Marx", "CDU/CSU", "", "", "150"),
            ("2024-05-22", "20", "20/101", "104", "Einzelplan 12", cut, "Ada Lovelace", "", "CDU/CSU", "bundesregierung", "90"),
            ("2024-05-22", "20", "20/101", "105", "Einzelplan 12", cut, "Karl Marx", "CDU/CSU", "", "", "60"),
            ("2024-05-22", "20", "20/101", "106", "Einzelplan 12", cut, "Petra Wechsel", "SPD", "", "", "70"),
        ])
        self.assertEqual((rows[4]["person_id"], rows[4]["agenda_item_id"], rows[4]["speech_id"]), (ada, "ai-5802", speech_ids["R5"]))

    # Value: protects=a Rede on the day two Wahlperioden share is one row, with the Zugehörigkeit of its own Wahlperiode, and has none before that Mandat begins;
    #   fails_when=speech_overview joins mdb_zugehoerigkeiten by day alone, so a re-elected MdB's Rede matches twice and its key stops the export (20/1 on 2021-10-26), or takes the old Wahlperiode's;
    #   why_new=the fixture's Mandate all lie in one Wahlperiode; seam=export
    def test_speech_overview_reads_the_wahlperiode_on_a_changeover_day(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE protocols SET document_number = '19/239' WHERE id = '5801'")
            conn.execute("UPDATE protocols SET document_number = '20/1' WHERE id = '5802'")
            # Ends are exclusive: the 19th Wahlperiode still covers the day the 20th begins.
            conn.execute("UPDATE mdb_zugehoerigkeiten SET valid_from = '2024-05-22' WHERE mdb_id = '11001'")
            conn.execute("INSERT INTO mdb_zugehoerigkeiten(mdb_id, name, wahlperiode, party_id, valid_from, valid_until) "
                         "SELECT '11001', 'Ada Lovelace', 19, id, '2024-05-16', '2024-05-23' FROM parties WHERE name = 'CDU/CSU'")
        rows = [row for row in self.overview(self.export(), "speech_overview") if row["name"] == "Ada Lovelace"]
        self.assertEqual([(row["date"], row["wahlperiode"], row["zugehoerigkeit"]) for row in rows],
                         [("2024-05-15", "19", ""), ("2024-05-22", "20", "SPD")])

    # Value: protects=vote_member_overview reads without a join: day, ballot, name, Zusammenschluss the Stimme counts for, vote and Abweichung, with the ballots whose Ja rejects the Antrag marked;
    #   fails_when=a name stays "surname, given name", the listed Zusammenschluss replaces the one the Stimme counts for, an unknown Abweichung reads as none, or the mark of a reversed ballot is lost;
    #   why_new=vote_members holds ids only, and 113 ballots mean the opposite of what their vote seems to say; seam=export
    def test_vote_member_overview_reads_without_a_join(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE votes SET protocol_id = '5802', inverted = 1 WHERE id = 'v2'")
            conn.execute("UPDATE votes SET protocol_id = NULL WHERE id = 'v1'")  # a vote without a Sitzung has no Wahlperiode
            conn.execute("UPDATE votes SET inverted = 0 WHERE id = 'v1'")  # a recommendation to accept is not an empty field
            party = {row["name"]: row["id"] for row in conn.execute("SELECT id, name FROM parties")}
            voter = pulse_store.upsert_mp(conn, now=pulse_store.utc_now(), display_name="Wechsel, Petra", party_id=party["CDU/CSU"],
                                          identity_key="vote:petra", occurrence_id="fixture:vote:petra", is_mdb=False)
            conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, listed_party_id, vote, abweichung) VALUES ('v2', ?, ?, ?, 'absent', NULL)",
                         (voter, party["SPD"], party["CDU/CSU"]))
            petra = person_registry.merge(conn, [conn.execute("SELECT person_id FROM mps WHERE id = ?", (mp_id,)).fetchone()[0]
                                                 for mp_id in (self.ids["switcher_mp"], voter)])
        rows = self.overview(self.export(), "vote_member_overview")
        self.assertEqual(list(rows[0]), [
            "date", "wahlperiode", "topic", "title", "inverted", "name", "zusammenschluss", "vote", "abweichung", "vote_id", "person_id"])
        self.assertEqual([tuple(row.values())[:9] for row in rows], [
            ("2024-05-15", "", "Topic 1", "Erste Abstimmung", "0", "Ada Lovelace", "SPD", "no", "1"),
            ("2024-05-22", "20", "Topic 2", "Zweite Abstimmung", "1", "Petra Wechsel", "SPD", "absent", ""),
            ("2024-05-22", "20", "Topic 2", "Zweite Abstimmung", "1", "Vera Stimme", "CDU/CSU", "no", "1"),
        ])
        self.assertEqual((rows[1]["person_id"], rows[1]["vote_id"]), (petra, "v2"))

    # Value: protects=proceeding_overview reads without a join: state with its day, initiators, own Drucksachen of both houses, every decision of the last day that has one by the page it stands on (a page DIP gives outside the Beratung or the sitting does not count), and the namentliche Abstimmungen, for motions and bills only; a Vorgang DIP gave no answer on has no state;
    #   fails_when=an earlier Überweisung stands as the outcome, one of two Beratungen of a day is lost, the Beschlussempfehlung passes as the bill's own Drucksache, a vote doubles the row, or unknown reads as "no initiators";
    #   why_new=the answer took six tables; seam=export
    def test_proceeding_overview_reads_without_a_join(self) -> None:
        now = pulse_store.utc_now()
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            for key, kind, title, wahlperiode, status, as_of, initiators in (
                ("900", "Gesetzgebung", "Rentengesetz", 20, "Verkündet", "2024-06-01", '["Bundesregierung", "Bundesrat"]'),
                ("901", "Antrag", "Mehr Züge", 20, None, "2024-06-01", "[]"),
                ("902", "Entschließungsantrag BT", "Entschließung", None, None, None, None),
                ("903", "Petition", "Sammelübersicht", 20, "Abgeschlossen", "2024-06-01", "[]"),
            ):
                conn.execute("INSERT INTO proceedings(id, title, proceeding_type, wahlperiode, status, status_as_of, initiators_json, created_at, updated_at) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (key, title, kind, wahlperiode, status, as_of, initiators, now, now))
            for number, issuer, kind in (("20/900", "BT", "Gesetzentwurf"), ("77/24", "BR", "Gesetzentwurf"), ("20/950", "BT", "Beschlussempfehlung")):
                document = pulse_store.upsert_document(conn, now=now, document_number=number, herausgeber=issuer, document_type=kind)
                conn.execute("INSERT INTO proceeding_documents(proceeding_id, document_id) VALUES ('900', ?)", (document,))
            for key, vorgang, kind, protocol, pages, decisions in (
                ("p1", "900", "1. Beratung", "5801", (90, 90), (("Überweisung", None, None),)),
                # DIP lists the final vote first and prints two pages wrong: before the Beratung, and after the sitting.
                ("p2", "900", "3. Beratung", "5802", (105, 105), (("Annahme in Ausschussfassung", "Namentliche Abstimmung", "9105A"), ("Annahme einer Entschließung", None, "95C"))),
                ("p3", "900", "2. Beratung", "5802", (99, 105), (("Annahme in Ausschussfassung", None, "104B"), ("Ablehnung des Änderungsantrags", None, "100A"))),
                ("p5", "900", "Geschäftsordnungsantrag", "5802", (99, 99), (("Annahme Geschäftsordnungsantrag", None, "100C"),)),
                # The page of the second decision lies before the Beratung: it follows the first.
                ("p6", "901", "Beratung", "5802", (100, 105), (("Ablehnung des Änderungsantrags", None, "103A"), ("Annahme in Ausschussfassung", None, "3A"))),
            ):
                conn.execute("INSERT INTO proceeding_positions(id, proceeding_id, position_type, page_start, page_end, protocol_id, created_at, updated_at) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (key, vorgang, kind, *map(str, pages), protocol, now, now))
                conn.executemany("INSERT INTO position_decisions(proceeding_position_id, rank, tenor, vote_method, page) VALUES (?, ?, ?, ?, ?)",
                                 [(key, rank, *decision) for rank, decision in enumerate(decisions, 1)])
            conn.executemany("INSERT INTO vote_proceedings(vote_id, proceeding_id, rank, fetched) VALUES (?, '900', 1, 1)", [("v2",), ("v1",)])
        rows = [row for row in self.overview(self.export(), "proceeding_overview") if row["proceeding_id"] in {"900", "901", "902", "903"}]
        self.assertEqual(list(rows[0]), [
            "wahlperiode", "proceeding_type", "title", "status", "status_as_of", "initiators", "documents",
            "last_decision_date", "last_decisions", "roll_call_votes", "proceeding_id"])
        self.assertEqual([tuple(row.values()) for row in rows], [
            ("20", "Gesetzgebung", "Rentengesetz", "Verkündet", "2024-06-01", "Bundesregierung; Bundesrat", "20/900; 77/24 (BR)", "2024-05-22",
             "2. Beratung: Ablehnung des Änderungsantrags; Geschäftsordnungsantrag: Annahme Geschäftsordnungsantrag; 2. Beratung: Annahme in Ausschussfassung; "
             "3. Beratung: Annahme in Ausschussfassung (Namentliche Abstimmung); 3. Beratung: Annahme einer Entschließung", "v1 v2", "900"),
            ("20", "Antrag", "Mehr Züge", "", "2024-06-01", "", "", "2024-05-22",
             "Beratung: Ablehnung des Änderungsantrags; Beratung: Annahme in Ausschussfassung", "", "901"),
            ("", "Entschließungsantrag BT", "Entschließung", "", "", "", "", "", "", "", "902"),
        ])

    # Value: protects=an export in which one person has two Stimmen in one namentliche Abstimmung is refused, since two people were joined, and nothing is published;
    #   fails_when=vote_member_overview loses its key or skips the second row, so one Stimme is counted twice or vanishes; why_new=collect_abgeordnete drops the second Stimme without a word; seam=export
    def test_two_stimmen_of_one_person_in_one_vote_stop_the_export(self) -> None:
        with contextlib.closing(pulse_store.connect(self.db_path)) as conn, conn:
            conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, vote, abweichung) "
                         "SELECT 'v2', id, party_id, 'yes', 0 FROM mps WHERE id = ?", (self.ids["switcher_mp"],))
            person_registry.merge(conn, [row[0] for row in conn.execute(
                "SELECT m.person_id FROM vote_members vm JOIN mps m ON m.id = vm.mp_id WHERE vm.vote_id = 'v2'")])
        with self.assertRaisesRegex(RuntimeError, "UNIQUE constraint failed: vote_member_overview"):
            self.export()
        self.assertFalse((self.exports_dir / "datenstand.json").exists())

    # Value: protects=mp_canonical is read from the distribution copy, so it maps exactly the mps rows it is published with even if the store moves on after the copy; fails_when=the mapping is read from the build store (or the caller) instead of the copy; why_new=export snapshot/swap guards had no test; seam=after backup() two mps rows swap persons in the store, its mtime restored so the swap guard passes
    def test_mp_canonical_maps_the_rows_of_the_copy(self) -> None:
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            before = dict(conn.execute("SELECT id, person_id FROM mps"))
        (a, person_a), (c, person_c) = next(
            (x, y) for x in sorted(before.items()) for y in sorted(before.items()) if x[1] != y[1] and len(x[1]) == len(y[1])
        )

        def swap():
            stat = self.db_path.stat()
            with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
                conn.execute("UPDATE mps SET person_id = CASE id WHEN ? THEN ? ELSE ? END WHERE id IN (?, ?)", (a, person_c, person_a, a, c))
                conn.commit()
            self.assertEqual(self.db_path.stat().st_size, stat.st_size)
            os.utime(self.db_path, ns=(stat.st_atime_ns, stat.st_mtime_ns))

        manifest = self._export_acting_after_copy(swap)
        gz_path = self.exports_dir / manifest["generation"] / manifest["files"][0]["name"]
        dist_path = self.tmp / "distribution.sqlite"
        with gzip.open(gz_path, "rb") as src, dist_path.open("wb") as dst:
            dst.write(src.read())
        with contextlib.closing(sqlite3.connect(dist_path)) as conn:
            self.assertEqual(dict(conn.execute("SELECT mp_id, canonical_id FROM mp_canonical")), before)
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute("SELECT person_id FROM mps WHERE id = ?", (a,)).fetchone()[0], person_c)

    def test_an_old_sqlite_is_refused(self) -> None:
        with mock.patch.object(sqlite3, "sqlite_version_info", (3, 34, 0)):
            with self.assertRaisesRegex(RuntimeError, "needs SQLite 3.35"):
                self.export()

    def test_store_guard_refuses_a_distribution_copy_as_the_build_store(self) -> None:
        manifest = self.export()
        gz_path = self.exports_dir / manifest["generation"] / manifest["files"][0]["name"]
        dist_path = self.tmp / "distribution.sqlite"
        with gzip.open(gz_path, "rb") as src, dist_path.open("wb") as dst:
            dst.write(src.read())
        with self.assertRaises(RuntimeError):
            pulse_store.connect(dist_path)


class AttributionTests(unittest.TestCase):
    # Value: protects=the CC BY attribution is one string wherever a reader meets it: LICENSE-DATA.md's short string (manifest licence, datenstand.license, DATA.md), every CC BY licence layer of the data dictionary (DATA.md's column table) and the Quellen page's licence line, with ATTRIBUTION_NAME as its project part; fails_when=one copy is edited alone, as CITATION.cff's title and the attribution name drifted before (TODOS item 11); why_new=nothing tied the copies; seam=default_license_text, data_dictionary.json, render_sources_page; no_claim=that the name is the right one beyond the owner's answer of 2026-11-29
    def test_the_attribution_is_the_same_in_every_place_a_reader_meets_it(self) -> None:
        attribution = "open-parlament, Adrian Luca Veh"
        self.assertEqual("open-parlament", data_manifest.ATTRIBUTION_NAME)
        self.assertTrue(attribution.startswith(f"{data_manifest.ATTRIBUTION_NAME}, "))
        self.assertIn(f"(Namensnennung: {attribution})", b.default_license_text())
        self.assertIn("Deutscher Bundestag (namentliche Abstimmungen und MdB-Stammdaten)", b.default_license_text())
        licences = json.loads(authored("dictionary").read_text(encoding="utf-8"))["licenses"]
        cc_by = {key: text for key, text in licences.items() if "CC BY" in text}
        self.assertEqual(4, len(cc_by), cc_by)
        for key, text in cc_by.items():
            with self.subTest(layer=key):
                self.assertIn(f"CC BY 4.0 ({attribution})", text)
        sources = quellen.page()
        self.assertIn(f"Namensnennung „{attribution}“", sources)


if __name__ == "__main__":
    unittest.main()


# The columns r1 and r3 read, as the distribution copy has them.
RECIPE_TABLES_SQL = """
    CREATE TABLE parties (id TEXT PRIMARY KEY, name TEXT);
    CREATE TABLE mps (id TEXT PRIMARY KEY, identity_key TEXT, person_id TEXT, display_name TEXT,
                      party_id TEXT, is_mdb INTEGER, xml_redner_id TEXT);
    CREATE TABLE mp_canonical (mp_id TEXT PRIMARY KEY, canonical_id TEXT, has_page INTEGER, accented_name TEXT);
    CREATE TABLE protocols (id TEXT PRIMARY KEY, document_number TEXT);
    CREATE TABLE votes (id TEXT PRIMARY KEY, protocol_id TEXT);
    CREATE TABLE agenda_items (id TEXT PRIMARY KEY, protocol_id TEXT);
    CREATE TABLE agenda_item_votes (agenda_item_id TEXT, vote_id TEXT);
    CREATE TABLE speeches (mp_id TEXT, protocol_id TEXT, char_count INTEGER, fraktion TEXT, sprechrolle TEXT);
    CREATE TABLE vote_members (vote_id TEXT, mp_id TEXT, party_id TEXT, vote TEXT, abweichung INTEGER);
"""


class RecipeRepresentativeTests(unittest.TestCase):
    """r1 and r3 show each person under one row of theirs, chosen by content:
    a roster row, then a speaker row, then the smallest identity_key, never
    by the hashed mps.id."""

    PERSONS = (
        # person, identity_key, display_name, is_mdb, xml_redner_id
        ("p-1", "dip:1", "Ada Lovelace, MdB, SPD", 0, None),
        ("p-1", "xml:11", "Ada Lovelace", 0, "11"),  # pregate-literal: SCHEMA_VERSION=11 an unrelated number (date, count or id), not the constant
        ("p-2", "dip:7", "Bea Zwei", 0, None),
        ("p-2", "profile:x", "Zwei, Bea", 0, None),
        ("p-3", "dip:9", "Dr. Cem Drei", 1, None),
        ("p-3", "xml:33", "Cem Drei", 0, "33"),
    )

    def rows(self, members: list[tuple[str, tuple]]) -> dict[str, dict[str, tuple]]:
        conn = sqlite3.connect(":memory:")
        conn.executescript(
            RECIPE_TABLES_SQL
            + """
            INSERT INTO parties VALUES ('spd', 'SPD');
            INSERT INTO protocols VALUES ('pp-1', '21/1');
            INSERT INTO votes VALUES ('v1', 'pp-1');
            """
        )
        for mp_id, (person, identity, name, is_mdb, xml) in members:
            conn.execute("INSERT INTO mps VALUES (?, ?, ?, ?, 'spd', ?, ?)", (mp_id, identity, person, name, is_mdb, xml))
            conn.execute("INSERT INTO mp_canonical VALUES (?, ?, 1, NULL)", (mp_id, person))
            conn.execute("INSERT INTO speeches VALUES (?, 'pp-1', 100, 'SPD', NULL)", (mp_id,))
            conn.execute("INSERT INTO vote_members VALUES ('v1', ?, 'spd', 'no', 1)", (mp_id,))
        try:
            return {
                recipe_id: {row[0]: row[1:] for row in conn.execute(data_recipes.RECIPES_BY_ID[recipe_id]["sql"])}
                for recipe_id in ("r1-meiste-reden", "r3-abweichler")
            }
        finally:
            conn.close()

    def test_the_representative_row_is_chosen_by_content_not_by_its_hashed_id(self) -> None:
        ids = [f"mp-{n}" for n in range(len(self.PERSONS))]
        forward = list(zip(ids, self.PERSONS))
        backward = list(zip(reversed(ids), self.PERSONS))[::-1]
        # Neither the id order nor the insert order may decide.
        for order, members in (("forward", forward), ("backward", backward)):
            with self.subTest(order=order):
                rows = self.rows(members)
                # The speaker row over a DIP title; identity_key over the id hash;
                # the roster row over a speaker row. Every row's Reden pool.
                self.assertEqual(rows["r1-meiste-reden"], {
                    "p-1": (21, "Ada Lovelace", "SPD", 2, 200),
                    "p-2": (21, "Bea Zwei", "SPD", 2, 200),
                    "p-3": (21, "Dr. Cem Drei", "SPD", 2, 200),
                })
                self.assertEqual(rows["r3-abweichler"], {
                    "p-1": (21, "Ada Lovelace", "SPD", 1),
                    "p-2": (21, "Bea Zwei", "SPD", 1),
                    "p-3": (21, "Dr. Cem Drei", "SPD", 1),
                })

    def test_the_personenseite_takes_its_heading_from_the_same_row(self) -> None:
        # Two roll-call style rows of one person, neither roster nor speaker:
        # the smaller identity_key (dip:1) wins although its mps.id sorts last.
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                now = pulse_store.utc_now()
                with conn:
                    spd = pulse_store.upsert_party(conn, "SPD", now)
                    dip_row = pulse_store.upsert_mp(
                        conn, now=now, display_name="Aydan Özoguz, MdB, SPD", party_id=spd,
                        identity_key=derive.mp_identity(dip_person_id="1"), dip_person_id="1",
                        occurrence_id=stable_key("contribution", "c1"))
                    profile_url = "https://example.org/oezoguz"
                    profile_row = pulse_store.upsert_mp(
                        conn, now=now, display_name="Özoguz, Aydan", party_id=spd,
                        identity_key=derive.mp_identity(profile_url=profile_url),
                        occurrence_id="fixture:" + derive.mp_identity(profile_url=profile_url), profile_url=profile_url)
                    self.assertLess(profile_row, dip_row)
                    persons = [row[0] for row in conn.execute("SELECT person_id FROM mps ORDER BY id")]
                    person_registry.merge(conn, persons)
                conn.row_factory = sqlite3.Row
                mps, _ = member_rows.collect_abgeordnete(conn)
                conn.row_factory = None
                self.assertEqual([(mp["name"], mp["has_page"]) for mp in mps], [("Aydan Özoguz", True)])
            finally:
                conn.close()


class RecipeFraktionOfTheRedeTests(unittest.TestCase):
    """r1 has one row per person and Wahlperiode, and its fraktion is what the
    counted Reden were given for, never the Fraktion of the person's record."""

    # Value: protects=every r1 row names all the groups its Reden count for in r2 (Sprechrolle, else the Rede's own Fraktion, else the record's party), the one with the most Reden first, and pools them in one row per person and Wahlperiode; fails_when=the label comes from the person's record again, a role Rede shows the Fraktion, a second group is dropped or splits the row, equal counts order by chance, or a Rede without any group is lost; why_new=the representative tests give every Rede and every record the same Fraktion; seam=none
    def test_a_row_names_what_its_reden_were_given_for(self) -> None:
        records = (  # mps.id, person, party of the record
            ("m-own", "p-own", "afd"), ("m-switch", "p-switch", "linke"), ("m-switch-2", "p-switch", None),
            ("m-minister", "p-minister", "spd"), ("m-tie", "p-tie", "spd"), ("m-none", "p-none", None),
            ("m-gap", "p-gap", None), ("m-record", "p-record", "spd"),
        )
        reden = (  # mps.id, sitting, char_count, fraktion, sprechrolle, how many
            ("m-own", "20/1", 10, "fraktionslos", None, 2),
            ("m-own", "21/1", 10, "AfD", None, 1),
            # Two records of one person: the Fraktion lost its status, then became a Gruppe.
            ("m-switch", "20/1", 10, "Die Linke", None, 2),
            ("m-switch", "20/1", 10, "fraktionslos", None, 1),
            ("m-switch-2", "20/1", 10, "Gruppe Die Linke", None, 3),
            # A role counts for the role, with or without a printed Fraktion.
            ("m-minister", "21/1", 10, None, "bundesregierung", 2),
            ("m-minister", "21/1", 10, "SPD", "bundesregierung", 1),
            ("m-minister", "21/1", 900, "SPD", None, 1),
            ("m-minister", "21/1", 10, None, "bundesrat", 1),
            # Equal counts: more Zeichen first, then the name.
            ("m-tie", "21/1", 20, "SPD", None, 1),
            ("m-tie", "21/1", 10, "FDP", None, 1),
            ("m-tie", "21/1", 10, "AfD", None, 1),
            ("m-none", "21/1", 10, None, None, 1),
            ("m-gap", "21/1", 10, "", None, 2),
            ("m-gap", "21/1", 10, "FDP", None, 1),
            ("m-record", "21/1", 10, None, None, 1),
        )
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript(RECIPE_TABLES_SQL)
        conn.executemany("INSERT INTO parties VALUES (?, ?)", [("afd", "AfD"), ("linke", "Die Linke"), ("spd", "SPD")])
        conn.executemany("INSERT INTO protocols VALUES (?, ?)", [("20/1", "20/1"), ("21/1", "21/1")])
        for mp_id, person, party in records:
            conn.execute("INSERT INTO mps VALUES (?, ?, ?, ?, ?, 0, NULL)", (mp_id, mp_id, person, person, party))
            conn.execute("INSERT INTO mp_canonical VALUES (?, ?, 1, NULL)", (mp_id, person))
        for *rede, count in reden:
            conn.executemany("INSERT INTO speeches VALUES (?, ?, ?, ?, ?)", [rede] * count)

        rows = conn.execute(data_recipes.RECIPES_BY_ID["r1-meiste-reden"]["sql"].replace("LIMIT 5", "")).fetchall()

        self.assertEqual(rows, [
            ("p-minister", 21, "p-minister", "Bundesregierung, SPD, Bundesrat", 5, 940),
            ("p-tie", 21, "p-tie", "SPD, AfD, FDP", 3, 40),
            ("p-gap", 21, "p-gap", "FDP", 3, 30),
            ("p-none", 21, "p-none", None, 1, 10),
            ("p-own", 21, "p-own", "AfD", 1, 10),
            ("p-record", 21, "p-record", "SPD", 1, 10),
            ("p-switch", 20, "p-switch", "Gruppe Die Linke, Die Linke, fraktionslos", 6, 60),
            ("p-own", 20, "p-own", "fraktionslos", 2, 20),
        ])
        self.assertEqual(sum(row[4] for row in rows), sum(count for *_, count in reden))


class AccentedNameTests(unittest.TestCase):
    """DIP's roster leaves off accents the Bundestag prints. The Personenseite's
    heading and the r1/r3 label take them from another printing of the person
    that differs by added accents only."""

    PERSONS = (
        # DIP person id, DIP titel, names the Redner lines print
        ("1", "Zada Salihovic, MdB, SPD", ("Zada Salihovi\u0107",)),
        # Both spellings on one Redner-ID: the record's own name is the unaccented one.
        ("2", "Sevim Dagdelen, MdB, SPD", ("Sevim Dagdelen", "Sevim Da\u011fdelen")),
        ("3", "Boris Mijatovi\u0107, MdB, SPD", ("Boris Mijatovic",)),
        ("4", "Achim Post (Minden), MdB, SPD", ("Achim Post",)),
        ("5", "Adis Ahmetovic, MdB, SPD", ("Adis Ahmetovic",)),
    )
    # The accent only in the roll call's "surname, given name", on the one
    # member record that also prints the name without it.
    VOTER = ("5", ("Ahmetovic, Adis", "Ahmetović, Adis"))

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = self.tmp / "pulse.sqlite"
        patcher = mock.patch.object(b.build_revision, "authored_inputs_problem", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        conn = pulse_store.connect(self.db_path)
        try:
            pulse_store.initialize(conn)
            now = pulse_store.utc_now()
            with conn:
                party = pulse_store.upsert_party(conn, "SPD", now)
                conn.execute(
                    """INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)
                       VALUES ('p1', ?, '2025-06-01', 't', '{}', ?, ?)""",
                    ("21/1", now, now))  # pregate-literal: SCHEMA_VERSION=21 the Wahlperiode of 21/1, not the schema
                conn.execute(
                    """INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)
                       VALUES ('ai1', 'p1', 1, 'T1', 'TOP', ?, ?)""", (now, now))
                sequence = 0
                for dip_id, titel, printed in self.PERSONS:
                    identity = derive.mp_identity(dip_person_id=dip_id)
                    pulse_store.upsert_mp(
                        conn, now=now, display_name=titel, party_id=party, dip_person_id=dip_id, is_mdb=True,
                        identity_key=identity, occurrence_id=f"fixture:dip:{dip_id}")
                    redner = f"1100000{dip_id}"
                    for name in printed:
                        sequence += 1
                        speaker = pulse_store.upsert_mp(
                            conn, now=now, display_name=name, party_id=party, xml_redner_id=redner,
                            identity_key=derive.mp_identity(xml_redner_id=redner),
                            occurrence_id=f"fixture:xml:{redner}:{sequence}")
                        conn.execute(
                            """INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, page,
                               paragraph_count, char_count, text, snippet, created_at, updated_at)
                               VALUES (?, 'p1', 'ai1', ?, ?, ?, 1, 1, 50, 'x', 'x', ?, ?)""",
                            (f"speech-{sequence}", f"R{sequence}", sequence, speaker, now, now))
                dip_id, printed = self.VOTER
                url = f"https://www.bundestag.de/abgeordnete/biografien/A/voter-{dip_id}"
                for number, name in enumerate(printed, 1):
                    voter = pulse_store.upsert_mp(
                        conn, now=now, display_name=name, party_id=party, profile_url=url,
                        identity_key=derive.mp_identity(profile_url=url),
                        occurrence_id=f"fixture:vote:{dip_id}:{number}")
                    conn.execute("INSERT INTO votes(id, protocol_id, top_link_step, created_at, updated_at) "
                                 "VALUES (?, 'p1', 'none', ?, ?)", (f"vote-{number}", now, now))
                    conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, vote) VALUES (?, ?, ?, 'yes')",
                                 (f"vote-{number}", voter, party))
            conn.execute("INSERT INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                         (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]),
                          pulse_store.protocol_cut.CUT_RULE_VERSION))
            person_registry.reconcile(conn)
            conn.commit()
        finally:
            conn.close()

    def collect(self) -> list[dict]:
        conn = pulse_store.connect(self.db_path)
        try:
            return member_rows.collect_abgeordnete(conn)[0]
        finally:
            conn.close()

    def exported(self) -> tuple[dict, sqlite3.Connection]:
        exports = self.tmp / "exports"
        manifest = data_export.export_distribution_data(
            self.db_path, exports, license_text="", commit="abc123")
        raw = self.tmp / "unpacked.sqlite"
        with gzip.open(exports / manifest["generation"] / manifest["files"][0]["name"], "rb") as src, raw.open("wb") as dst:
            dst.write(src.read())
        dist = sqlite3.connect(raw)
        self.addCleanup(dist.close)
        return manifest, dist

    # Value: protects=a heading shows the accents the protocols print and the r1 label is that heading plus DIP's tail, in the rows shown and in the published SQL; fails_when=either side keeps DIP's spelling, reads only the speaker record's representative name, strips an accent the roster has or drops a Wahlkreiszusatz; why_new=the representative tests fix which row names a person, none that its accents can come from another printing; seam=none
    def test_the_heading_and_the_recipe_label_take_the_accents_the_protocols_print(self) -> None:
        pages = {mp["name"] for mp in self.collect()}
        self.assertEqual(pages, {"Zada Salihovi\u0107", "Sevim Da\u011fdelen", "Boris Mijatovi\u0107", "Achim Post (Minden)",
                                 "Adis Ahmetovi\u0107"})

        manifest, dist = self.exported()
        expected = {
            "Zada Salihovi\u0107, MdB, SPD", "Sevim Da\u011fdelen, MdB, SPD",
            "Boris Mijatovi\u0107, MdB, SPD", "Achim Post (Minden), MdB, SPD",
            "Adis Ahmetovi\u0107, MdB, SPD",
        }
        r1 = next(r for r in manifest["recipes"] if r["id"] == "r1-meiste-reden")
        self.assertEqual({row["display_name"] for row in r1["rows"]}, expected)
        # The published SQL gives the same rows on the published file alone.
        self.assertEqual({row[2] for row in dist.execute(r1["sql"])}, expected)
        # Only a person whose accents come from another printing has the column;
        # every row of that person has it, and mps keeps the source spelling.
        self.assertEqual(
            sorted(dist.execute("SELECT DISTINCT canonical_id, accented_name FROM mp_canonical WHERE accented_name IS NOT NULL").fetchall(), key=lambda r: r[1]),
            sorted(((dist.execute("SELECT person_id FROM mps WHERE display_name = ?", (titel,)).fetchone()[0], accented)
                    for titel, accented in (("Adis Ahmetovic, MdB, SPD", "Adis Ahmetovi\u0107, MdB, SPD"),
                                            ("Sevim Dagdelen, MdB, SPD", "Sevim Da\u011fdelen, MdB, SPD"),
                                            ("Zada Salihovic, MdB, SPD", "Zada Salihovi\u0107, MdB, SPD"))), key=lambda r: r[1]))
        self.assertEqual(dist.execute(
            "SELECT COUNT(*) FROM mp_canonical GROUP BY canonical_id HAVING COUNT(DISTINCT accented_name IS NULL) > 1").fetchall(), [])

    # Value: protects=a stale roster record, which the recipes cannot see, gives a live person's heading no spelling, so page and recipe agree; fails_when=collect_abgeordnete reads spellings from records without an mps row beside live ones; why_new=only heading code reads stale roster evidence, and no test compared the two labels for such a person; seam=a person_records row without an mps row, as a refreshed roster that dropped the member leaves it
    def test_a_stale_roster_record_gives_a_live_person_no_spelling(self) -> None:
        conn = pulse_store.connect(self.db_path)
        try:
            with conn:
                person = conn.execute("SELECT person_id FROM mps WHERE display_name = 'Boris Mijatovic'").fetchone()[0]
                conn.execute("DELETE FROM mps WHERE person_id = ? AND is_mdb = 1", (person,))
                conn.execute("UPDATE person_records SET evidence_json = ? WHERE id NOT IN (SELECT id FROM mps) AND person_id = ?",
                             (json.dumps({"display_name": "Boris Mijatovi\u0107, MdB, SPD", "party": "SPD", "ever_mdb": True}), person))
        finally:
            conn.close()
        names = {mp["name"] for mp in self.collect()}
        self.assertIn("Boris Mijatovic", names)
        self.assertNotIn("Boris Mijatovi\u0107", names)

    # Value: protects=an accent-only change to a label never changes who is in r3's published five; fails_when=r3 breaks a tie by the accented label, which SQLite sorts after every unaccented letter ("Dağdelen" after "Dal"); why_new=the end-to-end fixture has no vote data, so r3's order was never run with an accented label; seam=the recipe SQL on the tables it reads
    def test_an_accented_label_does_not_move_r3s_tie_break(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.executescript(
            "CREATE TABLE mps(id TEXT, person_id TEXT, display_name TEXT, party_id TEXT, is_mdb INTEGER,"
            " xml_redner_id TEXT, identity_key TEXT);"
            "CREATE TABLE mp_canonical(mp_id TEXT, canonical_id TEXT, accented_name TEXT);"
            "CREATE TABLE parties(id TEXT, name TEXT);"
            "CREATE TABLE protocols(id TEXT, document_number TEXT);"
            "CREATE TABLE votes(id TEXT, protocol_id TEXT);"
            "CREATE TABLE agenda_items(id TEXT, protocol_id TEXT);"
            "CREATE TABLE agenda_item_votes(vote_id TEXT, agenda_item_id TEXT);"
            "CREATE TABLE vote_members(vote_id TEXT, mp_id TEXT, party_id TEXT, abweichung INTEGER);"
            "INSERT INTO parties VALUES ('spd', 'SPD');"
            "INSERT INTO protocols VALUES ('p1', '21/1');"
            "INSERT INTO votes VALUES ('v1', 'p1');")
        people = (("Anna Abel", None), ("Bert Bauer", None), ("Carl Cramer", None), ("Dora Dach", None),
                  ("Sevim Dal", None), ("Sevim Dagdelen", "Sevim Dağdelen"))
        for number, (name, accented) in enumerate(people, 1):
            conn.execute("INSERT INTO mps VALUES (?, ?, ?, 'spd', 1, NULL, ?)", (f"m{number}", f"p-{number}", name, f"k{number}"))
            conn.execute("INSERT INTO mp_canonical VALUES (?, ?, ?)", (f"m{number}", f"p-{number}", accented))
            conn.execute("INSERT INTO vote_members VALUES ('v1', ?, 'spd', 1)", (f"m{number}",))
        recipe = next(r for r in data_recipes.RECIPES if r["id"] == "r3-abweichler")
        rows = conn.execute(recipe["sql"]).fetchall()
        conn.close()
        self.assertEqual([row[2] for row in rows],
                         ["Anna Abel", "Bert Bauer", "Carl Cramer", "Dora Dach", "Sevim Dağdelen"])

    # Value: protects=only added accents change a name; fails_when=the rule folds the diaeresis, drops an accent the label has, misses a roll call's "surname, given name", takes a title, a bracket or another surname, or depends on the order of the printings; why_new=the end-to-end test holds five persons, not the refusals; seam=none
    def test_only_added_accents_change_a_label(self) -> None:
        cases = (
            ("Aniko Glogowski-Merten, MdB, FDP", ["Anik\u00f3 Merten", "Anik\u00f3 Glogowski-Merten"],
             "Anik\u00f3 Glogowski-Merten, MdB, FDP"),
            ("Ana-Maria Trasnea", ["Ana-Maria Tr\u0103snea"], "Ana-Maria Tr\u0103snea"),
            # A decomposed printing comes out composed.
            ("Zada Salihovic", ["Zada Salihovic\u0301"], "Zada Salihovi\u0107"),
            # The accented spelling with the most accents.
            ("Aydan Ozoguz", ["Aydan Ozo\u011fuz", "Aydan \u00d3zo\u011fuz"], "Aydan \u00d3zo\u011fuz"),
            ("Bea Muller", ["Bea M\u00fcller"], None),
            ("Boris Mijatovi\u0107", ["Boris Mijatovic"], None),
            ("Zo\u00e9 Kovac", ["Zoe Kova\u010d"], None),
            ("Zo\u00e9 Test", ["Zoe\u0301 Test"], None),
            # The roll call prints "surname, given name"; it is read in the
            # label's order, and a label in that order still reads it as printed.
            ("Zada Salihovic", ["Salihovi\u0107, Zada"], "Zada Salihovi\u0107"),
            ("Salihovic, Zada", ["Salihovi\u0107, Zada"], "Salihovi\u0107, Zada"),
            ("Zada Salihovic", ["Zada, Salihovi\u0107"], None),
            ("Zada Salihovic", ["Salihovi\u0107, Dr. Zada"], None),
            ("Zada Salihovic", ["Dr. Zada Salihovi\u0107"], None),
            ("Achim Post (Minden)", ["Achim Post"], None),
            ("Aniko Glogowski-Merten", ["Anik\u00f3 Merten"], None),
            ("Zada Salihovic", [], None),
            ("", ["\u0301"], None),
        )
        for label, printed, expected in cases:
            with self.subTest(label=label, printed=printed):
                self.assertEqual(person_registry.accented_label(label, printed), expected)
                self.assertEqual(person_registry.accented_label(label, printed[::-1]), expected)
        # Two spellings with one accent each: one of them, whatever the order.
        either = ["Ana Tr\u0103snea", "Ana Tr\u00e2snea"]
        self.assertEqual(person_registry.accented_label("Ana Trasnea", either),
                         person_registry.accented_label("Ana Trasnea", either[::-1]))
        # A DIP titel in another printing is read without its tail.
        self.assertEqual(person_registry.accented_label("Zada Salihovic", ["Zada Salihovi\u0107, MdB, SPD"]), "Zada Salihovi\u0107")
