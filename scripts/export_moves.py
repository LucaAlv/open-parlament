"""Every value of one published export that a later export changes or no longer holds.

``compare_store_values`` measures chosen figures of two stores. A release says
more: that no published value changed. So this reads every column of every table
of the two distribution copies, matched by primary key, whose meaning stays the
same from one release to the next (docs/stable-ids.md). A table or column that
only one side has is a schema change, which ``release_changes`` refuses without
an entry of its own.
"""

from __future__ import annotations

import os
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import sqlite_open

#: When a row was written, not what it says.
UNREAD_COLUMNS = frozenset({"created_at", "updated_at"})
#: How a build came about, and the evidence of the person registry, which grows with every sitting. A record that comes
#: to stand for another person shows in ``mps.person_id``.
UNREAD_TABLES = frozenset({
    "datenstand", "mdb_stammdaten_stand", "person_bindings", "person_records", "persons", "protocol_acquisition",
    "schema_migrations", "sitting_catalog_stand", "speech_rule_inputs",
})
#: Table -> the columns that say something as of the release: a Vorgang goes on, a member changes office, a person's
#: totals grow. A changed value there is counted in ``Changes.continued``. A corrected total shows in the rows it counts.
GOES_ON = {
    "mdb_angaben": frozenset({"profession"}),
    "mp_canonical": frozenset({"accented_name", "has_page"}),
    "mps": frozenset({"display_name", "function", "is_mdb", "party_id", "person_roles_json", "profile_url", "title", "wahlperiode"}),
    "person_overview": frozenset({"abweichungen", "contributions", "last_date", "name", "speeches", "speeches_in_sprechrolle",
                                  "votes_absent", "votes_cast", "wahlperioden", "zusammenschluss"}),
    "proceeding_overview": frozenset({"documents", "initiators", "last_decision_date", "last_decisions", "roll_call_votes", "status",
                                      "status_as_of", "title"}),
    "proceedings": frozenset({"abstract", "initiators_json", "last_document_date", "sachgebiet", "status", "status_as_of", "title"}),
}
#: Table -> the columns a later release may fill: a period ends, a birth year becomes known. Another value in place of a
#: published one is a move.
FILLED_LATER = {
    "mdb_angaben": frozenset({"birth_year", "gender"}),
    "mdb_zugehoerigkeiten": frozenset({"valid_until"}),
    "mps": frozenset({"aw_match", "aw_politician_id", "dip_person_id", "xml_redner_id"}),
    "party_seats": frozenset({"valid_until"}),
    "person_overview": frozenset({"birth_year", "gender", "mdb_id"}),
    "proceeding_effective_dates": frozenset({"date", "note"}),
    "proceeding_promulgations": frozenset({"citation", "pdf_url", "promulgated_on", "signed_on"}),
    "sittings": frozenset({"pdf_url", "title"}),
}
#: The columns that tie a row to a sitting, a vote or a Vorgang, with the table whose key they hold. The first one a row
#: fills says what it was added to: a new vote on a known Vorgang adds nothing to what was published.
PARENTS = {"protocol_id": "protocols", "vote_id": "votes", "agenda_item_id": "agenda_items",
           "proceeding_position_id": "proceeding_positions", "proceeding_id": "proceedings"}
#: A longer text is shown by the place where it changed.
SHOWN = 80


