"""The public changelog of a data release: ``changes.json`` and ``CHANGES.md``.

A release's changes are assembled from two sources. What the two manifests say
is derived here (the previous version, the export format, store schema, key
version and schema hash that moved, the change of the protocol, vote and row
counts, the codes a column newly or no longer holds, and the columns whose codes
cannot be compared), so it cannot be forgotten
or mistyped. What only a person knows is
authored in a small JSON file (summary, which schema changes were made and why,
which coverage was added, every correction with old value, new value and reason)
and is type-checked. A schema change the manifests detect but the authored file
does not describe refuses the release: each table and column that came, went or
changed its type needs an entry that names it, and no entry or correction may
name a table or column the two releases do not have. A count that fell needs its
reason. The first release needs no authored file.
Format: docs/data-changelog.md.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Any, Sequence

import confidential_requests
import release_version

CHANGES_FORMAT = 1
INITIAL_SUMMARY = "Erste Veröffentlichung."
SCHEMA_CHANGE_KINDS = ("added", "removed", "renamed", "retyped", "meaning", "table-added", "table-removed", "other")
# Manifest fields whose change is a schema change a reader must be told about.
SCHEMA_FIELDS = ("export_format", "store_schema", "key_version", "schema_hash")
_AUTHORED_KEYS = {"summary", "schema_changes", "coverage_added", "count_drops", "corrections", "notes"}
#: The counts of ``coverage`` whose fall a release has to explain.
DROP_COUNTS = ("protocols", "votes", "vote_members", "total_rows")
_CORRECTION_KEYS = {"table", "key", "column", "old", "new", "reason"}
_SCALAR = (str, int, float, bool, type(None))


class ChangesError(RuntimeError):
    """The changelog of a release cannot be assembled."""


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"{name} is not a JSON value")


def _finite_float(text: str) -> float:
    """A JSON number as float; an exponent past the float range (``1e999``)
    would read as infinity, which no strict JSON reader accepts."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{text} is outside the float range")
    return value


def load_authored(path: Path) -> dict[str, Any]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ChangesError(f"cannot read the changes file {path}: {exc}") from exc
    try:
        authored = json.loads(text, parse_constant=_refuse_constant, parse_float=_finite_float)
    # ValueError covers JSONDecodeError and an integer past the 4300-digit
    # limit; RecursionError a nesting deeper than the parser's stack.
    except (ValueError, RecursionError) as exc:
        raise ChangesError(f"the changes file {path} is not valid JSON: {exc}") from exc
    if authored is None:  # ``assemble`` reads None as "no file given"
        raise ChangesError(f"the changes file {path} holds null")
    return authored


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ChangesError(f"changes file: {where} must be non-empty text")
    return value.strip()


