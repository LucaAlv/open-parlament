#!/usr/bin/env python3
"""Cut the next main data release from the store, checked as a person would.

    python3 scripts/release_job.py run                 # prepare it and stop before --publish
    python3 scripts/release_job.py run --publish       # publish it too, when nothing needs a person
    python3 scripts/release_job.py schedule --publish  # do that every Monday (macOS); off until this is run
    python3 scripts/release_job.py unschedule

``run`` does nothing while the week of the store's newest sitting is not over or
lacks a sitting, or the store and what the export adds to it (word lists, recipes,
format) hold nothing the newest release does not.
Otherwise it clones the store, runs the store gate (or takes the receipt of the
update that made this store at this commit), exports the clone, compares the
export with the published one, drafts the changes file and makes the dry run of
``publish_release.py``. While an update is at work on the store, it waits.

A changed value of a published sitting, a recipe result that another word list or
other SQL moved, a changed schema or a line ``--publish would refuse`` holds the
release: a person decides, and their changes file (``--changes``,
docs/data-changelog.md) has to name each of them, which the job checks too.
The first release is made by hand (docs/release-policy.md). Everything written
lies in ``release-job/`` beside the site directory: ``report.md`` says what is
ready, published or held, ``failure.md`` why the last run failed, and
``releases/<version>/`` keeps the store and the gate receipt of each release.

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
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
from contextlib import ExitStack, closing, suppress
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import compare_store_values
import data_export
import data_manifest
import export_moves
import person_registry
import publish_release
import release_changes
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
#: The lists the data follows: the reviewed links between votes and Tagesordnungspunkte, which the gate's replay stores,
#: and the words the export counts. A reworded codebook, guide or licence waits for the next release.
EXPORTED_LISTS = ("scripts/reviewed_vote_links.json", "scripts/term_lists.json")
#: How long a run waits for an update that is at work on the store: both start together when the Mac wakes late.
WAIT_SECONDS, WAITS = 60, 360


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

    def wait(self) -> None:
        time.sleep(WAIT_SECONDS)


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def newest_sitting(site: Path) -> tuple[date, list[str]]:
    """The date of the store's newest sitting, and the sittings of its week that DIP lists and the store neither
    holds nor excludes."""
    with closing(sqlite_open.open_readonly(update_store.store_path(site))) as conn:
        last = date.fromisoformat(conn.execute("SELECT max(date) FROM protocols").fetchone()[0])
        monday = last - timedelta(days=last.weekday())
        lacking = conn.execute(
            "SELECT document_number FROM sittings WHERE date BETWEEN ? AND ? AND document_number NOT IN (SELECT document_number FROM protocols) "
            "AND document_number NOT IN (SELECT document_number FROM coverage_exclusions)",
            (monday.isoformat(), (monday + timedelta(days=6)).isoformat())).fetchall()
    return last, in_order(number for (number,) in lacking)


def in_order(numbers: Iterable[str]) -> list[str]:
    """Sittings as "<Wahlperiode>/<number>", oldest first."""
    return sorted(numbers, key=lambda number: [int(part) for part in number.split("/")])


def unpack(archive: Path, directory: Path) -> Path:
    """The export's SQLite where ``compare_store_values`` looks for a store."""
    target = directory / sqlite_open.STORE_RELATIVE
    target.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(archive, "rb") as packed, target.open("wb") as out:
        shutil.copyfileobj(packed, out, 1 << 20)
    return directory


def sqlite_entry(manifest: dict[str, Any]) -> dict[str, Any]:
    (entry,) = [entry for entry in manifest["files"] if entry["kind"] == "sqlite"]
    return entry


def is_whole(published: Path) -> bool:
    """Whether a downloaded release holds its manifest and the SQLite the manifest names."""
    try:
        entry = sqlite_entry(json.loads((published / "datenstand.json").read_text(encoding="utf-8")))
        return sha256(published / entry["name"]) == entry["sha256"]
    except FileNotFoundError:
        return False


