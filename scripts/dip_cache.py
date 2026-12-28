"""Cross-run caches of DIP answers that cost requests (owner decisions
2026-10-23, docs/plans/a3-pilot.md): DIP stops answering after about a hundred
requests in a window, so a restarted backfill must not pay again for what an
earlier run fetched.

- ``data/dip-vorgang-drucksachen-cache.json``: a Vorgang's Drucksache positions,
  kept only for a Vorgang met in a sitting of a closed Wahlperiode (one before
  the catalog's newest), with no expiry. A current-Wahlperiode Vorgang is still
  extended by DIP, so it is cached within one build only.
- ``data/dip-person-cache.json``: a /person record, served to a build for
  PERSON_MAX_AGE_DAYS from its fetch, then fetched again when a build needs it.
  An expired record stays in the file until a new answer replaces it: the store
  gate rebuilds the MdB roster from this file (``validate_store_gate.cached_roster``).
  Only successful fetches are cached (D5).

Both files are saved after every sitting, so a run stopped part-way keeps what
it fetched. An unreadable file is an empty cache, never an error.

A third source is only read here: ``data/dip-bulk/wp<N>/drucksachen-*.json``, the
Drucksache positions ``prefetch_dip_bulk`` staged for a whole Wahlperiode.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import validate_dip_protocol as dip
from stable_ids import document_id, document_issuer, document_number, key_text

VORGANG_FILENAME = "dip-vorgang-drucksachen-cache.json"
PERSON_FILENAME = "dip-person-cache.json"
BULK_DIRNAME = "dip-bulk"
PERSON_MAX_AGE_DAYS = 30
_STAMP = "%Y-%m-%dT%H:%M:%SZ"


def _read(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        print(f"warning: ignoring the unreadable DIP cache {path}: {exc}", file=sys.stderr)
        return {}
    return payload if isinstance(payload, dict) else {}


def stored_vorgaenge(output_dir: Path) -> dict[str, dict[str, Any]]:
    """Every Vorgang the cache file holds, those of the newest Wahlperiode included: for an offline
    replay, which can ask for nothing newer (``DipCache.load`` serves an online run)."""
    vorgaenge = _read(output_dir / "data" / VORGANG_FILENAME).get("vorgaenge")
    return vorgaenge if isinstance(vorgaenge, dict) else {}


def bulk_chunks(folder: Path) -> list[Path]:
    """The staged lists of one Wahlperiode's ``folder``, without the open list of a
    month that has a dated one: ``prefetch_dip_bulk`` stages the newest month
    without an end, asks for it again once a later month has a sitting, and leaves
    the open file there."""
    paths = sorted(folder.glob("drucksachen-*.json"))
    dated = {path.name.partition("_")[0] for path in paths if not path.name.endswith("_open.json")}
    return [path for path in paths if not (path.name.endswith("_open.json") and path.name.partition("_")[0] in dated)]


def _bulk_drucksachen(bulk_dir: Path) -> Iterator[dict[str, Any]]:
    """The Drucksache of every staged position, in ``compact_drucksache_position``'s shape.
    An open list counts up to the first day of the next list only: a run DIP stopped at
    the turn of a month leaves two open ones, and the newer one knows its days better."""
    for folder in sorted(bulk_dir.glob("wp*")):
        paths = bulk_chunks(folder)
        starts = sorted(_chunk_start(path) for path in paths)
        for path in paths:
            later = [start for start in starts if start > _chunk_start(path)] if path.name.endswith("_open.json") else []
            for position in _read(path).get("positions") or []:
                if not later or str(position.get("datum") or "") < later[0]:
                    yield position.get("compact") or {}


def _chunk_start(path: Path) -> str:
    """The first day a staged list covers, empty for the oldest, which has none."""
    start = path.name.removeprefix("drucksachen-").partition("_")[0]
    return "" if start == "open" else start


def listed_wahlperioden(bulk_dir: Path, *, complete: bool = False) -> set[int]:
    """The Wahlperioden with at least one staged list; ``complete``, only those whose
    prefetch once staged them all (it then writes ``vorgaenge.json``)."""
    return {int(folder.name[2:]) for folder in bulk_dir.glob("wp*")
            if folder.name[2:].isdigit() and bulk_chunks(folder) and (not complete or (folder / "vorgaenge.json").is_file())}


def bulk_drucksache_values(bulk_dir: Path, wanted: Collection[str]) -> dict[str, dict[str, set[str]]]:
    """What the staged lists say about the Drucksachen with the ``documents`` ids
    ``wanted``: per id every distinct ``drucksachetyp``, ``datum`` and ``titel``.
    A Drucksache has one position per Vorgang that cites it, and DIP can word its
    title after the Vorgang, so a set may hold several."""
    found: dict[str, dict[str, set[str]]] = {}
    for drucksache in _bulk_drucksachen(bulk_dir):
        issuer = document_issuer(drucksache.get("herausgeber"), drucksache.get("url"))
        number = document_number(drucksache.get("dokumentnummer"), issuer)
        key = document_id(issuer, number) if number else None
        if key in wanted:
            values = found.setdefault(key, {"drucksachetyp": set(), "datum": set(), "titel": set()})
            for field_name, seen in values.items():
                text = key_text(drucksache.get(field_name))
                if text:
                    seen.add(text)
    return found


def bulk_vorgang_drucksachen(bulk_dir: Path, wanted: Collection[str]) -> dict[str, list[dict[str, Any]]]:
    """The Drucksachen the staged lists give the Vorgang ids ``wanted``, oldest
    first."""
    found: dict[str, list[dict[str, Any]]] = {}
    for drucksache in _bulk_drucksachen(bulk_dir):
        vorgang_id = str(drucksache.get("vorgang_id") or "")
        if vorgang_id in wanted:
            found.setdefault(vorgang_id, []).append(drucksache)
    for drucksachen in found.values():
        drucksachen.sort(key=lambda drucksache: str(drucksache.get("datum") or ""))
    return found


@dataclass
class DipCache:
    output_dir: Path
    newest_wahlperiode: int | None
    now: datetime
    #: Vorgang id -> {"wahlperiode": int | None, "drucksachen": [...]}, the
    #: ``vorgang_drucksachen_cache`` of enrich_with_api.
    vorgang_drucksachen: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: DIP person id -> /person record, the ``person_cache`` of enrich_with_api.
    persons: dict[str, dict[str, Any]] = field(default_factory=dict)
    person_fetched_at: dict[str, str] = field(default_factory=dict)
    #: The file's entries past PERSON_MAX_AGE_DAYS: never served, only written back.
    expired_persons: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, output_dir: Path, *, newest_wahlperiode: int | None, now: datetime | None = None) -> "DipCache":
        cache = cls(output_dir, newest_wahlperiode, now or datetime.now(timezone.utc))
        vorgaenge = _read(output_dir / "data" / VORGANG_FILENAME).get("vorgaenge")
        if isinstance(vorgaenge, dict):
            cache.vorgang_drucksachen.update(
                (str(key), value) for key, value in vorgaenge.items() if cache._closed(value)
            )
        persons = _read(output_dir / "data" / PERSON_FILENAME).get("persons")
        for person_id, entry in (persons or {}).items() if isinstance(persons, dict) else ():
            try:
                fetched = datetime.strptime(entry["fetched_at"], _STAMP).replace(tzinfo=timezone.utc)
            except (KeyError, TypeError, ValueError):
                continue
            if not isinstance(entry.get("record"), dict):
                continue
            if cache.now - fetched > timedelta(days=PERSON_MAX_AGE_DAYS):
                cache.expired_persons[str(person_id)] = {"fetched_at": entry["fetched_at"], "record": entry["record"]}
            else:
                cache.persons[str(person_id)] = entry["record"]
                cache.person_fetched_at[str(person_id)] = entry["fetched_at"]
        return cache

    def _closed(self, entry: Any) -> bool:
        wahlperiode = entry.get("wahlperiode") if isinstance(entry, dict) else None
        return (
            isinstance(wahlperiode, int)
            and self.newest_wahlperiode is not None
            and wahlperiode < self.newest_wahlperiode
            and isinstance(entry.get("drucksachen"), list)
        )

    def save(self) -> None:
        """Write both files atomically. A failed write warns and leaves the run
        going: a cache must never end the build it serves."""
        stamp = self.now.strftime(_STAMP)
        for person_id in self.persons:
            self.person_fetched_at.setdefault(person_id, stamp)
        payloads = {
            VORGANG_FILENAME: {
                "version": 1,
                "vorgaenge": {key: value for key, value in self.vorgang_drucksachen.items() if self._closed(value)},
            },
            PERSON_FILENAME: {
                "version": 1,
                "persons": self.expired_persons | {
                    person_id: {"fetched_at": self.person_fetched_at[person_id], "record": record}
                    for person_id, record in self.persons.items()
                },
            },
        }
        for name, payload in payloads.items():
            try:
                dip.write_text_atomic(self.output_dir / "data" / name, json.dumps(payload, ensure_ascii=False) + "\n")
            except OSError as exc:
                print(f"warning: could not save the DIP cache {name}: {exc}", file=sys.stderr)
