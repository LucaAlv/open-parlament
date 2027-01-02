from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import _support  # noqa: F401
import persist_store as pulse_store
import validate_dip_protocol as validator
from _law_positions_fixture import LOBBYREGISTER, lobbyregister_entry  # in "tests/_law_positions_fixture.py"
from _support import FIXTURES


class SchemaGuardTests(unittest.TestCase):
    # Value: protects=a store from before schema 5 (proceedings without sachgebiet) is refused with the repersist instruction instead of being stamped version 5 with empty tag tables; fails_when=require_current_schema stops checking proceedings.sachgebiet, so a plain --offline build exports empty Politikfeld tables and later persists fail; why_new=no test opened a store from before the Politikfeld columns; seam=none
    def test_a_store_without_proceedings_sachgebiet_is_refused(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE proceedings (id TEXT PRIMARY KEY, title TEXT)")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema"):
            pulse_store.initialize(conn)
        self.assertNotIn("agenda_item_politikfelder", {r[0] for r in conn.execute("SELECT name FROM sqlite_master")})
        conn.close()

    # Value: protects=a schema 5 store (sachgebiet present, no proceedings.abstract) is refused with the repersist instruction instead of being stamped 6 with an empty vote_proceedings and NULL context states; fails_when=require_current_schema stops checking proceedings.abstract, so a plain --offline build exports a format 7 copy without any vote context; why_new=B4 bumps the schema to 6; seam=none
    def test_a_schema_5_store_without_proceedings_abstract_is_refused(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE proceedings (id TEXT PRIMARY KEY, title TEXT, sachgebiet TEXT)")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            pulse_store.initialize(conn)
        self.assertNotIn("vote_proceedings", {r[0] for r in conn.execute("SELECT name FROM sqlite_master")})
        conn.close()


    # Value: protects=a store written by this branch before the v0.19 merge (tag tables and sachgebiet present, documents keyed by URL) is refused with the repersist instruction and left unchanged; fails_when=the documents check is reordered or loosened, since it is the only guard that catches this shape; why_new=the guard tests used a bare proceedings table or the v0.19 shape; seam=none
    def test_a_pre_merge_politikfeld_store_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store.sqlite"
            conn = pulse_store.connect(path)
            pulse_store.initialize(conn)
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute("DROP TABLE documents")
            conn.execute("CREATE TABLE documents (id TEXT PRIMARY KEY, url TEXT)")
            conn.commit()
            conn.close()
            before = path.read_bytes()
            conn = sqlite3.connect(path)
            try:
                self.assertIn("agenda_item_politikfelder", {r[0] for r in conn.execute("SELECT name FROM sqlite_master")})
                with self.assertRaisesRegex(RuntimeError, "documents keyed by URL"):
                    pulse_store.initialize(conn)
            finally:
                conn.close()
            self.assertEqual(before, path.read_bytes())

    # Value: protects=a store from before schema 21, whose agenda_items.id hashes the item's position, is refused with the repersist instruction by its stamped version, since no column tells the two apart; fails_when=require_current_schema reads columns alone, so an export publishes ids that name another item after the next inserted one; why_new=schema 21 changes ids, not only columns; seam=require_current_schema
    def test_a_schema_20_store_with_positional_agenda_ids_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "store.sqlite")
            self.addCleanup(conn.close)
            pulse_store.initialize(conn)
            pulse_store.require_current_schema(conn)
            conn.execute("UPDATE schema_migrations SET version = 20")
            with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                pulse_store.require_current_schema(conn)

    # Value: protects=a schema 24 store is refused with the repersist instruction instead of dying in a page's query; fails_when=require_current_schema does not ask for the columns of schema 25; why_new=the vote panels read them; seam=require_current_schema
    def test_a_schema_24_store_without_the_vote_panel_columns_is_refused(self):
        for column in ("vote_heading", "rank", "passage_metadata_missing"):
            with self.subTest(column), tempfile.TemporaryDirectory() as tmp:
                conn = pulse_store.connect(Path(tmp) / "store.sqlite")
                self.addCleanup(conn.close)
                pulse_store.initialize(conn)
                conn.execute(f"ALTER TABLE votes DROP COLUMN {column}")
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                    pulse_store.require_current_schema(conn)

    # Value: protects=a schema 25 store, whose positions have no page quarters, is refused with the repersist instruction; fails_when=require_current_schema does not ask for the column; why_new=schema 26; seam=require_current_schema
    def test_a_schema_25_store_without_page_quarters_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "store.sqlite")
            self.addCleanup(conn.close)
            pulse_store.initialize(conn)
            conn.execute("ALTER TABLE proceeding_positions DROP COLUMN page_start_quadrant")
            with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                pulse_store.require_current_schema(conn)

    # Value: protects=a store from before schema 27 is refused with the repersist instruction instead of dying in a page's query; fails_when=require_current_schema does not ask for the printed name and office of a Rede; why_new=the Dossier reads them; seam=require_current_schema
    def test_a_store_without_the_printed_names_of_the_reden_is_refused(self):
        for table, column in (("speeches", "speaker_name"), ("speeches", "speaker_role"), ("contributions", "speaker_role")):
            with self.subTest(f"{table}.{column}"), tempfile.TemporaryDirectory() as tmp:
                conn = pulse_store.connect(Path(tmp) / "store.sqlite")
                self.addCleanup(conn.close)
                pulse_store.initialize(conn)
                conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                    pulse_store.require_current_schema(conn)

    # Value: protects=a schema 27 store, where the background of the MdBs is missing, is refused with the repersist instruction; fails_when=require_current_schema does not ask for the tables, so an update stamps 28 over a store whose new tables are empty; why_new=schema 28; seam=require_current_schema
    def test_a_schema_27_store_without_the_background_of_the_mdbs_is_refused(self):
        for table in ("mdb_angaben", "mdb_mandate"):
            with self.subTest(table), tempfile.TemporaryDirectory() as tmp:
                conn = pulse_store.connect(Path(tmp) / "store.sqlite")
                self.addCleanup(conn.close)
                pulse_store.initialize(conn)
                pulse_store.require_current_schema(conn)
                conn.execute("PRAGMA foreign_keys = OFF")
                conn.execute(f"DROP TABLE {table}")
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                    pulse_store.require_current_schema(conn)


def _context_cache(numbers: dict, vorgaenge: dict) -> dict:
    return {"version": 1, "vorgaenge": vorgaenge, "dokumentnummern": numbers}


