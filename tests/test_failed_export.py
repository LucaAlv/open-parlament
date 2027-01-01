"""What a build does when the data export fails (docs/plans/export-gaps.md, section 2): a whole offline build of the demo site."""
from __future__ import annotations

import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _daten_fixture
import _support  # noqa: F401
import build_demo_site
import build_site
import data_export
import data_manifest
import persist_store
import person_registry
import publication_state

SITE_FILES = ("index.html", "puls.html", "overview.html", "sources.html")


class FailedExportTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name) / "site"
        with contextlib.redirect_stderr(io.StringIO()):
            build_demo_site.build_demo(self.site)
        code, log = self.build()
        self.assertEqual(code, 0, log)
        self.exports = self.site / "data" / "exports"
        self.daten = self.site / "database.html"

    def build(self, *options: str) -> tuple[int, str]:
        """The exit code and stderr of an offline build of the site."""
        argv = ["build_site.py", "--offline", "--today", "2024-06-30", "--output-dir", str(self.site), *options]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(build_site.dip, "load_local_env"), \
                mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as log:
            for name in [name for name in os.environ if name.startswith("OPEN_PARLAMENT_")]:
                del os.environ[name]
            return build_site.main(), log.getvalue()

    def remove_pages(self) -> None:
        for name in SITE_FILES:
            (self.site / name).unlink()

    # Value: protects=a failed export costs the download and what the pages take from it, and never passes as a success:
    #   every page is written, the Daten page says the export failed and offers neither an older export nor the internal reason, the
    #   exit code is 1, the last line of the log names the reason, the publication check refuses the site, and the older
    #   export stays on disk; fails_when=main stops before it renders, returns 0, or the check passes; seam=main()
    def test_the_pages_are_written_and_the_failure_shows(self) -> None:
        older = data_manifest.open_export(self.exports).manifest
        failures = {"dictionary": RuntimeError("export: data dictionary missing votes.rank in /Users/someone/x"),
                    "disk": OSError("No space left on device"),
                    "value": ValueError("a number the export cannot read"),
                    "sqlite": data_export.sqlite3.OperationalError("database is locked")}
        for label, failure in failures.items():
            with self.subTest(label):
                self.remove_pages()
                with mock.patch.object(data_export, "_run_export", side_effect=failure):
                    code, log = self.build("--force-export")
                self.assertEqual(code, 1)
                self.assertIn(str(failure), log.strip().splitlines()[-1])
                for name in SITE_FILES:
                    self.assertTrue((self.site / name).is_file(), name)
                page = self.daten.read_text(encoding="utf-8")
                self.assertIn("Der Datenexport dieses Builds ist fehlgeschlagen", page)
                self.assertNotIn(str(failure), page)
                self.assertNotIn(older["generation"], page)
                with self.assertRaisesRegex(publication_state.PublicationStateError, "data export .* failed"):
                    publication_state.validate_publication_directory(self.site)
                self.assertEqual(data_manifest.open_export(self.exports).manifest, older)
        code, log = self.build()  # the next build that exports clears it
        self.assertEqual(code, 0, log)
        publication_state.validate_publication_directory(self.site)

    # Value: protects=a store that is damaged or whose words must not be published, or an output folder another build exports to, stops the
    #   build before any page is written; fails_when=the refusal counts as a failed export; seam=main()
    def test_an_unfit_store_or_a_second_build_stops_the_run(self) -> None:
        def held_lock():
            work = data_export.export_work_dir(self.exports)
            (work / ".lock").write_text(str(os.getpid()))
            self.addCleanup((work / ".lock").unlink, missing_ok=True)
            return contextlib.nullcontext()

        def broken_reference():
            with contextlib.closing(sqlite3.connect(self.site / "data" / "open-parlament.sqlite")) as conn, conn:
                self.assertNotEqual(conn.execute("UPDATE speeches SET agenda_item_id = 'missing'").rowcount, 0)
            return contextlib.nullcontext()

        cases = {
            "erased units hold text": lambda: mock.patch.object(persist_store, "erased_rows_with_text", return_value=["x"]),
            "Beiträge are also stored as counted": lambda: mock.patch.object(persist_store, "erased_beitraege_also_counted", return_value=["x"]),
            "Reden are also stored as counted": lambda: mock.patch.object(persist_store, "withheld_reden_also_counted", return_value=["x"]),
            "database disk image is malformed": lambda: mock.patch.object(
                persist_store, "erased_rows_with_text", side_effect=sqlite3.DatabaseError("database disk image is malformed")),
            "foreign-key violations": broken_reference,
            "Unreadable person corrections": lambda: mock.patch.object(
                data_export, "_run_export", side_effect=person_registry.RegistryError("Unreadable person corrections x")),
            "another build holds": held_lock,
        }
        for message, condition in cases.items():
            with self.subTest(message):
                for name in SITE_FILES:
                    (self.site / name).unlink(missing_ok=True)
                with condition():
                    code, log = self.build("--force-export")
                self.assertEqual(code, 1)
                self.assertIn(message, log)
                self.assertFalse((self.site / "index.html").exists())

    # Value: protects=no page is rendered from a store whose words must not be published, also when the export would have
    #   failed for another reason first; fails_when=the store's fitness is read after a step that can fail on its own;
    #   why_new=a dictionary gap hid erased words from the check, and the pages were written; seam=main()
    def test_an_unfit_store_stops_the_run_though_the_export_fails_too(self) -> None:
        with mock.patch.object(persist_store, "erased_rows_with_text", return_value=["x"]), \
                mock.patch.object(data_export, "_load_data_dictionary", side_effect=RuntimeError("export: data dictionary missing votes.rank")):
            self.remove_pages()
            code, log = self.build("--force-export")
        self.assertEqual(code, 1)
        self.assertIn("erased units hold text", log)
        self.assertFalse((self.site / "index.html").exists())

    # Value: protects=a forced export that fails beside --data-manifest fails the build, while the pages offer the release
    #   the operator named; fails_when=the failure is lost, or the named release disappears; seam=main()
    def test_a_named_manifest_is_still_shown(self) -> None:
        manifest = str(self.exports / "datenstand.json")
        self.remove_pages()
        self.daten.unlink()
        with mock.patch.object(data_export, "_run_export", side_effect=OSError("disk full")):
            code, log = self.build("--data-manifest", manifest, "--force-export")
        self.assertEqual(code, 1)
        self.assertIn("disk full", log.strip().splitlines()[-1])
        self.assertNotIn("Der Datenexport dieses Builds ist fehlgeschlagen", self.daten.read_text(encoding="utf-8"))
        publication_state.validate_publication_directory(self.site)


