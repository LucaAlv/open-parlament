#!/usr/bin/env python3
"""Validate DIP plenary protocol extraction.

This is an exploratory script for the open-parlament "Assignment": take one
official Plenarprotokoll XML as the canonical transcript and enrich it with DIP
API metadata for proceedings, activities, people, and linked Drucksachen.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import hashlib
import http.client
import json
import os
import re
import shlex
import socket
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Iterator, Literal, Mapping, NamedTuple

import derive
import publication_state as publication
import reviewed_units
import protocol_cut
import protocol_text
import speech_kinds
import vote_links
from dip_decisions import DipDecision, agreed_on_tie, decisions_on_vote, listed_votes, vote_copies, vote_decisions
from stable_ids import source_index


BASE_URL = "https://search.dip.bundestag.de/api/v1"
ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
GEMINI_GENERATE_URL_TEMPLATE = "https://generativelanguage.googleapis.com/v1beta/{model}:generateContent"
# Re-verify fallback IDs against the official Anthropic and Gemini model lists before changing.
DEFAULT_ANTHROPIC_SUMMARY_MODELS = ("claude-opus-4-8", "claude-sonnet-5")
DEFAULT_GEMINI_SUMMARY_MODELS = ("gemini-3.5-flash",)
BT_BASE_URL = "https://www.bundestag.de"
DEFAULT_ROLL_CALL_LIST_PATH = "/ajax/filterlist/de/parlament/plenum/abstimmung/484422-484422"
ROLL_CALL_LIST_PATH_PREFIX = "/ajax/filterlist/de/parlament/plenum/abstimmung"
DEFAULT_ROLL_CALL_LIST_ID = DEFAULT_ROLL_CALL_LIST_PATH.rsplit("/", 1)[-1]
ROLL_CALL_LIST_ID_ENV = "BT_ROLL_CALL_LIST_ID"
ROLL_CALL_LIST_PARSE_WARNING = (
    "Die Abstimmungs-Listenseite lieferte HTML, aber keine parsebaren Einträge; "
    "vermutlich hat sich das Seitenformat oder die Filterlisten-ID geändert."
)
QUADRANT_ORDER = {"A": 1, "B": 2, "C": 3, "D": 4}
VOTE_KEYS = ("yes", "no", "abstain", "absent")
SUMMARY_CHUNK_MIN = 3
SUMMARY_CHUNK_MAX = 5
SUMMARY_CHUNK_CHARS = 900
SUMMARY_SCHEMA_VERSION = 1
#: A TOP's ``heading_paragraphs``: the heading lines it prints, each with its ``klasse``
#: and its text, tabs kept. A change of the list (which lines, or how their text reads)
#: or of the ``heading`` joined from it bumps this, so every cached report is re-read
#: from its XML (``build_site.stale_causes``, cause "heading"). 1: the ``T_`` <p>
#: children. 2: <top-titel> and the lines that open the first <rede> too; ``heading``
#: read from the deeper classes too. 3: the opening line in class O, and the lines in
#: <sitzungsbeginn> of an item named "Zusatztagesordnungspunkt" (18/89). 4: the lines the
#: chair's call assigns to an item from outside its section (``restore_cut_headings``).
HEADING_PARAGRAPHS_VERSION = 4
#: The rule that judges a vote from what its report holds: outcome and its source,
#: inversion, scope and ``procedure_type`` (``interpret_sitting_votes`` and all it calls,
#: ``dip_decisions`` too). A change that can move one of them bumps this, so an online
#: build judges the votes of the sittings it keeps again (``build_site.stale_causes``,
#: cause "outcome"); a replay judges every vote anyway. 1: DIP's recorded decision
#: comes before a count of Ja and Nein (v0.49.37.0). 2: a recommendation to accept is
#: recorded too (``inverted`` False).
VOTE_OUTCOME_VERSION = 2
SUMMARY_PROMPT_VERSION = "fixed-public-v1"
# Gemini's default models are reasoning models whose internal "thinking" tokens
# count against maxOutputTokens. The short JSON answer needs ~150 tokens, but the
# thinking phase alone can spend 400-600+, so a low cap truncates the response to
# invalid JSON. Keep a generous budget so both thinking and the answer fit.
GEMINI_SUMMARY_MAX_OUTPUT_TOKENS = 2048
ANTHROPIC_SUMMARY_MAX_OUTPUT_TOKENS = 400


class DipError(RuntimeError):
    def __init__(self, message: str, *, source_rejected: bool = False):
        super().__init__(message)
        self.source_rejected = source_rejected


class SourceSlowError(DipError):
    """A source answered slower than the pacing allows, dserver's first sign of a
    block: ``XmlPacer`` raises this for every request after that answer and sends
    none. Like ``DipUnavailable`` it skips each sitting left, so the run ends with
    what it has and its summary."""


class DipShapeError(DipError):
    def __init__(self, message: str, documents: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.documents = documents or []
        self.incomplete_membership = True


class SummaryError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def summary_failure_code(error: Exception) -> str:
    """Reduce provider/parser detail to the schema's safe public vocabulary."""
    message = str(error).lower()
    if str(error) in publication.FAILURE_CODES:
        return str(error)
    if "timeout" in message or "timed out" in message:
        return "provider_timeout"
    if "duplicate" in message:
        return "duplicate_citation"
    if "target" in message or "resolve" in message:
        return "missing_target"
    if "page" in message and "bound" in message:
        return "page_out_of_bounds"
    if "cit" in message or "chunk" in message:
        return "invalid_citations"
    return "invalid_payload"


@dataclass(frozen=True)
class RollCallCandidateFetch:
    candidates: list[dict[str, Any]]
    list_html_seen: bool
    parsed_entry_count: int
    selector_warning: bool
    # How the scan ended: "date_passed" (an entry older than the sitting was
    # seen), "no_entries" (a page held none: changed markup or a maintenance
    # page; the list reaches back before WP 18, so no scan ends it),
    # "budget_exhausted" (all --vote-scan-pages used without either: older votes
    # may still be listed beyond the window), "failed" or "not_scanned". Only the
    # first proves that every candidate of the sitting's date was seen.
    scan_end: str = "not_scanned"
    pages_fetched: int = 0
    pages_from_cache: int = 0
    #: Date of the newest entry on the first page; None when there was none.
    newest_entry_date: str | None = None


@dataclass(frozen=True)
class SittingVotes:
    """What bundestag.de gave of one sitting's namentliche Abstimmungen
    (``fetch_sitting_votes``), as plain data: everything after the fetch (links,
    interpretation, ``vote_acquisition``) works on it without a request. The
    default is a sitting whose votes nobody asked for."""
    #: The list pages the scan was allowed to read; 0 when none was asked for.
    scan_pages: int = 0
    scan: RollCallCandidateFetch = field(default_factory=lambda: RollCallCandidateFetch([], False, 0, False))
    #: Vote id -> the vote with its Fraktionen, members and result.
    details: Mapping[str, dict[str, Any]] = field(default_factory=dict)
    #: (vote id, error) for each listed vote whose pages could not be fetched.
    detail_errors: tuple[tuple[str, DipError], ...] = ()
    #: Why the list itself could not be read, or None.
    list_error: DipError | None = None


def load_local_env(path: Path | None = None) -> None:
    """Load local .env.local variables without overriding exported values."""
    env_path = path or Path(__file__).resolve().parent.parent / ".env.local"
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return

    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        try:
            parts = shlex.split(line, comments=True, posix=True)
        except ValueError:
            continue
        if not parts or "=" not in parts[0]:
            continue
        key, value = parts[0].split("=", 1)
        if key and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) and key not in os.environ:
            os.environ[key] = value


#: Set to a file path to append one line per outbound request attempt (UTC time,
#: source, target, attempt, outcome, seconds), so the moment a source stops
#: answering is known exactly (A3 pilot, Finding 2). The DIP key is never written.
REQUEST_LOG_ENV = "DIP_REQUEST_LOG"
_APIKEY_RE = re.compile(r"apikey=[^&\s]*")


def _read_logged(req: urllib.request.Request, timeout: float, source: str, target: str, attempt: int) -> bytes:
    """urlopen and read the body; with DIP_REQUEST_LOG set, log the attempt
    whatever its outcome."""
    started = time.monotonic()
    outcome = "?"
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read()
            outcome = str(getattr(res, "status", "") or "ok")
        return body
    except urllib.error.HTTPError as exc:
        outcome = f"HTTP {exc.code}"
        raise
    except BaseException as exc:
        outcome = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        log_path = os.environ.get(REQUEST_LOG_ENV)
        if log_path:
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
            fields = [stamp, source, target, f"attempt {attempt + 1}", outcome, f"{time.monotonic() - started:.2f}s"]
            line = _APIKEY_RE.sub("apikey=…", "\t".join(" ".join(f.split()) for f in fields))
            # A log that cannot be written must not turn an answer into a retried failure.
            try:
                with open(log_path, "a", encoding="utf-8") as log:
                    log.write(line + "\n")
            except OSError as exc:
                print(f"warning: {REQUEST_LOG_ENV} {log_path} is not writable: {exc}", file=sys.stderr)


def page_count(page: dict[str, Any]) -> int | None:
    """DIP's ``numFound`` for a cursor-paged list, or None when the page carries no
    usable count."""
    count = page.get("numFound")
    return count if isinstance(count, int) and not isinstance(count, bool) else None


def holds_all(documents: list[dict[str, Any]], count: int | None) -> bool:
    """True once ``documents`` hold ``count`` distinct ids: the next cursor page
    would only confirm the end (half of a sitting's Vorgang requests, 2026-10-23).
    A repeated document across pages does not count twice, and without a count
    or an id the cursor alone ends the list."""
    if count is None or any(not d.get("id") for d in documents):
        return False
    return len({str(d["id"]) for d in documents}) >= count


#: Consecutive DIP requests that may fail (after their retries) before the run
#: stops asking DIP. A blocked DIP times out every attempt at 60 s, and on
#: 2026-10-23 the run kept asking (a3-pilot.md, second attempt).
DIP_FAILURE_LIMIT = 2


class DipUnavailable(DipError):
    """DIP failed DIP_FAILURE_LIMIT requests in a row; this run sends it no more."""


@dataclass
class DipBreaker:
    """One per run, shared by every sitting's ApiClient: counts DIP requests that
    failed in a row (timeouts, resets, 429/5xx, unreadable bodies; a 404 is an
    answer) and, at ``limit``, stops the run's further DIP requests."""

    limit: int = DIP_FAILURE_LIMIT
    consecutive: int = 0
    last_error: str = ""

    def check(self) -> None:
        if self.consecutive >= self.limit:
            raise DipUnavailable(
                f"DIP stopped answering: {self.consecutive} requests in a row failed (last: {self.last_error}); "
                "this run sends it no more requests"
            )

    def failed(self, error: BaseException) -> None:
        self.consecutive += 1
        self.last_error = str(error)

    def answered(self) -> None:
        self.consecutive = 0


@dataclass(frozen=True)
class ApiClient:
    api_key: str
    base_url: str = BASE_URL
    sleep_seconds: float = 0.0
    timeout: int = 60
    retries: int = 2
    retry_delay_seconds: float = 1.5
    breaker: DipBreaker | None = None

    def _retry_delay(self, path: str, exc: BaseException, attempt: int) -> None:
        delay = self.retry_delay_seconds * (attempt + 1)
        print(
            f"warning: DIP API request failed for {path}: {exc}; "
            f"retrying {attempt + 2}/{self.retries + 1} in {delay:g}s.",
            file=sys.stderr,
        )
        time.sleep(delay)

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        params = dict(params or {})
        params["apikey"] = self.api_key
        params.setdefault("format", "json")
        url = f"{self.base_url}{path}?{urllib.parse.urlencode(params, doseq=True)}"
        target = f"{path}?{urllib.parse.urlencode({k: v for k, v in params.items() if k != 'apikey'}, doseq=True)}"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        if self.breaker is not None:
            self.breaker.check()
        for attempt in range(self.retries + 1):
            try:
                data = json.loads(_read_logged(req, self.timeout, "dip", target, attempt).decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                transient = exc.code in {429, 500, 502, 503, 504}
                if transient and attempt < self.retries:
                    self._retry_delay(path, exc, attempt)
                    continue
                if self.breaker is not None and transient:
                    self.breaker.failed(exc)
                elif self.breaker is not None:
                    self.breaker.answered()  # a 404 or 400 is DIP answering
                raise DipError(f"DIP API HTTP {exc.code} for {path}: {body[:500]}") from exc
            except ValueError as exc:
                # A 200 that is not JSON (an HTML bot-challenge page, a cut-off body): retried like a reset.
                if attempt < self.retries:
                    self._retry_delay(path, exc, attempt)
                    continue
                if self.breaker is not None:
                    self.breaker.failed(exc)
                raise DipError(f"DIP API returned an unreadable body for {path}: {exc}") from exc
            except (OSError, http.client.HTTPException) as exc:
                # URLError and timeouts are OSErrors, and so is a connection
                # reset while the body is being read, which urlopen does not
                # wrap: without it one reset ended a two-hour backfill.
                if attempt < self.retries:
                    self._retry_delay(path, exc, attempt)
                    continue
                if self.breaker is not None:
                    self.breaker.failed(exc)
                raise DipError(f"DIP API request failed for {path}: {exc}") from exc
        if self.breaker is not None:
            self.breaker.answered()
        if self.sleep_seconds:
            time.sleep(self.sleep_seconds)
        return data

    def list_all(
        self, path: str, params: dict[str, Any] | None = None, *, page_pause: float = 0.0
    ) -> list[dict[str, Any]]:
        """Every document of a cursor-paged list. ``page_pause`` seconds go before
        each request after the first, for callers that pace their requests."""
        params = dict(params or {})
        documents: list[dict[str, Any]] = []
        previous_cursor = None
        malformed_rows = False
        while True:
            if previous_cursor is not None and page_pause:
                time.sleep(page_pause)
            page = self.get_json(path, params)
            if (
                not isinstance(page, dict)
                or not isinstance(page.get("documents"), list)
            ):
                raise DipShapeError(f"DIP API returned an unexpected body for {path}: {str(page)[:200]}", documents)
            batch = page["documents"]
            malformed_rows |= any(not isinstance(d, dict) for d in batch)
            documents.extend(d for d in batch if isinstance(d, dict))
            cursor = page.get("cursor")
            if not batch or not cursor or cursor == previous_cursor or holds_all(documents, page_count(page)):
                break
            previous_cursor = cursor
            params["cursor"] = cursor
        if malformed_rows:
            raise DipShapeError(f"DIP API returned non-object documents for {path}", documents)
        return documents


ROLL_CALL_OUTAGE_KEY = "__outage__"
#: After a network failure the rest of the build skips fetches of the roll-call
#: list, or of the Namenslisten page, for this long, then tries again (the site
#: may have recovered).
ROLL_CALL_OUTAGE_COOLDOWN_SECONDS = 300
#: A sitting this recent with no candidate, on a list whose newest entry is
#: older than the sitting, may just be ahead of the list, unless its whole
#: Protokoll names no namentliche Abstimmung (``vote_acquisition``).
ROLL_CALL_LIST_LAG_DAYS = 14
#: The roll-call list pages one sitting's scan may read unless told otherwise.
DEFAULT_VOTE_SCAN_PAGES = 30
PAGE_FETCH_RETRIES = 2
PAGE_FETCH_RETRY_DELAY_SECONDS = 1.5


def _fetch_page(url: str, accept: str, kind: str) -> str:
    """GET a page, retrying a transient network error like ApiClient does.

    Roll-call pages go through here on every update now that votes are on by
    default; without a retry one connection reset downgraded a whole sitting's
    votes to partial.
    """
    req = urllib.request.Request(url, headers={"Accept": accept})
    parts = urllib.parse.urlsplit(url)
    target = parts.path + (f"?{parts.query}" if parts.query else "")
    for attempt in range(PAGE_FETCH_RETRIES + 1):
        try:
            return _read_logged(req, 60, parts.netloc, target, attempt).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DipError(f"Failed to fetch {kind} {url}: {exc}") from exc
        except urllib.error.HTTPError as exc:
            if exc.fp is not None:
                exc.close()
            # A 404 or 403 will not change on a retry; a busy or failing server might.
            if exc.code in {429, 500, 502, 503, 504} and attempt < PAGE_FETCH_RETRIES:
                time.sleep(PAGE_FETCH_RETRY_DELAY_SECONDS * (attempt + 1))
                continue
            failure = DipError(f"Failed to fetch {kind} {url}: {exc}")
            failure.transient = exc.code in {429, 500, 502, 503, 504}  # type: ignore[attr-defined]
            raise failure from exc
        except (OSError, http.client.HTTPException) as exc:
            if attempt < PAGE_FETCH_RETRIES:
                delay = PAGE_FETCH_RETRY_DELAY_SECONDS * (attempt + 1)
                print(
                    f"warning: {kind} request failed for {url}: {exc}; retrying {attempt + 2}/{PAGE_FETCH_RETRIES + 1} in {delay:g}s.",
                    file=sys.stderr,
                )
                time.sleep(delay)
                continue
            failure = DipError(f"Failed to fetch {kind} {url}: {exc}")
            failure.transient = True  # type: ignore[attr-defined]
            raise failure from exc
    raise AssertionError("unreachable")


#: Vorgang ids per ``/vorgang?f.id=`` request. DIP answered 400 ids in one call
#: (measured 2026-10-04, paginated by list_all in pages of 100); 100 keeps one
#: request to one page.
VORGANG_BATCH = 100


def _vorgang_stand(document: dict[str, Any], asked_on: date) -> dict[str, Any]:
    """Where the Vorgang stands, who brought it in, and a Gesetz's Verkündung and
    Inkrafttreten, with the day DIP gave them. One block, because a refetch replaces it
    whole: merged field by field, a value DIP withdrew would stay. An empty answer
    leaves only the day, so it is not asked for again at every build."""

    def text(name: str) -> str | None:
        value = document.get(name)
        return (value.strip() or None) if isinstance(value, str) else None

    def listed(name: str, kind: type) -> list[Any]:
        value = document.get(name)
        return [entry for entry in value if isinstance(entry, kind)] if isinstance(value, list) else []

    wahlperiode = document.get("wahlperiode")
    return {
        "abgerufen": asked_on.isoformat(),
        "beratungsstand": text("beratungsstand"),
        "initiative": listed("initiative", str),
        "datum": text("datum"),
        "wahlperiode": wahlperiode if type(wahlperiode) is int else None,
        "verkuendung": listed("verkuendung", dict),
        "inkrafttreten": listed("inkrafttreten", dict),
    }


def vorgang_cache_record(document: dict[str, Any], *, asked_on: date | None = None) -> dict[str, Any]:
    """What the Vorgang cache keeps of a DIP ``/vorgang`` record, asked for on
    ``asked_on`` (default: today, UTC). ``abstract`` and ``titel`` are not used by the
    Politikfelder; a vote's "Worum es geht" reads them, and the store the ``stand``.
    A Sachgebiet that is not a list of labels raises DipError."""
    sachgebiet = document.get("sachgebiet")
    if sachgebiet is None:
        sachgebiet = []
    if not isinstance(sachgebiet, list) or not all(isinstance(label, str) for label in sachgebiet):
        # A string would be cached as single letters, and stay: refuse it like a failed call.
        raise DipShapeError(f"DIP Vorgang {document.get('id')} has an unexpected sachgebiet: {str(sachgebiet)[:100]}")
    deskriptor = document.get("deskriptor") or []
    descriptors = [
        str(d.get("name"))
        for d in (deskriptor if isinstance(deskriptor, list) else [])
        if isinstance(d, dict) and d.get("typ") == "Sachbegriffe" and d.get("name")
    ]
    return {
        "sachgebiet": list(sachgebiet),
        "deskriptor_sachbegriffe": descriptors,
        "titel": document.get("titel"),
        "abstract": document.get("abstract"),
        "vorgangstyp": document.get("vorgangstyp"),
        "aktualisiert": document.get("aktualisiert"),
        "stand": _vorgang_stand(document, asked_on or datetime.now(timezone.utc).date()),
    }


def vorgang_id(document: dict[str, Any]) -> str:
    value = document.get("id")
    if type(value) not in (str, int) or not str(value).strip():
        raise DipShapeError(f"DIP Vorgang has an unusable id: {value!r}")
    return str(value).strip()


def fetch_vorgaenge(
    client: ApiClient, ids: list[str], *, page_pause: float = 0.0,
    on_shape_error: Callable[[DipShapeError], None] | None = None,
) -> dict[str, dict[str, Any]]:
    """Cache records of the Vorgänge ``ids``, batched. An id DIP does not return
    gets an empty record only when response membership is complete. Malformed
    records are warned about and left retryable; outages raise DipError."""
    def warn(exc: DipShapeError) -> None:
        print(f"warning: Vorgang validation: {exc}", file=sys.stderr)
        if on_shape_error is not None:
            on_shape_error(exc)

    records: dict[str, dict[str, Any]] = {}
    for start in range(0, len(ids), VORGANG_BATCH):
        batch = [str(i) for i in ids[start : start + VORGANG_BATCH]]
        complete = True
        try:
            documents = client.list_all("/vorgang", {"f.id": batch}, page_pause=page_pause)
        except DipShapeError as exc:
            warn(exc)
            documents = exc.documents
            complete = False
        found: set[str] = set()
        for document in documents:
            try:
                record_id = vorgang_id(document)
            except DipShapeError as exc:
                warn(exc)
                complete = False
                continue
            if record_id not in batch:
                continue
            found.add(record_id)
            try:
                records[record_id] = vorgang_cache_record(document)
            except DipShapeError as exc:
                warn(exc)
        if complete:
            for record_id in set(batch) - found:
                records[record_id] = vorgang_cache_record({})
    return records


#: The highest number a Drucksache can share with another document DIP would also
#: match: a sitting (at most 282 in a Wahlperiode so far), or the two-digit year of a
#: Bundesrat Drucksache (its 19/20 is number 19 of 2020). 400 leaves room.
SHARED_NUMBER_MAX = 400


def resolve_dokumentnummer(client: ApiClient, number: str, *, page_pause: float = 0.0) -> list[dict[str, Any]]:
    """The Vorgänge a Bundestag Drucksache number belongs to, as raw DIP records.
    One lookup per number (a list_all): a repeated ``f.dokumentnummer`` returns one
    deduplicated union, so a batch cannot say which number belongs to which Vorgang.

    A number up to SHARED_NUMBER_MAX is looked up through its positions, one more
    request. ``/vorgang`` matches the Plenarprotokoll of that number too, and
    ``f.dokumentart`` does not help there: it asks for any Drucksache of the Vorgang,
    not for one with this number (18/180: 71 Vorgänge with it, 72 without, 2 right;
    2026-12-24). A position has one document, so there both filters mean the same one."""
    tail = number.rpartition("/")[2]
    # By length first: int() refuses more than 4,300 digits.
    if tail.isdecimal() and (len(tail) > 9 or int(tail) > SHARED_NUMBER_MAX):
        return client.list_all("/vorgang", {"f.dokumentnummer": number}, page_pause=page_pause)
    try:
        positions = client.list_all(
            "/vorgangsposition", {"f.dokumentnummer": number, "f.dokumentart": "Drucksache"}, page_pause=page_pause
        )
    except DipShapeError as exc:
        # Its documents are positions, which the caller would cache as Vorgänge.
        raise DipShapeError(str(exc)) from exc
    for position in positions:
        if not isinstance(position.get("fundstelle") or {}, dict):
            raise DipShapeError(f"DIP position {position.get('id')} of Drucksache {number} has an unexpected fundstelle: "
                                f"{str(position['fundstelle'])[:100]}")
    ids = list(dict.fromkeys(
        vorgang_id({"id": position.get("vorgang_id")}) for position in positions
        if (position.get("fundstelle") or {}).get("herausgeber") in (None, "BT")
    ))
    if not ids:
        return []
    if page_pause:
        time.sleep(page_pause)
    documents = client.list_all("/vorgang", {"f.id": ids}, page_pause=page_pause)
    missing = set(ids) - {str(document.get("id")).strip() for document in documents}
    if missing:
        raise DipShapeError(f"DIP did not return Vorgang {', '.join(sorted(missing))} of Drucksache {number}", documents)
    return documents


#: Drucksache numbers per ``/drucksache?f.dokumentnummer=`` request. Each record
#: names its own number, so, unlike ``/vorgang``, a batch can be split by number.
DRUCKSACHE_BATCH = 50
#: Drucksache ids per ``/drucksache-text`` request: a text can run to 60,000
#: characters, so a batch stays one modest page.
DRUCKSACHE_TEXT_BATCH = 10


def fetch_drucksache_metadata(
    client: ApiClient, numbers: list[str], *, page_pause: float = 0.0
) -> dict[str, list[dict[str, Any]]]:
    """The raw DIP ``/drucksache`` records of each number, Bundestag ones only.
    A number DIP returned nothing for maps to [] when its batch was complete; a
    batch DIP answered with a malformed page records only the numbers it did
    return, so the rest stay cache misses."""
    result: dict[str, list[dict[str, Any]]] = {}
    for start in range(0, len(numbers), DRUCKSACHE_BATCH):
        batch = [str(n) for n in numbers[start : start + DRUCKSACHE_BATCH]]
        complete = True
        try:
            documents = client.list_all("/drucksache", {"f.dokumentnummer": batch}, page_pause=page_pause)
        except DipShapeError as exc:
            print(f"warning: Drucksache validation: {exc}", file=sys.stderr)
            documents, complete = exc.documents, False
        found: dict[str, list[dict[str, Any]]] = {}
        for document in documents:
            number = derive.canonical_document_number(document.get("dokumentnummer"))
            if number in batch and document.get("herausgeber") in (None, "BT"):
                found.setdefault(number, []).append(document)
        result.update(found)
        if complete:
            for number in batch:
                result.setdefault(number, [])
    return result


def fetch_drucksache_texts(client: ApiClient, ids: list[str], *, page_pause: float = 0.0) -> dict[str, str]:
    """The full DIP text of each Drucksache id. An id DIP has no text for yet is
    left out (asked again by the next online build); a ``text`` that is not a
    string is refused like a failed call."""
    texts: dict[str, str] = {}
    for start in range(0, len(ids), DRUCKSACHE_TEXT_BATCH):
        batch = [str(i) for i in ids[start : start + DRUCKSACHE_TEXT_BATCH]]
        if start:
            time.sleep(page_pause)
        try:
            documents = client.list_all("/drucksache-text", {"f.id": batch}, page_pause=page_pause)
        except DipShapeError as exc:
            print(f"warning: Drucksache text validation: {exc}", file=sys.stderr)
            documents = exc.documents
        for document in documents:
            record_id = str(document.get("id") or "").strip()
            text = document.get("text")
            if record_id not in batch:
                continue
            if text is not None and not isinstance(text, str):
                print(f"warning: DIP Drucksache {record_id} has an unexpected text: {str(text)[:100]}", file=sys.stderr)
                continue
            texts[record_id] = text or ""
    return texts


def fetch_text(url: str) -> str:
    return _fetch_page(url, "application/xml,text/xml,*/*", "XML")


@dataclass
class XmlPacer:
    """Paces Plenarprotokoll XML requests to dserver.bundestag.de across one run
    (decision 9, docs/plans/a3-rule5-wp18-19-round2.md). dserver grants a request
    budget per window, not a rate (docs/plans/a3-pilot.md, Finding 2): about 50
    XML at 2 s spacing, then a 60-minute pause, and the first answer over 10 s
    is the last: it is delivered, and every later request raises
    ``SourceSlowError`` without being sent."""

    spacing: float = 2.0
    window_size: int = 50
    window_pause: float = 3600.0
    slow_stop: float = 10.0
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    sleep: Callable[[float], None] = field(default=time.sleep, repr=False)
    in_window: int = 0
    last: float | None = None
    #: What stopped the run's requests; empty while they go out.
    slow: str = ""

    def fetch(self, url: str) -> str:
        if self.slow:
            raise SourceSlowError(f"not requested: {self.slow}")
        if self.in_window >= self.window_size:
            print(f"[xml] {self.in_window} XML in this window; pausing {self.window_pause / 60:g} minutes.",
                  file=sys.stderr, flush=True)
            self.sleep(self.window_pause)
            self.in_window, self.last = 0, None
        elif self.last is not None:
            wait = self.spacing - (self.clock() - self.last)
            if wait > 0:
                self.sleep(wait)
        started = self.clock()
        try:
            return fetch_text(url)
        finally:
            self.last = self.clock()
            self.in_window += 1
            took = self.last - started
            if took > self.slow_stop:
                # Not raised here: that would discard the body or hide the error in flight.
                self.slow = (f"{url} took {took:.1f} s (over {self.slow_stop:g} s), so this run asks dserver for no more "
                             "XML before it blocks; resume after a pause")


def fetch_html(url: str) -> str:
    return _fetch_page(url, "text/html,*/*", "HTML")


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    api_name: str = "LLM API",
    timeout: float = 60,
) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SummaryError(f"{api_name} HTTP {exc.code}: {body[:500]}") from exc
    except urllib.error.URLError as exc:
        raise SummaryError(f"{api_name} request failed: {exc}") from exc


def clean_text(value: str | None) -> str:
    return "" if not value else protocol_text.collapse_whitespace(value)


def strip_tags(value: str | None) -> str:
    if not value:
        return ""
    return clean_text(unescape(re.sub(r"<[^>]+>", " ", value)))


def iso_date(value: str | None) -> str | None:
    if not value:
        return None
    value = clean_text(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return value
    match = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", value)
    if match:
        day, month, year = match.groups()
        return f"{year}-{month}-{day}"
    return None


def elem_text(elem: ET.Element | None) -> str:
    return protocol_text.printed_text(elem)


#: Where a heading is printed: the first group that yields a line wins, in printed order. The second holds
#: the line of a Zusatzpunkt, which is all that some sittings print of a Befragung or Fragestunde (20/143,
#: 20/159), and the deeper-level classes of Wahlperiode 18: 18/63, 18/88 and 18/103 print a TOP's own heading
#: in those and only its Zusatzpunkt as T_ZP_NaS. <top-titel> stands only in 18/1 and 18/2.
HEADING_CLASSES = (
    frozenset({"T_NaS", "T_fett", "T_ohne_NaS", "top-titel"}),
    frozenset({"T_ZP_NaS", "T_NaS_NaS", "T_ohne_NaS_NaS", "T_ZP_NaS_NaS", "T_E_fett",
               "T_NaS_NaS_Strich", "T_ohne_NaS_NaS_Strich"}),
)
_DRUCKSACHE_LINE = re.compile(r"\W*Drucksachen?\b")
_WAHL_LINE = re.compile(r"\s*Wahl\b")
#: How a heading in class O opens (``_heading_in_spoken_class``).
_HEADING_OPENER = re.compile(r"(?:(?:Erste|Zweite|Dritte|Zweite und dritte) )?Beratung\b|Vereinbarte Debatte\b")


def _printed_lines(elements: Iterable[ET.Element]) -> list[dict[str, str]]:
    """The ``T_`` <p>, <top-titel> and heading lines of class O (``_heading_in_spoken_class``) among the
    elements that hold text, each with its ``klasse`` ("top-titel" for the second) and its text. Tabs stay;
    other whitespace collapses."""
    lines = []
    elements = list(elements)
    for index, element in enumerate(elements):
        klass = element.get("klasse", "") if element.tag == "p" else element.tag
        if not (klass == "top-titel" or element.tag == "p" and klass.startswith("T_")
                or _heading_in_spoken_class(elements, index)):
            continue
        printed = "".join(protocol_text.printed_parts(element))
        text = "\t".join(protocol_text.collapse_whitespace(part) for part in printed.split("\t")).rstrip()
        if text:
            lines.append({"klasse": klass, "text": text})
    return lines


def _heading_in_spoken_class(elements: list[ET.Element], index: int) -> bool:
    """Whether the element is a <p> of class O, a class of the spoken text, that opens a heading: with "Beratung",
    a reading or "Vereinbarte Debatte", and directly before a ``T_`` <p>. All 21 such lines of the 813 files on
    2026-12-24 are headings (18/130 TOP 19, 19/46 Zusatzpunkt 2, 19/25 Zusatzpunkt 1)."""
    element = elements[index]
    if element.tag != "p" or element.get("klasse") != "O" or not _HEADING_OPENER.match(elem_text(element)):
        return False
    following = next((e for e in elements[index + 1:] if e.tag != "a"), None)  # <a> marks a page
    return following is not None and following.tag == "p" and (following.get("klasse") or "").startswith("T_")


def _opening_lines(top: ET.Element) -> list[dict[str, str]]:
    """The heading lines the source files inside the TOP's first <rede> (19/1, 19/9, 19/19): only where that
    <rede> is the TOP's first child, and only directly after its speaker marker, before any spoken word, or
    directly after the chair's call (class T) that names this TOP's own top-id."""
    rede = top[0] if len(top) else None
    if rede is None or rede.tag != "rede" or not len(rede) or rede[0].get("klasse") != protocol_text.KLASSE_REDNER:
        return []
    own = clean_text(top.get("top-id"))
    # Not a longer number: "Tagesordnungspunkt 1" is not called by "… 10", "… 1.2" or "… 1 a", nor "… I" by "… III".
    call = re.compile(re.escape(own) + r"(?!\w|[ .]\d| [a-z]\b)") if own else None
    children = list(rede)
    starts = [1] + [n + 1 for n, child in enumerate(children)
                    if call and child.tag == "p" and child.get("klasse") == "T" and call.search(elem_text(child))]
    for start in starts:
        run = []
        for child in children[start:]:
            if child.tag != "p" or not (child.get("klasse") or "").startswith("T_"):
                break
            run.append(child)
        lines = _printed_lines(run)
        if heading_lines(lines):
            return lines
    return []


def heading_paragraphs(top: ET.Element) -> list[dict[str, str]]:
    """The heading paragraphs of a TOP (those of its children that ``_printed_lines`` reads), in printed
    order, those after a Rede included. Where they give no heading, the lines that open the TOP's first <rede>
    (``_opening_lines``) stand before them. Tabs stay, as they show the nesting and part a marker ("a)", "–")
    from its text."""
    lines = _printed_lines(top)
    return lines if heading_lines(lines) else _opening_lines(top) + lines


def heading_lines(paragraphs: list[dict[str, str]]) -> list[dict[str, str]]:
    """Those of a TOP's ``heading_paragraphs`` that make its ``heading``: the first group of ``HEADING_CLASSES``
    that yields a line, with the opening lines of class O (``_heading_in_spoken_class``) in their printed place."""
    own, deeper = ([p for p in paragraphs if p["klasse"] in classes] for classes in HEADING_CLASSES)
    # 18/115 prints "Drucksache 18/5219" as T_E_fett; 18/159 prints the heading of a Wahl as T_Drs.
    chosen = (own or [p for p in deeper if not _DRUCKSACHE_LINE.match(p["text"])]
              or [p for p in paragraphs if p["klasse"] == "T_Drs" and _WAHL_LINE.match(p["text"])])
    return [p for p in paragraphs if p["klasse"] == "O" or any(p is line for line in chosen)]


def joined_heading(paragraphs: list[dict[str, str]]) -> str:
    """The one-line ``heading`` of a TOP's ``heading_paragraphs``."""
    return clean_text(" ".join(p["text"] for p in heading_lines(paragraphs)))


def child_text(elem: ET.Element, path: str) -> str:
    return elem_text(elem.find(path))


def page_sort_key(page: dict[str, Any]) -> tuple[int, int]:
    return (int(page.get("page") or 0), QUADRANT_ORDER.get(str(page.get("quadrant") or ""), 0))


def page_number(value: str | int | None) -> int | None:
    if value is None:
        return None
    match = re.search(r"\d+", str(value))
    return int(match.group(0)) if match else None


def is_bundestag_document_url(href: str | None) -> bool:
    """True when an anchor points at an official Bundestag document host.

    Speeches quote external URLs verbatim (news sites, NGOs), and a percent-encoded
    or dated path such as ``.../%D9%88/739016/`` or ``/2024/12/06/`` looks like a
    Drucksache number to the regex below. Only Bundestag-hosted links can be
    Drucksachen, and only those pass the publication allowlist later.
    """
    return bool(href) and derive.is_bundestag_xml_url(href)


def extract_drucksachen(elem: ET.Element) -> list[dict[str, str | None]]:
    docs: list[dict[str, str | None]] = []
    seen: set[tuple[str, str | None]] = set()
    for anchor in elem.iter("a"):
        href = anchor.attrib.get("href")
        if href and not is_bundestag_document_url(href):
            continue
        text = elem_text(anchor)
        candidates = re.findall(r"\b\d{1,2}/\d{1,6}\b", text)
        for number in candidates:
            key = (number, href)
            if key not in seen:
                docs.append({"dokumentnummer": number, "url": href})
                seen.add(key)
    return docs


#: A heading line that lists a TOP's Drucksachen: "Drucksache 18/1234", "Drucksachen 18/1, 18/2", "zu Drucksache18/3",
#: and "Drucksach e 19/2509" (19/37).
_PRINTED_LINE_RE = re.compile(r"^\W*(?:zu )?Drucksach ?en? ?[0-9]")
#: A number in such a line, also with a space at the slash ("18/ 1234"). "447/26" (Bundesrat) and "861/2007" are none.
#: A garbled "19/19/26544" is read whole, so that it is not taken for 19/19. ``part``: the TOP cites only an item of
#: the paper ("18/11472 Nr. 1.3", "20/3632 A.6", "19/10033 Buchstabe a").
_PRINTED_NUMBER_RE = re.compile(r"(?<![0-9/])(?P<number>[0-9]{1,2} ?/ ?[0-9]{1,6}(?:/[0-9]+)?)(?![0-9/])"
                                r"(?P<part>(?: ?\(neu\))? ?(?:Nrn?\b|[A-Z]\. ?[0-9]|Buchstabe))?")
#: Numbers a sitting misprints, checked against DIP: (sitting, as read) -> the Drucksache meant (docs/source-errors.md, E19).
PRINTED_MISPRINTS = {
    ("18/37", "18/148"): "18/1489",
    ("18/146", "8/6940"): "18/6940",
    ("19/46", "19/242"): "19/2425",
    ("19/166", "19/20017"): "19/20107",
    ("19/210", "19/19/26544"): "19/26544",
    ("19/230", "19/2881"): "19/28812",  # printed "19/2881 2"
    ("20/208", "22/13168"): "20/13168",
}


def top_drucksachen(top: ET.Element, sitting: str) -> list[dict[str, Any]]:
    """The Drucksachen the protocol prints under a TOP, in its order: the linked
    ones (``extract_drucksachen``) and those its own heading lines print as plain
    text, with no URL. A heading line is a ``T…`` paragraph directly under the
    TOP that starts with "Drucksache" and a number; one inside a Rede is not
    read, since most of those announce another TOP. A number already held, in
    any spelling, is not repeated, and a link anywhere under the TOP wins over the
    same number in print. A listed misprint (``PRINTED_MISPRINTS``) gives the
    number meant, without the link: 20/208 links its misprint to a file of the
    wrong number. An entry has ``in_part: True`` when every heading line that
    prints its number cites only an item of the paper: the paper then also holds
    business of other TOPs (``politikfelder.tags_for_agenda_item`` reads it)."""
    canonical = derive.canonical_document_number

    def linked_in(element: ET.Element) -> list[dict[str, str | None]]:
        return [
            {"dokumentnummer": PRINTED_MISPRINTS[(sitting, doc["dokumentnummer"])], "url": None}
            if (sitting, doc["dokumentnummer"]) in PRINTED_MISPRINTS else doc
            for doc in extract_drucksachen(element)
        ]

    linked = {canonical(doc["dokumentnummer"]) for doc in linked_in(top)}
    docs: list[dict[str, Any]] = []
    cited_whole: set[str] = set()
    cited_in_part: set[str] = set()
    for child in top:
        found = linked_in(child)
        text = elem_text(child) if child.tag == "p" and (child.attrib.get("klasse") or "").startswith("T") else ""
        if _PRINTED_LINE_RE.match(text):
            numbers = []
            for match in _PRINTED_NUMBER_RE.finditer(text):
                number = match["number"].replace(" ", "")
                number = PRINTED_MISPRINTS.get((sitting, number), number)
                if number.count("/") == 1:
                    numbers.append(number)
                    (cited_in_part if match["part"] else cited_whole).add(canonical(number))
            found += [{"dokumentnummer": number, "url": None} for number in numbers if canonical(number) not in linked]
            places = [canonical(number) for number in numbers]
            found.sort(key=lambda doc: places.index(canonical(doc["dokumentnummer"]))
                       if canonical(doc["dokumentnummer"]) in places else len(places))
        for doc in found:
            # A linked number keeps each address it has; a plain one is held once.
            if not any(doc == held or not doc["url"] and canonical(doc["dokumentnummer"]) == canonical(held["dokumentnummer"])
                       for held in docs):
                docs.append(doc)
    for doc in docs:
        if canonical(doc["dokumentnummer"]) in cited_in_part - cited_whole:
            doc["in_part"] = True
    return docs


def called_drucksachen(top: ET.Element, *, heading: str, speech_count: int) -> list[str]:
    """The Drucksache numbers the chair names in a TOP section with no heading and
    no Rede, where the chair calls a vote debated jointly elsewhere (18/237
    Zusatzpunkt 10: "Abstimmung über den Antrag … auf Drucksache 18/12639"):
    every paragraph that is not a ``T…`` heading paragraph, read with
    ``vote_links.chair_numbers``. Empty for every other section. Step 2 of the
    vote-link rule reads it; it is not a printed Drucksache of the TOP."""
    if heading or speech_count:
        return []
    numbers: list[str] = []
    for paragraph in top.findall("p"):
        if (paragraph.attrib.get("klasse") or "").startswith("T"):
            continue
        numbers += [number for number in vote_links.chair_numbers(elem_text(paragraph)) if number not in numbers]
    return numbers


_REDNER_LABEL_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<fraktion>[^()]+)\)\s*:?$")


def parse_redner(redner: ET.Element | None) -> dict[str, Any] | None:
    if redner is None:
        return None
    name = redner.find("name")
    if name is None:
        return {"xml_redner_id": redner.attrib.get("id"), "display_name": elem_text(redner)}
    # A speaker printed as <name> whom the Bundestag gave no Redner-ID is bound
    # by a DIP Personenkennung (mark_name_speakers, "dip:<n>").
    dip_person = (redner.attrib.get("id") or "").partition("dip:")[2] or None

    title = child_text(name, "titel")
    first = child_text(name, "vorname")
    last = child_text(name, "nachname")
    fraction = child_text(name, "fraktion") or None
    role_long, role_short = speech_kinds.effective_role(redner)
    parts = [part for part in (title, first, last) if part]
    display_name = clean_text(" ".join(parts)) or elem_text(redner)
    if fraction and derive.zusammenschluss(fraction) is None:
        # Two people folded into one element ("SPDCDU/CSU", first name
        # "Dirk-UlrichAlexander"): no field of it can be trusted, but the label
        # the protocol prints after the element ("Alexander Föhr (CDU/CSU):")
        # names the person. Its name and Fraktion replace the garbled ones.
        label = _REDNER_LABEL_RE.match(clean_text(redner.tail))
        if label:
            display_name, first, last = clean_text(label.group("name")), None, None
            fraction = clean_text(label.group("fraktion"))
    try:
        fraction = derive.printed_fraktion(fraction, role_long or role_short)
    except derive.UnknownFraktionError as exc:
        raise derive.UnknownFraktionError(f"{exc} at redner {redner.attrib.get('id')}") from None
    speaker = {
        "xml_redner_id": None if dip_person else redner.attrib.get("id"),
        "display_name": display_name,
        "first_name": first or None,
        "last_name": last or None,
        "fraktion": fraction,
        "role": role_long,
        "role_short": role_short,
    }
    if dip_person:
        speaker["dip_person_id"] = dip_person
    return speaker


def parse_toc(root: ET.Element) -> list[dict[str, Any]]:
    """Every Inhaltsverzeichnis block in source order. A title can repeat (18/44
    prints "Tagesordnungspunkt II: (Fortsetzung)" twice, the first block listing
    13 Reden and the second none), so blocks are never keyed by title."""
    toc: list[dict[str, Any]] = []
    for block in root.findall("./vorspann/inhaltsverzeichnis/ivz-block"):
        title = elem_text(block.find("ivz-block-titel"))
        pages: list[dict[str, Any]] = []
        rid_pages: dict[str, dict[str, Any]] = {}
        for xref in block.findall(".//xref"):
            rid = xref.attrib.get("rid")
            page = page_number(xref.attrib.get("pnr") or child_text(xref, ".//seite"))
            quadrant = xref.attrib.get("div") or child_text(xref, ".//seitenbereich") or None
            if page is None:
                continue
            page_ref = {"page": page, "quadrant": quadrant}
            pages.append(page_ref)
            if rid:
                rid_pages[rid] = page_ref
        toc.append({
            "title": title,
            "drucksachen": extract_drucksachen(block),
            "pages": sorted(pages, key=page_sort_key),
            "rid_pages": rid_pages,
        })
    return toc


#: The page and quadrant a page anchor of the Inhaltsverzeichnis prints: "2043 A", and
#: "BMWi . . . 2697 C" where the role before it ran into the anchor (18/33).
LISTED_PLACE_RE = re.compile(r"(?<!\d)(\d{1,5}) ([A-D])$")
#: A speaker alone, as the Inhaltsverzeichnis prints one: "Volker Beck (Köln) (SPD)", with
#: the Fraktion last, or "Manuela Schwesig, Bundesministerin BMFSFJ", with the role.
LISTED_SPEAKER_RE = re.compile(r"(?P<name>[^(),]+?)(?: \([^()]+\))?(?: \((?P<fraktion>[^()]+)\)|, (?P<role>.+))")


class ListedSpeaker(NamedTuple):
    """An Inhaltsverzeichnis entry that names no ``<rede>`` of the file."""
    redner_id: str | None
    name: str
    fraktion: str | None
    role: str | None
    page: dict[str, Any] | None


def listed_text(entry: ET.Element) -> tuple[ET.Element | None, str]:
    """The ``<redner>`` of an ``<ivz-eintrag>`` and the words printed beside it."""
    content = entry.find("ivz-eintrag-inhalt")
    if content is None:
        return None, ""
    redner = content.find("redner")
    return redner, clean_text((content.text or "") + "".join(
        ("" if child is redner else elem_text(child)) + (child.tail or "") for child in content))


#: Words of a printed name that are no name of their own.
NAME_PARTICLES = frozenset({"von", "van", "der", "den", "vom", "zum", "zur", "und", "graf", "freiherr"})


def shares_a_name(one: str, other: str) -> bool:
    """Whether two printed names have a word in common, read without diacritics and
    spaces ("AydanÖzoguz", "Aydan Özoğuz"); True where either prints none, which
    proves nothing."""
    def words(name: str) -> list[str]:
        plain = unicodedata.normalize("NFKD", re.sub(r"\([^()]*\)?", " ", name).split(",")[0].casefold())
        return re.findall(r"[^\W\d_]+", "".join(char for char in plain if not unicodedata.combining(char)))

    pair = [words(one), words(other)]
    names = [[word for word in found if len(word) > 2 and word not in NAME_PARTICLES] for found in pair]
    return not all(names) or any(word in "".join(pair[1 - side]) for side in (0, 1) for word in names[side])


def tagged_name(redner: ET.Element | None) -> str:
    """The first and last name inside a ``<redner>``."""
    name = redner.find("name") if redner is not None else None
    return f"{child_text(name, 'vorname')} {child_text(name, 'nachname')}" if name is not None else ""


def listed_speaker(entry: ET.Element) -> ListedSpeaker | None:
    """The speaker an ``<ivz-eintrag>`` prints, with the page, or None where it prints
    anything else than one speaker: a Drucksache, an Erklärung, several names, or one
    person's name beside another's ``<redner>`` (21/6, 21/30)."""
    redner, printed = listed_text(entry)
    match = LISTED_SPEAKER_RE.fullmatch(printed)
    if match is None or not shares_a_name(printed, tagged_name(redner)):
        return None
    places = [LISTED_PLACE_RE.search(clean_text("".join(anchor.itertext())))
              for anchor in entry.iter("a") if protocol_text.is_page_anchor(anchor)]
    place = places[0] if len(places) == 1 else None
    return ListedSpeaker(redner_key(redner), match["name"], match["fraktion"], match["role"],
                         {"page": int(place[1]), "quadrant": place[2]} if place else None)


def is_listed_speaker(listed: ListedSpeaker, speaker: dict[str, Any]) -> bool:
    """Whether an entry names this speaker: by the Redner-ID where the entry has one,
    else by the full name and the Fraktion, or the first word of the role, which the
    Inhaltsverzeichnis prints short ("Bundesministerin BMFSFJ")."""
    if listed.redner_id is not None:
        return listed.redner_id == derive.first_redner_id(speaker.get("xml_redner_id"))
    if listed.name != speaker["display_name"]:
        return False
    if listed.fraktion is not None:
        group = derive.zusammenschluss(listed.fraktion)
        return group is not None and group == derive.zusammenschluss(speaker.get("fraktion"))
    return (listed.role or "").split()[:1] == (speaker.get("role") or "").split()[:1]


def names_somebody_else(entry: ET.Element, redner: ET.Element | None) -> bool:
    """Whether an entry names another person than the speaker of this ``<redner>``:
    another name altogether, whatever the ids say; else another Redner-ID, unless the
    full name and the Fraktion or role are the speaker's (19/1 prints Marco Buschmann
    under two); else, where either has no id, another full name, Fraktion or role."""
    if redner is None:
        return False
    tag, printed = listed_text(entry)
    if not shares_a_name(printed, f"{tagged_name(redner)} {redner.tail or ''}"):
        return True
    ids = [set((element.get("id") or "").split()) if element is not None else set() for element in (tag, redner)]
    if ids[0] & ids[1]:
        return False
    listed = listed_speaker(entry)
    if listed is None:
        return all(ids)
    return not is_listed_speaker(listed._replace(redner_id=None), parse_redner(redner))


def release_misfiled_entries(root: ET.Element) -> None:
    """Take the ``rid`` off each Inhaltsverzeichnis entry that names somebody else than
    the speaker of the ``<rede>`` it points to (docs/source-errors.md E20): 19/33 and
    19/162 print a run of ids shifted by one. Its page is not that Rede's; the entry
    then counts as one with no id (``listed_pages``)."""
    speakers: dict[str | None, list[ET.Element | None]] = {}
    for rede in root.iter("rede"):
        speakers.setdefault(rede.get("id"), []).append(rede.find(f"{SPEAKER_MARKER}/redner"))
    for entry in root.iterfind("./vorspann/inhaltsverzeichnis/ivz-block//ivz-eintrag"):
        for xref in entry.iter("xref"):
            found = speakers.get(xref.get("rid"))
            if found and all(names_somebody_else(entry, redner) for redner in found):
                del xref.attrib["rid"]


def last_page_marker(root: ET.Element, rede: ET.Element) -> int | None:
    """The page of the last page marker the Sitzungsverlauf prints before a ``<rede>``."""
    page = None
    for node in root.find("sitzungsverlauf").iter():
        if node is rede:
            break
        if protocol_text.is_page_anchor(node):
            page = page_number(node.get("id"))
    return page


def listed_pages(root: ET.Element, top: ET.Element, rid_pages: dict[str, dict[str, Any]],
                 source_ids: Collection[str], joined: Collection[str]) -> dict[str, dict[str, Any]]:
    """The pages the Inhaltsverzeichnis prints for those Reden of one TOP, as it stands
    after ``join_own_words``, that ``rid_pages`` holds no page for. WP 18 and 19 print
    entries with no ``<xref>`` (18/115 "Kerstin Kassner (DIE LINKE) 11097 A") or with a
    ``rid`` that is the id of no ``<rede>`` in the file (18/26 ``ID1802602900``;
    ``source_ids`` holds those that are). Only such an entry counts: one with the id of a
    ``<rede>`` belongs to that Rede (19/33 lists Kerstin Radomski under another's).

    Read are the blocks that list a ``<rede>`` of the TOP, or where none does those with
    its title. An entry gives a page only one to one: it is the person's only one there,
    and the Rede their only turn in the TOPs of those blocks, but for Reden listed by
    their own id. An entry with no id can stand for a Zwischenfrage as well, and the
    order of several proves nothing. A Rede joined from two ``<rede>`` (``joined``) takes
    none: its entry can print where the second begins (18/98). A page more than one from
    the last page marker before the Rede is refused; one page off, the marker is what is
    misplaced (18/26 and 18/115, checked in the PDF)."""
    unlisted = [rede for rede in top.findall("rede")
                if rede.get("id") not in rid_pages and rede.get("id") not in joined]
    if not unlisted:
        return {}
    blocks = root.findall("./vorspann/inhaltsverzeichnis/ivz-block")

    def own_blocks(item: ET.Element) -> list[ET.Element]:
        ids = {raw_rede_id(rede.get("id") or "") for rede in item.findall("rede")}
        title = clean_text(item.get("top-id"))
        return ([block for block in blocks if any(xref.get("rid") in ids for xref in block.iter("xref"))]
                or [block for block in blocks if title and toc_block_label(block) == title])

    own = own_blocks(top)
    entries = [listed for block in own for entry in block.iter("ivz-eintrag")
               if not any(xref.get("rid") in source_ids for xref in entry.iter("xref"))
               and (listed := listed_speaker(entry)) is not None]
    if not entries:
        return {}
    turns: list[tuple[ET.Element | None, dict[str, Any]]] = []  # each speaker marker: its <rede>, its speaker
    for item in root.findall("./sitzungsverlauf/tagesordnungspunkt"):
        if item is not top and not any(block in own for block in own_blocks(item)):
            continue
        for rede in [None, *item.findall("rede")]:
            markers = item.findall(SPEAKER_MARKER) if rede is None else rede.iter("p")
            turns += [(rede, speaker) for marker in markers if marker.get("klasse") == protocol_text.KLASSE_REDNER
                      and (speaker := parse_redner(marker.find("redner"))) is not None]
    pages: dict[str, dict[str, Any]] = {}
    for rede in unlisted:
        speaker = parse_redner(rede.find(f"{SPEAKER_MARKER}/redner"))
        if speaker is None:
            continue
        named = [listed for listed in entries if is_listed_speaker(listed, speaker)]
        if len(named) != 1 or named[0].page is None:
            continue
        person = derive.first_redner_id(speaker.get("xml_redner_id"))

        def same(other: dict[str, Any] | None) -> bool:
            return other is not None and (other["display_name"] == speaker["display_name"] or (
                person is not None and derive.first_redner_id(other.get("xml_redner_id")) == person))

        # Any other turn of the person, but in a <rede> of theirs that the Inhaltsverzeichnis lists by its id.
        if any(same(turn) for host, turn in turns if host is not rede and not (
                host is not None and host.get("id") in source_ids and host.get("id") in rid_pages
                and same(parse_redner(host.find(f"{SPEAKER_MARKER}/redner"))))):
            continue
        marker = last_page_marker(root, rede)
        if marker is None or abs(marker - named[0].page["page"]) <= 1:
            pages[rede.get("id")] = named[0].page
    return pages


def move_misfiled_reden(root: ET.Element, entries: Collection[dict[str, str]], sitting: str) -> None:
    """Put each ``<rede>`` whose ``page`` entry names the ``item`` the PDF prints it under
    behind the last Rede of that item, or at the end of one that has none (20/54, E26):
    the XML of 21/30 files the last Rede on Tagesordnungspunkt 5 in the middle of
    Tagesordnungspunkt 6 (docs/source-errors.md E21). Runs after every mark that counts elements in document order. A Rede or item
    the sitting does not hold once, or a Rede that is there already, stops the run."""
    tops = root.findall("./sitzungsverlauf/tagesordnungspunkt")
    for entry in entries:
        if "item" not in entry:
            continue
        found = [(top, rede) for top in tops for rede in top.findall("rede") if rede.get("id") == entry["rede_id"]]
        named = [top for top in tops if clean_text(top.get("top-id") or "") == entry["item"]]
        # The XML can cut one item in two sections of the same label; the debate is the one with Reden.
        targets = [top for top in named if top.find("rede") is not None] or named
        if len(found) != 1 or len(targets) != 1 or found[0][0] is targets[0]:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} {entry['rede_id']} ({entry['kind']}): the entry moves it to {entry['item']}, "
                f"but the sitting holds the Rede {len(found)} times and {len(targets)} such items, or the Rede is there "
                "already; the entry is stale or misapplied")
        (source, rede), target = found[0], targets[0]
        source.remove(rede)
        last = target.findall("rede")[-1:]
        target.insert(list(target).index(last[0]) + 1 if last else len(target), rede)


def apply_reviewed_pages(redes: list[ET.Element], entries: dict[str, dict[str, str]], rid_pages: dict[str, dict[str, Any]],
                         entry_pages: dict[str, dict[str, Any]], matched: set[str], sitting: str) -> None:
    """Give each Rede of one TOP, or of an annex, that one of ``entries`` (the sitting's ``page`` entries
    by id) lists the page it was read at, in ``entry_pages``. An entry whose speaker is
    another, or whose ``printed`` is not what the Inhaltsverzeichnis gives the Rede
    (``rid_pages`` by id, ``entry_pages`` by person), is stale and stops the run."""
    for rede in redes:
        rid = rede.get("id") or ""
        entry = entries.get(rid)
        if entry is None:
            continue
        matched.add(rid)
        where = f"scripts/reviewed_units.json: {sitting} {rid} ({entry['kind']})"
        redner = rede.find(f"{SPEAKER_MARKER}/redner")
        owner = redner_key(redner)
        if owner != entry["redner_id"]:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the Rede is owned by Redner-ID {owner}, the entry says {entry['redner_id']}; the entry is stale or misapplied")
        listed = rid_pages.get(rid) or entry_pages.get(rid)
        printed = f"{listed['page']}{listed['quadrant'] or ''}" if listed else ""
        if printed != entry["printed"]:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the Inhaltsverzeichnis gives {printed or 'nothing'}, the entry says {entry['printed'] or 'nothing'}; "
                "read the place in the PDF again, and drop the entry if the Inhaltsverzeichnis is right")
        page = reviewed_units.PAGE_RE.fullmatch(entry["page"])
        entry_pages[rid] = {"page": int(page.group(1)), "quadrant": page.group(2)}


def redner_key(redner: ET.Element | None) -> str | None:
    """The person a ``<redner id="...">`` names, or None when it names nobody
    (a merged record's two ids name the first)."""
    return derive.first_redner_id(redner.attrib.get("id")) if redner is not None else None


class SpeechText(NamedTuple):
    """What one Rede's XML yields: the Redner's own text and paragraphs, and
    how many characters no speaker could be determined for."""

    text: str
    paragraphs: list[str]
    unattributed_chars: int

    @property
    def flat_text(self) -> str:
        """The wording on one line, the paragraph breaks read as spaces."""
        return self.text.replace(protocol_text.PARAGRAPH_BREAK, " ")


# Whoever a ``<name>`` element introduces is the Sitzungsleitung ("Präsidentin
# Julia Klöckner:"). WP 18/19 print some other speakers there too; each is
# listed and rewritten into a speaker marker before this is read
# (``mark_name_speakers``), and an unlisted one withholds its unit, so a
# ``<name>`` still read here is the chair's. Compared by identity.
_SITZUNGSLEITUNG = object()
# ponytail: reviewed grant wording only; extend with source-backed regressions.
NESTED_GRANT_EVIDENCE = re.compile(
    r"(?P<grant>\bich\s+(?:lasse|gestatte|erlaube)\b.{0,80}\b(?:Zwischenfrage|Frage|Zwischenbemerkung)\b.{0,40}\bzu\b)"
    r"|(?P<direct>\bich\s+(?:erlaube\s+Zwischenfragen|freue mich auf Ihre Zwischenfrage)\b)"
    r"|(?P<ack>\b(?:dank\w*|bedanke(?: mich)?)\b.{0,100}\b(?:Zwischenfrage|Frage|Zwischenbemerkung)\b.{0,70}\b(?:zulass\w*|zugelassen haben)\b)",
    re.IGNORECASE,
)
# 6a: a nested MdB turn is a Zwischenfrage/-bemerkung when (1) the Redner's last
# turn before it is a short consent that followed the chair's offer of a
# question, or (2) the turn itself opens by thanking for being allowed to ask.
NESTED_OFFER = re.compile(r"\b(?:Zwischen)?(?:Fragen?|Bemerkung(?:en)?)\b", re.IGNORECASE)
# R1c: short offers that name no Frage or Bemerkung. They are an offer only
# when the chair's turn names the would-be asker.
NAMED_OFFER = re.compile(r"\bDarf (?:er|sie)(?: das)?\?|\bMögen Sie\?|\bGestatten Sie\?|\bZusatzfrage\b", re.IGNORECASE)
# R1b: the Redner's short turn after an offer is consent unless it refuses.
CONSENT_MAX_WORDS = 12
# With a Frage/Bemerkung word, the chair asks for a (new) question: a new exchange.
NEW_OFFER_WORDING = re.compile(r"\b(?:darf|dürfen|möchten?|wünscht|will|wollen)\b", re.IGNORECASE)
CONSENT_REFUSAL = re.compile(r"\b(?:nein|nee|nicht|kein\w*|später)\b", re.IGNORECASE)
# 6b: the chair gives the floor, with no question asked, to an MdB whose
# turn says the Redner addressed them.
ADDRESSED_MEMBER = re.compile(
    r"\bangesprochen\b|\bSie haben (?:was |etwas )?(?:zu|über) mir gesagt\b|\bSie haben mich\b"
    r"|\bweil Sie\b[^.!?]{0,40}\bzitiert\b", re.IGNORECASE)
NESTED_OPENING_THANKS = re.compile(
    r"\b(?:be)?dank\w*[^;–?!]{0,60}\b(?:Zulassen|Zulassung|Möglichkeit)\b[^;–?!]{0,40}\b(?:Zwischen)?(?:Frage|Bemerkung)"
    r"|\b(?:be)?dank\w*[^;–?!]{0,40}\bdass Sie\b[^;–?!]{0,40}\b(?:Zwischen)?(?:Frage|Bemerkung)\s+zulassen\b"
    r"|\bEs zeichnet Sie aus, dass Sie\b[^;–?!]{0,60}\b(?:Zwischen)?(?:Frage|Bemerkung)\s+zulassen\b",
    re.IGNORECASE)


def nested_consent(turn: list[str]) -> bool:
    text = clean_text(" ".join(turn))
    return 0 < len(text.split()) <= CONSENT_MAX_WORDS and not CONSENT_REFUSAL.search(text)


# Matched against the role with whitespace removed ("Vizepräsident in").
SITZUNGSLEITUNG_ROLE = speech_kinds.PRESIDIUM_ROLE
# The elected Präsident's acceptance, answering the chair's question (6d). 18/1
# prints "Herr Alterspräsident, lieber Kollege Riesenhuber, ich nehme die Wahl
# gerne an." (ADR 0004 plan, P4): any salutation of the chair, then the words.
ELECTION_QUESTION = re.compile(r"\bNehmen Sie die Wahl an\?\s*$")
ELECTION_ACCEPTANCE = re.compile(
    r"(?:(?:Herr|Frau) (?:Alters)?[Pp]räsident(?:in)?(?:, [^.!?]{1,60})?, )?[Ii]ch nehme die Wahl (?:sehr )?(?:gerne? )?an\.")
# ADR 0004 plan P4/P5: a short <rede> that reads like an acceptance of an
# election or an oath answer is a candidate. Listed (kind procedural) it is no
# Rede; unlisted it refuses its sitting, located, so it is never counted unread.
ACCEPTANCE_CANDIDATE = re.compile(r"\b[Nn]ehme\b[^.!?]{0,40}\b(?:[Ww]ahl|sie)\b[^.!?]{0,30}\ban\b")
ACCEPTANCE_MAX_CHARS = 200
OATH_CANDIDATE = re.compile(r"\b(?:Amts)?[Ee]id(?:es(?:formel|leistung)?)?\b|\b[Ss]chw(?:ör|ur)")
OATH_MAX_CHARS = 400


def procedural_candidate(text: str, heading: str, preceding: str) -> str | None:
    """What a Rede's own ``text`` reads like when it may be no Rede at all: an
    oath answer or an election acceptance (P4/P5), else None."""
    if len(text) <= OATH_MAX_CHARS and OATH_CANDIDATE.search(text):
        return "oath answer"
    if len(text) <= ACCEPTANCE_MAX_CHARS and ACCEPTANCE_CANDIDATE.search(text):
        return "election acceptance"
    if text == "Ja." and (re.search(r"\bWahl\b", heading) or re.search(r"\bWahl an\b|\bannehmen\b", preceding)):
        return "election acceptance"
    return None


# The chair gives the floor in the form of the Rednerliste, and the turn opens
# like a Rede (6c).
NESTED_REDE_FLOOR = re.compile(
    r"\b[Nn]ächste[rnm]? Redner(?:in)?\b|\b(?:[Ll]etzte|[Aa]bschließende)[rn]? Redner(?:in)?\b"
    r"|\b[Dd]as Wort (?:hat|erhält)\b|\bhat (?:[^.!?]{1,80} )?das Wort\b"
    r"|\b(?:gebe|erteile) (?:ich )?(?:[^.!?]{1,80} )?das Wort\b|\bspricht (?:jetzt|nun)\b"
)
NESTED_REDE_NOT_FLOOR = re.compile(r"Zwischenfrage|Zwischenbemerkung|Frage|Kurzintervention|Erwiderung|Bemerkung", re.IGNORECASE)
REDE_SALUTATION = re.compile(r"Sehr (?:geehrte|verehrte)[rn]?\b|(?:Frau|Herr) (?:Vize|Alters)?Präsident(?:in)?\s*!")
_NESTED_NAMED_ASKER = re.compile(
    r"\b(?i:Kollegen?|Kollegin|Abgeordnete[nr]?|von|vom)\s+(?:(?:Dr\.|Prof\.|Frau|Herrn?)\s+)*"
    r"([A-ZÄÖÜ][\wÄÖÜäöüß-]*(?:\s+[A-ZÄÖÜ][\wÄÖÜäöüß-]*)*)"
)


def nested_grant_names(announcement: str) -> set[str] | None:
    # Names before the question need an explicit asker predicate; an address
    # to the main speaker or a bystander alone is not permission.
    question = re.search(r"\b(?:Zwischenfragen?|Zwischenbemerkung(?:en)?|Fragen?|Bemerkung(?:en)?)\b", announcement, re.IGNORECASE)
    request = re.sub(r"\b[A-Z]\.\s+", "", announcement[question.end():]) if question else ""
    request = re.split(r"\ban (?:den|die) Abgeordnet", request, flags=re.IGNORECASE)[0]
    names = _NESTED_NAMED_ASKER.findall(speech_kinds._SENTENCE_END.split(request)[0])
    if question:
        names += re.findall(
            r"\b(?:Herr|Frau|Abgeordnete[nr]?|Kolleg(?:in|en|e))\s+(?:Dr\.\s+)?"
            r"([A-ZÄÖÜ][\wÄÖÜäöüß-]*(?:\s+[A-ZÄÖÜ][\wÄÖÜäöüß-]*)*)"
            r"\s+(?:hat (?:die Möglichkeit|eine)|würde[^.!?]{0,30}gerne?|hat sich gemeldet)",
            announcement[:question.start()])
    surnames = {name.split()[-1].rstrip(".").casefold() for name in names}
    return {name for name in surnames if name not in {"kollege", "kollegen", "kollegin", "fraktion", "ihnen", "zwischenfrage", "zwischenfragen", "frau", "herr"}
            and not any(re.search(pattern.pattern, name, re.IGNORECASE)
                        for pattern in speech_kinds.FRAKTION_WORDING.values())} or None


def asker_name(last_name: str | None) -> str:
    """The surname the chair names an asker by: WP 18/19 prints some with a
    middle initial inside ``<nachname>`` ("W. Birkwald"), the chair says
    "Birkwald" (R4). The stored ``last_name`` keeps the initial."""
    return re.sub(r"^[A-ZÄÖÜ]\.\s+", "", last_name or "").casefold()


# The chair's own words: an offer to the Redner, or the floor to the next one.
CHAIR_OFFER = re.compile(r"\b(?:gestatten|erlauben)\s+Sie\b[^.!?]{0,80}\b(?:Zwischen)?(?:frage|bemerkung)", re.IGNORECASE)


def mark_roleless_chairs(root: ET.Element) -> None:
    """WP 18/19 (and 21/17) can print the chair inside a member's ``<rede>`` as
    a plain MdB marker, with no presidium role. Such a marker is Sitzungsleitung
    when its person chairs this sitting (a ``<name>`` chair element ends with
    their first and last name) and their turn is chair text. It is marked
    ``sitzungsleitung="1"`` in place, so ``presidium_marker`` reads it as 6d.
    A Vizepräsident(in) asking as an MdB says no chair text and stays a member.
    """
    verlauf = root.find("sitzungsverlauf")
    if verlauf is None:
        return
    chairs = [elem_text(name) for name in verlauf.iter("name") if name.find("nachname") is None]
    for rede in verlauf.iter("rede"):
        own = redner_key(rede.find("./p[@klasse='redner']/redner"))
        children = list(rede)
        for index, child in enumerate(children):
            if child.tag != "p" or child.get("klasse") != protocol_text.KLASSE_REDNER:
                continue
            redner = child.find("redner")
            if redner is None or redner_key(redner) in (own, None) or any(speech_kinds.effective_role(redner)):
                continue
            full = clean_text(f"{child_text(redner.find('name'), 'vorname') or ''} {child_text(redner.find('name'), 'nachname') or ''}")
            if not any(re.search(rf"(?<![\w-]){re.escape(full)}\s*:?$", chair) for chair in chairs):
                continue
            turn = [marker_words(child)]
            for following in children[index + 1:]:
                if following.tag == "name" or following.get("klasse") == protocol_text.KLASSE_REDNER:
                    break
                if following.tag == "p":
                    turn.append(elem_text(following))
            text = " ".join(filter(None, turn))
            if CHAIR_OFFER.search(text) or (NESTED_REDE_FLOOR.search(text) and not NESTED_REDE_NOT_FLOOR.search(text)):
                redner.set("sitzungsleitung", "1")


# Matched against the role with whitespace removed, as SITZUNGSLEITUNG_ROLE.
VIZEPRAESIDIUM_ROLE = re.compile(r"Vizepräsident(?:in)?", re.IGNORECASE)


def mark_reviewed_units(root: ET.Element, entries: list[dict[str, str]]) -> None:
    """ADR 0004: mark each ``<rede>`` of this sitting that one of ``entries``
    (its presidium-kind entries of ``scripts/reviewed_units.json``) lists with
    its reviewed kind (``reviewed_kind``). The entry must name a ``<rede>`` of
    the Sitzungsverlauf (not an annex) printed once, owned by the entry's
    Redner-ID; anything else is a stale or misapplied entry and stops the run
    (``ReviewedUnitsError``), naming it."""
    if not entries:
        return
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    verlauf = root.find("sitzungsverlauf")
    reden = list(verlauf.iter("rede")) if verlauf is not None else []
    for entry in entries:
        where = f"scripts/reviewed_units.json: {sitting} {entry['rede_id']} ({entry['kind']})"
        found = [rede for rede in reden if rede.get("id") == entry["rede_id"]]
        if len(found) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the Sitzungsverlauf prints this <rede> {len(found)} times, not once; the entry is stale or misapplied")
        first = found[0].find("./p[@klasse='redner']/redner")
        owner = derive.first_redner_id(first.get("id")) if first is not None else None
        if owner != entry["redner_id"]:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: owned by Redner-ID {owner}, the entry says {entry['redner_id']}; the entry is stale or misapplied")
        found[0].set("reviewed_kind", entry["kind"])
        found[0].set("reviewed_reason", entry["reason"])


def mark_listed_units(redes: list[ET.Element], entries: dict[str, dict[str, str]], formats: frozenset[str],
                      matched: set[str], sitting: str) -> None:
    """ADR 0002, amendment 2026-11-23: mark each ``<rede>`` of one TOP, as it
    stands after ``split_nested_reden``, that one of ``entries`` (the sitting's
    ``reviewed_units.UNIT_KINDS`` entries by id) lists, for
    ``speech_kinds.classify_reden`` (``listed_unit``). An entry of another owner,
    or on a ``<rede>`` whose kind is decided elsewhere (a presidium ``<rede>``;
    in a Befragung, whose question format decides, all but an Erklärung), stops
    the run."""
    for rede in redes:
        entry = entries.get(rede.get("id") or "")
        if entry is None:
            continue
        matched.add(entry["rede_id"])
        where = f"scripts/reviewed_units.json: {sitting} {entry['rede_id']} ({entry['kind']})"
        first = rede.find("./p[@klasse='redner']/redner")
        owner = derive.first_redner_id(first.get("id")) if first is not None else None
        if owner != entry["redner_id"]:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: owned by Redner-ID {owner}, the entry says {entry['redner_id']}; the entry is stale or misapplied")
        if rede.get("reviewed_kind") or speech_kinds.presidium_owner(rede):
            raise reviewed_units.ReviewedUnitsError(f"{where}: a presidium <rede> takes one of ADR 0004's kinds")
        if speech_kinds.BEFRAGUNG in formats and entry["kind"] != speech_kinds.ERKLAERUNG:
            raise reviewed_units.ReviewedUnitsError(f"{where}: a Befragung's question format decides its kinds")
        rede.set("listed_unit", entry["kind"])


def mark_read_units(redes: list[ET.Element], readings: dict[str, dict[str, Any]], formats: frozenset[str],
                    sitting: str) -> None:
    """Mark each ``<rede>`` of one TOP, as it stands after ``split_nested_reden``,
    whose ``withhold`` or ``erase`` entry states what it is (``reads_as``;
    ``readings`` holds those entries by id, no unit having both kinds), for
    ``speech_kinds.classify_reden`` (``read_unit``), so the neighbouring units are
    labelled from the reading, not from the misreading it corrects. A separate
    attribute from ``listed_unit``, so a unit a ``UNIT_KINDS`` entry lists is still
    told from a read one.

    Stops the run, in this order: an entry whose unit has another owner than the
    one it names (the check the emit loop makes later for an entry without a
    reading); a reading outside ``WITHHOLD_READING`` (a list
    handed to ``parse_protocol_xml`` skips ``reviewed_units._check``); one on a
    presidium unit, whose kind a presidium entry decides (as ``mark_listed_units``
    refuses); one on a unit a ``UNIT_KINDS`` entry lists, whose kind that entry
    decides; any reading in a Fragestunde TOP, whose turns ``fragestunde_turns``
    reads (no entry needs one there yet); one in a Befragung other than an
    Erklärung. The guards on the unit (presidium, listed, Fragestunde, Befragung)
    stop before ``check_erase_entry`` compares ``text_sha256``, so for a
    position-built erase key they say to check it. The procedural guard needs pass 1
    and stays in ``withheld_reading``. A reading whose id names no ``<rede>`` is left
    to the unmatched-entry check."""
    for rede in redes:
        rid = rede.get("id") or ""
        entry = readings.get(rid)
        if entry is None:
            continue
        # The owner first, as the later checks make it for an entry without a reading: a unit that
        # changed hands is a stale entry, whatever else it would trip.
        speaker = parse_redner(rede.find("./p[@klasse='redner']/redner"))
        if (error := owner_mismatch(entry, sitting, rid, speaker)) is not None:
            raise error
        reading = entry["reads_as"]
        if not isinstance(reading, str) or reading not in WITHHOLD_READING:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} {rid}: reads_as {reading!r} is not one of "
                f"{', '.join(sorted(WITHHOLD_READING))}")
        moved = (f"; {rid} is built from positions, so it may now name another unit: check its text_sha256 first"
                 if entry["kind"] == reviewed_units.ERASE and reviewed_units.is_positional_key(rid) else "")
        if rede.get("reviewed_kind") or speech_kinds.presidium_owner(rede):
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} {rid} is a procedural or presidium unit, so its withhold or erase "
                f"entry cannot carry reads_as: a presidium unit's kind comes from a presidium entry{moved}")
        if rede.get("listed_unit"):
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} {rid} is listed as a {rede.get('listed_unit')}, so its withhold or "
                f"erase entry cannot carry reads_as: the unit-kind entry decides what it is{moved}")
        if speech_kinds.FRAGESTUNDE in formats:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} {rid} stands in a Fragestunde, so its withhold or erase entry "
                f"cannot carry reads_as: its turns are read by fragestunde_turns; no entry needs a reading there yet{moved}")
        if speech_kinds.BEFRAGUNG in formats and reading != speech_kinds.ERKLAERUNG:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} {rid} stands in a Befragung, so its withhold or erase entry cannot "
                f"read it as {reading}: a Befragung's question format decides its kinds{moved}")
        rede.set("read_unit", reading)


#: The id of a Rede the parser makes from a speaker marker: ``N<n>`` from a speaker
#: printed as ``<name>``, ``M<n>`` from a marker outside any ``<rede>``, ``B<n>`` from
#: one before the first TOP.
MADE_UP_REDE_ID_RE = re.compile(r"[NMB][1-9]\d*")


def join_own_words(top: ET.Element, entries: dict[str, dict[str, str]], matched: set[str],
                   statuses: dict[str, str], sitting: str, rid_pages: dict[str, dict[str, Any]],
                   ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """ADR 0004, amendment 2026-11-23 on split Reden: join each ``<rede>`` of one TOP, as it stands
    after ``split_nested_reden``, that one of ``entries`` (the sitting's ``own_words``
    entries by id) lists, to the ``<rede>`` before it. The XML ended one Rede at the
    chair's remark and printed its rest as a new one; joined, the rest is the resumption
    the walk reads. The Rede keeps the id of its first part, but where that part is one
    ``split_nested_reden`` made, the listed id, which the Inhaltsverzeichnis names; its
    page there is the rest's, so ``rid_pages`` takes the entry's. A part joined away has
    the status ``own_words``. An entry whose ``<rede>`` does not follow its owner's
    directly, or whose page does not fit, stops the run. Returns the diagnostics and the
    pages of the rests, which the TOP still reaches."""
    diagnostics: list[dict[str, Any]] = []
    rest_pages: list[dict[str, Any]] = []
    for rede in top.findall("rede"):
        entry = entries.get(rede.get("id") or "")
        if entry is None:
            continue
        matched.add(entry["rede_id"])
        where = f"scripts/reviewed_units.json: {sitting} {entry['rede_id']} ({entry['kind']})"
        children = list(top)
        index = children.index(rede)
        before = children[index - 1] if index else None
        if before is None or before.tag != "rede":
            raise reviewed_units.ReviewedUnitsError(f"{where}: no <rede> stands directly before it")
        owners = [redner_key(part.find("./p[@klasse='redner']/redner")) for part in (before, rede)]
        if owners != [entry["redner_id"]] * 2:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the two <rede> are owned by Redner-ID {owners[0]} and {owners[1]}, the entry says "
                f"{entry['redner_id']}; the entry is stale or misapplied")
        if any(part.get("reviewed_kind") or speech_kinds.presidium_owner(part) for part in (before, rede)):
            raise reviewed_units.ReviewedUnitsError(f"{where}: a presidium <rede> takes one of ADR 0004's kinds")
        if MADE_UP_REDE_ID_RE.fullmatch(before.get("id") or ""):
            # Neither the kept id (no other dataset has it) nor the rest's would be right without a rule; none is held.
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the first part, {before.get('id')}, is a Rede the parser made from a speaker marker; "
                "a join keeps no made-up id")
        marker = rede.find("./p[@klasse='redner']/redner")
        split_part = ":" in (before.get("id") or "")
        page = reviewed_units.PAGE_RE.fullmatch(entry["page"])
        if split_part != bool(page):
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: " + ("the first part is one the parser split off, so the entry must give the page it begins on" if split_part
                                else "the first part has a page of its own; the entry's page must be empty"))
        rest_page = rid_pages.get(entry["rede_id"])
        if rest_page:
            rest_pages.append(rest_page)
        if split_part:
            start = {"page": int(page.group(1)), "quadrant": page.group(2)}
            outer_page = rid_pages.get(raw_rede_id(before.get("id")))
            if not (outer_page and rest_page):
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: the Inhaltsverzeichnis gives no page for the <rede> the first part was split off or for the rest, "
                    f"so page {entry['page']} cannot be checked")
            if page_sort_key(start) < page_sort_key(outer_page) or page_sort_key(start) > page_sort_key(rest_page):
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: page {entry['page']} is not between the <rede> the first part was split off and the rest")
            rid_pages[entry["rede_id"]] = start
            kept, gone = rede, before
            for offset, child in enumerate(list(before)):
                rede.insert(offset, child)
        else:
            kept, gone = before, rede
            before.extend(list(rede))
        top.remove(gone)
        record_status(statuses, gone.get("id") or "", reviewed_units.OWN_WORDS)
        diagnostics.append({
            "source_rede_id": gone.get("id"), "marker_ordinal": 1, "speaker": parse_redner(marker),
            "text": "", "evidence": "one Rede printed as two <rede>: " + entry["reason"],
            "treatment": "joined_rede", "target_rede_id": kept.get("id")})
    return diagnostics, rest_pages


#: What to do when a sitting is refused for a ``<zitat>`` shape: a re-fetch
#: returns the same XML, and no reviewed-list kind covers it. The replay and an
#: online build print it alike, so its ending holds where no report is cached
#: yet. The number counts as ``unwrap_quotes`` does (``root.iter("zitat")``).
QUOTE_SHAPE_FIX = ("find the <zitat> by the number the message gives (every <zitat> element of the sitting's XML in "
                   "document order from its top, an empty <zitat/> and one with attributes included, a commented-out "
                   "one not) and compare it with the printed Protokoll. A re-fetch of the same file gives the same "
                   "refusal, and scripts/reviewed_units.json has no kind for a <zitat>: change unwrap_quotes in "
                   "scripts/validate_dip_protocol.py to read the shape, or, once the Bundestag serves a corrected XML, "
                   "fetch the sitting again with an online update and --document-number {number}, moving its cached "
                   "report out of data/ first where one is held")


class QuoteShapeError(ValueError):
    """A ``<zitat>`` in a shape ``unwrap_quotes`` cannot unwrap without losing or
    moving words, so the sitting is refused (``QUOTE_SHAPE_FIX``)."""


def unwrap_quotes(root: ET.Element) -> None:
    """A block quote is ``<p klasse="Z">``; WP 18 wraps about half of its own in a
    ``<zitat>`` (1,939 of 3,893), WP 19 on none. The quote is read out by whoever is speaking,
    so each ``<zitat>`` is replaced by its children, and every walk of the parse
    reads both the same way. The text after a ``<zitat>`` stays where it stood. Two
    shapes, neither in the 806 sittings held, refuse the sitting: text in a ``<zitat>``
    outside its ``<p>``, which would be lost here, and a ``<zitat>`` under a ``<p>``,
    whose quoted ``<p>`` would then stand inside another, its words read as part of the
    outer paragraph's. The XML holds no such case to say what the print means by it.
    A refusal numbers its ``<zitat>`` as the XML opens them: the words it prints can
    stop before the quote, or be none."""
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    # Numbered before any is unwrapped.
    numbers = {quote: number for number, quote in enumerate(root.iter("zitat"), start=1)}
    for paragraph in root.iter("p"):
        quote = paragraph.find(".//zitat")
        if quote is not None:
            raise QuoteShapeError(f"{sitting}: a <zitat> inside a <p> (<zitat> number {numbers[quote]} in the XML): "
                                  f"{elem_text(paragraph)[:80]!r}")
    # Deepest first. Each parent's children are listed anew and assigned once: finding,
    # removing or inserting each quote by position is quadratic in the quotes of one parent.
    for parent in reversed([element for element in root.iter() if element.find("zitat") is not None]):
        children: list[ET.Element] = []
        loose: dict[int, list[str]] = {}  # by the children before it: the text after an empty <zitat/>
        for child in parent:
            if child.tag != "zitat":
                children.append(child)
                continue
            if any((text or "").strip() for text in (child.text, *(part.tail for part in child))):
                raise QuoteShapeError(f"{sitting}: text in a <zitat> outside a paragraph (<zitat> number "
                                      f"{numbers[child]} in the XML): {elem_text(child)[:80]!r}")
            if len(child):
                child[-1].tail = child.tail
                children.extend(child)
            elif child.tail:
                loose.setdefault(len(children), []).append(child.tail)
        for before, texts in loose.items():
            if before:
                children[before - 1].tail = "".join([children[before - 1].tail or "", *texts])
            else:
                parent.text = "".join([parent.text or "", *texts])
        parent[:] = children


def mark_stage_direction_names(root: ET.Element) -> None:
    """ADR 0004 (20/25): a ``<name>`` whose whole text stands in parentheses is a
    stage direction the source printed in the chair's element, not a chair turn:
    20/25 ``ID202506700`` holds ``<name>(Vizepräsident Wolfgang Kubicki räuspert
    sich)</name>`` before Lamya Kaddor's closing words. It is renamed
    ``<kommentar>``, which no reader of the parse treats as a turn, so the
    speaker before it goes on. A ``<name>`` that opens with a speaker's label is
    untouched, whatever parentheses it holds.
    """
    for name in root.iter("name"):
        if len(name) == 0 and re.fullmatch(r"\([^()]*\)", elem_text(name)):
            name.tag = "kommentar"


# ADR 0004 amendment (2026-11-22, docs/plans/name-tag-speakers.md): a <name>
# tag is the chair's when it opens with a presidium role, when it ends with the
# name of someone a presidium tag of this sitting names, or when it stands in
# parentheses (a stage direction; mark_stage_direction_names has renamed those
# by now). Any other <name> prints a speaker who is not the chair.
_CHAIR_ROLE_WORD = r"(?:Alters|Vize)?[Pp]räsident(?:in)?"
NAME_TAG_CHAIR_ROLE = re.compile(rf"^{_CHAIR_ROLE_WORD}\b")
# The role word and the run after it that is no name: spaces, a colon, dashes, quotes, but
# not "(" ("Vizepräsidentin (Berlin)" names no one). chair_person drops it; after it a
# sitting chair's name starts with a letter ("Vizepräsidentin: – Petra Pau" and
# "Präsident–Lammert" name Petra Pau and Lammert; "Präsident: 2 Pau" names no sitting chair).
_NAME_TAG_CHAIR_PREFIX = re.compile(rf"^(?P<role>{_CHAIR_ROLE_WORD})\b[^\w(]*")
_NAME_TAG_CHAIR_NAME = re.compile(_NAME_TAG_CHAIR_PREFIX.pattern + r"(?:Dr\.\s+)?(?P<name>[^\W\d_].*)$")
# The Beitrag kinds a listed speaker marker must be given by the rules.
NAME_KIND_CONTRIBUTION = {
    "name_zwischenfrage": speech_kinds.ZWISCHENFRAGE,
    "name_befragung_frage": speech_kinds.BEFRAGUNG_FRAGE,
    "name_befragung_antwort": speech_kinds.BEFRAGUNG_ANTWORT,
    "name_fragestunde_frage": speech_kinds.FRAGESTUNDE_FRAGE,
}
#: Where each name kind may stand: inside a source <rede>, or outside any.
NAME_KINDS_IN_REDE = frozenset({"name_rede", "name_zwischenfrage", "name_befragung_frage", "name_befragung_antwort",
                                "name_own_words", "name_procedural"})
NAME_KINDS_OUTSIDE = frozenset({"name_rede", "name_fragestunde_frage", "name_procedural", "name_ansprache", "name_remark"})
#: What to do when a sitting is refused for an unlisted speaker printed as
#: ``<name>`` outside any ``<rede>``: a re-fetch returns the same XML.
UNLISTED_NAME_SPEAKER_FIX = ("list the speaker in scripts/reviewed_units.json with a name_* kind, rede_id N<ordinal> "
                             "(ADR 0004 amendment 2026-11-22, docs/plans/name-tag-speakers.md), then re-run")


class UnlistedNameSpeakerError(ValueError):
    """A speaker printed as ``<name>`` outside any ``<rede>`` with no reviewed
    entry: there is no unit to withhold, so the sitting is refused. The XML is
    valid; the reviewed list lacks the entry (``UNLISTED_NAME_SPEAKER_FIX``)."""


def name_tag(name: ET.Element) -> str:
    """A ``<name>`` element's printed tag without its colon: "Sylvia Pantel (CDU/CSU)"."""
    return elem_text(name).strip(" :")


def label_paragraph(element: ET.Element) -> bool:
    """A ``<p klasse="N">``: a speaker's label the source prints as a paragraph."""
    return element.tag == "p" and element.get("klasse") == protocol_text.KLASSE_NAME


def name_tags(root: ET.Element) -> list[ET.Element]:
    """The Sitzungsverlauf's tags in source order: its ``<name>`` elements (the
    tag elements, not a structured name inside ``<redner>``) and each
    ``<p klasse="N">`` label that stands directly in a Tagesordnungspunkt
    (20/196). An entry outside any ``<rede>`` names one by its 1-based position
    here, ``N<ordinal>``."""
    verlauf = root.find("sitzungsverlauf")
    if verlauf is None:
        return []
    in_top = {id(child) for top in verlauf.iter("tagesordnungspunkt") for child in top if label_paragraph(child)}
    return [element for element in verlauf.iter()
            if (element.tag == "name" and len(element) == 0) or id(element) in in_top]


def chair_tag(tag: str, chairs: set[str]) -> bool:
    return bool(NAME_TAG_CHAIR_ROLE.match(tag)) or tag.startswith("(") or any(tag.endswith(chair) for chair in chairs)


def chair_person(tag: str) -> str:
    """Who a chair label names: the surname, however the label prints it. One rule
    for every printing: a leading run of spaces and commas drops (21/76
    ",Vizepräsident Bodo Ramelow"); a leading presidium role word drops with the
    run of spaces, colons, dashes and quotes after it ("Vizepräsidentin: – Petra
    Pau", "Präsident–Lammert"), but not a "("; what is left is cut at its first
    colon (words after a colon do not count) and keys on its surname, so titles, a
    split role word or given name (19/101 "Wo lfgang Schäuble", 19/124
    "Vizepräsident in Claudia Roth") and a bracket do not count either. With no
    surname left, a label with a role word keys on the role word ("Vizepräsidentin
    –", "Vizepräsidentin: –" and "Vizepräsidentin (Berlin)" are "vizeprasidentin"),
    and one without keeps its printed text ("Dr. h. c.")."""
    label = tag.lstrip(" ,")
    role = _NAME_TAG_CHAIR_PREFIX.match(label)
    printed = label[role.end() if role else 0:].split(":")[0]
    person = speech_kinds.person_name(printed) or (speech_kinds.person_name(role.group("role")) if role else None)
    return person[0] if person else printed


def same_chair(first: str, second: str) -> bool:
    """Whether two chair labels name one person: one surname, or one that lacks
    the other's last letter (19/24 "Opperman", 20/11 "Göring-Eckard"). Taking two
    persons for one only stops a run; taking one for two lets a wrong entry pass."""
    short, long = sorted((chair_person(first), chair_person(second)), key=len)
    return long.startswith(short) and len(long) - len(short) <= 1


def sitting_chairs(tags: list[ET.Element]) -> set[str]:
    """The names a presidium tag of this sitting prints ("Edelgard Bulmahn")."""
    return {match.group("name") for match in (_NAME_TAG_CHAIR_NAME.match(name_tag(name)) for name in tags) if match}


def mark_chair_paragraphs(root: ET.Element) -> None:
    """The XML prints eleven labels of the chair as an ordinary paragraph (19/87
    ``<p klasse="O">Vizepräsidentin Petra Pau:</p>``; also klasse ``J`` or none).
    Each is renamed ``<name>``, so what follows is the chair's and not the Redner's.
    Such a label is the presidium role, the name of someone whom another label of
    this sitting shows in the chair, and a colon, nothing else: 20/161 introduces a
    quotation with "Vizepräsident hier im Hohen Haus, wörtlich:". A label in a paragraph
    of a quotation (klasse ``Z``) is quoted. Runs before anything counts the labels
    (``name_tags``)."""
    verlauf = root.find("sitzungsverlauf")
    if verlauf is None:
        return
    chairs = sitting_chairs([element for element in verlauf.iter()
                             if (element.tag == "name" and len(element) == 0) or label_paragraph(element)])
    for paragraph in verlauf.iter("p"):
        if (len(paragraph) or label_paragraph(paragraph) or paragraph.get("klasse") == protocol_text.KLASSE_ZITAT
                or not elem_text(paragraph).endswith(":")):
            continue
        if (named := sitting_chairs([paragraph])) and named <= chairs:
            paragraph.tag = "name"


def closing_bracket(text: str) -> tuple[str, str] | None:
    """``text`` that ends in a bracket, split as (what stands before the bracket, what
    it holds), each without its outer whitespace: "Kühn ( Tübingen)" is ("Kühn",
    "Tübingen"). None where ``text`` does not end in ")", its last "(" is followed by
    another ")" before the end, or the part before holds a line break. Exactly what
    ``re.fullmatch(r"(?P<rest>.*?)\\s*\\(\\s*(?P<inner>[^()]*?)\\s*\\)", text)`` gives, in
    one pass where that lazy match rescanned a run of spaces from every start."""
    if not text.endswith(")"):
        return None
    opener = text.rfind("(")
    if opener < 0 or ")" in text[opener + 1:-1]:
        return None
    rest = text[:opener].rstrip()
    # "." matches no line break, so the old pattern failed on one before the bracket.
    return None if "\n" in rest else (rest, text[opener + 1:-1].strip())


def name_tag_marker(tag: str, redner_id: str, tail: str | None) -> ET.Element:
    """A speaker marker for a tag printed as ``<name>``, as the source prints one:
    the name fields read from the tag, the tag itself as the label. A role after
    the comma ("Heiko Maas, Bundesminister der Justiz …") stays in the label,
    where ``speech_kinds.effective_role`` reads printed roles; a Fraktion in
    parentheses ends a tag without one. A leading presidium role word
    ("Vizepräsidentin Aydan Özoğuz", a label a reviewed entry names) is dropped
    from the name fields and kept in the label; a title after it stays a title."""
    rest, fraktion = tag, None
    if "," not in tag:
        rest, fraktion = closing_bracket(tag) or (tag, None)
    rest = rest.split(",", 1)[0]
    # A presidium label a reviewed entry names (20/196): the role word is no name.
    # What separates it from the name (a colon, a dash, a quote) is no name either.
    if NAME_TAG_CHAIR_ROLE.match(rest):
        rest = re.sub(r"^\W+", "", NAME_TAG_CHAIR_ROLE.sub("", rest, count=1))
    rest = rest.strip()
    place = closing_bracket(rest)
    if place:
        rest = place[0]
    title = re.match(r"(?:(?:Dr\.|Prof\.)\s*)+", rest)
    words = rest[title.end() if title else 0:].split()
    if not words:
        raise ValueError(f"<name> {tag!r} names no person")
    name = ET.Element("name")
    for field, value in (("titel", title.group().strip() if title else ""), ("vorname", " ".join(words[:-1])),
                         ("nachname", words[-1]), ("ortszusatz", f"({place[1]})" if place else ""),
                         ("fraktion", fraktion or "")):
        if value:
            ET.SubElement(name, field).text = value
    marker = ET.Element("p", {"klasse": protocol_text.KLASSE_REDNER})
    redner = ET.SubElement(marker, "redner", {"id": redner_id})
    redner.append(name)
    redner.tail = f"{tag}: "
    marker.tail = tail
    return marker


def mark_name_speakers(root: ET.Element, entries: list[dict[str, str]], created: set[str]) -> tuple[
        dict[int, list[dict[str, Any]]], list[dict[str, Any]]]:
    """ADR 0004 amendment (2026-11-22): rewrite each ``<name>`` that prints a
    speaker who is not the chair, by its entry in ``scripts/reviewed_units.json``.

    Inside a ``<rede>`` (an entry names the host ``<rede>`` and the tag), a Rede,
    Beitrag or own-words tag becomes a speaker marker of the entry's Redner-ID,
    in place; a Rede's marker carries ``listed_kind="rede"``, so
    ``split_nested_reden`` splits there. Outside any ``<rede>`` (an entry
    ``N<ordinal>``), a Rede is wrapped into ``<rede id="N<ordinal>">`` up to the
    next tag, marker or ``<rede>`` (its id goes into ``created``), and a
    Fragestunde question becomes a flat marker. An oath answer becomes a
    procedural diagnostic, an invited guest's address an Ansprache with no
    Redner-ID, and a remark nothing.

    An unlisted tag inside a ``<rede>`` is marked ``unreviewed_name``, so the
    unit that holds it is withheld; one outside any ``<rede>`` refuses the
    sitting (``ValueError``). An entry no tag matches, or one whose kind cannot
    stand where its tag stands, stops the run (``ReviewedUnitsError``).

    Returns the procedural diagnostics by TOP (``id`` of the element) and the
    Ansprachen, one per guest and parent element.
    """
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    tags = name_tags(root)
    chairs = sitting_chairs(tags)
    listed = {(entry["rede_id"], entry["name"]): entry for entry in entries}
    matched: set[tuple[str, str]] = set()
    parents = {child: parent for parent in root.iter() for child in parent}
    diagnostics: dict[int, list[dict[str, Any]]] = {}
    ansprachen: dict[tuple[int, str], dict[str, Any]] = {}
    wraps: list[tuple[ET.Element, str]] = []

    def turn_after(element: ET.Element) -> list[str]:
        parent = parents[element]
        children = list(parent)
        paragraphs: list[str] = []
        flow = protocol_text.ParagraphFlow()
        for following in flow.walk(children[children.index(element) + 1:]):
            if following.tag in ("name", "rede") or following.get("klasse") == protocol_text.KLASSE_REDNER or label_paragraph(following):
                break
            if following.tag == "p" and elem_text(following):
                flow.add(following, elem_text(following), paragraphs)
        return paragraphs

    last_chair: str | None = None  # the last chair label so far
    for ordinal, element in enumerate(tags, 1):
        tag = name_tag(element)
        host, node = None, parents.get(element)
        while node is not None and host is None:
            host = node if node.tag == "rede" else None
            node = parents.get(node)
        key = (host.get("id") if host is not None else f"N{ordinal}", tag)
        entry = listed.get(key)
        where = f"{sitting} {key[0]} <name>{tag}</name>"
        if chair_tag(tag, chairs):
            if entry is None:
                last_chair = tag
                continue
            # Only reviewed data makes a chair label a speaker (20/196 Özoğuz), and only
            # where another person chairs: the last chair label before it names someone
            # else. The guarantee is partial: a mis-keyed entry on the first label after
            # another person's (a handover) still passes; the 806-file parse diff covers it.
            # A surname split or misspelled any other way, or followed by stray punctuation
            # without a colon ("Pau –" gives the key "–", "Pau." gives "petra"), still
            # passes; no held label does either.
            if last_chair is None or same_chair(last_chair, tag):
                raise reviewed_units.ReviewedUnitsError(
                    f"scripts/reviewed_units.json: {where}: the label is the chair's own here "
                    f"(the last chair label before it is {last_chair!r}); an entry names a presidium label only where "
                    "another person chairs, so the entry is stale or misapplied")
        if entry is None:
            if host is None:
                raise UnlistedNameSpeakerError(f"{where}: a speaker printed as <name> outside any <rede> has no entry in "
                                 "scripts/reviewed_units.json (ADR 0004)")
            element.set("unreviewed_name", tag)
            continue
        matched.add(key)
        kind = entry["kind"]
        if kind not in (NAME_KINDS_IN_REDE if host is not None else NAME_KINDS_OUTSIDE):
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {where}: a {kind} entry cannot stand "
                + ("inside a <rede>" if host is not None else "outside any <rede>"))
        top = next((node for node in (parents.get(element), parents.get(parents.get(element)))
                    if node is not None and node.tag == "tagesordnungspunkt"), None)
        if kind == "name_remark":
            continue
        if kind == "name_procedural":
            diagnostics.setdefault(id(top), []).append({
                "source_rede_id": key[0] if host is not None else None, "marker_ordinal": ordinal,
                "speaker": {"xml_redner_id": None, "display_name": tag}, "text": clean_text(" ".join(turn_after(element))),
                "evidence": "procedural (reviewed <name> speaker): " + entry["reason"], "treatment": "procedural"})
            continue
        if kind == "name_ansprache":
            parent = parents[element]
            paragraphs = turn_after(element)
            unit = ansprachen.get((id(parent), tag))
            if unit is None:
                ansprachen[(id(parent), tag)] = contribution_unit(
                    speech_kinds.ANSPRACHE, f"N{ordinal}", None, 0, {"xml_redner_id": None, "display_name": tag},
                    paragraphs, None)
            else:
                ansprachen[(id(parent), tag)] = contribution_unit(
                    speech_kinds.ANSPRACHE, unit["rede_id"], None, 0, unit["speaker"], unit["paragraphs"] + paragraphs, None)
            continue
        redner_id = entry["redner_id"]
        if kind == "name_own_words":
            owner = redner_key(host.find("./p[@klasse='redner']/redner"))
            if owner != redner_id:
                raise reviewed_units.ReviewedUnitsError(
                    f"scripts/reviewed_units.json: {where}: own words of Redner-ID {redner_id}, "
                    f"but the <rede> is owned by {owner}; the entry is stale or misapplied")
        marker = name_tag_marker(tag, redner_id, element.tail)
        if kind == "name_rede":
            marker.find("redner").set("listed_kind", "rede")
        elif kind in NAME_KIND_CONTRIBUTION:
            marker.find("redner").set("listed_kind", NAME_KIND_CONTRIBUTION[kind])
        parent = parents[element]
        parent.insert(list(parent).index(element), marker)
        parent.remove(element)
        parents[marker] = parent
        if kind == "name_rede" and host is None:
            if parent.tag != "tagesordnungspunkt":
                raise reviewed_units.ReviewedUnitsError(
                    f"scripts/reviewed_units.json: {where}: a Rede outside any <rede> must stand in a TOP, not <{parent.tag}>")
            wraps.append((marker, f"N{ordinal}"))
    for marker, rid in wraps:
        parent = parents[marker]
        children = list(parent)
        start = children.index(marker)
        end = next((index for index in range(start + 1, len(children))
                    if children[index].tag in ("name", "rede") or children[index].get("klasse") == protocol_text.KLASSE_REDNER
                    or label_paragraph(children[index])), len(children))
        rede = ET.Element("rede", {"id": rid})
        for moved in children[start:end]:
            parent.remove(moved)
            rede.append(moved)
        parent.insert(start, rede)
        created.add(rid)
    stale = sorted(set(listed) - matched)
    if stale:
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} lists " + "; ".join(f"{rid} <name>{tag}</name>" for rid, tag in stale)
            + ", which no speaker printed as <name> in this sitting's XML matches; the entry is stale or misapplied")
    return diagnostics, list(ansprachen.values())


#: A speaker marker standing directly in its parent.
SPEAKER_MARKER = f"p[@klasse='{protocol_text.KLASSE_REDNER}']"
#: The Beitrag kinds a listed loose marker must be given by the rules.
LOOSE_KIND_CONTRIBUTION = {
    "loose_zwischenfrage": speech_kinds.ZWISCHENFRAGE,
    "loose_befragung_frage": speech_kinds.BEFRAGUNG_FRAGE,
    "loose_befragung_antwort": speech_kinds.BEFRAGUNG_ANTWORT,
}
#: What to do when a sitting is refused for an unlisted loose marker: a re-fetch
#: returns the same XML.
UNLISTED_LOOSE_MARKER_FIX = ("list the marker in scripts/reviewed_units.json with a loose_* kind, rede_id M<ordinal> "
                             "in a TOP or B<ordinal> in <sitzungsbeginn> "
                             "(ADR 0004, docs/plans/loose-speaker-markers.md), then re-run")


class UnlistedLooseMarkerError(ValueError):
    """A speaker marker standing directly in a TOP that is not a Fragestunde or
    in ``<sitzungsbeginn>``, outside any ``<rede>``, with no reviewed entry: no rule reads it and there is
    no unit to withhold, so the sitting is refused (``UNLISTED_LOOSE_MARKER_FIX``)."""


def loose_marker_keys(root: ET.Element) -> dict[int, str]:
    """The key a reviewed entry names each speaker marker outside any ``<rede>``
    by, by ``id()`` of the element. ``M<ordinal>``: its 1-based position among
    the markers standing directly in the sitting's TOPs, Fragestunde TOPs
    included. ``B<ordinal>``: among those standing directly in the first
    ``<sitzungsbeginn>``, the one ``adopt_opening_debate`` reads, counted apart so neither renumbers the other. Read
    before any tree edit. A marker of the Sitzungsverlauf outside these and
    outside any ``<rede>`` is a shape no source has shown: refused
    (``ValueError``), never dropped."""
    keys: dict[int, str] = {}
    tops = root.findall("./sitzungsverlauf/tagesordnungspunkt")
    for letter, parents in (("M", tops), ("B", root.findall("./sitzungsverlauf/sitzungsbeginn")[:1])):
        markers = (marker for parent in parents for marker in parent.findall(SPEAKER_MARKER))
        keys.update((id(marker), f"{letter}{ordinal}") for ordinal, marker in enumerate(markers, 1))
    verlauf = root.find("sitzungsverlauf")
    if verlauf is not None:
        read = {id(marker) for rede in verlauf.iter("rede") for marker in rede.iter("p")}
        for marker in verlauf.iter("p"):
            if marker.get("klasse") == protocol_text.KLASSE_REDNER and id(marker) not in keys and id(marker) not in read:
                raise ValueError(f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}: the speaker marker "
                                 f"{clean_text(elem_text(marker))!r} stands outside any <rede>, TOP and first <sitzungsbeginn>; "
                                 "no rule reads it")
    return keys


def adopt_opening_debate(root: ET.Element, keys: dict[int, str], listed: dict[str, dict[str, str]],
                         matched: set[str], rid_pages: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """ADR 0004 (amendment of 2026-12-17): WP 18 to 20 print what Abgeordnete say
    before the first Tagesordnungspunkt, mostly a debate zur Geschäftsordnung on
    the day's agenda, in ``<sitzungsbeginn>`` with no ``<rede>`` around it.

    The stretch from the first to the last turn listed with ``attach`` ``wrap``
    moves into a TOP of its own right after ``<sitzungsbeginn>``, under the
    ``item`` its ``loose_rede`` entries name and marked ``top_source``;
    ``mark_loose_markers`` then places the turns in it as in any TOP. The chair's
    words before and after stay, so no heading read out there becomes the item's.
    Each Rede's page goes into ``rid_pages``. A marker listed as going nowhere
    stays in ``<sitzungsbeginn>``, unless it stands inside that stretch.

    Runs after ``mark_name_speakers``, whose ordinals count in document order.
    An unlisted marker refuses the sitting (``UnlistedLooseMarkerError``). Returns
    the diagnostics of the procedural turns that stay.
    """
    beginn = root.find("./sitzungsverlauf/sitzungsbeginn")
    found = [marker for marker in beginn.findall(SPEAKER_MARKER) if id(marker) in keys] if beginn is not None else []
    if not found:
        return []
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    children = list(beginn)
    entries = [(marker, loose_marker_entry(marker, keys[id(marker)], listed, f"{sitting} <sitzungsbeginn>")) for marker in found]
    wrapped = [children.index(marker) for marker, entry in entries if entry["attach"] != "none"]
    stretch = children[wrapped[0]:loose_turn_end(children, wrapped[-1])] if wrapped else []
    if stretch:
        items = {entry["item"] for _, entry in entries if entry["kind"] == "loose_rede"}
        if len(items) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting}: the Reden before the first Tagesordnungspunkt go under one item, "
                f"not {', '.join(sorted(items)) or 'none'}")
        top = ET.Element("tagesordnungspunkt", {"top-id": items.pop(), "top_source": "reviewed"})
        for element in stretch:
            beginn.remove(element)
            top.append(element)
        verlauf = root.find("sitzungsverlauf")
        verlauf.insert(list(verlauf).index(beginn) + 1, top)
    diagnostics: list[dict[str, Any]] = []
    moved = {id(element) for element in stretch}
    for marker, entry in entries:
        if entry["kind"] == "loose_rede":
            page = reviewed_units.PAGE_RE.fullmatch(entry["page"])
            rid_pages[entry["rede_id"]] = {"page": int(page.group(1)), "quadrant": page.group(2)}
        if id(marker) in moved:
            continue
        matched.add(entry["rede_id"])
        if entry["kind"] == "loose_procedural":
            diagnostics.append(loose_procedural_diagnostic(children, marker, entry))
    return diagnostics


def loose_turn_end(children: list[ET.Element], index: int) -> int:
    """Where the turn of the speaker marker at ``index`` ends: at the next
    ``<name>``, ``<rede>`` or speaker marker."""
    end = index + 1
    while end < len(children) and not (
            children[end].tag in ("name", "rede")
            or (children[end].tag == "p" and children[end].get("klasse") == protocol_text.KLASSE_REDNER)):
        end += 1
    return end


def loose_marker_entry(marker: ET.Element, rid: str, listed: dict[str, dict[str, str]], where: str) -> dict[str, str]:
    """The reviewed entry of a speaker marker outside any ``<rede>``, whose
    Redner-ID must be the printed one."""
    entry = listed.get(rid)
    where = f"{where} {rid} {clean_text(elem_text(marker))!r}"
    if entry is None:
        raise UnlistedLooseMarkerError(f"{where}: a speaker marker outside any <rede> has no entry in "
                                       "scripts/reviewed_units.json (ADR 0004)")
    printed = (marker.find("redner").get("id") if marker.find("redner") is not None else None) or ""
    if entry["redner_id"] != printed:
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {where}: listed with Redner-ID {entry['redner_id']}, but the marker prints "
            f"{printed or 'none'}; the entry is stale or misapplied")
    return entry


def loose_procedural_diagnostic(children: list[ET.Element], marker: ET.Element, entry: dict[str, str]) -> dict[str, Any]:
    index = children.index(marker)
    paragraphs = [elem_text(c) for c in children[index + 1:loose_turn_end(children, index)] if c.tag == "p" and elem_text(c)]
    return {"source_rede_id": None, "marker_ordinal": int(entry["rede_id"][1:]),
            "speaker": parse_redner(marker.find("redner")), "text": clean_text(" ".join(paragraphs)),
            "evidence": "procedural (reviewed marker outside any <rede>): " + entry["reason"],
            "treatment": "procedural"}


def mark_loose_markers(top: ET.Element, formats: frozenset[str], keys: dict[int, str],
                       listed: dict[str, dict[str, str]], matched: set[str], sitting: str,
                       created: set[str]) -> list[dict[str, Any]]:
    """ADR 0004 (amendment of 2026-11-22 on markers outside any ``<rede>``):
    place each speaker marker that stands directly in a TOP that is not a
    Fragestunde, outside any ``<rede>``, by its entry in
    ``scripts/reviewed_units.json`` (``docs/plans/loose-speaker-markers.md``).

    Markers between two ``<rede>`` elements form a run, and a run's turns go
    to one place. ``wrap``: each ``loose_rede`` marker opens ``<rede
    id="M<ordinal>">`` (``B<ordinal>`` in an item ``adopt_opening_debate`` made), which holds everything up to the next ``loose_rede``
    marker; the last ends after the run's last turn, so the chair text that
    follows stays in the TOP. ``prev``: the run up to its last turn moves to
    the end of the ``<rede>`` before it, with the chair text in it. ``next``:
    only the run's turns move, to the start of the ``<rede>`` after it; the
    chair text stays in the TOP, where the rules read an announcement such as
    a Kurzintervention's (20/9). A Beitrag kind's marker carries
    ``listed_kind``, which the rules must confirm; own words must be the Rede
    owner's. A marker of a kind that goes nowhere (``attach`` ``none``) stays
    where it is, read by nothing, even inside a run that moves:
    ``loose_procedural`` becomes a diagnostic, Sitzungsleitung and a remark
    nothing.

    An unlisted marker refuses the sitting (``UnlistedLooseMarkerError``); an
    entry whose Redner-ID, kind or attachment does not fit stops the run
    (``ReviewedUnitsError``). Returns the procedural diagnostics.
    """
    if speech_kinds.FRAGESTUNDE in formats:
        return []
    children = list(top)
    found = [(index, child) for index, child in enumerate(children) if id(child) in keys]
    if not found:
        return []
    diagnostics: list[dict[str, Any]] = []

    def turn_end(index: int) -> int:
        return loose_turn_end(children, index)

    def owner_id(rede: ET.Element) -> str | None:
        first = rede.find("./p[@klasse='redner']/redner")
        return first.get("id") if first is not None else None

    runs: list[list[tuple[int, ET.Element, dict[str, str]]]] = []
    previous_rede = -1
    for index, marker in found:
        rid = keys[id(marker)]
        entry = loose_marker_entry(marker, rid, listed, f"{sitting} {top.get('top-id')}")
        matched.add(rid)
        last_rede = max((i for i in range(index) if children[i].tag == "rede"), default=-1)
        if not runs or last_rede != previous_rede:
            runs.append([])
        previous_rede = last_rede
        runs[-1].append((index, marker, entry))

    moves: list[tuple[list[ET.Element], ET.Element | None, str]] = []
    staying: set[int] = set()
    for _, marker, entry in (item for run in runs for item in run):
        if entry["attach"] == "none":
            index = children.index(marker)
            staying.update(id(element) for element in children[index:turn_end(index)])
            if entry["kind"] == "loose_procedural":
                diagnostics.append(loose_procedural_diagnostic(children, marker, entry))
    for run in (r for r in ([item for item in run if item[2]["attach"] != "none"] for run in runs) if r):
        attaches = {entry["attach"] for _, _, entry in run}
        where = f"scripts/reviewed_units.json: {sitting} {top.get('top-id')} {', '.join(e['rede_id'] for _, _, e in run)}"
        if len(attaches) != 1:
            raise reviewed_units.ReviewedUnitsError(f"{where}: one run of markers outside any <rede> goes to one place, "
                                                    f"not {', '.join(sorted(attaches))}")
        attach = attaches.pop()
        for _, marker, entry in run:
            if entry["kind"] in LOOSE_KIND_CONTRIBUTION:
                marker.find("redner").set("listed_kind", LOOSE_KIND_CONTRIBUTION[entry["kind"]])
        first, last = run[0][0], turn_end(run[-1][0])
        if attach == "wrap":
            if run[0][2]["kind"] != "loose_rede":
                raise reviewed_units.ReviewedUnitsError(f"{where}: a wrapped run opens with a loose_rede marker")
            opens = [index for index, _, entry in run if entry["kind"] == "loose_rede"]
            for start, end in zip(opens, opens[1:] + [last]):
                owner = children[start].find("redner").get("id")
                for index, _, entry in run:
                    if start <= index < end and entry["kind"] == "loose_own_words" and entry["redner_id"] != owner:
                        raise reviewed_units.ReviewedUnitsError(
                            f"{where}: {entry['rede_id']} is listed as own words, but the Rede it joins is {owner}'s")
                moves.append((children[start:end], None, keys[id(children[start])]))
        elif attach == "prev":
            host = children[first - 1] if first and children[first - 1].tag == "rede" else None
            start = max((i for i in range(first) if children[i].tag == "rede"), default=-1) + 1
            if host is None and start > 0:
                host = children[start - 1]
            if host is None:
                raise reviewed_units.ReviewedUnitsError(f"{where}: attach prev, but no <rede> precedes the run")
            for _, _, entry in run:
                if entry["kind"] == "loose_own_words" and entry["redner_id"] != owner_id(host):
                    raise reviewed_units.ReviewedUnitsError(
                        f"{where}: {entry['rede_id']} is listed as own words, but the <rede> before is {owner_id(host)}'s")
            moves.append((children[start:last], host, "end"))
        else:
            end = next((i for i in range(last, len(children)) if children[i].tag == "rede"), None)
            if end is None:
                raise reviewed_units.ReviewedUnitsError(f"{where}: attach next, but no <rede> follows the run")
            host = children[end]
            if run[0][2]["redner_id"] != owner_id(host):
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: the run opens with {run[0][2]['redner_id']}, but the <rede> after is {owner_id(host)}'s; "
                    "a moved run must open with the owner's words")
            for _, _, entry in run:
                if entry["kind"] == "loose_own_words" and entry["redner_id"] != owner_id(host):
                    raise reviewed_units.ReviewedUnitsError(
                        f"{where}: {entry['rede_id']} is listed as own words, but the <rede> after is {owner_id(host)}'s")
            moves.append(([element for index, _, _ in run for element in children[index:turn_end(index)]], host, "start"))
    for moved, host, place in moves:
        moved = [element for element in moved if id(element) not in staying]
        if host is None:
            rede = ET.Element("rede", {"id": place})
            top.insert(list(top).index(moved[0]), rede)
            created.add(place)
        for element in moved:
            top.remove(element)
        if host is None:
            rede.extend(moved)
        elif place == "end":
            host.extend(moved)
        else:
            for offset, element in enumerate(moved):
                host.insert(offset, element)
    return diagnostics


def mark_presidium_fraktionsreden(root: ET.Element) -> None:
    """ADR 0004: a Vizepräsident(in) who owns a ``<rede>`` and is printed with a
    ``<fraktion>`` gives that Fraktion's Rede (18/46 Pau). The presidium
    ``<rolle>`` is removed from the owner's markers in that ``<rede>``, so the
    Rede reads as an MdB's. Without a Fraktion (18/245), and for the Präsident
    and Alterspräsident, the role stays: the ``<rede>`` needs a reviewed kind
    (``mark_reviewed_units``) or refuses its sitting. A listed ``<rede>`` keeps
    its role for the card.
    """
    for rede in root.iter("rede"):
        first = rede.find("./p[@klasse='redner']/redner")
        if rede.get("reviewed_kind") or first is None or not child_text(first.find("name"), "fraktion"):
            continue
        role = first.find("name/rolle")
        if role is None or not VIZEPRAESIDIUM_ROLE.fullmatch(re.sub(r"\s+", "", child_text(role, "rolle_lang"))):
            continue
        own = redner_key(first)
        for redner in rede.iter("redner"):
            name = redner.find("name")
            if redner_key(redner) == own and name is not None and name.find("rolle") is not None:
                name.remove(name.find("rolle"))


_CHANGE_OF_CHAIR = re.compile(r"Sitzungsleitung|Sitzungsvorsitz|\bVorsitz\b|\bPräsidium\b")


def mark_presidium_askers(root: ET.Element) -> None:
    """ADR 0004 (18/113, 18/96): a Vizepräsident(in) printed with a ``<fraktion>`` at a
    marker inside another person's ``<rede>`` asks as an MdB when the person in the chair
    has just given them the floor ("Frau Pau."): the ``<name>`` of somebody else stands
    between the turn before and theirs, and the words under it hold their surname and
    announce no change of chair ("Frau Pau übernimmt jetzt die Sitzungsleitung"). The
    presidium ``<rolle>`` is removed, as from a Fraktionsrede. Any other such marker is
    the chair's: they preside (18/82 Pau), or take over the chair, which the XML can leave
    unprinted (18/60 Singhammer), so that the last chair names somebody else proves nothing."""
    for rede in root.iterfind("sitzungsverlauf//rede"):
        own = redner_key(rede.find("./p[@klasse='redner']/redner"))
        chair, words = "", ""
        for child in rede:
            if child.tag == "name":
                chair, words = name_tag(child), ""
            elif child.tag == "p" and child.get("klasse") != protocol_text.KLASSE_REDNER:
                words += " " + elem_text(child)
            elif child.tag == "p":
                redner = child.find("redner")
                name = redner.find("name") if redner is not None else None
                role = name.find("rolle") if name is not None else None
                last = child_text(name, "nachname") if name is not None else ""
                if (chair and last and role is not None and redner_key(redner) not in (own, None) and child_text(name, "fraktion")
                        and VIZEPRAESIDIUM_ROLE.fullmatch(re.sub(r"\s+", "", child_text(role, "rolle_lang")))
                        and NAME_TAG_CHAIR_ROLE.match(chair) and not same_chair(chair, last)
                        and re.search(rf"(?<![\w-]){re.escape(last)}(?![\w-])", words)
                        and not _CHANGE_OF_CHAIR.search(words)):
                    name.remove(role)
                chair, words = "", ""


def mark_presidium_markers_outside_reden(root: ET.Element) -> None:
    """ADR 0004 (18/62, 18/90): a Vizepräsident(in) printed with a ``<fraktion>``
    at a marker outside any ``<rede>``, which a Fragestunde reads and, in any other
    TOP, the reviewed ``loose_*`` entry of ``mark_loose_markers`` places. When the
    last chair ``<name>`` before the marker ends with their first and last name,
    they chair and the marker is Sitzungsleitung: it is marked
    ``sitzungsleitung="1"`` (18/62 Singhammer). Otherwise they ask as an MdB, and
    the presidium ``<rolle>`` is removed so the turn reads as their Fraktion's
    (Pau's Nachfragen). The Präsident, the Alterspräsident and a marker without a
    Fraktion keep their role, which no Sprechrolle rule maps.
    """
    verlauf = root.find("sitzungsverlauf")
    if verlauf is None:
        return
    outside = {id(marker) for top in verlauf.iter("tagesordnungspunkt") for marker in top.findall("p[@klasse='redner']")}
    chair = ""
    for elem in verlauf.iter():
        if elem.tag == "name" and elem.find("nachname") is None:
            chair = elem_text(elem)
        if id(elem) not in outside:
            continue
        redner = elem.find("redner")
        name = redner.find("name") if redner is not None else None
        role = name.find("rolle") if name is not None else None
        if (role is None or not child_text(name, "fraktion")
                or not VIZEPRAESIDIUM_ROLE.fullmatch(re.sub(r"\s+", "", child_text(role, "rolle_lang")))):
            continue
        full = clean_text(f"{child_text(name, 'vorname') or ''} {child_text(name, 'nachname') or ''}")
        if full and re.search(rf"(?<![\w-]){re.escape(full)}\s*:?$", chair):
            redner.set("sitzungsleitung", "1")
        else:
            name.remove(role)


#: What the parser says about an item the XML does not print as it stands: how the item came
#: about, the label the XML gave a renamed one, and the Rede a split one opens with.
TOP_MARKS = ("top_source", "source_top_id", "section_rede_id")
#: How the label of an item the chair calls by number starts. "Zusatztagesordnungspunkt" is what
#: some sittings of Wahlperiode 18 name a Zusatzpunkt (18/89).
CALLED_ITEM_LABELS = ("Tagesordnungspunkt", "Zusatzpunkt", "Zusatztagesordnungspunkt")


def adopt_reden_outside_tops(root: ET.Element) -> None:
    """18/49, 18/44 and 18/89 print Reden directly under ``<sitzungsverlauf>``: the source
    lost the ``<tagesordnungspunkt>`` around them. The Inhaltsverzeichnis still names
    each one's item ("Einzelplan 06", "Zur Geschäftsordnung"), the labels other sittings
    use as ``top-id``. Each run under one Inhaltsverzeichnis label is wrapped in place
    under that label and marked ``top_source``; a TOP the chair called in
    ``<sitzungsbeginn>`` moves in with the run after it. A Rede with no entry, one
    listed under two different titles, or one after any other element is a shape no
    source has shown yet: refused, never placed by guess. ``top_source`` is the parser's mark, so a source element carrying
    it loses it first.
    """
    verlauf = root.find("sitzungsverlauf")
    if verlauf is None:
        return
    for element in verlauf.iter():
        for mark in TOP_MARKS:
            element.attrib.pop(mark, None)
    if verlauf.find("rede") is None:
        return
    blocks: dict[str, list[ET.Element]] = {}
    for block in root.findall("./vorspann/inhaltsverzeichnis/ivz-block"):
        for xref in block.findall(".//xref"):
            if xref.get("rid") and block not in blocks.setdefault(xref.get("rid"), []):
                blocks[xref.get("rid")].append(block)
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    arranged: list[ET.Element] = []
    before: ET.Element | None = None  # the first source element other than <sitzungsbeginn>
    open_label = None
    for child in list(verlauf):
        verlauf.remove(child)
        if child.tag != "rede":
            arranged.append(child)
            if before is None and child.tag != "sitzungsbeginn":
                before = child
            open_label = None
            continue
        rid = child.get("id")
        if before is not None:
            what = "a TOP" if before.tag == "tagesordnungspunkt" else f"a <{before.tag}> element"
            raise ValueError(f"{sitting}: Rede {rid} stands outside any TOP, after {what}")
        labels = {toc_block_label(block) for block in blocks.get(rid, [])} - {""}
        if len(labels) > 1:
            raise ValueError(f"{sitting}: Rede {rid} stands outside any TOP and two Inhaltsverzeichnis titles list it: "
                             + ", ".join(sorted(labels)))
        title = next(iter(labels), "")
        if not title:
            raise ValueError(f"{sitting}: Rede {rid} stands outside any TOP, with no Inhaltsverzeichnis entry")
        if title != open_label:
            top = ET.Element("tagesordnungspunkt", {"top-id": title, "top_source": "inhaltsverzeichnis"})
            if arranged and arranged[-1].tag == "sitzungsbeginn" and title.startswith(CALLED_ITEM_LABELS):
                for paragraph in arranged[-1].findall("p"):
                    if (paragraph.get("klasse") or "").startswith("T_"):
                        arranged[-1].remove(paragraph)
                        top.append(paragraph)
            arranged.append(top)
            open_label = title
        arranged[-1].append(child)
    verlauf.extend(arranged)


#: A chair's sentence, which the source can print in the class of a heading line (18/122).
CHAIR_CALL = re.compile(r"(?:Liebe Kolleginnen und Kollegen, )?(?:ich rufe|wir kommen)\b", re.IGNORECASE)


def split_sections(root: ET.Element, entries: list[dict[str, str]], sitting: str, created: set[str]) -> None:
    """Give each debate of a ``<tagesordnungspunkt>`` that holds several an item of its own
    (docs/source-errors.md E25), by the sitting's ``section`` entries
    (``scripts/reviewed_units.json``): 18/30 files the budget debates of two ministries and
    the EUFOR RCA debate under "Einzelplan 15".

    An entry names the first Rede of a debate. The debate begins at the paragraph that opens
    with the entry's words, after the last word of the Rede before: the chair's call, which
    the XML prints at the end of that ``<rede>``, or a paragraph that stands loose in the
    section. Everything from there on moves, in document order, into a new
    ``<tagesordnungspunkt>`` marked ``top_source="section"``, or to the front of the next one
    where that bears the same label and prints no heading: the XML cut one debate in two
    (19/4). A chair's sentence printed as a heading line there is none (18/122). An entry without such words
    renames the section its Rede opens; ``source_top_id`` keeps the label of the XML, by which
    a replay finds the item (``replay_top_map``).

    Runs after every pass that counts positions in the source. An entry whose Rede, owner or
    words the sitting does not hold is stale and stops the run."""
    for entry in entries:
        rede_id = entry["rede_id"]
        where = f"scripts/reviewed_units.json: {sitting} {rede_id} ({entry['kind']})"
        top = next((top for top in root.findall("./sitzungsverlauf/tagesordnungspunkt")
                    if any(rede.get("id") in (rede_id, rede_id.partition(":")[0]) for rede in top.findall("rede"))), None)
        if top is not None:
            split_nested_reden(top, created)  # a debate can open with a Rede printed inside the one before it
        children = list(top) if top is not None else []
        at = next((n for n, child in enumerate(children) if child.tag == "rede" and child.get("id") == rede_id), None)
        if at is None:
            raise reviewed_units.ReviewedUnitsError(f"{where}: no Rede of a TOP has this id; the entry is stale or misapplied")
        first = children[at].find("./p[@klasse='redner']/redner")
        owner = derive.first_redner_id(first.get("id")) if first is not None else None
        if owner != entry["redner_id"]:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: owned by Redner-ID {owner}, the entry says {entry['redner_id']}; the entry is stale or misapplied")
        before = next((n for n in range(at - 1, -1, -1) if children[n].tag == "rede"), None)
        if not entry["begins"]:
            if before is not None:
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: without begins the entry renames the section its Rede opens, and "
                    f"{children[before].get('id')} stands before it; the entry is stale or misapplied")
            top.set("source_top_id", top.get("top-id") or "")
            top.set("top-id", entry["item"])
            continue
        last = list(children[before]) if before is not None else []
        owned = max((n for n, child in enumerate(last) if child.tag == "p" and child.get("klasse") == "redner"), default=-1)
        chair = next((n for n in range(owned + 1, len(last)) if last[n].tag == "name"), len(last))
        stretch = last[chair + 1:] + children[(before + 1 if before is not None else 0):at]
        opens = [n for n, child in enumerate(stretch) if child.tag == "p" and elem_text(child).startswith(entry["begins"])]
        if len(opens) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: {len(opens)} paragraphs between this Rede and the one before it begin with {entry['begins']!r}, "
                "not one; the entry is stale or misapplied")
        verlauf = root.find("sitzungsverlauf")
        place = list(verlauf).index(top) + 1
        after = verlauf[place] if place < len(verlauf) else None
        section = ET.Element("tagesordnungspunkt", {"top-id": entry["item"], "top_source": "section", "section_rede_id": rede_id})
        parents = {id(child): parent for parent in (top, children[before] if before is not None else None)
                   if parent is not None for child in parent}
        for child in stretch[opens[0]:] + children[at:]:
            parents[id(child)].remove(child)
            section.append(child)
            if child.tag == "p" and (child.get("klasse") or "").startswith("T_") and CHAIR_CALL.match(elem_text(child)):
                child.set("klasse", "J")
        if (after is not None and after.tag == "tagesordnungspunkt" and after.get("top-id") == entry["item"]
                and not heading_paragraphs(after)):
            for n, child in enumerate(list(section)):  # the source cut one debate in two (19/4)
                after.insert(n, child)
            after.set("section_rede_id", rede_id)
        else:
            verlauf.insert(place, section)


def called_by(top: ET.Element, call: ET.Element | None) -> bool:
    """Whether a paragraph names the item by its kind and number, as the chair calls it: "die Zusatzpunkte 7 bis 9",
    "Tagesordnungspunkte 1 a und 1 b", "unserer Haushaltsberatungen – Tagesordnungspunkt 1 –"."""
    label = re.fullmatch(r"(Tagesordnungspunkt|Zusatz(?:tagesordnungs)?punkt) (\d+)", clean_text(top.get("top-id")))
    if call is None or call.tag != "p" or label is None:
        return False
    kind = "Tagesordnungspunkt" if label[1] == "Tagesordnungspunkt" else "Zusatz(?:tagesordnungs)?punkt"
    return re.search(rf"\b{kind}(?:en?)? {label[2]}(?!\w|[.]\d)", elem_text(call)) is not None


def heading_runs(parent: ET.Element) -> list[tuple[ET.Element | None, list[ET.Element]]]:
    """Each unbroken run of ``T_`` <p> among the children that holds a heading line, with the element before it.
    An <a>, which marks a page, breaks none."""
    runs: list[tuple[ET.Element | None, list[ET.Element]]] = []
    before, run = None, []
    for child in [child for child in parent if child.tag != "a"] + [None]:
        if child is not None and child.tag == "p" and (child.get("klasse") or "").startswith("T_"):
            run.append(child)
            continue
        if heading_lines(_printed_lines(run)):
            runs.append((before, run))
        before, run = child, []
    return runs


def restore_cut_headings(root: ET.Element) -> set[int]:
    """Move heading lines the source prints outside their item (docs/source-errors.md E23) into it, and return the
    items (``id`` of the element) that got some. The chair's call right before the lines says whose they are.

    In <sitzungsbeginn>: the heading of the one item of that kind and number that has none, which can be the last of
    the day (the last round of a budget reading, 18/122). At the end of the last <rede> before an item: its opening
    line, up to the last word of that <rede> (18/46). The source prints it as the line of a Zusatzpunkt, also "32 a)";
    here it is the item's own, so it takes the class of a first-level heading, else ``heading_lines`` would leave it out
    beside the title. So does each later line of that class in the item, the opening line of a motion called with it. In 18/33 the chair calls Zusatzpunkt 12 "Tagesordnungspunkt 12", and the line itself says "ZP 12".

    Runs after ``split_sections``, which makes and names items."""
    restored: set[int] = set()
    tops = root.findall("./sitzungsverlauf/tagesordnungspunkt")
    for beginn in root.findall("./sitzungsverlauf/sitzungsbeginn"):
        for call, run in heading_runs(beginn):
            without = [top for top in tops if called_by(top, call) and not heading_lines(heading_paragraphs(top))]
            if len(without) == 1:
                move_to_front(run, beginn, without[0])
                restored.add(id(without[0]))
    for previous, top in zip(tops, tops[1:]):
        last = next((child for child in reversed(previous) if child.tag != "a"), None)
        runs = heading_runs(last) if last is not None and last.tag == "rede" else []
        if not runs:
            continue
        call, run = runs[-1]
        printed = re.match(r"ZP (\d+)\b", elem_text(run[0]))
        zusatzpunkt = printed and re.fullmatch(rf"Zusatz(?:tagesordnungs)?punkt {printed[1]}", clean_text(top.get("top-id")))
        if run[-1] is next(child for child in reversed(last) if child.tag != "a") and (zusatzpunkt or called_by(top, call)):
            move_to_front(run, last, top)
            restored.add(id(top))
            for paragraph in top.findall("p"):  # its later opening lines too: 18/82 calls the motions of two Fraktionen together
                if paragraph.get("klasse") == "T_ZP_NaS":
                    paragraph.set("klasse", "T_NaS")
    return restored


def move_to_front(run: list[ET.Element], parent: ET.Element, top: ET.Element) -> None:
    for n, paragraph in enumerate(run):
        parent.remove(paragraph)
        top.insert(n, paragraph)


def toc_block_label(block: ET.Element) -> str:
    """The item an Inhaltsverzeichnis block names, as a ``top-id``: its title, a
    title broken with "-" joined to its ``A_TOP`` continuation, without the colon."""
    title = elem_text(block.find("ivz-block-titel"))
    if title.endswith("-"):
        title = title[:-1] + elem_text(block.find("p[@klasse='A_TOP']"))
    return title.rstrip(": ")


def presidium_marker(redner: ET.Element | None) -> bool:
    if redner is not None and redner.get("sitzungsleitung") == "1":
        return True
    return redner is not None and bool(SITZUNGSLEITUNG_ROLE.fullmatch(re.sub(r"\s+", "", parse_redner(redner).get("role") or "")))


def split_nested_reden(top: ET.Element, created: set[str] | None = None) -> None:
    """6c: WP 18/19 can print a whole Rede inside the previous ``<rede>``.

    When the chair gives that speaker the floor in the form of the Rednerliste
    and the turn opens with a salutation, the turn and everything after it
    becomes a Rede of its own, ``<outer id>:<marker>``; the outer Rede ends at
    the marker. The tree is changed in place. ``created``, when given, receives
    the id of each part made, so the reconciliation can require a status for it.
    """
    work = list(top.findall("rede"))
    while work:
        rede = work.pop(0)
        rid = rede.get("id")
        if not rid:
            continue
        own = redner_key(rede.find("./p[@klasse='redner']/redner"))
        # In a listed Sitzungsleitung <rede> (ADR 0004) the owner's own words
        # are the chair's, so a Rede given the floor there splits off.
        owner_chairs = rede.get("reviewed_kind") == "sitzungsleitung"
        children = list(rede)
        marker = 0
        chair = None
        for index, child in enumerate(children):
            if child.tag == "name":
                chair = ""
                continue
            if child.tag != "p":
                continue
            if child.get("klasse") != protocol_text.KLASSE_REDNER:
                if chair is not None:
                    chair += " " + elem_text(child)
                continue
            marker += 1
            redner = child.find("redner")
            key = redner_key(redner)
            if (key not in (own, None) and presidium_marker(redner)) or (owner_chairs and key == own):
                chair = marker_words(child)
                continue
            last_name = (parse_redner(redner) or {}).get("last_name") or ""
            # A Rede printed under <name> (ADR 0004 amendment 2026-11-22) is
            # listed: it splits whatever words give the floor or open it.
            listed = key not in (own, None) and redner.get("listed_kind") == "rede"
            if listed or (key not in (own, None) and chair and last_name and NESTED_REDE_FLOOR.search(chair)
                          and not NESTED_REDE_NOT_FLOOR.search(chair)
                          and re.search(rf"(?<![\w-]){re.escape(last_name)}(?![\w-])", chair)):
                tail = marker_words(child)
                following = next((c for c in children[index + 1:] if c.tag == "p"), None)
                opening = tail or (elem_text(following) if following is not None and following.get("klasse") != protocol_text.KLASSE_REDNER else "")
                if listed or REDE_SALUTATION.match(opening):
                    split = ET.Element("rede", {"id": f"{rid}:{marker}"})
                    if created is not None:
                        created.add(split.get("id"))
                    for moved in children[index:]:
                        rede.remove(moved)
                        split.append(moved)
                    top.insert(list(top).index(rede) + 1, split)
                    work.insert(0, split)
                    break
            chair = None


def marker_words(marker: ET.Element) -> str:
    """What a speaker-marker paragraph prints after its label's colon: the tail of
    its ``<redner>`` and everything after it, inline elements (``<sub>``, a link)
    included. The colon is the first one in text outside those elements (the
    ``<redner>`` tail, or the tail of an element that interrupts the label, as in
    ``Name (<i>SPD</i>):``); a colon inside an element is no label colon."""
    redner = marker.find("redner")
    if redner is None:
        return ""
    # (text, outside): `outside` marks text a label can hold.
    parts = [(redner.tail or "", True)]
    for element in list(marker)[list(marker).index(redner) + 1:]:
        parts.append(("" if protocol_text.is_page_anchor(element) else "".join(protocol_text.printed_parts(element)), False))
        parts.append((element.tail or "", True))
    for index, (text, outside) in enumerate(parts):
        if outside and ":" in text:
            return clean_text("".join([text.partition(":")[2], *(part for part, _ in parts[index + 1:])]))
    return ""


def speech_segments(rede: ET.Element, *, inline: bool = False, all_speakers: bool = False) -> tuple[SpeechText, list[dict[str, Any]]]:
    """One source walk: own words and separate nested speaker segments.

    Marker ordinals count every speaker marker, including resumptions. The
    announcement field also carries explicit grant/acknowledgement evidence.
    Chair text and comments never become speaker text.
    """
    own = redner_key(rede.find("./p[@klasse='redner']/redner"))
    speaker: object = own
    paragraphs: list[str] = []
    nested: list[dict[str, Any]] = []
    segment = None
    unattributed = 0
    marker = 0
    chair_text = ""
    pending_nested_announcement = ""
    pending_nested_names = None
    # Carry refusals into classification even across empty speaker segments.
    grant_epoch = 0
    preceding_chair_text = ""
    refused = False
    pending_request = ""
    pending_factions = set()
    interrupted_request_pending = False
    floor_granted = False
    request_accepted = False
    declined_request = ""
    last_text = ""
    offer_open = False  # the chair offered a question and no MdB has taken it yet
    exchange = 0  # counts the chair's offers; one asker's turns within one are one Zwischenfrage
    consent_turn: list[str] | None = None  # the Redner's latest turn, if it followed an offer
    candidates = {asker_name(parse_redner(r)["last_name"]): r for r in rede.iter("redner")
                  if redner_key(r) != own and parse_redner(r).get("last_name")}

    candidate_keys = {name: {redner_key(r) for r in rede.iter("redner")
                             if redner_key(r) != own and asker_name(parse_redner(r).get("last_name")) == name}
                      for name in candidates}

    def recipients(context):
        questions = list(re.finditer(r"\b(?:Zwischenfragen?|Zwischenbemerkung|Frage(?:n|wunsch)?|Nachfrage|Rückfrage|Wortmeldung)\b", context, re.IGNORECASE))
        question = questions[0] if questions else None
        # Keep asker clauses on either side of the question, excluding its
        # addressee and unrelated chair addresses. A shortened compound surname
        # is safe only when it selects one structured candidate in this Rede.
        recipient_text = " ".join(speech_kinds._SENTENCE_END.split(context[q.end():])[0] for q in questions) if questions else speech_kinds._SENTENCE_END.split(context)[0]
        recipient_text = re.split(r"\ban (?:den|die) Abgeordnet", recipient_text, flags=re.IGNORECASE)[0]
        asker_context = re.split(r"\ban (?:den|die) Abgeordnet", context, flags=re.IGNORECASE)[0]
        names = set()
        for name, r in candidates.items():
            aliases = [name]
            short = name.split()[0]
            if short != name and short not in {"von", "van", "de", "zu", "zur", "zum"} and sum(len(candidate_keys[n]) for n in candidates if n.split()[0] == short) == 1:
                aliases.append(short)
            for alias in aliases:
                token = rf"(?<![\w-]){re.escape(alias)}(?![\w-])"
                if (re.search(token, recipient_text, re.IGNORECASE)
                    or re.search(token + r"[^.!?]{0,100}(?:gemeldet|würde[^.!?]{0,30}gerne?|hat die Möglichkeit)", asker_context, re.IGNORECASE)):
                    names.add(name)
        explicit_names = nested_grant_names(context) or set()
        if not question:
            explicit_names |= {name.split()[-1].casefold() for name in re.findall(
                r"\b(?:Herrn?|Frau|Kollegen?|Kollegin|Abgeordnete[nr]?)\s+(?:Dr\.\s+)?"
                r"([A-ZÄÖÜ][\wÄÖÜäöüß-]*(?:\s+[A-ZÄÖÜ][\wÄÖÜäöüß-]*)*)", recipient_text)}
        names |= {name for name in explicit_names
                  if not any((candidate.endswith(" " + name) or candidate.startswith(name + " ")) or speech_kinds._text(candidates[candidate].find("name/vorname")).casefold() == name
                             for candidate in names)
                  and name != speech_kinds._last_name(rede.find("./p[@klasse='redner']/redner")).casefold()}
        # A faction attached to a named asker does not grant its other members.
        factions = set()
        for clause in re.split(r"\bund (?:einmal|von|aus)\b", recipient_text, flags=re.IGNORECASE):
            if any(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", clause, re.IGNORECASE) for name in names):
                continue
            factions |= {derive.zusammenschluss(faction) for faction, pattern in speech_kinds.FRAKTION_WORDING.items()
                         if pattern.search(clause)}
        return names or None, factions

    flow = protocol_text.ParagraphFlow()
    for child in flow.walk(rede):
        if child.tag == "name":
            speaker, segment = _SITZUNGSLEITUNG, None
            chair_text = ""
        elif child.tag == "p":
            if child.get("klasse") == protocol_text.KLASSE_REDNER:
                marker += 1
                redner = child.find("redner")
                speaker, segment = redner_key(redner), None
                if speaker not in (own, None) and presidium_marker(redner):
                    # WP 18/19 prints the chair inside a member's Rede as a
                    # marker with a presidium role (ADR 0004): chair text, kept
                    # as a segment only for its procedural diagnostic.
                    speaker = _SITZUNGSLEITUNG
                    segment = {"speaker": parse_redner(redner), "marker": marker, "paragraphs": [],
                               "announcement": "", "sitzungsleitung": True}
                    nested.append(segment)
                if speaker == own:
                    preceding_chair_text = chair_text
                    consent_turn = [] if offer_open else None
                if speaker != own and speaker is not _SITZUNGSLEITUNG:
                    if speaker is not None:
                        candidate = parse_redner(redner)
                        named_in_grant = (candidate.get("last_name") and pending_nested_names
                                          and asker_name(candidate["last_name"]) in pending_nested_names)
                        faction_matches = derive.zusammenschluss(candidate.get("fraktion")) in pending_factions
                        recipient_mismatch = ((pending_nested_names is not None or bool(pending_factions))
                                              and not (named_in_grant or faction_matches))
                        if recipient_mismatch:
                            grant_context = ""
                            chair_text = ""
                        else:
                            grant_context = pending_nested_announcement
                        segment = {"speaker": candidate, "marker": marker, "paragraphs": [], "prompt": last_text,
                                   "listed_kind": redner.get("listed_kind"),
                                   "grant_epoch": grant_epoch, "refused": refused, "exchange": exchange,
                                   "recipient_mismatch": bool(recipient_mismatch),
                                   "granted": consent_turn is not None and nested_consent(consent_turn),
                                   "chair_floor": bool(chair_text.strip()) and not re.search(r"Kurzintervention|Erwiderung", chair_text, re.IGNORECASE),
                                   "authorized": bool(grant_context) and (not interrupted_request_pending or floor_granted),
                                   "incomplete_exchange": interrupted_request_pending and not (request_accepted and floor_granted),
                                   "announcement": " ".join(filter(None, (grant_context, chair_text)))}
                        nested.append(segment)
                        offer_open, consent_turn = False, None
                        if named_in_grant:
                            pending_nested_names.discard(asker_name(candidate["last_name"]))
                        elif faction_matches:
                            pending_factions.discard(derive.zusammenschluss(candidate.get("fraktion")))
                        if not pending_nested_names and not pending_factions:
                            pending_nested_announcement = pending_request = ""
                            pending_nested_names = None
                    else:
                        pending_nested_announcement = ""
                        pending_nested_names = None
                if speaker == own and all_speakers:
                    segment = {"speaker": parse_redner(redner), "marker": marker, "paragraphs": [],
                               "announcement": preceding_chair_text, "own": True}
                    nested.append(segment)
                chair_text = ""
                if not inline and segment is None:
                    continue
                # Written annexes can start the entire first paragraph after
                # the printed label. Preserve only what follows its colon.
                text = marker_words(child)
            else:
                text = elem_text(child)
            if not text:
                continue
            last_text = text
            if speaker is None:
                unattributed += len(text)
            elif speaker is _SITZUNGSLEITUNG:
                if segment is not None:
                    flow.add(child, text, segment["paragraphs"])
                chair_text += " " + text
                offer_open = offer_open or bool(NESTED_OFFER.search(text))
                if NAMED_OFFER.search(text) and not NESTED_OFFER.search(chair_text):
                    named = {name for name in candidates
                             if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", chair_text, re.IGNORECASE)}
                    if named:
                        offer_open, pending_nested_names = True, named
                        exchange += 1
                question_request = re.search(
                    r"\b(?:Zwischenfragen?|Zwischenbemerkung|Frage(?:n|wunsch)?|Nachfrage|Rückfrage|Wortmeldung)\b", chair_text, re.IGNORECASE)
                interrupted_request = re.search(r"Ich wollte Sie fragen:.*\bHerr\b.*würde gerne\s*[–-]", chair_text)
                request_wording = re.search(
                    r"gestatt|erlaub|zulass|lassen.*\bzu\b|es gibt|es gäbe|es würde.*geben|wir haben|Sagen Sie Ja oder Nein|hat sich gemeldet|Fragewunsch|hat die Möglichkeit|Sind Sie bereit|würde[^.!?]{0,30}gerne?|geben Sie",
                    chair_text, re.IGNORECASE)
                if ((question_request and request_wording) or interrupted_request
                        or (NESTED_OFFER.search(text) and NEW_OFFER_WORDING.search(text))):
                    exchange += 1
                if (question_request and request_wording) or interrupted_request:
                    request_accepted = False
                    interrupted_request_pending = bool(interrupted_request)
                    floor_granted = False
                    if pending_request and not refused and re.search(r"\b(?:auch|noch|immer noch|zweite|weitere)\b", chair_text):
                        pending_request += " " + chair_text
                    else:
                        pending_request = chair_text
                        pending_nested_names = None
                    names, factions = recipients(pending_request)
                    if names:
                        pending_nested_names = (pending_nested_names or set()) | names
                    pending_factions = factions
                    if not refused and re.search(r"Zwischenfrage|Zwischenbemerkung", chair_text, re.IGNORECASE):
                        pending_nested_announcement = pending_request
                if declined_request and re.fullmatch(r"\s*Also doch\?", chair_text):
                    pending_request = declined_request
                    pending_nested_names, pending_factions = recipients(pending_request)
                    request_accepted = False
                if interrupted_request_pending and (speech_kinds.INVITES.match(chair_text)
                    or re.search(r"Es sind noch .* Sekunden\. Aber bitte schön\.", chair_text)):
                    floor_granted = True
                if pending_nested_announcement and re.search(r"\b(?:Herr|Frau)\b|\bWort\b", chair_text):
                    pending_nested_announcement += " " + chair_text
            elif speaker == own:
                targets = (paragraphs, segment["paragraphs"]) if all_speakers and segment is not None else (paragraphs,)
                flow.add(child, text, *targets)
                if consent_turn is not None:
                    consent_turn.append(text)
                grant = NESTED_GRANT_EVIDENCE.search(text)
                contextual_no = request_accepted and (
                    re.search(r"\b(?:Hoffnungen nicht enttäuschen|verlängert Ihre Redezeit|das ist abgesprochen)\b", preceding_chair_text, re.IGNORECASE)
                    or re.match(r"^\W*Nein, wir nehmen die Leute ernst\.", text))
                correction = re.fullmatch(r"Nein, von (?:Frau|Herrn?) [\wÄÖÜäöüß -]+\.", text)
                refusal = (grant and grant.group("grant") and speech_kinds.NOT_GRANTED.search(grant.group("grant"))) or (
                    pending_request and not contextual_no and not correction and re.match(r"^\W*(?:Nein|Nee|Auf keinen Fall|An dieser Stelle nicht)\b", text, re.IGNORECASE)) or any(
                        speech_kinds.NOT_GRANTED.search(sentence)
                        and re.search(r"Zwischenfragen?|Frage(?:n|wunsch)?|Rückfrage|Wortmeldung", sentence, re.IGNORECASE)
                        and re.search(r"\b(?:(?:ich|wir)\s+(?:lasse[n]?|gestatte[n]?|erlaube[n]?)|(?:lasse[n]?|gestatte[n]?|erlaube[n]?)\s+(?:ich|wir))\b", sentence, re.IGNORECASE)
                        for sentence in speech_kinds._SENTENCE_END.split(text))
                # An explicit reversal is fresh authorization, not a question-mark override.
                reversal = re.fullmatch(r"\W*Nein\?\s*Doch\.", text)
                refusal = refusal and not reversal
                renewed = declined_request and re.search(
                    r"\bDoch, ich lasse sie zu\b|\b(?:Bitte schön|Na los, dann fragen Sie),? (?:Herr|Frau)\b"
                    r"|\bDann stellen Sie doch eine Zwischenfrage\b|\bbitte schön, Frau\b.*\bgerne\b"
                    r"|\bWollen wir, (?:Frau|Herr)\b.*\bIch wäre bereit\b"
                    r"|\bBitte, bitte, wenn er unbedingt will\b", text, re.IGNORECASE)
                named_question = re.search(r"\b(?:Herr|Frau)\s+[^.!?]+\s+hat eine Frage\b", text)
                contextual_acceptance = pending_request and re.search(
                    r"\b(?:aber (?:bitte|gerne)|gerne .*ja|Also gerne in dieser Reihenfolge|"
                    r"ich mache das sehr gerne|Die lasse ich doch zu|Eine Frage .*lasse ich gerne zu|"
                    r"Dann kann er gerne|Von der CDU/CSU\?\s*[–-]\s*Ja)\b", text, re.IGNORECASE)
                if refusal:
                    offer_open, consent_turn = False, None
                    declined_request = pending_request or preceding_chair_text
                    pending_nested_announcement = pending_request = ""
                    pending_nested_names = None
                    pending_factions = set()
                    refused = True
                    request_accepted = False
                    grant_epoch += 1
                elif correction:
                    # Correcting the chair's recipient is neither consent nor
                    # refusal. Wait for the corrected request and acceptance.
                    pending_nested_announcement = pending_request = ""
                    pending_nested_names = None
                    pending_factions = set()
                    request_accepted = False
                elif named_question or contextual_acceptance or renewed or reversal or (grant and (grant.group("grant") or grant.group("direct"))) or (
                    pending_request and re.search(
                        r"^\W*(?:Ja\b|Bitte\b|(?:Aber )?(?:Sehr )?Gerne\b|(?:Aber )?Selbstverständlich\b|Unbedingt\b|"
                        r"(?:Die|Das) (?:würde ich dann auch zulassen|lasse ich zu|mache ich gerne|würde ich machen)|"
                        r"Vom Kollegen \w+ immer|Beide\b|Ach komm, dann mach)|\b(?:aber ja|ja, bitte)\b", text, re.IGNORECASE)):
                    request_accepted = True
                    if named_question:
                        interrupted_request_pending = True
                        floor_granted = False
                        pending_request = text
                        pending_nested_names, pending_factions = recipients(text)
                    if contextual_acceptance and re.search(r"Dann kann er gerne", text, re.IGNORECASE):
                        pending_request = preceding_chair_text
                        pending_nested_names, pending_factions = recipients(pending_request)
                    if renewed:
                        pending_request = pending_request or declined_request
                        pending_nested_names, pending_factions = recipients(pending_request)
                        named_recipients, _ = recipients(text)
                        if named_recipients:
                            pending_nested_names = named_recipients
                    pending_nested_announcement = " ".join(dict.fromkeys(filter(None, (pending_request, preceding_chair_text, text))))
                    if not pending_request or re.search(r"Vom Kollegen \w+ immer", text):
                        names, factions = recipients(text)
                        pending_nested_names = names or pending_nested_names
                        pending_factions |= factions
                    refused = False
            elif segment is not None:
                flow.add(child, text, segment["paragraphs"])
    granted_key = None
    for nested_segment in nested:
        text = " ".join(nested_segment["paragraphs"])
        evidence = NESTED_GRANT_EVIDENCE.search(text)
        if evidence and evidence.group("ack") and not nested_segment.get("refused") and not speech_kinds.NOT_GRANTED.search(evidence.group("ack")):
            nested_segment["announcement"] = " ".join(filter(None, (nested_segment["announcement"], evidence.group("ack"))))
        if "grant_epoch" in nested_segment:
            # 6a (2): an opening thank-you that is not negated grants, over a carried
            # refusal; the same speaker's next turn continues that grant.
            speaker_grant = ((nested_segment["speaker"] or {}).get("xml_redner_id"), nested_segment["grant_epoch"])
            thanks = NESTED_OPENING_THANKS.search(nested_segment["paragraphs"][0][:140]) if nested_segment["paragraphs"] else None
            if nested_segment["granted"] or (thanks and not speech_kinds.NOT_GRANTED.search(thanks.group())):
                nested_segment["granted"], granted_key = True, speaker_grant
            elif speaker_grant[0] and speaker_grant == granted_key:
                nested_segment["granted"] = True
            else:
                granted_key = None
    return SpeechText(protocol_text.join_paragraphs(paragraphs), paragraphs, unattributed), [s for s in nested if s["paragraphs"]]


def speech_text_and_paragraphs(rede: ET.Element) -> SpeechText:
    return speech_segments(rede)[0]


def snippet_of(text: str) -> str:
    """The first 240 characters of a wording as one line."""
    return clean_text(text)[:240]


def contribution_unit(kind: str, rede_id: str | None, parent: str | None, sequence: int,
                      speaker: dict[str, Any] | None, paragraphs: list[str], page: dict[str, Any] | None) -> dict[str, Any]:
    text = protocol_text.join_paragraphs(paragraphs)
    return {"kind": kind, "rede_id": rede_id, "parent_rede_id": parent,
            "sequence": sequence, "speaker": speaker, "paragraphs": paragraphs,
            "source_page": page, "text": text, "char_count": len(text),
            "paragraph_count": len(paragraphs), "snippet": snippet_of(text), "unattributed_char_count": 0}


ZU_PROTOKOLL_ANNEX = re.compile(r"zu protokoll gegebene reden?(?: zur beratung:?)?")

#: Annex titles whose Reden stay out on purpose: (rule, title pattern, reason). A
#: ``<rede>`` in an annex under any other title that is not a written submission is
#: left without a status and refuses the sitting (``reconcile_reden``), so an unseen
#: title is named here after review, never dropped silently. "Technisch bedingter
#: Neudruck der zu Protokoll gegebenen Rede" and "Zu Protokoll gegebene Ergänzung"
#: held no ``<rede>`` in the 716 sittings of the A3 store (#143), so they have no rule.
ANNEX_EXCLUSIONS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("paragraph_31", re.compile(r"erkl(?:ä|ae)rung(?:en)? nach § ?31\b.*"),
     "Erklärungen nach § 31 GO are not Reden (ADR 0002)"),
    ("paragraph_31_continuation", re.compile(r"zu der abstimmung über .+"),
     "19/115: the second block of a §31 annex, which lost the words \"nach § 31 GO\""),
    ("reprint", re.compile(r"neudruck eines redebeitrages\b.*"),
     "a reprint of a Rede of the sitting before (19/35, 19/45), which belongs to that sitting"),
)


#: A block printed under the wrong ``anlagen-typ`` and read by its own first
#: ``Anlage_3`` heading: (title pattern, heading pattern). 19/36's Anlage 2 repeats
#: Anlage 1's title "Liste der entschuldigten Abgeordneten" but holds no list: its
#: heading is "Zu Protokoll gegebene Fortsetzung des abgebrochenen Redebeitrages der
#: Abgeordneten Martina Stamm-Fibich (SPD)", as the protocol's Inhaltsverzeichnis
#: lists it (docs/source-errors.md). Of the 356 blocks under that exact title in
#: the 802 WP 18/19 sittings held (and the 799 under any "entschuldigt" title), it
#: is the only one holding a ``<rede>`` or such a heading, so a real list never
#: matches; the block is read only when both title and heading match.
MISTITLED_ZU_PROTOKOLL = (re.compile(r"liste der entschuldigten abgeordneten"),
                          re.compile(r"zu protokoll gegebene (?:reden?|fortsetzung)\b.*"))

#: A TOP reference that also names the page of the Rede it continues, as 19/36's
#: "(Tagesordnungspunkt 5, Seite 3370 C)": the page is not part of the TOP id.
TOP_REF_PAGE = re.compile(r",\s*Seite\s+\d+.*")


def annex_title(block: ET.Element) -> str:
    return clean_text(block.get("anlagen-typ") or "").casefold()


def zu_protokoll_annex_type(block: ET.Element) -> str | None:
    """What a block of written submissions is called, or None for any other block:
    its ``anlagen-typ``, or for a ``MISTITLED_ZU_PROTOKOLL`` block its own heading."""
    if ZU_PROTOKOLL_ANNEX.fullmatch(annex_title(block)):
        return block.get("anlagen-typ")
    title, heading_pattern = MISTITLED_ZU_PROTOKOLL
    if not title.fullmatch(annex_title(block)):
        return None
    heading = elem_text(next((p for p in block if p.tag == "p" and p.get("klasse") == "Anlage_3"), None))
    return heading if heading_pattern.fullmatch(heading.casefold()) else None


def annex_exclusion(block: ET.Element) -> str | None:
    """The rule that keeps an annex block's Reden out, or None."""
    title = annex_title(block)
    return next((rule for rule, pattern, _ in ANNEX_EXCLUSIONS if pattern.fullmatch(title)), None)


def exclude_annex_reden_in_verlauf(root: ET.Element, statuses: dict[str, str]) -> None:
    """18/158 prints the 37 Erklärungen nach § 31 GO of its Anlage 7 in the
    Sitzungsverlauf, as the ``<rede>``s of a headingless TOP "Geschaeftsordnung",
    and leaves Anlage 7 with its title alone (docs/source-errors.md E9). The
    Inhaltsverzeichnis still lists each under "Anlage 7". A ``<rede>`` of the
    Sitzungsverlauf that the Inhaltsverzeichnis lists under an "Anlage N" block,
    where the annex "Anlage N" is one block, kept out by an ``ANNEX_EXCLUSIONS``
    rule and holding no ``<rede>`` of its own, takes that rule's status as an
    annex Rede does and leaves the tree; a TOP it leaves empty goes too. In the
    802 WP 18-21 sittings held, only 18/158's 37 match."""
    annexes: dict[str, ET.Element] = {}
    for anlage in root.findall("./anlagen/anlage"):
        blocks = anlage.findall("anlagen-text")
        title = elem_text(anlage.find("anlagen-titel"))
        if title and len(blocks) == 1 and blocks[0].find(".//rede") is None:
            annexes[title] = blocks[0]
    rules: dict[str, str] = {}
    for block in root.findall("./vorspann/inhaltsverzeichnis/ivz-block"):
        title = elem_text(block.find("ivz-block-titel"))
        annex = annexes.get(title) if title else None
        rule = annex_exclusion(annex) if annex is not None else None
        if rule is not None:
            rules.update({xref.get("rid"): rule for xref in block.iter("xref") if xref.get("rid")})
    verlauf = root.find("sitzungsverlauf")
    if not rules or verlauf is None:
        return
    for top in [verlauf, *verlauf.findall("tagesordnungspunkt")]:
        moved = False
        for rede in top.findall("rede"):
            if rede.get("id") in rules:
                record_status(statuses, rede.get("id"), f"excluded_annex:{rules[rede.get('id')]}")
                top.remove(rede)
                moved = True
        # Only a TOP this rule emptied: one the source prints childless stays.
        if moved and top is not verlauf and len(top) == 0:
            verlauf.remove(top)


def annex_rede_key(block_index: int, sequence: int) -> str:
    """The key of an annex ``<rede>`` without an id: its block among all
    ``anlagen-text`` blocks and its place among the block's direct ``<rede>``s."""
    return f"annex:{block_index}:{sequence}"


#: An annex heading ends the text a block-level ``annex_rede`` entry wraps.
ANNEX_HEADINGS = frozenset({"Anlage_2", "Anlage_3", "Anlage_Strich"})
#: What to do when a sitting is refused for an unlisted annex shape: a re-fetch
#: returns the same XML.
UNLISTED_ANNEX_TEXT_FIX = ("list the written Rede in scripts/reviewed_units.json with kind annex_rede, "
                           "or its loose paragraphs with kind annex_paragraphs "
                           "(docs/source-errors.md E17, docs/plans/e17-wp18-texts.md), then re-run; "
                           "no list entry can fix a source speaker marker without a Redner-ID")
#: The paragraph classes Rede text is printed in, and a paragraph with none
#: (30 inside zu-Protokoll <rede>s): loose after a <rede>, such a paragraph is
#: text the guard refuses and an ``annex_paragraphs`` run moves. Page scraps
#: (Standard) and first-edition notices (Ende, p) are not text.
ANNEX_TEXT_CLASSES = frozenset({"J", "J_1", "J-Strich", "J_Abstand", "N_Anlage", "O", "Z", None})


class UnlistedAnnexTextError(ValueError):
    """A zu-Protokoll annex where a ``<rede>`` holds markers of two or more
    Redner-IDs or none, or a marker without a Redner-ID, a speaker marker stands
    outside any ``<rede>``, or a paragraph of text stands loose after a
    ``<rede>``, with no reviewed entry: the words would be dropped or credited to
    nobody, so the sitting is refused (``UNLISTED_ANNEX_TEXT_FIX``)."""


def _marker_without_redner_id(sitting: str, after_rede: str, raw: str | None) -> UnlistedAnnexTextError:
    """The refusal for an annex <rede> whose speaker marker names no Redner-ID;
    ``raw`` is the marker's ``id`` attribute, None where it has no <redner>."""
    return UnlistedAnnexTextError(
        f"{sitting}: annex <rede> {after_rede} holds a speaker marker without a Redner-ID (id {raw!r})")


def mark_annex_texts(root: ET.Element, entries: list[dict[str, str]], created: set[str],
                     taken: Collection[str] = ()) -> None:
    """docs/source-errors.md E17: give each written Rede a zu-Protokoll annex
    prints without a ``<rede>`` of its own one, by its ``annex_rede`` entry in
    ``scripts/reviewed_units.json`` (``docs/plans/e17-wp18-texts.md``), then
    move loose paragraphs into their Rede by the ``annex_paragraphs`` entries
    (``move_annex_paragraphs``).

    The entry's ``label`` is found once where the entry's ``rede_id`` points: a
    speaker marker printing it (kept; it must carry the entry's Redner-ID and
    ``name``), a paragraph opening with it and a colon (the label leaves the
    paragraph, and a marker built from ``name`` goes before it), or, where neither
    is printed in a block, a heading naming the writer (the marker goes before
    the first paragraph after it that is no heading). In another writer's ``<rede>`` everything from the
    marker on becomes ``<rede id="<id>:<marker ordinal>">`` right after it, the
    form of ``split_nested_reden``; a ``<rede>`` the label opens keeps its id. In
    a block the marker and its paragraphs up to the next ``<rede>``, annex heading,
    another entry's place or block end become ``<rede id="annex:<block>:<place>">``
    (``annex_rede_key``). Each id made goes into ``created``; one already there or
    in ``taken`` (the source's keys) stops the run. Only annex blocks are edited.

    Every entry is located before any edit, so one place may hold several
    written Reden. They are applied in document order: a wrap's ``<place>``
    counts every unit made before it in its block. A host gets the markers of
    all its entries first, then is split from its last place to its first, so
    each part keeps the ordinal of its marker in the source order.

    Afterwards a zu-Protokoll block where a ``<rede>`` holds markers of two or
    more Redner-IDs or none, or any marker without a Redner-ID (no entry can give
    a source marker one), a marker stands outside any ``<rede>``, or a text
    paragraph (``ANNEX_TEXT_CLASSES``) stands after a ``<rede>`` with no annex
    heading between, refuses the sitting (``UnlistedAnnexTextError``). An entry
    that does not match its place, two entries of one place, or an entry before
    an annex ``<rede>`` without an id (whose ``annex_rede_key`` the new unit
    would shift) stops the run (``ReviewedUnitsError``).
    """
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    blocks = root.findall("./anlagen/anlage/anlagen-text")
    written = [block for block in blocks if zu_protokoll_annex_type(block) is not None]

    def is_marker(element: ET.Element) -> bool:
        return element.tag == "p" and element.get("klasse") == protocol_text.KLASSE_REDNER

    def marker_label(element: ET.Element) -> str:
        return clean_text((element.find("redner").tail or "") if element.find("redner") is not None else "").partition(":")[0].strip()

    # Locate: where each entry's text begins, before any edit.
    located: list[dict[str, Any]] = []
    for entry in (entry for entry in entries if entry["kind"] == reviewed_units.ANNEX_REDE):
        where = f"scripts/reviewed_units.json: {sitting} annex_rede {entry['rede_id']} ({entry['label']})"
        if re.fullmatch(r"A[1-9]\d*", entry["rede_id"]):
            index = int(entry["rede_id"][1:])
            container = blocks[index - 1] if index <= len(blocks) else None
            if container is None or container not in written:
                raise reviewed_units.ReviewedUnitsError(f"{where}: names no zu-Protokoll block of this sitting's XML")
            host, block = None, container
        else:
            host = next((rede for block in written for rede in block.findall("rede") if rede.get("id") == entry["rede_id"]), None)
            if host is None:
                raise reviewed_units.ReviewedUnitsError(f"{where}: names no <rede> of a zu-Protokoll annex in this sitting's XML")
            container = host
            block = next(block for block in written if host in list(block))
        children = list(container)
        label = re.compile(rf"\s*{re.escape(entry['label'])}\s*:\s*")
        places = []
        for index, child in enumerate(children):
            if is_marker(child) and marker_label(child) == entry["label"]:
                places.append((index, "marker"))
            elif child.tag == "p" and not is_marker(child) and label.match(child.text or ""):
                places.append((index, "paragraph"))
        if not places and host is None:
            # The heading names the writer of every written Rede below it; it
            # marks where a text begins only where no label is printed (18/34).
            places = [(index, "heading") for index, child in enumerate(children) if child.tag == "p"
                      and child.get("klasse") == "Anlage_3" and entry["label"] in elem_text(child)]
        if len(places) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the label is found {'nowhere' if not places else f'{len(places)} times'} in its place")
        start, how = places[0]
        if how == "marker":
            marker = children[start]
            if redner_key(marker.find("redner")) != entry["redner_id"]:
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: the marker carries Redner-ID {marker.find('redner').get('id')}, not {entry['redner_id']}")
            if entry["name"] != entry["label"]:
                raise reviewed_units.ReviewedUnitsError(f"{where}: name {entry['name']!r} must equal the printed marker's label")
        elif how == "heading":
            start = next((index for index in range(start + 1, len(children)) if children[index].tag == "p"
                          and children[index].get("klasse") not in ANNEX_HEADINGS), None)
            if start is None or is_marker(children[start]):
                raise reviewed_units.ReviewedUnitsError(f"{where}: no text paragraph follows the heading")
        # The new unit goes in after the host, or at its place in the block:
        # an annex <rede> without an id after it would get another key.
        block_children = list(block)
        later = block_children[block_children.index(host if host is not None else children[start]) + 1:]
        for sequence, rede in enumerate(block.findall("rede"), 1):
            if not rede.get("id") and any(rede is child for child in later):
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: the annex <rede> {annex_rede_key(blocks.index(block) + 1, sequence)} after it has no id, "
                    "and its key would shift")
        located.append({"entry": entry, "where": where, "host": host, "block": block, "container": container,
                        "start": children[start], "how": how, "label": label})

    places_taken: dict[int, dict[str, Any]] = {}
    for item in located:
        other = places_taken.setdefault(id(item["start"]), item)
        if other is not item:
            raise reviewed_units.ReviewedUnitsError(f"{item['where']}: names the place of the entry for {other['entry']['label']!r}")

    def made(item: dict[str, Any], unit_id: str) -> ET.Element:
        if unit_id in created or unit_id in taken:
            raise reviewed_units.ReviewedUnitsError(f"{item['where']}: the id {unit_id} it would make exists already")
        created.add(unit_id)
        return ET.Element("rede", {"id": unit_id})

    def opening_marker(item: dict[str, Any]) -> ET.Element:
        """The marker the text begins with: the printed one, or one built from ``name``."""
        if item["how"] == "marker":
            return item["start"]
        paragraph = item["start"]
        if item["how"] == "paragraph":
            paragraph.text = paragraph.text[item["label"].match(paragraph.text).end():]
        marker = name_tag_marker(item["entry"]["name"], item["entry"]["redner_id"], None)
        item["container"].insert(list(item["container"]).index(paragraph), marker)
        return marker

    def split(host: ET.Element, items: list[dict[str, Any]]) -> None:
        for item in sorted(items, key=lambda item: list(host).index(item["start"]), reverse=True):
            item["marker"] = opening_marker(item)
        owner = host.find("./p[@klasse='redner']/redner")
        parent = items[0]["block"]
        for item in sorted(items, key=lambda item: list(host).index(item["marker"]), reverse=True):
            children = list(host)
            start = children.index(item["marker"])
            if start == 0 and owner is item["marker"].find("redner") and item["how"] != "marker":
                continue  # a <rede> without a marker that the label opens: it keeps its id
            if owner is None or redner_key(owner) == item["entry"]["redner_id"] or start == 0:
                raise reviewed_units.ReviewedUnitsError(
                    f"{item['where']}: the label opens the writer of the <rede> itself; nothing to split")
            ordinal = sum(1 for child in children[:start + 1] if is_marker(child))
            part = made(item, f"{item['entry']['rede_id']}:{ordinal}")
            for moved in children[start:]:
                host.remove(moved)
                part.append(moved)
            parent.insert(list(parent).index(host) + 1, part)

    def wrap(item: dict[str, Any], stops: set[int]) -> None:
        container = item["container"]
        first = opening_marker(item)
        children = list(container)
        start = children.index(first)
        end = next((index for index in range(start + 1, len(children)) if children[index].tag == "rede"
                    or (children[index].tag == "p" and children[index].get("klasse") in ANNEX_HEADINGS)
                    or id(children[index]) in stops), len(children))
        place = sum(1 for child in children[:start] if child.tag == "rede") + 1
        part = made(item, annex_rede_key(blocks.index(container) + 1, place))
        for moved in children[start:end]:
            container.remove(moved)
            part.append(moved)
        container.insert(start, part)

    # Apply, in document order: a host's entries together, at the host.
    position = {id(element): index for index, element in enumerate(root.iter())}
    by_host: dict[int, list[dict[str, Any]]] = {}
    steps: list[tuple[int, list[dict[str, Any]]]] = []
    for item in located:
        if item["host"] is None:
            steps.append((position[id(item["start"])], [item]))
        elif id(item["host"]) not in by_host:
            by_host[id(item["host"])] = [item]
            steps.append((position[id(item["host"])], by_host[id(item["host"])]))
        else:
            by_host[id(item["host"])].append(item)
    for _, items in sorted(steps, key=lambda step: step[0]):
        if items[0]["host"] is not None:
            split(items[0]["host"], items)
        else:
            stops = {id(other["start"]) for other in located if other["host"] is None
                     and other["container"] is items[0]["container"] and other is not items[0]}
            wrap(items[0], stops)

    move_annex_paragraphs(sitting, written, [entry for entry in entries if entry["kind"] == reviewed_units.ANNEX_PARAGRAPHS])

    for block in written:
        after_rede = None
        sequence = 0
        for child in block:
            if child.tag == "p" and child.get("klasse") in ANNEX_HEADINGS:
                after_rede = None
            elif (child.tag == "p" and after_rede is not None and not is_marker(child)
                  and child.get("klasse") in ANNEX_TEXT_CLASSES and elem_text(child)):
                raise UnlistedAnnexTextError(f"{sitting}: a paragraph stands loose after annex <rede> {after_rede} "
                                             f"in \"{block.get('anlagen-typ')}\" ({elem_text(child)[:60]!r})")
            if is_marker(child):
                raise UnlistedAnnexTextError(f"{sitting}: a speaker marker stands outside any <rede> in annex "
                                             f"\"{block.get('anlagen-typ')}\" ({elem_text(child)[:60]!r})")
            if child.tag != "rede":
                continue
            # A <rede> without an id is named by its key, so the guard follows it too.
            sequence += 1
            after_rede = child.get("id") or annex_rede_key(blocks.index(block) + 1, sequence)
            # One writer per person: a merged record's ids name their first
            # (redner_key). A marker naming nobody is keyed by its raw id, so a
            # missing and an empty id are two writers, and the message can sort.
            redners = [marker.find("redner") for marker in child.findall("p[@klasse='redner']")]
            ids = {redner_key(redner) or f"no id {redner.get('id')!r}" for redner in redners if redner is not None}
            if not ids and redners:
                # Every marker paragraph lacks a <redner> element: a marker
                # without a Redner-ID, not a <rede> without a marker.
                raise _marker_without_redner_id(sitting, after_rede, None)
            if len(ids) != 1:
                raise UnlistedAnnexTextError(
                    f"{sitting}: annex <rede> {after_rede} holds " + ("no speaker marker" if not ids else
                                                                      f"markers of {len(ids)} Redner-IDs ({', '.join(sorted(ids))})"))
            for redner in redners:
                if redner_key(redner) is None:
                    raw = redner.get("id") if redner is not None else None
                    raise _marker_without_redner_id(sitting, after_rede, raw)


def move_annex_paragraphs(sitting: str, written: list[ET.Element], entries: list[dict[str, str]]) -> None:
    """docs/source-errors.md E17: put the paragraphs of a written Rede that a
    zu-Protokoll block prints loose after its ``<rede>`` back in, by the
    ``annex_paragraphs`` entries of ``scripts/reviewed_units.json``; run by
    ``mark_annex_texts`` after its splits.

    The entry's host is the annex ``<rede>`` ``rede_id`` names, with the parts
    split from it (``<id>:<n>``, right after it). Its run is the text paragraph
    (``ANNEX_TEXT_CLASSES``) that opens with ``first``, found once between the
    host's last part and the next ``<rede>`` or annex heading. The run is
    that paragraph through the text paragraph that ends with ``last``, found
    once in the same stretch (it may be ``first`` itself); text paragraphs only.
    A text paragraph after ``last`` is not moved, and the guard of
    ``mark_annex_texts`` refuses the sitting for it. The run goes in, in order,
    right after the one paragraph of the host or a part that ends with
    ``after``; ``redner_id`` must be that unit's owner. Every entry is located
    before any paragraph moves. An entry that does not match, one whose last
    paragraph is missing, repeated or before its first, a paragraph that is not
    text between ``first`` and ``last``, two entries of one place, or two runs
    that overlap, stop the run (``ReviewedUnitsError``).
    """
    def is_text(element: ET.Element) -> bool:
        return (element.tag == "p" and element.get("klasse") in ANNEX_TEXT_CLASSES
                and element.find("redner") is None)

    located = []
    for entry in entries:
        where = f"scripts/reviewed_units.json: {sitting} annex_paragraphs {entry['rede_id']} ({entry['first']})"
        host = next((rede for block in written for rede in block.findall("rede") if rede.get("id") == entry["rede_id"]), None)
        if host is None:
            raise reviewed_units.ReviewedUnitsError(f"{where}: names no <rede> of a zu-Protokoll annex in this sitting's XML")
        block = next(block for block in written if any(child is host for child in block))
        children = list(block)
        index = next(index for index, child in enumerate(children) if child is host) + 1
        units = [host]
        while (index < len(children) and children[index].tag == "rede"
               and (children[index].get("id") or "").startswith(f"{entry['rede_id']}:")):
            units.append(children[index])
            index += 1
        end = next((later for later in range(index, len(children)) if children[later].tag == "rede"
                    or (children[later].tag == "p" and children[later].get("klasse") in ANNEX_HEADINGS)), len(children))
        firsts = [child for child in children[index:end] if is_text(child) and elem_text(child).startswith(clean_text(entry["first"]))]
        if len(firsts) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the first paragraph is found {'nowhere' if not firsts else f'{len(firsts)} times'} "
                "as loose text after the <rede> and its parts")
        loose = children[index:end]
        lasts = [position for position, child in enumerate(loose)
                 if is_text(child) and elem_text(child).endswith(clean_text(entry["last"]))]
        if len(lasts) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: the last paragraph {entry['last']!r} is found {'nowhere' if not lasts else f'{len(lasts)} times'} "
                "as loose text after the <rede> and its parts")
        opening = next(position for position, child in enumerate(loose) if child is firsts[0])
        if lasts[0] < opening:
            raise reviewed_units.ReviewedUnitsError(f"{where}: the last paragraph {entry['last']!r} stands before the first")
        run = loose[opening:lasts[0] + 1]
        for child in run:
            if not is_text(child):
                klasse = f" klasse={child.get('klasse')!r}" if child.get("klasse") is not None else ""
                raise reviewed_units.ReviewedUnitsError(
                    f"{where}: a <{child.tag}{klasse}> stands between the first and the last paragraph; "
                    "a run holds text paragraphs only")
        afters = [(unit, child) for unit in units for child in unit
                  if child.tag == "p" and elem_text(child).endswith(clean_text(entry["after"]))]
        if len(afters) != 1:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: after {entry['after']!r} is found {'nowhere' if not afters else f'{len(afters)} times'} "
                f"in {entry['rede_id']} and the parts split from it")
        unit, after = afters[0]
        owner = unit.find("./p[@klasse='redner']/redner")
        if redner_key(owner) != entry["redner_id"]:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: {unit.get('id')}'s owner carries Redner-ID {owner.get('id') if owner is not None else 'none'}, "
                f"not {entry['redner_id']}")
        located.append({"entry": entry, "where": where, "block": block, "first": firsts[0], "run": run,
                        "unit": unit, "after": after})

    for key in ("first", "after"):
        seen: dict[int, dict[str, Any]] = {}
        for item in located:
            other = seen.setdefault(id(item[key]), item)
            if other is not item:
                raise reviewed_units.ReviewedUnitsError(f"{item['where']}: names the place of the entry for {other['entry']['first']!r}")
    # Of two runs that overlap, the later one begins inside the earlier one.
    for item in located:
        inside = {id(child) for child in item["run"][1:]}
        for other in located:
            if id(other["first"]) in inside:
                raise reviewed_units.ReviewedUnitsError(
                    f"{item['where']}: the run overlaps the run of the entry for {other['entry']['first']!r}")
    for item in located:
        unit = item["unit"]
        place = next(index for index, child in enumerate(unit) if child is item["after"]) + 1
        for offset, paragraph in enumerate(item["run"]):
            item["block"].remove(paragraph)
            unit.insert(place + offset, paragraph)


def written_contributions(root: ET.Element, agenda_items: list[dict[str, Any]],
                         rid_pages: dict[str, dict[str, Any]],
                         statuses: dict[str, str] | None = None, *,
                         page_entries: dict[str, dict[str, str]] | None = None,
                         matched_pages: set[str] | None = None, sitting: str = "") -> list[dict[str, Any]]:
    """Only explicitly typed written submissions; an uncertain TOP stays null.

    ``statuses``, when given, records ``zu_protokoll`` for each annex Rede read and
    ``excluded_annex:<rule>`` for each Rede of a block an ``ANNEX_EXCLUSIONS`` rule
    keeps out (``reconcile_reden``). ``page_entries`` are the sitting's ``page`` entries,
    ``matched_pages`` receives the ids of those applied (``apply_reviewed_pages``)."""
    unassigned = []
    tops_by_id: dict[str, list[dict[str, Any]]] = {}
    for top in agenda_items:
        tops_by_id.setdefault(clean_text(top.get("top_id") or ""), []).append(top)
    # A page anchor marks where a page begins, so a block opens on the page of the
    # last anchor before it: the page of a Rede printed before the block's first
    # anchor, where the Inhaltsverzeichnis gives none (mark_annex_texts's units).
    page_before: dict[int, int | None] = {}
    last_page = None
    for node in root.iter():
        if node.tag == "anlagen-text":
            page_before[id(node)] = last_page
        elif node.tag == "a" and node.get("typ") == "druckseitennummer":
            last_page = page_number(re.sub(r"^S", "", node.get("id") or ""))
    for annex_index, block in enumerate(root.findall("./anlagen/anlage/anlagen-text"), 1):
        annex_type = zu_protokoll_annex_type(block)
        if annex_type is None:
            rule = annex_exclusion(block)
            if statuses is not None and rule is not None:
                for sequence, rede in enumerate(block.findall("rede"), 1):
                    record_status(statuses, rede.get("id") or annex_rede_key(annex_index, sequence), f"excluded_annex:{rule}")
            continue
        annex_pages = {}
        current_page = page_before[id(block)]
        for node in block.iter():
            if node.tag == "a" and node.get("typ") == "druckseitennummer":
                current_page = page_number(re.sub(r"^S", "", node.get("id") or ""))
            elif node.tag == "rede" and current_page is not None:
                annex_pages[node.get("id")] = {"page": current_page, "quadrant": None}

        target = None
        association_evidence = ""
        sequence = 0
        for child in block:
            if child.tag == "p":
                text = elem_text(child)
                refs = re.findall(r"\(Tagesordnungspunkt\s+([^()]+)\)", text)
                if refs:
                    association_evidence = text
                    top_id = "Tagesordnungspunkt " + clean_text(TOP_REF_PAGE.sub("", refs[0]))
                    candidates = tops_by_id.get(top_id, []) if len(refs) == 1 else []
                    target = candidates[0] if len(candidates) == 1 else None
                elif child.get("klasse") in ANNEX_HEADINGS:
                    # A new annex heading starts a new local context; a later TOP
                    # reference must not reach back across it.
                    target = None
                    association_evidence = text
                continue
            if child.tag != "rede":
                continue
            sequence += 1
            rid = child.get("id") or annex_rede_key(annex_index, sequence)
            if statuses is not None:
                record_status(statuses, rid, speech_kinds.REDE_STATUS[speech_kinds.ZU_PROTOKOLL])
            own, _nested = speech_segments(child, inline=True)
            reviewed_page: dict[str, dict[str, Any]] = {}
            apply_reviewed_pages([child], page_entries or {}, rid_pages, reviewed_page,
                                 set() if matched_pages is None else matched_pages, sitting)
            unit = contribution_unit(speech_kinds.ZU_PROTOKOLL, rid, None, sequence,
                                     parse_redner(child.find("./p[@klasse='redner']/redner")),
                                     own.paragraphs, reviewed_page.get(rid) or rid_pages.get(rid) or annex_pages.get(rid))
            unit["annex_type"] = annex_type
            unit["top_association_evidence"] = association_evidence
            if target is not None:
                unit["sequence"] = max((c["sequence"] for c in target["contributions"]), default=0) + 1
                target["contributions"].append(unit)
            else:
                unit["sequence"] = len(unassigned) + 1
                unassigned.append(unit)
    return unassigned


def xml_source_sha256(xml_text: str) -> str:
    """Hash XML text with canonical line endings, matching cache text reads.

    XML normalizes CR/CRLF to LF; transport line endings must not make an
    accepted source/report pair fail its later replay.
    """
    canonical = xml_text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ReconciliationError(ValueError):
    """A ``<rede>`` of the source XML that the parse left without exactly one
    status, or a source shape the reconciliation cannot key (docs/data-methods.md).
    A ``ValueError``, so every caller refuses the sitting as for any parser refusal."""


class LocatedRefusal(ValueError):
    """A refusal located to one Rede and marker, raised while that Rede is
    emitted (pass 2). ``parse_protocol_xml`` withholds that Rede and goes on
    (ADR 0005); any other ``ValueError`` still refuses the sitting. Caught by
    type, never by message, so rewording a message cannot change which refusals
    are withheld."""

    def __init__(self, message: str, *, rede_id: str, marker: int, reason: str) -> None:
        super().__init__(message)
        self.rede_id = rede_id
        self.marker = marker
        self.reason = reason


class UnreviewedUnitError(LocatedRefusal):
    """A ``<rede>`` ADR 0004 says must be reviewed before it is counted: a
    presidium owner, an oath answer or an acceptance with no entry in
    ``scripts/reviewed_units.json``. Found while the TOP's Reden are read (pass
    1) and raised when that Rede is emitted, so the parser withholds it with
    reason ``unreviewed_presidium`` and keeps the sitting (decision O6)."""

    def __init__(self, message: str, *, rede_id: str) -> None:
        super().__init__(message, rede_id=rede_id, marker=1, reason="unreviewed_presidium")


#: Why a Rede is withheld: ``speech_kinds.WITHHELD_REASONS`` (one table for
#: the parser, the data dictionary, DATA.md and the Dossier).
WITHHELD_REASONS = {code: text for code, (_label, text) in speech_kinds.WITHHELD_REASONS.items()}

WORD_RE = re.compile(r"\S+")


def word_count(paragraphs: list[str]) -> int:
    """Words as whitespace-separated tokens, the count W1 measured and the N9
    shares compare."""
    return sum(len(WORD_RE.findall(paragraph)) for paragraph in paragraphs)


def withheld_record(rid: str, sequence: int, reason: str, detail: str, speaker: dict[str, Any] | None,
                    page: dict[str, Any] | None, own: "SpeechText", nested: list[dict[str, Any]],
                    would_be: str, kind: str | None,
                    readings: tuple[dict[int, tuple[str, str | None]], list[dict[str, Any]]] = ({}, [])) -> dict[str, Any]:
    """A withheld Rede as it stands after pass 1: its speaker's own words
    (``text``, as a stored speech would hold them, with any text pass 1 merged
    into it) and, apart, the other speakers' turns pass 1 left in it, in marker
    order. Segments pass 1 moved out or ruled procedural are in neither (D7).
    ``would_be`` is the status the ``<rede>`` takes if accepted (``would_be``),
    which the cut rule reads (``protocol_cut.printed_reden``). ``kind`` is the
    Kind its label names (None for a Rede), which ``printed_kind_counts`` reads.
    For a unit its ``withhold`` or ``erase`` entry reads (``reads_as``), both come
    from that reading instead (``WITHHOLD_READING``).
    The report keeps both; the store keeps ``would_be`` (``withheld_units.would_be``), not ``kind``.
    ``readings`` is what the entry's ``turns`` reads (``turn_readings``): each
    nested turn carries its ``would_be`` and ``kind`` (both None where no entry
    reads it), and ``own_turns`` lists the Beiträge the entry names in the unit's
    own text, which ``printed_kind_counts`` counts."""
    by_marker, own_turns = readings
    turns = []
    for segment in nested:
        text = protocol_text.join_paragraphs(segment["paragraphs"])
        turn_would_be, turn_kind = by_marker.get(segment["marker"], (None, None))
        turns.append({"marker": segment["marker"], "speaker": segment["speaker"],
                      "char_count": len(text), "word_count": word_count(segment["paragraphs"]), "text": text,
                      "would_be": turn_would_be, "kind": turn_kind})
    return {
        "rede_id": rid, "sequence": sequence, "reason": reason, "reason_detail": detail,
        "speaker": speaker, "source_page": page,
        "paragraph_count": len(own.paragraphs), "char_count": len(own.text),
        "word_count": word_count(own.paragraphs), "text": own.text, "paragraphs": own.paragraphs,
        "nested_turns": turns, "nested_word_count": sum(turn["word_count"] for turn in turns),
        "own_turns": own_turns, "would_be": would_be, "kind": kind,
    }


def turn_readings(entry: dict[str, Any], rede: ET.Element, nested: list[dict[str, Any]], *, sitting: str,
                  rid: str) -> tuple[dict[int, tuple[str, str | None]], list[dict[str, Any]]]:
    """What a withhold or erase entry's ``turns`` reads in its unit (owner decision
    2026-12-14): the ``would_be`` and Kind of each nested turn, by marker, and the
    Beiträge it names in the unit's own text (``own_turns``). Empty without
    ``turns``. The entry must read every nested turn and may name a later marker
    of the unit's own Redner only as a Beitrag Kind (an Erwiderung after a
    Kurzintervention, 18/83 Mayer); a turn read as ``own_words`` goes on with the
    turn read as a Rede nearest before it, which must be its speaker's (19/18
    Dröge). Anything else stops the run: the entry is stale or misapplied."""
    if reviewed_units.TURNS not in entry:
        return {}, []
    where = f"{sitting} {rid}"
    if "reads_as" not in entry:
        raise reviewed_units.ReviewedUnitsError(f"{where}: turns stands only beside reads_as, which says what the unit is")
    reviewed_units.check_turns(entry[reviewed_units.TURNS], where)
    readings = {int(marker): reading for marker, reading in entry[reviewed_units.TURNS].items()}
    turns = {segment["marker"]: segment for segment in nested}

    def name(segment: dict[str, Any]) -> str:
        speaker = segment.get("speaker") or {}
        return str(speaker.get("display_name") or speaker.get("last_name") or "an unnamed speaker")

    for marker, segment in sorted(turns.items()):
        if marker not in readings:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: turn {marker} ({name(segment)}) has no reading; turns reads every nested turn of its unit")
    own_markers = {segment["marker"] for segment in speech_segments(rede, all_speakers=True)[1] if segment.get("own")}
    own_turns = []
    for marker, reading in sorted(readings.items()):
        if marker in turns:
            continue
        if marker == 1:
            raise reviewed_units.ReviewedUnitsError(f"{where}: marker 1 opens the unit; reads_as says what it is")
        if marker not in own_markers:
            raise reviewed_units.ReviewedUnitsError(f"{where}: marker {marker} is no turn of this unit")
        turn_would_be, kind = WITHHOLD_READING[reading]
        if turn_would_be != speech_kinds.REDE_STATUS[speech_kinds.KURZINTERVENTION] or kind == speech_kinds.ZWISCHENFRAGE:
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: marker {marker} is the unit's own Redner's; only a Beitrag kind of theirs (erklaerung, "
                f"erwiderung, kurzintervention) can be read there, not {reading}")
        own_turns.append({"marker": marker, "would_be": turn_would_be, "kind": kind})
    rede_speaker = None
    for marker, segment in sorted(turns.items()):
        speaker = unit_identity(segment.get("speaker"))
        if readings[marker] == "own_words" and (rede_speaker is None or rede_speaker != speaker or not speaker):
            raise reviewed_units.ReviewedUnitsError(
                f"{where}: turn {marker} is read as own_words, but the Rede before it in the unit is not {name(segment)}'s")
        if readings[marker] == "rede":
            rede_speaker = speaker
    return {marker: WITHHOLD_READING[readings[marker]] for marker in turns}, own_turns


def unit_identity(speaker: dict[str, Any] | None) -> str:
    """A unit's own identity as an ``erase`` entry names it (D8): its first
    Redner-ID, else ``dip:<n>`` for a speaker bound by a DIP Personenkennung, else
    empty (a guest Ansprache, a Fragestunde question read out for an absent asker)."""
    speaker = speaker or {}
    redner_id = derive.first_redner_id(speaker.get("xml_redner_id"))
    if redner_id:
        return redner_id
    return derive.dip_key(speaker.get("dip_person_id")) or ""


def owner_mismatch(entry: dict[str, str], sitting: str, key: str,
                   speaker: dict[str, Any] | None) -> reviewed_units.ReviewedUnitsError | None:
    """The refusal for an entry that names another speaker than the unit ``key``
    has: an ``erase`` entry names its identity (``unit_identity``), any other
    entry its first Redner-ID. None when they match."""
    if entry["kind"] == reviewed_units.ERASE:
        identity = unit_identity(speaker)
        if identity == entry["redner_id"]:
            return None
        return reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} erase {key} names identity {entry['redner_id'] or '(none)'}, "
            f"but the unit's speaker is {identity or '(none)'}; the entry is stale or misapplied")
    owner = derive.first_redner_id((speaker or {}).get("xml_redner_id"))
    if owner == entry["redner_id"]:
        return None
    return reviewed_units.ReviewedUnitsError(
        f"scripts/reviewed_units.json: {sitting} {key} names Redner-ID {entry['redner_id']}, "
        f"but the source's owner of {key} is {owner}; the entry is stale or misapplied")


def check_erase_entry(entry: dict[str, str], sitting: str, key: str, speaker: dict[str, Any] | None, text: str) -> None:
    """An ``erase`` entry names its unit (ADR 0007): the speaker's identity
    matches (D8) and, for a position-built key, the fingerprint of the unit's own
    text as emitted, checked before the text is dropped (D9). Either mismatch
    stops the run: the list, not the source, needs correcting."""
    if (error := owner_mismatch(entry, sitting, key, speaker)) is not None:
        raise error
    if reviewed_units.is_positional_key(key):
        actual = reviewed_units.text_sha256(text)
        if actual != entry["text_sha256"]:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} erase {key} gives text_sha256 {entry['text_sha256']}, but the unit "
                f"the parser emits there gives {actual}; check that {key} still names the unit the request is about, "
                f"then set text_sha256 to {actual}")


def erased_contribution(kind: str, key: str, parent: str | None, sequence: int, detail: str,
                        speaker: dict[str, Any] | None, page: dict[str, Any] | None, paragraphs: list[str]) -> dict[str, Any]:
    """An erased Beitrag (ADR 0007, D3): what ``withheld_contributions`` stores,
    with its counts taken from the text as emitted; ``apply_erasures`` drops the
    text. ``rede_id`` is the parser key the entry names, also for a Fragestunde
    turn, which a stored Beitrag keeps without one."""
    text = protocol_text.join_paragraphs(paragraphs)
    return {"kind": kind, "rede_id": key, "parent_rede_id": parent, "sequence": sequence,
            "reason": speech_kinds.ERASED, "reason_detail": detail, "speaker": speaker, "source_page": page,
            "paragraph_count": len(paragraphs), "char_count": len(text), "word_count": word_count(paragraphs),
            "text": text, "paragraphs": paragraphs}


#: Treatments of a pass-1 rule that would move the erased owner's own words out
#: of the source ``<rede>`` into another unit, where they would stay (ADR 0007,
#: D7). None does today (code review of 2026-11-29): ``merged_rede`` gives a
#: resumed Rede's continuation back to its own speaker's previous Rede, and
#: ``merged_erwiderung`` moves the Erwiderung speaker's reply printed inside a
#: Kurzintervention into that Erwiderung, so both carry the target speaker's
#: words; ``merged_zwischenfrage`` stays inside its own Rede. A future rule that
#: moves the source owner's words is listed here.
MOVED_OUT_TREATMENTS: frozenset[str] = frozenset()
FRAGESTUNDE_POSITION = re.compile(r"^fragestunde:([1-9]\d*):([1-9]\d*)$")


def erase_key(top_index: int, unit: dict[str, Any]) -> str:
    """The parser key an ``erase`` entry names an emitted Beitrag of TOP
    ``top_index`` by (ADR 0007, D4): its ``rede_id``, or for a Fragestunde turn,
    which has none, ``fragestunde:<TOP index>:<sequence>`` (``FRAGESTUNDE_POSITION``)."""
    return unit["rede_id"] or f"fragestunde:{top_index}:{unit['sequence']}"


def _locate_erased_beitrag(key: str, agenda_items: list[dict[str, Any]], sitting_contributions: list[dict[str, Any]]
                           ) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any] | None] | None:
    """The emitted Beitrag a key names: the list holding it, the unit, its TOP."""
    fragestunde = FRAGESTUNDE_POSITION.fullmatch(key)
    if fragestunde:
        index, sequence = int(fragestunde.group(1)), int(fragestunde.group(2))
        for top in agenda_items:
            if top["index"] != index:
                continue
            for unit in top["contributions"]:
                if (unit["rede_id"] is None and unit["sequence"] == sequence
                        and unit["kind"] in (speech_kinds.FRAGESTUNDE_FRAGE, speech_kinds.FRAGESTUNDE_ANTWORT)):
                    return top["contributions"], unit, top
        return None
    for top in agenda_items:
        for unit in top["contributions"]:
            if unit["rede_id"] == key:
                return top["contributions"], unit, top
    for unit in sitting_contributions:
        if unit["rede_id"] == key:
            return sitting_contributions, unit, None
    return None


def _drop_text(record: dict[str, Any]) -> None:
    record["text"] = None
    record["paragraphs"] = []
    for turn in record.get("nested_turns") or []:
        turn["text"] = None


def apply_erasures(sitting: str, agenda_items: list[dict[str, Any]], sitting_contributions: list[dict[str, Any]],
                   entries: dict[str, dict[str, str]], matched: set[str]) -> list[dict[str, Any]]:
    """The last step of a parse (ADR 0007, D6): every ``erase`` entry pass 2 did not
    already withhold names a Beitrag (nested, annex, Fragestunde, Ansprache), which
    leaves ``contributions`` for its TOP's ``withheld_contributions``, or the
    sitting's list it returns. Then no erased record, none of its turns and no
    diagnostic whose source or target is erased keeps text or evidence. The
    erased owner's words that a pass-1 rule listed in ``MOVED_OUT_TREATMENTS``
    moved into a unit with no entry of its own stop the run naming that unit
    (D7; no rule is listed today); an entry naming nothing stops it too."""
    erased = set(entries)
    sitting_withheld: list[dict[str, Any]] = []
    for key in sorted(erased - matched):
        entry = entries[key]
        found = _locate_erased_beitrag(key, agenda_items, sitting_contributions)
        if found is None:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} erase {key} names no unit this sitting's XML emits "
                "(a Rede of a TOP, a split part, a nested Beitrag, an annex Rede, a Fragestunde turn or an Ansprache); "
                "the entry is stale or misapplied")
        holder, unit, top = found
        if "reads_as" in entry:
            raise reviewed_units.ReviewedUnitsError(
                f"scripts/reviewed_units.json: {sitting} erase {key} carries reads_as, but {key} names a {unit['kind']} "
                "(a nested, annex or Fragestunde turn or an Ansprache), not a Rede of a TOP, so no reading reaches it; "
                "drop reads_as from the entry")
        check_erase_entry(entry, sitting, key, unit["speaker"], unit["text"])
        holder.remove(unit)
        record = erased_contribution(unit["kind"], key, unit.get("parent_rede_id"), unit["sequence"], entry["reason"],
                                     unit["speaker"], unit.get("source_page"), unit["paragraphs"])
        (top["withheld_contributions"] if top is not None else sitting_withheld).append(record)
    for top in agenda_items:
        for diagnostic in top["xml_turn_diagnostics"]:
            if (diagnostic["treatment"] in MOVED_OUT_TREATMENTS and diagnostic["source_rede_id"] in erased
                    and diagnostic.get("target_rede_id") not in erased):
                raise reviewed_units.ReviewedUnitsError(
                    f"scripts/reviewed_units.json: {sitting} erase {diagnostic['source_rede_id']}: a rule moved words of it "
                    f"into {diagnostic['target_rede_id']} ({diagnostic['treatment']}, marker {diagnostic['marker_ordinal']}), "
                    f"which would keep them; erase {diagnostic['target_rede_id']} as well, or decide the request otherwise "
                    "(ADR 0007, D7)")
        for diagnostic in top["xml_turn_diagnostics"]:
            if diagnostic.get("source_rede_id") in erased or diagnostic.get("target_rede_id") in erased:
                diagnostic["text"] = None
                diagnostic["evidence"] = None
        for record in top["withheld"]:
            if record["reason"] == speech_kinds.ERASED:
                _drop_text(record)
        for record in top["withheld_contributions"]:
            _drop_text(record)
    for record in sitting_withheld:
        _drop_text(record)
    return sitting_withheld


#: The ``would_be`` of a withheld ``<rede>`` whose kind ADR 0004 says must be
#: reviewed first (``UnreviewedUnitError``): undecided, so the cut rule counts it
#: as nothing printed.
WOULD_BE_UNREVIEWED = "unreviewed"
#: The ``would_be`` of a withheld unit its ``withhold`` entry reads as the rest of
#: a Rede the file prints as another unit (``reads_as`` "own_words"): that Rede is
#: counted where it begins, so this is no Rede, no Beitrag and no Rede zu Protokoll.
WOULD_BE_OWN_WORDS = "own_words"
#: What a withheld unit is where its ``withhold`` or ``erase`` entry states it (``reads_as``,
#: ``reviewed_units.WITHHOLD_READINGS``): its ``would_be`` and the Kind its record
#: carries in place of the label's.
WITHHOLD_READING: dict[str, tuple[str, str | None]] = {
    "rede": ("speech", None),
    "own_words": (WOULD_BE_OWN_WORDS, None),
    "zwischenfrage": ("beitrag", speech_kinds.ZWISCHENFRAGE),
    **{kind: (speech_kinds.REDE_STATUS[kind], kind) for kind in (
        speech_kinds.KURZINTERVENTION, speech_kinds.ERWIDERUNG, speech_kinds.ERKLAERUNG, speech_kinds.ZU_PROTOKOLL)},
}
#: Every ``would_be`` a withheld unit can carry (``would_be``, ``WITHHOLD_READING``),
#: in the order the data dictionary lists them: the vocabulary of
#: ``withheld_units.would_be``, which ``erste-reden`` filters on.
WOULD_BE_VALUES: tuple[str, ...] = (
    *dict.fromkeys(speech_kinds.REDE_STATUS.values()), "procedural", WOULD_BE_UNREVIEWED, WOULD_BE_OWN_WORDS)
#: The ``would_be`` values of a withheld unit that counts as a withheld Rede: one
#: that would be stored as a Rede, or one ADR 0004 says must be reviewed first,
#: which may be one (owner decision 2026-12-14). A Beitrag, a Rede zu Protokoll
#: (no Rede since v0.46.49.0), a procedural unit and the rest of a Rede counted
#: where it begins (``own_words``) are none. ``erste-reden``, the report's
#: ``withheld_rede_count`` and every page that says how many Reden are withheld
#: read this set; completeness counts every unit (``withheld_unit_count``).
WOULD_BE_REDE: tuple[str, ...] = (speech_kinds.REDE_STATUS[None], WOULD_BE_UNREVIEWED)


def would_be(label: "speech_kinds.RedeLabel", procedural: bool, refusal: Exception | None = None, *, unit: str = "") -> str:
    """The status a withheld ``<rede>`` would take if accepted: "unreviewed"
    when ADR 0004 says its kind must be reviewed first, "procedural" for one
    pass 1 rules procedural, else its label's ``speech_kinds.REDE_STATUS``
    ("speech", "beitrag", "zu_protokoll"). A label kind with no row there
    refuses, as the emit path does, so every ``would_be`` is one of those, or
    ``WOULD_BE_OWN_WORDS`` from a reviewed reading (``WITHHOLD_READING``).
    ``unit`` names the sitting and unit in that refusal."""
    if isinstance(refusal, UnreviewedUnitError):
        return WOULD_BE_UNREVIEWED
    if procedural:
        return "procedural"
    if label.kind not in speech_kinds.REDE_STATUS:
        raise ReconciliationError(f"rede reconciliation: withheld unit {unit} became {label.kind}, which has no status")
    return speech_kinds.REDE_STATUS[label.kind]


def withheld_reading(entry: dict[str, str], label: "speech_kinds.RedeLabel", *, procedural: bool,
                     refusal: Exception | None, sitting: str, rid: str) -> tuple[str, str | None]:
    """What a unit its ``withhold`` or ``erase`` entry withholds is: its ``would_be``
    and Kind. The entry decides that the unit is withheld, and what it would be only
    where it states that (``reads_as``, ``WITHHOLD_READING``); otherwise the label
    stands, and a kind ADR 0004 says must be reviewed first stays undecided
    (``refusal``). Every other guard on a reading runs in ``mark_read_units``,
    before classification; here, where pass 1 has run, a reading on a procedural
    unit or one ADR 0004 says must be reviewed first (an oath answer or election
    acceptance, ``procedural_candidate``) stops the run."""
    if "reads_as" not in entry:
        return would_be(label, procedural, refusal, unit=f"{sitting} {rid}"), label.kind
    reading = entry["reads_as"]
    if procedural or isinstance(refusal, UnreviewedUnitError):
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} {rid} is a procedural or presidium unit, so its withhold or erase "
            "entry cannot carry reads_as: a presidium unit's kind comes from a presidium entry")
    return WITHHOLD_READING[reading]


def check_withheld_readings(sitting: str, speeches: list[dict[str, Any]], withheld: list[dict[str, Any]],
                            readings: dict[str, str]) -> None:
    """Check each ``zwischenfrage`` and ``own_words`` reading of one TOP's withheld
    units (``readings``, by id) against the file. The Rede before a unit is the
    stored or withheld unit nearest before it that would be a Rede (``would_be``
    "speech"); Beiträge, other readings and procedural steps between are passed
    over. Identity is ``unit_identity``, and two speakers can be told apart only
    where both have one. ``own_words`` needs the Rede before it by its own speaker;
    a ``zwischenfrage`` needs its first nested turn by the Redner of the Rede before
    it, or, without a nested turn, a Rede before it by another speaker, both
    identities present and different (an asker is not the Redner; owner decision
    D2, 2026-12-06). Anything else stops the run: the entry is stale or
    misapplied."""
    if not readings:
        return
    reden = sorted([*speeches, *(w for w in withheld if w["would_be"] == "speech")], key=lambda unit: unit["sequence"])
    for record in withheld:
        reading = readings.get(record["rede_id"])
        if reading not in ("own_words", "zwischenfrage"):
            continue
        where = f"scripts/reviewed_units.json: {sitting} {record['rede_id']} is read as {reading}, but"
        before = [unit for unit in reden if unit["sequence"] < record["sequence"]]
        if not before:
            raise reviewed_units.ReviewedUnitsError(
                f"{where} no Rede comes before it in this TOP; the entry is stale or misapplied")
        previous = before[-1]
        redner = unit_identity(previous["speaker"])
        if reading == "zwischenfrage" and record["nested_turns"]:
            asked = unit_identity(record["nested_turns"][0]["speaker"])
            if not (asked and asked == redner):
                raise reviewed_units.ReviewedUnitsError(
                    f"{where} its first nested turn is by {asked or '(none)'}, not by the Redner of the Rede before it "
                    f"({previous['rede_id']} by {redner or '(none)'}); the entry is stale or misapplied")
            continue
        own = unit_identity(record["speaker"])
        fits = own == redner if reading == "own_words" else own != redner
        if not (own and redner and fits):
            raise reviewed_units.ReviewedUnitsError(
                f"{where} the Rede before it in this TOP is {previous['rede_id']} by {redner or '(none)'}, its own "
                f"speaker is {own or '(none)'}; the entry is stale or misapplied")


def raw_rede_id(unit_id: str) -> str:
    """The source ``<rede>`` id of a unit: a part ``split_nested_reden`` made,
    ``<id>:<marker>``, belongs to ``<id>``."""
    return unit_id.partition(":")[0]


def record_status(statuses: dict[str, str], key: str, status: str) -> None:
    if key in statuses:
        raise ReconciliationError(f"rede reconciliation: {key} has two statuses, {statuses[key]} and {status}")
    statuses[key] = status


def raw_rede_inventory(root: ET.Element) -> dict[str, str]:
    """Every ``<rede>`` of the source, read before any tree edit: its key and where
    it stands. The key is its id, or ``annex_rede_key`` for an annex Rede without
    one. A repeated key, or a ``<rede>`` without id outside an annex, refuses."""
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    parents = {child: parent for parent in root.iter() for child in parent}
    verlauf = root.find("sitzungsverlauf")
    blocks = {block: index for index, block in enumerate(root.findall("./anlagen/anlage/anlagen-text"), 1)}
    sequences: dict[ET.Element, int] = {}
    inventory: dict[str, str] = {}
    for rede in root.iter("rede"):
        parent = parents.get(rede)
        key = rede.get("id")
        if parent in blocks:
            sequences[parent] = sequences.get(parent, 0) + 1
            key = key or annex_rede_key(blocks[parent], sequences[parent])
            location = f"annex \"{parent.get('anlagen-typ') or ''}\""
        elif parent is not None and parent is verlauf:
            location = "sitzungsverlauf"
        elif parent is not None and parent.tag == "tagesordnungspunkt" and parents.get(parent) is verlauf:
            location = f"TOP {parent.get('top-id')}"
        else:
            path, node = [], parent
            while node is not None:
                path.append(node.tag)
                node = parents.get(node)
            location = "in " + "/".join(reversed(path))
        if not key:
            raise ReconciliationError(f"{sitting}: rede reconciliation: a <rede> without id ({location})")
        if ":" in (rede.get("id") or ""):
            raise ReconciliationError(f"{sitting}: rede reconciliation: <rede> id {key} ({location}) contains a colon, "
                                      "which marks a part split_nested_reden made")
        if key in inventory:
            raise ReconciliationError(f"{sitting}: rede reconciliation: <rede> {key} occurs twice ({inventory[key]}; {location})")
        inventory[key] = location
    return inventory


def reconcile_reden(sitting: str, inventory: dict[str, str], statuses: dict[str, str], split_parts: set[str]) -> None:
    """Each ``<rede>`` of the source, and each part ``split_nested_reden`` made of
    one, has exactly one status (``record_status``); nothing else has one."""
    for key, location in inventory.items():
        if key not in statuses:
            raise ReconciliationError(f"{sitting}: rede reconciliation: {key} ({location}) has no status")
    for part in sorted(split_parts):
        if part not in statuses:
            raise ReconciliationError(f"{sitting}: rede reconciliation: part {part} of {raw_rede_id(part)} has no status")
    unknown = sorted(set(statuses) - set(inventory) - split_parts)
    if unknown:
        raise ReconciliationError(f"{sitting}: rede reconciliation: status for units the source does not hold: {', '.join(unknown)}")


def parse_protocol_xml(xml_text: str, reviewed: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Parse one Plenarprotokoll XML. ``reviewed``: the reviewed-list entries
    of this sitting; by default those of ``scripts/reviewed_units.json``."""
    root = protocol_text.read_protocol(xml_text)
    unwrap_quotes(root)
    loose_keys = loose_marker_keys(root)
    mark_stage_direction_names(root)
    mark_chair_paragraphs(root)
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    # Read before any rule moves a <rede>: the notice of a first edition and the file's last Rede (E16).
    first_edition = protocol_cut.first_edition_notice(root)
    sitting_entries = reviewed_units.for_sitting(sitting) if reviewed is None else reviewed
    # A list handed here skips reviewed_units._check, so what the dicts below rely on is checked first.
    for entry in sitting_entries:
        where = f"scripts/reviewed_units.json: {sitting} {entry.get('kind')} {entry.get('rede_id')}"
        if "redner_id" not in entry:
            raise reviewed_units.ReviewedUnitsError(f"{where} has no redner_id; every entry names one")
        if entry.get("sitting") != sitting:
            raise reviewed_units.ReviewedUnitsError(
                f"{where} is an entry of sitting {entry.get('sitting')}; hand one sitting's entries "
                "(reviewed_units.for_sitting)")
    # Withhold entries name a unit as emitted; ADR 0004's kinds a whole source
    # <rede>, marked before classification (mark_reviewed_units).
    reviewed_entries = {entry["rede_id"]: entry for entry in sitting_entries
                        if entry["kind"] == reviewed_units.WITHHOLD}
    presidium_entries = [entry for entry in sitting_entries if entry["kind"] in reviewed_units.PRESIDIUM_KINDS]
    name_entries = [entry for entry in sitting_entries if entry["kind"] in reviewed_units.NAME_KINDS]
    loose_entries = {entry["rede_id"]: entry for entry in sitting_entries if entry["kind"] in reviewed_units.LOOSE_KINDS}
    unit_entries = {entry["rede_id"]: entry for entry in sitting_entries if entry["kind"] in reviewed_units.UNIT_KINDS}
    own_words_entries = {entry["rede_id"]: entry for entry in sitting_entries if entry["kind"] == reviewed_units.OWN_WORDS}
    page_entries = {entry["rede_id"]: entry for entry in sitting_entries if entry["kind"] == reviewed_units.PAGE}
    erase_entries = {entry["rede_id"]: entry for entry in sitting_entries if entry["kind"] == reviewed_units.ERASE}
    # A list handed here skips reviewed_units._check, which refuses an erase and a withhold entry for one unit.
    both = sorted(reviewed_entries.keys() & erase_entries.keys())
    if both:
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} {both[0]} has both erase and withhold entries; "
            + reviewed_units.ERASE_WITHHOLD_CONFLICT)
    # The entries that state what their unit is (reads_as), marked before classification
    # (mark_read_units). No unit has both kinds, so the two dicts do not overlap.
    read_entries = {rid: entry for rid, entry in {**reviewed_entries, **erase_entries}.items() if "reads_as" in entry}
    matched_erase: set[str] = set()
    matched_loose: set[str] = set()
    matched_entries: set[str] = set()
    matched_pages: set[str] = set()
    inventory = raw_rede_inventory(root)
    statuses: dict[str, str] = {}
    split_parts: set[str] = set()
    exclude_annex_reden_in_verlauf(root, statuses)
    release_misfiled_entries(root)
    adopt_reden_outside_tops(root)
    toc = parse_toc(root)
    rid_pages: dict[str, dict[str, Any]] = {}
    for block in toc:
        for rid, page_ref in block["rid_pages"].items():
            listed = rid_pages.setdefault(rid, page_ref)
            if listed != page_ref:
                raise ValueError(f"{sitting}: Rede {rid} is listed in the Inhaltsverzeichnis at two pages: "
                                 + ", ".join(f"{p['page']} {p['quadrant'] or ''}".strip() for p in (listed, page_ref)))

    agenda_items: list[dict[str, Any]] = []
    seen_formats: dict[str, frozenset[str]] = {}
    mark_reviewed_units(root, presidium_entries)
    name_diagnostics, name_ansprachen = mark_name_speakers(root, name_entries, split_parts)
    opening_diagnostics = adopt_opening_debate(root, loose_keys, loose_entries, matched_loose, rid_pages)
    mark_presidium_fraktionsreden(root)
    mark_presidium_askers(root)
    mark_presidium_markers_outside_reden(root)
    try:
        asker_candidates = speech_kinds.asker_candidates(root.iter("redner"))
    except ValueError as exc:
        raise ValueError(f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}: {exc}") from exc
    mark_roleless_chairs(root)
    move_misfiled_reden(root, page_entries.values(), sitting)
    split_sections(root, [entry for entry in sitting_entries if entry["kind"] == reviewed_units.SECTION], sitting, split_parts)
    restored = restore_cut_headings(root)
    for index, top in enumerate(root.findall("./sitzungsverlauf/tagesordnungspunkt"), start=1):
        printed_heading = heading_paragraphs(top)
        heading = joined_heading(printed_heading)
        transfer_lines = [text for paragraph in top.findall("p")
                          if paragraph.get("klasse") == "T_Ueberweisung" and (text := elem_text(paragraph))]
        top_format = speech_kinds.top_format(heading, top.attrib.get("top-id"), seen_formats)
        loose_diagnostics = mark_loose_markers(top, top_format.formats, loose_keys, loose_entries, matched_loose,
                                               sitting, split_parts)
        if index == 1 and opening_diagnostics:  # said before any item: filed with the first
            loose_diagnostics = opening_diagnostics + loose_diagnostics
        if loose_diagnostics:
            name_diagnostics.setdefault(id(top), []).extend(loose_diagnostics)
        split_nested_reden(top, split_parts)
        joined, rest_pages = join_own_words(top, own_words_entries, matched_entries, statuses, sitting, rid_pages)
        if joined:
            name_diagnostics.setdefault(id(top), []).extend(joined)
        redes = top.findall("rede")
        entry_pages = listed_pages(root, top, rid_pages, inventory, [entry["target_rede_id"] for entry in joined])
        apply_reviewed_pages(redes, page_entries, rid_pages, entry_pages, matched_pages, sitting)
        mark_listed_units(redes, unit_entries, top_format.formats, matched_entries, sitting)
        mark_read_units(redes, read_entries, top_format.formats, sitting)
        try:
            labels = speech_kinds.classify_reden(top, top_format.formats, top_format.continuation, sitting=sitting)
        except ValueError as exc:
            raise ValueError(f"{root.get('wahlperiode')}/{root.get('sitzung-nr')} {top.get('top-id')}: {exc}") from exc
        if len(labels) != len(redes):
            raise ReconciliationError(f"{sitting} {top.get('top-id')}: rede reconciliation: {len(labels)} labels for {len(redes)} Reden")
        speeches: list[dict[str, Any]] = []
        contributions: list[dict[str, Any]] = []
        # The units of this TOP a withhold or erase entry reads (``reads_as``), by id.
        readings: dict[str, str] = {}
        pages: list[dict[str, Any]] = list(rest_pages)
        nested_units: list[dict[str, Any]] = []
        withheld: list[dict[str, Any]] = []
        withheld_contributions: list[dict[str, Any]] = []
        diagnostics: list[dict[str, Any]] = list(name_diagnostics.pop(id(top), []))
        attachments: dict[str, list[str]] = {}
        procedural_reden = set()
        # Located refusals pass 1 finds (an ADR 0004 unit no entry names, O6; another
        # speaker's turn in a listed procedural <rede>): withheld when emitted.
        refused: dict[str, LocatedRefusal] = {}
        parsed_turns = [speech_segments(rede) for rede in redes]
        by_id = {rede.get("id"): i for i, rede in enumerate(redes)}

        def diagnostic(rid, segment, treatment, evidence, target=None):
            entry = {"source_rede_id": rid, "marker_ordinal": segment["marker"],
                     "speaker": segment["speaker"], "text": clean_text(" ".join(segment["paragraphs"])),
                     "evidence": evidence, "treatment": treatment}
            if target:
                entry["target_rede_id"] = target
                attachments.setdefault(target, []).extend(segment["paragraphs"])
            diagnostics.append(entry)

        for i, (rede, label) in enumerate(zip(redes, labels)):
            rid = rede.get("id")
            own_text, nested = parsed_turns[i]
            where = f"{sitting} {top.get('top-id')}"
            unlisted = rede.find(".//name[@unreviewed_name]")
            if unlisted is not None:
                refused[rid] = LocatedRefusal(
                    f"{where}: a speaker printed as <name>, {unlisted.get('unreviewed_name')!r}, at {rid} has no entry in "
                    "scripts/reviewed_units.json (ADR 0004)", rede_id=rid, marker=1, reason="unreviewed_name_speaker")
            if label.kind == speech_kinds.UNREVIEWED_PRESIDIUM:
                refused[rid] = UnreviewedUnitError(
                    f"{where}: presidium Rede at {rid} has no reviewed kind (scripts/reviewed_units.json, ADR 0004)", rede_id=rid)
            # A read unit is labelled from its reading, so the guard runs on it whatever the label
            # (owner decision A3, 2026-12-09): a reading cannot settle what ADR 0004 says is reviewed.
            if label.kind is None or rede.get("read_unit"):
                preceding = speech_kinds.trailing_sitzungsleitung_text(redes[i - 1]) if i else ""
                candidate = procedural_candidate(own_text.flat_text, heading, preceding)
                if candidate:
                    refused[rid] = UnreviewedUnitError(
                        f"{where}: {candidate} at {rid} has no reviewed kind (scripts/reviewed_units.json, ADR 0004)", rede_id=rid)
            reviewed_procedural = label.kind in (speech_kinds.SITZUNGSLEITUNG, speech_kinds.PROCEDURAL)
            if reviewed_procedural:
                procedural_reden.add(rid)
                evidence = ("Sitzungsleitung (reviewed): " if label.kind == speech_kinds.SITZUNGSLEITUNG
                            else "procedural (reviewed): ") + (rede.get("reviewed_reason") or "")
                for turn in speech_segments(rede, all_speakers=True)[1]:
                    if turn.get("own"):
                        diagnostic(rid, turn, "procedural", evidence)
            chair_evidence = ""
            chair = False
            for child in rede:
                if child.tag == "name":
                    chair = True
                elif child.tag == "p" and child.get("klasse") == protocol_text.KLASSE_REDNER:
                    chair = False
                elif chair and child.tag == "p":
                    chair_evidence += " " + elem_text(child)
            remaining = []
            resumed_started = False
            parent_index = by_id.get(label.parent_rede_id)
            main_key = redner_key(redes[parent_index].find("./p[@klasse='redner']/redner")) if parent_index is not None else None
            reply = (i + 1 if i + 1 < len(redes) and labels[i + 1].kind == speech_kinds.ERWIDERUNG
                     and labels[i + 1].parent_rede_id == label.parent_rede_id
                     and sum(r.get("id") == redes[i + 1].get("id") for r in redes) == 1 else None)
            resumed = (i > 0 and (label.kind is None or rede.get("read_unit")) and labels[i - 1].kind is None
                       and re.search(r"unterbreche den eigenen Redner", own_text.flat_text, re.IGNORECASE)
                       and re.search(r"\bHerbeirufung\b", own_text.text)
                       and re.search(r"Sie können weiterreden", chair_evidence)
                       and sum(r.get("id") == redes[i - 1].get("id") for r in redes) == 1)
            if resumed:
                procedural_reden.add(rid)
                for turn in speech_segments(rede, all_speakers=True)[1]:
                    if turn.get("own"):
                        diagnostic(rid, turn, "procedural", "summons request: " + own_text.flat_text)
            for segment in nested:
                key = derive.first_redner_id(segment["speaker"].get("xml_redner_id"))
                text = clean_text(" ".join(segment["paragraphs"]))
                if segment.get("sitzungsleitung"):
                    diagnostic(rid, segment, "procedural", "Sitzungsleitung: " + (segment["speaker"].get("role") or ""))
                    continue
                if ELECTION_QUESTION.search(segment.get("prompt") or "") and ELECTION_ACCEPTANCE.fullmatch(text):
                    diagnostic(rid, segment, "procedural", "election acceptance: " + segment["prompt"])
                    continue
                short_reply = re.fullmatch(r"(?:Nein\.|Nein, ich antworte nicht\.|Sehr gerne\.|Ja\.)", text)
                invited = re.search(r"(?:möchten Sie|dürfen.*Sie|Sie dürfen).*?(?:antworten|erwidern)", segment["announcement"], re.IGNORECASE)
                reply_evidence = re.search(r"(?:antworten|erwidern)", chair_evidence, re.IGNORECASE)
                next_rede = redes[i + 1] if i + 1 < len(redes) else None
                next_speaker = next_rede.find("./p[@klasse='redner']/redner") if next_rede is not None else None
                unique_next = next_rede is not None and sum(r.get("id") == next_rede.get("id") for r in redes) == 1
                intervention_negotiation = (
                    label.kind is None and unique_next and labels[i + 1].kind == speech_kinds.KURZINTERVENTION
                    and labels[i + 1].parent_rede_id == rid and redner_key(next_speaker) == key
                    and speech_kinds.names_asker(next_speaker, segment["announcement"])
                    and re.search(r"Sie können eine Kurzintervention machen, eine einzige", segment["announcement"])
                    and re.fullmatch(r"Eine einzige\? Ja, warum sollte ich mehrere Kurzinterventionen machen\?", text))
                delegated_reply = (
                    label.kind == speech_kinds.KURZINTERVENTION and key == main_key and invited
                    and reply is not None and unique_next and redner_key(next_speaker) != key
                    and re.fullmatch(r"Darf auch Herr [\wÄÖÜäöüß -]+ antworten\?", text)
                    and speech_kinds.names_asker(next_speaker, text)
                    and speech_kinds.names_asker(next_speaker, chair_evidence)
                    and re.search(r"Sind Sie einverstanden, dass der Abgeordnete .* antwortet\? [–-] Gut\.", chair_evidence))
                if intervention_negotiation or delegated_reply:
                    diagnostic(rid, segment, "procedural", chair_evidence)
                    continue
                if label.kind == speech_kinds.KURZINTERVENTION and key == main_key and short_reply and invited:
                    if text.startswith("Nein") or (reply is not None and redner_key(redes[reply].find("./p[@klasse='redner']/redner")) == key):
                        diagnostic(rid, segment, "procedural", segment["announcement"])
                        continue
                if (label.kind == speech_kinds.KURZINTERVENTION and key == main_key and reply is not None
                    and redner_key(redes[reply].find("./p[@klasse='redner']/redner")) == key and reply_evidence):
                    diagnostic(rid, segment, "merged_erwiderung", chair_evidence, redes[reply].get("id"))
                    continue
                if resumed and key == redner_key(redes[i - 1].find("./p[@klasse='redner']/redner")):
                    if text == "Alles gut.":
                        diagnostic(rid, segment, "procedural", "summons interruption: " + own_text.flat_text)
                        continue
                    if re.search(r"Sie können weiterreden", segment["announcement"]) or resumed_started:
                        resumed_started = True
                        diagnostic(rid, segment, "merged_rede", chair_evidence, redes[i - 1].get("id"))
                        continue
                if (resumed or re.fullmatch(r"Darf auch Herr [\wÄÖÜäöüß -]+ antworten\?", text)
                    or (label.kind == speech_kinds.KURZINTERVENTION and key == main_key)):
                    segment["unsupported_reply"] = True
                remaining.append(segment)
            if reviewed_procedural and remaining:
                # Nothing in a listed Sitzungsleitung or procedural <rede> is stored, so
                # no other speaker's turn in it may become a Beitrag pointing at it.
                refused[rid] = LocatedRefusal(
                    f"{where}: unresolved nested contribution at {rid} marker {remaining[0]['marker']} "
                    "inside a reviewed procedural <rede>",
                    rede_id=rid, marker=remaining[0]["marker"], reason="refused_nested_contribution")
            parsed_turns[i] = (SpeechText("", [], 0) if resumed else own_text, remaining)

        for sequence, (rede, label) in enumerate(zip(redes, labels), start=1):
            rid = rede.attrib.get("id")
            redner = parse_redner(rede.find("./p[@klasse='redner']/redner"))
            own_text, nested = parsed_turns[sequence - 1]
            if rid in attachments:
                prefix = attachments[rid] if label.kind == speech_kinds.ERWIDERUNG else []
                suffix = attachments[rid] if label.kind is None else []
                merged = prefix + own_text.paragraphs + suffix
                own_text = SpeechText(protocol_text.join_paragraphs(merged), merged, own_text.unattributed_chars)
            granted_nested_speaker = None
            grant_epoch = 0
            open_exchange = None
            text, paragraphs, unattributed_chars = own_text
            page_ref = entry_pages.get(rid or "") or rid_pages.get(rid or "")
            if page_ref:
                pages.append(page_ref)
            unit = {
                "rede_id": rid,
                "source_page": page_ref,
                "speaker": redner,
                "paragraph_count": len(paragraphs),
                "char_count": len(text),
                "unattributed_char_count": unattributed_chars,
                "text": text,
                "paragraphs": paragraphs,
                "snippet": snippet_of(text),
                # The Rede's position among the TOP's <rede> elements after the
                # split (D3): withholding a neighbour never renumbers it.
                "sequence": sequence,
            }
            if nested and not rid:
                raise ValueError(f"nested contribution needs a source rede id at {top.get('top-id')} sequence {sequence}")
            erase_entry = erase_entries.get(rid or "")
            erased_beitrag = None
            if erase_entry is not None:
                # ADR 0007, D6: erased where a withhold entry withholds, before any
                # same-asker merge, so the turns keep one record per marker; a unit a
                # located refusal would withhold is erased in its place.
                matched_erase.add(rid)
                check_erase_entry(erase_entry, sitting, rid, redner, own_text.text)
                if reviewed_units.TURNS in erase_entry and "reads_as" not in erase_entry:
                    raise reviewed_units.ReviewedUnitsError(
                        f"{sitting} {rid}: turns stands only beside reads_as, which says what the unit is")
                if ("reads_as" not in erase_entry and label.kind in speech_kinds.CONTRIBUTION_KINDS
                        and rid not in procedural_reden):
                    # A Kurzintervention, Erwiderung or other Beitrag <rede> (D3). It is
                    # emitted as usual, so another speaker's turn in it stays the Beitrag
                    # it is; only its own record is erased (below). An entry that states
                    # what the unit is (``reads_as``) stands in for the withhold entry it
                    # replaces: the unit is the withheld Rede that entry made, minus its
                    # text (owner decision D1, 2026-12-06).
                    erased_beitrag = erased_contribution(
                        label.kind, rid, label.parent_rede_id, sequence, erase_entry["reason"], redner, page_ref,
                        own_text.paragraphs)
                    if not nested:
                        withheld_contributions.append(erased_beitrag)
                        record_status(statuses, rid, speech_kinds.WITHHELD_STATUS)
                        continue
                else:
                    unit_would_be, unit_kind = withheld_reading(
                        erase_entry, label, procedural=rid in procedural_reden, refusal=refused.get(rid), sitting=sitting, rid=rid)
                    if "reads_as" in erase_entry:
                        readings[rid] = erase_entry["reads_as"]
                    withheld.append(withheld_record(rid, sequence, speech_kinds.ERASED, erase_entry["reason"], redner, page_ref,
                                                    own_text, nested, unit_would_be, unit_kind,
                                                    turn_readings(erase_entry, redes[sequence - 1], nested,
                                                                  sitting=sitting, rid=rid)))
                    record_status(statuses, rid, speech_kinds.WITHHELD_STATUS)
                    continue
            entry = reviewed_entries.get(rid or "")
            if entry is not None:
                matched_entries.add(rid)
                if (error := owner_mismatch(entry, sitting, rid, redner)) is not None:
                    raise error
                unit_would_be, unit_kind = withheld_reading(
                    entry, label, procedural=rid in procedural_reden, refusal=refused.get(rid), sitting=sitting, rid=rid)
                if "reads_as" in entry:
                    readings[rid] = entry["reads_as"]
                withheld.append(withheld_record(rid, sequence, "reviewed", entry["reason"], redner, page_ref, own_text, nested,
                                                unit_would_be, unit_kind,
                                                turn_readings(entry, redes[sequence - 1], nested, sitting=sitting, rid=rid)))
                record_status(statuses, rid, speech_kinds.WITHHELD_STATUS)
                continue
            # Commit on finish (ADR 0005): the Rede's own units and diagnostics
            # join the TOP's lists only once it is emitted whole, so a Rede
            # withheld for a located refusal leaves nothing behind.
            rede_nested: list[dict[str, Any]] = []
            rede_diagnostics: list[dict[str, Any]] = []
            try:
                if rid in refused:
                    raise refused[rid]
                for segment in nested:
                    if segment["grant_epoch"] != grant_epoch:
                        granted_nested_speaker = open_exchange = None
                        grant_epoch = segment["grant_epoch"]
                    nested_kind = speech_kinds.ZWISCHENFRAGE
                    side = derive.sprechrolle(segment["speaker"])
                    speaker_id = (segment["speaker"] or {}).get("xml_redner_id")
                    announced = (segment.get("authorized") or segment.get("granted") or re.search(r"Zwischenfrage|Zwischenbemerkung", segment["announcement"], re.IGNORECASE)
                                 or NESTED_GRANT_EVIDENCE.search(segment["announcement"])
                                 or (segment.get("chair_floor") and ADDRESSED_MEMBER.search(" ".join(segment["paragraphs"])[:300])))
                    continuation = speaker_id and speaker_id == granted_nested_speaker
                    if speech_kinds.BEFRAGUNG in top_format.formats:
                        if not side and not (segment["speaker"] or {}).get("fraktion"):
                            raise LocatedRefusal(
                                f"{root.get('wahlperiode')}/{root.get('sitzung-nr')} {top.get('top-id')}: unresolved nested question-format speaker at {rid} marker {segment['marker']}",
                                rede_id=rid, marker=segment["marker"], reason="refused_nested_question_speaker")
                        nested_kind = speech_kinds.BEFRAGUNG_ANTWORT if side else speech_kinds.BEFRAGUNG_FRAGE
                    elif (segment.get("recipient_mismatch") or segment.get("incomplete_exchange") or segment.get("unsupported_reply")
                          or (segment.get("refused") and not segment.get("granted"))
                          or side or not (segment["speaker"] or {}).get("fraktion")
                          or not (any("?" in p for p in segment["paragraphs"])
                                  or announced or continuation)):
                        raise LocatedRefusal(
                            f"{root.get('wahlperiode')}/{root.get('sitzung-nr')} {top.get('top-id')}: unresolved nested contribution at {rid} marker {segment['marker']}",
                            rede_id=rid, marker=segment["marker"], reason="refused_nested_contribution")
                    if segment.get("listed_kind") and segment["listed_kind"] != nested_kind:
                        raise reviewed_units.ReviewedUnitsError(
                            f"scripts/reviewed_units.json: {sitting} {top.get('top-id')}: the speaker printed as <name> at {rid} "
                            f"marker {segment['marker']} is listed as {segment['listed_kind']}, but the rules read a {nested_kind}")
                    granted_nested_speaker = speaker_id if nested_kind == speech_kinds.ZWISCHENFRAGE else None
                    exchange_identity = (speaker_id, segment.get("exchange")) if nested_kind == speech_kinds.ZWISCHENFRAGE else None
                    if exchange_identity and exchange_identity == open_exchange:
                        # The same asker again, with no new chair offer since: one
                        # Zwischenfrage, not one per marker.
                        first = rede_nested[-1]
                        rede_nested[-1] = contribution_unit(
                            nested_kind, first["rede_id"], rid, 0, first["speaker"],
                            first["paragraphs"] + segment["paragraphs"], first["source_page"])
                        rede_diagnostics.append({"source_rede_id": rid, "marker_ordinal": segment["marker"],
                                                 "speaker": segment["speaker"], "text": clean_text(" ".join(segment["paragraphs"])),
                                                 "evidence": "same asker, same exchange", "treatment": "merged_zwischenfrage",
                                                 "target_rede_id": first["rede_id"]})
                        continue
                    open_exchange = exchange_identity
                    rede_nested.append(contribution_unit(
                        nested_kind, f"nested:{rid}:{segment['marker']}", rid, 0,
                        segment["speaker"], segment["paragraphs"], page_ref))
            except LocatedRefusal as refusal:
                if erased_beitrag is not None:
                    raise reviewed_units.ReviewedUnitsError(
                        f"scripts/reviewed_units.json: {sitting} erase {rid}: this {label.kind} holds a turn no rule reads "
                        f"({refusal}), so it would be withheld whole with that turn's text; it needs a decision of its own "
                        "(ADR 0007)") from refusal
                withheld.append(withheld_record(rid, sequence, refusal.reason, str(refusal), redner, page_ref, own_text, nested,
                                                would_be(label, rid in procedural_reden, refusal, unit=f"{sitting} {rid}"), label.kind))
                record_status(statuses, rid, speech_kinds.WITHHELD_STATUS)
                continue
            nested_units.extend(rede_nested)
            diagnostics.extend(rede_diagnostics)
            if erased_beitrag is not None:
                withheld_contributions.append(erased_beitrag)
                record_status(statuses, rid, speech_kinds.WITHHELD_STATUS)
                continue
            if rid in procedural_reden:
                pass
            elif label.kind is None:
                speeches.append(unit)
            else:
                contributions.append(
                    {**unit, "kind": label.kind, "parent_rede_id": label.parent_rede_id, "sequence": sequence}
                )
            if rid not in procedural_reden and label.kind not in speech_kinds.REDE_STATUS:
                raise ReconciliationError(f"{sitting} {top.get('top-id')}: rede reconciliation: {rid} became {label.kind}, which has no status")
            record_status(statuses, rid, "procedural" if rid in procedural_reden else speech_kinds.REDE_STATUS[label.kind])
        unplaced_turn_count = 0
        if speech_kinds.FRAGESTUNDE in top_format.formats:
            counts: dict[str, int] = {}
            try:
                turns, unplaced_turn_count = speech_kinds.fragestunde_turns(top, asker_candidates, counts)
            except ValueError as exc:
                raise ValueError(f"{root.get('wahlperiode')}/{root.get('sitzung-nr')} {top.get('top-id')}: {exc}") from exc
            markers = len(top.findall("p[@klasse='redner']"))
            if counts["markers"] != markers:
                raise ReconciliationError(f"{sitting} {top.get('top-id')}: rede reconciliation: {markers} Fragestunde markers, {counts['markers']} turns")
            for flat_index, turn in enumerate(turns, start=1):
                text = protocol_text.join_paragraphs(turn.paragraphs)
                if turn.redner is not None and turn.redner.get("listed_kind") not in (None, turn.kind):
                    raise reviewed_units.ReviewedUnitsError(
                        f"scripts/reviewed_units.json: {sitting} {top.get('top-id')}: the speaker printed as <name> "
                        f"{elem_text(turn.redner)!r} is listed as {turn.redner.get('listed_kind')}, but the Fragestunde reads a {turn.kind}")
                if turn.redner is not None:
                    speaker = parse_redner(turn.redner)
                else:
                    speaker = {"xml_redner_id": None, "display_name": turn.announced} if turn.announced else None
                contributions.append(
                    {
                        "kind": turn.kind,
                        "rede_id": None,
                        "parent_rede_id": None,
                        "sequence": len(redes) + flat_index,
                        "source_page": None,
                        "speaker": speaker,
                        "paragraph_count": len(turn.paragraphs),
                        "char_count": len(text),
                        "unattributed_char_count": 0,
                        "text": text,
                        "paragraphs": turn.paragraphs,
                        "snippet": snippet_of(text),
                    }
                )

        check_withheld_readings(sitting, speeches, withheld, readings)
        for nested_unit in nested_units:
            nested_unit["sequence"] = max([len(redes), *(c["sequence"] for c in contributions)]) + 1
            contributions.append(nested_unit)
        sorted_pages = sorted(pages, key=page_sort_key)
        agenda_items.append(
            {
                "index": index,
                "top_id": top.attrib.get("top-id"),
                **{mark: top.get(mark) for mark in TOP_MARKS},
                "heading": heading,
                "heading_paragraphs": printed_heading,
                "heading_restored": id(top) in restored,  # restore_cut_headings; no field of a report
                "question_formats": sorted(top_format.formats),
                "xml_turn_diagnostics": diagnostics,
                "drucksachen": top_drucksachen(top, sitting),
                "called_drucksachen": called_drucksachen(top, heading=heading, speech_count=len(speeches)),
                "ueberweisung": transfer_lines,
                "page_range": {
                    "start": sorted_pages[0] if sorted_pages else None,
                    "end": sorted_pages[-1] if sorted_pages else None,
                },
                "speeches": speeches,
                "contributions": contributions,
                "withheld": withheld,
                # Erased Beiträge (ADR 0007, D3): never in withheld, which holds Reden.
                "withheld_contributions": withheld_contributions,
                "unplaced_turn_count": unplaced_turn_count,
            }
        )

    bracket_split_remainders(agenda_items)
    unmatched = sorted((set(reviewed_entries) | set(unit_entries) | set(own_words_entries)) - matched_entries)
    if unmatched:
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} lists {', '.join(unmatched)}, which names no Rede of a TOP in "
            "this sitting's XML (an annex Rede or a Fragestunde turn cannot be listed); the entry is stale or misapplied")
    stale_loose = sorted(set(loose_entries) - matched_loose, key=lambda rid: (rid[0], int(rid[1:])))
    if stale_loose:
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} lists {', '.join(stale_loose)}, which names no speaker marker "
            "outside a <rede> in <sitzungsbeginn> or a TOP that is not a Fragestunde; the entry is stale or misapplied")
    if any(name_diagnostics.values()):
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting}: a name_procedural entry outside any TOP; it has nowhere to be recorded")
    mark_annex_texts(root, [entry for entry in sitting_entries if entry["kind"] in reviewed_units.ANNEX_KINDS], split_parts,
                     set(inventory))
    sitting_contributions = written_contributions(root, agenda_items, rid_pages, statuses, page_entries=page_entries,
                                                  matched_pages=matched_pages, sitting=sitting)
    stale_pages = sorted(set(page_entries) - matched_pages)
    if stale_pages:
        raise reviewed_units.ReviewedUnitsError(
            f"scripts/reviewed_units.json: {sitting} gives {', '.join(stale_pages)} a page, which names no Rede of a TOP and no "
            "Rede zu Protokoll in this sitting's XML; the entry is stale or misapplied")
    for ansprache in name_ansprachen:
        ansprache["sequence"] = len(sitting_contributions) + 1
        sitting_contributions.append(ansprache)
    reconcile_reden(sitting, inventory, statuses, split_parts)
    sitting_withheld_contributions = apply_erasures(sitting, agenda_items, sitting_contributions, erase_entries, matched_erase)
    return {
        "xml_sha256": xml_source_sha256(xml_text),
        # The reviewed-list entries this parse applied, as a digest: the store
        # keeps it so an edit of the list forces a replay (R3).
        "reviewed_digest": reviewed_units.digest(list(sitting_entries)),
        "sitting_contributions": sitting_contributions,
        "sitting_withheld_contributions": sitting_withheld_contributions,
        "vote_recommendations": parse_vote_recommendations(root),
        "names_roll_call_vote": names_roll_call_vote(root),
        "xml_protocol": {
            "wahlperiode": root.attrib.get("wahlperiode"),
            "sitzung_nr": root.attrib.get("sitzung-nr"),
            "sitzung_datum": root.attrib.get("sitzung-datum"),
            "sitzung_start": root.attrib.get("sitzung-start-uhrzeit"),
            "sitzung_end": root.attrib.get("sitzung-ende-uhrzeit"),
            "start_page": root.attrib.get("start-seitennr"),
        },
        "toc_block_count": len(toc),
        "agenda_items": agenda_items,
        "first_edition": first_edition,
    }


def find_protocol(client: ApiClient, protocol_id: str | None, document_number: str | None) -> dict[str, Any]:
    if protocol_id:
        return client.get_json(f"/plenarprotokoll/{protocol_id}")

    params: dict[str, Any] = {"f.zuordnung": "BT"}
    if document_number:
        params["f.dokumentnummer"] = document_number
    documents = client.list_all("/plenarprotokoll", params)
    if not documents:
        selector = f"document number {document_number}" if document_number else "latest BT protocol"
        raise DipError(f"No Plenarprotokoll found for {selector}")
    return documents[0]


def bracket_split_remainders(agenda_items: list[dict[str, Any]]) -> None:
    """Give ``between_pages`` to the item ``split_sections`` split a debate off after: from the last page a Rede up to
    there begins on to the first page of that debate. What the item was voted on stands there, after its last Rede
    (18/36: the 3. Beratung) or without any (19/143: votes without debate). Every item without a Rede since the last
    one can stand there too (18/30: nine), so all of them get those pages, with the Drucksachen only other items print
    as ``printed_elsewhere``. ``api_fields`` reads both to match the DIP positions; ``page_range`` counts Reden only."""
    printed = [{str(doc.get("dokumentnummer")) for doc in derive.printed_drucksachen(item.get("drucksachen"))} for item in agenda_items]
    before, silent = None, []
    for index, (item, following) in enumerate(zip(agenda_items, [*agenda_items[1:], {}])):
        spoken = item["page_range"]["end"]
        before, silent = spoken or before, [] if spoken else [*silent, index]
        debate = following["page_range"]["start"] if following.get("top_source") == "section" else None
        if debate:
            out_of_order = before and page_number(before["page"]) > page_number(debate["page"])  # 18/33
            for held in silent or [index]:
                others = set().union(*printed[:held], *printed[held + 1:]) - printed[held]
                agenda_items[held]["between_pages"] = {
                    "start": debate if out_of_order or not before else before, "end": debate, "printed_elsewhere": sorted(others)}


def page_span(pages: dict[str, Any] | None) -> tuple[int, int] | None:
    """First and last page of a ``page_range`` or ``between_pages``."""
    start, end = (page_number(((pages or {}).get(key) or {}).get("page")) for key in ("start", "end"))
    return None if start is None or end is None else (start, end)


def overlaps(top: dict[str, Any], position: dict[str, Any]) -> bool:
    """Whether a DIP position touches the pages of the item's Reden or, for an item with ``between_pages``, those: any
    of them where it has no Rede, else only a position that ends there (one that goes on is the next debate's)."""
    pages, reden, between = position_pages(position), page_span(top.get("page_range")), page_span(top.get("between_pages"))
    if pages is None:
        return False
    if reden and pages[0] <= reden[1] and pages[1] >= reden[0]:
        return True
    return between is not None and between[0] <= pages[1] and pages[0] <= between[1] and (reden is None or pages[1] <= between[1])


def position_pages(position: dict[str, Any]) -> tuple[int, int] | None:
    fundstelle = position.get("fundstelle") or {}
    start = page_number(fundstelle.get("anfangsseite") or fundstelle.get("seite"))
    end = page_number(fundstelle.get("endseite") or fundstelle.get("seite") or start)
    return None if start is None or end is None else (start, end)


#: The debates on a budget that are on no single Einzelplan: the one on the minister's speech that opens the first
#: reading, and the last round of that reading.
FINANZDEBATTE, SCHLUSSRUNDE = "Allgemeine Finanzdebatte", "Schlussrunde"


def noted_budget_debates(position: dict[str, Any]) -> set[str]:
    """The labels of the budget debates a DIP position is about, from DIP's note on it: "Einzelplan 05" for
    "Epl 05 - Auswärtiges Amt", both for "Epl 07 - … (zusammenberaten mit Epl 19)", ``FINANZDEBATTE`` and every
    Einzelplan of the list for "Einbringung Haushaltsgesetz 2021 Allgemeine Finanzdebatte (einschl. Epl 08, 20)"."""
    note = clean_text(position.get("abstract") or "")
    if not re.match(r"Epl \d\d\b|Einbringung Haushaltsgesetz\b|Schlussrunde", note):
        return set()
    listed = " ".join(re.findall(r"\bEpl (\d\d(?:(?:,| und) \d\d)*)\b", note))
    return ({f"Einzelplan {number}" for number in re.findall(r"\d\d", listed)}
            | ({FINANZDEBATTE} if re.search(r"\bAllgemeine[rn]? Finanzdebatte\b", note) else set())
            | ({SCHLUSSRUNDE} if note.startswith(SCHLUSSRUNDE) else set()))


def named_budget_debates(top: dict[str, Any]) -> set[str]:
    """The labels of the budget debates an item's ``top_id`` or heading names: "Einzelplan 04" for "Einzelplan 4"."""
    label = clean_text(top.get("top_id") or "")
    numbers = vote_links.einzelplan_numbers(f"{label} {top.get('heading') or ''}")
    return {f"Einzelplan {number:02d}" for number in numbers} | {
        debate for debate in (FINANZDEBATTE, SCHLUSSRUNDE) if label.startswith(debate)}


def budget_debate_positions(top: dict[str, Any], positions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The positions of a budget debate: the ones DIP notes its Einzelplan on, those of the Einzelpläne DIP says were
    debated with it, and those of the budget law and the Finanzplan for the whole day, whose notes send the reader to
    the Einzelpläne for the speakers. Neither the title nor a Drucksache of such a position says which debate of the
    day it is; the item's own label or heading does. The opening debate and the last round of a first reading often
    stand under the item of the budget law alone ("Tagesordnungspunkt 1"): there DIP's pages say it, where all Reden
    of the item, on more than one page, begin on those of the position (16 items in 813 sittings, no wrong one)."""
    debates = [(position, noted) for position in positions
               if (noted := noted_budget_debates(position)) and overlaps(top, position)]
    named, reden = named_budget_debates(top), page_span(top.get("page_range"))
    if not named and reden and reden[0] < reden[1]:
        for position, noted in debates:
            pages = position_pages(position)
            if noted & {FINANZDEBATTE, SCHLUSSRUNDE} and pages and pages[0] <= reden[0] and reden[1] <= pages[1]:
                named |= noted
    while together := set().union(*(noted for _position, noted in debates if noted & named)) - named:
        named |= together
    own = [position for position, noted in debates if noted & named]

    def for_the_day_of(position: dict[str, Any], debate: dict[str, Any]) -> bool:
        day, pages = position_pages(position), position_pages(debate)
        together = {str(linked.get("id")) for linked in position.get("mitberaten") or []} | {str(position.get("vorgang_id"))}
        return (day is not None and pages is not None and day[0] <= pages[0] and pages[1] <= day[1]
                and not noted_budget_debates(position) and str(debate.get("vorgang_id")) in together)

    return own + [position for position in positions if any(for_the_day_of(position, debate) for debate in own)]


def rede_place(activity: dict[str, Any]) -> tuple[int, str, str] | None:
    """Page, quarter page and surname of a Rede in DIP's records; None for another kind, such as a speaker on the
    agenda, and without a page."""
    place = protocol_cut._place(activity)
    return (*place, speech_kinds._last_word(activity.get("titel"))) if place and activity.get("aktivitaetsart") == protocol_cut.DIP_REDE else None


def named_steps(activities: list[dict[str, Any]]) -> dict[tuple[int, str, str], set[tuple[str, Any]]]:
    """The steps DIP names for each Rede of a sitting (``rede_place``), as Vorgang id and Vorgangsposition."""
    named: dict[tuple[int, str, str], set[tuple[str, Any]]] = {}
    for activity in activities:
        place = rede_place(activity)
        if place:
            named.setdefault(place, set()).update(
                (str(step.get("id")), step.get("vorgangsposition")) for step in activity.get("vorgangsbezug") or [])
    return named


#: Debates nothing is decided on. ``spoken_positions`` finds their items too, but the
#: Vorgang cache holds no answer for 15 of these Vorgänge, so an offline replay would lose the
#: Politikfelder of those items (TODOS.md, "Debates on no motion").
DEBATES_ON_NO_MOTION = frozenset({"Regierungserklärung", "Vereinbarte Debatte", "Aktuelle Stunde", "Ansprache/Erklärung/Mitteilung"})


def spoken_readings(top: dict[str, Any], positions: list[dict[str, Any]],
                    named: dict[tuple[int, str, str], set[tuple[str, Any]]]) -> list[dict[str, Any]]:
    """The readings of a Gesetz, a motion or a report debated under an item (``spoken_positions``), not the
    ``DEBATES_ON_NO_MOTION``. The debates of a budget share one label and often a page: ``budget_debate_positions``
    tells them apart."""
    readings = [position for position in positions
                if position.get("vorgangstyp") not in DEBATES_ON_NO_MOTION and not noted_budget_debates(position)]
    return spoken_positions(top, readings, named)


def stored_reden(top: dict[str, Any]) -> set[tuple[int, str, str]]:
    """The Reden of an item, parsed or of a cached report, as ``rede_place`` gives those of DIP."""
    return {(place["page"], place.get("quadrant") or "", speech_kinds._last_word(speech["speaker"]["display_name"]))
            for speech in top.get("speeches") or top.get("xml_speakers") or [] if (place := speech.get("source_page"))}


def spoken_positions(top: dict[str, Any], positions: list[dict[str, Any]],
                     named: dict[tuple[int, str, str], set[tuple[str, Any]]]) -> list[dict[str, Any]]:
    """The ``positions`` debated under an item, parsed or of a cached report: those that list one of its Reden, or that
    DIP names (``named_steps``) for one that begins on their pages. Both, because DIP cuts either list after four: a
    debate on more Vorgänge, and the later part of an interrupted one, need the other. DIP lists a vote taken later in
    the sitting as a second position with the same label."""
    reden = stored_reden(top)
    begun: dict[tuple[str, Any], set[int]] = {}
    for place in reden:
        for step in named.get(place, ()):
            begun.setdefault(step, set()).add(place[0])

    def debated(position: dict[str, Any]) -> bool:
        if any(rede_place({**entry, "fundstelle": entry}) in reden for entry in position.get("aktivitaet_anzeige") or []):
            return True
        pages = position_pages(position)
        step = (str(position.get("vorgang_id")), position.get("vorgangsposition"))
        return pages is not None and any(pages[0] <= page <= pages[1] for page in begun.get(step, ()))

    return [position for position in positions if debated(position)] if reden else []


def activity_page(activity: dict[str, Any]) -> int | None:
    fundstelle = activity.get("fundstelle") or {}
    return page_number(fundstelle.get("seite") or fundstelle.get("anfangsseite"))


def activity_in_top(activity: dict[str, Any], top: dict[str, Any]) -> bool:
    page = activity_page(activity)
    page_range = top.get("page_range") or {}
    start_ref = page_range.get("start")
    end_ref = page_range.get("end")
    if page is None or not start_ref or not end_ref:
        return False
    start = page_number(start_ref.get("page"))
    end = page_number(end_ref.get("page"))
    return start is not None and end is not None and start <= page <= end


def compact_position(position: dict[str, Any]) -> dict[str, Any]:
    fundstelle = position.get("fundstelle") or {}
    return {
        "id": position.get("id"),
        "vorgang_id": position.get("vorgang_id"),
        "vorgangsposition": position.get("vorgangsposition"),
        "vorgangstyp": position.get("vorgangstyp"),
        "titel": position.get("titel"),
        "dokumentart": position.get("dokumentart"),
        "aktivitaet_anzahl": position.get("aktivitaet_anzahl"),
        "source": {
            "dokumentnummer": fundstelle.get("dokumentnummer"),
            "seite": fundstelle.get("seite"),
            "anfangsseite": fundstelle.get("anfangsseite"),
            "endseite": fundstelle.get("endseite"),
            "pdf_url": fundstelle.get("pdf_url"),
            "xml_url": fundstelle.get("xml_url"),
        },
        "mitberaten": position.get("mitberaten") or [],
    }


#: The Vorgangstypen whose positions are stored whether or not the Bundestag decided
#: anything on them, so that a motion without a stored decision has none in DIP either.
MOTION_TYPES = frozenset({"Antrag", derive.ENTSCHLIESSUNGSANTRAG})


def positions_without_item(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The raw positions of the sitting that no Tagesordnungspunkt of ``report`` lists
    and the store keeps all the same, in DIP's order: those of a Gesetzgebung or a
    motion, and any other on which DIP records a decision or a referral. A motion is
    often referred or decided without a debate, and then no item lists it. Left out
    are questions, notices and Unterrichtungen on which nothing was decided."""
    assigned = {
        str(position.get("id"))
        for item in report.get("agenda_items") or []
        for position in (item.get("api") or {}).get("positions") or []
    }
    return [
        position
        for position in (report.get("api_records") or {}).get("vorgangspositionen") or []
        if isinstance(position, dict) and position.get("id") and position.get("vorgang_id") and str(position["id"]) not in assigned
        and (derive.is_gesetzgebung(position) or position.get("vorgangstyp") in MOTION_TYPES
             or position.get("beschlussfassung") or position.get("ueberweisung"))
    ]


def law_positions_without_item(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The Gesetzgebung positions among ``positions_without_item``: the readings the
    page of a Gesetz lists apart. A position a later run assigns leaves this list and
    stands on its item."""
    return [position for position in positions_without_item(report) if derive.is_gesetzgebung(position)]


def compact_activity(activity: dict[str, Any]) -> dict[str, Any]:
    fundstelle = activity.get("fundstelle") or {}
    return {
        "id": activity.get("id"),
        "aktivitaetsart": activity.get("aktivitaetsart"),
        "titel": activity.get("titel"),
        "person_id": activity.get("person_id"),
        "seite": fundstelle.get("seite"),
        "pdf_url": fundstelle.get("pdf_url"),
        "vorgangsbezug_anzahl": activity.get("vorgangsbezug_anzahl"),
    }


def compact_person(person: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": person.get("id"),
        "titel": person.get("titel"),
        "namenszusatz": person.get("namenszusatz"),
        "vorname": person.get("vorname"),
        "nachname": person.get("nachname"),
        "fraktion": person.get("fraktion"),
        "funktion": person.get("funktion"),
        "wahlperiode": person.get("wahlperiode"),
        "basisdatum": person.get("basisdatum"),
        "aktualisiert": person.get("aktualisiert"),
    }


def compact_drucksache_position(position: dict[str, Any]) -> dict[str, Any]:
    fundstelle = position.get("fundstelle") or {}
    return {
        "vorgang_id": position.get("vorgang_id"),
        "vorgangsposition_id": position.get("id"),
        "vorgangsposition": position.get("vorgangsposition"),
        "titel": position.get("titel"),
        "dokumentnummer": fundstelle.get("dokumentnummer"),
        # BT or BR: the two number Drucksachen independently, so the number
        # alone does not name one (persist keys a document by both).
        "herausgeber": fundstelle.get("herausgeber"),
        "drucksachetyp": fundstelle.get("drucksachetyp"),
        "datum": fundstelle.get("datum"),
        "url": fundstelle.get("pdf_url"),
        "urheber": fundstelle.get("urheber") or [],
    }


def unique_by(items: list[dict[str, Any]], keys: tuple[str, ...]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        key = tuple(item.get(k) for k in keys)
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def normalize_faction(value: str | None) -> str:
    """derive.zusammenschluss, with "Unbekannt" where it names nothing (the
    vote pages need a label for every Fraktion row)."""
    return derive.zusammenschluss(value) or "Unbekannt"


def vote_counts_from_csv(value: str | None, missing: int | None = 0) -> dict[str, int | None]:
    """The four counts of a ``data-chart-values`` string; a count the string
    does not give becomes ``missing``. A vote's total passes ``None`` so a
    tally the source never printed is stored as NULL, not as an invented 0."""
    numbers: list[int | None] = [int(part) for part in re.findall(r"\d+", value or "")[:4]]
    numbers.extend([missing] * (4 - len(numbers)))
    return dict(zip(VOTE_KEYS, numbers))


def vote_total(counts: dict[str, int]) -> int:
    return sum(int(counts.get(key) or 0) for key in VOTE_KEYS)


def special_majority_procedure(title: str | None = None, procedure_context: Any = None) -> str | None:
    """Identify the procedure, not a mere reference to a constitutional article."""
    text = " ".join(str(value or "") for value in (title, procedure_context))
    patterns = {
        # A reference such as "Antrag zur Änderung des Grundgesetzes" is
        # not itself an amendment procedure. Require legislation/entwurf
        # evidence as well as the constitutional subject.
        "constitutional_amendment": r"(?:Änderung|Änderungen)\s+(?:des\s+)?Grundgesetz|Grundgesetzänderung|Verfassungsänderung",
        "confidence": r"Vertrauensfrage|Vertrauensantrag|Vertrauen\s+auszusprechen",
        "no_confidence": r"(?:konstruktiv\w*\s+)?Misstrauensvotum|Misstrauensantrag",
        "chancellor_election": r"Kanzlerwahl|Wahl\s+(?:des|eines|der|einer)\s+Bundeskanzler",
    }
    for kind, pattern in patterns.items():
        if not re.search(pattern, text, re.I):
            continue
        if kind == "constitutional_amendment" and not re.search(
            r"\b(?:Gesetz|Gesetzentwurf|Gesetzgebung|Änderungsgesetz|Entwurf|Grundgesetzänderung|Verfassungsänderung)\b", text, re.I
        ):
            continue
        return kind
    return None


def vote_result(
    *, official: str | None, dip: str | None = None, yes_count: int, no_count: int, special_majority: bool = False,
) -> tuple[str | None, str | None]:
    """The ballot's outcome and its source: bundestag.de's word leads, then the
    decision DIP records on it, then Ja against Nein. Where a special majority
    was needed, Ja against Nein proves nothing: without either word the outcome stays unknown."""
    if official in ("accepted", "rejected"):
        return official, "official"
    if dip in ("accepted", "rejected"):
        return dip, "dip"
    if special_majority:
        return None, None
    if yes_count == 0 and no_count == 0:
        return None, None
    return ("accepted" if yes_count > no_count else "rejected"), "derived"


# --- Protocol evidence for what a vote was about -------------------------------
#
# The chair announces a Beschlussempfehlung before it is voted on ("Der Ausschuss
# empfiehlt in seiner Beschlussempfehlung auf Drucksache N, den Antrag ... auf
# Drucksache A abzulehnen."). That sentence, not the roll-call title, says which
# way the recommendation points. Only the chair's paragraphs of the sitting
# proceedings count: a speech or a §31 declaration in the annex repeats the same
# words ("lehne den Antrag ... ab") without announcing anything.

_ABBREVIATION_RE = re.compile(
    r"\b(?:Dr|Nr|Prof|Abs|Art|Buchst|bzw|ca|Mio|Mrd|Ziff|Anl|Dipl|Ing|Rn|vgl|ggf|usw|etc|ff)\.|(?<=[ (])\d{1,2}\.(?=\s)"
)
_QUOTED_RE = re.compile(r"„[^“]*“")
_RECOMMENDS_RE = re.compile(r"\bempfiehl\w*", re.I)
_REJECT_PHRASE_RE = re.compile(r"\babzulehnen\b|\bAblehnung\s+(?:des|der|eines)\s+Antr", re.I)
_ACCEPT_PHRASE_RE = re.compile(r"\banzunehmen\b|\bAnnahme\s+(?:des|der|eines)\s+Antr", re.I)
_ANTRAG_WORD_RE = re.compile(r"\bAntr(?:ag|ages|ags|äge|ägen)\b")
_RECOMMENDATION_NEGATION_RE = re.compile(r"\b(?:nicht|kein\w*|ohne)\b", re.I)
_CLAUSE_SPLIT_RE = re.compile(r"[;,]?\s+(?:und|sowie)\s+(?=unter\s+Buchstabe)|;\s*")
# "Beschlussempfehlung (des Ausschusses ...) auf Drucksache N": the Drucksache of the
# recommendation itself, not one named after an Antrag or Gesetzentwurf.
_RECOMMENDATION_DOCUMENT_RE = re.compile(
    r"Beschlussempfehlung(?:(?!Antr|Gesetzentwurf|Entwurf|Ablehnung|Annahme|empfiehl|Drucksache).){0,120}?"
    r"\bauf\s+(?:der\s+|den\s+)?Drucksachen?\s+((?:[0-9]{1,2}/[0-9]{1,6}(?:\s*\(neu\))?(?:,|\s+und)?\s*)+)"
)
_DIP_REJECTING_RECOMMENDATION_RE = re.compile(r"Beschlussempfehlung\s+auf\s+Ablehnung", re.I)
# DIP's Beschlusstenor says what became of the Vorlage.
_DIP_TENOR_RE = re.compile(r"\s*(Annahme|Zustimmung|Ablehnung|Zurückweisung)\b(?!.*Beschlussempfehlung)", re.I | re.S)
#: A Beschlusstenor that says the Vorlage a committee reports on was accepted. The committee's version is always one of
#: such a Vorlage; the other wordings are only where the Vorgang is an Antrag or a Verordnung: in others (Wahlprüfung,
#: Petition, Immunität) the Beschlussempfehlung itself is the Vorlage (vote 989), and a bare "Annahme" is said of a
#: Vermittlungsvorschlag.
_DIP_VORLAGE_ACCEPTED_RE = re.compile(
    r"\s*(?:(?P<version>Annahme in Ausschussfassung)|Annahme der Vorlage|Zustimmung)\b"
    r"(?!.*(?:Beschlussempfehlung|Entschließung|Änderungsantr))", re.I | re.S)
_DIP_VORLAGE_VORGANG_RE = re.compile(r"\b(?:Antrag|Rechtsverordnung)$")
_DIP_TENOR_OUTCOMES = {"annahme": "accepted", "zustimmung": "accepted", "ablehnung": "rejected", "zurückweisung": "rejected"}
DIP_DECISION_SOURCE = "bundestag-dip-beschlussfassung"
# What the chair's announcements say about one vote's recommendation; "none"
# when no announcement is attributable to it.
ProtocolDirection = Literal["reject", "accept", "conflict", "none"]


def _protocol_sentences(text: str) -> list[str]:
    """Sentences of one chair paragraph; periods inside quoted titles, after
    abbreviations and after an ordinal ("3. Ausschuss") do not end one."""
    protected = _QUOTED_RE.sub(lambda m: m.group(0).replace(".", "․"), text)
    protected = _ABBREVIATION_RE.sub(lambda m: m.group(0).replace(".", "․"), protected)
    return [part.replace("․", ".").strip() for part in re.split(r"(?<=[.!?])\s+", protected) if part.strip()]


def _document_numbers_in(text: str) -> list[str]:
    return list(dict.fromkeys(derive.VOTE_DOCUMENT_NUMBER_RE.findall(text)))


def _copy_element(elem: ET.Element) -> ET.Element:
    """A deep copy of ``elem`` (tag, attributes, text and tails), its own tail
    left out. Walks with an explicit stack, so deep nesting raises no
    ``RecursionError``, and nothing is serialized, so a text tail after ``elem``
    cannot make the copy unreadable."""
    copy = ET.Element(elem.tag, dict(elem.attrib))
    copy.text = elem.text
    stack = [(elem, copy)]
    while stack:
        source, target = stack.pop()
        for child in source:
            child_copy = ET.SubElement(target, child.tag, dict(child.attrib))
            child_copy.text, child_copy.tail = child.text, child.tail
            stack.append((child, child_copy))
    return copy


def chair_paragraph_texts(root: ET.Element) -> list[tuple[str, str]]:
    """(top_id, text) of uninterrupted chair passages, joining adjacent
    paragraphs so an announcement can continue into the next one. Speeches,
    TOP boundaries, annexes and front matter never supply chair context."""
    paragraphs: list[tuple[str, str]] = []
    continued = False

    def chair_text(paragraph: ET.Element) -> str:
        copy = _copy_element(paragraph)
        for note in copy.findall(".//fussnote"):
            tail = note.tail
            note.clear()
            note.tail = tail
        for mark in copy.findall(".//sup"):
            mark.text = None
        return elem_text(copy)

    def append_chair(paragraph: ET.Element, top_id: str) -> None:
        nonlocal continued
        text = chair_text(paragraph)
        if continued:
            paragraphs[-1] = (top_id, f"{paragraphs[-1][1]} {text}")
        else:
            paragraphs.append((top_id, text))
        continued = True

    for top in root.findall("./sitzungsverlauf/tagesordnungspunkt"):
        top_id = top.get("top-id") or ""
        continued = False
        for child in top:
            if child.tag == "p":
                if not (child.get("klasse") or "").startswith("T_"):
                    append_chair(child, top_id)
                else:
                    continued = False
            elif child.tag == "rede":
                chair = False
                for part in child:
                    if part.tag == "name":
                        chair = True
                    elif part.tag == "p" and part.get("klasse") == protocol_text.KLASSE_REDNER:
                        chair = False
                        continued = False
                    elif chair and part.tag == "p":
                        append_chair(part, top_id)
                    elif part.tag == "p":
                        continued = False
            else:
                continued = False
    return paragraphs


#: "namentliche Schlussabstimmung", "namentlich über … abgestimmt", "stimmen wir namentlich ab". Wide on
#: purpose, a page mark in between included: only the absence is read as a proof.
_ROLL_CALL_WORDS_RE = re.compile(r"\bnamentlich\w*(?:\W.{0,120}?ab(?:ge|zu)?stimm| ab\b)", re.IGNORECASE)


def names_roll_call_vote(root: ET.Element) -> bool:
    """Whether the Protokoll speaks of a namentliche Abstimmung anywhere. A whole one
    that never does had none: on 2026-12-31 all 314 sittings with votes said it, and
    439 of the 499 without did not. The words alone prove no vote: a speaker can
    mention an earlier one. A first edition may stop before the vote (E16)."""
    return _ROLL_CALL_WORDS_RE.search(" ".join(" ".join(root.itertext()).split())) is not None


def parse_vote_recommendations(root: ET.Element) -> list[dict[str, Any]]:
    """The chair's recommendation announcements about an Antrag, one record per
    clause: direction (reject, accept or conflict), the Antrag's Drucksachen,
    the Beschlussempfehlung's, and the clause as excerpt. Wording the parser
    does not understand yields nothing, never a guess."""
    records: list[dict[str, Any]] = []
    for paragraph_index, (top_id, text) in enumerate(chair_paragraph_texts(root)):
        context_numbers: list[str] = []
        for sentence in _protocol_sentences(text):
            named = _RECOMMENDATION_DOCUMENT_RE.search(sentence)
            if not _RECOMMENDS_RE.search(sentence):
                if named:
                    context_numbers = _document_numbers_in(named.group(1))
                continue
            # A later clause ("... und unter Buchstabe b den Antrag ... abzulehnen")
            # speaks of the Beschlussempfehlung its sentence named first.
            if named:
                context_numbers = _document_numbers_in(named.group(1))
            # The words of a quoted Antrag title ("Kein Heizungsgesetz ...") say nothing
            # about the recommendation: judge the clause with its quotes blanked out.
            masked = _QUOTED_RE.sub(lambda m: " " * len(m.group(0)), sentence)
            bounds = [0, *(pos for m in _CLAUSE_SPLIT_RE.finditer(masked) for pos in (m.start(), m.end())), len(sentence)]
            for start, end in zip(bounds[::2], bounds[1::2]):
                clause, plain = sentence[start:end], masked[start:end]
                rejects, accepts = _REJECT_PHRASE_RE.search(plain), _ACCEPT_PHRASE_RE.search(plain)
                antrag = _ANTRAG_WORD_RE.search(plain)
                if not (rejects or accepts) or antrag is None:
                    continue
                direction = "conflict" if (rejects and accepts) or _RECOMMENDATION_NEGATION_RE.search(plain) else (
                    "reject" if rejects else "accept"
                )
                recommendation_numbers = _document_numbers_in(clause[: antrag.start()]) or list(context_numbers)
                records.append({
                    "top_id": top_id,
                    "paragraph": paragraph_index,
                    "direction": direction,
                    "antrag_numbers": _document_numbers_in(clause[antrag.start():]),
                    "recommendation_numbers": recommendation_numbers,
                    "excerpt": derive.clamp_text(clause, 300),
                })
    return records


def protocol_recommendation_evidence(
    vote: dict[str, Any], records: list[dict[str, Any]], sitting_votes: list[dict[str, Any]]
) -> tuple[ProtocolDirection, dict[str, Any] | None]:
    """What the chair's announcements say about this vote's recommendation.

    ("none", None): no announcement is attributable; fall back to other evidence.
    ("conflict", None): attributable evidence disagrees, fits several votes, or
    does not show that the Abstimmungsgegenstand is the Beschlussempfehlung;
    the direction stays unknown.
    ("reject" | "accept", record): every attributable announcement agrees."""
    numbers = set(vote.get("document_numbers") or [])
    if not numbers or not records:
        return "none", None

    def fits(record: dict[str, Any], candidate: dict[str, Any]) -> bool:
        candidate_numbers = set(candidate.get("document_numbers") or [])
        return bool(
            record["antrag_numbers"]
            and set(record["antrag_numbers"]) <= candidate_numbers
            and set(record["recommendation_numbers"]) <= candidate_numbers
        )

    matching = [record for record in records if fits(record, vote)]
    if not matching:
        return "none", None
    # One announcement fitting two votes of the sitting (a shared Drucksache) is
    # attributed to none of them, unless the listings' Abstimmungsgegenstand separates them.
    own_id = str(vote.get("id"))
    rivals = [other for other in sitting_votes if str(other.get("id")) != own_id and any(fits(r, other) for r in matching)]
    if any(derive.abstimmungsgegenstand(other) != "vorlage" for other in rivals):
        return "conflict", None
    # The Antrag's number alone fits a vote on the Antrag itself just as well: the
    # listing must open with the Beschlussempfehlung, or the chair must name a
    # Beschlussempfehlung Drucksache that is among the vote's.
    if derive.abstimmungsgegenstand(vote) != "beschlussempfehlung" and not any(record["recommendation_numbers"] for record in matching):
        return "conflict", None
    directions = {record["direction"] for record in matching}
    if directions != {"reject"} and directions != {"accept"}:
        return "conflict", None
    return directions.pop(), matching[0]


def dip_decision_evidence(decisions: list[DipDecision]) -> str | None:
    """The excerpt of a DIP decision saying the ballot it is on was on a
    Beschlussempfehlung to reject, else None."""
    # A decision on the vote that does not say so leaves the direction open, as a chair's conflict does.
    if not decisions or not all(_DIP_REJECTING_RECOMMENDATION_RE.search(decision.note) for decision in decisions):
        return None
    chosen = min(decisions, key=lambda decision: (sorted(decision.numbers), decision.note))
    return f"Drucksache {', '.join(sorted(chosen.numbers))}: {chosen.note}" if chosen.numbers else chosen.note


def dip_acceptance_evidence(vote: Mapping[str, Any], decisions: list[DipDecision]) -> str | None:
    """The excerpt of the DIP decisions that show a ballot on a Beschlussempfehlung was on one to accept, else None: the
    ballot passed and the Vorlage the committee reports on was accepted by it. Had the recommendation been to reject, the
    Vorlage had fallen. A tie or a Nein majority proves nothing, and neither does a decision without a Beschlusstenor or
    one that may speak of the Beschlussempfehlung itself (``_DIP_VORLAGE_ACCEPTED_RE``)."""
    def vorlage_accepted(decision: DipDecision) -> bool:
        match = _DIP_VORLAGE_ACCEPTED_RE.match(decision.tenor)
        return bool(match and (match["version"] or _DIP_VORLAGE_VORGANG_RE.search(decision.vorgang)))

    if (not decisions or derive.abstimmungsgegenstand(vote) != "beschlussempfehlung"
            or not all(decision.tally[0] > decision.tally[1] for decision in decisions)
            or any(_DIP_REJECTING_RECOMMENDATION_RE.search(decision.note) for decision in decisions)
            or not all(map(vorlage_accepted, decisions))):
        return None
    chosen = min(decisions, key=lambda decision: (sorted(decision.numbers), decision.note))
    said = f"{chosen.note} ({chosen.tenor})"
    return f"Drucksache {', '.join(sorted(chosen.numbers))}: {said}" if chosen.numbers else said


def dip_ballot_result(vote: dict[str, Any], decisions: list[DipDecision]) -> str | None:
    """How the ballot ended by the ``decisions`` DIP records on it, None where they do
    not settle it. DIP's Beschlusstenor speaks of the Vorlage, the result of what was
    voted on: where that was a recommendation to reject (``inverted``), the tenor is
    turned once here, and ``derive.vote_outcome`` turns it back for the Antrag.

    The tally sets the bounds. No majority rule accepts anything with Ja at or below
    Nein. A rejection despite more Ja needs a special majority, so the tenor counts
    there only for a vote on the Vorlage itself or where DIP names that majority;
    otherwise the ballot may have been on a recommendation to reject nothing establishes.
    "Zurückweisung" never counts there: a vote on an Einspruch falls with it (Ordnungsrufe,
    votes 514 and 741), a vote on rejecting the Bundesrat's Einspruch (Art. 77 Abs. 4 GG) passes."""
    words = [match.group(1).lower() if (match := _DIP_TENOR_RE.match(decision.tenor)) else "" for decision in decisions]
    outcomes = {_DIP_TENOR_OUTCOMES.get(word) for word in words}
    if len(outcomes) != 1:
        return None
    outcome = outcomes.pop()
    rejecting = bool(vote.get("inverted"))
    if outcome is None or (not rejecting and any(_DIP_REJECTING_RECOMMENDATION_RE.search(decision.note) for decision in decisions)):
        return None
    if rejecting:
        outcome = "rejected" if outcome == "accepted" else "accepted"
    yes_count, no_count, _ = decisions[0].tally
    if outcome == "accepted":
        return outcome if yes_count > no_count else None
    explained = not rejecting and "zurückweisung" not in words and (
        derive.abstimmungsgegenstand(vote) == "vorlage" or any(decision.majority for decision in decisions)
    )
    return outcome if yes_count <= no_count or explained else None


def vote_procedure_type(vote: dict[str, Any], decisions: list[DipDecision], vorgang: str = "") -> str | None:
    """The kind of special-majority procedure the ballot belongs to, read from the
    Vorgang DIP records its decision under; where no decision binds, from the vote's
    own listing and ``vorgang``, the one Vorgang that holds all its Drucksachen. Never
    from another Vorgang on the same Beschlussempfehlung: an ordinary bill debated
    with a Grundgesetz amendment is none (612, 613, 624). DIP naming the majority of
    the members (679) rules out an amendment, which needs two thirds."""
    listing = " ".join(str(vote.get(field) or "") for field in ("title", "description", "vote_heading"))
    own = sorted({decision.vorgang for decision in decisions if decision.vorgang}) or [listing, vorgang]
    kind = next((found for found in map(special_majority_procedure, own) if found), None)
    if kind == "constitutional_amendment" and any(decision.majority == "Absolute Mehrheit" for decision in decisions):
        return None
    return kind


def _text_recommendation_inversion(
    vote: dict[str, Any], documents: list[dict[str, Any]] | None = None
) -> tuple[Literal["reject", "blocked", "none"], str | None, str | None]:
    """("reject", source, text) when vote-specific wording or an unambiguous
    matched DIP recommendation says the Antrag is to be rejected; ("blocked", ...)
    when attributable text accepts or negates; else ("none", ...)."""
    reject = re.compile(r"Ablehnung\s+(?:eines|des|der)\s+(?:Antrag|Anträge)|(?:den|der|dem)\s+Antrag\b.{0,180}?(?:abzulehnen|ablehnen)", re.I)
    accept = re.compile(r"Annahme\s+(?:eines|des|der)\s+Antrag|(?:den|der|dem)\s+Antrag\b.{0,180}?anzunehmen", re.I)
    evidence = [("bundestag-roll-call", str(vote.get(field) or ""))
                for field in ("title", "description", "vote_heading")]
    numbers = set(vote.get("document_numbers") or [])
    for doc in documents or []:
        if doc.get("dokumentnummer") not in numbers:
            continue
        text = str(doc.get("titel") or "")
        # A recommendation naming another document cannot establish this vote.
        named = set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(text))
        if named - numbers:
            continue
        evidence.append(("bundestag-dip", text))
    rejection = None
    negation = re.compile(r"\b(?:nicht|kein\w*|ohne)\b", re.I)
    for source, text in evidence:
        # All attributable evidence must agree, including across fields and
        # documents. Negated wording never proves a recommendation to reject.
        if accept.search(text):
            return "blocked", None, None
        for match in reject.finditer(text):
            clause_start = max(text.rfind(mark, 0, match.start()) for mark in (".", ";", "\n")) + 1
            if negation.search(text[clause_start:match.end()]):
                return "blocked", None, None
            if rejection is None:
                rejection = (source, text)
    if rejection is not None:
        return "reject", rejection[0], rejection[1]
    return "none", None, None


def recommendation_inversion(
    vote: dict[str, Any],
    documents: list[dict[str, Any]] | None = None,
    protocol_evidence: tuple[ProtocolDirection, dict[str, Any] | None] | None = None,
    dip_decision: str | None = None,
    dip_acceptance: str | None = None,
) -> tuple[bool | None, str | None, str | None]:
    """Whether a Ja on this vote rejects an Antrag, with the evidence behind it:
    True for a Beschlussempfehlung to reject, False for one to accept, None where
    neither is established or the vote is on the Vorlage itself. False needs the
    chair's announcement or DIP's decision on the ballot, with nothing against it.

    The chair's announcement in the sitting's proceedings leads. Without one,
    vote-specific wording, an unambiguous matched DIP recommendation or a DIP
    decision on the ballot counts, but never against attributable protocol
    evidence of any other reading."""
    direction, record = protocol_evidence or ("none", None)
    # A roll-call listing that opens with the Vorlage itself ("Gesetzentwurf der
    # ...", "Antrag der ...") is a vote on it: Ja is for the Vorlage even where a
    # title says "ablehnen".
    if derive.abstimmungsgegenstand(vote) == "vorlage":
        return None, None, None
    text_state, text_source, text_excerpt = _text_recommendation_inversion(vote, documents)
    if direction == "reject" and record is not None:
        if text_state == "blocked":
            return None, None, None
        return True, "bundestag-protocol", record["excerpt"]
    if direction == "conflict":
        return None, None, None
    if direction == "accept":
        # A title or a DIP decision that says otherwise leaves the direction open.
        if record is None or text_state == "reject" or dip_decision is not None:
            return None, None, None
        return False, "bundestag-protocol", record["excerpt"]
    if text_state == "reject":
        return True, text_source, text_excerpt
    if dip_decision is not None and text_state != "blocked":
        return True, DIP_DECISION_SOURCE, dip_decision
    if dip_acceptance is not None:
        return False, DIP_DECISION_SOURCE, dip_acceptance
    return None, None, None


def _recorded_official_result(vote: dict[str, Any]) -> str | None:
    official = vote.get("official_result")
    if official is None and vote.get("result_source") == "official":
        official = vote.get("result_raw")
    return official


def interpret_vote(
    vote: dict[str, Any],
    documents: list[dict[str, Any]] | None = None,
    protocol_evidence: tuple[ProtocolDirection, dict[str, Any] | None] | None = None,
    dip_decision: str | None = None,
    dip_decisions: list[DipDecision] | None = None,
    vorgang: str = "",
    dip_acceptance: str | None = None,
) -> None:
    inverted, source, excerpt = recommendation_inversion(vote, documents, protocol_evidence, dip_decision, dip_acceptance)
    vote.update(inverted=inverted, inversion_source=source, inversion_excerpt=excerpt)
    decisions = dip_decisions or []
    vote["procedure_type"] = vote_procedure_type(vote, decisions, vorgang)
    official = _recorded_official_result(vote)
    # Preserve the official outcome and its scope across reinterpretation.
    # Consumers already distinguish application outcomes from recommendations.
    counts = vote.get("total") or {}
    vote["result_raw"], vote["result_source"] = vote_result(
        official=official, dip=dip_ballot_result(vote, decisions),
        yes_count=int(counts.get("yes") or 0), no_count=int(counts.get("no") or 0),
        special_majority=vote["procedure_type"] is not None or any(decision.majority for decision in decisions),
    )
    if vote["result_source"] != "official":
        vote["result_scope"] = "proposition"


def _read_contradicted_official_result(vote: dict[str, Any], dip_decision: str | None = None) -> None:
    """The ballot was on a Beschlussempfehlung to reject, so a Ja majority cannot
    have accepted the Antrag: where a page's box says so (vote 990,
    docs/source-errors.md E6), its word is the ballot's, as the page's own Beschluss
    list and the protocol have it. Nothing proves such a mismatch for a Nein
    majority: the Antrag can fall or stand in a vote of its own. Runs once the
    sitting's evidence is in, since a title alone can read as a rejection the
    chair then refutes. Only the chair's announcement or DIP's decision on the
    ballot says what the ballot was on: an inversion read only from a roll-call or
    Drucksache title leaves the page's word about the Antrag. A title outranks DIP
    as the recorded ``inversion_source``, so a DIP decision bound to the ballot
    (``dip_decision``) counts here whichever source the inversion names."""
    counts = vote.get("total") or {}
    ballot_evidence = vote.get("inversion_source") in ("bundestag-protocol", DIP_DECISION_SOURCE) or dip_decision is not None
    if (vote.get("inverted") and ballot_evidence
            and vote.get("result_source") == "official" and vote.get("result_raw") == "accepted"
            and vote.get("result_scope") == "application" and int(counts.get("yes") or 0) > int(counts.get("no") or 0)):
        vote["result_scope"] = "proposition"


def position_drucksache_numbers(position: dict[str, Any], vorgang_numbers: Callable[[str], set[str]]) -> set[str]:
    """The Drucksachen a Vorgang position links to: those of its Vorgang and of
    every Vorgang beraten with it, as ``vorgang_numbers`` knows them."""
    numbers: set[str] = set()
    if position.get("vorgang_id"):
        numbers |= vorgang_numbers(str(position["vorgang_id"]))
    for linked in position.get("mitberaten") or []:
        if linked.get("id"):
            numbers |= vorgang_numbers(str(linked["id"]))
    return numbers


def interpret_sitting_votes(
    agenda_items: list[dict[str, Any]],
    sitting_votes: list[dict[str, Any]],
    recommendations: list[dict[str, Any]] | None,
    sitting_positions: list[dict[str, Any]] | None = None,
) -> None:
    """Interpret every vote of one sitting from its stored evidence, the same
    way online and on replay: the Drucksachen and Vorgang positions (with DIP's
    recorded decisions) the agenda items carry, plus the chair's recommendation
    announcements.

    ``agenda_items`` need ``api.linked_drucksachen``, ``api.raw.positions`` and
    ``votes``; ``sitting_votes`` are the votes no TOP claimed.
    ``sitting_positions`` are all the sitting's DIP Vorgang positions; only DIP's
    recorded decisions are read from them (see ``dip_decisions.vote_decisions``), each with
    the Vorgang it stands under. The evidence is gathered once per vote id from what
    all copies of a vote hold (``dip_decisions.vote_copies``), and every copy is
    interpreted from it alike.

    With ``recommendations`` None (no protocol XML at hand) a protocol-sourced
    direction already on a vote is kept rather than cleared. A present XML is
    the source and decides on its own, also when it announces nothing for a
    vote: the plan's "missing source evidence must not silently clear" means
    a missing XML (docs/plans/fix-vote-interpretation.md, step 4)."""
    documents = [doc for item in agenda_items for doc in (item.get("api") or {}).get("linked_drucksachen") or []]
    decisions = vote_decisions(agenda_items, sitting_positions)
    numbers_by_vorgang: dict[str, set[str]] = {}
    for doc in documents:
        if doc.get("vorgang_id") and doc.get("dokumentnummer"):
            numbers_by_vorgang.setdefault(str(doc["vorgang_id"]), set()).add(str(doc["dokumentnummer"]))
    positions = [position for item in agenda_items for position in ((item.get("api") or {}).get("raw") or {}).get("positions") or []
                 if isinstance(position, dict)]
    vorgang_texts = {
        str(vorgang): f"{record.get('titel') or ''} {record.get('vorgangstyp') or ''}".strip()
        for vorgang, record in [*((linked.get("id"), linked) for position in positions for linked in position.get("mitberaten") or []),
                                *((position.get("vorgang_id"), position) for position in positions)]
    }

    copied = vote_copies(agenda_items, sitting_votes)
    representatives = [representative for _, representative in copied]
    for copies, representative in copied:
        # An absent legacy key contributes no evidence; explicit null is a fresh
        # refusal. Conflicting copies lose the link rather than picking an order.
        debate_urls = {publication.vote_debate_url(copy.get("debate_url")) for copy in copies if "debate_url" in copy}
        if debate_urls:
            debate_url = next(iter(debate_urls)) if len(debate_urls) == 1 else None
            for copy in copies:
                copy["debate_url"] = debate_url
        numbers = set(representative["document_numbers"])
        vote_documents = [doc for doc in documents if doc.get("dokumentnummer") in numbers]
        official = next((o for o in map(_recorded_official_result, copies) if o is not None), None)
        scope = next((c.get("result_scope") for c in copies if _recorded_official_result(c) is not None and c.get("result_scope")), None)
        if recommendations is not None:
            evidence = protocol_recommendation_evidence(representative, recommendations, representatives)
        else:
            # No XML at hand: the announcement it once gave still leads, also over a title.
            kept = next(((c["inverted"], c.get("inversion_excerpt")) for c in copies
                         if c.get("inverted") is not None and c.get("inversion_source") == "bundestag-protocol"), None)
            evidence = ("reject" if kept[0] else "accept", {"excerpt": kept[1]}) if kept is not None else None
        subjects = {derive.abstimmungsgegenstand(copy) for copy in copies} - {None}
        if len(subjects) > 1:
            evidence = ("conflict", None)
        if official is not None:
            representative["official_result"] = official
            representative["result_scope"] = scope or "proposition"
        holding = [vorgang for vorgang, held in numbers_by_vorgang.items() if numbers and numbers <= held]
        own_decisions, name_the_subject = decisions_on_vote(representative, decisions, representatives)
        dip_decision = dip_decision_evidence(own_decisions) if name_the_subject else None
        dip_acceptance = dip_acceptance_evidence(representative, own_decisions) if name_the_subject else None
        own_decisions = own_decisions or agreed_on_tie(representative, decisions, representatives)
        interpret_vote(representative, documents=vote_documents, protocol_evidence=evidence,
                       dip_decision=dip_decision, dip_decisions=own_decisions,
                       vorgang=vorgang_texts.get(holding[0], "") if len(holding) == 1 else "",
                       dip_acceptance=dip_acceptance)
        _read_contradicted_official_result(representative, dip_decision)
        fields = ("inverted", "inversion_source", "inversion_excerpt", "procedure_type", "result_raw", "result_source", "result_scope")
        for vote in copies:
            vote.update({field: representative.get(field) for field in fields})
            if official is not None:
                vote["official_result"] = official


def interpret_report_votes(report: dict[str, Any], recommendations: list[dict[str, Any]] | None) -> None:
    """``interpret_sitting_votes`` on a stored report: its TOP votes and every
    other copy of a vote it holds (``dip_decisions.listed_votes``). Restore sitting-level votes older reports kept only there."""
    records = report.get("api_records") or {}
    report.setdefault("sitting_votes", records.get("sitting_votes") or [])
    interpret_sitting_votes(report.get("agenda_items") or [], listed_votes(report), recommendations,
                            records.get("vorgangspositionen"))
    report.setdefault("validation_summary", {})["vote_outcome_version"] = VOTE_OUTCOME_VERSION


_BESCHLUSS_SECTION_RE = re.compile(
    r'<h2 class="bt-artikel__aside-section-title">Beschluss</h2>(.*?)</div>\s*<div class="bt-artikel__aside-section">',
    re.S,
)
_VOTE_OUTCOME_WORD_RE = re.compile(r"\b(angenommen|abgelehnt)\b")
_VOTE_NEGATION_RE = re.compile(r"\bnicht\b", re.I)
# Where the next vote's narration starts: its "Gesamt" or its own tally.
_NEXT_TALLY_RE = re.compile(r"Gesamt|Ja:\s*\d")


def _beschluss_paragraphs(section_html: str) -> list[list[str]]:
    """The Beschluss section as paragraphs of plain-text lines: <p> and lists
    end a paragraph; <br> and list items end a line (live pages put the tally
    and its outcome in consecutive <li>s, "Gesamt: 716 Ja: 87 Nein: 626 ...",
    then "Gesetzentwurf ... abgelehnt"). A blank line ("<br/><br/>") is kept as
    "" so callers can see where one decision's block ends. Markup and entities
    are flattened."""
    paragraphs = []
    for block in re.split(r"</?(?:p|ul|ol)\b[^>]*>", section_html, flags=re.I):
        block = re.sub(r"(?:</?li\b[^>]*>\s*)+", "<br/>", block, flags=re.I)
        lines = [strip_tags(line) for line in re.split(r"<br\s*/?>", block, flags=re.I)]
        if any(lines):
            paragraphs.append(lines)
    return paragraphs


# The tally as bundestag.de prints it, whichever vote it belongs to.
_ANY_TALLY_RE = re.compile(r"Ja:\s*(\d+)\s*Nein:\s*(\d+)\b")
_ROLL_CALL_START_RE = re.compile(r"namentliche\s+Abstimmung", re.I)
# The page prints the tally read out in the sitting; ours is the final one from
# the Plenarprotokoll. Measured on 217 votes (docs/research/bundestag-vote-pages.md):
# they differ by 1-3 per side.
_PROVISIONAL_TALLY_TOLERANCE = 3


class BeschlussTally(NamedTuple):
    """One tally of a Beschluss section with the text that belongs to it."""

    yes: int
    no: int
    announcement: str  # the block's lines above the tally: the roll call, naming the Vorlage
    outcome_text: str  # what follows the tally, up to the next vote


def _beschluss_tallies(section_html: str) -> list[BeschlussTally]:
    """Every tally of a Beschluss section, in page order (see ``_official_vote_text``)."""
    tallies: list[BeschlussTally] = []
    paragraphs = _beschluss_paragraphs(section_html)
    for paragraph_index, lines in enumerate(paragraphs):
        for index, line in enumerate(lines):
            for match in _ANY_TALLY_RE.finditer(line):
                rest = line[match.end() :]
                boundary = _NEXT_TALLY_RE.search(rest)
                # The text that belongs to this vote: the rest of its line and, only when
                # no other vote started on that line, the next line up to the next tally.
                text = rest[: boundary.start()] if boundary else rest
                if not boundary and index + 1 < len(lines):
                    following = lines[index + 1]
                    next_boundary = _NEXT_TALLY_RE.search(following)
                    text = f"{text} {following[: next_boundary.start()] if next_boundary else following}"
                start = index
                while start > 0 and lines[start - 1]:
                    start -= 1
                announcement = " ".join([*lines[start:index], line[: match.start()]])
                if roll_call := list(_ROLL_CALL_START_RE.finditer(announcement)):
                    announcement = announcement[roll_call[-1].start() :]
                if not boundary and not any(lines[index + 1 :]) and paragraph_index + 1 < len(paragraphs):
                    if trailing := _trailing_outcome(paragraphs[paragraph_index + 1], announcement):
                        text = f"{text} {trailing}"
                tallies.append(BeschlussTally(int(match.group(1)), int(match.group(2)), announcement, text))
    return tallies


def _trailing_outcome(lines: list[str], announcement: str) -> str:
    """The outcome a live page sets in the paragraph after the tally list (vote
    996: a <ul> ending in the tally, then "<p><br/>Antrag 21/4466 abgelehnt</p>"):
    its first block of lines, only when it names documents of this very block
    and starts no other vote; else ""."""
    upcoming: list[str] = []
    for line in lines:
        if upcoming and not line:
            break
        if line:
            upcoming.append(line)
    text = " ".join(upcoming)
    named = set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(text))
    if named and named <= set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(announcement)) and not _NEXT_TALLY_RE.search(text):
        return text
    return ""


def _official_vote_text(
    detail_html: str, yes_count: int, no_count: int, document_numbers: list[str] | None = None
) -> str | None:
    """bundestag.de states a vote's result only as prose in the page's
    "Beschluss" section, never as a machine-readable field, and one page's
    Beschluss text can narrate several related votes (a Gesetzentwurf, then its
    Entschließungsantrag). The text of this vote's own block is found by
    its Drucksache number: the block's roll-call announcement names the
    Vorlage voted on, and a block naming only this vote's documents, uniquely,
    is this vote's even where its printed tally is the provisional one read
    out in the sitting (1-3 off ours per side).

    Without a unique document match the vote's own Ja/Nein counts are the only
    way to find its sentence, and they must match exactly and once.

    The outcome must follow the tally directly: on the same
    line before the next "Gesamt", or on the next line of the same paragraph
    ("Gesamt: 562 Ja:434 Nein:128 Enthaltungen --<br/>Gesetzentwurf
    angenommen"). Anything looser, a negation ("nicht angenommen") or both
    outcome words returns None - the caller then derives.

    A tally with no outcome line of its own (e.g. a unanimous show-of-hands
    decision needs no "Gesamt"/"Ja: N" marker) is not a boundary _NEXT_TALLY_RE
    recognizes, so the one-line lookahead can otherwise bleed into a completely
    unrelated neighboring decision's outcome word. When document_numbers is
    known and the attributed text names a *different*, specific document
    number, refuse rather than guess - a real outcome sentence often does not
    repeat its own Drucksache number at all (the fixture and several live
    pages read "Gesetzentwurf angenommen" with no number), so the check must
    not require a match, only reject a proven mismatch.

    A blank line ends a vote's block: live pages separate consecutive
    decisions with "<br/><br/>", so a tally-less neighbor (a show-of-hands item)
    sits behind a blank line and its outcome word is never adopted; only the
    line directly under the tally counts. Two decisions with no blank line
    between them remain indistinguishable (not observed on any live page).
    """
    section_match = _BESCHLUSS_SECTION_RE.search(detail_html)
    if not section_match:
        return None
    tallies = _beschluss_tallies(section_match.group(1))
    own = set(document_numbers or [])
    if own:
        # An exact tally cannot override a different document on the current roll-call announcement.
        tallies = [
            tally for tally in tallies
            if not (
                _ROLL_CALL_START_RE.search(tally.announcement)
                and (announced := set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(tally.announcement)))
                and not announced & own
            )
        ]
        # A block counts as this vote's by its documents: it names some of them
        # and none besides. One shared Drucksache, or several parts of one
        # recommendation, name the same documents in several blocks: not unique.
        identified = [
            tally for tally in tallies
            if (named := set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(f"{tally.announcement} {tally.outcome_text}"))) and named <= own
        ]
        if len(identified) == 1:
            (tally,) = identified
            if abs(tally.yes - yes_count) <= _PROVISIONAL_TALLY_TOLERANCE and abs(tally.no - no_count) <= _PROVISIONAL_TALLY_TOLERANCE:
                return tally.outcome_text
        elif len(identified) > 1:
            tallies = identified
    # Two votes in one section with identical tallies would be indistinguishable:
    # only a unique match is confident enough to call official.
    hits = [tally for tally in tallies if (tally.yes, tally.no) == (yes_count, no_count)]
    if len(hits) != 1:
        return None
    return hits[0].outcome_text


def official_vote_result(
    detail_html: str, yes_count: int, no_count: int, document_numbers: list[str] | None = None
) -> tuple[str | None, str]:
    """(outcome, scope) from the one Beschluss block of this vote. The outcome
    is "accepted", "rejected" or None (derive instead); the scope is
    "application" when the block names the Antrag itself as accepted or rejected
    and "proposition" when it speaks of the Beschlussempfehlung or a Vorlage."""
    text = _official_vote_text(detail_html, yes_count, no_count, document_numbers)
    if text is None:
        return None, "proposition"
    words = set(_VOTE_OUTCOME_WORD_RE.findall(text))
    # The negation check spans both lines: "ist nicht<br/>angenommen".
    if len(words) != 1 or _VOTE_NEGATION_RE.search(text):
        return None, "proposition"
    # Refuse only on a proven mismatch (the text names a specific OTHER
    # document): a genuine outcome sentence often names no number at all, so
    # absence of our own number is not itself suspicious.
    named_numbers = set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(text))
    if document_numbers and named_numbers and not named_numbers & set(document_numbers):
        return None, "proposition"
    outcome = "accepted" if words == {"angenommen"} else "rejected"
    scope = "application" if re.search(r"\bAntrag\b", text, re.I) and not re.search(r"Beschlussempfehlung", text, re.I) else "proposition"
    return outcome, scope


# bundestag.de publishes each roll-call vote's PDF/XLSX Namensliste on a page
# separate from the vote's own detail page (no XLSX link exists there at all,
# confirmed against several live votes), keyed by nothing the roll-call list
# shares - only a "DD.MM.YYYY: <title>" link label. Matching is therefore by
# (date, normalized title), never a derived URL pattern (blob ids are opaque
# and the "_xls"/"-xls" filename suffix is inconsistent across sittings).
DEFAULT_NAMENSLISTEN_LIST_ID = "462112-462112"
NAMENSLISTEN_LIST_ID_ENV = "BT_NAMENSLISTEN_LIST_ID"
NAMENSLISTEN_PAGE_LIMIT = 200


def namenslisten_list_url(list_id: str | None = None) -> str:
    # Like the roll-call list id, the catalog id can change per Wahlperiode.
    list_id = list_id or os.environ.get(NAMENSLISTEN_LIST_ID_ENV) or DEFAULT_NAMENSLISTEN_LIST_ID
    return (
        f"{BT_BASE_URL}/ajax/filterlist/de/parlament/plenum/abstimmung/liste/{list_id}"
        f"?offset=0&limit={NAMENSLISTEN_PAGE_LIMIT}"
    )


_NAMENSLISTEN_ROW_RE = re.compile(
    r'<a[^>]*class="e-linkListItem__anchor"[^>]*>\s*<span>\s*(\d{2}\.\d{2}\.\d{4}):\s*(.*?)\s*</span>',
    re.S,
)
_NAMENSLISTEN_XLSX_RE = re.compile(r'href="([^"]+\.xlsx)"')


def _is_publishable_xlsx_url(url: str) -> bool:
    # Checked at scrape time with the same allowlist render uses: an off-host
    # or non-https href would otherwise be cached in the dossier JSON and fail
    # every later (offline) render.
    try:
        publication.validate_external_url(url, "bundestag-roll-call")
    except (publication.PublicationStateError, ValueError):
        # urlsplit raises ValueError on e.g. "https://[broken"; an optional link
        # must never take the vote's other data down with it.
        return False
    return True


def namenslisten_blocks(html_text: str) -> list[str]:
    # Any row div starts a new block, regardless of attribute order or extra
    # classes (\b matches the class as a whole word anywhere in class=""):
    # otherwise a row without an XLSX would run into the next row and take
    # its file, or a markup change that reorders id/class would merge rows.
    return re.split(r'(?=<div\b[^>]*\bclass="[^"]*\be-linkListItem\b[^"]*")', html_text)[1:]


def parse_namenslisten_page(html_text: str) -> list[dict[str, str | None]]:
    """Each row on the Namenslisten page names one vote and links its XLSX
    export next to its PDF; there is no id shared with the roll-call vote
    pages, so every row is identified only by its "DD.MM.YYYY: <title>" text.
    """
    entries: list[dict[str, str | None]] = []
    for block in namenslisten_blocks(html_text):
        row_match = _NAMENSLISTEN_ROW_RE.search(block)
        xlsx_match = _NAMENSLISTEN_XLSX_RE.search(block)
        if not row_match:
            continue
        date = iso_date(row_match.group(1))
        if not date:
            continue
        # A row without a publishable file is kept with xlsx_url None: it still
        # counts when deciding whether a (date, title) key is ambiguous.
        xlsx_url = None
        if xlsx_match:
            xlsx_href = unescape(xlsx_match.group(1))
            candidate = xlsx_href if xlsx_href.startswith("http") else f"{BT_BASE_URL}{xlsx_href}"
            xlsx_url = candidate if _is_publishable_xlsx_url(candidate) else None
        entries.append({"date": date, "title": strip_tags(row_match.group(2)), "xlsx_url": xlsx_url})
    return entries


# The Namenslisten list is the same page for every vote, so one build process
# fetches it once. A failed fetch is not memoized: the next vote retries, but
# after an outage (network or server) only once the cooldown has passed, or each
# vote would wait out the same timeouts.
_namenslisten_entries: list[dict[str, str | None]] | None = None
_namenslisten_outage_at: float | None = None


def namenslisten_entries() -> list[dict[str, str | None]]:
    global _namenslisten_entries, _namenslisten_outage_at
    if _namenslisten_entries is None:
        if _namenslisten_outage_at is not None and time.monotonic() - _namenslisten_outage_at < ROLL_CALL_OUTAGE_COOLDOWN_SECONDS:
            return []
        _namenslisten_outage_at = None
        try:
            html_text = fetch_html(namenslisten_list_url())
        except DipError as exc:
            if getattr(exc, "transient", False):
                _namenslisten_outage_at = time.monotonic()
            return []
        entries = parse_namenslisten_page(html_text)
        raw_rows = len(namenslisten_blocks(html_text))
        if not entries:
            # A placeholder page or drifted markup: warn, and let the next vote
            # retry rather than caching "no links" for the whole build.
            print("warning: Namenslisten page parsed to 0 rows; no XLSX links this time", file=sys.stderr)
            return []
        if raw_rows >= NAMENSLISTEN_PAGE_LIMIT:
            print(
                f"warning: Namenslisten page returned {raw_rows} rows (the request limit); "
                "votes older than the last row get no XLSX link",
                file=sys.stderr,
            )
        _namenslisten_entries = entries
    return _namenslisten_entries


def title_match_key(value: str | None) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "", value or "").lower()


def roll_call_xlsx_matches(
    date: str | None, title: str | None, namenslisten: list[dict[str, str | None]]
) -> set[str | None]:
    """The XLSX exports listed under a vote's date and title. The two bundestag.de
    pages hyphenate one title slightly differently, so only letters and digits
    are compared. More than one means nobody can say which is the vote's."""
    target_title = title_match_key(title)
    if not date or not target_title:
        return set()
    # A fileless row (xlsx_url None) is a member too: a filed row sharing its
    # key may belong to that other vote, so {url, None} is ambiguous, not unique.
    return {
        entry["xlsx_url"]
        for entry in namenslisten
        if entry["date"] == date and title_match_key(entry["title"]) == target_title
    }


def configured_roll_call_list_id(value: str | None = None) -> str:
    return value or os.environ.get(ROLL_CALL_LIST_ID_ENV) or DEFAULT_ROLL_CALL_LIST_ID


def roll_call_list_path(list_id: str | None = None) -> str:
    return f"{ROLL_CALL_LIST_PATH_PREFIX}/{urllib.parse.quote(configured_roll_call_list_id(list_id))}"


def roll_call_list_url(list_id: str | None, offset: int, limit: int) -> str:
    params = urllib.parse.urlencode({"offset": offset, "limit": limit})
    return f"{BT_BASE_URL}{roll_call_list_path(list_id)}?{params}"


def roll_call_vote_url(vote_id: str) -> str:
    return f"{BT_BASE_URL}/parlament/plenum/abstimmung/abstimmung?id={urllib.parse.quote(vote_id)}"


#: A number the list prints with its Wahlperiode twice: vote 746 has "Drucksache 19/19/30398" (docs/source-errors.md, E24).
_WAHLPERIODE_TWICE_RE = re.compile(r"\b([1-9][0-9])/(?=\1/[0-9])")
#: A number the list prints with its slash doubled: vote 611 has "19//9956" (E24).
_SLASH_TWICE_RE = re.compile(r"(?<=\b[1-9][0-9]/)/(?=[0-9])")
#: Numbers the list misprints, checked against the Protokoll and DIP: (vote id, as printed) -> the Drucksache meant (E24).
LISTED_MISPRINTS = {
    ("532", "19/1077"): "19/1700",
}


def _listed_numbers(text: str, vote_id: str) -> set[str]:
    """The Drucksache numbers the text of a vote on the list page means: "19/19/30398" is 19/30398, not 19/19,
    "19//9956" is 19/9956, and a listed misprint (``LISTED_MISPRINTS``) is the number meant."""
    text = _WAHLPERIODE_TWICE_RE.sub("", _SLASH_TWICE_RE.sub("", text))
    return {LISTED_MISPRINTS.get((vote_id, number), number)
            for number in derive.VOTE_DOCUMENT_NUMBER_RE.findall(text)}


def _misread_votes(report: dict[str, Any]) -> Iterator[tuple[dict[str, Any], list[str]]]:
    """(vote, the numbers it should have) for every copy of a vote that ``report``
    holds with "19/19/30398" read as 19/19, without the number printed "19//9956", or with
    a number of ``LISTED_MISPRINTS``.
    Only the numbers in its topic, title and description are judged; any other it was
    given stays."""
    records = report.get("api_records") or {}
    for vote in [
        *(vote for item in report.get("agenda_items") or [] for vote in derive.item_votes(item)),
        *(report.get("sitting_votes") or []),
        *(vote for key in ("roll_call_vote_candidates", "matched_roll_call_votes", "sitting_votes")
          for vote in records.get(key) or []),
    ]:
        text = " ".join(str(vote.get(key) or "") for key in ("topic", "title", "description"))
        printed = set(derive.VOTE_DOCUMENT_NUMBER_RE.findall(text))
        meant = _listed_numbers(text, str(vote.get("id")))
        if meant == printed:
            continue
        held = vote.get("document_numbers") or []
        numbers = sorted(set(held) - (printed - meant) | meant)
        if numbers != held:
            yield vote, numbers


def holds_misread_numbers(report: dict[str, Any]) -> bool:
    """Whether ``correct_listed_numbers`` would change ``report``."""
    return any(True for _ in _misread_votes(report))


def correct_listed_numbers(report: dict[str, Any]) -> None:
    """Give every vote of a cached report the numbers its text means (``_misread_votes``)."""
    for vote, numbers in _misread_votes(report):
        vote["document_numbers"] = numbers


def parse_roll_call_list_page(html_text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    blocks = re.split(r'(?=<div class="col-xs-12 bt-slide">)', html_text)
    for block in blocks:
        vote_id_match = re.search(r"canvas-na-(\d+)", block)
        date_match = re.search(r'<span class="bt-date">([^<]+)</span>', block)
        if not vote_id_match or not date_match:
            continue

        topic_match = re.search(r'<span class="bt-dachzeile">\s*(.*?)\s*</span>', block, re.S)
        heading_matches = re.findall(r"<h3>\s*(.*?)\s*</h3>", block, re.S)
        description_match = re.search(r'<div class="bt-teaser-haupttext">\s*<p>\s*(.*?)\s*</p>', block, re.S)
        counts_match = re.search(r'data-chart-values="([^"]+)"', block)

        topic = strip_tags(topic_match.group(1)) if topic_match else ""
        heading = strip_tags(heading_matches[-1]) if heading_matches else ""
        if topic and heading.startswith(topic):
            heading = clean_text(heading[len(topic) :])
        vote_id = vote_id_match.group(1)
        document_numbers = sorted(_listed_numbers(strip_tags(block), vote_id))
        entries.append(
            {
                "id": vote_id,
                "date": iso_date(date_match.group(1)),
                "topic": topic,
                "title": heading,
                "description": strip_tags(description_match.group(1)) if description_match else "",
                "document_numbers": document_numbers,
                "detail_url": roll_call_vote_url(vote_id),
                "total": vote_counts_from_csv(counts_match.group(1), missing=None) if counts_match else {},
            }
        )
    return entries


def fetch_roll_call_vote_candidates(
    protocol_date: str | None,
    scan_pages: int,
    roll_call_list_id: str | None = None,
    *,
    include_diagnostics: bool = False,
    page_cache: dict[str, str] | None = None,
) -> list[dict[str, Any]] | RollCallCandidateFetch:
    """Scan the roll-call list, newest first, for votes dated ``protocol_date``.

    ``page_cache`` maps a list URL to its HTML so the sittings of one build
    share the pages instead of each re-reading them from the top.
    """
    target_date = iso_date(protocol_date)
    if not target_date or scan_pages <= 0:
        result = RollCallCandidateFetch([], False, 0, False)
        return result if include_diagnostics else result.candidates

    candidates: list[dict[str, Any]] = []
    list_html_seen = False
    parsed_entry_count = 0
    page_size = 10
    scan_end = "budget_exhausted"
    pages_fetched = 0
    pages_from_cache = 0
    newest_entry_date: str | None = None
    for page_index in range(scan_pages):
        url = roll_call_list_url(roll_call_list_id, page_index * page_size, page_size)
        if page_cache is not None and url in page_cache:
            html_text = page_cache[url]
            pages_from_cache += 1
        else:
            if page_cache is not None and ROLL_CALL_OUTAGE_KEY in page_cache:
                # A list page already failed after its retries in this build:
                # further uncached pages would spend the same minutes on the
                # same outage, until the cooldown ends. Cached pages are served.
                failed_at, _, message = page_cache[ROLL_CALL_OUTAGE_KEY].partition("|")
                if time.monotonic() - float(failed_at) < ROLL_CALL_OUTAGE_COOLDOWN_SECONDS:
                    raise DipError(f"roll-call list unavailable earlier in this build: {message}")
                del page_cache[ROLL_CALL_OUTAGE_KEY]
            try:
                html_text = fetch_html(url)
            except DipError as exc:
                # Only a network or server failure says the site is down; a 404
                # or 403 on one page says nothing about the next sitting's pages.
                if page_cache is not None and getattr(exc, "transient", False):
                    page_cache[ROLL_CALL_OUTAGE_KEY] = f"{time.monotonic()}|{exc}"
                raise
            pages_fetched += 1
            # An empty page is not remembered: it may be a maintenance page,
            # and every later sitting of the build would stop at it.
            if page_cache is not None and parse_roll_call_list_page(html_text):
                page_cache[url] = html_text
        if html_text.strip():
            list_html_seen = True
        page_entries = parse_roll_call_list_page(html_text)
        if page_index == 0:
            first_dates = [entry.get("date") for entry in page_entries if entry.get("date")]
            newest_entry_date = max(first_dates) if first_dates else None
        parsed_entry_count += len(page_entries)
        if not page_entries:
            scan_end = "no_entries"
            break
        # The list shifts by an entry when a vote is added between two requests: the last one of a page returns on the next.
        seen = {entry["id"] for entry in candidates}
        candidates.extend(entry for entry in page_entries if entry.get("date") == target_date and entry["id"] not in seen)
        dated = [entry.get("date") for entry in page_entries if entry.get("date")]
        if dated and min(dated) < target_date:
            scan_end = "date_passed"
            break
    result = RollCallCandidateFetch(
        candidates=candidates,
        list_html_seen=list_html_seen,
        parsed_entry_count=parsed_entry_count,
        # A blank page is as unverifiable as one whose markup changed: it must
        # not read as "the list ends here, so this sitting had no more votes".
        selector_warning=scan_end == "no_entries",
        scan_end=scan_end,
        pages_fetched=pages_fetched,
        pages_from_cache=pages_from_cache,
        newest_entry_date=newest_entry_date,
    )
    return result if include_diagnostics else result.candidates


def parse_fraction_votes(detail_html: str) -> list[dict[str, Any]]:
    fractions: list[dict[str, Any]] = []
    pattern = re.compile(
        r'data-value="([^"]+)".*?<h4 class="bt-chart-fraktion">(.*?)<br\s*/?>.*?data-chart-values="([^"]+)"',
        re.S,
    )
    for match in pattern.finditer(detail_html):
        counts = vote_counts_from_csv(match.group(3))
        name = normalize_faction(strip_tags(match.group(2)) or match.group(1))
        fractions.append(
            {
                "name": name,
                "counts": counts,
                "total": vote_total(counts),
            }
        )
    return unique_by(fractions, ("name",))


def parse_member_votes(member_html: str) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    blocks = re.split(r'(?=<div class="col-xs-4 col-sm-3 col-md-2 bt-slide">)', member_html)
    for block in blocks:
        name_match = re.search(r"<h3>(.*?)</h3>", block, re.S)
        faction_match = re.search(r'<p class="bt-person-fraktion">\s*(.*?)\s*</p>', block, re.S)
        vote_match = re.search(r'bt-person-abstimmung bt-abstimmung-([a-z]+)"[^>]*>\s*(.*?)\s*</p>', block, re.S)
        if not name_match or not faction_match or not vote_match:
            continue
        profile_match = re.search(r'<a href="([^"]+)"', block)
        profile_url = None
        if profile_match:
            href = unescape(profile_match.group(1))
            # An MP without a biography links back to the Abstimmung: no profile.
            profile_url = derive.person_profile_url(href if href.startswith("http") else f"{BT_BASE_URL}{href}")
        vote_key = {
            "ja": "yes",
            "nein": "no",
            "enthalten": "abstain",
            "na": "absent",
        }.get(vote_match.group(1), vote_match.group(1))
        members.append(
            {
                "name": strip_tags(name_match.group(1)),
                "faction": normalize_faction(strip_tags(faction_match.group(1))),
                "vote": vote_key,
                "profile_url": profile_url,
            }
        )
    return members


class _VoteDebateParser(HTMLParser):
    """Only associations and links inside the vote's own Debatte panel."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, bool]] = []
        self.video_ids: set[str] = set()
        self.associations: set[tuple[str, str]] = set()
        self.links: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        element_id = attributes.get("id") or ""
        tab = re.fullmatch(r"tab_debatte_([0-9]+)", element_id)
        if (tag == "a" and tab and attributes.get("role") == "tab"
                and attributes.get("href") == "#debatte" and attributes.get("aria-controls") == "debatte"):
            self.video_ids.add(tab[1])
        inside = bool(self.stack and self.stack[-1][1]) or (
            element_id == "debatte" and attributes.get("role") == "tabpanel"
        )
        if inside:
            association = re.fullmatch(r"showItContainer_([0-9]+)_([0-9]+)", element_id)
            if association:
                self.associations.add((association[1], association[2]))
            if tag == "a" and attributes.get("href"):
                self.links.add(attributes["href"])
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append((tag, inside))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)


def parse_vote_debate_url(html_text: str, detail_url: str) -> str | None:
    parser = _VoteDebateParser()
    parser.feed(html_text)
    article_ids = {article for article, _ in parser.associations}
    if len(article_ids) != 1 or not parser.associations or any(
        video not in parser.video_ids for _, video in parser.associations
    ):
        return None
    article_id = next(iter(article_ids))
    explicit = set()
    for href in parser.links:
        try:
            url = publication.vote_debate_url(urllib.parse.urljoin(detail_url, href), article_id)
        except ValueError:
            continue
        if url:
            explicit.add(url)
    if len(explicit) == 1:
        return next(iter(explicit))
    # The ID route redirects to the canonical article (verified on 906 and 1005).
    return publication.vote_debate_url(f"{BT_BASE_URL}/dokumente/textarchiv/{article_id}", article_id)


def fetch_roll_call_vote_detail(vote: dict[str, Any]) -> dict[str, Any]:
    vote_id = str(vote["id"])
    detail_html = fetch_html(roll_call_vote_url(vote_id))
    member_html = fetch_html(f"{BT_BASE_URL}/apps/na/namensliste.form?id={urllib.parse.quote(vote_id)}&ajax=true")
    enriched_vote = dict(vote)
    enriched_vote["debate_url"] = parse_vote_debate_url(detail_html, roll_call_vote_url(vote_id))
    heading = re.search(r"<h1\b[^>]*>(.*?)</h1>", detail_html, re.S | re.I)
    if heading:
        enriched_vote["vote_heading"] = strip_tags(heading.group(1))
    enriched_vote["fractions"] = parse_fraction_votes(detail_html)
    enriched_vote["members"] = parse_member_votes(member_html)

    total = vote.get("total") or {}
    yes_count = int(total.get("yes") or 0)
    no_count = int(total.get("no") or 0)
    official, scope = official_vote_result(detail_html, yes_count, no_count, vote.get("document_numbers"))
    enriched_vote["official_result"] = official
    enriched_vote["result_scope"] = scope
    result_raw, result_source = vote_result(
        official=official, yes_count=yes_count, no_count=no_count,
        special_majority=special_majority_procedure(vote.get("title")) is not None,
    )
    enriched_vote["result_raw"] = result_raw
    enriched_vote["result_source"] = result_source
    interpret_vote(enriched_vote)

    # The XLSX link is optional provenance from a second page: a failed fetch
    # leaves it unknown rather than discarding the fractions/members/result
    # already fetched for this vote.
    xlsx_matches = roll_call_xlsx_matches(vote.get("date"), vote.get("title"), namenslisten_entries())
    enriched_vote["xlsx_url"] = next(iter(xlsx_matches)) if len(xlsx_matches) == 1 else None
    # A successful fetch that found two files for this vote is a refusal, not
    # missing data: carry_forward_vote_provenance must not restore an old link.
    enriched_vote["xlsx_ambiguous"] = len(xlsx_matches) > 1
    return enriched_vote


def fetch_sitting_votes(
    protocol: dict[str, Any],
    scan_pages: int,
    roll_call_list_id: str | None = None,
    *,
    page_cache: dict[str, str] | None = None,
    progress: Callable[[str], None] | None = None,
) -> SittingVotes:
    """Every namentliche Abstimmung the list on bundestag.de has for the date of
    ``protocol``, with its details: the one place that asks bundestag.de for a
    sitting's votes. A failed request is recorded, not raised: it is a gap in the
    votes, not a reason to lose the sitting. Each vote is fetched independently,
    so one unavailable page does not cost the votes after it."""
    if scan_pages <= 0:
        return SittingVotes()
    sitting = protocol.get("dokumentnummer") or protocol["id"]
    try:
        scan = fetch_roll_call_vote_candidates(
            protocol.get("datum"), scan_pages, roll_call_list_id, include_diagnostics=True, page_cache=page_cache)
    except DipError as exc:
        print(f"warning: roll-call list unavailable for {sitting}: {exc}", file=sys.stderr)
        return SittingVotes(scan_pages, RollCallCandidateFetch([], False, 0, False, scan_end="failed"), list_error=exc)
    assert isinstance(scan, RollCallCandidateFetch)
    if progress:
        progress(f"Found {len(scan.candidates)} roll-call vote candidate(s).")
        progress(
            f"Roll-call scan ended by {scan.scan_end}: "
            f"{scan.pages_fetched} list page(s) fetched, "
            f"{scan.pages_from_cache} reused from this build."
        )
    details: dict[str, dict[str, Any]] = {}
    detail_errors: list[tuple[str, DipError]] = []
    for candidate in {derive.vote_identity(candidate): candidate for candidate in scan.candidates}.values():
        vote_id = str(candidate["id"])
        try:
            details[vote_id] = fetch_roll_call_vote_detail(candidate)
        except DipError as exc:
            detail_errors.append((vote_id, exc))
            print(f"warning: roll-call vote {vote_id} details unavailable for {sitting}: {exc}", file=sys.stderr)
    if progress:
        # Every fetched vote costs two requests (detail page, member list); the
        # Namenslisten page is one more per build, shared by all sittings.
        progress(f"Roll-call details: {len(details)} vote(s) fetched ({2 * len(details)} requests).")
    return SittingVotes(scan_pages, scan, details, tuple(detail_errors))


def _days_since(day: str) -> int | None:
    """Whole days from an ISO date to today (UTC); None for a date that does not exist."""
    try:
        return (datetime.now(timezone.utc).date() - date.fromisoformat(day)).days
    except ValueError:
        return None


def vote_acquisition(
    votes: SittingVotes, sitting_date: str | None, *, protocol_names_one: bool = True, dip_records_one: bool = False,
) -> publication.DomainFacts:
    """How complete the votes of a sitting are, from how their fetch went.

    Complete needs full evidence: the scan passed the sitting's date and no
    request failed. When the list shows no vote on that date, two other sources
    judge that: ``protocol_names_one`` (``names_roll_call_vote``; False proves
    there was none, so a first edition counts as True) and ``dip_records_one`` (``dip_records_roll_call_vote``; True
    says the list lacks it). A vote on no TOP is no gap:
    ``sitting_votes`` keeps it."""
    records = len(votes.details)
    if votes.scan_pages <= 0:
        return publication.DomainFacts(
            domain="votes",
            acquisition_state=publication.AcquisitionState.NOT_REQUESTED,
            source="bundestag-roll-call",
            records=0,
        )
    scan = votes.scan
    attempted_at = utc_now()
    failure_reasons: list[str] = []
    if scan.selector_warning:
        failure_reasons.append("source_changed")
    if votes.list_error is not None or votes.detail_errors:
        failure_reasons.append("source_unavailable")
    if scan.scan_end == "budget_exhausted":
        failure_reasons.append("scan_budget_exhausted")
    if not scan.candidates and votes.list_error is None and scan.scan_end == "date_passed":
        # A recent sitting on a list whose newest entry is older than the
        # sitting: the list may simply not have caught up.
        target_day = iso_date(sitting_date)
        age = _days_since(target_day) if target_day else None
        may_lag = (bool(scan.newest_entry_date and target_day and scan.newest_entry_date < target_day)
                   and age is not None and 0 <= age <= ROLL_CALL_LIST_LAG_DAYS)
        if dip_records_one or (may_lag and protocol_names_one):
            failure_reasons.append("source_stale")
    if failure_reasons:
        return publication.DomainFacts(
            domain="votes",
            acquisition_state=(
                publication.AcquisitionState.PARTIAL
                if records or failure_reasons == ["source_stale"]
                else publication.AcquisitionState.FAILED
            ),
            source="bundestag-roll-call",
            records=records,
            rejected=1 if scan.selector_warning else 0,
            failure_reasons=tuple(failure_reasons),
            acquired_at=attempted_at if records else None,
            attempted_at=attempted_at,
            attempted=True,
        )
    # A verified zero-vote sitting is stamped too: acquired_at says the list
    # was read past the date, not that a vote exists.
    return publication.DomainFacts(
        domain="votes",
        acquisition_state=publication.AcquisitionState.COMPLETE,
        source="bundestag-roll-call",
        records=records,
        acquired_at=attempted_at,
        attempted_at=attempted_at,
        attempted=True,
    )


def dip_records_roll_call_vote(positions: list[dict[str, Any]]) -> bool:
    """Whether DIP records a namentliche Abstimmung among the sitting's Beschlussfassungen.
    On 2026-12-30 it did for each of the 314 sittings with votes and for no other."""
    recorded = (position.get("beschlussfassung") for position in positions)
    return any(isinstance(decision, dict) and decision.get("abstimmungsart") == "Namentliche Abstimmung"
               for decisions in recorded if isinstance(decisions, list) for decision in decisions)


def configured_summary_provider(args: argparse.Namespace) -> str:
    provider = getattr(args, "summary_provider", "auto")
    if provider in {"anthropic", "gemini"}:
        return provider

    if anthropic_summary_api_key(args):
        return "anthropic"
    if gemini_summary_api_key(args):
        return "gemini"
    return "anthropic"


def anthropic_summary_api_key(args: argparse.Namespace) -> str | None:
    return getattr(args, "anthropic_api_key", None) or os.environ.get("ANTHROPIC_API_KEY")


def gemini_summary_api_key(args: argparse.Namespace) -> str | None:
    return (
        getattr(args, "gemini_api_key", None)
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
    )


def summary_api_key(args: argparse.Namespace, provider: str) -> str | None:
    if provider == "gemini":
        return gemini_summary_api_key(args)
    return anthropic_summary_api_key(args)


def summary_model_chain(args: argparse.Namespace, provider: str) -> list[str]:
    env_var = "GEMINI_SUMMARY_MODELS" if provider == "gemini" else "ANTHROPIC_SUMMARY_MODELS"
    configured = getattr(args, "summary_model", None) or os.environ.get(env_var)
    if configured:
        models = [model.strip() for model in str(configured).split(",")]
        return [model for model in models if model]
    if provider == "gemini":
        return list(DEFAULT_GEMINI_SUMMARY_MODELS)
    return list(DEFAULT_ANTHROPIC_SUMMARY_MODELS)


def summary_source_chunks(top: dict[str, Any]) -> list[dict[str, Any]]:
    speeches = sorted(top.get("speeches") or [], key=lambda speech: int(speech.get("char_count") or 0), reverse=True)
    chunks: list[dict[str, Any]] = []
    for speech in speeches:
        text = speech.get("text") or " ".join(speech.get("paragraphs") or [])
        text = derive.clamp_text(text, SUMMARY_CHUNK_CHARS)
        if not text:
            continue
        speaker = speech.get("speaker") or {}
        sequence = len(chunks) + 1
        chunks.append(
            {
                "id": f"S{sequence}",
                "rede_id": speech.get("rede_id"),
                "source_page": speech.get("source_page"),
                "speaker": {
                    "display_name": speaker.get("display_name"),
                    "fraktion": speaker.get("fraktion"),
                    "role": speaker.get("role"),
                    "role_short": speaker.get("role_short"),
                },
                "text": text,
            }
        )
        if len(chunks) >= SUMMARY_CHUNK_MAX:
            break
    return chunks


def summary_source_fingerprint(top: dict[str, Any]) -> str:
    """Bind a cached summary to the exact ordered source passed to the model."""
    canonical = {
        "top_id": clean_text(str(top.get("top_id") or "")),
        "heading": clean_text(str(top.get("heading") or "")),
        "chunks": [
            {
                "id": chunk.get("id"),
                "rede_id": chunk.get("rede_id"),
                "source_page": chunk.get("source_page"),
                "speaker": chunk.get("speaker"),
                "text": clean_text(chunk.get("text") or ""),
            }
            for chunk in summary_source_chunks(top)
        ],
    }
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def validate_usable_summary(
    summary: Any,
    top: dict[str, Any],
    *,
    pdf_url: str | None = None,
    pdf_page_count: int | None = None,
) -> tuple[bool, str | None]:
    if not isinstance(summary, dict) or not clean_text(summary.get("text") or ""):
        return False, "invalid_citations"
    if summary.get("summary_schema_version") != SUMMARY_SCHEMA_VERSION:
        return False, "source_changed"
    if summary.get("prompt_version") != SUMMARY_PROMPT_VERSION:
        return False, "source_changed"
    if summary.get("source_fingerprint") != summary_source_fingerprint(top):
        return False, "source_changed"
    chunks = summary.get("source_chunks")
    if not isinstance(chunks, list) or not SUMMARY_CHUNK_MIN <= len(chunks) <= SUMMARY_CHUNK_MAX:
        return False, "invalid_citations"
    speech_ids = {
        str(speech.get("rede_id"))
        for speech in (top.get("speeches") or top.get("xml_speakers") or [])
        if speech.get("rede_id")
    }
    seen_ids: set[str] = set()
    seen_targets: set[str] = set()
    for chunk in chunks:
        chunk_id = clean_text(str(chunk.get("id") or ""))
        text = clean_text(chunk.get("text") or "")
        if not chunk_id or not text or chunk_id in seen_ids:
            return False, "duplicate_citation" if chunk_id in seen_ids else "invalid_citations"
        seen_ids.add(chunk_id)
        rede_id = str(chunk.get("rede_id") or "").strip()
        page = chunk.get("source_page")
        page_number = page.get("page") if isinstance(page, dict) else page
        target = None
        if rede_id and rede_id in speech_ids:
            target = f"speech:{rede_id}"
        elif page_number is not None and str(page_number).isdigit() and int(page_number) > 0 and pdf_url:
            if pdf_page_count is not None and int(page_number) > pdf_page_count:
                return False, "page_out_of_bounds"
            target = f"page:{int(page_number)}"
        if target is None:
            return False, "missing_target"
        if target in seen_targets:
            return False, "duplicate_citation"
        seen_targets.add(target)
    return True, None


def anthropic_text_from_response(response: dict[str, Any]) -> str:
    parts = []
    for block in response.get("content") or []:
        if block.get("type") == "text" and block.get("text"):
            parts.append(str(block["text"]))
    return "\n".join(parts).strip()


def gemini_text_from_response(response: dict[str, Any]) -> str:
    parts = []
    for candidate in response.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            if part.get("text"):
                parts.append(str(part["text"]))
    return "\n".join(parts).strip()


def gemini_model_path(model: str) -> str:
    model_path = model if model.startswith("models/") else f"models/{model}"
    return urllib.parse.quote(model_path, safe="/")


def parse_summary_response(raw_text: str, allowed_chunk_ids: set[str]) -> dict[str, Any]:
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", raw_text, re.S)
        if not match:
            raise SummaryError("Summary response was not JSON.") from exc
        data = json.loads(match.group(0))

    sentences = data.get("sentences")
    if isinstance(sentences, str):
        text = clean_text(sentences)
    elif isinstance(sentences, list):
        text = clean_text(" ".join(str(sentence) for sentence in sentences[:3]))
    else:
        text = clean_text(data.get("summary") or "")

    source_ids = [str(chunk_id).strip() for chunk_id in data.get("source_chunk_ids") or []]
    source_ids = [chunk_id for chunk_id in source_ids if chunk_id in allowed_chunk_ids]
    if not text:
        raise SummaryError("Summary response did not include summary text.")
    if len(source_ids) < min(SUMMARY_CHUNK_MIN, len(allowed_chunk_ids)):
        raise SummaryError("Summary response did not cite enough supplied chunks.")
    return {
        "text": text,
        "source_chunk_ids": source_ids[:SUMMARY_CHUNK_MAX],
    }


def request_anthropic_summary(prompt: str, api_key: str, model: str, timeout: float = 60) -> str:
    headers = {
        "Accept": "application/json",
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
    }
    payload = {
        "model": model,
        "max_tokens": ANTHROPIC_SUMMARY_MAX_OUTPUT_TOKENS,
        "system": "Du fasst parlamentarische Primärquellen knapp, neutral und zitattreu zusammen.",
        "messages": [{"role": "user", "content": prompt}],
    }
    return anthropic_text_from_response(post_json(ANTHROPIC_MESSAGES_URL, payload, headers, "Anthropic API", timeout))


def request_gemini_summary(prompt: str, api_key: str, model: str, timeout: float = 60) -> str:
    headers = {
        "Accept": "application/json",
        "x-goog-api-key": api_key,
    }
    payload = {
        "systemInstruction": {
            "parts": [{"text": "Du fasst parlamentarische Primärquellen knapp, neutral und zitattreu zusammen."}]
        },
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "maxOutputTokens": GEMINI_SUMMARY_MAX_OUTPUT_TOKENS,
            "responseMimeType": "application/json",
        },
    }
    url = GEMINI_GENERATE_URL_TEMPLATE.format(model=gemini_model_path(model))
    return gemini_text_from_response(post_json(url, payload, headers, "Gemini API", timeout))


def request_summary_text(provider: str, prompt: str, api_key: str, model: str, timeout: float = 60) -> str:
    if provider == "gemini":
        return request_gemini_summary(prompt, api_key, model, timeout)
    return request_anthropic_summary(prompt, api_key, model, timeout)


def generate_top_summary(
    top: dict[str, Any],
    provider: str,
    api_key: str,
    models: list[str],
    *,
    budget: dict[str, int] | None = None,
    timeout: float = 60,
) -> dict[str, Any] | None:
    chunks = summary_source_chunks(top)
    if len(chunks) < SUMMARY_CHUNK_MIN:
        return None

    chunk_lines = "\n\n".join(
        "[{id}] {speaker} ({party_or_role}), Seite {page}: {text}".format(
            id=chunk["id"],
            speaker=clean_text((chunk.get("speaker") or {}).get("display_name") or "Unbekannt"),
            party_or_role=clean_text(
                (chunk.get("speaker") or {}).get("fraktion")
                or (chunk.get("speaker") or {}).get("role_short")
                or (chunk.get("speaker") or {}).get("role")
                or "unbekannt"
            ),
            page=(chunk.get("source_page") or {}).get("page") or "?",
            text=chunk["text"],
        )
        for chunk in chunks
    )
    prompt = f"""
Erstelle eine neutrale, schlichte Zusammenfassung auf Deutsch für einen Bundestags-Tagesordnungspunkt.

Regeln:
- Schreibe 2 bis 3 Sätze.
- Beschreibe nur, was in den gelieferten Quellen erkennbar debattiert wurde.
- Keine Bewertung, keine Mutmaßungen, keine zusätzlichen Fakten.
- Zitiere 3 bis 5 der gelieferten Quellen über ihre IDs.
- Gib ausschließlich JSON im Format {{"sentences":["...","..."],"source_chunk_ids":["S1","S2","S3"]}} zurück.

TOP: {clean_text(top.get("top_id") or "")}
Titel: {clean_text(top.get("heading") or "")}

Quellen:
{chunk_lines}
""".strip()

    last_error: SummaryError | None = None
    allowed_ids = {chunk["id"] for chunk in chunks}
    for model in models:
        try:
            if budget is not None:
                if budget["used"] >= budget["limit"]:
                    raise SummaryError("summary_budget_exhausted")
                budget["used"] += 1
            summary = parse_summary_response(request_summary_text(provider, prompt, api_key, model, timeout), allowed_ids)
            chunks_by_id = {chunk["id"]: chunk for chunk in chunks}
            result = {
                "provider": provider,
                "model": model,
                "summary_schema_version": SUMMARY_SCHEMA_VERSION,
                "prompt_version": SUMMARY_PROMPT_VERSION,
                "source_fingerprint": summary_source_fingerprint(top),
                "text": summary["text"],
                "source_chunk_ids": summary["source_chunk_ids"],
                "source_chunks": [chunks_by_id[chunk_id] for chunk_id in summary["source_chunk_ids"]],
            }
            valid, reason = validate_usable_summary(result, top)
            if not valid:
                raise SummaryError(reason or "invalid_citations")
            return result
        except SummaryError as exc:
            last_error = exc
            continue
    if last_error:
        raise last_error
    return None


def enrich_with_llm_summaries(report: dict[str, Any], args: argparse.Namespace) -> None:
    mode = getattr(args, "summary_mode", "auto")
    eligible = sum(
        1
        for item in report.get("agenda_items") or []
        if len(
            summary_source_chunks(
                {
                    "top_id": item.get("top_id"),
                    "heading": item.get("heading"),
                    "speeches": item.get("xml_speakers") or [],
                }
            )
        )
        >= SUMMARY_CHUNK_MIN
    )
    if mode == "off":
        report["summary_generation"] = {"enabled": False}
        report.setdefault("acquisition", {})["summaries"] = publication.DomainFacts(
            domain="summaries",
            acquisition_state=publication.AcquisitionState.NOT_REQUESTED,
            source="llm-with-bundestag-citations",
            records=0,
            counters={"eligible": eligible, "generated": 0, "omitted": eligible, "failed": 0, "fallbacks": 0},
        ).as_dict()
        return

    provider = configured_summary_provider(args)
    api_key = summary_api_key(args, provider)
    models = summary_model_chain(args, provider)
    if not api_key:
        env_hint = "GEMINI_API_KEY or GOOGLE_API_KEY" if provider == "gemini" else "ANTHROPIC_API_KEY"
        report["summary_generation"] = {
            "enabled": False,
            "provider": provider,
            "reason": "source_unavailable",
            "models": models,
        }
        report.setdefault("acquisition", {})["summaries"] = publication.DomainFacts(
            domain="summaries",
            acquisition_state=publication.AcquisitionState.FAILED,
            source="llm-with-bundestag-citations",
            records=0,
            rejected=eligible,
            failure_reasons=("source_unavailable",),
            counters={"eligible": eligible, "generated": 0, "omitted": 0, "failed": eligible, "fallbacks": 0},
        ).as_dict()
        if mode == "required":
            flag_hint = "--gemini-api-key" if provider == "gemini" else "--anthropic-api-key"
            article = "an" if provider[:1].lower() in "aeiou" else "a"
            raise DipError(f"Provide {article} {provider} API key via {flag_hint} or {env_hint} for summaries.")
        return

    failures: list[dict[str, str]] = []
    budget = {
        "used": 0,
        "limit": max(0, int(getattr(args, "summary_max_calls", 25))),
    }
    if (mode == "required" or getattr(args, "summary_required_preflight", False)) and budget["limit"] < eligible:
        raise DipError(
            "summary_budget_exhausted: required summaries need at least "
            f"{eligible} provider call(s), but --summary-max-calls is {budget['limit']}."
        )
    timeout = max(1.0, float(getattr(args, "summary_timeout", 60)))
    for item in report.get("agenda_items") or []:
        try:
            parsed_top = {
                "top_id": item.get("top_id"),
                "heading": item.get("heading"),
                "speeches": item.get("xml_speakers") or [],
            }
            summary = generate_top_summary(
                parsed_top,
                provider,
                api_key,
                models,
                budget=budget,
                timeout=timeout,
            )
            if summary:
                item["llm_summary"] = summary
        except SummaryError as exc:
            failure_code = summary_failure_code(exc)
            failures.append(
                {
                    "top_id": str(item.get("top_id") or item.get("index") or "unknown"),
                    "reason": failure_code,
                }
            )
            print(
                f"warning: summary generation failed for {item.get('top_id') or item.get('index')}: {exc}",
                file=sys.stderr,
            )
            if mode == "required":
                raise DipError(f"Summary generation failed for {item.get('top_id')}: {exc}") from exc

    generated = sum(1 for item in report.get("agenda_items") or [] if item.get("llm_summary"))
    failed = len(failures)
    omitted = max(0, eligible - generated - failed)
    attempted_at = utc_now() if budget["used"] else None
    failure_reasons = tuple(dict.fromkeys(failure["reason"] for failure in failures))
    if failures:
        acquisition_state = (
            publication.AcquisitionState.PARTIAL if generated else publication.AcquisitionState.FAILED
        )
    else:
        acquisition_state = publication.AcquisitionState.COMPLETE
    report["summary_generation"] = {
        "enabled": True,
        "provider": provider,
        "models": models,
        "generated_top_count": generated,
        "request_count": budget["used"],
        "request_budget": budget["limit"],
        "failures": failures,
    }
    report.setdefault("acquisition", {})["summaries"] = publication.DomainFacts(
        domain="summaries",
        acquisition_state=acquisition_state,
        source="llm-with-bundestag-citations",
        records=generated,
        rejected=failed,
        failure_reasons=failure_reasons,
        acquired_at=attempted_at if generated else None,
        attempted_at=attempted_at,
        attempted=bool(attempted_at),
        counters={
            "eligible": eligible,
            "generated": generated,
            "omitted": omitted,
            "failed": failed,
            "fallbacks": 0,
        },
    ).as_dict()


def xml_top_fields(top: dict[str, Any]) -> dict[str, Any]:
    """Every key of a report's agenda item that comes from the parsed XML alone
    (all but ``index``, which pairs the item with its XML, and the DIP-derived
    ``api`` and ``votes``): heading, page range, Drucksachen, Reden
    (``xml_speakers``) and Beiträge (``xml_contributions``). Used when a report is
    built and when a cached one is re-parsed from its cached XML, so the two
    cannot disagree."""
    return {
        **{mark: top[mark] for mark in TOP_MARKS if top.get(mark)},
        "top_id": top["top_id"],
        "heading": top["heading"],
        "heading_paragraphs": [dict(p) for p in top["heading_paragraphs"]],
        "page_range": top["page_range"],
        "xml_drucksachen": top["drucksachen"],
        # The numbers the chair names in a section without heading and Rede (vote_links step 2).
        "called_drucksachen": list(top["called_drucksachen"]),
        "question_formats": top["question_formats"],
        "xml_turn_diagnostics": [dict(d) for d in top.get("xml_turn_diagnostics", [])],
        "xml_speech_count": len(top["speeches"]),
        "xml_contributions": [dict(c) for c in top["contributions"]],
        # Reden the parser withheld (ADR 0005), outside every count.
        "xml_withheld": [dict(w) for w in top.get("withheld") or []],
        # Erased Beiträge (ADR 0007), with no text.
        "xml_withheld_contributions": [dict(c) for c in top.get("withheld_contributions") or []],
        "xml_speakers": [
            {
                "rede_id": speech["rede_id"],
                "sequence": speech["sequence"],
                "source_page": speech["source_page"],
                "speaker": speech["speaker"],
                "paragraph_count": speech["paragraph_count"],
                "char_count": speech["char_count"],
                "unattributed_char_count": speech["unattributed_char_count"],
                "text": speech["text"],
                "paragraphs": speech["paragraphs"],
                "snippet": speech["snippet"],
            }
            for speech in top["speeches"]
        ],
        "xml_speakers_first": [
            {
                "rede_id": speech["rede_id"],
                "source_page": speech["source_page"],
                "speaker": speech["speaker"],
                "char_count": speech["char_count"],
                "snippet": speech["snippet"],
            }
            for speech in top["speeches"][:5]
        ],
    }


def withheld_rede_count(agenda_items: list[dict[str, Any]]) -> int:
    """The withheld Reden of parsed agenda items: each withheld unit that would be
    a Rede (``WOULD_BE_REDE``), and each nested turn its entry reads as a whole
    Rede of another speaker (``turn_readings``)."""
    units = [unit for top in agenda_items for unit in top.get("withheld") or []]
    return (sum(unit["would_be"] in WOULD_BE_REDE for unit in units)
            + sum(turn.get("would_be") in WOULD_BE_REDE for unit in units for turn in unit.get("nested_turns") or []))


def contribution_summary(agenda_items: list[dict[str, Any]], sitting_contributions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The ``validation_summary`` keys for Reden, Beiträge and printed
    Drucksachen, over parsed agenda items."""
    contributions = [c for top in agenda_items for c in top["contributions"]] + (sitting_contributions or [])
    return {
        "speech_kinds_version": speech_kinds.VERSION,
        # What the vote-link rule reads from this parse (build_site.stale_causes, "votes").
        "vote_inputs_version": vote_links.INPUTS_VERSION,
        "heading_paragraphs_version": HEADING_PARAGRAPHS_VERSION,
        # Whoever reads a parse interprets the report's votes after it (interpret_report_votes).
        "vote_outcome_version": VOTE_OUTCOME_VERSION,
        "xml_drucksache_count": sum(len(top["drucksachen"]) for top in agenda_items),
        "tops_with_xml_drucksachen": sum(1 for top in agenda_items if top["drucksachen"]),
        "xml_speech_count": sum(len(top["speeches"]) for top in agenda_items),
        "xml_contribution_counts": speech_kinds.kind_counts(contributions),
        # Withheld units (ADR 0005): outside every count above, own words only. Every
        # unit makes its sitting incomplete for speeches and names the backfill cause;
        # only those that would be Reden (WOULD_BE_REDE) are withheld Reden.
        "withheld_unit_count": sum(len(top.get("withheld") or []) for top in agenda_items),
        "withheld_rede_count": withheld_rede_count(agenda_items),
        "withheld_word_count": sum(w["word_count"] for top in agenda_items for w in top.get("withheld") or []),
        "fragestunde_questions_without_person": sum(
            1
            for c in contributions
            if c["kind"] == speech_kinds.FRAGESTUNDE_FRAGE
            and c["rede_id"] is None
            and not (c["speaker"] or {}).get("xml_redner_id")
        ),
        # Retained report field for compatibility; D4 rejects unresolved turns
        # before an accepted report can contain an unplaced turn.
        "fragestunde_unplaced_turns": sum(top.get("unplaced_turn_count", 0) for top in agenda_items),
    }


def printed_kind_counts(parsed_xml: dict[str, Any]) -> dict[str, int]:
    """Beiträge per Kind as the XML prints them, which the DIP comparison
    (``speech_kinds.dip_mismatches``) reads: the stored ones, the erased ones
    (ADR 0007) and the withheld Reden that would be a Beitrag (ADR 0005). An
    erased or withheld Kurzintervention is still printed, and DIP lists it. So are
    the Beiträge a withheld unit's entry reads among its turns or names in its own
    text (``turn_readings``)."""
    tops = parsed_xml["agenda_items"]
    units = [c for top in tops for c in top["contributions"]] + list(parsed_xml.get("sitting_contributions") or [])
    units += [c for top in tops for c in top.get("withheld_contributions") or []]
    units += parsed_xml.get("sitting_withheld_contributions") or []
    withheld = [w for top in tops for w in top.get("withheld") or []]
    units += [w for w in withheld if w["would_be"] == "beitrag"]
    units += [turn for w in withheld for turn in [*w.get("nested_turns", []), *w.get("own_turns", [])]
              if turn.get("would_be") == "beitrag"]
    return speech_kinds.kind_counts(units)


KIND_MISMATCH_WARNING = "Die XML zählt "


def kind_mismatch_warnings(mismatches: list[dict[str, Any]]) -> list[str]:
    def label(mismatch: dict[str, Any]) -> str:
        speech_kinds.validate_kind(mismatch["kind"])
        singular, plural = speech_kinds.KIND_LABELS[mismatch["kind"]]
        return singular if mismatch["xml"] == 1 else plural

    return [f"{KIND_MISMATCH_WARNING}{m['xml']} {label(m)}, DIP {m['dip']}." for m in mismatches]


def xml_sitting_mismatch(document_number: str, parsed_xml: dict[str, Any]) -> str | None:
    """Why the parsed XML is not the sitting ``document_number`` (WP/NR), or None.
    One comparison for every path that parses: the online build, --fetch-xml and
    the re-parse. The parse keys the reviewed list by the XML's own number and
    persist by ``dokumentnummer``, so only an equal pair may reach the store."""
    wahlperiode, _, sitzung = document_number.partition("/")
    xml_protocol = parsed_xml.get("xml_protocol") or {}
    found = (str(xml_protocol.get("wahlperiode") or ""), str(xml_protocol.get("sitzung_nr") or ""))
    if not document_number:
        return f"the DIP record has no dokumentnummer to check the XML of {found[0]}/{found[1]} against"
    if found != (wahlperiode, sitzung):
        return f"it is the XML of {found[0]}/{found[1]}, not of {document_number}"
    return None


def xml_root_sitting(root: ET.Element) -> dict[str, Any]:
    """The sitting a Plenarprotokoll root names, shaped like ``parsed_xml`` for
    ``xml_sitting_mismatch``, so a caller can check it before the parse."""
    return {"xml_protocol": {"wahlperiode": root.attrib.get("wahlperiode"),
                             "sitzung_nr": root.attrib.get("sitzung-nr")}}


def check_xml_belongs_to_report(
    report: dict[str, Any], parsed_xml: dict[str, Any], by_index: dict[Any, Any]
) -> None:
    """Raise ValueError unless the parsed XML is the protocol this report was built
    from: same Wahlperiode and Sitzung, at least one agenda item, and an XML item for
    every report item. A re-parse that stamps the marker over anything else would
    hide a report that still holds the old rule."""
    cached_sha = (report.get("protocol") or {}).get("xml_sha256")
    if cached_sha and cached_sha != parsed_xml.get("xml_sha256"):
        raise ValueError("cached report/XML SHA-256 mismatch; reacquire the sitting report")
    number = str((report.get("protocol") or {}).get("dokumentnummer") or "")
    mismatch = xml_sitting_mismatch(number, parsed_xml) if number else None
    if mismatch:
        raise ValueError(mismatch)
    if not parsed_xml["agenda_items"]:
        raise ValueError("it holds no agenda items (not a Plenarprotokoll?)")
    # A cached report may hold its index as text ("3"); the XML numbers items as ints.
    xml_indexes = {source_index(index) for index in by_index}
    missing = [
        str(item.get("index"))
        for item in report.get("agenda_items") or []
        if source_index(item.get("index")) not in xml_indexes
    ]
    if missing:
        raise ValueError(f"it has no agenda item {', '.join(missing)} that the report holds")


def source_label(item: dict[str, Any]) -> str:
    """The ``top-id`` the XML gives an item, also where a ``section`` entry renames it."""
    return clean_text(item.get("source_top_id") or item.get("top_id") or "")


def replay_identity(item: dict[str, Any]) -> str:
    """What pairs an item of a cached report with its parsed TOP: the Rede that opens a section
    ``split_sections`` made, whose label can equal another item's, else the label of the XML."""
    return f"section {item['section_rede_id']}" if item.get("top_source") == "section" else source_label(item)


def heading_words(item: dict[str, Any]) -> str:
    """An item's heading as its letters and digits alone. A cached report holds the heading as the rules
    of its day read it, and a rule for lost spaces or divided compounds changes nothing else in it."""
    return re.sub(r"[\W_]+", "", clean_text(item.get("heading") or ""))


def replay_top_map(report: dict[str, Any], parsed_xml: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Prove one-to-one source association before changing enrichment fields."""
    old = report.get("agenda_items") or []
    # A TOP adopted since this report was built (adopt_reden_outside_tops, split_sections) has no
    # item in it yet: reparse_report_xml adds it. Any other change to the set still refuses.
    adopted = {replay_identity(item) for item in old if item.get("top_source")}
    new = [top for top in parsed_xml["agenda_items"] if not top.get("top_source") or replay_identity(top) in adopted]
    if len(old) != len(new):
        raise ValueError("agenda item set changed; reacquire the sitting report")
    remaining = list(new)
    result = {}
    for old_index, item in enumerate(old):
        top_id = replay_identity(item)
        candidates = [t for t in remaining if replay_identity(t) == top_id]
        if len(candidates) > 1 or not top_id:
            same_heading = [t for t in candidates if heading_words(t) == heading_words(item)]
            if len(same_heading) == 1:
                candidates = same_heading
            else:
                ids = {u.get("rede_id") for key in ("xml_speakers", "xml_contributions") for u in item.get(key) or [] if u.get("rede_id")}
                supported = [t for t in candidates if ids & {u.get("rede_id") for key in ("speeches", "contributions") for u in t[key] if u.get("rede_id")}]
                candidates = supported
                if not candidates:
                    # Repeated procedural TOPs may have no rede IDs (21/2).
                    # Distinguish them by their neighboring source identities;
                    # source index by itself is never sufficient evidence.
                    def neighborhood(items, position):
                        return tuple(replay_identity(items[i]) if 0 <= i < len(items) else None
                                     for i in (position - 1, position + 1))
                    context = neighborhood(old, old_index)
                    candidates = [t for t in same_heading if neighborhood(new, new.index(t)) == context]
        if len(candidates) != 1:
            raise ValueError(f"ambiguous or missing source TOP {top_id!r} ({item.get('heading')!r}); reacquire the sitting report")
        target = candidates[0]
        result[item["index"]] = target
        remaining.remove(target)
    if remaining:
        raise ValueError("unmatched source TOPs; reacquire the sitting report")
    return result


def position_vorgang_ids(positions: list[dict[str, Any]]) -> set[str]:
    """The Vorgänge DIP positions belong to and those beraten with them."""
    return ({str(position["vorgang_id"]) for position in positions if position.get("vorgang_id")}
            | {str(linked["id"]) for position in positions for linked in position.get("mitberaten") or [] if linked.get("id")})


def as_budget_debate(position: dict[str, Any]) -> dict[str, Any]:
    """An item's position marked as one ``budget_debate_positions`` gives it: ``vote_links`` does not read the papers of
    such a position as a sign that a vote was taken on the item."""
    return {**position, "budget_debate": True}


def no_api_fields() -> dict[str, Any]:
    """The ``api`` of an agenda item that matched nothing in DIP."""
    return {"positions": [], "activities_count": 0, "activities": [], "activities_first": [],
            "linked_drucksachen": [], "raw": {"positions": [], "activities": []}}


def api_fields(top: dict[str, Any], positions: list[dict[str, Any]], activities: list[dict[str, Any]],
               drucksachen_of: Callable[[str], list[dict[str, Any]]]) -> dict[str, Any]:
    """The ``api`` of a parsed TOP: the sitting's DIP Vorgangspositionen and Aktivitäten that belong to
    it by page, and for a position by Drucksache number, title, ``budget_debate_positions`` or
    ``spoken_readings`` too, with the Drucksachen ``drucksachen_of`` knows of their Vorgänge."""
    def numbers_of(vorgang_id: str) -> set[str]:
        return {str(doc.get("dokumentnummer")) for doc in drucksachen_of(vorgang_id) if doc.get("dokumentnummer")}

    def matches(position: dict[str, Any]) -> bool:
        if not overlaps(top, position):
            return False
        noted = noted_budget_debates(position)
        if noted and page_span(top.get("page_range")) is None and not noted & named_budget_debates(top):
            return False  # 18/51: Einzelplan 05, split off from the budget bill nobody spoke to
        # Linked numbers only (every link in the XML has a URL): a replay assigns
        # positions again only where a section was split, a heading restored or a page range moved, so a number the TOP prints
        # as plain text would give an online build positions that a replayed report
        # lacks. The rule may count them once every assignment is replayed (TODOS.md,
        # "Vote links: the Vorgang-level side of patterns B and C").
        xml_numbers = {
            str(doc.get("dokumentnummer"))
            for doc in derive.printed_drucksachen(top.get("drucksachen"))
            if doc.get("dokumentnummer") and doc.get("url")
        }
        if xml_numbers and xml_numbers & position_drucksache_numbers(position, numbers_of):
            return True
        if not vote_links.title_matches(top.get("heading"), position.get("titel")):
            return False
        # 18/30: "Kommission" in the title of the Vorgang whose Drucksache Tagesordnungspunkt 8 prints, not this item.
        elsewhere = (top.get("between_pages") or {}).get("printed_elsewhere")
        return not elsewhere or position_drucksache_numbers(position, numbers_of).isdisjoint(elsewhere)

    budget = budget_debate_positions(top, positions)
    spoken = spoken_readings(top, positions, named_steps(activities))
    matching_positions = [position for position in positions if position in budget or position in spoken or matches(position)]
    matching_activities = [activity for activity in activities if activity_in_top(activity, top)]
    linked_drucksachen = [doc for vorgang_id in sorted(position_vorgang_ids(matching_positions)) for doc in drucksachen_of(vorgang_id)]
    return {
        "positions": [as_budget_debate(compact_position(position)) if position in budget else compact_position(position)
                      for position in matching_positions],
        "activities_count": len(matching_activities),
        "activities": [compact_activity(activity) for activity in matching_activities],
        "activities_first": [compact_activity(activity) for activity in matching_activities[:5]],
        "linked_drucksachen": unique_by(linked_drucksachen, ("vorgang_id", "dokumentnummer", "url")),
        "raw": {"positions": matching_positions, "activities": matching_activities},
    }


def dip_match_warnings(items: list[dict[str, Any]]) -> list[str]:
    """What a report says about items the page matching (``api_fields``) left without records."""
    return [text for text, holds in (
        (NO_POSITION_WARNING, any(not derive.matched_positions(item) for item in items)),
        (NO_ACTIVITY_WARNING, any(item["xml_speech_count"] and item["api"]["activities_count"] == 0 for item in items)),
    ) if holds]


NO_POSITION_WARNING = "Mindestens ein XML-TOP konnte über den Seitenbereich keiner DIP-Vorgangsposition zugeordnet werden."
NO_ACTIVITY_WARNING = "Mindestens ein XML-TOP mit Reden hatte keine passenden DIP-Aktivitäten im Seitenbereich."


def dip_match_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {"tops_with_api_positions": sum(1 for item in items if derive.matched_positions(item)),
            "tops_with_api_linked_drucksachen": sum(1 for item in items if item["api"]["linked_drucksachen"])}


def rematch_dip_records(report: dict[str, Any], pairs: list[tuple[dict[str, Any], dict[str, Any]]],
                        vorgang_drucksachen: Mapping[str, dict[str, Any]],
                        only: Collection[int] | None = None) -> None:
    """Give the items of a cached report (``pairs``: item, parsed TOP), or those whose TOP has its ``index`` in ``only``,
    their DIP records again, from the records the report stores: a split leaves the items it made without any
    and the others with those of the debates they lost, an item without its heading matched none by title,
    and one whose pages moved holds those of its old pages.
    The Drucksachen of a Vorgang come from ``vorgang_drucksachen`` (the DIP cache) or from what the report already held of it; nothing is requested. The Vorgänge
    asked for that the cache does not hold are noted in ``protocol.uncached_vorgaenge``, so that a
    replay matches again once it holds one of them."""
    records = report.get("api_records") or {}
    held: dict[str, list[dict[str, Any]]] = {}
    for item, _top in pairs:
        for doc in (item.get("api") or {}).get("linked_drucksachen") or []:
            held.setdefault(str(doc.get("vorgang_id")), []).append(doc)
    uncached: set[str] = set()

    def drucksachen_of(vorgang_id: str) -> list[dict[str, Any]]:
        cached = vorgang_drucksachen.get(vorgang_id)
        if cached:
            return cached["drucksachen"]
        uncached.add(vorgang_id)
        return held.get(vorgang_id, [])

    for item, top in pairs:
        if only is None or top["index"] in only:
            item["api"] = api_fields(top, records.get("vorgangspositionen") or [], records.get("aktivitaeten") or [], drucksachen_of)
    earlier = report["protocol"].pop("uncached_vorgaenge", None) or []
    if only is not None:  # what the items left alone still lack
        uncached |= {vorgang_id for vorgang_id in earlier if vorgang_id not in vorgang_drucksachen}
    if uncached:
        report["protocol"]["uncached_vorgaenge"] = sorted(uncached)
    restate_dip_matches(report, [item for item, _top in pairs])


def restate_dip_matches(report: dict[str, Any], items: list[dict[str, Any]]) -> None:
    """Count again which items have DIP records, after a replay matched some."""
    report.setdefault("validation_summary", {}).update(dip_match_counts(items))
    report["warnings"] = dip_match_warnings(items) + [
        warning for warning in report.get("warnings") or [] if warning not in (NO_POSITION_WARNING, NO_ACTIVITY_WARNING)]


def lacks_budget_positions(report: dict[str, Any]) -> bool:
    """Whether an item of a cached report is a budget debate without a position ``budget_debate_positions`` finds for
    it in the report's own DIP records: the report was matched before the rule and has to be replayed."""
    records = (report.get("api_records") or {}).get("vorgangspositionen") or []
    if not any(noted_budget_debates(position) for position in records):
        return False
    return any(
        {str(position.get("id")) for position in budget_debate_positions(item, records)}
        - {str(position.get("id")) for position in (item.get("api") or {}).get("positions") or [] if position.get("budget_debate")}
        for item in report.get("agenda_items") or [])


def lacks_spoken_readings(report: dict[str, Any]) -> bool:
    """Whether an item of a cached report lacks a position ``spoken_readings`` finds for it in the report's own DIP
    records: the report was matched before the rule and has to be replayed."""
    records = report.get("api_records") or {}
    positions, named = records.get("vorgangspositionen") or [], named_steps(records.get("aktivitaeten") or [])
    return any(
        {str(position.get("id")) for position in spoken_readings(item, positions, named)}
        - {str(position.get("id")) for position in derive.matched_positions(item)}
        for item in report.get("agenda_items") or [])


def match_debates(report: dict[str, Any], pairs: list[tuple[dict[str, Any], dict[str, Any]]],
                  vorgang_drucksachen: Mapping[str, dict[str, Any]]) -> None:
    """Give the items of a cached report (``pairs``: item, parsed TOP) the positions ``budget_debate_positions`` and
    ``spoken_readings`` find for them among those the report stores, beside the ones they hold, and the Drucksachen
    another item of the sitting or ``vorgang_drucksachen`` holds of their Vorgänge. Every replay does this in every
    sitting, so the rules reach a report from before them, and states again which items have DIP records: a report
    keeps what was true when it was fetched otherwise. It only adds, and only to these items: matching a sitting
    anew (``rematch_dip_records``) would also move links that have nothing to do with these debates."""
    records = report.get("api_records") or {}
    positions, named = records.get("vorgangspositionen") or [], named_steps(records.get("aktivitaeten") or [])
    sitting: dict[str, list[dict[str, Any]]] = {}
    for item, _top in pairs:
        for doc in (item.get("api") or {}).get("linked_drucksachen") or []:
            sitting.setdefault(str(doc.get("vorgang_id")), []).append(doc)
    for item, top in pairs:
        budget = {str(position.get("id")): position for position in budget_debate_positions(top, positions)}
        found = {**budget, **{str(position.get("id")): position for position in spoken_readings(top, positions, named)}}
        if not found:
            continue
        api = item["api"]
        held = {str(position.get("id")): position for position in derive.matched_positions(item)}
        matching = {str(position.get("id")): position for position in positions if str(position.get("id")) in {*held, *found}}
        drucksachen: dict[str, list[dict[str, Any]]] = {}
        for doc in api["linked_drucksachen"]:
            drucksachen.setdefault(str(doc.get("vorgang_id")), []).append(doc)
        for vorgang_id in position_vorgang_ids(list(found.values())) - set(drucksachen):
            drucksachen[vorgang_id] = sitting.get(vorgang_id) or (vorgang_drucksachen.get(vorgang_id) or {}).get("drucksachen") or []
        compact = {number: held.get(number) or compact_position(position) for number, position in matching.items()}
        matched = {**api,
                   "positions": [as_budget_debate(position) if number in budget else position for number, position in compact.items()],
                   "linked_drucksachen": unique_by([doc for vorgang_id in sorted(drucksachen) for doc in drucksachen[vorgang_id]],
                                                   ("vorgang_id", "dokumentnummer", "url")),
                   "raw": {**(api.get("raw") or {}), "positions": list(matching.values())}}
        item["api"] = matched
    if "vorgangspositionen" in records:  # Else nothing was matched that could be counted.
        restate_dip_matches(report, [item for item, _top in pairs])


#: How the warnings of ``restate_unmatched_votes`` read, so a replay finds the old ones.
UNMATCHED_VOTES_WARNING_RE = re.compile(r"namentliche[n]? Abstimmungen .*passten? per Drucksachennummer oder Titel zu ")


def restate_unmatched_votes(report: dict[str, Any]) -> list[dict[str, Any]]:
    """State which namentliche Abstimmungen of the sitting hang on no TOP, from
    where the report places its votes now: ``unmatched_roll_call_vote_count`` in
    the summary, ``unmatched_roll_call_vote_ids`` and the warning. Online and on
    every replay, after ``vote_links.attribute_votes``, so a replay that links a
    vote no longer says it matched nothing. Counts the votes the list page gave;
    one whose details could not be fetched is placed nowhere, so the rule says
    whether it matched. A report without that list (carried forward without a
    scan) counts the votes it holds. Returns the unmatched votes."""
    records = report.setdefault("api_records", {})
    items = report.get("agenda_items") or []
    held = vote_links.report_votes(report)
    listed = {derive.vote_identity(vote): vote for vote in records.get("roll_call_vote_candidates") or []} or held
    linked = {derive.vote_identity(vote) for item in items for vote in derive.item_votes(item)}
    without_details = [vote for vote_id, vote in listed.items() if vote_id not in held]
    if without_details:
        links, _reviews = vote_links.apply_reviews(
            (report.get("protocol") or {}).get("dokumentnummer"), items, vote_links.top_links(items, without_details),
            listed_only=True)
        linked |= {vote_id for vote_id, link in links.items() if link.tops}
    unmatched = [vote for vote_id, vote in listed.items() if vote_id not in linked]
    report.setdefault("validation_summary", {})["unmatched_roll_call_vote_count"] = len(unmatched)
    records["unmatched_roll_call_vote_ids"] = [str(vote["id"]) for vote in unmatched]
    warnings = [warning for warning in report.get("warnings") or [] if not UNMATCHED_VOTES_WARNING_RE.search(warning)]
    if unmatched and len(unmatched) == len(listed):
        warnings.append("Für dieses Sitzungsdatum wurden namentliche Abstimmungen gefunden, aber keine passte per Drucksachennummer oder Titel zu einem TOP.")
    elif unmatched:
        warnings.append(
            f"{len(unmatched)} von {len(listed)} namentlichen Abstimmungen dieses Sitzungsdatums "
            "passten per Drucksachennummer oder Titel zu keinem TOP."
        )
    report["warnings"] = warnings
    return unmatched


def reparse_report_xml(report: dict[str, Any], parsed_xml: dict[str, Any],
                       vorgang_drucksachen: Mapping[str, dict[str, Any]] | None = None) -> None:
    """Replace what a cached report holds of the XML-derived fields (heading,
    Reden, Beiträge; see ``xml_top_fields``) with what the current parser reads
    from the sitting's XML, leaving every DIP-derived field
    alone, but for an item that gets back a heading printed outside its section (``restore_cut_headings``)
    or whose page range a replay moved (19/118; ``pages_moved`` in its ``api`` marks it from then on), and for a sitting whose sections
    the reviewed list splits, renames or joins: when that heading, that range or the entries change, or the DIP cache now
    holds a Vorgang it lacked at the last match, these items get their DIP records again (``rematch_dip_records``, with ``vorgang_drucksachen``, the Vorgänge the
    DIP cache holds). Agenda items pair by validated source TOP identity, including repeated
    TOP context; the existing report index remains its stable enrichment key.

    An AI summary cites Reden of the old parse. One whose source no longer matches
    the re-read Reden (a cited turn is now a Beitrag) is dropped: it would quote
    that turn as evidence for a Rede that has no anchor any more."""
    by_index = {top["index"]: top for top in parsed_xml["agenda_items"]}
    check_xml_belongs_to_report(report, parsed_xml, by_index)
    by_index = replay_top_map(report, parsed_xml)
    protocol = report.setdefault("protocol", {})
    protocol["xml_sha256"] = parsed_xml.get("xml_sha256")
    unmatched = (protocol.get("reviewed_digest") != parsed_xml.get("reviewed_digest")
                 or any(vorgang_id in (vorgang_drucksachen or {}) for vorgang_id in protocol.get("uncached_vorgaenge") or []))
    protocol["reviewed_digest"] = parsed_xml.get("reviewed_digest")
    protocol["xml_header"] = parsed_xml["xml_protocol"]
    dropped = 0
    changed: set[int] = set()
    pages_moved: list[dict[str, Any]] = []
    for item in report.get("agenda_items") or []:
        top = by_index.get(item.get("index"))
        if top is not None:
            moved = "page_range" in item and item["page_range"] != top["page_range"]
            restored = top.get("heading_restored")
            moved_before = (item.get("api") or {}).get("pages_moved")
            if moved or moved_before:
                pages_moved.append(item)
            if (moved or unmatched and (moved_before or restored)
                    or restored and item.get("heading") != top["heading"]):
                changed.add(top["index"])
            for mark in TOP_MARKS:
                item.pop(mark, None)
            item.update(xml_top_fields(top))
            summary = item.get("llm_summary")
            if summary and (
                not isinstance(summary, dict)
                or summary.get("source_fingerprint")
                != summary_source_fingerprint(
                    {"top_id": item.get("top_id"), "heading": item.get("heading"), "speeches": item["xml_speakers"]}
                )
            ):
                del item["llm_summary"]
                dropped += 1
    pairs = [(item, by_index[item["index"]]) for item in report.get("agenda_items") or []]
    if len(by_index) != len(parsed_xml["agenda_items"]):
        # Newly adopted TOPs: the sitting's order and numbering a fresh build gives.
        # The DIP fields of one that no split made stay empty until the sitting is acquired again.
        items = {id(by_index[item["index"]]): item for item in report["agenda_items"]}
        report["agenda_items"] = [
            items.get(id(top)) or {**xml_top_fields(top), "api": no_api_fields(), "votes": []}
            for top in parsed_xml["agenda_items"]
        ]
        for item, top in zip(report["agenda_items"], parsed_xml["agenda_items"]):
            item["index"] = top["index"]
        report.setdefault("validation_summary", {})["xml_top_count"] = len(parsed_xml["agenda_items"])
        pairs = list(zip(report["agenda_items"], parsed_xml["agenda_items"]))
    if unmatched and any(top.get("section_rede_id") or top.get("source_top_id") for _item, top in pairs):
        rematch_dip_records(report, pairs, vorgang_drucksachen or {})
    elif changed:
        rematch_dip_records(report, pairs, vorgang_drucksachen or {}, changed)
    elif unmatched:
        protocol.pop("uncached_vorgaenge", None)
    for item in pages_moved:  # a later replay finds the range as it is, and perhaps the Vorgang this one lacked
        item["api"]["pages_moved"] = True
    match_debates(report, pairs, vorgang_drucksachen or {})
    generation = report.get("summary_generation")
    if dropped and isinstance(generation, dict) and "available_top_count" in generation:
        generation["available_top_count"] = sum(1 for item in report.get("agenda_items") or [] if item.get("llm_summary"))
    report["xml_contributions"] = parsed_xml.get("sitting_contributions", [])
    report["xml_withheld_contributions"] = parsed_xml.get("sitting_withheld_contributions", [])
    summary = report.setdefault("validation_summary", {})
    summary.update(contribution_summary(parsed_xml["agenda_items"], parsed_xml.get("sitting_contributions")))
    mismatches = speech_kinds.dip_mismatches(
        printed_kind_counts(parsed_xml), (report.get("api_records") or {}).get("aktivitaeten") or []
    )
    summary["contribution_dip_mismatches"] = mismatches
    summary.update(protocol_cut.cut_summary(parsed_xml, (report.get("api_records") or {}).get("aktivitaeten")))
    report["warnings"] = [
        warning for warning in report.get("warnings") or [] if not warning.startswith(KIND_MISMATCH_WARNING)
    ] + kind_mismatch_warnings(mismatches)


def write_text_atomic(path: Path, text: str) -> None:
    """A crash mid-write must never leave a truncated file where a cached report,
    the catalog or a cached XML used to be."""
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


#: Consecutive failed /person lookups after which a sitting stops asking.
PERSON_FAILURE_LIMIT = 3


def enrich_with_api(
    client: ApiClient,
    protocol: dict[str, Any],
    parsed_xml: dict[str, Any],
    person_limit: int,
    votes: SittingVotes = SittingVotes(),
    progress: Callable[[str], None] | None = None,
    person_cache: dict[str, dict[str, Any]] | None = None,
    vorgang_drucksachen_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """``votes`` is what bundestag.de gave of the sitting's votes
    (``fetch_sitting_votes``); nothing here asks for more.
    ``person_cache`` maps a DIP person id to its /person record for the whole
    build, so a person seen in an earlier sitting costs no request (D5). Only
    successful fetches are cached; a failed one is tried again next sitting.
    ``vorgang_drucksachen_cache`` maps a Vorgang id to its Drucksache positions
    (``compact_drucksache_position``, all the derivation reads of a Vorgang) and
    the Wahlperiode of the sitting that fetched them, so a Vorgang met again
    costs no request (two per Vorgang otherwise)."""
    protocol_id = protocol["id"]
    positions = client.list_all("/vorgangsposition", {"f.plenarprotokoll": protocol_id})
    if progress:
        progress(f"Fetched {len(positions)} proceeding position(s).")
    activities = client.list_all("/aktivitaet", {"f.plenarprotokoll": protocol_id})
    if progress:
        progress(f"Fetched {len(activities)} parliamentary activity record(s).")
    linked_drucksachen_by_vorgang: dict[str, dict[str, Any]] = (
        vorgang_drucksachen_cache if vorgang_drucksachen_cache is not None else {}
    )

    def linked_drucksachen_for_vorgang(vorgang_id: str) -> list[dict[str, Any]]:
        if vorgang_id not in linked_drucksachen_by_vorgang:
            # A list that fails part-way raises here, so nothing partial is cached.
            drucksache_positions = [
                compact_drucksache_position(position)
                for position in client.list_all("/vorgangsposition", {"f.vorgang": vorgang_id})
                if position.get("dokumentart") == "Drucksache"
            ]
            linked_drucksachen_by_vorgang[vorgang_id] = {
                "wahlperiode": protocol.get("wahlperiode"),
                "drucksachen": drucksache_positions,
            }
        return linked_drucksachen_by_vorgang[vorgang_id]["drucksachen"]

    enriched_tops: list[dict[str, Any]] = []
    agenda_items = parsed_xml["agenda_items"]
    for top_index, top in enumerate(agenda_items, start=1):
        enriched_tops.append({"index": top["index"], **xml_top_fields(top),
                              "api": api_fields(top, positions, activities, linked_drucksachen_for_vorgang), "votes": []})
        if progress and (top_index % 10 == 0 or top_index == len(agenda_items)):
            progress(f"Enriched agenda items: {top_index}/{len(agenda_items)}.")

    unique_person_ids = []
    seen_person_ids: set[str] = set()
    for activity in activities:
        person_id = activity.get("person_id")
        if person_id and person_id not in seen_person_ids:
            seen_person_ids.add(person_id)
            unique_person_ids.append(str(person_id))

    people_to_fetch = unique_person_ids if person_limit <= 0 else unique_person_ids[:person_limit]
    if progress:
        progress(f"Fetching {len(people_to_fetch)} person record(s).")
    person_records: list[dict[str, Any]] = []
    person_fetch_errors: list[dict[str, str]] = []
    consecutive_failures = 0
    for person_index, person_id in enumerate(people_to_fetch, start=1):
        if person_cache is not None and person_id in person_cache:
            person_records.append(person_cache[person_id])
        elif consecutive_failures >= PERSON_FAILURE_LIMIT:
            # DIP stopped answering /person (a 2026-10-19 stall timed out every
            # lookup for an hour): each further try costs three timed-out
            # attempts, so the rest of this sitting's persons count as failed.
            person_fetch_errors.append({"person_id": person_id, "error": f"skipped after {PERSON_FAILURE_LIMIT} consecutive failures"})
        else:
            try:
                person = client.get_json(f"/person/{person_id}")
            except DipError as exc:
                person_fetch_errors.append({"person_id": person_id, "error": str(exc)})
                consecutive_failures += 1
            else:
                person_records.append(person)
                consecutive_failures = 0
                if person_cache is not None:
                    person_cache[person_id] = person
        if progress and (person_index % 25 == 0 or person_index == len(people_to_fetch)):
            progress(
                f"Processed person records: {person_index}/{len(people_to_fetch)} "
                f"({len(person_records)} fetched, {len(person_fetch_errors)} failed)."
            )

    warnings = dip_match_warnings(enriched_tops)
    if len(activities) >= 100:
        warnings.append("Die Zahl der Aktivitäten überschritt eine API-Seite; Cursor-Paginierung wurde verwendet.")
    # Which TOPs each listed vote belongs to: one rule (vote_links), here and on
    # every replay, with the reviewed drops and flags of the listed votes
    # applied (a stale one stops the run; one whose vote this scan did not list
    # waits for the placement after cached votes are carried forward). A
    # candidate whose details then fail still counts as matched.
    roll_call_candidates = votes.scan.candidates
    candidate_by_id = {derive.vote_identity(candidate): candidate for candidate in roll_call_candidates}
    candidate_tops, _reviews = vote_links.apply_reviews(
        protocol.get("dokumentnummer"), enriched_tops, vote_links.top_links(enriched_tops, candidate_by_id.values()),
        listed_only=True)

    fetched_votes = [{**vote, "protocol_id": protocol_id} for vote in votes.details.values()]
    # One rule run: the placement of the fetched votes is the candidates' links,
    # which also drive the warnings below (a fetched vote keeps its candidate's
    # title, description and numbers).
    placed = vote_links.attribute_votes({
        "agenda_items": enriched_tops,
        "api_records": {"roll_call_vote_candidates": roll_call_candidates,
                        "matched_roll_call_votes": fetched_votes},
    }, placed=candidate_tops)
    sitting_votes = placed.get("sitting_votes", [])

    # Interpret each vote once from the evidence attributable to its documents
    # and the chair's announcements. A shared vote may have several TOP links;
    # no later TOP can erase evidence. A replay runs the same step.
    interpret_sitting_votes(enriched_tops, sitting_votes, parsed_xml.get("vote_recommendations"), positions)
    if votes.scan.scan_end == "budget_exhausted":
        message = (
            f"warning: [{protocol.get('dokumentnummer') or protocol_id}] roll-call scan used all "
            f"{votes.scan_pages} list page(s) without reaching {protocol.get('datum')}; older votes may be missing. "
            "Fix: raise --vote-scan-pages."
        )
        warnings.append(
            f"Die Suche in der Liste der namentlichen Abstimmungen endete nach {votes.scan_pages} Seiten, "
            "bevor sie das Sitzungsdatum passierte; Abstimmungen können fehlen."
        )
        print(message, file=sys.stderr)
    if votes.scan.selector_warning:
        warnings.append(ROLL_CALL_LIST_PARSE_WARNING)
        print(f"warning: {ROLL_CALL_LIST_PARSE_WARNING}", file=sys.stderr)
    if person_fetch_errors:
        failed_ids = ", ".join(error["person_id"] for error in person_fetch_errors[:10])
        suffix = "" if len(person_fetch_errors) <= 10 else f" und {len(person_fetch_errors) - 10} weitere"
        warnings.append(
            "DIP-Personendaten konnten für "
            f"{len(person_fetch_errors)} von {len(people_to_fetch)} Stichproben nicht geladen werden: "
            f"{failed_ids}{suffix}."
        )

    kind_mismatches = speech_kinds.dip_mismatches(printed_kind_counts(parsed_xml), activities)
    warnings.extend(kind_mismatch_warnings(kind_mismatches))

    api_records = {
        "protocol": protocol,
        "vorgangspositionen": positions,
        "aktivitaeten": activities,
        "persons": person_records,
        "person_fetch_errors": person_fetch_errors,
        "roll_call_vote_candidates": roll_call_candidates,
        "matched_roll_call_votes": fetched_votes,
        "sitting_votes": sitting_votes,
        "roll_call_vote_detail_fetch_errors": [
            {"vote_id": vote_id, "error": str(error)} for vote_id, error in votes.detail_errors
        ],
    }
    # Last among the warnings, as on a replay (reparse_report_xml, then this).
    restated = {"protocol": protocol, "agenda_items": enriched_tops, "sitting_votes": sitting_votes,
                "api_records": api_records, "warnings": warnings}
    unmatched_candidates = restate_unmatched_votes(restated)
    warnings = restated["warnings"]
    for candidate in unmatched_candidates:
        print(
            f"warning: [{protocol.get('dokumentnummer') or protocol_id}] roll-call vote {candidate['id']} "
            f"({candidate.get('title')!r}, {candidate.get('document_numbers') or 'no document numbers'}) "
            "matched no TOP",
            file=sys.stderr,
        )

    return {
        "api_totals": {
            "vorgangsposition_count": len(positions),
            "aktivitaet_count": len(activities),
            "unique_person_ids": len(unique_person_ids),
            "person_record_count": len(person_records),
            "sampled_person_count": len(person_records),
            "person_record_fetch_error_count": len(person_fetch_errors),
            "person_records_complete": (
                not person_fetch_errors
                and (person_limit <= 0 or len(person_records) >= len(unique_person_ids))
            ),
            "roll_call_vote_candidate_count": len(roll_call_candidates),
            "matched_roll_call_vote_count": len(fetched_votes),
            **restated["validation_summary"],
            "roll_call_vote_detail_fetch_error_count": len(votes.detail_errors),
            "roll_call_scan_end": votes.scan.scan_end,
            "roll_call_scan_pages": votes.scan_pages,
            "contribution_dip_mismatches": kind_mismatches,
        },
        "sampled_people": [compact_person(person) for person in person_records],
        "api_records": api_records,
        "agenda_items": enriched_tops,
        "sitting_votes": sitting_votes,
        "warnings": warnings,
        "acquisition": {"votes": vote_acquisition(
            votes, protocol.get("datum"),
            protocol_names_one=parsed_xml.get("names_roll_call_vote", True) or bool(parsed_xml.get("first_edition")),
            dip_records_one=dip_records_roll_call_vote(positions)).as_dict()},
    }


def cut_refusal(document_number: str, exc: protocol_cut.ProtocolCutError) -> DipError:
    """The source refusal of a sitting the cut rule cannot judge (E16)."""
    return DipError(f"{document_number}: protocol source rejected: {exc}; {protocol_cut.REFUSAL_FIX}",
                    source_rejected=True)


def build_report(
    args: argparse.Namespace,
    protocol: dict[str, Any] | None = None,
) -> dict[str, Any]:
    load_local_env()
    api_key = args.api_key or os.environ.get("DIP_API_KEY")
    if not api_key:
        raise DipError("Provide a DIP API key via --api-key or DIP_API_KEY.")

    breaker = getattr(args, "dip_breaker", None)
    if breaker is not None:
        breaker.check()  # after the run's stop, a sitting sends nothing, not even its XML request
    client = ApiClient(api_key=api_key, sleep_seconds=args.sleep, breaker=breaker)
    if protocol is None:
        protocol = find_protocol(client, args.protocol_id, args.document_number)
    document_number = str(protocol.get("dokumentnummer") or protocol.get("id") or "unknown")

    def progress(message: str) -> None:
        print(f"[dossier {document_number}] {message}", file=sys.stderr, flush=True)

    fundstelle = protocol.get("fundstelle") or {}
    xml_url = fundstelle.get("xml_url")
    if not xml_url:
        raise DipError(f"Protocol {protocol.get('id')} has no fundstelle.xml_url.")

    progress("Downloading XML transcript.")
    pacer = getattr(args, "xml_pacer", None)
    xml_text = pacer.fetch(xml_url) if isinstance(pacer, XmlPacer) else fetch_text(xml_url)
    xml_fetched_at = utc_now()
    # The caller decides whether to keep the report; only then does its XML become
    # the cache, so a cached XML never outlives the report it was parsed into.
    xml_sink = getattr(args, "xml_sink", None)
    if isinstance(xml_sink, dict):
        xml_sink["text"] = xml_text
    # Before the parse, which applies the reviewed list of the XML's own number and
    # can refuse a wrong-sitting file with ReviewedUnitsError, and before enrichment,
    # so no DIP request is spent on the wrong file (P3f).
    try:
        root_sitting = xml_root_sitting(ET.fromstring(xml_text))
    except ET.ParseError as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}", source_rejected=True) from exc
    mismatch = xml_sitting_mismatch(str(protocol.get("dokumentnummer") or ""), root_sitting)
    if mismatch:
        raise DipError(f"{document_number}: protocol source rejected: {mismatch}", source_rejected=True)
    try:
        parsed_xml = parse_protocol_xml(xml_text)
    except derive.UnknownFraktionError as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}; {derive.UNKNOWN_FRAKTION_FIX}",
                       source_rejected=True) from exc
    except UnlistedNameSpeakerError as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}; {UNLISTED_NAME_SPEAKER_FIX}",
                       source_rejected=True) from exc
    except UnlistedLooseMarkerError as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}; {UNLISTED_LOOSE_MARKER_FIX}",
                       source_rejected=True) from exc
    except UnlistedAnnexTextError as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}; {UNLISTED_ANNEX_TEXT_FIX}",
                       source_rejected=True) from exc
    except protocol_cut.ProtocolCutError as exc:
        raise cut_refusal(document_number, exc) from exc
    except QuoteShapeError as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}; {QUOTE_SHAPE_FIX.format(number=document_number)}",
                       source_rejected=True) from exc
    except (ET.ParseError, ValueError) as exc:
        raise DipError(f"{document_number}: protocol source rejected: {exc}", source_rejected=True) from exc
    if isinstance(xml_sink, dict):
        # A caller that carries cached votes into the report interprets them from this XML too.
        xml_sink["vote_recommendations"] = parsed_xml.get("vote_recommendations")
    parsed_speech_count = sum(len(top["speeches"]) for top in parsed_xml["agenda_items"])
    progress(
        f"Parsed XML: {len(parsed_xml['agenda_items'])} agenda item(s), "
        f"{parsed_speech_count} speech(es)."
    )
    progress("Fetching DIP enrichment and roll-call data.")
    enrichment = enrich_with_api(
        client,
        protocol,
        parsed_xml,
        args.person_limit,
        fetch_sitting_votes(
            protocol,
            getattr(args, "vote_scan_pages", DEFAULT_VOTE_SCAN_PAGES),
            getattr(args, "roll_call_list_id", None),
            page_cache=getattr(args, "roll_call_page_cache", None),
            progress=progress,
        ),
        progress=progress,
        person_cache=getattr(args, "person_cache", None),
        vorgang_drucksachen_cache=getattr(args, "vorgang_drucksachen_cache", None),
    )

    agenda_items = enrichment["agenda_items"]
    if args.limit_tops is not None:
        agenda_items = agenda_items[: args.limit_tops]

    acquisition = enrichment.get("acquisition")
    if not acquisition:
        # enrich_with_api always reports its own vote acquisition. Without one,
        # only "not requested" is a statement the caller can make; claiming a
        # requested scan complete would be unsupported.
        if int(getattr(args, "vote_scan_pages", DEFAULT_VOTE_SCAN_PAGES)) > 0:
            raise DipError("Vote acquisition was requested but the enrichment reported no vote acquisition state.")
        acquisition = {
            "votes": publication.DomainFacts(
                domain="votes",
                acquisition_state=publication.AcquisitionState.NOT_REQUESTED,
                source="bundestag-roll-call",
                records=int((enrichment.get("api_totals") or {}).get("matched_roll_call_vote_count") or 0),
            ).as_dict()
        }

    try:
        # Whether the XML is a first edition that stops partway (E16), by DIP's Aktivitäten.
        cut_keys = protocol_cut.cut_summary(parsed_xml, enrichment["api_records"].get("aktivitaeten"))
    except protocol_cut.ProtocolCutError as exc:
        raise cut_refusal(document_number, exc) from exc

    report = {
        "protocol": {
            "id": protocol.get("id"),
            "dokumentnummer": protocol.get("dokumentnummer"),
            "datum": protocol.get("datum"),
            "titel": protocol.get("titel"),
            "verteildatum": fundstelle.get("verteildatum"),
            "pdf_url": fundstelle.get("pdf_url"),
            "xml_url": xml_url,
            "xml_header": parsed_xml["xml_protocol"],
            "xml_sha256": xml_source_sha256(xml_text),
            # What DIP listed for the file this fetch read, and when: a backfill leaves a cut sitting whose file
            # differs from that hash alone for a while (build_site.replaced_cut_files). A replay keeps both.
            "xml_listed_hash": str(protocol.get("xml_hash") or "").strip().lower() or None,
            "xml_fetched_at": xml_fetched_at,
            "reviewed_digest": parsed_xml.get("reviewed_digest"),
        },
        "validation_summary": {
            "xml_top_count": len(parsed_xml["agenda_items"]),
            **contribution_summary(parsed_xml["agenda_items"], parsed_xml.get("sitting_contributions")),
            **dip_match_counts(enrichment["agenda_items"]),
            **enrichment["api_totals"],
            **cut_keys,
        },
        "warnings": enrichment["warnings"],
        "sampled_people": enrichment["sampled_people"],
        "api_records": enrichment["api_records"],
        "agenda_items": agenda_items,
        # The votes no TOP claimed; derive and the store read them from here.
        "sitting_votes": enrichment["sitting_votes"],
        "xml_contributions": parsed_xml.get("sitting_contributions", []),
        # Erased Beiträge outside any TOP (ADR 0007), with no text.
        "xml_withheld_contributions": parsed_xml.get("sitting_withheld_contributions", []),
        "acquisition": acquisition,
    }
    if getattr(args, "summary_mode", "off") != "off":
        progress("Processing LLM summaries.")
    enrich_with_llm_summaries(report, args)
    progress("Dossier data assembled; writing generated files.")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument("--protocol-id", help="DIP Plenarprotokoll ID, e.g. 5799")
    selector.add_argument("--document-number", help="DIP document number, e.g. 21/84")
    parser.add_argument("--api-key", help="DIP API key. Prefer DIP_API_KEY for local use.")
    parser.add_argument("--limit-tops", type=int, help="Only print the first N XML agenda items.")
    parser.add_argument(
        "--person-limit",
        type=int,
        default=25,
        help="Number of distinct person records to fetch. Use 0 to fetch all person records seen in activities.",
    )
    parser.add_argument(
        "--summary-mode",
        choices=("auto", "required", "off"),
        default="off",
        help="Generate per-TOP LLM summaries when requested, require them, or disable them.",
    )
    parser.add_argument(
        "--summary-provider",
        choices=("auto", "anthropic", "gemini"),
        default="auto",
        help="LLM provider for summaries. Auto keeps Anthropic as the default when both provider keys are set.",
    )
    parser.add_argument("--anthropic-api-key", help="Anthropic API key. Prefer ANTHROPIC_API_KEY for local use.")
    parser.add_argument(
        "--gemini-api-key",
        help="Google Gemini API key. Prefer GEMINI_API_KEY or GOOGLE_API_KEY for local use.",
    )
    parser.add_argument(
        "--summary-model",
        help=(
            "Comma-separated provider model IDs to try for summaries. "
            "Defaults depend on --summary-provider."
        ),
    )
    parser.add_argument("--summary-max-calls", type=int, default=25, help="Hard LLM request budget.")
    parser.add_argument("--summary-timeout", type=float, default=60, help="Per-request timeout in seconds.")
    parser.add_argument(
        "--vote-scan-pages",
        type=int,
        default=DEFAULT_VOTE_SCAN_PAGES,
        help="Number of Bundestag roll-call vote list pages to scan for same-day matches.",
    )
    parser.add_argument(
        "--roll-call-list-id",
        help=(
            "Bundestag roll-call vote filterlist id. "
            f"Defaults to {ROLL_CALL_LIST_ID_ENV} or {DEFAULT_ROLL_CALL_LIST_ID}."
        ),
    )
    parser.add_argument("--sleep", type=float, default=0.0, help="Optional delay between DIP API requests.")
    return parser.parse_args()


def main() -> int:
    load_local_env()
    args = parse_args()
    try:
        reviewed_units.load()
        report = build_report(args)
    except reviewed_units.ReviewedUnitsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except DipError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
