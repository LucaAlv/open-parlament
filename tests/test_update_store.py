from __future__ import annotations

import contextlib
import fcntl
import io
import itertools
import json
import os
import plistlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import dip_cache
import person_registry
import update_store
from test_compare_store_values import make_output
from test_stammdaten import FakeResponse, whole_bundestag_zip

NOW = datetime(2026, 12, 17, 4, 0, tzinfo=timezone.utc)
OLD = {"21/108": [("R1", "SPD", 100, None)], "21/109": [("R2", "SPD", 50, None)]}
NEW = {**OLD, "21/110": [("R3", "SPD", 70, None)], "21/111": [("R4", "SPD", 80, None)]}


class FakeTools(update_store.Tools):
    """The outside world: DIP, the build, the gate and the release script. A
    command does to the store copy what the real one would; the rest is real."""

    def __init__(self, work: Path) -> None:
        self.fetched = make_output(work / "fetched", protocols=NEW, sprechrolle=True)
        self.missing = update_store.Missing(new=["21/110", "21/111"], again=[], waiting=["21/112"])
        self.catalog = '{"protocols": ["as the check fetched it"]}'
        self.revision = update_store.Code("a" * 12, "scripts-1")
        self.version = "2026.12.17"
        self.commands: list[tuple[str, ...]] = []
        self.notices: list[str] = []
        self.notification_shown = True
        self.exit_codes: dict[str, int] = {}
        self.log_text: dict[str, str] = {}
        self.receipt = {"checks": {"replay_exit_0": True, "all_passed": True}}
        self.before = {}
        self.stammdaten: list[Path] = []
        self.stammdaten_fails = None
        #: What ``asleep`` answers, the last one first.
        self.sleeps: list[bool] = []
        self.check_pauses: list[float] = []

    def keep_stammdaten(self, site, cache):
        self.stammdaten.append(site)
        if self.stammdaten_fails:
            raise self.stammdaten_fails
        return False

    def missing_sittings(self, site, cache, *, sleep):
        self.check_pauses.append(sleep)
        if isinstance(self.missing, Exception):
            raise self.missing
        (cache / "data").mkdir(parents=True, exist_ok=True)
        (cache / "data" / update_store.build_site.facts.CATALOG_FILENAME).write_text(self.catalog, encoding="utf-8")
        return self.missing

    def code(self):
        if isinstance(self.revision, Exception):
            raise self.revision
        return self.revision

    def release_version(self, today):
        return self.version

    def asleep(self):
        return bool(self.sleeps and self.sleeps.pop())

    def notify(self, text):
        self.notices.append(text)
        return self.notification_shown

    def step(self, command):
        if command[0] == "prefetch_dip_bulk.py":
            return "persons"
        if "--fetch-vorgaenge" in command:
            return "vorgaenge"
        if "--backfill-incomplete" in command:
            return "update"
        if "--repersist" in command:
            return "replay"
        if "--data-tag" in command:
            return "export"
        return "gate" if command[0] == "validate_store_gate.py" else "release"

    def run(self, command, log):
        step = self.step(command)
        self.commands.append((step, *command))
        self.before.get(step, lambda: None)()
        log.write_text(self.log_text.get(step, ""), encoding="utf-8")
        if step == "update" and (not self.exit_codes.get(step) or "[summary]" in self.log_text.get(step, "")):
            site = Path(command[command.index("--output-dir") + 1])
            shutil.copyfile(self.fetched / "data/open-parlament.sqlite", site / "data/open-parlament.sqlite")
        if step == "gate":
            Path(command[command.index("--receipt") + 1]).write_text(json.dumps(self.receipt), encoding="utf-8")
        return self.exit_codes.get(step, 0)

    def steps(self):
        return [command[0] for command in self.commands if command[0] != "persons"]


class UpdateStoreTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.site = make_output(self.work / "context" / "site", protocols=OLD, sprechrolle=True)
        private = update_store.private_dir(self.site)
        private.mkdir(mode=0o700)
        (private / "mark").write_text("old")
        (private / "mdb-stammdaten.zip").write_text("Stand 1")
        self.store_update = self.work / "context" / "store-update"
        self.tools = FakeTools(self.work)

    def main(self, *args, now=NOW):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = update_store.main([*args, "--output-dir", str(self.site)], tools=self.tools, now=now)
        return code, stdout.getvalue() + stderr.getvalue()

    def sittings(self, site=None):
        with contextlib.closing(sqlite3.connect((site or self.site) / "data/open-parlament.sqlite")) as conn:
            return sorted(number for (number,) in conn.execute("SELECT document_number FROM protocols"))

    def report(self):
        return (self.work / "context/store-update/report.md").read_text(encoding="utf-8")

    def failure(self):
        return (self.work / "context/store-update/failure.md").read_text(encoding="utf-8")

    def fetch_brings(self, **store):
        shutil.rmtree(self.tools.fetched)
        make_output(self.tools.fetched, sprechrolle=True, **store)


