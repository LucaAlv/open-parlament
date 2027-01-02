"""How completely each Sitzung is acquired, in the build store (``protocol_acquisition``,
A4 slice 3): what a rebuild writes from the cached reports, and what the facts
engine, the Dossier and the publication manifest read back."""
from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import _site_store_fixture as store_fixture
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as build
import facts
import persist_store as pulse_store
import publication_state as publication
import protocol_cut
import render_dossier
import reviewed_vote_links
import site_store
from features import EnrichmentSelection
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

    # Value: protects=the download says how the profile lookups and the reading of the XML ended; fails_when=a lookup that fell short, or that nobody recorded, has no gap, or an XML nobody read counts as fetched;
    #   why_new=stored_completeness leaves profiles and these states out; seam=acquisition_rows
    def test_profiles_and_an_unread_xml_name_their_gap(self) -> None:
        for state, gap in (("complete", None), ("partial", "partial_fetch"), ("failed", "partial_fetch"),
                           ("not_requested", "not_requested"), (None, "not_recorded")):
            with self.subTest(profiles=state):
                rows = {row[0]: row[1:3] for row in pulse_store.acquisition_rows(report("21/1", "1", profiles=state))}
                self.assertEqual(rows["profiles"], (state, gap))
        rows = {row[0]: row[1:3] for row in pulse_store.acquisition_rows(report("21/1", "1", xml_speech_count=None))}
        self.assertEqual((rows["speeches"], rows["times"]), (("failed", "not_parsed"),) * 2)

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

    # Value: protects=the facts CLI names the upgrade of an older store in one line; fails_when=it reads protocol_acquisition before the schema is checked, or lets the refusal out as a traceback; why_new=replay reads the table first; seam=facts.main
    def test_the_facts_cli_names_the_upgrade_of_an_older_store(self) -> None:
        self.rebuild(report("21/1", "1"))
        with contextlib.closing(pulse_store.connect(self.path)) as conn:
            conn.execute("DROP TABLE protocol_acquisition")
            conn.commit()
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(facts.main(["--replay", "1", "--store", str(self.path)]), 1)
        self.assertIn("--offline --repersist", stderr.getvalue())

    # Value: protects=an offline render never says of a newer report what the store holds of the older one; fails_when=only the sitting and its date are compared; why_new=an update whose rebuild fails leaves the new report beside the old store; seam=acquisition_gap
    def test_a_report_the_store_was_not_built_from_is_named(self) -> None:
        entries = self.rebuild(report("21/1", "1"), report("21/2", " 2 "))
        self.assertIsNone(self.read(lambda conn: build.acquisition_gap(conn, entries)))
        entries[1]["report"]["acquisition"]["votes"] = {"acquisition_state": "partial", "failure_reasons": ["scan_budget_exhausted"], "attempted_at": STAMP}
        gap = self.read(lambda conn: build.acquisition_gap(conn, entries))
        self.assertIn("(21/2)", gap)
        self.assertIn("Fix: run --offline --repersist", gap)


class FetchReportTests(unittest.TestCase):
    # Value: protects=a fetched report the page or the rebuild would refuse leaves the cached one in place; fails_when=fetch_report writes before these checks, so every later rebuild stops at the file; why_new=the page was rendered before the report was written, and is now written after the rebuild; seam=fetch_report
    def test_a_report_the_rebuild_would_refuse_does_not_replace_the_cached_one(self) -> None:
        gone = report("19/154", "1")  # its reviewed entry judges vote 666, which this scan no longer lists
        singular = report("21/1", "1")
        singular["agenda_items"][0]["vote"] = {"id": "1"}
        twice = report("21/1", "1")
        twice["agenda_items"][0]["xml_contributions"] = [{"sequence": 1, "rede_id": "ID1"}, {"sequence": 2, "rede_id": "ID1"}]
        for case, fetched, error in (("reviewed vote", gone, reviewed_vote_links.ReviewedVoteLinksError), ("vote shape", singular, ValueError), ("two cards", twice, ValueError)):
            with self.subTest(case), tempfile.TemporaryDirectory() as tmp:
                number = fetched["protocol"]["dokumentnummer"]
                cached = build.report_paths(Path(tmp), number)[0]
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text("cached", encoding="utf-8")
                shipped = reviewed_vote_links.load(reviewed_vote_links.PATH)  # the tests run without entries (_support)
                with (mock.patch.object(reviewed_vote_links, "in_force", return_value=shipped),
                      mock.patch.object(build.dip, "build_report", return_value=fetched), self.assertRaises(error)):
                    build.fetch_report(
                        protocol=fetched["protocol"], output_dir=Path(tmp), api_key="k", sleep=0, person_limit=0, vote_scan_pages=3,
                        roll_call_list_id=None, summary_mode="off", summary_provider="auto", anthropic_api_key=None, gemini_api_key=None,
                        summary_model=None, existing_report=None)
                self.assertEqual(cached.read_text(encoding="utf-8"), "cached")