@dataclass(frozen=True)
class Comparison:
    """What the new export says otherwise than the published one."""

    #: The sittings and votes whose figures moved. They also name a sitting that gained a Rede, which no cell shows.
    figures: list[compare_store_values.Move]
    changes: export_moves.Changes
    #: The sittings only the new export holds.
    sittings: list[str]
    #: What else the two were made from differently, in German (``changed_inputs``).
    inputs: list[str]
    #: The recipes whose published result another list or other SQL moved, each with ANOTHER or GONE (``moved_results``).
    results: dict[str, str]
    #: The entries a changed schema needs, without their descriptions (``release_changes.schema_entries``).
    schema: list[dict[str, Any]]

    @property
    def nothing_new(self) -> bool:
        return not (self.figures or self.sittings or self.inputs or self.results or self.schema or self.changes.moved or self.changes.continued or self.changes.added)

    def undescribed(self, authored: dict[str, Any] | None) -> tuple[dict[str, str], list[dict[str, Any]]]:
        """The moved recipe results and the schema changes a person's file says nothing about."""
        if authored is None:
            return self.results, self.schema
        text = "\n".join([authored["summary"], *authored["notes"], *(f"{entry['table']} {entry['reason']}" for entry in authored["corrections"])])
        described = authored["schema_changes"]
        return ({recipe: how for recipe, how in self.results.items() if recipe not in text},
                [entry for entry in self.schema if not (described if entry["change"] == "other" else release_changes.told(described, entry["table"], entry["column"]))])

    def unnamed(self, authored: dict[str, Any] | None) -> tuple[list[compare_store_values.Move], list[export_moves.Move]]:
        """What a person has to put into words, less what their changes file names: a value by its correction entry, a
        sitting or vote whose figures moved by its number anywhere in the text."""
        if authored is None:
            return self.figures, self.changes.moved
        entries: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for entry in authored["corrections"]:
            entries.setdefault((entry["table"], entry["key"]), []).append(entry)
        text = "\n".join([authored["summary"], *authored["notes"], *(entry["description"] for entry in authored["coverage_added"]),
                          *(entry["reason"] for entry in authored["corrections"])])
        return ([figure for figure in self.figures if not re.search(rf"(?<![\w/]){re.escape(in_german(figure))}(?![\w/])", text)],
                [move for move in self.changes.moved if not any(map(move.named_by, entries.get((move.table, move.key), ())))])


