"""Every published value a later export changes, loses or adds to a published sitting."""
from __future__ import annotations

import contextlib
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import export_moves
import sqlite_open

SCHEMA = """
CREATE TABLE protocols (id TEXT PRIMARY KEY, title TEXT, updated_at TEXT);
CREATE TABLE agenda_items (id TEXT PRIMARY KEY, protocol_id TEXT, heading TEXT);
CREATE TABLE agenda_item_documents (agenda_item_id TEXT, document_id TEXT, rank INTEGER, PRIMARY KEY (agenda_item_id, document_id));
CREATE TABLE speeches (id TEXT PRIMARY KEY, protocol_id TEXT, page TEXT, text TEXT);
CREATE TABLE proceedings (id TEXT PRIMARY KEY, status TEXT);
CREATE TABLE seats (party TEXT, valid_from TEXT, seats INTEGER, PRIMARY KEY (party, valid_from));
CREATE TABLE datenstand (tag TEXT PRIMARY KEY, schema_hash TEXT);
INSERT INTO protocols VALUES ('p1', 'Eins', 'gestern');
INSERT INTO agenda_items VALUES ('i1', 'p1', 'TOP 1');
INSERT INTO agenda_item_documents VALUES ('i1', 'd1', 1);
INSERT INTO speeches VALUES ('s1', 'p1', '12A', 'Ja.'), ('s2', 'p1', NULL, 'Ährenwort'), ('s3', 'p1', '14', 'Und.');
INSERT INTO proceedings VALUES ('v1', 'Überwiesen');
INSERT INTO seats VALUES ('A', NULL, 5), ('A', '2021', 6), ('B', '2021', 7);
INSERT INTO datenstand VALUES ('data-1', 'x');
"""


class ExportMovesTests(unittest.TestCase):
    def compared(self, change: str = "") -> export_moves.Changes:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        paths = [Path(tmp.name) / name for name in ("old.sqlite", "new.sqlite")]
        for path, script in zip(paths, (SCHEMA, SCHEMA + change), strict=True):
            with contextlib.closing(sqlite_open.create_database(path)) as conn:
                conn.executescript(script)
        return export_moves.compare(*paths)

    # Value: protects=a release that only adds a sitting names no move; fails_when=a new sitting, the time a row was written
    #   or the release's own tag counts as a changed value, so every weekly release is held; why_new=the job compared
    #   chosen figures only; seam=two SQLite files
    def test_a_new_sitting_moves_nothing(self) -> None:
        changes = self.compared("""INSERT INTO protocols VALUES ('p0', 'Null', 'heute'); UPDATE protocols SET updated_at = 'heute';
            INSERT INTO agenda_items VALUES ('i0', 'p0', 'TOP 1'); INSERT INTO speeches VALUES ('s0', 'p0', '1', 'Neu.');
            INSERT INTO agenda_item_documents VALUES ('i0', 'd1', 1); DELETE FROM datenstand; INSERT INTO datenstand VALUES ('data-2', 'x');""")
        self.assertEqual(changes, export_moves.Changes([], {}, {}))

    # Value: protects=every changed or lost published value is named as a correction entry needs it (table, key, column, old,
    #   new); fails_when=a Rede keeps its length and gets other words, a NULL becomes a value, or a row goes, and the release
    #   says that nothing changed; why_new=compare_store_values reads counts and totals, no text, page or topic; seam=as above
    def test_each_changed_or_lost_value_is_named(self) -> None:
        for change, move in (
            ("UPDATE speeches SET text = 'Na.' WHERE id = 's1'", ("speeches", "s1", "text", "Ja.", "Na.")),
            ("UPDATE speeches SET page = '13' WHERE id = 's2'", ("speeches", "s2", "page", None, "13")),
            ("UPDATE speeches SET page = NULL WHERE id = 's1'", ("speeches", "s1", "page", "12A", None)),
            ("UPDATE seats SET seats = 8 WHERE valid_from IS NULL", ("seats", "A, NULL", "seats", 5, 8)),
            ("DELETE FROM speeches WHERE id = 's3'", ("speeches", "s3", None, "row", None)),
            ("DELETE FROM speeches WHERE id = 's1'", ("speeches", "s1", None, "row", None)),
            ("DELETE FROM proceedings", ("proceedings", "v1", None, "row", None)),
        ):
            with self.subTest(change):
                self.assertEqual(self.compared(change).moved, [export_moves.Move(*move)])

    # Value: protects=a Vorgang that goes on, and a paper DIP links later, are told to the reader and hold nothing; fails_when=
    #   either holds each weekly release, or passes without a word; why_new=as above; seam=as above
    def test_what_goes_on_after_a_sitting_is_counted_apart(self) -> None:
        changes = self.compared("""UPDATE proceedings SET status = 'Verkündet'; INSERT INTO agenda_item_documents VALUES ('i1', 'd2', 2);
            INSERT INTO proceedings VALUES ('v2', 'Neu');""")
        self.assertEqual(changes, export_moves.Changes([], {"proceedings": 1}, {"agenda_item_documents": 1}))


if __name__ == "__main__":
    unittest.main()
