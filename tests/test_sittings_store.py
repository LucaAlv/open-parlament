"""The DIP catalogue and the exclusion record in the build store (A4 slice 2):
what a rebuild writes to ``sittings``, ``sitting_catalog_stand`` and
``coverage_exclusions``, and what the pages and the export read back."""
from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _site_store_fixture as store_fixture
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as build
import sitting_coverage
import data_export
import data_manifest
from render.pages import daten
import derive
import facts
from _sittings import sitting
import persist_store as pulse_store
import site_store


def record(identifier: str, number: str, day: str) -> dict:
    return {"id": identifier, "dokumentnummer": number, "datum": day, "titel": f"Protokoll {number}",
            "fundstelle": {"pdf_url": f"https://dserver.bundestag.de/btp/{number.replace('/', '')}.pdf"}}


#: One sitting DIP lists without a dossier on each side of the stored one.
LISTED = [record("9003", "21/3", "2025-05-15"), record("9002", "21/2", "2025-05-14"), record("9001", "21/1", "2025-03-25")]
EXCLUSION = {"document_number": " 21/1 ", "date": "2025-03-25", "reason": "source_defect",
             "reason_detail": "Die Datei enthält eine andere Sitzung.", "recorded_at": "2026-01-01T00:00:00Z"}


def item(top: str, heading: str, index: int, speeches: int = 0) -> dict:
    return {"index": index, "top_id": top, "heading": heading, "xml_speech_count": speeches,
            "xml_speakers": [{"rede_id": f"ID21002{index:02d}{n:02d}", "sequence": n + 1, "text": "Ein Satz.", "char_count": 9, "paragraph_count": 1, "paragraphs": ["Ein Satz."],
                          "speaker": {"display_name": f"Person {index}{n}"}} for n in range(speeches)]}


class SittingsStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "site"
        self.path = store_fixture.store_path(self.output)

    def rebuild(self, *, catalog=None, exclusions=(), number="21/2", items=()) -> None:
        report = {"protocol": {"id": "9002", "dokumentnummer": number, "datum": "2025-05-14", "titel": "Protokoll der 2. Sitzung",
                               "verteildatum": "2025-05-15", "pdf_url": "https://dserver.bundestag.de/btp/21/21002.pdf",
                               "xml_url": "https://dserver.bundestag.de/btp/21/21002.xml"},
                  "agenda_items": list(items)}
        with contextlib.redirect_stderr(io.StringIO()):
            build.rebuild_database_from_entries(
                self.path, store_fixture.persistable([{"report": report}]), catalog=catalog, exclusions=exclusions,
                today=date(2026, 1, 1))

    @staticmethod
    def catalog(records=LISTED):
        return facts.sitting_catalog(records, authoritative=True, fetched_at="2026-01-01T06:00:00Z")

    # Value: protects=a hand-edited date never ends the build or stores a day the record does not name; fails_when=a missing,
    #   impossible, padded or numeric date raises or is cut to a valid one; why_new=the loader does not check it; seam=exclusion_rows
    def test_an_unusable_exclusion_date_is_stored_as_none(self) -> None:
        for value in (None, "", "2014-02-30", "2014-03-13xyz", "2014-03-13\n", "0000-01-01", "٢٠١٤-٠٣-١٣", 20140313, ["2014-03-13"]):
            with self.subTest(date=value):
                self.assertIsNone(build.exclusion_rows([{**EXCLUSION, "date": value}])[0]["date"])
        self.assertIsNone(build.exclusion_rows([{key: value for key, value in EXCLUSION.items() if key != "date"}])[0]["date"])

    # Value: protects=the landing page and the archive open with the newest Sitzung; fails_when=21/9 stands before 21/10 on one
    #   day, or an undated one leads; seam=site_store.newest_first
    def test_sittings_stand_newest_first(self) -> None:
        rows = [sitting("21/9", "2026-06-11"), sitting("21/7", None), sitting("21/10", "2026-06-11"), sitting("21/11", "2026-06-12")]
        self.assertEqual([row.number for row in site_store.newest_first(rows)], ["21/11", "21/10", "21/9", "21/7"])

    # Value: protects=an item the Bundestag interrupted and resumed counts once, with all its Reden; fails_when=each part is ranked for
    #   itself, so the busiest item of 21/21 is missing and 21/4 names one twice, or items that only share a label are added up
    #   (Tagesordnungspunkt I in a budget week); why_new=the XML prints one block per part; seam=derive.busiest_items
    def test_a_resumed_item_counts_once_with_all_its_reden(self) -> None:
        def busiest(*items):
            return [(item.top_id, item.heading, item.speech_count) for item in derive.busiest_items(sitting("21/21", items=items).items, limit=3)]

        self.assertEqual(busiest(("TOP 7", "Rente", 6), ("TOP 8", "Wald", 13), ("TOP 7", None, 9)), [("TOP 7", "Rente", 15), ("TOP 8", "Wald", 13)])
        self.assertEqual(busiest(("TOP 2", "Regierungserklärung", 31), ("TOP 3", "Wahl", 6), ("TOP 2", "Regierungserklärung ", 97)),
                         [("TOP 2", "Regierungserklärung", 128), ("TOP 3", "Wahl", 6)])
        self.assertEqual(busiest(("TOP 2", "Debatte", 19), ("TOP 2", None, 14), ("TOP 3", "Wahl", 0), ("TOP 2", " ", 12)), [("TOP 2", "Debatte", 45), ("TOP 3", "Wahl", 0)])
        self.assertEqual(busiest(("TOP I", "Einzelplan 1", 5), ("TOP I", "Einzelplan 2", 7), ("TOP I", None, 1), ("TOP I", "Einzelplan 1", 4)),
                         [("TOP I", "Einzelplan 1", 9), ("TOP I", "Einzelplan 2", 8)])
        self.assertEqual(busiest(("TOP 2", "Regierungserklärung mit anschließender Aussprache", 20), ("TOP 3", "Wahl", 0),
                                 ("TOP 2", "Regierungserklärung (Fortsetzung der Aussprache)", 37)),
                         [("TOP 2", "Regierungserklärung mit anschließender Aussprache", 57), ("TOP 3", "Wahl", 0)])
        self.assertEqual(busiest((None, None, 2), (None, None, 3)), [(None, None, 3), (None, None, 2)])

    # Value: protects=the number of Tagesordnungspunkte counts an interrupted and resumed item once, and a continuation belongs to the
    #   item before it; fails_when=20/12 says nine or more Tagesordnungspunkte for its six, or the second continuation of Tagesordnungspunkt I
    #   goes to the Einzelplan of the first; seam=StoredSitting.item_count, derive.resumed_parts
    def test_a_resumed_item_is_one_tagesordnungspunkt(self) -> None:
        blocks = [("TOP 2", "Debatte", 19), ("TOP 2", None, 14), ("TOP 3", "Wahl", 0), ("TOP 2", None, 12)]
        self.assertEqual(sitting("20/12", items=blocks).item_count, 2)
        budget = [("TOP I", "Einzelplan 1"), ("TOP I", None), ("TOP I", "Einzelplan 2"), ("TOP I", None)]
        self.assertEqual(derive.resumed_parts(budget), [[0, 1], [2, 3]])

    # Value: protects=a row names the items with the most Reden, most first; fails_when=ties leave the sitting's order; seam=derive.busiest_items
    def test_the_busiest_items_keep_the_sitting_order_among_equals(self) -> None:
        items = sitting("21/1", items=[("a", None, 1), ("b", None, 3), ("c", None, 1), ("d", None, 3), ("e", None, 1)]).items
        self.assertEqual([item.top_id for item in derive.busiest_items(items)], ["b", "d", "a", "c"])

    # Value: protects=the store holds every sitting DIP lists, with or without a dossier, and says when the list was fetched;
    #   fails_when=only the sittings with a dossier are written, or the fetch time is lost; seam=rebuild_database_from_entries
    def test_a_rebuild_stores_the_catalogue(self) -> None:
        self.rebuild(catalog=self.catalog())
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        self.assertEqual([tuple(row) for row in conn.execute("SELECT id, document_number, date, title, pdf_url FROM sittings ORDER BY id")], [
            ("9001", "21/1", "2025-03-25", "Protokoll 21/1", "https://dserver.bundestag.de/btp/211.pdf"),
            ("9002", "21/2", "2025-05-14", "Protokoll 21/2", "https://dserver.bundestag.de/btp/212.pdf"),
            ("9003", "21/3", "2025-05-15", "Protokoll 21/3", "https://dserver.bundestag.de/btp/213.pdf")])
        stored = facts.stored_sitting_catalog(conn)
        self.assertEqual((stored.sittings, stored.authoritative, stored.fetched_at),
                         (self.catalog().sittings, True, "2026-01-01T06:00:00Z"))
        self.assertEqual(site_store.listed_sittings(conn), site_store.Listed(3, "21/3", "2025-05-15"))

    # Value: protects=a build without DIP's whole list claims none; fails_when=an empty table reads as "DIP lists nothing", which would
    #   call every period complete; seam=facts.stored_sitting_catalog
    def test_without_a_whole_catalogue_the_store_claims_none(self) -> None:
        for catalog in (None, facts.sitting_catalog(LISTED, authoritative=False)):
            with self.subTest(catalog=catalog):
                self.rebuild(catalog=catalog)
                conn = facts.open_readonly(self.path)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM sittings").fetchone()[0], 0)
                self.assertIsNone(facts.stored_sitting_catalog(conn))
                # The sittings with a dossier are then all this build knows of.
                self.assertEqual(site_store.listed_sittings(conn), site_store.Listed(1, "21/2", "2025-05-14"))
                conn.close()

    # Value: protects=an unusable catalogue entry still counts as one after the round trip through the store, so facts warns about it;
    #   fails_when=the table drops what it cannot place; seam=facts.stored_sitting_catalog
    def test_an_entry_that_names_no_sitting_stays_unusable(self) -> None:
        self.rebuild(catalog=self.catalog([*LISTED, record("77", "SDr 1981", "1981-01-01"), record("78", "21/9", "")]))
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        stored = facts.stored_sitting_catalog(conn)
        self.assertEqual((len(stored.sittings), stored.unusable), (3, 2))

    # Value: protects=the pages count Sitzungen and the export counts protocols, since DIP lists Sonderdrucke ("SDr 1998/01") that
    #   are no numbered Sitzung; fails_when=a Sonderdruck is counted as a Sitzung or as the newest one; seam=site_store.listed_sittings
    def test_a_sonderdruck_is_a_listed_protocol_but_no_sitting(self) -> None:
        self.rebuild(catalog=self.catalog([*LISTED, record("77", "SDr 2030/01", "2030-01-01")]))
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        self.assertEqual(site_store.listed_sittings(conn), site_store.Listed(3, "21/3", "2025-05-15"))
        self.assertEqual(site_store.listed_protocols(conn), 4)
        self.assertEqual(site_store.listed_numbers(conn), ["SDr 2030/01", "21/3", "21/2", "21/1"])

    # Added by /gstack-ship test coverage audit.
    # Value: protects=a Sitzung with a Dossier that DIP's list lacks is counted, once, and can be the newest; fails_when=the counts
    #   read the list alone, so a page says fewer Sitzungen than it shows; why_new=every other list here names the stored sitting;
    #   seam=none; no_claim=how often DIP's live list lacks one
    def test_a_dossier_missing_from_the_list_is_counted_too(self) -> None:
        self.rebuild(catalog=self.catalog([LISTED[2]]))
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        self.assertEqual(site_store.listed_sittings(conn), site_store.Listed(2, "21/2", "2025-05-14"))
        self.assertEqual(site_store.listed_protocols(conn), 2)
        self.assertEqual(site_store.listed_numbers(conn), ["21/2", "21/1"])

    # Added by /gstack-ship test coverage audit.
    # Value: protects=a list the store cannot hold stops the rebuild by name and the old store stays; fails_when=a record without
    #   an id is stored or skipped, or a list without its fetch time; why_new=no test reached either refusal; seam=none;
    #   no_claim=that DIP ever sends such a record
    def test_a_list_the_store_cannot_hold_stops_the_rebuild(self) -> None:
        self.rebuild()
        before = self.path.read_bytes()
        for catalog, reason in ((self.catalog([*LISTED, record(" ", "21/4", "2025-05-16")]), "without an id .*21/4"),
                                (facts.sitting_catalog(LISTED, authoritative=True), "no fetch time")):
            with self.subTest(reason=reason), self.assertRaisesRegex(build.DatabaseRebuildError, reason):
                self.rebuild(catalog=catalog)
            self.assertEqual(self.path.read_bytes(), before)

    # Value: protects=an online build outlives a protocol DIP repeats across two pages of its list; fails_when=the raw list meets the
    #   primary key and every fetched dossier is lost; why_new=dip.holds_all allows for repeats; seam=rebuild_database_from_entries
    def test_a_protocol_listed_twice_is_stored_once(self) -> None:
        self.rebuild(catalog=self.catalog([*LISTED, dict(LISTED[0])]))
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("SELECT COUNT(*), COUNT(DISTINCT id) FROM sittings").fetchone()[:], (3, 3))

    # Value: protects=the exclusion record reaches the store with a clean number, in sitting order, and a date that is no real day is
    #   NULL; fails_when=the pages and the release read the hand-edited file again; seam=rebuild_database_from_entries
    def test_a_rebuild_stores_the_exclusion_record(self) -> None:
        other = {**EXCLUSION, "document_number": "18/20", "date": "13.03.2014"}
        self.rebuild(exclusions=[EXCLUSION, other])
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        detail = EXCLUSION["reason_detail"]
        self.assertEqual(site_store.coverage_exclusions(conn), [
            {"document_number": "18/20", "date": None, "reason": "source_defect", "reason_detail": detail},
            {"document_number": "21/1", "date": "2025-03-25", "reason": "source_defect", "reason_detail": detail}])

    # Value: protects=a sitting listed twice in the hand-edited record stops the rebuild by name, and the old store stays;
    #   fails_when=it ends in a primary-key error, or two rows are counted as two sittings; seam=rebuild_database_from_entries
    def test_a_sitting_excluded_twice_stops_the_rebuild(self) -> None:
        self.rebuild()
        before = self.path.read_bytes()
        with self.assertRaisesRegex(build.DatabaseRebuildError, "coverage-exclusions.json lists sitting 21/1 twice"):
            self.rebuild(exclusions=[EXCLUSION, {**EXCLUSION, "document_number": "21/1"}])
        self.assertEqual(self.path.read_bytes(), before)

    # Value: protects=every command that reads the record names a sitting listed twice before it starts; fails_when=an offline render
    #   ends in a traceback, or an online build keeps one of the two rows without a word; seam=coverage_exclusions_readable
    def test_a_sitting_excluded_twice_is_named_before_the_build_starts(self) -> None:
        path = self.output / "data" / sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"exclusions": [EXCLUSION, {**EXCLUSION, "document_number": "21/1"}]}), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as printed:
            self.assertFalse(build.coverage_exclusions_readable(self.output))
        self.assertIn("lists sitting 21/1 twice", printed.getvalue())

    # Value: protects=a number typed with a space stays the same sitting all the way through an online build; fails_when=the plan
    #   looks for "21/1", finds " 21/1 " and stops after every dossier was fetched, or --include-document-number misses the entry;
    #   seam=planned_coverage_exclusions
    def test_an_excluded_number_with_spaces_is_the_same_sitting(self) -> None:
        path = self.output / "data" / sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"exclusions": [EXCLUSION]}), encoding="utf-8")
        recorded = build.load_coverage_exclusions(self.output)
        planned = build.planned_coverage_exclusions(recorded, [{"dokumentnummer": "21/1", "datum": "2025-03-25"}], [])
        self.assertEqual([entry["document_number"] for entry in planned], ["21/1"])
        self.assertEqual(build.planned_coverage_exclusions(recorded, [], [], included={"21/1"}), [])

    # Value: protects=a page never shows an exclusion the record no longer holds, or misses an edited one; fails_when=an offline render
    #   takes the store's older copy without a word; seam=exclusion_record_gap
    def test_an_edited_exclusion_record_needs_a_repersist(self) -> None:
        self.rebuild(exclusions=[EXCLUSION])
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        self.assertIsNone(build.exclusion_record_gap(conn, [EXCLUSION]))
        for record_now in ([], [{**EXCLUSION, "reason_detail": "Anderer Grund."}]):
            with self.subTest(record=record_now):
                self.assertRegex(build.exclusion_record_gap(conn, record_now), "21/1.*--offline --repersist")

    # Value: protects=the figures of a sitting on overview.html come from the store's rows; fails_when=a count reads the report or
    #   counts rows of another sitting; seam=site_store.sittings
    # Extended by /gstack-ship test coverage audit.
    # Value: protects=a Drucksache under two items counts once, and PDF and XML each lead to their own file; fails_when=DISTINCT is
    #   dropped or the two address columns are swapped; why_new=the count was only tested at 0, the addresses not at all; seam=none;
    #   no_claim=which Drucksachen the parser finds (hand-written report)
    def test_a_stored_sitting_carries_its_figures(self) -> None:
        def papers(*numbers: str) -> dict:
            return {"xml_drucksachen": [{"dokumentnummer": number} for number in numbers]}

        self.rebuild(items=[{**item("Tagesordnungspunkt 1", "Haushalt", 0, 1), **papers("21/100", "21/101")},
                            {**item("Zusatzpunkt 1", "", 1, 2), **papers("21/100")}, item("Tagesordnungspunkt 2", "Pflege", 2, 0)])
        conn = facts.open_readonly(self.path)
        self.addCleanup(conn.close)
        (sitting,) = site_store.sittings(conn)
        self.assertEqual((sitting.number, sitting.date, sitting.title, sitting.distributed),
                         ("21/2", "2025-05-14", "Protokoll der 2. Sitzung", "2025-05-15"))
        self.assertEqual((sitting.item_count, sitting.speech_count, sitting.document_count), (3, 3, 2))
        self.assertEqual((sitting.pdf_url, sitting.xml_url),
                         ("https://dserver.bundestag.de/btp/21/21002.pdf", "https://dserver.bundestag.de/btp/21/21002.xml"))
        self.assertEqual([(i.top_id, i.heading, i.speech_count) for i in sitting.items],
                         [("Tagesordnungspunkt 1", "Haushalt", 1), ("Zusatzpunkt 1", None, 2), ("Tagesordnungspunkt 2", "Pflege", 0)])
        self.assertFalse(sitting.cut)
        with contextlib.closing(sqlite3.connect(self.path)) as store, store:
            store.execute("UPDATE protocols SET xml_cut = 1")
        self.assertTrue(site_store.sittings(conn)[0].cut)

    # Value: protects=the export counts the catalogue and the dossiers itself and takes the exclusions from the store it copies;
    #   fails_when=a caller has to hand them over and can hand over others; seam=export_distribution_data
    def test_the_export_reads_catalogue_and_exclusions_from_the_store(self) -> None:
        self.rebuild(catalog=self.catalog(), exclusions=[EXCLUSION])
        with contextlib.redirect_stderr(io.StringIO()):
            manifest = data_export.export_distribution_data(self.path, self.output / "data" / "exports", recipes=(), commit="test")
        coverage = manifest["coverage"]
        self.assertEqual((coverage["catalog_count"], coverage["dossier_count"]), (3, 1))
        self.assertEqual([row["document_number"] for row in coverage["excluded"]], ["21/1"])
        rows = {table["name"]: table["rows"] for table in manifest["tables"]}
        self.assertEqual((rows["sittings"], rows["sitting_catalog_stand"], rows["coverage_exclusions"]), (3, 1, 1))

    # Value: protects=an export without DIP's list says so; fails_when=the sittings with a dossier stand in for the list and the Daten
    #   page reads "813 von 813"; why_new=the count fell back to protocols; seam=export_distribution_data
    def test_an_export_without_a_catalogue_does_not_claim_a_count(self) -> None:
        for catalog, count, table, page in (
            (None, None, "Katalog unbekannt", "Wie viele Protokolle DIP führt, ist für diesen Stand nicht bekannt"),
            (self.catalog(), 3, "Katalog 3", "1 von 3 Protokollen im Katalog"),
        ):
            with self.subTest(catalog=count):
                self.rebuild(catalog=catalog)
                with contextlib.redirect_stderr(io.StringIO()):
                    manifest = data_export.export_distribution_data(self.path, self.output / "data" / "exports", recipes=(), commit="test")
                self.assertEqual((manifest["coverage"]["catalog_count"], manifest["coverage"]["dossier_count"]), (count, 1))
                data_manifest.validate_manifest(manifest, source="test", recipes=())
                codebook = next((self.output / "data" / "exports").rglob("DATA.md")).read_text(encoding="utf-8")
                self.assertIn(table, codebook)
                self.assertEqual("führt die Tabelle `sittings`" in codebook, count is not None)
                self.assertIn(page, daten.render_daten_datenstand(manifest))

    # Value: protects=a store from before the tables is refused until it is built again; fails_when=initialize() adds them empty and
    #   the site says no sitting was left out; seam=require_current_schema
    def test_a_store_without_the_tables_is_refused(self) -> None:
        self.rebuild()
        conn = pulse_store.connect(self.path)
        self.addCleanup(conn.close)
        conn.execute("DROP TABLE sittings")
        with self.assertRaisesRegex(RuntimeError, "--offline --repersist"):
            pulse_store.require_current_schema(conn)


if __name__ == "__main__":
    unittest.main()
