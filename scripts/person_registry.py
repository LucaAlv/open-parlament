"""Durable issued person keys, source records, occurrence bindings and corrections.

This module alone names the tables ``person_records``, ``person_bindings`` and
``person_aliases`` in SQL (tests/test_code_rules.py). ``reconcile`` writes them, and
``mps.person_id``, the answer copied to each current record. ``bindings``,
``record_evidence``, ``roster_records``, ``former_records`` and ``moved_keys`` read
them. What a page, the export or a Fakt asks about a Person stands in ``persons.py``."""
from __future__ import annotations

import hashlib
import itertools
import json
import errno
import fcntl
import os
import stat
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from types import MappingProxyType
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit
import derive
import abgeordnetenwatch as aw
from stable_ids import canonical_dip_person_id, key_prefix, stable_key

CORRECTIONS_PATH = Path(__file__).with_name("person_corrections.json")
REGISTRY_TABLES = ("persons", "person_aliases", "person_records", "person_bindings")
#: A person key is a page file name: URL-safe, never starting with a dot.
PERSON_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
OWN_ID_RE = re.compile(r"(?:xml|dip):[0-9]+")
#: File stems under abgeordnete/ that belong to the site, not to a person.
RESERVED_PERSON_KEYS = frozenset({"index"})


def valid_person_key(key: Any) -> bool:
    """A key that can name its own page file under abgeordnete/."""
    return isinstance(key, str) and bool(PERSON_KEY_RE.fullmatch(key)) and key.casefold() not in RESERVED_PERSON_KEYS
#: aw_match value of a partition record: its profile is never a trusted join key.
PARTITIONED = "partitioned"
#: aw_match value of a record whose occurrences name two trusted abgeordnetenwatch ids.
AW_CONFLICT = "conflicting"

class RegistryError(ValueError):
    pass

def sync(path: Path) -> None:
    """Wait until a file, or the names in a directory, would outlast a power cut."""
    handle = os.open(path, os.O_RDONLY)
    try:
        if sys.platform == "darwin":  # os.fsync there leaves the data in the drive's cache
            try:
                fcntl.fcntl(handle, fcntl.F_FULLFSYNC)
                return
            except OSError as exc:  # some file systems, network shares among them, only know the plain sync
                if exc.errno not in (errno.ENOTSUP, errno.EINVAL, errno.ENOTTY):
                    raise
        os.fsync(handle)
    finally:
        os.close(handle)


def private_dir(database_path: Path) -> Path:
    """Where a store's writer lock and staged copies live: never in a published
    tree. A store in ``OUTPUT/data/`` is published with OUTPUT, so its private
    directory is ``.OUTPUT.private`` beside OUTPUT; any other store gets
    ``.STORE.private`` in its own directory. The ``data`` rule is a path
    convention: any store whose directory is named ``data`` follows it, and a
    ``data`` directly under the filesystem root has no OUTPUT to sit beside, so
    that store keeps its private directory in its own directory. Derived from
    the resolved path, so every spelling of one store (a symlink, ``..``) names
    one lock."""
    store = database_path.resolve()
    if store.parent.name == "data":
        root = store.parent.parent
        if root.parent != root:
            return root.parent / f".{root.name}.private"
    return store.parent / f".{store.name}.private"


def _euid() -> int:
    return os.geteuid()


def ensure_private_dir(path: Path) -> Path:
    """A private directory that is safe to write and sweep: a real directory
    this user owns that no one else can write. Created (0700) when absent; an
    existing one with any group or other bits is repaired to 0700 (the staged
    copies' names are not listed to others either), and refused only when write
    bits stay (a file system that keeps no POSIX modes). A symlink, a
    non-directory or a foreign owner is refused before anything is created,
    written or swept there, so a directory planted in a shared tree cannot
    redirect the sweeps. ``OSError`` for a failed creation (errno kept) and
    ``PermissionError`` for a refusal, so every caller's ``OSError`` path
    applies."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.mkdir(path, 0o700)
            except FileExistsError:
                pass
        except OSError as exc:
            raise OSError(exc.errno, (
                f"{path}: the private directory for staged stores and the writer lock could not be created "
                f"({exc.strerror}); its parent must be writable and on the store's file system (docs/stable-ids.md)"
            )) from exc
        info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise PermissionError(f"{path} is a symbolic link, not a private directory; remove it and rerun")
    if not stat.S_ISDIR(info.st_mode):
        raise PermissionError(f"{path} is not a directory; remove it and rerun")
    if info.st_uid != _euid():
        raise PermissionError(f"{path} is owned by uid {info.st_uid}, not this user; remove it and rerun")
    if info.st_mode & 0o077:
        os.chmod(path, 0o700)
        info = os.lstat(path)
        if info.st_mode & 0o022:
            raise PermissionError(
                f"{path} is writable by group or others and its mode cannot be changed "
                "(a file system without POSIX modes, such as some bind mounts, is not supported; docs/stable-ids.md)"
            )
    return path


def writer_lock_path(database_path: Path) -> Path:
    return private_dir(database_path) / f"{database_path.resolve().name}.writer.lock"


@contextmanager
def exclusive_lock(path: Path, busy: str) -> Iterator[None]:
    """Holds ``path``, a file in a private directory; RegistryError ``busy`` while
    someone else does. The kernel releases this nonblocking lock even when its
    holder crashes. The file is never removed: flock belongs to its inode."""
    ensure_private_dir(path.parent)
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RegistryError(busy) from exc
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


@contextmanager
def writer_lock(database_path: Path) -> Iterator[None]:
    """The one writer of a store (``exclusive_lock``)."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    path = writer_lock_path(database_path)
    with exclusive_lock(path, f"Another writer holds {path}; retry after that rebuild finishes"):
        yield


