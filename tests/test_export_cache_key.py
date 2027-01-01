"""When an export is reused (docs/plans/export-gaps.md): what its key covers, and what happens when the revision alone moved."""
from __future__ import annotations

import csv
import gzip
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import _daten_fixture
import _support  # noqa: F401
import data_export
import data_manifest
import data_recipes
import import_closure
import member_rows
import persist_store
import person_registry

SCRIPTS = Path(data_export.__file__).parent

#: Read before every export, a reused one included, only to refuse a store that was built with another version of them
#: (``persist_store.require_current_speech_rules``): they shape no file, so the key leaves them out.
STORE_CHECKS = {"scripts/reviewed_units.json", "scripts/reviewed_end_times.json"}

# Runs a whole export in an interpreter of its own and reports what that read of the repository.
PROBE = """
import json, sys
from pathlib import Path
root, store, exports = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
opened = set()
def watch(event, arguments):
    if event == "open" and isinstance(arguments[0], (str, bytes)):
        opened.add(arguments[0] if isinstance(arguments[0], str) else arguments[0].decode())
sys.addaudithook(watch)
import data_export
data_export.export_distribution_data(store, exports)
def below(path):
    path = Path(path).resolve()
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else None
modules = {below(module.__file__) for module in list(sys.modules.values()) if getattr(module, "__file__", None)}
files = {below(path) for path in opened if not path.endswith((".py", ".pyc")) and "__pycache__" not in path}
print(json.dumps({"modules": sorted(modules - {None}), "files": sorted(files - {None})}))
"""


class ExportCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.store, self.exports = self.tmp / "store.sqlite", self.tmp / "site" / "exports"
        _daten_fixture.seed_store(self.store)
        conn = persist_store.connect(self.store)
        try:
            self.lookup = member_rows.collect_abgeordnete(conn)[1]
        finally:
            conn.close()

    def export(self, **changes):
        return data_export.export_distribution_data(self.store, self.exports, **{"mp_lookup": self.lookup, "commit": None, **changes})

    def folder(self, manifest) -> Path:
        return self.exports / manifest["generation"]


