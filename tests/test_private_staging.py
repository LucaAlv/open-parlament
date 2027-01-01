"""The store's private directory and staged copies: group kept, the crash sweep
limited to one store's own files, a private directory that cannot redirect a
sweep, and export files a web server can read.

Kept apart from test_registry_contracts.py on purpose (the same area, another
branch edits that file)."""
from __future__ import annotations
import contextlib
import errno
import gzip
import io
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import _support  # noqa: F401
import _daten_fixture
import build_site as build
import data_export
import persist_store as pulse_store
import person_registry as registry
import politikfelder
from _registry_fixture import RegistryFixture
from test_registry_contracts import report

READINESS = {"votes": "ready", "aw-profiles": "unavailable", "mp-roster": "ready"}


def _another_group(path: Path) -> int | None:
    """A group of this user other than ``path``'s that a chown may give a file
    (macOS lists groups such as ``everyone`` that a chown refuses), or None."""
    own = path.stat().st_gid
    probe = path.parent / f".probe-{os.getpid()}"
    probe.write_bytes(b"")
    try:
        for gid in os.getgroups():
            if gid == own:
                continue
            try:
                os.chown(probe, -1, gid)
            except OSError:
                continue
            return gid
    finally:
        probe.unlink(missing_ok=True)
    return None


def _with_field(result: os.stat_result, index: int, value: int) -> os.stat_result:
    """``result`` with one of its ten positional fields replaced; the named
    extras (float times, st_blksize, ...) are kept."""
    fields = list(result)
    fields[index] = value
    positional = {"st_mode", "st_ino", "st_dev", "st_nlink", "st_uid", "st_gid", "st_size"}
    extras = {name: getattr(result, name) for name in dir(result) if name.startswith("st_") and name not in positional}
    return os.stat_result(fields, extras)