class RunTests(UpdateStoreTestCase):
    # Value: protects=every daily run asks for the MdB-Stammdaten, also when DIP is silent or has nothing new, and a Bundestag
    #   outage neither stops the update nor stays silent for good; fails_when=the archive waits for a new sitting, a failure
    #   ends the run, or a week of failures says nothing; why_new=TODOS, "A version of the MdB-Stammdaten nobody fetches is
    #   still lost"; seam=main with the download faked
    def test_every_run_keeps_the_newest_stammdaten(self) -> None:
        self.tools.missing = update_store.Missing(new=[], again=[], waiting=[])
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertNotIn("downloaded", output)  # the archive holds the newest version already
        self.assertEqual(self.tools.stammdaten, [self.site])
        self.tools.stammdaten_fails = update_store.build_site.stammdaten.StammdatenError("timed out")
        for day, notices in ((1, 0), (7, 0), (8, 1), (9, 1)):
            with self.subTest(day=day):
                code, output = self.main("run", now=NOW + timedelta(days=day))
                self.assertEqual((code, len(self.tools.notices)), (0, notices), output)
                self.assertIn("timed out", output)
        self.tools.stammdaten_fails = None
        self.main("run", now=NOW + timedelta(days=10))
        self.tools.stammdaten_fails = OSError("disk full")
        self.assertEqual(self.main("run", now=NOW + timedelta(days=11))[0], 0)
        self.assertEqual(len(self.tools.notices), 1)
        self.tools.missing = update_store.DipUnreachable("DIP is silent")
        self.main("run", now=NOW + timedelta(days=12))
        self.assertEqual(len(self.tools.stammdaten), 8)
        with self.subTest("a second week of failures is announced again"):
            self.main("run", now=NOW + timedelta(days=18))
            self.assertEqual(sum("Stammdaten" in notice for notice in self.tools.notices), 2)

    # Value: protects=a week without a version is announced until the owner has seen it, and certificates that cannot be read
    #   do not stop the update; fails_when=a notification the system refused counts as given, or an UpdateError of the step
    #   ends the run; why_new=review of claude/stammdaten-daily, 2026-12-31; seam=main with the download faked
    def test_a_stammdaten_notice_nobody_saw_comes_again(self) -> None:
        self.tools.missing = update_store.Missing(new=[], again=[], waiting=[])
        self.tools.stammdaten_fails = update_store.UpdateError("no certificates")
        for day, shown, notices in ((0, True, 0), (7, False, 1), (8, True, 2), (9, True, 2)):
            with self.subTest(day=day):
                self.tools.notification_shown = shown
                code, output = self.main("run", now=NOW + timedelta(days=day))
                self.assertEqual((code, len(self.tools.notices)), (0, notices), output)

    # Value: protects=the daily run really asks the Bundestag and archives beside the store it keeps, whose own file stays;
    #   fails_when=the step is not wired to stammdaten.keep_newest or gets another store; why_new=the test above replaces the
    #   step; seam=main with the server faked
    def test_a_run_archives_the_served_stammdaten_beside_the_store(self) -> None:
        self.tools.missing = update_store.Missing(new=[], again=[], waiting=[])
        self.tools.keep_stammdaten = lambda site, cache: update_store.Tools.keep_stammdaten(self.tools, site, cache)
        body = whole_bundestag_zip(self.work / "served.zip")
        with mock.patch.dict(os.environ, SSL_CERT_FILE="given"), \
                mock.patch("urllib.request.OpenerDirector.open", side_effect=lambda request, timeout=None: FakeResponse(body, '"new"')):
            code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertIn("downloaded", output)
        private = update_store.private_dir(self.site)
        self.assertEqual([path.read_bytes() for path in (private / "stammdaten-versions").glob("*.zip")], [body])
        self.assertEqual((private / "mdb-stammdaten.zip").read_text(), "Stand 1")

    # Value: protects=new sittings reach the store you use only after every check ran on a copy; fails_when=a step is skipped, runs on the store itself, or the checked copy is not the one swapped in; why_new=the steps were run by hand; seam=main with DIP, the build, the gate and the release script faked; no_claim=what those scripts do
    def test_a_clean_update_replaces_the_store_and_keeps_the_previous_one(self) -> None:
        for step in ("update", "replay", "gate", "export", "release"):
            self.tools.before[step] = lambda: self.assertEqual(self.sittings(), sorted(OLD))
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["update", "replay", "gate", "export", "release"])
        self.assertFalse([command for command in self.tools.commands if str(self.site) in command])
        self.assertEqual(self.sittings(), sorted(NEW))
        self.assertEqual(self.sittings(self.work / "context/store-update/previous"), sorted(OLD))
        self.assertEqual(len(self.tools.notices), 1)
        self.assertIn("21/110, 21/111", self.tools.notices[0])
        self.assertIn("21/112", self.report())

    # Value: protects=the release rehearsal meets the receipt of this run's own gate, and an export the build dates as the
    #   gate did: past a month's end another date completes a month, rewrites the facts and with them the store the
    #   receipt names; fails_when=every nightly report says --publish would refuse for want of a receipt, or on the first
    #   of a month because the store differs; why_new=--publish needs the receipt; seam=main with the commands recorded;
    #   no_claim=what the release script checks (test_publish_release)
    def test_the_rehearsal_gets_the_gates_receipt_and_date(self) -> None:
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        gate, export, release = ([command for command in self.tools.commands if command[0] == step][0] for step in ("gate", "export", "release"))
        self.assertEqual(release[release.index("--gate-receipt") + 1], gate[gate.index("--receipt") + 1])
        self.assertEqual(export[export.index("--today") + 1], gate[gate.index("--today") + 1])

    def persons(self, **ages: int) -> None:
        """Give the store a person cache: for each Wahlperiode (``wp18``) 60 persons fetched that many days before NOW."""
        cache = dip_cache.DipCache(self.site, None, NOW)
        for name, days in ages.items():
            for number in range(60):
                person_id = f"{name}-{number}"
                cache.persons[person_id] = {"id": person_id}
                cache.person_fetched_at[person_id] = (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cache.save()

    def lists_fetched_first(self) -> list[str]:
        self.tools.commands.clear()
        self.main("run", "--fresh")
        first = list(itertools.takewhile(lambda command: command[0] != "update", self.tools.commands))
        self.assertLess(len(first), len(self.tools.commands), "the build did not start")
        self.assertTrue(all(command[1] == "prefetch_dip_bulk.py" and "--persons" in command for command in first), first)
        return [command[command.index("--wahlperiode") + 1] for command in first]

    # Value: protects=the new sittings are asked for before the 39 requests of the person lists, unless the sittings would cost more without them; fails_when=the lists always come first, or an expired cache costs a request per person; why_new=DIP went silent after 89 requests, 39 of them for lists the cache still held (2026-12-30); seam=main, the commands before the build; no_claim=that the build fetches and keeps the lists (test_backfill)
    def test_the_person_lists_come_first_only_when_the_persons_expired(self) -> None:
        self.tools.exit_codes["update"] = 1
        every = ["18", "19", "20", "21"]
        self.assertEqual(self.lists_fetched_first(), every)  # no cache at all
        self.persons(wp18=13, wp21=13)
        self.assertEqual(self.lists_fetched_first(), [])
        self.persons(wp18=31, wp21=31)
        self.assertEqual(self.lists_fetched_first(), every)

    # Value: protects=a run that stopped between two lists asks only for the others; fails_when=it starts over with the first; seam=main over a copy whose cache holds two lists of today
    def test_a_person_list_of_today_is_not_fetched_again(self) -> None:
        self.tools.exit_codes["update"] = 1
        self.persons(wp18=31, wp19=31, wp20=31, wp21=31)
        cache = dip_cache.DipCache.load(self.site, newest_wahlperiode=None, now=NOW)
        for wahlperiode in (18, 19):
            cache.keep_person_list(wahlperiode, [{"id": f"wp{wahlperiode}-{number}"} for number in range(60)])
        cache.save()
        self.assertEqual(self.lists_fetched_first(), ["20", "21"])

    def test_the_build_fetches_the_roster(self) -> None:
        self.main("run")
        (update,) = [command for command in self.tools.commands if command[0] == "update"]
        self.assertEqual(update[update.index("--enrich") + 1], "mp-roster")

    # Value: protects=the build finds the list of sittings the check has just fetched, so it asks DIP for the newest Wahlperiode only; fails_when=the copy keeps the store's older list, which the build fetches anew in 47 requests before the first sitting; why_new=DIP went silent after 89 requests, at the first one for a new sitting (2026-12-30); seam=main, the catalog in the copy when the build starts; no_claim=how the build merges it (CatalogReuseTests)
    def test_the_build_gets_the_catalog_of_the_check(self) -> None:
        seen = []
        catalog = self.work / "context/store-update/candidate/data" / update_store.build_site.facts.CATALOG_FILENAME
        self.tools.before["update"] = lambda: seen.append(catalog.read_text(encoding="utf-8"))
        self.tools.exit_codes["update"] = 1
        self.main("run")
        self.tools.catalog = '{"protocols": ["of the next check"]}'
        self.main("run")
        self.assertEqual(seen, ['{"protocols": ["as the check fetched it"]}', '{"protocols": ["of the next check"]}'])

    # Value: protects=the first update after a schema change goes through; fails_when=the online build meets the old schema, which it refuses, so every run fails until someone replays the store by hand; why_new=the build refused a copy of the reference store with an older schema (review of PR 301, 2026-12-17); seam=main over a store that lacks the newest column; no_claim=that the replay upgrades it (build_site.py --repersist)
    def test_a_store_of_an_older_schema_is_replayed_before_the_fetch(self) -> None:
        with contextlib.closing(sqlite3.connect(self.site / "data/open-parlament.sqlite")) as conn, conn:
            conn.execute("ALTER TABLE withheld_turns DROP COLUMN would_be")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["vorgaenge", "replay", "update", "replay", "gate", "export", "release"])

    # Value: protects=an old store whose Vorgänge DIP did not give stays as it is, and the run says so; fails_when=the update goes on to the replay, which refuses for the same Vorgänge; why_new=the step is new; seam=main with the step's exit code given
    def test_an_old_store_waits_when_dip_leaves_a_vorgang_open(self) -> None:
        with contextlib.closing(sqlite3.connect(self.site / "data/open-parlament.sqlite")) as conn, conn:
            conn.execute("ALTER TABLE withheld_turns DROP COLUMN would_be")
        self.tools.exit_codes["vorgaenge"] = 1
        code, output = self.main("run")
        self.assertEqual((code, self.tools.steps(), self.sittings()), (2, ["vorgaenge"], sorted(OLD)), output)

    # Value: protects=every step that asks DIP keeps the pause the operator chose; fails_when=one of them uses its own two seconds, so a test of a longer pause measures nothing, or a pause no clock can keep is accepted; why_new=whether a longer pause keeps DIP answering is to be measured; seam=main, the commands it runs
    def test_the_pause_reaches_every_step_that_asks_dip(self) -> None:
        with contextlib.closing(sqlite3.connect(self.site / "data/open-parlament.sqlite")) as conn, conn:
            conn.execute("ALTER TABLE withheld_turns DROP COLUMN would_be")
        code, output = self.main("run", "--sleep", "5")
        self.assertEqual(code, 0, output)
        asking = [command for command in self.tools.commands if command[0] in ("persons", "vorgaenge", "update")]
        self.assertEqual({command[0] for command in asking}, {"persons", "vorgaenge", "update"})
        self.assertEqual([command[command.index("--sleep") + 1] for command in asking], ["5.0"] * len(asking))
        self.assertEqual(self.tools.check_pauses, [5.0])
        self.assertEqual(self.main("run")[0], 0)
        self.assertEqual(self.tools.check_pauses, [5.0, 2.0])
        for arguments in (("run", "--sleep", "-1"), ("run", "--sleep", "nan"), ("run", "--sleep", "inf"), ("run", "--sleep", "1e100"), ("accept", "--sleep", "5"), ("schedule", "--sleep", "5")):
            with self.subTest(arguments), self.assertRaises(SystemExit):
                self.main(*arguments)

    # Value: protects=a run that starts while the Mac sleeps with a closed lid asks for nothing until it is awake, and is dated then; fails_when=its requests time out in the 20 seconds the Mac wakes for, as on 2026-12-31, 01:28, or the store is built for the day before; why_new=launchd starts the 04:00 job in such a moment; seam=main with the system's answer given
    def test_a_sleeping_mac_is_waited_for(self) -> None:
        self.tools.sleeps = [False, True, True]
        pauses = []
        with mock.patch.object(update_store.time, "sleep", side_effect=lambda seconds: pauses.append((seconds, list(self.tools.stammdaten)))):
            code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual([asked for _seconds, asked in pauses], [[], []])
        self.assertEqual(output.count("lid"), 1, output)

    # Value: protects=a run that waited for the Mac past midnight is dated when it starts to work; fails_when=the time is taken before the wait, so the store is built for the day before; why_new=the test above hands the time in; seam=main with the clock given
    def test_a_run_is_dated_after_the_wait(self) -> None:
        clock = [NOW]
        self.tools.sleeps = [False, True]
        with mock.patch.object(update_store, "datetime", wraps=datetime) as given, \
                mock.patch.object(update_store, "Update", wraps=update_store.Update) as made, \
                mock.patch.object(update_store.time, "sleep", side_effect=lambda _seconds: clock.append(NOW + timedelta(days=1))):
            given.now.side_effect = lambda _zone: clock[-1]
            self.main("run", now=None)
        self.assertEqual(made.call_args.args[2], NOW + timedelta(days=1))

    # Value: protects=a store from before schema 12 is updated too; fails_when=every step runs and the report then stops with "no such table"; why_new=review, 2026-12-18; seam=main over a store without the table
    def test_a_table_the_old_store_lacks_has_no_count(self) -> None:
        with contextlib.closing(sqlite3.connect(self.site / "data/open-parlament.sqlite")) as conn, conn:
            conn.execute("DROP TABLE withheld_units")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertIn("| Withheld Reden | – | 0 |", self.report())

    # Value: protects=a day without new sittings costs one check and disturbs nobody; fails_when=it copies, builds or notifies; why_new=the job runs daily, sittings come in about 20 weeks a year; seam=main
    def test_a_day_without_new_sittings_stops_after_the_check(self) -> None:
        self.tools.missing = update_store.Missing([], [], ["21/112"])
        code, output = self.main("run")
        self.assertEqual((code, self.tools.commands, self.tools.notices), (0, [], []), output)
        self.assertFalse((self.work / "context/store-update/candidate").exists())

    # Value: protects=a sitting that stays open (a cut file DIP has not indexed, a vote list that lags) is tried weekly, not nightly; fails_when=it starts an hour's run each night, or is never tried again; why_new=21/115 was in that state on 2026-12-17; seam=main on three dates
    def test_a_sitting_left_open_is_fetched_again_after_a_week(self) -> None:
        self.main("run")
        self.tools.commands.clear()
        self.tools.missing = update_store.Missing([], ["21/110"], [])
        self.main("run", now=NOW + timedelta(days=6))
        self.assertEqual(self.tools.commands, [])
        self.main("run", now=NOW + timedelta(days=7))
        self.assertEqual(self.tools.steps()[0], "update")


class HeldTests(UpdateStoreTestCase):
    """A check that fails leaves the store as it is and says what to decide."""

    def assert_held(self, *fragments):
        code, output = self.main("run")
        self.assertEqual(code, update_store.HELD, output)
        self.assertEqual(self.sittings(), sorted(OLD))
        self.assertEqual(len(self.tools.notices), 1)
        self.assertIn("needs a decision", self.tools.notices[0])
        for fragment in fragments:
            self.assertIn(fragment, self.report())

    # Value: protects=a figure of a sitting already in the store never changes unseen; fails_when=the clone is swapped in although 21/108 moved; why_new=compare_store_values exits 0 whatever moved; seam=main over two real stores
    def test_a_moved_figure_of_an_old_sitting_holds_the_update(self) -> None:
        shutil.rmtree(self.tools.fetched)
        make_output(self.tools.fetched, protocols={**NEW, "21/108": [("R1", "SPD", 90, None)]}, sprechrolle=True)
        self.assert_held("21/108: characters and Zusammenschluss of each Rede")

    # Value: protects=a failed gate holds the store and the report names the check and each speech to decide on; fails_when=the gate's exit code is ignored, or the reader must open the receipt to learn what to decide; why_new=on 2026-12-17 eight units of four sittings needed this; seam=main with a receipt of the gate's shape
    def test_a_failed_gate_holds_the_update_and_names_the_speeches(self) -> None:
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {
            "checks": {"replay_exit_0": True, "no_unlisted_dip_typed_rede": False, "all_passed": False},
            "dip_typed_reden": {"reports": 4, "problems": [], "rows": [{
                "document_number": "21/110", "rede_id": "ID2111004100", "speaker": "Karsten Hilse", "page": "13951B",
                "dip": ["kurzintervention"], "stored": "rede", "remedy": "list it as kurzintervention, or as rede where DIP is wrong"}]},
        }
        self.assert_held("no_unlisted_dip_typed_rede", "21/110 ID2111004100", "Karsten Hilse", "13951B", "list it as kurzintervention")
        self.assertNotIn("export", self.tools.steps())

    # Value: protects=a refused release export or dry run holds the store; fails_when=only the gate can hold it; why_new=the tagged export refuses states the gate does not; seam=main
    def test_a_refused_export_or_dry_run_holds_the_update(self) -> None:
        for step in ("export", "release"):
            with self.subTest(step):
                self.setUp()
                self.tools.exit_codes[step] = 1
                self.tools.log_text[step] = "starting\nerror: release 2026.12.17 was not exported: why\n"
                self.assert_held("error: release 2026.12.17 was not exported: why")

    # Value: protects=a sitting DIP listed with XML but the fetch did not bring holds the update; fails_when=a run that fetched one of two reads as complete; why_new=the build skips a sitting it cannot build and can still exit 0; seam=main
    def test_a_sitting_the_fetch_did_not_bring_holds_the_update(self) -> None:
        self.tools.missing = update_store.Missing(["21/110", "21/111", "21/113"], [], [])
        self.assert_held("21/113 was not fetched")


