"""The recipes r17 (who cast a Stimme, per Sitzung) and r18 (sums on the
excused, per year) as an export writes them. Every name is invented."""
from __future__ import annotations

import contextlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _daten_fixture
import build_revision
import data_export
import member_rows
import persist_store

NOW = "2026-01-01T00:00:00Z"


class PraesenzExport(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = self.tmp / "s.sqlite"
        _daten_fixture.seed_store(self.db_path)
        patcher = mock.patch.object(build_revision, "authored_inputs_problem", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_sql(self, *statements: tuple[str, tuple]) -> None:
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            for sql, values in statements:
                conn.execute(sql, values)

    def recipe(self, recipe: str) -> list[dict]:
        with contextlib.closing(persist_store.connect(self.db_path)) as conn:
            _mps, lookup = member_rows.collect_abgeordnete(conn)
        manifest = data_export.export_distribution_data(
            self.db_path, self.tmp / "exports", mp_lookup=lookup, license_text="", commit="abc123",
            readiness={"votes": "ready", "aw-profiles": "unavailable", "mp-roster": "ready"})
        return next(found for found in manifest["recipes"] if found["id"] == recipe)["rows"]

    def sitting(self, number: str, day: str, *votes: dict[str, str]) -> None:
        """A Sitzung whose ``votes`` give each member's Stimme; members named F… are fraktionslos, the others of the group "Probe"."""
        self.run_sql(
            ("INSERT INTO protocols(id, document_number, date, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (number, number, day, NOW, NOW)),
            *(("INSERT OR IGNORE INTO parties(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)", (f"x-{name}", name, NOW, NOW)) for name in ("Probe", "fraktionslos")),
            ("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
             (persist_store.speech_kinds.VERSION, persist_store.reviewed_units.digest([]), persist_store.protocol_cut.CUT_RULE_VERSION)))
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            groups = dict(conn.execute("SELECT name, id FROM parties").fetchall())
            for index, stimmen in enumerate(votes):
                vote = f"{number}#{index}"
                conn.execute("INSERT INTO votes(id, protocol_id, date, top_link_step, created_at, updated_at) VALUES (?, ?, ?, 'none', ?, ?)", (vote, number, day, NOW, NOW))
                for name, stimme in stimmen.items():
                    party = groups["fraktionslos" if name.startswith("F") else "Probe"]
                    mp = persist_store.upsert_mp(conn, now=NOW, display_name=f"{name} Muster", party_id=party, identity_key=f"test:{name}", occurrence_id=f"{vote}:{name}")
                    conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, vote) VALUES (?, ?, ?, ?)", (vote, mp, party, stimme))

    # Value: protects=a member who cast one Stimme of a Sitzung counts once, and the average runs over the Sitzungen of one
    #   Wahlperiode; fails_when=votes are averaged instead of members, or the line crosses an election; why_new=recipe r17; seam=export
    def test_r17_counts_members_with_a_stimme_per_sitting(self) -> None:
        self.sitting("20/200", "2031-01-10", {"A": "absent", "B": "yes"})
        self.sitting("22/1", "2031-03-01", {"A": "yes", "B": "absent", "C": "absent", "D": "no", "F": "yes"}, {"A": "absent", "B": "abstain", "C": "absent", "D": "no", "F": "yes"})
        self.sitting("22/3", "2031-03-02", {"A": "absent", "B": "absent", "C": "absent", "D": "no"})
        rows = [tuple(row.values()) for row in self.recipe("r17-beteiligung-sitzungen") if row["fraktion"] == "Probe"]
        self.assertEqual(rows, [
            (22, "22/3", "2031-03-02", "Probe", 1, 4, 1, 25.0, 50.0),
            (22, "22/1", "2031-03-01", "Probe", 2, 4, 3, 75.0, 75.0),
            (20, "20/200", "2031-01-10", "Probe", 1, 2, 1, 50.0, 50.0)])

    # Value: protects=withheld sums read as withheld, not as nobody excused; fails_when=NULL becomes 0; why_new=recipe r18; seam=export
    def test_r18_reads_the_sums_and_leaves_withheld_ones_empty(self) -> None:
        insert = "INSERT INTO excused_years VALUES (?, ?, (SELECT id FROM parties WHERE name = 'SPD'), ?, ?, ?, ?, ?, ?)"
        self.run_sql(("DELETE FROM excused_years", ()), (insert, (20, 2024, 47, 1, 80, 5, 10, 5)), (insert, (20, 2021, 4, 0, None, None, None, None)))
        self.assertEqual([tuple(row.values()) for row in self.recipe("r18-entschuldigt-jahre")], [
            (20, "2024", "SPD", 47, 1, 100, 80, 5, 10, 5, 66.7),
            (20, "2021", "SPD", 4, 0, None, None, None, None, None, None)])


if __name__ == "__main__":
    unittest.main()