class PrivateStagingTests(RegistryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()  # private_dir resolves symlinks (macOS /tmp)
        # The layout of a real build: the store in OUTPUT/data/, the private directory beside OUTPUT.
        self.output = self.root / "site"
        (self.output / "data").mkdir(parents=True)
        self.db = self.output / "data" / "open-parlament.sqlite"
        self.private = self.root / ".site.private"

    def rebuild(self, reports, **kwargs):
        entries = [{"report": r, "report_path": self.root / f'{r["protocol"]["id"]}.json'} for r in reports]
        with contextlib.redirect_stderr(io.StringIO()):
            return build.rebuild_database_from_entries(self.db, entries, **kwargs)

    def staged_leftovers(self, name=None):
        name = name or self.db.name
        return [p.name for p in self.private.iterdir() if build._is_staged_copy(name, p.name)]

    def other_group(self):
        gid = _another_group(self.db)
        if gid is None:
            self.skipTest("this user has no second group a chown may use")
        return gid

    EMPTY_SNAPSHOT = {"fact_metrics": [], "facts": [], "fact_sources": []}

    # Value: protects=a rebuild and a facts write keep the store's group and mode, so a store chgrp'ed to the web server's group stays readable to it; fails_when=_replace_store copies only the mode, so the staged copy keeps the private directory's group or the builder's egid; why_new=the staged copy moved into the private directory in v0.19.0.0 and lost the group of data/; seam=none
    def test_a_rebuild_and_a_facts_write_keep_the_store_group(self):
        self.rebuild([report()])
        gid = self.other_group()
        os.chown(self.db, -1, gid)
        os.chmod(self.db, 0o640)
        self.rebuild([report(), report(pid="s2")])
        self.assertEqual((self.db.stat().st_gid, stat.S_IMODE(self.db.stat().st_mode)), (gid, 0o640))
        build._write_facts_staged(self.db, self.EMPTY_SNAPSHOT)
        self.assertEqual((self.db.stat().st_gid, stat.S_IMODE(self.db.stat().st_mode)), (gid, 0o640))

    # Value: protects=a group the builder cannot give the staged copy stops the write before any persisting and leaves the store and the private directory as they were; fails_when=the group is checked only at the swap, after a full multi-minute rebuild, or the failure leaves a staged copy of speech text behind; why_new=the group was never carried over, so there was no refusal; seam=os.chown in the build module refuses (a store in a group the builder is not in)
    def test_a_group_the_builder_cannot_set_stops_before_persisting(self):
        self.rebuild([report()])
        gid = self.other_group()
        os.chown(self.db, -1, gid)
        with mock.patch.object(build.pulse_store, "persist_report", wraps=build.pulse_store.persist_report) as persist:
            self.rebuild([report(), report(pid="s2")])  # control: a normal rebuild does reach persist_report
            self.assertTrue(persist.called)
            persist.reset_mock()
            before = self.db.read_bytes()
            with mock.patch.object(build.os, "chown", side_effect=PermissionError(1, "Operation not permitted")), \
                    self.assertRaisesRegex(build.DatabaseRebuildError, f"belongs to group {gid}"):
                self.rebuild([report(), report(pid="s2"), report(pid="s3")])
            with mock.patch.object(build.os, "chown", side_effect=PermissionError(1, "Operation not permitted")), \
                    self.assertRaisesRegex(build.DatabaseRebuildError, f"belongs to group {gid}"):
                build._write_facts_staged(self.db, self.EMPTY_SNAPSHOT)
        persist.assert_not_called()
        self.assertEqual(before, self.db.read_bytes())
        self.assertEqual(self.staged_leftovers(), [])

    # Value: protects=a power cut after the swap finds a whole store, although the staged copy is written without a disk sync per transaction; fails_when=the finished file is not synced, or only after it took the store's place; why_new=SQLite synced every transaction itself before; seam=registry.sync and Path.replace are watched, both still run
    def test_the_finished_store_reaches_the_disk_before_it_takes_the_stores_place(self):
        self.rebuild([report()])
        for write in (lambda: self.rebuild([report(), report(pid="s2")]),
                      lambda: build._write_facts_staged(self.db, self.EMPTY_SNAPSHOT)):
            calls, real_sync, real_replace = [], registry.sync, Path.replace

            def sync(path):
                with contextlib.closing(sqlite3.connect(path)) as conn:  # complete by now
                    calls.append(("sync", build._is_staged_copy(self.db.name, path.name), conn.execute("PRAGMA integrity_check").fetchone()[0]))
                real_sync(path)

            def replace(path, target):
                if Path(target) == self.db:
                    calls.append(("replace", build._is_staged_copy(self.db.name, path.name)))
                return real_replace(path, target)

            with mock.patch.object(registry, "sync", sync), mock.patch.object(Path, "replace", replace):
                write()
            self.assertEqual(calls, [("sync", True, "ok"), ("replace", True)])

    # Value: protects=a disk that cannot take the finished store leaves the previous one in place and no staged copy; fails_when=the error of the one sync is swallowed or raised after the swap; why_new=without a sync per transaction this is where a late write error shows; seam=registry.sync raises
    def test_a_failing_sync_keeps_the_previous_store(self):
        self.rebuild([report()])
        before = self.db.read_bytes()
        with mock.patch.object(registry, "sync", side_effect=OSError(5, "Input/output error")):
            with self.assertRaisesRegex(build.DatabaseRebuildError, "Input/output error"):
                self.rebuild([report(), report(pid="s2")])
            self.assertEqual(self.staged_leftovers(), [])  # before the next write, whose sweep would hide one
            with self.assertRaisesRegex(OSError, "Input/output error"):
                build._write_facts_staged(self.db, self.EMPTY_SNAPSHOT)
        self.assertEqual(before, self.db.read_bytes())
        self.assertEqual(self.staged_leftovers(), [])

    # Value: protects=a rebuild's staged copy waits for the disk once, not per transaction, and a transaction can still be rolled back; fails_when=the staged connection keeps SQLite's default sync, or its journal is switched off; why_new=the wait cost 4 to 9 % of a replay (2027-01-01); seam=none
    def test_the_staged_copy_is_written_without_a_sync_per_transaction(self):
        seen, real = [], build.pulse_store.persist_report

        def persist(store, *args, **kwargs):
            seen.append((store.execute("PRAGMA synchronous").fetchone()[0], store.execute("PRAGMA journal_mode").fetchone()[0]))
            return real(store, *args, **kwargs)

        with mock.patch.object(build.pulse_store, "persist_report", persist):
            self.rebuild([report()])
        self.assertEqual(seen, [(0, "memory")])
        with contextlib.closing(build.pulse_store.connect(self.db)) as conn:  # any other writer waits for the disk as before
            self.assertEqual((conn.execute("PRAGMA synchronous").fetchone()[0], conn.execute("PRAGMA journal_mode").fetchone()[0]), (2, "delete"))

    # Value: protects=a store on a file system without macOS's full sync (a network share) can still be built, and a real disk error still stops the build; fails_when=the refusal of F_FULLFSYNC ends the build, or every error falls back; why_new=SQLite made this fallback itself; seam=fcntl.fcntl refuses
    @unittest.skipUnless(sys.platform == "darwin", "F_FULLFSYNC is macOS's")
    def test_a_file_system_without_a_full_sync_gets_the_plain_one(self):
        path = self.root / "file"
        path.write_bytes(b"x")
        for code in (errno.ENOTSUP, errno.EINVAL, errno.ENOTTY):
            with self.subTest(code), mock.patch.object(registry.fcntl, "fcntl", side_effect=OSError(code, "refused")), \
                    mock.patch.object(registry.os, "fsync", wraps=os.fsync) as fsync:
                registry.sync(path)
                fsync.assert_called_once()
        with mock.patch.object(registry.fcntl, "fcntl", side_effect=OSError(errno.EIO, "Input/output error")), \
                self.assertRaisesRegex(OSError, "Input/output error"):
            registry.sync(path)

    # Value: protects=off macOS the finished store waits for the disk too; fails_when=the plain sync runs only as macOS's fallback; why_new=the staged copy is written without any other sync; seam=sys.platform says linux
    def test_a_system_other_than_macos_gets_the_plain_sync(self):
        path = self.root / "file"
        path.write_bytes(b"x")
        with mock.patch.object(registry.sys, "platform", "linux"), \
                mock.patch.object(registry.fcntl, "fcntl", side_effect=AssertionError("macOS only")), \
                mock.patch.object(registry.os, "fsync", wraps=os.fsync) as fsync:
            registry.sync(path)
        fsync.assert_called_once()

    # Value: protects=a swap that fails removes the staged copy, which holds the full speech text; fails_when=_replace_store lets the exception pass with the staged copy still in the private directory until the next sweep; why_new=the rebuild path called _replace_store outside any try; seam=Path.replace raises for the staged path
    def test_a_failing_swap_removes_the_staged_copy(self):
        self.rebuild([report()])
        before = self.db.read_bytes()
        real_replace = Path.replace

        def replace(path, target):
            if build._is_staged_copy(self.db.name, path.name):
                raise OSError(28, "No space left on device")
            return real_replace(path, target)

        with mock.patch.object(Path, "replace", replace):
            with self.assertRaisesRegex(build.DatabaseRebuildError, "No space left"):
                self.rebuild([report(), report(pid="s2")])
        self.assertEqual(before, self.db.read_bytes())
        self.assertEqual(self.staged_leftovers(), [])

    # Value: protects=TODOS (aj): the run summary that runs after the rebuild and before the swap removes the staged
    #   copy when it fails, whether computing it (a ChangesError on a blank or duplicate key) or printing it (a closed
    #   stderr), and keeps the old store; fails_when=the exception leaves the staged copy, which holds the full speech
    #   text, in the private directory until the next sweep; why_new=the summary ran outside the try that removes it;
    #   seam=newly_withheld_lines raises, or sys.stderr.write raises; no_claim=an interrupt (see the next test)
    def test_a_failing_run_summary_removes_the_staged_copy(self):
        import release_changes

        class ClosedStderr(io.StringIO):
            """A stderr that closes before the summary: the build's earlier lines go through."""

            def write(self, text):
                if text.startswith("[summary]"):
                    raise BrokenPipeError(32, "Broken pipe")
                return super().write(text)

        self.rebuild([report()])
        before = self.db.read_bytes()
        entries = [{"report": r, "report_path": self.root / f'{r["protocol"]["id"]}.json'} for r in (report(), report(pid="s2"))]
        with self.subTest("computing the summary fails"):
            with mock.patch.object(build, "newly_withheld_lines", side_effect=release_changes.ChangesError("blank key")), \
                    self.assertRaisesRegex(release_changes.ChangesError, "blank key"):
                self.rebuild([report(), report(pid="s2")])
            self.assertEqual(before, self.db.read_bytes())
            self.assertEqual(self.staged_leftovers(), [])
        with self.subTest("printing the summary fails"):
            with mock.patch.object(build, "newly_withheld_lines", return_value=["[summary] x"]), \
                    contextlib.redirect_stderr(ClosedStderr()), \
                    self.assertRaisesRegex(build.DatabaseRebuildError, "Broken pipe"):
                build.rebuild_database_from_entries(self.db, entries)
            self.assertEqual(before, self.db.read_bytes())
            self.assertEqual(self.staged_leftovers(), [])

    # Value: protects=TODOS (aq): a Ctrl-C (any BaseException) from the staged store's creation to the swap removes
    #   the staged copy, which holds the full speech text, and keeps the old store: while the store is opened, while
    #   reports are persisted, and while the unchanged check compares it; fails_when=the cleanup catches only
    #   Exception, or the connect and the _same_content call run outside it, so the copy stays in the private
    #   directory until the next run's sweep; why_new=only the run summary was guarded against BaseException;
    #   seam=pulse_store.connect, pulse_store.persist_report or _same_content raises KeyboardInterrupt;
    #   no_claim=a kill (SIGKILL), which no cleanup survives
    def test_an_interrupted_rebuild_removes_the_staged_copy(self):
        self.rebuild([report()])
        before = self.db.read_bytes()
        real_connect = build.pulse_store.connect

        def connect(path, *args, **kwargs):
            if build._is_staged_copy(self.db.name, Path(path).name):
                real_connect(path, *args, **kwargs).close()  # the staged file exists, then the interrupt comes
                raise KeyboardInterrupt
            return real_connect(path, *args, **kwargs)

        for label, target, attribute, fake, kwargs in (
                ("opening the staged store", build.pulse_store, "connect", {"new": connect}, {}),
                ("persisting a report", build.pulse_store, "persist_report", {"side_effect": KeyboardInterrupt}, {}),
                ("comparing it with the store", build, "_same_content", {"side_effect": KeyboardInterrupt},
                 {"keep_if_unchanged": True})):
            with self.subTest(label):
                with mock.patch.object(target, attribute, **fake) as patched, self.assertRaises(KeyboardInterrupt):
                    self.rebuild([report()], **kwargs)
                if "side_effect" in fake:
                    self.assertTrue(patched.called)
                self.assertEqual(before, self.db.read_bytes())
                self.assertEqual(self.staged_leftovers(), [])

    # Value: protects=the crash sweep takes only this store's staged copies: a prefix-named sibling store's copy and the writer lock of a store literally named like a staged copy stay, with the lock's inode; fails_when=the sweep pattern is name.*.tmp*, which deletes a held lock file and lets a second writer flock a fresh inode; why_new=all stores of one OUTPUT/data/ share one private directory; seam=none
    def test_the_sweep_takes_only_this_stores_staged_copies(self):
        self.rebuild([report()])
        odd_store = self.db.parent / f"{self.db.name}.x.tmp"
        with registry.writer_lock(odd_store):
            pass
        odd_lock = registry.writer_lock_path(odd_store)
        self.assertEqual(odd_lock.parent, self.private)
        inode = odd_lock.stat().st_ino
        sibling = self.private / f"{self.db.name}.old.abcd1234.tmp"
        sibling.write_bytes(b"x")
        own = [self.private / f"{self.db.name}.crashd01.tmp{suffix}" for suffix in ("", "-journal", "-wal", "-shm")]
        for path in own:
            path.write_bytes(b"x")
        self.rebuild([report(), report(pid="s2")])
        self.assertEqual([p.name for p in own if p.exists()], [])
        self.assertTrue(sibling.exists())
        self.assertEqual(odd_lock.stat().st_ino, inode)

    # Value: protects=the sweep predicate matches what _staged_store_path really creates, so the coupling to mkstemp's naming cannot drift unnoticed; fails_when=a Python release names mkstemp files with a dot, or the predicate stops matching the real name, so crashed copies pile up; why_new=the sweep changed from a glob to an exact name match; seam=none
    def test_a_real_staged_name_passes_the_sweep_predicate(self):
        self.rebuild([report()])
        with registry.writer_lock(self.db):
            staged = build._staged_store_path(self.db)
        try:
            for suffix in ("", "-journal"):
                self.assertTrue(build._is_staged_copy(self.db.name, staged.name + suffix), staged.name + suffix)
        finally:
            staged.unlink(missing_ok=True)
        for other in (f"{self.db.name}.writer.lock", f"{self.db.name}.old.abcd1234.tmp", "exports", self.db.name):
            self.assertFalse(build._is_staged_copy(self.db.name, other), other)

    # Value: protects=the private directory of each caller's input shape (store, both caches, the exports directory) is the one beside OUTPUT, and a store directly under the filesystem root gets a real path; fails_when=the root guard is missing, so /data/x.sqlite gives /..private, or a caller derives another directory; why_new=private_dir had no root guard; seam=none
    def test_private_dir_for_each_input_shape(self):
        for path in (self.db, politikfelder.cache_path(self.output), build.antrag_text.cache_path(self.output), self.output / "data" / "exports"):
            with self.subTest(path=path.name):
                self.assertEqual(registry.private_dir(path), self.private)
        plain = self.root / "stores" / "store.sqlite"
        self.assertEqual(registry.private_dir(plain), plain.parent.resolve() / ".store.sqlite.private")
        top = Path("/data/x.sqlite")
        self.assertEqual(registry.private_dir(top), top.resolve().parent / ".x.sqlite.private")
        self.assertNotEqual(registry.private_dir(top).name, ".private")
        self.assertEqual(registry.private_dir(top).parent, top.resolve().parent)

    # Value: protects=a symlink in place of the private directory is refused before the sweep, so a decoy directory's files are neither deleted nor written; fails_when=mkdir(exist_ok=True) accepts the link and the sweep unlinks matching files in its target; why_new=an attacker in a shared /tmp can plant the link; seam=none
    def test_a_symlinked_private_dir_is_refused_before_the_sweep(self):
        self.rebuild([report()])
        before = self.db.read_bytes()
        decoy = self.root / "decoy"
        decoy.mkdir()
        victim = decoy / f"{self.db.name}.decoy01.tmp"
        victim.write_bytes(b"x")
        shutil.rmtree(self.private)
        self.private.symlink_to(decoy)
        with self.assertRaisesRegex(build.DatabaseRebuildError, "symbolic link"):
            self.rebuild([report(), report(pid="s2")])
        self.assertEqual([p.name for p in decoy.iterdir()], [victim.name])
        self.assertEqual(before, self.db.read_bytes())

    # Value: protects=a symlinked exports/ in the private directory is refused before the export sweep, which would otherwise delete everything in the link's target; fails_when=_export_lock only mkdirs (exist_ok), so _sweep_stale_work empties the decoy; why_new=the export sweep deletes every entry but .lock; seam=none
    def test_a_symlinked_exports_dir_is_refused_before_the_export_sweep(self):
        db = self.root / "pulse.sqlite"
        _daten_fixture.seed_store(db)
        exports_dir = self.output / "data" / "exports"
        exports_dir.mkdir(parents=True)
        work = data_export.export_work_dir(exports_dir)
        self.assertEqual(work.parent, self.private)
        self.private.mkdir(mode=0o700)
        decoy = self.root / "decoy"
        (decoy / "sub").mkdir(parents=True)
        (decoy / "file.txt").write_bytes(b"x")
        (decoy / "sub" / "inner.txt").write_bytes(b"y")
        work.symlink_to(decoy)
        with mock.patch.object(build.build_revision, "authored_inputs_problem", return_value=None):
            with self.assertRaisesRegex(PermissionError, "symbolic link"):
                data_export.export_distribution_data(db, exports_dir, readiness=READINESS, license_text="", commit="abc123")
        self.assertEqual(sorted(p.name for p in decoy.iterdir()), ["file.txt", "sub"])
        self.assertEqual([p.name for p in (decoy / "sub").iterdir()], ["inner.txt"])

    # Value: protects=ensure_private_dir refuses a foreign owner, a regular file and a dangling link with the real reason, repairs a group-writable directory of its own, and refuses when the repair does not hold; fails_when=a branch is dropped, so a planted directory is used, a file is reported as a mkdir failure, or a file system without POSIX modes is silently accepted; why_new=new helper; seam=person_registry._euid names another user, os.chmod is a no-op
    def test_a_foreign_private_dir_is_refused_and_a_group_writable_one_repaired(self):
        own = self.root / "own"
        own.mkdir()
        with mock.patch.object(registry, "_euid", return_value=os.geteuid() + 1):
            with self.assertRaisesRegex(PermissionError, "owned by uid"):
                registry.ensure_private_dir(own)
        own.chmod(0o775)
        self.assertEqual(registry.ensure_private_dir(own), own)
        self.assertEqual(stat.S_IMODE(own.stat().st_mode), 0o700)
        own.chmod(0o775)
        with mock.patch.object(registry.os, "chmod"):
            with self.assertRaisesRegex(PermissionError, "cannot be changed"):
                registry.ensure_private_dir(own)
        plain_file = self.root / "plain"
        plain_file.write_bytes(b"x")
        with self.assertRaisesRegex(PermissionError, "not a directory"):
            registry.ensure_private_dir(plain_file)
        dangling = self.root / "dangling"
        dangling.symlink_to(self.root / "nowhere")
        with self.assertRaisesRegex(PermissionError, "symbolic link"):
            registry.ensure_private_dir(dangling)
        self.assertFalse((self.root / "nowhere").exists())
        fresh = self.root / "deep" / "fresh"
        self.assertEqual(registry.ensure_private_dir(fresh), fresh)
        self.assertEqual(stat.S_IMODE(fresh.stat().st_mode), 0o700)

    # Value: protects=an export on a fresh OUTPUT under umask 002 (Debian per-user groups, many CI images) succeeds and leaves 0700 directories, because the helper repairs the group-writable directory pathlib's mkdir(parents=True) made; fails_when=ensure_private_dir refuses group write bits instead of repairing them, which stops every export there; why_new=export_distribution_data creates the private directory itself, before any writer_lock; seam=none
    def test_an_export_under_umask_002_creates_a_usable_private_dir(self):
        db = self.root / "pulse.sqlite"
        _daten_fixture.seed_store(db)
        exports_dir = self.output / "data" / "exports"
        old = os.umask(0o002)
        self.addCleanup(os.umask, old)
        self.assertFalse(self.private.exists())
        with mock.patch.object(build.build_revision, "authored_inputs_problem", return_value=None):
            data_export.export_distribution_data(db, exports_dir, readiness=READINESS, license_text="", commit="abc123")
        for directory in (self.private, self.private / "exports"):
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700, directory)

    # Value: protects=a refused private directory makes the Vorgang cache fall back to the cache's own directory, and the stale-temp sweep never runs inside the link's target; fails_when=write_atomic accepts the symlinked private directory, so its sweep deletes an old temp file of another directory (and a staged save lands there); why_new=write_atomic now refuses a symlinked private directory; seam=os.utime ages the planted file past STALE_TEMP_SECONDS
    def test_the_vorgang_cache_falls_back_when_the_private_dir_is_refused(self):
        decoy = self.root / "decoy"
        decoy.mkdir()
        planted = decoy / ".dip-vorgang-cache.json.planted.tmp"
        planted.write_bytes(b"x")
        old = os.stat(planted).st_mtime - 2 * politikfelder.STALE_TEMP_SECONDS
        os.utime(planted, (old, old))
        self.private.symlink_to(decoy)
        politikfelder.save_cache(self.output, {"version": 1, "vorgaenge": {}, "dokumentnummern": {}})
        self.assertTrue(politikfelder.cache_path(self.output).is_file())
        self.assertEqual([p.name for p in decoy.iterdir()], [planted.name])

    # Value: protects=a private directory that cannot be created (OUTPUT's parent is read-only) fails with a message naming the requirement and the doc; fails_when=the bare OSError returns, so the operator sees only a permission error with no reason; why_new=the private directory lives beside OUTPUT, which not every deployment can write; seam=none
    def test_an_unwritable_private_dir_parent_names_the_requirement(self):
        if os.geteuid() == 0:
            self.skipTest("root can write anywhere")
        parent = self.root / "readonly"
        output = parent / "site"
        (output / "data").mkdir(parents=True)
        self.db = output / "data" / "open-parlament.sqlite"
        parent.chmod(0o555)
        self.addCleanup(parent.chmod, 0o755)
        with self.assertRaises(build.DatabaseRebuildError) as caught:
            self.rebuild([report()])
        self.assertIn("parent must be writable", str(caught.exception))
        self.assertIn("docs/stable-ids.md", str(caught.exception))

    # Value: protects=every file of a published export generation, the table CSVs included, is world-readable, so a web server running as another user serves it; fails_when=_write_csv writes through mkstemp and renames the 0600 file in unchanged; why_new=24 table CSVs were published at 0600 while the manifest and recipe files were 0644; seam=none
    def test_every_published_export_file_is_world_readable(self):
        db = self.root / "pulse.sqlite"
        _daten_fixture.seed_store(db)
        exports_dir = self.output / "data" / "exports"
        with mock.patch.object(build.build_revision, "authored_inputs_problem", return_value=None):
            manifest = data_export.export_distribution_data(db, exports_dir, readiness=READINESS, license_text="", commit="abc123")
        files = [p for p in exports_dir.rglob("*") if p.is_file()]
        self.assertTrue(any(p.name.endswith("-local.csv.gz") for p in files))
        for path in files:
            self.assertEqual(path.stat().st_mode & 0o044, 0o044, f"{path.relative_to(exports_dir)} is {oct(path.stat().st_mode)}")

    def export(self, db, exports_dir):
        with mock.patch.object(build.build_revision, "authored_inputs_problem", return_value=None):
            return data_export.export_distribution_data(db, exports_dir, readiness=READINESS, license_text="", commit="abc123")

    # Value: protects=ensure_private_dir repairs group and other read bits too, so file names in a private directory created under umask 022 (or found at 0755) are not listed to other users; fails_when=the repair tests only 0o022, leaving a 0755 directory as it is; why_new=the repair covered write bits only; seam=none
    def test_a_world_readable_private_dir_is_repaired(self):
        own = self.root / "own"
        own.mkdir()
        for mode in (0o755, 0o750, 0o701):
            with self.subTest(mode=oct(mode)):
                own.chmod(mode)
                self.assertEqual(registry.ensure_private_dir(own), own)
                self.assertEqual(stat.S_IMODE(own.stat().st_mode), 0o700)

    # Value: protects=an export run before any writer lock, under the usual umask 022, leaves the private directory and exports/ at 0700; fails_when=export_distribution_data mkdirs the work directory with parents=True (the parent takes the umask, 0755) and nothing repairs read bits; why_new=a standalone export left .OUTPUT.private at 0755; seam=none
    def test_an_export_under_umask_022_leaves_a_private_dir_others_cannot_read(self):
        db = self.root / "pulse.sqlite"
        _daten_fixture.seed_store(db)
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        self.assertFalse(self.private.exists())
        self.export(db, self.output / "data" / "exports")
        for directory in (self.private, self.private / "exports"):
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700, directory)

    # Value: protects=a symlinked private directory stops an export before anything is created in the link's target; fails_when=the work directory is made with mkdir(parents=True, exist_ok=True) first, so the decoy gets an empty exports/ before the refusal; why_new=only the symlinked exports/ case was tested; seam=none
    def test_a_symlinked_private_dir_gets_no_exports_dir_before_the_refusal(self):
        db = self.root / "pulse.sqlite"
        _daten_fixture.seed_store(db)
        decoy = self.root / "decoy"
        decoy.mkdir()
        self.private.symlink_to(decoy)
        with self.assertRaisesRegex(PermissionError, "symbolic link"):
            self.export(db, self.output / "data" / "exports")
        self.assertEqual(list(decoy.iterdir()), [])

    # Value: protects=a dangling exports symlink in the private directory is refused with the symlink reason; fails_when=mkdir(exist_ok=True) meets the link first and reports a bare "File exists"; why_new=the work directory was not created through ensure_private_dir; seam=none
    def test_a_dangling_exports_symlink_names_the_symlink(self):
        db = self.root / "pulse.sqlite"
        _daten_fixture.seed_store(db)
        exports_dir = self.output / "data" / "exports"
        self.private.mkdir(mode=0o700)
        work = data_export.export_work_dir(exports_dir)
        work.symlink_to(self.root / "nowhere")
        with self.assertRaisesRegex(PermissionError, "symbolic link"):
            self.export(db, exports_dir)
        self.assertFalse((self.root / "nowhere").exists())

    # Value: protects=a failing chmod of a table CSV's temp file closes the fd and removes the temp file; fails_when=os.fchmod runs before the try that unlinks it, so the 0600 temp file and its fd leak into the export scratch directory; why_new=the fchmod sat outside the cleanup; seam=build.os.fchmod raises
    def test_a_failing_csv_chmod_leaves_no_temp_file(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        conn.execute("INSERT INTO t VALUES (1, 'a')")
        target = self.root / "out"
        target.mkdir()
        with mock.patch.object(build.os, "fchmod", side_effect=OSError(1, "Operation not permitted")) as fchmod:
            with self.assertRaisesRegex(OSError, "Operation not permitted"):
                data_export._write_csv(conn, "t", [{"name": "id", "pk": 1}, {"name": "v", "pk": 0}], target / "t.csv.gz")
        self.assertEqual(list(target.iterdir()), [])
        fd = fchmod.call_args.args[0]
        with self.assertRaises(OSError):  # the fd is closed, not leaked
            os.fstat(fd)

    # Value: protects=a private directory on another file system than the store stops the rebuild before staging, with the reason, and leaves the store as it was; fails_when=the st_dev check is dropped, so the staged copy is written across file systems and the final rename fails (EXDEV) after a full rebuild, or is not atomic; why_new=the refusal had no test; seam=Path.stat reports another st_dev for the private directory
    def test_a_private_dir_on_another_file_system_is_refused(self):
        self.rebuild([report()])
        before = self.db.read_bytes()
        real_stat = Path.stat
        private = self.private

        def stat_(path, *args, **kwargs):
            result = real_stat(path, *args, **kwargs)
            if path == private:
                return _with_field(result, stat.ST_DEV, result.st_dev + 1)
            return result

        with mock.patch.object(build.pulse_store, "persist_report") as persist, mock.patch.object(Path, "stat", stat_):
            with self.assertRaisesRegex(build.DatabaseRebuildError, "another file system"):
                self.rebuild([report(), report(pid="s2")])
        persist.assert_not_called()
        self.assertEqual(before, self.db.read_bytes())
        self.assertEqual(self.staged_leftovers(), [])

    # Value: protects=the staged copy is given the store's group at staging and again at the swap, also on a user with one group (single-group CI, where the real-chown tests skip); fails_when=_keep_store_group's chown is dropped or not called for the staged copy, so a store chgrp'ed to the web server's group loses that group; why_new=both group-keeping tests skip without a second group; seam=Path.stat gives the store another gid, build.os.chown records instead of changing the group
    def test_the_staged_copy_is_chowned_to_the_store_group_without_a_second_group(self):
        self.rebuild([report()])
        real_stat = Path.stat
        db = self.db
        gid = db.stat().st_gid + 1

        def stat_(path, *args, **kwargs):
            result = real_stat(path, *args, **kwargs)
            if path == db:
                return _with_field(result, stat.ST_GID, gid)
            return result

        for write in (lambda: self.rebuild([report(), report(pid="s2")]),
                      lambda: build._write_facts_staged(self.db, self.EMPTY_SNAPSHOT)):
            with self.subTest(write=write), mock.patch.object(Path, "stat", stat_), \
                    mock.patch.object(build.os, "chown") as chown:
                write()
            staged = [call.args for call in chown.call_args_list if build._is_staged_copy(self.db.name, Path(call.args[0]).name)]
            self.assertGreaterEqual(len(staged), 2, chown.call_args_list)  # at staging and at the swap
            self.assertEqual({(args[1], args[2]) for args in staged}, {(-1, gid)})


if __name__ == "__main__":
    unittest.main()
