#!/usr/bin/env python3
"""Turn the web server's access log into daily totals without visitor data.

    python3 visit_totals.py --logs ~/logs/caddy --totals ~/open-parlament/totals

Runs on the web server once a day, as a single file without the rest of this
repository; ``deploy_site.py`` copies it there and the totals back. A run reads
every log file that is still there and writes one file per day: the views of
each page, the addresses not found, and how much recognisable bots asked for.
It keeps no IP address, browser name, query or referrer.

Running it again changes nothing: a day is always counted from the start, and
its stored total gives way only to one over at least as many requests. So what
is left of a day whose log is partly deleted never replaces the whole day.

Exit codes: 0 the totals are up to date; 1 something could not be read, and the
output says what.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import json
import os
import re
import sys
import urllib.parse
import zlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, NamedTuple, Sequence
from zoneinfo import ZoneInfo

#: A day runs from midnight to midnight where most readers are.
DAY_ZONE = ZoneInfo("Europe/Berlin")

#: The folders of the public site. Only an address in one of them, or of an HTML file
#: beside them, is kept by name; anything else a visitor typed may say something about them.
SITE_FOLDERS = ("abgeordnete", "analysen", "assets", "bills", "feeds", "protocols", "votes")
_NAME = r"[A-Za-z0-9_-][A-Za-z0-9._-]*"
SITE_FILE = re.compile(rf"(?:{'|'.join(SITE_FOLDERS)})/(?:{_NAME}/)*{_NAME}|{_NAME}\.html")
IP_ADDRESS = re.compile(r"\d{1,3}(?:[._-]\d{1,3}){3}")
LONGEST_PATH = 200
#: Addresses not found that a day keeps by name, the most frequent first.
NOT_FOUND_KEPT = 200
#: Programs that say what they are. A browser's name holds none of these words
#: (Cubot makes phones).
BOT = re.compile(
    r"(?<!cu)bot|crawl|spider|slurp|scan|fetch|monitor|preview|archive|feed|http|python|java/|curl|wget|perl|ruby|php|go-|headless|lighthouse"
    r"|facebookexternalhit|whatsapp|gpt|claude|perplexity", re.IGNORECASE)


class Request(NamedTuple):
    """What the totals need of one request, whatever the server's log format."""

    day: str
    method: str
    path: str
    status: int
    agent: str