class CacheKeyTests(ExportCase):
    #: Every argument that shapes a file, with a value that differs from ``export``'s.
    SHAPING = {
        "recipes": data_recipes.RECIPES[:-1],
        "mp_lookup": {},
        "readiness": {"votes": "ready"},
        "tag": "2026.11.01",
        "license_text": "CC BY 4.0",
        "issues_url": "https://example.org/issues",
        "commit": "0123456789ab",
    }
    #: ``database_path`` is keyed by the store's hash; the others say where to write and whether to look.
    OTHER = {"database_path", "exports_dir", "force"}

    # Value: protects=without git, every argument that shapes a file writes a new export when it changes; fails_when=one is
    #   missing from the key (mp_lookup, which sets mp_canonical.has_page, was) or a new argument is in neither list;
    #   seam=export_distribution_data
    def test_every_argument_that_shapes_a_file_is_in_the_key(self) -> None:
        self.assertEqual(set(inspect.signature(data_export.export_distribution_data).parameters), set(self.SHAPING) | self.OTHER)
        for name, value in self.SHAPING.items():
            with self.subTest(argument=name):
                first = self.export()
                changed = {name: value, **({"commit": "0123456789ab"} if name == "tag" else {})}
                with mock.patch.object(data_export.build_revision, "authored_inputs_problem", return_value=None), \
                        mock.patch.object(persist_store, "untyped_documents", return_value=[]):
                    self.assertNotEqual(self.export(**changed)["generation"], first["generation"])

    # Value: protects=the order in which the caller lists the persons, and ids it lists twice, write no new export;
    #   fails_when=the lookup itself is hashed; seam=export_distribution_data
    def test_the_same_persons_in_another_order_reuse_the_export(self) -> None:
        first = self.export()
        turned = {**dict(reversed(self.lookup.items())), "another name": next(iter(self.lookup.values()))}
        self.assertEqual(self.export(mp_lookup=turned), first)

    # Value: protects=without git, an edit to any module the exporter runs forces a new export, and one to the pages or the
    #   build CLI does not; fails_when=the code is a list kept by hand again, or all of scripts/ is hashed;
    #   seam=a copy of scripts/ read by a fresh interpreter
    def test_an_edit_moves_the_code_hash_only_where_the_exporter_runs(self) -> None:
        scripts = self.tmp / "scripts"
        shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))

        def code_hash() -> str:
            return subprocess.run([sys.executable, "-B", "-c", "import data_export; print(data_export.exporter_sha256())"],
                                  cwd=scripts, check=True, capture_output=True, text=True).stdout.strip()

        def after_edit(name: str) -> str:
            with (scripts / name).open("a") as module:
                module.write("# an edit\n")
            return code_hash()

        seen = code_hash()
        for name in ("build_site.py", "render/pages/daten.py", "validate_store_gate.py"):
            with self.subTest(outside=name):
                self.assertEqual(after_edit(name), seen)
        for name in ("data_export.py", "data_manifest.py", "data_recipes.py", "member_rows.py", "start_guide.py", "facts.py",
                     "stable_ids.py", "render/common.py"):
            with self.subTest(inside=name):
                before, seen = seen, after_edit(name)
                self.assertNotEqual(seen, before)

    # Value: protects=an input the exporter gains later is noticed: a module it loads that the import statements do not
    #   show, or a file of the repository it reads that no authored input names; fails_when=either appears and the key does
    #   not hold it; seam=a whole export in a fresh interpreter; no_claim=inputs outside the repository
    def test_an_export_reads_nothing_of_the_repository_that_the_key_leaves_out(self) -> None:
        run = subprocess.run([sys.executable, "-B", "-c", PROBE, str(data_manifest.REPO_ROOT), str(self.store), str(self.exports)],
                             cwd=SCRIPTS, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        read = json.loads(run.stdout)
        hashed = {f"scripts/{file}" for file in import_closure.closure("data_export", import_closure.read_sources(SCRIPTS))}
        self.assertIn("scripts/data_export.py", read["modules"])
        self.assertEqual(set(read["modules"]) - hashed, set())
        self.assertEqual(set(read["files"]) - STORE_CHECKS,
                         {*data_manifest.CODEBOOK_INPUT_FILES.values(), "scripts/person_corrections.json"})

    # Value: protects=person_overview follows the reviewed person corrections, so an edit there writes a new export;
    #   fails_when=the file leaves the key again; why_new=neither the revision-free key nor TODOS.md knew that the export
    #   reads it; seam=export_distribution_data
    def test_an_edit_to_the_person_corrections_writes_a_new_export(self) -> None:
        first = self.export()
        edited = self.tmp / "person_corrections.json"
        edited.write_bytes(person_registry.CORRECTIONS_PATH.read_bytes() + b"\n")
        with mock.patch.object(person_registry, "CORRECTIONS_PATH", edited):
            self.assertNotEqual(self.export()["generation"], first["generation"])

    # Value: protects=an edit to any authored input writes a new export without git; fails_when=one of the seven leaves the
    #   key; seam=export_distribution_data
    def test_an_edit_to_each_authored_input_writes_a_new_export(self) -> None:
        for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
            (self.tmp / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(data_manifest.REPO_ROOT / relative, self.tmp / relative)
        with mock.patch.object(data_manifest, "REPO_ROOT", self.tmp):
            for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
                with self.subTest(file=relative):
                    first = self.export()
                    with (self.tmp / relative).open("a") as file:
                        file.write("\n")
                    self.assertNotEqual(self.export()["generation"], first["generation"])

    # Value: protects=a generation's name stands for its bytes: another SQLite, zlib or Python writes other files;
    #   fails_when=the versions leave the key; seam=export_distribution_data
    def test_another_sqlite_zlib_or_python_writes_a_new_export(self) -> None:
        for module, name in ((data_export.sqlite3, "sqlite_version"), (data_export.zlib, "ZLIB_RUNTIME_VERSION"), (sys, "version")):
            with self.subTest(name):
                first = self.export()
                with mock.patch.object(module, name, f"{getattr(module, name)} other"):
                    self.assertNotEqual(self.export()["generation"], first["generation"])


class RevisionTests(ExportCase):
    A, B = "aaaaaaaaaaaa", "bbbbbbbbbbbb-dirty-01234567"
    DATA_KINDS = {"sqlite", "table_csv", "recipe_csv", "license"}

    def files(self, manifest) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in self.folder(manifest).iterdir()}

    def without_time(self, manifest) -> dict:
        return {key: value for key, value in manifest.items() if key != "generated_at"}

    # Value: protects=when the revision alone moved, no data file is written again, and DATA.md, both guides and the
    #   manifest are those a full export at that revision gives; fails_when=the export runs in full, or a text keeps the
    #   old revision, generation or hash; seam=export_distribution_data
    def test_a_revision_that_moves_alone_rewrites_the_texts_only(self) -> None:
        first = self.export(commit=self.A)
        inodes = {path.name: path.stat().st_ino for path in self.folder(first).iterdir()}
        with mock.patch.object(data_export, "_run_export", side_effect=AssertionError("a full export")):
            moved = self.export(commit=self.B)
        self.assertEqual(moved["commit"], self.B)
        self.assertNotEqual(moved["generation"], first["generation"])
        self.assertEqual([path.name for path in self.exports.glob("g-*")], [moved["generation"]])
        kept = {path.name for path in self.folder(moved).iterdir() if path.stat().st_ino == inodes[path.name]}
        self.assertEqual(kept, {file["name"] for file in moved["files"] if file["kind"] in self.DATA_KINDS})
        self.assertEqual(data_manifest.open_export(self.exports).file_problems(), [])
        self.assertEqual(data_manifest.open_export(self.exports).manifest, moved)
        texts = self.files(moved)
        for name in ("DATA.md", "README.de.md", "README.en.md"):
            self.assertIn(f"evision {self.B}", texts[name].decode())
            self.assertNotIn(self.A, texts[name].decode())
        self.assertEqual(self.export(commit=self.B), moved)  # and this one is reused
        full = self.export(commit=self.B, force=True)
        self.assertEqual(self.files(full), texts)
        self.assertEqual(self.without_time(full), self.without_time(moved))
        self.assertEqual(list(full), list(moved))

    # Value: protects=the manifest of a moved revision is dated by its own writing and holds the store's present file time,
    #   so the next build need not hash the store; fails_when=either is carried over from the previous manifest;
    #   seam=export_distribution_data; no_claim=source_bytes, which cannot move while the store's hash stays
    def test_a_revision_that_moves_alone_dates_its_manifest_anew(self) -> None:
        first = self.export(commit=self.A)
        os.utime(self.store, ns=(first["source_mtime_ns"] + 10**9,) * 2)
        with mock.patch.object(data_export, "_run_export", side_effect=AssertionError("a full export")):
            moved = self.export(commit=self.B)
        self.assertGreater(datetime.fromisoformat(moved["generated_at"]), datetime.fromisoformat(first["generated_at"]))
        self.assertEqual(moved["source_mtime_ns"], self.store.stat().st_mtime_ns)

    # Value: protects=a file system without hard links still gets a whole export; fails_when=a refused link ends the build
    #   or leaves a file out; seam=export_distribution_data
    def test_a_revision_that_moves_alone_copies_where_linking_fails(self) -> None:
        self.export(commit=self.A)
        with mock.patch.object(data_manifest.os, "link", side_effect=OSError("not supported")), \
                mock.patch.object(data_export, "_run_export", side_effect=AssertionError("a full export")):
            moved = self.export(commit=self.B)
        self.assertEqual(moved["commit"], self.B)
        self.assertEqual(data_manifest.open_export(self.exports).file_problems(), [])

    # Value: protects=a checkout that gains or loses git keeps its data files too; fails_when=no previous commit reads as
    #   another input; seam=export_distribution_data
    def test_a_revision_that_appears_or_goes_moves_alone(self) -> None:
        self.export(commit=None)
        with mock.patch.object(data_export, "_run_export", side_effect=AssertionError("a full export")):
            self.assertEqual(self.export(commit=self.A)["commit"], self.A)
            self.assertIsNone(self.export(commit=None)["commit"])

    # Value: protects=a data file that was damaged since is never given a fresh manifest, whatever its kind and though its
    #   size fits; fails_when=the revision path trusts sizes, as the plain reuse does for the large files;
    #   seam=export_distribution_data
    def test_a_damaged_data_file_costs_a_full_export(self) -> None:
        for kind in sorted(self.DATA_KINDS):
            with self.subTest(kind=kind):
                manifest = self.export(commit=self.A)
                name = next(file["name"] for file in manifest["files"] if file["kind"] == kind)
                path = self.folder(manifest) / name
                content = path.read_bytes()
                path.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))
                self.export(commit=self.B)
                self.assertEqual(data_manifest.open_export(self.exports).file_problems(), [])

    # Value: protects=a datenstand.json that lost a value the texts print costs a full export when the revision moves, as
    #   every other damage does, not a traceback in each build until --force-export; fails_when=the revision path trusts
    #   what validate_manifest does not check; seam=export_distribution_data
    def test_a_manifest_that_lost_a_value_costs_a_full_export(self) -> None:
        intact = self.export(commit=self.B, force=True)
        self.export(commit=self.A, force=True)
        path = self.exports / "datenstand.json"
        for lost in ("wahlperioden", "cut_protocols"):
            with self.subTest(lost=lost):
                manifest = self.export(commit=self.A, force=True)
                del manifest["coverage"][lost]
                path.write_text(json.dumps(manifest), encoding="utf-8")
                self.assertEqual(self.without_time(self.export(commit=self.B)), self.without_time(intact))

    # Value: protects=an input that moved together with the revision writes the data anew; fails_when=the previous key is
    #   not compared as a whole; seam=export_distribution_data
    def test_another_input_beside_the_revision_costs_a_full_export(self) -> None:
        self.export(commit=self.A)
        self.assertEqual(self.export(commit=self.B, mp_lookup={}), self.export(commit=self.B, mp_lookup={}))
        with gzip.open(self.folder(self.export(commit=self.B, mp_lookup={})) / "mp_canonical-local.csv.gz", "rt") as file:
            self.assertEqual({row["has_page"] for row in csv.DictReader(file)}, {"0"})

    # Value: protects=a failure while the texts are written leaves the published export and no scratch file;
    #   fails_when=the new texts are written into the published folder; seam=export_distribution_data
    def test_a_failure_on_the_way_leaves_the_published_export(self) -> None:
        first = self.export(commit=self.A)
        before = self.files(first)
        with mock.patch.object(data_export, "_render_codebook", side_effect=OSError("disk full")), self.assertRaisesRegex(OSError, "disk full"):
            self.export(commit=self.B)
        self.assertEqual(data_manifest.open_export(self.exports).manifest, first)
        self.assertEqual(self.files(first), before)
        self.assertEqual(list(data_export.export_work_dir(self.exports).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