@dataclass(frozen=True)
class Move:
    """One changed value, in the fields of a correction entry. A lost row reads as its key becoming NULL."""

    table: str
    key: str
    column: str
    old: Any
    new: Any
    lost: bool = False

    def __str__(self) -> str:
        if self.lost:
            return f"{self.table} {self.key}: the row is gone"
        old, new = self.excerpts()
        return f"{self.table} {self.key}, {self.column}: {old!r} -> {new!r}"

    @property
    def cut(self) -> bool:
        return any(isinstance(value, str) and len(value) > SHOWN for value in (self.old, self.new))

    def excerpts(self) -> tuple[Any, Any]:
        """Both values, long texts from shortly before the first character that differs."""
        if not self.cut:
            return self.old, self.new
        texts = [value for value in (self.old, self.new) if isinstance(value, str)]
        start = max(0, len(os.path.commonprefix(texts)) - SHOWN // 4) if len(texts) == 2 else 0
        return _excerpt(self.old, start), _excerpt(self.new, start)

    def correction(self) -> dict[str, Any]:
        """The entry of a changes file (docs/data-changelog.md). Only a person knows the reason."""
        old, new = self.excerpts()
        return {"table": self.table, "key": self.key, "column": self.column, "old": old, "new": new, "reason": ""}

    def named_by(self, entry: dict[str, Any]) -> bool:
        """Whether a correction entry speaks of this move. Its author may quote a long text otherwise."""
        return (entry["table"], entry["key"], entry["column"]) == (self.table, self.key, self.column) and (
            self.cut or (entry["old"], entry["new"]) == (self.old, self.new))


@dataclass(frozen=True)
class Changes:
    moved: list[Move]
    #: Table -> rows with a value that went on (``GOES_ON``) or was filled (``FILLED_LATER``).
    continued: dict[str, int]
    #: Table -> rows added to a sitting, vote or Vorgang the older export already held.
    added: dict[str, int]


def _excerpt(value: Any, start: int) -> Any:
    if not isinstance(value, str):
        return value
    return ("…" if start else "") + value[start:start + SHOWN] + ("…" if len(value) > start + SHOWN else "")


def _goes_on(table: str, column: str, old: Any) -> bool:
    return column in GOES_ON.get(table, ()) or old is None and column in FILLED_LATER.get(table, ())


def _columns(conn: sqlite3.Connection) -> dict[str, tuple[list[str], list[str]]]:
    """Table -> its primary key in key order, and its columns."""
    tables = {}
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        info = conn.execute(f'PRAGMA table_info("{name}")').fetchall()
        tables[name] = ([row[1] for row in sorted(info, key=lambda row: row[5]) if row[5]], [row[1] for row in info])
    return tables


def _rows(conn: sqlite3.Connection, table: str, key: list[str], columns: list[str]) -> Iterator[tuple[tuple, tuple]]:
    """Rows in key order. NULL sorts first, as SQLite sorts it."""
    names = ", ".join(f'"{name}"' for name in key + columns)
    order = ", ".join(f'"{name}"' for name in key)
    for row in conn.execute(f'SELECT {names} FROM "{table}" ORDER BY {order}'):
        yield tuple((value is not None, value) for value in row[:len(key)]), row[len(key):]


def compare(old_path: Path, new_path: Path) -> Changes:
    moved: list[Move] = []
    continued: Counter[str] = Counter()
    added: Counter[str] = Counter()
    with closing(sqlite_open.open_readonly(old_path)) as old, closing(sqlite_open.open_readonly(new_path)) as new:
        old_tables, new_tables = _columns(old), _columns(new)
        held = {column: {key for (key,) in old.execute(f'SELECT id FROM "{table}"')}
                for column, table in PARENTS.items() if table in old_tables}
        for table, (key, names) in old_tables.items():
            if table in UNREAD_TABLES or table not in new_tables or new_tables[table][0] != key:
                continue
            columns = [name for name in names if name in new_tables[table][1] and name not in key and name not in UNREAD_COLUMNS]
            parents = [((key + columns).index(name), ids) for name, ids in held.items() if name in key + columns]
            left, right = _rows(old, table, key, columns), _rows(new, table, key, columns)
            before, after = next(left, None), next(right, None)
            while before or after:
                if before is None or after is not None and after[0] < before[0]:
                    values = [value for _present, value in after[0]] + list(after[1])
                    added[table] += next((values[index] in ids for index, ids in parents if values[index] is not None), False)
                    after = next(right, None)
                    continue
                shown = ", ".join(str(value) if present else "NULL" for present, value in before[0])
                if after is None or before[0] < after[0]:
                    moved.append(Move(table, shown, ", ".join(key), shown, None, lost=True))
                    before = next(left, None)
                    continue
                if before[1] != after[1]:
                    changed = [(name, was, now) for name, was, now in zip(columns, before[1], after[1], strict=True) if was != now]
                    continued[table] += any(_goes_on(table, name, was) for name, was, _now in changed)
                    moved += [Move(table, shown, name, was, now) for name, was, now in changed if not _goes_on(table, name, was)]
                before, after = next(left, None), next(right, None)
    return Changes(moved, *({table: count for table, count in counted.items() if count} for counted in (continued, added)))