class NoteTests(UpdateStoreTestCase):
    # Value: protects=a vote list that reaches a sitting late goes in by itself and is named; fails_when=the sitting the run fetched again for it holds the update, or a sitting nobody fetched gains votes unseen; why_new=every successful retry was held (review, 2026-12-17); seam=main over two real stores
    def test_what_a_sitting_fetched_again_gains_is_reported_not_held(self) -> None:
        self.fetch_brings(protocols=NEW, votes=[("v9", "2026-03-04", "21/109", "yes", "SPD")])
        for again, expected in (([], update_store.HELD), (["21/109"], 0)):
            with self.subTest(again=again):
                self.tools.missing = update_store.Missing(["21/110", "21/111"], again, [])
                code, output = self.main("run")
                self.assertEqual(code, expected, output)
                self.assertIn("21/109: leading votes, votes", self.report())

    # Value: protects=a weekly retry that finds nothing disturbs nobody; fails_when=it announces an updated store; why_new=review, 2026-12-17; seam=main
    def test_a_retry_that_brings_nothing_is_silent(self) -> None:
        self.fetch_brings(protocols=OLD)
        self.tools.missing = update_store.Missing([], ["21/109"], [])
        code, output = self.main("run")
        self.assertEqual((code, self.tools.notices), (0, []), output)

    # Value: protects=vote links that await review are reported and do not hold the store (docs/plans/vote-pr-c.md, section 5: they stop --publish, never a build); fails_when=they hold it or go unmentioned; why_new=they were read off a dry run by hand; seam=main with the dry run's own lines
    def test_what_only_stops_a_publication_is_reported_not_held(self) -> None:
        self.tools.log_text["release"] = ("version: 2026.12.17\n--publish would refuse: 1 vote link(s) need a review before release:\n"
                                          "  21/111 vote 1047: no entry\nto publish, settle every \"--publish would refuse\" line above, then run this:\n")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertIn("21/111 vote 1047: no entry", self.report())
        self.assertIn("before publishing", self.tools.notices[0])

    # Value: protects=after the first release the daily update goes on without a dry run, and says so; fails_when=--initial is refused every night, so no sitting enters the store again; why_new=a follow-up dry run needs an authored changes file; seam=main
    def test_once_a_release_exists_the_dry_run_is_left_out_and_named(self) -> None:
        self.tools.version = None
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["update", "replay", "gate"])
        self.assertIn("No release dry run", self.report())


class RefetchTests(UpdateStoreTestCase):
    """The build exits 1 for every sitting it skipped, and for much else."""

    def the_build_skips(self, *skipped, reason="source_unavailable", **stopped):
        """The end of the log of a build that fetched everything but ``skipped``."""
        tried = ["21/108", "21/109", "21/110", "21/111"]
        protocols = [{"dokumentnummer": number, "dossier_failure_reasons": [reason] if number in skipped else []} for number in tried]
        protocols.append({"dokumentnummer": "21/7", "dossier_failure_reasons": ["excluded"]})
        lines, _failing = update_store.build_site.acquisition_summary_lines(protocols, **stopped)
        self.tools.exit_codes["update"] = 1
        self.tools.log_text["update"] = "[summary] 2 newly withheld unit(s), outside every count (ADR 0005):\n  21/110: 2\nindex.html\n" + "\n".join(lines) + "\n"
        self.tools.missing = update_store.Missing(["21/110", "21/111"], ["21/109"], [])

    # Value: protects=one old sitting that cannot be fetched again does not keep the new ones out, and the report names it; fails_when=the build's exit 1 for it stops every daily run, or it goes unmentioned; why_new=the retry comes weekly and each failure stopped the whole update (review of PR 301, 2026-12-17); seam=main with the build's own summary lines; no_claim=that the build keeps the cached report (build_site.merge_detail_entries)
    def test_an_old_sitting_that_cannot_be_fetched_again_does_not_stop_the_new_ones(self) -> None:
        self.the_build_skips("21/109")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.sittings(), sorted(NEW))
        self.assertIn("Fetched: 21/110, 21/111\n", self.report())
        self.assertIn("## Not fetched again\n\n- 21/109: source_unavailable\n", self.report())
        self.assertNotIn("21/7", self.report())
        self.assertEqual(self.tools.notices, ["Store updated: 21/110, 21/111."])

    # Value: protects=several old sittings that fail for one reason do not keep the new ones out either; fails_when=only the first of "21/108, 21/109" is read from the summary line, or the pair reads as one unknown sitting; why_new=every test above skips one old sitting (coverage audit, 2026-12-19); seam=main with the build's own summary lines
    def test_two_old_sittings_that_fail_alike_do_not_stop_the_new_ones(self) -> None:
        self.the_build_skips("21/108", "21/109")
        self.tools.missing = update_store.Missing(["21/110", "21/111"], ["21/108", "21/109"], [])
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertIn("## Not fetched again\n\n- 21/108: source_unavailable\n- 21/109: source_unavailable\n", self.report())

    # Value: protects=a stored cut sitting whose replaced file cannot be fetched does not keep the new ones out either, and is tried weekly; fails_when=it counts as new, so every daily run stops, or each night clones and checks the store for nothing; why_new=only sittings to fetch again could be skipped (review, 2026-12-19); seam=main with the build's own summary lines, on three dates; no_claim=that the check counts a replaced file as new (ToolsTests)
    def test_a_replaced_file_that_cannot_be_fetched_does_not_stop_the_new_ones(self) -> None:
        self.the_build_skips("21/109")
        self.tools.missing = update_store.Missing(["21/109", "21/110", "21/111"], [], [])
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.sittings(), sorted(NEW))
        self.assertIn("Fetched: 21/110, 21/111\n", self.report())
        self.assertIn("## Not fetched again\n\n- 21/109: source_unavailable\n", self.report())
        self.tools.missing = update_store.Missing(["21/109"], [], [])
        self.tools.commands.clear()
        self.main("run", now=NOW + timedelta(days=6))
        self.assertEqual(self.tools.commands, [])
        self.main("run", now=NOW + timedelta(days=7))
        self.assertEqual(self.tools.steps()[0], "update")

    # Value: protects=an update held while a replaced file could not be fetched goes on saying that it waits; fails_when=the weekly wait for that file hides it behind "nothing to fetch"; why_new=the wait came with the test above; seam=main on three days
    def test_a_held_update_still_waits_although_a_file_could_not_be_fetched(self) -> None:
        self.main("run")
        self.the_build_skips("21/109")
        self.tools.missing = update_store.Missing(["21/109"], [], [])
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
        self.assertEqual(self.main("run", now=NOW + timedelta(days=1))[0], update_store.HELD)
        self.assertIn("still waits for a decision", self.main("run", now=NOW + timedelta(days=2))[1])

    # Value: protects=a gate that failed because a file under scripts/ was written during its run is run again the next day;
    #   fails_when=the update waits for a decision nobody can take, since the file is the old one again and no input of the
    #   question changed; why_new=TODOS, release pipeline item 15 (f); seam=main on two days
    def test_a_gate_whose_code_moved_is_run_again_the_next_day(self) -> None:
        self.tools.exit_codes["gate"] = 1
        for label, checks in (("alone", {}), ("beside a failure the mixed code may have caused", {"cut_protocols_hold": False})):
            with self.subTest(label):
                self.setUp()
                self.tools.exit_codes["gate"] = 1
                self.tools.receipt = {"checks": {**checks, "code_unchanged_during_run": False, "all_passed": False}}
                code, output = self.main("run")
                self.assertEqual(code, 2)
                self.assertIn("The next run checks it again", output)
                self.tools.exit_codes.clear()
                self.tools.receipt = {"checks": {"code_unchanged_during_run": True, "all_passed": True}}
                self.tools.commands.clear()
                self.assertEqual(self.main("run", now=NOW + timedelta(days=1))[0], 0)
                self.assertIn("gate", self.tools.steps())

    # Value: protects=an update that was held or stopped after such a file could not be fetched is made up for the next day, also when the run between them could not even make its copy; fails_when=the file counts as tried although no update ended, so the runs say "nothing to fetch" for a week; why_new=two conditions that guessed it from other notes were wrong (review, 2026-12-19); seam=main on four days, the replay or the gate stopped, then the copy made anew while a build holds the lock
    def test_an_unfinished_update_is_tried_again_the_next_day(self) -> None:
        for held in (False, True):
            for copy in ("kept", "made anew"):
                with self.subTest(held=held, copy=copy):
                    self.setUp()
                    self.main("run")
                    self.the_build_skips("21/109")
                    self.tools.missing = update_store.Missing(["21/109"], [], [])
                    step = "gate" if held else "replay"
                    self.tools.exit_codes[step] = 1
                    self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
                    self.assertEqual(self.main("run", now=NOW + timedelta(days=1))[0], update_store.HELD if held else 2)
                    del self.tools.exit_codes[step]
                    if copy == "made anew":
                        (self.site / "data/cached-since.json").write_text("{}")
                        with person_registry.writer_lock(update_store.store_path(self.site)):
                            self.assertEqual(self.main("run", now=NOW + timedelta(days=2))[0], 2)
                    self.tools.revision = update_store.Code("b" * 12, "scripts-2")
                    self.tools.commands.clear()
                    code, output = self.main("run", now=NOW + timedelta(days=3))
                    self.assertEqual((code, self.tools.steps()[:1]), (0, ["update"]), output)

    # Value: protects=what an earlier run fetched into the held copy stays a gain when the next fetch of that sitting fails; fails_when=it reads as a figure that moved unseen, so the update waits for a person for a false reason; why_new=the failed sitting left the list of those fetched again (review, 2026-12-19); seam=main on two days over two real stores
    def test_what_the_held_copy_gained_stays_a_gain_when_the_next_fetch_fails(self) -> None:
        self.fetch_brings(protocols=NEW, votes=[("v9", "2026-03-04", "21/109", "yes", "SPD")])
        self.tools.missing = update_store.Missing(["21/110", "21/111"], ["21/109"], [])
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
        self.assertEqual(self.main("run")[0], update_store.HELD)
        self.assertNotIn("moved in", self.report())
        del self.tools.exit_codes["gate"]
        self.the_build_skips("21/109")
        self.tools.revision = update_store.Code("b" * 12, "scripts-2")
        code, output = self.main("run", now=NOW + timedelta(days=1))
        self.assertEqual(code, 0, output)
        self.assertIn("Fetched: 21/110, 21/111, 21/109\n", self.report())
        self.assertIn("## Added to sittings the store already held\n\n- 21/109", self.report())
        self.assertNotIn("Not fetched again", self.report())

    # Value: protects=what counts as fetched is what the copy at hand holds, also a new sitting; fails_when=a new sitting in the held copy that cannot be fetched a second time stops the run, or a copy made anew trusts the fetches of the one thrown away; why_new=two mutations survived (review, 2026-12-19); seam=main on two days, with and without --fresh
    def test_only_the_copy_at_hand_counts_as_fetched(self) -> None:
        for number, options, expected in (("21/110", (), 0), ("21/110", ("--fresh",), 2), ("21/109", ("--fresh",), update_store.HELD)):
            with self.subTest(number, options=options):
                self.setUp()
                self.fetch_brings(protocols=NEW, votes=[("v9", "2026-03-04", "21/109", "yes", "SPD")])
                self.tools.missing = update_store.Missing(["21/110", "21/111"], ["21/109"], [])
                self.tools.exit_codes["gate"] = 1
                self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
                self.main("run")
                del self.tools.exit_codes["gate"]
                self.the_build_skips(number)
                self.tools.revision = update_store.Code("b" * 12, "scripts-2")
                code, output = self.main("run", *options, now=NOW + timedelta(days=1))
                self.assertEqual(code, expected, output)

    # Value: protects=a sitting nothing was fetched for may not change; fails_when=what moved in it reads as what the fetch added; why_new=the sitting stays in the list of those fetched again; seam=main over two real stores
    def test_a_sitting_not_fetched_again_may_not_gain_anything(self) -> None:
        self.fetch_brings(protocols=NEW, votes=[("v9", "2026-03-04", "21/109", "yes", "SPD")])
        self.the_build_skips("21/109")
        self.assertEqual(self.main("run")[0], update_store.HELD)
        self.assertIn("moved in a sitting the store already held: 21/109", self.report())

    # Value: protects=one refused file of an old sitting does not keep the new ones out, and the owner hears of it at once; fails_when=the run stops, or the sitting is named only in the report nobody opens; why_new=a refused file stopped every daily run (TODOS "Scheduled data-release workflow"); seam=main with the build's own summary lines
    def test_a_refused_file_of_an_old_sitting_does_not_stop_the_new_ones(self) -> None:
        self.the_build_skips("21/109", reason="source_refused")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.sittings(), sorted(NEW))
        self.assertIn(f"## Not fetched again\n\n- 21/109: source_refused. The build does not accept the file; {self.store_update / 'logs' / 'update.log'} says why.\n", self.report())
        self.assertEqual(len(self.tools.notices), 2)
        self.assertIn("21/109 (source_refused, since 2026-12-17)", self.tools.notices[1])

    # Value: protects=a new sitting the build refuses stops the run; fails_when=it is left out and the update reads as complete; why_new=the reason is new; seam=main with the build's own summary lines
    def test_a_refused_new_sitting_stops_the_run(self) -> None:
        self.the_build_skips("21/110", reason="source_refused")
        self.assertEqual(self.main("run")[0], 2)
        self.assertEqual(self.sittings(), sorted(OLD))

    def fetched_again_on_day(self, day, *skipped, reason="source_unavailable"):
        """A run on ``day`` that only fetches 21/109 again. Returns its notifications."""
        self.the_build_skips(*skipped, reason=reason)
        if not skipped:
            self.tools.exit_codes.clear()
        self.tools.missing = update_store.Missing([], ["21/109"], [])
        self.tools.notices.clear()
        self.assertEqual(self.main("run", now=NOW + timedelta(days=day))[0], 0)
        return list(self.tools.notices)

    # Value: protects=a sitting the source has not delivered for three weeks reaches the owner, once; fails_when=it is named only in the report, alerts every week, or a success does not start the count over; why_new=no notification named it and none counted (TODOS "Scheduled data-release workflow"); seam=main on eight dates
    def test_a_sitting_that_keeps_failing_is_announced_once_after_three_weeks(self) -> None:
        self.main("run")
        self.assertEqual([self.fetched_again_on_day(day, "21/109") for day in (7, 14, 21)], [[], [], []])
        (notice,) = self.fetched_again_on_day(28, "21/109")
        self.assertIn("21/109 (source_unavailable, since 2026-12-24)", notice)
        self.assertEqual(self.fetched_again_on_day(35, "21/109"), [])
        self.assertEqual(self.fetched_again_on_day(42), [])
        self.assertEqual(self.fetched_again_on_day(49, "21/109"), [])
        self.assertEqual(len(self.fetched_again_on_day(70, "21/109")), 1)

    # Value: protects=an alert macOS did not take is given again; fails_when=the streak counts as announced although nobody saw it; why_new=Tools.notify can fail (review of PR 301, 2026-12-17); seam=main on three dates
    def test_an_alert_that_was_not_shown_is_given_again(self) -> None:
        self.main("run")
        self.tools.notification_shown = False
        self.assertEqual(len(self.fetched_again_on_day(7, "21/109", reason="source_refused")), 1)
        self.tools.notification_shown = True
        self.assertEqual(len(self.fetched_again_on_day(14, "21/109", reason="source_refused")), 1)
        self.assertEqual(self.fetched_again_on_day(21, "21/109", reason="source_refused"), [])

    # Value: protects=the count starts at the first failure, also in a run that was held; fails_when=a held run loses it, so the alert comes weeks late; why_new=a held run ends before the swap; seam=main on two dates
    def test_a_failure_in_a_held_run_counts(self) -> None:
        self.the_build_skips("21/109")
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
        self.assertEqual(self.main("run")[0], update_store.HELD)
        self.tools.exit_codes.clear()
        self.tools.receipt = {"checks": {"all_passed": True}}
        self.tools.revision = update_store.Code("b" * 12, "scripts-2")
        (notice,) = self.fetched_again_on_day(21, "21/109")
        self.assertIn("since 2026-12-17", notice)

    # Value: protects=every other failed build still stops the run; fails_when=a new sitting is left out, an outage or a failed rebuild passes as a skipped sitting; why_new=they share exit code 1; seam=main with the build's own summary lines, and a log without them
    def test_every_other_failed_build_still_stops_the_run(self) -> None:
        for name, skipped, stopped in (("a new sitting", ["21/109", "21/110"], {}), ("an outage", ["21/109"], {"dip_stopped": "timed out"}),
                                       ("only excluded", [], {}), ("no summary", ["21/109"], {})):
            with self.subTest(name):
                self.setUp()
                self.the_build_skips(*skipped, **stopped)
                if name == "no summary":
                    self.tools.log_text["update"] = "[summary] 2 newly withheld unit(s), outside every count (ADR 0005):\n  21/109: 2\nerror: the rebuild failed\n"
                code, output = self.main("run")
                self.assertEqual(code, 2, output)
                self.assertEqual(self.sittings(), sorted(OLD))
                self.assertIn("the step update stopped (exit 1)", self.failure())