def _list(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise ChangesError(f"changes file: {where} must be a list")
    return value


def _object(value: Any, where: str, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ChangesError(f"changes file: {where} must be an object")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ChangesError(f"changes file: {where} has unknown fields {', '.join(unknown)}")
    return value


def _check_authored(authored: Any) -> dict[str, Any]:
    authored = _object(authored, "the file", _AUTHORED_KEYS)
    checked: dict[str, Any] = {"summary": _text(authored.get("summary"), "summary")}
    schema_changes = []
    for index, entry in enumerate(_list(authored.get("schema_changes", []), "schema_changes")):
        where = f"schema_changes[{index}]"
        entry = _object(entry, where, {"table", "column", "change", "description"})
        if entry.get("change") not in SCHEMA_CHANGE_KINDS:
            raise ChangesError(f"changes file: {where}.change must be one of {', '.join(SCHEMA_CHANGE_KINDS)}")
        column = entry.get("column")
        if column is not None:
            column = _text(column, f"{where}.column")
        schema_changes.append(
            {"table": _text(entry.get("table"), f"{where}.table"), "column": column, "change": entry["change"], "description": _text(entry.get("description"), f"{where}.description")}
        )
    checked["schema_changes"] = schema_changes
    coverage_added = []
    for index, entry in enumerate(_list(authored.get("coverage_added", []), "coverage_added")):
        entry = _object(entry, f"coverage_added[{index}]", {"description"})
        coverage_added.append({"description": _text(entry.get("description"), f"coverage_added[{index}].description")})
    checked["coverage_added"] = coverage_added
    count_drops: list[dict[str, str]] = []
    for index, entry in enumerate(_list(authored.get("count_drops", []), "count_drops")):
        where = f"count_drops[{index}]"
        entry = _object(entry, where, {"count", "reason"})
        if entry.get("count") not in DROP_COUNTS:
            raise ChangesError(f"changes file: {where}.count must be one of {', '.join(DROP_COUNTS)}")
        if any(entry["count"] == other["count"] for other in count_drops):
            raise ChangesError(f"changes file: {where} names {entry['count']} a second time")
        count_drops.append({"count": entry["count"], "reason": _text(entry.get("reason"), f"{where}.reason")})
    checked["count_drops"] = count_drops
    corrections = []
    for index, entry in enumerate(_list(authored.get("corrections", []), "corrections")):
        where = f"corrections[{index}]"
        entry = _object(entry, where, _CORRECTION_KEYS)
        for field in ("old", "new"):
            if field not in entry:
                raise ChangesError(f"changes file: {where} needs {field} (use null for a missing value)")
            if not isinstance(entry[field], _SCALAR):
                raise ChangesError(f"changes file: {where}.{field} must be a text, number, true/false or null")
        if entry["old"] == entry["new"] and type(entry["old"]) is type(entry["new"]):
            raise ChangesError(f"changes file: {where} changes nothing (old equals new)")
        # The row is named by table, key and column, in that order.
        correction = {name: _text(entry.get(name), f"{where}.{name}") for name in ("table", "key", "column")}
        correction.update(old=entry["old"], new=entry["new"], reason=_text(entry.get("reason"), f"{where}.reason"))
        corrections.append(correction)
    checked["corrections"] = corrections
    checked["notes"] = [_text(note, f"notes[{index}]") for index, note in enumerate(_list(authored.get("notes", []), "notes"))]
    return checked


def _entries(source: dict[str, Any], field: str, where: str) -> list[dict[str, Any]]:
    """A list of objects in a manifest, empty where it is absent. Only the manifest being released was checked before."""
    entries = source.get(field) or []
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise ChangesError(f"{where} gives {field} that are no list of objects")
    return entries


def _columns(source: dict[str, Any], where: str) -> dict[str, dict[str, tuple[Any, ...]]]:
    """The tables of a manifest ``code_lists`` has checked: name -> column -> what the schema says of it.
    ``fk`` names one target alone, so the foreign keys with their ON DELETE are read from the table's own list."""
    tables = {}
    for table in source.get("tables") or []:
        keys = _entries(table, "foreign_keys", f"{where}, table {table['name']},")
        tables[table["name"]] = {column["name"]: (*(column.get(field) for field in ("type", "pk", "notnull", "fk")),
                                                  sorted(str([key.get(part) for part in ("to_table", "to_column", "on_delete")])
                                                         for key in keys if key.get("from") == column["name"]))
                                 for column in table["columns"]}
    return tables


def _file_columns(source: dict[str, Any], where: str, tables: dict[str, dict[str, tuple[Any, ...]]]) -> dict[str, list[str] | None]:
    """The files of a release that hold published figures beside its tables: a
    table's CSV and a recipe's result with their columns, every other file with None."""
    files: dict[str, list[str] | None] = {"datenstand.json": None}
    for entry in _entries(source, "files", where):
        if not isinstance(entry.get("name"), str):
            raise ChangesError(f"{where} gives files without a name")
        # ``data_export`` names it <table>-<version>.csv.gz, and a table's name holds no hyphen.
        files[entry["name"]] = list(tables.get(entry["name"].partition("-")[0], {})) if entry.get("kind") == "table_csv" else None
    for recipe in _entries(source, "recipes", where):
        file, columns = recipe.get("file"), recipe.get("columns")
        if not isinstance(file, str) or not isinstance(columns, list) or not all(isinstance(column, str) for column in columns):
            raise ChangesError(f"{where} gives recipes without a file name or a list of column names")
        if file in files:
            files[file] = columns
    return files


def _schema_moves(now: dict[str, dict[str, Any]], before: dict[str, dict[str, Any]]) -> list[tuple[str, str | None]]:
    """The tables (column None) and the columns of kept tables that came, went or changed their type."""
    moved: list[tuple[str, str | None]] = [(table, None) for table in sorted(now.keys() ^ before.keys())]
    return moved + [(table, column) for table in sorted(now.keys() & before.keys()) for column in sorted(now[table].keys() | before[table].keys())
                    if now[table].get(column) != before[table].get(column)]


def detected_schema(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The fields that say the schema changed, which a release has to describe under schema_changes."""
    return {field: {"old": previous.get(field), "new": current.get(field)} for field in SCHEMA_FIELDS if previous.get(field) != current.get(field)}


def _names(description: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", description) is not None


def told(schema_changes: list[dict[str, Any]], table: str, column: str | None) -> bool:
    """Whether a changes file's entries speak of a table (column None) or column that came, went or changed its type."""
    if column is None:
        return any(entry["table"] == table or entry["change"] == "renamed" and entry["column"] is None and _names(entry["description"], table)
                   for entry in schema_changes)
    return any(entry["table"] == table and (entry["column"] == column or _names(entry["description"], column)) for entry in schema_changes)


def schema_entries(previous: dict[str, Any], current: dict[str, Any]) -> list[dict[str, Any]]:
    """The schema_changes entries a release needs, with the descriptions left to a person. A rename reads as one that
    went and one that came."""
    if not detected_schema(previous, current):
        return []
    now, before = _columns(current, "the manifest"), _columns(previous, "the previous manifest")
    entries = []
    for table, column in _schema_moves(now, before) if now and before else []:
        here, there = (table in tables and (column is None or column in tables[table]) for tables in (now, before))
        change = "retyped" if here and there else "added" if here else "removed"
        entries.append({"table": table, "column": column, "change": f"table-{change}" if column is None else change, "description": ""})
    return entries or [{"table": "datenstand.json", "column": None, "change": "other", "description": ""}]


def _check_against_manifests(checked: dict[str, Any], manifest: dict[str, Any], previous_manifest: dict[str, Any]) -> None:
    """Refuse an entry of the changes file that does not fit the tables of the
    two releases, and a table or column that came, went or changed its type
    without an entry that names it. An entry names a column in ``column`` or, for
    its own table, in ``description``: so one entry can tell a rename or several
    columns. Nothing is checked where a manifest lists no tables, which only one
    before CODES_FORMAT may."""
    now, before = _columns(manifest, "the manifest"), _columns(previous_manifest, "the previous manifest")
    if not now or not before:
        return
    files, old_files = _file_columns(manifest, "the manifest", now), _file_columns(previous_manifest, "the previous manifest", before)

    def has(tables: dict[str, dict[str, Any]], table: str, column: str | None) -> bool:
        return table in tables and (column is None or column in tables[table])

    for index, entry in enumerate(checked["schema_changes"]):
        table, column, change = entry["table"], entry["column"], entry["change"]
        name = table if column is None else f"{table}.{column}"
        where = f"changes file: schema_changes[{index}] ({name}, {change})"
        if change == "other" and column is None and table in files:
            continue
        here, there = has(now, table, column), has(before, table, column)
        if not here and not there:
            raise ChangesError(f"{where} names no table or column of this release or the previous one")
        if change.startswith("table-") and column is not None:
            raise ChangesError(f"{where} is about a whole table: column must be null")
        if change in ("added", "removed", "retyped") and column is None:
            raise ChangesError(f"{where} needs a column; for a whole table use table-added or table-removed")
        problem = None
        if change in ("added", "table-added") and there:
            problem = "the previous release has it too"
        elif change in ("removed", "table-removed") and here:
            problem = "this release still has it"
        elif change == "renamed" and here and there:
            problem = "both releases have it under this name"
        elif change == "renamed":
            mine, other = (now, before) if here else (before, now)
            instead = other.keys() - mine.keys() if column is None else other.get(table, {}).keys() - mine.get(table, {}).keys()
            if not any(_names(entry["description"], candidate) for candidate in instead):
                problem = (f"its description has to name what the {'previous' if here else 'new'} release has instead, "
                           + (f"one of {', '.join(sorted(instead))}" if instead else "and that release has nothing this one lacks"))
        elif change in ("meaning", "retyped") and not (here and there):
            problem = "only one of the two releases has it"
        elif change == "retyped" and now[table][column] == before[table][column]:
            problem = "its type is the same in both releases"
        if problem:
            raise ChangesError(f"{where} does not fit the manifests: {problem}")
    for index, entry in enumerate(checked["corrections"]):
        table, column = entry["table"], entry["column"]
        # A row that is gone is named by its whole key: "vote_id, mp_id".
        parts = column.split(", ")
        in_table = any(all(has(tables, table, name) for name in parts) for tables in (now, before))
        in_file = any(table in held and (held[table] is None or column in held[table] or all(name in held[table] for name in parts))
                      for held in (files, old_files))
        if not (in_table or in_file):
            raise ChangesError(f"changes file: corrections[{index}] names {entry['table']}.{entry['column']}, "
                               "which neither this release nor the previous one has")

    untold = [table if column is None else f"{table}.{column}" for table, column in _schema_moves(now, before)
              if not told(checked["schema_changes"], table, column)]
    if untold:
        raise ChangesError(f"the changes file has no entry under schema_changes for what came, went or changed its type: {', '.join(untold)}")


def fallen_counts(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, dict[str, int]]:
    """The counts a release has to explain, because the new manifest holds less than the previous one."""
    counts = {"protocols": _delta(previous, current, "protocols", "count"), "votes": _delta(previous, current, "votes", "count"),
              "vote_members": _delta(previous, current, "votes", "members"), "total_rows": _delta(previous, current, "total_rows")}
    return {name: counts[name] for name in DROP_COUNTS if type(counts[name]["old"]) is int and type(counts[name]["new"]) is int
            and counts[name]["new"] < counts[name]["old"]}


def _check_count_drops(checked: dict[str, Any], coverage: dict[str, dict[str, Any]], fallen: dict[str, dict[str, int]]) -> None:
    """Every count that fell has its reason, and no other has one."""
    named = {entry["count"] for entry in checked["count_drops"]}
    if missing := [name for name in DROP_COUNTS if name in fallen and name not in named]:
        raise ChangesError("this release holds less than the previous one; give the reason under count_drops in the changes file for "
                           + ", ".join(f"{name} ({coverage[name]['old']} to {coverage[name]['new']})" for name in missing))
    if extra := [name for name in DROP_COUNTS if name in named and name not in fallen]:
        raise ChangesError(f"changes file: count_drops explains {', '.join(extra)}, which did not fall")


def _delta(previous: dict[str, Any] | None, current: dict[str, Any], *path: str) -> dict[str, Any]:
    def dig(source: Any) -> Any:
        for key in path:
            source = source.get(key) if isinstance(source, dict) else None
        return source

    return {"old": dig(previous) if previous is not None else None, "new": dig(current)}


#: A release may add at most this many newly withheld units (ADR 0005, D9), Reden
#: or not (a Beitrag still needs the owner's reading, decision of 2026-12-14),
#: unless the owner confirms each by key; a change is recorded in the data changelog.
WITHHELD_CAP = 2


#: The first export format whose manifest lists its withheld Reden (ADR 0005).
WITHHELD_LIST_FORMAT = 17

#: The first export format whose manifest lists its erased Beiträge
#: (``withheld_beitraege``, ADR 0007) and whose withheld reasons include ``erased``.
ERASED_LIST_FORMAT = 30

#: The first export format whose manifest gives each withheld_reden entry its would_be.
WOULD_BE_LIST_FORMAT = 37

#: The first export format whose manifest lists the nested Reden that count as
#: withheld Reden (``withheld_nested_reden``, ADR 0005).
NESTED_LIST_FORMAT = 40

#: The first export format whose manifest lists the codes each coded column holds
#: (``tables[].columns[].codes``, ``data_export.coded_columns``).
CODES_FORMAT = 50

#: The reason code of an erasure (speech_kinds.ERASED): a change to or from it is
#: listed and capped although the key stays withheld (ADR 0007, D10).
ERASED = "erased"

#: The fields of one withheld_reden or withheld_beitraege entry, each non-blank text.
WITHHELD_FIELDS = ("document_number", "rede_id", "reason")

#: The field a withheld_reden entry adds: what the unit would be if accepted
#: (``withheld_units.would_be``, which erste-reden reads). withheld_beitraege has none.
WOULD_BE = "would_be"


def _withheld_key(unit: dict[str, Any]) -> str:
    """The one key of a withheld Rede, for the manifest list and the exported rows alike."""
    return f"{unit.get('document_number')} {unit.get('rede_id')}"


def withheld_list(source: dict[str, Any], where: str, *, required: bool = True,
                  field_name: str = "withheld_reden", require_would_be: bool = True) -> dict[str, dict[str, Any]]:
    """The manifest's withheld Reden (or, with ``field_name`` "withheld_beitraege",
    its erased Beiträge) by key, refused unless the list is there and well formed.
    The release cap and the changelog read it, so a missing, null or malformed
    list may not pass as "none withheld" (P2). ``required`` False lets an absent
    list mean none (a manifest before WITHHELD_LIST_FORMAT or ERASED_LIST_FORMAT).
    Each withheld_reden entry carries its ``would_be`` as non-blank text;
    ``require_would_be`` False lets it be absent or null (a previous manifest or
    store written before it was listed), though a present one must still be text."""
    units = source.get(field_name)
    if units is None and not required:
        return {}
    if not isinstance(units, list):
        raise ChangesError(f"{where} carries no {field_name} list (ADR 0005, ADR 0007); export it again")
    keyed: dict[str, dict[str, Any]] = {}
    for index, unit in enumerate(units):
        label = f"{where} {field_name}[{index}]"
        if not isinstance(unit, dict):
            raise ChangesError(f"{label} is not an object")
        for field in WITHHELD_FIELDS:
            if not isinstance(unit.get(field), str) or not unit[field].strip():
                raise ChangesError(f"{label}.{field} must be non-empty text")
        would_be = unit.get(WOULD_BE)
        if field_name == "withheld_reden" and (require_would_be or would_be is not None) and (
                not isinstance(would_be, str) or not would_be.strip()):
            raise ChangesError(f"{label}.{WOULD_BE} must be non-empty text")
        key = _withheld_key(unit)
        if key in keyed:
            raise ChangesError(f"{label} names {key} a second time")
        keyed[key] = unit
    return keyed


def _nested_key(turn: dict[str, Any]) -> tuple[str, str, int]:
    """The one key of a nested Rede, for the manifest list and the exported rows alike."""
    return turn["document_number"], turn["rede_id"], turn["marker"]


def nested_list(source: dict[str, Any], where: str, *, required: bool = True) -> dict[tuple[str, str, int], dict[str, Any]] | None:
    """The manifest's nested Reden (``withheld_nested_reden``: the turns of other
    speakers inside a withheld unit that its entry reads as a whole Rede, so that
    they count as withheld Reden) by key, refused unless the list is there and
    well formed. Where it may be absent (``required`` False), None: that source
    did not say which nested Reden counted, which is not "none counted"."""
    turns = source.get("withheld_nested_reden")
    if turns is None and not required:
        return None
    if not isinstance(turns, list):
        raise ChangesError(f"{where} carries no withheld_nested_reden list (ADR 0005); export it again")
    keyed: dict[tuple[str, str, int], dict[str, Any]] = {}
    for index, turn in enumerate(turns):
        label = f"{where} withheld_nested_reden[{index}]"
        if not isinstance(turn, dict):
            raise ChangesError(f"{label} is not an object")
        for field in ("document_number", "rede_id"):
            if not isinstance(turn.get(field), str) or not turn[field].strip():
                raise ChangesError(f"{label}.{field} must be non-empty text")
        if type(turn.get("marker")) is not int:  # True is an int to isinstance
            raise ChangesError(f"{label}.marker must be an integer")
        key = _nested_key(turn)
        if key in keyed:
            raise ChangesError(f"{label} names {nested_label(key)} a second time")
        keyed[key] = turn
    return keyed


def nested_label(key: tuple[str, str, int]) -> str:
    """A nested Rede's key as a refusal names it."""
    number, rede_id, marker = key
    return f"{number} {rede_id} marker {marker}"


def _before(source: dict[str, Any] | None, export_format: int) -> bool:
    fmt = (source or {}).get("export_format")
    return type(fmt) is int and fmt < export_format


def withheld_changes(manifest: dict[str, Any], previous_manifest: dict[str, Any] | None) -> dict[str, list[dict[str, Any]] | None]:
    """The withheld Reden this release adds and releases against the previous
    one (D5); the keys withheld in both whose reason changed to or from
    ``erased``, with the previous reason (ADR 0007, D10); the keys withheld in
    both whose ``would_be`` changed, with the previous one, where both entries
    carry it (a previous manifest before WOULD_BE_LIST_FORMAT may lack the
    field, and so may a store row that names no export format); and the erased
    Beiträge it adds and releases. A previous manifest before
    WITHHELD_LIST_FORMAT or ERASED_LIST_FORMAT may lack a list: it held none.
    Last, the nested Reden that count as withheld Reden under a key new to the
    list, and those that no longer do; both None where a source does not list
    them (a manifest before NESTED_LIST_FORMAT, a store without the column),
    since it may well have counted some.
    The initial release lists every withheld unit and nested Rede as added."""
    current = withheld_list(manifest, "the manifest")
    beitraege = withheld_list(manifest, "the manifest", field_name="withheld_beitraege",
                              required=not _before(manifest, ERASED_LIST_FORMAT))
    previous: dict[str, dict[str, Any]] = {}
    previous_beitraege: dict[str, dict[str, Any]] = {}
    if previous_manifest is not None:
        previous = withheld_list(previous_manifest, "the previous manifest",
                                 required=not _before(previous_manifest, WITHHELD_LIST_FORMAT),
                                 # Every manifest carries export_format; the build summary's store rows carry none, and a
                                 # schema-18 store has no would_be, so only a manifest that says its format is held to it.
                                 require_would_be="export_format" in previous_manifest
                                 and not _before(previous_manifest, WOULD_BE_LIST_FORMAT))
        previous_beitraege = withheld_list(previous_manifest, "the previous manifest", field_name="withheld_beitraege",
                                           required=not _before(previous_manifest, ERASED_LIST_FORMAT))
    nested = nested_list(manifest, "the manifest", required=not _before(manifest, NESTED_LIST_FORMAT))
    previous_nested: dict[tuple[str, str, int], dict[str, Any]] | None = {}
    if previous_manifest is not None:
        # As for would_be above: a store row of the build summary names no export_format, and its store may lack the column.
        previous_nested = nested_list(previous_manifest, "the previous manifest",
                                      required="export_format" in previous_manifest
                                      and not _before(previous_manifest, NESTED_LIST_FORMAT))
    nested_known = nested is not None and previous_nested is not None
    return {
        "added": [current[key] for key in sorted(current.keys() - previous.keys())],
        "released": [previous[key] for key in sorted(previous.keys() - current.keys())],
        "reason_changed": [
            {**current[key], "previous_reason": previous[key]["reason"]}
            for key in sorted(current.keys() & previous.keys())
            if current[key]["reason"] != previous[key]["reason"] and ERASED in (current[key]["reason"], previous[key]["reason"])
        ],
        "would_be_changed": [
            {**current[key], "previous_would_be": previous[key][WOULD_BE]}
            for key in sorted(current.keys() & previous.keys())
            if previous[key].get(WOULD_BE) is not None and current[key][WOULD_BE] != previous[key][WOULD_BE]
        ],
        "beitraege_added": [beitraege[key] for key in sorted(beitraege.keys() - previous_beitraege.keys())],
        "beitraege_released": [previous_beitraege[key] for key in sorted(previous_beitraege.keys() - beitraege.keys())],
        "nested_added": [nested[key] for key in sorted(nested.keys() - previous_nested.keys())] if nested_known else None,
        "nested_removed": [previous_nested[key] for key in sorted(previous_nested.keys() - nested.keys())] if nested_known else None,
    }


def code_lists(source: dict[str, Any], where: str, *, required: bool = True) -> dict[tuple[str, str], list[str]] | None:
    """The codes the manifest says each coded column holds, by (table, column),
    refused where a list, a table or a column is malformed. Where the manifest names none at all:
    None if it may (``required`` False: it did not say, which is not "no codes"),
    else refused."""
    def named(entries: Any) -> bool:
        return isinstance(entries, list) and all(isinstance(entry, dict) and isinstance(entry.get("name"), str) for entry in entries)

    tables = source.get("tables") or []
    if not named(tables) or not all(named(table.get("columns")) for table in tables):
        raise ChangesError(f"{where} gives tables that are no list of named tables with named columns")
    lists: dict[tuple[str, str], list[str]] = {}
    for table in tables:
        for column in table["columns"]:
            if "codes" not in column:
                continue
            codes = column["codes"]
            label = f"{where} gives {table['name']}.{column['name']} codes that"
            if not isinstance(codes, list) or not all(isinstance(code, str) and code.strip() for code in codes):
                raise ChangesError(f"{label} are no list of non-empty texts")
            if len(set(codes)) != len(codes):
                raise ChangesError(f"{label} name one twice")
            lists[table["name"], column["name"]] = codes
    if not lists:
        if required:
            raise ChangesError(f"{where} lists the codes of no column; export it again")
        return None
    return lists


def _column_names(source: dict[str, Any]) -> set[tuple[str, str]]:
    """Every (table, column) of a manifest whose tables ``code_lists`` has checked."""
    return {(table["name"], column["name"]) for table in source.get("tables") or [] for column in table["columns"]}


def code_changes(manifest: dict[str, Any], previous_manifest: dict[str, Any] | None) -> dict[str, list[dict[str, str]] | None]:
    """The codes a column holds in this release and not in the previous one, and
    the reverse. The manifests hold what the exported rows hold, so a code the
    codebook described before any row had it counts as new here. Only columns
    both list are compared. ``codes_unknown`` names each column that both
    manifests have and only one lists codes for, with the side that lacks the
    list (``missing_in``): a reworded ``unit`` adds or drops one without moving
    the schema hash. A new or dropped column is a schema change, which the
    author describes. All three None where a manifest before CODES_FORMAT lists
    no codes; all empty for the first release, which has nothing to compare
    with."""
    current = code_lists(manifest, "the manifest", required=not _before(manifest, CODES_FORMAT))
    if previous_manifest is None:
        return {"codes_added": [], "codes_removed": [], "codes_unknown": []}
    previous = code_lists(previous_manifest, "the previous manifest", required=not _before(previous_manifest, CODES_FORMAT))
    if current is None or previous is None:
        return {"codes_added": None, "codes_removed": None, "codes_unknown": None}

    def only_in(here: dict[tuple[str, str], list[str]], there: dict[tuple[str, str], list[str]]) -> list[dict[str, str]]:
        return [{"table": key[0], "column": key[1], "code": code}
                for key in sorted(here.keys() & there.keys()) for code in sorted(set(here[key]) - set(there[key]))]

    in_both = _column_names(manifest) & _column_names(previous_manifest)
    unknown = [{"table": key[0], "column": key[1], "missing_in": "previous" if key in current else "current"}
               for key in sorted(in_both & (current.keys() ^ previous.keys()))]
    return {"codes_added": only_in(current, previous), "codes_removed": only_in(previous, current), "codes_unknown": unknown}


def listed_as_erased(changes: dict[str, Any]) -> set[str]:
    """The keys this release newly lists as erased: an added erased Beitrag, an
    added erased Rede, or a Rede whose reason turned to ``erased``. A unit that
    left one list and joined the other as erased is among them: it is still
    erased."""
    units = [*(changes.get("withheld_beitraege_added") or []),
             *(unit for unit in [*(changes.get("withheld_reden_added") or []), *(changes.get("withheld_reason_changed") or [])]
               if unit["reason"] == ERASED)]
    return {_withheld_key(unit) for unit in units}


def withheld_fields(manifest: dict[str, Any], previous_manifest: dict[str, Any] | None) -> dict[str, list[dict[str, Any]] | None]:
    """The eight ``withheld_*`` entries of a release's changes, as ``assemble``
    stores them (``withheld_changes`` under the names CHANGES.json carries).
    The build's run summary reads the same sets from its two stores."""
    withheld = withheld_changes(manifest, previous_manifest)
    return {
        # ADR 0005, D5: every withheld Rede this release adds or releases, with its reason.
        "withheld_reden_added": withheld["added"],
        "withheld_reden_released": withheld["released"],
        # ADR 0007, D10: a key whose reason turned to or from erased, and the erased Beiträge.
        "withheld_reason_changed": withheld["reason_changed"],
        # A key whose would_be changed (an edited reads_as): it moves erste-reden, withholds no new text, so no cap.
        "withheld_would_be_changed": withheld["would_be_changed"],
        "withheld_beitraege_added": withheld["beitraege_added"],
        "withheld_beitraege_released": withheld["beitraege_released"],
        # A nested Rede whose key joined or left the list (an edited turns reading): it moves the withheld-Reden count,
        # withholds no new text, so no cap. Both None where the previous list is not known.
        "withheld_nested_reden_added": withheld["nested_added"],
        "withheld_nested_reden_removed": withheld["nested_removed"],
    }


def capped_units(changes: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The units a release's ``withheld_*`` entries count toward WITHHELD_CAP,
    by key (D9, ADR 0005; D10, ADR 0007): newly withheld units, keys whose
    reason turned to or from ``erased``, released erased Reden, and erased
    Beiträge added or released. A released Rede withheld for another reason does
    not count, and neither does a changed would_be or a nested Rede that newly
    counts: the cap catches parser drift, and the owner writes those readings
    (decision of 2026-12-19, ADR 0005). By key: a key that moves between the two lists is in an added and
    a released entry, and is one unit (ADR 0007, "Releases")."""
    released_erased = [unit for unit in changes.get("withheld_reden_released") or [] if unit["reason"] == ERASED]
    return {_withheld_key(unit): unit for unit in
            [*(changes.get("withheld_reden_added") or []), *(changes.get("withheld_reason_changed") or []),
             *released_erased, *(changes.get("withheld_beitraege_added") or []),
             *(changes.get("withheld_beitraege_released") or [])]}


def assemble(
    *,
    version: str,
    released: date,
    manifest: dict[str, Any],
    previous_manifest: dict[str, Any] | None,
    authored: Any,
) -> dict[str, Any]:
    """The changes of release ``version`` (machine-readable); raises ChangesError."""
    if not release_version.is_version(version):
        raise ChangesError(f"{version!r} is not a release version")
    initial = previous_manifest is None
    previous_version = None
    if not initial:
        previous_version = previous_manifest.get("tag")
        if not release_version.is_version(previous_version):
            raise ChangesError(f"the previous manifest's tag {previous_version!r} is not a release version")
        if release_version.version_key(previous_version) >= release_version.version_key(version):
            raise ChangesError(f"the previous version {previous_version} is not earlier than {version}")
    if authored is None:
        if not initial:
            raise ChangesError(f"release {version} follows {previous_version} and needs a changes file (--changes)")
        checked: dict[str, Any] = {"summary": INITIAL_SUMMARY, "schema_changes": [], "coverage_added": [], "count_drops": [], "corrections": [], "notes": []}
    else:
        checked = _check_authored(authored)
        if initial and (checked["corrections"] or checked["schema_changes"] or checked["count_drops"]):
            raise ChangesError("an initial release has nothing to correct, migrate or lose: drop corrections, schema_changes and count_drops from the changes file")
    # Before anything compares the two manifests: a list the cap cannot trust
    # is the first thing to refuse.
    withheld = withheld_fields(manifest, previous_manifest)
    codes = code_changes(manifest, previous_manifest)
    detected = {} if initial else detected_schema(previous_manifest, manifest)
    if detected and not checked["schema_changes"]:
        raise ChangesError(
            f"the schema changed since {previous_version} ({', '.join(detected)}) but the changes file lists no schema_changes: describe them"
        )
    if not initial:
        _check_against_manifests(checked, manifest, previous_manifest)
    coverage = {
        "protocols": _delta(previous_manifest, manifest, "protocols", "count"),
        "first_protocol": _delta(previous_manifest, manifest, "protocols", "first"),
        "last_protocol": _delta(previous_manifest, manifest, "protocols", "last"),
        "last_protocol_date": _delta(previous_manifest, manifest, "protocols", "to"),
        "votes": _delta(previous_manifest, manifest, "votes", "count"),
        "vote_members": _delta(previous_manifest, manifest, "votes", "members"),
        "total_rows": _delta(previous_manifest, manifest, "total_rows"),
    }
    _check_count_drops(checked, coverage, fallen_counts(previous_manifest, manifest) if previous_manifest is not None else {})
    return {
        "changes_format": CHANGES_FORMAT,
        "version": version,
        "tag": release_version.tag_for(version),
        "released": released.isoformat(),
        "previous_version": previous_version,
        "initial_release": initial,
        "export_format": manifest.get("export_format"),
        "store_schema": manifest.get("store_schema"),
        "key_version": manifest.get("key_version"),
        "schema_hash": manifest.get("schema_hash"),
        "summary": checked["summary"],
        "schema_changed": bool(detected),
        "detected": detected,
        "schema_changes": checked["schema_changes"],
        **codes,
        "coverage": coverage,
        "coverage_added": checked["coverage_added"],
        "count_drops": checked["count_drops"],
        **withheld,
        "corrections": checked["corrections"],
        "notes": checked["notes"],
    }


def _cell(value: Any) -> str:
    text = "leer" if value is None else str(value)
    return " ".join(text.replace("|", "\\|").split())


def _correction_cells(old: Any, new: Any) -> tuple[str, str]:
    """The two values of a correction as CHANGES.md prints them. Where they would
    read the same ("1" and 1), each says what it is."""
    cells = _cell(old), _cell(new)
    if cells[0] != cells[1]:
        return cells
    if type(old) is type(new):  # ``_cell`` folds whitespace, and only that
        return cells[0], f"{cells[1]} (nur Leerraum geändert)"
    kinds = {str: "Text", bool: "Wahrheitswert", int: "Zahl", float: "Zahl", type(None): "kein Wert"}
    return f"{cells[0]} ({kinds[type(old)]})", f"{cells[1]} ({kinds[type(new)]})"


def _change(delta: dict[str, Any]) -> str:
    old, new = delta["old"], delta["new"]
    return f"{_cell(new)}" if old is None else (f"{_cell(old)} → {_cell(new)}" if old != new else f"{_cell(new)} (unverändert)")


def _released_rede_line(unit: dict[str, Any], erased: set[str]) -> str:
    """What became of a key that left withheld_reden. It says only what the two
    manifests show: a key in ``erased`` moved to the Beiträge; any other may
    have been renumbered (a position-built key, ADR 0004) or its sitting left
    the export, so its line speaks of the key, and no line claims the text is
    back."""
    if _withheld_key(unit) in erased:
        label = "jetzt als entfernter Beitrag geführt"
    elif unit["reason"] == ERASED:
        label = "unter diesem Schlüssel nicht mehr als entfernt geführt"
    else:
        label = "unter diesem Schlüssel nicht mehr zurückgehalten"
    return f"- {label}: {_cell(unit['document_number'])} {_cell(unit['rede_id'])} (zuvor: {_cell(unit['reason'])})"


def _released_beitrag_line(unit: dict[str, Any], erased: set[str]) -> str:
    """What became of a key that left withheld_beitraege, as ``_released_rede_line``.
    withheld_reden holds erased Reden and units read as a Beitrag kind alike, so
    the line says Einheit: the manifest lists every withheld unit, and only those
    ``validate_dip_protocol.WOULD_BE_REDE`` holds are withheld Reden (owner
    decision 2026-12-14)."""
    label = ("jetzt als entfernte Einheit geführt" if _withheld_key(unit) in erased
             else "unter diesem Schlüssel nicht mehr als entfernt geführt")
    return f"- {label}: {_cell(unit['document_number'])} {_cell(unit['rede_id'])}"


def file_guide(files: list[dict[str, Any]], citation: str) -> list[str]:
    """What a reader of the release page needs to use its files: where to start,
    what each file holds, how to check them and how to cite the version.
    ``files`` is the manifest's list."""
    (sqlite,) = [entry["name"] for entry in files if entry["kind"] == "sqlite"]
    (speeches,) = [entry["name"] for entry in files if entry["kind"] == "table_csv" and entry["name"].partition("-")[0] == "speeches"]
    return [
        "## Dateien dieser Version", "",
        f"Zum Einstieg genügen zwei Dateien: `README.de.md` (auf Englisch `README.en.md`) führt kurz in die Daten ein, `{sqlite}` ist die Datenbank mit allen Tabellen. "
        "Maßgeblich ist die Datenbank, denn CSV unterscheidet einen leeren nicht von einem fehlenden Wert.", "",
        "| Datei | Inhalt |", "|---|---|",
        "| `README.de.md`, `README.en.md` | Erste Schritte: welche Tabelle welche Frage beantwortet, drei Abfragen, was man nicht schließen darf |",
        f"| `{sqlite}` | SQLite-Datenbank mit allen Tabellen; vor dem Öffnen mit gzip entpacken |",
        "| `DATA.md` | Bedeutung jeder Tabelle und Spalte, Methoden, Abdeckung und bekannte Grenzen |",
        f"| `{speeches}` und die anderen `*.csv.gz` | je eine Tabelle der Datenbank als CSV, mit gzip gepackt; diese enthält die gespeicherten Reden |",
        "| `recipe-*.csv` | Ergebnisse der SQL-Rezepte aus `DATA.md` |",
        "| `LICENSE-DATA.md` | Lizenzen und Nutzungsbedingungen je Quelle |",
        "| `datenstand.json` | Version, Schema, Abdeckung und Dateiliste für Programme |",
        "| `CHANGES.md`, `changes.json` | Änderungen dieser Version, als Text und für Programme |",
        "| `SHA256SUMS` | Prüfsummen aller anderen Dateien |", "",
        "**Prüfen:** Alle Dateien in einen Ordner laden und dort `shasum -a 256 -c SHA256SUMS` ausführen, unter Linux auch `sha256sum -c SHA256SUMS`. Hinter jeder "
        "unveränderten Datei steht `OK`. Wer nur einen Teil geladen hat, hängt `--ignore-missing` an.", "",
        f"**Zitieren:** {citation}. Die verwendete Datei und ihre Prüfsumme aus `SHA256SUMS` mit angeben.", "",
    ]


def render_markdown(changes: dict[str, Any], guide: Sequence[str] = ()) -> str:
    """CHANGES.md, which is also the text of the GitHub release. The release
    script passes ``file_guide``'s section as ``guide``."""
    lines = [
        f"# Änderungen in Version {changes['version']}",
        "",
        f"Veröffentlicht am {changes['released']} · Tag `{changes['tag']}` · Exportformat {changes['export_format']} · "
        f"Store-Schema {changes['store_schema']} · Schlüsselversion {changes['key_version']}",
        "",
    ]
    if changes["previous_version"]:
        lines += [f"Vorherige Version: {changes['previous_version']}", ""]
    lines += [changes["summary"], "", *guide]
    lines += ["## Schemaänderungen", ""]
    if changes["schema_changes"]:
        for entry in changes["schema_changes"]:
            target = f"`{entry['table']}.{entry['column']}`" if entry["column"] else f"`{entry['table']}`"
            lines.append(f"- {target} ({entry['change']}): {_cell(entry['description'])}")
        # A change of meaning moves no manifest field; then there is nothing to cite.
        if changes["detected"]:
            lines += ["", "Geändert laut Manifest: " + ", ".join(f"{name} ({_change(delta)})" for name, delta in changes["detected"].items()) + "."]
    else:
        lines.append("Keine Schemaänderungen.")
    codes_added, codes_removed = changes["codes_added"], changes["codes_removed"]
    codes_unknown = changes["codes_unknown"]
    if codes_added is None or codes_added or codes_removed or codes_unknown:
        lines += ["", "Codes in den Daten:", ""]
        if codes_added is None:
            lines.append("- Änderungen nicht bekannt: Das Manifest der vorherigen Version führt keine Codes.")
        lines += [f"- `{entry['table']}.{entry['column']}`: `{_cell(entry['code'])}` {label}"
                  for label, entries in (("kommt neu vor", codes_added), ("kommt nicht mehr vor", codes_removed)) for entry in entries or []]
        lines += [f"- `{entry['table']}.{entry['column']}`: Änderungen nicht bekannt, denn das Manifest "
                  f"{'der vorherigen Version' if entry['missing_in'] == 'previous' else 'dieser Version'} enthält für diese Spalte keine Codeliste."
                  for entry in codes_unknown or []]
    lines += ["", "## Abdeckung", ""]
    coverage = changes["coverage"]
    reasons = {entry["count"]: entry["reason"] for entry in changes["count_drops"]}
    for label, key in (
        ("Plenarprotokolle", "protocols"),
        ("Letztes Protokoll", "last_protocol"),
        ("Letztes Sitzungsdatum", "last_protocol_date"),
        ("Namentliche Abstimmungen", "votes"),
        ("Einzelstimmen", "vote_members"),
        ("Zeilen insgesamt", "total_rows"),
    ):
        lines.append(f"- {label}: {_change(coverage[key])}" + (f". Grund: {_cell(reasons[key])}" if key in reasons else ""))
    if changes["coverage_added"]:
        lines += ["", "Neu erfasst:", ""] + [f"- {_cell(entry['description'])}" for entry in changes["coverage_added"]]
    added, released = changes.get("withheld_reden_added") or [], changes.get("withheld_reden_released") or []
    changed = changes.get("withheld_reason_changed") or []
    changed_would_be = changes.get("withheld_would_be_changed") or []
    beitraege_added = changes.get("withheld_beitraege_added") or []
    beitraege_released = changes.get("withheld_beitraege_released") or []
    erased = listed_as_erased(changes)
    first = changes["initial_release"]  # no version came before it, so nothing in it is new
    if added or released or changed or changed_would_be:
        lines += ["", "Zurückgehaltene Einheiten (nicht mitgezählt, siehe withheld_units):", ""]
        lines += [f"- {'zurückgehalten' if first else 'neu zurückgehalten'}: {_cell(unit['document_number'])} {_cell(unit['rede_id'])} ({_cell(unit['reason'])})" for unit in added]
        lines += [_released_rede_line(unit, erased) for unit in released]
        lines += [f"- Grund geändert: {_cell(unit['document_number'])} {_cell(unit['rede_id'])} "
                  f"({_cell(unit['previous_reason'])} → {_cell(unit['reason'])})" for unit in changed]
        lines += [f"- Einordnung geändert: {_cell(unit['document_number'])} {_cell(unit['rede_id'])} "
                  f"({_cell(unit['previous_would_be'])} → {_cell(unit[WOULD_BE])})" for unit in changed_would_be]
    nested_added, nested_removed = changes["withheld_nested_reden_added"], changes["withheld_nested_reden_removed"]
    if nested_added is None or nested_added or nested_removed:
        lines += ["", "Reden anderer Redner in zurückgehaltenen Einheiten (siehe withheld_turns):", ""]
        if nested_added is None:
            lines.append("- Änderungen nicht bekannt: Das Manifest der vorherigen Version führt diese Liste nicht.")
        lines += [f"- {label}als zurückgehaltene Rede gezählt: "
                  f"{_cell(turn['document_number'])} {_cell(turn['rede_id'])}, Marker {turn['marker']}"
                  for label, turns in (("" if first else "unter diesem Schlüssel neu ", nested_added), ("unter diesem Schlüssel nicht mehr ", nested_removed)) for turn in turns or []]
    if beitraege_added or beitraege_released:
        lines += ["", "Auf Verlangen entfernte Beiträge (nicht mitgezählt, siehe withheld_contributions):", ""]
        lines += [f"- Beitrag entfernt: {_cell(unit['document_number'])} {_cell(unit['rede_id'])}" for unit in beitraege_added]
        lines += [_released_beitrag_line(unit, erased) for unit in beitraege_released]
    lines += ["", "## Korrekturen", ""]
    if changes["corrections"]:
        lines += ["| Tabelle | Schlüssel | Spalte | Alter Wert | Neuer Wert | Grund |", "|---|---|---|---|---|---|"]
        for entry in changes["corrections"]:
            cells = [*(_cell(entry[name]) for name in ("table", "key", "column")), *_correction_cells(entry["old"], entry["new"]), _cell(entry["reason"])]
            lines.append("| " + " | ".join(cells) + " |")
    else:
        # A correction nobody wrote down cannot be found here, so a later release claims no more than that none was named.
        lines.append("Keine Korrekturen veröffentlichter Werte." if changes["initial_release"]
                     else "Für diese Version sind keine Korrekturen veröffentlichter Werte angegeben.")
    if changes["notes"]:
        lines += ["", "## Hinweise", ""] + [f"- {_cell(note)}" for note in changes["notes"]]
    lines += ["", *confidential_requests.SECTION]
    return "\n".join(lines) + "\n"
