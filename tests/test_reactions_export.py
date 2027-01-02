"""The recipe r21 (notes of Beifall, Lachen and Zurufe per Fraktion or Gruppe) and the
two tables behind it, as an export writes them. Every figure is invented."""
from __future__ import annotations

import contextlib
import csv
import gzip
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _daten_fixture
import build_revision
import data_export
import persist_store
import zwischenrufe

NOW = "2026-01-01T00:00:00Z"


class ReactionsExport(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = self.tmp / "s.sqlite"
        _daten_fixture.seed_store(self.db_path)
        patcher = mock.patch.object(build_revision, "authored_inputs_problem", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def export(self) -> dict:
        return data_export.export_distribution_data(
            self.db_path, self.tmp / "exports", license_text="", commit="abc123",
            readiness={"votes": "ready", "aw-profiles": "unavailable", "mp-roster": "ready"})

    def seats(self, name: str, seats: int, start: str, end: str | None = None) -> None:
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            conn.execute("INSERT OR IGNORE INTO parties(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)", (f"x-{name}", name, NOW, NOW))
            [party] = conn.execute("SELECT id FROM parties WHERE name = ?", (name,)).fetchone()
            conn.execute("INSERT INTO party_seats(party_id, wahlperiode, valid_from, valid_until, seats) VALUES (?, 22, ?, ?, ?)", (party, start, end, seats))

    def sitting(self, number: str, day: str, sides: list[tuple[str, str, int]], kinds: dict[str, int]) -> None:
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            conn.execute("INSERT INTO protocols(id, document_number, date, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (number, number, day, NOW, NOW))
            conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                         (persist_store.speech_kinds.VERSION, persist_store.reviewed_units.digest([]), persist_store.protocol_cut.CUT_RULE_VERSION))
            persist_store.persist_reactions(conn, {"xml_reactions": {"sides": sides, "kinds": list(kinds.items())}}, number)

    # Value: protects=a group counts only the sittings it had seats in, its Zurufe are measured by the seats of each day, and the row of
    #   everyone else has no seats to measure by and is left out; fails_when=a quiet sitting is dropped from the average, seats are
    #   taken from one day, or notes are added up over groups; why_new=recipe r21; seam=export
    def test_r21_counts_notes_per_group_and_measures_zurufe_by_seats(self) -> None:
        self.seats("SPD", 100, "2031-03-01", "2031-03-02")
        self.seats("SPD", 50, "2031-03-02")
        self.seats("AfD", 200, "2031-03-02")
        self.seats("fraktionslos", 1, "2031-03-01")
        self.sitting("22/1", "2031-03-01", [("SPD", "beifall", 7), ("SPD", "zuruf_mit_worten", 4), ("SPD", "zuruf_ohne_worte", 1), ("SPD", "zuruf_an_andere", 1),
                                            (zwischenrufe.OUTSIDE, "beifall", 9)], {"beifall": 16, "zuruf_mit_worten": 6})
        self.sitting("22/2", "2031-03-02", [("AfD", "lachen", 3), ("AfD", "zuruf_mit_worten", 10)], {"lachen": 3, "zuruf_mit_worten": 10})
        [recipe] = [found for found in self.export()["recipes"] if found["id"] == "r21-reaktionen"]
        self.assertEqual([tuple(row.values()) for row in recipe["rows"] if row["wahlperiode"] == 22], [
            (22, "AfD", 1, 0, 0, 3, 0, 10, 10.0, 5.0),
            (22, "SPD", 2, 7, 0, 0, 0, 6, 3.0, 4.0)])

    # Value: protects=the release holds both tables and nothing that names a caller, a Rede or who had the floor; fails_when=a column is
    #   added to either; why_new=the privacy choice of 2026-12-28; seam=export
    def test_the_files_hold_counts_alone(self) -> None:
        self.sitting("22/1", "2031-03-01", [("SPD", "beifall", 7)], {"beifall": 7, "unlesbar": 1})
        folder = self.tmp / "exports" / self.export()["generation"]
        found = {}
        for table in ("reactions", "reaction_notes"):
            with gzip.open(folder / f"{table}-local.csv.gz", "rt", encoding="utf-8", newline="") as handle:
                found[table] = [row for row in csv.reader(handle) if row[0] in ("protocol_id", "22/1")]
        self.assertEqual(found, {"reactions": [["protocol_id", "side", "kind", "notes"], ["22/1", "SPD", "beifall", "7"]],
                                 "reaction_notes": [["protocol_id", "kind", "notes"], ["22/1", "beifall", "7"], ["22/1", "unlesbar", "1"]]})


if __name__ == "__main__":
    unittest.main()