class SkippedSittingsTests(unittest.TestCase):
    # Value: protects=an update whose data export failed is not taken for one that merely lost sittings DIP did not
    #   deliver; fails_when=the line report_failed_export prints reads as one more reason of the summary;
    #   seam=skipped_sittings on the build's own lines
    def test_a_failed_export_is_no_lost_sitting(self) -> None:
        summary = "[summary] 1 of 2 sitting(s) not acquired:\n  source_unavailable: 21/1\n"
        self.assertEqual(update_store.skipped_sittings(summary), {"21/1": "source_unavailable"})
        with contextlib.redirect_stderr(io.StringIO()) as log:
            update_store.build_site.report_failed_export("disk full, try again")
        self.assertIsNone(update_store.skipped_sittings(summary + log.getvalue()))


class FailureTests(UpdateStoreTestCase):
    def assert_failed(self, *fragments, now=NOW):
        code, output = self.main("run", now=now)
        self.assertEqual(code, 2, output)
        self.assertEqual(self.sittings(), sorted(OLD))
        for fragment in fragments:
            self.assertIn(fragment, output)
        self.assertNotIn("Traceback", output)

    # Value: protects=a build that stops leaves the store alone, stops the run and alerts with the build's own words; fails_when=later steps run on a half-built copy or the failure is silent; why_new=TODOS.md asks for an alert when an update fails; seam=main
    def test_a_failed_step_stops_the_run_and_alerts(self) -> None:
        for step, expected in (("update", ["update"]), ("replay", ["update", "replay"])):
            with self.subTest(step):
                self.setUp()
                self.tools.exit_codes[step] = 1
                self.tools.log_text[step] = "warning: [redner-id] noise\nerror: DIP answers 502\n"
                self.assert_failed("error: DIP answers 502")
                self.assertEqual(self.tools.steps(), expected)
                self.assertIn("failed", self.tools.notices[0])

    # Value: protects=a store built from uncommitted code never replaces the store; fails_when=a run starts from a dirty checkout; why_new=the job runs unattended beside checkouts people edit; seam=main
    def test_uncommitted_code_is_refused(self) -> None:
        self.tools.revision = update_store.UpdateError("scripts/ has uncommitted changes")
        self.assert_failed("uncommitted changes")
        self.assertEqual(self.tools.commands, [])

    # Value: protects=one night without network is silent, three days without a check alerts; fails_when=every wake-up without Wi-Fi notifies, or the job can be dead for weeks unseen; why_new=launchd runs a missed job right after wake; seam=main on four dates
    def test_an_unreachable_dip_alerts_only_after_three_days(self) -> None:
        ready, self.tools.missing = self.tools.missing, update_store.Missing([], [], [])
        self.main("run")
        self.tools.missing = update_store.DipUnreachable("cannot ask DIP: no route to host")
        self.assert_failed("no route to host", now=NOW + timedelta(days=1))
        self.assertEqual(self.tools.notices, [])
        self.assert_failed("no route to host", now=NOW + timedelta(days=3))
        self.assertEqual(len(self.tools.notices), 1)
        self.tools.missing = ready
        self.assertEqual(self.main("run", now=NOW + timedelta(days=4))[0], 0)

    # Value: protects=a store someone rebuilt during the run is not overwritten with the older state; fails_when=the swap goes ahead; why_new=a run takes about an hour and other sessions replay the store; seam=main, the store changed while the gate runs
    def test_a_store_changed_during_the_run_is_not_overwritten(self) -> None:
        def someone_rebuilds():
            with contextlib.closing(sqlite3.connect(self.site / "data/open-parlament.sqlite")) as conn, conn:
                conn.execute("UPDATE speeches SET char_count = 99")
        self.tools.before["gate"] = someone_rebuilds
        self.assert_failed("changed while this run was working")
        self.assertIn("changed while this run was working", self.failure())
        self.assertFalse((self.work / "context/store-update/report.md").exists())

    # Value: protects=the copy comes from one version of the code; fails_when=scripts/ edited during the hour a run by hand takes checks the copy and it goes in place; why_new=the revision was read once, at the start (review, 2026-12-17); seam=main, the code changed while the gate runs
    def test_code_changed_during_the_run_stops_it(self) -> None:
        self.tools.before["gate"] = lambda: setattr(self.tools, "revision", update_store.Code("b" * 12, "scripts-2"))
        self.assert_failed("scripts/ changed while this run was working")

    # Value: protects=an alert never says the store is unchanged when it was replaced; fails_when=an error after the swap (a full disk) uses the same words; why_new=review, 2026-12-17; seam=main, the report cannot be written
    def test_a_failure_after_the_swap_says_the_store_was_replaced(self) -> None:
        (self.work / "context/store-update/report.md").mkdir(parents=True)
        code, _output = self.main("run")
        self.assertEqual((code, self.sittings()), (2, sorted(NEW)))
        for text in (self.failure(), self.tools.notices[-1]):
            self.assertNotIn("unchanged", text)
            self.assertIn("The store was replaced", text)