class VoteContextPersistTests(unittest.TestCase):
    """B4 schema 6: proceedings.abstract and title, vote_proceedings, votes.context_state."""

    def persisted(self, cache, report=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = pulse_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        report = report or json.loads((FIXTURES / "report.json").read_text())
        pulse_store.persist_report(conn, report, cache)
        return conn

    def rows(self, conn, sql):
        return [tuple(r) for r in conn.execute(sql)]

    # Value: protects=a vote's context Vorgänge reach the store with their sanitised abstract and cached titel, ranked, with state resolved, and a vote-only Vorgang gets a proceedings row; fails_when=persist skips vote_proceedings, stores raw HTML, or leaves vote-only Vorgänge without a row (FK) or title (D12); why_new=schema 6 is new; seam=none
    def test_a_resolved_vote_stores_its_vorgaenge_abstracts_and_titles(self):
        cache = _context_cache(
            {"20/123": ["vote-only", "vorgang-1"]},
            {
                "vote-only": {"sachgebiet": ["Energie"], "titel": "Gesetz X", "vorgangstyp": "Antrag",
                              "abstract": "Erster<br />\r\n<br />\r\n<strong>Zweiter</strong>"},
                "vorgang-1": {"sachgebiet": ["Recht"], "titel": "Cache-Titel", "vorgangstyp": "Gesetzgebung", "abstract": "&bdquo;TOP&ldquo;"},
            },
        )
        report = json.loads((FIXTURES / "report.json").read_text())
        report["agenda_items"][0]["api"]["positions"] = []  # the TOP has no Vorgang: nothing narrows the vote's
        conn = self.persisted(cache, report)
        self.assertEqual(self.rows(conn, "SELECT vote_id, proceeding_id, rank FROM vote_proceedings ORDER BY rank"),
                         [("12345", "vote-only", 1), ("12345", "vorgang-1", 2)])
        self.assertEqual(self.rows(conn, "SELECT context_state FROM votes"), [("resolved",)])
        self.assertEqual(
            self.rows(conn, "SELECT id, title, proceeding_type, abstract, sachgebiet FROM proceedings ORDER BY id"),
            [("vorgang-1", "Cache-Titel", None, "„TOP“", None),
             ("vote-only", "Gesetz X", None, "Erster\n\nZweiter", None)],
        )

    # Value: protects=the vote path fills a proceedings title only where it is empty and never its type, so a TOP-linked Vorgang keeps its position title, in either persist order, and still gets its abstract; fails_when=the vote upsert lets the cache titel overwrite the position title, moving an existing proceedings cell (D10); why_new=the vote path writes proceedings for the first time; seam=none
    def test_a_top_vorgang_keeps_its_position_title_and_gets_its_abstract(self):
        cache = _context_cache(
            {"20/123": ["vorgang-1"]},
            {"vorgang-1": {"sachgebiet": ["Recht"], "titel": "Cache-Titel", "vorgangstyp": "Antrag", "abstract": "Kurz."}},
        )
        conn = self.persisted(cache)
        report = json.loads((FIXTURES / "report.json").read_text())
        pulse_store.persist_report(conn, report, cache)
        self.assertEqual(self.rows(conn, "SELECT id, title, proceeding_type, abstract FROM proceedings"),
                         [("vorgang-1", "Testgesetz", "Gesetzgebung", "Kurz.")])
        self.assertEqual(self.rows(conn, "SELECT proceeding_id, rank FROM vote_proceedings"), [("vorgang-1", 1)])

    # Value: protects=the store separates "no Vorgang" from "not fetched" (D7) and a vote never ends with a NULL state; fails_when=both collapse to no row, or a cache miss is stored as none; why_new=votes.context_state is new; seam=none
    def test_none_and_not_fetched_are_stored_apart_without_rows(self):
        for cache, state in ((None, "not_fetched"), (_context_cache({"20/123": []}, {}), "none")):
            with self.subTest(state=state):
                conn = self.persisted(cache)
                self.assertEqual(self.rows(conn, "SELECT context_state FROM votes"), [(state,)])
                self.assertEqual(self.rows(conn, "SELECT * FROM vote_proceedings"), [])
                self.assertEqual(self.rows(conn, "SELECT abstract FROM proceedings"), [(None,)])
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("UPDATE votes SET context_state = 'geraten'")

    # Value: protects=D7: a resolved Vorgang without a cached record keeps its row but is not_fetched; fails_when=the state reads resolved over a missing abstract, or the row is dropped; why_new=review fix E2; seam=none
    def test_a_resolved_vorgang_without_a_record_is_written_and_not_fetched(self):
        conn = self.persisted(_context_cache({"20/123": ["vorgang-1"]}, {}))
        self.assertEqual(self.rows(conn, "SELECT proceeding_id, rank FROM vote_proceedings"), [("vorgang-1", 1)])
        self.assertEqual(self.rows(conn, "SELECT context_state FROM votes"), [("not_fetched",)])

    # Value: protects=a re-persist replaces a vote's vote_proceedings rows and state with the current resolution; fails_when=rows are only inserted, so a Vorgang the cache no longer names stays linked; why_new=vote_proceedings is new; seam=none
    def test_persisting_again_replaces_the_rows(self):
        first = _context_cache({"20/123": ["a"]}, {"a": {"sachgebiet": [], "titel": "A", "abstract": "A."}})
        conn = self.persisted(first)
        report = json.loads((FIXTURES / "report.json").read_text())
        pulse_store.persist_report(conn, report, _context_cache({"20/123": []}, {}))
        self.assertEqual(self.rows(conn, "SELECT * FROM vote_proceedings"), [])
        self.assertEqual(self.rows(conn, "SELECT context_state FROM votes"), [("none",)])

    # Value: protects=persist refuses a roll-call vote without a usable id and rolls the whole report back, instead of skipping the vote as before B4; fails_when=persist stops calling derive.require_vote_shape and skips the vote, so the store lacks a vote the archive and export count, or the failed write leaves a half-replaced sitting; why_new=the old skip test was dropped with the legacy shapes and nothing asserts the refusal; seam=none
    def test_a_vote_without_a_usable_id_is_refused_and_the_store_stays_as_it_was(self):
        cache = _context_cache({"20/123": []}, {})
        conn = self.persisted(cache)
        before = self.rows(conn, "SELECT id, protocol_id, context_state FROM votes")
        self.assertEqual(len(before), 1)
        for bad_id in (None, "", "  "):
            with self.subTest(vote_id=bad_id):
                report = json.loads((FIXTURES / "report.json").read_text())
                report["agenda_items"][0]["votes"][0]["id"] = bad_id
                with self.assertRaisesRegex(ValueError, "a roll-call vote has no id"):
                    pulse_store.persist_report(conn, report, cache)
                self.assertEqual(self.rows(conn, "SELECT id, protocol_id, context_state FROM votes"), before)

    # Value: protects=a vote without an id in api_records fails persist with the protocol number, not a bare "has no id" from the link gate; fails_when=require_vote_shape skips api_records or persist drops the number; why_new=TODOS.md "Check that vote links are right" item 11; seam=none
    def test_an_id_less_api_records_vote_is_refused_with_the_protocol_number(self):
        cache = _context_cache({"20/123": []}, {})
        conn = self.persisted(cache)
        for field in ("sitting_votes", "matched_roll_call_votes"):
            with self.subTest(field=field):
                report = json.loads((FIXTURES / "report.json").read_text())
                report["api_records"] = {field: [{"title": "ohne Kennung"}]}
                with self.assertRaisesRegex(ValueError, r"20/999.*a roll-call vote has no id"):
                    pulse_store.persist_report(conn, report, cache)

    # Value: protects=two vote ids equal after cleaning inside one report are one vote and the FIRST copy is stored (before the B4 edge fixes persist kept the last), for TOP votes and sitting_votes, in both orders; fails_when=iter_report_votes dedupes on the raw id again or persist writes every copy; why_new=review of the vote-identity cleaning rule (2026-10-31); seam=none
    def test_ids_equal_after_cleaning_store_the_first_copy(self):
        cache = _context_cache({"20/123": []}, {})
        for where in ("top", "sitting"):
            for first_raw, second_raw in ((" v1 ", "v1"), ("v1", " v1 ")):
                with self.subTest(where=where, order=(first_raw, second_raw)):
                    conn = self.persisted(cache)
                    report = json.loads((FIXTURES / "report.json").read_text())
                    template = report["agenda_items"][0]["votes"][0]
                    copies = [{**template, "id": first_raw, "title": "erste"}, {**template, "id": second_raw, "title": "zweite"}]
                    if where == "top":
                        report["agenda_items"][0]["votes"] = copies
                    else:
                        report["agenda_items"][0]["votes"] = []
                        for copy in copies:
                            copy["document_numbers"] = []  # no number under any TOP: a sitting vote by vote_links
                        report["sitting_votes"] = copies
                    pulse_store.persist_report(conn, report, cache)
                    self.assertEqual(self.rows(conn, "SELECT id, title FROM votes"), [("v1", "erste")])

    # Value: protects=a library caller handing persist a report with a TOP's singular "vote" is refused before any write; fails_when=persist reads the TOP as voteless and deletes the sitting's stored vote; why_new=only report loading refused the shape (B4 ship review 2026-10-22); seam=none
    def test_a_singular_vote_is_refused_and_the_store_stays_as_it_was(self):
        cache = _context_cache({"20/123": []}, {})
        conn = self.persisted(cache)
        before = self.rows(conn, "SELECT id, protocol_id, context_state FROM votes")
        self.assertEqual(len(before), 1)
        report = json.loads((FIXTURES / "report.json").read_text())
        report["agenda_items"][0]["vote"] = report["agenda_items"][0].pop("votes")[0]
        with self.assertRaisesRegex(ValueError, 'singular "vote"'):
            pulse_store.persist_report(conn, report, cache)
        self.assertEqual(self.rows(conn, "SELECT id, protocol_id, context_state FROM votes"), before)


class ParagraphMigrationTests(unittest.TestCase):
    def test_initialize_omits_paragraphs_and_accepts_already_absent_column(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        with conn:
            pulse_store.initialize(conn)
            pulse_store.initialize(conn)
        self.assertNotIn("paragraphs_json", {r["name"] for r in conn.execute("PRAGMA table_info(speeches)")})
        conn.close()

    def test_initialize_migrates_existing_speeches_without_changing_other_data(self):
        report = json.loads((FIXTURES / "report.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "store.sqlite")
            pulse_store.persist_report(conn, report)
            if "paragraphs_json" not in {r["name"] for r in conn.execute("PRAGMA table_info(speeches)")}:
                conn.execute("ALTER TABLE speeches ADD COLUMN paragraphs_json TEXT NOT NULL DEFAULT '[]'")
            columns = [r["name"] for r in conn.execute("PRAGMA table_info(speeches)") if r["name"] != "paragraphs_json"]
            query = "SELECT " + ", ".join(columns) + " FROM speeches ORDER BY id"
            before = [tuple(r) for r in conn.execute(query)]
            with conn:
                pulse_store.initialize(conn)
            self.assertNotIn("paragraphs_json", {r["name"] for r in conn.execute("PRAGMA table_info(speeches)")})
            self.assertEqual(before, [tuple(r) for r in conn.execute(query)])
            self.assertEqual([], list(conn.execute("PRAGMA foreign_key_check")))
            conn.close()

    def test_old_sqlite_warns_and_keeps_legacy_column(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        pulse_store.initialize(conn)
        if "paragraphs_json" not in {r["name"] for r in conn.execute("PRAGMA table_info(speeches)")}:
            conn.execute("ALTER TABLE speeches ADD COLUMN paragraphs_json TEXT NOT NULL DEFAULT '[]'")
        with mock.patch.object(sqlite3, "sqlite_version", "3.34.1"):
            with self.assertLogs(pulse_store.__name__, level="WARNING") as logs:
                pulse_store.initialize(conn)
        self.assertIn("3.35", logs.output[0])
        self.assertIn("paragraphs_json", {r["name"] for r in conn.execute("PRAGMA table_info(speeches)")})
        conn.close()


class PersistReportTests(unittest.TestCase):
    # Value: protects=a DIP position listed under several Tagesordnungspunkte (the Haushaltsgesetz under several Einzelpläne) keeps a link to each, with its place in that item's DIP list; fails_when=the position row carries one agenda_item_id and the last item persisted overwrites the others; why_new=80 stored positions had lost 153 of their links; seam=persist_report to SQL
    def test_one_position_under_three_items_keeps_three_links(self):
        report = json.loads((FIXTURES / "report.json").read_text())
        shared = report["agenda_items"][0]["api"]["positions"][0]
        own = {**shared, "id": "pos-9", "vorgang_id": "v9", "titel": "Einzelplan"}
        report["agenda_items"].append({**report["agenda_items"][1], "index": 3, "top_id": "T3", "xml_speakers": [], "xml_contributions": []})
        for item, positions in zip(report["agenda_items"], ([shared], [own, shared], [shared, shared])):
            item.setdefault("api", {})["positions"] = positions
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "store.sqlite")
            self.addCleanup(conn.close)
            for _refresh in range(2):
                pulse_store.persist_report(conn, report)
                rows = conn.execute(
                    "SELECT ai.top_id, link.proceeding_position_id, link.rank FROM agenda_item_positions link "
                    "JOIN agenda_items ai ON ai.id = link.agenda_item_id ORDER BY ai.item_index, link.rank"
                ).fetchall()
                self.assertEqual([tuple(row) for row in rows],
                                 [("T1", "pos-1", 1), ("T2", "pos-9", 1), ("T2", "pos-1", 2), ("T3", "pos-1", 1)])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM proceeding_positions").fetchone()[0], 2)

    # Value: protects=a Gesetz DIP records in a stored sitting is in the store with its readings, protocol and pages, also when no Tagesordnungspunkt lists it, and a later assignment adds the link to the same rows; fails_when=the readings of the Lobbyregistergesetz (266665) are dropped with the unassigned positions, or the second persist doubles them; why_new=906 of 2,420 Gesetze of WP 18 to 21 had no row; seam=persist_report to SQL
    def test_a_law_without_an_agenda_item_keeps_its_readings(self):
        report = lobbyregister_entry()["report"]
        question = {**report["api_records"]["vorgangspositionen"][0], "id": "1", "vorgang_id": "9", "vorgangstyp": "Mündliche Frage", "beschlussfassung": None}
        report["api_records"]["vorgangspositionen"] += [question, None, "junk", {"vorgangstyp": "Gesetzgebung"}]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "store.sqlite")
            self.addCleanup(conn.close)
            pulse_store.persist_report(conn, report)
            positions = "SELECT id, proceeding_id, position_type, document_number, page_start, page_end, activity_count FROM proceeding_positions ORDER BY id"
            stored = [("589007", LOBBYREGISTER, "2. Beratung", "19/218", "27594", "27602", 9),
                      ("589008", LOBBYREGISTER, "3. Beratung", "19/218", "27602", "27602", 0),
                      ("589266", LOBBYREGISTER, "2. Beratung", "19/218", "27672", "27677", 23)]
            self.assertEqual([tuple(row) for row in conn.execute(positions)], stored)
            self.assertEqual([(row["id"], row["proceeding_type"]) for row in conn.execute("SELECT * FROM proceedings")], [(LOBBYREGISTER, "Gesetzgebung")])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM agenda_item_positions").fetchone()[0], 0)

            report["agenda_items"][0]["api"]["positions"] = [validator.compact_position(report["api_records"]["vorgangspositionen"][0])]
            pulse_store.persist_report(conn, report)
            self.assertEqual([tuple(row) for row in conn.execute(positions)], stored)
            self.assertEqual([row[0] for row in conn.execute("SELECT proceeding_position_id FROM agenda_item_positions")], ["589007"])

    # Value: protects=a law on a Tagesordnungspunkt keeps the title that position gives it when an unassigned reading of another sitting words it differently; fails_when=the store takes an earlier title of the law (334568 would lose "und weiterer Vorschriften", and recipe r5 with it); why_new=unassigned readings are stored, and the sittings are persisted newest first; seam=persist_report to SQL
    def test_an_unassigned_reading_does_not_retitle_a_law(self):
        newer = lobbyregister_entry()["report"]
        newer["agenda_items"][0]["api"]["positions"] = [validator.compact_position(newer["api_records"]["vorgangspositionen"][0])]
        older = lobbyregister_entry()["report"]
        older["protocol"].update(id="5347", dokumentnummer="19/174", datum="2020-09-11")
        older["agenda_items"] = []
        older["api_records"]["vorgangspositionen"] = [{**older["api_records"]["vorgangspositionen"][0], "id": "570801", "titel": "Erster Titel"}]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "store.sqlite")
            self.addCleanup(conn.close)
            for report in (newer, older):
                pulse_store.persist_report(conn, report)
            self.assertEqual([row[0] for row in conn.execute("SELECT title FROM proceedings")], [newer["api_records"]["vorgangspositionen"][0]["titel"]])
            self.assertEqual(conn.execute("SELECT title FROM proceeding_positions WHERE id = '570801'").fetchone()[0], "Erster Titel")

    # Value: protects=a position keeps no link to the Tagesordnungspunkt that only begins on the page where it ends, or ended where it begins, so r5 counts the Reden of its own debate; fails_when=every item whose pages touch the position's is stored, or an item that lies inside the position is dropped with the neighbours; why_new=57 links on 54 positions, 6 Vorgänge with a wrong Reden count (UNAMID 30 for 15); seam=persist_report to SQL
    def test_a_position_keeps_no_link_to_the_neighbour_on_its_boundary_page(self):
        base = json.loads((FIXTURES / "report.json").read_text())
        position = {**base["agenda_items"][0]["api"]["positions"][0], "id": "pos-1"}

        def links(pages, items):
            report = json.loads(json.dumps(base))
            start, end = pages
            listed = {**position, "source": {**position["source"], "anfangsseite": start, "endseite": end}}
            template = {**report["agenda_items"][1], "xml_speakers": [], "xml_contributions": []}
            report["agenda_items"] = [
                {**template, "index": index, "top_id": top_id, "api": {"positions": [listed]},
                 "page_range": {"start": {"page": first}, "end": {"page": last}} if first else None}
                for index, (top_id, first, last) in enumerate(items, start=1)
            ]
            with tempfile.TemporaryDirectory() as tmp:
                conn = pulse_store.connect(Path(tmp) / "store.sqlite")
                try:
                    pulse_store.persist_report(conn, report)
                    return [row[0] for row in conn.execute(
                        "SELECT ai.top_id FROM agenda_item_positions link JOIN agenda_items ai ON ai.id = link.agenda_item_id ORDER BY ai.item_index")]
                finally:
                    conn.close()

        # 19/2: UNAMID on pp. 67-75, UNMISS begins on p. 75.
        self.assertEqual(links((67, 75), [("UNAMID", 67, 74), ("UNMISS", 75, 82)]), ["UNAMID"])
        # 21/24: Einzelplan 05 on pp. 2503-2524, Einzelplan 04 ended on p. 2503.
        self.assertEqual(links((2503, 2524), [("EP 04", 2455, 2503), ("EP 05", 2504, 2524)]), ["EP 05"])
        # 21/111: the Haushaltsgesetz over the whole week keeps every Einzelplan.
        self.assertEqual(links((14020, 14128), [("EP 04", 14020, 14064), ("EP 05", 14065, 14089), ("EP 23", 14108, 14127)]),
                         ["EP 04", "EP 05", "EP 23"])
        # 18/4: the Vereidigung (pp. 230-231) is the Eidesleistung on p. 231;
        # 21/91: the first reading is called on one page and debated later.
        self.assertEqual(links((230, 231), [("Wahl", 230, 230), ("Eidesleistung", 231, 231)]), ["Wahl", "Eidesleistung"])
        self.assertEqual(links((11253, 11279), [("TOP 3", 11253, 11253), ("EP 08", 11260, 11278)]), ["TOP 3", "EP 08"])
        # The only item a position has stays, and so does one without pages.
        self.assertEqual(links((67, 75), [("UNMISS", 75, 82)]), ["UNMISS"])
        self.assertEqual(links((67, 75), [("UNAMID", 67, 74), ("ohne Seite", None, None)]), ["UNAMID", "ohne Seite"])

    def test_persist_report_writes_expected_graph_and_is_idempotent(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                first_counts = self._counts(conn)

                self.assertEqual(first_counts["protocols"], 1)
                self.assertEqual(first_counts["agenda_items"], 2)
                self.assertEqual(first_counts["speeches"], 3)
                self.assertEqual(first_counts["votes"], 1)
                self.assertEqual(first_counts["vote_members"], 2)
                self.assertEqual(first_counts["vote_fractions"], 2)
                self.assertEqual(first_counts["parties"], 3)
                self.assertEqual(first_counts["documents"], 2)
                self.assertEqual(first_counts["mps"], 6)

                row = conn.execute(
                    """
                    SELECT s.rede_id, m.display_name, p.name AS party
                    FROM speeches s
                    JOIN mps m ON s.mp_id = m.id
                    LEFT JOIN parties p ON m.party_id = p.id
                    WHERE s.rede_id = 'R1'
                    """
                ).fetchone()
                self.assertEqual(dict(row), {"rede_id": "R1", "display_name": "Ada Lovelace", "party": "SPD"})

                votes = {
                    row["display_name"]: row["vote"]
                    for row in conn.execute(
                        """
                        SELECT m.display_name, vm.vote
                        FROM vote_members vm
                        JOIN mps m ON vm.mp_id = m.id
                        ORDER BY m.display_name
                        """
                    )
                }
                self.assertEqual(votes, {"Ada Lovelace": "yes", "Bruno Beispiel": "no"})

                pulse_store.persist_report(conn, report)
                self.assertEqual(self._counts(conn), first_counts)
            finally:
                conn.close()

    # Value: protects=two members of one vote that resolve to one person stop the build instead of losing a Stimme; fails_when=the second row replaces the first (two "Max Meier"/SPD with different profile links stored one row); why_new=the write was an upsert; seam=persist_report
    def test_two_members_of_a_vote_that_resolve_to_one_person_are_refused(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        vote = report["agenda_items"][0]["votes"][0]
        vote["members"] = [
            {"name": "Max Meier", "faction": "SPD", "vote": choice, "profile_url": f"https://www.bundestag.de/abgeordnete/{number}"}
            for choice, number in (("yes", 1), ("no", 2))]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                with self.assertRaisesRegex(pulse_store.VoteMemberCollisionError, rf"vote {vote['id']} .*Max Meier.*Max Meier"):
                    pulse_store.persist_report(conn, report)
            finally:
                conn.close()

    # Value: protects=MPs whose member cards link back to the Abstimmung keep one vote_members row each, so every group's rows add up to its vote_fractions counts;
    #   fails_when=the Abstimmung URL serves as a profile identity and folds them into one mp, the last row written keeping its party and Stimme (63 rows in 22 groups of 11 votes on the reference store, TODOS Completed), or a Stimme is stored with the wrong vote or group, or a group's vote_fractions row goes missing;
    #   why_new=found while keying the Abweichler dedupe on identity (2026-10-22); the per-group check is the symptom of the TODOS entry; seam=derive.vote_member_identity
    def test_members_linked_to_the_abstimmung_page_stay_one_row_each(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        vote = report["agenda_items"][0]["votes"][0]
        vote["members"].append({"name": "Carla Muster", "faction": "fraktionslos", "vote": "yes"})
        vote["fractions"] = [
            {"name": "SPD", "counts": {"yes": 1, "no": 0, "abstain": 0, "absent": 0}, "total": 1},
            {"name": "CDU/CSU", "counts": {"yes": 0, "no": 1, "abstain": 0, "absent": 0}, "total": 1},
            {"name": "fraktionslos", "counts": {"yes": 1, "no": 0, "abstain": 0, "absent": 0}, "total": 1},
        ]
        vote["total"] = {"yes": 2, "no": 1, "abstain": 0, "absent": 0}
        for member in vote["members"]:
            member["profile_url"] = vote["detail_url"]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                rows = conn.execute(
                    "SELECT m.display_name, m.profile_url FROM vote_members vm JOIN mps m ON vm.mp_id = m.id ORDER BY 1"
                ).fetchall()
                self.assertEqual(
                    [tuple(row) for row in rows],
                    [("Ada Lovelace", None), ("Bruno Beispiel", None), ("Carla Muster", None)],
                )
                # The query below reads from vote_fractions, so an empty table would pass it.
                self.assertEqual(tuple(conn.execute("SELECT COUNT(*), SUM(total_count) FROM vote_fractions").fetchone()), (3, 3))
                short_groups = conn.execute(
                    """
                    SELECT p.name, f.yes_count, f.no_count, COUNT(vm.mp_id),
                           SUM(vm.vote = 'yes'), SUM(vm.vote = 'no')
                    FROM vote_fractions f
                    JOIN parties p ON p.id = f.party_id
                    LEFT JOIN vote_members vm ON vm.vote_id = f.vote_id AND vm.party_id = f.party_id
                    GROUP BY f.vote_id, f.party_id
                    HAVING COUNT(vm.mp_id) != f.total_count
                        OR IFNULL(SUM(vm.vote = 'yes'), 0) != f.yes_count
                        OR IFNULL(SUM(vm.vote = 'no'), 0) != f.no_count
                    """
                ).fetchall()
                self.assertEqual([tuple(row) for row in short_groups], [])
            finally:
                conn.close()

    # Value: protects=a Beitrag shares its speaker's mps row with that Person's Rede; a silent asker keeps the announced name with no mp; re-persist adds no rows;
    #   fails_when=persist_contributions makes a second mps row, invents an mp for an id-less asker, or a second persist duplicates contributions/mps;
    #   why_new=test_repersist asserts only counts by kind and that mp_id is set, not identity with the Rede's row, the NULL-asker branch or a same-store second persist; seam=none
    def test_contributions_share_the_speakers_mp_and_a_silent_asker_has_none(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        item = report["agenda_items"][0]
        ada = item["xml_speakers"][0]["speaker"]
        item["xml_contributions"] = [
            {
                "kind": "kurzintervention",
                "rede_id": "K1",
                "parent_rede_id": "R1",
                "sequence": 1,
                "source_page": {"page": 102, "quadrant": "B"},
                "speaker": json.loads(json.dumps(ada)),
                "char_count": 12,
                "text": "Kurz gesagt.",
            },
            {
                "kind": "fragestunde_frage",
                "rede_id": None,
                "parent_rede_id": None,
                "sequence": 2,
                "source_page": None,
                "speaker": {"xml_redner_id": None, "display_name": "Jan Köstering"},
                "char_count": 4,
                "text": "Wie?",
            },
        ]

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                mps_before = conn.execute("SELECT COUNT(*) FROM mps").fetchone()[0]
                rede_mp = conn.execute("SELECT mp_id FROM speeches WHERE rede_id = 'R1'").fetchone()["mp_id"]
                kurz, frage = conn.execute(
                    "SELECT kind, rede_id, parent_rede_id, mp_id, speaker_name, fraktion, sprechrolle, page "
                    "FROM contributions ORDER BY sequence"
                ).fetchall()
                self.assertEqual((kurz["mp_id"], kurz["parent_rede_id"], kurz["page"]), (rede_mp, "R1", 102))
                self.assertEqual(kurz["fraktion"], "SPD")
                self.assertEqual(
                    (frage["mp_id"], frage["speaker_name"], frage["fraktion"], frage["sprechrolle"], frage["rede_id"], frage["page"]),
                    (None, "Jan Köstering", None, None, None, None),
                )
                # The announced name makes no mps row.
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM mps WHERE display_name = 'Jan Köstering'").fetchone()[0], 0)

                pulse_store.persist_report(conn, report)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM contributions").fetchone()[0], 2)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM mps").fetchone()[0], mps_before)
            finally:
                conn.close()

    def test_a_turn_without_a_known_person_keeps_no_binding_of_the_turn_that_had_its_id(self) -> None:
        # 18/19: a debate split off moved the Fragestunde turns up, and an asker the XML gives no id took the place of another.
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        item = report["agenda_items"][0]
        turn = {"kind": "fragestunde_frage", "rede_id": None, "parent_rede_id": None, "sequence": 2, "source_page": None,
                "speaker": item["xml_speakers"][0]["speaker"], "char_count": 4, "text": "Wie?"}
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                bound = []
                for speaker in (turn["speaker"], {"xml_redner_id": None, "display_name": "Jan Köstering"}):
                    item["xml_contributions"] = [{**turn, "speaker": json.loads(json.dumps(speaker))}]
                    pulse_store.persist_report(conn, report)
                    bound.append([row[0] is not None for row in conn.execute(
                        "SELECT b.person_id FROM contributions c LEFT JOIN person_bindings b ON b.id = c.id")])
                self.assertEqual(bound, [[True], [False]])
            finally:
                conn.close()

    def _counts(self, conn) -> dict[str, int]:
        tables = [
            "protocols",
            "agenda_items",
            "speeches",
            "votes",
            "vote_members",
            "vote_fractions",
            "parties",
            "documents",
            "mps",
        ]
        return {
            table: int(conn.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()["count"])
            for table in tables
        }


def _report_with_every_counted_unit() -> dict:
    """report.json plus one TOP Beitrag, one sitting-level Beitrag and one
    withheld Rede with one turn, so every stored count has a row to land in."""
    report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
    item = report["agenda_items"][0]
    speaker = json.loads(json.dumps(item["xml_speakers"][0]["speaker"]))
    beitrag = {"kind": "kurzintervention", "rede_id": "K1", "parent_rede_id": "R1", "sequence": 1,
               "source_page": None, "speaker": speaker, "char_count": 12, "text": "Kurz gesagt."}
    item["xml_contributions"] = [beitrag]
    report["xml_contributions"] = [{**beitrag, "kind": "zu_protokoll", "rede_id": "Z1", "parent_rede_id": None}]
    item["xml_withheld"] = [{
        "rede_id": "W1", "sequence": 9, "reason": "refused_nested_contribution", "reason_detail": "test", "would_be": "speech",
        "speaker": speaker, "source_page": None, "char_count": 5, "word_count": 1, "nested_word_count": 2,
        "text": "Text.", "nested_turns": [{"marker": 2, "speaker": speaker, "char_count": 9, "word_count": 2, "text": "Zwei Wort"}],
    }]
    return report


class StoredCountTests(unittest.TestCase):
    # Value: protects=a Rede, Beitrag or withheld count the report lacks or holds as None stops the persist with the store untouched;
    #   fails_when=persist stores the unknown count as a real 0 again (`int(x.get(k) or 0)`); why_new=the or-0 baseline audit; seam=none
    LOOKUPS = {
        "speech": (lambda r: r["agenda_items"][0]["xml_speakers"][0], ("paragraph_count", "char_count")),
        "contribution": (lambda r: r["agenda_items"][0]["xml_contributions"][0], ("char_count",)),
        "sitting contribution": (lambda r: r["xml_contributions"][0], ("char_count",)),
        "withheld unit": (lambda r: r["agenda_items"][0]["xml_withheld"][0], ("char_count", "word_count", "nested_word_count")),
        "withheld turn": (lambda r: r["agenda_items"][0]["xml_withheld"][0]["nested_turns"][0], ("char_count", "word_count")),
    }
    TABLES = ("protocols", "speeches", "contributions", "withheld_units", "withheld_turns")

    def test_a_missing_or_none_count_is_refused_and_nothing_is_written(self) -> None:
        for block, (unit_of, keys) in self.LOOKUPS.items():
            for key in keys:
                for case, error in (("absent", KeyError), ("None", TypeError)):
                    with self.subTest(block=block, key=key, case=case), tempfile.TemporaryDirectory() as tmp:
                        report = _report_with_every_counted_unit()
                        unit = unit_of(report)
                        if case == "absent":
                            del unit[key]
                        else:
                            unit[key] = None
                        conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
                        try:
                            with self.assertRaises(error) as raised:
                                pulse_store.persist_report(conn, report)
                            if case == "absent":
                                self.assertEqual(raised.exception.args, (key,))
                            for table in self.TABLES:
                                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
                        finally:
                            conn.close()

    def test_a_real_zero_is_stored_as_zero(self) -> None:
        report = _report_with_every_counted_unit()
        for block, (unit_of, keys) in self.LOOKUPS.items():
            for key in keys:
                unit_of(report)[key] = 0
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                rows = {
                    "speech": conn.execute("SELECT paragraph_count, char_count FROM speeches WHERE rede_id = 'R1'").fetchall(),
                    "contribution": conn.execute("SELECT char_count FROM contributions").fetchall(),
                    "withheld unit": conn.execute("SELECT char_count, word_count, nested_word_count FROM withheld_units").fetchall(),
                    "withheld turn": conn.execute("SELECT char_count, word_count FROM withheld_turns").fetchall(),
                }
            finally:
                conn.close()
        self.assertEqual({block: [tuple(row) for row in found] for block, found in rows.items()}, {
            "speech": [(0, 0)], "contribution": [(0,), (0,)], "withheld unit": [(0, 0, 0)], "withheld turn": [(0, 0)],
        })


class WouldBeCheckTests(unittest.TestCase):
    # Value: protects=a withheld unit's would_be outside validate_dip_protocol.WOULD_BE_VALUES never reaches a fresh store,
    #   so erste-reden's filter never meets a value it places on neither side; fails_when=the column loses its CHECK and a
    #   misspelled or new value is stored and silently read as no earlier Rede (ADR 0005); why_new=would_be had no CHECK
    #   (TODOS.md, 2026-12-07); seam=none
    def test_a_would_be_outside_the_values_is_refused_and_every_value_passes(self) -> None:
        import validate_dip_protocol

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, _report_with_every_counted_unit())
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM withheld_units").fetchone()[0], 1)
                with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK"):
                    conn.execute("UPDATE withheld_units SET would_be = 'rede'")
                for value in validate_dip_protocol.WOULD_BE_VALUES:
                    with self.subTest(value):
                        conn.execute("UPDATE withheld_units SET would_be = ?", (value,))
                        self.assertEqual(conn.execute("SELECT would_be FROM withheld_units").fetchone()[0], value)
            finally:
                conn.close()


class StoredWordingTests(unittest.TestCase):
    # Value: protects=the paragraph breaks of a Rede, a Beitrag, a withheld Rede and a turn in it reach the store;
    #   fails_when=a persist call goes back to `clean`, which collapses them; why_new=only the helper was tested; seam=none
    def test_each_wording_keeps_its_paragraph_breaks(self) -> None:
        report = _report_with_every_counted_unit()
        for block, (unit_of, _keys) in StoredCountTests.LOOKUPS.items():
            unit_of(report)["text"] = f"{block}:\u00a0  eins.\nZwei."
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                stored = [row[0] for query in (
                    "SELECT text FROM speeches WHERE rede_id = 'R1'", "SELECT text FROM contributions",
                    "SELECT text FROM withheld_units", "SELECT text FROM withheld_turns") for row in conn.execute(query)]
            finally:
                conn.close()
        self.assertEqual(sorted(stored), sorted(f"{block}: eins.\nZwei." for block in StoredCountTests.LOOKUPS))


class ParserCountContractTests(unittest.TestCase):
    # Value: protects=every parser path that makes a Rede, Beitrag or withheld unit sets each count persist reads, as an int;
    #   fails_when=a producer drops a count, which persist now refuses (StoredCountTests); why_new=the direct lookups rest on it; seam=none
    def test_every_producer_sets_each_stored_count(self) -> None:
        import validate_dip_protocol as dip

        def parse(name: str, change=lambda xml: xml, reviewed=()) -> dict:
            return dip.parse_protocol_xml(change((FIXTURES / name).read_text(encoding="utf-8")), reviewed=list(reviewed))

        def path(contribution: dict) -> str:
            rede_id = contribution.get("rede_id") or ""
            if contribution["kind"] == "zu_protokoll":
                return "annex"
            if rede_id.startswith("nested:"):
                return "nested Zwischenfrage"
            return "Rede as Beitrag" if rede_id else "Fragestunde turn"

        found: dict[str, list[tuple[dict, tuple[str, ...]]]] = {}
        parses = [
            parse("withholding/18-10-top3.xml", reviewed=_support.NAME_ENTRIES_18_10_TOP3),
            parse("speech-kinds-befragung-fragestunde.xml"),
            parse("offline-v5/plenarprotokoll-20-28.xml"),
            parse("a1-written-18-100.xml"),
            parse("a1-written-18-100.xml", lambda xml: xml.replace("(Tagesordnungspunkt 15)", "(Tagesordnungspunkt 999)")),
        ]
        for parsed in parses:
            for top in parsed["agenda_items"]:
                fields = dip.xml_top_fields(top)
                for speech in fields["xml_speakers"]:
                    found.setdefault("Rede", []).append((speech, ("paragraph_count", "char_count")))
                for contribution in fields["xml_contributions"]:
                    found.setdefault(path(contribution), []).append((contribution, ("char_count",)))
                for unit in fields["xml_withheld"]:
                    found.setdefault("withheld unit", []).append((unit, ("char_count", "word_count", "nested_word_count")))
                    for turn in unit["nested_turns"]:
                        found.setdefault("withheld turn", []).append((turn, ("char_count", "word_count")))
            for contribution in parsed["sitting_contributions"]:
                found.setdefault("sitting-level Beitrag", []).append((contribution, ("char_count",)))
        self.assertEqual(sorted(found), sorted([
            "Rede", "Rede as Beitrag", "Fragestunde turn", "nested Zwischenfrage", "annex",
            "sitting-level Beitrag", "withheld unit", "withheld turn",
        ]))
        for producer, units in found.items():
            for unit, keys in units:
                for key in keys:
                    with self.subTest(producer=producer, key=key):
                        self.assertIs(type(unit.get(key)), int)


class PartyNameTests(unittest.TestCase):
    """DIP's person.fraktion is a list; the store must hold the plain name."""

    def test_a_list_valued_fraktion_persists_one_clean_party_row(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        report["sampled_people"] = [
            {
                "id": "dip-ada",
                "titel": "Ada Lovelace, MdB, SPD",
                "fraktion": ["SPD"],
                "funktion": "Mitglied",
                "wahlperiode": "20",
            },
            {
                "id": "dip-bruno",
                "titel": "Bruno Beispiel, MdB",
                "fraktion": ["DIE LINKE", "fraktionslos"],
                "funktion": "Mitglied",
                "wahlperiode": "20",
            },
        ]

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                names = {row["name"] for row in conn.execute("SELECT name FROM parties")}
            finally:
                conn.close()

        self.assertIn("SPD", names)
        self.assertIn("Die Linke", names)
        self.assertFalse(
            [name for name in names if name.startswith("[")],
            f"a list repr reached parties.name: {sorted(names)}",
        )

    def test_unwrap_dip_faction_reads_lists_and_the_repr_the_bug_left_behind(self) -> None:
        self.assertEqual(pulse_store.unwrap_dip_faction(["CDU/CSU"]), "CDU/CSU")
        self.assertEqual(pulse_store.unwrap_dip_faction("['CDU/CSU']"), "CDU/CSU")
        self.assertEqual(pulse_store.unwrap_dip_faction("['SPD', 'AfD']"), "SPD")
        self.assertEqual(pulse_store.unwrap_dip_faction("CDU/CSU"), "CDU/CSU")
        self.assertIsNone(pulse_store.unwrap_dip_faction([]))
        self.assertIsNone(pulse_store.unwrap_dip_faction(None))
        # Not a repr, so it survives: the "[…]" shape alone does not mean list.
        self.assertEqual(pulse_store.unwrap_dip_faction("[nicht lesbar]"), "[nicht lesbar]")


class PartyMigrationTests(unittest.TestCase):
    """initialize() merges the duplicate rows the list-repr bug left in a store."""

    def _seed_dirty_store(self, conn) -> dict[str, int]:
        now = pulse_store.utc_now()
        ids = {}
        for name in ("CDU/CSU", "['CDU/CSU']", "['DIE LINKE']", "['BSW (Gruppe)']"):
            conn.execute(
                "INSERT INTO parties(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, name, now, now),
            )
            ids[name] = name
        for index, name in enumerate(("CDU/CSU", "['CDU/CSU']", "['DIE LINKE']", "['BSW (Gruppe)']")):
            pulse_store.upsert_mp(
                conn,
                now=now,
                display_name=f"MdB {index}",
                party_id=ids[name],
                identity_key=f"dip:seed-{index}",
                occurrence_id=f"fixture:dip:seed-{index}",
            )
        conn.execute(
            "INSERT INTO votes(id, top_link_step, created_at, updated_at) VALUES ('v1', 'none', ?, ?)", (now, now)
        )
        for name, yes in (("CDU/CSU", 5), ("['CDU/CSU']", 3), ("['DIE LINKE']", 2)):
            conn.execute(
                """
                INSERT INTO vote_fractions(vote_id, party_id, yes_count, total_count, rank)
                VALUES ('v1', ?, ?, ?, 1)
                """,
                (ids[name], yes, yes),
            )
        mp_id = conn.execute("SELECT id FROM mps WHERE identity_key = 'dip:seed-1'").fetchone()["id"]
        conn.execute(
            "INSERT INTO vote_members(vote_id, mp_id, party_id, vote) VALUES ('v1', ?, ?, 'yes')",
            (mp_id, ids["['CDU/CSU']"]),
        )
        return ids

    def test_migration_merges_duplicates_and_leaves_no_dangling_party_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                ids = self._seed_dirty_store(conn)

                pulse_store.initialize(conn)

                names = [row["name"] for row in conn.execute("SELECT name FROM parties ORDER BY name")]
                # "BSW (Gruppe)" is the Gruppe BSW: one Zusammenschluss, one row.
                self.assertEqual(names, ["CDU/CSU", "Die Linke", "Gruppe BSW"])
                self.assertEqual(len(names), len(set(names)))

                dangling = conn.execute(
                    """
                    SELECT COUNT(*) AS n FROM mps
                     WHERE party_id IS NOT NULL
                       AND party_id NOT IN (SELECT id FROM parties)
                    """
                ).fetchone()["n"]
                self.assertEqual(dangling, 0)
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) AS n FROM mps WHERE party_id IS NULL").fetchone()["n"],
                    0,
                )

                # Both CDU/CSU MdBs now point at the surviving row.
                kept = conn.execute("SELECT id FROM parties WHERE name = 'CDU/CSU'").fetchone()["id"]
                self.assertEqual(kept, ids["CDU/CSU"])
                self.assertEqual(
                    conn.execute(
                        "SELECT COUNT(*) AS n FROM mps WHERE party_id = ?", (kept,)
                    ).fetchone()["n"],
                    2,
                )

                # The duplicate's vote_fractions row was absorbed, not dropped.
                fractions = {
                    row["name"]: row["yes_count"]
                    for row in conn.execute(
                        """
                        SELECT p.name, vf.yes_count FROM vote_fractions vf
                        JOIN parties p ON p.id = vf.party_id
                        """
                    )
                }
                self.assertEqual(fractions, {"CDU/CSU": 8, "Die Linke": 2})
                self.assertEqual(
                    conn.execute(
                        "SELECT party_id FROM vote_members WHERE vote_id = 'v1'"
                    ).fetchone()["party_id"],
                    kept,
                )

                # Idempotent: a second pass over a clean store changes nothing.
                before = conn.execute("SELECT id, name FROM parties ORDER BY id").fetchall()
                pulse_store.initialize(conn)
                after = conn.execute("SELECT id, name FROM parties ORDER BY id").fetchall()
                self.assertEqual([tuple(row) for row in before], [tuple(row) for row in after])
            finally:
                conn.close()

    def test_a_merge_that_flips_the_majority_recomputes_leading_vote(self) -> None:
        # meiste-abweichler counts a member as a dissenter via
        # vm.vote <> vf.leading_vote, so a merge that changes the majority
        # without updating leading_vote would silently swap who counts as
        # loyal vs. dissenting for every vote_member row already keyed to
        # the surviving party.
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                now = pulse_store.utc_now()
                conn.execute(
                    "INSERT INTO parties(id, name, created_at, updated_at) VALUES ('clean', 'CDU/CSU', ?, ?)",
                    (now, now),
                )
                canonical_id = "clean"
                conn.execute(
                    "INSERT INTO parties(id, name, created_at, updated_at) VALUES ('dirty', \"['CDU/CSU']\", ?, ?)",
                    (now, now),
                )
                duplicate_id = "dirty"
                conn.execute("INSERT INTO votes(id, top_link_step, created_at, updated_at) VALUES ('v1', 'none', ?, ?)", (now, now))
                # Canonical row: a lone "yes" (leading_vote "yes"). Duplicate:
                # ten "no" votes (leading_vote "no"). Merged majority is "no".
                conn.execute(
                    "INSERT INTO vote_fractions(vote_id, party_id, yes_count, no_count, total_count, leading_vote, rank) "
                    "VALUES ('v1', ?, 1, 0, 1, 'yes', 2)",
                    (canonical_id,),
                )
                conn.execute(
                    "INSERT INTO vote_fractions(vote_id, party_id, yes_count, no_count, total_count, leading_vote, rank) "
                    "VALUES ('v1', ?, 0, 10, 10, 'no', 1)",
                    (duplicate_id,),
                )
                conn.commit()

                pulse_store.initialize(conn)

                row = conn.execute(
                    "SELECT yes_count, no_count, total_count, leading_vote, rank FROM vote_fractions WHERE vote_id = 'v1'"
                ).fetchone()
                # The merged row keeps the place of the first of the two (the duplicate's rank 1).
                self.assertEqual(dict(row), {"yes_count": 1, "no_count": 10, "total_count": 11, "leading_vote": "no", "rank": 1})
            finally:
                conn.close()


class SpeechFraktionTests(unittest.TestCase):
    def test_speeches_carry_the_fraktion_the_protocol_names(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        speakers = report["agenda_items"][0]["xml_speakers"]
        speakers[0]["speaker"]["fraktion"] = "B90/GRÜNE"
        speakers[1]["speaker"].pop("fraktion", None)
        speakers[1]["speaker"]["role"] = "Bundesminister für Gesundheit"

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                rows = {
                    row["rede_id"]: (row["fraktion"], row["party"], row["sprechrolle"])
                    for row in conn.execute(
                        """
                        SELECT s.rede_id, s.fraktion, p.name AS party, s.sprechrolle
                        FROM speeches s
                        LEFT JOIN mps m ON m.id = s.mp_id
                        LEFT JOIN parties p ON p.id = m.party_id
                        """
                    )
                }
                party_names = {row["name"] for row in conn.execute("SELECT name FROM parties")}
            finally:
                conn.close()

        # Normalised the same way parties.name is.
        self.assertEqual(rows["R1"], ("BÜNDNIS 90/DIE GRÜNEN", "BÜNDNIS 90/DIE GRÜNEN", None))
        # No Fraktion in the XML but a role: the Rede counts for the Bundesregierung
        # and the speaker belongs to no Zusammenschluss, so there is no party row
        # for "Regierung" (ADR 0001).
        self.assertEqual(rows["R2"], (None, None, "bundesregierung"))
        self.assertNotIn("Regierung", party_names)

    @unittest.skipUnless(
        sqlite3.sqlite_version_info >= (3, 35),
        "ALTER TABLE ... DROP COLUMN needs SQLite 3.35+ to stage the old schema",
    )
    def test_the_column_is_added_to_a_store_that_predates_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pulse.sqlite"
            conn = pulse_store.connect(path)
            try:
                pulse_store.initialize(conn)
                conn.execute("ALTER TABLE speeches DROP COLUMN fraktion")
                self.assertNotIn(
                    "fraktion",
                    {row["name"] for row in conn.execute("PRAGMA table_info(speeches)")},
                )

                pulse_store.initialize(conn)

                self.assertIn(
                    "fraktion",
                    {row["name"] for row in conn.execute("PRAGMA table_info(speeches)")},
                )
            finally:
                conn.close()


class VoteResultColumnsTests(unittest.TestCase):
    def test_initialize_adds_result_and_xlsx_columns(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        with conn:
            pulse_store.initialize(conn)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(votes)")}
        self.assertTrue({"result_raw", "result_source", "xlsx_url"} <= columns)
        conn.close()

    def test_persist_votes_writes_result_and_xlsx_url_and_updates_on_conflict(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        vote = report["agenda_items"][0]["votes"][0]
        vote["result_raw"] = "accepted"
        vote["result_source"] = "official"
        vote["xlsx_url"] = "https://www.bundestag.de/resource/blob/1/vote_xls.xlsx"

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                row = conn.execute(
                    "SELECT result_raw, result_source, xlsx_url FROM votes WHERE id = ?", (vote["id"],)
                ).fetchone()
                self.assertEqual(tuple(row), ("accepted", "official", vote["xlsx_url"]))

                # A rebuild that resolves a different result overwrites it, but a
                # run that found no XLSX link keeps the stored one.
                vote["result_raw"] = "rejected"
                vote["result_source"] = "derived"
                vote["xlsx_url"] = None
                pulse_store.persist_report(conn, report)
                row = conn.execute(
                    "SELECT result_raw, result_source, xlsx_url FROM votes WHERE id = ?", (vote["id"],)
                ).fetchone()
                self.assertEqual(tuple(row), ("rejected", "derived", "https://www.bundestag.de/resource/blob/1/vote_xls.xlsx"))

                # A newly found link still replaces the stored one.
                vote["xlsx_url"] = "https://www.bundestag.de/resource/blob/2/vote_xls.xlsx"
                pulse_store.persist_report(conn, report)
                row = conn.execute("SELECT xlsx_url FROM votes WHERE id = ?", (vote["id"],)).fetchone()
                self.assertEqual(row[0], vote["xlsx_url"])
            finally:
                conn.close()

    def test_persist_votes_clears_the_link_on_an_explicit_ambiguous_refusal(self) -> None:
        # xlsx_ambiguous=True means the scraper found 2+ distinct XLSX files
        # for this vote's (date, title) and explicitly refused to guess - that
        # refusal must win over the old stored link, unlike a plain missing
        # xlsx_url (e.g. a duplicate attachment of the same vote), which
        # COALESCE is meant to preserve (Codex structured review, 2026-09-27).
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        vote = report["agenda_items"][0]["votes"][0]
        vote["xlsx_url"] = "https://www.bundestag.de/resource/blob/1/vote_xls.xlsx"

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                row = conn.execute("SELECT xlsx_url FROM votes WHERE id = ?", (vote["id"],)).fetchone()
                self.assertEqual(row[0], vote["xlsx_url"])

                vote["xlsx_url"] = None
                vote["xlsx_ambiguous"] = True
                pulse_store.persist_report(conn, report)
                row = conn.execute("SELECT xlsx_url FROM votes WHERE id = ?", (vote["id"],)).fetchone()
                self.assertIsNone(row[0])
            finally:
                conn.close()

    def test_persist_votes_drops_the_link_once_the_title_changed(self) -> None:
        # The stored xlsx_url was matched by (date, title); the same guard
        # carry_forward_vote_provenance applies at the report layer must also
        # hold at the SQL layer, or a title correction between builds would
        # leave a no-longer-matching link stuck on the row forever (coverage
        # audit, 2026-09-27).
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        vote = report["agenda_items"][0]["votes"][0]
        vote["xlsx_url"] = "https://www.bundestag.de/resource/blob/1/vote_xls.xlsx"

        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                row = conn.execute("SELECT xlsx_url FROM votes WHERE id = ?", (vote["id"],)).fetchone()
                self.assertEqual(row[0], vote["xlsx_url"])

                vote["title"] = f"{vote['title']} (korrigiert)"
                vote["xlsx_url"] = None
                pulse_store.persist_report(conn, report)
                row = conn.execute("SELECT xlsx_url FROM votes WHERE id = ?", (vote["id"],)).fetchone()
                self.assertIsNone(row[0])
            finally:
                conn.close()


class PrintedDrucksachenRowsTests(unittest.TestCase):
    # Value: protects=a number a TOP prints as plain text is one xml row with no url, beside at most one api row of the same document; fails_when=the parser repeats a number or persist needs a url; why_new=WP 18-20 TOPs gained printed numbers; seam=persist_report
    def test_a_printed_number_is_one_xml_row_without_a_url(self) -> None:
        import test_vote_links as parity

        report = json.loads(json.dumps(parity.OnlineReplayParityTests().online("20/777")))
        url = "https://dserver.bundestag.de/btd/20/007/2000778.pdf"
        report["agenda_items"][2]["api"]["linked_drucksachen"] = [
            {"dokumentnummer": "20/778", "vorgang_id": "v", "herausgeber": "BT", "url": url}]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                rows = [tuple(row) for row in conn.execute(
                    "SELECT aid.source, d.document_number, aid.url FROM agenda_item_documents aid "
                    "JOIN documents d ON d.id = aid.document_id JOIN agenda_items ai ON ai.id = aid.agenda_item_id "
                    "WHERE ai.top_id = 'Zusatzpunkt 3' ORDER BY aid.source, aid.rank")]
            finally:
                conn.close()
        self.assertEqual(rows, [("api", "20/778", url), ("xml", "20/777", None), ("xml", "20/778", None)])


class ArchiveColumnsTests(unittest.TestCase):
    """Schema 10 (A4 slice 1): the order and per-item urls the votes archive reads."""

    # Value: protects=persist stores a vote's Drucksache order, its Fraktion order, each TOP's own url and order per source, and a missing total as NULL; fails_when=a rank follows insertion of a duplicate, an XML reference listed twice keeps its first url (document_source_links takes the last), a DIP link its last, or a missing count becomes 0 again; why_new=A4 slice 1; seam=none
    def test_ranks_urls_and_null_totals(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        item = report["agenda_items"][0]
        vote = item["votes"][0]
        # Value: protects=vote_documents.rank is gapless from 1 although a number repeats in the middle of the list (21/02 is the document 21/2 written with a zero, as the roll-call text can print it): the DATA.md meaning of rank says "lückenlos ab 1"; fails_when=rank follows the position in the number list, so 21/1 gets 3; why_new=the repeat at the end of this list cannot show a gap, only one before a later number can; seam=none; no_claim=text order of the list (the parser's job)
        vote["document_numbers"] = ["21/2", "21/02", "21/1", "21/2"]
        vote["total"] = {"yes": 3, "no": 0}
        vote["fractions"] = [
            {"name": "SPD", "counts": {"yes": 3}},
            {"name": "AfD", "counts": {"no": 0}},
            {"name": "Gruppe BSW", "counts": {}},
            {"name": "BSW (Gruppe)", "counts": {}},
        ]
        item["xml_drucksachen"] = [
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/a.pdf"},
            {"dokumentnummer": "21/3"},
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/b.pdf"},
            {"dokumentnummer": "21/1"},
        ]
        item.setdefault("api", {})["linked_drucksachen"] = [
            {"dokumentnummer": "21/2", "url": "https://dserver.bundestag.de/btd/21/000/c.pdf"},
            {"dokumentnummer": "21/2", "url": "https://dserver.bundestag.de/btd/21/000/d.pdf"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                vote_id = str(vote["id"])
                self.assertEqual(
                    conn.execute(
                        "SELECT yes_count, no_count, abstain_count, absent_count FROM votes WHERE id = ?", (vote_id,)
                    ).fetchone()[:],
                    (3, 0, None, None),
                )
                self.assertEqual(
                    [tuple(row) for row in conn.execute(
                        "SELECT d.document_number, vd.rank FROM vote_documents vd JOIN documents d ON d.id = vd.document_id "
                        "WHERE vd.vote_id = ? ORDER BY vd.rank", (vote_id,))],
                    [("21/2", 1), ("21/1", 2)],
                )
                self.assertEqual(
                    [tuple(row) for row in conn.execute(
                        "SELECT pa.name, vf.rank FROM vote_fractions vf JOIN parties pa ON pa.id = vf.party_id "
                        "WHERE vf.vote_id = ? ORDER BY vf.rank", (vote_id,))],
                    [("SPD", 1), ("AfD", 2), ("Gruppe BSW", 3)],
                )
                self.assertEqual(
                    [tuple(row) for row in conn.execute(
                        "SELECT aid.source, d.document_number, aid.url, aid.rank FROM agenda_item_documents aid "
                        "JOIN documents d ON d.id = aid.document_id ORDER BY aid.source, aid.rank")],
                    [
                        ("api", "21/2", "https://dserver.bundestag.de/btd/21/000/c.pdf", 1),
                        ("xml", "21/1", "https://dserver.bundestag.de/btd/21/000/b.pdf", 1),
                        ("xml", "21/3", None, 2),
                    ],
                )
            finally:
                conn.close()


    # Value: protects=a cached report's four-zero total (the pre-0.32 listing padding) is stored as NULL, while a real 0 beside other counts stays 0; fails_when=_stored_total goes and r4 ranks a 0:0 vote as the closest vote; why_new=0.32 ship review; seam=none
    def test_four_zero_total_is_stored_as_missing(self) -> None:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        vote = report["agenda_items"][0]["votes"][0]
        vote["total"] = {"yes": 0, "no": 0, "abstain": 0, "absent": 0}
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                self.assertEqual(
                    conn.execute(
                        "SELECT yes_count, no_count, abstain_count, absent_count FROM votes WHERE id = ?", (str(vote["id"]),)
                    ).fetchone()[:],
                    (None, None, None, None),
                )
            finally:
                conn.close()


class ConnectGuardTests(unittest.TestCase):
    def test_connect_refuses_a_store_with_a_nonzero_user_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "distribution.sqlite"
            conn = pulse_store.connect(db_path)
            conn.execute("PRAGMA user_version = 1")
            conn.close()

            with self.assertRaises(RuntimeError) as ctx:
                pulse_store.connect(db_path)
            self.assertIn("distribution copy", str(ctx.exception))

    def test_connect_refuses_a_store_with_a_datenstand_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "distribution.sqlite"
            conn = pulse_store.connect(db_path)
            conn.execute("CREATE TABLE datenstand (tag TEXT)")
            conn.close()

            with self.assertRaises(RuntimeError):
                pulse_store.connect(db_path)

    def test_connect_accepts_an_ordinary_build_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "pulse.sqlite"
            conn = pulse_store.connect(db_path)
            pulse_store.initialize(conn)
            conn.close()
            # Reconnecting to a normal, already-initialized store must not raise.
            conn = pulse_store.connect(db_path)
            conn.close()



class DocumentUrlRankTests(unittest.TestCase):
    # Value: protects=a Drucksache number with non-ASCII digits is treated as encoding no checkable path instead of crashing the persist; fails_when=_encodes_document_number goes back to str.isdigit, which accepts '²' and int() raises; why_new=every URL-rank case used ASCII numbers; seam=none
    def test_non_ascii_digits_encode_no_checkable_path(self) -> None:
        for issuer, number in (("BT", "2²/1"), ("BR", "٢٣/١")):
            with self.subTest(number=number):
                self.assertFalse(pulse_store._encodes_document_number(issuer, number, "/btd/2/000/200001.pdf"))
        self.assertTrue(pulse_store._encodes_document_number("BT", "20/8601", "/btd/20/086/2008601.pdf"))


if __name__ == "__main__":
    unittest.main()
