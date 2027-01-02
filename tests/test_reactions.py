"""The counts of Beifall, Lachen and Zurufe on their way from the Protokoll into the store:
``zwischenrufe.count_report`` counts, the cached report carries them, ``reactions`` and
``reaction_notes`` hold them. What a note counts as is tested in ``test_zwischenrufe``."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import _support
import build_site
import persist_store
import protocol_text
import validate_dip_protocol as dip
import zwischenrufe

OUTSIDE = zwischenrufe.OUTSIDE


def rede(rid: str, fraktion: str, *parts: str) -> str:
    return (f'<rede id="{rid}"><p klasse="redner"><redner id="11000001"><name><vorname>Max</vorname><nachname>Muster</nachname>'
            f'<fraktion>{fraktion}</fraktion></name></redner>Max Muster ({fraktion}):</p><p klasse="J_1">Guten Tag.</p>{"".join(parts)}</rede>')


def note(text: str) -> str:
    return f"<kommentar>({text})</kommentar>"


def sitting(*reden: str) -> str:
    return ('<dbtplenarprotokoll wahlperiode="21" sitzung-nr="7" sitzung-datum="12.06.2025"><sitzungsverlauf>'
            f'<tagesordnungspunkt top-id="Tagesordnungspunkt 1"><p klasse="T_fett">Ein Gesetz</p>{"".join(reden)}</tagesordnungspunkt>'
            "</sitzungsverlauf></dbtplenarprotokoll>")


PRINTED = sitting(rede("ID210700100", "SPD", note("Beifall bei der SPD und der CDU/CSU – Zuruf"), note("Erika Geheim [AfD]: Vertraulich!")),
                  rede("ID210700200", "AfD", note("Beifall bei der SPD"), note("Glocke")))
SIDES = [["AfD", "zuruf_mit_worten", 1], ["CDU/CSU", "beifall", 1], ["SPD", "beifall", 2], [OUTSIDE, "zuruf_ohne_worte", 1]]
KINDS = [["beifall", 2], ["keine_reaktion", 1], ["zuruf_mit_worten", 1], ["zuruf_ohne_worte", 1]]


def cached(xml: str, **fields: Any) -> dict[str, Any]:
    """A report as cached, with the items the parser reads from ``xml``."""
    items = [{"index": top["index"], **dip.xml_top_fields(top), "api": dip.no_api_fields(), "votes": []} for top in dip.parse_protocol_xml(xml)["agenda_items"]]
    return {**report(**fields), "agenda_items": items}


class ReportTests(unittest.TestCase):
    # Value: protects=a report gets counts alone, with the version of the reader; fails_when=a name, a wording or who had the floor
    #   is in them; why_new=first caller of the reader; seam=count_report
    def test_a_report_holds_the_counts(self) -> None:
        sitting_report: dict[str, Any] = {}
        zwischenrufe.count_report(sitting_report, protocol_text.read_protocol(PRINTED), "21/7")
        self.assertEqual(sitting_report, {"xml_reactions": {"version": zwischenrufe.VERSION, "sides": SIDES, "kinds": KINDS}})

    # Value: protects=a file whose root prints no number is counted as the sitting it was fetched for; fails_when=it is refused, though
    #   the parser takes it; why_new=the reader needs the number for its rules per sitting; seam=count_report
    def test_a_file_without_a_number_counts_as_the_sitting_it_was_fetched_for(self) -> None:
        sitting_report: dict[str, Any] = {}
        zwischenrufe.count_report(sitting_report, protocol_text.read_protocol(PRINTED.replace(' sitzung-nr="7"', "")), "21/7")
        self.assertEqual(sitting_report["xml_reactions"]["sides"], SIDES)

    # Value: protects=the notes of a withheld Rede are set apart by the units the report withholds; fails_when=they are not asked for;
    #   why_new=withheld units exist only after the parse; seam=count_report
    def test_the_notes_of_a_withheld_unit_are_set_apart(self) -> None:
        entry = {"sitting": "21/7", "rede_id": "ID210700100", "kind": "withhold", "redner_id": "11000001", "reason": "speaker_contradicts_dip"}
        with mock.patch.object(dip.reviewed_units, "for_sitting", return_value=[entry]):
            withheld = cached(PRINTED)
        zwischenrufe.count_report(withheld, protocol_text.read_protocol(PRINTED), "21/7")
        counts = withheld["xml_reactions"]
        self.assertEqual(counts["sides"], [["SPD", "beifall", 1]])
        self.assertEqual(counts["kinds"], [["beifall", 1], ["keine_reaktion", 1], ["zurueckgehalten", 3]])


def report(**counts: Any) -> dict[str, Any]:
    return _support.stamp_reviewed({
        "protocol": {"id": "77", "dokumentnummer": "21/7", "datum": "2025-06-12", "titel": "Protokoll"},
        "agenda_items": [], "xml_reactions": {"version": zwischenrufe.VERSION, "sides": SIDES, "kinds": KINDS, **counts}})


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.conn = persist_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(self.conn.close)

    def rows(self, sql: str) -> list[list[Any]]:
        return [list(row) for row in self.conn.execute(sql)]

    # Value: protects=both tables hold what the report holds and nothing of an older run; fails_when=a kind that is gone stays;
    #   why_new=two tables; seam=persist_report
    def test_the_counts_of_a_sitting_are_replaced_as_a_whole(self) -> None:
        persist_store.persist_report(self.conn, report())
        self.assertEqual(self.rows("SELECT side, kind, notes FROM reactions WHERE protocol_id = '77' ORDER BY side, kind"), SIDES)
        self.assertEqual(self.rows("SELECT kind, notes FROM reaction_notes WHERE protocol_id = '77' ORDER BY kind"), KINDS)
        persist_store.persist_report(self.conn, report(sides=[["SPD", "beifall", 1]], kinds=[["beifall", 1]]))
        self.assertEqual(self.rows("SELECT side, kind, notes FROM reactions"), [["SPD", "beifall", 1]])
        self.assertEqual(self.rows("SELECT kind, notes FROM reaction_notes"), [["beifall", 1]])

    # Value: protects=a side outside the eight Zusammenschlüsse and the one row for everyone else cannot be stored; fails_when=a
    #   fraktionslose Abgeordnete or a minister gets a row; why_new=one person can be the only one of a side; seam=the table's CHECK
    def test_no_other_side_or_kind_can_be_stored(self) -> None:
        for counts in ({"sides": [["fraktionslos", "beifall", 1]]}, {"sides": [["SPD", "unlesbar", 1]]}, {"sides": [["SPD", "beifall", 0]]},
                       {"kinds": [["Zuruf: Ja!", 1]]}):
            with self.subTest(counts), self.assertRaises(persist_store.sqlite3.IntegrityError):
                persist_store.persist_report(self.conn, report(**counts))

    # Value: protects=a store without the tables is refused; fails_when=initialize adds them empty and every sitting reads as one
    #   without a note; why_new=schema 30; seam=require_current_schema
    def test_an_older_store_is_refused(self) -> None:
        for table in ("reactions", "reaction_notes"):
            with self.subTest(table), tempfile.TemporaryDirectory() as tmp:
                conn = persist_store.connect(Path(tmp) / "store.sqlite")
                persist_store.initialize(conn)
                persist_store.require_current_schema(conn)
                conn.execute(f"DROP TABLE {table}")
                with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
                    persist_store.require_current_schema(conn)
                conn.close()


class CachedReportTests(unittest.TestCase):
    # Value: protects=a report cached before the count, or under an older reader, is read again from its XML; fails_when=it reaches
    #   the store as a sitting without notes; why_new=a new cause; seam=stale_causes
    def test_a_report_without_current_counts_is_stale(self) -> None:
        self.assertNotIn("reactions", build_site.stale_causes(report()))
        for counts in (None, {"version": zwischenrufe.VERSION - 1, "sides": [], "kinds": []}):
            old = {**report(), "xml_reactions": counts}
            self.assertIn("reactions", build_site.stale_causes(old))
            self.assertIn("counts of Beifall, Lachen and Zurufe", " ".join(build_site.stale_clauses([{"report": old}])))

    # Value: protects=an offline rebuild puts the counts of the cached XML into the report, read before the parser marks the tree;
    #   fails_when=the old ones stay, or the parser's own marks change them; why_new=only a fetch wrote them otherwise; seam=reparse_cached_xml
    def test_a_replay_takes_the_counts_of_the_xml(self) -> None:
        old = cached(PRINTED, sides=[], kinds=[])
        with tempfile.TemporaryDirectory() as tmp:
            path = build_site.xml_cache_path(Path(tmp), "21/7")
            path.parent.mkdir(parents=True)
            path.write_text(PRINTED, encoding="utf-8")
            self.assertEqual(build_site.reparse_cached_xml(Path(tmp), [{"report": old}]), 1)
        self.assertEqual(old["xml_reactions"], {"version": zwischenrufe.VERSION, "sides": SIDES, "kinds": KINDS})


if __name__ == "__main__":
    unittest.main()
