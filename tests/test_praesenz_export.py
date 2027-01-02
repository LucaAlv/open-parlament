"""The recipe r17 (who cast a Stimme, per Sitzung) as an export writes it. Every
name is invented."""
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
import persist_store
import person_registry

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
        manifest = data_export.export_distribution_data(
            self.db_path, self.tmp / "exports", license_text="", commit="abc123",
            readiness={"votes": "ready", "aw-profiles": "unavailable", "mp-roster": "ready"})
        return next(found for found in manifest["recipes"] if found["id"] == recipe)["rows"]

    def sitting(self, number: str, day: str, *votes: dict[str, str]) -> None:
        """A Sitzung whose ``votes`` give each member's Stimme; members named F… are fraktionslos, U… of the party "Unbekannt", W… of the group "Andere", the others of the group "Probe"."""
        self.run_sql(
            ("INSERT INTO protocols(id, document_number, date, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (number, number, day, NOW, NOW)),
            *(("INSERT OR IGNORE INTO parties(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)", (f"x-{name}", name, NOW, NOW)) for name in ("Probe", "Andere", "fraktionslos", "Unbekannt")),
            ("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
             (persist_store.speech_kinds.VERSION, persist_store.reviewed_units.digest([]), persist_store.protocol_cut.CUT_RULE_VERSION)))
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            groups = dict(conn.execute("SELECT name, id FROM parties").fetchall())
            for index, stimmen in enumerate(votes):
                vote = f"{number}#{index}"
                conn.execute("INSERT INTO votes(id, protocol_id, date, top_link_step, created_at, updated_at) VALUES (?, ?, ?, 'none', ?, ?)", (vote, number, day, NOW, NOW))
                for name, stimme in stimmen.items():
                    party = groups[{"F": "fraktionslos", "U": "Unbekannt", "W": "Andere"}.get(name[0], "Probe")]
                    mp = persist_store.upsert_mp(conn, now=NOW, display_name=f"{name} Muster", party_id=party, identity_key=f"test:{name}", occurrence_id=f"{vote}:{name}")
                    conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, vote) VALUES (?, ?, ?, ?)", (vote, mp, party, stimme))

    # Value: protects=a member who cast one Stimme of a Sitzung counts once, and the average weighs members within one
    #   Wahlperiode; fails_when=votes or shares are averaged instead of members, the line crosses an election, or members
    #   outside a Fraktion or Gruppe get a row; why_new=recipe r17; seam=export
    def test_r17_counts_members_with_a_stimme_per_sitting(self) -> None:
        self.sitting("20/200", "2031-01-10", {"A": "yes", "B": "yes"})
        self.sitting("22/1", "2031-03-01", {"A": "yes", "B": "absent", "C": "absent", "D": "no", "F": "yes", "U": "yes", "W": "yes"}, {"A": "absent", "B": "abstain", "C": "absent", "D": "no", "F": "yes"})
        self.sitting("22/3", "2031-03-02", {"A": "absent", "D": "no"})
        found = self.recipe("r17-beteiligung-sitzungen")
        rows = [tuple(row.values()) for row in found if row["fraktion"] == "Probe"]
        self.assertEqual(rows, [
            (22, "22/3", "2031-03-02", "Probe", 1, 2, 1, 50.0, 66.7),
            (22, "22/1", "2031-03-01", "Probe", 2, 4, 3, 75.0, 75.0),
            (20, "20/200", "2031-01-10", "Probe", 1, 2, 2, 100.0, 100.0)])
        self.assertEqual([row["fraktion"] for row in found if row["sitzung"] == "22/1"], ["Andere", "Probe"])

    # Value: protects=a person two source records stand for counts once; fails_when=r17 counts mps rows; why_new=the landing
    #   review found 14 rows that change on the baseline; seam=export
    def test_r17_counts_a_person_with_two_records_once(self) -> None:
        self.sitting("22/1", "2031-03-01", {"A": "yes", "B": "absent"}, {"Zwei": "absent", "B": "absent"})
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            person_registry.merge(conn, [conn.execute("SELECT person_id FROM mps WHERE identity_key = ?", (f"test:{name}",)).fetchone()[0] for name in ("A", "Zwei")])
        self.assertEqual([tuple(row.values())[5:8] for row in self.recipe("r17-beteiligung-sitzungen") if row["fraktion"] == "Probe"], [(2, 1, 50.0)])

    # Value: protects=the average holds this Sitzung and the nine before it, by number; fails_when=the window is shorter, or
    #   22/10 sorts before 22/9 in it or in the result; why_new=all survived the landing review's mutations; seam=export
    def test_r17_averages_ten_sittings_in_order(self) -> None:
        for number in range(1, 12):
            self.sitting(f"22/{number}", "2031-03-01", {"A": "yes" if number in (1, 2) else "absent"})
        rows = {row["sitzung"]: row["schnitt_10_sitzungen_prozent"] for row in self.recipe("r17-beteiligung-sitzungen") if row["fraktion"] == "Probe"}
        self.assertEqual(list(rows), [f"22/{number}" for number in range(11, 0, -1)])
        self.assertEqual([rows[f"22/{number}"] for number in (2, 3, 9, 10, 11)], [100.0, 66.7, 22.2, 20.0, 10.0])

    # Value: protects=only Ja, Nein and Enthaltung count as a Stimme, as the column says; fails_when=a value the parser does
    #   not know raises the share; why_new=the landing review of r17 found it, no stored value reaches it; seam=export
    def test_r17_counts_no_stimme_it_does_not_know(self) -> None:
        self.sitting("22/1", "2031-03-01", {"A": "yes", "B": "unknown", "C": "no", "D": "abstain"})
        self.assertEqual([tuple(row.values())[5:8] for row in self.recipe("r17-beteiligung-sitzungen") if row["fraktion"] == "Probe"], [(4, 3, 75.0)])


if __name__ == "__main__":
    unittest.main()
