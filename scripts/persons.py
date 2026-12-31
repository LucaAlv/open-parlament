"""Persons as the store holds them: what a page, the export and the facts ask
about a Person.

``person_registry`` settles who is who and owns the registry tables. This module
reads its answer: the map from each source record to its Person.
"""
from __future__ import annotations

import sqlite3

#: The map from an ``mps`` record to the Person it belongs to. The export writes
#: it to the published table ``mp_canonical``, whose first two columns it names.
CANONICAL_SQL = "SELECT id AS mp_id, person_id AS canonical_id FROM mps"


def person_of(conn: sqlite3.Connection) -> dict[str, str]:
    """``mps.id`` -> the id of its Person, for every current record."""
    return dict(conn.execute(CANONICAL_SQL).fetchall())


def create_canonical_view(conn: sqlite3.Connection) -> None:
    """Let SQL written for the export run on the store: ``mp_canonical`` as a view
    of this connection, always the current map."""
    conn.execute(f"CREATE TEMP VIEW IF NOT EXISTS mp_canonical AS {CANONICAL_SQL}")