def initialize(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS persons (
      id TEXT PRIMARY KEY NOT NULL, ordinal INTEGER NOT NULL UNIQUE);
    CREATE TABLE IF NOT EXISTS person_aliases (
      id TEXT PRIMARY KEY NOT NULL REFERENCES persons(id),
      person_id TEXT NOT NULL REFERENCES persons(id));
    -- home_person_id is the durable owner (issued key, hard-ID and reviewed
    -- merges through its aliases); person_id is the current person, which
    -- reconcile may move to a namesake's person by a guess it recomputes.
    CREATE TABLE IF NOT EXISTS person_records (
      id TEXT PRIMARY KEY NOT NULL, identity_key TEXT NOT NULL UNIQUE,
      person_id TEXT NOT NULL REFERENCES persons(id), evidence_json TEXT NOT NULL,
      partition TEXT, home_person_id TEXT NOT NULL REFERENCES persons(id));
    CREATE TABLE IF NOT EXISTS person_bindings (
      id TEXT PRIMARY KEY NOT NULL,
      record_id TEXT NOT NULL REFERENCES person_records(id),
      person_id TEXT NOT NULL REFERENCES persons(id));
    CREATE INDEX IF NOT EXISTS idx_persons_folded ON persons(lower(id));
    CREATE INDEX IF NOT EXISTS idx_person_records_person ON person_records(person_id);
    CREATE INDEX IF NOT EXISTS idx_person_bindings_record ON person_bindings(record_id);
    CREATE INDEX IF NOT EXISTS idx_person_bindings_person ON person_bindings(person_id);
    """)

def corrections() -> dict[str, Any]:
    return _load_corrections(CORRECTIONS_PATH)


@lru_cache(maxsize=8)
def _load_corrections(path: Path) -> dict[str, Any]:
    """Read once per process: a build is one process, and bind() asks for the
    corrections on every occurrence. An unreadable file is not cached."""
    try:
        content = path.read_bytes()
        data = json.loads(content.decode("utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("expected a version 1 object")
        for name in ("partitions", "assignments", "merges", "splits", "dip_successors", "same_person"):
            if not isinstance(data.get(name), list):
                raise ValueError(f"{name} must be an array")
        # Records placed on another person (occurrence assignments, splits) are
        # disabled until their redesign (TODOS.md "Reviewed reassignment of a
        # source record"); a partition or a merge covers today's corrections.
        for name in ("assignments", "splits"):
            if data[name]:
                raise ValueError(f"{name} are disabled until the placed-record redesign; use a partition or a merge")
        required = {"partitions": ("xml_redner_id", "labels"), "merges": ("persons",)}
        for kind, fields in required.items():
            for index, item in enumerate(data[kind]):
                if not isinstance(item, dict) or any(field not in item for field in fields):
                    raise ValueError(f"{kind}[{index}] requires {', '.join(fields)}")
        def text(value, what):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{what} must be a nonempty string")
            return value

        def texts(value, what):
            if not isinstance(value, list) or not value:
                raise ValueError(f"{what} must be a nonempty array of strings")
            for item in value:
                text(item, what)

        partitioned_ids = set()
        own_id_owners: dict[str, str] = {}
        for partition in data["partitions"]:
            xml_id = text(partition["xml_redner_id"], "partition xml_redner_id")
            if xml_id in partitioned_ids:
                raise ValueError(f"Redner-ID {xml_id} is partitioned twice; use one entry")
            partitioned_ids.add(xml_id)
            if not isinstance(partition["labels"], dict) or not partition["labels"]:
                raise ValueError("partition labels must be a nonempty name-to-owner object")
            owner_of_name: dict[str, str] = {}
            for label, owner in partition["labels"].items():
                text(owner, f"partition owner of {label!r}")
                name = _normalized_mp_name(label)
                if owner_of_name.setdefault(name, owner) != owner:
                    raise ValueError(f"partition labels for {name!r} name two owners")
            # Consumers read the normalised object, so null and [] are refused here.
            occurrences = partition.setdefault("occurrences", {})
            if not isinstance(occurrences, dict):
                raise ValueError("partition occurrences must be an object")
            if partition.get("profile_owner") is not None:
                if text(partition["profile_owner"], "partition profile_owner") not in owner_of_name.values():
                    raise ValueError(f"partition profile_owner {partition['profile_owner']!r} is not one of its label owners")
            own_ids = partition.setdefault("own_ids", {})
            if not isinstance(own_ids, dict):
                raise ValueError("partition own_ids must be an object")
            for owner, own_id in own_ids.items():
                if owner not in owner_of_name.values():
                    raise ValueError(f"partition own_ids owner {owner!r} is not one of its label owners")
                if not OWN_ID_RE.fullmatch(text(own_id, f"own id of partition owner {owner!r}")):
                    raise ValueError(f"own id {own_id!r} of partition owner {owner!r} must read xml:<Redner-ID> or dip:<DIP id>")
                # The roster and the page link read a DIP id in canonical form: "dip:007"
                # would join "7", and "dip:0" no row at all.
                if own_id.startswith("dip:") and canonical_dip_person_id(own_id[4:]) != own_id[4:]:
                    raise ValueError(f"own id {own_id!r} of partition owner {owner!r} is not a canonical DIP id")
            # The holder: the owner whose own id is this Redner-ID, an MdB's own id the
            # source also printed for someone else. Its record keeps the id and the
            # profile; every other owner leaves under an id of their own, so no
            # partition record stands beside the holder's live one.
            holders = sorted(owner for owner, own_id in own_ids.items() if own_id == derive.xml_key(xml_id))
            if len(holders) > 1:
                raise ValueError(f"Redner-ID {xml_id} names two holders ({', '.join(holders)}); one person holds an id")
            partition["holder"] = holders[0] if holders else None
            if partition["holder"]:
                for owner in sorted(set(owner_of_name.values()) - set(own_ids)):
                    raise ValueError(f"owner {owner!r} of Redner-ID {xml_id} needs an own id beside its holder {partition['holder']!r}")
                if partition.get("profile_owner") is None:
                    partition["profile_owner"] = partition["holder"]
                if partition["profile_owner"] != partition["holder"]:
                    raise ValueError(f"Redner-ID {xml_id}: the profile owner {partition['profile_owner']!r} is not its holder {partition['holder']!r}")
            # One own id names one reviewed person's record, whichever entry names it.
            for owner, own_id in own_ids.items():
                if own_id in own_id_owners:
                    raise ValueError(f"own id {own_id} is named twice ({own_id_owners[own_id]} and owner {owner!r} of "
                                     f"Redner-ID {xml_id}); one record holds one person")
                own_id_owners[own_id] = f"owner {owner!r} of Redner-ID {xml_id}"
            # The profile owner keeps the trusted profile, so mp_identity keys its record
            # aw:N; with a DIP id that record collides with the roster's dip:N row
            # (mps.dip_person_id is UNIQUE).
            profile_own_id = own_ids.get(partition.get("profile_owner"))
            if profile_own_id and profile_own_id.startswith("dip:"):
                raise ValueError(f"own id {profile_own_id} of partition owner {partition['profile_owner']!r} is a DIP id, "
                                 f"but {partition['profile_owner']!r} is the profile owner of Redner-ID {xml_id}")
            for key, reviewed in occurrences.items():
                if not isinstance(reviewed, dict):
                    raise ValueError(f"partition occurrence {key!r} must be an object")
                text(reviewed.get("display_name"), f"display_name of partition occurrence {key!r}")
        for merge_ in data["merges"]:
            texts(merge_["persons"], "merge persons")
            if merge_.get("survivor") is not None:
                text(merge_["survivor"], "merge survivor")
        # Read on every bind (dip_successors): built once here, read-only for the callers.
        data["successor_of"] = MappingProxyType(_validate_dip_successors(data["dip_successors"], text))
        # corrected_speaker replaces a shared id once: an own id that is itself
        # shared would land on a partition its printed name was never reviewed for.
        # A holder's own id is its partition's own Redner-ID, reviewed right there.
        for partition in data["partitions"]:
            for owner, own_id in partition["own_ids"].items():
                if own_id.startswith("xml:") and own_id[4:] in partitioned_ids and owner != partition["holder"]:
                    raise ValueError(f"own id {own_id} of partition owner {owner!r} is itself partitioned")
        data["same_person_of"] = MappingProxyType(
            _validate_same_person(data["same_person"], text, texts, partitioned_ids, data["successor_of"]))
        # What this process applies, for a cache of anything made with it (data_export).
        data["sha256"] = hashlib.sha256(content).hexdigest()
        return data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RegistryError(f"Unreadable person corrections {path}: {exc}") from exc

_SUCCESSOR_FIELDS = {"dip_person_id", "successor", "evidence", "reviewed"}
_REVIEWED_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _require_review_date(reviewed: str, entry: str) -> None:
    try:
        if not _REVIEWED_DATE.fullmatch(reviewed):
            raise ValueError
        date.fromisoformat(reviewed)
    except ValueError:
        raise ValueError(f"{entry} reviewed must read YYYY-MM-DD") from None


def _validate_dip_successors(entries: list[Any], text: Any) -> dict[str, str]:
    """A second DIP person record names its successor, the record that speaks for
    the person: both ids in the canonical form, no self-successor, no duplicate, no
    chain (so no cycle). Returns the map superseded id -> successor."""
    successor_of: dict[str, str] = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != _SUCCESSOR_FIELDS:
            raise ValueError(f"dip_successors[{index}] requires exactly {', '.join(sorted(_SUCCESSOR_FIELDS))}")
        old, new = (text(entry[field], f"dip_successors[{index}] {field}") for field in ("dip_person_id", "successor"))
        for value in (old, new):
            if canonical_dip_person_id(value) != value:
                raise ValueError(f"dip_successors[{index}]: DIP id {value!r} is not in canonical form")
        text(entry["evidence"], f"dip_successors[{index}] evidence")
        _require_review_date(text(entry["reviewed"], f"dip_successors[{index}] reviewed"), f"dip_successors[{index}]")
        if old == new:
            raise ValueError(f"dip_successors[{index}]: DIP id {old} cannot succeed itself")
        if old in successor_of:
            raise ValueError(f"DIP id {old} is listed twice in dip_successors; use one entry")
        successor_of[old] = new
    for old, new in successor_of.items():
        if new in successor_of:
            raise ValueError(f"dip_successors: successor {new} of DIP id {old} is itself superseded; name the last record")
    return successor_of


_SAME_PERSON_FIELDS = {"ids", "evidence", "reviewed"}


def _validate_same_person(entries: list[Any], text: Any, texts: Any, partitioned_ids: set[str],
                          successor_of: Mapping[str, str]) -> dict[str, str]:
    """Ids the sources give one person: each id in one entry, at most one DIP id
    per entry (a second DIP record is a ``dip_successors`` matter), no Redner-ID
    under partition (its printed names decide) and no superseded DIP id (it reads
    as its successor's). Returns the map id -> the entry's first id."""
    first_of: dict[str, str] = {}
    for index, entry in enumerate(entries):
        where = f"same_person[{index}]"
        if not isinstance(entry, dict) or set(entry) != _SAME_PERSON_FIELDS:
            raise ValueError(f"{where} requires exactly {', '.join(sorted(_SAME_PERSON_FIELDS))}")
        texts(entry["ids"], "same_person ids")
        if len(entry["ids"]) < 2:
            raise ValueError(f"{where} names fewer than two ids")
        text(entry["evidence"], f"{where} evidence")
        _require_review_date(text(entry["reviewed"], f"{where} reviewed"), where)
        for own_id in entry["ids"]:
            if not OWN_ID_RE.fullmatch(own_id):
                raise ValueError(f"{where} id {own_id!r} must read xml:<Redner-ID> or dip:<DIP id>")
            kind, _, value = own_id.partition(":")
            if kind == "xml" and value in partitioned_ids:
                raise ValueError(f"{where}: Redner-ID {value} is partitioned; its printed names decide who it is")
            if kind == "xml" and value != str(int(value)):
                raise ValueError(f"{where}: {own_id} is not a canonical Redner-ID")
            if kind == "dip" and canonical_dip_person_id(value) != value:
                raise ValueError(f"{where}: {own_id} is not a canonical DIP id")
            if kind == "dip" and value in successor_of:
                raise ValueError(f"{where}: DIP id {value} is superseded; name its successor")
            if own_id in first_of:
                raise ValueError(f"{own_id} is listed twice in same_person; one entry names a person's ids")
            first_of[own_id] = entry["ids"][0]
        if sum(own_id.startswith("dip:") for own_id in entry["ids"]) > 1:
            raise ValueError(f"{where} names two DIP ids; a re-issued DIP record is a dip_successors entry")
    return first_of


def same_person() -> Mapping[str, str]:
    """Reviewed ids of one person (scripts/person_corrections.json): id -> the
    entry's first id. Built once per corrections file."""
    return corrections()["same_person_of"]


def dip_successors() -> Mapping[str, str]:
    """Second DIP person records (scripts/person_corrections.json): superseded id ->
    the record that speaks for the same person, which for an MdB is the roster's,
    even when DIP issued the office record later. Built once per corrections file."""
    return corrections()["successor_of"]


def current_dip_person_id(value: Any) -> str | None:
    """A DIP person id in canonical form, a superseded id replaced by its successor."""
    canonical = canonical_dip_person_id(value)
    return dip_successors().get(canonical, canonical) if canonical else None


def superseded_dip_person(evidence: dict[str, Any]) -> bool:
    """Whether another DIP record of the same person, its successor, speaks for the
    person, so this one grants no page and joins no one."""
    return canonical_dip_person_id(evidence.get("dip_person_id")) in dip_successors()


def roster_member(evidence: dict[str, Any]) -> bool:
    """A former or current roster (DIP person) record, the evidence that gives a
    person a page and lets a stale record join its speaker: not vacated (the
    source said the evidence was someone else's) and not superseded."""
    return bool((evidence.get("ever_mdb") or evidence.get("is_mdb")) and not evidence.get("vacated")
                and not superseded_dip_person(evidence))


def corrected_speaker(speaker: dict[str, Any], protocol_id: Any, rede_id: Any) -> dict[str, Any]:
    speaker = dict(speaker)
    for partition in corrections()["partitions"]:
        if derive.first_redner_id(speaker.get("xml_redner_id")) == partition["xml_redner_id"]:
            reviewed = partition["occurrences"].get(f"{protocol_id}/{rede_id}")
            if reviewed:
                speaker["display_name"] = reviewed["display_name"]
            name = _normalized_mp_name(speaker.get("display_name"))
            owner = next((owner for label, owner in partition["labels"].items() if _normalized_mp_name(label) == name), None)
            profile = speaker.get("abgeordnetenwatch") or {}
            if owner and partition.get("profile_owner") != owner and profile.get("match") == derive.TRUSTED_AW_MATCH:
                speaker["abgeordnetenwatch"] = {}
            # The reviewed owner holds an id of their own: the occurrence binds as
            # the source should have printed it, and partitions no further. A
            # person with no Redner-ID but this one is named by their DIP id. The
            # holder's own id is the one printed: the occurrence stays as it is.
            if owner is not None and owner == partition["holder"]:
                break
            if owner in partition["own_ids"]:
                kind, _, own_id = partition["own_ids"][owner].partition(":")
                speaker["xml_redner_id"] = own_id if kind == "xml" else None
                speaker["dip_person_id"] = own_id if kind == "dip" else None
                break
    return speaker


def on_shared_id(record: sqlite3.Row) -> bool:
    """A record keyed by a Redner-ID that is under review: what it folded together
    was more than one person, so no occurrence may stay on it. A held id's record
    is its holder's: only the other owners' occurrences leave it, under their own ids."""
    identity = record["identity_key"]
    return identity.startswith("xml:") and any(identity[4:] == partition["xml_redner_id"] and not partition["holder"]
                                               for partition in corrections()["partitions"])


def emptied_records(conn: sqlite3.Connection) -> dict[str, str]:
    """Record id -> the person its page address leads to now, for each record of a
    shared Redner-ID that this build left empty (no ``mps`` row): every name it
    printed last belongs to one reviewed owner, and one person holds that owner's
    records. A record that printed two people leads nowhere.

    Read off the corrections file on every call and never stored as an alias: an
    alias joins two persons for good, and a corrected entry could not part them."""
    partitions = {partition["xml_redner_id"]: partition for partition in corrections()["partitions"]}
    live = {row[0] for row in conn.execute("SELECT id FROM mps")}
    persons: dict[str, set[str]] = {}
    emptied = []
    homes = Counter()
    for record in conn.execute("SELECT * FROM person_records ORDER BY id"):
        evidence = {**json.loads(record["evidence_json"]), "partition": record["partition"]}
        homes[resolve(conn, record["home_person_id"])] += 1
        ids = _redner_ids(evidence)
        if record["id"] in live:
            for key in (record["identity_key"], *mp_keys(evidence)):
                persons.setdefault(key, set()).add(resolve(conn, record["person_id"]))
        elif len(ids) == 1 and ids <= partitions.keys():
            emptied.append((record, evidence, partitions[next(iter(ids))]))
    targets = {}
    for record, evidence, partition in emptied:
        owner_of = {_normalized_mp_name(label): owner for label, owner in partition["labels"].items()}
        owners = {owner_of.get(_normalized_mp_name(name)) for name, _ in _name_party_pairs(evidence)}
        if len(owners) != 1 or None in owners or homes[resolve(conn, record["home_person_id"])] > 1:
            continue
        [owner] = owners
        found = persons.get(partition["own_ids"].get(owner, f"partition:{partition['xml_redner_id']}:{owner}"), ())
        if len(found) == 1:
            [targets[record["id"]]] = found
    return targets


# --- Reading a settled registry ------------------------------------------------


class Binding(NamedTuple):
    record_id: str
    person_id: str


def _prefix_range(prefix: str) -> tuple[str, str]:
    """Bounds for ``id >= ? AND id < ?``: a prefix match the primary-key index can serve (LIKE cannot)."""
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


def bindings(conn: sqlite3.Connection, namespace: str | None = None) -> dict[str, Binding]:
    """Every bound source occurrence -> its record and its Person, those of an
    earlier build included; ``namespace`` (``stable_ids.key_prefix``: "speech",
    "contribution", "roster") gives one kind."""
    where, bounds = (" WHERE id >= ? AND id < ?", _prefix_range(key_prefix(namespace))) if namespace else ("", ())
    return {row[0]: Binding(row[1], row[2]) for row in conn.execute(f"SELECT id, record_id, person_id FROM person_bindings{where}", bounds)}


def record_evidence(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Record id -> its ``partition`` and ``evidence_json``, the columns ``mp_keys``
    and ``printed_names`` read beside those of the ``mps`` row."""
    return {row[0]: {"partition": row[1], "evidence_json": row[2]}
            for row in conn.execute("SELECT id, partition, evidence_json FROM person_records")}


def person_count(conn: sqlite3.Connection) -> int:
    """How many Persons hold a record, former ones included."""
    return conn.execute("SELECT COUNT(DISTINCT person_id) FROM person_records").fetchone()[0]


def roster_records(conn: sqlite3.Connection) -> dict[str, str]:
    """Record id -> Person, for every record that is or was DIP's of an MdB (``roster_member``)."""
    return {row[0]: row[1] for row in conn.execute("SELECT id, person_id, evidence_json FROM person_records")
            if roster_member(json.loads(row[2]))}


def former_records(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The records without an ``mps`` row that still speak for a Person, as rows
    like those of ``mps``, with their ``person_id``.

    Such a record is stale evidence. It speaks only for a person this build has no
    current record of, or as the biography a stale roster partner pools into its
    live person; for anyone else the source no longer supports its name, party or
    link key (docs/stable-ids.md). The emptied record of a shared Redner-ID speaks
    for nobody: each of its people has a person of their own, and its address
    redirects where it held one only."""
    current = dict(conn.execute("SELECT id, person_id FROM mps").fetchall())
    persons = set(current.values())
    emptied = emptied_records(conn)
    former = []
    for record in conn.execute("SELECT * FROM person_records ORDER BY id"):
        if record["id"] in current or record["id"] in emptied or on_shared_id(record):
            continue
        evidence = json.loads(record["evidence_json"])
        person_id = resolve(conn, record["person_id"])
        if person_id not in persons or is_stale_roster_partner(evidence):
            former.append({**evidence, "id": record["id"], "identity_key": record["identity_key"], "is_mdb": False,
                           "partition": record["partition"], "person_id": person_id})
    return former


def moved_keys(conn: sqlite3.Connection) -> dict[str, str]:
    """Every retired or moved person key -> the person its records are on now: first
    through the durable alias chain, then through the guess that may have moved that
    survivor's records, or to the reviewed owner an emptied record's occurrences
    went to."""
    emptied = emptied_records(conn)
    current = {resolve(conn, row["home_person_id"]): emptied.get(row["id"], row["person_id"])
               for row in conn.execute("SELECT id, home_person_id, person_id FROM person_records ORDER BY id")}
    moved = {}
    for row in conn.execute("SELECT id FROM person_aliases"):
        survivor = resolve(conn, row["id"])
        moved[row["id"]] = current.get(survivor, survivor)
    for home, person in current.items():
        if home != person:
            moved.setdefault(home, person)
    return moved


def redner_id_profile_reaches(speaker: dict[str, Any], protocol_id: Any, rede_id: Any) -> bool:
    """Whether a profile found for some speaker of this speaker's Redner-ID holds
    for this occurrence too: any speaker of an id nobody shares; under a shared
    id, only an occurrence whose printed (or reviewed) name is its reviewed profile
    owner's, and none where no profile owner is reviewed, since its speakers are
    different people. Read both for the occurrence a profile is taken from and
    the one it is copied to."""
    redner_id = derive.first_redner_id(speaker.get("xml_redner_id"))
    for partition in corrections()["partitions"]:
        if partition["xml_redner_id"] != redner_id:
            continue
        if partition.get("profile_owner") is None:
            return False
        reviewed = partition["occurrences"].get(f"{protocol_id}/{rede_id}") or {}
        name = _normalized_mp_name(reviewed.get("display_name") or speaker.get("display_name"))
        return any(owner == partition["profile_owner"] and _normalized_mp_name(label) == name
                   for label, owner in partition["labels"].items())
    return True

def partition_identity(identity: str, evidence: dict[str, Any]) -> str:
    for partition in corrections()["partitions"]:
        if derive.first_redner_id(evidence.get("xml_redner_id")) != partition["xml_redner_id"]:
            continue
        name = _normalized_mp_name(evidence.get("display_name"))
        choices = {owner for part, owner in partition["labels"].items() if _normalized_mp_name(part) == name}
        if len(choices) != 1:
            raise RegistryError(f"Shared Redner-ID {partition['xml_redner_id']}: review printed label {name!r} in {CORRECTIONS_PATH}")
        owner = next(iter(choices))
        if owner == partition["holder"]:
            return identity  # the holder's own record: no partition, its profile a join key as before
        # The contaminated ext_id profile cannot bridge these two partitions.
        evidence["aw_match"] = PARTITIONED
        evidence["partition"] = owner
        # Only the profile owner's partition keeps the shared profile (the same rule
        # corrected_speaker applies), whatever one occurrence happens to carry.
        evidence["profile_blocked"] = owner != partition.get("profile_owner")
        return f"partition:{partition['xml_redner_id']}:{owner}"
    return identity

def require_applied_partitions(conn: sqlite3.Connection) -> None:
    """Every partition the registry applied must still be in the corrections file.

    An applied partition is durable, but only the file carries its labels,
    reviewed occurrence names and profile owner, and the pages read the file,
    not the store. Without the entry the partition records keep their persons
    while both regain the shared profile, the reviewed names revert, and a new
    occurrence of the Redner-ID joins whichever record sorts first. So a removed
    entry is refused rather than half applied."""
    listed = {partition["xml_redner_id"] for partition in corrections()["partitions"]}
    missing: dict[str, set[str]] = {}
    for identity, person in conn.execute("SELECT identity_key, person_id FROM person_records WHERE partition IS NOT NULL"):
        xml_id = identity.split(":")[1]  # partition:{xml_redner_id}:{owner}
        if xml_id not in listed:
            missing.setdefault(xml_id, set()).add(resolve(conn, person))
    if missing:
        xml_id, persons = min(missing.items())
        raise RegistryError(
            f"Redner-ID {xml_id} is partitioned in this registry (persons {', '.join(sorted(persons))}) but has no entry in "
            f"{CORRECTIONS_PATH}; applied partitions are durable, so restore the entry. If its partitions are one person, keep "
            "the entry and add a reviewed merge of these persons; to drop the partition, remove the entry, move the store "
            "aside and run an online update with --enrich mp-roster (docs/stable-ids.md)")


def resolve(conn: sqlite3.Connection, person_id: str) -> str:
    seen = set()
    while True:
        if person_id in seen:
            raise RegistryError(f"Alias cycle at {person_id}")
        seen.add(person_id)
        row = conn.execute("SELECT person_id FROM person_aliases WHERE id = ?", (person_id,)).fetchone()
        if row is None:
            return person_id
        person_id = row[0]

def allocate(conn: sqlite3.Connection, preferred: str | None = None) -> str:
    if preferred is not None:
        if not valid_person_key(preferred):
            raise RegistryError(f"Invalid person key {preferred!r}; use a URL-safe filename key that is not a reserved page name")
        clash = conn.execute("SELECT id FROM persons WHERE lower(id) = lower(?) AND id != ?", (preferred, preferred)).fetchone()
        if clash:
            raise RegistryError(f"Person key {preferred!r} differs only by case from {clash[0]!r}; case-insensitive file systems would merge their pages")
    ordinal = conn.execute("SELECT COALESCE(MAX(ordinal), 0) + 1 FROM persons").fetchone()[0]
    key = preferred or f"p-{ordinal:06d}"
    while conn.execute("SELECT 1 FROM persons WHERE id = ?", (key,)).fetchone():
        if preferred:
            return resolve(conn, key)
        ordinal += 1
        key = f"p-{ordinal:06d}"
    conn.execute("INSERT INTO persons VALUES (?, ?)", (key, ordinal))
    return key

def _first_touch(conn: sqlite3.Connection, record_id: str, baseline: str | None = None) -> bool:
    """Mark a record as bound on this connection (a full build's live set, read
    by reconcile); True the first time. ``baseline`` is the evidence it had
    before this build touched it, kept so later decisions about the record do not
    depend on which occurrence was persisted first. The temp table is made on
    first use; any other SQLite error propagates (the rebuild then keeps the store)."""
    insert = "INSERT OR IGNORE INTO registry_touched VALUES (?, ?)"
    try:
        return conn.execute(insert, (record_id, baseline)).rowcount == 1
    except sqlite3.OperationalError as exc:
        if not _no_touched_table(exc):
            raise
        conn.execute("CREATE TEMP TABLE registry_touched (id TEXT PRIMARY KEY NOT NULL, baseline TEXT)")
        return conn.execute(insert, (record_id, baseline)).rowcount == 1


def _no_touched_table(exc: sqlite3.OperationalError) -> bool:
    """The one error that means "nothing was touched on this connection yet"."""
    return str(exc) == "no such table: registry_touched"


def _touched(conn: sqlite3.Connection, record_id: str) -> tuple[bool, str | None]:
    """``(touched in this build, baseline evidence json)`` of a record."""
    try:
        row = conn.execute("SELECT baseline FROM registry_touched WHERE id = ?", (record_id,)).fetchone()
    except sqlite3.OperationalError as exc:
        if not _no_touched_table(exc):
            raise
        return False, None
    return (row is not None), (row[0] if row else None)


def _redner_ids(evidence: dict[str, Any]) -> set[str]:
    """Every Redner-ID a record's evidence names (one person can have several);
    old evidence has only the flat ``xml_redner_id``."""
    ids = evidence.get("xml_redner_ids")
    if ids is None:
        ids = [evidence.get("xml_redner_id")]
    return {first for first in (derive.first_redner_id(i) for i in ids) if first}


def _name_party_pairs(evidence: dict[str, Any]) -> list[list[str | None]]:
    """The (printed name, party) pairs a record's evidence holds, sorted; old
    evidence and store rows have only the flat ``display_name`` and ``party``."""
    pairs = evidence.get("pairs")
    if pairs is None:
        pairs = [[evidence.get("display_name"), evidence.get("party")]] if evidence.get("display_name") else []
    return pairs


def _hard_id_conflict(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """Both sides name an official id and the new one is not among the old ones:
    the source now says a different person, which is not an enrichment of the
    bound record."""
    old_ids, new_ids = _redner_ids(old), _redner_ids(new)
    if old_ids and new_ids and not new_ids <= old_ids:
        return True
    return bool(old.get("dip_person_id") and new.get("dip_person_id") and old["dip_person_id"] != new["dip_person_id"])


def _json_key(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _pair_rank(pair: list[str | None]) -> tuple[Any, ...]:
    # A name with a comma is the roll call's "surname, given name" or a DIP title
    # with its ", MdB, party" tail: a plain printed name is the better heading.
    return (pair[0] == "Unbekannt", not pair[1], "," in pair[0], -len(pair[0]), pair[0], pair[1] or "")


def _representative_pair(pairs: list[list[str | None]]) -> list[str | None]:
    """The (page name, party) a record shows when its occurrences print several:
    the name of the best pair (a real name over the "Unbekannt" placeholder, one
    with a party over one without, one without a comma, the fullest name with titles, then
    alphabetical) and the party of the best pair that has one, so a real name
    printed without a party still shows the party its other pairs name. Binding
    has no sitting chronology, so "newest" is not available; the matching rule
    uses every pair, not this one."""
    with_party = [p for p in pairs if p[1]]
    return [min(pairs, key=_pair_rank)[0], min(with_party, key=_pair_rank)[1] if with_party else None]


#: The abgeordnetenwatch fields of a record are chosen together, never mixed.
_AW_FIELDS = ("aw_politician_id", "aw_match", "profile_url")


def _trusted_aw_ids(evidence: dict[str, Any]) -> set[int]:
    """The abgeordnetenwatch ids looked up by Redner-ID that evidence names: kept
    as ``trusted_aw_ids`` once two contradict, else the trusted flat id."""
    ids = set(evidence.get("trusted_aw_ids", ()))
    if derive.trusted_aw_id({"id": evidence.get("aw_politician_id")}, evidence.get("aw_match")) is not None:
        ids.add(evidence["aw_politician_id"])
    return ids


def _aw_choice(unit: tuple[Any, ...]) -> tuple[Any, ...]:
    """Which abgeordnetenwatch unit wins: one with a valid id, a trusted lookup, the
    fullest, then by content."""
    return (not isinstance(unit[0], int), unit[1] != derive.TRUSTED_AW_MATCH, -sum(v is not None for v in unit), _json_key(unit))


#: Biography attributes. A roster occurrence (``is_mdb``) is the authority for
#: them; a cached dossier's or a speaker's value only stands in when no roster
#: occurrence supplies one, so a stale cached value never beats the live roster.
_BIO_FIELDS = ("title", "function", "wahlperiode", "birth_year", "gender", "profession", "wahlkreis", "bundesland",
               "person_roles_json")


def _roster_bio(evidence: dict[str, Any]) -> dict[str, Any]:
    """The biography values the roster occurrences of a record supplied: kept as
    ``roster_bio`` once folded, read off the attributes of a single roster occurrence."""
    if "roster_bio" in evidence:
        return evidence["roster_bio"]
    return {f: evidence[f] for f in _BIO_FIELDS if evidence.get(f) is not None} if evidence.get("is_mdb") else {}


def _fold(base: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Fold one occurrence's evidence into a record's evidence for this build.

    Commutative, associative and idempotent, so the result depends on the set of
    occurrences and not on the order they are persisted in. Names and parties are
    kept as a set of pairs, Redner-IDs as a set; the flat ``display_name``,
    ``party`` and ``xml_redner_id`` are a representative of those sets. Booleans
    OR, the abgeordnetenwatch fields are chosen as a unit (a trusted lookup first),
    the biography attributes come from roster occurrences when there are any, and
    any other attribute that differs takes the smallest value."""
    out = dict(base)
    roster_base, roster_new = _roster_bio(base), _roster_bio(new)
    roster = {f: min((r[f] for r in (roster_base, roster_new) if f in r), key=_json_key)
              for f in _BIO_FIELDS if f in roster_base or f in roster_new}
    pairs = {tuple(p) for p in _name_party_pairs(base)} | {tuple(p) for p in _name_party_pairs(new)}
    ids = _redner_ids(base) | _redner_ids(new)
    units = [tuple(e.get(f) for f in _AW_FIELDS) for e in (base, new) if any(e.get(f) is not None for f in _AW_FIELDS)]
    trusted = _trusted_aw_ids(base) | _trusted_aw_ids(new)
    for key, value in new.items():
        if value is None or key in ("pairs", "xml_redner_ids", "roster_bio", "trusted_aw_ids", "identities", *_AW_FIELDS, *_BIO_FIELDS):
            continue
        if isinstance(value, bool) or isinstance(out.get(key), bool):
            out[key] = bool(out.get(key)) or bool(value)
        elif out.get(key) is None:
            out[key] = value
        elif out[key] != value:
            out[key] = min(out[key], value, key=_json_key)
    for field in _BIO_FIELDS:
        stand_in = [e[field] for e, r in ((base, roster_base), (new, roster_new)) if e.get(field) is not None and field not in r]
        value = roster.get(field, min(stand_in, key=_json_key) if stand_in else None)
        if value is None:
            out.pop(field, None)
        else:
            out[field] = value
    out["roster_bio"] = roster
    if units:
        for field, value in zip(_AW_FIELDS, min(units, key=_aw_choice)):
            if value is None:
                out.pop(field, None)
            else:
                out[field] = value
    if len(trusted) > 1:
        # Two lookups by Redner-ID name different profiles: neither is trusted,
        # and no profile is shown, rather than one picked by id order.
        out.update(trusted_aw_ids=sorted(trusted), aw_match=AW_CONFLICT)
        out.pop("aw_politician_id", None)
        out.pop("profile_url", None)
    if pairs:
        out["pairs"] = sorted([list(p) for p in pairs], key=_json_key)
        name, party = _representative_pair(out["pairs"])
        out["display_name"] = name
        if party is None:
            out.pop("party", None)
        else:
            out["party"] = party
    if ids:
        out["xml_redner_ids"] = sorted(ids)
        out["xml_redner_id"] = min(ids)
    identities = set(base.get("identities", ())) | set(new.get("identities", ()))
    if identities:
        out["identities"] = sorted(identities)
    return out


def bind(
    conn: sqlite3.Connection, identity: str, evidence: dict[str, Any], occurrence: str,
) -> tuple[str, str, str, dict[str, Any]]:
    """Bind one source occurrence to a source record and its home person.

    Returns ``(record_id, home_person_id, identity_key, evidence)``. An occurrence
    that is already bound keeps its record while the source only enriches it; it
    moves to the record of the new identity on a changed reviewed partition or a
    different official id. Evidence is re-read from the source on a record's first
    touch in this connection; only registry-owned evidence survives from the
    earlier build. Every later touch folds its occurrence in with ``_fold``, and a
    record's decisions compare against its evidence from before the build, so
    neither the evidence nor the binding depends on persist order."""
    if not occurrence:
        raise RegistryError(f"Source record {identity!r} has no occurrence id; every bind names the occurrence it binds")
    evidence["ever_mdb"] = bool(evidence.get("is_mdb"))
    identity = partition_identity(identity, evidence)
    # The identity the source presents, kept when the occurrence stays on a record
    # of another identity, so reconcile can meet the record that identity names.
    evidence["identities"] = [identity]
    row = conn.execute("SELECT * FROM person_records WHERE identity_key = ?", (identity,)).fetchone()
    bound = conn.execute("SELECT record_id, person_id FROM person_bindings WHERE id = ?", (occurrence,)).fetchone()
    bound_touched = False
    if bound:
        # Usually the identity's own record (a repeat build): already read.
        previous = row if row and row["id"] == bound[0] else conn.execute("SELECT * FROM person_records WHERE id = ?", (bound[0],)).fetchone()
        bound_touched, baseline = _touched(conn, bound[0])
        # A reviewed partition, or a source that now names a different official
        # id, moves a binding; otherwise the established source record wins over
        # changing attributes.
        moved = (
            (evidence.get("partition") and evidence.get("partition") != previous["partition"])
            or _hard_id_conflict(json.loads(baseline or previous["evidence_json"]), evidence)
            or on_shared_id(previous)
        )
        if not moved:
            row = previous
            identity = row["identity_key"]
    if row:
        record_id, home = row["id"], resolve(conn, row["home_person_id"])
        previous = json.loads(row["evidence_json"])
        was_mdb = bool(previous.get("ever_mdb") or previous.get("is_mdb"))
        if _first_touch(conn, record_id, row["evidence_json"]):
            # First touch in this build: the source speaks again, so nothing but the
            # registry's own ever_mdb (re-derived below) survives from the earlier
            # build; an id the source stopped supplying cannot keep linking records.
            previous = {}
        else:
            previous.setdefault("identities", [row["identity_key"]])
        # A re-issued DIP record is no MdB evidence of its own (dip_successors), also
        # when an earlier build stored it as one: the replay agrees with a fresh build.
        evidence["ever_mdb"] = bool(evidence.get("ever_mdb") or was_mdb) and not superseded_dip_person(evidence)
        previous.pop("vacated", None)
        evidence = _fold(previous, evidence)
    else:
        record_id = stable_key("mp", identity)
        xml = evidence.get("xml_redner_id")
        dip = evidence.get("dip_person_id")
        preferred = stable_key("person", "xml", xml) if xml and not evidence.get("partition") else stable_key("person", "dip", dip) if dip else None
        home = allocate(conn, preferred)
        _first_touch(conn, record_id)
        evidence = _fold({}, evidence)
    if evidence.get("profile_blocked"):
        evidence.update(aw_politician_id=None, aw_match=PARTITIONED, profile_url=None)
    if evidence.get("identities") == [identity]:
        del evidence["identities"]  # only its own identity: the usual case, not stored
    if bound and bound[0] != record_id and not bound_touched:
        # The occurrence left its old record: the source now says that evidence
        # was someone else's, so the record may not rejoin as a stale roster
        # partner (is_stale_roster_partner). A record this build touched is live
        # and is not marked, whichever order its occurrences were persisted in.
        old = conn.execute("SELECT evidence_json FROM person_records WHERE id=?", (bound[0],)).fetchone()
        conn.execute("UPDATE person_records SET evidence_json=? WHERE id=?",
                     (json.dumps({**json.loads(old[0]), "vacated": True}, ensure_ascii=False, sort_keys=True), bound[0]))
    # The current person restarts from the durable home on every touch; reconcile
    # recomputes any guess merge. A repeat touch that changes nothing (most vote
    # members and speeches) skips the write.
    evidence_json = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
    if not (row and row["id"] == record_id and row["evidence_json"] == evidence_json and row["person_id"] == home):
        conn.execute("INSERT INTO person_records VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET evidence_json=excluded.evidence_json, person_id=excluded.person_id",
                     (record_id, identity, home, evidence_json, evidence.get("partition"), home))
    if not (bound and tuple(bound) == (record_id, home)):
        conn.execute("INSERT INTO person_bindings VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET record_id=excluded.record_id, person_id=excluded.person_id", (occurrence, record_id, home))
    return record_id, home, identity, evidence


def unbind(conn: sqlite3.Connection, occurrence: str) -> None:
    """Drop the binding of an occurrence that names no known person. A Fragestunde turn goes by its place in the
    agenda item, so after a change of the items another turn can stand under the id (18/19)."""
    conn.execute("DELETE FROM person_bindings WHERE id = ?", (occurrence,))


def note_dip_speakers(conn: sqlite3.Connection, printed: Mapping[str, set[str]], aktivitaeten: Iterable[Mapping[str, Any]]) -> None:
    """Note on a sitting's speaker records which DIP person each of them is.

    DIP names the person of every Rede, question and answer it lists for a
    sitting. Where one speaker record of the sitting (``printed``: record id ->
    the names printed for it) fits the name of one DIP person, and DIP names
    nobody else of that name there, the two are one person: ``match_rows`` joins
    them. The ids are a set, so the order of the sittings decides nothing."""
    named: dict[str, set[frozenset[str]]] = {}
    for activity in aktivitaeten:
        dip_id = canonical_dip_person_id(activity.get("person_id"))
        if dip_id:
            named.setdefault(dip_id, set()).add(_speaker_words(activity.get("titel")))
    spoken = {record: {_speaker_words(name) for name in names} for record, names in printed.items()}
    for dip_id, names in named.items():
        if any(_one_name(names, others) for other, others in named.items()
               if current_dip_person_id(other) != current_dip_person_id(dip_id)):
            continue
        records = [record for record, words in spoken.items() if _one_name(names, words)]
        if len(records) != 1:
            continue
        evidence = json.loads(conn.execute("SELECT evidence_json FROM person_records WHERE id=?", records).fetchone()[0])
        if dip_id not in evidence.get("dip_activity_ids", ()):
            evidence["dip_activity_ids"] = sorted({*evidence.get("dip_activity_ids", ()), dip_id})
            conn.execute("UPDATE person_records SET evidence_json=? WHERE id=?",
                         (json.dumps(evidence, ensure_ascii=False, sort_keys=True), records[0]))


def merge(conn: sqlite3.Connection, keys: list[str], survivor: str | None = None) -> str:
    keys = {resolve(conn, key) for key in keys}
    placeholders = ",".join("?" for _ in keys)
    ordinals = {row[0]:row[1] for row in conn.execute(f"SELECT id, ordinal FROM persons WHERE id IN ({placeholders})", sorted(keys))}
    if not keys or not keys <= ordinals.keys():
        raise RegistryError(f"Merge refers to unknown persons: {sorted(keys - ordinals.keys())}")
    if survivor:
        if resolve(conn, survivor) not in keys or not conn.execute("SELECT 1 FROM persons WHERE id=?", (survivor,)).fetchone():
            raise RegistryError(f"Merge survivor {survivor} is not a member")
        conn.execute("DELETE FROM person_aliases WHERE id=?", (survivor,))
        keys.add(survivor)
    else:
        survivor = min(keys, key=ordinals.get)
    for retired in keys - {survivor}:
        conn.execute("INSERT INTO person_aliases VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET person_id=excluded.person_id", (retired, survivor))
        for table in ("person_records", "person_bindings", "mps"):
            conn.execute(f"UPDATE {table} SET person_id=? WHERE person_id=?", (survivor, retired))
    return survivor

def _reviewed_merge_groups(conn: sqlite3.Connection, merges: list[dict[str, Any]]) -> list[tuple[list[str], str | None]]:
    """The reviewed merges as one merge per resulting person, so the file order
    cannot decide the outcome. Entries whose persons overlap, directly or through
    an alias, join one group; a group may name at most one survivor."""
    parent: dict[str, str] = {}

    def find(key: str) -> str:
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for entry in merges:
        resolved = [resolve(conn, key) for key in entry["persons"]]
        for key in resolved[1:]:
            parent[find(key)] = find(resolved[0])
        find(resolved[0])
    groups: dict[str, tuple[set[str], set[str]]] = {}
    for entry in merges:
        keys, survivors = groups.setdefault(find(resolve(conn, entry["persons"][0])), (set(), set()))
        keys.update(entry["persons"])
        if entry.get("survivor"):
            survivors.add(entry["survivor"])
    out = []
    for keys, survivors in sorted(groups.values(), key=lambda group: sorted(group[0])):
        if len(survivors) > 1:
            raise RegistryError(f"Reviewed merges name survivors {', '.join(sorted(survivors))} for one person "
                                f"({', '.join(sorted(keys))}); name one survivor in {CORRECTIONS_PATH}")
        out.append((sorted(keys), next(iter(survivors), None)))
    return out


def _personenkennungen(row: Mapping[str, Any]) -> list[str]:
    """The Personenkennungen of an MP row, for ``mp_keys`` and ``_mp_external_ids``:
    a trusted abgeordnetenwatch id (``derive.aw_key``), the DIP id, a superseded one
    as its successor's (``current_dip_person_id``), and every Redner-ID."""
    keys = [derive.aw_key(row.get("aw_politician_id"), row.get("aw_match")), derive.dip_key(current_dip_person_id(row.get("dip_person_id"))),
            *(derive.xml_key(xml_id) for xml_id in sorted(_redner_ids(row)))]
    return [key for key in keys if key]


def mp_keys(row: Mapping[str, Any]) -> list[str]:
    """Personenkennungen of an MP row, used to link rows that describe the same
    person across sources (DIP roster vs. protocol speaker). The DIP id and the
    Redner-ID of a record in a reviewed partition carry the partition. An id
    reviewed as one of a person's several (``same_person``) links to the others."""
    partition = row.get("partition")
    keys = [f"{key}:{partition}" if partition and not key.startswith("aw:") else key for key in _personenkennungen(row)]
    reviewed = same_person()
    keys += sorted({reviewed[key] for key in keys if key in reviewed} - set(keys))
    return keys


def speaker_keys(speaker: Mapping[str, Any]) -> list[str]:
    """The Personenkennungen a report's speaker or roll-call member names, best first:
    what a page looks their Person up by. A superseded DIP id reads as its successor's."""
    profile = speaker.get("abgeordnetenwatch") or {}
    keys = (derive.aw_key(profile.get("id"), profile.get("match")), derive.xml_key(derive.first_redner_id(speaker.get("xml_redner_id"))),
            derive.dip_key(current_dip_person_id(speaker.get("dip_person_id"))))
    return [key for key in keys if key]


_BUNDESTAG_HOSTS = frozenset({"www.bundestag.de", "bundestag.de"})
_BIOGRAPHY_NUMBER = re.compile(r"/abgeordnete/biografien\d*/[^/]+/[^/]*-(\d+)")
_REDIRECT_NUMBER = re.compile(r"/redirect/(\d+)")
# A profile bucket entry for a bundestag.de member number: "bt:<Wahlperiode>:<number>",
# with "*" when the record's Wahlperiode is not known.
_BT_PREFIX = "bt:"


def bundestag_member_number(url: Any) -> str | None:
    """The member number of a bundestag.de biography link (``…/biografien20/W/warken_nina-858188``)
    or of WP 18's ``/redirect/<number>``; None for anything else, the WP 19 web
    archive included: it links one MdB under two numbers (``517852-517852`` and
    ``akbulut_goekay-857082``)."""
    try:
        parts = urlsplit(str(url or ""))
    except ValueError:
        return None
    if parts.scheme != "https" or parts.hostname not in _BUNDESTAG_HOSTS:
        return None
    match = _BIOGRAPHY_NUMBER.fullmatch(parts.path) or _REDIRECT_NUMBER.fullmatch(parts.path)
    return match.group(1) if match else None


def _is_web_archive(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.hostname in _BUNDESTAG_HOSTS and parts.path.startswith("/webarchiv/")


# The external ids a row carries, bucketed by kind. Two rows may only be merged
# by name+party when their id buckets do not contradict each other. A bundestag.de
# link enters the profile bucket as its member number per Wahlperiode of the
# record's roll calls, because bundestag.de gives an MdB a new number in a new
# Wahlperiode; a web-archive link enters nothing.
def _mp_external_ids(row: dict[str, Any]) -> dict[str, set[str]]:
    ids: dict[str, set[str]] = {"aw": set(), "dip": set(), "xml": set(), "profile": set()}
    for key in _personenkennungen(row):
        kind, _, value = key.partition(":")
        ids[kind].add(value)
    if row.get("profile_url"):
        url = str(row["profile_url"])
        number = bundestag_member_number(url)
        if number:
            ids["profile"].update(f"{_BT_PREFIX}{wp}:{number}" for wp in (sorted(row.get("vote_wahlperioden") or ()) or ["*"]))
        elif not _is_web_archive(url):
            ids["profile"].add(url)
    return ids


def _profiles_conflict(left: set[str], right: set[str]) -> bool:
    """Two profile buckets contradict each other. Member numbers do only when both
    sides hold numbers for one Wahlperiode and none of them is shared; a number
    of unknown Wahlperiode is compared against every number of the other side.
    Other links (abgeordnetenwatch profiles) compare as strings, and so does a
    side holding only numbers against one holding only other links."""
    def numbers(values: set[str]) -> dict[str, set[str]]:
        by_wp: dict[str, set[str]] = {}
        for value in values:
            if value.startswith(_BT_PREFIX):
                wp, number = value[len(_BT_PREFIX):].split(":", 1)
                by_wp.setdefault(wp, set()).add(number)
        return by_wp

    left_numbers, right_numbers = numbers(left), numbers(right)
    left_other = {value for value in left if not value.startswith(_BT_PREFIX)}
    right_other = {value for value in right if not value.startswith(_BT_PREFIX)}
    if left_other and right_other:
        if not left_other & right_other:
            return True
    elif not (left_numbers and right_numbers):
        return bool(left and right and not left & right)
    if not (left_numbers and right_numbers):
        return False
    if "*" in left_numbers or "*" in right_numbers:
        if not set().union(*left_numbers.values()) & set().union(*right_numbers.values()):
            return True
    return any(not left_numbers[wp] & right_numbers[wp] for wp in (left_numbers.keys() & right_numbers.keys()) - {"*"})


# Union of the id buckets across all rows already merged into one person.
def _merge_external_ids(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    merged: dict[str, set[str]] = {"aw": set(), "dip": set(), "xml": set(), "profile": set()}
    for row in rows:
        for kind, values in _mp_external_ids(row).items():
            merged[kind].update(values)
    return merged


# True when both sides carry ids of the same kind and none of them overlap -
# that is positive evidence of two different people, so no merge.
def _external_ids_conflict(left: dict[str, set[str]], right: dict[str, set[str]]) -> bool:
    for kind in left:
        if kind == "profile":
            if _profiles_conflict(left[kind], right[kind]):
                return True
        elif left[kind] and right[kind] and not (left[kind] & right[kind]):
            return True
    return False


def clean_mp_name(name: Any) -> str:
    # Roster display names are the verbose DIP "titel" ("Dr. Carolin Wagner, MdB,
    # SPD"); trim the ", MdB…" tail for a clean profile heading. Speaker names
    # (plain) pass through unchanged.
    text = str(name or "").strip()
    return text.split(", MdB")[0].strip() or text


# Academic titles are written on one side and left off on the other ("Dr. Janosch
# Dahmen" in a Redner line, "Janosch Dahmen" in a vote list), so they are not part of
# the name a bucket is keyed by. Only leading ones go, and never the last two words.
_MP_TITLE_WORDS = frozenset(
    {"dr", "prof", "dipl", "ing", "med", "jur", "rer", "nat", "phil", "h", "c", "habil", "mult", "univ", "mag"}
)


def given_name_first(name: str) -> str:
    """A name in the roster's and protocols' word order. Roll-call lists print
    "surname, given name"; mps keeps that spelling."""
    if "," not in name:
        return name
    surname, given = name.split(",", 1)
    return f"{given.strip()} {surname.strip()}"


# Casefolded, whitespace-collapsed, title-free name used as a merge bucket key.
def _normalized_mp_name(name: Any) -> str:
    text = given_name_first(clean_mp_name(name).casefold())
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    while len(words) > 2 and words[0].rstrip(".") in _MP_TITLE_WORDS:
        words.pop(0)
    return " ".join(word for word in words if word)


# Party names differ in spelling between sources ("BÜNDNIS 90/DIE GRÜNEN" vs
# "Grüne"), so compare the normalised token set instead of the raw string.
def _normalized_mp_party(party: Any) -> str:
    text = str(party or "").strip()
    if not text:
        return ""
    normalized = derive.zusammenschluss(text)
    if not normalized:
        return ""
    tokens = sorted(aw._party_tokens(normalized))
    return "|".join(tokens) if tokens else normalized.casefold()



# The Wahlkreiszusatz DIP prints behind a name in its titel ("Achim Post (Minden)")
# and the Plenarprotokoll keeps out of it: the last bracket of the name, with a name before it.
_WAHLKREISZUSATZ = re.compile(r"(?<=\S) +\(([^()]+)\)$")
# The diaeresis is a letter of its own in German (Müller, Muller), not an accent.
_DIAERESIS = "\u0308"


def _without_accents(text: str) -> str:
    """``text`` without accents other than the diaeresis."""
    return unicodedata.normalize("NFC", "".join(
        char for char in unicodedata.normalize("NFD", text) if char == _DIAERESIS or not unicodedata.combining(char)))


def _bucket_name(name: str) -> str:
    """A normalised name as its bucket reads it: without the Wahlkreiszusatz and
    without accents other than the diaeresis, which one source prints and another
    leaves off ("Anikó", "Aniko"; "Salihović", "Salihovic")."""
    return _without_accents(_WAHLKREISZUSATZ.sub("", name))


def _adds_accents(spelling: str, name: str) -> bool:
    """Whether ``spelling`` is ``name`` with accents added and nothing else
    changed: the same letters, every accent of ``name`` still on its letter."""
    mine, theirs = (unicodedata.normalize("NFD", text) for text in (name, spelling))
    rest = iter(theirs)
    return (bool(mine) and mine != theirs and _without_accents(name) == _without_accents(spelling)
            and all(char in rest for char in mine))


def printed_names(row: Mapping[str, Any]) -> list[str]:
    """Every name printed for a record: of an mps row joined to its record's
    ``evidence_json``, or of a stale record's evidence."""
    evidence = json.loads(row["evidence_json"]) if row.get("evidence_json") else dict(row)
    return [str(name) for name, _ in _name_party_pairs(evidence) if name]


def accented_label(label: str, names: Iterable[str]) -> str | None:
    """``label``, the name a Person is shown under, with the accents another of
    the Person's printed ``names`` puts on it; None when none adds one. DIP's
    roster leaves off accents the Bundestag prints ("Zada Salihovic", "Zada
    Salihović"). A name counts only as the label's name with accents added
    (``_adds_accents``): the diaeresis is a letter, and a title, a bracket or
    another surname makes another name. A roll call's "surname, given name" is
    read as printed and in the label's word order (``given_name_first``). The
    label's ", MdB" tail stays. Of several, the most accents, then string order. The
    Personenseite's heading and recipes r1 and r3 both take it from here."""
    text = str(label or "").strip()
    name = clean_mp_name(text)
    spellings = [unicodedata.normalize("NFC", spelling) for printed in map(clean_mp_name, names)
                 for spelling in (printed, given_name_first(printed)) if _adds_accents(spelling, name)]
    if not spellings:
        return None
    best = min(spellings, key=lambda spelling: (-len(unicodedata.normalize("NFD", spelling)), spelling))
    return best + text[len(name):]


def _printed_name_party_keys(row: dict[str, Any]) -> set[tuple[str, str]]:
    """Every normalised (name, party) a record is known under, both parts present."""
    keys = {(_normalized_mp_name(name), _normalized_mp_party(party)) for name, party in _name_party_pairs(row)}
    return {key for key in keys if key[0] and key[1]}


def name_party_keys(row: dict[str, Any]) -> set[tuple[str, str]]:
    """The keys of the buckets a record can join: its names as ``_bucket_name``
    reads them, with their parties. Two records in one bucket may still be printed
    differently, so a join also asks ``_namesakes``."""
    return {(bucket, party) for name, party in _printed_name_party_keys(row) if (bucket := _bucket_name(name))}


def _wahlperioden(rows: list[dict[str, Any]]) -> set[int]:
    """The Wahlperioden the records are known in: the roster's list, their roll
    calls, their Reden and Beiträge."""
    periods: set[int] = set()
    for row in rows:
        periods.update(row.get("vote_wahlperioden") or (), row.get("spoken_wahlperioden") or (),
                       (int(number) for number in re.findall(r"(?<![0-9-])[0-9]{1,2}(?![0-9-])", str(row.get("wahlperiode") or ""))))
    return periods


def _namesakes(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> bool:
    """Whether two sides share a bucket only because ``_bucket_name`` dropped what
    tells them apart, and evidence says they are two people: both print a
    Wahlkreiszusatz and none is shared (Dagmar Schmidt (Meschede), Dagmar Schmidt
    (Wetzlar)), or their known Wahlperioden have none in common. Names printed
    alike, or a side without that evidence, are no contradiction."""
    def printed(rows: list[dict[str, Any]]) -> set[tuple[str, str]]:
        return set().union(*(_printed_name_party_keys(row) for row in rows))

    if printed(left) & printed(right):
        return False
    if _marked_apart(left, right):
        return True
    periods, other_periods = _wahlperioden(left), _wahlperioden(right)
    return bool(periods and other_periods and not periods & other_periods)


def _marked_apart(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> bool:
    """Whether both sides print a Wahlkreiszusatz and none is shared."""
    marks, others = ({match.group(1) for row in rows for name, _ in _printed_name_party_keys(row) if (match := _WAHLKREISZUSATZ.search(name))}
                     for rows in (left, right))
    return bool(marks and others and not marks & others)


def _names(row: dict[str, Any]) -> set[str]:
    return {name for name in (_normalized_mp_name(n) for n, _ in _name_party_pairs(row)) if name}


# Name particles two different people share ("von", "de"), so they prove nothing.
_NAME_PARTICLES = frozenset({"von", "van", "vom", "zu", "de", "der", "den", "dos", "freiherr", "graf"})


# Offices the XML sometimes prints in the name fields ("Dr. Carsten Sieling,
# Bürgermeister"): two people in the same office share the word, so it proves
# nothing either. A compound office ("Innenminister", "Ministerpräsidentin") is
# matched by its ending ("Wehrbeauftragter", "Landesbevollmächtigte"); "Meister"
# and other surnames are not offices.
_ROLE_WORDS = frozenset({
    "parl", "parlamentarischer", "parlamentarische", "stellv", "stellvertretender", "stellvertretende",
    "regierender", "regierende", "erster", "erste", "mdb", "mdbr", "staatssekr", "bundesmin", "staatsmin",
    "bundeskanzler", "bundeskanzlerin", "vizekanzler", "vizekanzlerin", "staatsrat", "staatsrätin",
})
_ROLE_ENDINGS = ("minister", "ministerin", "präsident", "präsidentin", "bürgermeister", "bürgermeisterin",
                 "staatssekretär", "staatssekretärin", "senator", "senatorin", "beauftragter", "beauftragte",
                 "bevollmächtigter", "bevollmächtigte")


def _role_word(word: str) -> bool:
    return word in _ROLE_WORDS or word.endswith(_ROLE_ENDINGS)


def _name_word_list(name: Any) -> list[tuple[str, bool]]:
    """A name's words in order, each with whether it was printed in brackets,
    without titles and particles."""
    words = [(word.strip(".,()"), word.startswith("(")) for word in _normalized_mp_name(name).split()]
    return [(word, bracketed) for word, bracketed in words
            if word and word not in _MP_TITLE_WORDS and word not in _NAME_PARTICLES and word != "unbekannt"]


def _name_words(name: Any) -> frozenset[str]:
    """The words of a name that can tell two people apart: no title, particle or
    office. A name that is only offices ("Bürgermeister") keeps them rather than
    emptying, so it is still compared."""
    words = {word for word, _ in _name_word_list(name)}
    return frozenset({word for word in words if not _role_word(word)} or words)


def _office_surname(name: Any) -> tuple[str, str] | None:
    """(given name or initial, surname) for a name of exactly one given name and
    one unbracketed word that reads as an office ("Karl Bürgermeister"), which may
    be that person's surname; None for any other name."""
    words = _name_word_list(name)
    if len(words) == 2 and not _role_word(words[0][0]) and _role_word(words[1][0]) and not words[1][1]:
        return words[0][0], words[1][0]
    return None


def _same_office_surname(left: Any, right: Any) -> bool:
    """Two names that share no word apart from an office-like word are one person
    only when both read as a given name plus that word as surname and the given
    names agree, one being the other or its initial ("Karl Bürgermeister",
    "K. Bürgermeister"). Two surnames that share an office ("Sieling
    Bürgermeister", "Bovenschulte Bürgermeister") stay two people."""
    a, b = _office_surname(left), _office_surname(right)
    if a is None or b is None or a[1] != b[1]:
        return False
    short, long = sorted((a[0], b[0]), key=len)
    return short == long or (len(short) == 1 and long.startswith(short))


def require_reviewed_redner_ids(rows: list[dict[str, Any]]) -> None:
    """A Redner-ID printed with names that share no word names two people, so this
    build would file both under one record. Compared on the record's folded
    (name, party) pairs, which do not depend on persist order, and on live records
    only, because a stale record's names are not what this build read. The records
    that one ``same_person`` entry joins are compared as one. A person who
    changes a surname keeps the given name, and the Bundestag's name changes all do
    (Obermeier/Bartz); two people who share a word are not caught."""
    reviewed = same_person()
    joined: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if not row["live"] or row.get("partition"):
            continue
        entries = {reviewed[key] for key in mp_keys(row) if key in reviewed}
        if entries or _redner_ids(row):
            for group in entries or {row["id"]}:
                joined.setdefault(group, []).append(row)
    clashes = []
    for members in joined.values():
        # A DIP record without a name shows its number, which contradicts nobody's name.
        names = {name: words for row in members for name, _ in _name_party_pairs(row)
                 if (words := _name_words(name)) and name != str(row.get("dip_person_id"))}
        if any(not names[left] & names[right] and not _same_office_surname(left, right)
               for left, right in itertools.combinations(names, 2)):
            ids = sorted(set().union(*map(_redner_ids, members)))
            clashes.append(f"{', '.join(ids if len(members) > 1 else ids[:1])} ({', '.join(sorted(names))})")
    if clashes:
        raise RegistryError(
            f"Redner-IDs printed for more than one person: {'; '.join(sorted(clashes))}. Review who spoke and add a partition "
            f"to {CORRECTIONS_PATH}, or correct its same_person entry; one person printed under two unrelated names gets one owner for both (docs/stable-ids.md)")


def unmatched_same_person(rows: list[dict[str, Any]]) -> list[str]:
    """The ids of the ``same_person`` entries that no record holds and that do
    nothing: any but an entry's first, which leads to the MdB-Stammdaten without a
    record of its own. One of them may be mistyped."""
    held = {derive.xml_key(xml_id) for row in rows for xml_id in _redner_ids(row)}
    held |= {derive.dip_key(current_dip_person_id(row.get("dip_person_id"))) for row in rows}
    return sorted(own_id for own_id, first in same_person().items() if own_id != first and own_id not in held)


def _mandate_claims(rows: Iterable[dict[str, Any]], person_of: Mapping[str, str],
                    stammdaten_names: Mapping[str, Iterable[str]]) -> dict[str, set[str]]:
    """MdB id of the MdB-Stammdaten -> every person whose records claim it
    (``mandate_owners`` says what a claim is)."""

    def words(names: Iterable[str]) -> frozenset[str]:
        return frozenset().union(*(_name_words(_without_accents(name)) for name in names))

    claims: dict[str, set[str]] = {}
    for row in rows:
        claimed = {key.split(":")[1] for key in mp_keys(row) if key.startswith("xml:")} & stammdaten_names.keys()
        if not claimed:
            continue
        printed = words(printed_names(row))
        for mdb_id in claimed:
            if any(len(printed & words([name])) >= 2 for name in stammdaten_names[mdb_id]):
                claims.setdefault(mdb_id, set()).add(person_of[row["id"]])
    return claims


def mandate_owners(rows: Iterable[dict[str, Any]], person_of: Mapping[str, str],
                   stammdaten_names: Mapping[str, Iterable[str]]) -> dict[str, str]:
    """MdB id of the MdB-Stammdaten -> the person whose page shows its Mandate.

    An MdB id is the number the Plenarprotokoll prints as Redner-ID, so a live
    ``mps`` record claims the Redner-IDs among its ``mp_keys``, a partitioned one
    included. The protocols also print an id for someone else (11005304 is Föhr's
    and stands on Mende's Reden), so a claim counts only where the names printed
    for the record share two words, accents aside, with a name the Stammdaten give
    the id: a given name alone fits too many people. An id two persons still claim
    goes to neither. ``rows`` holds current records only: a stale record claims
    nothing."""
    claims = _mandate_claims(rows, person_of, stammdaten_names)
    return {mdb_id: next(iter(persons)) for mdb_id, persons in claims.items() if len(persons) == 1}


@dataclass(frozen=True)
class Mandates:
    """The MdB-Stammdaten as pass 4 of ``match_rows`` reads them: each MdB
    id's names and the days its Mandate cover (first day, and the first day no
    longer covered or None while open), the MdB ids by the last part of a surname,
    and the day of the file's Stand."""

    names: Mapping[str, list[str]]
    days: Mapping[str, list[tuple[str, str | None]]]
    by_surname: Mapping[str, set[str]]
    stand: str


def read_mandates(zugehoerigkeiten: Iterable[Mapping[str, Any]], stand: str) -> Mandates:
    """``Mandates`` of ``mdb_zugehoerigkeiten`` rows; ``stand`` is the file's Stand."""
    names: dict[str, list[str]] = {}
    days: dict[str, list[tuple[str, str | None]]] = {}
    by_surname: dict[str, set[str]] = {}
    for row in zugehoerigkeiten:
        if row["name"] not in names.setdefault(row["mdb_id"], []):
            names[row["mdb_id"]].append(row["name"])
            for part in _hyphen_parts(_plain_words(row["name"]))[-1:]:
                by_surname.setdefault(part, set()).add(row["mdb_id"])
        days.setdefault(row["mdb_id"], []).append((row["valid_from"], row["valid_until"]))
    return Mandates(names, days, by_surname, stand[:10])


def load_mandates(conn: sqlite3.Connection) -> Mandates | None:
    """The store's ``Mandates``; None without loaded MdB-Stammdaten."""
    stand = conn.execute("SELECT stand FROM mdb_stammdaten_stand").fetchone()
    if stand is None:
        return None
    return read_mandates(conn.execute("SELECT mdb_id, name, valid_from, valid_until FROM mdb_zugehoerigkeiten"
                                      " ORDER BY mdb_id, valid_from"), stand[0])


def _plain_words(name: str) -> list[str]:
    """A name's words in print order as ``_bucket_name`` reads them, without
    particles, title words and words ending in a dot ("h.c.", "iur.", "A.")."""
    return [word for word in _bucket_name(_normalized_mp_name(name)).split()
            if not word.endswith(".") and word not in _MP_TITLE_WORDS and word not in _NAME_PARTICLES]


def _speaker_words(name: Any) -> frozenset[str]:
    """The words that name a person in a protocol's speaker line or a DIP titel
    ("Florian Hahn, Staatsmin., Auswärtiges Amt"): what stands before the first
    comma, as ``_plain_words`` reads it."""
    return frozenset(_plain_words(str(name or "").split(",", 1)[0]))


def _one_name(left: set[frozenset[str]], right: set[frozenset[str]]) -> bool:
    """Whether a name of one side can be a name of the other: the words of one are
    all in the other, at least two of them. A surname alone proves nothing: DIP
    files a Rede of Till Steffen under Thomas Steffen (21/18)."""
    return any(len(a & b) >= 2 and (a <= b or b <= a) for a in left for b in right)


def _hyphen_parts(words: list[str]) -> list[str]:
    return [part for word in words for part in word.split("-") if part]


def _listed_surname(printed: str) -> list[str]:
    """The surname of a roll call's "surname, given name"; the last word of a name
    printed without a comma."""
    return _plain_words(printed.split(",", 1)[0]) if "," in printed else _plain_words(printed)[-1:]


def _names_the_mdb(printed: str, listed: str) -> bool:
    """Whether a roll call's "surname, given name" can stand for the name the
    MdB-Stammdaten list: the surname is the listed one, and the words of one name
    are all in the other, at least two of them ("Link, Michael" and "Michael Georg
    Link"; a title this module does not know counts as such an extra word). A
    double surname is one word, so "Meier" is not "Müller-Meier"; written with a
    space for the hyphen it is the same name only when nothing else differs. Two
    Wahlkreiszusätze that differ are two people."""
    marks = {match.group(1) for name in (printed, listed) if (match := _WAHLKREISZUSATZ.search(_normalized_mp_name(name)))}
    if len(marks) > 1:
        return False
    ours, surname, theirs = _plain_words(printed), _listed_surname(printed), _plain_words(listed)

    def fits(ours: list[str], surname: list[str], theirs: list[str]) -> bool:
        return (len({*ours} & {*theirs}) >= 2 and theirs[-1] in surname and {*surname} <= {*theirs}
                and ({*ours} <= {*theirs} or {*theirs} <= {*ours}))

    if fits(ours, surname, theirs):
        return True
    ours, surname, theirs = (_hyphen_parts(words) for words in (ours, surname, theirs))
    return {*ours} == {*theirs} and fits(ours, surname, theirs)


def _fitting_mdb_ids(voter: Mapping[str, Any], mandates: Mandates) -> set[str]:
    """The MdB ids whose name a roll-call record prints and whose Mandate cover
    every day it voted on. None for a roll call without a day, and none for a
    record that voted only after the Stand: an MdB who entered since is not in
    the file, so a unique fit there proves nothing."""
    days = voter["vote_days"]
    if None in days or min(days) > mandates.stand:
        return set()
    printed = printed_names(voter)
    candidates = set().union(*(mandates.by_surname.get(part, ()) for name in printed for part in _hyphen_parts(_listed_surname(name))))
    return {mdb_id for mdb_id in candidates
            if any(_names_the_mdb(name, listed) for name in printed for listed in mandates.names[mdb_id])
            and all(any(first <= day and (end is None or day < end) for first, end in mandates.days[mdb_id]) for day in days)}


def _one_person(groups: list[list[dict[str, Any]]]) -> bool:
    """Whether nothing contradicts that all ``groups`` of records are one person:
    no two voted in one roll call, are of two partitions, print two
    Wahlkreiszusätze or hold contradicting official ids. Profile links are compared between roll-call records only, as
    in pass 3."""
    votes = [set().union(*(row.get("vote_ids") or () for row in group)) for group in groups]
    ids = [{**_merge_external_ids(group), "profile": _merge_external_ids([row for row in group if row.get("vote_ids")])["profile"]}
           for group in groups]
    partitions = {row["partition"] for group in groups for row in group if row.get("partition")}
    return len(partitions) < 2 and not any(votes[a] & votes[b] or _external_ids_conflict(ids[a], ids[b]) or _marked_apart(groups[a], groups[b])
                                           for a, b in itertools.combinations(range(len(groups)), 2))


def _stammdaten_groups(components: Mapping[str, list[dict[str, Any]]], mandates: Mandates) -> tuple[list[list[str]], list[str]]:
    """The components that are one MdB of the MdB-Stammdaten, and the printed names
    of the roll-call records that are not known to be any (``match_rows``, pass 4)."""
    claims = _mandate_claims([row for members in components.values() for row in members],
                             {row["id"]: root for root, members in components.items() for row in members}, mandates.names)
    holders = {person for persons in claims.values() if len(persons) == 1 for person in persons}
    fitting: dict[str, list[str]] = {}
    unmatched: list[str] = []
    for root, members in components.items():
        voters = [row for row in members if row.get("vote_ids")]
        if not voters or root in holders:
            continue
        mdb_ids = {frozenset(_fitting_mdb_ids(row, mandates)) for row in voters}
        if len(mdb_ids) == 1 and len(only := next(iter(mdb_ids))) == 1:
            fitting.setdefault(next(iter(only)), []).append(root)
        else:
            unmatched.append(root)
    groups = []
    for mdb_id, roots in fitting.items():
        persons = claims.get(mdb_id, set())
        if len(persons) > 1 or not _one_person([components[root] for root in (*persons, *roots)]):
            unmatched += roots
        elif len(persons) + len(roots) > 1:
            groups.append([*persons, *roots])
    return groups, sorted({given_name_first(name) for root in unmatched for row in components[root] if row.get("vote_ids")
                           for name in printed_names(row)})


def _dip_activity_groups(
    components: dict[str, list[dict[str, Any]]], stale: list[dict[str, Any]],
) -> tuple[list[list[str]], list[str]]:
    """The components that DIP's activities show to be one person, and the names of
    the speakers they contradict (``match_rows``, pass 5).

    A person has one DIP id. Where a speaker's activities name another one than its
    component, a second activity or the ``stale`` roster record that would join it
    holds, or where one DIP id leads to components that cannot be one person, nobody
    under these ids joins."""
    former: dict[str, set[str]] = {}
    root_of = {row["id"]: root for root, members in components.items() for row in members}
    for row, members in _stale_roster_partners(stale, components) if stale else ():
        former.setdefault(root_of[members[0]["id"]], set()).update(_merge_external_ids([row])["dip"])
    roots_of: dict[str, set[str]] = {}
    named: set[str] = set()
    contradicted: set[str] = set()
    for root, members in components.items():
        activities = _dip_activity_persons(members)
        dip_ids = activities | _merge_external_ids(members)["dip"]
        named |= activities
        for dip_id in dip_ids:
            roots_of.setdefault(dip_id, set()).add(root)
        if activities and len(dip_ids | former.get(root, set())) > 1:
            contradicted |= dip_ids | former.get(root, set())
    contradicted |= {dip_id for dip_id in named if not _one_person([components[root] for root in roots_of[dip_id]])}
    return ([sorted(roots_of[dip_id]) for dip_id in sorted(named - contradicted)],
            sorted({row["display_name"] for members in components.values() for row in members
                    if _dip_activity_persons([row]) & contradicted}))


def _dip_activity_persons(rows: Iterable[dict[str, Any]]) -> set[str]:
    """The DIP persons whose activities name one of these speakers, by current id."""
    return {current_dip_person_id(value) for row in rows for value in row.get("dip_activity_ids", ())}


def match_rows(
    rows: list[dict[str, Any]], *, guesses: bool = True, mandates: Mandates | None = None, stale: list[dict[str, Any]] | None = None,
) -> tuple[dict, dict]:
    """Group rows into persons. ``guesses=False`` stops after the passes that rest
    on a shared Personenkennung; the name-based passes only ever propose. Without
    ``mandates`` the pass that reads the MdB-Stammdaten does nothing. ``stale``
    records join nobody here, but a roster record among them can keep DIP's
    activities from joining its person to another DIP record."""
    # Union-find: link rows that share any external id into one person.
    parent = {row["id"]: row["id"] for row in rows}
    totals = {"ext_id": 0, "same_identity": 0, "corroborated_name": 0, "dip_activity": 0, "unique_name": 0, "stammdaten_name": 0, "buckets_split_namesakes": 0, "buckets_split_3plus": 0,
              "voters_unmatched": [], "dip_contradicted": []}

    def find(node: str) -> str:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    members_by_root = {row["id"]: [row] for row in rows}
    by_id = {row["id"]: row for row in rows}

    def union(a: str, b: str, kind: str) -> bool:
        ra, rb = find(a), find(b)
        if ra == rb:
            return False
        partitions = {member.get("partition") for member in members_by_root[ra] + members_by_root[rb] if member.get("partition")}
        if len(partitions) > 1:
            return False
        parent[ra] = rb
        members_by_root[rb].extend(members_by_root.pop(ra))
        totals[kind] += 1
        return True

    # Pass 1: merge rows that share a Personenkennung (a Redner-ID, a DIP
    # person id, an abgeordnetenwatch id looked up by Redner-ID).
    first_for_key: dict[str, str] = {}
    for row in rows:
        for key in mp_keys(row):
            if key in first_for_key:
                union(row["id"], first_for_key[key], "ext_id")
            else:
                first_for_key[key] = row["id"]

    if not guesses:
        durable: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            durable.setdefault(find(row["id"]), []).append(row)
        return durable, totals

    # Pass 1a: records whose occurrences present one source identity are one
    # record in a fresh build. In an incremental one an occurrence can stay on the
    # record it was bound to while its identity changed (a corrected roll-call
    # profile link): it joins the record the new identity names unless their
    # partitions or official ids contradict. Recomputed, never an alias; on a
    # fresh build it joins nothing.
    first_for_identity: dict[str, str] = {}
    for row in sorted(rows, key=lambda r: r["id"]):
        for identity in row.get("identities", ()):
            if identity.startswith("aw:") and row.get("aw_match") == AW_CONFLICT:
                continue  # its Redner-ID lookups contradict: no aw identity of it is trusted
            other = first_for_identity.setdefault(identity, row["id"])
            if other == row["id"] or find(other) == find(row["id"]):
                continue
            left, right = _merge_external_ids(members_by_root[find(row["id"])]), _merge_external_ids(members_by_root[find(other)])
            if not any(left[kind] and right[kind] and not left[kind] & right[kind] for kind in ("aw", "dip", "xml")):
                union(row["id"], other, "same_identity")

    # Pass 1b: a record whose abgeordnetenwatch id was found by name joins the
    # record that holds the same id as a Personenkennung when both carry the same
    # name (titles aside). This is how a Person with two Redner-IDs (an MdB id and
    # one for a government role) is put back together: the name search returned
    # the profile the Redner-ID lookup found for the other record. A different
    # name is no corroboration (a namesake's profile), and a contradicting DIP or
    # abgeordnetenwatch Personenkennung blocks it. Redner-IDs are not compared:
    # two of them for one Person is exactly the case.
    def strong_ids(root: str) -> dict[str, set[str]]:
        ids = _merge_external_ids(members_by_root[root])
        return {kind: ids[kind] for kind in ("aw", "dip")}

    for row in rows:
        aw_id = row.get("aw_politician_id")
        # A partitioned record carries its profile only as an
        # attribute: it must not rejoin the record that holds the same id.
        if aw_id is None or row.get("partition") or derive.trusted_aw_id({"id": aw_id}, row.get("aw_match")) is not None:
            continue
        other = first_for_key.get(derive.aw_key(aw_id, derive.TRUSTED_AW_MATCH))
        if other is None or find(other) == find(row["id"]):
            continue
        # Any printed name in common corroborates: a record may be printed under several.
        if _names(row) & _names(by_id[other]) and not _external_ids_conflict(strong_ids(find(row["id"])), strong_ids(find(other))):
            union(row["id"], other, "corroborated_name")

    rows_of: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        rows_of.setdefault(find(row["id"]), []).append(row)

    def sides(root: str) -> set[str]:
        # "speaker": a Plenarprotokoll named this record as a Redner. "roster":
        # everything else (a DIP person, a roll-call member).
        return {"speaker" if member.get("xml_redner_id") else "roster" for member in rows_of[root]}

    def vote_only(root: str) -> bool:
        return all(member.get("vote_ids") and not member.get("xml_redner_id")
                   and not member.get("dip_person_id") and not member.get("is_mdb")
                   for member in rows_of[root])

    # Pass 2: Namensabgleich on roster/speaker records pass 1 left. A name+party bucket
    # merges only when it holds exactly two records, one on each side, no
    # Personenkennung of one contradicts one of the other, and names printed
    # differently are not two namesakes' (``_namesakes``). It is a guess, so
    # any other shape stays split. Buckets are judged on the records passes 1 and 1b left and
    # the unions applied afterwards.
    # A record printed under several names or parties sits in one bucket per
    # pair.
    buckets: dict[tuple[str, str], set[str]] = {}
    for row in rows:
        for key in name_party_keys(row):
            buckets.setdefault(key, set()).add(find(row["id"]))

    pending: list[tuple[str, str]] = []
    for records in buckets.values():
        records = {root for root in records if not vote_only(root)}
        if len(records) < 2:
            continue
        ordered = sorted(records)
        speaker = [root for root in ordered if "speaker" in sides(root)]
        roster = [root for root in ordered if "roster" in sides(root)]
        if (
            len(ordered) == 2
            and len(speaker) == 1
            and len(roster) == 1
            and speaker[0] != roster[0]
            and not _external_ids_conflict(
                _merge_external_ids(rows_of[speaker[0]]), _merge_external_ids(rows_of[roster[0]])
            )
            and not _namesakes(rows_of[speaker[0]], rows_of[roster[0]])
        ):
            pending.append((speaker[0], roster[0]))
        elif len(ordered) >= 3:
            totals["buckets_split_3plus"] += 1
        else:
            totals["buckets_split_namesakes"] += 1
    # A record in two qualifying buckets (a Fraktion switcher beside two roster
    # records) has no unique partner: it joins neither.
    partners: dict[str, set[str]] = {}
    for left, right in pending:
        partners.setdefault(left, set()).add(right)
        partners.setdefault(right, set()).add(left)
    for left, right in pending:
        if len(partners[left]) > 1 or len(partners[right]) > 1:
            totals["buckets_split_namesakes"] += 1
            continue
        left_root, right_root = find(left), find(right)
        if left_root == right_root:
            continue
        # Earlier queued joins can add identifiers to either component. Check
        # the current components so aliases cannot bridge two different people.
        if _external_ids_conflict(
            _merge_external_ids(rows_of[left_root]), _merge_external_ids(rows_of[right_root])
        ):
            totals["buckets_split_namesakes"] += 1
            continue
        if union(left, right, "unique_name"):
            rows_of[right_root].extend(rows_of.pop(left_root))

    # Pass 3: a roll-call record is a third source, not another roster person.
    # Attach it only to one unambiguous roster/speaker component of its name
    # and party. The anchor's profile may come from a different source, but
    # conflicting voter profiles make the bucket ambiguous even when those
    # voters appear in different roll calls: two bundestag.de member numbers in
    # one Wahlperiode, or two other links (``_profiles_conflict``). Distinct records voting in the
    # same roll call cannot be guessed to be one person either. Each bucket is
    # judged on its own, as for a record with a single name and party. A record
    # printed under several parties sits in several buckets: it joins only when
    # the buckets that accept it name exactly one anchor (a bucket with several
    # anchors vetoes it), so the result does not depend on which bucket is
    # visited first. Voters that reach one anchor through different buckets are
    # finally checked against each other for a shared roll call, contradicting
    # official ids or two Wahlkreiszusätze; their profile links may differ (one per
    # legislative period), and so may their Wahlperioden.
    attach: dict[str, set[str]] = {}
    blocked: set[str] = set()
    for _, records in sorted(buckets.items()):
        roots = {find(root) for root in records}
        voters = sorted(root for root in roots if vote_only(root))
        anchors = sorted(root for root in roots if not vote_only(root))
        if len(anchors) > 1:
            blocked.update(voters)
        if not voters or len(anchors) != 1:
            continue
        anchor = anchors[0]
        if not any(member.get("xml_redner_id") or member.get("dip_person_id") or member.get("is_mdb")
                   for member in rows_of[anchor]):
            continue
        groups = [rows_of[root] for root in [anchor, *voters]]
        votes = [set().union(*(member.get("vote_ids", set()) for member in group)) for group in groups]
        ids = [_merge_external_ids(group) for group in groups]
        # Compare profile URLs between voters only: a speaker may have an
        # abgeordnetenwatch profile while a voter has a Bundestag profile.
        ids[0]["profile"] = set()
        partitions = {member.get("partition") for group in groups for member in group if member.get("partition")}
        if len(partitions) > 1 or any(
            votes[a] & votes[b] or _external_ids_conflict(ids[a], ids[b])
            for a, b in itertools.combinations(range(len(groups)), 2)
        ) or any(_namesakes(groups[0], voter) for voter in groups[1:]):
            continue
        for voter in voters:
            attach.setdefault(voter, set()).add(anchor)
    by_anchor: dict[str, list[str]] = {}
    for voter, anchors in sorted(attach.items()):
        if len(anchors) == 1 and voter not in blocked:
            by_anchor.setdefault(next(iter(anchors)), []).append(voter)
    for anchor, voters in sorted(by_anchor.items()):
        votes = [set().union(*(member.get("vote_ids", set()) for member in rows_of[root])) for root in voters]
        ids = [_merge_external_ids(rows_of[root]) for root in voters]
        for external in ids:
            external["profile"] = set()
        clash = {voters[side] for a, b in itertools.combinations(range(len(voters)), 2)
                 if votes[a] & votes[b] or _external_ids_conflict(ids[a], ids[b])
                 or _marked_apart(rows_of[voters[a]], rows_of[voters[b]]) for side in (a, b)}
        for voter in voters:
            if voter not in clash and union(voter, anchor, "unique_name"):
                rows_of[anchor].extend(rows_of.pop(voter))

    # Pass 4: roll-call records of a person without an MdB id. Pass 3 needs one
    # spelling and one Zusammenschluss on both sides; a roll call also prints
    # "Merkel, Dr. Angela Dorothea", and a minister's Reden print no Fraktion. The
    # MdB-Stammdaten list every MdB with the days of the Mandat, and only MdBs
    # vote: a record whose name and roll-call days fit exactly one MdB joins the
    # person that holds that MdB id. It stays a guess and is recomputed. It joins
    # nobody when the name or a day fits none or several, when two persons claim
    # the id, or when ids or a shared roll call contradict (``_one_person``); then
    # none of the records that fit the MdB move, so the order of the rows decides nothing.
    if mandates is not None:
        groups, totals["voters_unmatched"] = _stammdaten_groups(rows_of, mandates)
        for first, *others in groups:
            for other in others:
                union(other, first, "stammdaten_name")

    def components() -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(find(row["id"]), []).append(row)
        return grouped

    # Pass 5: the record DIP keeps for a person and the speaker DIP names in its
    # activities (``note_dip_speakers``). DIP issues many holders of an office a
    # record that prints no Fraktion, so no name+party bucket reaches it. It is
    # recomputed like every guess. It runs last, so that all that is known of a
    # person can contradict it: DIP may file an MdB's activities under a new office
    # record, and the page must not lose the roster record that passes 2 and 4 found.
    groups, totals["dip_contradicted"] = _dip_activity_groups(components(), stale or [])
    for first, *others in groups:
        for other in others:
            union(other, first, "dip_activity")
    return components(), totals

def _load_rows(conn: sqlite3.Connection, touched: set[str]) -> list[dict[str, Any]]:
    """Every record's evidence with its current person, its partition and whether
    it is live: this build touched it (``touched``). A record that is not live is
    stale evidence: it keeps its person but takes part in no match."""
    vote_ids, wahlperioden, days = _vote_evidence(conn)
    spoken = _spoken_wahlperioden(conn)
    rows = []
    for record in conn.execute("SELECT * FROM person_records ORDER BY id"):
        evidence = json.loads(record["evidence_json"])
        evidence.setdefault("identities", [record["identity_key"]])
        live = record["id"] in touched
        evidence.update(id=record["id"], person_id=record["person_id"], partition=record["partition"], live=live,
                        vote_ids=vote_ids.get(record["id"], set()),
                        vote_wahlperioden=wahlperioden.get(record["id"], set()),
                        vote_days=days.get(record["id"], set()),
                        spoken_wahlperioden=spoken.get(record["id"], set()))
        rows.append(evidence)
    return rows


def _vote_evidence(conn: sqlite3.Connection) -> tuple[dict[str, set[str]], dict[str, set[int]], dict[str, set[str | None]]]:
    """Per record, the roll calls it voted in, their Wahlperioden (from the
    protocol's Dokumentnummer; a vote without a protocol adds none) and their days
    (None for a vote without one)."""
    vote_ids: dict[str, set[str]] = {}
    wahlperioden: dict[str, set[int]] = {}
    days: dict[str, set[str | None]] = {}
    for member in conn.execute(
        "SELECT vm.mp_id, vm.vote_id, v.date, p.document_number FROM vote_members vm"
        " LEFT JOIN votes v ON v.id = vm.vote_id LEFT JOIN protocols p ON p.id = v.protocol_id"
    ):
        vote_ids.setdefault(member["mp_id"], set()).add(member["vote_id"])
        days.setdefault(member["mp_id"], set()).add(member["date"])
        prefix = str(member["document_number"] or "").split("/", 1)[0]
        if prefix.isdigit():
            wahlperioden.setdefault(member["mp_id"], set()).add(int(prefix))
    return vote_ids, wahlperioden, days


def _spoken_wahlperioden(conn: sqlite3.Connection) -> dict[str, set[int]]:
    """Per record, the Wahlperioden it gave a Rede or Beitrag in (from the
    protocol's Dokumentnummer)."""
    wahlperioden: dict[str, set[int]] = {}
    for table in ("speeches", "contributions"):
        for mp_id, number in conn.execute(
            f"SELECT DISTINCT u.mp_id, p.document_number FROM {table} u"
            " JOIN protocols p ON p.id = u.protocol_id WHERE u.mp_id IS NOT NULL"
        ):
            prefix = str(number).split("/", 1)[0]
            if prefix.isdigit():
                wahlperioden.setdefault(mp_id, set()).add(int(prefix))
    return wahlperioden


def _assign(conn: sqlite3.Connection, record: str, person: str) -> None:
    """Point a record, its occurrence bindings and its mps row at a person."""
    conn.execute("UPDATE person_records SET person_id=? WHERE id=? AND person_id != ?", (person, record, person))
    conn.execute("UPDATE mps SET person_id=? WHERE id=? AND person_id != ?", (person, record, person))
    conn.execute("UPDATE person_bindings SET person_id=? WHERE record_id=? AND person_id != ?", (person, record, person))


def is_stale_roster_partner(evidence: dict[str, Any]) -> bool:
    """A former roster (DIP person) record this build did not list again: its
    biography stays published, so it may still join the speaker it belongs to.
    A vacated or superseded record is not one (``roster_member``)."""
    return roster_member(evidence) and not evidence.get("xml_redner_id")


def _stale_roster_partners(
    rows: list[dict[str, Any]], components: dict[str, list[dict[str, Any]]],
) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Stale roster records that join a live person as a partner only.

    A stale record takes no part in ``match_rows``, so it cannot split a live
    bucket or bridge two live persons. It joins when it is the only stale roster
    record of its name+party, exactly one live person holds that name+party, that
    person has a speaker side but no live roster record of its own, and no
    official id or partition of the two contradicts."""
    live_by_key: dict[tuple[str, str], list[list[dict[str, Any]]]] = {}
    component_of_person: dict[str, int] = {}
    for members in components.values():
        for row in members:
            component_of_person.setdefault(row["person_id"], id(members))
        for k in set().union(*(name_party_keys(row) for row in members)):
            live_by_key.setdefault(k, []).append(members)
    stale_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        keys = name_party_keys(row)
        if not row["live"] and is_stale_roster_partner(row) and len(keys) == 1:
            stale_by_key.setdefault(next(iter(keys)), []).append(row)
    partners = []
    for k, stale in stale_by_key.items():
        targets = live_by_key.get(k, [])
        if len(stale) != 1 or len(targets) != 1:
            continue
        row, members = stale[0], targets[0]
        if component_of_person.get(row["person_id"], id(members)) != id(members):
            continue  # its person already lives in another live person
        if not any(member.get("xml_redner_id") for member in members):
            continue
        if any(roster_member(member) and not member.get("xml_redner_id") for member in members):
            continue  # the person was listed again under another roster record
        partitions = {member.get("partition") for member in [*members, row] if member.get("partition")}
        if (len(partitions) > 1 or _external_ids_conflict(_merge_external_ids([row]), _merge_external_ids(members))
                or _namesakes([row], members)):
            continue
        partners.append((row, members))
    return partners


def _guess_merges(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply the name-based guesses to the current persons, from the rows and the
    store's MdB-Stammdaten alone.

    A pure function of the two: it reads no earlier guess, so a replay, an
    incremental build and a fresh build agree. Only live records are matched (one
    this build did not touch is stale evidence); a stale roster record joins afterwards as a
    partner only (``_stale_roster_partners``). Whole persons move, so a guess can never
    tear a durable merge apart. A group that would join two partitions, or
    persons whose official ids contradict, stays split; otherwise the person
    issued first keeps its key."""
    components, totals = match_rows([row for row in rows if row["live"]], mandates=load_mandates(conn),
                                    stale=[row for row in rows if not row["live"]])
    parent: dict[str, str] = {}

    def find(person: str) -> str:
        parent.setdefault(person, person)
        while parent[person] != person:
            parent[person] = parent[parent[person]]
            person = parent[person]
        return person

    for members in components.values():
        first = find(members[0]["person_id"])
        for row in members[1:]:
            parent[find(row["person_id"])] = first
    partners = _stale_roster_partners(rows, components)
    for row, members in partners:
        parent[find(row["person_id"])] = find(members[0]["person_id"])
    joined = {row["id"] for row, _ in partners}
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(find(row["person_id"]), []).append(row)
    ordinals = {row[0]: row[1] for row in conn.execute("SELECT id, ordinal FROM persons")}
    for members in groups.values():
        persons = {row["person_id"] for row in members}
        matched = [row for row in members if row["live"] or row["id"] in joined]
        partitions = {row["partition"] for row in matched if row.get("partition")}
        if len(persons) < 2 or len(partitions) > 1:
            continue
        by_person: dict[str, list[dict[str, Any]]] = {}
        for row in matched:
            by_person.setdefault(row["person_id"], []).append(row)
        # Redner-IDs are left out: one person can hold two of them (match_rows, pass 1b).
        known = {person: {kind: ids[kind] for kind in ("aw", "dip")}
                 for person, ids in ((person, _merge_external_ids(rows_of)) for person, rows_of in by_person.items())}
        if any(_external_ids_conflict(known[a], known[b]) for a, b in itertools.combinations(known, 2)):
            continue
        survivor = min(persons, key=ordinals.get)
        for row in members:
            if row["person_id"] != survivor:
                _assign(conn, row["id"], survivor)
    return totals


def begin_build(conn: sqlite3.Connection) -> None:
    """Start a staged rebuild on this connection: an empty touched set, so a
    rebuild that binds nothing still reconciles (every record is then stale)."""
    conn.execute("DROP TABLE IF EXISTS temp.registry_touched")
    conn.execute("CREATE TEMP TABLE registry_touched (id TEXT PRIMARY KEY NOT NULL, baseline TEXT)")


def reconcile(conn: sqlite3.Connection) -> dict[str, Any]:
    """Settle which person every record belongs to; the totals of ``match_rows``.

    Durable: the issued home key, reviewed merges, and merges that rest on a
    shared Personenkennung (retired keys stay as aliases). Recomputed on every run: the name-based guesses
    (``_guess_merges``), which move a record's current person without retiring any
    key, so a guess that stops holding, or arrives in another order, leaves no trace.

    It runs at the end of a staged rebuild, on the connection that bound every
    live occurrence again, so a record nothing touched is stale and is ignored by
    every match. A connection that never started a build or bound anything has no
    touched set and is refused rather than read as "everything is stale"."""
    if not conn.execute("SELECT 1 FROM sqlite_temp_master WHERE name='registry_touched'").fetchone():
        raise RegistryError("reconcile runs only after a rebuild has bound its occurrences on this connection")
    validate(conn)
    require_applied_partitions(conn)
    data = corrections()
    touched = {row[0] for row in conn.execute("SELECT id FROM temp.registry_touched")}
    # Every record restarts from its durable home.
    for record in conn.execute("SELECT id, home_person_id FROM person_records").fetchall():
        _assign(conn, record["id"], resolve(conn, record["home_person_id"]))
    # The name check reads evidence the reset leaves alone, so it reads this load
    # before any merge; a refusal aborts the rebuild, which commits nothing.
    rows = _load_rows(conn, touched)
    require_reviewed_redner_ids(rows)
    # Durable merges: records that share a Personenkennung, then reviewed merges.
    for members in match_rows([row for row in rows if row["live"]], guesses=False)[0].values():
        merge(conn, sorted({resolve(conn, row["person_id"]) for row in members}))
    for keys, survivor in _reviewed_merge_groups(conn, data["merges"]):
        merge(conn, keys, survivor)
    totals = _guess_merges(conn, _load_rows(conn, touched))
    totals["same_person_unmatched"] = unmatched_same_person(rows)
    validate(conn)
    return totals


def validate(conn: sqlite3.Connection) -> None:
    seen: dict[str, str] = {}
    for row in conn.execute("SELECT id FROM persons"):
        if not valid_person_key(row[0]):
            raise RegistryError(f"Invalid registry person key {row[0]!r}; restore the build-store backup")
        if seen.setdefault(row[0].casefold(), row[0]) != row[0]:
            raise RegistryError(f"Registry person keys {seen[row[0].casefold()]!r} and {row[0]!r} differ only by case; restore the build-store backup")
    for row in conn.execute("SELECT id FROM person_aliases"):
        resolve(conn, row[0])
    for row in conn.execute("SELECT id, evidence_json FROM person_records"):
        try:
            if not isinstance(json.loads(row[1]), dict):
                raise ValueError("expected object")
        except ValueError as exc:
            raise RegistryError(f"Unreadable registry evidence {row[0]}: {exc}") from exc
    # Only the tables that point into the registry: reconcile runs this twice per
    # build, and the whole store is checked once at the end of a rebuild.
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    failures = [row for table in (*REGISTRY_TABLES, "mps") if table in tables
                for row in conn.execute(f"PRAGMA foreign_key_check({table})").fetchall()]
    if failures:
        raise RegistryError(f"Registry foreign-key violations: {failures[:3]}")


def require_current(conn: sqlite3.Connection) -> None:
    """A registry that exists must be complete and of this layout."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables.intersection(REGISTRY_TABLES):
        return
    if not set(REGISTRY_TABLES) <= tables:
        raise RegistryError("Incomplete person registry; restore the build-store backup")
    if "home_person_id" not in {row[1] for row in conn.execute("PRAGMA table_info(person_records)")}:
        raise RegistryError("Person registry from an unreleased A.2 draft cannot be carried forward; re-mint it by running --offline --repersist on a schema 2 build-store backup")


def copy_previous(previous: sqlite3.Connection, target: sqlite3.Connection) -> None:
    require_current(previous)
    tables = {row[0] for row in previous.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables.intersection(REGISTRY_TABLES):
        if "mps" in tables and "person_id" in {row[1] for row in previous.execute("PRAGMA table_info(mps)")}:
            raise RegistryError("Incomplete person registry; restore the build-store backup")
        return
    validate(previous)
    for table in REGISTRY_TABLES:
        columns = [row[1] for row in previous.execute(f"PRAGMA table_info({table})")]
        placeholders = ','.join('?' for _ in columns)
        target.executemany(f"INSERT INTO {table} VALUES ({placeholders})", [tuple(row) for row in previous.execute(f"SELECT * FROM {table}")])
    target.commit()
