"""The start guides README.de.md and README.en.md of an export (scripts/start_guide.py)."""
from __future__ import annotations

import dataclasses
import re
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import _daten_fixture
import data_export
import member_rows
import data_manifest
from render.pages import daten
import persist_store as pulse_store
import release_changes
import start_guide
import update_store


def sql_blocks(text: str) -> list[str]:
    return re.findall(r"^```sql\n(.*?)\n```$", text, flags=re.MULTILINE | re.DOTALL)


class RenderTests(unittest.TestCase):
    VALUES = {"tag": "2027.1", "speeches": 61786}

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE t (name TEXT, n INTEGER)")
        self.conn.executemany("INSERT INTO t VALUES (?, ?)", [("a|b", 1234), (None, 2)])

    def render(self, text: str, language: str = "de") -> str:
        return start_guide.render(text, language, self.VALUES, self.conn)

    # Value: protects=a guide states the export's own figures in the notation of its language;
    #   fails_when=a figure is typed in, or printed with the other language's separator; seam=none
    def test_figures_follow_the_language(self) -> None:
        self.assertEqual("61.786 Reden, 2027.1\n", self.render("{{speeches}} Reden, {{tag}}\n"))
        self.assertEqual("61,786 speeches\n", self.render("{{speeches}} speeches\n", "en"))

    # Value: protects=the table under a query is what that query returns on the exported data;
    #   fails_when=results are typed, a pipe breaks the row, or an empty field reads "None"; seam=none
    def test_a_result_is_the_answer_of_the_query_above_it(self) -> None:
        text = self.render("```sql\nSELECT name, n FROM t ORDER BY n DESC;\n```\n\n{{result}}\n")
        self.assertIn("| name | n |\n| --- | ---: |\n| a\\|b | 1234 |\n|  | 2 |\n", text)
        self.assertIn("SELECT name, n FROM t ORDER BY n DESC;", text)

    def test_a_query_without_rows_says_so(self) -> None:
        text = "```sql\nSELECT name FROM t WHERE n = 0;\n```\n\n{{result}}\n"
        self.assertIn("*Keine Zeile in diesem Export.*", self.render(text))
        self.assertIn("*No row in this export.*", self.render(text, "en"))

    # Value: protects=a guide with a broken marker or query stops the export instead of reaching a reader;
    #   fails_when=an unknown marker, a result without a query, a query without its result or an SQL error passes; seam=none
    def test_a_broken_guide_is_refused(self) -> None:
        for text, message in (
            ("{{spechees}}", "spechees"),
            ("{{ speeches }}", "marker"),
            ("{{result}}", "query"),
            ("```sql\nSELECT 1;\n```\n\nNothing here.\n", "query"),
            ("```sql\nSELECT nope FROM t;\n```\n\n{{result}}\n", "nope"),
        ):
            with self.subTest(text=text), self.assertRaisesRegex(RuntimeError, message):
                self.render(text)


class ExportedGuideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = self.tmp / "pulse.sqlite"
        _daten_fixture.seed_store(self.db_path)
        conn = pulse_store.connect(self.db_path)
        try:
            _, self.lookup = member_rows.collect_abgeordnete(conn)
        finally:
            conn.close()

    def export(self) -> tuple[dict, Path]:
        manifest = data_export.export_distribution_data(
            self.db_path, self.tmp / "exports", mp_lookup=self.lookup, readiness={}, license_text="", commit="abc123")
        return manifest, self.tmp / "exports" / manifest["generation"]

    # Value: protects=every download holds both guides, listed and hashed like its other files;
    #   fails_when=a guide is missing, untyped or carries an unfilled marker; seam=none
    def test_every_export_holds_both_guides(self) -> None:
        manifest, folder = self.export()
        listed = {file["name"]: file for file in manifest["files"] if file["kind"] == "guide"}
        self.assertEqual({"README.de.md", "README.en.md"}, set(listed))
        for name, file in listed.items():
            text = (folder / name).read_text(encoding="utf-8")
            self.assertEqual(file["sha256"], data_manifest.hash_file(folder / name))
            self.assertNotIn("{{", text)
            self.assertIn(f"{manifest['protocols']['count']} S" if name == "README.de.md" else f"{manifest['protocols']['count']} s", text)
        broken = {**manifest, "files": [file for file in manifest["files"] if file["name"] != "README.en.md"]}
        with self.assertRaisesRegex(RuntimeError, "guide"):
            data_manifest.validate_manifest(broken, "x")

    # Value: protects=DATA.md opens with what a reader needs first and still holds every checksum;
    #   fails_when=hashes come before the guide, or the contents list names a section that is not there; seam=none
    def test_data_md_opens_with_the_guide_and_ends_with_the_checksums(self) -> None:
        manifest, folder = self.export()
        codebook = (folder / "DATA.md").read_text(encoding="utf-8")
        opening = codebook[:codebook.index("## Gespeicherte Abdeckung je Wahlperiode")]
        self.assertIn("Welche Tabelle beantwortet welche Frage?", opening)
        self.assertIn("Was man daraus nicht schließen darf", opening)
        self.assertNotRegex(opening, r"[0-9a-f]{64}")
        self.assertLess(codebook.index("## Diesen Export zitieren"), codebook.index("## Dateien und Verwendung"))
        for file in manifest["files"]:
            if file["name"] != "DATA.md":
                self.assertIn(file["sha256"], codebook)
        self.assertIn("Dateiliste, Prüfsummen und Build stehen am Ende unter „Dateien und Verwendung“", opening)
        last = codebook[codebook.index("\n## Dateien und Verwendung\n") + 1:]
        self.assertNotIn("\n## ", last)
        self.assertIn(manifest["inputs_hash"], last)
        contents = re.findall(r"^- \[(.+?)\]\(#(.+?)\)", codebook, flags=re.MULTILINE)
        headings = re.findall(r"^## (.+)$", codebook, flags=re.MULTILINE)
        self.assertEqual([title for title, _ in contents], headings)

    # Value: protects=a changed guide runs a held update again, like every other text of DATA.md;
    #   fails_when=a codebook input is added and update_store.CHECKED_INPUTS is not; seam=none
    def test_an_update_checks_every_text_of_the_codebook(self) -> None:
        for path in data_manifest.CODEBOOK_INPUT_FILES.values():
            with self.subTest(path=path):
                self.assertTrue(any(path == checked or path.startswith(f"{checked}/") for checked in update_store.CHECKED_INPUTS))

    # Value: protects=a reader finds the guides from the release text and from the Daten page;
    #   fails_when=either names only DATA.md; seam=none
    def test_the_release_text_and_the_daten_page_name_the_guides(self) -> None:
        manifest, _ = self.export()
        release = "\n".join(release_changes.file_guide(manifest["files"], "Zitat"))
        page = daten.render_daten_downloads(manifest, data_base_url="https://dl.example.org/x/")
        for name in ("README.de.md", "README.en.md"):
            self.assertIn(f"`{name}`", release)
            self.assertIn(f'href="https://dl.example.org/x/{name}"', page)

    # Value: protects=both languages publish the same three queries;
    #   fails_when=one guide's SQL is corrected and the other's is not; seam=none
    def test_both_guides_hold_the_same_queries(self) -> None:
        german, english = (sql_blocks((data_manifest.REPO_ROOT / data_manifest.CODEBOOK_INPUT_FILES[field]).read_text(encoding="utf-8"))
                           for field in ("guide_de", "guide_en"))
        self.assertEqual(3, len(german))
        self.assertEqual(german, english)

    # Value: protects=a guide whose query fails on the exported tables stops the export and leaves the last one in place;
    #   fails_when=a renamed column ships a guide with a broken query; seam=none
    def test_a_guide_that_does_not_run_stops_the_export(self) -> None:
        inputs = data_export._read_codebook_inputs()
        query = "```sql\nSELECT gone FROM speeches;\n```\n\n{{result}}\n"
        broken = dataclasses.replace(inputs, guide_de=query, guide_en=query)
        with mock.patch.object(data_export, "_read_codebook_inputs", return_value=broken), self.assertRaisesRegex(RuntimeError, "README.de.md.*gone"):
            self.export()

    # Value: protects=an export never publishes different queries in its two languages;
    #   fails_when=only the unit suite compares them, so an export from an edited checkout ships both; seam=none
    def test_guides_with_different_queries_stop_the_export(self) -> None:
        inputs = data_export._read_codebook_inputs()
        edited = dataclasses.replace(inputs, guide_en=inputs.guide_en.replace("vote_id = '1050'", "vote_id = '1051'"))
        self.assertNotEqual(inputs.guide_en, edited.guide_en)
        with mock.patch.object(data_export, "_read_codebook_inputs", return_value=edited), self.assertRaisesRegex(RuntimeError, "same queries"):
            self.export()


