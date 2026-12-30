#!/usr/bin/env python3
"""Cut the next main data release from the store, checked as a person would.

    python3 scripts/release_job.py run                 # prepare it and stop before --publish
    python3 scripts/release_job.py run --publish       # publish it too, when nothing needs a person
    python3 scripts/release_job.py schedule --publish  # do that every Monday (macOS); off until this is run
    python3 scripts/release_job.py unschedule

``run`` does nothing while the store holds nothing new since the newest release
or the week of its newest sitting is not over. Otherwise it clones the store,
runs the store gate (or takes the receipt of the update that made this store at
this commit), exports the clone, compares the export with the published one,
drafts the changes file and makes the dry run of ``publish_release.py``.

A moved value of a published sitting, a line ``--publish would refuse`` or a
refused dry run holds the release: a person decides, and a correction needs
their words (``--changes``, docs/data-changelog.md). The first release is made
by hand (docs/release-policy.md). Everything written lies in ``release-job/``
beside the site directory; ``report.md`` says what the last run did.

Exit codes: 0 published, ready or not due; 2 the run could not finish; 3 held.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import gzip
import hashlib
import json
import os
import plistlib
import shlex
import shutil
import sqlite3
import subprocess
import sys
import traceback
from contextlib import closing, suppress
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import build_site
import compare_store_values
import export_moves
import person_registry
import publish_release
import release_version
import sqlite_open
import update_store
from update_store import HELD, LAUNCH_AGENTS, NOTIFY, REPO_ROOT, UpdateError

JOB_LABEL = "org.open-parlament.data-release"
#: Monday, after the daily update of 04:00: the week of the newest sitting is over.
WHEN = {"Weekday": 1, "Hour": 7, "Minute": 0}
REFUSAL = "--publish would refuse"
DOWNLOAD_TIMEOUT = 1800
SHOWN_MOVES = 40


class Tools(update_store.Tools):
    """The outside world of a release: origin, gh and the scripts it runs."""

    def released(self) -> set[str]:
        return publish_release.origin_versions(REPO_ROOT, subprocess.run)

    def next_version(self, today: date) -> str:
        return release_version.next_version(today, self.released() | publish_release.local_versions(REPO_ROOT, subprocess.run))

    def full_commit(self) -> str:
        commit = self.code().commit  # refuses uncommitted changes
        failed, full = self.system("git", "-C", str(REPO_ROOT), "rev-parse", commit)
        if failed:
            raise UpdateError(f"git cannot name the commit {commit}: {full}")
        return full.strip()

    def download(self, version: str, directory: Path) -> None:
        """The manifest and the SQLite of a published release."""
        repository = publish_release.release_repository(REPO_ROOT, self.full_commit())
        tag = release_version.tag_for(version)
        _result, failure = publish_release._gh(
            subprocess.run, REPO_ROOT,
            ["release", "download", tag, "--pattern", "datenstand.json", "--pattern", "*.sqlite.gz", "--dir", str(directory),
             "--clobber", "--repo", f"github.com/{repository}"], timeout=DOWNLOAD_TIMEOUT)
        if failure:
            raise UpdateError(f"cannot fetch release {tag}, which the new one is compared with ({failure})")


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def newest_sitting(site: Path) -> date:
    with closing(sqlite_open.open_readonly(update_store.store_path(site))) as conn:
        return date.fromisoformat(conn.execute("SELECT max(date) FROM protocols").fetchone()[0])


def unpack(archive: Path, directory: Path) -> Path:
    """The export's SQLite where ``compare_store_values`` looks for a store."""
    target = directory / sqlite_open.STORE_RELATIVE
    target.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(archive, "rb") as packed, target.open("wb") as out:
        shutil.copyfileobj(packed, out, 1 << 20)
    return directory


def sqlite_file(manifest: dict[str, Any]) -> str:
    (name,) = [entry["name"] for entry in manifest["files"] if entry["kind"] == "sqlite"]
    return name