class AfterHoldTests(UpdateStoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
        self.assertEqual(self.main("run")[0], update_store.HELD)
        self.candidate = self.work / "context/store-update/candidate"
        (self.candidate / "marker").write_text("fetched once")
        self.tools.commands.clear()
        self.tools.notices.clear()

    def gate_passes(self):
        self.tools.exit_codes.clear()
        self.tools.receipt = {"checks": {"all_passed": True}}

    # Value: protects=a held update waits without an hour's work and an alert every night; fails_when=the same input runs again; why_new=the job runs daily; seam=main twice
    def test_nothing_runs_again_while_nothing_changed(self) -> None:
        code, output = self.main("run", now=NOW + timedelta(days=1))
        self.assertEqual((code, self.tools.commands, self.tools.notices), (0, [], []))
        self.assertIn("still waits for a decision", output)

    # Value: protects=a held copy built with Stammdaten that were replaced since is not put in place or waited on; fails_when=only the site directory counts, so the run says the update still waits; why_new=the file lies in the private directory (review of PR 301, 2026-12-17); seam=main run and accept
    def test_new_stammdaten_start_a_held_update_again(self) -> None:
        private = update_store.private_dir(self.site)
        (private / "mdb-stammdaten.zip").write_text("Stand 2")
        self.assertIn("the store changed", self.main("accept")[1])
        self.assertEqual(self.main("run", now=NOW + timedelta(days=1))[0], update_store.HELD)
        self.assertIn("update", self.tools.steps())
        self.assertEqual((update_store.private_dir(self.candidate) / "mdb-stammdaten.zip").read_text(), "Stand 2")

    # Value: protects=a held update waits while builds and exports come and go; fails_when=the lock file, an export or the cross-check report reads as a changed store, so every night runs the update again; why_new=the private directory now counts; seam=main
    def test_other_private_files_do_not_start_it_again(self) -> None:
        private = update_store.private_dir(self.site)
        with person_registry.writer_lock(update_store.store_path(self.site)):
            (private / "seat-crosscheck.json").write_text("{}")
        (private / "exports").mkdir()
        (private / "exports/copy").write_text("x")
        self.assertIn("still waits for a decision", self.main("run")[1])
        self.assertEqual(self.tools.commands, [])

    # Value: protects=the owner learns of a held update even if the first notification failed; fails_when=it is announced once, to nobody, or every night; why_new=the exit code of osascript was ignored (review of PR 301, 2026-12-17); seam=main on four dates, waiting and with the checks repeated
    def test_a_notification_that_failed_is_sent_again_once(self) -> None:
        for again in ((), ("--fresh",)):
            with self.subTest(again):
                UpdateStoreTestCase.setUp(self)
                self.tools.exit_codes["gate"] = 1
                self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
                sent = []
                for day, shown, options in ((0, False, ()), (1, False, again), (2, True, again), (3, True, again)):
                    self.tools.notification_shown = shown
                    self.main("run", *options, now=NOW + timedelta(days=day))
                    sent.append(len(self.tools.notices))
                self.assertEqual(sent, [1, 2, 3, 3])
                self.assertIn("needs a decision", self.tools.notices[-1])

    # Value: protects=accept works without the report, and says what it put in place; fails_when=a missing report.md stops it after the swap; why_new=accept read the report only after the swap (review of PR 301, 2026-12-17); seam=main accept
    def test_accept_without_the_report_writes_a_short_one(self) -> None:
        (self.store_update / "report.md").unlink()
        code, output = self.main("accept")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.sittings(), sorted(NEW))
        self.assertIn("**Accepted: the store was replaced.**", self.report())
        self.assertIn("21/110, 21/111", self.report())

    # Value: protects=once scripts/ changed (a reviewed entry, a rule), the next run checks again and fetches only what is still missing; fails_when=it clones the old store and asks DIP for everything again, or never runs; why_new=the fetch of seven sittings took 22 minutes; seam=main twice, a file marks the copy
    def test_changed_code_resumes_the_held_copy(self) -> None:
        self.gate_passes()
        self.tools.revision = update_store.Code("b" * 12, "scripts-2")
        code, output = self.main("run", now=NOW + timedelta(days=1))
        self.assertEqual(code, 0, output)
        self.assertTrue((self.site / "marker").exists())
        self.assertEqual(self.sittings(), sorted(NEW))

    # Value: protects=a failure while an update waits leaves its report readable; fails_when=the list of what to decide is overwritten; why_new=review, 2026-12-17; seam=main run, then accept
    def test_a_later_failure_keeps_the_held_report(self) -> None:
        self.tools.revision = update_store.UpdateError("scripts/ has uncommitted changes")
        self.assertEqual(self.main("run")[0], 2)
        self.assertIn("cut_protocols_hold", self.report())
        self.assertIn("uncommitted", self.failure())
        self.assertEqual(self.main("accept")[0], 0)
        self.assertIn("**Accepted", self.report())
        self.assertFalse((self.work / "context/store-update/failure.md").exists())

    # Value: protects=what someone adds to the site's caches while an update waits is not dropped; fails_when=only the SQLite file counts as a change; why_new=review, 2026-12-17; seam=main accept
    def test_accept_refuses_when_a_cache_of_the_site_changed(self) -> None:
        (self.site / "data/dip-person-cache.json").write_text("{}")
        code, output = self.main("accept")
        self.assertEqual(code, 2, output)
        self.assertTrue((self.site / "data/dip-person-cache.json").exists())

    # Value: protects=a store someone rebuilt since is what the next run starts from; fails_when=the held copy of the older store is resumed; why_new=resuming is new; seam=main twice
    def test_a_rebuilt_store_starts_a_fresh_copy(self) -> None:
        self.gate_passes()
        with contextlib.closing(sqlite3.connect(self.site / "data/open-parlament.sqlite")) as conn, conn:
            conn.execute("UPDATE protocols SET updated_at = '2026-12-18T00:00:00Z'")
        self.assertEqual(self.main("run")[0], 0)
        self.assertFalse((self.site / "marker").exists())

    # Value: protects=a copy left unusable can be thrown away; fails_when=--fresh resumes it; why_new=resuming is new; seam=main
    def test_fresh_throws_the_held_copy_away(self) -> None:
        self.gate_passes()
        self.assertEqual(self.main("run", "--fresh")[0], 0)
        self.assertFalse((self.site / "marker").exists())

    # Value: protects=the owner's yes puts exactly the held copy in place; fails_when=accept runs anything again, or leaves the old store; why_new=a replaced cut file always moves figures; seam=main accept
    def test_accept_puts_the_held_copy_in_place(self) -> None:
        code, output = self.main("accept")
        self.assertEqual((code, self.tools.commands), (0, []), output)
        self.assertEqual(self.sittings(), sorted(NEW))
        self.assertEqual(self.sittings(self.work / "context/store-update/previous"), sorted(OLD))
        self.assertIn("**Accepted: the store was replaced.**", self.report())
        self.assertNotIn("Held", self.report())
        self.assertIn("cut_protocols_hold", self.report())
        self.assertEqual(self.main("accept")[0], 2)

    # Value: protects=accept never overwrites a store rebuilt after the check, nor puts a copy in place that changed since; fails_when=either goes through; why_new=accept can come days later; seam=main accept
    def test_accept_refuses_when_either_store_changed_since(self) -> None:
        for path in (self.site, self.candidate):
            with self.subTest(path.name):
                store = path / "data/open-parlament.sqlite"
                original = store.read_bytes()
                with contextlib.closing(sqlite3.connect(store)) as conn, conn:
                    conn.execute("UPDATE speeches SET char_count = 1")
                code, output = self.main("accept")
                self.assertEqual(code, 2, output)
                self.assertIn("changed", output)
                store.write_bytes(original)


class UnindexedTests(UpdateStoreTestCase):
    """DIP gave a sitting's XML but has not indexed its Reden yet."""

    def setUp(self) -> None:
        super().setUp()
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {
            "checks": {"no_unlisted_dip_typed_rede": False, "all_passed": False},
            "dip_typed_reden": {"reports": 1, "problems": [], "rows": [{
                "document_number": "21/111", "rede_id": None, "speaker": None, "page": None, "dip": [], "dip_at": None,
                "stored": None, "problem": "unchecked", "remedy": "9 Reden and Beiträge, 0 DIP Aktivitäten: fetch the sitting again"}]},
        }
        self.assertEqual(self.main("run")[0], update_store.HELD)
        self.tools.commands.clear()
        self.tools.notices.clear()

    def named(self):
        command = next(command for command in self.tools.commands if command[0] == "update")
        return [command[i + 1] for i, word in enumerate(command) if word == "--dossier-document-number"]

    # Value: protects=a hold DIP itself resolves ends without a person; fails_when=it waits for a change in scripts/ that never comes, or alerts nightly while DIP lags; why_new=the hold never ended (review, 2026-12-17); seam=main on three dates
    def test_the_sitting_is_fetched_again_daily_until_dip_has_it(self) -> None:
        self.assertIn("21/111: DIP has not indexed this sitting yet", self.report())
        self.assertNotIn("None", self.report())
        self.assertEqual(self.main("run", now=NOW + timedelta(days=1))[0], update_store.HELD)
        self.assertEqual((self.named(), self.tools.notices), (["21/111"], []))
        self.tools.exit_codes.clear()
        self.tools.receipt = {"checks": {"all_passed": True}}
        self.assertEqual(self.main("run", now=NOW + timedelta(days=2))[0], 0)
        self.assertEqual(self.sittings(), sorted(NEW))

    # Value: protects=a held update whose reason changed is announced, although the one before it was; fails_when=the daily recheck finds something else to decide and says nothing; why_new=only the silent case was tested (coverage audit, 2026-12-19); seam=main on three dates, another finding, then other code with the same finding
    def test_a_hold_for_another_reason_is_announced_again(self) -> None:
        self.tools.receipt["checks"]["cut_protocols_hold"] = False
        self.assertEqual(self.main("run", now=NOW + timedelta(days=1))[0], update_store.HELD)
        self.assertEqual(len(self.tools.notices), 1)
        self.tools.revision = update_store.Code("b" * 12, "scripts-2")
        self.assertEqual(self.main("run", now=NOW + timedelta(days=2))[0], update_store.HELD)
        self.assertEqual(len(self.tools.notices), 2)

    # Value: protects=such a sitting accepted into the store is still fetched again; fails_when=nothing asks for it any more and the gate holds every later update; why_new=the sitting has no completeness gap, so the backfill skips it; seam=main accept, then run after a week
    def test_an_accepted_sitting_is_fetched_again_after_a_week(self) -> None:
        self.assertEqual(self.main("accept")[0], 0)
        self.tools.missing = update_store.Missing([], [], [])
        self.main("run", now=NOW + timedelta(days=1))
        self.assertEqual(self.tools.commands, [])
        self.main("run", now=NOW + timedelta(days=8))
        self.assertEqual(self.named(), ["21/111"])