class DossierStateTests(unittest.TestCase):
    def page(self, **states) -> str:
        return dossier_page.page(dataclasses.replace(store_fixture.stored_dossier(report("21/1", "1")), acquisition=states))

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

    # Value: protects=a Dossier says "keine Abstimmung" only of a scan proven to have ended; fails_when=the page takes "complete" without the gap no_scan_end or no_acquired_at beside it; why_new=the facts count such a sitting as unknown; seam=write_report_files
    def test_a_scan_without_evidence_does_not_say_there_was_no_vote(self) -> None:
        for gap in ("no_scan_end", "no_acquired_at"):
            with self.subTest(gap), tempfile.TemporaryDirectory() as tmp:
                for directory in ("data", "protocols"):
                    (Path(tmp) / directory).mkdir()
                with contextlib.closing(pulse_store.connect(Path(tmp) / "store.sqlite")) as conn:
                    pulse_store.persist_report(conn, report("21/1", "1"))
                    conn.execute("UPDATE protocol_acquisition SET state = 'complete', gap = ? WHERE component = 'votes'", (gap,))
                    conn.commit()
                    [stored] = build.StoredDossiers(Path(tmp) / "store.sqlite").values()
                page = build.write_report_files(report("21/1", "1"), Path(tmp), stored=stored)["page_path"].read_text(encoding="utf-8")
                self.assertIn("Abstimmungsdaten sind unvollständig.", page)
                self.assertNotIn("keine namentliche Abstimmung verzeichnet", page)

    # Value: protects=the note on missing profile links follows the store; fails_when=the page reads the report's own state; why_new=the state moved to the table; seam=dossier.page
    def test_the_profile_note_follows_the_stored_state(self) -> None:
        self.assertIn("Profilverknüpfungen wurden nicht abgerufen", self.page(votes="complete", profiles="not_requested"))
        self.assertNotIn("Profilverknüpfungen", self.page(votes="complete", profiles="complete"))

    # Value: protects=the Dossier of a single report says what that report records; fails_when=render_dossier.py passes no states, so every vote reads as never fetched; why_new=the page took them from the report itself; seam=render_dossier.main
    def test_the_standalone_renderer_reads_the_states_of_its_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "report.json", Path(tmp) / "report.html"
            source.write_text(json.dumps(report("21/1", "1")), encoding="utf-8")
            with mock.patch("sys.argv", ["render_dossier.py", str(source), str(target)]), contextlib.redirect_stdout(io.StringIO()):
                render_dossier.main()
            self.assertIn("Zu diesem TOP ist keine namentliche Abstimmung verzeichnet.", target.read_text(encoding="utf-8"))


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
            ([("complete", None), (None, "not_recorded")], 0, "partial", ()),
            ([("complete", None), ("not_requested", "not_requested")], 0, "partial", ()),
            ([(None, "not_recorded")], 0, "not_requested", ()),
            ([("not_requested", "not_requested")], 5, "partial", ()),
            ([], 0, "not_requested", ()),
            ([("complete", None), ("complete", "no_scan_end")], 3, "partial", ()),
            ([("complete", "no_scan_end")], 0, "partial", ()),
        ):
            with self.subTest(rows=rows):
                domain = build.domain_acquisition("votes", "bundestag-roll-call", self.rows(*rows), records)
                self.assertEqual((domain.acquisition_state.value, domain.failure_reasons, domain.records), (state, reasons, records))

    # Value: protects=votes and profiles are described from the store alone, so a cached report changes nothing in the manifest or on the Quellen page; fails_when=a count or state is read from the reports again; why_new=A4 slice 10; seam=build_publication_manifest
    def test_the_manifest_takes_votes_and_profiles_from_the_store(self) -> None:
        plain, other = ([report("21/1", "1"), report("21/2", "2")] for _ in range(2))
        other[0]["acquisition"]["votes"] = {**VOTES, "records": 3, "reused": 3}
        other[1]["acquisition"]["profiles"] = {"acquisition_state": "partial", "attempted_at": STAMP, "records": 1, "rejected": 2}

        def domains(reports: list[dict]) -> tuple[dict, dict]:
            manifest = build.build_publication_manifest(
                listed=("21/2", "21/1"), dossiers=("21/2", "21/1"), entries=[{"report": one} for one in reports],
                abg_mps=[], bill_count=0, acquired={"votes": self.rows(("complete", None), ("partial", "partial_fetch"))}, vote_count=4,
                enrichments=EnrichmentSelection(frozenset()), summary_mode="off", acquisition_attempted=False, development_output=False,
            )
            self.assertEqual(publication.validate_manifest(manifest), manifest)
            return manifest["domains"]["votes"], manifest["domains"]["profiles"]

        self.assertEqual(domains(other), domains(plain))
        self.assertEqual((domains(other)[0]["records"], domains(other)[0]["presentation_state"]), (4, "partial"))
        # The store counts neither, so the manifest says "unknown", not zero.
        for domain in domains(other):
            self.assertEqual((domain["reused"], domain["rejected"]), (None, None))

    def readiness(self, *, person: str = "is_mdb = 1", **components: list[site_store.Acquired]) -> dict[str, str]:
        """``site_store.readiness`` of a store with one person and these fetches, a sitting each."""
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        self.addCleanup(conn.close)
        pulse_store.initialize(conn)
        now = pulse_store.utc_now()
        conn.execute("INSERT INTO persons(id, ordinal) VALUES ('p', 1)")
        conn.execute("INSERT INTO mps(id, person_id, identity_key, display_name, created_at, updated_at) VALUES ('p', 'p', 'name:p', 'P', ?, ?)", (now, now))
        conn.execute(f"UPDATE mps SET {person}")
        for component, rows in components.items():
            for index, row in enumerate(rows):
                conn.execute("INSERT OR IGNORE INTO protocols(id, document_number, xml_header_json, created_at, updated_at) VALUES (?, ?, '{}', ?, ?)",
                             (str(index), f"21/{index}", now, now))
                conn.execute("INSERT INTO protocol_acquisition(protocol_id, component, state, gap, acquired_at, attempted_at) VALUES (?, ?, ?, ?, ?, ?)",
                             (str(index), component, row.state, row.gap, row.acquired_at, row.attempted_at))
        return site_store.readiness(conn)

    # Value: protects=the Daten page calls the votes "erfasst" only once every sitting's scan is proven complete; fails_when=votes are measured against agenda items, or a scan without evidence of its end counts;
    #   why_new=it said "teilweise erfasst" whatever was fetched; seam=site_store.readiness
    def test_readiness_of_the_votes_is_how_their_fetches_ended(self) -> None:
        complete = self.rows(("complete", None), ("complete", "votes_without_item"))
        none = self.rows(("not_requested", "not_requested"))
        for votes, expected in ((complete, "ready"), ([*complete, *self.rows(("partial", "source_unavailable"))], "partial"),
                                ([*complete, *self.rows(("complete", "no_acquired_at"))], "partial"),
                                ([*complete, *self.rows(("complete", "no_scan_end"))], "partial"),
                                ([*complete, *none], "partial"), (none, "unavailable"), (self.rows(("failed", "source_unavailable")), "unavailable"),
                                ([], "unavailable")):
            with self.subTest(votes=votes):
                self.assertEqual(self.readiness(votes=votes), {"votes": expected, "aw-profiles": "unavailable", "mp-roster": "ready"})

    # Value: protects=the Daten page says of abgeordnetenwatch what the download holds; fails_when=a bundestag.de link counts as a profile, profiles only the roster brought count as none, or lookups that all failed count as fetched; why_new=it said "teilweise erfasst" of 2,149 bundestag.de links; seam=site_store.readiness
    def test_readiness_of_the_profiles_needs_a_profile(self) -> None:
        complete, none = self.rows(("complete", None)), self.rows(("not_requested", "not_requested"))
        linked, bundestag = "aw_politician_id = 7", "profile_url = 'https://www.bundestag.de/x'"
        for profiles, person, expected in ((complete, linked, "ready"), ([*complete, *none], linked, "partial"), (none, linked, "partial"),
                                           (none, bundestag, "unavailable"), (complete, bundestag, "unavailable")):
            with self.subTest(profiles=profiles, person=person):
                readiness = self.readiness(profiles=profiles, person=person)
                self.assertEqual((readiness["aw-profiles"], readiness["mp-roster"]), (expected, "unavailable"))


if __name__ == "__main__":
    unittest.main()
