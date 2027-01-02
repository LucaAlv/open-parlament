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
CREATE TABLE proceeding_overview (proceeding_type TEXT, title TEXT, status TEXT, status_as_of TEXT, initiators TEXT, documents TEXT,
  last_decision_date TEXT, last_decisions TEXT, roll_call_votes TEXT, proceeding_id TEXT PRIMARY KEY);
CREATE TABLE proceeding_effective_dates (proceeding_id TEXT, rank INTEGER, date TEXT, PRIMARY KEY (proceeding_id, rank));
CREATE TABLE votes (id TEXT PRIMARY KEY);
CREATE TABLE vote_proceedings (vote_id TEXT, proceeding_id TEXT, PRIMARY KEY (vote_id, proceeding_id));
CREATE TABLE party_seats (party TEXT, valid_from TEXT, valid_until TEXT, seats INTEGER, PRIMARY KEY (party, valid_from));
CREATE TABLE mps (id TEXT PRIMARY KEY, person_id TEXT, title TEXT);
CREATE TABLE mdb_angaben (mdb_id TEXT PRIMARY KEY, birth_year INTEGER, gender TEXT, profession TEXT);
CREATE TABLE mdb_mandate (mdb_id TEXT, wahlperiode INTEGER, mandatsart TEXT, landesliste TEXT, PRIMARY KEY (mdb_id, wahlperiode));
CREATE TABLE datenstand (tag TEXT PRIMARY KEY, schema_hash TEXT);
INSERT INTO protocols VALUES ('p1', 'Eins', 'gestern');
INSERT INTO agenda_items VALUES ('i1', 'p1', 'TOP 1');
INSERT INTO agenda_item_documents VALUES ('i1', 'd1', 1);
INSERT INTO speeches VALUES ('s1', 'p1', '12A', 'Ja.'), ('s2', 'p1', NULL, 'Ährenwort'), ('s3', 'p1', '14', 'Und.');
INSERT INTO proceedings VALUES ('v1', 'Überwiesen');
INSERT INTO proceeding_overview VALUES ('Antrag', 'Eins', 'Überwiesen', '2026-12-01', 'SPD', '21/1', '2026-12-01', 'Überweisung', NULL, 'v1');
INSERT INTO party_seats VALUES ('A', NULL, '2021', 5), ('A', '2021', NULL, 6), ('B', '2021', NULL, 7);
INSERT INTO mps VALUES ('m1', 'person-1', NULL), ('m2', 'person-2', 'Dr.');
INSERT INTO mdb_angaben VALUES ('11', NULL, NULL, NULL), ('12', 1970, 'weiblich', 'Ärztin');
INSERT INTO mdb_mandate VALUES ('12', 21, 'Landesliste', NULL);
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
            INSERT INTO agenda_item_documents VALUES ('i0', 'd1', 1); INSERT INTO vote_proceedings VALUES ('w0', 'v1'); DELETE FROM datenstand; INSERT INTO datenstand VALUES ('data-2', 'x');""")
        self.assertEqual(changes, export_moves.Changes([], {}, {}))

    # Value: protects=every changed or lost published value is named as a correction entry needs it (table, key, column, old,
    #   new); fails_when=a Rede keeps its length and gets other words, a NULL becomes a value, or a row goes, and the release
    #   says that nothing changed; why_new=compare_store_values reads counts and totals, no text, page or topic; seam=as above
    def test_each_changed_or_lost_value_is_named(self) -> None:
        for change, move in (
            ("UPDATE speeches SET text = 'Na.' WHERE id = 's1'", ("speeches", "s1", "text", "Ja.", "Na.")),
            ("UPDATE speeches SET page = '13' WHERE id = 's2'", ("speeches", "s2", "page", None, "13")),
            ("UPDATE speeches SET page = NULL WHERE id = 's1'", ("speeches", "s1", "page", "12A", None)),
            ("UPDATE party_seats SET seats = 8 WHERE valid_from IS NULL", ("party_seats", "A, NULL", "seats", 5, 8)),
            ("DELETE FROM speeches WHERE id = 's3'", ("speeches", "s3", "id", "s3", None, True)),
            ("DELETE FROM speeches WHERE id = 's1'", ("speeches", "s1", "id", "s1", None, True)),
            ("DELETE FROM proceedings", ("proceedings", "v1", "id", "v1", None, True)),
            ("DELETE FROM party_seats WHERE party = 'B'", ("party_seats", "B, 2021", "party, valid_from", "B, 2021", None, True)),
        ):
            with self.subTest(change):
                self.assertEqual(self.compared(change).moved, [export_moves.Move(*move)])

    # Value: protects=a corrected fact is a correction also in a table that goes on with every release; fails_when=the seats of
    #   a past period, a birth year or the person a record stands for changes, and the release says that nothing changed;
    #   why_new=whole tables were exempt; seam=as above
    def test_a_corrected_fact_in_a_table_that_goes_on_is_named(self) -> None:
        for change, move in (
            ("UPDATE party_seats SET valid_until = '2020' WHERE valid_from IS NULL", ("party_seats", "A, NULL", "valid_until", "2021", "2020")),
            ("UPDATE mdb_angaben SET birth_year = 1800, profession = 'Rentnerin' WHERE mdb_id = '12'", ("mdb_angaben", "12", "birth_year", 1970, 1800)),
            ("UPDATE mdb_angaben SET gender = 'divers' WHERE mdb_id = '12'", ("mdb_angaben", "12", "gender", "weiblich", "divers")),
            ("UPDATE mdb_mandate SET landesliste = 'BE'", ("mdb_mandate", "12, 21", "landesliste", None, "BE")),
            ("UPDATE mps SET person_id = 'person-2' WHERE id = 'm1'", ("mps", "m1", "person_id", "person-1", "person-2")),
        ):
            with self.subTest(change):
                self.assertEqual(self.compared(change).moved, [export_moves.Move(*move)])

    # Value: protects=a period that ends and a birth year learned later hold nothing; fails_when=each member who leaves holds
    #   the weekly release; why_new=as above; seam=as above
    def test_a_value_learned_later_goes_on(self) -> None:
        changes = self.compared("UPDATE party_seats SET valid_until = '2027' WHERE party = 'B'; UPDATE mdb_angaben SET birth_year = 1980, gender = 'divers', profession = 'Koch' WHERE mdb_id = '11';")
        self.assertEqual(changes, export_moves.Changes([], {"mdb_angaben": 1, "party_seats": 1}, {}))

    # Value: protects=a changed Rede is written down as a correction the release script takes, at the place where the texts
    #   part; fails_when=both sides show the same first characters, or the entry of a lost row has no column; why_new=a
    #   person copies the entry; seam=Move.correction
    def test_a_move_is_written_as_a_correction_entry(self) -> None:
        same = "Wort " * 100
        entry = export_moves.Move("speeches", "s1", "text", same + "Ja.", same + "Nein.").correction()
        self.assertTrue(entry["old"].endswith("Ja.") and entry["new"].endswith("Nein."), entry)
        self.assertLess(len(entry["old"]), 100)
        self.assertEqual(export_moves.Move("speeches", "s3", "id", "s3", None, True).correction(),
                         {"table": "speeches", "key": "s3", "column": "id", "old": "s3", "new": None, "reason": ""})

    # Value: protects=a person may quote a long text in their own way, and a short value only as it is; fails_when=a correct
    #   entry holds the release for its excerpt, or an entry with another value passes; why_new=/open-pr found no test for
    #   it; seam=Move.named_by
    def test_an_entry_names_a_long_text_in_any_excerpt(self) -> None:
        long, short = export_moves.Move("speeches", "s1", "text", "Wort " * 100, "Nein."), export_moves.Move("speeches", "s1", "page", "12", "13")
        self.assertTrue(long.named_by({**long.correction(), "old": "Wort Wort", "new": "Nein."}))
        self.assertFalse(long.named_by({**long.correction(), "key": "s2"}))
        self.assertTrue(short.named_by(short.correction()))
        self.assertFalse(short.named_by({**short.correction(), "new": "14"}))

    # Value: protects=a Vorgang that goes on, and a paper DIP links later, are told to the reader and hold nothing; fails_when=
    #   either holds each weekly release, or passes without a word; why_new=as above; seam=as above
    def test_what_goes_on_after_a_sitting_is_counted_apart(self) -> None:
        changes = self.compared("""UPDATE proceedings SET status = 'Verkündet'; INSERT INTO agenda_item_documents VALUES ('i1', 'd2', 2);
            INSERT INTO proceedings VALUES ('v2', 'Neu'); INSERT INTO proceeding_effective_dates VALUES ('v1', 1, '2027-01-01'), ('v2', 1, '2027-01-01');""")
        self.assertEqual(changes, export_moves.Changes([], {"proceedings": 1}, {"agenda_item_documents": 1, "proceeding_effective_dates": 1}))

    # Value: protects=the overview of a motion, which says again how far its Vorgang is, holds no weekly release; fails_when=a
    #   motion that moves on counts as a changed value in proceeding_overview, or a changed type passes; why_new=the overview (PR
    #   416) and the release job (PR 383) were built apart; seam=as above
    def test_the_overview_of_a_motion_goes_on_with_its_vorgang(self) -> None:
        changes = self.compared("""UPDATE proceedings SET status = 'Abgelehnt';
            UPDATE proceeding_overview SET title = 'Zwei', status = 'Abgelehnt', status_as_of = '2027-01-15', initiators = 'SPD, Grüne', documents = '21/1, 21/9',
                last_decision_date = '2027-01-15', last_decisions = 'Ablehnung der Vorlage', roll_call_votes = '1050';""")
        self.assertEqual(changes, export_moves.Changes([], {"proceeding_overview": 1, "proceedings": 1}, {}))
        self.assertEqual(self.compared("UPDATE proceeding_overview SET proceeding_type = 'Bericht';").moved,
                         [export_moves.Move("proceeding_overview", "v1", "proceeding_type", "Antrag", "Bericht")])


if __name__ == "__main__":
    unittest.main()