class UnfitStoreTests(unittest.TestCase):
    # Value: protects=an export of a store with an old schema or stale speech rules says that the store is at fault, so a
    #   caller does not take it for a failure of the export alone; fails_when=either raises a plain RuntimeError;
    #   seam=export_distribution_data
    def test_an_old_schema_or_stale_speech_rules_are_the_stores_fault(self) -> None:
        for statement in ("ALTER TABLE votes RENAME COLUMN debate_url TO old", "UPDATE speech_rule_inputs SET version = 'old'"):
            with self.subTest(statement), tempfile.TemporaryDirectory() as tmp:
                store = Path(tmp) / "store.sqlite"
                _daten_fixture.seed_store(store)
                with contextlib.closing(sqlite3.connect(store)) as conn, conn:
                    self.assertNotEqual(conn.execute(statement).rowcount, 0)
                with self.assertRaises(data_export.StoreUnfit):
                    data_export.export_distribution_data(store, Path(tmp) / "site" / "exports")

    # Value: protects=erased words in a store that replaced the checked one are not published: the copy is asked too;
    #   fails_when=only the source is checked; seam=export_distribution_data, the second answer standing for the swapped store
    def test_the_copy_is_checked_as_the_store_was(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, exports = Path(tmp) / "store.sqlite", Path(tmp) / "site" / "exports"
            _daten_fixture.seed_store(store)
            with mock.patch.object(persist_store, "erased_rows_with_text", side_effect=[[], ["x"]]), \
                    self.assertRaisesRegex(data_export.StoreUnfit, "erased units hold text"):
                data_export.export_distribution_data(store, exports)
            self.assertFalse((exports / "datenstand.json").exists())


if __name__ == "__main__":
    unittest.main()
