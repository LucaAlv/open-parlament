"""Every value of one published export that a later export changes or no longer holds.

``compare_store_values`` measures chosen figures of two stores. A release says
more: that no published value changed. So this reads every column of every table
of the two distribution copies, matched by primary key, whose meaning stays the
same from one release to the next (docs/stable-ids.md). A table or column that
only one side has is a schema change, which ``release_changes`` refuses without
an entry of its own.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import sqlite_open

#: When a row was written, not what it says.
UNREAD_COLUMNS = frozenset({"created_at", "updated_at"})
#: How a build came about, and the evidence of the person registry, which grows with every sitting. A person who changes
#: shows in ``mps.person_id`` and in the overview tables.
UNREAD_TABLES = frozenset({
    "datenstand", "mdb_stammdaten_stand", "person_bindings", "person_records", "persons", "protocol_acquisition",
    "schema_migrations", "sitting_catalog_stand", "speech_rule_inputs",
})
#: What a table says as of the release: a Vorgang goes on, a member leaves, a person's totals grow. A changed value
#: here is counted in ``Changes.continued``; a lost row is still a move.
AS_OF_RELEASE = frozenset({
    "mdb_zugehoerigkeiten", "mp_canonical", "mps", "party_seats", "person_overview", "proceedings", "sittings",
})
#: The columns that tie a row to a sitting or a vote, with the table whose key they hold.
PARENTS = {"agenda_item_id": "agenda_items", "protocol_id": "protocols", "vote_id": "votes"}


@dataclass(frozen=True)
class Move:
    """One changed value, in the fields of a correction entry; ``column`` is None for a row that is gone."""

    table: str
    key: str
    column: str | None
    old: Any
    new: Any

    def __str__(self) -> str:
        if self.column is None:
            return f"{self.table} {self.key}: the row is gone"
        return f"{self.table} {self.key}, {self.column}: {_shown(self.old)} -> {_shown(self.new)}"


@dataclass(frozen=True)
class Changes:
    moved: list[Move]
    #: Table -> rows with a changed value, for the tables of ``AS_OF_RELEASE``.
    continued: dict[str, int]
    #: Table -> rows added to a sitting or vote the older export already held.
    added: dict[str, int]


def _shown(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 80 else f"{text[:77]}…"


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
            parents = [(index, held[name]) for index, name in enumerate(key + columns) if name in held]
            left, right = _rows(old, table, key, columns), _rows(new, table, key, columns)
            before, after = next(left, None), next(right, None)
            while before or after:
                if before is None or after is not None and after[0] < before[0]:
                    values = [value for _present, value in after[0]] + list(after[1])
                    added[table] += any(values[index] in ids for index, ids in parents)
                    after = next(right, None)
                    continue
                shown = ", ".join(str(value) if present else "NULL" for present, value in before[0])
                if after is None or before[0] < after[0]:
                    moved.append(Move(table, shown, None, "row", None))
                    before = next(left, None)
                    continue
                if before[1] != after[1]:
                    if table in AS_OF_RELEASE:
                        continued[table] += 1
                    else:
                        moved += [Move(table, shown, name, was, now)
                                  for name, was, now in zip(columns, before[1], after[1], strict=True) if was != now]
                before, after = next(left, None), next(right, None)
    return Changes(moved, dict(continued), {table: count for table, count in added.items() if count})
