"""The scheduled data release: due, checked, held or published, and off until someone turns it on."""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import io
import json
import plistlib
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import persist_store
import release_job
import update_store
from test_compare_store_values import make_output

MONDAY = datetime(2027, 1, 18, 7, 0, tzinfo=timezone.utc)
PUBLISHED = {"21/110": [("R1", "SPD", 100, None)]}
GROWN = {**PUBLISHED, "21/111": [("R2", "SPD", 80, None)], "21/112": [("R3", "SPD", 70, None)]}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FakeTools(release_job.Tools):
    """Origin, gh, the gate, the build and the release script. The export holds the store it was made from."""

    def __init__(self, published: Path) -> None:
        self.published = published
        self.versions = {"2027.01.02"}
        self.commands: list[tuple[str, ...]] = []
        self.notices: list[str] = []
        self.exit_codes: dict[str, int] = {}
        self.refusals = ""
        self.commit = "a" * 40

    def released(self):
        return self.versions

    def next_version(self, today):
        return f"{today:%Y.%m.%d}"

    def full_commit(self):
        return self.commit

    def download(self, version, directory):
        shutil.copytree(self.published, directory, dirs_exist_ok=True)

    def load_key(self):
        pass

    def use_system_certificates(self, cache):
        pass

    def notify(self, text):
        self.notices.append(text)
        return True

    def run(self, command, log):
        step = {"validate_store_gate.py": "gate", "build_site.py": "export"}.get(command[0]) or ("publish" if "--publish" in command else "release")
        self.commands.append((step, *command))
        log.write_text(self.refusals if step == "release" else "", encoding="utf-8")
        if step == "gate":
            site = Path(command[1])
            Path(command[command.index("--receipt") + 1]).write_text(json.dumps(
                {"checks": {"all_passed": True}, "store_sha256": digest(update_store.store_path(site)), "commit": self.commit, "today": "2027-01-18"}), encoding="utf-8")
        if step == "export" and not self.exit_codes.get(step):
            site = Path(command[command.index("--output-dir") + 1])
            write_export(site / "data/exports", update_store.store_path(site), command[command.index("--data-tag") + 1])
        return self.exit_codes.get(step, 0)

    def steps(self):
        return [command[0] for command in self.commands]

    def option(self, step, name):
        command = next(command for command in self.commands if command[0] == step)
        return command[command.index(name) + 1]


def write_export(directory: Path, store: Path, version: str) -> None:
    generation = directory / "g-1"
    generation.mkdir(parents=True, exist_ok=True)
    name = f"open-parlament-{version}.sqlite.gz"
    (generation / name).write_bytes(gzip.compress(store.read_bytes()))
    (directory / "datenstand.json").write_text(json.dumps(
        {"tag": version, "generation": "g-1", "source_sha256": digest(store),
         "files": [{"name": name, "kind": "sqlite"}]}), encoding="utf-8")


class ReleaseJobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.site = make_output(self.work / "context/site", protocols=GROWN, sprechrolle=True)
        private = update_store.private_dir(self.site)
        private.mkdir()
        (private / "mdb-stammdaten.zip").write_text("Stand 1")
        self.root = self.work / "context/release-job"
        self.publish_a_release(PUBLISHED)

    def publish_a_release(self, protocols, published_otherwise: str = "") -> None:
        old = make_output(Path(tempfile.mkdtemp(dir=self.work)) / "old", protocols=protocols, sprechrolle=True)
        with contextlib.closing(persist_store.connect(update_store.store_path(old))) as conn, conn:
            conn.executescript(published_otherwise)
        published = Path(tempfile.mkdtemp(dir=self.work))
        write_export(published, update_store.store_path(old), "2027.01.02")
        for path in (published / "g-1").iterdir():
            path.rename(published / path.name)  # GitHub serves the files side by side
        (published / "g-1").rmdir()
        self.tools = FakeTools(published)

    def main(self, *args, now=MONDAY):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = release_job.main([*args, "--output-dir", str(self.site)], tools=self.tools, now=now)
        return code, out.getvalue()

    # Value: protects=nothing is published unless the person who set the job up said so: a plain run checks everything and
    #   names the one command left; fails_when=run hands --publish on by itself; why_new=TODOS, "Scheduled data-release
    #   workflow"; seam=main with origin, gh, the gate, the build and the release script faked; no_claim=what those do
    def test_a_run_prepares_the_release_and_publishes_nothing(self) -> None:
        store = digest(update_store.store_path(self.site))
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["gate", "export", "release"])
        self.assertNotIn("--publish", [word for command in self.tools.commands for word in command])
        self.assertEqual(len(self.tools.notices), 1)
        self.assertIn("2027.01.18 is ready", self.tools.notices[0])
        self.assertIn("--publish", (self.root / "report.md").read_text(encoding="utf-8"))
        self.assertEqual(digest(update_store.store_path(self.site)), store)
        self.assertFalse([command for command in self.tools.commands if str(self.site) in command], "every step works on the clone")
        drafted = json.loads(Path(self.tools.option("release", "--changes")).read_text(encoding="utf-8"))
        self.assertEqual(drafted["summary"], "2 Sitzungen ergänzt: 21/111, 21/112. Kein Wert der zuvor veröffentlichten Sitzungen hat sich geändert.")
        self.assertEqual(json.loads(Path(self.tools.option("release", "--previous-manifest")).read_text(encoding="utf-8"))["tag"], "2027.01.02")
        self.assertEqual(self.tools.option("export", "--today"), "2027-01-18")

    # Value: protects=with --publish the same checked release goes out, after its dry run refused nothing; fails_when=the
    #   publishing run is made without the dry run, or with other inputs; why_new=as above; seam=as above
    def test_a_run_with_publish_publishes_what_the_dry_run_checked(self) -> None:
        code, output = self.main("run", "--publish")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["gate", "export", "release", "publish"])
        rehearsed, published = self.tools.commands[2:]
        self.assertEqual(published[1:], (*rehearsed[1:], "--publish"))
        self.assertIn("2027.01.18 is published", self.tools.notices[0])

    # Value: protects=a moved figure of a published sitting never goes out without a person's correction entry; fails_when=
    #   the draft claims nothing moved, or the job publishes it; why_new=docs/release-policy.md, "Every moved published
    #   figure is recorded"; seam=as above, with the published SQLite holding another word count
    def test_a_moved_value_of_a_published_sitting_holds_the_release(self) -> None:
        self.publish_a_release({"21/110": [("R1", "SPD", 90, None)]})
        code, output = self.main("run", "--publish")
        self.assertEqual(code, release_job.HELD, output)
        self.assertEqual(self.tools.steps(), ["gate", "export"])
        self.assertIn("21/110", (self.root / "report.md").read_text(encoding="utf-8"))
        self.assertIn("needs a decision", self.tools.notices[0])
        with self.subTest("the same store asks once"):
            self.assertEqual(self.main("run", "--publish")[0], 0)
            self.assertEqual((len(self.tools.notices), len(self.tools.commands)), (1, 2))
        with self.subTest("a person's changes file goes on"):
            changes = self.work / "changes.json"
            changes.write_text(json.dumps({"summary": "Korrigiert."}), encoding="utf-8")
            code, output = self.main("run", "--changes", str(changes))
            self.assertEqual(code, 0, output)
            self.assertEqual(self.tools.option("release", "--changes"), str(changes))

    # Value: protects=the drafted changelog says that no published value changed only when none did; fails_when=a Rede keeps
    #   its length and gets another text or page, and the job publishes "Kein Wert … hat sich geändert"; why_new=the job
    #   compared counts and totals only; seam=as above, with the published SQLite holding another page
    def test_a_moved_value_no_figure_shows_holds_the_release_too(self) -> None:
        self.publish_a_release(PUBLISHED, "UPDATE speeches SET page = '12A'")
        code, output = self.main("run", "--publish")
        self.assertEqual(code, release_job.HELD, output)
        self.assertNotIn("publish", self.tools.steps())
        self.assertIn("speeches speech-p-21/110-R1, page: '12A' -> None", (self.root / "report.md").read_text(encoding="utf-8"))

    # Value: protects=what goes on after a sitting is told to the reader and holds nothing; fails_when=a Vorgang that moved on
    #   stops every weekly release, or changes without a word in CHANGES.md; why_new=as above; seam=as above
    def test_what_goes_on_after_a_sitting_is_a_note_of_the_draft(self) -> None:
        self.publish_a_release(PUBLISHED, "UPDATE mps SET title = 'Dr.'")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        drafted = json.loads(Path(self.tools.option("release", "--changes")).read_text(encoding="utf-8"))
        self.assertEqual(drafted["notes"], ["Fortgeschrieben, weil diese Tabellen den Stand der Veröffentlichung zeigen: `mps` (1 Zeile)."])

    # Value: protects=what the release script says --publish would refuse holds the release; fails_when=the job reads exit
    #   0 of the dry run as a pass; why_new=a dry run exits 0 on those lines by design; seam=as above
    def test_a_dry_run_that_names_a_refusal_holds_the_release(self) -> None:
        self.tools.refusals = "--publish would refuse: 1 vote link is unreviewed.\n"
        code, output = self.main("run", "--publish")
        self.assertEqual(code, release_job.HELD, output)
        self.assertNotIn("publish", self.tools.steps())
        self.assertIn("1 vote link is unreviewed", (self.root / "report.md").read_text(encoding="utf-8"))

    # Value: protects=no release without a reason, and never the first one; fails_when=the job cuts a release of an
    #   unchanged store every week, one in the middle of a Sitzungswoche, or the first release; why_new=release policy, one
    #   main release per completed Sitzungswoche, and the first by hand; seam=as above
    def test_a_release_that_is_not_due_runs_nothing(self) -> None:
        def unchanged():
            self.publish_a_release(GROWN)
            manifest = self.tools.published / "datenstand.json"
            manifest.write_text(json.dumps({**json.loads(manifest.read_text(encoding="utf-8")), "source_sha256": digest(update_store.store_path(self.site))}), encoding="utf-8")

        for label, prepare, said in (("no release yet", lambda: self.tools.versions.clear(), "the first release is made by hand"),
                                     ("the store is the published one", unchanged, "holds nothing new")):
            with self.subTest(label):
                prepare()
                code, output = self.main("run", "--publish")
                self.assertEqual((code, self.tools.commands, self.tools.notices), (0, [], []), output)
                self.assertIn(said, output)
        with self.subTest("the Sitzungswoche is not over"):
            self.publish_a_release(PUBLISHED)
            code, output = self.main("run", "--publish", now=datetime(2026, 3, 5, 7, 0, tzinfo=timezone.utc))  # the fixture's sittings are of 2026-03-04
            self.assertEqual((code, self.tools.commands, self.tools.notices), (0, [], []), output)
            self.assertIn("is not over", output)

    # Value: protects=a failed step reaches a person; fails_when=an unattended failure stays in a log file; why_new=TODOS
    #   asks for an alert; seam=as above, each step failing once
    def test_a_failed_step_sends_an_alert_and_publishes_nothing(self) -> None:
        for step in ("gate", "export", "release"):
            with self.subTest(step):
                self.publish_a_release(PUBLISHED)
                self.tools.exit_codes = {step: 1}
                code, output = self.main("run", "--publish")
                self.assertEqual(code, 2, output)
                self.assertNotIn("publish", self.tools.steps())
                self.assertIn("failed", self.tools.notices[0])
        with self.subTest("publish"):
            self.publish_a_release(PUBLISHED)
            self.tools.exit_codes = {"publish": 1}
            self.assertEqual(self.main("run", "--publish")[0], 2)
            self.assertIn("may have left", self.tools.notices[0])

    # Value: protects=the daily update and the release never work on one store at a time; fails_when=the release clones a
    #   store that is being replaced; why_new=two jobs, one site directory; seam=the update's own run lock
    def test_it_waits_for_a_running_update(self) -> None:
        update = update_store.Update(self.site, self.tools, MONDAY)
        with update.locked():
            code, output = self.main("run")
        self.assertEqual((code, self.tools.commands, self.tools.notices), (2, [], []), output)
        self.assertIn("another run is at work", output)

    # Value: protects=the job exists only after `schedule`, publishes only when that call said --publish, runs origin/main's
    #   code and finds gh under launchd's bare PATH; fails_when=a default turns publishing on, or the first unattended run
    #   dies on a missing gh; why_new=TODOS; seam=main with launchctl faked and LaunchAgents in a scratch directory
    def test_the_schedule_publishes_only_when_told_to(self) -> None:
        code_dir = self.site.parent / "store-update/code"
        with mock.patch.object(release_job, "LAUNCH_AGENTS", self.work / "agents"), mock.patch.object(release_job.shutil, "which", return_value="/opt/x/bin/gh"):
            self.tools.system = mock.Mock(return_value=(0, ""))
            code, output = self.main("schedule")
            self.assertEqual(code, 2, output)
            self.assertIn("update_store.py schedule", output)
            self.assertFalse((self.work / "agents").exists())
            (code_dir / "scripts").mkdir(parents=True)
            (code_dir / "scripts/release_job.py").touch()
            for extra, publishes in ((), False), (("--publish",), True):
                self.assertEqual(self.main("schedule", *extra)[0], 0)
                plist = plistlib.loads((self.work / "agents" / f"{release_job.JOB_LABEL}.plist").read_bytes())
                self.assertEqual("--publish" in plist["ProgramArguments"][-1], publishes)
                self.assertIn(str(code_dir / "scripts/release_job.py"), plist["ProgramArguments"][-1])
                self.assertIn("/opt/x/bin", plist["EnvironmentVariables"]["PATH"].split(":"))
                self.assertEqual(plist["StartCalendarInterval"], {"Weekday": 1, "Hour": 7, "Minute": 0})
            self.assertEqual(self.main("unschedule")[0], 0)
            self.assertEqual(list((self.work / "agents").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
