"""How completely each Sitzung is acquired, in the build store (``protocol_acquisition``,
A4 slice 3): what a rebuild writes from the cached reports, and what the facts
engine, the Dossier and the publication manifest read back."""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _site_store_fixture as store_fixture
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as build
import facts
import persist_store as pulse_store
import protocol_cut
import site_store
from publication_state import AcquisitionState, Gap, GapReason
from render.pages import dossier as dossier_page

STAMP = "2026-07-01T10:00:00Z"
VOTES = {"acquisition_state": "complete", "acquired_at": STAMP, "attempted_at": STAMP, "records": 0}


def report(number: str, identifier: str, *, votes: dict | None = VOTES, profiles: str | None = "not_requested",
           header: dict | None = None, **summary) -> dict:
    """A cached report the build accepts, complete but for what a test changes."""
    states = {name: value for name, value in (
        ("votes", votes), ("profiles", {"acquisition_state": profiles} if profiles else None)) if value}
    return {
        "protocol": {"id": identifier, "dokumentnummer": number, "datum": "2026-06-30", "titel": f"Protokoll {number}",
                     "xml_header": header or {"sitzung_start": "09:00", "sitzung_end": "17:00"}},
        "agenda_items": [{"index": 1, "top_id": "Tagesordnungspunkt 1", "heading": "Haushalt", "xml_speakers": []}],
        "acquisition": states,
        "validation_summary": {"xml_speech_count": 0, "withheld_unit_count": 0, "protocol_cut": None,
                               "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "roll_call_scan_end": "date_passed", **summary},
    }


class AcquisitionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "site"
        self.path = store_fixture.store_path(self.output)

    def rebuild(self, *reports: dict) -> list[dict]:
        entries = store_fixture.persistable([{"report": one} for one in reports])
        with contextlib.redirect_stderr(io.StringIO()):
            build.rebuild_database_from_entries(self.path, entries, today=date(2026, 7, 2))
        return entries

    def read(self, function):
        conn = facts.open_readonly(self.path)
        try:
            return function(conn)
        finally:
            conn.close()

    # Value: protects=the facts of a store and of its cached reports judge a period alike; fails_when=a gap, its state or its page budget is lost or changed on the way through the table;
    #   why_new=the facts read the reports before, and a release has none; seam=rebuild_database_from_entries, facts.stored_completeness
    def test_the_store_judges_a_sitting_as_its_report_does(self) -> None:
        entries = self.rebuild(
            report("21/1", "1"),
            report("21/2", "2", votes={"acquisition_state": "partial", "failure_reasons": ["scan_budget_exhausted"], "attempted_at": STAMP},
                   roll_call_scan_pages=30),
            report("21/3", "3", votes={"acquisition_state": "not_requested"}),
            report("21/4", "4", votes=None),
            report("21/5", "5", unmatched_roll_call_vote_count=2),
            report("21/6", "6", header={"sitzung_start": "09:00"}),
        )
        stored = self.read(facts.stored_completeness)
        self.assertEqual(stored, facts.completeness_from_reports(entry["report"] for entry in entries))
        self.assertEqual(stored["21/1"], {"votes": None, "speeches": None, "times": None})
        self.assertEqual(stored["21/2"]["votes"], Gap(GapReason.SCAN_BUDGET_EXHAUSTED, AcquisitionState.PARTIAL, 30))
        self.assertEqual(stored["21/5"]["votes"], Gap(GapReason.VOTES_WITHOUT_ITEM, AcquisitionState.COMPLETE))

    # Value: protects=a refreshed sitting keeps no gap of its older report; fails_when=the rows of the older report stay, or a second rebuild fails on the key; why_new=new table; seam=persist_report
    def test_a_refreshed_report_replaces_the_rows(self) -> None:
        conn = pulse_store.connect(self.output.parent / "one.sqlite")
        self.addCleanup(conn.close)
        old, new = (store_fixture.persistable([{"report": one}])[0]["report"] for one in (
            report("21/1", "1", votes={"acquisition_state": "failed", "failure_reasons": ["source_unavailable"], "attempted_at": STAMP}),
            report("21/1", "1")))
        for one in (old, new):
            pulse_store.persist_report(conn, one)
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT component, state, gap, scan_pages, acquired_at, attempted_at FROM protocol_acquisition ORDER BY component")], [
                ("profiles", "not_requested", "not_requested", None, None, None),
                ("speeches", "complete", None, None, None, None),
                ("times", "complete", None, None, None, None),
                ("votes", "complete", None, None, STAMP, STAMP)])

    # Value: protects=a store from before the table is refused with the command that upgrades it; fails_when=initialize() adds the table empty and every sitting reads as never judged; why_new=schema 24; seam=require_current_schema
    def test_a_store_without_the_table_is_refused(self) -> None:
        self.rebuild(report("21/1", "1"))
        conn = pulse_store.connect(self.path)
        self.addCleanup(conn.close)
        pulse_store.require_current_schema(conn)
        conn.execute("DROP TABLE protocol_acquisition")
        with self.assertRaisesRegex(RuntimeError, "--offline --repersist"):
            pulse_store.require_current_schema(conn)


