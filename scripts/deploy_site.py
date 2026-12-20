#!/usr/bin/env python3
"""Put the built site on the web server, over SSH.

    python3 scripts/deploy_site.py              # dry run: checks, and what would change
    python3 scripts/deploy_site.py --publish    # upload and switch over

Only files on a list of public ones are sent (``PUBLIC``). ``data/`` never is: it
holds text that is withheld from publication. Nothing is sent at all while a
page lacks the operator's details or links to a file that would not be there, or
the publication check of ``build_site.py`` refuses the site (a developer build,
say). Over the whole site that check takes about two minutes.

A new version goes into a folder of its own beside the web folder. Files that
did not change are shared with the version online, so only the others are sent.
When it is complete, the web folder, a symlink, is pointed at it in one step;
until then visitors see the old version. The version before it is kept.

Server, user and folder come from a settings file outside git (README.md,
section 7). The server needs SSH with a key, rsync and a web folder that may be
a symlink.

Exit codes: 0 published, or a dry run that found nothing against it; 2 refused,
or it could not finish.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import fcntl
import html
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.parse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Sequence

import visit_totals
from publication_state import PublicationStateError, validate_publication_directory
from update_store import main_checkout
from visit_totals import SITE_FOLDERS

#: The whole public site. A file that fits no line here stays on this computer, so
#: a new kind of output is private until someone adds it.
_NAME = r"[A-Za-z0-9_-][A-Za-z0-9._-]*"
PUBLIC = re.compile("|".join((
    r"(?:index|overview|puls|bundestag|sources|database|impressum|datenschutz)\.html",
    rf"(?:abgeordnete|bills|protocols|votes)/(?:{_NAME}/)*{_NAME}\.html",
    r"assets/site\.[0-9a-f]+\.(?:css|js)",
    rf"assets/fonts/{_NAME}\.(?:woff2|txt)",
    r"feeds/week-radar\.(?:json|xml)",
)))
#: Without these a folder is not the site: the start page and the two legal pages.
REQUIRED = ("index.html", "impressum.html", "datenschutz.html")
_LINK = re.compile(rb"""(?<![\w-])(?:href|src)=(?:"([^"]*)"|'([^']*)')""")
_ELSEWHERE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|//|#|$")
_MISSING = re.compile(rb"""data-operator-missing(?:=["']?([A-Za-z_.]+))?""")
#: A version's folder is named after the time it was made.
VERSION = re.compile(r"\d{8}T\d{6}Z")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class DeployError(RuntimeError):
    """Why the run stopped. The site online is as it was, unless the message says otherwise."""


@dataclass(frozen=True)
class Site:
    """The files to send, each with what tells whether it changed since, and what stays here."""

    folder: Path
    files: dict[str, tuple[int, int, int]]
    left_out: list[str]

    def changed(self) -> list[str]:
        return [name for name, mark in self.files.items() if mark_of(self.folder / name) != mark]


def mark_of(path: Path) -> tuple[int, int, int] | None:
    try:
        status = path.lstat()
    except OSError:
        return None
    return status.st_ino, status.st_mtime_ns, status.st_size


def read_site(folder: Path) -> Site:
    """Sort a built site into what is public and what is not. Symlinks are not followed."""
    if not folder.is_dir():
        raise DeployError(f"there is no built site at {folder}; build one first (README.md, section 2)")
    files: dict[str, tuple[int, int, int]] = {}
    left_out: list[str] = []
    for root, folders, names in os.walk(folder):
        here = Path(root).relative_to(folder)
        for name in sorted(folders):
            if (here == Path(".") and name not in SITE_FOLDERS) or Path(root, name).is_symlink():
                folders.remove(name)
                left_out.append(f"{(here / name).as_posix()}/")
        folders.sort()
        for name in sorted(names):
            path = (here / name).as_posix()
            mark = mark_of(Path(root, name))
            if PUBLIC.fullmatch(path) and mark and not Path(root, name).is_symlink():
                files[path] = mark
            else:
                left_out.append(path)
    return Site(folder, files, left_out)


