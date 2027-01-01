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
  Only successful fetches are cached (D5). ``lists`` names the persons of each
  Wahlperiode whose whole list was fetched; for PERSON_LIST_MAX_AGE_HOURS the
  roster is answered from it (``PersonLists``).

Both files are saved after every sitting, so a run stopped part-way keeps what
it fetched. An unreadable file is an empty cache, never an error.

A third source is only read here: ``data/dip-bulk/wp<N>/drucksachen-*.json``, the
Drucksache positions ``prefetch_dip_bulk`` staged for a whole Wahlperiode.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Collection, Iterable, Iterator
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
#: Long enough for a second run on the same day, too short for the daily job of the next.
PERSON_LIST_MAX_AGE_HOURS = 20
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


def bulk_drucksache_values(bulk_dir: Path, wanted: Collection[str]) -> dict[str, dict[str, set[Any]]]:
    """What the staged lists say about the Drucksachen with the ``documents`` ids
    ``wanted``: per id every distinct ``drucksachetyp``, ``datum``, ``titel`` and
    ``url``, and every distinct tuple of ``urheber``.
    A Drucksache has one position per Vorgang that cites it, and DIP can word its
    title after the Vorgang, so a set may hold several."""
    found: dict[str, dict[str, set[Any]]] = {}
    for drucksache in _bulk_drucksachen(bulk_dir):
        issuer = document_issuer(drucksache.get("herausgeber"), drucksache.get("url"))
        number = document_number(drucksache.get("dokumentnummer"), issuer)
        key = document_id(issuer, number) if number else None
        if key in wanted:
            values = found.setdefault(key, {"drucksachetyp": set(), "datum": set(), "titel": set(), "url": set(), "urheber": set()})
            for field_name in ("drucksachetyp", "datum", "titel", "url"):
                text = key_text(drucksache.get(field_name))
                if text:
                    values[field_name].add(text)
            if drucksache.get("urheber"):
                values["urheber"].add(tuple(drucksache["urheber"]))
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
    #: Wahlperiode -> {"fetched_at": …, "ids": [...]}: whom DIP's whole list of it named.
    person_lists: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, output_dir: Path, *, newest_wahlperiode: int | None, now: datetime | None = None) -> "DipCache":
        cache = cls(output_dir, newest_wahlperiode, now or datetime.now(timezone.utc))
        vorgaenge = _read(output_dir / "data" / VORGANG_FILENAME).get("vorgaenge")
        if isinstance(vorgaenge, dict):
            cache.vorgang_drucksachen.update(
                (str(key), value) for key, value in vorgaenge.items() if cache._closed(value)
            )
        person_file = _read(output_dir / "data" / PERSON_FILENAME)
        lists = person_file.get("lists")
        cache.person_lists.update(lists if isinstance(lists, dict) else {})
        persons = person_file.get("persons")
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

    def person_list(self, wahlperiode: int) -> list[dict[str, Any]] | None:
        """The persons DIP listed for the Wahlperiode less than PERSON_LIST_MAX_AGE_HOURS ago,
        or None when the list has to be fetched."""
        try:
            entry = self.person_lists[str(wahlperiode)]
            fetched = datetime.strptime(entry["fetched_at"], _STAMP).replace(tzinfo=timezone.utc)
            if self.now - fetched < timedelta(hours=PERSON_LIST_MAX_AGE_HOURS):
                return [self.persons[person_id] for person_id in entry["ids"]]
        except (KeyError, TypeError, ValueError):
            pass
        return None

    def keep_person_list(self, wahlperiode: int, records: Iterable[dict[str, Any]]) -> None:
        """Take DIP's whole list of the Wahlperiode, each person as fetched now."""
        stamp = self.now.strftime(_STAMP)
        listed = {str(record["id"]): record for record in records if record.get("id")}
        self.persons.update(listed)
        self.person_fetched_at.update(dict.fromkeys(listed, stamp))
        self.person_lists[str(wahlperiode)] = {"fetched_at": stamp, "ids": list(listed)}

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
                "lists": self.person_lists,
            },
        }
        for name, payload in payloads.items():
            try:
                dip.write_text_atomic(self.output_dir / "data" / name, json.dumps(payload, ensure_ascii=False) + "\n")
            except OSError as exc:
                print(f"warning: could not save the DIP cache {name}: {exc}", file=sys.stderr)


class BulkListError(dip.DipError):
    """A bulk list that cannot be trusted: a count that does not add up, or a
    Wahlperiode ``prefetch_dip_bulk`` does not serve."""


def counted_list(
    client: Any, path: str, params: dict[str, Any], *, below: int | None = None
) -> tuple[list[dict[str, Any]], int]:
    """Every document of a cursor-paged list and DIP's count, raising unless the
    distinct ids equal the count, and after the first page when the count is not
    ``below`` the given bound."""
    params = dict(params)
    documents: list[dict[str, Any]] = []
    num_found: int | None = None
    previous_cursor = None
    while True:
        page = client.get_json(path, params)
        batch = page.get("documents") or [] if isinstance(page, dict) else None
        if not isinstance(batch, list) or not all(isinstance(d, dict) for d in batch):
            raise dip.DipError(f"DIP API returned an unexpected body for {path}: {str(page)[:200]}")
        documents.extend(batch)
        num_found = dip.page_count(page) if dip.page_count(page) is not None else num_found
        if below is not None and (num_found is None or num_found >= below):
            raise BulkListError(f"DIP counts {num_found} documents for {path} {params}, not fewer than {below}")
        below = None
        cursor = page.get("cursor")
        if not batch or not cursor or cursor == previous_cursor or dip.holds_all(documents, num_found):
            break
        previous_cursor = cursor
        params["cursor"] = cursor
    distinct = len({str(d.get("id")) for d in documents})
    if num_found is None or distinct != num_found:
        raise BulkListError(f"DIP listed {distinct} distinct documents for {path} {params}, not {num_found}")
    return documents, num_found


@dataclass
class PersonLists:
    """The /person lists an online build makes its roster of (``build_site.ingest_mdb_roster``),
    each saved as soon as it is there: from the cache when fetched today and DIP still counts as
    many persons, else from DIP."""
    client: dip.ApiClient
    cache: DipCache

    def list_all(self, path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        wahlperiode = params["f.wahlperiode"]
        persons = self.cache.person_list(wahlperiode)
        if persons is not None:
            page = self.client.get_json(path, dict(params))
            if not isinstance(page, dict) or dip.page_count(page) != len(persons):
                persons = None
        if persons is None:
            persons, _ = counted_list(self.client, path, params)
            self.cache.keep_person_list(wahlperiode, persons)
            self.cache.save()
        return persons