def read_caddy_line(line: bytes) -> Request:
    """One line of Caddy's access log as Uberspace writes it (read on the server on
    2026-12-20): a JSON object with the time as ``2026-07-11T11:02:18.428+0200`` and
    the browser's name in ``user_agent``, empty where the request had none. Its manual
    ("Web logs") still shows the name in ``request.headers``. A host with another log
    needs a function like this one; nothing else here knows the format."""
    entry = json.loads(line)
    request = entry["request"]
    if not isinstance(entry["status"], int):
        raise TypeError("the status is not a number")
    if not isinstance(entry["user_agent"], str):
        raise TypeError("the browser's name is not text")
    return Request(
        # Not fromisoformat: before Python 3.11 it refuses an offset without a colon.
        day=datetime.strptime(entry["ts"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(DAY_ZONE).date().isoformat(),
        method=request["method"],
        path=urllib.parse.unquote(request["uri"].partition("?")[0]),
        status=entry["status"],
        agent=entry["user_agent"],
    )


def read_logs(folder: Path, problems: list[str]) -> Iterator[Request]:
    """Every request in the access log files of a folder, once. ``problems`` gets
    what could not be read, never a line itself: it describes a visitor."""
    files = sorted((path for path in folder.glob("access*") if path.is_file()), key=lambda path: (path.suffix == ".gz", path.name))
    if not files:
        problems.append(f"there is no access log in {folder}; is it switched on?")
    with contextlib.ExitStack() as stack:
        # All opened before the first is read, so that a rotation in between
        # cannot show one file under two names.
        opened = []
        for path in files:
            try:
                opened.append((path, stack.enter_context(gzip.open(path) if path.suffix == ".gz" else path.open("rb"))))
            except OSError as exc:
                problems.append(f"{path.name} cannot be opened: {exc.strerror}")
        seen: set[bytes] = set()
        for path, log in opened:
            unreadable = 0
            try:
                for number, line in enumerate(log):
                    if number == 0:
                        # A file being packed is there twice. Its first line tells: it holds the
                        # time to the millisecond and how long the answer took.
                        if line in seen:
                            break
                        seen.add(line)
                    if not line.endswith(b"\n"):
                        break  # still being written; the next run reads it
                    try:
                        yield read_caddy_line(line)
                    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError, RecursionError):
                        unreadable += 1
            except (OSError, EOFError, zlib.error) as exc:
                problems.append(f"{path.name} cannot be read to its end: {type(exc).__name__}")
            if unreadable:
                problems.append(f"{unreadable} lines of {path.name} are not in the known format and were left out")


def page_of(path: str) -> str:
    """The file a path names: a folder's address shows its index.html."""
    return path.lstrip("/") + ("index.html" if path.endswith("/") else "")


def names_site_file(page: str) -> bool:
    """Whether a page has the shape of the site's own file names."""
    return len(page) <= LONGEST_PATH and bool(SITE_FILE.fullmatch(page)) and not IP_ADDRESS.search(page)


def is_bot(agent: str) -> bool:
    """Whether the request came from a program that says so. A browser always sends a name."""
    return not agent.strip() or bool(BOT.search(agent))


@dataclass
class Day:
    """The totals of one day."""

    requests: int = 0
    views: Counter[str] = field(default_factory=Counter)
    views_by_bots: int = 0
    not_found: Counter[str] = field(default_factory=Counter)
    not_found_by_bots: Counter[str] = field(default_factory=Counter)
    not_found_elsewhere: int = 0

    def add(self, request: Request) -> None:
        self.requests += 1
        page, bot = page_of(request.path), is_bot(request.agent)
        if request.status == 404:
            if names_site_file(page):
                (self.not_found_by_bots if bot else self.not_found)[page] += 1
            else:
                self.not_found_elsewhere += 1
        elif request.method == "GET" and request.status in (200, 304) and page.endswith(".html") and names_site_file(page):
            if bot:
                self.views_by_bots += 1
            else:
                self.views[page] += 1

    def totals(self, date: str) -> dict[str, Any]:
        elsewhere = self.not_found_elsewhere
        kept = []
        for counter in (self.not_found, self.not_found_by_bots):
            ranked = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
            kept.append(dict(ranked[:NOT_FOUND_KEPT]))
            elsewhere += sum(number for _, number in ranked[NOT_FOUND_KEPT:])
        return {
            "date": date, "requests": self.requests,
            "views": dict(sorted(self.views.items())), "views_by_bots": self.views_by_bots,
            "not_found": kept[0], "not_found_by_bots": kept[1], "not_found_elsewhere": elsewhere,
        }


def store(folder: Path, totals: dict[str, Any]) -> None:
    """Keep the totals of a day, unless the folder has that day with more requests."""
    path = folder / f"{totals['date']}.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8"))["requests"] > totals["requests"]:
        return
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(totals, indent=1) + "\n", encoding="utf-8")
    os.replace(partial, path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="visit_totals.py", description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--logs", type=Path, required=True, help="the folder of the access log")
    parser.add_argument("--totals", type=Path, required=True, help="the folder the totals are kept in, one file per day")
    args = parser.parse_args(argv)
    problems: list[str] = []
    days: dict[str, Day] = {}
    named = False
    for request in read_logs(args.logs, problems):
        named = named or bool(request.agent.strip())
        days.setdefault(request.day, Day()).add(request)
    if days and not named:
        # Every reader would count as a bot, and the total would stand.
        problems.append("no request names its browser, so nothing was counted; does the log still hold user_agent?")
        days = {}
    args.totals.mkdir(parents=True, exist_ok=True)
    for date, day in days.items():
        try:
            store(args.totals, day.totals(date))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            problems.append(f"the totals of {date} were not kept ({date}.json): {exc}")
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    print(f"[visit-totals] {len(days)} days counted, {sum(day.requests for day in days.values())} requests")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