def problems_of(site: Site, *, allow_data_links: bool) -> tuple[list[str], list[str]]:
    """What forbids publishing the site, and what to know all the same."""
    absent = [name for name in REQUIRED if name not in site.files]
    if absent:
        raise DeployError(f"{site.folder} is not the whole site: {', '.join(absent)} missing")
    details: set[str] = set()
    unfinished: list[str] = []
    dead: dict[str, Counter[str]] = {}
    for name in site.files:
        if not name.endswith(".html"):
            continue
        page = (site.folder / name).read_bytes()
        markers = [match[1] for match in _MISSING.finditer(page)]
        if markers:
            unfinished.append(name)
            details.update(field.decode() if field else "unnamed" for field in markers)
        targets = Counter(target for match in _LINK.finditer(page) if (target := link_target(name, match[1] or match[2] or b"")) is not None)
        missing = Counter({target: number for target, number in targets.items() if target not in site.files})
        if missing:
            dead[name] = missing
    refusals, notes = [], []
    try:  # a developer build is never checked by the builder, and one that failed the check leaves its pages
        validate_publication_directory(site.folder)
    except PublicationStateError as exc:
        first, *more = str(exc).splitlines()
        refusals.append("\n  ".join((f"the publication check refuses the site: {first}", *more[:8], *(["…"] if len(more) > 8 else []))))
    if unfinished:
        refusals.append(f"the operator's details are missing in {', '.join(unfinished)}: {', '.join(sorted(details))}. "
                        "Build the site with --operator-file (docs/project-documentation.md, \"Operator file\")")
    data_only = False
    for name, missing in dead.items():
        into_data = all(target.startswith("data/") for target in missing)
        example = next(iter(missing))
        here = " (the file is here, but not on the list of public files)" if not into_data and (site.folder / example).exists() else ""
        text = f"{name}: {sum(missing.values())} links to files that would not be there, such as {example}{here}"
        if into_data and allow_data_links:
            notes.append(text)
        else:
            refusals.append(text)
            data_only = data_only or into_data
    if data_only:
        refusals.append("data/ is never sent. To publish with dead links into it all the same: --allow-dead-data-links")
    return refusals, notes


def link_target(page: str, link: bytes) -> str | None:
    """The file of the site a link names, or None where it leaves the page's site or stays on the page."""
    address = html.unescape(link.decode("utf-8", "replace")).strip()
    if _ELSEWHERE.match(address):
        return None
    path = urllib.parse.unquote(re.split(r"[?#]", address, maxsplit=1)[0])
    if not path:
        return None
    target = posixpath.normpath(posixpath.join("/", posixpath.dirname(page), path)).lstrip("/")
    return posixpath.join(target, "index.html") if path.endswith("/") or not target else target


@dataclass(frozen=True)
class Settings:
    """Where the site goes. Nothing here is particular to one host."""

    host: str
    user: str
    web_folder: str
    port: int = 22
    #: Where visit_totals.py and its totals lie: in the home folder unless it starts with "/".
    job_folder: str = "open-parlament"

    @property
    def versions(self) -> str:
        return f"{self.web_folder}-versions"


_FOLDER = r"[A-Za-z0-9_][A-Za-z0-9._-]*"
#: What each setting must look like. They go into commands on the server, so nothing a shell reads as more than text.
_SETTING = {
    "host": re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?"),
    "user": re.compile(_FOLDER),
    "web_folder": re.compile(rf"/{_FOLDER}(?:/{_FOLDER})+"),
    "job_folder": re.compile(rf"/?{_FOLDER}(?:/{_FOLDER})*"),
}