def changed_inputs(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """What an export adds to its store and two manifests tell apart (``data_export.authored_inputs``)."""
    was, now = before["codebook_inputs"], after["codebook_inputs"]
    changed = [f"`{name}`" for name in EXPORTED_LISTS if was.get(name) != now.get(name)]
    if before["export_format"] != after["export_format"]:
        changed.append(f"das Exportformat ({before['export_format']} → {after['export_format']})")
    if before["recipes_hash"] != after["recipes_hash"]:
        changed.append("die Auswertungen")
    return changed


#: What became of a recipe's published result, as the note of a changes file says it.
ANOTHER, GONE = "Andere Ergebnisse veröffentlichter Auswertungen", "Nicht mehr enthaltene Auswertungen"


def moved_results(before: dict[str, Any], after: dict[str, Any]) -> dict[str, str]:
    """The recipes whose published result is GONE, or is ANOTHER while its SQL or the term list changed too (new sittings
    can have moved it as well). Where neither changed, the rows of the tables moved it, which are compared one by one."""
    now = {recipe["id"]: recipe for recipe in after["recipes"]}
    terms_path = data_manifest.CODEBOOK_INPUT_FILES["terms"]
    other_words = before["codebook_inputs"].get(terms_path) != after["codebook_inputs"].get(terms_path)
    moved = {}
    for recipe in before["recipes"]:
        new = now.get(recipe["id"])
        if new is None:
            moved[recipe["id"]] = GONE
        elif new["rows"] != recipe["rows"] and (new["sql"] != recipe["sql"] or other_words and "term_mentions" in recipe["sql"]):
            moved[recipe["id"]] = ANOTHER
    return moved


def in_german(figure: compare_store_values.Move) -> str:
    return figure.where.replace("vote ", "Abstimmung ", 1)


class Release:
    """One run over one site directory. ``update`` lends its lock: the store must not be replaced meanwhile."""

    def __init__(self, site: Path, tools: Tools, now: datetime) -> None:
        self.site, self.tools, self.today = site, tools, now.astimezone().date()
        self.update = update_store.Update(site, tools, now)
        self.root = site.parent / "release-job"
        self.logs, self.releases = self.root / "logs", self.root / "releases"
        #: What the last finished run found, and for which store, commit and release.
        self.state_path = self.root / "state.json"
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

    def alone(self) -> ExitStack:
        """The lock of the daily update, once a run that holds it has ended."""
        for waited in range(WAITS + 1):
            with ExitStack() as entered:
                try:
                    entered.enter_context(self.update.alone())
                except UpdateError as exc:
                    if not exc.quiet:
                        raise
                    if waited == WAITS:
                        raise UpdateError(str(exc)) from exc
                    if not waited:
                        print(f"[release-job] {exc}", flush=True)
                    self.tools.wait()
                else:
                    return entered.pop_all()
        raise AssertionError("unreachable")

    def report(self, text: str) -> None:
        (self.root / "report.md").write_text(f"# Data release, {self.today}\n\n{text}\n", encoding="utf-8")
        (self.root / "failure.md").unlink(missing_ok=True)
        print(f"[release-job] {text}")

    def report_failure(self, text: str) -> None:
        """In a file of its own: report.md may hold what a person has to decide."""
        (self.root / "failure.md").write_text(f"# Data release, {self.today}\n\n{text}\n", encoding="utf-8")

    def hold(self, version: str, key: dict[str, str], problem: str, *, retry: bool) -> int:
        """``retry``: the next run tries again, because the reason may have passed. A person hears of each reason once."""
        self.report(f"**Release {version} is held: nothing was published.**\n\n{problem}")
        before = self.state()
        announced = {**before, **key, "problem": problem, "announced": True} == before or self.tools.notify(
            f"The data release {version} needs a decision. Nothing was published. See {self.root / 'report.md'}")
        self.save_state(key, "retry" if retry else "held", problem=problem, announced=announced)
        return HELD

    def state(self) -> dict[str, Any]:
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}
        return state if isinstance(state, dict) else {}

    def save_state(self, key: dict[str, str], outcome: str, **more: Any) -> None:
        self.state_path.write_text(json.dumps({**key, "outcome": outcome, **more}, ensure_ascii=False), encoding="utf-8")

    def run(self, *, publish: bool, changes: Path | None) -> int:
        self.logs.mkdir(parents=True, exist_ok=True)
        # Read before the hour of work: a file --publish would refuse is refused now.
        authored = None if changes is None else release_changes._check_authored(release_changes.load_authored(changes))
        versions = self.tools.released()
        if not versions:
            print("[release-job] no data release exists, and the first release is made by hand (docs/release-policy.md)")
            return 0
        newest = max(versions, key=release_version.version_key)
        key = {"store": sha256(update_store.store_path(self.site)), "commit": self.tools.full_commit(), "previous": newest}
        state = self.state()
        if changes is None and {**state, **key} == state:
            if state.get("outcome") == "held" and state.get("announced"):
                print(f"[release-job] the release waits for a decision; see {self.root / 'report.md'}")
                return 0
            if state.get("outcome") == "nothing new":
                print(f"[release-job] the store holds nothing new since release {newest}")
                return 0
        last, lacking = newest_sitting(self.site)
        if last.isocalendar()[:2] >= self.today.isocalendar()[:2]:
            print(f"[release-job] the week of the newest sitting ({last}) is not over")
            return 0
        if lacking:
            print(f"[release-job] the store lacks {', '.join(lacking)} of the week of its newest sitting ({last})")
            return 0
        published = self.root / "published" / newest
        if not is_whole(published):
            shutil.rmtree(self.root / "published", ignore_errors=True)
            partial = self.root / "published" / "partial"
            partial.mkdir(parents=True)
            self.tools.download(newest, partial)
            if not is_whole(partial):
                raise UpdateError(f"the SQLite of release {newest} is not the one its manifest names; see {partial}")
            partial.rename(published)
        previous = json.loads((published / "datenstand.json").read_text(encoding="utf-8"))
        if previous["source_sha256"] == key["store"] and not changed_inputs(previous, data_export.authored_inputs()):
            print(f"[release-job] the store holds nothing new since release {newest}")
            return 0
        for attempt in self.releases.glob("*"):  # a published one stays until it is reviewed (docs/release-policy.md)
            if attempt.name not in versions:
                shutil.rmtree(attempt)
        return self.cut(self.tools.next_version(self.today), key, published, previous, publish=publish, changes=changes, authored=authored)

    def cut(self, version: str, key: dict[str, str], published: Path, previous: dict[str, Any], *, publish: bool,
            changes: Path | None, authored: dict[str, Any] | None) -> int:
        work = self.releases / version
        candidate = work / "site"
        work.mkdir(parents=True)
        with person_registry.writer_lock(update_store.store_path(self.site)):
            update_store.clone_site(self.site, candidate)
        if sha256(update_store.store_path(candidate)) != key["store"]:
            raise UpdateError("the store changed while this run began; run it again")
        receipt = self.gate(key, work)
        gated_on = json.loads(receipt.read_text(encoding="utf-8"))["today"]
        self.require("export", "build_site.py", "--offline", "--output-dir", str(candidate), "--data-tag", version, "--today", gated_on)
        exports = candidate / "data/exports"
        manifest = json.loads((exports / "datenstand.json").read_text(encoding="utf-8"))
        found = self.compared(published / sqlite_entry(previous)["name"], exports / manifest["generation"] / sqlite_entry(manifest)["name"],
                              previous, manifest)
        if changes is None and found.nothing_new:  # the gate may have rewritten the store the release was made from
            self.save_state(key, "nothing new")
            print(f"[release-job] the store holds nothing new since release {key['previous']}")
            return 0
        figures, moved = found.unnamed(authored)
        explained = {entry["count"] for entry in authored["count_drops"]} if authored else set()
        fallen = {name: count for name, count in release_changes.fallen_counts(previous, manifest).items() if name not in explained}
        results, schema = found.undescribed(authored)
        if figures or moved or fallen or results or schema:
            return self.hold(version, key, self.ask(version, key["previous"], replace(found, results=results, schema=schema), figures, moved, fallen,
                                                    first=authored is None), retry=False)
        if changes is None:
            changes = self.root / f"changes-{version}.json"
            write_json(changes, drafted_changes(found))
        command = ("publish_release.py", "--exports-dir", str(exports), "--output-dir", str(work / "release"), "--previous-manifest",
                   str(published / "datenstand.json"), "--changes", str(changes), "--gate-receipt", str(receipt))
        self.require("release", *command)
        refusals = [line for line in self.log("release") if line.startswith(REFUSAL)]
        if refusals:
            return self.hold(version, key, "\n".join(f"- {line}" for line in refusals) + f"\n\nThe whole dry run: {self.logs / 'release.log'}", retry=True)
        self.state_path.unlink(missing_ok=True)
        if publish:
            self.publishing = True
            self.require("publish", *command, "--publish")
            self.report(f"**Release {version} is published.**\n\nNext: build the site with the command in {self.logs / 'publish.log'} and deploy it (README, section 7). "
                        f"Keep {work} until the release is reviewed (docs/release-policy.md).")
            self.tools.notify(f"The data release {version} is published.")
            return 0
        by_hand = shlex.join([sys.executable, f"scripts/{command[0]}", *command[1:], "--publish"])
        self.report(f"**Release {version} is ready; nothing was published.**\n\nRead {work / 'release' / f'data-{version}' / 'CHANGES.md'}, then publish it today, "
                    f"at the same commit:\n\n```bash\n{by_hand}\n```")
        self.tools.notify(f"The data release {version} is ready. Nothing was published. See {self.root / 'report.md'}")
        return 0

    def ask(self, version: str, previous: str, found: Comparison, figures: list[compare_store_values.Move], moved: list[export_moves.Move],
            fallen: dict[str, dict[str, int]], *, first: bool) -> str:
        """Write everything changed that nobody has named into a file to fill in, and say what to do with it."""
        path = self.root / (f"corrections-{version}.json" if first else f"unnamed-{version}.json")
        if path.exists():  # it may hold a person's words
            path.replace(path.with_suffix(".old.json"))
        write_json(path, corrections_to_fill_in(found, figures, moved, fallen))
        names = [*(f"{name}: {count['old']} to {count['new']}" for name, count in fallen.items()), *(str(move) for move in (*figures, *moved)),
                 *(f"recipe {recipe}: {'no longer there' if how == GONE else 'another result'}" for recipe, how in found.results.items()),
                 *(f"{entry['table']}{'.' + entry['column'] if entry['column'] else ''}: schema change ({entry['change']})" for entry in found.schema)]
        shown = "\n".join(f"- {name}" for name in names[:SHOWN_MOVES]) + (f"\n- and {len(names) - SHOWN_MOVES} more" if len(names) > SHOWN_MOVES else "")
        todo = (f"{path} names each of them. Fill in the summary and every reason and description (docs/data-changelog.md)" if first else
                f"The changes file does not name them. {path} does: take its entries and notes over, with a reason or description each,")
        return (f"Something that release {previous} published has changed. {todo} and run `release_job.py run --changes <file>`. The file becomes public "
                f"with the release: leave out words that were withheld or erased since.\n\n{shown}")

    def gate(self, key: dict[str, str], work: Path) -> Path:
        """The receipt for this store at this commit: the update's own, or one of a new run on the clone."""
        receipt, scratch = work / "gate.json", work / "gate-scratch"
        updates = self.update.root / "gate.json"
        with suppress(OSError, ValueError, KeyError, TypeError):
            made = json.loads(updates.read_text(encoding="utf-8"))
            if (made["checks"]["all_passed"], made["store_sha256"], made["commit"]) == (True, key["store"], key["commit"]) and made["today"]:
                shutil.copyfile(updates, receipt)  # the next update writes its own
                return receipt
        try:
            self.require("gate", "validate_store_gate.py", str(work / "site"), "--receipt", str(receipt), "--scratch", str(scratch), "--today", self.today.isoformat())
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return receipt

    def compared(self, published: Path, exported: Path, previous: dict[str, Any], manifest: dict[str, Any]) -> Comparison:
        work = self.root / "compare"
        shutil.rmtree(work, ignore_errors=True)
        try:
            old, new = unpack(published, work / "old"), unpack(exported, work / "new")
            return Comparison(compare_store_values.shared_moves(old, new), export_moves.compare(update_store.store_path(old), update_store.store_path(new)),
                              in_order(update_store.sittings(new) - update_store.sittings(old)), changed_inputs(previous, manifest),
                              moved_results(previous, manifest), release_changes.schema_entries(previous, manifest))
        finally:
            shutil.rmtree(work, ignore_errors=True)


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def drafted_changes(found: Comparison) -> dict[str, Any]:
    """The changes file of a release that only adds. German, as every text a reader of the data sees."""
    def rows(tables: dict[str, int]) -> str:
        return ", ".join(f"`{table}` ({count} Zeile{'' if count == 1 else 'n'})" for table, count in tables.items())

    added = found.sittings
    unmoved = "Kein Wert der zuvor veröffentlichten Sitzungen hat sich geändert."
    count = f"{len(added)} Sitzung{'' if len(added) == 1 else 'en'}"
    draft: dict[str, Any] = {"summary": f"{count} ergänzt: {', '.join(added)}. {unmoved}" if added else f"Keine neue Sitzung. {unmoved}"}
    if added:
        draft["coverage_added"] = [{"description": f"Plenarprotokoll {number}"} for number in added]
    notes = [f"{said}: {rows(tables)}." for said, tables in (
        ("Fortgeschrieben, weil diese Angaben den Stand der Veröffentlichung zeigen", found.changes.continued),
        ("Zu bereits veröffentlichten Sitzungen, Abstimmungen und Vorgängen ergänzt", found.changes.added)) if tables]
    if found.inputs:
        notes.append(f"Geändert ist, woraus der Export entsteht: {', '.join(found.inputs)}.")
    return {**draft, "notes": notes} if notes else draft