class SwapTests(UpdateStoreTestCase):
    """The copy takes the store's place in three moves, and builds start whenever they like."""

    def a_build_starts(self):
        """What a real build does first. Returns the sittings it found and whether it got the writer lock."""
        (self.site / "data").mkdir(parents=True, exist_ok=True)
        store = update_store.store_path(self.site)
        found = self.sittings() if store.is_file() else None
        try:
            with person_registry.writer_lock(store):
                locked = True
        except person_registry.RegistryError:
            locked = False
        (update_store.private_dir(self.site) / "from-a-build").write_text("kept")
        return found, locked

    @contextlib.contextmanager
    def around_moves(self, before=lambda move: None, after=lambda move: None):
        """Call ``before`` and ``after`` with the number of each move of the swap."""
        moves = []

        def watched(move):
            def moving(*paths):
                moves.append(paths)
                number = len(moves)
                before(number)
                move(*paths)
                after(number)
            return moving

        with mock.patch.object(update_store, "exchange", watched(update_store.exchange)), mock.patch.object(Path, "rename", watched(Path.rename)):
            yield

    def assert_swapped(self):
        """The new store is at the site with the private directory, the old one in ``previous`` with its own."""
        private, previous = update_store.private_dir(self.site), self.store_update / "previous"
        self.assertEqual((self.sittings(), self.sittings(previous)), (sorted(NEW), sorted(OLD)))
        self.assertEqual((private / "mark").read_text(), "old")
        for directory in (private, update_store.private_dir(previous)):
            self.assertEqual((directory / "mdb-stammdaten.zip").read_text(), "Stand 1")
        for path in (self.store_update / "candidate", update_store.private_dir(self.store_update / "candidate")):
            self.assertFalse(path.exists(), path)

    # Value: protects=a build that is writing the site's pages keeps the directory it writes to; fails_when=the stores trade places under it, so pages of the older store reach the new site; why_new=the swap took only the store's lock (review of 2026-12-19); seam=main with the build's lock held; no_claim=the waiting copy's second gate
    def test_a_site_a_build_is_writing_is_not_swapped(self) -> None:
        with contextlib.ExitStack() as held:
            self.tools.before["release"] = lambda: held.enter_context(update_store.build_site.output_lock(self.site))
            code, output = self.main("run")
        self.assertEqual((code, self.sittings()), (2, sorted(OLD)), output)
        self.assertIn("another build is writing", output)
        self.tools.before.clear()
        code, output = self.main("run")
        self.assertEqual((code, self.sittings()), (0, sorted(NEW)), output)

    # Value: protects=a build that starts during the swap finds a whole store and cannot break the swap; fails_when=the site directory or the private directory is missing for a moment, so the build makes it anew and the real one is left elsewhere; why_new=four renames left both paths empty in between (review of PR 301, 2026-12-17); seam=main, a build started before and after each move
    def test_a_build_that_starts_during_the_swap_changes_nothing(self) -> None:
        seen = []
        with self.around_moves(lambda move: seen.append(self.a_build_starts()), lambda move: seen.append(self.a_build_starts())):
            code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(seen, [(sorted(OLD), False)] + 5 * [(sorted(NEW), False)])
        self.assert_swapped()
        self.assertEqual((update_store.private_dir(self.site) / "from-a-build").read_text(), "kept")

    def hold(self):
        """A run whose copy waits for ``accept``."""
        self.tools.exit_codes["gate"] = 1
        self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
        self.assertEqual(self.main("run")[0], update_store.HELD)

    def dies_at(self, number, command):
        """Run ``command`` and kill it right before the ``number``-th time it moves,
        replaces or removes something from the swap on. Whether it came that far."""
        done, swapping = [], [command == "accept"]
        self.tools.before["release"] = lambda: swapping.__setitem__(0, True)

        def counted(call):
            def calling(*args, **kwargs):
                if swapping[0]:
                    done.append(args)
                    if len(done) == number:
                        raise KeyboardInterrupt
                return call(*args, **kwargs)
            return calling

        with contextlib.ExitStack() as patches:
            for owner, name in ((update_store, "exchange"), (os, "rename"), (os, "replace"), (shutil, "rmtree")):
                patches.enter_context(mock.patch.object(owner, name, counted(getattr(owner, name))))
            try:
                self.main(command)
            except KeyboardInterrupt:
                return True
        return False

    # Value: protects=after a crash anywhere in the swap both stores are whole, and the next command finishes the swap and says so; fails_when=a step has no repair, a build that started in between reads as the store, or the stopped run's report is lost; why_new=repair_swap guessed from the directories that exist (review of PR 301, 2026-12-17); seam=main, killed before each change on disk, a build started, then the next command
    def test_a_swap_stopped_anywhere_is_finished_by_the_next_command(self) -> None:
        for command in ("run", "accept"):
            for number in itertools.count(1):
                with self.subTest(command, number=number):
                    self.setUp()
                    if command == "accept":
                        self.hold()
                    if not self.dies_at(number, command):
                        self.assertGreater(number, 8)
                        break
                    found, locked = self.a_build_starts()
                    self.assertTrue(locked)
                    moved = found == sorted(NEW)
                    previous, candidate = self.store_update / "previous", self.store_update / "candidate"
                    other = candidate if candidate.exists() else previous
                    self.assertEqual((found, self.sittings(other)), (sorted(NEW), sorted(OLD)) if moved else (sorted(OLD), sorted(NEW)))
                    self.tools.missing = update_store.Missing([], [], [])
                    self.tools.notices.clear()
                    code, output = self.main(command)
                    self.assertEqual(code, 0, output)
                    self.assertEqual((update_store.private_dir(self.site) / "from-a-build").read_text(), "kept")
                    self.assertEqual("stopped while it replaced the store" in output, moved)
                    self.assertEqual(len(self.tools.notices), moved)
                    if moved or command == "accept":
                        self.assert_swapped()
                        self.assertIn("**Done: the store was replaced.**" if command == "run" else "**Accepted: the store was replaced.**", self.report())
                        self.assertIn("| Sittings | 2 | 4 |", self.report())
                    else:
                        self.assertEqual(self.sittings(), sorted(OLD))
                    self.assertNotIn("stopped", self.main("run")[1])

    # Value: protects=the repair of a stopped swap waits for a build that is writing; fails_when=repair_swap moves directories without the writer lock; why_new=removing the lock there failed no test (TODOS "Scheduled data-release workflow"); seam=main, stopped right after the exchange, then run while a build holds the lock, then run again
    def test_a_stopped_swap_is_not_finished_while_a_build_writes(self) -> None:
        def stop(move):
            raise KeyboardInterrupt

        with self.around_moves(after=stop), self.assertRaises(KeyboardInterrupt):
            self.main("run")
        self.tools.missing = update_store.Missing([], [], [])
        with person_registry.writer_lock(update_store.store_path(self.site)):
            code, output = self.main("run")
        self.assertEqual(code, 2, output)
        self.assertIn("Another writer", output)
        self.assertTrue(json.loads((self.store_update / "state.json").read_text())["swap"])
        self.assertEqual(self.sittings(self.store_update / "candidate"), sorted(OLD))
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertIn("This is finished now", output)
        self.assert_swapped()

    # Value: protects=a move the file system refuses leaves a whole store, and the message says which one; fails_when=the old store is reported as replaced, the new one as unchanged, or nothing finishes the swap; why_new=the first move decides, the others can wait; seam=main run and accept, one move refused, then the next command
    def test_a_refused_move_leaves_a_whole_store_and_says_which(self) -> None:
        for command in ("run", "accept"):
            for refused in (1, 2, 3):
                with self.subTest(command, refused=refused):
                    self.setUp()
                    previous = make_output(self.store_update / "previous", protocols={"21/108": OLD["21/108"]}, sprechrolle=True)
                    if command == "accept":
                        self.hold()

                    def refuse(move):
                        if move == refused:
                            raise OSError("no")

                    with self.around_moves(refuse):
                        code, output = self.main(command)
                    self.assertEqual(code, 2, output)
                    self.assertIn("error: ", output)
                    expected = "The store is unchanged." if refused == 1 else "The store was replaced, but the run did not finish."
                    self.assertIn(expected, output)
                    self.assertEqual(self.sittings(), sorted(OLD if refused == 1 else NEW))
                    if refused == 1:
                        self.assertEqual(self.sittings(previous), ["21/108"])  # it goes only once the new store is in place
                    else:
                        self.tools.missing = update_store.Missing([], [], [])
                    self.assertEqual(self.main(command)[0], 0)
                    self.assert_swapped()

    def stop_after_the_exchange(self):
        def die(move):
            raise KeyboardInterrupt

        with self.around_moves(after=die), contextlib.suppress(KeyboardInterrupt):
            self.main("run")
        self.tools.missing = update_store.Missing([], [], [])

    # Value: protects=an old sitting that could not be fetched is tried again a week after the update that missed it, also when a later run finished that update; fails_when=the repair counts as the update, so the overdue sitting waits another week; why_new=the repair set the time of the last update to its own (review of PR 317, 2026-12-19); seam=main, killed after the exchange, then run eight days later
    def test_a_late_repair_does_not_put_off_what_is_overdue(self) -> None:
        self.stop_after_the_exchange()
        self.tools.missing = update_store.Missing([], ["21/109"], [])
        self.tools.commands.clear()
        code, output = self.main("run", now=NOW + timedelta(days=8))
        self.assertEqual(code, 0, output)
        self.assertIn("stopped while it replaced the store", output)
        self.assertEqual(self.tools.steps()[:1], ["update"])

    # Value: protects=a run killed right before the exchange leaves nothing to repair; fails_when=its note stays, so a copy made later, or the missing one, reads as a swap that happened and the update is put in place or called finished; why_new=the crash test above goes on with the same copy (coverage audit, 2026-12-19); seam=main, killed before the first move, then a new copy that is held, or the copy deleted
    def test_a_swap_stopped_before_the_exchange_is_forgotten(self) -> None:
        def die(move):
            raise KeyboardInterrupt

        for copy in ("made anew", "deleted"):
            with self.subTest(copy):
                self.setUp()
                with self.around_moves(die), contextlib.suppress(KeyboardInterrupt):
                    self.main("run")
                self.assertTrue(json.loads((self.store_update / "state.json").read_text())["swap"])
                self.tools.notices.clear()
                if copy == "made anew":
                    self.tools.exit_codes["gate"] = 1
                    self.tools.receipt = {"checks": {"cut_protocols_hold": False, "all_passed": False}}
                    self.assertEqual(self.main("run", "--fresh")[0], update_store.HELD)
                    self.assertIn("still waits for a decision", self.main("run")[1])
                else:
                    update_store.remove_site(self.store_update / "candidate")
                    self.tools.missing = update_store.Missing([], [], [])
                    code, output = self.main("run")
                    self.assertEqual((code, self.tools.notices), (0, []), output)
                    self.assertNotIn("stopped", output)
                self.assertEqual(self.sittings(), sorted(OLD))

    @staticmethod
    def with_stammdaten(site, stand):
        """A store that was built with the MdB-Stammdaten, so that the seat cross-check has a result."""
        with contextlib.closing(sqlite3.connect(site / "data/open-parlament.sqlite")) as conn, conn:
            conn.execute("INSERT INTO mdb_stammdaten_stand(stand, sha256) VALUES (?, ?)", (f"{stand}T00:00:00+00:00", "0" * 64))

    def crosscheck_stand(self, site):
        path = update_store.private_dir(site) / "seat-crosscheck.json"
        return json.loads(path.read_text())["stand"][:10] if path.exists() else None

    # Value: protects=what someone builds at the site after the crash stays, and so does the store before it; fails_when=the repair puts the copy's private files over those of the site; why_new=the repair comes with the next command, days later perhaps; seam=main, killed after the exchange, the store and its Stammdaten renewed, then the next run
    def test_a_store_rebuilt_before_the_repair_keeps_its_private_files(self) -> None:
        self.stop_after_the_exchange()
        self.with_stammdaten(self.site, "2026-12-18")
        (update_store.private_dir(self.site) / "mdb-stammdaten.zip").write_text("Stand 2")
        (update_store.private_dir(self.site) / "seat-crosscheck.json").write_text("{}")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        previous = self.store_update / "previous"
        self.assertEqual((self.sittings(), self.sittings(previous)), (sorted(NEW), sorted(OLD)))
        self.assertEqual((update_store.private_dir(self.site) / "mdb-stammdaten.zip").read_text(), "Stand 2")
        self.assertEqual((update_store.private_dir(previous) / "mdb-stammdaten.zip").read_text(), "Stand 1")
        self.assertEqual(self.crosscheck_stand(self.site), "2026-12-18")

    # Value: protects=the store from before the swap outlives a site directory replaced by hand after the crash; fails_when=the repair takes the swap for one that never happened and the next copy is cloned over the old store; why_new=the old store lies where the next run puts its copy; seam=main, killed after the exchange, the site directory replaced, then a run that clones
    def test_a_site_replaced_by_hand_before_the_repair_keeps_the_old_store(self) -> None:
        self.stop_after_the_exchange()
        shutil.rmtree(self.site)
        make_output(self.site, protocols={"21/108": OLD["21/108"]}, sprechrolle=True)
        self.assertEqual(self.main("run")[0], 0)
        self.assertEqual(self.sittings(), ["21/108"])
        self.assertEqual(self.sittings(self.store_update / "previous"), sorted(OLD))

    # Value: protects=a swap stopped right before its last move is finished whatever was put there since; fails_when=a private directory made anew beside previous stops every later command with "Directory not empty"; why_new=only previous itself was cleared, one move earlier (review, 2026-12-19); seam=main, killed after the second move, then a build over previous, then the next run
    def test_a_private_directory_made_anew_beside_previous_does_not_stop_the_repair(self) -> None:
        def die(move):
            if move == 2:
                raise KeyboardInterrupt

        with self.around_moves(after=die), contextlib.suppress(KeyboardInterrupt):
            self.main("run")
        made_anew = update_store.private_dir(self.store_update / "previous")
        made_anew.mkdir()
        (made_anew / "from-a-build").write_text("x")
        self.tools.missing = update_store.Missing([], [], [])
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assert_swapped()

    # Value: protects=a power cut right after the exchange cannot lose the note that a swap is open, without which the next copy is made over the old store; fails_when=the stores trade places while state.json, or its new name, is only in memory; why_new=a kill keeps what is in memory, so no test above sees it (review, 2026-12-19); seam=main, the system calls that write to disk watched; no_claim=that the disk keeps what it confirms
    def test_the_open_swap_is_on_disk_before_the_stores_trade_places(self) -> None:
        state, synced, seen = self.store_update / "state.json", [], []

        def watched(call):
            def calling(file, *args):
                synced.append((os.fstat(file).st_ino, update_store.inode(state)))
                return call(file, *args)
            return calling

        def exchanging(move):
            if move == 1:
                self.assertTrue(json.loads(state.read_text())["swap"])
                seen.extend(synced)

        with mock.patch.object(os, "fsync", watched(os.fsync)), mock.patch.object(fcntl, "fcntl", watched(fcntl.fcntl)), self.around_moves(exchanging):
            code, output = self.main("run")
            self.assertEqual(code, 0, output)
        self.assertGreaterEqual(len(seen), 2, "nothing was written to disk")
        (content, _), (directory, named) = seen[-2:]
        self.assertEqual((content, directory), (named, update_store.inode(self.store_update)))

    # Value: protects=the cross-check report beside a store describes that store; fails_when=the old store's report stays in the private directory, which no longer moves, or the new store's goes into previous; why_new=the report used to move with the private directory; seam=main over stores with and without Stammdaten
    def test_the_crosscheck_report_is_about_the_store_beside_it(self) -> None:
        for stand in (None, "2026-12-18"):
            with self.subTest(stand):
                self.setUp()
                (update_store.private_dir(self.site) / "seat-crosscheck.json").write_text('{"stand": "2026-01-01"}')
                if stand:
                    self.with_stammdaten(self.tools.fetched, stand)
                code, output = self.main("run")
                self.assertEqual(code, 0, output)
                self.assertEqual(self.crosscheck_stand(self.site), stand)
                self.assertIsNone(self.crosscheck_stand(self.store_update / "previous"))

    # Value: protects=the store lies beside the Stammdaten file it was built with; fails_when=a copy built with another file goes in, and the next offline render refuses the store; why_new=the site's private directory stays, so the copy's file never arrives; seam=main, the copy's file changed while the gate runs
    def test_a_copy_with_other_stammdaten_is_refused(self) -> None:
        zipped = update_store.private_dir(self.store_update / "candidate") / "mdb-stammdaten.zip"
        self.tools.before["gate"] = lambda: zipped.write_text("Stand 2")
        code, output = self.main("run")
        self.assertEqual(code, 2, output)
        self.assertIn("MdB-Stammdaten", output)
        self.assertIn("The store is unchanged.", output)
        self.assertEqual(self.sittings(), sorted(OLD))
        self.assertEqual((update_store.private_dir(self.site) / "mdb-stammdaten.zip").read_text(), "Stand 1")

    # Value: protects=the old store is never put into or over a half-removed one; fails_when=a previous that cannot be deleted loses the old store or stays a silent leftover; why_new=remove_site hides errors; seam=main with the removal of previous refused, then allowed
    def test_a_previous_that_cannot_be_removed_stops_with_both_stores_whole(self) -> None:
        make_output(self.store_update / "previous", protocols={"21/108": OLD["21/108"]}, sprechrolle=True)
        rmtree = shutil.rmtree

        def refusing(path, *args, **kwargs):
            if Path(path) != self.store_update / "previous":
                rmtree(path, *args, **kwargs)

        with mock.patch.object(shutil, "rmtree", refusing):
            for _ in range(2):
                code, output = self.main("run")
                self.assertEqual(code, 2, output)
                self.assertIn("delete it", output)
                self.assertIn("The store was replaced, but the run did not finish.", output)
                self.assertEqual((self.sittings(), self.sittings(self.store_update / "candidate")), (sorted(NEW), sorted(OLD)))
        self.tools.missing = update_store.Missing([], [], [])
        self.assertEqual(self.main("run")[0], 0)
        self.assert_swapped()

    # Value: protects=the one step the swap rests on does what the tests above assume; fails_when=the system call is wrong for this platform, or a failure reads as success; why_new=Python has no function for it; seam=exchange on real directories
    def test_two_directories_trade_places_or_neither_moves(self) -> None:
        one, other = self.work / "one", self.work / "ötherä"
        for directory in (one, other):
            directory.mkdir()
            (directory / "name").write_text(directory.name)
        update_store.exchange(one, other)
        self.assertEqual([(path / "name").read_text() for path in (one, other)], ["ötherä", "one"])
        with self.assertRaises(FileNotFoundError):
            update_store.exchange(one, self.work / "missing")
        self.assertEqual((one / "name").read_text(), "ötherä")
        self.assertFalse((self.work / "missing").exists())


