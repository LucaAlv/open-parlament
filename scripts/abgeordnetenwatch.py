#!/usr/bin/env python3
"""Resolve Bundestag speakers to abgeordnetenwatch.de politician profiles.

abgeordnetenwatch.de publishes member-of-parliament data under CC0 through a
public REST API (https://www.abgeordnetenwatch.de/api). Speakers in the
Bundestag Plenarprotokoll XML carry a Bundestagsverwaltung speaker id (the
``redner`` id, e.g. ``11005074``), which matches the
``ext_id_bundestagsverwaltung`` field on abgeordnetenwatch politicians. That id
is a precise join key, so most speakers resolve without any fuzzy matching.
Where the id is missing (e.g. recently sworn-in members), we fall back to a
name search and disambiguate by party.

Resolutions are cached on disk so repeat builds do not re-query the API, and the
resolver degrades gracefully: if abgeordnetenwatch is unreachable the build
continues, simply without profile links.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import http.client
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, NamedTuple

API_BASE = "https://www.abgeordnetenwatch.de/api/v2"
USER_AGENT = "open-parlament/1.0 (+https://www.abgeordnetenwatch.de/api)"
# Still 2 though a profile is the link alone since schema 28: an older cache holds
# the same lookups with biographical fields nobody reads, and asking again for
# every Redner would change none of them.
CACHE_VERSION = 2

# The API page's fair-use rule (read 2026-11-12): at most 30 requests a minute
# per IP address and at most one a second; on HTTP 429, slow down and retry
# after a short wait, "z.B. 60 Sekunden". A steady 2 s interval keeps to 30 a
# minute; each 429 waits 60 s before the retry, up to MAX_RETRIES retries.
DEFAULT_MIN_INTERVAL = 2.0
MAX_RETRIES = 4
HTTP_429_WAIT_SECONDS = 60.0

# Give up entirely after this many consecutive connection failures (a refused or
# dropped connection, a timeout, a reply cut short) or error replies, so a real
# outage, or an API that answers every query with an error, does not stall the
# build. HTTP 429 and other HTTP errors do not count.
MAX_CONSECUTIVE_FAILURES = 8


def write_text_atomic(path: Path, text: str) -> None:
    """Write ``text`` beside ``path`` under a temporary name of its own and rename
    it over ``path``: a run stopped mid-write leaves the previous file, never a
    truncated one, and two writers never share a temporary file (the last rename
    wins). The file gets the mode ``write_text`` would give it, 0666 minus the umask."""
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    umask = os.umask(0)
    os.umask(umask)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            os.fchmod(out.fileno(), 0o666 & ~umask)  # mkstemp makes it 0600
            out.write(text)
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


class AbgeordnetenwatchError(Exception):
    """Raised for unexpected API responses (network errors are handled inline)."""


class ExtIdLookup(NamedTuple):
    """The answer of ``AbgeordnetenwatchResolver.lookup_ext_id``."""

    state: str  # hit, miss, failed or not_cached
    profile: dict[str, Any] | None
    candidates: int | None
    cached_state: str  # what the cache held before the call: hit, miss or not_cached
    cached_profile: dict[str, Any] | None


def _clean_label(value: Any) -> str:
    # abgeordnetenwatch party labels contain a soft hyphen (\xad) inside
    # "BÜNDNIS 90/DIE GRÜNEN"; strip it and collapse whitespace for display.
    text = "" if value is None else str(value)
    return re.sub(r"\s+", " ", text.replace("\xad", "")).strip()


def _party_tokens(label: Any) -> set[str]:
    """Reduce a party / fraction label to comparable tokens.

    Handles the CDU/CSU joint fraction, the soft hyphen in the Greens' label and
    spelling variants ("Die Linke" vs. "DIE LINKE").
    """
    text = _clean_label(label).lower()
    if not text:
        return set()
    tokens: set[str] = set()
    if "cdu" in text:
        tokens.add("cdu")
    if "csu" in text:
        tokens.add("csu")
    if "grün" in text or "bündnis" in text:
        tokens.add("gruene")
    if "linke" in text:
        tokens.add("linke")
    if "afd" in text:
        tokens.add("afd")
    if "spd" in text:
        tokens.add("spd")
    if "fdp" in text or "freie demokrat" in text:
        tokens.add("fdp")
    if "fraktionslos" in text or "parteilos" in text:
        tokens.add("fraktionslos")
    if not tokens:
        # Fall back to a normalised slug so unusual parties can still match.
        tokens.add(re.sub(r"[^a-z0-9]", "", text))
    return tokens


def _party_matches(fraktion: Any, party_label: Any) -> bool:
    a = _party_tokens(fraktion)
    b = _party_tokens(party_label)
    if not a or not b:
        return False
    return bool(a & b)


def _profile_from_politician(politician: dict[str, Any], match: str) -> dict[str, Any]:
    party = politician.get("party") or {}
    return {
        "id": politician.get("id"),
        "label": _clean_label(politician.get("label")),
        "url": politician.get("abgeordnetenwatch_url"),
        "party": _clean_label(party.get("label")) or None,
        "match": match,
    }


class AbgeordnetenwatchResolver:
    """Resolve speakers to abgeordnetenwatch profiles, with an on-disk cache."""

    def __init__(
        self,
        cache_path: Path | None = None,
        *,
        sleep_seconds: float | None = None,
        enabled: bool = True,
        timeout: int = 30,
    ) -> None:
        self.cache_path = Path(cache_path) if cache_path else None
        self.min_interval = DEFAULT_MIN_INTERVAL if sleep_seconds is None else sleep_seconds
        self.enabled = enabled
        self.timeout = timeout
        self._by_ext_id: dict[str, Any] = {}
        self._by_name: dict[str, Any] = {}
        self._dirty = False
        self._consecutive_failures = 0
        self._network_disabled = False
        self._call_failed = False
        #: Why the last failed request failed (for a caller's record).
        self.last_error: str | None = None
        self._last_request_ts = 0.0
        self.stats = {
            "ext_id": 0,
            "name": 0,
            "unresolved": 0,
            "api_calls": 0,
            "throttled": 0,
            "errors": 0,
        }
        self._load_cache()

    # -- cache ---------------------------------------------------------------

    def _load_cache(self) -> None:
        if not self.cache_path or not self.cache_path.exists():
            return
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
            return
        self._by_ext_id = dict(data.get("by_ext_id") or {})
        self._by_name = dict(data.get("by_name") or {})

    def save(self) -> None:
        if not self.cache_path or not self._dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": CACHE_VERSION,
            "by_ext_id": self._by_ext_id,
            "by_name": self._by_name,
        }
        # A run stopped mid-write leaves the previous cache, never a truncated one
        # that loads as empty.
        write_text_atomic(self.cache_path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        self._dirty = False

    # -- API -----------------------------------------------------------------

    def _throttle(self) -> None:
        if self.min_interval > 0:
            wait = self._last_request_ts + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
        self._last_request_ts = time.monotonic()

    def _note_failure(self, reason: str, *, counts: bool) -> None:
        """Record a request with no answer; ``counts`` toward the cut-off."""
        self.stats["errors"] += 1
        self._call_failed = True
        self.last_error = reason
        if counts:
            self._consecutive_failures += 1
            if self._consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                self._network_disabled = True
        return None

    def _get(self, params: dict[str, Any]) -> list[dict[str, Any]] | None:
        """Search politicians; return the data list or None."""
        query = urllib.parse.urlencode({**params, "range_end": 50})
        return self._request(f"{API_BASE}/politicians?{query}")

    def _request(self, url: str) -> list[dict[str, Any]] | None:
        """Return the data list for a query, or None. Sets ``_call_failed`` when
        the request failed (vs. succeeding with an empty result), so callers can
        avoid caching transient failures as negative matches."""
        self._call_failed = False
        if self._network_disabled:
            self._call_failed = True
            self.last_error = f"not asked: stopped after {MAX_CONSECUTIVE_FAILURES} failures in a row"
            return None
        retries = 0
        while True:
            self._throttle()
            req = urllib.request.Request(
                url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
            )
            self.stats["api_calls"] += 1
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as res:
                    payload = json.loads(res.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                # The last 429 lands here too and is recorded as "HTTP 429".
                if exc.code == 429 and retries < MAX_RETRIES:
                    retries += 1
                    self.stats["throttled"] += 1
                    time.sleep(HTTP_429_WAIT_SECONDS)
                    continue
                return self._note_failure(f"HTTP {exc.code}", counts=False)
            except (OSError, http.client.HTTPException, ValueError) as exc:
                # URLError, a timeout, a refused or reset connection
                # (OSError); a reply cut short or a connection closed without
                # one (HTTPException); a body that is no JSON (ValueError).
                return self._note_failure(f"{type(exc).__name__}: {exc}", counts=True)
            meta = payload.get("meta") if isinstance(payload, dict) else None
            if not isinstance(meta, dict) or meta.get("status") != "ok":
                # An error reply is no answer: a caller must not cache it as "no
                # match". It counts toward the cut-off, so an API that rejects every
                # query stops being asked instead of being asked once per id.
                status = meta.get("status") if isinstance(meta, dict) else None
                return self._note_failure(f"reply status {status!r}", counts=True)
            self._consecutive_failures = 0
            data = payload.get("data")
            return data if isinstance(data, list) else []

    def _resolve_by_name(
        self, first_name: str | None, last_name: str | None, fraktion: Any
    ) -> dict[str, Any] | None:
        if not last_name:
            return None
        params: dict[str, Any] = {"last_name": last_name}
        if first_name:
            params["first_name"] = first_name
        data = self._get(params)
        if not data:
            return None
        if len(data) == 1:
            return _profile_from_politician(data[0], "name")
        # Multiple candidates: only accept a unique party match to stay honest.
        matches = [p for p in data if _party_matches(fraktion, (p.get("party") or {}).get("label"))]
        if len(matches) == 1:
            return _profile_from_politician(matches[0], "name")
        return None

    # -- public --------------------------------------------------------------

    def lookup_ext_id(self, ext_id: Any, *, network: bool = True, refresh: bool = False) -> ExtIdLookup:
        """Look a Bundestagsverwaltung id up as ``ext_id_bundestagsverwaltung``.

        The answer's ``state`` is ``hit`` (``profile`` holds it, built from the
        first politician returned), ``miss`` (the API answered with none),
        ``failed`` (no answer: a network or HTTP error, an error reply, or the
        resolver stopped asking after repeated connection failures) or
        ``not_cached`` (``network=False`` and the cache holds nothing).
        ``candidates`` is the number of politicians the API returned, None for an
        answer taken from the cache. A cached answer is used unless ``refresh``,
        which asks again; ``cached_state`` and ``cached_profile`` report what the
        cache held before the call either way. Only an answer is cached, never a
        failure, so a failure leaves the cached answer in place. A disabled
        resolver answers as with ``network=False``."""
        key = str(ext_id).strip() if ext_id is not None else ""
        if not key:
            raise ValueError("lookup_ext_id needs a nonblank id")
        if key in self._by_ext_id:
            cached_profile = self._by_ext_id[key]
            cached_state = "miss" if cached_profile is None else "hit"
        else:
            cached_profile, cached_state = None, "not_cached"
        if not network or not self.enabled or (cached_state != "not_cached" and not refresh):
            return ExtIdLookup(cached_state, cached_profile, None, cached_state, cached_profile)
        data = self._get({"ext_id_bundestagsverwaltung": key})
        if data is None:
            return ExtIdLookup("failed", None, None, cached_state, cached_profile)
        profile = _profile_from_politician(data[0], "ext_id") if data else None
        self._by_ext_id[key] = profile
        self._dirty = True
        return ExtIdLookup("hit" if profile else "miss", profile, len(data), cached_state, cached_profile)

    def resolve(
        self,
        *,
        ext_id: Any = None,
        first_name: str | None = None,
        last_name: str | None = None,
        fraktion: Any = None,
    ) -> dict[str, Any] | None:
        """Resolve a single speaker to a profile dict, or None.

        Negative results (no match found) are cached as ``None`` so they are not
        re-queried; transient network failures are *not* cached and may be
        retried on the next build.
        """
        if not self.enabled:
            return None

        ext_id = str(ext_id).strip() if ext_id else None
        if ext_id:
            # A hit wins; a miss or a failure falls through to the name search
            # below (some members lack an ext_id on abg.watch).
            found = self.lookup_ext_id(ext_id)
            if found.state == "hit":
                return self._record_stat(found.profile)

        last = (last_name or "").strip()
        if last:
            key = "|".join(
                [
                    (first_name or "").strip().casefold(),
                    last.casefold(),
                    "|".join(sorted(_party_tokens(fraktion))),
                ]
            )
            if key in self._by_name:
                return self._record_stat(self._by_name[key])
            if not self._network_disabled:
                profile = self._resolve_by_name(first_name, last, fraktion)
                # Only cache when the API answered (avoid poisoning the cache
                # with transient network failures).
                if profile is not None or not self._call_failed:
                    self._by_name[key] = profile
                    self._dirty = True
                return self._record_stat(profile)

        return self._record_stat(None)

    def _record_stat(self, profile: dict[str, Any] | None) -> dict[str, Any] | None:
        if profile is None:
            self.stats["unresolved"] += 1
        else:
            self.stats[profile.get("match", "name")] = self.stats.get(profile.get("match", "name"), 0) + 1
        return profile


def _main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Resolve a speaker to an abgeordnetenwatch profile.")
    parser.add_argument("--ext-id", help="Bundestagsverwaltung speaker id (redner id).")
    parser.add_argument("--first-name")
    parser.add_argument("--last-name")
    parser.add_argument("--fraktion")
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()

    resolver = AbgeordnetenwatchResolver(cache_path=args.cache)
    profile = resolver.resolve(
        ext_id=args.ext_id,
        first_name=args.first_name,
        last_name=args.last_name,
        fraktion=args.fraktion,
    )
    resolver.save()
    print(json.dumps(profile, ensure_ascii=False, indent=2))
    print(json.dumps(resolver.stats, ensure_ascii=False), file=__import__("sys").stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