def corrections_to_fill_in(found: Comparison, figures: list[compare_store_values.Move], moved: list[export_moves.Move],
                           fallen: dict[str, dict[str, int]]) -> dict[str, Any]:
    """The same file for a release that changes what was published. The release script refuses it until a person has
    written the summary and every reason and description."""
    draft = drafted_changes(found)
    if figures:
        draft["notes"] = [*draft.get("notes", []), f"Geänderte Kennzahlen: {', '.join(map(in_german, figures))}."]
    for how in (ANOTHER, GONE):
        if recipes := [recipe for recipe, moved_how in found.results.items() if moved_how == how]:
            draft["notes"] = [*draft.get("notes", []), f"{how}: {', '.join(recipes)}."]
    if found.schema:
        draft["schema_changes"] = found.schema
    if fallen:
        draft["count_drops"] = [{"count": name, "reason": ""} for name in fallen]
    return {**draft, "summary": "", "corrections": [move.correction() for move in moved]}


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
    # Python's exit code for a missing script is 2, which the job reads as a failure the script has reported.
    start = f"[ -f {shlex.quote(str(script))} ] && {shlex.join(command)}"
    could_not_start = shlex.join([*NOTIFY, f"The data release could not start. See {root / 'job.log'}"])
    plist = LAUNCH_AGENTS / f"{JOB_LABEL}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps({
        "Label": JOB_LABEL,
        "ProgramArguments": ["/bin/sh", "-c", f"{start}\ncase $? in 0|2|{HELD}) ;; *) {could_not_start} ;; esac"],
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
            with release.update.locked():  # setting the job up again would stop a run
                return schedule(site, env_file, tools, publish=args.publish)
        if args.command == "unschedule":
            return unschedule(tools)
        with release.alone():
            if args.publish:
                tools.load_key()  # the release script asks DIP which sittings it lists now
                release.root.mkdir(parents=True, exist_ok=True)
                tools.use_system_certificates(release.root)
            return release.run(publish=args.publish, changes=args.changes and args.changes.resolve())
    except Exception as exc:  # unattended: whatever stopped the run must reach a person
        if not isinstance(exc, (UpdateError, publish_release.ReleaseError, release_changes.ChangesError, person_registry.RegistryError, compare_store_values.CompareError, OSError, sqlite3.Error)):
            traceback.print_exc()
        said = ("Publishing failed and may have left a tag or a draft; the log says how to check." if release.publishing else "Nothing was published.")
        print(f"error: {exc}\n{said}", file=sys.stderr)
        if args.command == "run" and not getattr(exc, "quiet", False):
            tools.notify(f"The data release failed. {said} {exc}")
            with suppress(OSError):
                release.report_failure(f"**Failed. {said}**\n\n{exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