class InterruptedTests(UpdateStoreTestCase):
    # Value: protects=a run stopped by a failed fetch continues with what it has; fails_when=it starts over and spends DIP requests again; why_new=DIP answers about a hundred requests in a window; seam=main twice, a file marks the copy
    def test_a_failed_fetch_is_resumed(self) -> None:
        self.tools.exit_codes["update"] = 1
        self.assertEqual(self.main("run")[0], 2)
        (self.work / "context/store-update/candidate/marker").write_text("half fetched")
        self.tools.exit_codes.clear()
        self.assertEqual(self.main("run")[0], 0)
        self.assertTrue((self.site / "marker").exists())

    # Value: protects=a command refused because a run is at work says nothing about the store, which that run may just have replaced; fails_when=it prints "The store is unchanged" after the exchange; why_new=accept said so (review, 2026-12-19); seam=main called from inside a swap
    def test_a_refused_second_command_does_not_call_the_store_unchanged(self) -> None:
        seen, crosscheck = [], update_store.build_site.log_seat_crosscheck
        with mock.patch.object(update_store.build_site, "log_seat_crosscheck", lambda path: (seen.append((self.main("accept"), self.sittings())), crosscheck(path))):
            self.assertEqual(self.main("run")[0], 0)
        (((code, output), found),) = seen
        self.assertEqual((code, found), (2, sorted(NEW)))
        self.assertIn("another run is at work", output)
        self.assertNotIn("unchanged", output)

    # Value: protects=two runs never work in one directory; fails_when=a run by hand and the daily job overlap; why_new=the job is unattended; seam=main called while the gate of another run is at work
    def test_a_second_run_at_the_same_time_is_refused(self) -> None:
        seen = []
        self.tools.before["gate"] = lambda: seen.append(self.main("run"))
        self.assertEqual(self.main("run")[0], 0)
        self.assertEqual(seen[0][0], 2)
        self.assertIn("another run", seen[0][1])


class ToolsTestCase(unittest.TestCase):
    """The real Tools, with the network, git and the system commands answered here."""

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.env_file = self.work / ".env.local"
        self.env_file.write_text("DIP_API_KEY=dip-test\nANTHROPIC_API_KEY=other-test\n", encoding="utf-8")
        self.system_calls: list[list[str]] = []
        self.answers: dict[str, tuple[int, str]] = {}
        self.tools = update_store.Tools(self.env_file)
        self.tools.system = self.system
        environment = mock.patch.dict(os.environ, {"SSL_CERT_FILE": "/given.pem"})
        environment.start()
        self.addCleanup(environment.stop)
        for key in ("DIP_API_KEY", "ANTHROPIC_API_KEY"):
            os.environ.pop(key, None)

    def system(self, *command):
        self.system_calls.append(list(command))
        for start, answer in self.answers.items():
            if " ".join(command).startswith(start):
                return answer
        return 0, ""

    def site_with(self, *numbers, not_stored=()):
        """A site with a cached report of each sitting and a store that holds them, but for ``not_stored``."""
        stored = {number: [(f"R-{number}", "SPD", 100, None)] for number in numbers if number not in not_stored}
        data = make_output(self.work / "site", protocols=stored, sprechrolle=True) / "data"
        for number in numbers:
            report = {"protocol": {"id": number, "dokumentnummer": number, "datum": "2026-11-13"}, "agenda_items": []}
            (data / f"plenarprotokoll-{number.replace('/', '-')}.json").write_text(json.dumps(report), encoding="utf-8")
        return data.parent

    @staticmethod
    def listed(number, day, xml=True):
        return {"id": number, "dokumentnummer": number, "datum": day, "wahlperiode": 21,
                "fundstelle": {"xml_url": "https://dserver.bundestag.de/x.xml"} if xml else {}}


