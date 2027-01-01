"""A build stops instead of writing what it read before another process replaced
the store (TODOS "Scheduled data-release workflow").

Every test runs ``build_site.main``. The other process does what the daily update
does: it takes the writer lock and lets two site directories trade places
(``update_store.exchange``).
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

import _support
import antrag_text
import build_site as build
import data_export
import dip_vorgaenge
import person_registry
import politikfelder
import update_store
import validate_store_gate
from test_backfill import COMPLETE_VOTES, catalog_protocol, report_for, write_cached

MODES = {
    "online": ("--api-key", "k", "--no-abgeordnetenwatch", "--document-number", "21/3"),
    "--offline --repersist": ("--offline", "--repersist"),
    "--offline": ("--offline",),
}
#: The last thing each mode reads before its first write.
LAST_READ = {"online": "build_report", "--offline --repersist": "require_vorgang_cache_for_tags", "--offline": "validate_cached_kinds"}


class StoreStampTests(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.catalog = [catalog_protocol(f"21/{n}", f"pp-{n}", f"2026-06-{10 + n}") for n in (3, 2, 1)]
        self.site = self.make_site("site", "first")
        self.newer = self.make_site("newer", "second")
        self.database = update_store.store_path(self.site)
        self.seen: dict[str, bytes] = {}

    def report(self, n: int, text: str) -> dict:
        report = report_for(n, acquisition={**COMPLETE_VOTES, "records": 1})
        report["agenda_items"][0]["xml_speakers"][0].update(text=text, paragraphs=[text])
        return report

    def make_site(self, name: str, text: str) -> Path:
        """A site with 21/1 to 21/3; ``text`` is what the first Rede of each says."""
        site = self.work / name
        for directory in ("protocols", "data"):
            (site / directory).mkdir(parents=True)
        cache = politikfelder.empty_cache()
        cache["dokumentnummern"][text] = []
        politikfelder.save_cache(site, cache)
        antrag_text.save_cache(site, {"nummern": {text: []}, "texte": {}})
        (site / "data" / build.facts.CATALOG_FILENAME).write_text(
            json.dumps(build.catalog_payload(self.catalog, full_fetched_at=None)), encoding="utf-8")
        for n in (1, 2, 3):
            write_cached(site, self.report(n, text))
        with contextlib.redirect_stderr(io.StringIO()):
            build.repersist_cached_reports(site, update_store.store_path(site), build.load_cached_protocols(site), vorgang_cache=cache)
        return site

    def texts(self) -> set[str]:
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            return {text for (text,) in conn.execute("SELECT text FROM speeches WHERE rede_id LIKE '%-R1'")}

    def snapshot(self, *also: Path) -> dict[str, str]:
        """Every file of the site but the request caches, which may be older (they cost requests, no value)."""
        return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in [*sorted(self.site.rglob("*")), *also]
                if path.is_file() and not path.name.startswith(("dip-person-cache", "dip-vorgang-drucksachen"))}

    # What another process does.

    def replace(self) -> None:
        with person_registry.writer_lock(self.database):
            update_store.exchange(self.newer, self.site)
        self.seen = self.snapshot()

    def hold_the_lock(self) -> None:
        held = person_registry.writer_lock(self.database)
        held.__enter__()
        self.addCleanup(held.__exit__, None, None, None)
        self.seen = self.snapshot()

    @contextlib.contextmanager
    def acting(self, name: str, action, *, when: str = "after"):
        """``action`` runs once, before or after the first call of build_site's function ``name``
        (``build_report`` stands for the fetch of a sitting)."""
        owner = {"build_report": build.dip, "compute_and_store": build.facts, "load_cache": politikfelder,
                 "export_distribution_data": data_export}.get(name, build)
        real, done = getattr(owner, name), []

        def call(*args, **kwargs):
            first = not done
            done.append(name)  # before the action, which may call the function itself
            if first and when == "before":
                action()
            result = real(*args, **kwargs)
            if first and when == "after":
                action()
            return result

        with mock.patch.object(owner, name, call):
            yield
        self.assertTrue(done, f"{name} was never called")

    def run_main(self, mode: str, *extra: str, at: str | None = None, action=None, when: str = "after",
                 patches: tuple = ()) -> tuple[int, str]:
        """``build_site.main`` in ``mode``, with ``action`` at the function ``at``. DIP, the Daten export
        and the pages around the dossiers are faked; what reads and writes reports and store is real."""
        self.fetched = []

        def fetch(args, protocol):
            self.fetched.append(protocol["dokumentnummer"])
            args.xml_sink["text"] = "<fetched/>"
            return self.report(3, "fetched")

        argv = ["build", "--output-dir", str(self.site), *MODES[mode], *extra]
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(build, "fetch_catalog", return_value=(copy.deepcopy(self.catalog), None)),
            mock.patch.object(build.dip, "build_report", fetch),
            mock.patch.object(politikfelder, "fetch_targets", return_value=([], [])),
            mock.patch.object(antrag_text, "fetch_targets", return_value=([], [])),
            mock.patch.object(dip_vorgaenge, "state_targets", return_value=[]),  # never reach DIP from a test
            mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0),
            mock.patch.object(build.sitzungskalender, "refresh_if_due"),
            mock.patch.object(data_export, "export_distribution_data", side_effect=lambda *a, **k: None) as self.export,
            mock.patch.object(build, "render_site", return_value=self.site / "index.html") as self.render_site,
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            contextlib.ExitStack() as stack,
        ):
            for patch in patches:
                stack.enter_context(patch)
            if at:
                stack.enter_context(self.acting(at, action, when=when))
            return build.main(), stderr.getvalue()

    def assert_stopped(self, code: int, stderr: str) -> None:
        """The build ended with one line that says why, and what the other process put in place stands."""
        self.assertEqual(code, 1, stderr)
        self.assertRegex(stderr.splitlines()[-1], r"^(ERROR \[store replaced\]|error): .* was replaced .*Fix: run the same command again")
        self.assertEqual(self.snapshot(), self.seen)
        self.render_site.assert_not_called()

    # Value: protects=a build that starts right after an update works with the new store; fails_when=the stamp is older than the first read, so a run that read nothing old is refused; why_new=the stamp is new; seam=main in its three modes over real stores
    def test_a_store_replaced_before_the_build_reads_is_the_one_it_uses(self) -> None:
        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode, at="parse_args", action=self.replace)
                self.assertEqual(code, 0, stderr)
                self.assertEqual(self.texts(), {"second", "fetched"} if mode == "online" else {"second"})

    # Value: protects=the newer store and reports survive a build that read the older ones; fails_when=the first write comes from those reads, at whichever read the store was replaced; why_new=reads came before the lock (TODOS "Scheduled data-release workflow"); seam=main in its three modes, the store replaced after its first and its last read
    def test_a_store_replaced_while_the_build_reads_stays(self) -> None:
        for mode, at in [(mode, at) for mode in MODES for at in ("load_cache", LAST_READ[mode])]:
            with self.subTest(mode, at=at):
                self.setUp()
                code, stderr = self.run_main(mode, at=at, action=self.replace)
                self.assert_stopped(code, stderr)
                self.assertEqual(self.texts(), {"second"})
                if at == "load_cache":
                    self.assertEqual(self.fetched, [])  # no request for a sitting that could not be kept

    # Value: protects=a build that meets a writer at work writes nothing; fails_when=reports or XML are written without the lock; why_new=only the rebuild took it; seam=main in its three modes, the lock held from the last read on
    def test_a_build_that_meets_another_writer_changes_nothing(self) -> None:
        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode, at=LAST_READ[mode], action=self.hold_the_lock)
                self.assertEqual(code, 1, stderr)
                self.assertIn("Another writer", stderr.splitlines()[-1])
                self.assertEqual(self.snapshot(), self.seen)

    # Value: protects=a build that cannot use its lock directory says so in one line and writes nothing; fails_when=the OSError of the lock directory escapes as a traceback; why_new=the first lock was taken by the rebuild or the facts engine, whose handlers catch it, and is now taken before them; seam=main in its three modes, a file where the private directory belongs
    def test_an_unusable_lock_directory_ends_the_build_with_one_error_line(self) -> None:
        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                private = person_registry.private_dir(self.database)
                shutil.rmtree(private)
                private.write_text("not a directory", encoding="utf-8")
                before = self.snapshot()
                code, stderr = self.run_main(mode)
                self.assertEqual(code, 1, stderr)
                self.assertRegex(stderr.splitlines()[-1], r"(?i)^error.* is not a directory; remove it and rerun")
                self.assertEqual(self.snapshot(), before)

    # Value: protects=a mistyped --database-path ends in one line; fails_when=the stamp lets the NotADirectoryError out; why_new=the stamp reads the path before any other check; seam=main in its offline modes
    def test_a_store_path_below_a_file_ends_the_build_with_one_error_line(self) -> None:
        for mode in ("--offline", "--offline --repersist"):
            with self.subTest(mode):
                self.setUp()
                (file := self.site / "a-file").touch()
                code, stderr = self.run_main(mode, "--database-path", str(file / "x.sqlite"))
                self.assertEqual(code, 1, stderr)
                self.assertRegex(stderr.splitlines()[-1], r"^(error|ERROR \[repersist\]): ")

    # Value: protects=nobody can replace the store in the middle of a write; fails_when=a step writes without the lock, or takes it twice and stops itself; why_new=the report loops held no lock; seam=main in its three modes, an update tried during each kind of write
    def test_the_store_cannot_be_replaced_while_the_build_writes(self) -> None:
        def refused():
            with self.assertRaisesRegex(person_registry.RegistryError, "Another writer"):
                self.replace()

        steps = {"online": ("write_report", "write_report_files", "_rebuild_database_from_entries", "write_coverage_exclusions", "write_classification_diagnostics"),
                 "--offline --repersist": ("_rebuild_database_from_entries", "write_classification_diagnostics", "write_report_files"),
                 "--offline": ("write_classification_diagnostics", "write_report_files", "compute_and_store")}
        for mode, at in [(mode, at) for mode in MODES for at in steps[mode]]:
            with self.subTest(mode, at=at):
                self.setUp()
                code, stderr = self.run_main(mode, at=at, action=refused, when="before")
                self.assertEqual(code, 0, stderr)
                self.assertEqual(self.texts(), {"first", "fetched"} if mode == "online" else {"first"})

    # Value: protects=no Dossier stands on the site that the store does not back; fails_when=an online run writes the page of a fetched sitting before the rebuild, so a failed rebuild leaves a page without links and states;
    #   why_new=the page was written twice, the first time without a store; seam=main online, the rebuild failing
    def test_an_online_run_writes_a_dossier_only_after_the_rebuild(self) -> None:
        page, report = self.site / "protocols" / "plenarprotokoll-21-3.html", self.site / "data" / "plenarprotokoll-21-3.json"
        page.unlink(missing_ok=True)
        failing = mock.patch.object(build, "rebuild_database_from_entries", side_effect=build.DatabaseRebuildError("boom"))
        code, stderr = self.run_main("online", patches=(failing,))
        self.assertEqual((code, page.exists()), (1, False), stderr)
        self.assertIn("fetched", report.read_text(encoding="utf-8"))
        code, stderr = self.run_main("online")
        self.assertEqual((code, page.exists()), (0, True), stderr)

    # Value: protects=a written Dossier says "keine namentliche Abstimmung" of votes that were fetched; fails_when=a build does not hand the stored states to its pages, so every sitting reads as not fetched; why_new=the page has no states of its own any more; seam=main in its three modes
    def test_every_mode_writes_the_stored_state_into_the_dossier(self) -> None:
        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode)
                self.assertEqual(code, 0, stderr)
                page = (self.site / "protocols" / "plenarprotokoll-21-3.html").read_text(encoding="utf-8")
                self.assertIn("keine namentliche Abstimmung verzeichnet", page)
                self.assertNotIn("Abstimmungsdaten wurden", page)

    # Value: protects=no page is written from a fetched report beside the store of the older one; fails_when=--offline takes the report because its sitting and date are stored; why_new=the Dossier shows the report's votes and the store's state; seam=main --offline after an online run whose rebuild failed
    def test_an_offline_render_refuses_a_report_the_store_was_not_built_from(self) -> None:
        path = self.site / "data" / "plenarprotokoll-21-3.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["acquisition"]["votes"].update(acquisition_state="partial", failure_reasons=["scan_budget_exhausted"])
        path.write_text(json.dumps(report), encoding="utf-8")
        before = self.snapshot()
        code, stderr = self.run_main("--offline")
        self.assertEqual((code, self.snapshot()), (1, before), stderr)
        self.assertIn("(21/3)", stderr)
        code, stderr = self.run_main("--offline --repersist")
        self.assertEqual(code, 0, stderr)

    def replay_fetched(self) -> tuple[int, str]:
        """The replay, without the stand-in ``run_main`` caches as the fetched XML: it is no Protokoll to re-read."""
        build.xml_cache_path(self.site, "21/3").unlink(missing_ok=True)
        return self.run_main("--offline --repersist")

    def assert_pending_until_replayed(self) -> None:
        """A plain render refuses, touches nothing and names the sitting and the fix; the replay clears it."""
        before = self.snapshot()
        code, stderr = self.run_main("--offline")
        self.assertEqual((code, self.snapshot()), (1, before), stderr)
        self.assertRegex(stderr.splitlines()[-1], r"^error: an online update saved .*\(21/3\).*Fix: run --offline --repersist")
        self.export.assert_not_called()
        self.render_site.assert_not_called()
        code, stderr = self.replay_fetched()
        self.assertEqual(code, 0, stderr)
        code, stderr = self.run_main("--offline")
        self.assertEqual(code, 0, stderr)

    # Value: protects=no page or export is made while a fetched report waits for its rebuild; fails_when=an online run that failed its rebuild, or was killed before or after it saved a report, leaves a site a plain --offline renders from new reports and the old store; why_new=only the sittings, dates and fetch times were compared; seam=main in its three modes
    def test_a_report_without_its_rebuild_stops_the_offline_render(self) -> None:
        class Killed(BaseException):
            """Stands for a kill: nothing in the build handles it."""

        def kill():
            raise Killed

        failing = mock.patch.object(build, "rebuild_database_from_entries", side_effect=build.DatabaseRebuildError("boom"))
        with self.subTest("failed rebuild"):
            self.assertEqual(self.run_main("online", patches=(failing,))[0], 1)
            self.assert_pending_until_replayed()
            self.assertEqual(self.texts(), {"first", "fetched"})
        for when in ("before", "after"):
            with self.subTest("killed", when=when):
                self.setUp()
                with self.assertRaises(Killed):
                    self.run_main("online", at="write_report", action=kill, when=when)
                self.assert_pending_until_replayed()

    # Value: protects=a lost store is named as lost, also after a failed update, so the operator restores the backup before a replay mints new person keys; fails_when=the pending note is read first and sends them to --offline --repersist; why_new=the order of the two refusals had no test; seam=main --offline
    def test_a_missing_store_is_named_before_a_pending_rebuild(self) -> None:
        failing = mock.patch.object(build, "rebuild_database_from_entries", side_effect=build.DatabaseRebuildError("boom"))
        self.assertEqual(self.run_main("online", patches=(failing,))[0], 1)
        self.database.unlink()
        code, stderr = self.run_main("--offline")
        self.assertEqual(code, 1, stderr)
        self.assertIn("restore it from a backup", stderr)
        self.assertNotIn("an online update saved", stderr)

    # Value: protects=an online run that rebuilt its store leaves the site renderable, also after an earlier one that failed; fails_when=the marker outlives the swap, or a run clears only what it wrote itself; why_new=the marker is new; seam=main online, then --offline
    def test_a_finished_rebuild_leaves_nothing_pending(self) -> None:
        failing = mock.patch.object(build, "rebuild_database_from_entries", side_effect=build.DatabaseRebuildError("boom"))
        files = set(self.snapshot())
        self.assertEqual(self.run_main("online", patches=(failing,))[0], 1)
        self.assertEqual(self.run_main("online")[0], 0)
        self.assertEqual({path for path in set(self.snapshot()) - files if "pending" in path}, set())
        code, stderr = self.run_main("--offline")
        self.assertEqual(code, 0, stderr)

    # Value: protects=a report an online run saves stays when an offline build had already read the older one; fails_when=the offline build writes the older report back over it, or clears the marker of a report it never read; why_new=the store and the directory stay the same until the rebuild, so the stamp saw nothing (TODOS "Scheduled data-release workflow"); seam=main in its offline modes, another run saving 21/3 after their last read
    def test_a_report_saved_while_an_offline_build_reads_stays(self) -> None:
        def save():
            stamp = build.StoreStamp(self.database, self.site)
            with stamp.locked():
                stamp.expect_rebuild("21/3")
                write_cached(self.site, self.report(3, "fetched"))
            self.seen = self.snapshot()

        for mode in ("--offline --repersist", "--offline"):
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode, at=LAST_READ[mode], action=save)
                self.assert_stopped(code, stderr)
                self.assert_pending_until_replayed()
                self.assertEqual(self.texts(), {"first", "fetched"})

    # Value: protects=a fetched report stays when a build started after its note and before its save; fails_when=that build counts the note among those it found at its start, puts the older report back and clears the note; why_new=the notes were read without the lock that covers the note and the save; seam=main in the two modes that write reports beside a pending note
    def test_a_build_that_starts_between_the_note_and_the_save_stops(self) -> None:
        for mode in ("--offline --repersist", "online"):
            with self.subTest(mode):
                self.setUp()
                other = build.StoreStamp(self.database, self.site)
                with contextlib.ExitStack() as held:
                    held.enter_context(other.locked())
                    other.expect_rebuild("21/2")

                    def save():
                        write_cached(self.site, self.report(2, "fetched"))
                        held.close()

                    real = build.load_existing_detail_entries

                    def read_then_save(*args, **kwargs):
                        older = real(*args, **kwargs)
                        save()
                        return older

                    with mock.patch.object(build, "load_existing_detail_entries", side_effect=read_then_save) as read:
                        code, stderr = self.run_main(mode)
                    if not read.called:
                        save()
                self.assertEqual(code, 1, stderr)
                self.assertIn("fetched", (self.site / "data" / "plenarprotokoll-21-2.json").read_text(encoding="utf-8"))
                self.assertEqual(self.texts(), {"first"})
                self.assertEqual(self.run_main("--offline")[0], 1)
                code, stderr = self.replay_fetched()
                self.assertEqual(code, 0, stderr)
                self.assertEqual(self.texts(), {"first", "fetched"})

    # Value: protects=each store that lacks a fetched report refuses a plain render until it was rebuilt itself; fails_when=a replay into a second store clears the note the first still needs, or the second stays refused after its own replay; why_new=the note did not say for which store it was made; seam=main online, then offline with and without --database-path; no_claim=a store that lacks a report whose update finished in another store
    def test_a_replay_into_another_store_keeps_the_note_for_the_first(self) -> None:
        second = self.work / "stores" / "second store.sqlite"
        second.parent.mkdir()
        shutil.copy(self.database, second)
        at_second = ("--database-path", str(second))
        failing = mock.patch.object(build, "rebuild_database_from_entries", side_effect=build.DatabaseRebuildError("boom"))
        for failed, other in (((), at_second), (at_second, ())):
            with self.subTest(failed=failed):
                self.assertEqual(self.run_main("online", *failed, patches=(failing,))[0], 1)
                build.xml_cache_path(self.site, "21/3").unlink()
                for store in (failed, other):
                    code, stderr = self.run_main("--offline", *store)
                    self.assertEqual(code, 1, stderr)
                    self.assertIn("an online update saved", stderr)
                beside = build.StoreStamp(Path(failed[1]) if failed else self.database, self.site)
                self.assertEqual(self.run_main("--offline --repersist", *other)[0], 0)
                beside.require_unchanged()  # a build into the first store goes on
                code, stderr = self.run_main("--offline", *other)
                self.assertEqual(code, 0, stderr)
                code, stderr = self.run_main("--offline", *failed)
                self.assertEqual(code, 1, stderr)
                self.assertIn("an online update saved", stderr)
                self.assertEqual(self.run_main("--offline --repersist", *failed)[0], 0)
                for store in (failed, other):
                    code, stderr = self.run_main("--offline", *store)
                    self.assertEqual(code, 0, stderr)

    # Value: protects=the update job and the store gate work on a copy of a site whose last update failed; fails_when=the marker comes along and their replay refuses or keeps it, or clears it in the site the copy came from; why_new=both clone the whole data directory; seam=clone_site and _data_clone, then main --offline --repersist; no_claim=the rest of either script
    def test_a_copy_of_a_site_with_a_pending_rebuild_is_replayed_clean(self) -> None:
        failing = mock.patch.object(build, "rebuild_database_from_entries", side_effect=build.DatabaseRebuildError("boom"))
        self.assertEqual(self.run_main("online", patches=(failing,))[0], 1)
        site = self.site
        for name, clone in (("update", update_store.clone_site), ("gate", validate_store_gate._data_clone)):
            with self.subTest(name):
                copy_of = self.work / name
                clone(site, copy_of)
                self.site, self.database = copy_of, update_store.store_path(copy_of)
                code, stderr = self.replay_fetched()
                self.assertEqual(code, 0, stderr)
                code, stderr = self.run_main("--offline")
                self.assertEqual(code, 0, stderr)
        self.site, self.database = site, update_store.store_path(site)
        self.assert_pending_until_replayed()

    # Value: protects=the newer site's reports survive a build that already wrote once; fails_when=its next step trusts the first check, or the stamp it renewed is one of the newer store; why_new=each build writes in several holds of the lock; seam=main in its three modes, the store replaced between two of them
    def test_a_store_replaced_between_two_writes_stays(self) -> None:
        for mode, at in (("online", "rebuild_database_from_entries"), ("--offline --repersist", "rebuild_database_from_entries"),
                         ("--offline --repersist", "validate_cached_kinds"), ("--offline", "log_seat_crosscheck")):
            with self.subTest(mode, at=at):
                self.setUp()
                code, stderr = self.run_main(mode, at=at, action=self.replace)
                self.assert_stopped(code, stderr)
                self.assertEqual(self.texts(), {"second"})

    # Value: protects=the newer store gets no facts computed from the older reports; fails_when=the facts engine writes before anything compares the stamp; why_new=in the test above the newer store's facts are the same, so an unchecked engine writes nothing there; seam=main --offline, the newer store without facts
    def test_a_newer_store_gets_no_facts_from_older_reports(self) -> None:
        with contextlib.closing(sqlite3.connect(update_store.store_path(self.newer))) as conn, conn:
            conn.execute("DELETE FROM facts")
        code, stderr = self.run_main("--offline", at="log_seat_crosscheck", action=self.replace)
        self.assert_stopped(code, stderr)

    # Value: protects=the Daten export of the newer site is not replaced by one with the older build's counts; fails_when=nothing looks between the last locked step and the export; why_new=with the facts handed in, the export was the first thing after the swap; seam=main in its three modes
    def test_a_store_replaced_before_the_export_keeps_its_export(self) -> None:
        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode, at="log_seat_crosscheck", action=self.replace)
                self.assert_stopped(code, stderr)
                self.export.assert_not_called()

    # Value: protects=the pages and the catalog of the newer site are not replaced by those of the older one; fails_when=nothing looks between the last locked step and render_site; why_new=render_site holds no lock; seam=main in its three modes, the store replaced during the export; no_claim=a replacement while render_site runs (TODOS)
    def test_a_store_replaced_before_the_pages_are_written_stays(self) -> None:
        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode, at="export_distribution_data", action=self.replace)
                self.assert_stopped(code, stderr)

    # Value: protects=a replay beside the build that changes nothing does not stop it; fails_when=the stamp counts a kept file as a new store; why_new=a replay with unchanged content keeps the file (E9); seam=main in its three modes, a real replay at the last read
    def test_a_replay_that_keeps_the_store_does_not_stop_the_build(self) -> None:
        def replay():
            _entries, rebuilt = build.repersist_cached_reports(
                self.site, self.database, build.load_cached_protocols(self.site), vorgang_cache=politikfelder.load_cache(self.site))
            self.assertFalse(rebuilt.replaced)

        for mode in MODES:
            with self.subTest(mode):
                self.setUp()
                code, stderr = self.run_main(mode, at="load_cached_protocols" if mode != "online" else "build_report", action=replay)
                self.assertEqual(code, 0, stderr)

    # Value: protects=a build that writes new facts into the store goes on to its pages; fails_when=the facts engine does not renew the stamp after its own replacement, so the build takes that for another process; why_new=the facts engine replaces the store too, but keeps the file when no fact changed, as in every test above; seam=main --offline over a store whose facts are gone
    def test_a_build_that_replaces_the_store_with_new_facts_does_not_stop_itself(self) -> None:
        with contextlib.closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute("DELETE FROM facts")
        before = self.database.stat().st_ino
        code, stderr = self.run_main("--offline")
        self.assertEqual(code, 0, stderr)
        self.assertNotEqual(self.database.stat().st_ino, before)
        self.render_site.assert_called_once()

    # Value: protects=the newer site stays although the store lies elsewhere and the two processes hold different locks; fails_when=only the store file is compared, or the build's own replacement of the store renews the stamp of the directory too; why_new=--database-path may point outside the output directory; seam=main in its three modes, the directories exchanged at the last read and while the build writes its store
    def test_a_replaced_output_directory_stops_a_build_whose_store_lies_elsewhere(self) -> None:
        for mode, at in [(mode, at) for mode in MODES for at in (LAST_READ[mode], "compute_and_store")]:
            with self.subTest(mode, at=at):
                self.setUp()
                store = self.work / "stores" / "elsewhere.sqlite"
                store.parent.mkdir()
                shutil.copy(self.database, store)
                before = store.read_bytes()
                code, stderr = self.run_main(mode, "--database-path", str(store), at=at, action=self.replace)
                self.assert_stopped(code, stderr)
                if at != "compute_and_store":
                    self.assertEqual(store.read_bytes(), before)

    # Value: protects=the newer site's Vorgang and Drucksache caches; fails_when=an older one is saved over them, so the next replay refuses; why_new=both are saved during the fetch, before any check; seam=main online, the store replaced while DIP answers
    def test_a_store_replaced_during_the_vorgang_fetch_keeps_its_caches(self) -> None:
        def answers(result):
            def answer(*_args, **_kwargs):
                self.replace()
                return result
            return answer

        for name in ("vorgaenge", "nummern", "texte"):
            with self.subTest(name):
                self.setUp()
                patches = {
                    "vorgaenge": (mock.patch.object(politikfelder, "fetch_targets", return_value=(["1"], [])),
                                  mock.patch.object(build.dip, "fetch_vorgaenge", side_effect=answers({}))),
                    "nummern": (mock.patch.object(politikfelder, "fetch_targets", return_value=([], ["21/5"])),
                                mock.patch.object(build.dip, "resolve_dokumentnummer", side_effect=answers([]))),
                    "texte": (mock.patch.object(antrag_text, "fetch_targets", return_value=(["21/5"], [])),
                              mock.patch.object(build.dip, "fetch_drucksache_metadata", side_effect=answers({"21/5": []}))),
                }[name]
                code, stderr = self.run_main("online", patches=patches)
                self.assert_stopped(code, stderr)

    # Value: protects=the same between two real processes; fails_when=the stamp or the lock works only within one; why_new=every test above runs both sides in one process; seam=build_site.main in a process of its own, paused after it read its reports, and update_store.exchange in another
    def test_two_processes(self) -> None:
        for mode in ("--offline --repersist", "--offline"):
            with self.subTest(mode):
                self.setUp()
                ready, go = self.work / "ready", self.work / "go"
                build_process = subprocess.Popen([sys.executable, "-c", textwrap.dedent(f"""
                    import sys, time
                    from pathlib import Path
                    sys.path[:0] = [{str(_support.SCRIPTS)!r}, {str(Path(__file__).parent)!r}]
                    import _support
                    import build_site as build
                    real = build.{LAST_READ[mode]}
                    def paused(*args, **kwargs):
                        result = real(*args, **kwargs)
                        Path({str(ready)!r}).touch()
                        deadline = time.monotonic() + 60
                        while not Path({str(go)!r}).exists() and time.monotonic() < deadline:
                            time.sleep(0.02)
                        return result
                    build.{LAST_READ[mode]} = paused
                    sys.argv = ["build", "--output-dir", {str(self.site)!r}, *{MODES[mode]!r}]
                    sys.exit(build.main())
                    """)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
                try:
                    deadline = time.monotonic() + 60
                    while not ready.exists() and build_process.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.02)
                    self.assertTrue(ready.exists(), "the build ended before it had read its reports")
                    newer = hashlib.sha256(update_store.store_path(self.newer).read_bytes()).hexdigest()
                    subprocess.run([sys.executable, "-c", textwrap.dedent(f"""
                        import sys
                        from pathlib import Path
                        sys.path.insert(0, {str(_support.SCRIPTS)!r})
                        import person_registry, update_store
                        site = Path({str(self.site)!r})
                        with person_registry.writer_lock(update_store.store_path(site)):
                            update_store.exchange(Path({str(self.newer)!r}), site)
                        """)], check=True)
                    self.seen = self.snapshot()
                    go.touch()
                    output, _ = build_process.communicate(timeout=60)
                finally:
                    build_process.kill()
                    build_process.wait()
                self.assertEqual(build_process.returncode, 1, output)
                self.assertIn("ERROR [store replaced]", output)
                self.assertEqual(self.snapshot(), self.seen)
                self.assertEqual(hashlib.sha256(self.database.read_bytes()).hexdigest(), newer)


if __name__ == "__main__":
    unittest.main()