class DossierStateTests(unittest.TestCase):
    def page(self, **states) -> str:
        return dossier_page.page(report("21/1", "1"), acquisition=states)

    # Value: protects=a Dossier never says "keine Abstimmung" of votes nobody fetched; fails_when=the page reads the report, or an unknown state falls through to the copy of a complete one;
    #   why_new=an absent state read as complete; seam=dossier.page
    def test_the_vote_panel_says_how_the_fetch_ended(self) -> None:
        none = "Zu diesem TOP ist keine namentliche Abstimmung verzeichnet."
        for state, text in (
            ("complete", none),
            ("not_requested", "Abstimmungsdaten wurden für diese Veröffentlichung nicht abgerufen."),
            ("partial", "Abstimmungsdaten sind unvollständig."),
            ("failed", "Abstimmungsdaten konnten nicht abgerufen werden."),
            (None, "Abstimmungsdaten wurden für diese Veröffentlichung nicht abgerufen."),
        ):
            with self.subTest(state=state):
                page = self.page(votes=state, profiles="complete")
                self.assertIn(text, page)
                self.assertEqual(none in page, state == "complete")

    # Value: protects=the note on missing profile links follows the store; fails_when=the page reads the report's own state; why_new=the state moved to the table; seam=dossier.page
    def test_the_profile_note_follows_the_stored_state(self) -> None:
        self.assertIn("Profilverknüpfungen wurden nicht abgerufen", self.page(votes="complete", profiles="not_requested"))
        self.assertNotIn("Profilverknüpfungen", self.page(votes="complete", profiles="complete"))


class ManifestStateTests(unittest.TestCase):
    @staticmethod
    def rows(*states: tuple[str | None, str | None]) -> list[site_store.Acquired]:
        return [site_store.Acquired(state, gap, STAMP if state == "complete" else None, STAMP if state != "not_requested" else None)
                for state, gap in states]

    # Value: protects=the build's record of its votes says partial only where a fetch fell short; fails_when=votes no TOP claims, or one unread sitting, are summed up wrongly; why_new=the states came from the reports; seam=domain_acquisition
    def test_the_states_of_the_sittings_add_up(self) -> None:
        for rows, records, state, reasons in (
            ([("complete", None), ("complete", "votes_without_item")], 742, "complete", ()),
            ([("not_requested", "not_requested")] * 2, 0, "not_requested", ()),
            ([("complete", None), ("not_requested", "not_requested")], 3, "partial", ()),
            ([("complete", None), ("partial", "scan_budget_exhausted")], 3, "partial", ("scan_budget_exhausted",)),
            ([("failed", "source_unavailable")], 0, "failed", ("source_unavailable",)),
            ([("complete", None), (None, "not_recorded")], 3, "partial", ()),
            ([], 0, "not_requested", ()),
        ):
            with self.subTest(rows=rows):
                domain = build.domain_acquisition("votes", "bundestag-roll-call", self.rows(*rows), records)
                self.assertEqual((domain.acquisition_state.value, domain.failure_reasons, domain.records), (state, reasons, records))

    # Value: protects=the Daten page calls the votes "erfasst" once every sitting's scan is complete, and nothing of abgeordnetenwatch without a fetch; fails_when=votes are measured against agenda items, or a bundestag.de link counts as a profile;
    #   why_new=it said "teilweise erfasst" of both; seam=derive_feature_readiness
    def test_readiness_is_how_the_fetches_ended(self) -> None:
        complete = self.rows(("complete", None), ("complete", "votes_without_item"))
        none = self.rows(("not_requested", "not_requested"))
        for votes, expected in ((complete, "ready"), ([*complete, *self.rows(("partial", "source_unavailable"))], "partial"),
                                ([*complete, *none], "partial"), (none, "unavailable"), (self.rows(("failed", "source_unavailable")), "unavailable"),
                                ([], "unavailable")):
            with self.subTest(votes=votes):
                readiness = build.derive_feature_readiness({"votes": votes, "profiles": none}, [{"profile_url": "https://www.bundestag.de/x", "is_mdb": True}])
                self.assertEqual(readiness, {"votes": expected, "aw-profiles": "unavailable", "mp-roster": "ready"})


if __name__ == "__main__":
    unittest.main()