class ToolsTests(ToolsTestCase):
    # Value: protects=only a Mac on battery with its lid closed counts as asleep; fails_when=a run on a plugged-in Mac with an outside display waits for ever, or one on battery with a closed lid goes ahead; why_new=macOS wakes such a Mac for about 20 seconds at a time; seam=Tools.asleep with the output of ioreg and pmset of 2027-01-02
    def test_only_a_closed_mac_on_battery_is_asleep(self) -> None:
        for lid, power, asleep in (("Yes", "Battery Power", True), ("Yes", "AC Power", False), ("No", "Battery Power", False)):
            self.answers = {"ioreg": (0, f'+-o IOPMrootDomain\n      "AppleClamshellCausesSleep" = Yes\n      "AppleClamshellState" = {lid}'),
                            "pmset": (0, f"Now drawing from '{power}'\n -InternalBattery-0 (id=23068771)\t76%; discharging")}
            with self.subTest(lid=lid, power=power), mock.patch.object(sys, "platform", "darwin"):
                self.assertIs(self.tools.asleep(), asleep)
        self.answers = {"ioreg": (1, "not found"), "pmset": (1, "not found")}
        for platform in ("darwin", "linux"):
            with self.subTest(platform), mock.patch.object(sys, "platform", platform):
                self.assertIs(self.tools.asleep(), False)

    # Value: protects=the daily check sorts DIP's list as the build's own backfill does, leaves out excluded sittings, and asks for the whole catalog only once a week; fails_when=it names other sittings than the fetch takes, or pages through the catalog every night; why_new=the check runs before any build; seam=missing_sittings with DIP's pages answered here; no_claim=the state of a stored sitting (tests of incomplete_sitting_protocols)
    def test_the_check_sorts_what_dip_lists(self) -> None:
        site = self.site_with("21/109")
        (site / "data/coverage-exclusions.json").write_text(json.dumps({"exclusions": [
            {"document_number": "21/108", "date": "2026-11-12", "reason": "source_defect", "reason_detail": "d", "recorded_at": "2026-11-12T00:00:00Z"}]}))
        documents = [self.listed("21/111", "2026-11-25", xml=False), self.listed("21/110", "2026-11-24"),
                     self.listed("21/109", "2026-11-13"), self.listed("21/108", "2026-11-12"),
                     {**self.listed("18/1", "2013-10-22", xml=False), "wahlperiode": 18}]
        asked, pauses = [], []

        def answer(client, path, params=None):
            asked.append(dict(params or {}))
            pauses.append(client.sleep_seconds)
            period = (params or {}).get("f.wahlperiode")
            found = [d for d in documents if period is None or d["wahlperiode"] == period]
            return {"numFound": len(found), "documents": found}

        with mock.patch.object(update_store.build_site.dip.ApiClient, "get_json", answer):
            missing = self.tools.missing_sittings(site, self.work / "check")
            self.assertEqual(missing, update_store.Missing(new=["21/110"], again=["21/109"], waiting=["21/111", "18/1"]))
            first = len(asked)
            self.assertEqual(self.tools.missing_sittings(site, self.work / "check", sleep=5), missing)
        self.assertEqual({*pauses[:first]}, {2.0})
        self.assertEqual({*pauses[first:]}, {5})
        self.assertTrue(any(params.get("f.wahlperiode") for params in asked[first:]), asked)
        self.assertEqual(os.environ["DIP_API_KEY"], "dip-test")
        self.assertNotIn("ANTHROPIC_API_KEY", os.environ)

    # Value: protects=a sitting whose report a failed rebuild left behind still reaches the store; fails_when=its cached report counts as the sitting being there, so no run ever persists it; why_new=the check read only the reports (review of PR 301, 2026-12-17); seam=missing_sittings with DIP's pages and the backfill's own selection answered here
    def test_a_sitting_with_a_report_but_no_store_row_is_new(self) -> None:
        site = self.site_with("21/108", "21/109", "21/110", not_stored=("21/109", "21/110"))
        documents = [self.listed(number, f"2026-11-{day}") for number, day in (("21/110", 24), ("21/109", 13), ("21/108", 12))]
        with mock.patch.object(update_store.build_site.dip.ApiClient, "get_json", lambda *_args, **_kwargs: {"numFound": 3, "documents": documents}):
            for complete, again in ((False, ["21/108"]), (True, [])):
                with self.subTest(complete=complete), contextlib.ExitStack() as patches:
                    if complete:  # nothing is left open in any cached report
                        patches.enter_context(mock.patch.object(update_store.build_site.facts, "sitting_gaps", return_value={}))
                    missing = self.tools.missing_sittings(site, self.work / "check")
                    self.assertEqual((sorted(missing.new), missing.again, missing.waiting), (["21/109", "21/110"], again, []))

    # Value: protects=a DIP outage and a missing key are told apart, and neither is a traceback; fails_when=a missing key is treated as a passing outage and stays silent for three days; why_new=only an outage passes by itself; seam=missing_sittings
    def test_an_outage_and_a_missing_key_are_told_apart(self) -> None:
        site = self.site_with()
        with mock.patch.object(update_store.build_site.dip.ApiClient, "get_json", side_effect=update_store.build_site.dip.DipError("502")):
            with self.assertRaisesRegex(update_store.DipUnreachable, "502"):
                self.tools.missing_sittings(site, self.work / "check")
        refused = update_store.build_site.dip.DipError("DIP API HTTP 401")
        refused.__cause__ = urllib.error.HTTPError("", 401, "Unauthorized", {}, None)
        with mock.patch.object(update_store.build_site.dip.ApiClient, "get_json", side_effect=refused):
            with self.assertRaisesRegex(update_store.UpdateError, "refuses DIP_API_KEY") as caught:
                self.tools.missing_sittings(site, self.work / "check")
        self.assertNotIsInstance(caught.exception, update_store.DipUnreachable)
        os.environ.pop("DIP_API_KEY")
        self.env_file.unlink()
        with self.assertRaisesRegex(update_store.UpdateError, "DIP_API_KEY") as caught:
            self.tools.missing_sittings(site, self.work / "check")
        self.assertNotIsInstance(caught.exception, update_store.DipUnreachable)

    # Value: protects=the notification text is an argument, never part of the AppleScript; fails_when=a quote in an error message breaks or runs script text; why_new=messages carry text of logs; seam=notify with the system call recorded
    def test_the_notification_text_is_passed_as_an_argument(self) -> None:
        self.tools.notify('stopped: "quoted" & text')
        (command,) = self.system_calls
        self.assertEqual((command[0], command[-1]), ("osascript", 'stopped: "quoted" & text'))
        self.assertFalse([part for part in command[1:-1] if "quoted" in part])

    # Value: protects=a notification macOS did not show is known to have failed; fails_when=the exit code is dropped; why_new=review of PR 301, 2026-12-17; seam=notify with the system call answered
    def test_a_failed_notification_is_told(self) -> None:
        self.assertIs(self.tools.notify("text"), True)
        self.answers["osascript"] = (1, "execution error")
        self.assertIs(self.tools.notify("text"), False)


class ScheduleTests(ToolsTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.site = self.site_with("21/109")
        self.agents = self.work / "LaunchAgents"
        patched = mock.patch.object(update_store, "LAUNCH_AGENTS", self.agents)
        patched.start()
        self.addCleanup(patched.stop)

    def main(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = update_store.main([*args, "--output-dir", str(self.site), "--env-file", str(self.env_file)], tools=self.tools, now=NOW)
        return code, stdout.getvalue() + stderr.getvalue()

    # Value: protects=the job runs the merged code from a checkout of its own, on the store it was set up for, at the time asked for, and holds no key; fails_when=it runs the checkout people edit, another store, or writes the key into the plist; why_new=the job is new; seam=main schedule with git and launchctl recorded, the plist parsed; no_claim=that launchd starts it (checked by hand, README)
    def test_schedule_writes_and_loads_the_job(self) -> None:
        code, output = self.main("schedule", "--at", "05:30")
        self.assertEqual(code, 0, output)
        (path,) = self.agents.iterdir()
        job = plistlib.loads(path.read_bytes())
        self.assertEqual(job["StartCalendarInterval"], {"Hour": 5, "Minute": 30})
        checkout = self.work / "store-update/code"
        self.assertIn(["git", "-C", str(update_store.REPO_ROOT), "worktree", "add", "--detach", str(checkout), "origin/main"], self.system_calls)
        shell = job["ProgramArguments"][-1]
        for part in (f"{checkout}/scripts/update_store.py run", str(self.site), str(self.env_file), "origin/main"):
            self.assertIn(part, shell)
        self.assertNotIn("dip-test", path.read_text())
        self.assertEqual(subprocess.run(["sh", "-n", "-c", shell]).returncode, 0)
        self.assertEqual([call[:2] for call in self.system_calls if call[0] == "launchctl"], [["launchctl", "bootout"], ["launchctl", "bootstrap"]])

    # Value: protects=a wrong time, or a job launchd refuses, is an error and not a silent no-job; fails_when=schedule says it is set up; why_new=as above; seam=main schedule
    def test_schedule_reports_what_went_wrong(self) -> None:
        for wrong in ("25:00", "5", "aa:bb", "-1:00"):
            with self.subTest(wrong), self.assertRaises(SystemExit):
                self.main("schedule", f"--at={wrong}")
        self.answers["launchctl bootstrap"] = (5, "Bootstrap failed: 5: Input/output error")
        code, output = self.main("schedule")
        self.assertEqual(code, 2)
        self.assertIn("Bootstrap failed", output)

    # Value: protects=the job never runs on with old code unseen; fails_when=a failed checkout or three days without a fetch is only in job.log; why_new=a leftover index.lock repeats every night (review, 2026-12-17); seam=the job's shell script, run with git and osascript replaced
    @unittest.skipUnless(sys.platform == "darwin", "the job is launchd's")
    def test_the_job_alerts_when_its_code_cannot_be_updated(self) -> None:
        self.main("schedule")
        (path,) = self.agents.iterdir()
        shell = plistlib.loads(path.read_bytes())["ProgramArguments"][-1]
        root, tools = self.work / "store-update", self.work / "bin"
        (root / "code/scripts").mkdir(parents=True)
        (root / "code/scripts/update_store.py").write_text(f"open({str(self.work / 'ran')!r}, 'w')")
        tools.mkdir()
        (tools / "osascript").write_text(f'#!/bin/sh\nfor last; do :; done\necho "$last" >> {self.work}/alerts\n')
        fetched = root / "last-fetch"
        for failing, days, ran, alert in (("none", 0, True, ""), ("checkout", 0, False, "could not start"), ("fetch", 1, True, ""), ("fetch", 5, True, "origin/main")):
            with self.subTest(failing=failing, days=days):
                for name in ("ran", "alerts"):
                    (self.work / name).unlink(missing_ok=True)
                (tools / "git").write_text(f'#!/bin/sh\n[ "$1" != {failing} ]\n')
                for tool in tools.iterdir():
                    tool.chmod(0o755)
                fetched.touch()
                os.utime(fetched, (time.time() - days * 86400,) * 2)
                subprocess.run(["/bin/sh", "-c", shell], env={"PATH": f"{tools}:/usr/bin:/bin"}, check=False)
                alerts = (self.work / "alerts").read_text() if (self.work / "alerts").exists() else ""
                self.assertEqual((self.work / "ran").exists(), ran)
                self.assertEqual(bool(alerts), bool(alert), alerts)
                self.assertIn(alert, alerts)

    # Value: protects=setting the job up again does not kill a run; fails_when=launchctl bootout goes ahead; why_new=review, 2026-12-17; seam=main schedule while the run lock is held
    def test_schedule_waits_for_a_run_to_end(self) -> None:
        lock = self.work / "store-update/run.lock"
        lock.parent.mkdir(parents=True)
        with lock.open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            code, output = self.main("schedule")
        self.assertEqual(code, 2)
        self.assertIn("another run", output)
        self.assertEqual(self.system_calls, [])

    # Value: protects=unschedule stops the job and leaves the store and the copies; fails_when=the plist stays and the job returns at the next login; why_new=as above; seam=main unschedule
    def test_unschedule_removes_the_job(self) -> None:
        self.main("schedule")
        code, output = self.main("unschedule")
        self.assertEqual(code, 0, output)
        self.assertEqual(list(self.agents.iterdir()), [])
        self.assertTrue((self.site / "data").is_dir())