def load_settings(path: Path) -> Settings | None:
    """The settings file, or None when there is none. A value that cannot be used stops the run."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (ValueError, RecursionError) as exc:
        raise DeployError(f"{path} is not valid JSON: {exc}") from exc
    known = {field.name for field in fields(Settings)}
    if not isinstance(raw, dict) or not {"host", "user", "web_folder"} <= raw.keys() <= known:
        raise DeployError(f"{path} must hold host, user and web_folder, and may hold port and job_folder; nothing else (README.md, section 7)")
    for name, value in raw.items():
        if name == "port":
            good = type(value) is int and 0 < value < 65536
        else:
            good = isinstance(value, str) and bool(_SETTING[name].fullmatch(value))
        if not good:
            raise DeployError(f"{path}: {name} cannot be {json.dumps(value)} (README.md, section 7)")
    return Settings(**raw)


class Server:
    """The web server. Each call is one SSH connection."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # BatchMode: ask for nothing, so a missing key ends in a message and not in a prompt.
        self.ssh = ["ssh", "-p", str(settings.port), "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=30"]
        self.login = f"{settings.user}@{settings.host}"

    def call(self, doing: str, command: Sequence[str], text: str | None = None) -> str:
        result = subprocess.run(command, input=text, capture_output=True, text=True, errors="replace")
        if result.returncode:
            raise DeployError(f"{doing} failed (exit {result.returncode}): {result.stderr.strip()[-800:] or 'no message'}")
        return result.stdout

    def run(self, doing: str, script: str) -> str:
        """Run a shell script on the server. It goes in as input, so nothing quotes it twice."""
        return self.call(doing, [*self.ssh, self.login, "sh -s"], f"set -e\n{script}\n")

    def send(self, doing: str, site: Site, folder: str, *options: str) -> str:
        """rsync the public files into a folder. They are compared by content (-c):
        every build writes every file again, so a time says nothing."""
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as names:
            names.write("".join(f"{name}\n" for name in site.files))
            names.flush()
            return self.call(doing, ["rsync", "-rcz", "-i", *options, f"--files-from={names.name}", "-e", shlex.join(self.ssh),
                                     f"{site.folder}/", f"{self.login}:{folder}/"])

    def online(self) -> str:
        """What is online: a version's name, ``folder`` (a plain web folder, as a new
        account has it) or ``nothing``. Stops the run where a publish would do harm."""
        web, job = self.settings.web_folder, self.settings.job_folder
        parent, name = posixpath.split(web)
        quoted = shlex.quote
        answer = self.run("asking the server what is online", f"""
            real() {{  # the path without links, also of a folder that is not there yet
                path=$1 rest=
                while [ ! -d "$path" ]; do
                    if [ -L "$path" ]; then echo "dead link"; return; fi
                    rest="/$(basename "$path")$rest"; path=$(dirname "$path")
                done
                echo "$(cd "$path" && pwd -P)$rest"
            }}
            if [ -d {quoted(web)} ] && [ -L {quoted(web)} ]; then echo "link $(readlink {quoted(web)})"
            elif [ -L {quoted(web)} ]; then echo "dead $(readlink {quoted(web)})"
            elif [ -d {quoted(web)} ]; then echo folder
            elif [ -e {quoted(web)} ]; then echo other
            else echo nothing; fi
            if [ -e {quoted(web + "-before")} ]; then echo yes; else echo no; fi
            echo "$(real {quoted(parent)})/"{quoted(name)}
            real {quoted(job)}""").splitlines()
        if len(answer) != 4:  # rsync could not work over such a login either
            raise DeployError("the server answered with more or less than was asked. If its login prints something (~/.bashrc there), "
                              f"it must not do so for commands. The answer began: {' / '.join(answer)[:200]}")
        state, moved, real_web, real_job = answer
        if real_job == "dead link":
            raise DeployError(f"job_folder {job} goes through a link on the server that leads nowhere")
        if any(f"{private}/".startswith(f"{public}/") for private in (real_job, f"{real_job}/totals") for public in (real_web, f"{real_web}-versions")):
            raise DeployError(f"job_folder is {real_job} on the server. It or its folder totals lies in the web folder, where everybody could read it")
        if state == "other":
            raise DeployError(f"{web} on the server is neither a folder nor a link")
        if state == "folder" and moved == "yes":
            raise DeployError(f"{web} is a plain folder, and {web}-before exists already. Look at both on the server and delete or rename one")
        kind, _, target = state.partition(" ")
        if kind not in ("link", "dead"):
            return state
        target = target.rstrip("/")
        folder, version = posixpath.split(target)
        if folder not in (f"{name}-versions", self.settings.versions) or not VERSION.fullmatch(version):
            raise DeployError(f"{web} is a link to {target}, which this script did not make. If visitors see that folder, "
                              "name it as web_folder; if not, delete the link on the server")
        return version if kind == "link" else "nothing"  # dead: someone deleted the version

    def names_in(self, folder: str) -> set[str]:
        listing = self.run(f"listing {folder}", f"cd {shlex.quote(folder)}\nfind . ! -type d")
        return {line.removeprefix("./") for line in listing.splitlines()}


def describe(label: str, names: Iterable[str]) -> str:
    names = sorted(names)
    return f"  {len(names)} {label}" + (f": {', '.join(names[:8])}{' …' if len(names) > 8 else ''}" if names else "")


