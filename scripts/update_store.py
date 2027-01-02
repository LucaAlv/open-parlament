#!/usr/bin/env python3
"""Bring the store up to date with the Bundestag, checked on a copy first.

    python3 scripts/update_store.py run         # what the daily job calls
    python3 scripts/update_store.py accept      # put a held copy in place after all
    python3 scripts/update_store.py schedule    # set up the daily job (macOS)

``run`` asks DIP which sittings the store lacks and stops there when it lacks
none. Otherwise it clones the site directory, fetches into the clone, and checks
the clone: no figure of a sitting the store already held may have moved
(``compare_store_values.shared_moves``), the store gate must pass, and a release
dry run must go through. Only then does the clone take the store's place; the
store before it stays in ``store-update/previous``.

Before it asks DIP, ``run`` archives the MdB-Stammdaten the Bundestag serves now in
the site's private directory (``stammdaten.keep_newest``).

It never publishes. Everything else it writes lies in ``store-update/`` beside the
site directory, and ``store-update/report.md`` says what the last run did.

Exit codes: 0 up to date, updated, or still waiting for a decision; 2 the run
could not finish; 3 a check failed and the copy waits for a decision.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import ctypes
import fcntl
import hashlib
import itertools
import json
import math
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import time
import traceback
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Sequence

import build_revision
import build_site
import compare_store_values
import dip_cache
import persist_store
import person_registry
import publish_release
import release_version
import sqlite_open

REPO_ROOT = Path(__file__).resolve().parents[1]


#: Exit code of a run that left a copy for a person to decide on. Not 1, which
#: Python gives for a crash the job's shell has to report.
HELD = 3
#: What an update is checked with. A commit to one of these runs a held update again.
CHECKED_INPUTS = ("scripts", "docs/data-methods.md", "docs/start-guide.de.md", "docs/start-guide.en.md", "LICENSE-DATA.md", "CITATION.cff")
HELD_LINE = "**Held: the store is unchanged.**"
ACCEPTED_LINE = "**Accepted: the store was replaced.**"
LAUNCH_AGENTS = Path.home() / "Library" / "LaunchAgents"
JOB_LABEL = "org.open-parlament.store-update"
#: Shows its one argument as a macOS notification.
NOTIFY = ("osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "open-parlament"', "-e", "end run")
#: A sitting the last fetch left open is fetched again this long after it.
RETRY_AFTER = timedelta(days=7)
#: An update held by a sitting DIP has not indexed is tried again this long after
#: it: once a day, with room for a run that starts earlier than the last one.
REINDEX_AFTER = timedelta(hours=20)
#: How often a run looks whether a sleeping Mac is awake (``Tools.asleep``), in seconds.
AWAKE_CHECK_SECONDS = 60
#: What the /person lists of the Wahlperioden 18 to 21 cost (2026-12-30). With more
#: persons expired than this, the lists are fetched before the sittings.
PERSON_LIST_REQUESTS = 39
#: A DIP nobody could ask is worth an alert once no check got through for this long.
ALERT_AFTER = timedelta(days=3)
#: A sitting of the store the source has not delivered again for this long is worth
#: an alert. One whose file the build refuses is after the first update that goes in:
#: that needs a person.
UNDELIVERED_ALERT_AFTER = timedelta(days=21)
#: No readable version of the MdB-Stammdaten could be archived for this long: one may be lost.
STAMMDATEN_ALERT_AFTER = timedelta(days=7)


class UpdateError(RuntimeError):
    """Why a run could not finish. ``Update.outcome`` says which store is in place."""

    def __init__(self, message: str, *, quiet: bool = False) -> None:
        super().__init__(message)
        #: True where nobody needs an alert: the next daily run will most likely get through.
        self.quiet = quiet


class DipUnreachable(UpdateError):
    """DIP gave no answer, which a later run mostly cures by itself."""


@dataclass(frozen=True)
class Missing:
    """What DIP has and the store lacks: ``new`` sittings (or cut ones whose file
    the Bundestag replaced), sittings to fetch ``again`` because the last fetch
    left something open, and those ``waiting`` for DIP to give their XML."""

    new: list[str]
    again: list[str]
    waiting: list[str]


@dataclass(frozen=True)
class Code:
    """The commit this code is, and the git objects of what the checks read:
    scripts/ and the texts a release carries."""

    commit: str
    inputs: str


class Tools:
    """What a run asks of the world outside its own directory."""

    def __init__(self, env_file: Path | None = None) -> None:
        self.env_file = env_file

    def system(self, *command: str) -> tuple[int, str]:
        """Exit code and output of a system command."""
        result = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=build_revision.clean_env())
        return result.returncode, (result.stdout or result.stderr).strip()

    def load_key(self) -> None:
        """Take DIP_API_KEY from the env file and nothing else: an unattended job
        holds no key it does not need, such as one for paid summaries."""
        given = dict(os.environ)
        build_site.dip.load_local_env(self.env_file)
        for name in os.environ.keys() - given.keys() - {"DIP_API_KEY"}:
            del os.environ[name]
        if not os.environ.get("DIP_API_KEY"):
            raise UpdateError(f"DIP_API_KEY is not set, neither in the environment nor in {self.env_file or 'an env file (--env-file)'}")

    def use_system_certificates(self, cache: Path) -> None:
        try:
            publish_release.use_system_certificates(cache, self.system)
        except publish_release.ReleaseError as exc:
            raise UpdateError(str(exc)) from exc

    def keep_stammdaten(self, site: Path, cache: Path) -> bool:
        """Archive the MdB-Stammdaten the Bundestag serves now. True when they were downloaded."""
        cache.mkdir(parents=True, exist_ok=True)
        self.use_system_certificates(cache)
        return build_site.stammdaten.keep_newest(store_path(site))

    def missing_sittings(self, site: Path, cache: Path, *, sleep: float = build_site.BACKFILL_SLEEP_SECONDS) -> Missing:
        """What ``build_site.py --backfill-incomplete`` would fetch now. The catalog
        is kept in ``cache``, not in the site, so the weekly full fetch of it
        (48 requests) is not repeated daily while no sitting comes in."""
        self.load_key()
        (cache / "data").mkdir(parents=True, exist_ok=True)
        self.use_system_certificates(cache)
        client = build_site.dip.ApiClient(api_key=os.environ["DIP_API_KEY"], sleep_seconds=sleep)
        try:
            catalog, full_fetched_at = build_site.fetch_catalog(client, cache)
        except (build_site.dip.DipError, OSError) as exc:
            if getattr(exc.__cause__, "code", None) in (401, 403):
                raise UpdateError(f"DIP refuses DIP_API_KEY; get a new key (README.md, section 2): {exc}") from exc
            raise DipUnreachable(f"cannot ask DIP which sittings it lists: {exc}") from exc
        (cache / "data" / build_site.facts.CATALOG_FILENAME).write_text(
            json.dumps(build_site.catalog_payload(catalog, full_fetched_at=full_fetched_at), ensure_ascii=False), encoding="utf-8")
        number_of = build_site.normalized_document_number
        excluded = build_site.recorded_exclusions(site)
        kept = [protocol for protocol in catalog if number_of(protocol.get("dokumentnummer")) not in excluded]
        try:
            entries = build_site.load_existing_detail_entries(site, kept, excluded=excluded)
            replaced, _deferred = build_site.replaced_cut_files(site, entries, kept)
        except build_site.CachedReportError as exc:
            raise UpdateError(f"a cached report cannot be read: {exc}") from exc
        acquirable, waiting, *_held = build_site.incomplete_sitting_protocols(
            entries, kept, scan_pages=build_site.BACKFILL_VOTE_SCAN_PAGES, replaced=replaced)
        cached = {number_of(entry["report"]["protocol"]["dokumentnummer"]) for entry in entries}
        # A failed rebuild leaves the report of a sitting the store does not hold. The replay persists it.
        unpersisted = cached - {number_of(number) for number in sittings(site)}
        stored = cached - replaced - unpersisted
        numbers = [number_of(protocol["dokumentnummer"]) for protocol in acquirable]
        return Missing(new=[*(number for number in numbers if number not in stored), *sorted(unpersisted - set(numbers))],
                       again=[number for number in numbers if number in stored],
                       waiting=[number for protocol in waiting if (number := number_of(protocol["dokumentnummer"])) not in unpersisted])

    def code(self) -> Code:
        commit = build_revision.resolve_commit(REPO_ROOT)
        if commit is None or not build_revision.is_release_revision(commit):
            raise UpdateError(f"{REPO_ROOT} has uncommitted changes (revision {commit}); a store is only built from committed code")
        failed, objects = self.system("git", "-C", str(REPO_ROOT), "rev-parse", *(f"HEAD:{path}" for path in CHECKED_INPUTS))
        if failed:
            raise UpdateError(f"git cannot name what the checks read: {objects}")
        return Code(commit, objects)

    def release_version(self, today: date) -> str | None:
        """The version of a release made today, or None once one is published."""
        try:
            if publish_release.origin_versions(REPO_ROOT, subprocess.run):
                return None
            return release_version.next_version(today, publish_release.local_versions(REPO_ROOT, subprocess.run))
        except publish_release.ReleaseError as exc:
            raise UpdateError(str(exc)) from exc

    def run(self, command: Sequence[str], log: Path) -> int:
        """Run a script of scripts/ and return its exit code; ``log`` gets its output."""
        with log.open("w", encoding="utf-8") as out:
            return subprocess.run(
                [sys.executable, "-u", str(REPO_ROOT / "scripts" / command[0]), *command[1:]],
                cwd=REPO_ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            ).returncode

    def asleep(self) -> bool:
        """Whether this is a Mac on battery with its lid closed. It wakes for about 20 seconds
        every 15 minutes, in which launchd starts a job whose time has come and each request
        times out (2026-12-31, 01:28). ``caffeinate`` does not keep it awake."""
        if sys.platform != "darwin":
            return False
        _failed, lid = self.system("ioreg", "-r", "-k", "AppleClamshellState", "-d", "1")
        _failed, power = self.system("pmset", "-g", "batt")
        return '"AppleClamshellState" = Yes' in lid and "'Battery Power'" in power

    def notify(self, text: str) -> bool:
        """Show ``text`` to the owner. Whether the system took it."""
        failed, _output = self.system(*NOTIFY, text)
        return not failed


def store_path(site: Path) -> Path:
    return site / sqlite_open.STORE_RELATIVE


def private_dir(site: Path) -> Path:
    return person_registry.private_dir(store_path(site))


def stammdaten_files(site: Path) -> dict[str, str]:
    """Name and hash of the cached MdB-Stammdaten a store is built with. Nothing
    else in the private directory belongs to the store: it holds the lock, work
    files, a report that can be made again and the archived Stammdaten, which no
    build reads."""
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(private_dir(site).glob("mdb-stammdaten.*"))}


def fingerprint(site: Path) -> str:
    """One hash over the store, every cached file beside it and the MdB-Stammdaten,
    so a cache someone filled counts as a change too. The exports are made from them."""
    digest = hashlib.sha256()
    data = site / "data"
    for path in sorted(data.rglob("*")):
        name = path.relative_to(data)
        if name.parts[0] == "exports" or path.name.endswith(("-wal", "-shm")) or not path.is_file():
            continue
        with path.open("rb") as file:
            digest.update(f"{name}\0{hashlib.file_digest(file, 'sha256').hexdigest()}\n".encode())
    for private, content in stammdaten_files(site).items():
        digest.update(f"private/{private}\0{content}\n".encode())
    return digest.hexdigest()


def remove_site(site: Path) -> None:
    shutil.rmtree(site, ignore_errors=True)
    shutil.rmtree(private_dir(site), ignore_errors=True)


def inode(directory: Path) -> int | None:
    """What tells a directory from another one that takes its name."""
    try:
        return directory.stat().st_ino
    except FileNotFoundError:
        return None


def make_room(site: Path) -> None:
    """Remove a copy whose place another one takes."""
    remove_site(site)
    if site.exists() or private_dir(site).exists():
        raise UpdateError(f"could not remove the old copy {site}; delete it and {private_dir(site)} by hand")


def exchange(one: Path, other: Path) -> None:
    """Let two directories trade places in one step, so that both paths hold a
    whole directory at every moment. An OSError, also from a file system that
    cannot do it, means that neither moved."""
    paths = os.fsencode(one), os.fsencode(other)
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        failed = libc.renamex_np(*paths, 2)  # RENAME_SWAP
    else:
        here = -100  # AT_FDCWD
        failed = libc.renameat2(here, paths[0], here, paths[1], 2)  # RENAME_EXCHANGE
    if failed:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(one), None, str(other))


def clone_site(source: Path, target: Path) -> None:
    """Copy a site directory and its private directory, sharing blocks where the
    file system can, so a copy of several GB costs little."""
    flags = ["-cR"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]
    make_room(target)
    for old, new in ((private_dir(source), private_dir(target)), (source, target)):
        if old.exists():
            result = subprocess.run(["cp", *flags, str(old), str(new)], capture_output=True, text=True)
            if result.returncode:
                raise UpdateError(f"could not copy {old}: {result.stderr.strip()}")


def sittings(site: Path) -> set[str]:
    with closing(sqlite_open.open_readonly(store_path(site))) as conn:
        return {number for (number,) in conn.execute("SELECT document_number FROM protocols")}


def counts(site: Path) -> dict[str, int | None]:
    """Rows by the name the report gives them; None for a table an older schema lacks."""
    with closing(sqlite_open.open_readonly(store_path(site))) as conn:
        tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        return {name: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] if table in tables else None
                for name, table in (("Sittings", "protocols"), ("Reden", "speeches"), ("Beiträge", "contributions"),
                                    ("Votes", "votes"), ("Withheld Reden", "withheld_units"))}


def skipped_sittings(log: str) -> dict[str, str] | None:
    """The sittings a failed build did not acquire, and why, when its log ends with
    the summary that says so (``build_site.acquisition_summary_lines``). None for a
    build that failed otherwise, also one that DIP or a slow dserver stopped: the
    sittings after the stop were never tried."""
    lines = log.splitlines()
    starts = [index for index, line in enumerate(lines) if re.fullmatch(r"\[summary\] \d+ of \d+ sitting\(s\) not acquired:", line)]
    if not starts:
        return None
    skipped = {}
    for line in lines[starts[-1] + 1:]:
        reason, _, numbers = line.strip().partition(": ")
        if reason == "Fix" or not line.strip():
            continue
        if not re.fullmatch(r"[a-z_]+", reason):
            return None
        if reason != "excluded":
            skipped.update(dict.fromkeys(numbers.split(", "), reason))
    return skipped or None


def old_schema(site: Path) -> bool:
    """Whether the store was written by code of an older schema."""
    with closing(sqlite_open.open_readonly(store_path(site))) as conn:
        try:
            persist_store.require_current_schema(conn)
        except RuntimeError:
            return True
    return False


class Update:
    """One run over one site directory."""

    def __init__(self, site: Path, tools: Tools, now: datetime, *, sleep: float | None = None) -> None:
        self.site, self.tools, self.now = site, tools, now
        #: The pause between two DIP requests, for the check and for the steps that ask DIP; without one each takes its own.
        self.sleep = build_site.BACKFILL_SLEEP_SECONDS if sleep is None else sleep
        self.pace = () if sleep is None else ("--sleep", str(sleep))
        self.root = site.parent / "store-update"
        self.candidate = self.root / "candidate"
        self.previous = self.root / "previous"
        self.logs = self.root / "logs"
        self.failure = self.root / "failure.md"
        self.state_path = self.root / "state.json"
        self.state: dict[str, Any] = {}
        #: What needs a decision before the candidate may become the store.
        self.problems: list[str] = []
        #: What --publish would refuse, or what this run left out. It holds nothing.
        self.notes: list[str] = []
        #: Sittings of the store that the build could not fetch again, and why. The store keeps what it has of them.
        self.unfetched: dict[str, str] = {}
        #: What sittings fetched again gained, every older value standing.
        self.gained: list[str] = []
        #: Whether this run's copy is in the store's place.
        self.swapped = False
        #: Whether this run finished a swap an earlier one began.
        self.repaired = False

    def load_state(self) -> None:
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            state = {}
        self.state = state if isinstance(state, dict) else {}

    def save_state(self, **changes: Any) -> None:
        self.state.update(changes)
        partial = self.state_path.with_suffix(".tmp")
        partial.write_text(json.dumps(self.state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        partial.replace(self.state_path)

    def since(self, stamp: Any) -> timedelta | None:
        """How long ago a time of the state was, or None when there is none."""
        try:
            return self.now - datetime.fromisoformat(stamp)
        except (TypeError, ValueError):
            return None

    def step(self, name: str, *command: str) -> int:
        print(f"[update-store] {name} …", flush=True)
        return self.tools.run(command, self.logs / f"{name}.log")

    def last_lines(self, name: str, count: int = 3) -> str:
        """The end of a step's log, without the warnings every replay prints."""
        lines = (self.logs / f"{name}.log").read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join([line for line in lines if line.strip() and "[redner-id]" not in line][-count:])

    def stopped(self, name: str, code: int) -> UpdateError:
        return UpdateError(f"the step {name} stopped (exit {code}):\n{self.last_lines(name)}\nLog: {self.logs / f'{name}.log'}")

    def require(self, name: str, *command: str) -> None:
        code = self.step(name, *command)
        if code:
            raise self.stopped(name, code)

    @contextmanager
    def locked(self) -> Iterator[None]:
        """No other run is at work on the site. The kernel frees the lock when a run dies."""
        self.logs.mkdir(parents=True, exist_ok=True)
        with (self.root / "run.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise UpdateError(f"another run is at work in {self.root}; wait until it ends", quiet=True) from None
            yield

    @contextmanager
    def alone(self) -> Iterator[None]:
        """The only run over the site; a swap an earlier run left unfinished is finished first."""
        with self.locked():
            self.load_state()
            self.repair_swap()
            if not store_path(self.site).is_file():
                raise UpdateError(f"there is no store at {store_path(self.site)}; build one first (README.md, section 2)")
            yield

    def run(self, *, fresh: bool = False) -> int:
        code = self.tools.code()
        self.keep_stammdaten()
        missing = self.check_dip()
        if not self.due(missing):
            print(f"[update-store] nothing to fetch; DIP lists without XML yet: {', '.join(missing.waiting) or 'none'}")
            return 0
        base = fingerprint(self.site)
        question = {"new": missing.new, "again": missing.again, "inputs": code.inputs, "base": base}
        held = self.state.get("held") or {}
        same = held.get("question") == question
        if same and not fresh and not self.reindex_due(held):
            if not held.get("announced") and self.tools.notify(f"The store update of {held['at'][:10]} needs a decision. The store is unchanged. See {self.root / 'report.md'}"):
                self.save_state(held={**held, "announced": True})
            print(f"[update-store] the update of {held['at'][:10]} still waits for a decision: {self.root / 'report.md'}")
            return 0
        self.prepare_candidate(base, fresh)
        missing = self.fetch(missing)
        self.check(missing)
        if self.tools.code().inputs != code.inputs:
            raise UpdateError("scripts/ changed while this run was working, so its result was not put in place. The next run checks it again.")
        fetched = ", ".join([*missing.new, *missing.again])
        before, after = counts(self.site), counts(self.candidate)
        if self.problems:
            self.write_report(self.report(HELD_LINE, missing, before, after))
            # Before the state: a crash in between alerts twice rather than never.
            announced = same and held.get("problems") == self.problems and held.get("announced") or self.tools.notify(
                f"The store update ({fetched}) needs a decision. The store is unchanged. See {self.root / 'report.md'}")
            self.save_state(held={"question": question, "candidate": fingerprint(self.candidate), "at": self.now.isoformat(),
                                  "problems": self.problems, "announced": announced})
            print(f"[update-store] held, the store is unchanged: {self.root / 'report.md'}")
            return HELD
        self.swap(base, self.report("**Done: the store was replaced.**", missing, before, after))
        if missing.new or self.gained:
            self.tools.notify(f"Store updated: {fetched}." + (" Something is left to do before publishing; see the report." if self.notes else ""))
        self.announce_failing()
        return 0

    def keep_stammdaten(self) -> None:
        """The Bundestag serves only the newest file, and an older one's committee seats
        are gone with it. The store keeps the file it was built with."""
        try:
            if self.tools.keep_stammdaten(self.site, self.root / "check"):
                print("[update-store] downloaded the MdB-Stammdaten the Bundestag serves now into the archive")
        except (build_site.stammdaten.StammdatenError, UpdateError, OSError) as exc:
            print(f"warning: [update-store] no readable version of the MdB-Stammdaten was archived: {exc}", file=sys.stderr)
            failing = self.state.get("stammdaten_failing") or {"since": self.now.isoformat(), "announced": False}
            if not failing["announced"] and (self.since(failing["since"]) or timedelta()) >= STAMMDATEN_ALERT_AFTER:
                failing["announced"] = self.tools.notify(
                    f"No readable version of the MdB-Stammdaten could be archived since {failing['since'][:10]}, so one may be lost. See {self.root / 'job.log'}")
            self.save_state(stammdaten_failing=failing)
        else:
            if self.state.get("stammdaten_failing"):
                self.save_state(stammdaten_failing=None)

    def announce_failing(self) -> None:
        """Say once which sittings of the store keep failing to be fetched again."""
        failing = self.state["failing"]
        due = [number for number, reason in self.unfetched.items() if not failing[number]["announced"]
               and (reason == "source_refused" or (self.since(failing[number]["since"]) or timedelta()) >= UNDELIVERED_ALERT_AFTER)]
        if due and self.tools.notify(
                "The store keeps what it has of sittings that could not be fetched again: "
                + ", ".join(f"{number} ({self.unfetched[number]}, since {failing[number]['since'][:10]})" for number in due)
                + f". See {self.root / 'report.md'}"):
            self.save_state(failing={number: {**streak, "announced": streak["announced"] or number in due} for number, streak in failing.items()})

    def accept(self) -> int:
        if self.repaired:
            return 0
        held = self.state.get("held")
        if not held or not self.candidate.exists():
            raise UpdateError("no update waits for a decision")
        if fingerprint(self.candidate) != held["candidate"]:
            raise UpdateError(f"{self.candidate} changed since it was checked; run the update again")
        question = held["question"]
        try:
            report = (self.root / "report.md").read_text(encoding="utf-8").replace(HELD_LINE, ACCEPTED_LINE)
        except FileNotFoundError:
            report = (f"# Store update {held['at'][:16].replace('T', ' ')} UTC\n\n{ACCEPTED_LINE}\n\n"
                      f"Sittings to fetch: {', '.join([*question['new'], *question['again']])}\n\nThe full report of this update was gone.\n")
        self.swap(question["base"], report)
        print(f"[update-store] the update of {held['at'][:10]} is in place; the store before it is in {self.previous}")
        return 0

    def prepare_candidate(self, base: str, fresh: bool) -> None:
        """The copy to work on: the one an earlier run left, when it was made from
        this very store, so nothing is fetched twice; else a new one."""
        if not fresh and self.state.get("candidate_base") == base and store_path(self.candidate).is_file():
            print(f"[update-store] going on with {self.candidate}")
        else:
            self.save_state(candidate_base=None, fetched=[])
            with person_registry.writer_lock(store_path(self.site)):
                clone_site(self.site, self.candidate)
            self.save_state(candidate_base=base)
        self.save_state(held=None)

    def check_dip(self) -> Missing:
        try:
            missing = self.tools.missing_sittings(self.site, self.root / "check", sleep=self.sleep)
        except DipUnreachable as exc:
            silent_for = self.since(self.state.get("last_checked"))
            exc.quiet = silent_for is not None and silent_for < ALERT_AFTER
            raise
        self.save_state(last_checked=self.now.isoformat())
        # The backfill does not see a stored sitting DIP had not indexed: its report is complete as fetched.
        unindexed = self.unindexed_in(self.site) - {*missing.new, *missing.again}
        return replace(missing, again=[*missing.again, *sorted(unindexed)])

    def unindexed_in(self, site: Path) -> set[str]:
        """The sittings the last gate found DIP had not indexed, as far as ``site`` holds them."""
        unindexed = set(self.state.get("unindexed") or [])
        return unindexed & sittings(site) if unindexed else unindexed

    def reindex_due(self, held: dict[str, Any]) -> bool:
        """Whether a held update is worth another try although nothing here changed."""
        waited = self.since(held.get("at"))
        return bool(self.state.get("unindexed")) and (waited is None or waited >= REINDEX_AFTER)

    def due(self, missing: Missing) -> bool:
        last = self.since(self.state.get("last_update"))
        # A replaced file of a stored sitting that the last finished update could not fetch is not worth a run each night.
        return bool(set(missing.new) - set(self.state.get("tried") or [])) or bool(missing.new or missing.again) and (last is None or last >= RETRY_AFTER)

    def refresh_expired_persons(self, missing: Missing) -> None:
        """Fetch the person lists before the sittings, if the build would otherwise send
        a request for each person of a sitting: it drops a record after
        dip_cache.PERSON_MAX_AGE_DAYS. Usually it does not: DIP often goes silent after
        about a hundred requests, so the new sittings come first, and the build fetches
        and keeps the lists after them, for its roster."""
        cache = dip_cache.DipCache.load(self.candidate, newest_wahlperiode=None, now=self.now)
        if cache.persons and len(cache.expired_persons) <= PERSON_LIST_REQUESTS:
            return
        newest = max(int(number.partition("/")[0]) for number in {*sittings(self.candidate), *missing.new, *missing.waiting})
        for wahlperiode in range(build_site.V1_FIRST_WAHLPERIODE, newest + 1):
            if cache.person_list(wahlperiode) is None:
                self.require(f"persons-{wahlperiode}", "prefetch_dip_bulk.py", "--output-dir", str(self.candidate), "--wahlperiode", str(wahlperiode), "--persons", *self.pace)

    def fetch(self, missing: Missing) -> Missing:
        """Fetch into the candidate. Returns ``missing`` without the sittings of the
        store that could not be fetched again: those are tried anew after RETRY_AFTER at the latest."""
        self.refresh_expired_persons(missing)
        replay = ("build_site.py", "--output-dir", str(self.candidate), "--offline", "--repersist")
        if old_schema(self.candidate):  # the online build refuses one; only a replay upgrades it
            # And the replay refuses a store that lacks a Vorgang today's rules find in a cached sitting.
            self.require("vorgaenge", "build_site.py", "--output-dir", str(self.candidate), "--fetch-vorgaenge", *self.pace)
            self.require("upgrade", *replay)
        # The check has just fetched the list of sittings: with it, the build asks for the newest Wahlperiode only.
        catalog = Path("data") / build_site.facts.CATALOG_FILENAME
        shutil.copyfile(self.root / "check" / catalog, self.candidate / catalog)
        again = [flag for number in sorted(self.unindexed_in(self.candidate)) for flag in ("--dossier-document-number", number)]
        fetched = set(self.state.get("fetched") or [])  # by an earlier run, into this same copy
        code = self.step("update", "build_site.py", "--output-dir", str(self.candidate), "--backfill-incomplete", "--enrich", "mp-roster", *again, *self.pace)
        if code:
            skipped = skipped_sittings((self.logs / "update.log").read_text(encoding="utf-8", errors="replace"))
            if skipped is None or not skipped.keys() <= sittings(self.site) | fetched:
                raise self.stopped("update", code)
            self.unfetched = {number: reason for number, reason in skipped.items() if number not in fetched}
        missing = replace(missing, new=[number for number in missing.new if number not in self.unfetched],
                          again=[number for number in missing.again if number not in self.unfetched])
        # Since when each of them fails without a success in between, and whether an alert said so.
        streaks = self.state.get("failing") or {}
        self.save_state(unfetched=sorted(self.unfetched), fetched=sorted(fetched.union(missing.new, missing.again)),
                        failing={number: streaks.get(number) or {"since": self.now.isoformat(), "announced": False} for number in self.unfetched})
        # The fetch reads only the new files. The replay reads every cached one with
        # today's rules and reviewed lists, so the store comes from one version of the code.
        self.require("replay", *replay)
        return missing

    def check(self, missing: Missing) -> None:
        held = sittings(self.candidate)
        self.problems += [f"{number} was not fetched although DIP lists its XML (log: update)" for number in missing.new if number not in held]
        for move in compare_store_values.shared_moves(self.site, self.candidate):
            if move.only_adds and move.where in missing.again:
                self.gained.append(str(move))
            else:
                self.problems.append(f"moved in a sitting the store already held: {move}")
        unindexed: list[str] = []
        receipt = self.root / "gate.json"
        receipt.unlink(missing_ok=True)
        if self.step("gate", "validate_store_gate.py", str(self.candidate), "--receipt", str(receipt),
                     "--scratch", str(self.root / "gate-scratch"), "--today", self.now.date().isoformat()):
            unindexed = self.gate_problems(receipt)
        self.save_state(unindexed=unindexed)
        shutil.rmtree(self.root / "gate-scratch", ignore_errors=True)
        if not self.problems:
            self.rehearse_release(receipt)

    def gate_problems(self, receipt: Path) -> list[str]:
        """Add what the failed gate found to the problems; return the sittings DIP has not indexed."""
        try:
            result = json.loads(receipt.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise UpdateError(f"the store gate stopped without a receipt:\n{self.last_lines('gate')}") from None
        # Also beside other failures: they may come from the mixed code. A person has nothing to decide here.
        if result["checks"].get("code_unchanged_during_run") is False:
            raise UpdateError(f"a file under scripts/ was written while the store gate ran, so its result does not count ({receipt}). "
                              "The next run checks it again.")
        self.problems += [f"the store gate check {name} failed ({receipt})" for name, passed in result["checks"].items()
                          if not passed and name != "all_passed"]
        unindexed = []
        for row in (result.get("dip_typed_reden") or {}).get("rows", []):
            if row["rede_id"] is None:
                unindexed.append(row["document_number"])
                self.problems.append(f"{row['document_number']}: DIP has not indexed this sitting yet. The daily job fetches it again each day until it has.")
                continue
            self.problems.append(
                f"{row['document_number']} {row['rede_id']}, {row['speaker']}, p. {row['page']}: stored as {row['stored']}, "
                f"DIP says {', '.join(row['dip'] or ['nothing yet'])}. Read it and {row['remedy']} (scripts/reviewed_units.json)")
        return unindexed

    def rehearse_release(self, receipt: Path) -> None:
        """The export and dry run of a first release, with the gate's own receipt and date.
        A build dated in a later month can complete facts of the month before, which rewrites the store."""
        version = self.tools.release_version(self.now.date())
        if version is None:
            self.notes.append("No release dry run: a data release exists, and scripts/release_job.py makes the dry run of the next one (README, Cut the next data release automatically).")
            return
        trial, directory = self.root / "release-check", self.root / "release-dry-run"
        shutil.rmtree(directory, ignore_errors=True)
        clone_site(self.candidate, trial)
        for name, command in (
            ("export", ("build_site.py", "--output-dir", str(trial), "--offline", "--data-tag", version, "--today", self.now.date().isoformat())),
            ("release", ("publish_release.py", "--exports-dir", str(trial / "data/exports"), "--output-dir", str(directory), "--initial",
                         "--gate-receipt", str(receipt))),
        ):
            if self.step(name, *command):
                self.problems.append(f"the release {name} was refused: {self.last_lines(name)}")
                break
        else:
            log = (self.logs / "release.log").read_text(encoding="utf-8").splitlines()
            for index, line in enumerate(log):
                if line.startswith("--publish would refuse"):
                    details = itertools.takewhile(lambda text: text.startswith("  "), log[index + 1:])
                    self.notes.append("\n".join([line, *details]))
        remove_site(trial)
        shutil.rmtree(directory, ignore_errors=True)

    def swap(self, base: str, report: str) -> None:
        """Put the candidate in the store's place, keeping the store as ``previous``.

        Only the site directories trade places. The private directory stays: it
        holds the writer lock, and a build that starts now must meet this one.
        What is left to do stands in the state first, so that the next command
        finishes a swap that stops. A build writing the site's pages holds the output
        lock: it would go on into the new directory with pages of the old store."""
        with build_site.output_lock(self.site), person_registry.writer_lock(store_path(self.site)):
            if fingerprint(self.site) != base:
                raise UpdateError("the store changed while this run was working, so its result was not put in place. The next run starts from the new store.")
            if stammdaten_files(self.candidate) != stammdaten_files(self.site):
                raise UpdateError("the copy was built with other MdB-Stammdaten than the store has, so it was not put in place; start again with run --fresh")
            self.save_state(swap={"directory": inode(self.candidate), "report": report, "at": self.now.isoformat()})
            person_registry.sync(self.state_path)
            person_registry.sync(self.root)
            try:
                exchange(self.candidate, self.site)
            except OSError as exc:
                self.save_state(swap=None)
                raise UpdateError(f"the checked copy could not take the store's place: {exc}") from exc
            self.finish_swap()

    def finish_swap(self) -> None:
        """What follows once the copy is in the store's place. The store before it
        lies in ``candidate`` then, so ``previous`` is removed only now. Every
        step can be repeated; the state says last that all are done."""
        self.swapped = True
        if self.candidate.exists():
            make_room(self.previous)
            self.candidate.rename(self.previous)
        if private_dir(self.candidate).exists():
            build_site.stammdaten.crosscheck_path(store_path(self.candidate)).unlink(missing_ok=True)  # it is about the new store
            shutil.rmtree(private_dir(self.previous), ignore_errors=True)  # made anew if this swap stopped right here before
            private_dir(self.candidate).rename(private_dir(self.previous))
        build_site.log_seat_crosscheck(store_path(self.site))
        swap = self.state["swap"]
        self.write_report(swap["report"])
        self.save_state(last_update=swap["at"], tried=self.state.get("unfetched"), held=None, candidate_base=None, swap=None)

    def repair_swap(self) -> None:
        """Finish a swap that stopped after the copy took the store's place. Which
        directory was the copy tells it, not which paths exist: a build may have made
        some. A ``candidate`` that is not the copy is the store from before the swap,
        also where someone has put another directory at the site since."""
        swap = self.state.get("swap")
        if not swap:
            return
        if inode(self.site) != swap["directory"] and inode(self.candidate) in (None, swap["directory"]):
            self.save_state(swap=None)
            return
        self.swapped = True
        with person_registry.writer_lock(store_path(self.site)):
            self.finish_swap()
        self.swapped, self.repaired = False, True
        text = f"The last store update stopped while it replaced the store. This is finished now; the store from before it is in {self.previous}"
        print(f"[update-store] {text}")
        self.tools.notify(text)

    @property
    def outcome(self) -> str:
        return "The store was replaced, but the run did not finish." if self.swapped else "The store is unchanged."

    def report_failure(self, error: Exception) -> None:
        """In a file of its own: report.md may hold what a held update waits for."""
        self.failure.write_text(f"# Store update {self.now:%Y-%m-%d %H:%M} UTC\n\n**Failed. {self.outcome}**\n\n{error}\n", encoding="utf-8")

    def write_report(self, text: str) -> None:
        build_site.dip.write_text_atomic(self.root / "report.md", text)
        self.failure.unlink(missing_ok=True)

    def report(self, outcome: str, missing: Missing, before: dict[str, int | None], after: dict[str, int | None]) -> str:
        lines = [f"# Store update {self.now:%Y-%m-%d %H:%M} UTC", "",
                 outcome, "",
                 f"Fetched: {', '.join([*missing.new, *missing.again]) or 'nothing'}"]
        if missing.waiting:
            lines += ["", f"DIP lists without XML yet: {', '.join(missing.waiting)}"]
        for heading, entries in (("To decide", self.problems), ("Added to sittings the store already held", self.gained),
                                 ("Not fetched again", [
                                     f"{number}: {reason}" + (f". The build does not accept the file; {self.logs / 'update.log'} says why." if reason == "source_refused" else "")
                                     for number, reason in self.unfetched.items()]), ("Before publishing", self.notes)):
            if entries:
                lines += ["", f"## {heading}", "", *("- " + entry.replace("\n", "\n  ") for entry in entries)]
        lines += ["", "## Counts", "", "| | before | after |", "|---|---|---|"]
        shown = [["–" if count is None else count for count in side.values()] for side in (before, after)]
        lines += [f"| {name} | {was} | {now} |" for name, was, now in zip(before, *shown)]
        return "\n".join(lines) + "\n"


def schedule(site: Path, env_file: Path, at: str, tools: Tools) -> int:
    """Set up the daily job. It runs the code of origin/main from a checkout of
    its own, so neither a branch nor an edit in a working checkout reaches the store."""
    root = site.parent / "store-update"
    root.mkdir(parents=True, exist_ok=True)
    checkout = root / "code"
    repo = ("git", "-C", str(REPO_ROOT))
    steps = [(*repo, "fetch", "--quiet", "origin", "main"), (*repo, "cat-file", "-e", "origin/main:scripts/update_store.py")]
    if not (checkout / ".git").exists():
        steps.append((*repo, "worktree", "add", "--detach", str(checkout), "origin/main"))
    for command in steps:
        failed, output = tools.system(*command)
        if failed:
            raise UpdateError(f"{shlex.join(command)} failed: {output or 'origin/main does not hold this script yet'}")
    job = shlex.join(["/usr/bin/caffeinate", "-i", sys.executable, f"{checkout}/scripts/update_store.py", "run",
                      "--output-dir", str(site), "--env-file", str(env_file)])
    fetched = root / "last-fetch"
    fetched.touch()
    stale = shlex.join([*NOTIFY, f"The store update could not fetch origin/main for {ALERT_AFTER.days} days and runs older code. See {root / 'job.log'}"])
    # Without network the fetch fails and the job runs the code it has.
    script = f"""cd {shlex.quote(str(checkout))} && {{
  if git fetch --quiet origin main; then touch {shlex.quote(str(fetched))}
  elif [ -z "$(find {shlex.quote(str(fetched))} -mtime -{ALERT_AFTER.days})" ]; then {stale}
  fi
  git checkout --quiet --detach origin/main && {job}
}}
case $? in
  0|2|{HELD}) ;;
  *) {shlex.join([*NOTIFY, f"The store update could not start. See {root / 'job.log'}"])} ;;
esac"""
    hour, minute = map(int, at.split(":"))
    plist = LAUNCH_AGENTS / f"{JOB_LABEL}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps({
        "Label": JOB_LABEL, "ProgramArguments": ["/bin/sh", "-c", script],
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        "StandardOutPath": str(root / "job.log"), "StandardErrorPath": str(root / "job.log"),
    }))
    tools.system("launchctl", "bootout", f"gui/{os.getuid()}/{JOB_LABEL}")  # fails when no job is loaded yet
    failed, output = tools.system("launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist))
    if failed:
        raise UpdateError(f"launchd did not take the job {plist}: {output}")
    print(f"[update-store] {site} is checked daily at {at}, or when the Mac next wakes. Log: {root / 'job.log'}")
    return 0


def unschedule(tools: Tools) -> int:
    tools.system("launchctl", "bootout", f"gui/{os.getuid()}/{JOB_LABEL}")
    (LAUNCH_AGENTS / f"{JOB_LABEL}.plist").unlink(missing_ok=True)
    print("[update-store] the daily job is removed; the store and its copies stay")
    return 0


def main_checkout() -> Path:
    """The repository's main checkout, whose .context/ holds the reference store."""
    result = subprocess.run(["git", "-C", str(REPO_ROOT), "worktree", "list", "--porcelain"], capture_output=True, text=True, env=build_revision.clean_env())
    first = result.stdout.partition("\n")[0]
    return Path(first.removeprefix("worktree ")) if first.startswith("worktree ") else REPO_ROOT


def time_of_day(text: str) -> str:
    try:
        return datetime.strptime(text, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a time like 04:00") from None


def pause(text: str) -> float:
    try:
        seconds = float(text)
    except ValueError:
        seconds = math.nan
    if not 0 <= seconds <= 3600:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds from 0 to 3600")
    return seconds


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="update_store.py", description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("command", choices=("run", "accept", "schedule", "unschedule"),
                        help="run: fetch, check, replace; accept: put the copy a run held back in place; "
                             "schedule, unschedule: set up or remove the daily job (macOS)")
    parser.add_argument("--output-dir", type=Path, help="the site directory whose store is kept up to date (default: .context/site of the main checkout)")
    parser.add_argument("--env-file", type=Path, help="where DIP_API_KEY is read from (default: .env.local of the main checkout)")
    parser.add_argument("--at", type=time_of_day, default="04:00", metavar="HH:MM", help="schedule: the local time of the daily run (default 04:00)")
    parser.add_argument("--fresh", action="store_true", help="run: throw away the copy an earlier run left and start from the store")
    parser.add_argument("--sleep", type=pause, metavar="SECONDS",
                        help="run: the pause between two DIP requests (default: 2, as the build and the prefetch have it)")
    args = parser.parse_args(argv)
    if args.sleep is not None and args.command != "run":
        parser.error(f"--sleep is for run; {args.command} asks DIP nothing with it")
    return args


def wait_until_awake(tools: Tools) -> None:
    said = False
    while tools.asleep():
        if not said:
            print("[update-store] the Mac is on battery with its lid closed; the run begins once it is opened or plugged in", flush=True)
            said = True
        time.sleep(AWAKE_CHECK_SECONDS)


def main(argv: Sequence[str] | None = None, *, tools: Tools | None = None, now: datetime | None = None) -> int:
    args = parse_args(argv)
    site = (args.output_dir or main_checkout() / ".context" / "site").resolve()
    env_file = (args.env_file or main_checkout() / ".env.local").resolve()
    tools = tools or Tools(env_file)
    if args.command == "run":
        wait_until_awake(tools)
    update = Update(site, tools, now or datetime.now(timezone.utc), sleep=args.sleep)
    try:
        if args.command == "schedule":
            with update.locked():  # setting the job up again would stop a run
                return schedule(site, env_file, args.at, tools)
        if args.command == "unschedule":
            return unschedule(tools)
        with update.alone():
            return update.accept() if args.command == "accept" else update.run(fresh=args.fresh)
    except Exception as exc:  # unattended: whatever stopped the run must reach a person
        if not isinstance(exc, (UpdateError, person_registry.RegistryError, compare_store_values.CompareError, OSError)):
            traceback.print_exc()
        print(f"error: {exc}", file=sys.stderr)
        quiet = getattr(exc, "quiet", False)
        if args.command in ("run", "accept") and not quiet:  # another run at work may have just replaced the store
            print(update.outcome, file=sys.stderr)
        if args.command == "run" and not quiet:
            tools.notify(f"The store update failed. {update.outcome} {exc}")
            with suppress(OSError):  # a full disk; the notification is out
                update.report_failure(exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