class Release:
    """One run over one site directory. ``update`` lends its lock: the store must not be replaced meanwhile."""

    def __init__(self, site: Path, tools: Tools, now: datetime) -> None:
        self.site, self.tools, self.today = site, tools, now.astimezone().date()
        self.update = update_store.Update(site, tools, now)
        self.root = site.parent / "release-job"
        self.candidate, self.logs = self.root / "candidate", self.root / "logs"
        self.held_path = self.root / "held.json"
        self.publishing = False

    def step(self, name: str, *command: str) -> int:
        print(f"[release-job] {name} …", flush=True)
        return self.tools.run(command, self.logs / f"{name}.log")

    def log(self, name: str) -> list[str]:
        return (self.logs / f"{name}.log").read_text(encoding="utf-8", errors="replace").splitlines()

    def require(self, name: str, *command: str) -> None:
        if code := self.step(name, *command):
            tail = "\n".join([line for line in self.log(name) if line.strip()][-3:])
            raise UpdateError(f"the step {name} stopped (exit {code}):\n{tail}\nLog: {self.logs / f'{name}.log'}")

    def report(self, text: str) -> None:
        (self.root / "report.md").write_text(f"# Data release, {self.today}\n\n{text}\n", encoding="utf-8")
        print(f"[release-job] {text}")

    def hold(self, version: str, key: dict[str, str], problem: str) -> int:
        self.report(f"**Release {version} is held: nothing was published.**\n\n{problem}")
        announced = self.tools.notify(f"The data release {version} needs a decision. Nothing was published. See {self.root / 'report.md'}")
        self.held_path.write_text(json.dumps({**key, "announced": announced}), encoding="utf-8")
        return HELD

    def held(self) -> dict[str, Any]:
        try:
            return json.loads(self.held_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}

    def run(self, *, publish: bool, changes: Path | None) -> int:
        self.logs.mkdir(parents=True, exist_ok=True)
        versions = self.tools.released()
        if not versions:
            print("[release-job] no data release exists, and the first release is made by hand (docs/release-policy.md)")
            return 0
        newest = max(versions, key=release_version.version_key)
        store = sha256(update_store.store_path(self.site))
        key = {"store": store, "commit": self.tools.full_commit(), "previous": newest}
        if changes is None and self.held() == {**key, "announced": True}:
            print(f"[release-job] the release waits for a decision; see {self.root / 'report.md'}")
            return 0
        last = newest_sitting(self.site)
        if last.isocalendar()[:2] >= self.today.isocalendar()[:2]:
            print(f"[release-job] the week of the newest sitting ({last}) is not over")
            return 0
        published = self.root / "published" / newest
        if not (published / "datenstand.json").is_file():
            shutil.rmtree(self.root / "published", ignore_errors=True)
            partial = self.root / "published" / "partial"
            partial.mkdir(parents=True)
            self.tools.download(newest, partial)
            partial.rename(published)
        previous = json.loads((published / "datenstand.json").read_text(encoding="utf-8"))
        if previous["source_sha256"] == store:
            print(f"[release-job] the store holds nothing new since release {newest}")
            return 0
        return self.cut(self.tools.next_version(self.today), key, published, previous, publish=publish, changes=changes)

    def cut(self, version: str, key: dict[str, str], published: Path, previous: dict[str, Any], *, publish: bool, changes: Path | None) -> int:
        update_store.remove_site(self.candidate)
        update_store.clone_site(self.site, self.candidate)
        receipt = self.gate(key)
        gated_on = json.loads(receipt.read_text(encoding="utf-8"))["today"]
        self.require("export", "build_site.py", "--offline", "--output-dir", str(self.candidate), "--data-tag", version, "--today", gated_on)
        exports = self.candidate / "data/exports"
        manifest = json.loads((exports / "datenstand.json").read_text(encoding="utf-8"))
        if changes is None:
            moved, added, changes_of = self.compared(published / sqlite_file(previous), exports / manifest["generation"] / sqlite_file(manifest))
            if moved:
                shown = "\n".join(f"- {move}" for move in moved[:SHOWN_MOVES]) + (f"\n- and {len(moved) - SHOWN_MOVES} more" if len(moved) > SHOWN_MOVES else "")
                return self.hold(version, key, "Values of sittings that release " + key["previous"] + f" published have moved. Name each as a correction in a "
                                 f"changes file (docs/data-changelog.md) and run `release_job.py run --changes <file>`.\n\n{shown}")
            changes = self.root / f"changes-{version}.json"
            changes.write_text(json.dumps(drafted_changes(added, changes_of), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        output = self.root / "release"
        shutil.rmtree(output, ignore_errors=True)
        command = ("publish_release.py", "--exports-dir", str(exports), "--output-dir", str(output), "--previous-manifest",
                   str(published / "datenstand.json"), "--changes", str(changes), "--gate-receipt", str(receipt))
        self.require("release", *command)
        log = self.log("release")
        refusals = [line for line in log if line.startswith(REFUSAL)]
        if refusals:
            return self.hold(version, key, "\n".join(f"- {line}" for line in refusals) + f"\n\nThe whole dry run: {self.logs / 'release.log'}")
        self.held_path.unlink(missing_ok=True)
        if publish:
            self.publishing = True
            self.require("publish", *command, "--publish")
            self.report(f"**Release {version} is published.**\n\nNext: build the site with the command in {self.logs / 'publish.log'} and deploy it (README, section 7).")
            self.tools.notify(f"The data release {version} is published.")
            return 0
        by_hand = shlex.join([sys.executable, f"scripts/{command[0]}", *command[1:], "--publish"])
        self.report(f"**Release {version} is ready; nothing was published.**\n\nRead {output / f'data-{version}' / 'CHANGES.md'}, then publish it today, "
                    f"at the same commit:\n\n```bash\n{by_hand}\n```")
        self.tools.notify(f"The data release {version} is ready. Nothing was published. See {self.root / 'report.md'}")
        return 0

    def gate(self, key: dict[str, str]) -> Path:
        """The receipt for this store at this commit: the update's own, or one of a new run on the clone."""
        updates = self.update.root / "gate.json"
        with suppress(OSError, ValueError):
            made = json.loads(updates.read_text(encoding="utf-8"))
            if (made["checks"]["all_passed"], made["store_sha256"], made["commit"]) == (True, key["store"], key["commit"]) and made["today"]:
                return updates
        receipt, scratch = self.root / "gate.json", self.root / "gate-scratch"
        receipt.unlink(missing_ok=True)
        try:
            self.require("gate", "validate_store_gate.py", str(self.candidate), "--receipt", str(receipt), "--scratch", str(scratch), "--today", self.today.isoformat())
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return receipt

    def compared(self, published: Path, exported: Path) -> tuple[list[str], list[str], export_moves.Changes]:
        """What moved in what the published export holds, the sittings only the new one holds, and what went on or was added.
        The figures come first: they name the sitting, and also one that gained a Rede. The values below name each cell."""
        work = self.root / "compare"
        shutil.rmtree(work, ignore_errors=True)
        try:
            old, new = unpack(published, work / "old"), unpack(exported, work / "new")
            changes = export_moves.compare(update_store.store_path(old), update_store.store_path(new))
            moved = [str(move) for move in (*compare_store_values.shared_moves(old, new), *changes.moved)]
            return moved, sorted(update_store.sittings(new) - update_store.sittings(old), key=build_site._document_number_order), changes
        finally:
            shutil.rmtree(work, ignore_errors=True)


def drafted_changes(added: list[str], changes: export_moves.Changes) -> dict[str, Any]:
    """The changes file of a release that only adds. German, as every text a reader of the data sees."""
    def rows(tables: dict[str, int]) -> str:
        return ", ".join(f"`{table}` ({count} Zeile{'' if count == 1 else 'n'})" for table, count in tables.items())

    unmoved = "Kein Wert der zuvor veröffentlichten Sitzungen hat sich geändert."
    count = f"{len(added)} Sitzung{'' if len(added) == 1 else 'en'}"
    draft: dict[str, Any] = {"summary": f"{count} ergänzt: {', '.join(added)}. {unmoved}" if added else f"Keine neue Sitzung. {unmoved}"}
    if added:
        draft["coverage_added"] = [{"description": f"Plenarprotokoll {number}"} for number in added]
    notes = [f"{said}: {rows(tables)}." for said, tables in (
        ("Fortgeschrieben, weil diese Tabellen den Stand der Veröffentlichung zeigen", changes.continued),
        ("Zu bereits veröffentlichten Sitzungen und Abstimmungen ergänzt", changes.added)) if tables]
    return {**draft, "notes": notes} if notes else draft


def schedule(site: Path, env_file: Path, tools: Tools, *, publish: bool) -> int:
    """The weekly job. It runs the code of origin/main from the checkout the daily update keeps current."""
    script = site.parent / "store-update/code/scripts/release_job.py"
    if not script.is_file():
        raise UpdateError(f"there is no {script}; set the daily update up first (update_store.py schedule) and let it run once")
    gh = shutil.which("gh")
    if gh is None:
        raise UpdateError("gh is not on the PATH, and the job publishes with it")
    root = site.parent / "release-job"
    root.mkdir(parents=True, exist_ok=True)
    command = ["/usr/bin/caffeinate", "-i", sys.executable, str(script), "run", "--output-dir", str(site), "--env-file", str(env_file),
               *(["--publish"] if publish else [])]
    could_not_start = shlex.join([*NOTIFY, f"The data release could not start. See {root / 'job.log'}"])
    plist = LAUNCH_AGENTS / f"{JOB_LABEL}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps({
        "Label": JOB_LABEL,
        "ProgramArguments": ["/bin/sh", "-c", f"{shlex.join(command)}\ncase $? in 0|2|{HELD}) ;; *) {could_not_start} ;; esac"],
        # launchd's own PATH holds neither Homebrew's gh nor a git beside it.
        "EnvironmentVariables": {"PATH": f"{Path(gh).parent}:/usr/bin:/bin:/usr/sbin:/sbin"},
        "StartCalendarInterval": WHEN,
        "StandardOutPath": str(root / "job.log"), "StandardErrorPath": str(root / "job.log"),
    }))
    tools.system("launchctl", "bootout", f"gui/{os.getuid()}/{JOB_LABEL}")  # fails when no job is loaded yet
    failed, output = tools.system("launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist))
    if failed:
        raise UpdateError(f"launchd did not take the job {plist}: {output}")
    print(f"[release-job] every Monday at {WHEN['Hour']:02}:{WHEN['Minute']:02}: " + ("prepare a release and publish it when nothing needs a person" if publish else "prepare a release, publish nothing"))
    return 0


def unschedule(tools: Tools) -> int:
    tools.system("launchctl", "bootout", f"gui/{os.getuid()}/{JOB_LABEL}")
    (LAUNCH_AGENTS / f"{JOB_LABEL}.plist").unlink(missing_ok=True)
    print("[release-job] the weekly job is removed; releases and their files stay")
    return 0


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="release_job.py", description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("command", choices=("run", "schedule", "unschedule"), help="run: cut the release that is due; schedule, unschedule: set up or remove the weekly job (macOS)")
    parser.add_argument("--publish", action="store_true", help="run: publish it when nothing needs a person; schedule: let the job do that. A published release cannot be taken back")
    parser.add_argument("--changes", type=Path, help="run: the changes file a person wrote (docs/data-changelog.md), in place of the drafted one")
    parser.add_argument("--output-dir", type=Path, help="the site directory the release is cut from (default: .context/site of the main checkout)")
    parser.add_argument("--env-file", type=Path, help="where DIP_API_KEY is read from (default: .env.local of the main checkout)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, tools: Tools | None = None, now: datetime | None = None) -> int:
    args = parse_args(argv)
    site = (args.output_dir or update_store.main_checkout() / ".context" / "site").resolve()
    env_file = (args.env_file or update_store.main_checkout() / ".env.local").resolve()
    tools = tools or Tools(env_file)
    release = Release(site, tools, now or datetime.now(timezone.utc))
    try:
        if args.command == "schedule":
            return schedule(site, env_file, tools, publish=args.publish)
        if args.command == "unschedule":
            return unschedule(tools)
        with release.update.alone():
            if args.publish:
                tools.load_key()  # the release script asks DIP which sittings it lists now
                release.root.mkdir(parents=True, exist_ok=True)
                tools.use_system_certificates(release.root)
            return release.run(publish=args.publish, changes=args.changes and args.changes.resolve())
    except Exception as exc:  # unattended: whatever stopped the run must reach a person
        if not isinstance(exc, (UpdateError, publish_release.ReleaseError, person_registry.RegistryError, compare_store_values.CompareError, OSError, sqlite3.Error)):
            traceback.print_exc()
        said = ("Publishing failed and may have left a tag or a draft; the log says how to check." if release.publishing else "Nothing was published.")
        print(f"error: {exc}\n{said}", file=sys.stderr)
        if args.command == "run" and not getattr(exc, "quiet", False):
            tools.notify(f"The data release failed. {said} {exc}")
            with suppress(OSError):
                release.report(f"**Failed. {said}**\n\n{exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