def differences(site: Site, server: Server) -> tuple[set[str], set[str], set[str]]:
    """What is new, changed and removed in the site, compared with what is online."""
    web = server.settings.web_folder
    # "<f+++++++ name" is a new file, "<fc.T...." one with other content; one that only differs in its time has no c or s.
    sent = re.findall(r"^[<>]f(\S+) (.*)$", server.send("comparing with the server", site, web, "-n"), re.MULTILINE)
    return ({name for flags, name in sent if flags.startswith("+")},
            {name for flags, name in sent if "c" in flags or "s" in flags},
            server.names_in(web + "/") - site.files.keys())


def show_changes(site: Site, server: Server) -> None:
    web = server.settings.web_folder
    if server.online() == "nothing":
        print(f"Nothing is online at {web} yet; all {len(site.files)} files would be sent.")
        return
    new, changed, removed = differences(site, server)
    print("Compared with what is online:")
    print(describe("new", new))
    print(describe("changed", changed))
    print(describe("removed", removed))


def publish(site: Site, server: Server, now: datetime) -> list[str]:
    """Upload and switch over. Returns the versions to keep, the new one and the one
    before, when older ones may go. Otherwise an empty list: the site was online
    already, or no version was, so nothing says which one is worth going back to."""
    settings = server.settings
    versions, web = settings.versions, settings.web_folder
    online = server.online()
    if VERSION.fullmatch(online) and not any(differences(site, server)):
        print(f"This site is online already, as version {online}. Nothing was uploaded.")
        return []
    incoming = f"{versions}/incoming"
    version = f"{now.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"
    # What an upload that stopped left there is used again, but not the files it shares with
    # the version online: an rsync that writes in place (macOS) would change them there too.
    server.run("making the folder for the new version", f"mkdir -p {shlex.quote(incoming)}\nfind {shlex.quote(incoming)} -type f -links +1 -exec rm -f {{}} +")
    shared = [f"--link-dest={web}/"] if online != "nothing" else []
    sent = server.send("the upload", site, incoming, *shared)
    there = server.names_in(incoming)
    stale = sorted(there - site.files.keys())
    for start in range(0, len(stale), 500):  # left by an upload that stopped
        server.run("tidying the new version", f"cd {shlex.quote(incoming)}\nrm -f -- {shlex.join(stale[start:start + 500])}")
    lacking = sorted(site.files.keys() - there)
    if lacking:
        raise DeployError(f"{len(lacking)} files did not arrive, such as {lacking[0]}")
    changed = site.changed()
    if changed:
        raise DeployError(f"the site changed during the upload ({changed[0]}), so it was not switched over. Wait until the build is done and publish again")
    parent, name = posixpath.split(web)
    quoted = shlex.quote
    try:
        server.run("switching over", f"""
            cd {quoted(parent)}
            find {quoted(incoming)} -type d ! -perm 755 -exec chmod 755 {{}} +
            find {quoted(incoming)} -type f ! -perm 644 -exec chmod 644 {{}} +
            chmod 755 {quoted(versions)}
            mv {quoted(incoming)} {quoted(f"{versions}/{version}")}
            rm -f {quoted(name + ".next")}
            ln -s {quoted(f"{name}-versions/{version}")} {quoted(name + ".next")}
            if [ -d {quoted(name)} ] && [ ! -L {quoted(name)} ]; then mv {quoted(name)} {quoted(name + "-before")}; fi
            if mv --version >/dev/null 2>&1; then mv -fT {quoted(name + ".next")} {quoted(name)}  # GNU
            else mv -fh {quoted(name + ".next")} {quoted(name)}; fi  # BSD, macOS
            [ "$(readlink {quoted(name)})" = {quoted(f"{name}-versions/{version}")} ]""")
    except DeployError as exc:
        raise DeployError(f"{exc}. Whether the new version is online is not known; a run without --publish shows it") from exc
    print(f"Published: {len(site.files)} files, {len(re.findall(r'^[<>]f', sent, re.MULTILINE))} of them sent. Version {version}.")
    if online == "folder":
        print(f"What was in {web} before is now in {web}-before.")
    return [version, online] if VERSION.fullmatch(online) else []


def delete_old_versions(server: Server, keep: Sequence[str]) -> None:
    server.run("deleting old versions", f"""
        cd {shlex.quote(server.settings.versions)}
        for old in *Z; do
          case "$old" in {'|'.join(keep)}) ;; *) rm -rf -- "$old" ;; esac
        done""")