class GuideValueTests(unittest.TestCase):
    """The figures of a guide, from a manifest whose every count differs."""

    @staticmethod
    def values(language: str, *cut: dict, speeches_21: int = 900) -> dict:
        return data_export._guide_values({
            "tag": "2027.1", "commit": "abc", "generation": "g-1", "recipes": [{}] * 10, "votes": {"count": 742},
            "protocols": {"count": 813, "from": "2013-10-22", "to": "2026-12-11"},
            "tables": [{"name": "votes", "rows": 742}, {"name": "speeches", "rows": 61786}],
            "files": [{"name": "open-parlament-2027.1.sqlite.gz", "unpacked_bytes": 1179648000}],
            "coverage": {"wahlperioden": [{"wp": "21", "sittings": 1, "date_from": "2025-03-25", "date_to": "2026-12-11", "speeches": speeches_21}], "cut_protocols": {
                "by_wahlperiode": list(cut),
                "by_zusammenschluss": [row for row in (
                    {"wp": "20", "zusammenschluss": "SPD", "reden_stored": 100, "reden_missing": 100},
                    {"wp": "21", "zusammenschluss": "SPD", "reden_stored": 600, "reden_missing": 40},
                    {"wp": "21", "zusammenschluss": None, "reden_stored": 300, "reden_missing": 60})
                    if row["wp"] in {cell["wp"] for cell in cut}]}}}, language)

    @staticmethod
    def cut(wp: str, sittings: int, unindexed: int = 0, reden: int = 0, zu_protokoll: int = 0, unplaced_reden: int = 0) -> dict:
        return {"wp": wp, "sittings": sittings, "unindexed": unindexed, "reden": reden, "zu_protokoll": zu_protokoll,
                "unplaced_reden": unplaced_reden}

    # Value: protects=each figure of the guide is the one its sentence names; fails_when=a marker takes a neighbour's count; seam=none
    def test_each_figure_is_its_own(self) -> None:
        values = self.values("de", self.cut("20", 11, reden=389, zu_protokoll=148), self.cut("21", 22, reden=786, zu_protokoll=284))
        self.assertEqual((61786, 813, 742, 10, 33, 22), tuple(
            values[name] for name in ("speeches", "sittings", "votes", "recipes", "cut_sittings", "cut_sittings_21")))
        self.assertIn(" 1.175 Reden und 432 zu Protokoll", values["cut_missing"])
        self.assertNotIn("mindestens", values["cut_missing"])
        self.assertEqual("10,0 %, je Fraktion verschieden hoch", values["cut_share_21"])

    # Value: protects=a count DIP has only in part reads as a floor, and one it does not have yet as unknown;
    #   fails_when=an unindexed sitting counts as zero missing speeches; seam=none
    def test_a_partial_count_is_a_floor_and_a_missing_one_unknown(self) -> None:
        indexed = self.cut("20", 11, reden=389, zu_protokoll=148)
        partly = self.values("en", indexed, self.cut("21", 2, unindexed=1, reden=5))["cut_missing"]
        self.assertIn("at least 394 speeches and at least 148 speeches submitted in writing", partly)
        unplaced = self.values("en", self.cut("20", 1, reden=7, zu_protokoll=3, unplaced_reden=2))["cut_missing"]
        self.assertIn("at least 7 speeches and 3 speeches submitted in writing", unplaced)
        for language, unknown in (("de", "nicht bekannt"), ("en", "not known")):
            text = self.values(language, self.cut("21", 2, unindexed=2))["cut_missing"]
            self.assertIn(unknown, text)
        self.assertEqual("not yet known", self.values("en", self.cut("21", 2, unindexed=1, reden=5))["cut_share_21"])
        for language in ("de", "en"):
            text = self.values(language, self.cut("21", 2, unindexed=2))["cut_missing"]
            self.assertNotRegex(text, r"\d")

    # Value: protects=an export without the 21. Wahlperiode gives no share of its Reden; fails_when=no Reden at all read as
    #   "0 % are missing"; seam=none
    def test_the_share_needs_reden_of_the_wahlperiode(self) -> None:
        self.assertEqual("0%", self.values("en")["cut_share_21"])
        self.assertEqual("kein Wert, weil der Datensatz keine enthält", self.values("de", speeches_21=0)["cut_share_21"])
        self.assertEqual("no figure, because the dataset holds none", self.values("en", speeches_21=0)["cut_share_21"])


if __name__ == "__main__":
    unittest.main()