def send_job(server: Server) -> None:
    folder = server.settings.job_folder
    server.run("making the folder for the daily totals", f"mkdir -p {shlex.quote(folder)}")
    server.call("sending visit_totals.py", ["rsync", "-c", "-e", shlex.join(server.ssh), visit_totals.__file__, f"{server.login}:{folder}/"])


def fetch_totals(server: Server, target: Path) -> None:
    """Copy the daily totals here. A day the server no longer has stays, and so does a larger count."""
    folder = f"{server.settings.job_folder}/totals"
    quoted = shlex.quote(folder)
    if not server.run("looking for the daily totals", f"if [ -d {quoted} ]; then ls {quoted}; fi").strip():
        print("There are no daily totals yet. The server counts them once the daily job is set up there (README.md, section 7). "
              f"If it is set up and has run, see {server.settings.job_folder}/totals.log on the server.")
        return
    broken, copied = [], []
    with tempfile.TemporaryDirectory() as copy:
        server.call("fetching the daily totals", ["rsync", "-rc", "-e", shlex.join(server.ssh), f"{server.login}:{folder}/", f"{copy}/"])
        target.mkdir(parents=True, exist_ok=True)
        for path in sorted(Path(copy).glob("*.json")):
            try:
                totals = json.loads(path.read_text(encoding="utf-8"))
                # The date names the file that is written, so it must be the one the file had.
                if totals["date"] != path.stem or not DATE.fullmatch(path.stem) or type(totals["requests"]) is not int:
                    raise ValueError
                visit_totals.store(target, totals)
                copied.append(path.stem)
            except (ValueError, TypeError, KeyError):
                broken.append(path.name)
    if copied:
        # An old date here is how a daily job that stopped is noticed.
        print(f"Daily totals: {len(copied)} days copied, the newest {copied[-1]}, to {target}")
    if broken:
        raise DeployError(f"these totals cannot be read, there or in {target}: {', '.join(broken)}")


@contextmanager
def alone(folder: Path) -> Iterator[None]:
    """No other upload from this computer is at work. The kernel frees the lock when a run dies."""
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DeployError("another upload is at work; wait until it ends") from None
        yield


def main(argv: Sequence[str] | None = None, *, now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(prog="deploy_site.py", description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--publish", action="store_true", help="upload and switch over; without it nothing is changed anywhere")
    parser.add_argument("--output-dir", type=Path, help="the built site (default: .context/site of the main checkout)")
    parser.add_argument("--settings", type=Path, help="the settings file (default: deploy.json of the main checkout)")
    parser.add_argument("--allow-dead-data-links", action="store_true", help="publish although pages link to files in data/, which is never sent")
    args = parser.parse_args(argv)
    checkout = main_checkout()
    folder = (args.output_dir or checkout / ".context" / "site").resolve()
    settings_path = args.settings or checkout / "deploy.json"
    try:
        settings = load_settings(settings_path)
        site = read_site(folder)
        print(f"{folder}: {len(site.files)} files to publish")
        if site.left_out:
            print("Left out, because they are not on the list of public files:")
            print("".join(f"  {name}\n" for name in site.left_out), end="")
        print("Checking the site. Over all sittings this takes about two minutes.", flush=True)
        refusals, notes = problems_of(site, allow_data_links=args.allow_dead_data_links)
        for note in notes:
            print(f"warning: {note}")
        sys.stdout.flush()  # a log gets both streams; keep them in order
        for refusal in refusals:
            print(f"error: {refusal}", file=sys.stderr)
        if args.publish:
            if refusals:
                raise DeployError("nothing was published")
            if settings is None:
                raise DeployError(f"there is no settings file {settings_path} (README.md, section 7)")
            # One place whatever folder is sent: every upload goes into the same folder on the server.
            server, work = Server(settings), checkout / ".context" / "site-deploy"
            with alone(work):
                keep = publish(site, server, now or datetime.now(timezone.utc))
                try:
                    if keep:
                        delete_old_versions(server, keep)
                    send_job(server)
                    fetch_totals(server, work / "totals")
                except DeployError as exc:
                    raise DeployError(f"The site is online, but {exc}") from exc
            return 0
        if settings is None:
            print(f"There is no settings file {settings_path} (README.md, section 7), so the server was not asked.")
        else:
            show_changes(site, Server(settings))
        print("Nothing was changed. " + ("Publishing would be refused, see above." if refusals else "To publish, add --publish."))
        return 2 if refusals else 0
    except (DeployError, OSError) as exc:
        sys.stdout.flush()
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
