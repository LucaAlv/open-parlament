from __future__ import annotations

import argparse
import contextlib
import io
import itertools
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import date, datetime, timedelta
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import _support  # noqa: F401
import _site_store_fixture
import render_dossier
from _page import Page
from _render_page import parse as parse_page
from _sittings import landing, listed, overview, sitting
import build_site
import data_export
import member_rows
import data_recipes
import derive
from render.pages import daten
import facts
import persist_store as pulse_store
import person_registry
import render_html as pulse_html
import weekly
import speech_kinds
from features import COMPONENTS, EnrichmentSelection, all_selection, default_selection
from render.pages import abgeordnete, sitzungen
from render.pages import puls as puls_page
from features.votes import SittingVoteCount
import protocol_cut
import vote_links
from site_store import Listed
from sitting_coverage import SittingCoverage
from render.pages import quellen



def question_format_item(item: dict[str, Any], heading: str, questions: int, answers: int) -> dict[str, Any]:
    """The item as the parser emits a Befragung: its opening reports stay Reden,
    every Frage and Antwort is a Beitrag."""
    contributions = [{"kind": "befragung_frage"}] * questions + [{"kind": "befragung_antwort"}] * answers
    return {**item, "heading": heading, "question_formats": ["befragung"], "xml_contributions": contributions}


class DossierProgressTests(unittest.TestCase):
    def test_reports_new_cached_and_completed_dossiers(self) -> None:
        protocols = [
            {"id": "5805", "dokumentnummer": "21/87", "datum": "2026-06-25"},
            {"id": "5806", "dokumentnummer": "21/88", "datum": "2026-06-26"},  # pregate-literal: EXPORT_FORMAT=26 a sitting date (2026-06-26), not the export format
        ]
        cached_report = {"protocol": protocols[1]}
        built: list[tuple[str, dict[str, Any] | None]] = []

        def load_existing(protocol: dict[str, Any]) -> dict[str, Any] | None:
            return cached_report if protocol["id"] == "5806" else None

        def build_dossier(
            protocol: dict[str, Any], existing: dict[str, Any] | None
        ) -> dict[str, Any]:
            built.append((protocol["id"], existing))
            return {"report": {"protocol": protocol}}

        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            entries = build_site.build_dossiers_with_progress(
                protocols,
                load_existing=load_existing,
                build_dossier=build_dossier,
            )

        output = stderr.getvalue()
        self.assertIn("[dossiers] Processing 2 dossier(s).", output)
        self.assertIn("[1/2] Downloading new dossier: BT-PlPr. 21/87 (ID 5805) from 2026-06-25.", output)
        self.assertIn("[2/2] Refreshing cached dossier: BT-PlPr. 21/88 (ID 5806) from 2026-06-26.", output)  # pregate-literal: EXPORT_FORMAT=26 a sitting date (2026-06-26), not the export format
        self.assertIn("[dossiers] Completed 2/2 dossier(s)", output)
        self.assertEqual(built, [("5805", None), ("5806", cached_report)])
        self.assertEqual(len(entries), 2)

    def test_expected_dossier_failure_keeps_valid_dossiers(self) -> None:
        protocols = [
            {"id": "5805", "dokumentnummer": "21/87"},
            {"id": "5806", "dokumentnummer": "21/88"},
        ]

        def build(protocol: dict[str, Any], _existing: dict[str, Any] | None) -> dict[str, Any]:
            if protocol["id"] == "5805":
                raise build_site.dip.DipError("XML unavailable")
            return {"report": {"protocol": protocol}}

        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            entries = build_site.build_dossiers_with_progress(
                protocols,
                load_existing=lambda _protocol: None,
                build_dossier=build,
            )

        self.assertEqual([entry["report"]["protocol"]["id"] for entry in entries], ["5806"])
        self.assertEqual(protocols[0]["dossier_failure_reasons"], ["source_unavailable"])
        self.assertIn("Completed 1/2 dossier(s)", stderr.getvalue())


    # Value: protects=one refused file of a sitting the site already holds does not keep the other sittings out, whichever way the build refuses it; fails_when=any of the four refusals ends the loop, or the sitting goes unnamed; why_new=a refused old sitting stopped every daily update (TODOS "Scheduled data-release workflow"); seam=build_dossiers_with_progress; no_claim=that the cached report stays (test_backfill)
    def test_a_refused_file_of_a_cached_sitting_is_left_out(self) -> None:
        for refusal in (
            build_site.dip.DipError("21/87: protocol source rejected: why", source_rejected=True),
            build_site.derive.SprechrolleError("ERROR [sprechrolle]: why"),
            build_site.reviewed_units.ReviewedUnitsError("why"),
            build_site.reviewed_end_times.ReviewedEndTimesError("why"),
        ):
            with self.subTest(type(refusal).__name__):
                protocols = [{"id": "5805", "dokumentnummer": "21/87"}, {"id": "5806", "dokumentnummer": "21/88"}]

                def build(protocol: dict[str, Any], _existing: dict[str, Any] | None) -> dict[str, Any]:
                    if protocol["id"] == "5805":
                        raise refusal
                    return {"report": {"protocol": protocol}}

                stderr = io.StringIO()
                with mock.patch("sys.stderr", stderr):
                    entries = build_site.build_dossiers_with_progress(
                        protocols, load_existing=lambda _protocol: {"cached": True}, build_dossier=build)
                self.assertEqual([entry["report"]["protocol"]["id"] for entry in entries], ["5806"])
                self.assertEqual(protocols[0]["dossier_failure_reasons"], ["source_refused"])
                self.assertRegex(stderr.getvalue(), r"\[1/2\] Refused BT-PlPr\. 21/87 .*why")

    # Value (D4): protects=the abort for any source refusal of a sitting the site holds no report of (listed
    # sittings never reach acquisition, D2); fails_when=such a refusal is skipped; seam=build_dossiers_with_progress.
    def test_a_rejected_source_aborts_the_build(self) -> None:
        protocols = [
            {"id": "5805", "dokumentnummer": "18/84"},
            {"id": "5806", "dokumentnummer": "18/85"},
        ]

        def build(protocol: dict[str, Any], _existing: dict[str, Any] | None) -> dict[str, Any]:
            if protocol["id"] == "5805":
                raise build_site.dip.DipError("18/84: protocol source rejected: 18/84 T1", source_rejected=True)
            return {"report": {"protocol": protocol}}

        with mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(build_site.dip.DipError):
                build_site.build_dossiers_with_progress(
                    [dict(p) for p in protocols], load_existing=lambda _p: None, build_dossier=build)


class CollectAbgeordneteTests(unittest.TestCase):
    # Value: protects=offline replay clears a stale BR is_mdb flag but retains its registry identity and biography, while MdB and role-less legacy rows stay roster members; fails_when=all preserved rows are forced is_mdb or a corrected BR row disappears on the next unchanged replay; why_new=prior test only seeded a role-less positive row; seam=none; no_claim=synthetic local store, not a live roster response
    def test_database_rebuild_preserves_cached_roster_unless_refreshing_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            database_path = Path(tmp) / "pulse.sqlite"
            conn = pulse_store.connect(database_path)
            try:
                pulse_store.initialize(conn)
                now = pulse_store.utc_now()
                with conn:
                    party_id = pulse_store.upsert_party(conn, "SPD", now)
                    for person_id, name, function, profile_url in (
                        ("ada", "Ada Lovelace", ["MdB"], None),
                        ("legacy", "Lee Legacy", None, None),
                        ("br", "Berta Bundesrat", ["MdBR"], "https://example.test/br"),
                    ):
                        pulse_store.upsert_mp(
                            conn,
                            now=now,
                            display_name=name,
                            party_id=party_id,
                            identity_key=f"dip:{person_id}",
                            occurrence_id=f"fixture:dip:{person_id}",
                            dip_person_id=person_id,
                            function=function,
                            profile_url=profile_url,
                            is_mdb=True,
                        )
            finally:
                conn.close()

            build_site.rebuild_database_from_entries(database_path, [])

            def snapshot():
                conn = pulse_store.connect(database_path)
                try:
                    conn.row_factory = sqlite3.Row
                    return (
                        {row["identity_key"]: dict(row) for row in conn.execute("SELECT * FROM mps")},
                        {row["id"]: row["person_id"] for row in conn.execute("SELECT id, person_id FROM person_bindings")},
                        {row["identity_key"]: row["home_person_id"] for row in conn.execute(
                            "SELECT identity_key, home_person_id FROM person_records")},
                    )
                finally:
                    conn.close()

            mps, bindings, home = snapshot()
            self.assertEqual({key: row["is_mdb"] for key, row in mps.items()},
                             {"dip:ada": 1, "dip:legacy": 1, "dip:br": 0})
            self.assertEqual(mps["dip:br"]["identity_key"], "dip:br")
            self.assertEqual(mps["dip:br"]["profile_url"], "https://example.test/br")
            self.assertEqual(bindings["fixture:dip:br"], home["dip:br"])

            before = database_path.read_bytes()
            before_stat = database_path.stat()
            rebuilt = build_site.rebuild_database_from_entries(
                database_path, [], keep_if_unchanged=True,
            )
            self.assertFalse(rebuilt.replaced)
            self.assertEqual(database_path.read_bytes(), before)
            self.assertEqual(database_path.stat().st_ino, before_stat.st_ino)
            self.assertEqual(snapshot()[0]["dip:br"]["is_mdb"], 0)

            build_site.rebuild_database_from_entries(
                database_path,
                [],
                preserve_roster=False,
            )
            conn = pulse_store.connect(database_path)
            try:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM mps WHERE is_mdb = 1").fetchone()[0], 0)
            finally:
                conn.close()

    def test_database_rebuild_hands_the_previous_facts_snapshot_to_the_engine(self) -> None:
        # An online build replaces the store file (rebuild_database_from_entries
        # writes a temp store and renames it over the old one). Without the
        # carry-over the engine would have nothing to diff against on the one
        # build that actually runs in production, and the changed-winners
        # report (D11) would never fire. The engine overwrites these rows right
        # afterwards if anything moved.
        with tempfile.TemporaryDirectory() as tmp:
            database_path = Path(tmp) / "pulse.sqlite"
            conn = pulse_store.connect(database_path)
            try:
                pulse_store.initialize(conn)
                facts.write_snapshot(
                    conn,
                    {
                        "fact_metrics": [facts.metric_row(facts.REGISTRY[0])],
                        "facts": [
                            facts._fact_values(
                                {
                                    "metric_id": facts.REGISTRY[0]["id"],
                                    "metric_version": 1,
                                    "period_kind": "week",
                                    "period_key": "2026-W37",
                                    "iso_year": 2026,
                                    "iso_week": 37,  # pregate-literal: EXPORT_FORMAT=37 an ISO week number, not the constant
                                    "wahlperiode": 21,
                                    "complete": 1,
                                    "week_n": 2,
                                    "value": 0.01,
                                    "eligible": 1,
                                    "publishable": 1,
                                    "rank": 1,
                                }
                            )
                        ],
                        "fact_sources": [
                            ["week", "2026-W37", facts.REGISTRY[0]["id"],
                             "vote", "21/94", None, None, None, "https://example.test/v", "vote-1", 0]
                        ],
                    },
                )
                before = facts.read_snapshot(conn)
            finally:
                conn.close()

            with mock.patch.object(facts, "write_snapshot", wraps=facts.write_snapshot) as writes:
                build_site.rebuild_database_from_entries(database_path, [])
            self.assertEqual(writes.call_args_list[0].args[1], before)


    def test_rebuild_warns_and_continues_when_the_previous_stores_facts_are_unreadable(self) -> None:
        # The except sqlite3.Error branch around the carry-over read (D1A):
        # a store too damaged to read there is about to be replaced anyway,
        # so the rebuild must still succeed, just without the carry-over
        # (facts_snapshot stays None, nothing written for facts.* yet -- the
        # engine that runs right after this recomputes them from scratch).
        with tempfile.TemporaryDirectory() as tmp:
            database_path = Path(tmp) / "pulse.sqlite"
            conn = pulse_store.connect(database_path)
            try:
                pulse_store.initialize(conn)
            finally:
                conn.close()

            stderr = io.StringIO()
            real_read_snapshot = facts.read_snapshot
            calls = []

            def read_snapshot(conn):
                calls.append(conn)
                if len(calls) == 1:  # the carry-over read of the previous store
                    raise build_site.sqlite3.OperationalError("disk I/O error")
                return real_read_snapshot(conn)

            with mock.patch.object(
                build_site.facts, "read_snapshot", side_effect=read_snapshot,
            ), mock.patch("sys.stderr", stderr):
                build_site.rebuild_database_from_entries(database_path, [])

            self.assertIn("previous facts unreadable", stderr.getvalue())
            conn = pulse_store.connect(database_path)
            try:
                self.assertTrue(facts.tables_exist(conn))
            finally:
                conn.close()

    def test_cached_votes_and_profiles_survive_non_enriching_update(self) -> None:
        # pregate-literal: EXPORT_FORMAT=42 the 42 is the id of a cached profile, not the export format
        cached_profile = {"id": 42, "url": "https://example.test/ada"}
        previous = {
            "agenda_items": [{
                "index": 1,
                "top_id": "T1",
                "votes": [{"id": "vote-1", "document_numbers": ["21/1"], "members": []}],
                "xml_speakers": [{"speaker": {
                    "xml_redner_id": "11001",
                    "first_name": "Ada",
                    "last_name": "Lovelace",
                    "abgeordnetenwatch": cached_profile,
                }}],
            }],
        }
        report = {
            "agenda_items": [{
                "index": 1,
                "top_id": "T1",
                "xml_drucksachen": [{"dokumentnummer": "21/1"}],  # shared with the cached vote: vote_links keeps it here
                "xml_speakers": [{"speaker": {
                    "xml_redner_id": "11001",
                    "first_name": "Ada",
                    "last_name": "Lovelace",
                }}],
            }],
        }

        build_site.reuse_existing_dossier_enrichments(
            report,
            previous,
            votes=True,
            profiles=True,
        )

        item = report["agenda_items"][0]
        self.assertEqual(item["votes"][0]["id"], "vote-1")
        self.assertEqual(item["xml_speakers"][0]["speaker"]["abgeordnetenwatch"], cached_profile)
        self.assertIsNot(item["votes"], previous["agenda_items"][0]["votes"])

    def test_rescan_keeps_a_previously_found_xlsx_link(self) -> None:
        total = {"yes": 434, "no": 128, "abstain": 0, "absent": 68}
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "accepted", "result_source": "official",
            "xlsx_url": "https://www.bundestag.de/resource/blob/1/x_xls.xlsx",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "accepted", "result_source": "derived", "xlsx_url": None,
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        vote = report["agenda_items"][0]["votes"][0]
        self.assertEqual(vote["xlsx_url"], "https://www.bundestag.de/resource/blob/1/x_xls.xlsx")
        self.assertEqual((vote["result_raw"], vote["result_source"]), ("accepted", "derived"))

    def test_rescan_never_restores_a_stale_official_result_over_a_fresh_derived_one(self) -> None:
        # A parser fix (e.g. the "nicht angenommen" negation guard) can make a
        # rescan correctly refuse a match that an older parser wrongly called
        # official. The cached "official" value must stay dead, even though
        # this vote's total is unchanged - matching totals is exactly the
        # normal case for a vote whose count never changes between builds.
        total = {"yes": 100, "no": 400}
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "accepted", "result_source": "official",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "rejected", "result_source": "derived",
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        vote = report["agenda_items"][0]["votes"][0]
        self.assertEqual((vote["result_raw"], vote["result_source"]), ("rejected", "derived"))

    def test_rescan_does_not_carry_an_official_result_over_changed_counts(self) -> None:
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "total": {"yes": 1, "no": 2}, "result_raw": "rejected", "result_source": "official",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "total": {"yes": 3, "no": 2}, "result_raw": "accepted", "result_source": "derived",
            "xlsx_url": "https://www.bundestag.de/resource/blob/2/new_xls.xlsx",
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        vote = report["agenda_items"][0]["votes"][0]
        self.assertEqual((vote["result_raw"], vote["result_source"]), ("accepted", "derived"))
        self.assertEqual(vote["xlsx_url"], "https://www.bundestag.de/resource/blob/2/new_xls.xlsx")

    def test_carry_forward_keeps_a_freshly_scraped_official_result_over_a_stale_one(self) -> None:
        # carry_forward_vote_provenance never touches result_raw/result_source
        # at all: a fresh official result stays exactly as this run scraped it,
        # even when a *different* previous official value exists with matching
        # counts.
        total = {"yes": 300, "no": 200}
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "rejected", "result_source": "official",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "accepted", "result_source": "official",
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        vote = report["agenda_items"][0]["votes"][0]
        self.assertEqual((vote["result_raw"], vote["result_source"]), ("accepted", "official"))

    def test_carry_forward_with_no_existing_report_is_a_safe_no_op(self) -> None:
        report = {"agenda_items": [{"votes": [{"id": "1007", "total": {"yes": 1, "no": 0}}]}]}
        build_site.carry_forward_vote_provenance(report, None)
        vote = report["agenda_items"][0]["votes"][0]
        self.assertNotIn("xlsx_url", vote)
        self.assertEqual(vote["total"], {"yes": 1, "no": 0})

    def test_carry_forward_keeps_an_xlsx_link_across_a_cosmetic_title_repunctuation(self) -> None:
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "date": "2026-06-11", "title": "Bundeswehr-Einsatz (KFOR)", "total": {"yes": 1, "no": 0},
            "xlsx_url": "https://www.bundestag.de/resource/blob/1/x_xls.xlsx",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "date": "2026-06-11", "title": "Bundeswehreinsatz  (KFOR)", "total": {"yes": 1, "no": 0},
            "xlsx_url": None,
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        self.assertEqual(report["agenda_items"][0]["votes"][0]["xlsx_url"], "https://www.bundestag.de/resource/blob/1/x_xls.xlsx")

    def test_carry_forward_drops_an_xlsx_link_once_the_title_changed(self) -> None:
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "date": "2026-06-11", "title": "Alt", "total": {"yes": 1, "no": 0},
            "xlsx_url": "https://www.bundestag.de/resource/blob/1/x_xls.xlsx",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "date": "2026-06-11", "title": "Neu", "total": {"yes": 1, "no": 0}, "xlsx_url": None,
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        self.assertIsNone(report["agenda_items"][0]["votes"][0]["xlsx_url"])

    def test_carry_forward_respects_a_fresh_ambiguous_xlsx_refusal(self) -> None:
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "date": "2026-06-11", "title": "T", "total": {"yes": 1, "no": 0},
            "xlsx_url": "https://www.bundestag.de/resource/blob/1/x_xls.xlsx",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "date": "2026-06-11", "title": "T", "total": {"yes": 1, "no": 0},
            "xlsx_url": None, "xlsx_ambiguous": True,
        }]}]}
        build_site.carry_forward_vote_provenance(report, previous)
        self.assertIsNone(report["agenda_items"][0]["votes"][0]["xlsx_url"])

    def test_reuse_existing_dossier_enrichments_carries_vote_provenance_forward(self) -> None:
        # Pin the wiring, not just the standalone function: the xlsx_url
        # carries forward, but the fresh scrape's own result_source is never
        # overwritten by a stale cached one.
        total = {"yes": 300, "no": 200}
        previous = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "accepted", "result_source": "official",
            "xlsx_url": "https://www.bundestag.de/resource/blob/1/x_xls.xlsx",
        }]}]}
        report = {"agenda_items": [{"votes": [{
            "id": "1007", "total": dict(total), "result_raw": "accepted", "result_source": "derived", "xlsx_url": None,
        }]}]}
        build_site.reuse_existing_dossier_enrichments(report, previous, votes=False, profiles=False)
        vote = report["agenda_items"][0]["votes"][0]
        self.assertEqual(vote["xlsx_url"], "https://www.bundestag.de/resource/blob/1/x_xls.xlsx")
        self.assertEqual(vote["result_source"], "derived")

    def test_offline_main_rejects_legacy_database_before_collecting_mps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            database_path = output_dir / "data" / "open-parlament.sqlite"
            conn = pulse_store.connect(database_path)
            try:
                conn.executescript(
                    """
                    CREATE TABLE parties (
                      id INTEGER PRIMARY KEY,
                      name TEXT NOT NULL UNIQUE,
                      created_at TEXT NOT NULL,
                      updated_at TEXT NOT NULL
                    );

                    CREATE TABLE mps (
                      id INTEGER PRIMARY KEY,
                      identity_key TEXT NOT NULL UNIQUE,
                      dip_person_id TEXT UNIQUE,
                      xml_redner_id TEXT,
                      display_name TEXT NOT NULL,
                      title TEXT,
                      function TEXT,
                      wahlperiode TEXT,
                      profile_url TEXT,
                      party_id INTEGER,
                      created_at TEXT NOT NULL,
                      updated_at TEXT NOT NULL
                    );
                    """
                )
            finally:
                conn.close()

            args = SimpleNamespace(
                output_dir=output_dir,
                database_path=None,
                offline=True,
            )
            with (
                mock.patch.object(build_site, "parse_args", return_value=args),
                mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached"}]),
                mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[]),
                mock.patch.object(
                    build_site,
                    "render_site",
                    return_value=output_dir / "index.html",
                ),
            ):
                self.assertEqual(build_site.main(), 1)

            conn = pulse_store.connect(database_path)
            try:
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(mps)")}
            finally:
                conn.close()
            self.assertNotIn("person_roles_json", columns)

    def test_write_report_reuses_catalog_protocol_metadata(self) -> None:
        protocol = {
            "id": "5805",
            "dokumentnummer": "21/87",
            "fundstelle": {"xml_url": "https://example.test/protocol.xml"},
        }
        report = {"protocol": {"id": "5805"}, "agenda_items": []}
        expected_entry = {"report": report}

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(build_site.dip, "build_report", return_value=report) as build_report,
            mock.patch.object(
                build_site,
                "write_report",
                return_value=expected_entry,
            ),
        ):
            entry = build_site.fetch_report(
                protocol=protocol,
                output_dir=Path(tmp),
                api_key="test-key",
                sleep=0,
                person_limit=0,
                vote_scan_pages=0,
                roll_call_list_id=None,
                summary_mode="off",
                summary_provider="auto",
                anthropic_api_key=None,
                gemini_api_key=None,
                summary_model=None,
                existing_report=None,
            )

        self.assertIs(entry, expected_entry)
        self.assertIs(build_report.call_args.kwargs["protocol"], protocol)

    # Value: protects=a fetched report with two Beiträge under one key never takes the place of the cached one, which the rebuild could still read;
    #   fails_when=fetch_report stops calling refuse_repeated_card_keys; why_new=dossier.page no longer calls it, so this is its only caller; seam=fetch_report
    def test_a_fetched_report_with_a_repeated_beitrag_key_is_not_cached(self) -> None:
        protocol = {"id": "5805", "dokumentnummer": "21/87", "fundstelle": {"xml_url": "https://example.test/p.xml"}}
        beitrag = {"kind": "befragung_frage", "rede_id": "R1", "speaker": {"display_name": "A B", "fraktion": "SPD"}}
        report = {"protocol": protocol, "agenda_items": [{"index": 1, "xml_contributions": [{**beitrag, "sequence": 1}, {**beitrag, "sequence": 2}]}]}
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(build_site.dip, "build_report", return_value=report),
            mock.patch.object(build_site, "write_report") as write_report,
        ):
            with self.assertRaisesRegex(ValueError, "5805.*'R1'"):
                build_site.fetch_report(
                    protocol=protocol, output_dir=Path(tmp), api_key="test-key", sleep=0, person_limit=0, vote_scan_pages=0,
                    roll_call_list_id=None, summary_mode="off", summary_provider="auto", anthropic_api_key=None, gemini_api_key=None,
                    summary_model=None, existing_report=None)
            write_report.assert_not_called()

    # Value: protects=the cached XML is replaced only when its report is accepted: a vote scan that fails keeps the cached dossier and the XML it was parsed from together;
    #   fails_when=build_report (or fetch_report) caches the downloaded XML before keep_cached_dossier_when_votes_failed accepts the report, so --offline --repersist pairs revised Reden with the old agenda and votes;
    #   why_new=the cache write sat inside build_report, before any acceptance check; seam=none
    def test_the_fetched_xml_is_cached_only_with_an_accepted_report(self) -> None:
        protocol = {"id": "5805", "dokumentnummer": "21/87", "fundstelle": {"xml_url": "https://example.test/p.xml"}}
        report = {"protocol": {"id": "5805"}, "agenda_items": []}

        def fake_build_report(args: argparse.Namespace, protocol: dict) -> dict:
            args.xml_sink["text"] = "<revised/>"
            return report

        def run(tmp: str, *, accepted: bool) -> Path:
            output_dir = Path(tmp)
            path = build_site.xml_cache_path(output_dir, "21/87")
            path.parent.mkdir(parents=True)
            path.write_text("<cached/>", encoding="utf-8")
            verdict = {} if accepted else {"side_effect": build_site.dip.DipError("scan failed")}
            with (
                mock.patch.object(build_site.dip, "build_report", side_effect=fake_build_report),
                mock.patch.object(build_site, "keep_cached_dossier_when_votes_failed", **verdict),
                mock.patch.object(build_site, "write_report", return_value={"report": report}),
            ):
                try:
                    build_site.fetch_report(
                        protocol=protocol,
                        output_dir=output_dir,
                        api_key="test-key",
                        sleep=0,
                        person_limit=0,
                        vote_scan_pages=30,  # pregate-literal: EXPORT_FORMAT=30 the roll-call pages scanned per sitting, not the export format
                        roll_call_list_id=None,
                        summary_mode="off",
                        summary_provider="auto",
                        anthropic_api_key=None,
                        gemini_api_key=None,
                        summary_model=None,
                        existing_report={"agenda_items": []},
                    )
                except build_site.dip.DipError:
                    pass
            return path

        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run(tmp, accepted=False).read_text(encoding="utf-8"), "<cached/>")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run(tmp, accepted=True).read_text(encoding="utf-8"), "<revised/>")

    def test_required_summaries_use_valid_cache_after_provider_failure(self) -> None:
        speeches = [
            {
                "rede_id": f"rede-{index}",
                "source_page": {"page": 20 + index},
                "speaker": {"display_name": f"Person {index}"},
                "text": f"Quellentext {index}",
            }
            for index in range(1, 5)
        ]
        top = {"top_id": "TOP 1", "heading": "Beratung", "speeches": speeches}
        chunks = build_site.dip.summary_source_chunks(top)[:3]
        cached_summary = {
            "provider": "test",
            "model": "test",
            "summary_schema_version": build_site.dip.SUMMARY_SCHEMA_VERSION,
            "prompt_version": build_site.dip.SUMMARY_PROMPT_VERSION,
            "source_fingerprint": build_site.dip.summary_source_fingerprint(top),
            "text": "Eine belegte Zusammenfassung.",
            "source_chunk_ids": [chunk["id"] for chunk in chunks],
            "source_chunks": chunks,
        }
        current_item = {
            "index": 1,
            "top_id": top["top_id"],
            "heading": top["heading"],
            "xml_speakers": speeches,
        }
        report = {
            "protocol": {"id": "5805", "pdf_url": "https://dserver.bundestag.de/btp/21/21084.pdf"},
            "agenda_items": [current_item],
            "summary_generation": {
                "enabled": True,
                "generated_top_count": 0,
                "failures": [{"top_id": "TOP 1", "reason": "provider_timeout"}],
            },
            "acquisition": {
                "summaries": {
                    "eligible": 1,
                    "generated": 0,
                    "omitted": 0,
                    "failed": 1,
                    "fallbacks": 0,
                    "records": 0,
                    "reused": 0,
                    "rejected": 1,
                    "failure_reasons": ["provider_timeout"],
                    "source": "llm-with-bundestag-citations",
                    "acquisition_state": "failed",
                    "attempted": True,
                    "attempted_at": "2026-09-19T10:00:00Z",
                }
            },
        }
        existing = {
            "agenda_items": [{**current_item, "llm_summary": cached_summary}],
            "acquisition": {"summaries": {"acquired_at": "2026-09-18T10:00:00Z"}},
        }

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(build_site.dip, "build_report", return_value=report),
            mock.patch.object(
                build_site,
                "write_report",
                return_value={"report": report},
            ) as write_files,
        ):
            build_site.fetch_report(
                protocol={"id": "5805"},
                output_dir=Path(tmp),
                api_key="test-key",
                sleep=0,
                person_limit=0,
                vote_scan_pages=0,
                roll_call_list_id=None,
                summary_mode="required",
                summary_provider="anthropic",
                anthropic_api_key="test-key",
                gemini_api_key=None,
                summary_model=None,
                existing_report=existing,
            )

        written = write_files.call_args.args[0]
        self.assertEqual(written["agenda_items"][0]["llm_summary"], cached_summary)
        self.assertEqual(written["acquisition"]["summaries"]["acquisition_state"], "complete")
        self.assertEqual(written["acquisition"]["summaries"]["reused"], 1)
        self.assertEqual(written["acquisition"]["summaries"]["fallbacks"], 1)
        self.assertEqual(written["summary_generation"]["failures"], [])

    def test_summary_cache_reconciliation_preserves_domain_failure(self) -> None:
        speeches = [
            {"rede_id": f"rede-{index}", "text": f"Text {index}"}
            for index in range(1, 5)
        ]
        report = {
            "protocol": {},
            "agenda_items": [{
                "index": 1,
                "top_id": "TOP 1",
                "heading": "Beratung",
                "xml_speakers": speeches,
            }],
            "summary_generation": {"enabled": False, "reason": "source_unavailable"},
            "acquisition": {"summaries": {
                "eligible": 1,
                "generated": 0,
                "omitted": 0,
                "failed": 1,
                "fallbacks": 0,
                "failure_reasons": ["source_unavailable"],
            }},
        }

        build_site.reconcile_generated_and_cached_summaries(report, None)

        facts = report["acquisition"]["summaries"]
        self.assertEqual(facts["acquisition_state"], "failed")
        self.assertEqual(facts["failed"], 1)
        self.assertEqual(facts["failure_reasons"], ["source_unavailable"])

    def test_collect_abgeordnete_groups_rows_sharing_external_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                now = pulse_store.utc_now()
                with conn:
                    party_id = pulse_store.upsert_party(conn, "SPD", now)
                    roster_mp_id = pulse_store.upsert_mp(
                        conn,
                        now=now,
                        display_name="Ada Lovelace, MdB, SPD",
                        party_id=party_id,
                        identity_key=derive.mp_identity(dip_person_id="dip-ada"),
                        occurrence_id="fixture:" + derive.mp_identity(dip_person_id="dip-ada"),
                        dip_person_id="dip-ada",
                        aw_politician_id=77,
                        aw_match="ext_id",
                        title="Ada Lovelace, MdB, SPD",
                        is_mdb=True,
                    )
                    speaker_mp_id = pulse_store.upsert_mp(
                        conn,
                        now=now,
                        display_name="Ada Lovelace",
                        party_id=party_id,
                        identity_key=derive.mp_identity(xml_redner_id="11001"),
                        occurrence_id="fixture:" + derive.mp_identity(xml_redner_id="11001"),
                        xml_redner_id="11001",
                        aw_politician_id=77,
                        aw_match="ext_id",
                    )
                    conn.execute(
                        """
                        INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)
                        VALUES ('pp-test', '20/999', '2024-05-15', 'Test protocol', '{}', ?, ?)
                        """,
                        (now, now),
                    )
                    conn.execute(
                        """
                        INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)
                        VALUES ('ai-pp-test', 'pp-test', 1, 'T1', 'TOP 1 Test', ?, ?)
                        """,
                        (now, now),
                    )
                    agenda_item_id = conn.execute("SELECT id FROM agenda_items").fetchone()["id"]
                    conn.execute(
                        """
                        INSERT INTO speeches(
                          id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, page,
                          paragraph_count, char_count, text, snippet,
                          created_at, updated_at
                        )
                        VALUES ('speech-pp-test', 'pp-test', ?, 'R1', 1, ?, 101, 1, 24, 'Rede text', 'Rede text', ?, ?)
                        """,
                        (agenda_item_id, speaker_mp_id, now, now),
                    )

                person_registry.reconcile(conn)
                mps, lookup = member_rows.collect_abgeordnete(conn)

                self.assertEqual(len(mps), 1)
                mp = mps[0]
                person_id = conn.execute("SELECT person_id FROM mps WHERE id=?", (roster_mp_id,)).fetchone()[0]
                self.assertEqual(mp["id"], person_id)
                self.assertEqual(mp["name"], "Ada Lovelace")
                self.assertEqual(mp["title"], "Ada Lovelace, MdB, SPD")
                self.assertEqual(mp["speech_count"], 1)
                self.assertEqual(mp["speeches"][0]["rede_id"], "R1")
                self.assertEqual(lookup["aw:77"], person_id)
                self.assertEqual(lookup["dip:dip-ada"], person_id)
                self.assertEqual(lookup["xml:11001"], person_id)
                self.assertEqual(conn.execute("SELECT person_id FROM mps WHERE id=?", (speaker_mp_id,)).fetchone()[0], person_id)
            finally:
                conn.close()


class CitationLabelTests(unittest.TestCase):
    def test_overview_and_mp_history_keep_protocol_links(self) -> None:
        archive = overview([sitting("21/84", pdf_url="https://dserver.bundestag.de/btp/21/21084.pdf")])
        self.assertIn("BT-PlPr. 21/84", archive)
        self.assertIn('href="protocols/plenarprotokoll-21-84.html"', archive)
        mp = {"name": "Example", "speeches": [{"document_number": "21/84", "page": "7B", "heading": "<TOP>"}]}
        mp["contribution_counts"] = {"zwischenfrage": 1}
        mp["contribution_links"] = [{"document_number": "21/84", "id": "contribution-v1-c1", "kind": "zwischenfrage"}]
        markup = abgeordnete.person_page(mp)
        [row] = [li for li in parse_page(markup).all("li", class_="vrow") if "Zwischenfrage" in li.text()]
        self.assertEqual(row.one("a")["href"], "../protocols/plenarprotokoll-21-84.html#contribution-v1-c1")
        self.assertEqual(row.text(), "ohne Datum Zwischenfrage BT-PlPr. 21/84")
        self.assertNotIn("#contribution-contribution-", markup)
        self.assertIn('href="../protocols/plenarprotokoll-21-84.html">', markup)
        self.assertIn("BT-PlPr. 21/84, S. 7B", markup)
        self.assertIn("&lt;TOP&gt;", markup)

    def test_xml_pills_qualify_bundesrat_and_drop_a_reference_off_the_xml_host(self) -> None:
        docs = [
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/001/2100001.pdf"},
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/brd/2021/0001-21.pdf"},
            {"dokumentnummer": "<21/2>", "herausgeber": "BR", "url": "javascript:alert(1)"},
            {"dokumentnummer": "<21/3>", "herausgeber": "BR"},
        ]
        markup = build_site.pulse_html.render_source_links({"xml_drucksachen": docs})
        self.assertIn('>21/1</a>', markup)
        self.assertIn('>BR-Drs. 21/1</a>', markup)
        # A link off the XML host is no Drucksache (persist skips it too); one
        # without a link stays a muted, escaped pill.
        self.assertNotIn("21/2", markup)
        self.assertIn('<span class="doc-link muted">BR-Drs. &lt;21/3&gt;</span>', markup)
        self.assertNotIn("javascript:", markup)
        self.assertEqual(build_site.pulse_html.document_chamber({"url": "https://[invalid"}), "")

    def test_recipe_protocol_label_does_not_change_manifest(self) -> None:
        row = {"proceeding_id": "1", "title": "Test", "typ": "Gesetzgebung", "erste_drucksache": "21/84", "reden": 2, "sitzungen": 1}
        manifest = {"generation": "g-0123456789ab",
                    "coverage": {"cut_protocols": None}, "recipes": [{"id": "r5-vorgaenge-meiste-reden", "title": "Test", "sql": "SELECT ...", "rows": [row],
                                 "file": "recipe-r5-vorgaenge-meiste-reden-local.csv"}]}
        markup = daten.recipes(manifest, mp_lookup={}, document_numbers={"21/84"}, bill_slugs=set())
        self.assertRegex(markup, r"<td ?>BT-PlPr\. 21/84</td>")
        self.assertEqual(row["erste_drucksache"], "21/84")
        # Title and SQL are this build's, never the manifest's text.
        local = data_recipes.RECIPES_BY_ID["r5-vorgaenge-meiste-reden"]
        self.assertIn(f">{local['title']}</h3>", markup)
        self.assertNotIn("SELECT ...", markup)
        self.assertNotIn(">Test</h3>", markup)


class CurrentPulseOrderTests(unittest.TestCase):
    """The site treats entries[0]/protocols[0] as the current pulse; puls.html renders its week."""

    def setUp(self) -> None:
        # puls.html logs its week to stderr on every render; keep the test output clean.
        patcher = mock.patch.object(sys, "stderr", new_callable=io.StringIO)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def _protocol(document_number: str, protocol_id: str, datum: str) -> dict[str, Any]:
        return {
            "id": protocol_id,
            "dokumentnummer": document_number,
            "datum": datum,
            "titel": f"Protokoll der Sitzung {document_number}",
        }

    @staticmethod
    def _entry(output_dir: Path, protocol: dict[str, Any]) -> dict[str, Any]:
        report_path, page_path, slug = build_site.report_paths(
            output_dir, protocol["dokumentnummer"]
        )
        return {
            "report": {"protocol": protocol, "agenda_items": [], "validation_summary": {}},
            "report_path": report_path,
            "page_path": page_path,
            "slug": slug,
        }

    @staticmethod
    def _output_dir(tmp: str) -> Path:
        output_dir = Path(tmp) / "site"
        for name in ("data", "protocols", "bills", "abgeordnete"):
            (output_dir / name).mkdir(parents=True, exist_ok=True)
        return output_dir

    @staticmethod
    def _agenda_item(
        index: int,
        speech_count: int,
        fractions: tuple[str, ...],
        heading: str | None = None,
    ) -> dict[str, Any]:
        return {
            "index": index,
            "top_id": f"TOP {index}",
            "heading": f"Beratung des Antrags {index}" if heading is None else heading,
            "xml_speech_count": speech_count,
            "xml_speakers": [
                {"speaker": {"display_name": f"Rede {number} ({fraction})", "fraktion": fraction}, "char_count": 1000, "paragraph_count": 1}
                for number, fraction in enumerate(fractions)
            ],
        }

    def _render_pulse(
        self,
        sittings: list[tuple[dict[str, Any], list[dict[str, Any]]]],
        features: Any = None,
        warnings: list[str] | None = None,
    ) -> str:
        """Render a whole site for the given (protocol, agenda_items) sittings.

        Returns puls.html, built on 2026-09-15 for the newest dated week.
        `warnings` are attached to the newest report.
        """
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            entries = []
            for protocol, items in sittings:
                entry = self._entry(output_dir, protocol)
                entry["report"]["agenda_items"] = items
                entries.append(entry)
            if warnings:
                entries[0]["report"]["warnings"] = warnings
            kwargs: dict[str, Any] = dict(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[protocol for protocol, _ in sittings],
                entries=entries,
                abg_mps=[],
                mp_lookup={},
            )
            if features is not None:
                kwargs["features"] = features
            _site_store_fixture.build_site_store(
                output_dir, _site_store_fixture.persistable(entries), catalog=_site_store_fixture.dip_list(kwargs["protocols"]))
            # Every listed Sitzung has its Dossier: the pages carry no coverage note.
            build_site.render_site(**kwargs, today=date(2026, 9, 15))
            return (output_dir / "puls.html").read_text(encoding="utf-8")

    # Value: protects=the votes card of a built puls.html counts the week's votes; fails_when=render_site hands the page no stored counts, so every week says it has none; why_new=the card counted the reports; seam=render_site
    def test_render_site_counts_the_votes_of_the_week(self) -> None:
        item = self._agenda_item(1, 1, ("SPD",))
        item["votes"] = [{"id": "7", "date": "2026-06-12", "title": "Abstimmung", "document_numbers": []}]
        markup = self._render_pulse([(self._protocol("21/84", "5799", "2026-06-12"), [item])])
        self.assertIn("1 namentliche Abstimmung in ", markup)

    def test_render_site_puts_newest_sitting_first(self) -> None:
        # Cached dossiers reach render_site in glob order, where the slug "20-100"
        # sorts before "21-84" even though its sitting is three years older.
        old = self._protocol("20/100", "4200", "2023-04-27")
        new = self._protocol("21/84", "5799", "2026-06-12")
        protocols = [old, new]

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            entries = [self._entry(output_dir, old), self._entry(output_dir, new)]
            _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable(entries))

            build_site.render_site(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=protocols,
                entries=entries,
                abg_mps=[],
                mp_lookup={},
                today=date(2026, 9, 15),
            )

            for page in ("puls.html", "index.html", "overview.html", "sources.html"):
                markup = (output_dir / page).read_text(encoding="utf-8")
                self.assertIn("21/84", markup, msg=page)

            # The sitting chip keeps the ISO date in the markup as <time datetime>.
            pulse_markup = (output_dir / "puls.html").read_text(encoding="utf-8")
            self.assertIn('<time datetime="2026-06-12">Fr 12.06.</time> · 21/84', pulse_markup)
            self.assertIn("KW 24/2026", pulse_markup)
            self.assertNotIn("2023-04-27", pulse_markup)
            self.assertNotIn("KW 17/2023", pulse_markup)

    def test_page_actions_never_link_the_votes_panel(self) -> None:
        # The old hero carried a "#abstimmungen" action link that dangled
        # whenever the votes Baustein was off. Neither Baustein state may bring
        # it back, and the retired .pulse-actions styling must stay retired.
        sitting = [
            (
                self._protocol("21/84", "5799", "2026-06-12"),
                [self._agenda_item(1, 1, ("SPD",))],
            )
        ]

        for label, features in (("votes off", default_selection()), ("votes on", all_selection())):
            with self.subTest(features=label):
                markup = self._render_pulse(sitting, features=features)
                self.assertEqual(markup.count("#abstimmungen"), 0)
                self.assertNotIn("pulse-actions", markup)
                self.assertNotIn("primary-link", markup)
                # The votes card still renders as an anchor target. Publication
                # is deliberately independent of the build-time selection --
                # render_site() pins publication_selection() so a reduced
                # enrichment run never removes a visitor-facing block -- so the
                # id is present under either Baustein state and visitors toggle
                # it client-side through data-feature="votes".
                self.assertIn('id="abstimmungen"', markup)
                self.assertNotIn('data-feature="votes"', markup)

    def test_pulse_page_carries_no_attention_ranking(self) -> None:
        # The per-item Aufmerksamkeitsranking cards were retired from puls.html:
        # the dossier page already ranks the same items. Neither Baustein state
        # may bring the section, the validation-warning banner that used to live
        # inside it, or the retired Themenbewegung anchor back; the page actions
        # are the Wochenvergleich and the newest protocol of the week.
        sitting = [
            (
                self._protocol("21/84", "5799", "2026-06-12"),
                [self._agenda_item(1, 1, ("SPD",))],
            )
        ]

        for label, features in (("votes off", default_selection()), ("votes on", all_selection())):
            with self.subTest(features=label):
                markup = self._render_pulse(
                    sitting, features=features, warnings=["TOP 1: Redezahl weicht ab"]
                )
                for retired in (
                    "#aufmerksamkeit",
                    "attention-card",
                    "ranking-intro",
                    "Aufmerksamkeitsranking",
                    "Validierungswarnung",
                    "#bewegung",
                    "Protokolldossier",
                ):
                    self.assertNotIn(retired, markup)
                self.assertIn('href="#wochenvergleich"', markup)
                self.assertIn(
                    'href="protocols/plenarprotokoll-21-84.html">Neuestes Protokoll</a>', markup
                )

    def test_header_is_the_week_identity(self) -> None:
        # The page header names the sitting week, not one sitting: eyebrow, h1,
        # one chip per sitting, the facts sentence and the two actions. The
        # former hero's identity line, fact tiles and raw-source links are gone
        # (the dossier carries them).
        protocol = self._protocol("21/84", "5799", "2026-06-12")
        protocol["verteildatum"] = "2026-06-15"
        protocol["xml_url"] = "https://dserver.bundestag.de/btp/21/21084.xml"
        protocol["pdf_url"] = "https://dserver.bundestag.de/btp/21/21084.pdf"
        markup = self._render_pulse([(protocol, [self._agenda_item(1, 1, ("SPD",))])])
        header = re.search(r'<header class="page-header">(.*?)</header>', markup, re.S).group(1)

        # _render_pulse builds on 2026-09-15, fourteen ISO weeks after KW 24:
        # the stale-archive state, whose age stands in the flag after the h1.
        self.assertIn('<span class="eyebrow">Wochenübersicht</span>', header)
        self.assertIn("<h1>Was der Bundestag in KW 24/2026 verhandelt hat</h1>", header)
        self.assertIn(
            '<a href="protocols/plenarprotokoll-21-84.html"><time datetime="2026-06-12">Fr 12.06.</time> · 21/84</a>',
            header,
        )
        self.assertIn('<p class="stale-flag">Nicht aktuell: letzte Woche mit Dossier vor 14 Wochen</p>', header)
        self.assertIn(
            '<p class="week-facts">1 Rede in 1 Tagesordnungspunkt · 1 Sitzung, '
            'letztes Protokoll 21/84 verteilt am <time datetime="2026-06-15">15.06.2026</time> · '
            'Auswertung vom <time datetime="2026-09-15">15.09.2026</time>',
            header,
        )
        self.assertIn('<a href="#wochenvergleich">Wochenvergleich</a>', header)
        self.assertIn('<a href="protocols/plenarprotokoll-21-84.html">Neuestes Protokoll</a>', header)
        for retired in ("BT-PlPr", "Sitzung vom", "metric-grid", "Drucksachen", "21084.xml", "Erzeugtes JSON", "lede-sources"):
            self.assertNotIn(retired, markup, msg=retired)
        self.assertNotIn("source-panel", markup)
        self.assertNotIn("Datenbank erkunden", markup)

    def test_header_falls_back_to_the_sitting_date_without_verteildatum(self) -> None:
        # Cached protocols from older builds can lack verteildatum and the
        # source URLs. The old panel rendered the links as href="" -- a link
        # back to puls.html itself -- and a dangling "verteilt am".
        markup = self._render_pulse(
            [(self._protocol("21/84", "5799", "2026-06-12"), [self._agenda_item(1, 1, ("SPD",))])]
        )
        header = re.search(r'<header class="page-header">(.*?)</header>', markup, re.S).group(1)

        self.assertNotIn('href=""', markup)
        self.assertIn('letztes Protokoll 21/84 vom <time datetime="2026-06-12">12.06.2026</time>', header)
        self.assertNotIn("verteilt am", header)

    def test_retired_hero_blocks_are_gone(self) -> None:
        # The hero card, the fact tiles, the "Quellen" row, the Themenbewegung
        # card and the per-sitting votes panel were dissolved into the radar and
        # the Wochenvergleich band. None of their markup or copy may survive.
        sitting = [(self._protocol("21/84", "5799", "2026-06-12"), [self._agenda_item(1, 1, ("SPD",))])]
        markup = self._render_pulse(sitting, features=all_selection())
        for retired in (
            "pulse-feature ",
            "feature-grid",
            "feature-microgrid",
            "radar-hero",
            "latest-panel",
            "pulse-lede",
            "lede-",
            "Themenbewegung",
            "Was nach vorne r",
            "Zusammenfassung der aktuellsten Sitzung",
            "Abstimmungsverschiebung",
            "Wo Stimmen das Bild ver",
            "Aktueller Lageblick",
            "Belege zum Schwerpunkt",
            "sobald gen",
        ):
            self.assertNotIn(retired, markup, msg=retired)
        self.assertIn('<section class="radar" aria-labelledby="radar-h2">', markup)
        self.assertIn('id="wochenvergleich"', markup)

    def test_radar_hrefs_resolve_in_the_generated_dossier(self) -> None:
        # Every radar href (title, footer link, trace, receipts) has to land on
        # a real anchor in the dossier page this same build wrote. A receipt
        # whose speech is not in the item's speaker list degrades to a span.
        protocol = self._protocol("21/84", "5799", "2026-06-12")
        items = [
            self._agenda_item(1, 3, ("SPD", "CDU/CSU", "AfD")),
            self._agenda_item(2, 2, ("AfD", "SPD")),
            self._agenda_item(3, 1, ("SPD",)),
        ]
        for item in items:
            for n, speech in enumerate(item["xml_speakers"], start=1):
                speech["rede_id"] = f"ID{item['index']}0{n}"
                speech["speaker"]["display_name"] = f"Person {n}"
        items[0]["llm_summary"] = {
            "text": "Kurz gesagt.",
            "source_chunks": [
                {"id": "R-1", "rede_id": "ID101", "source_page": {"page": "100"}},
                {"id": "R-9", "rede_id": "NOPE", "source_page": {"page": "101"}},
            ],
        }

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            # Written through write_report_files() so the dossier page really
            # exists on disk, the way it does in a production build.
            entry = _site_store_fixture.write_report_files(
                report={"protocol": protocol, "validation_summary": {}, "agenda_items": items},
                output_dir=output_dir,
            )

            build_site.render_site(
                output_dir=output_dir,
                database_path=_site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable([entry])),
                protocols=[protocol],
                entries=[entry],
                abg_mps=[],
                mp_lookup={},
                today=date(2026, 9, 15),
            )

            markup = (output_dir / "puls.html").read_text(encoding="utf-8")
            radar = re.search(r'<section class="radar".*?</section>', markup, re.S).group(0)
            hrefs = re.findall(r'href="(protocols/[^"]+)"', radar)
            self.assertEqual(len(re.findall(r'<li class="radar-row"', radar)), 3)
            self.assertIn("protocols/plenarprotokoll-21-84.html#speech-1-ID101", hrefs)
            self.assertIn("<span>R-9 · S. 101</span>", radar)
            self.assertGreaterEqual(len(hrefs), 7)
            for href in hrefs:
                with self.subTest(href=href):
                    page, _, anchor = href.partition("#")
                    target = output_dir / page
                    self.assertTrue(target.exists(), msg=href)
                    self.assertIn(f'id="{anchor}"', target.read_text(encoding="utf-8"), msg=href)

    def test_the_catalog_is_written_newest_first(self) -> None:
        # The DIP API orders by aktualisiert, so a corrected old protocol can arrive
        # ahead of the newest sitting; the cached catalog must still be date-ordered.
        protocols = [
            self._protocol("20/100", "4200", "2023-04-27"),
            self._protocol("21/84", "5799", "2026-06-12"),
            self._protocol("21/9", "5010", "2025-07-10"),
        ]

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            build_site.write_sitting_catalog(output_dir, protocols, full_fetched_at=None, fetched_at="2026-09-15T06:00:00Z")

            catalog = json.loads(
                (output_dir / "data" / "plenarprotokoll-catalog.json").read_text(encoding="utf-8")
            )

        self.assertTrue(catalog["authoritative"])
        self.assertEqual(catalog["fetched_at"], "2026-09-15T06:00:00Z")
        self.assertEqual([item["dokumentnummer"] for item in catalog["protocols"]], ["21/84", "21/9", "20/100"])

    # Value: protects=the deploy can tell a finished build: its mark is the last thing written, and a build the publication
    #   check stops leaves none; fails_when=the mark is written before the pages, or by a build that failed; why_new=TODOS,
    #   "Add atomic/versioned publication promotion"; seam=render_site and the files it leaves
    def test_render_site_marks_a_finished_build_last(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            mark = output_dir / build_site.publication.BUILD_FINISHED
            render = lambda: build_site.render_site(  # noqa: E731
                output_dir=output_dir, database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[self._protocol("21/84", "5799", "2026-06-12")], entries=[], abg_mps=[], mp_lookup={}, today=date(2026, 9, 15))
            with (mock.patch.object(build_site.publication, "validate_publication_directory", side_effect=build_site.publication.PublicationStateError("no")),
                  self.assertRaises(build_site.publication.PublicationStateError)):
                render()
            self.assertFalse(mark.exists())
            render()
            newest = max(path.stat().st_mtime_ns for path in output_dir.rglob("*") if path.is_file() and path != mark)
            self.assertGreaterEqual(mark.stat().st_mtime_ns, newest)

    def test_render_site_never_writes_the_catalog(self) -> None:
        # An offline render holds the cached catalog plus dossier-derived
        # protocols. Rewriting the file from that would make a partial list
        # look authoritative, so only a build that fetched the catalog writes it.
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            path = output_dir / "data" / "plenarprotokoll-catalog.json"
            path.write_text('{"authoritative": true, "protocols": []}', encoding="utf-8")
            build_site.render_site(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[self._protocol("21/84", "5799", "2026-06-12")],
                entries=[],
                abg_mps=[],
                mp_lookup={},
                today=date(2026, 9, 15),
            )
            self.assertEqual(path.read_text(encoding="utf-8"), '{"authoritative": true, "protocols": []}')

    # Value: protects=data/features.json takes DIP's list, the Dossiers and the exclusions from the store, sittings of one day
    #   stand by number, and the Quellen page names the store's newest Sitzung; fails_when=render_site hands on the caller's protocols,
    #   drops the exclusions or this run's failures, DIP's id decides the order, or the Stand line names no or another Sitzung; why_new=the
    #   manifest's own test passes hand-made numbers (A4 slice 8); seam=render_site, data/features.json and sources.html
    def test_the_written_manifest_lists_the_sittings_of_the_store(self) -> None:
        listed_protocols = [self._protocol("21/84", "5", "2026-06-12"), self._protocol("21/83", "9", "2026-06-12"),
                            self._protocol("21/82", "1", "2026-06-12"), self._protocol("18/20", "3", "2014-03-13")]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            entries = _site_store_fixture.persistable([self._entry(output_dir, listed_protocols[0])])
            store = _site_store_fixture.build_site_store(
                output_dir, entries, catalog=_site_store_fixture.dip_list(listed_protocols[::-1]),
                exclusions=build_site.exclusion_rows([{"document_number": "18/20", "date": "2014-03-13", "reason": "source_defect", "reason_detail": "D"}]))
            build_site.render_site(
                output_dir=output_dir, database_path=store, entries=entries, abg_mps=[], mp_lookup={}, today=date(2026, 9, 15),
                protocols=[{**listed_protocols[2], "dossier_failure_reasons": ["source_unavailable"]}])
            domains = json.loads((output_dir / "data" / "features.json").read_text(encoding="utf-8"))["domains"]
            (stand,) = Page((output_dir / "sources.html").read_text(encoding="utf-8")).select('[data-component="stand"]')
        self.assertEqual(stand.text(), "lokaler Build · neueste Sitzung 21/84 vom 12.06.2026")
        self.assertEqual(
            [(item["document_number"], item["presentation_state"], item["failure_reasons"]) for item in domains["dossiers"]["items"]],
            [("21/84", "ready", []), ("21/83", "not_requested", []), ("21/82", "unavailable", ["source_unavailable"]),
             ("18/20", "unavailable", ["excluded"])])
        self.assertEqual((domains["catalog"]["records"], domains["dossiers"]["records"]), (4, 1))

    def test_entry_sort_key_tolerates_incomplete_reports(self) -> None:
        # A truncated or hand-edited dossier JSON must sort last, not crash the build.
        complete = {"report": {"protocol": self._protocol("21/84", "5799", "2026-06-12")}}
        self.assertEqual(build_site.entry_sort_key(complete), ("2026-06-12", "5799"))

        for label, entry in (
            ("no report", {"slug": "21-84"}),
            ("null report", {"report": None}),
            ("no protocol", {"report": {"agenda_items": []}}),
            ("null protocol", {"report": {"protocol": None}}),
            ("no datum", {"report": {"protocol": {"id": "5799"}}}),
        ):
            with self.subTest(entry=label):
                key = build_site.entry_sort_key(entry)
                self.assertEqual(key[0], "")
                self.assertLess(key, build_site.entry_sort_key(complete))

    def test_reduced_enrichment_selection_still_publishes_addon_pages(self) -> None:
        protocol = self._protocol("21/84", "5799", "2026-06-12")
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            build_site.render_site(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[protocol],
                entries=[self._entry(output_dir, protocol)],
                abg_mps=[],
                mp_lookup={},
                features=default_selection(),
                today=date(2026, 9, 15),
            )
            self.assertTrue((output_dir / "bills" / "index.html").exists())
            self.assertTrue((output_dir / "abgeordnete" / "index.html").exists())
            # render_site() pins publication_selection() regardless of the
            # features argument passed in (see the comment at its top), so the
            # votes archive - like bills and abgeordnete - is always written,
            # not gated by the reduced default_selection() passed here.
            self.assertTrue((output_dir / "votes" / "index.html").exists())
            self.assertIn("keine SQLite-Datei exportiert", (output_dir / "database.html").read_text(encoding="utf-8"))
            rendered = "\n".join(path.read_text(encoding="utf-8") for path in output_dir.rglob("*.html"))
            self.assertIn('href="bills/index.html"', rendered)
            self.assertNotIn('data-feature=', rendered)

    def test_later_reduced_enrichment_render_keeps_addon_pages(self) -> None:
        protocol = self._protocol("21/84", "5799", "2026-06-12")
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            kwargs = dict(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[protocol],
                entries=[self._entry(output_dir, protocol)],
                abg_mps=[],
                mp_lookup={},
            )
            build_site.render_site(**kwargs, features=all_selection(), today=date(2026, 9, 15))
            self.assertTrue((output_dir / "bills" / "index.html").exists())
            self.assertTrue((output_dir / "abgeordnete" / "index.html").exists())
            stale_bill = output_dir / "bills" / "bill-removed.html"
            stale_mp = output_dir / "abgeordnete" / "999.html"
            stale_bill.write_text("stale", encoding="utf-8")
            stale_mp.write_text("stale", encoding="utf-8")
            build_site.render_site(**kwargs, features=default_selection(), today=date(2026, 9, 15))
            self.assertTrue((output_dir / "bills" / "index.html").exists())
            self.assertTrue((output_dir / "abgeordnete" / "index.html").exists())
            self.assertTrue((output_dir / "data" / "bills.json").exists())
            self.assertTrue((output_dir / "data" / "abgeordnete.json").exists())
            self.assertFalse(stale_bill.exists())
            self.assertFalse(stale_mp.exists())

    def test_schema_v2_manifest_and_fixed_presentation_are_written_everywhere(self) -> None:
        protocol = self._protocol("21/84", "5799", "2026-06-12")
        selection = all_selection()
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._output_dir(tmp)
            build_site.render_site(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[protocol],
                entries=[],
                abg_mps=[],
                mp_lookup={},
                features=selection,
                today=date(2026, 9, 15),
            )
            manifest = json.loads((output_dir / "data" / "features.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema_version"], 2)
            self.assertEqual(manifest["presentation"], {"mode": "fixed", "ai_summary_default": "expanded"})
            self.assertEqual(
                set(manifest["domains"]),
                {"catalog", "dossiers", "votes", "profiles", "roster", "bills", "summaries"},
            )
            for page in output_dir.rglob("*.html"):
                markup = page.read_text(encoding="utf-8")
                self.assertNotIn("open-parlament-features", markup, msg=str(page))
                self.assertNotIn("data-feature", markup, msg=str(page))
                self.assertNotIn("settings-toggle", markup, msg=str(page))

    def test_mp_pages_render_separate_roster_and_profile_provenance(self) -> None:
        markup = abgeordnete.index_page(
            [],
            {
                "roster": {"acquisition_state": "not_requested"},
                "profiles": {"acquisition_state": "failed"},
            },
        )
        self.assertIn("Der vollständige Abgeordnetenkader wurde nicht abgerufen", markup)
        # The lists hold nothing from abgeordnetenwatch.de; a person's page links the profile.
        self.assertNotIn("abgeordnetenwatch", markup)
        person = abgeordnete.person_page({"id": "p", "name": "Ada"}, publication_domains={"profiles": {"acquisition_state": "failed"}})
        self.assertIn("Die Profile auf abgeordnetenwatch.de konnten nicht abgerufen werden.", person)

    # Value: protects=the list shows and finds each MdB's Mandat of the Wahlperiode it is about, and says why one is missing; fails_when=an
    #   MdB who came back after the Stand is listed with the Wahlkreis of an earlier Wahlperiode, a former one is found by a Wahlkreis
    #   their row does not show, or the source stays abgeordnetenwatch.de; why_new=schema 28; seam=index_page
    def test_the_list_shows_how_each_current_mandat_was_won(self) -> None:
        def person(key: str, wahlperiode: int | None, membership: str = "current") -> dict[str, Any]:
            mandate = {"wahlperiode": wahlperiode, "mandatsart": "Landesliste", "wahlkreis_nummer": 86, "wahlkreis_name": "Aachen I",
                       "wahlkreis_land": "NW", "landesliste": "NW"}
            return {"id": key, "name": f"Ada {key}", "party": "SPD", "speech_count": 1, "membership": membership, "mandates_stand": "2026-04-29T08:03:03+00:00",
                    "membership_basis": {"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}, "mandates": [mandate] if wahlperiode else None}

        def rows(*mps: dict[str, Any]) -> tuple[str, dict[str, tuple[str, str]]]:
            page = abgeordnete.index_page(mps)
            return " ".join(re.sub(r"<[^>]+>", " ", page).split()), {
                re.search(r"Ada (\w+)</a>", row).group(1): (re.search(r'data-search="([^"]*)"', row).group(1), " ".join(re.sub(r"<[^>]+>", " ", row).split()))
                for row in re.findall(r"<tr [^>]*data-search.*?</tr>", page, re.S)}

        words, found = rows(person("heute", 21), person("zurueck", 19), person("neu", None), person("frueher", 19, "former"))
        self.assertEqual(found["heute"][0], "ada heute spd wahlkreis 86 aachen i nordrhein-westfalen")
        self.assertIn("Landesliste Nordrhein-Westfalen, angetreten im Wahlkreis 86 Aachen I", found["heute"][1])
        for key in ("zurueck", "neu"):
            self.assertEqual(found[key][0], f"ada {key} spd")
            self.assertIn("nicht erfasst", found[key][1])
        self.assertEqual(found["frueher"][0], "ada frueher spd")
        self.assertIn("Wahlkreis und Landesliste stehen nur bei Abgeordneten, die in den MdB-Stammdaten (Stand 29.04.2026) mit einem Mandat der 21. Wahlperiode eingetragen sind.", words)
        self.assertIn("Wahlkreis und Landesliste aus den MdB-Stammdaten des Deutschen Bundestages", words)
        self.assertIn("Nach Name, Wahlkreis oder Bundesland suchen", words)
        self.assertNotIn("stehen nur bei", rows(person("heute", 21))[0])
        self.assertNotIn("Wahlkreis", rows(person("neu", None))[0])

    # Value: protects=who sits today is shown as an Abgeordnete, a minister DIP does not call MdB too, with the Sprechrolle beside the Fraktion; who left is a former member with the last Fraktion; anyone else who spoke is a Redner with the Sprechrolle they spoke in, the Fraktion stays visible when the protocols record a Mandat, and a page kept by registry evidence alone claims no Rede; fails_when=the page or a list goes by is_mdb, a roster-less build hides every MdB's Fraktion, an orphan page says "Redner", or somebody stands in two lists or in none; why_new=Merz stood among the other Redner and Habeck among the current MdBs (2026-12-20); seam=none
    def test_each_person_is_shown_as_what_they_are_today(self) -> None:
        basis = {"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}

        def person(key: str, name: str, party: str | None, membership: str | None, speeches: int, **extra: Any) -> dict[str, Any]:
            return {"speeches": [], "votes": [], "vote_tally": {}, "contribution_counts": {}, "contribution_count": 0, "sprechrollen": [],
                    "is_mdb": False, "mandat_in_protocols": False, "id": key, "name": name, "party": party, "membership": membership,
                    "membership_basis": basis, "mandate_wahlperioden": [], "speech_count": speeches, **extra}

        mdb = person("p1", "Ada Example", "SPD", "current", 3, is_mdb=True, mandat_in_protocols=True)
        minister = person("p6", "Fritz Kanzler", "CDU/CSU", "current", 9, sprechrollen=["Bundesregierung"], mandat_in_protocols=True)
        left = person("p7", "Robert Weg", "fraktionslos", "former", 4, is_mdb=True, roster_wahlperioden=[20, 21], mandate_wahlperioden=[20],
                      sprechrollen=["Bundesregierung"], mandat_in_protocols=True)
        guest = person("p2", "Bea Minister", None, None, 5, sprechrollen=["Bundesregierung"])
        spoke_as_mdb = person("p3", "Cem Protokoll", "CDU/CSU", None, 2, mandat_in_protocols=True)
        orphan = person("p4", "Dora Land", None, None, 0, has_page=True)
        answers_only = person("p5", "Emil Antwort", None, None, 0, contribution_count=2, sprechrollen=["Bundesregierung"])

        def page(mp: dict[str, Any]) -> str:
            return abgeordnete.person_page(mp)

        def line(mp: dict[str, Any]) -> str:
            return parse_page(page(mp)).one("p", class_="person-line").text()

        self.assertEqual(line(mdb), "SPD")
        self.assertEqual(line(minister), "CDU/CSU · Sprechrolle Bundesregierung")
        self.assertNotIn("#weitere-redner", page(minister))
        self.assertEqual(line(left), "Früheres Mitglied des Bundestages · zuletzt fraktionslos · Sprechrolle Bundesregierung")
        self.assertIn('href="../abgeordnete/index.html#fruehere-abgeordnete"', page(left))
        self.assertEqual(line(guest), "Redner · Bundesregierung")
        self.assertIn('href="../abgeordnete/index.html#weitere-redner"', page(guest))
        # Without anything that says who sits today the protocols still give the Fraktion.
        self.assertEqual(line(spoke_as_mdb), "Redner · Mitglied des Bundestages laut Plenarprotokoll · Fraktion CDU/CSU")
        self.assertEqual(line(orphan), "Keine Reden erfasst")
        self.assertNotIn("Redner", page(orphan))

        index = abgeordnete.index_page([mdb, minister, left, guest, spoke_as_mdb, orphan, answers_only])
        current, rest = index.split('id="fruehere-abgeordnete"', 1)
        former, redner = rest.split('id="weitere-redner"', 1)
        # Most Reden first, then Beiträge only; a page kept by registry evidence alone gets no row.
        self.assertEqual([re.findall(r'<a href="(p\d)\.html">', part) for part in (current, former, redner)],
                         [["p1", "p6"], ["p7"], ["p2", "p3", "p5"]])
        # The controls come first, then what the counts rest on, then the lists.
        parts = [child for child in parse_page(index).one("main").children if not isinstance(child, str)]
        self.assertEqual([" ".join(sorted(part.classes)) or part.tag for part in parts],
                         ["page-head", "prose", "filters", "noscript", "result-count", "note", "div"])
        self.assertTrue(parts[5].text().startswith("Geordnet nach der Zahl der Reden (insgesamt 12, von 2 der 2 Abgeordneten). "), parts[5].text())
        # Each list by its own number, and the way to it: one sum of all three said nothing about any.
        counted = parse_page(index).one("p", class_="result-count")
        self.assertEqual(counted.text(), "Abgeordnete: 2 · Frühere Abgeordnete: 1 · Weitere Rednerinnen und Redner: 3")
        self.assertEqual([link["href"] for link in counted.all("a")], ["#fruehere-abgeordnete", "#weitere-redner"])
        self.assertEqual([button.text() for button in parse_page(index).all("button", class_="ctl")], ["CDU/CSU (1)", "SPD (1)"])
        self.assertIn("<td>20</td>", former)
        self.assertIn("<td>Mitglied des Bundestages laut Plenarprotokoll</td>", redner)
        # The anchor exists even when nobody spoke outside the list.
        empty = abgeordnete.index_page([mdb])
        self.assertIn('id="weitere-redner"', empty)
        self.assertIn("sprach niemand außerhalb der Liste", empty)

    # Value: protects=the list says what it was read from and from which day, and each sentence holds for the rows it covers: the roll call's day, the Stand and DIP before the first one, DIP alone; the number of Fraktionen leaves out "fraktionslos" and a Gruppe; the note on a missing roster stays off a list that did not need it; fails_when=the page names a source it did not use, calls a list current without its day, or a second Personenseite of a listed MdB stands under "in keiner der Listen oben", the third table denies a Mandat to a person whose row says "Mitglied des Bundestages", or the page claims every former MdB is listed; why_new=the page said "laut DIP-Personendaten" over a list without Merz, 16 rows of the third table belong to somebody listed above, and Thomas Jepsen, an MdB of 2017 who never spoke or voted, is in no list; seam=none
    def test_the_abgeordnete_list_names_its_source_and_day(self) -> None:
        def index(basis: dict[str, Any] | None, *parties: str, **fields: Any) -> str:
            mps = [{"id": f"p{number}", "name": f"Ada {number}", "party": party, "speech_count": 1, "membership": "current",
                    "membership_basis": basis, **fields} for number, party in enumerate(parties)]
            page = abgeordnete.index_page(mps, {"roster": {"acquisition_state": "not_requested"}})
            return " ".join(re.sub(r"<[^>]+>", " ", page.split("<body>", 1)[1]).split())

        listed = index({"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}, "SPD", "SPD", "AfD", "fraktionslos", "Gruppe BSW",
                       votes=[{"vote_id": "1"}], mandates=[{"wahlperiode": 20}])
        self.assertIn("Die Mitglieder des Bundestages, die auf der Liste der namentlichen Abstimmung vom 11.12.2026 stehen. "
                      "Spätere Ein- und Austritte sind noch nicht berücksichtigt.", listed)
        self.assertIn("Als Fraktion steht die letzte bekannte Zugehörigkeit oder „fraktionslos“.", listed)
        self.assertIn("Mitgliedschaft und Fraktion aus den namentlichen Abstimmungen auf bundestag.de und den MdB-Stammdaten des Deutschen Bundestages", listed)
        self.assertNotIn("Abgeordnetenkader", listed)
        self.assertNotIn("bis auf Weiteres", listed)
        self.assertIn("Druckt das Plenarprotokoll zu einer Rede keine oder eine andere Redner-ID, kann hier eine weitere Seite", listed)

        # Where nothing says whether a Mandat lasts, the row reads "Mitglied des Bundestages" and the text above it must allow for that.
        unsure = index({"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}, "SPD", membership=None, mandat_in_protocols=True)
        third = unsure[unsure.index("Weitere Rednerinnen und Redner"):]
        self.assertIn("Mitglied des Bundestages laut Plenarprotokoll", third)
        self.assertNotIn("kein Mandat", third)
        self.assertIn("Auch ein Mitglied des Bundestages kann hier stehen, wenn offen ist, ob sein Mandat besteht", third)

        former = index({"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}, "SPD", membership="former", mandate_wahlperioden=[20])
        # What the number leaves out stands beside it, in sight; who is in the list stands in the list.
        limit = "Frühere Abgeordnete ohne erfasste Rede oder Stimme können fehlen."
        self.assertIn(limit, former[:former.index("Frühere Abgeordnete seit der")])
        self.assertIn("Personen, denen ein Mandat seit der 18. Wahlperiode zugeordnet ist und die nicht mehr im Bundestag sitzen.", former)
        self.assertNotIn(limit, listed)

        before = index({"source": "stammdaten", "wahlperiode": 22, "date": "2029-04-29"}, "SPD", mandates=[{"wahlperiode": 20}])
        self.assertIn("laut den MdB-Stammdaten (Stand 29.04.2029) und, wo diese keinen Eintrag haben, laut DIP. "
                      "Für die 22. Wahlperiode liegt noch keine namentliche Abstimmung mit vollständiger Liste vor.", before)
        self.assertNotIn("Abstimmungen auf bundestag.de", before)

        dip = index({"source": "dip", "wahlperiode": 22, "date": None}, "SPD")
        self.assertIn("Die Mitglieder des Bundestages der 22. Wahlperiode laut DIP, einschließlich ausgeschiedener.", dip)
        self.assertIn("Der vollständige Abgeordnetenkader wurde nicht abgerufen", dip)
        self.assertNotIn("Mitgliedschaft und Fraktion aus", dip)
        self.assertNotIn("Die Mitglieder des Bundestages", index(None))

    def test_manifest_preserves_cached_acquisition_times_and_fails_empty_requested_roster(self) -> None:
        previous_time = "2026-08-01T10:00:00Z"
        previous = {
            "domains": {
                "catalog": {"acquired_at": previous_time},
                "dossiers": {"acquired_at": previous_time},
                "roster": {"acquired_at": previous_time},
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            cached = build_site.build_publication_manifest(
                listed=("21/84",),
                dossiers=(),
                entries=[],
                abg_mps=[{"is_mdb": True}],
                bill_count=0,
                acquired={},
                vote_count=0,
                enrichments=EnrichmentSelection(frozenset()),
                summary_mode="reuse",
                acquisition_attempted=False,
                development_output=False,
                previous_manifest=previous,
            )
            self.assertEqual(cached["domains"]["catalog"]["acquired_at"], previous_time)
            self.assertEqual(cached["domains"]["roster"]["acquired_at"], previous_time)

            failed = build_site.build_publication_manifest(
                listed=("21/84",),
                dossiers=(),
                entries=[],
                abg_mps=[],
                bill_count=0,
                acquired={},
                vote_count=0,
                enrichments=EnrichmentSelection(frozenset({"mp-roster"})),
                summary_mode="reuse",
                acquisition_attempted=True,
                development_output=False,
            )
            self.assertEqual(failed["domains"]["roster"]["acquisition_state"], "failed")
            self.assertEqual(failed["domains"]["roster"]["failure_reasons"], ["empty_required_dataset"])

    # Value: protects=the manifest's list of Sitzungen says of each what the store holds: a Dossier, kept out whole, or none
    #   yet, and what this run tried and failed to fetch; fails_when=a stored sitting reads as not requested, an excluded
    #   one loses its reason or shows an older failure instead, or a failed fetch hides behind "not requested"; why_new=the list came from the catalog file
    #   and the reports (A4 slice 8); seam=build_publication_manifest
    def test_the_manifest_lists_every_sitting_with_what_the_store_holds(self) -> None:
        domains = build_site.build_publication_manifest(
            listed=("21/4", "21/3", "21/2", "18/20"), dossiers=("21/3",), entries=[], excluded=("18/20",),
            failures={"21/2": ("source_unavailable",), "18/20": ("source_unavailable",)},
            abg_mps=[], bill_count=0, acquired={}, vote_count=0, enrichments=None, summary_mode="off", acquisition_attempted=False, development_output=False,
        )["domains"]
        self.assertEqual(
            [(item["document_number"], item["presentation_state"], item["failure_reasons"], item["page_path"]) for item in domains["dossiers"]["items"]],
            [("21/4", "not_requested", [], None), ("21/3", "ready", [], "protocols/plenarprotokoll-21-3.html"),
             ("21/2", "unavailable", ["source_unavailable"], None), ("18/20", "unavailable", ["excluded"], None)])
        self.assertEqual([item["report_path"] for item in domains["dossiers"]["items"]], [None, "data/plenarprotokoll-21-3.json", None, None])
        self.assertEqual((domains["catalog"]["records"], domains["dossiers"]["records"]), (4, 1))


class PeriodOrderTests(unittest.TestCase):
    """Wahlperiode buckets are keyed by string, so they need a numeric sort."""

    @staticmethod
    def _protocol(wahlperiode: int | None, number: int) -> dict[str, Any]:
        protocol: dict[str, Any] = {
            "id": f"{number}",
            "dokumentnummer": f"{wahlperiode or 0}/{number}",
            "datum": "2026-06-12",
            "titel": f"Protokoll {number}",
        }
        if wahlperiode is not None:
            protocol["wahlperiode"] = wahlperiode
        return protocol

    def test_period_sort_key_puts_the_newest_period_first_and_the_fallback_last(self) -> None:
        periods = ["9", "21", "1", "unbekannt", "10", "2"]
        self.assertEqual(
            sorted(periods, key=sitzungen.period_sort_key),
            ["21", "10", "9", "2", "1", "unbekannt"],
        )


class OverviewPageTests(unittest.TestCase):
    """overview.html: the Sitzungen by Wahlperiode, the filter, the search and the excluded sittings."""

    @staticmethod
    def _page(numbers: list[str], *, excluded: Any = ()) -> Page:
        """overview.html with one Sitzung per number, in the given order."""
        return Page(overview([sitting(number) for number in numbers], exclusions=excluded))

    @staticmethod
    def _groups(page: Page) -> list[tuple[str, str, list[str]]]:
        """(Wahlperiode, heading, row titles) of every group, in page order."""
        return [(group.attrs["data-wahlperiode"], group.select("h2")[0].text(), [title.text() for title in group.select("h3")])
                for group in page.select("section[data-wahlperiode]")]

    # Value: protects=a reader finds every Sitzung once, under its own Wahlperiode, newest period first; fails_when=periods sort as text (9 above 21), a number without a Wahlperiode loses its row or leads the page, or grouping reorders the rows; why_new=TODOS.md "Split or filter overview.html by Wahlperiode"; seam=none
    def test_sittings_stand_once_each_under_their_wahlperiode_newest_first(self) -> None:
        page = self._page(["9/3", "21/84", "ohne Nummer", "21/83", "9/4", "21/85"])
        self.assertEqual(self._groups(page), [
            ("21", "21. Wahlperiode", ["Sitzung 21/84", "Sitzung 21/83", "Sitzung 21/85"]),
            ("9", "9. Wahlperiode", ["Sitzung 9/3", "Sitzung 9/4"]),
            ("unbekannt", "Wahlperiode unbekannt", ["Sitzung ohne Nummer"]),
        ])
        self.assertEqual(len(page.select("li[data-sitting]")), 6)

    # Value: protects=a row says when the sitting was, what it holds and which items had the most Reden, in German; fails_when=an ISO
    #   date, "1 Reden" or an item without a Rede among the busiest is printed; why_new=170 items without a Rede stood there; seam=page
    def test_a_sitting_says_what_it_holds_in_german(self) -> None:
        row = Page(overview([sitting(
            "21/84", items=[("TOP 1", "Haushalt", 3), ("TOP 2", "Rente", 1), ("TOP 3", "Ohne Aussprache", 0)],
            document_count=1200, distributed="2026-06-15")], warnings={"21/84": 1})).select("li[data-sitting]")[0]
        self.assertEqual(row.text(), (
            "12.06.2026 Sitzung 21/84 Haushalt 3 Reden Rente 1 Rede 3 Tagesordnungspunkte · 4 Reden · 1.200 Drucksachen · "
            "Protokoll verteilt am 15.06.2026 · 1 Warnung bei der Auswertung"))
        self.assertNotIn("Ohne Aussprache", row.text())
        self.assertEqual(row.links(), ["protocols/plenarprotokoll-21-84.html"])

    # Value: protects=the page promises no more topics than a row shows; fails_when=it says three stand under every sitting;
    #   why_new=122 of the 813 sittings have fewer than three items with a Rede; seam=page
    def test_the_page_promises_at_most_three_topics(self) -> None:
        page = Page(overview([sitting("21/84", items=[("TOP 1", "Haushalt", 3)])]))
        self.assertEqual(len(page.select("ul.topics")[0].select("li")), 1)
        self.assertIn("bis zu drei Tagesordnungspunkte mit den meisten Reden", page.select("main")[0].text())

    # Value: protects=a sitting without a date or without a Rede reads as such; fails_when=an empty <time> or an empty list of topics is
    #   printed; why_new=four of the 813 sittings hold no Rede; seam=page
    def test_a_sitting_without_a_date_or_a_rede_says_so(self) -> None:
        row = Page(overview([sitting("21/84", None, items=[("TOP 1", "Eid", 0)])])).select("li[data-sitting]")[0]
        self.assertEqual(row.text(), "ohne Datum Sitzung 21/84 1 Tagesordnungspunkt · 0 Reden · 0 Drucksachen")
        self.assertEqual(row.select("ul"), [])
        self.assertEqual(row.attrs["data-sitting"], "Sitzung 21/84")

    # Value: protects=the page says how many Sitzungen it covers and what DIP lists, each only where it is known; fails_when=a build
    #   without DIP's list calls the Dossiers "DIP's list"; why_new=the tiles gave the list's size either way; seam=page
    def test_the_page_says_what_it_covers(self) -> None:
        rows = [sitting("21/84")]
        gap = coverage_of({"21/84": "2026-06-12"}, {"21/83": "2026-06-11"})
        known = Page(overview(rows, listed=Listed(4741, "21/85", "2026-06-17"), coverage=gap)).select("main")[0].text()
        self.assertIn("Ausgewertet ist 1 von 2 Sitzungen seit der 18. Wahlperiode (nur Sitzungen mit Dossier).", known)
        self.assertIn("Der DIP-Katalog führt 4.741 Sitzungen, die neueste ist 21/85 vom 17.06.2026.", known)
        unknown = Page(overview(rows, listed=None)).select("main")[0].text()
        self.assertIn("Gezählt sind nur Sitzungen mit Dossier.", unknown)
        self.assertNotIn("DIP-Katalog", unknown)

    # Value: protects=every agenda item a row names has a title, once and escaped; fails_when=a blank heading prints nothing, or a label that serves as the title stands there twice; why_new=TODOS.md "Print, titles and Daten", item 1; seam=none
    def test_an_agenda_item_without_a_heading_is_named_by_its_label(self) -> None:
        page = Page(overview([sitting("21/84", items=[("TOP\xa01", "Erste  Beratung", 3), ("Eid <1>", None, 2), (None, " ", 1)])]))
        self.assertEqual([item.text() for item in page.select("ul.topics")[0].select("li")], [
            "Erste Beratung 3 Reden", "Eid <1> 2 Reden", "Tagesordnungspunkt ohne Bezeichnung 1 Rede"])

    # Value: protects=a row names what an item is about, whose Antrag it is and that more was on; fails_when=the line ends before the
    #   subject, after "Beratung des Antrags der Abgeordneten …", is cut inside a word, or an Antrag's wording stands without its Fraktion;
    #   why_new=a cut heading named a procedure and three signatories; seam=page
    def test_a_row_names_the_subject_of_its_three_busiest_items(self) -> None:
        page = Page(overview([sitting("21/84", items=[
            ("TOP 4", "Vierter", 1), ("TOP 3", "Dritter", 2), ("TOP 2", "Zweiter", 4),
            ("TOP 1", "a) Beratung des Antrags der Abgeordneten Karl Muster, Eva Beispiel, weiterer Abgeordneter und der Fraktion der AfD "
                      "Windkraft im Wald " + "und auf dem freien Feld " * 9 + "b) Beratung des Antrags der Fraktion der SPD Anderes", 9)])]))
        self.assertEqual([item.text() for item in page.select("ul.topics")[0].select("li")], [
            "Windkraft im Wald " + "und auf dem freien Feld " * 9 + "9 Reden Beratung des Antrags der Fraktion der AfD und weitere Punkte",
            "Zweiter 4 Reden", "Dritter 2 Reden"])
        self.assertEqual(page.select("ul.topics")[0].attrs["role"], "list")

    # Value: protects=a row never says that Reden were held on a correction note; fails_when=the note "Berichtigung" the XML prints
    #   after a sitting, which the parser keeps as the last item's heading, stands as the subject; why_new=21/28 and 19/113; seam=page
    def test_a_correction_note_is_not_named_as_the_subject(self) -> None:
        page = Page(overview([sitting("21/28", items=[("Einzelplan 30", "Berichtigung", 19)])]))
        self.assertEqual(page.select("ul.topics")[0].select("li")[0].text(), "Einzelplan 30 19 Reden")

    # Value: protects=the search finds a sitting by the title and the date its row prints; fails_when=a row carries less than it
    #   shows; why_new="Sitzung 21/84" found nothing; seam=page; no_claim=what typing does, see tests/sittings_browser_check.js
    def test_a_row_carries_its_title_and_date_for_the_search(self) -> None:
        self.assertEqual(Page(overview([sitting("21/84", "2026-06-02")])).data("data-sitting"), ["Sitzung 21/84 02.06.2026"])

    @staticmethod
    def _buttons(page: Page) -> list[tuple[str, str, str]]:
        """(value, aria-pressed, label) of every filter button, in page order."""
        return [(button.attrs["data-wahlperiode-button"], button.attrs["aria-pressed"], button.text())
                for button in page.select("button[data-wahlperiode-button]")]

    # Value: protects=a filter button's number is the number of rows it leaves, not DIP's catalogue; fails_when=the counts come from the catalogue again, or a Wahlperiode without a Dossier gets a button; why_new=TODOS.md "Split or filter overview.html by Wahlperiode", the old badges counted the catalogue; seam=none; no_claim=what a click does, see tests/sittings_browser_check.js
    def test_filter_buttons_count_the_sittings_shown_not_the_catalogue(self) -> None:
        rows = [sitting(number) for number in ("21/2", "21/1", "20/7", "x")]
        page = Page(overview(rows, listed=listed(rows, extra=4)))
        self.assertEqual(self._buttons(page), [
            ("", "true", "Alle (4)"),
            ("21", "false", "21. (2)"),
            ("20", "false", "20. (1)"),
            ("unbekannt", "false", "Unbekannt (1)"),
        ])
        self.assertEqual(page.select("fieldset")[0].select("legend")[0].text(), "Nach Wahlperiode")
        self.assertEqual([count.text() for count in page.select("p[data-sitting-count]")], ["4 Sitzungen mit Dossier"])

    # Value: protects=counts over 999 read "1.001" on the button and in the count line; fails_when=one of them prints the bare number; why_new=the reference store holds 813; seam=none
    def test_counts_over_999_carry_the_german_thousands_separator(self) -> None:
        page = self._page([f"21/{number}" for number in range(1001)] + ["20/1"])
        self.assertEqual([label for _, _, label in self._buttons(page)], ["Alle (1.002)", "21. (1.001)", "20. (1)"])
        (count,) = page.select("p[data-sitting-count]")
        self.assertEqual(count.text(), "1.002 Sitzungen mit Dossier")

    # Value: protects=a page offers no control that cannot narrow it; fails_when=one Wahlperiode gets a lone button, or one Sitzung a search; why_new=demo and small local builds hold one Wahlperiode; seam=none
    def test_a_control_stands_only_where_it_can_narrow_the_list(self) -> None:
        for numbers, buttons, searches in ((["21/84"], 0, 0), (["21/84", "21/83"], 0, 1), (["21/84", "20/1"], 3, 1)):
            with self.subTest(numbers=numbers):
                page = self._page(numbers)
                self.assertEqual(len(self._buttons(page)), buttons)
                self.assertEqual(len(page.select("input[data-sitting-search]")), searches)
                self.assertEqual(len(page.select("div.filters")), 1 if searches else 0)
        self.assertEqual(self._page(["21/84"]).select("p[data-sitting-count]")[0].text(), "1 Sitzung mit Dossier")

    # Value: protects=a build without Dossiers says so once and shows no filter and no zero count; fails_when=it offers "Alle (0)" or "0 Sitzungen mit Dossier"; why_new=the count line is new; seam=none
    def test_no_dossiers_leave_a_gap_without_filter_or_count(self) -> None:
        page = Page(overview([], listed=listed([sitting("21/84")])))
        self.assertIn("In diesem Build gibt es noch keine Sitzung mit Dossier.", page.text())
        self.assertEqual((self._buttons(page), page.select("p[data-sitting-count]"), self._groups(page)), ([], [], []))
        self.assertNotIn("0 Sitzungen", page.text())

    # Value: protects=without JavaScript every sitting shows; fails_when=a row or group is written hidden; why_new=the filter needs a script; seam=none; no_claim=the rendered result, see tests/sittings_browser_check.js
    def test_no_sitting_is_hidden_in_the_markup(self) -> None:
        page = self._page(["21/84", "20/1"], excluded=[self._exclusion("18/20")])
        self.assertEqual([element.text() for element in page.select("[hidden]")], [
            "Keine Treffer Keine Sitzung mit Dossier passt zu dieser Auswahl. Auswahl aufheben"])

    @staticmethod
    def _exclusion(number: str, **values: Any) -> dict[str, Any]:
        return {"document_number": number, "date": "2014-03-13", "reason": "source_defect", "reason_detail": f"Grund zu {number}.", **values}

    @staticmethod
    def _excluded(page: Page) -> tuple[str, str, list[str]]:
        """(summary, text before the rows, one text per row) of the excluded list."""
        (details,) = page.select("details[data-excluded-sittings]")
        return details.select("summary")[0].text(), details.select("p")[0].text(), [row.text() for row in details.select("li")]

    # Value: protects=a reader sees which sittings the record leaves out, when they were and why, as escaped text; fails_when=an entry, its reason or its detail is missing, or markup in a hand-edited record reaches the page; why_new=TODOS.md "Sitzungen lists its left-out sittings without the <details> DESIGN.md prescribes"; seam=none
    def test_every_excluded_sitting_is_listed_with_number_date_and_reason_newest_first(self) -> None:
        page = self._page(["21/84"], excluded=[
            self._exclusion("9/20", date="1981-02-03"),
            self._exclusion("18/3", reason="awaiting_rule"),
            self._exclusion("18/20", reason_detail="Kein <XML> & kein PDF."),
        ])
        self.assertEqual(self._excluded(page), (
            "3 ausgeschlossene Sitzungen (alle Wahlperioden)",
            "Diese Sitzungen stehen nicht im Datenbestand. Andere Sitzungen ohne Dossier, etwa aus früheren Wahlperioden oder noch nicht "
            "abgerufene, sind hier nicht aufgeführt.",
            [
                "13.03.2014 Sitzung 18/20 Fehler der Quelle, der die ganze Sitzung betrifft Kein <XML> & kein PDF.",
                "13.03.2014 Sitzung 18/3 Wartet auf eine vom Eigentümer bestätigte Parserregel Grund zu 18/3.",
                "03.02.1981 Sitzung 9/20 Fehler der Quelle, der die ganze Sitzung betrifft Grund zu 9/20.",
            ],
        ))

    # Value: protects=the singular reads as German; fails_when=one entry reads "1 ausgeschlossene Sitzungen" or "Diese Sitzungen stehen"; why_new=the reference store holds exactly one; seam=none
    def test_one_excluded_sitting_reads_in_the_singular(self) -> None:
        summary, intro, rows = self._excluded(self._page(["21/84"], excluded=[self._exclusion("18/20")]))
        self.assertEqual(summary, "1 ausgeschlossene Sitzung (alle Wahlperioden)")
        self.assertTrue(intro.startswith("Diese Sitzung steht nicht im Datenbestand. Andere Sitzungen ohne Dossier"), intro)
        self.assertEqual(len(rows), 1)

    # Value: protects=an excluded sitting without a usable date (the store holds NULL) says so; fails_when=an empty <time> or
    #   "None" is printed; why_new=the record's date is hand-edited; seam=sitzungen.page
    def test_an_excluded_sitting_without_a_date_says_so(self) -> None:
        page = self._page(["21/84"], excluded=[self._exclusion("18/20", date=None)])
        (row,) = self._excluded(page)[2]
        self.assertTrue(row.startswith("ohne Datum Sitzung 18/20 "), row)

    # Value: protects=a page without exclusions claims nothing about completeness; fails_when=an empty list, its summary or a "nothing is missing" sentence is written; why_new=DIP sittings without a Dossier exist all the same; seam=none
    def test_without_exclusions_the_page_is_silent_about_them(self) -> None:
        page = self._page(["21/84"])
        self.assertEqual(page.select("details"), [])
        self.assertNotIn("ausgeschlossen", page.text())
        self.assertNotIn("Datenbestand", page.text())

    # Value: protects=the gaps are listed even where no Dossier is, and above the rows where there are some; fails_when=the list hangs on the rows or moves below 800 of them; why_new=new list; seam=none
    def test_the_excluded_list_stands_above_the_groups_and_without_dossiers_too(self) -> None:
        exclusion = [self._exclusion("18/20")]
        markup = overview([sitting("21/84"), sitting("20/1")], exclusions=exclusion)
        order = [markup.index(part) for part in ("data-wahlperiode-button=", "data-sitting-count", "data-excluded-sittings", "data-wahlperiode=")]
        self.assertEqual(order, sorted(order))
        empty = self._page([], excluded=exclusion)
        self.assertEqual(len(self._excluded(empty)[2]), 1)
        self.assertIn("In diesem Build gibt es noch keine Sitzung mit Dossier.", empty.text())

    # Value: protects=the published page lists the exclusions the store holds, and nothing when it holds none; fails_when=render_site stops handing the record to the page; why_new=sitzungen.page alone cannot show the wiring; seam=none
    # Extended by /gstack-ship test coverage audit.
    # Value: protects=a row says how many warnings its own report carries; fails_when=render_site stops handing them over or keys them by number, not by DIP's id; why_new=the page test hands them over itself; seam=none; no_claim=which warnings the parser raises (hand-written report)
    def test_render_site_lists_the_exclusions_of_the_store(self) -> None:
        protocol = CurrentPulseOrderTests._protocol("21/84", "5799", "2026-06-12")
        for record, expected in (([self._exclusion("18/20")], ["13.03.2014 Sitzung 18/20 Fehler der Quelle, der die ganze Sitzung betrifft Grund zu 18/20."]), (None, None)):
            with self.subTest(record=record), tempfile.TemporaryDirectory() as tmp, mock.patch.object(sys, "stderr", new_callable=io.StringIO):
                output_dir = CurrentPulseOrderTests._output_dir(tmp)
                entries = [CurrentPulseOrderTests._entry(output_dir, protocol)]
                entries[0]["report"]["warnings"] = ["eins", "zwei"]
                _site_store_fixture.build_site_store(
                    output_dir, _site_store_fixture.persistable(entries), exclusions=build_site.exclusion_rows(record or ()))
                build_site.render_site(
                    output_dir=output_dir,
                    database_path=output_dir / "data" / "open-parlament.sqlite",
                    protocols=[protocol],
                    entries=entries,
                    abg_mps=[],
                    mp_lookup={},
                    today=date(2026, 9, 15),
                )
                page = Page((output_dir / "overview.html").read_text(encoding="utf-8"))
                self.assertIn("2 Warnungen bei der Auswertung", page.select("li[data-sitting]")[0].text())
                if expected is None:
                    self.assertEqual(page.select("details"), [])
                else:
                    self.assertEqual(self._excluded(page)[2], expected)


class FeatureArgumentCompatibilityTests(unittest.TestCase):
    @staticmethod
    def _config_args(**overrides: Any) -> SimpleNamespace:
        values = {
            "enrich": [],
            "enable": [],
            "disable": [],
            "features": None,
            "features_file": None,
            "vote_scan_pages": None,
            "no_roster": False,
            "no_abgeordnetenwatch": False,
        }
        values.update(overrides)
        return SimpleNamespace(**values)

    def test_enrichment_precedence_matrix(self) -> None:
        scenarios = (
            # votes is a default, so a replacing config keeps it unless it vetoes it.
            ("local replaces repository", {"repo": ["votes"], "local": ["aw-profiles"]}, {}, {"aw-profiles", "votes"}),
            ("explicit file replaces local", {"local": ["votes"], "explicit": ["mp-roster"]}, {}, {"mp-roster", "votes"}),
            (
                "canonical env follows legacy env",
                {},
                {"env": {"OPEN_PARLAMENT_FEATURES": "votes", "OPEN_PARLAMENT_ENRICHMENTS": "aw-profiles"}},
                {"votes", "aw-profiles"},
            ),
            ("canonical CLI supersedes legacy negative", {}, {"args": {"no_roster": True, "enrich": ["mp-roster"]}}, {"mp-roster", "votes"}),
            ("empty local replacement clears repository but not the default", {"repo": ["aw-profiles"], "local": []}, {}, {"votes"}),
            ("config without votes keeps the default", {"local": ["aw-profiles"]}, {}, {"aw-profiles", "votes"}),
            ("a -votes entry in a config vetoes the default", {"local": ["aw-profiles", "-votes"]}, {}, {"aw-profiles"}),
            ("a -votes entry in the environment vetoes the default", {}, {"env": {"OPEN_PARLAMENT_ENRICHMENTS": "-votes"}}, set()),
            ("--no-votes vetoes the default", {}, {"args": {"no_votes": True}}, set()),
            ("--no-votes beats --enrich votes", {}, {"args": {"no_votes": True, "enrich": ["votes"]}}, set()),
            ("--no-votes beats --vote-scan-pages", {}, {"args": {"no_votes": True, "vote_scan_pages": 5}}, set()),
            ("--vote-scan-pages 0 turns votes off", {}, {"args": {"vote_scan_pages": 0}}, set()),
            ("--enrich votes lifts a config veto", {"local": ["-votes"]}, {"args": {"enrich": ["votes"]}}, {"votes"}),
            ("all and duplicates deduplicate", {}, {"args": {"enrich": ["all", "votes"]}}, {"votes", "aw-profiles", "mp-roster", "mdb-stammdaten"}),
        )
        for label, files, inputs, expected in scenarios:
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                if "repo" in files:
                    (root / "features.json").write_text(json.dumps({"enrich": files["repo"]}), encoding="utf-8")
                if "local" in files:
                    (root / "features.local.json").write_text(json.dumps({"enrich": files["local"]}), encoding="utf-8")
                args_values = dict(inputs.get("args") or {})
                if "explicit" in files:
                    explicit = root / "operator.json"
                    explicit.write_text(json.dumps({"enrich": files["explicit"]}), encoding="utf-8")
                    args_values["features_file"] = explicit
                with mock.patch.dict("os.environ", inputs.get("env") or {}, clear=True):
                    selection = build_site.resolve_from_args(
                        self._config_args(**args_values), root=root
                    )
                self.assertEqual(set(selection), expected)
                self.assertTrue(selection.provenance or not files and not inputs)

    def test_legacy_flags_map_with_sparse_namespaces(self) -> None:
        args = SimpleNamespace(no_roster=True, no_abgeordnetenwatch=True, summary_mode="off")
        with tempfile.TemporaryDirectory() as tmp:
            selection = build_site.resolve_from_args(args, root=Path(tmp))
        self.assertNotIn("mp-roster", selection)
        self.assertNotIn("aw-profiles", selection)
        self.assertNotIn("summaries", selection)

    def test_cli_enable_overrides_file_disable_and_cli_disable_wins(self) -> None:
        args = SimpleNamespace(enable=["votes"], disable=["bills"], features=None, features_file=None)
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "features.json").write_text('{"disable":["votes"]}', encoding="utf-8")
            with mock.patch.dict("os.environ", {"OPEN_PARLAMENT_FEATURES": "+bills"}):
                selection = build_site.resolve_from_args(args, root=Path(tmp))
        self.assertIn("votes", selection)
        self.assertNotIn("bills", selection)

    def test_enrich_selects_network_work_without_ui_features(self) -> None:
        args = SimpleNamespace(
            enrich=["votes", "mp-roster"],
            enable=[],
            disable=[],
            features=None,
            features_file=None,
            vote_scan_pages=None,
        )
        with tempfile.TemporaryDirectory() as tmp:
            selection = build_site.resolve_from_args(args, root=Path(tmp))
        build_site.apply_to_args(args, selection)
        self.assertIn("votes", selection)
        self.assertIn("mp-roster", selection)
        self.assertNotIn("bills", selection)
        self.assertEqual(args.vote_scan_pages, 30)
        self.assertFalse(args.no_roster)
        self.assertTrue(args.no_abgeordnetenwatch)

    def test_default_update_acquires_votes_and_nothing_else(self) -> None:
        args = self._config_args(no_votes=False)
        with tempfile.TemporaryDirectory() as tmp:
            selection = build_site.resolve_from_args(args, root=Path(tmp))
        build_site.apply_to_args(args, selection)
        self.assertEqual(set(selection), {"votes"})
        self.assertEqual(args.vote_scan_pages, 30)
        self.assertTrue(args.no_roster)
        self.assertTrue(args.no_abgeordnetenwatch)
        self.assertIn(("add", "votes", "default"), selection.provenance)

    def test_no_votes_turns_the_scan_off_and_keeps_the_rest(self) -> None:
        args = self._config_args(no_votes=True, enrich=["mp-roster"])
        with tempfile.TemporaryDirectory() as tmp:
            selection = build_site.resolve_from_args(args, root=Path(tmp))
        build_site.apply_to_args(args, selection)
        self.assertEqual(set(selection), {"mp-roster"})
        self.assertEqual(args.vote_scan_pages, 0)
        self.assertFalse(args.no_roster)

    def test_existing_config_that_omits_votes_still_acquires_votes(self) -> None:
        # The repository's own features.json ships an empty enrich list, and an
        # operator's features.local.json may list only other enrichments. Both
        # replace the configured set; neither may switch the default off.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "features.json").write_text('{"enrich": []}', encoding="utf-8")
            (root / "features.local.json").write_text('{"enrich": ["aw-profiles"]}', encoding="utf-8")
            args = self._config_args(no_votes=False)
            with mock.patch.dict("os.environ", {}, clear=True):
                selection = build_site.resolve_from_args(args, root=root)
            build_site.apply_to_args(args, selection)
        self.assertEqual(set(selection), {"votes", "aw-profiles"})
        self.assertEqual(args.vote_scan_pages, 30)

    def test_a_mistyped_veto_fails_instead_of_leaving_the_default_on(self) -> None:
        for source, kwargs in (
            ("cli", {"enrich": ["-vote"]}),
            ("config", {}),
        ):
            with self.subTest(source), tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {}, clear=True):
                if source == "config":
                    (Path(tmp) / "features.local.json").write_text('{"enrich": ["-vote"]}', encoding="utf-8")
                with self.assertRaisesRegex(build_site.FeatureError, "invalid-enrichment"):
                    build_site.resolve_from_args(self._config_args(**kwargs), root=Path(tmp))

    def test_legacy_config_disable_still_vetoes_votes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "features.local.json").write_text('{"disable": ["votes"]}', encoding="utf-8")
            with mock.patch.dict("os.environ", {}, clear=True):
                selection = build_site.resolve_from_args(self._config_args(), root=Path(tmp))
        self.assertNotIn("votes", selection)

    def test_explain_config_states_precedence_and_default_source(self) -> None:
        args = self._config_args(no_votes=False)
        with tempfile.TemporaryDirectory() as tmp:
            selection = build_site.resolve_from_args(args, root=Path(tmp))
        stdout = io.StringIO()
        with mock.patch("sys.stdout", stdout):
            build_site.print_effective_config(selection, args)
        output = stdout.getvalue()
        self.assertIn("enrichment=votes source=default", output)
        self.assertIn("precedence=built-in default < features.json", output)
        self.assertIn("--no-votes beats all of them", output)

    def test_no_votes_flag_is_documented_and_parsed(self) -> None:
        with mock.patch("sys.argv", ["build_site.py", "--no-votes"]):
            self.assertTrue(build_site.parse_args().no_votes)
        with mock.patch("sys.argv", ["build_site.py"]):
            self.assertFalse(build_site.parse_args().no_votes)

    def test_positive_vote_scan_pages_implies_vote_enrichment(self) -> None:
        args = SimpleNamespace(
            enrich=[],
            enable=[],
            disable=[],
            features=None,
            features_file=None,
            vote_scan_pages=4,
        )
        with tempfile.TemporaryDirectory() as tmp:
            selection = build_site.resolve_from_args(args, root=Path(tmp))
        build_site.apply_to_args(args, selection)
        self.assertIn("votes", selection)
        self.assertEqual(args.vote_scan_pages, 4)

    def test_unknown_enrichment_fails_with_available_choices(self) -> None:
        args = SimpleNamespace(
            enrich=["bills"],
            enable=[],
            disable=[],
            features=None,
            features_file=None,
            vote_scan_pages=None,
        )
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(
            build_site.FeatureError,
            "invalid-enrichment",
        ):
            build_site.resolve_from_args(args, root=Path(tmp))

    def test_capability_commands_exit_before_network_access(self) -> None:
        stdout = io.StringIO()
        with mock.patch("sys.argv", ["build_site.py", "--list-capabilities"]), mock.patch(
            "build_site.dip.load_local_env"
        ), mock.patch("build_site.dip.ApiClient") as api_client, mock.patch(
            "sys.stdout", stdout
        ):
            self.assertEqual(build_site.main(), 0)
        api_client.assert_not_called()
        self.assertIn("Feste öffentliche Bereiche", stdout.getvalue())
        self.assertIn("mp-roster", stdout.getvalue())

        stdout = io.StringIO()
        with mock.patch(
            "sys.argv",
            ["build_site.py", "--enrich", "votes", "--explain-config"],
        ), mock.patch("build_site.dip.load_local_env"), mock.patch(
            "build_site.dip.ApiClient"
        ) as api_client, mock.patch("sys.stdout", stdout):
            self.assertEqual(build_site.main(), 0)
        api_client.assert_not_called()
        self.assertIn("enrichment=votes", stdout.getvalue())
        self.assertIn("source=--enrich", stdout.getvalue())

    def test_developer_view_refuses_the_public_output_directory_before_writes(self) -> None:
        stderr = io.StringIO()
        with mock.patch(
            "sys.argv", ["build_site.py", "--include-dev-view"]
        ), mock.patch("build_site.dip.load_local_env"), mock.patch(
            "sys.stderr", stderr
        ):
            self.assertEqual(build_site.main(), 2)
        self.assertIn("unsafe-dev-output", stderr.getvalue())



class SittingWeekComparisonTests(unittest.TestCase):
    """The Wochenvergleich band on puls.html, and the aggregation behind it."""

    def setUp(self) -> None:
        # puls.html logs its week to stderr on every render; keep the test output clean.
        patcher = mock.patch.object(sys, "stderr", new_callable=io.StringIO)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def _speaker(fraktion: str | None, chars: int, role: str | None = None) -> dict[str, Any]:
        return {
            "paragraph_count": 1, "char_count": chars,
            "speaker": {"fraktion": fraktion, "role": role, "display_name": "Test Person"},
        }

    @classmethod
    def _item(
        cls,
        index: int,
        parties: list[tuple[str, int]],
        positions: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        speakers = [cls._speaker(party, chars) for party, chars in parties]
        return {
            "index": index,
            "top_id": f"Tagesordnungspunkt {index}",
            "heading": f"Beratung {index}",
            "xml_speakers": speakers,
            "xml_speech_count": len(speakers),
            "api": {"positions": positions or []},
        }

    @classmethod
    def _entry(cls, datum: str, document_number: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        slug = document_number.replace("/", "-")
        return {
            "report": {
                # A protocol id, the current speech rule and reviewed digest, so a build can persist it (A4 R1).
                "protocol": {"id": f"pp-{slug}", "datum": datum, "dokumentnummer": document_number, "titel": "T",
                             "reviewed_digest": _support.reviewed_units.sitting_digest(document_number)},
                "agenda_items": items,
                "validation_summary": {"speech_kinds_version": speech_kinds.VERSION, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": build_site.dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None},
            },
            "page_path": Path(f"plenarprotokoll-{slug}.html"),
            "report_path": Path(f"plenarprotokoll-{slug}.json"),
            "slug": slug,
        }

    # -- bucketing ---------------------------------------------------------

    def test_iso_week_key_and_grouping(self) -> None:
        self.assertEqual(weekly.iso_week_key("2026-06-12"), (2026, 24))
        self.assertIsNone(weekly.iso_week_key(None))
        self.assertIsNone(weekly.iso_week_key("nicht-ein-datum"))

        entries = [
            self._entry("2026-06-10", "21/82", []),
            self._entry("2026-06-11", "21/83", []),
            self._entry("2026-06-12", "21/84", []),
        ]
        weeks = pulse_html.group_entries_by_week(entries)
        self.assertEqual(list(weeks), [(2026, 24)])
        self.assertEqual(len(weeks[(2026, 24)]), 3)

    def test_group_entries_by_week_drops_undated_sittings(self) -> None:
        weeks = pulse_html.group_entries_by_week(
            [self._entry("2026-06-12", "21/84", []), self._entry("", "21/85", [])]
        )
        self.assertEqual(list(weeks), [(2026, 24)])

    # -- comparison --------------------------------------------------------

    def test_equal_sitting_counts_compare_raw_totals(self) -> None:
        current = pulse_html.week_stats(
            (2026, 24),
            [
                self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100), ("AfD", 100)])]),
                self._entry("2026-06-11", "21/83", [self._item(1, [("SPD", 100)])]),
            ],
        )
        previous = pulse_html.week_stats(
            (2026, 21),
            [
                self._entry("2026-05-20", "21/79", [self._item(1, [("SPD", 100)])]),
                self._entry("2026-05-21", "21/80", [self._item(1, [("SPD", 100)])]),
            ],
        )
        comparison = pulse_html.week_comparison(current, previous)

        self.assertEqual(comparison["basis"], "totals")
        self.assertEqual(comparison["weekdays"], [])
        speeches = next(m for m in comparison["metrics"] if m["key"] == "speech_count")
        self.assertEqual(speeches["current"], 3.0)
        self.assertEqual(speeches["previous"], 2.0)
        self.assertEqual(speeches["delta"], 1.0)
        self.assertAlmostEqual(speeches["delta_percent"], 50.0)

    def test_unequal_sitting_counts_compare_shared_weekdays(self) -> None:
        current = pulse_html.week_stats(
            (2026, 24),
            [self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100), ("AfD", 100)])])],
        )
        previous = pulse_html.week_stats(
            (2026, 21),
            [
                self._entry("2026-05-20", "21/79", [self._item(1, [("SPD", 100), ("AfD", 100)])]),
                self._entry("2026-05-21", "21/80", [self._item(1, [("SPD", 100), ("AfD", 100)])]),
            ],
        )
        comparison = pulse_html.week_comparison(current, previous)

        self.assertEqual(comparison["basis"], "weekdays")
        self.assertEqual(comparison["weekdays"], [2])
        speeches = next(m for m in comparison["metrics"] if m["key"] == "speech_count")
        self.assertEqual(speeches["current"], 2.0)
        self.assertEqual(speeches["previous"], 2.0)
        self.assertEqual(speeches["delta"], 0.0)
        self.assertEqual(speeches["delta_percent"], 0.0)

    def test_weekday_pairing_includes_every_sitting_on_shared_days(self) -> None:
        current = [{"datum": "2026-06-10"}, {"datum": "2026-06-10"}, {"datum": "2026-06-11"}]
        previous = [{"datum": "2026-05-20"}, {"datum": "2026-05-21"}, {"datum": "2026-05-22"}]
        now, before, weekdays = pulse_html.match_sittings_by_weekday(current, previous)
        self.assertEqual(weekdays, [2, 3])
        self.assertEqual(now, current)
        self.assertEqual(before, previous[:2])
        self.assertEqual(len(current), 3)  # The pure helper does not alter its inputs.

    def test_weekday_pairing_handles_running_week_and_no_overlap(self) -> None:
        current = [{"datum": "2026-06-10"}]
        previous = [{"datum": "2026-05-20"}, {"datum": "2026-05-21"}, {"datum": "2026-05-22"}]
        self.assertEqual(pulse_html.match_sittings_by_weekday(current, previous), (current, previous[:1], [2]))
        self.assertEqual(pulse_html.match_sittings_by_weekday(current, previous[1:]), ([], [], []))

    def test_weekday_pairing_keeps_both_whole_sets_when_weekdays_match(self) -> None:
        current = [{"datum": "2026-06-10"}, {"datum": "2026-06-11"}]
        previous = [{"datum": "2026-05-20"}, {"datum": "2026-05-21"}]
        self.assertEqual(pulse_html.match_sittings_by_weekday(current, previous), (current, previous, [2, 3]))

    def test_no_shared_weekday_has_no_comparable_deltas(self) -> None:
        current = pulse_html.week_stats(
            (2026, 24), [self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100)])])]
        )
        previous = pulse_html.week_stats(
            (2026, 21), [
                self._entry("2026-05-21", "21/80", [self._item(1, [("AfD", 100)])]),
                self._entry("2026-05-22", "21/81", [self._item(1, [("AfD", 100)])]),
            ]
        )
        comparison = pulse_html.week_comparison(current, previous)
        self.assertIsNone(comparison["basis"])
        self.assertTrue(all(m["delta_percent"] is None for m in comparison["metrics"]))

    def test_zero_prior_metric_keeps_its_unavailable_delta(self) -> None:
        entries = [
            self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100)])]),
            self._entry("2026-05-20", "21/79", []),
        ]
        band = re.search(r'<section class="week-compare".*?</section>', self._render(entries), re.S).group()
        metrics = re.search(r'<div class="week-metrics">(.*?)</div>\s*<p class="week-note">', band, re.S).group(1)
        shares = re.search(r'<h3>Redeanteil der Fraktionen und Gruppen</h3>(.*?)</article>', band, re.S).group(1)
        self.assertIn('<span class="week-delta flat">n/a</span>', metrics)
        self.assertIn('<span class="week-delta flat">n/a</span>', shares)
        self.assertNotIn('week-list-current-only', shares)

    def test_matched_redeanteil_recomputes_shares_from_selected_sittings(self) -> None:
        current = pulse_html.week_stats(
            (2026, 24), [self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100)])])]
        )
        previous = pulse_html.week_stats(
            (2026, 21), [
                self._entry("2026-05-20", "21/79", [self._item(1, [("SPD", 100), ("AfD", 100)])]),
                self._entry("2026-05-21", "21/80", [self._item(1, [("SPD", 100)] * 8)]),
            ]
        )
        comparison = pulse_html.week_comparison(current, previous)
        self.assertEqual(comparison["compared_previous"]["party_counts"], {"SPD": 1, "AfD": 1})
        self.assertEqual(comparison["compared_current"]["party_counts"], {"SPD": 1})
        markup = pulse_html.render_share_shift(
            comparison["compared_current"]["party_counts"],
            comparison["compared_previous"]["party_counts"],
        )
        self.assertIn("+50,0&nbsp;pp", markup)

    def test_share_shift_can_hide_deltas_without_changing_current_rows(self) -> None:
        current = Counter({"SPD": 3, "AfD": 1})
        previous = Counter({"SPD": 1, "AfD": 1})
        compared = pulse_html.render_share_shift(current, previous)
        current_only = pulse_html.render_share_shift(current, previous, show_deltas=False)
        self.assertEqual(re.findall(r'<span class="week-label">(.*?)</span>', compared), re.findall(r'<span class="week-label">(.*?)</span>', current_only))
        self.assertEqual(re.findall(r'width:([0-9.]+)%', compared), re.findall(r'width:([0-9.]+)%', current_only))
        self.assertEqual(re.findall(r'<strong>(.*?)</strong>', compared), re.findall(r'<strong>(.*?)</strong>', current_only))
        self.assertIn('<ul class="week-list">', compared)
        self.assertIn('<ul class="week-list week-list-current-only">', current_only)
        self.assertNotIn('class="week-delta', current_only)
        self.assertIn('class="week-delta', compared)
        empty = '<p class="week-note">Keine Redebeitr&auml;ge zugeordnet.</p>'
        self.assertEqual(pulse_html.render_share_shift(Counter(), Counter({"SPD": 1})), empty)
        self.assertEqual(pulse_html.render_share_shift(Counter(), Counter({"SPD": 1}), show_deltas=False), empty)

    # Value: protects=the Redeanteil card shows every row of a WP 21 week (ten here) and sets fraktionslos, the three Sprechrolle sides and Unbekannt apart below the Zusammenschlüsse, so the bars add up to 100 %; fails_when=render_share_shift cuts rows at a limit again or mixes the sides into the ranking of the Zusammenschlüsse; why_new=TODOS "Redeanteil heading and Textanteil", the card had most_common(8); seam=none
    def test_share_shift_shows_every_row_and_sets_the_sides_apart(self) -> None:
        current = Counter({
            "CDU/CSU": 30, "AfD": 25, "SPD": 20, "BÜNDNIS 90/DIE GRÜNEN": 10, "Die Linke": 6,
            "Bundesregierung": 4, "Bundesrat": 1, "weitere Sprechrolle": 1, "fraktionslos": 2, "Unbekannt": 1,
        })
        markup = pulse_html.render_share_shift(current, None, show_deltas=False)
        labels = re.findall(r'<span class="week-label">(.*?)</span>', markup)
        self.assertEqual(
            labels,
            ["CDU/CSU", "AfD", "SPD", "BÜNDNIS 90/DIE GRÜNEN", "Die Linke",
             "Bundesregierung", "Bundesrat", "weitere Sprechrolle", "fraktionslos", "Unbekannt"],
        )
        self.assertAlmostEqual(sum(float(width) for width in re.findall(r'width:([0-9.]+)%', markup)), 100.0, places=1)
        self.assertEqual(markup.count("week-row-split"), 1)
        self.assertRegex(markup, r'<li class="week-row week-row-split">\s*<span class="week-label">Bundesregierung</span>')
        # Only sides, or only Zusammenschlüsse: nothing to split.
        self.assertNotIn("week-row-split", pulse_html.render_share_shift(Counter({"Bundesregierung": 1}), None))
        self.assertNotIn("week-row-split", pulse_html.render_share_shift(Counter({"SPD": 1}), None))

    # Value: protects=in the Wochenvergleich a row that spoke only in the compared week shows at 0 % with its negative shift, so the shifts net to zero; fails_when=render_share_shift lists only this week's keys and a Bundesrat row with -28,6 pp disappears; why_new=code review of the Redeanteil card (2026-10-30); seam=none
    def test_share_shift_keeps_a_row_that_spoke_only_in_the_compared_week(self) -> None:
        current, previous = Counter({"SPD": 5}), Counter({"SPD": 5, "Bundesrat": 2})
        markup = pulse_html.render_share_shift(current, previous)
        self.assertEqual(re.findall(r'<span class="week-label">(.*?)</span>', markup), ["SPD", "Bundesrat"])
        self.assertIn("&#9660; &minus;28,6&nbsp;pp", markup)
        # Without deltas there is nothing to net: only this week's rows.
        current_only = pulse_html.render_share_shift(current, previous, show_deltas=False)
        self.assertEqual(re.findall(r'<span class="week-label">(.*?)</span>', current_only), ["SPD"])

    def test_week_span_measures_whole_weeks(self) -> None:
        self.assertEqual(weekly.week_span((2026, 21), (2026, 24)), 3)
        self.assertEqual(weekly.week_span((2023, 17), (2026, 24)), 163)

    # -- returning procedures ---------------------------------------------

    def test_returning_vorgaenge_match_on_vorgang_id(self) -> None:
        weeks = pulse_html.group_entries_by_week(
            [
                self._entry(
                    "2026-03-04",
                    "21/58",
                    [self._item(6, [("SPD", 10)], [{"vorgang_id": "331625", "vorgangsposition": "1. Beratung",
                                                    "vorgangstyp": "Gesetzgebung", "titel": "Ein Gesetz"}])],
                ),
                self._entry(
                    "2026-06-12",
                    "21/84",
                    [self._item(5, [("SPD", 10)], [{"vorgang_id": "331625", "vorgangsposition": "2. Beratung",
                                                    "vorgangstyp": "Gesetzgebung", "titel": "Ein Gesetz"}])],
                ),
            ]
        )
        rows = pulse_html.returning_vorgaenge(weeks, (2026, 24))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["vorgang_id"], "331625")
        self.assertEqual(rows[0]["first"]["vorgangsposition"], "1. Beratung")
        self.assertEqual(rows[0]["latest"]["vorgangsposition"], "2. Beratung")
        self.assertEqual(rows[0]["latest"]["index"], 5)

    def test_returning_vorgaenge_ignores_one_off_procedures(self) -> None:
        weeks = pulse_html.group_entries_by_week(
            [
                self._entry("2026-03-04", "21/58",
                            [self._item(1, [("SPD", 10)], [{"vorgang_id": "111", "titel": "A"}])]),
                self._entry("2026-06-12", "21/84",
                            [self._item(1, [("SPD", 10)], [{"vorgang_id": "222", "titel": "B"}])]),
            ]
        )
        self.assertEqual(pulse_html.returning_vorgaenge(weeks, (2026, 24)), [])

    def test_returning_vorgaenge_dedupes_mitberaten_twins(self) -> None:
        # DIP issues one vorgang_id per document, so a single bill can surface
        # twice under sibling ids that name each other in `mitberaten`.
        def positions(position: str) -> list[dict[str, Any]]:
            return [
                {"vorgang_id": "331625", "vorgangsposition": position, "vorgangstyp": "Gesetzgebung",
                 "titel": "Vaterschaft A", "mitberaten": [{"id": "329481"}]},
                {"vorgang_id": "329481", "vorgangsposition": position, "vorgangstyp": "Gesetzgebung",
                 "titel": "Vaterschaft B", "mitberaten": [{"id": "331625"}]},
            ]

        weeks = pulse_html.group_entries_by_week(
            [
                self._entry("2026-03-04", "21/58", [self._item(6, [("SPD", 10)], positions("1. Beratung"))]),
                self._entry("2026-06-12", "21/84", [self._item(5, [("SPD", 10)], positions("2. Beratung"))]),
            ]
        )
        rows = pulse_html.returning_vorgaenge(weeks, (2026, 24))
        self.assertEqual(len(rows), 1)

    # -- rendered markup ---------------------------------------------------

    def _render(self, entries: list[dict[str, Any]]) -> str:
        return puls_page.page(entries, features=default_selection())

    def test_front_page_renders_the_week_comparison(self) -> None:
        entries = [
            self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100), ("AfD", 100)])]),
            self._entry("2026-05-22", "21/81", [self._item(1, [("SPD", 100)])]),
        ]
        markup = self._render(entries)

        self.assertIn('id="wochenvergleich"', markup)
        self.assertIn("KW 24/2026", markup)
        self.assertIn("KW 21/2026", markup)
        self.assertIn("Redeanteil der Fraktionen und Gruppen", markup)
        self.assertIn("Debattenprofil", markup)
        self.assertIn("Wieder auf der Tagesordnung", markup)
        self.assertIn("Kein Vorgang dieser Woche", markup)
        self.assertNotIn("Verfahren, die", markup)

    def test_placeholder_is_gone(self) -> None:
        markup = self._render(
            [self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])]
        )
        self.assertNotIn("sobald mehrere Sitzungswochen", markup)
        self.assertNotIn("im selben Modell normalisiert", markup)

    def test_gap_guard_suppresses_an_unrelated_week(self) -> None:
        # Two sittings three years apart are not a Wochenvergleich. The band must
        # say so rather than name a week from a different era.
        entries = [
            self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])]),
            self._entry("2023-04-27", "20/100", [self._item(1, [("SPD", 100)])]),
        ]
        markup = self._render(entries)

        self.assertIn("Noch keine Vergleichswoche", markup)
        self.assertNotIn("KW 17/2023", markup)
        self.assertNotIn("2023-04-27", markup)
        band = re.search(r'<section class="week-compare".*?</section>', markup, re.S).group()
        self.assertNotIn('class="week-delta', band)
        self.assertNotIn('class="week-metric-foot"', band)

    def test_single_week_has_no_comparison(self) -> None:
        markup = self._render(
            [self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])]
        )
        self.assertIn("Noch keine Vergleichswoche", markup)
        band = re.search(r'<section class="week-compare".*?</section>', markup, re.S).group()
        metrics = re.search(r'<div class="week-metrics">(.*?)</div>\s*<p class="week-note">', band, re.S).group(1)
        self.assertRegex(metrics, r'<span>Reden</span>\s*<strong>1</strong>')
        self.assertRegex(metrics, r'<span>Tagesordnungspunkte</span>\s*<strong>1</strong>')
        self.assertRegex(metrics, r'<span>Redetext \(Zeichen\)</span>\s*<strong>100</strong>')
        self.assertNotIn('class="week-delta', band)
        self.assertNotIn('class="week-metric-foot"', band)
        shares = re.search(r'<h3>Redeanteil der Fraktionen und Gruppen</h3>(.*?)</article>', band, re.S).group(1)
        self.assertIn('<ul class="week-list week-list-current-only">', shares)
        self.assertIn('width:100.00%', shares)
        self.assertIn('<strong>100,0%</strong>', shares)

    def test_running_week_shows_no_delta_without_shared_weekday(self) -> None:
        entries = [
            self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100), ("AfD", 100)])]),
            self._entry("2026-05-21", "21/80", [self._item(1, [("SPD", 100)])]),
            self._entry("2026-05-22", "21/81", [self._item(1, [("SPD", 100)])]),
        ]
        markup = self._render(entries)

        self.assertIn("Kein gemeinsamer Sitzungstag", markup)
        band = re.search(r'<section class="week-compare".*?</section>', markup, re.S).group()
        self.assertEqual(band.count('<span class="week-delta flat">n/a</span>'), 5)

    # -- Debattenprofil glossary ------------------------------------------

    def test_debattenprofil_counts_each_top_once_per_type_in_both_weeks(self) -> None:
        positions = [
            {"vorgang_id": "p1", "vorgangstyp": "Petition"},
            {"vorgang_id": "p2", "vorgangstyp": "Petition"},
            {"vorgang_id": "a1", "vorgangstyp": "Antrag"},
            {},
            {"vorgangstyp": None},
            {"vorgangstyp": ""},
        ]
        entries = [
            self._entry("2026-06-12", "21/84", [
                self._item(1, [("SPD", 100)], positions),
                self._item(2, [("SPD", 100)], positions[:2]),
                self._item(3, [("SPD", 100)]),
            ]),
            self._entry("2026-05-22", "21/81", [self._item(1, [("SPD", 100)], positions)]),
        ]

        with mock.patch.object(pulse_html, "render_type_mix", wraps=pulse_html.render_type_mix) as type_mix:
            markup = self._render(entries)

        type_mix.assert_called_once_with(
            Counter({"Petition": 2, "Antrag": 1}),
            Counter({"Petition": 1, "Antrag": 1}),
        )
        self.assertIn("3 von 3 Vorgängen dieser Woche", markup)

    def test_type_mix_links_known_types_to_the_glossary(self) -> None:
        # Known vorgangstyp labels become links carrying the one-line explanation
        # as data-tip (the hover bubble); unknown labels stay plain spans.
        markup = pulse_html.render_type_mix(Counter({"Antrag": 3, "Nie gesehen": 1}), None)

        self.assertIn('<a class="week-label" href="sources.html#vorgangstyp-antrag" data-tip="', markup)
        self.assertIn('data-tip="Aufforderung einer Fraktion', markup)
        self.assertIn('<span class="week-label">Nie gesehen</span>', markup)
        self.assertEqual(markup.count("data-tip="), 1)
        self.assertNotIn("title=", markup)

    def test_type_mix_glossary_href_follows_page_depth(self) -> None:
        markup = pulse_html.render_type_mix(Counter({"Antrag": 1}), None, glossary_href="../sources.html")
        self.assertIn('href="../sources.html#vorgangstyp-antrag"', markup)

    def test_debattenprofil_links_to_the_glossary_and_entries(self) -> None:
        positions = [{"vorgangstyp": "Antrag"}, {"vorgangstyp": "Gesetzgebung"}]
        entries = [
            self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)], positions)]),
            self._entry("2026-05-22", "21/81", [self._item(1, [("SPD", 100)], positions[:1])]),
        ]
        markup = self._render(entries)

        self.assertIn('href="sources.html#vorgangstypen"', markup)
        self.assertIn('href="sources.html#vorgangstyp-antrag"', markup)
        self.assertIn('href="sources.html#vorgangstyp-gesetzgebung"', markup)
        self.assertIn("a.week-label[data-tip]::after", markup)
        self.assertIn("jeder Tagesordnungspunkt einmal pro vorkommendem Vorgangstyp", markup)

    def test_glossary_entries_are_complete_and_anchor_safe(self) -> None:
        slugs = [entry["slug"] for entry in pulse_html.VORGANGSTYP_GLOSSARY.values()]
        self.assertEqual(len(slugs), len(set(slugs)), "glossary slugs must be unique")
        for kind, entry in pulse_html.VORGANGSTYP_GLOSSARY.items():
            self.assertRegex(entry["slug"], r"^[a-z0-9-]+$", msg=kind)
            self.assertTrue(entry["kurz"].strip(), msg=kind)
            self.assertTrue(entry["lang"].strip(), msg=kind)
            self.assertLessEqual(len(entry["kurz"]), 200, msg=f"{kind}: bubble text too long")
        self.assertIsNone(pulse_html.vorgangstyp_anchor("Nie gesehen"))

    # Value: protects=the sources page links the explainer, and the Vorgangstyp glossary links its section on Vorlagen; fails_when=a link or the anchor it names is dropped; why_new=split from the explainer's own test when that page moved to render/pages; seam=none
    def test_sources_page_links_the_explainer_and_its_section_on_vorlagen(self) -> None:
        sources = quellen.page()
        self.assertIn('<a href="bundestag.html">So arbeitet der Bundestag</a>', sources)
        self.assertIn('<a href="bundestag.html#vorlagen">So arbeitet der Bundestag</a>', sources)

    def test_sources_page_explains_speech_ranking_and_text_share(self) -> None:
        markup = quellen.page()

        self.assertIn(
            'Meiste Reden '
            'Tagesordnungspunkte nach Anzahl der extrahierten Reden sortiert. '
            'Die Balken zeigen Redeanteil und Textanteil an der gesamten Sitzung. '
            'Beiträge, die keine Reden sind, gehen nicht ein.',
            Page(markup).text(),
        )
        self.assertNotIn("Aufmerksamkeitsranking", markup)

    # Value: protects=the Quellen page says in both places where a TOP's Drucksachen come from; fails_when=one of them names only linked Drucksachen while most come from print; why_new=the card was restated and the list item was not; seam=quellen.page
    def test_sources_page_says_twice_that_printed_drucksachen_count(self) -> None:
        markup = quellen.page()
        self.assertEqual(markup.count("unter einem Tagesordnungspunkt verlinkt oder in seinen Überschriftszeilen gedruckt sind"), 2)

    # Value: protects=the pages that describe Dossiers call them "Dossier", not a name on CONTEXT.md's avoid list; fails_when=Sitzungsseite, Sitzungsdossier or Protokoll-Dossier returns to the Methodik or the overview, or the component list labels them otherwise; why_new=both pages and the component list used avoided names; seam=none; no_claim=pages that render no Dossier description
    def test_dossier_pages_say_dossier_not_an_avoided_name(self) -> None:
        sources = quellen.page()
        archive = overview([], listed=listed([sitting("21/84")]))
        self.assertIn("Dossier", sources)
        self.assertIn("<h1>Sitzungen</h1>", archive)
        for markup in (sources, archive):
            for avoided in ("Sitzungsseite", "Sitzungsdossier", "Protokoll-Dossier"):
                self.assertNotIn(avoided, markup)
        self.assertEqual(next(c for c in COMPONENTS if c.id == "dossiers").label, "Dossiers")

    def test_sources_page_has_a_glossary_entry_per_vorgangstyp(self) -> None:
        markup = quellen.page()

        self.assertIn('id="vorgangstypen"', markup)
        self.assertIn("Vorgangstypen im Debattenprofil", markup)
        self.assertIn("je Kalenderwoche jeden Tagesordnungspunkt einmal pro vorkommendem Vorgangstyp", markup)
        for kind, entry in pulse_html.VORGANGSTYP_GLOSSARY.items():
            (part,) = Page(markup).select(f'[id="vorgangstyp-{entry["slug"]}"]')
            self.assertEqual(part.text(), f"{kind} {entry['lang']}")


class WeekRadarDataTests(unittest.TestCase):
    """Occurrence index, returning card on the index, week_stats extensions (build order §3-4)."""

    # Reuse the sitting/item builders without re-running the parent's tests.
    _item = SittingWeekComparisonTests._item
    _entry = SittingWeekComparisonTests._entry

    @staticmethod
    def _pos(vorgang_id: str, titel: str, typ: str = "Antrag", stage: str = "Beratung", twins=()):
        return {
            "vorgang_id": vorgang_id,
            "titel": titel,
            "vorgangstyp": typ,
            "vorgangsposition": stage,
            "mitberaten": [
                {"id": tid, "titel": tt, "vorgangstyp": ttyp, "vorgangsposition": tstage}
                for tid, tt, ttyp, tstage in twins
            ],
        }

    def test_occurrence_index_keeps_twins_and_week_order(self) -> None:
        older = self._entry("2026-05-20", "21/70", [
            self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "1. Beratung")]),
        ])
        current = self._entry("2026-06-10", "21/82", [
            self._item(1, [("SPD", 100)], [self._pos("A", "Antrag A", twins=[("B", "Gesetz B", "Gesetzgebung", "2. Beratung")])]),
        ])
        weeks = pulse_html.group_entries_by_week([older, current])
        index = pulse_html.vorgang_occurrences(weeks, (2026, 24))
        self.assertEqual([o["week"] for o in index["B"]], [(2026, 21), (2026, 24)])
        self.assertEqual([o["twin"] for o in index["B"]], [False, True])
        self.assertEqual(index["B"][1]["vorgangsposition"], "2. Beratung")
        self.assertEqual([o["week"] for o in index["A"]], [(2026, 24)])

    def test_returning_card_ignores_twin_only_appearances_and_accepts_a_prebuilt_index(self) -> None:
        # B appears as a position only in the older week; in the current week it is
        # only a twin of A, so the card (positions in two weeks) must not list it.
        older = self._entry("2026-05-20", "21/70", [
            self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "1. Beratung")]),
        ])
        current = self._entry("2026-06-10", "21/82", [
            self._item(1, [("SPD", 100)], [self._pos("A", "Antrag A", twins=[("B", "Gesetz B", "Gesetzgebung", "2. Beratung")])]),
        ])
        weeks = pulse_html.group_entries_by_week([older, current])
        index = pulse_html.vorgang_occurrences(weeks, (2026, 24))
        self.assertEqual(pulse_html.returning_vorgaenge(weeks, (2026, 24)), [])
        self.assertEqual(pulse_html.returning_vorgaenge(weeks, (2026, 24), index), [])
        # With B as a position in both weeks, the card lists it whichever way it is built.
        current_pos = self._entry("2026-06-10", "21/82", [
            self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "2. Beratung")]),
        ])
        weeks = pulse_html.group_entries_by_week([older, current_pos])
        direct = pulse_html.returning_vorgaenge(weeks, (2026, 24))
        via_index = pulse_html.returning_vorgaenge(weeks, (2026, 24), pulse_html.vorgang_occurrences(weeks, (2026, 24)))
        self.assertEqual([r["vorgang_id"] for r in direct], ["B"])
        self.assertEqual(direct, via_index)

class WeekTopicRowsTests(unittest.TestCase):
    """week_topic_rows / topic_row on a three-sitting week (build order §6)."""

    _item = SittingWeekComparisonTests._item
    _entry = SittingWeekComparisonTests._entry
    _pos = staticmethod(WeekRadarDataTests._pos)

    @staticmethod
    def _href(entry) -> str:
        return f"protocols/{entry['page_path'].name}"

    def _week(self):
        """Wed/Thu/Fri sittings: a Befragung (most speeches), a bill, a 4-Antrag group, ties."""
        wed = self._entry("2026-06-10", "21/82", [
            question_format_item(self._item(1, [("Regierung", 50)] * 2 + [("SPD", 50)] * 4), "Befragung der Bundesregierung", 4, 3),
            self._item(2, [("SPD", 100)] * 3, [self._pos("K1", "KI-Antrag")]),
            self._item(3, [("CDU/CSU", 100)] * 3, [self._pos("W1", "Wohngeld retten")]),
        ])
        thu = self._entry("2026-06-11", "21/83", [
            self._item(1, [("CDU/CSU", 100)] * 5 + [("AfD", 100)] * 2,
                       [self._pos("G1", "Gesetz zur Sache", "Gesetzgebung", "1. Beratung")]),
            self._item(2, [("SPD", 100)] * 4, [
                self._pos("A1", "Bildung bezahlbar machen", twins=[("A2", "Zukunftsinvestitionen", "Antrag", "Beratung")]),
                self._pos("A2", "Zukunftsinvestitionen", twins=[("A1", "Bildung bezahlbar machen", "Antrag", "Beratung")]),
            ]),
            self._item(3, [("SPD", 100)], [self._pos("Z1", "Zwerg")]),
            dict(self._item(4, []), xml_speech_count=0),
        ])
        fri = self._entry("2026-06-12", "21/84", [
            self._item(1, [("AfD", 100)] * 3, [self._pos("F1", "Freitag drei")]),
            self._item(2, [("Die Linke", 100)] * 2, [self._pos("F2", "Freitag zwei")]),
        ])
        return [wed, thu, fri]

    def _radar(self, entries, older=(), **kwargs):
        weeks = pulse_html.group_entries_by_week(list(older) + list(entries))
        stats = pulse_html.week_stats((2026, 24), weeks[(2026, 24)])
        index = pulse_html.vorgang_occurrences(weeks, (2026, 24))
        radar = pulse_html.week_topic_rows(weeks[(2026, 24)], index, total=stats["speech_count"], dossier_href_for=self._href, **kwargs)
        return radar, stats

    def _part(self, index: int, label: str, heading: str, speakers: list[tuple[str, int]], positions: list | None = None, **fields: Any) -> dict[str, Any]:
        """One block of the XML; an interrupted Tagesordnungspunkt has several with one label."""
        return {**self._item(index, speakers, positions), "top_id": label, "heading": heading, **fields}

    # Value: protects=an item the Bundestag interrupted and resumed is one topic of the week, with the Reden, Fraktionen, Vorgänge
    #   and votes of all its parts; fails_when=each part ranks for itself, so 21/19 to 21/21 leave out an item with 15 Reden and
    #   20/10 to 20/12 list one item seven times, or a part without a Rede gets the link; seam=week_topic_rows
    def test_a_resumed_item_is_one_topic_with_all_its_parts(self) -> None:
        entry = self._entry("2026-06-12", "21/84", [
            self._part(1, "Tagesordnungspunkt 7", "Rente", [], [self._pos("R1", "Rentengesetz", "Gesetzgebung", "1. Beratung")]),
            self._part(2, "Tagesordnungspunkt 8", "Wald", [("SPD", 100)] * 4, [self._pos("W1", "Waldgesetz")]),
            self._part(3, "Tagesordnungspunkt 7", "", [("SPD", 100)] * 2, votes=[{"id": "v"}]),
            self._part(4, "Tagesordnungspunkt 9", "Wahl", [("AfD", 100)]),
            self._part(5, "Tagesordnungspunkt 7", "Rente (Fortsetzung der Aussprache)", [("AfD", 100)] * 3, [self._pos("R2", "Rentenantrag")]),
        ])
        radar, stats = self._radar([entry], rank_limit=2, hard_cap=2)
        first, second = radar["rows"]
        self.assertEqual((first["speech_count"], first["party_counts"]), (5, {"SPD": 2, "AfD": 3}))
        self.assertEqual((first["identity"]["lead_title"], first["identity"]["vorgang_ids"], first["heading"]), ("Rentengesetz", ["R1", "R2"], "Rente"))
        self.assertEqual((first["index"], first["has_votes"]), (3, True))  # the debate starts at the first part with a Rede
        self.assertAlmostEqual(first["share"], 5 / stats["speech_count"] * 100)
        self.assertEqual(second["identity"]["lead_title"], "Waldgesetz")
        self.assertEqual([n for _, _, n in radar["remaining"]], [1])

    # Value: protects=the week counts a resumed Tagesordnungspunkt once: in its number, per Vorgangstyp ("jeder Tagesordnungspunkt einmal"),
    #   with the Reden of all its parts; fails_when=2022-W2 says 25 for its 12;
    #   seam=week_stats
    def test_the_week_counts_a_resumed_item_once(self) -> None:
        stats = pulse_html.week_stats((2026, 24), [self._entry("2026-06-12", "21/84", [
            self._part(1, "Tagesordnungspunkt 7", "Rente", [("SPD", 100)], [self._pos("R1", "Rentenantrag")]),
            self._part(2, "Tagesordnungspunkt 8", "Wald", [("SPD", 100)] * 2, [self._pos("W1", "Waldantrag")]),
            self._part(3, "Tagesordnungspunkt 7", "", [("AfD", 100)], [self._pos("R1", "Rentenantrag")]),
            self._part(4, "Tagesordnungspunkt 7", "", []),
        ])])
        self.assertEqual((stats["top_count"], stats["sittings"][0]["top_count"]), (2, 2))
        self.assertEqual(stats["vorgangstyp_counts"], {"Antrag": 2})
        self.assertEqual((stats["speech_count"], stats["party_counts"], stats["total_chars"]), (4, {"SPD": 3, "AfD": 1}, 400))

    # Value: protects=a KI-Zusammenfassung stands beside the Reden it covers, and its receipts lead to them; fails_when=the summary of one
    #   part stands for a debate of two, or an empty later part takes a right summary away; seam=week_topic_rows
    def test_a_summary_of_one_part_does_not_stand_for_the_whole_item(self) -> None:
        summary = {"text": "Kurz", "source_chunks": [{"id": "c1"}]}
        for later, kept in (([], summary), ([("AfD", 100)], None)):
            with self.subTest(later=later):
                radar, _ = self._radar([self._entry("2026-06-12", "21/84", [
                    self._part(1, "Tagesordnungspunkt 7", "Rente", [("SPD", 100)] * 2, llm_summary=summary),
                    self._part(2, "Tagesordnungspunkt 7", "", later)])])
                self.assertEqual([row["summary"] for row in radar["rows"]], [kept])

    # Value: protects=a resumed Befragung is listed once with all Fragen; fails_when=20/209 lists it twice; seam=week_topic_rows
    def test_a_resumed_question_format_is_listed_once(self) -> None:
        parts = [question_format_item(self._part(n, "Tagesordnungspunkt 2", heading, []), heading, 2, 1)
                 for n, heading in ((1, "Befragung der Bundesregierung"), (3, ""))]
        parts[1]["question_formats"] = parts[0]["question_formats"]
        radar, _ = self._radar([self._entry("2026-06-12", "21/84", parts)])
        (listed,) = radar["formats"]
        self.assertEqual((listed["heading"], listed["index"], sum(listed["contribution_counts"].values())), ("Befragung der Bundesregierung", 1, 6))

    def test_rows_rank_across_sittings_with_formats_in_the_denominator(self) -> None:
        radar, stats = self._radar(self._week())
        # pregate-literal: EXPORT_FORMAT=29 the 29 is a speech count, not the export format
        self.assertEqual(stats["speech_count"], 29)
        rows = radar["rows"]
        self.assertEqual([r["speech_count"] for r in rows], [7, 4, 3, 3, 3])
        self.assertEqual(rows[0]["identity"]["lead_title"], "Gesetz zur Sache")
        self.assertEqual(rows[0]["dossier_href"], "protocols/plenarprotokoll-21-83.html")
        self.assertAlmostEqual(rows[0]["share"], 7 / 29 * 100)
        # Ties at 3: newest sitting first (Fri), then Wed by agenda order.
        self.assertEqual([(r["dokumentnummer"], r["index"]) for r in rows[2:]], [("21/84", 1), ("21/82", 2), ("21/82", 3)])
        befragung = radar["formats"][0]
        self.assertEqual(
            (befragung["heading"], befragung["speech_count"], befragung["href"], befragung["datum"], befragung["index"]),
            ("Befragung der Bundesregierung", 6, "protocols/plenarprotokoll-21-82.html#top-1", "2026-06-10", 1),
        )
        self.assertAlmostEqual(befragung["share"], 6 / 29 * 100)
        self.assertEqual(radar["remaining"], [("21/83", Path("plenarprotokoll-21-83.html"), 1), ("21/84", Path("plenarprotokoll-21-84.html"), 1)])

    # Value: protects=a question-format row links to the anchor the protocol page renders (top-<int>) when a cached report holds its index as text; fails_when=week_topic_rows formats the raw index ("#top-03"), a dangling link; why_new=the formats test above uses int indexes only; seam=none
    def test_a_question_format_with_a_text_index_links_the_rendered_anchor(self) -> None:
        week = self._week()
        week[0]["report"]["agenda_items"][0]["index"] = " 01 "
        radar, _ = self._radar(week)
        befragung = radar["formats"][0]
        self.assertEqual((befragung["href"], befragung["index"]), ("protocols/plenarprotokoll-21-82.html#top-1", 1))

    def test_tied_rows_at_the_cutoff_are_included_up_to_the_cap(self) -> None:
        entries = [self._entry("2026-06-10", "21/82", [
            self._item(i, [("SPD", 100)] * (10 if i == 1 else 2), [self._pos(f"P{i}", f"Titel {i}")]) for i in range(1, 8)
        ])]
        radar, _ = self._radar(entries)
        self.assertEqual(len(radar["rows"]), 7)  # 1 + 6 tied at 2, within the cap of 8
        self.assertEqual(radar["remaining"], [])

    def test_a_tied_group_that_overflows_the_cap_is_cut_back_to_the_last_full_rank(self) -> None:
        entries = [self._entry("2026-06-10", "21/82", [
            self._item(i, [("SPD", 100)] * (10 if i == 1 else 2), [self._pos(f"P{i}", f"Titel {i}")]) for i in range(1, 11)
        ])]
        radar, _ = self._radar(entries)
        self.assertEqual([r["index"] for r in radar["rows"]], [1])
        self.assertEqual(radar["remaining"], [("21/82", Path("plenarprotokoll-21-82.html"), 9)])

    def test_without_any_full_rank_the_first_rank_limit_rows_are_shown(self) -> None:
        entries = [self._entry("2026-06-10", "21/82", [
            self._item(i, [("SPD", 100)] * 2, [self._pos(f"P{i}", f"Titel {i}")]) for i in range(1, 11)
        ])]
        radar, _ = self._radar(entries)
        self.assertEqual([r["index"] for r in radar["rows"]], [1, 2, 3, 4, 5])
        self.assertEqual(radar["remaining"][0][2], 5)

    def test_trace_uses_the_occurrence_index_over_positions_and_twins(self) -> None:
        older = [self._entry("2026-05-20", "21/70", [
            self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "1. Beratung")]),
            self._item(2, [("SPD", 100)], [self._pos("L", "Lead-Antrag")]),
        ])]
        current = [self._entry("2026-06-10", "21/82", [
            # asymmetric twins: B is only a twin here, but was a position in KW 21 -> trace
            self._item(1, [("SPD", 100)] * 5, [self._pos("A", "Antrag A", twins=[("B", "Gesetz B", "Gesetzgebung", "2. Beratung")])]),
            # mitberaten-only with no earlier position anywhere -> no trace
            self._item(2, [("SPD", 100)] * 4, [self._pos("C", "Antrag C", twins=[("D", "Antrag D", "Antrag", "Beratung")])]),
            # lead id preferred: both L and M returned? only L did; the lead (Gesetzgebung M) has no history
            self._item(3, [("SPD", 100)] * 3, [self._pos("M", "Gesetz M", "Gesetzgebung", "1. Beratung"), self._pos("L", "Lead-Antrag")]),
            # no ids at all -> no trace
            self._item(4, [("SPD", 100)] * 2, []),
        ])]
        radar, _ = self._radar(current, older=older)
        by_index = {row["index"]: row for row in radar["rows"]}
        self.assertEqual(by_index[1]["trace"]["vorgang_id"], "B")
        self.assertEqual(by_index[1]["trace"]["first"]["label"], "KW 21/2026")
        self.assertEqual(by_index[1]["trace"]["first"]["vorgangsposition"], "1. Beratung")
        self.assertEqual(by_index[1]["trace"]["current_position"], "2. Beratung")
        self.assertIsNone(by_index[2]["trace"])
        self.assertEqual(by_index[3]["trace"]["vorgang_id"], "L")  # lead M has no history, so L
        self.assertIsNone(by_index[4]["trace"])

    def test_one_procedure_in_two_current_tops_traces_each_to_the_earlier_week(self) -> None:
        older = [self._entry("2026-05-20", "21/70", [self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "1. Beratung")])])]
        current = [self._entry("2026-06-10", "21/82", [
            self._item(1, [("SPD", 100)] * 3, [self._pos("B", "Gesetz B", "Gesetzgebung", "2. Beratung")]),
            self._item(2, [("SPD", 100)] * 2, [self._pos("B", "Gesetz B", "Gesetzgebung", "3. Beratung")]),
        ])]
        radar, _ = self._radar(current, older=older)
        self.assertEqual(len(radar["rows"]), 2)
        for row in radar["rows"]:
            self.assertEqual(row["trace"]["first"]["label"], "KW 21/2026")

    def test_row_carries_summary_and_vote_flags(self) -> None:
        item = self._item(1, [("SPD", 100)] * 5, [self._pos("A", "Antrag A")])
        item["llm_summary"] = {"text": "Text", "source_chunks": [{"id": "C1"}]}
        item["votes"] = [{"id": "v1"}]
        no_chunks = self._item(2, [("SPD", 100)] * 2, [self._pos("B", "Antrag B")])
        no_chunks["llm_summary"] = {"text": "Text ohne Belege"}
        radar, _ = self._radar([self._entry("2026-06-10", "21/82", [item, no_chunks])])
        row, other = radar["rows"]
        self.assertEqual(row["speech_count"], 5)
        self.assertEqual(row["summary"]["text"], "Text")
        self.assertTrue(row["has_votes"])
        self.assertIsNone(other["summary"])
        self.assertFalse(other["has_votes"])

    def test_zero_speech_week_yields_nothing(self) -> None:
        radar, stats = self._radar([self._entry("2026-06-10", "21/82", [dict(self._item(1, []), xml_speech_count=0)])])
        self.assertEqual(stats["speech_count"], 0)
        self.assertEqual(radar, {"rows": [], "formats": [], "remaining": []})

    def test_occurrence_index_dedups_within_a_top_and_stops_at_the_current_week(self) -> None:
        # B is a position and its own twin inside one TOP (real DIP shape): one record, as position.
        current = self._entry("2026-06-10", "21/82", [
            self._item(1, [("SPD", 100)], [
                self._pos("B", "Gesetz B", "Gesetzgebung", "2. Beratung", twins=[("B", "Gesetz B", "Gesetzgebung", "2. Beratung")]),
                self._pos("", "Ohne Id"),
            ]),
            self._item(2, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "2. Beratung")]),
        ])
        later = self._entry("2026-06-17", "21/85", [self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "3. Beratung")])])
        weeks = pulse_html.group_entries_by_week([current, later])
        index = pulse_html.vorgang_occurrences(weeks, (2026, 24))
        self.assertEqual(sorted(index), ["B"])
        self.assertEqual([(o["index"], o["twin"]) for o in index["B"]], [(1, False), (2, False)])
        self.assertNotIn((2026, 25), {o["week"] for o in index["B"]})
        # The current week is included when asked for a later one, in week order.
        self.assertEqual([o["week"] for o in pulse_html.vorgang_occurrences(weeks, (2026, 25))["B"]], [(2026, 24), (2026, 24), (2026, 25)])

    def test_undated_sittings_in_topic_row_and_in_the_tie_sort(self) -> None:
        older = self._entry("2026-05-20", "21/70", [self._item(1, [("SPD", 100)], [self._pos("B", "Gesetz B", "Gesetzgebung", "1. Beratung")])])
        weeks = pulse_html.group_entries_by_week([older])
        index = pulse_html.vorgang_occurrences(weeks, (2026, 24))
        item = dict(self._item(3, [("SPD", 100)] * 2, [self._pos("B", "Gesetz B", "Gesetzgebung", "2. Beratung")]), votes=[{"id": "v1", "title": "Namentlich"}])
        undated = self._entry("", "21/99", [item])
        row = pulse_html.topic_row(item, undated, total=10, occurrences=index, dossier_href="protocols/x.html")
        # No week of its own: the sitting cannot be placed in time, so no trace
        # is claimed even though the Vorgang is indexed for KW 21.
        self.assertIsNone(row["trace"])
        self.assertTrue(row["has_votes"])
        self.assertEqual(row["datum"], "")  # passed through raw; the sort treats it as date.min
        self.assertEqual((row["speech_count"], row["share"]), (2, 20.0))
        self.assertEqual(row["dossier_href"], "protocols/x.html")
        # A sitting in the same week as the only appearance has nothing earlier to trace.
        same_week = self._entry("2026-05-22", "21/71", [item])
        row = pulse_html.topic_row(item, same_week, total=10, occurrences=index, dossier_href="protocols/y.html")
        self.assertIsNone(row["trace"])
        # In the ranking, an undated sitting sorts after a dated one within a tie.
        dated = self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100)] * 2, [self._pos("P1", "Datiert")])])
        undated = self._entry("", "21/99", [self._item(1, [("SPD", 100)] * 2, [self._pos("P2", "Undatiert")])])
        index = pulse_html.vorgang_occurrences(pulse_html.group_entries_by_week([dated]), (2026, 24))
        radar = pulse_html.week_topic_rows([undated, dated], index, total=4, dossier_href_for=self._href)
        self.assertEqual([r["dokumentnummer"] for r in radar["rows"]], ["21/82", "21/99"])
        self.assertEqual(radar["remaining"], [])

    def test_remaining_keeps_unnumbered_sittings_apart(self) -> None:
        # Two sittings without a dokumentnummer must not merge into one "Weitere" bucket;
        # the sitting is told apart by its page and labelled by the page stem.
        def sitting(page: str, indexes: list[int]) -> dict:
            entry = self._entry("2026-06-10", "", [self._item(i, [("SPD", 100)] * 2, [self._pos(f"P{page}{i}", f"Thema {i}")]) for i in indexes])
            entry["page_path"] = Path(page)
            return entry
        first = sitting("plenarprotokoll-21-98.html", [1, 2, 3])
        second = sitting("plenarprotokoll-21-99.html", [1, 2])
        index = pulse_html.vorgang_occurrences(pulse_html.group_entries_by_week([first, second]), (2026, 24))
        radar = pulse_html.week_topic_rows([first, second], index, total=10, dossier_href_for=self._href, rank_limit=1, hard_cap=1)
        self.assertEqual(len(radar["rows"]), 1)
        self.assertEqual(radar["rows"][0]["page_path"], Path("plenarprotokoll-21-98.html"))
        self.assertEqual(
            radar["remaining"],
            [("plenarprotokoll-21-98", Path("plenarprotokoll-21-98.html"), 2), ("plenarprotokoll-21-99", Path("plenarprotokoll-21-99.html"), 2)],
        )


class VoteKeyTests(unittest.TestCase):
    def test_a_numeric_vote_id_is_its_text(self) -> None:
        # pregate-literal: EXPORT_FORMAT=42 the 42 is the id of a vote, not the export format
        self.assertEqual(pulse_html.vote_key({"id": 42, "title": "x"}), "42")


class LegacyVoteShapeTests(unittest.TestCase):
    """derive.require_vote_shape on report load: a stale report fails loudly, never drops votes."""

    def test_a_singular_vote_or_an_id_less_vote_is_refused_on_every_load(self) -> None:
        shapes = {
            "singular": {"index": 1, "vote": {"id": "v1", "title": "Alt"}},
            "no id": {"index": 1, "votes": [{"title": "Ohne Id", "date": "2026-06-10"}]},
            "blank id": {"index": 1, "votes": [{"id": "  ", "title": "Leere Id", "date": "2026-06-10"}]},
        }
        for label, item in shapes.items():
            for strict in (False, True):
                with self.subTest(shape=label, strict=strict), tempfile.TemporaryDirectory() as tmp:
                    data = Path(tmp) / "data"
                    data.mkdir()
                    report = {"protocol": {"dokumentnummer": "21/82"}, "agenda_items": [item]}
                    (data / "plenarprotokoll-21-82.json").write_text(json.dumps(report), encoding="utf-8")
                    with self.assertRaisesRegex(build_site.CachedReportError, "plenarprotokoll-21-82.json"):
                        build_site.load_existing_detail_entries(
                            Path(tmp), [{"dokumentnummer": "21/82"}], strict=strict
                        )

    # Value: protects=a stale-shape report of a sitting on the exclusion record loads (no caller reads its shape), while the same report unlisted still raises; fails_when=require_vote_shape runs on a recorded-excluded sitting again and one stale file stops every build; why_new=TODOS.md "A stale cached report of an excluded sitting stops every build"; seam=load_existing_detail_entries
    def test_a_stale_report_of_a_recorded_excluded_sitting_loads(self) -> None:
        report = {"protocol": {"dokumentnummer": "21/82"}, "agenda_items": [{"index": 1, "vote": {"id": "v1"}}]}
        record = {"exclusions": [{"document_number": "21/82", "reason": "source_defect", "reason_detail": "test fixture"}]}
        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                (data / "plenarprotokoll-21-82.json").write_text(json.dumps(report), encoding="utf-8")
                catalog = [{"dokumentnummer": "21/82"}]
                with self.assertRaises(build_site.CachedReportError):
                    build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)
                # Value (ship coverage audit): protects=a caller's own exclusion list (an online run's: the record plus
                #   --exclude-document-number, minus --include-document-number) decides the shape refusal, not the record;
                #   fails_when=the shape branch reads recorded_exclusions again, so a newly excluded stale sitting stops
                #   the run and one taken back persists without its votes; why_new=only the record was tested; seam=none;
                #   no_claim=main's own computation of the list (test_backfill covers it for duplicates)
                self.assertEqual(len(build_site.load_existing_detail_entries(
                    Path(tmp), catalog, strict=strict, excluded=[" 21/82"])), 1)
                (data / "coverage-exclusions.json").write_text(json.dumps(record), encoding="utf-8")
                entries = build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)
                self.assertEqual([entry["report"]["protocol"]["dokumentnummer"] for entry in entries], ["21/82"])
                with self.assertRaises(build_site.CachedReportError):
                    build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict, excluded=[])

    # Value: protects=a second cached report of a catalog sitting (a stray "… copy.json" that sorts before the canonical file, or an "…_old.json" after it) stops every load, strict or lenient, naming both files and its own fix, while a copy of an excluded sitting or of one outside the catalog loads as before; fails_when=merge_detail_entries silently keeps whichever file sorts last and persists it; why_new=TODOS "Cut rule 4 and gate check 8" item 8; seam=load_existing_detail_entries
    def test_a_second_report_of_a_sitting_is_refused(self) -> None:
        report = {"protocol": {"dokumentnummer": "21/82"}, "agenda_items": []}
        record = {"exclusions": [{"document_number": "21/82", "reason": "source_defect", "reason_detail": "test fixture"}]}
        for copy_name in ("plenarprotokoll-21-82 copy.json", "plenarprotokoll-21-82_old.json"):
            for strict in (False, True):
                with self.subTest(copy=copy_name, strict=strict), tempfile.TemporaryDirectory() as tmp:
                    data = Path(tmp) / "data"
                    data.mkdir()
                    for name in ("plenarprotokoll-21-82.json", copy_name):
                        (data / name).write_text(json.dumps(report), encoding="utf-8")
                    with self.assertRaises(build_site.CachedReportError) as caught:
                        build_site.load_existing_detail_entries(Path(tmp), [{"dokumentnummer": "21/82"}], strict=strict)
                    self.assertIn("plenarprotokoll-21-82.json", str(caught.exception))
                    self.assertIn(copy_name, str(caught.exception))
                    self.assertIn("both hold the report of 21/82", str(caught.exception))
                    self.assertEqual(caught.exception.numbers, ["21/82"])
                    self.assertEqual(build_site.cached_report_fix(caught.exception),
                                     "Fix: keep the one report of that sitting in data/, under plenarprotokoll-<WP>-<Nr>.json, "
                                     "and move the other out; then re-run")
                    self.assertEqual(build_site.load_existing_detail_entries(
                        Path(tmp), [{"dokumentnummer": "21/81"}], strict=strict), [])
                    (data / "coverage-exclusions.json").write_text(json.dumps(record), encoding="utf-8")
                    self.assertEqual(len(build_site.load_existing_detail_entries(
                        Path(tmp), [{"dokumentnummer": "21/82"}], strict=strict)), 2)

    # Value: protects=two cached reports of different sittings that carry one DIP protocol id stop every load, strict or lenient, naming both files and re-fetching both sittings (only the kept one where the other is excluded), unless both sittings are excluded; fails_when=the loader guards the Dokumentnummer only and merge_detail_entries, keyed by protocol id first, silently replaces one report with the other; why_new=TODOS "Cut rule 4 and gate check 8" item 9; seam=load_existing_detail_entries
    def test_two_reports_with_one_protocol_id_are_refused(self) -> None:
        reports = {
            "plenarprotokoll-21-81.json": {"protocol": {"dokumentnummer": "21/81", "id": "5800"}, "agenda_items": []},
            "plenarprotokoll-21-82.json": {"protocol": {"dokumentnummer": "21/82", "id": "5800"}, "agenda_items": []},
        }
        catalog = [{"dokumentnummer": "21/81"}, {"dokumentnummer": "21/82"}]

        def record(*numbers: str) -> str:
            return json.dumps({"exclusions": [
                {"document_number": n, "reason": "source_defect", "reason_detail": "test fixture"} for n in numbers]})

        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                for name, report in reports.items():
                    (data / name).write_text(json.dumps(report), encoding="utf-8")
                for exclusions in ((), ("21/81",), ("21/82",)):
                    if exclusions:
                        (data / "coverage-exclusions.json").write_text(record(*exclusions), encoding="utf-8")
                    with self.assertRaises(build_site.CachedReportError) as caught:
                        build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)
                    self.assertIn("plenarprotokoll-21-81.json", str(caught.exception))
                    self.assertIn("plenarprotokoll-21-82.json", str(caught.exception))
                    self.assertIn("both carry DIP protocol id 5800", str(caught.exception))
                    self.assertEqual(caught.exception.numbers, ["21/81", "21/82"])
                    if exclusions:
                        # An online update does not fetch the excluded sitting: only the kept one is re-fetched.
                        kept = "21/82" if exclusions == ("21/81",) else "21/81"
                        self.assertIn(f"--document-number {kept}", build_site.cached_report_fix(caught.exception))
                        self.assertEqual(build_site.cached_report_fix(caught.exception).count("--document-number"), 1)
                    else:
                        self.assertEqual(build_site.cached_report_fix(caught.exception),
                                         "Fix: move those reports out of data/, then re-fetch their sittings with an online "
                                         "update and --document-number 21/81 --document-number 21/82")
                for number in ("21/81", "21/82"):
                    entries = build_site.load_existing_detail_entries(Path(tmp), [{"dokumentnummer": number}], strict=strict)
                    self.assertEqual([e["report"]["protocol"]["dokumentnummer"] for e in entries], [number])
                self.assertEqual(build_site.load_existing_detail_entries(
                    Path(tmp), [{"dokumentnummer": "21/80"}], strict=strict), [])
                (data / "coverage-exclusions.json").write_text(record("21/81", "21/82"), encoding="utf-8")
                self.assertEqual(len(build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)), 2)
            # Two sittings with no protocol id share nothing.
            with self.subTest(strict=strict, ids=False), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                for name, report in reports.items():
                    without_id = {**report, "protocol": {"dokumentnummer": report["protocol"]["dokumentnummer"]}}
                    (data / name).write_text(json.dumps(without_id), encoding="utf-8")
                self.assertEqual(len(build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)), 2)

    # Value: protects=an offline build with no readable catalog lists both reports that share a protocol id, so the loader sees both and refuses them; fails_when=load_cached_protocols skips a report whose id is already listed and the second report never reaches the guard, so the build silently drops a sitting; why_new=plan review of cached-input-loaders (R3); seam=load_cached_protocols + load_existing_detail_entries
    def test_an_offline_load_with_no_catalog_refuses_one_id_under_two_numbers(self) -> None:
        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                for number in ("21/81", "21/82"):
                    report = {"protocol": {"dokumentnummer": number, "id": "5800"}, "agenda_items": []}
                    (data / f"plenarprotokoll-{number.replace('/', '-')}.json").write_text(json.dumps(report), encoding="utf-8")
                protocols = build_site.load_cached_protocols(Path(tmp))
                self.assertEqual(sorted(p["dokumentnummer"] for p in protocols), ["21/81", "21/82"])
                with self.assertRaises(build_site.CachedReportError) as caught:
                    build_site.load_existing_detail_entries(Path(tmp), protocols, strict=strict)
                self.assertIn("plenarprotokoll-21-81.json", str(caught.exception))
                self.assertIn("plenarprotokoll-21-82.json", str(caught.exception))

    # Value: protects=a copy of an excluded sitting that carries an active sitting's protocol id stops the load whichever file sorts first, so it cannot take the active sitting's place in merge_detail_entries; fails_when=the guard reports only the first key it matches and the number match on the excluded copy hides the id clash; why_new=plan review of cached-input-loaders (R2); seam=load_existing_detail_entries
    def test_an_excluded_copy_with_an_active_sittings_id_is_refused(self) -> None:
        active = {"protocol": {"dokumentnummer": "21/80", "id": "5800"}, "agenda_items": []}
        excluded = {"protocol": {"dokumentnummer": "21/81", "id": "5801"}, "agenda_items": []}
        copy = {"protocol": {"dokumentnummer": "21/81", "id": "5800"}, "agenda_items": []}
        catalog = [{"dokumentnummer": "21/80"}, {"dokumentnummer": "21/81"}]

        def record(*numbers: str) -> str:
            return json.dumps({"exclusions": [
                {"document_number": n, "reason": "source_defect", "reason_detail": "test fixture"} for n in numbers]})

        for order in itertools.permutations((active, excluded, copy)):
            names = dict(zip(("plenarprotokoll-a.json", "plenarprotokoll-b.json", "plenarprotokoll-c.json"), order))
            name_of = {id(report): name for name, report in names.items()}
            for strict in (False, True):
                with self.subTest(order=list(names.values()), strict=strict), tempfile.TemporaryDirectory() as tmp:
                    data = Path(tmp) / "data"
                    data.mkdir()
                    for name, report in names.items():
                        (data / name).write_text(json.dumps(report), encoding="utf-8")
                    (data / "coverage-exclusions.json").write_text(record("21/81"), encoding="utf-8")
                    with self.assertRaises(build_site.CachedReportError) as caught:
                        build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)
                    self.assertIn(name_of[id(active)], str(caught.exception))
                    self.assertIn(name_of[id(copy)], str(caught.exception))
                    self.assertIn("both carry DIP protocol id 5800", str(caught.exception))
                    self.assertEqual(sorted(caught.exception.numbers), ["21/80", "21/81"])
                    (data / "coverage-exclusions.json").write_text(record("21/80", "21/81"), encoding="utf-8")
                    self.assertEqual(len(build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)), 3)

    # Value: protects=the fix of a refused repeat that involves an excluded sitting names that sitting, says to move its report out of data/ and re-fetches only the kept sitting, because an online update does not fetch an excluded sitting; fails_when=the fix tells to re-fetch both sittings with --document-number, the excluded one included; why_new=ship review of cached-input-loaders (native adversarial pass), TODOS "Cut rule 4 and gate check 8" item 23; seam=load_existing_detail_entries
    def test_a_refused_repeat_with_an_excluded_sitting_does_not_tell_to_refetch_it(self) -> None:
        reports = {"plenarprotokoll-21-80.json": {"protocol": {"dokumentnummer": "21/80", "id": "5800"}, "agenda_items": []},
                   "plenarprotokoll-21-81.json": {"protocol": {"dokumentnummer": "21/81", "id": "5800"}, "agenda_items": []}}
        catalog = [{"dokumentnummer": "21/80"}, {"dokumentnummer": "21/81"}]
        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                for name, report in reports.items():
                    (data / name).write_text(json.dumps(report), encoding="utf-8")
                (data / "coverage-exclusions.json").write_text(json.dumps({"exclusions": [
                    {"document_number": "21/81", "reason": "source_defect", "reason_detail": "test fixture"}]}), encoding="utf-8")
                with self.assertRaises(build_site.CachedReportError) as caught:
                    build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)
                fix = build_site.cached_report_fix(caught.exception)
                self.assertIn("excluded sitting 21/81", fix)
                self.assertIn("--include-document-number", fix)
                self.assertIn("--document-number 21/80", fix)
                self.assertNotIn("--document-number 21/81", fix)
                # Two kept sittings keep the default fix: re-fetch both.
                (data / "coverage-exclusions.json").unlink()
                with self.assertRaises(build_site.CachedReportError) as caught:
                    build_site.load_existing_detail_entries(Path(tmp), catalog, strict=strict)
                self.assertIn("--document-number 21/80 --document-number 21/81", build_site.cached_report_fix(caught.exception))

    # Value: protects=an online update meets a cached report that is not UTF-8 as a warning and a fresh fetch, not a traceback; fails_when=load_existing_report catches only JSONDecodeError, so UnicodeDecodeError (a ValueError) ends the run; why_new=TODOS "Cut rule 4 and gate check 8" item 19; seam=none
    def test_load_existing_report_warns_on_a_report_that_is_not_utf8(self) -> None:
        for name, content in (("not UTF-8", b"\xff\xfe{"), ("not JSON", b"{")):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                report_path, _, _ = build_site.report_paths(Path(tmp), "21/81")
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_bytes(content)
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertIsNone(build_site.load_existing_report(Path(tmp), {"dokumentnummer": "21/81"}))
                self.assertIn("Could not reuse existing dossier report", err.getvalue())

    # Value: protects=a stale report outside the build's catalog, or one whose "vote"/"votes" value is null or empty, loads without stopping the build; fails_when=the check runs before the catalog filter or tests key presence, so one unused file stops every build; why_new=B4 ship review (2026-10-22); seam=none
    def test_an_out_of_catalog_stale_report_and_an_empty_vote_value_do_not_stop_a_load(self) -> None:
        reports = {
            "21-81": {"protocol": {"dokumentnummer": "21/81"}, "agenda_items": [{"index": 1, "vote": {"id": "v1"}}]},
            "21-82": {"protocol": {"dokumentnummer": "21/82"}, "agenda_items": [
                {"index": 1, "vote": None, "votes": None}, {"index": 2, "vote": {}, "votes": []},
            ], "sitting_votes": None},
        }
        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                for stem, report in reports.items():
                    (data / f"plenarprotokoll-{stem}.json").write_text(json.dumps(report), encoding="utf-8")
                entries = build_site.load_existing_detail_entries(
                    Path(tmp), [{"dokumentnummer": "21/82"}], strict=strict
                )
                self.assertEqual([entry["report"]["protocol"]["dokumentnummer"] for entry in entries], ["21/82"])

    # Value: protects=the standalone renderer refuses a stale vote shape instead of rendering a sitting without its votes; fails_when=render_dossier stores a singular "vote" as no votes; why_new=B4 ship review (2026-10-22); seam=none
    def test_the_standalone_renderer_refuses_a_stale_vote_shape(self) -> None:
        for reason, votes in (
            ('singular "vote"', {"vote": {"id": "v1"}}),
            ("not a list", {"votes": {}}),
            ("has no id", {"votes": [{"id": " "}]}),
        ):
            with self.subTest(votes=votes), self.assertRaisesRegex(ValueError, reason):
                render_dossier.render({"protocol": {"id": "p1"}, "agenda_items": [{"index": 1, **votes}]})

    # Value: protects=a build stopped by a stale cached report ends with an ERROR line naming the file and a fix that works (move it out, then update online), not a traceback; fails_when=a lenient call site lets CachedReportError escape main, or the message points back to the online update that just failed; why_new=the load refusal was tested, its call sites in main were not; seam=none; no_claim=the online entry point (same handler, needs a DIP client)
    def test_a_build_stopped_by_a_stale_report_names_the_file_and_the_fix(self) -> None:
        # Each refusal names where the bad vote sits: the TOP, or sitting_votes.
        shapes = {
            "TOP 1: a roll-call vote has no id": {"agenda_items": [{"index": 1, "votes": [{"id": " "}]}]},
            'TOP 1 has a singular "vote"': {"agenda_items": [{"index": 1, "vote": {"id": "v1"}}]},
            "TOP 1: roll-call votes are not a list": {"agenda_items": [{"index": 1, "votes": 5}]},
            "sitting_votes: roll-call votes are not a list": {"agenda_items": [], "sitting_votes": {}},
            "sitting_votes: a roll-call vote has no id": {"agenda_items": [], "sitting_votes": [{"id": ""}]},
        }
        for (reason, shape), mode in itertools.product(shapes.items(), ("offline", "fetch_xml")):
            with self.subTest(reason=reason, mode=mode), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                report = {"protocol": {"dokumentnummer": "21/82"}, **shape}
                (data / "plenarprotokoll-21-82.json").write_text(json.dumps(report), encoding="utf-8")
                args = SimpleNamespace(
                    output_dir=Path(tmp), database_path=None, offline=mode == "offline",
                    week=None, today=None, fetch_xml=mode == "fetch_xml",
                )
                with (
                    mock.patch.object(build_site, "parse_args", return_value=args),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=[{"dokumentnummer": "21/82"}]),
                    mock.patch.object(build_site, "render_site") as render_site,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                ):
                    self.assertEqual(build_site.main(), 1)
                render_site.assert_not_called()
                self.assertIn("ERROR [cached input]: ", stderr.getvalue())
                self.assertIn("plenarprotokoll-21-82.json", stderr.getvalue())
                self.assertIn(reason, stderr.getvalue())
                self.assertIn(
                    "Fix: move that report out of data/, then re-fetch its sitting with an online update "
                    "and --document-number 21/82",
                    stderr.getvalue(),
                )

    # Value: protects=the two online load sites of main (the --backfill-incomplete scan and the cached-dossier merge) end a build on a stale cached report with the same ERROR line, fix and exit 1 as the offline sites, before any dossier is fetched; fails_when=either site loses its CachedReportError handler so the build dies with a traceback, or the handler returns before the message names the file; why_new=the offline test above reaches only the --offline and --fetch-xml sites; seam=none; no_claim=the DIP client and catalog fetch (patched out)
    def test_an_online_build_stopped_by_a_stale_report_names_the_file_and_the_fix(self) -> None:
        item = {"index": 1, "vote": {"id": "v1"}}
        for backfill in (True, False):
            with self.subTest(backfill_incomplete=backfill), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                report = {"protocol": {"dokumentnummer": "21/82"}, "agenda_items": [item]}
                (data / "plenarprotokoll-21-82.json").write_text(json.dumps(report), encoding="utf-8")
                protocols = [{"dokumentnummer": "21/82"}]
                args = SimpleNamespace(
                    output_dir=Path(tmp), database_path=None, offline=False,
                    week=None, today=None, api_key="test-key", no_abgeordnetenwatch=True, sleep=0,
                    protocol_wahlperiode=0, backfill_incomplete=backfill, document_number=None, limit=None,
                    detail_limit=None, dossier_document_number=[],
                )
                with (
                    mock.patch.object(build_site, "parse_args", return_value=args),
                    mock.patch.object(build_site.dip, "ApiClient"),
                    mock.patch.object(build_site, "fetch_protocols", return_value=protocols),
                    mock.patch.object(build_site, "select_acquisition_protocols", return_value=protocols),
                    mock.patch.object(build_site, "protocols_for_detail_pages", return_value=protocols),
                    mock.patch.object(
                        build_site, "add_explicit_dossier_protocols", return_value=(protocols, protocols)
                    ),
                    mock.patch.object(build_site, "render_site") as render_site,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                ):
                    self.assertEqual(build_site.main(), 1)
                render_site.assert_not_called()
                self.assertIn("ERROR [cached input]: ", stderr.getvalue())
                self.assertIn("plenarprotokoll-21-82.json", stderr.getvalue())
                self.assertIn("move that report out of data/, then re-fetch its sitting", stderr.getvalue())
                # Both runs name the sitting's own number; the backfill run says
                # it is a separate update, because parse_args refuses the pair.
                self.assertIn("--document-number 21/82", stderr.getvalue())
                self.assertNotIn("<its number>", stderr.getvalue())
                self.assertEqual(
                    "cannot be combined with --backfill-incomplete" in stderr.getvalue(), backfill
                )

    # Value: protects=each of the four [cached input] errors that print a loader's fix (--fetch-xml, offline render, --backfill-incomplete, online update) ends with exactly one period, whether the fix ends in one or not; fails_when=main prints f"{exc}. {fix}" and a fix without a final period (the duplicate-report fix) ends the line unterminated; why_new=TODOS "Cut rule 4 and gate check 8" item 13; seam=main with load_existing_detail_entries stubbed
    def test_each_cached_input_error_ends_with_one_period(self) -> None:
        online = dict(api_key="test-key", no_abgeordnetenwatch=True, sleep=0, protocol_wahlperiode=0,
                      document_number=None, limit=None, detail_limit=None, dossier_document_number=[])
        modes = {
            "fetch_xml": dict(offline=False, fetch_xml=True),
            "offline": dict(offline=True, fetch_xml=False),
            "backfill_incomplete": dict(offline=False, backfill_incomplete=True, **online),
            "online": dict(offline=False, backfill_incomplete=False, **online),
        }
        protocols = [{"dokumentnummer": "21/82"}]
        for (mode, extra), fix in itertools.product(modes.items(), ("Fix: read the shape.", "Fix: move it out; then re-run")):
            with self.subTest(mode=mode, fix=fix), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "data").mkdir()
                args = SimpleNamespace(output_dir=Path(tmp), database_path=None, week=None, today=None, **extra)
                refusal = build_site.CachedReportError("x", ["21/82"], fix=fix)
                with (
                    mock.patch.object(build_site, "parse_args", return_value=args),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=protocols),
                    mock.patch.object(build_site, "load_existing_detail_entries", side_effect=refusal),
                    mock.patch.object(build_site.dip, "ApiClient"),
                    mock.patch.object(build_site, "fetch_protocols", return_value=protocols),
                    mock.patch.object(build_site, "select_acquisition_protocols", return_value=protocols),
                    mock.patch.object(build_site, "protocols_for_detail_pages", return_value=protocols),
                    mock.patch.object(build_site, "add_explicit_dossier_protocols", return_value=(protocols, protocols)),
                    mock.patch.object(build_site, "render_site") as render_site,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                ):
                    self.assertEqual(build_site.main(), 1)
                render_site.assert_not_called()
                line = next(l for l in stderr.getvalue().splitlines(keepends=True) if l.startswith("ERROR [cached input]: x. "))
                self.assertRegex(line, r"[^.]\.\n\Z")

    # Value: protects=the printed fix names every refused sitting's number and falls back to a placeholder only when none is known; fails_when=cached_report_fix drops a number or prints "--document-number" for an unnumbered report; why_new=TODOS "Stale cached-report error lines: polish"; seam=none
    def test_the_cached_report_fix_names_each_known_number(self) -> None:
        fix = build_site.cached_report_fix
        error = build_site.CachedReportError
        self.assertEqual(fix(error("x")), build_site.CACHED_REPORT_FIX)
        self.assertIn("<its number>", fix(error("x", [None, ""])))
        self.assertTrue(fix(error("x", ["21/82"])).endswith("--document-number 21/82"))
        self.assertIn(
            "move those reports out of data/, then re-fetch their sittings with an online update and "
            "--document-number 21/82 --document-number 21/83",
            fix(error("x", ["21/82", "21/83"])),
        )

    # Value: protects=a --backfill-incomplete run's fix keeps the error's own fix and numbers and, wherever it names --document-number, says that flag is a separate run (parse_args refuses it beside --backfill-incomplete) and when a backfill re-run acquires the sitting again; fails_when=backfill_report_fix drops exc.fix or a number, or appends the note to a fix without --document-number; why_new=TODOS "Stale cached-report error lines: polish" point 1; seam=none
    def test_the_backfill_fix_says_document_number_is_a_separate_run(self) -> None:
        fix = build_site.backfill_report_fix
        error = build_site.CachedReportError
        note = build_site.BACKFILL_DOCUMENT_NUMBER_NOTE
        one = fix(error("x", ["21/82"]))
        self.assertTrue(one.startswith(build_site.cached_report_fix(error("x", ["21/82"]))))
        self.assertTrue(one.endswith(f"({note})"))
        self.assertIn("--document-number 21/82 --document-number 21/83", fix(error("x", ["21/82", "21/83"])))
        own = "Fix: run --fetch-xml, then --offline --repersist; 1 of them have no xml_url: move them out of data/, then re-fetch their sittings with an online update and --document-number 21/82"
        self.assertEqual(fix(error("x", fix=own)), f"{own} ({note})")
        self.assertEqual(fix(error("x", fix="Fix: delete the XML")), "Fix: delete the XML")
        # The note names each condition incomplete_sitting_protocols and main apply.
        for condition in ("Wahlperiode 18", "--protocol-wahlperiode", "not excluded", "XML"):
            self.assertIn(condition, note)


    # Value: protects=a refusal of stale-rule reports tells the operator to fetch the missing XML, and names for a re-fetch only the reports that have no xml_url; fails_when=the fix tells the operator to move every stale report out of data/ (a whole pre-A1 cache) when --fetch-xml would do; why_new=code review of the cached-report polish (2026-10-30); seam=none
    def test_stale_rule_refusal_re_fetches_only_reports_without_xml_url(self) -> None:
        def stale(number: str, xml_url: str | None) -> dict[str, Any]:
            protocol = {"dokumentnummer": number, **({"xml_url": xml_url} if xml_url else {})}
            return {"report": {"protocol": protocol, "validation_summary": {}}}

        fetchable = [stale("21/1", "https://dserver.bundestag.de/btp/21/21001.xml"), stale("21/2", "https://dserver.bundestag.de/btp/21/21002.xml")]
        with self.assertRaises(build_site.CachedReportError) as caught:
            build_site.require_parsed_reports(fetchable)
        self.assertIn("(21/1, 21/2)", str(caught.exception))
        self.assertEqual(build_site.cached_report_fix(caught.exception), "Fix: run --fetch-xml, then --offline --repersist")

        with self.assertRaises(build_site.CachedReportError) as caught:
            build_site.require_parsed_reports([*fetchable, stale("21/3", None)])
        fix = build_site.cached_report_fix(caught.exception)
        self.assertTrue(fix.startswith("Fix: run --fetch-xml, then --offline --repersist; 1 of them have no xml_url"))
        self.assertTrue(fix.endswith("with an online update and --document-number 21/3"))
        self.assertNotIn("21/1", fix)


class VoteContextPageWiringTests(unittest.TestCase):
    # Value: protects=what the store holds of a sitting reaches the written dossier page, so "Worum es geht" shows the DIP abstract persist stored; fails_when=write_report_files or rebuild_cached_detail_pages stops passing it on, so every live page shows no votes; why_new=the panel tests call the renderer directly, no test went through the page writers; seam=none; no_claim=the online fetch that fills the cache (fixture cache)
    def test_the_page_writers_hand_the_stored_votes_to_the_page(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "Rentenpaket", "document_numbers": ["21/100"],
                "detail_url": "https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=1"}
        report = {
            "protocol": {"dokumentnummer": "21/82", "wahlperiode": 21, "datum": "2026-06-10", "titel": "Sitzung"},
            "agenda_items": [{"index": 1, "votes": [vote], "api": {}}],
        }
        cache = {
            "version": 1,
            "vorgaenge": {"vg-1": {"titel": "Rentengesetz", "abstract": "Der Vorgang sichert die Rente."}},
            "dokumentnummern": {"21/100": ["vg-1"]},
        }
        [entry] = _site_store_fixture.persistable([{"report": report}])
        report = entry["report"]
        with tempfile.TemporaryDirectory() as tmp:
            path = _site_store_fixture.build_site_store(Path(tmp) / "site", [entry], vorgang_cache=cache)
            stored = dict(build_site.StoredDossiers(path))
        writers = {
            "write_report_files": lambda out: build_site.write_report_files(report, out, stored=stored[report["protocol"]["id"]]),
            "rebuild_cached_detail_pages": lambda out: build_site.rebuild_cached_detail_pages(
                out, [], cached_entries=[{"report": report}], stored=stored
            ),
        }
        for name, write in writers.items():
            with self.subTest(writer=name), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "data").mkdir()
                (Path(tmp) / "protocols").mkdir()
                write(Path(tmp))
                page = next(Path(tmp).rglob("plenarprotokoll-21-82.html")).read_text(encoding="utf-8")
                self.assertIn("Der Vorgang sichert die Rente.", page)
                self.assertIn("Rentengesetz · DIP", page)
                self.assertNotIn("Vorgang nicht abgerufen", page)


class VotesArchiveTests(unittest.TestCase):
    def _entry(self, datum: str, document_number: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        slug = document_number.replace("/", "-")
        return {
            "report": {
                "protocol": {"datum": datum, "dokumentnummer": document_number, "titel": "T"},
                "agenda_items": items,
            },
            "page_path": Path(f"plenarprotokoll-{slug}.html"),
        }

    def _item(self, index: int, votes: list[dict[str, Any]]) -> dict[str, Any]:
        # The heading carries its votes' titles: vote_links places a vote by title where no Drucksache is shared.
        heading = " / ".join(str(vote["title"]) for vote in votes if vote.get("title"))
        return {"index": index, "heading": heading, "votes": votes, "xml_drucksachen": [], "api": {}}

    def test_archive_keeps_explicit_bundesrat_issuer_for_document_pills(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/1"]}
        item = self._item(1, [vote])
        item["api"] = {"linked_drucksachen": [{"dokumentnummer": "21/1", "herausgeber": "BR", "url": "https://dip.bundestag.de/x"}]}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [item])])
        markup = _site_store_fixture.archive_page(rows)
        self.assertIn('href="https://dip.bundestag.de/x">BR-Drs. 21/1</a>', markup)

    def test_collect_deduplicates_a_vote_attached_to_two_agenda_items(self) -> None:
        shared = {"id": "v1", "date": "2026-06-10", "title": "Geteilt", "document_numbers": ["21/1"], "total": {"yes": 1, "no": 0}}
        first, second = self._item(1, [shared]), self._item(2, [shared])
        for item in (first, second):
            item["xml_drucksachen"] = [{"dokumentnummer": "21/1"}]  # shared with the vote: vote_links places it under both TOPs
        entry = self._entry("2026-06-10", "21/82", [first, second])
        rows = _site_store_fixture.archive_rows([entry])
        self.assertEqual(len(rows), 1)

    def test_render_index_shows_a_live_count_line_instead_of_a_metric_tile(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "total": {"yes": 1, "no": 0}}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        markup = _site_store_fixture.archive_page(rows)
        (count,) = Page(markup).select("[data-archive-count]")
        self.assertEqual((count.text(), count.attrs["data-total"], count.attrs["aria-live"]), ("1 Abstimmung", "1", "polite"))

    def test_a_tied_fraktion_has_no_position_and_no_chip(self) -> None:
        # A shared top count is no Mehrheitsvotum, so the Fraktion gets no
        # position in this vote; the stale cached leading_vote ("yes", what
        # max() used to pick on a tie) is ignored.
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "fractions": [
            {"name": "fraktionslos", "counts": {"yes": 1, "no": 1, "abstain": 0}, "leading_vote": "yes"},
            {"name": "SPD", "counts": {"yes": 100, "no": 3, "abstain": 0}, "leading_vote": "yes"},
            {"name": "AfD", "counts": {"yes": 0, "no": 80, "abstain": 0}, "leading_vote": "no"},
        ]}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        self.assertEqual(rows[0]["fraction_positions"], {"SPD": "yes", "AfD": "no"})
        markup = _site_store_fixture.archive_page(rows)
        self.assertNotIn('data-fraktion-chip="fraktionslos"', markup)
        self.assertIn('data-fraktion-chip="SPD"', markup)

    def test_a_fraktion_that_did_not_vote_has_no_position_and_no_chip(self) -> None:
        # Nobody voted: not an "absent" chip (the old pass-through of "absent").
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "fractions": [
            {"name": "FDP", "counts": {"yes": 0, "no": 0, "abstain": 0, "absent": 9}, "leading_vote": "absent"},
            {"name": "SPD", "counts": {"yes": 100, "no": 3, "abstain": 0}},
        ]}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        self.assertEqual(rows[0]["fraction_positions"], {"SPD": "yes"})
        markup = _site_store_fixture.archive_page(rows)
        self.assertNotIn('data-fraktion-chip="FDP"', markup)
        self.assertNotIn("absent", Page(markup).data("data-fraktion-positions")[0])

    def test_ja_plurality_below_half_of_the_votes_is_not_a_ja_majority(self) -> None:
        # The chip stays stricter than the Mehrheitsvotum, which is Ja here.
        fraction = {"counts": {"yes": 40, "no": 35, "abstain": 25}, "leading_vote": "yes"}
        self.assertEqual(build_site._fraction_position(fraction), "tie")
        self.assertEqual(
            build_site._fraction_position({"counts": {"yes": 51, "no": 30, "abstain": 19}}), "yes"
        )

    def test_rows_sort_reverse_chronological(self) -> None:
        older = self._entry(
            "2026-06-01", "21/80", [self._item(1, [{"id": "v-old", "date": "2026-06-01", "title": "Alt"}])]
        )
        newer = self._entry(
            "2026-06-10", "21/82", [self._item(1, [{"id": "v-new", "date": "2026-06-10", "title": "Neu"}])]
        )
        rows = _site_store_fixture.archive_rows([older, newer])
        self.assertEqual([row["vote"]["id"] for row in rows], ["v-new", "v-old"])

    def test_procedure_type_comes_from_the_matching_linked_drucksache(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/6561"]}
        item = {
            "index": 1,
            "votes": [vote],
            "xml_drucksachen": [],
            "api": {"linked_drucksachen": [{"dokumentnummer": "21/6561", "drucksachetyp": "Gesetzentwurf"}]},
        }
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [item])])
        self.assertEqual(rows[0]["procedure_type"], "Gesetzentwurf")

    def test_row_count_matches_the_persisted_store(self) -> None:
        report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
        entry = {"report": report, "page_path": Path("plenarprotokoll-x.html")}
        rows = _site_store_fixture.archive_rows([entry])
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.persist_report(conn, report)
                store_count = conn.execute("SELECT count(*) FROM votes").fetchone()[0]
            finally:
                conn.close()
        self.assertEqual(len(rows), store_count)

    def test_procedure_type_falls_back_to_em_dash_when_no_drucksache_matches(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/9999"]}
        item = {
            "index": 1,
            "heading": "T",  # the vote shares no number with the TOP: vote_links places it by title
            "votes": [vote],
            "xml_drucksachen": [],
            "api": {"linked_drucksachen": [{"dokumentnummer": "21/6561", "drucksachetyp": "Gesetzentwurf"}]},
        }
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [item])])
        self.assertEqual(rows[0]["procedure_type"], "–")

    # Value: protects=the archive column reads the sitting-wide map the committee line reads (D4); fails_when=the lookup stays per TOP; why_new=new fallback; seam=none
    def test_procedure_type_falls_back_to_a_drucksache_linked_under_another_top(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/6561"]}
        other = {
            "index": 2,
            "votes": [vote],  # the number is linked here, so vote_links places the vote here too
            "xml_drucksachen": [],
            "api": {"linked_drucksachen": [{"dokumentnummer": "21/6561", "drucksachetyp": "Beschlussempfehlung und Bericht"}]},
        }
        own = self._item(1, [vote])
        own["xml_drucksachen"] = [{"dokumentnummer": "21/6561"}]  # printed without a DIP type: the type comes from the other TOP
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [own, other])])
        self.assertEqual(rows[0]["procedure_type"], "Beschlussempfehlung und Bericht")

    def test_procedure_type_of_a_sitting_vote_comes_from_the_sitting_map(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/6561"]}
        # DIP spells the number "21/06561": the sitting map reads it as 21/6561, vote_links (plain strings) shares no number, so the vote stays a sitting vote.
        entry = self._entry(
            "2026-06-10",
            "21/82",
            [{"index": 1, "votes": [], "api": {"linked_drucksachen": [{"dokumentnummer": "21/06561", "drucksachetyp": "Antrag"}]}}],
        )
        entry["report"]["sitting_votes"] = [vote]
        rows = _site_store_fixture.archive_rows([entry])
        self.assertEqual(rows[0]["procedure_type"], "Antrag")

    def test_procedure_type_of_the_own_top_wins_over_the_sitting_map(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/1", "21/6561"]}
        own = {
            "index": 1,
            "votes": [vote],
            "xml_drucksachen": [],
            "api": {"linked_drucksachen": [{"dokumentnummer": "21/6561", "drucksachetyp": "Gesetzentwurf"}]},
        }
        other = {"index": 2, "votes": [vote], "api": {"linked_drucksachen": [{"dokumentnummer": "21/1", "drucksachetyp": "Antrag"}]}}  # vote_links links the vote here too
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [other, own])])
        self.assertEqual(rows[0]["procedure_type"], "Gesetzentwurf")

    # Value: protects=the store-built archive shows a vote's Drucksachen in the vote's own order, links each to the url its TOP printed, and lets the XML url and label win over DIP for that TOP only (R6); fails_when=vote_documents or agenda_item_documents lose their rank, or the link reads documents.url (one url per Drucksache across sittings) instead of the per-item url; why_new=A4 slice 1 reads links from the store; seam=none
    def test_store_links_keep_the_vote_order_and_the_per_item_url(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/2", "21/1"]}
        item = self._item(1, [vote])
        item["api"] = {"linked_drucksachen": [
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/2100001.pdf", "drucksachetyp": "Antrag"},
            {"dokumentnummer": "21/2", "url": "https://dserver.bundestag.de/btd/21/000/2100002.pdf", "drucksachetyp": "Gesetzentwurf"},
            # A second DIP link for 21/2 under the same TOP: the first url stays, as document_source_links reads it.
            {"dokumentnummer": "21/2", "url": "https://dserver.bundestag.de/btd/21/000/other.pdf", "drucksachetyp": "Gesetzentwurf"},
        ]}
        item["xml_drucksachen"] = [
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/first.pdf"},
            # The XML lists 21/1 again: its last url wins over the first and over DIP.
            {"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/2100001-xml.pdf"},
        ]
        # Another sitting prints 21/1 under a different url: documents.url can hold only one of them.
        elsewhere = self._item(1, [])
        elsewhere["xml_drucksachen"] = [{"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/2100001.pdf"}]
        rows = _site_store_fixture.archive_rows([
            self._entry("2026-06-10", "21/82", [item]), self._entry("2026-06-11", "21/83", [elsewhere]),
        ])
        row = next(row for row in rows if row["vote"]["id"] == "v1")
        self.assertEqual(row["vote"]["document_numbers"], ["21/2", "21/1"])
        self.assertEqual(row["document_links"], {
            "21/1": ("https://dserver.bundestag.de/btd/21/000/2100001-xml.pdf", "bundestag-xml"),
            "21/2": ("https://dserver.bundestag.de/btd/21/000/2100002.pdf", "bundestag-dip"),
        })
        # The type of the vote's first Drucksache in the TOP's DIP order (21/1 is listed first there).
        self.assertEqual(row["procedure_type"], "Antrag")
        markup = _site_store_fixture.archive_page(rows)
        self.assertLess(markup.index(">21/2</a>"), markup.index(">21/1</a>"))

    # Value: protects=data-fraktion-positions lists the Zusammenschlüsse in the order the source gives them, from vote_fractions.rank (R8), so the archive needs no key-order exemption; fails_when=the rank is dropped and the store returns fractions by party id or name; why_new=A4 slice 1; seam=none
    def test_store_fractions_keep_the_source_order(self) -> None:
        fractions = [
            {"name": "SPD", "counts": {"yes": 3, "no": 0, "abstain": 0, "absent": 0}},
            {"name": "AfD", "counts": {"yes": 0, "no": 2, "abstain": 0, "absent": 0}},
            {"name": "BSW (Gruppe)", "counts": {"yes": 1, "no": 0, "abstain": 0, "absent": 0}},
            {"name": "CDU/CSU", "counts": {"yes": 4, "no": 0, "abstain": 0, "absent": 0}},
            # A second spelling of the Gruppe: merged into its first-seen row.
            {"name": "Gruppe BSW", "counts": {"yes": 1, "no": 0, "abstain": 0, "absent": 0}},
        ]
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "fractions": fractions}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        self.assertEqual(list(rows[0]["fraction_positions"]), ["SPD", "AfD", "Gruppe BSW", "CDU/CSU"])
        self.assertEqual(
            list(rows[0]["fraction_positions"]), [row["name"] for row in build_site.derive.merge_fractions(fractions)]
        )

    # Value: protects=a vote whose source gave no total gets no Abweichler count from the store, where persist used to write 0 and vote_groups_cover_total then passed on invented zeros; fails_when=persist writes a missing total as 0 again or the adapter hands the rule 0 for NULL; why_new=A4 slice 1 (checklist class 5); seam=none
    def test_a_missing_total_leaves_the_abweichler_count_absent(self) -> None:
        members = [{"name": "A", "faction": "SPD", "vote": "yes"}, {"name": "B", "faction": "SPD", "vote": "no"}]
        fractions = [{"name": "SPD", "counts": {"yes": 1, "no": 1, "abstain": 0, "absent": 0}}]
        with_total = {"id": "v1", "date": "2026-06-10", "title": "T", "fractions": fractions, "members": members,
                      "total": {"yes": 1, "no": 1, "abstain": 0, "absent": 0}}
        partial_total = {**with_total, "id": "v2", "total": {"yes": 1, "no": 1, "abstain": 0}}
        no_total = {**with_total, "id": "v3", "total": {}}
        rows = _site_store_fixture.archive_rows(
            [self._entry("2026-06-10", "21/82", [self._item(1, [with_total, partial_total, no_total])])]
        )
        by_id = {row["vote"]["id"]: row for row in rows}
        # A tie has no Mehrheitsvotum, so nobody deviates: 0 where the total is complete.
        self.assertEqual([by_id[key]["abweichler"] for key in ("v1", "v2", "v3")], [0, None, None])
        self.assertEqual(by_id["v2"]["vote"]["total"], {"yes": 1, "no": 1, "abstain": 0, "absent": None})

    # Value: protects=a vote cited under two TOPs takes its links and Drucksachetyp from the lowest item_index, where derive.iter_report_votes first meets it; fails_when=the adapter picks another agenda_item_votes row (insertion or id order); why_new=A4 slice 1 (outside voice O3); seam=none
    def test_a_vote_under_two_tops_takes_the_links_of_the_lowest_item_index(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T", "document_numbers": ["21/1"]}
        first, second = self._item(1, [vote]), self._item(2, [vote])
        first["api"] = {"linked_drucksachen": [{"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/2100001.pdf", "drucksachetyp": "Antrag"}]}
        second["xml_drucksachen"] = [{"dokumentnummer": "21/1", "url": "https://dserver.bundestag.de/btd/21/000/2100001-xml.pdf"}]
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [first, second])])
        self.assertEqual(rows[0]["document_links"], {"21/1": ("https://dserver.bundestag.de/btd/21/000/2100001.pdf", "bundestag-dip")})

    # Value: protects=the archive links a vote's Drucksache that only another TOP of the sitting lists, as the Dossier panel does; fails_when=votes_archive_rows reads the links of the supplying TOP alone (vote 823 in 20/71 and Drucksache 20/3101); why_new=lost when the items got the DIP records of their own debate; seam=votes_archive_rows
    def test_the_archive_links_a_drucksache_another_top_of_the_sitting_lists(self) -> None:
        url = "https://dserver.bundestag.de/btd/20/031/2003101.pdf"
        vote = {"id": "v1", "date": "2022-11-25", "title": "T", "document_numbers": ["20/3101"]}
        # The vote's TOP prints the number without an address, as 20/71 does.
        own = {**self._item(1, [vote]), "xml_drucksachen": [{"dokumentnummer": "20/3101"}]}
        other = {"index": 2, "votes": [], "api": {"linked_drucksachen": [{"dokumentnummer": "20/3101", "url": url, "drucksachetyp": "Unterrichtung"}]}}
        rows = _site_store_fixture.archive_rows([self._entry("2022-11-25", "20/71", [own, other])])
        self.assertEqual([row["document_links"] for row in rows], [{"20/3101": (url, "bundestag-dip")}])

    # Value: protects=a vote without Drucksachen renders without a link list and with the dash type; fails_when=a vote with no vote_documents rows drops out of the archive or crashes the adapter; why_new=4 votes on the A3 store have none (outside voice O9); seam=none
    def test_a_vote_without_drucksachen_stays_in_the_archive(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "Ohne Drucksache"}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        self.assertEqual((rows[0]["vote"]["document_numbers"], rows[0]["procedure_type"]), ([], "–"))
        self.assertNotIn("Drucksachen", Page(_site_store_fixture.archive_page(rows)).text())

    # Value: protects=with no store file the archive is empty, as the Fakten pages are, rather than a crash; fails_when=votes_archive_rows opens a missing file (sqlite creates it, or mode=ro raises); why_new=A4 slice 1 reads the store; seam=none
    def test_no_store_file_gives_an_empty_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.sqlite"
            self.assertEqual(build_site.votes_archive_rows(path), [])
            self.assertFalse(path.exists())

    # Value: protects=the archive badge never reads a partial roll call as a count; fails_when=a gap counts as zero or the badge ignores completeness; why_new=badge is new (plan Slice 1); seam=none
    def test_the_abweichler_badge_shows_only_complete_counts(self) -> None:
        members = [
            {"name": "A", "faction": "SPD", "vote": "yes"},
            {"name": "B", "faction": "SPD", "vote": "yes"},
            {"name": "C", "faction": "SPD", "vote": "no"},
        ]
        fractions = [{"name": "SPD", "counts": {"yes": 2, "no": 1, "abstain": 0, "absent": 0}}]
        total = {"yes": 2, "no": 1, "abstain": 0, "absent": 0}
        complete = {"id": "v1", "date": "2026-06-10", "title": "T", "fractions": fractions, "members": members, "total": total}
        partial = {"id": "v2", "date": "2026-06-10", "title": "U", "fractions": fractions, "members": members[:2], "total": total}
        unanimous = {"id": "v3", "date": "2026-06-10", "title": "V", "fractions": [
            {"name": "SPD", "counts": {"yes": 2, "no": 0, "abstain": 0, "absent": 0}}], "members": members[:2],
            "total": {**total, "no": 0}}
        # no_members: the fractions have counts but bundestag.de listed no Einzelstimmen.
        no_members = {"id": "v4", "date": "2026-06-10", "title": "W", "fractions": fractions, "members": [], "total": total}
        # Value: protects=a vote whose member rows name a group with no fraction row gets no archive count, not the count of the groups that can be checked; fails_when=the unlisted group drops out and the badge reads 1; why_new=only derive and the panel saw the unlisted group; seam=none; no_claim=none
        unlisted = {"id": "v5", "date": "2026-06-10", "title": "X", "fractions": fractions, "total": total, "members": members + [
            {"name": "D", "faction": "AfD", "vote": "yes"}, {"name": "E", "faction": "AfD", "vote": "no"}]}
        # Value: protects=a vote whose fraction rows leave Stimmen of its total unaccounted for (a Fraktion missing from rows and Einzelstimmen) gets no archive count; fails_when=the count rests on the groups present and reads 0; why_new=B4 review edge 11 (ship run 3, 2026-10-23); seam=none; no_claim=217 of 217 reference votes cover their total
        uncovered = {**unanimous, "id": "v6", "title": "Y", "total": {**total, "no": 40}}  # pregate-literal: EXPORT_FORMAT=40 a number of Stimmen, not the export format
        rows = _site_store_fixture.archive_rows(
            [self._entry("2026-06-10", "21/82", [self._item(1, [complete, partial, unanimous, no_members, unlisted, uncovered])])]
        )
        by_id = {row["vote"]["id"]: row for row in rows}
        self.assertEqual(
            tuple(by_id[key]["abweichler"] for key in ("v1", "v2", "v3", "v4", "v5", "v6")), (1, None, 0, None, None, None)
        )
        markup = _site_store_fixture.archive_page(rows)
        self.assertCountEqual(Page(markup).data("data-abweichler"), ["1", "0"])
        self.assertEqual(Page(markup).text().count("anders als die Mehrheit"), 1)
        self.assertIn("1 stimmt anders als die Mehrheit der eigenen Fraktion oder Gruppe", Page(markup).text())

    # Value: protects=every archive link lands on exactly one panel of its dossier page (D9); fails_when=render and archive disagree on the anchor or a duplicated vote gets two ids; why_new=no vote anchor before B4; seam=none
    def test_every_archive_link_lands_on_exactly_one_panel(self) -> None:
        report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
        voted = next(item for item in report["agenda_items"] if item.get("votes"))
        # The same vote under a second TOP renders twice; its anchor must not.
        other = next(item for item in report["agenda_items"] if item is not voted)
        other["votes"] = list(voted["votes"])
        other["xml_drucksachen"] = [{"dokumentnummer": "20/123"}]  # shared with the vote: vote_links places it here too
        report["sitting_votes"] = [{**voted["votes"][0], "id": 99, "title": "Ohne TOP", "document_numbers": []}]
        rows = _site_store_fixture.archive_rows([{"report": report, "page_path": Path("plenarprotokoll-x.html")}])
        page = _site_store_fixture.dossier(report)
        self.assertEqual(len(rows), 2)
        for row in rows:
            fragment = row["href"].split("#", 1)[1]
            self.assertEqual(page.count(f'id="{fragment}"'), 1, fragment)
        self.assertEqual(page.count('class="vote-panel" id="vote-'), 2)

    def test_collect_ignores_entries_with_no_report(self) -> None:
        rows = _site_store_fixture.archive_rows([{"page_path": Path("x.html")}, {"report": None}])
        self.assertEqual(rows, [])

    # Value: protects=an archive link lands on the dossier the build writes for the vote's sitting; fails_when=the href is built from another slug than report_paths (the dossier writer's) or from a render-time page_path; why_new=the store-built archive has no page_path, the href comes from protocols.document_number; seam=none
    def test_href_names_the_dossier_of_the_votes_sitting_by_its_protocol_number(self) -> None:
        vote = {"id": "v 1", "date": "2026-06-10", "title": "T"}
        entry = {"report": {"protocol": {"datum": "2026-06-10", "dokumentnummer": "21/82"}, "agenda_items": [self._item(1, [vote])]},
                 "page_path": Path("anything-else.html")}
        rows = _site_store_fixture.archive_rows([entry])
        _, page_path, _ = build_site.report_paths(Path("out"), "21/82")
        self.assertEqual(rows[0]["href"], f"../protocols/{page_path.name}#vote-v_20_1")

    def test_collect_sorts_same_date_ties_by_id_descending(self) -> None:
        entry = self._entry(
            "2026-06-10",
            "21/82",
            [
                self._item(1, [{"id": "10", "date": "2026-06-10", "title": "A"}]),
                self._item(2, [{"id": "9", "date": "2026-06-10", "title": "B"}]),
            ],
        )
        rows = _site_store_fixture.archive_rows([entry])
        self.assertEqual([row["vote"]["id"] for row in rows], ["10", "9"])

    def test_collect_sorts_same_date_non_numeric_ids_lexically_descending(self) -> None:
        # vote_id_sort_key's non-digit branch ((-1, text)) is only ever hit
        # by legacy records predating the roll-call id field; two of them
        # sharing a date is the only case that actually compares two "-1"
        # tuples against each other instead of against a numeric id.
        entry = self._entry(
            "2026-06-10",
            "21/82",
            [
                self._item(1, [{"id": "a-legacy", "date": "2026-06-10", "title": "A"}]),
                self._item(2, [{"id": "b-legacy", "date": "2026-06-10", "title": "B"}]),
            ],
        )
        rows = _site_store_fixture.archive_rows([entry])
        self.assertEqual([row["vote"]["id"] for row in rows], ["b-legacy", "a-legacy"])

    # Value: protects=a row of the votes archive reads its date as "10.06.2026" and names its Politikfelder in words; fails_when=the ISO date is printed again, or a vote without a date breaks the page; why_new=the wording DESIGN.md's list row asks for, settled before the restyle (render plan L5); seam=none
    def test_an_archive_row_words_its_date_and_politikfelder(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T"}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        dated = {**rows[0], "politikfelder": ["Gesundheit", "Justiz"]}
        undated = {**rows[0], "vote": {**rows[0]["vote"], "date": None}, "politikfelder": []}
        first, second = Page(_site_store_fixture.archive_page([dated, undated])).select("[data-row]")
        self.assertEqual([(time.attrs["datetime"], time.text()) for time in first.select("time")], [("2026-06-10", "10.06.2026")])
        self.assertIn("Politikfelder: Gesundheit, Justiz", first.text())
        self.assertEqual(second.select("time"), [])
        self.assertIn("ohne Datum", second.text())
        self.assertNotIn("Politikfelder", second.text())

    def test_render_index_shows_empty_state_message_when_there_are_no_rows(self) -> None:
        markup = _site_store_fixture.archive_page([])
        self.assertIn("keine namentlichen Abstimmungen erkannt", markup)
        self.assertEqual(Page(markup).select("[data-row]"), [])

    def test_render_index_groups_multiple_months_under_separate_headers(self) -> None:
        june = self._entry(
            "2026-06-10", "21/82", [self._item(1, [{"id": "v-june", "date": "2026-06-10", "title": "Juni"}])]
        )
        may = self._entry(
            "2026-05-01", "21/80", [self._item(1, [{"id": "v-may", "date": "2026-05-01", "title": "Mai"}])]
        )
        rows = _site_store_fixture.archive_rows([may, june])
        markup = _site_store_fixture.archive_page(rows)
        self.assertEqual([heading.text() for heading in Page(markup).select("h2")], ["Juni 2026", "Mai 2026"])

    def test_render_index_shows_one_header_for_several_votes_in_the_same_month(self) -> None:
        entry = self._entry(
            "2026-06-10",
            "21/82",
            [
                self._item(1, [{"id": "v1", "date": "2026-06-10", "title": "A"}]),
                self._item(2, [{"id": "v2", "date": "2026-06-05", "title": "B"}]),
            ],
        )
        rows = _site_store_fixture.archive_rows([entry])
        markup = _site_store_fixture.archive_page(rows)
        self.assertEqual([heading.text() for heading in Page(markup).select("h2")], ["Juni 2026"])
        self.assertEqual(len(Page(markup).select("[data-row]")), 2)

    def test_render_index_shows_fraktion_chips_and_positions_json_for_filtering(self) -> None:
        vote = {
            "id": "v1",
            "date": "2026-06-10",
            "title": "T",
            "fractions": [
                {"name": "SPD", "counts": {"yes": 10, "no": 1, "abstain": 0}},
                {"name": "CDU/CSU", "counts": {"yes": 0, "no": 9, "abstain": 0}},
            ],
        }
        entry = self._entry("2026-06-10", "21/82", [self._item(1, [vote])])
        rows = _site_store_fixture.archive_rows([entry])
        markup = _site_store_fixture.archive_page(rows)
        self.assertIn('data-fraktion-chip="SPD"', markup)
        self.assertIn('data-fraktion-chip="CDU/CSU"', markup)
        positions = json.loads(Page(markup).data("data-fraktion-positions")[0])
        self.assertEqual(positions["SPD"], "yes")
        self.assertEqual(positions["CDU/CSU"], "no")

    def test_render_index_chip_order_puts_fraktionslos_last(self) -> None:
        vote = {
            "id": "v1",
            "date": "2026-06-10",
            "title": "T",
            "fractions": [
                {"name": "fraktionslos", "counts": {"yes": 5, "no": 0, "abstain": 0}},
                {"name": "SPD", "counts": {"yes": 10, "no": 1, "abstain": 0}},
                {"name": "AfD", "counts": {"yes": 0, "no": 9, "abstain": 0}},
            ],
        }
        entry = self._entry("2026-06-10", "21/82", [self._item(1, [vote])])
        rows = _site_store_fixture.archive_rows([entry])
        markup = _site_store_fixture.archive_page(rows)
        chip_order = re.findall(r'data-fraktion-chip="([^"]+)"', markup)
        self.assertEqual(chip_order, ["AfD", "SPD", "fraktionslos"])

    def test_render_index_omits_chip_section_when_no_fraction_positions_exist(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "T"}
        entry = self._entry("2026-06-10", "21/82", [self._item(1, [vote])])
        rows = _site_store_fixture.archive_rows([entry])
        markup = _site_store_fixture.archive_page(rows)
        self.assertEqual(Page(markup).select("button[aria-pressed]"), [])

    def test_render_index_badge_and_docs_render_and_title_links_when_href_is_present(self) -> None:
        vote = {
            "id": "v1",
            "date": "2026-06-10",
            "title": "T",
            "result_raw": "accepted",
            "document_numbers": ["21/6561"],
        }
        item = {
            "index": 3,
            "votes": [vote],
            "xml_drucksachen": [
                {"dokumentnummer": "21/6561", "url": "https://dserver.bundestag.de/btd/21/065/2106561.pdf"}
            ],
            "api": {},
        }
        entry = self._entry("2026-06-10", "21/82", [item])
        rows = _site_store_fixture.archive_rows([entry])
        markup = _site_store_fixture.archive_page(rows)
        self.assertIn('vote-result-accepted vote-result-derived"', markup)
        self.assertIn('>Angenommen <span class="vote-result-note">(berechnet)</span></span>', markup)
        self.assertIn('href="https://dserver.bundestag.de/btd/21/065/2106561.pdf"', markup)
        # votes/index.html sits one level down, so the dossier link climbs out.
        self.assertEqual([(link.text(), link.attrs["href"]) for title in Page(markup).select("h3.vrow-title") for link in title.select("a")],
                         [("T", "../protocols/plenarprotokoll-21-82.html#vote-v1")])

    def test_render_index_chips_expose_pressed_state_and_months_are_filterable(self) -> None:
        vote = {
            "id": "v1",
            "date": "2026-06-10",
            "title": "T",
            "fractions": [{"name": "SPD", "counts": {"yes": 10, "no": 1, "abstain": 0}}],
        }
        entry = self._entry("2026-06-10", "21/82", [self._item(1, [vote])])
        markup = _site_store_fixture.archive_page(_site_store_fixture.archive_rows([entry]))
        page = Page(markup)
        self.assertEqual([chip.attrs["aria-pressed"] for chip in page.select('[data-fraktion-chip="SPD"]')], ["false"])
        self.assertEqual(page.select("h2")[0].attrs["data-month"], "Juni 2026")
        self.assertEqual(page.select("[data-row]")[0].attrs["data-month"], "Juni 2026")

    def test_outcome_columns_are_labelled_derived_in_the_data_dictionary(self) -> None:
        self.assertEqual(data_export.column_source("votes", "result_raw"), "derived")
        self.assertEqual(data_export.column_source("votes", "result_source"), "derived")
        self.assertEqual(data_export.column_source("votes", "inverted"), "derived")
        self.assertEqual(data_export.column_source("votes", "inversion_source"), "derived")
        self.assertEqual(data_export.column_source("votes", "inversion_excerpt"), "derived")
        self.assertEqual(data_export.column_source("votes", "xlsx_url"), "bundestag.de")

    # Value: protects=the Daten dictionary labels the Politikfeld tables derived and keeps the raw Sachgebiet list as DIP data; fails_when=a tag table drops out of _TABLE_SOURCE_DERIVED, so derived tags are captioned as DIP data; why_new=the export test checks table names and keys, not provenance; seam=none
    def test_politikfeld_columns_are_labelled_derived_and_sachgebiet_stays_dip(self) -> None:
        for table in ("agenda_item_politikfelder", "vote_politikfelder"):
            for column in ("politikfeld", "rank", "source"):
                self.assertEqual(data_export.column_source(table, column), "derived", (table, column))
        self.assertEqual(data_export.column_source("proceedings", "sachgebiet"), "dip")

    # Value: protects=withheld_units.would_be, the project's own reading of what a withheld unit would be (the parser's
    #   label or a withhold entry's reads_as), is labelled derived and licensed as eigene Auswertung, as contributions.kind
    #   is; fails_when=the column falls back to the table's dip tag and the mixed layer, so the export captions a
    #   classification DIP never supplies as source data; why_new=schema 19 adds the column; seam=none
    def test_withheld_would_be_is_labelled_derived(self) -> None:
        self.assertEqual(data_export.column_source("withheld_units", "would_be"), "derived")
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))
        self.assertEqual(dictionary["tables"]["withheld_units"]["columns"]["would_be"]["license"], "eigene-auswertung")

    # Value: protects=why a unit or Beitrag is withheld (speech_kinds.WITHHELD_REASONS, ERASED) and the detail (the
    #   parser's message, the erase entry's file reference) are the project's text and are labelled derived; fails_when=the
    #   columns fall back to the tables' dip tag, so the export captions the project's codes as DIP data;
    #   why_new=withheld_units.reason was tagged dip (TODOS.md "Stale comments and docs after schema 19"); the codes and
    #   withheld_contributions' fixed formula kept the mixed licence layer until TODOS.md "Withheld reasons are licensed
    #   as mixed source data"; withheld_units.reason_detail stays mixed, as the parser's refusal can quote source text;
    #   seam=none
    def test_withheld_reasons_and_details_are_labelled_derived(self) -> None:
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))["tables"]
        layers = {
            ("withheld_units", "reason"): "eigene-auswertung",
            ("withheld_units", "reason_detail"): "eigene-auswertung-uebernommene-quelldaten",
            ("withheld_contributions", "reason"): "eigene-auswertung",
            ("withheld_contributions", "reason_detail"): "eigene-auswertung",
        }
        for (table, column), layer in layers.items():
            with self.subTest(table=table, column=column):
                self.assertEqual(data_export.column_source(table, column), "derived")
                self.assertEqual(dictionary[table]["columns"][column]["license"], layer)

    # Value: protects=withheld_contributions.kind, the parser's Kind of an erased Beitrag, is labelled derived and
    #   licensed as eigene Auswertung, as contributions.kind and unprinted_contributions.kind are; fails_when=the column
    #   falls back to the table's dip tag and the mixed layer, so the export captions the project's classification as
    #   DIP data; why_new=TODOS.md "Withheld reasons are licensed as mixed source data"; seam=none
    def test_withheld_contribution_kind_is_labelled_derived(self) -> None:
        self.assertEqual(data_export.column_source("withheld_contributions", "kind"), "derived")
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))["tables"]
        self.assertEqual(dictionary["withheld_contributions"]["columns"]["kind"]["license"], "eigene-auswertung")

    # Value: protects=the data dictionary, which DATA.md prints, does not call every withheld unit a Rede, since a unit read as a Beitrag (would_be beitrag, or a withhold/erase entry's reads_as) holds turns, can be erased and fills the same columns;
    #   fails_when=a withheld table's meaning or column meaning says "ist die Rede gelöscht", "zurückgehaltenen Rede", "eine gelöschte Rede", "in dem die Rede steht" or "entfernten Rede"; why_new=TODOS.md "The data dictionary still calls every withheld unit a Rede"; seam=none
    def test_withheld_dictionary_texts_do_not_call_every_unit_a_rede(self) -> None:
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))["tables"]
        false_phrases = (
            "ist die Rede gelöscht", "zurückgehaltenen Rede", "eine gelöschte Rede", "in dem die Rede steht",
            "der Rede beginnt", "innerhalb der Rede", "der Rede (Grund", "in dieser Rede (withheld_turns)", "an diese Rede angehängt", "Redebeginns", "Stelle der Rede",
            "Redner der Rede", "in einer Rede mit Grund", "entfernten Rede",
        )
        for table in ("withheld_units", "withheld_turns"):
            texts = [dictionary[table]["meaning"]] + [meta["meaning"] for meta in dictionary[table]["columns"].values()]
            for text in texts:
                for phrase in false_phrases:
                    self.assertNotIn(phrase, text, f"{table}: {text[:60]}")
        self.assertNotIn("zurückgehaltene Rede", dictionary["contributions"]["columns"]["parent_rede_id"]["meaning"])

    # Value: protects=the Daten dictionary labels B4's vote context by origin: the vote→Vorgang selection and its state are derived, the sanitised abstract stays DIP text; fails_when=vote_proceedings or votes.context_state fall to the table defaults (dip, bundestag.de), so a derived selection is captioned as source data; why_new=schema 6 adds them; seam=none
    def test_vote_context_columns_are_labelled_by_origin(self) -> None:
        for column in ("vote_id", "proceeding_id", "rank"):
            self.assertEqual(data_export.column_source("vote_proceedings", column), "derived", column)
        self.assertEqual(data_export.column_source("votes", "context_state"), "derived")
        self.assertEqual(data_export.column_source("proceedings", "abstract"), "dip")

    # Value: protects=the link between a Tagesordnungspunkt and a DIP position or a vote is labelled as this project's assignment, which neither DIP nor bundestag.de states; fails_when=the columns fall to their table's tag, so datenstand.json names DIP as the source of an assignment the table's own description says DIP does not make; why_new=TODOS.md "Stable agenda ids", item 12; seam=none
    def test_assigned_agenda_items_are_labelled_derived(self) -> None:
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))["tables"]
        for table, column, source in (
            ("agenda_item_positions", "agenda_item_id", "derived"), ("agenda_item_positions", "rank", "derived"),
            ("agenda_item_positions", "proceeding_position_id", "dip"),
            ("agenda_item_votes", "agenda_item_id", "derived"), ("agenda_item_votes", "vote_id", "bundestag.de"),
        ):
            with self.subTest(table=table, column=column):
                self.assertEqual(data_export.column_source(table, column), source)
                self.assertIn(source, data_export.LICENSE_LAYER_SOURCES[dictionary[table]["columns"][column]["license"]])

    # Value: protects=the Daten dictionary labels C1's seat tables by origin: the Stammdaten fields as bundestag.de, the interval bounds cut by the rules and the counted seats as derived; fails_when=a seat table drops out of _TABLE_SOURCE_BUNDESTAG/_TABLE_SOURCE_DERIVED (falling back to dip) or valid_from/valid_until lose their override, so a cut stretch is captioned as copied source data; why_new=schema 9 adds them; seam=none
    def test_seat_count_columns_are_labelled_by_origin(self) -> None:
        expected = {
            "mdb_zugehoerigkeiten": {
                "mdb_id": "bundestag.de", "name": "bundestag.de", "wahlperiode": "bundestag.de", "party_id": "bundestag.de",
                "valid_from": "derived", "valid_until": "derived",
            },
            "party_seats": {column: "derived" for column in ("party_id", "wahlperiode", "valid_from", "valid_until", "seats")},
            "mdb_stammdaten_stand": {"stand": "bundestag.de", "sha256": "bundestag.de"},
        }
        for table, columns in expected.items():
            for column, source in columns.items():
                self.assertEqual(data_export.column_source(table, column), source, (table, column))

    def test_month_label_out_of_range_month_is_unknown_not_wrapped(self) -> None:
        self.assertEqual(build_site._month_label("2026-00-10"), "Unbekanntes Datum")
        self.assertEqual(build_site._month_label("2026-13-10"), "Unbekanntes Datum")
        self.assertEqual(build_site._month_label("2026-12-10"), "Dezember 2026")

    def test_render_index_title_is_plain_text_when_href_is_missing(self) -> None:
        vote = {"id": "v1", "date": "2026-06-10", "title": "Ohne Link"}
        rows = _site_store_fixture.archive_rows([self._entry("2026-06-10", "21/82", [self._item(1, [vote])])])
        # A vote whose protocol row is gone (votes.protocol_id is ON DELETE SET NULL) has no dossier to link.
        rows[0]["href"] = None
        page = Page(_site_store_fixture.archive_page(rows))
        titles = page.select("h3.vrow-title")
        self.assertEqual([(title.text(), title.select("a")) for title in titles], [("Ohne Link", [])])


class BuildClockAndWeekTests(unittest.TestCase):
    """--today / --week / SOURCE_DATE_EPOCH threading for puls.html (build order §7)."""

    def setUp(self) -> None:
        # puls.html logs its week to stderr on every render; keep the test output clean.
        patcher = mock.patch.object(sys, "stderr", new_callable=io.StringIO)
        patcher.start()
        self.addCleanup(patcher.stop)
        # An online build persists (A4 R1); its Vorgang refresh must never reach DIP from a test.
        refresh = mock.patch.object(build_site, "refresh_vorgang_cache", return_value={})
        refresh.start()
        self.addCleanup(refresh.stop)
        # Every online build refreshes the Sitzungskalender; never reach bundestag.de from a test.
        calendar = mock.patch.object(build_site.sitzungskalender, "refresh_if_due")
        calendar.start()
        self.addCleanup(calendar.stop)

    _item = SittingWeekComparisonTests._item
    _entry = SittingWeekComparisonTests._entry

    @staticmethod
    def _home_section(markup: str, section: str) -> str:
        return re.search(rf'<section[^>]*aria-labelledby="{section}"[^>]*>(.*?)</section>', markup, re.S).group(1)

    def test_homepage_latest_generated_sitting_and_plain_semantics(self) -> None:
        old, newest = sitting("21/70", "2026-05-20"), sitting("21/84")
        markup = landing([old, newest])
        latest = self._home_section(markup, "latest-sitting")
        self.assertIn('href="protocols/plenarprotokoll-21-84.html">Sitzungsprotokoll öffnen', latest)
        self.assertIn('Zuletzt verfügbar · Protokoll 21/84', latest)
        self.assertIn('<time datetime="2026-06-12">12.06.2026</time>', latest)
        self.assertIn('Tagesordnung, Reden und vorliegende Abstimmungen', latest)
        self.assertEqual(markup.count('<main>'), 1)
        self.assertEqual(markup.count('<h1>'), 1)
        self.assertIn('<h1>Debatten und Entscheidungen im Bundestag</h1>', markup)
        self.assertLess(markup.index('id="latest-sitting"'), markup.index('id="selected-week"'))
        for retired in ('Was gerade', 'Aktueller Puls', 'stat-band', 'snapshot', 'principles', 'Prinzipien', 'Automatisch aktuell', 'Was ist open-parlament?', 'area-card'):
            self.assertNotIn(retired, markup)
        main = re.search(r'<main>(.*?)</main>', markup, re.S).group(1)
        self.assertEqual(main.count('href="puls.html"'), 1)
        for href in ('overview.html', 'votes/index.html', 'bills/index.html', 'abgeordnete/index.html', 'sources.html'):
            self.assertIn(f'href="{href}"', main)
        self.assertNotIn('fakt/', markup)

    def test_homepage_empty_and_undated_recovery_and_error_contracts(self) -> None:
        for rows in ([], [sitting("21/85", None)], [sitting("21/86", "invalid")]):
            with self.subTest(rows=rows):
                markup = landing(rows, date(2026, 9, 15))
                weekly = self._home_section(markup, "selected-week")
                self.assertIn('Noch keine Woche auswertbar', weekly)
                self.assertIn('href="overview.html">Sitzungen ansehen', weekly)
                self.assertNotIn('href="puls.html"', weekly)
                self.assertNotIn('<time ', markup)
                latest = self._home_section(markup, "latest-sitting")
                if rows:
                    self.assertIn('Sitzungsdatum nicht verfügbar', latest)
                    self.assertIn('Sitzungsprotokoll öffnen', latest)
                else:
                    self.assertIn('Noch kein Sitzungsprotokoll verfügbar', latest)
                    self.assertNotIn('Sitzungsprotokoll öffnen', latest)
                with self.assertRaises(ValueError):
                    landing(rows, date(2026, 9, 15), week=(2026, 1))

    def test_homepage_comparison_promises_follow_weekly_eligibility(self) -> None:
        for gap in (None, 12, 13):
            days = {"21/84": "2026-06-12"}
            if gap is not None:
                days["21/70"] = (date(2026, 6, 12) - timedelta(weeks=gap)).isoformat()
            entries = [self._entry(day, number, []) for number, day in days.items()]
            with self.subTest(gap=gap):
                home = landing(sitting(number, day) for number, day in days.items())
                weekly = self._home_section(home, "selected-week")
                eligible = gap == 12
                self.assertEqual('mit Vergleich zur vorherigen erfassten Woche' in weekly, eligible)
                self.assertEqual('Wochenübersicht und Vergleich öffnen' in weekly, eligible)
                if not eligible:
                    self.assertIn('Wochenübersicht öffnen', weekly)
                pulse = puls_page.page(entries, today=date(2026, 6, 16))  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
                self.assertIn('id="wochenvergleich"', pulse)
                self.assertEqual('Noch keine Vergleichswoche' not in pulse, eligible)

    def test_homepage_running_year_boundary_and_partial_week(self) -> None:
        rows = [sitting("21/100", "2027-01-01"), sitting("21/101", None)]
        markup = landing(rows, date(2027, 1, 1), coverage=coverage_of({"21/100": "2027-01-01"}, {}))
        weekly = self._home_section(markup, "selected-week")
        self.assertIn('KW 53/2026 · 1 Sitzung bisher erfasst', weekly)
        self.assertIn('<time datetime="2026-12-28">28.12.2026</time>', weekly)
        self.assertIn('<time datetime="2027-01-03">03.01.2027</time>', weekly)
        self.assertIn('1 Sitzung ohne Datum nicht berücksichtigt', weekly)
        self.assertNotIn('vollständig', weekly)

    # Value: protects=optional Daten link and escaped manifest label; fails_when=link gating or HTML escaping is removed; why_new=homepage tests cover periods and core routes, not manifest-driven content; seam=none
    def test_homepage_data_link_is_optional_and_manifest_label_is_escaped(self) -> None:
        plain = landing([])
        source_data = self._home_section(plain, "sources-data")
        self.assertNotIn('href="database.html"', source_data)
        self.assertNotIn(">Daten</a>", source_data)

        linked = landing([], database_page_href="database.html", data_stand="Stand <aktuell>")
        source_data = self._home_section(linked, "sources-data")
        self.assertIn('<a href="database.html">Daten</a>', source_data)
        self.assertIn("Stand &lt;aktuell&gt;", source_data)
        self.assertNotIn("Stand <aktuell>", source_data)

    def test_render_site_home_and_week_match_pinned_inputs_and_ignore_catalog_only_latest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = CurrentPulseOrderTests._output_dir(tmp)
            protocols = [CurrentPulseOrderTests._protocol(doc, doc, datum) for doc, datum in (
                ("21/70", "2026-05-20"), ("21/71", "2026-05-21"), ("21/84", "2026-06-12"), ("21/99", "2026-09-15"))]
            entries = [CurrentPulseOrderTests._entry(output_dir, protocol) for protocol in protocols[:3]]
            _site_store_fixture.build_site_store(
                output_dir, _site_store_fixture.persistable(entries), catalog=_site_store_fixture.dip_list(protocols))
            kwargs = dict(output_dir=output_dir, database_path=output_dir / 'data' / 'open-parlament.sqlite',
                          protocols=protocols, entries=entries, abg_mps=[], mp_lookup={})
            for week, count, start, end in ((None, 1, "2026-06-08", "2026-06-14"), ((2026, 21), 2, "2026-05-18", "2026-05-24")):
                build_site.render_site(**kwargs, today=date(2026, 9, 15), week=week)
                home = (output_dir / 'index.html').read_bytes()
                pulse = (output_dir / 'puls.html').read_bytes()
                markup = home.decode()
                weekly = self._home_section(markup, "selected-week")
                label = "KW 21/2026" if week else "KW 24/2026"
                self.assertIn(label, weekly)
                self.assertIn(label.encode(), pulse)
                self.assertIn(pulse_html.format_count(count, 'Sitzung', 'Sitzungen'), weekly)
                for datum in (start, end):
                    self.assertIn(f'datetime="{datum}"', weekly)
                self.assertEqual('Ausgewählte Woche' in weekly, week is not None)
                self.assertIn('href="protocols/plenarprotokoll-21-84.html"', self._home_section(markup, "latest-sitting"))
                self.assertNotIn('protocols/plenarprotokoll-21-99.html', markup)
                self.assertEqual(len(re.findall(r'<a href="protocols/', pulse.decode().split('<nav class="week-chips"')[1].split('</nav>')[0])), count)
                build_site.render_site(**kwargs, today=datetime(2026, 9, 15, 23, 59), week=week)
                self.assertEqual(home, (output_dir / 'index.html').read_bytes())
                self.assertEqual(pulse, (output_dir / 'puls.html').read_bytes())
                with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "1789453800"}):
                    build_site.render_site(**kwargs, week=week)
                self.assertEqual(home, (output_dir / 'index.html').read_bytes())
                self.assertEqual(pulse, (output_dir / 'puls.html').read_bytes())

    def test_resolve_today_prefers_explicit_then_epoch_then_clock(self) -> None:
        self.assertEqual(build_site.resolve_today(date(2026, 9, 15)), date(2026, 9, 15))
        self.assertEqual(build_site.resolve_today(datetime(2026, 9, 15, 23, 59)), date(2026, 9, 15))
        # 2026-09-13T22:30Z is still Sunday in UTC even though it is Monday in CEST.
        self.assertEqual(build_site.resolve_today(None, environ={"SOURCE_DATE_EPOCH": "1789338600"}), date(2026, 9, 13))
        self.assertEqual(build_site.resolve_today(None, environ={}), date.today())
        with self.assertRaises(ValueError):
            build_site.resolve_today(None, environ={"SOURCE_DATE_EPOCH": "gestern"})

    def test_today_converter_accepts_only_the_dashed_form(self) -> None:
        self.assertEqual(build_site.parse_iso_date_arg(" 2026-06-15 "), date(2026, 6, 15))
        for bad in ("20260615", "2026-W25-1", "2026-6-15", "15.06.2026", ""):
            with self.assertRaises(argparse.ArgumentTypeError):
                build_site.parse_iso_date_arg(bad)

    def test_argparse_converters_reject_bad_values_with_a_readable_error(self) -> None:
        self.assertEqual(build_site.parse_iso_date_arg("2026-09-15"), date(2026, 9, 15))
        self.assertEqual(build_site.parse_iso_week_arg("2026-24"), (2026, 24))
        self.assertEqual(build_site.parse_iso_week_arg("2026-W05"), (2026, 5))
        for bad in ("15.09.2026", "2026-13-01"):
            with self.assertRaises(argparse.ArgumentTypeError):
                build_site.parse_iso_date_arg(bad)
        for bad in ("2026-99", "24", "2026/24"):
            with self.assertRaises(argparse.ArgumentTypeError):
                build_site.parse_iso_week_arg(bad)

    def test_select_pulse_week_defaults_to_newest_and_fails_fast_on_an_unknown_week(self) -> None:
        entries = [
            self._entry("2026-05-20", "21/70", [self._item(1, [("SPD", 100)])]),
            self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])]),
            self._entry("", "21/85", [self._item(1, [("SPD", 100)])]),
        ]
        selected, weeks = puls_page.select_pulse_week(entries)
        self.assertEqual(selected, (2026, 24))
        self.assertEqual(sorted(weeks), [(2026, 21), (2026, 24)])
        self.assertEqual(puls_page.select_pulse_week(entries, (2026, 21))[0], (2026, 21))
        with self.assertRaises(ValueError) as caught:
            puls_page.select_pulse_week(entries, (2026, 30))
        self.assertIn("2026-21, 2026-24", str(caught.exception))
        self.assertEqual(puls_page.select_pulse_week([])[0], None)

    def test_render_front_page_accepts_the_clock_and_week_keywords(self) -> None:
        entries = [self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])]
        for entry in entries:
            entry["report"]["validation_summary"] = {"xml_top_count": 1, "xml_speech_count": 1}
        markup = puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=(2026, 24))
        self.assertIn("open-parlament", markup)
        # The footer describes the SQLite file only when there is one to download.
        self.assertNotIn("Die SQLite-Datei enthält", markup)
        with_download = puls_page.page(entries, database_href="https://example.org/a.sqlite.gz", today=date(2026, 9, 15), week=(2026, 24))
        self.assertIn("Die SQLite-Datei enthält", with_download)
        with self.assertRaises(ValueError):
            puls_page.page(entries, database_href=None, week=(2025, 1))

    def test_cli_parses_the_new_flags(self) -> None:
        with mock.patch.object(sys, "argv", ["build", "--offline", "--today", "2026-09-15", "--week", "2026-24"]):
            args = build_site.parse_args()
        self.assertEqual(args.today, date(2026, 9, 15))
        self.assertEqual(args.week, (2026, 24))
        with mock.patch.object(sys, "argv", ["build", "--offline"]):
            args = build_site.parse_args()
        self.assertIsNone(args.today)
        self.assertIsNone(args.week)

    def test_offline_main_refuses_an_unknown_week_before_rendering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            args = SimpleNamespace(output_dir=output_dir, database_path=None, offline=True, week=(2030, 1), today=None)
            with (
                mock.patch.object(build_site, "parse_args", return_value=args),
                mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached", "datum": "2026-06-12"}]),
                mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[entry]) as rebuild,
                mock.patch.object(build_site, "render_site") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            ):
                code = build_site.main()
            self.assertEqual(code, 2)
            rebuild.assert_not_called()  # nothing written before the week check
            render_site.assert_not_called()
            self.assertIn("2026-24", stderr.getvalue())

    # -- PR1 invariant: the clock and week are threaded, not yet rendered ------

    def test_puls_page_is_reproducible_for_the_same_clock_and_week(self) -> None:
        # The page reads the clock and the week now, so two renders agree byte
        # for byte only when both are pinned the same way: --today and an
        # equivalent SOURCE_DATE_EPOCH are interchangeable, and a different
        # clock or week changes the header.
        older = self._entry("2026-05-20", "21/70", [self._item(1, [("SPD", 100), ("CDU/CSU", 100)])])
        newest = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)] * 3), self._item(2, [("AfD", 100)])])
        entries = [newest, older]
        pinned = puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=(2026, 24))
        again = puls_page.page(entries, database_href=None, today=datetime(2026, 9, 15, 23, 59), week=(2026, 24))
        self.assertEqual(pinned, again)
        self.assertIn("Wochenvergleich", pinned)
        # 1789453800 is 2026-09-15 06:30 UTC.
        with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "1789453800"}):
            via_epoch = puls_page.page(entries, database_href=None, week=(2026, 24))
        self.assertEqual(pinned, via_epoch)
        other_day = puls_page.page(entries, database_href=None, today=date(2026, 6, 16), week=(2026, 24))  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
        other_week = puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=(2026, 21))
        self.assertNotEqual(pinned, other_day)
        self.assertIn("Stand: 1 Sitzung", other_day)
        self.assertIn("KW 21/2026 verhandelt hat", other_week)

    def test_render_front_page_fails_on_a_bad_epoch_and_on_an_unknown_week_even_for_an_empty_archive(self) -> None:
        with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "gestern"}):
            with self.assertRaises(ValueError) as caught:
                puls_page.page([], database_href=None)
        self.assertIn("SOURCE_DATE_EPOCH", str(caught.exception))
        with mock.patch.dict(os.environ, {}, clear=True):
            empty = puls_page.page([], database_href=None)
        self.assertIn("Es wurden noch keine Sitzungen erzeugt.", empty)
        with self.assertRaises(ValueError) as caught:
            puls_page.page([], database_href=None, week=(2026, 1))
        self.assertIn("vorhanden: keine", str(caught.exception))

    def test_resolve_today_edge_cases_for_the_epoch_convention(self) -> None:
        self.assertEqual(build_site.resolve_today(None, environ={"SOURCE_DATE_EPOCH": ""}), date.today())
        self.assertEqual(build_site.resolve_today(None, environ={"SOURCE_DATE_EPOCH": "0"}), date(1970, 1, 1))
        for bad in ("99999999999999999999", "1.5", "-"):
            with self.assertRaises(ValueError) as caught:
                build_site.resolve_today(None, environ={"SOURCE_DATE_EPOCH": bad})
            self.assertIn(repr(bad), str(caught.exception))
        # environ=None reads the process environment.
        with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "1789338600"}):
            self.assertEqual(build_site.resolve_today(), date(2026, 9, 13))
        # An explicit value wins over the environment without even reading it.
        with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "gestern"}):
            self.assertEqual(build_site.resolve_today(date(2026, 9, 15)), date(2026, 9, 15))

    def test_parse_iso_week_arg_knows_which_years_have_a_53rd_week(self) -> None:
        self.assertEqual(build_site.parse_iso_week_arg("2020-53"), (2020, 53))
        self.assertEqual(build_site.parse_iso_week_arg(" 2026-24 "), (2026, 24))
        self.assertEqual(build_site.parse_iso_week_arg("2026-1"), (2026, 1))
        for bad in ("2021-53", "2026-00", "2026-W", "2026-W123", ""):
            with self.assertRaises(argparse.ArgumentTypeError):
                build_site.parse_iso_week_arg(bad)

    def test_unknown_week_error_skips_undated_protocols_and_lists_what_exists(self) -> None:
        protocols = [
            {"dokumentnummer": "21/84", "datum": "2026-06-12"},
            {"dokumentnummer": "21/70", "datum": "2026-05-20"},
            {"dokumentnummer": "21/85"},
            {"dokumentnummer": "21/86", "datum": "12.06.2026"},
        ]
        self.assertIsNone(build_site.unknown_week_error(None, protocols))
        self.assertIsNone(build_site.unknown_week_error(None, []))
        self.assertIsNone(build_site.unknown_week_error((2026, 21), protocols))
        self.assertEqual(
            build_site.unknown_week_error((2026, 30), protocols),
            "--week 2026-30 ist nicht im Archiv; vorhanden: 2026-21, 2026-24",
        )
        self.assertEqual(
            build_site.unknown_week_error((2026, 5), []),
            "--week 2026-05 ist nicht im Archiv; vorhanden: keine",
        )

    def test_render_site_threads_today_and_week_into_the_front_page(self) -> None:
        protocol = CurrentPulseOrderTests._protocol("21/84", "5799", "2026-06-12")
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = CurrentPulseOrderTests._output_dir(tmp)
            entries = [CurrentPulseOrderTests._entry(output_dir, protocol)]
            _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable(entries))
            kwargs: dict[str, Any] = dict(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[protocol],
                entries=entries,
                abg_mps=[],
                mp_lookup={},
            )
            with (
                mock.patch.object(puls_page, "page", return_value="<html></html>") as front,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
            ):
                build_site.render_site(**kwargs, today=date(2026, 9, 15), week=(2026, 24))
                self.assertEqual(front.call_args.kwargs["today"], date(2026, 9, 15))
                self.assertEqual(front.call_args.kwargs["week"], (2026, 24))
                build_site.render_site(**kwargs)
                self.assertEqual(front.call_args.kwargs["today"], build_site.resolve_today())
                self.assertIsNone(front.call_args.kwargs["week"])
            # Unmocked, an unknown week is the renderer's ValueError, so main() must pre-check.
            with mock.patch.object(sys, "stderr", new_callable=io.StringIO), self.assertRaises(ValueError):
                build_site.render_site(**kwargs, week=(2030, 1))

    def test_offline_main_threads_a_known_week_and_the_clock_into_render_site(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            _site_store_fixture.build_site_store(output_dir, [entry])
            args = SimpleNamespace(
                output_dir=output_dir, database_path=None, offline=True, week=(2026, 24), today=date(2026, 9, 15)
            )
            with (
                mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "gestern"}),  # --today wins, the env is never read
                mock.patch.object(build_site, "parse_args", return_value=args),
                mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached", "datum": "2026-06-12"}]),
                mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[entry]) as rebuild,
                mock.patch.object(build_site, "render_site", return_value=output_dir / "index.html") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build_site.main()
            self.assertEqual(code, 0)
            rebuild.assert_called_once()
            # The dossiers loaded for the --week check are handed on, not parsed twice.
            self.assertEqual(rebuild.call_args.kwargs["cached_entries"], [entry])
            # The store exists, so the export will run and the dossier footers link the Daten page.
            self.assertEqual(rebuild.call_args.kwargs["database_page_href"], "../database.html")
            self.assertEqual(render_site.call_args.kwargs["today"], date(2026, 9, 15))
            self.assertEqual(render_site.call_args.kwargs["week"], (2026, 24))
            self.assertIs(render_site.call_args.kwargs["entries"][0], entry)

    # Value: protects=main() reads --operator-file once and hands its values to render_site on both the offline and the online path, so the Impressum of a real build carries the operator's data; fails_when=either render_site call drops operator=, so a valid file still publishes an Impressum of "Angabe folgt." placeholders with exit 0; why_new=the missing-path test stops main() before render_site and test_demo_site calls build_demo, so no test saw main() pass the values on; seam=main with render_site mocked (as the neighbouring week tests do); no_claim=what the pages render from the values
    def test_main_hands_the_operator_file_values_to_render_site_offline_and_online(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            operator_file = root / "operator.json"
            operator_file.write_text(json.dumps({"name": "Erika Muster", "hosting": {"provider": "Hoster"}}), encoding="utf-8")
            expected = {"name": "Erika Muster", "hosting.provider": "Hoster"}
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            # An offline render reads the store (A4 slice 0), as the week tests above do.
            _site_store_fixture.build_site_store(root / "offline", [entry])
            offline_args = SimpleNamespace(
                output_dir=root / "offline", database_path=None, offline=True, week=None, today=date(2026, 9, 15),
                operator_file=str(operator_file),
            )
            with (
                mock.patch.object(build_site, "parse_args", return_value=offline_args),
                mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached", "datum": "2026-06-12"}]),
                mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[entry]),
                mock.patch.object(build_site, "render_site", return_value=root / "offline" / "index.html") as offline_render,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                self.assertEqual(build_site.main(), 0)
            self.assertEqual(offline_render.call_args.kwargs["operator"], expected)
            online_argv = self._online_argv(root / "online", "--operator-file", str(operator_file))
            with (
                mock.patch.object(sys, "argv", online_argv),
                mock.patch.object(build_site, "fetch_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                mock.patch.object(build_site, "render_site", return_value=root / "online" / "index.html") as online_render,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                self.assertEqual(build_site.main(), 0)
            self.assertEqual(online_render.call_args.kwargs["operator"], expected)

    # Value: protects=the build command the release script prints is accepted, and the release's address reaches render_site on both the offline and the online path; fails_when=main() compares the address with the local tag although a manifest is given, or either render_site call drops data_base_url=, so a release build offers no download and says the files come with the first release, with exit 0; why_new=None is a valid address ("no release"), so a dropped argument fails nowhere, and breaking each of the three left the whole suite green; seam=main with run_data_pipeline and render_site mocked; no_claim=what the pages render from the address
    def test_main_hands_the_release_address_to_render_site_offline_and_online(self) -> None:
        base = "https://github.com/LucaAlv/open-parlament/releases/download/data-2026.11.01/"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            _site_store_fixture.build_site_store(root / "offline", [entry])
            for mode in ("offline", "online"):
                extra = ["--data-manifest", str(root / "datenstand.json"), "--data-base-url", base, "--data-releases", str(root), *(["--offline"] if mode == "offline" else [])]
                with (
                    self.subTest(mode=mode),
                    mock.patch.object(sys, "argv", self._online_argv(root / mode, *extra)),
                    mock.patch.object(build_site, "fetch_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached", "datum": "2026-06-12"}]),
                    mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                    mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[entry]),
                    mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                    mock.patch.object(build_site, "run_data_pipeline", return_value=({"tag": "2026.11.01"}, None, frozenset(), base)) as pipeline,
                    mock.patch.object(build_site, "read_data_releases", return_value=("the releases",)),
                    mock.patch.object(build_site, "resolve_commit", return_value="c" * 12),
                    mock.patch.object(build_site, "render_site", return_value=root / mode / "index.html") as render,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    self.assertEqual(build_site.main(), 0, stderr.getvalue())
                    self.assertEqual(render.call_args.kwargs["data_base_url"], base)
                    self.assertEqual(render.call_args.kwargs["data_releases"], ("the releases",))
                    # The pipeline compares the commit main read first with the one at the export (release item 15 (d)).
                    self.assertEqual(pipeline.call_args.kwargs["args"].start_commit, "c" * 12)

    # Value: protects=a releases folder that lacks a file ends the build in one error line and renders no site around it; fails_when=the folder is read outside main()'s error handling; why_new=both paths ended in a traceback, hidden by the mock in the test above; seam=main with run_data_pipeline and render_site mocked
    def test_an_incomplete_releases_folder_ends_in_one_error_line(self) -> None:
        base = "https://github.com/LucaAlv/open-parlament/releases/download/data-2026.11.01/"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "releases").mkdir()
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            _site_store_fixture.build_site_store(root / "offline", [entry])
            for mode in ("offline", "online"):
                extra = ["--data-manifest", str(root / "datenstand.json"), "--data-base-url", base, "--data-releases", str(root / "releases"), *(["--offline"] if mode == "offline" else [])]
                with (
                    self.subTest(mode=mode),
                    mock.patch.object(sys, "argv", self._online_argv(root / mode, *extra)),
                    mock.patch.object(build_site, "fetch_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached", "datum": "2026-06-12"}]),
                    mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                    mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[entry]),
                    mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                    mock.patch.object(build_site, "run_data_pipeline", return_value=({"tag": "2026.11.01"}, None, frozenset(), base)),
                    mock.patch.object(build_site, "render_site", return_value=root / mode / "index.html") as render,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    self.assertEqual(build_site.main(), 1)
                    render.assert_not_called()
                    last = stderr.getvalue().strip().splitlines()[-1]
                    self.assertRegex(last, r"^error: --data-releases .* lacks the changes\.json of data-2026\.11\.01")

    # Value: protects=an online build whose export failed exits 1 and names the reason last, though no sitting was lost;
    #   fails_when=only the offline build reports it, so a scheduled update takes the build for a good one; seam=main with
    #   run_data_pipeline and render_site mocked
    def test_an_online_build_whose_export_failed_exits_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            with (
                mock.patch.object(sys, "argv", self._online_argv(Path(tmp))),
                mock.patch.object(build_site, "fetch_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                mock.patch.object(build_site, "run_data_pipeline", return_value=(None, "disk full", frozenset(), None)),
                mock.patch.object(build_site, "render_site", return_value=Path(tmp) / "index.html") as render,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                self.assertEqual(build_site.main(), 1)
            render.assert_called_once()
            self.assertIn("disk full", stderr.getvalue().strip().splitlines()[-1])

    # Value: protects=the pages of one output directory come from one build: a second one that starts before the first has
    #   written its last page is refused and touches nothing; fails_when=two builds write side by side and the one that ends
    #   marks the site finished although the other stopped after replacing some pages; why_new=TODOS, release pipeline item
    #   16 (b); seam=main, started again from inside the first one's render
    def test_a_second_build_into_the_same_directory_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            codes: list[tuple[str, int, str]] = []

            def run(output: Path, render: Any) -> tuple[int, str]:
                with (
                    mock.patch.object(sys, "argv", self._online_argv(output)),
                    # Not fetch_protocols alone: a directory that has a catalog refreshes it by another request.
                    mock.patch.object(build_site, "fetch_catalog", return_value=([self._catalog_protocol("21/84", "5799", "2026-06-12")], "2026-06-12T00:00:00Z")),
                    mock.patch.object(build_site.dip.ApiClient, "get_json", side_effect=AssertionError("a test asks DIP nothing")),
                    mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                    mock.patch.object(build_site, "run_data_pipeline", return_value=(None, None, frozenset(), None)),
                    mock.patch.object(build_site, "render_site", side_effect=render),
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    return build_site.main(), stderr.getvalue()

            def finish(**_kwargs: Any) -> Path:
                return root / "index.html"

            def start_others(**_kwargs: Any) -> Path:
                for label, output in (("same", root / "site"), ("same, spelled otherwise", root / "x" / ".." / "site"), ("another", root / "other")):
                    codes.append((label, *run(output, finish)))
                return root / "index.html"

            (root / "x").mkdir()
            code, stderr = run(root / "site", start_others)
            self.assertEqual(code, 0, stderr)
            self.assertEqual([(label, code) for label, code, _ in codes], [("same", 1), ("same, spelled otherwise", 1), ("another", 0)])
            self.assertIn("another build is writing to", codes[0][2])
            with build_site.output_lock(root / "site"):
                pass  # the lock ends with the build

    # Value: protects=the build lock belongs to the output directory, whatever its store is; fails_when=the store is a symbolic
    #   link, a replay puts a file in its place, and a second build takes another lock and mixes its pages in, or two
    #   directories that share a store block each other; why_new=second-model review of PR 420; seam=output_lock
    def test_the_build_lock_stays_when_a_linked_store_is_replaced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "shared.sqlite").write_bytes(b"")
            stores = [root / name / build_site.sqlite_open.STORE_RELATIVE for name in ("site", "other")]
            for store in stores:
                store.parent.mkdir(parents=True)
                store.symlink_to(root / "shared.sqlite")
            with build_site.output_lock(root / "site"):
                with build_site.output_lock(root / "other"):
                    pass
                (root / "staged").write_bytes(b"new")
                (root / "staged").replace(stores[0])
                with self.assertRaisesRegex(build_site.registry.RegistryError, "another build is writing to"), build_site.output_lock(root / "site"):
                    pass

    # Value: protects=a release export cites the commit whose code made it, also when the checkout changes branch while
    #   Python loads that code; fails_when=git is asked for the commit only after the imports, which take about a second;
    #   why_new=TODOS, release pipeline item 16 (a); seam=build_site.py run as a script, with git's answer recorded
    def test_the_script_asks_for_its_commit_before_it_loads_the_code(self) -> None:
        script = Path(build_site.__file__).resolve()
        program = f"""
import runpy, sys
sys.path.insert(0, {str(script.parent)!r})
import build_revision
def ask(root):
    print("asked", str(root), sorted(name for name in ("analyses", "persist_store", "data_export", "render.shell") if name in sys.modules))
    return "c" * 12
build_revision.resolve_commit = ask
sys.argv = ["build_site.py", "--list-capabilities"]
try:
    runpy.run_path({str(script)!r}, run_name="__main__")
except SystemExit as exc:
    print("exit", exc.code)
"""
        result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True)
        lines = result.stdout.splitlines()
        self.assertEqual([line for line in lines if line.startswith(("asked", "exit"))], [f"asked {script.parents[1]} []", "exit 0"], result.stderr)

    # Value: protects=a Dossier never stands on disk without its stylesheet; fails_when=main() writes the first Dossier before the assets on the offline or the online path, so a build that stops there leaves unstyled pages; why_new=render_site wrote the assets after every Dossier; seam=main with a Dossier writer that fails; no_claim=what the pages link
    def test_main_writes_the_assets_before_the_first_dossier_offline_and_online(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            _site_store_fixture.build_site_store(root / "offline", [entry])
            for mode in ("offline", "online"):
                with (
                    self.subTest(mode=mode),
                    mock.patch.object(sys, "argv", self._online_argv(root / mode, *(["--offline"] if mode == "offline" else []))),
                    mock.patch.object(build_site, "fetch_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=[{"id": "cached", "datum": "2026-06-12"}]),
                    mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                    mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                    mock.patch.object(build_site, "write_report_files", side_effect=ZeroDivisionError),
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                ):
                    self.assertRaises(ZeroDivisionError, build_site.main)
                    names = build_site.render_static.names()
                    self.assertLessEqual({names.css, names.js, "fonts"}, {path.name for path in (root / mode).glob("assets/*")})

    # Value: protects=an offline render and an online update delete a leftover Dossier, also one that ends with exit 1 because another Sitzung failed, which then still prints its summary; fails_when=the deletion waits for a run without a failure, so the leftover links the pruned stylesheet and the asset check ends the run with a traceback, or a page of the store goes; why_new=the deletion is new and build_demo has no acquisition; seam=main with the fetch mocked, the pages written for real; no_claim=which pages count as leftover (test_render_static)
    def test_main_deletes_a_leftover_dossier_also_when_a_sitting_failed(self) -> None:
        catalog = lambda: [self._catalog_protocol("21/84", "5799", "2026-06-12")]  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp:
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"

            def acquire(protocols: list[dict[str, Any]], **_: Any) -> list[dict[str, Any]]:
                protocols[0]["dossier_failure_reasons"] = reasons
                return [] if reasons else [entry]

            for mode, reasons, code, flags in (("offline", [], 0, ["--offline"]), ("online", [], 0, []), ("online", ["source_refused"], 1, []),
                                               ("online", [], 0, ["--exclude-document-number", "18/20", "--exclusion-reason", "source_defect", "--exclusion-detail", "test"])):
                output_dir = Path(tmp) / f"{mode}-{code}-{len(flags)}"
                leftover, page = (output_dir / "protocols" / f"plenarprotokoll-{slug}.html" for slug in ("18-20", "21-84"))
                leftover.parent.mkdir(parents=True)
                leftover.write_text('<link rel="stylesheet" href="../assets/site.000000000000.css">', encoding="utf-8")
                (output_dir / "assets").mkdir()
                (output_dir / "assets" / "site.000000000000.css").write_text("", encoding="utf-8")
                if mode == "offline":
                    _site_store_fixture.build_site_store(output_dir, [entry])
                with (
                    self.subTest(mode=mode, reasons=reasons, flags=flags),
                    mock.patch.object(sys, "argv", self._online_argv(output_dir, *flags)),
                    mock.patch.object(build_site, "fetch_protocols", return_value=[*catalog(), self._catalog_protocol("18/20", "4000", "2014-03-13")]),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=catalog()),
                    mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                    mock.patch.object(build_site, "build_dossiers_with_progress", side_effect=acquire),
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    self.assertEqual(build_site.main(), code, stderr.getvalue())
                    self.assertEqual((page.exists(), leftover.exists()), (True, False))
                    self.assertEqual("[summary]" in stderr.getvalue(), bool(reasons or "--exclusion-reason" in flags), stderr.getvalue())

    # Value: protects=a build whose store another build replaced while it wrote its pages ends with exit 1, is not marked finished and says that it wrote older pages; fails_when=the offline or the online path hands render_site no stamp, or the last comparison comes before the prune, so the older pages pass for a finished build, or the message says that the build left everything as it was; why_new=the last comparison stood before render_site; seam=main (argv), the store replaced inside render_static.prune
    def test_main_fails_when_another_build_replaced_the_store_while_it_rendered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            real = build_site.render_static.prune
            for mode in ("offline", "online"):
                output_dir = Path(tmp) / mode
                if mode == "offline":
                    _site_store_fixture.build_site_store(output_dir, [entry])

                def prune(directory: Path) -> None:
                    real(directory)
                    store = output_dir / build_site.sqlite_open.STORE_RELATIVE  # noqa: B023
                    other = store.with_name("other.sqlite")
                    other.write_bytes(store.read_bytes())
                    other.replace(store)

                with (
                    self.subTest(mode=mode),
                    mock.patch.object(sys, "argv", self._online_argv(output_dir, *(["--offline"] if mode == "offline" else []))),
                    mock.patch.object(build_site, "fetch_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=[self._catalog_protocol("21/84", "5799", "2026-06-12")]),
                    mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                    mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]),
                    mock.patch.object(build_site.render_static, "prune", side_effect=prune),
                    mock.patch.object(build_site.publication, "mark_build_finished") as finished,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    self.assertEqual(build_site.main(), 1, stderr.getvalue())
                    self.assertIn("ERROR [store replaced]", stderr.getvalue())
                    self.assertIn("The pages this build wrote are older than the new one.", stderr.getvalue())
                    self.assertNotIn("left the new one as it is", stderr.getvalue())
                    finished.assert_not_called()

    def _online_argv(self, output_dir: Path, *extra: str) -> list[str]:
        return ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir), *extra]

    @staticmethod
    def _catalog_protocol(document_number: str, protocol_id: str, datum: str) -> dict[str, Any]:
        return {
            "id": protocol_id,
            "dokumentnummer": document_number,
            "datum": datum,
            "titel": f"Protokoll {document_number}",
            "fundstelle": {"xml_url": f"https://example.test/{protocol_id}.xml"},
        }

    def test_online_main_refuses_an_unknown_week_before_building_any_dossier(self) -> None:
        catalog = [self._catalog_protocol("21/84", "5799", "2026-06-12"), self._catalog_protocol("21/70", "5780", "2026-05-20")]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            with (
                mock.patch.object(sys, "argv", self._online_argv(output_dir, "--week", "2030-01")),
                mock.patch.object(build_site, "fetch_protocols", return_value=catalog),
                mock.patch.object(build_site, "build_dossiers_with_progress") as build_dossiers,
                mock.patch.object(build_site, "render_site") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            ):
                code = build_site.main()
            self.assertEqual(code, 2)
            self.assertIn("--week 2030-01 ist nicht im Archiv; vorhanden: 2026-21, 2026-24", stderr.getvalue())
            build_dossiers.assert_not_called()
            render_site.assert_not_called()
            # Only the empty output directories exist; not a single file was written.
            self.assertEqual([p for p in output_dir.rglob("*") if p.is_file()], [])

    def test_online_main_threads_a_known_week_and_the_clock_into_render_site(self) -> None:
        protocol = self._catalog_protocol("21/84", "5799", "2026-06-12")
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            entry["report"]["protocol"]["id"] = "5799"
            with (
                mock.patch.object(sys, "argv", self._online_argv(output_dir, "--week", "2026-24", "--today", "2026-09-15")),
                mock.patch.object(build_site, "fetch_protocols", return_value=[protocol]),
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[entry]) as build_dossiers,
                mock.patch.object(build_site, "render_site", return_value=output_dir / "index.html") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build_site.main()
            self.assertEqual(code, 0)
            build_dossiers.assert_called_once()
            self.assertEqual(render_site.call_args.kwargs["today"], date(2026, 9, 15))
            self.assertEqual(render_site.call_args.kwargs["week"], (2026, 24))
            self.assertEqual([e["slug"] for e in render_site.call_args.kwargs["entries"]], ["21-84"])

    def test_online_main_accepts_a_week_held_only_by_preserved_dossiers(self) -> None:
        # The catalog holds both sittings, this run rebuilds only 21/84, and the
        # preserved 21/70 dossier keeps KW 21 in the archive.
        catalog = [self._catalog_protocol("21/84", "5799", "2026-06-12"), self._catalog_protocol("21/70", "5780", "2026-05-20")]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            preserved = self._entry("2026-05-20", "21/70", [self._item(1, [("SPD", 100)])])
            preserved["report"]["protocol"]["id"] = "5780"
            fresh = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            fresh["report"]["protocol"]["id"] = "5799"
            with (
                mock.patch.object(
                    sys, "argv",
                    self._online_argv(output_dir, "--week", "2026-21", "--detail-limit", "1"),
                ),
                mock.patch.object(build_site, "fetch_protocols", return_value=catalog),
                mock.patch.object(build_site, "load_existing_detail_entries", return_value=[preserved]),
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[fresh]),
                mock.patch.object(build_site, "render_site", return_value=output_dir / "index.html") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build_site.main()
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertEqual(render_site.call_args.kwargs["week"], (2026, 21))
            self.assertEqual([e["slug"] for e in render_site.call_args.kwargs["entries"]], ["21-84", "21-70"])

    def test_online_main_reports_a_week_whose_dossiers_failed_to_build(self) -> None:
        catalog = [self._catalog_protocol("21/84", "5799", "2026-06-12"), self._catalog_protocol("21/70", "5780", "2026-05-20")]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            fresh = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            fresh["report"]["protocol"]["id"] = "5799"
            with (
                mock.patch.object(sys, "argv", self._online_argv(output_dir, "--week", "2026-21")),
                mock.patch.object(build_site, "fetch_protocols", return_value=catalog),
                # 21/70 is in the catalog (so the pre-check passes) but its dossier never materialises.
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[fresh]),
                mock.patch.object(build_site, "render_site") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build_site.main()
            self.assertEqual(code, 2)
            self.assertIn("--week 2026-21 ist nicht im Archiv; vorhanden: 2026-24 (die Berichte unter data/ wurden bereits geschrieben", stderr.getvalue())
            render_site.assert_not_called()

    def test_online_main_fetches_the_whole_catalog_whatever_narrows_the_acquisition(self) -> None:
        # C1: completeness is judged against everything DIP lists, so
        # --document-number/--limit narrow what is acquired, never the catalog.
        catalog = [
            self._catalog_protocol("21/84", "5799", "2026-06-12"),
            self._catalog_protocol("21/83", "5798", "2026-06-11"),
            self._catalog_protocol("21/70", "5780", "2026-05-20"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            with (
                mock.patch.object(sys, "argv", self._online_argv(output_dir, "--document-number", "21/84")),
                mock.patch.object(build_site, "fetch_protocols", return_value=catalog) as fetch,
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[]) as build_dossiers,
                mock.patch.object(build_site, "run_data_pipeline", return_value=(None, None, set(), None)) as pipeline,
                mock.patch.object(build_site, "render_site", return_value=output_dir / "index.html") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build_site.main()
            self.assertEqual(code, 0)
            self.assertEqual(fetch.call_args.args[1:], (0, [], None))
            self.assertEqual([p["dokumentnummer"] for p in build_dossiers.call_args.args[0]], ["21/84"])
            self.assertEqual(len(render_site.call_args.kwargs["protocols"]), 3)
            written = json.loads((output_dir / "data" / "plenarprotokoll-catalog.json").read_text(encoding="utf-8"))
            self.assertTrue(written["authoritative"])
            self.assertEqual([p["dokumentnummer"] for p in written["protocols"]], ["21/84", "21/83", "21/70"])
            catalog_arg = pipeline.call_args.kwargs["catalog"]
            self.assertTrue(catalog_arg.authoritative)
            self.assertEqual(
                [s["document_number"] for s in catalog_arg.sittings], ["21/70", "21/83", "21/84"]
            )

    def test_online_main_reports_a_missing_document_number_as_an_error(self) -> None:
        catalog = [self._catalog_protocol("21/84", "5799", "2026-06-12")]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            with (
                mock.patch.object(sys, "argv", self._online_argv(output_dir, "--document-number", "21/999")),
                mock.patch.object(build_site, "fetch_protocols", return_value=catalog),
                mock.patch.object(build_site, "build_dossiers_with_progress") as build_dossiers,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            ):
                code = build_site.main()
            self.assertEqual(code, 1)
            self.assertIn("No BT Plenarprotokoll found for 21/999", stderr.getvalue())
            build_dossiers.assert_not_called()

    def test_select_acquisition_protocols_narrows_only_the_acquisition(self) -> None:
        catalog = [
            self._catalog_protocol("20/213", "4000", "2025-02-10"),
            self._catalog_protocol("21/84", "5799", "2026-06-12"),
            self._catalog_protocol("21/83", "5798", "2026-06-11"),
            self._catalog_protocol("21/70", "5780", "2026-05-20"),
        ]
        select = build_site.select_acquisition_protocols
        numbers = lambda rows: [p["dokumentnummer"] for p in rows]  # noqa: E731
        self.assertEqual(numbers(select(catalog, [], 0, None)), ["21/84", "21/83", "21/70", "20/213"])
        self.assertEqual(numbers(select(catalog, [], 2, 21)), ["21/84", "21/83"])
        self.assertEqual(numbers(select(catalog, [], 2, None)), ["21/84", "21/83"])
        self.assertEqual(numbers(select(catalog, [], 9, 20)), ["20/213"])
        self.assertEqual(numbers(select(catalog, ["21/70", "20/213"], 1, 21)), ["21/70", "20/213"])
        with self.assertRaises(build_site.dip.DipError):
            select(catalog, ["21/1"], 0, None)
        self.assertEqual(len(catalog), 4)

    def test_offline_main_judges_completeness_by_the_cached_authoritative_catalog_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            (output_dir / "data").mkdir(parents=True)
            entry = self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])
            _site_store_fixture.build_site_store(output_dir, [entry])
            args = SimpleNamespace(
                output_dir=output_dir, database_path=None, offline=True, week=None, today=date(2026, 9, 15)
            )
            cached = [{"id": "5799", "datum": "2026-06-12", "dokumentnummer": "21/84"}]
            path = output_dir / "data" / "plenarprotokoll-catalog.json"
            outcomes = []
            for label, payload in (
                ("authoritative", {"authoritative": True, "fetched_at": "2026-09-28T10:00:00Z", "protocols": cached}),
                ("older list-shaped cache", cached),
            ):
                text = json.dumps(payload)
                path.write_text(text, encoding="utf-8")
                with (
                    mock.patch.object(build_site, "parse_args", return_value=args),
                    mock.patch.object(build_site, "load_cached_protocols", return_value=cached),
                    mock.patch.object(build_site, "load_existing_detail_entries", return_value=[entry]),
                    mock.patch.object(build_site, "rebuild_cached_detail_pages", return_value=[entry]),
                    mock.patch.object(build_site, "run_data_pipeline", return_value=(None, None, set(), None)) as pipeline,
                    mock.patch.object(build_site, "render_site", return_value=output_dir / "index.html") as render_site,
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    self.assertEqual(build_site.main(), 0)
                outcomes.append((label, pipeline.call_args.kwargs["catalog"]))
                # An offline render never rewrites the catalog it read.
                self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertTrue(outcomes[0][1].authoritative)
        self.assertEqual([s["document_number"] for s in outcomes[0][1].sittings], ["21/84"])
        self.assertIsNone(outcomes[1][1])

    def test_load_cached_protocols_reads_the_catalog_file_and_ignores_the_older_shape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            (output_dir / "data").mkdir()
            path = output_dir / "data" / "plenarprotokoll-catalog.json"
            protocol = self._catalog_protocol("21/84", "5799", "2026-06-12")
            path.write_text(json.dumps({"authoritative": True, "protocols": [protocol]}), encoding="utf-8")
            self.assertEqual([p["id"] for p in build_site.load_cached_protocols(output_dir)], ["5799"])
            path.write_text(json.dumps([protocol]), encoding="utf-8")
            stderr = io.StringIO()
            with mock.patch.object(sys, "stderr", stderr):
                self.assertEqual(build_site.load_cached_protocols(output_dir), [])
            self.assertIn("predates the catalog format", stderr.getvalue())

    # Value: protects=an offline build meeting a cached catalog or report that is not UTF-8 warns naming the file and goes on with the readable reports; fails_when=load_cached_protocols catches only JSONDecodeError and the UnicodeDecodeError ends the build in a traceback; why_new=TODOS "Store gate checks 8 and 10" item 9; seam=load_cached_protocols
    def test_load_cached_protocols_names_a_catalog_or_report_that_is_not_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            data = output_dir / "data"
            data.mkdir()
            catalog = data / "plenarprotokoll-catalog.json"
            bad_report = data / "plenarprotokoll-21-83.json"
            catalog.write_bytes(b"\xff\xfe{")
            bad_report.write_bytes(b"\xff\xfe{")
            protocol = self._catalog_protocol("21/84", "5799", "2026-06-12")
            (data / "plenarprotokoll-21-84.json").write_text(json.dumps({"protocol": protocol}), encoding="utf-8")
            stderr = io.StringIO()
            with mock.patch.object(sys, "stderr", stderr):
                self.assertEqual(build_site.load_cached_protocols(output_dir), [protocol])
            self.assertIn(f"Could not read cached protocol catalog {catalog}", stderr.getvalue())
            self.assertIn(f"Skipping unreadable cached dossier {bad_report}", stderr.getvalue())

    # Value: protects=a cached report of a sitting the catalog or an earlier report already lists by number is not listed again, and the catalog's record stays the one listed, while a new number under a listed id is still added; fails_when=the rewritten skip in load_cached_protocols no longer checks the number, so an offline build lists a sitting twice or swaps in the report's record for the catalog's; why_new=coverage audit of cached-input-loaders (no test had a report whose number is already listed); seam=load_cached_protocols; no_claim=the offline render beyond the protocol list
    def test_load_cached_protocols_lists_a_sitting_once_by_its_number(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            data = output_dir / "data"
            data.mkdir()
            listed = self._catalog_protocol("21/84", "5799", "2026-06-12")
            (data / "plenarprotokoll-catalog.json").write_text(
                json.dumps({"authoritative": True, "protocols": [listed]}), encoding="utf-8")
            for name in ("plenarprotokoll-21-84.json", "plenarprotokoll-21-84 copy.json"):
                report = {"protocol": {**listed, "titel": "from the report"}}
                (data / name).write_text(json.dumps(report), encoding="utf-8")
            for number, datum in (("21/85", "2026-06-13"), ("21/86", "2026-06-14")):
                report = {"protocol": self._catalog_protocol(number, "5800", datum)}
                (data / f"plenarprotokoll-{number.replace('/', '-')}.json").write_text(json.dumps(report), encoding="utf-8")
            protocols = build_site.load_cached_protocols(output_dir)
            self.assertEqual([p["dokumentnummer"] for p in protocols], ["21/86", "21/85", "21/84"])
            self.assertEqual(protocols[2]["titel"], "Protokoll 21/84")

    def test_online_main_without_week_skips_the_archive_check(self) -> None:
        protocol = self._catalog_protocol("21/84", "5799", "2026-06-12")
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            with (
                mock.patch.object(sys, "argv", self._online_argv(output_dir)),
                mock.patch.object(build_site, "fetch_protocols", return_value=[protocol]),
                mock.patch.object(build_site, "unknown_week_error", wraps=build_site.unknown_week_error) as check,
                mock.patch.object(build_site, "build_dossiers_with_progress", return_value=[]),
                mock.patch.object(build_site, "render_site", return_value=output_dir / "index.html") as render_site,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build_site.main()
            self.assertEqual(code, 0)
            # Both archive checks (catalog, then built entries) run with no week and refuse nothing.
            self.assertEqual([c.args[0] for c in check.call_args_list], [None, None])
            self.assertEqual(check.call_args_list[0].args[1], [protocol])
            self.assertIsNone(render_site.call_args.kwargs["week"])
            self.assertEqual(render_site.call_args.kwargs["today"], date.today())


class OfflineRebuildEndToEndTests(unittest.TestCase):
    """[E2E] The offline build path with --week/--today against a fixture cache, unmocked."""

    @staticmethod
    def _seed(tmp: str) -> Path:
        """The fixture report, stamped with the current speech rule, cached and
        persisted: an offline render reads the store (A4 R1)."""
        output_dir = Path(tmp) / "site"
        (output_dir / "data").mkdir(parents=True)
        report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
        report["validation_summary"] = {"speech_kinds_version": speech_kinds.VERSION, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": build_site.dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}
        _support.stamp_reviewed(report)
        (output_dir / "data" / "plenarprotokoll-20-999.json").write_text(json.dumps(report), encoding="utf-8")
        _site_store_fixture.build_site_store(output_dir, [{"report": report}])
        return output_dir

    def _build(self, output_dir: Path, *extra: str) -> tuple[int, str]:
        argv = ["build", "--offline", "--output-dir", str(output_dir), *extra]
        with (
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            os.environ.pop("SOURCE_DATE_EPOCH", None)
            code = build_site.main()
        return code, stderr.getvalue()

    # Value: protects=an exported distribution SQLite (user_version or datenstand table) given as the store is refused by the offline render and by the read-only helper every read path uses, with the existing "distribution copy" message and no page written, and the helper closes the connection it opened when it refuses; fails_when=a read-only path checks the schema only and renders a downloaded release as if it were the build store, or the refusal leaks its read-only connection; why_new=A.2 follow-up (1): only the rebuild paths called require_build_store; seam=open_checked_store
    def test_offline_render_refuses_a_distribution_copy(self) -> None:
        for marker in ("PRAGMA user_version = 1", "CREATE TABLE datenstand (tag TEXT)"):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as tmp:
                output_dir = self._seed(tmp)
                store = _site_store_fixture.store_path(output_dir)
                conn = sqlite3.connect(store)
                conn.execute(marker)
                conn.commit()
                conn.close()
                code, stderr = self._build(output_dir)
                self.assertEqual(code, 1, stderr)
                self.assertIn("distribution copy", stderr)
                # Up front: before any facts are computed or any politikfelder line is logged.
                self.assertNotIn("facts: wrote", stderr)
                self.assertNotIn("politikfelder:", stderr)
                self.assertFalse((output_dir / "puls.html").exists())
                # A refusal closes the connection it opened: main()'s finally holds none yet.
                opened: list[sqlite3.Connection] = []
                real_open = build_site.facts.open_readonly

                def capture(path: Path) -> sqlite3.Connection:
                    opened.append(real_open(path))
                    return opened[-1]

                with (
                    mock.patch.object(build_site.facts, "open_readonly", side_effect=capture),
                    self.assertRaisesRegex(RuntimeError, "distribution copy"),
                ):
                    data_export.open_checked_store(store)
                self.assertEqual(len(opened), 1)
                with self.assertRaises(sqlite3.ProgrammingError):
                    opened[0].execute("SELECT 1")

    def test_offline_rebuild_with_pinned_flags_is_byte_identical(self) -> None:
        # Two offline rebuilds with the same --week/--today produce the same
        # puls.html; the plain rebuild (wall clock) differs only in the header
        # clock, and the dossier does not read the clock at all.
        with (
            tempfile.TemporaryDirectory() as plain_tmp,
            tempfile.TemporaryDirectory() as first_tmp,
            tempfile.TemporaryDirectory() as second_tmp,
        ):
            plain_dir = self._seed(plain_tmp)
            first_dir = self._seed(first_tmp)
            second_dir = self._seed(second_tmp)
            code, stderr = self._build(plain_dir)
            self.assertEqual(code, 0, stderr)
            for output_dir in (first_dir, second_dir):
                code, stderr = self._build(output_dir, "--week", "2024-20", "--today", "2026-09-17")
                self.assertEqual(code, 0, stderr)
            self.assertIn("offline: rendered 1 cached dossiers", stderr)
            self.assertRegex(stderr, r"\[puls\] KW 20/2024: 1 Sitzung, \d+ Themen?, \d+ Frageformate?, \d+ weitere, today=2026-09-17")
            first = (first_dir / "puls.html").read_text(encoding="utf-8")
            second = (second_dir / "puls.html").read_text(encoding="utf-8")
            plain = (plain_dir / "puls.html").read_text(encoding="utf-8")
            self.assertIn("20/999", first)
            self.assertIn("KW 20/2024", first)
            self.assertIn('Auswertung vom <time datetime="2026-09-17">17.09.2026</time>', first)
            self.assertEqual(first, second)
            self.assertNotEqual(plain, first)
            plain_dossier = (plain_dir / "protocols" / "plenarprotokoll-20-999.html").read_text(encoding="utf-8")
            pinned_dossier = (first_dir / "protocols" / "plenarprotokoll-20-999.html").read_text(encoding="utf-8")
            self.assertEqual(plain_dossier, pinned_dossier)

    # Value: protects=a plain --offline render warns once, naming '1 of 2', about a cached report from before the A1 Rede rule, then refuses because the store cannot hold it (R2), and stays silent and renders once it is stamped and persisted;
    #   fails_when=the offline path stops calling warn_unparsed_reports, warns for a stamped report or once per report, or renders a report the store does not hold;
    #   why_new=the warning was tested as a function and inside --repersist, never on the plain offline render that reads the cache; seam=none
    def test_offline_rebuild_warns_once_about_a_cached_report_from_before_the_a1_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            old = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
            old["protocol"].update({"id": "pp-test-2", "dokumentnummer": "20/998"})
            _support.stamp_reviewed(old)
            path = output_dir / "data" / "plenarprotokoll-20-998.json"
            path.write_text(json.dumps(old), encoding="utf-8")
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 1, stderr)
            self.assertEqual(stderr.count("predate the current speech-counting rule"), 1)
            self.assertIn("1 of 2 cached reports are stale", stderr)
            self.assertIn("1 cached report(s) are not in the store (20/998)", stderr)
            self.assertIn("If that refuses a report, follow the Fix it prints", stderr)
            self.assertIn(build_site.CONCURRENT_UPDATE_NOTE, stderr)
            self.assertFalse((output_dir / "puls.html").exists())
            old["validation_summary"] = {"speech_kinds_version": speech_kinds.VERSION, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": build_site.dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}
            path.write_text(json.dumps(old), encoding="utf-8")
            code, stderr = self._build(output_dir, "--repersist")
            self.assertEqual(code, 0, stderr)
            self.assertNotIn("predate the current speech-counting rule", stderr)
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 0, stderr)
            self.assertNotIn("predate the current speech-counting rule", stderr)

    @staticmethod
    def _cache_second_sitting(output_dir: Path) -> dict[str, Any]:
        report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
        report["protocol"].update({"id": "pp-test-2", "dokumentnummer": "20/998"})
        report["validation_summary"] = {"speech_kinds_version": speech_kinds.VERSION, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": build_site.dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}
        _support.stamp_reviewed(report)
        (output_dir / "data" / "plenarprotokoll-20-998.json").write_text(json.dumps(report), encoding="utf-8")
        return report

    # Value: protects=the page of a sitting excluded since leaves protocols/ with the next render, and nothing else does; fails_when=the page stays on disk unlinked, a file the build did not write goes too, or a refused run prunes; why_new=every other page folder is pruned; seam=main (argv), offline
    def test_the_page_of_a_sitting_excluded_since_is_pruned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            self._cache_second_sitting(output_dir)
            self.assertEqual(self._build(output_dir, "--repersist")[0], 0)
            pages = output_dir / "protocols"
            for name in ("notizen.html", "plenarprotokoll-entwurf.html"):
                (pages / name).write_text("eigene Datei", encoding="utf-8")
            built = {path.name for path in pages.iterdir()}
            self.assertIn("plenarprotokoll-20-998.html", built)
            (output_dir / "data" / "coverage-exclusions.json").write_text(json.dumps({"exclusions": [
                {"document_number": "20/998", "date": "2024-05-16", "reason": "source_defect", "reason_detail": "test"}]}), encoding="utf-8")
            code, stderr = self._build(output_dir)  # the store still holds the sitting
            self.assertEqual(code, 1, stderr)
            self.assertEqual({path.name for path in pages.iterdir()}, built)
            code, stderr = self._build(output_dir, "--repersist")
            self.assertEqual(code, 0, stderr)
            self.assertEqual({path.name for path in pages.iterdir()}, built - {"plenarprotokoll-20-998.html"})

    # Value: protects=a Dossier another build stored and wrote while this one rendered stays, and this one fails; fails_when=the prune goes by entries older than the store, so the new site links a page that is gone and both builds exit 0; why_new=render_site holds no lock; seam=main (argv), a replay with one more sitting inside an offline render
    def test_a_dossier_another_build_wrote_meanwhile_is_not_pruned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            self.assertEqual(self._build(output_dir, "--repersist")[0], 0)
            real, page, other = build_site.render_static.prune, output_dir / "protocols" / "plenarprotokoll-20-998.html", []

            def prune(directory):
                real(directory)
                if not other:
                    other.append(None)
                    self._cache_second_sitting(output_dir)
                    # A writer without the build lock, such as the daily update's swap: with it the second build is refused.
                    with mock.patch.object(build_site, "output_lock", return_value=contextlib.nullcontext()):
                        other[0] = self._build(output_dir, "--repersist")

            with mock.patch.object(build_site.render_static, "prune", side_effect=prune):
                code, stderr = self._build(output_dir)
            self.assertEqual(other[0][0], 0, other[0][1])
            self.assertEqual(code, 1, stderr)
            self.assertIn("ERROR [store replaced]", stderr)
            self.assertTrue(page.exists())

    # Value: protects=the publication manifest calls a sitting excluded when the store's exclusion record does; fails_when=an offline render repeats what an earlier run noted in the cached catalog, so a sitting taken back stays "excluded", or loses the sitting the record names; why_new=the reasons were read back from the catalog file; seam=main (argv), offline, data/features.json
    def test_the_manifest_takes_exclusions_from_the_record_not_the_cached_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            catalog = [{"id": "pp-taken-back", "dokumentnummer": "20/997", "datum": "2024-05-15", "dossier_failure_reasons": ["excluded"]},
                       {"id": "pp-excluded", "dokumentnummer": "20/996", "datum": "2024-05-14"}]
            (output_dir / "data" / "plenarprotokoll-catalog.json").write_text(json.dumps(
                {"authoritative": True, "fetched_at": "2026-01-01T06:00:00Z", "protocols": catalog}), encoding="utf-8")
            (output_dir / "data" / "coverage-exclusions.json").write_text(json.dumps({"exclusions": [
                {"document_number": "20/996", "date": "2024-05-14", "reason": "source_defect", "reason_detail": "test"}]}), encoding="utf-8")
            code, stderr = self._build(output_dir, "--repersist")
            self.assertEqual(code, 0, stderr)
            manifest = json.loads((output_dir / "data" / "features.json").read_text(encoding="utf-8"))
            self.assertEqual({item["document_number"]: (item["presentation_state"], item["failure_reasons"]) for item in manifest["domains"]["dossiers"]["items"]},
                             {"20/999": ("ready", []), "20/997": ("not_requested", []), "20/996": ("unavailable", ["excluded"])})

    # Value: protects=F7 (A4): an offline render with no store file exits 1 naming the repair and writes no page; fails_when=main renders the site without the store it reads, or dies with sqlite's "unable to open database file" traceback; why_new=--no-persist used to make a store-less render legal; seam=none
    def test_offline_render_without_a_store_names_the_repair_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            _site_store_fixture.store_path(output_dir).unlink()
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 1, stderr)
            self.assertIn(f"no store at {_site_store_fixture.store_path(output_dir)}", stderr)
            # A lost store is restored first; a rebuild is the fallback.
            self.assertIn("restore it from a backup", stderr)
            self.assertLess(stderr.index("restore it from a backup"), stderr.index("--offline --repersist"))
            self.assertIn("--enrich mp-roster", stderr)
            self.assertNotIn("Traceback", stderr)
            self.assertNotIn("unable to open database file", stderr)
            self.assertFalse((output_dir / "puls.html").exists())
            self.assertEqual(list((output_dir / "protocols").iterdir()), [])
            self.assertFalse(_site_store_fixture.store_path(output_dir).exists())

    # Value: protects=a cached report whose TOP holds an erased Beitrag of unknown Kind stops the offline render with a CachedReportError naming that report, before any page or JSON of any report is written; fails_when=validate_cached_kinds skips xml_withheld_contributions and render_withheld_contributions raises a bare ValueError after the first report's JSON and HTML are written (Codex review, 2026-12-06); why_new=TODOS.md "The cached-kind check skips erased Beiträge"; seam=none
    def test_offline_render_refuses_a_bad_erased_contribution_before_any_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            first_path = output_dir / "data" / "plenarprotokoll-20-999.json"
            first = json.loads(first_path.read_text(encoding="utf-8"))
            second = self._cache_second_sitting(output_dir)
            _site_store_fixture.build_site_store(output_dir, [{"report": first}, {"report": second}])
            second["agenda_items"][0]["xml_withheld_contributions"] = [
                {"kind": "removed_kind", "sequence": 1, "rede_id": "ID2099800100", "reason": speech_kinds.ERASED}
            ]
            second_path = output_dir / "data" / "plenarprotokoll-20-998.json"
            second_path.write_text(json.dumps(second), encoding="utf-8")
            before = {path: path.read_bytes() for path in (first_path, second_path)}
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 1, stderr)
            self.assertNotIn("Traceback", stderr)
            self.assertIn("ERROR [cached input]: 20/998 (", stderr)
            self.assertIn("Unknown contribution kind", stderr)
            self.assertFalse((output_dir / "puls.html").exists())
            self.assertEqual(list((output_dir / "protocols").iterdir()), [])
            self.assertEqual({path: path.read_bytes() for path in before}, before)

    # Value: protects=the offline render only reads the store: with the facts unchanged it leaves the file byte for byte as it was; fails_when=a render path opens the store for writing or rewrites it; why_new=T0.1 (A4) makes every render read the store; seam=none
    def test_offline_render_leaves_the_store_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            before = _site_store_fixture.store_path(output_dir).read_bytes()
            code, stderr = self._build(output_dir, "--today", "2026-09-15")
            self.assertEqual(code, 0, stderr)
            self.assertEqual(_site_store_fixture.store_path(output_dir).read_bytes(), before)

    # Value: protects=R2 (A4): a stored sitting whose cached report is gone stops the offline render, naming the sitting and the repair, before any page is written; fails_when=the coverage check runs one direction only and the pages mix a store sitting with no dossier; why_new=require_current_speech_rules sees only stored sittings; seam=none
    def test_offline_render_refuses_a_stored_sitting_without_its_cached_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            first = json.loads((output_dir / "data" / "plenarprotokoll-20-999.json").read_text(encoding="utf-8"))
            second = self._cache_second_sitting(output_dir)
            _site_store_fixture.build_site_store(output_dir, [{"report": first}, {"report": second}])
            (output_dir / "data" / "plenarprotokoll-20-998.json").unlink()
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 1, stderr)
            self.assertIn("1 stored sitting(s) have no cached report (20/998)", stderr)
            self.assertIn("restore their reports", stderr)
            self.assertNotIn("cached report(s) are not in the store", stderr)
            self.assertFalse((output_dir / "puls.html").exists())
            self.assertEqual(list((output_dir / "protocols").iterdir()), [])

    # Value: protects=a cached report whose date is no longer the store's stops the offline render before any page is written:
    #   --week is checked against the reports, index.html and puls.html take their week from the store; fails_when=only the ids are compared, so the
    #   pages name two dates, or --week ends in a traceback; why_new=Codex review of 7b809e51; seam=main (argv)
    def test_offline_render_refuses_a_report_dated_otherwise_than_the_store(self) -> None:
        for extra in ((), ("--week", "2026-28")):
            with self.subTest(extra), tempfile.TemporaryDirectory() as tmp:
                output_dir = self._seed(tmp)
                path = output_dir / "data" / "plenarprotokoll-20-999.json"
                report = json.loads(path.read_text(encoding="utf-8"))
                report["protocol"]["datum"] = "2026-07-07"
                path.write_text(json.dumps(report), encoding="utf-8")
                code, stderr = self._build(output_dir, *extra)
                self.assertEqual(code, 1, stderr)
                self.assertIn("1 sitting(s) have another date in the store than in their cached report (20/999). Fix: run --offline --repersist", stderr)
                self.assertFalse((output_dir / "puls.html").exists())
                self.assertEqual(list((output_dir / "protocols").iterdir()), [])
                code, stderr = self._build(output_dir, "--repersist", *extra)
                self.assertEqual(code, 0, stderr)

    # Value: protects=R2 (A4): a sitting the exclusion record lists (edited by hand) is still in the store; the offline render names that case and the repersist that drops it, not a restore; fails_when=the check reports the excluded sitting as a missing report and sends the operator to restore a file that is there; why_new=the record is written only after the staged rebuild, so only a hand edit reaches this state; seam=none
    def test_offline_render_names_a_recorded_exclusion_the_store_still_holds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            first = json.loads((output_dir / "data" / "plenarprotokoll-20-999.json").read_text(encoding="utf-8"))
            second = self._cache_second_sitting(output_dir)
            _site_store_fixture.build_site_store(output_dir, [{"report": first}, {"report": second}])
            (output_dir / "data" / "coverage-exclusions.json").write_text(
                json.dumps({"exclusions": [{"document_number": "20/998", "reason": "source_defect", "reason_detail": "test fixture"}]}), encoding="utf-8"
            )
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 1, stderr)
            self.assertIn("1 sitting(s) recorded as excluded are still in the store (20/998)", stderr)
            self.assertIn("Fix: run --offline --repersist, which drops them from the store.", stderr)
            self.assertNotIn("have no cached report", stderr)
            self.assertFalse((output_dir / "puls.html").exists())
            code, stderr = self._build(output_dir, "--repersist")
            self.assertEqual(code, 0, stderr)
            code, stderr = self._build(output_dir)
            self.assertEqual(code, 0, stderr)

    # Value: protects=a hand-edited exclusion record with a typo stops the build with an error line naming the file and its shape, before any page is written; fails_when=load_coverage_exclusions raises a bare exception (or json.loads/entry["document_number"] fail) and main ends in a traceback; why_new=TODOS.md "A malformed coverage-exclusions.json ends a build with a traceback"; seam=none
    def test_a_malformed_exclusion_record_stops_the_build_with_an_error_line(self) -> None:
        bad_records = {
            "not json": "{",
            "a list": "[]",
            "no list": '{"exclusions": {}}',
            "entry not an object": '{"exclusions": ["20/998"]}',
            "entry without number": '{"exclusions": [{"reason": "source_defect", "reason_detail": "test fixture"}]}',
            "blank number": '{"exclusions": [{"document_number": " "}]}',
            # Gate step 4: a bare "excluded", an unknown code or no detail says nothing about why.
            "bare excluded": '{"exclusions": [{"document_number": "20/998", "reason": "excluded"}]}',
            "reason not text": '{"exclusions": [{"document_number": "20/998", "reason": ["source_defect"], "reason_detail": "x"}]}',
            "unknown reason": '{"exclusions": [{"document_number": "20/998", "reason": "other", "reason_detail": "x"}]}',
            "no detail": '{"exclusions": [{"document_number": "20/998", "reason": "source_defect", "reason_detail": " "}]}',
        }
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            record = output_dir / "data" / "coverage-exclusions.json"
            for label, text in bad_records.items():
                with self.subTest(label):
                    record.write_text(text, encoding="utf-8")
                    for extra in ((), ("--repersist",)):
                        code, stderr = self._build(output_dir, *extra)
                        self.assertEqual(code, 1, stderr)
                        self.assertNotIn("Traceback", stderr)
                        self.assertIn(f"error: {record}", stderr)
                        self.assertIn('{"exclusions": [{"document_number": "21/7", "reason": "<code>", "reason_detail": "<why>", ...}, ...]}', stderr)
                        self.assertIn("Fix: repair the file, then re-run.", stderr)
                        self.assertFalse((output_dir / "puls.html").exists())

    # Value: protects=the listing modes, which never read the exclusion record, still run while it holds a typo, and --fetch-xml (which reads it) stops with the error line; fails_when=the record check runs before --list-capabilities or --explain-config returns, or --fetch-xml ends in a traceback; why_new=code review of the exclusion-record check (2026-11-03); seam=none
    def test_a_malformed_exclusion_record_blocks_only_the_paths_that_read_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            (output_dir / "data" / "coverage-exclusions.json").write_text("{", encoding="utf-8")
            for mode in ("--list-capabilities", "--explain-config"):
                with self.subTest(mode):
                    code, stderr = self._build(output_dir, mode)
                    self.assertEqual(code, 0, stderr)
            argv = ["build", "--fetch-xml", "--output-dir", str(output_dir)]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as err,
                mock.patch.object(build_site, "fetch_missing_xml") as fetch,
            ):
                code = build_site.main()
            stderr = err.getvalue()
            fetch.assert_not_called()
            self.assertEqual(code, 1, stderr)
            self.assertNotIn("Traceback", stderr)
            self.assertIn("Fix: repair the file, then re-run.", stderr)

    def test_offline_rebuild_with_an_unknown_week_writes_no_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            code, stderr = self._build(output_dir, "--week", "2024-21")
            self.assertEqual(code, 2)
            self.assertIn("--week 2024-21 ist nicht im Archiv; vorhanden: 2024-20", stderr)
            self.assertFalse((output_dir / "puls.html").exists())
            self.assertFalse((output_dir / "index.html").exists())
            self.assertEqual(list((output_dir / "protocols").iterdir()), [])
            self.assertEqual(
                sorted(p.name for p in (output_dir / "data").iterdir()),
                ["open-parlament.sqlite", "plenarprotokoll-20-999.json"],
            )

    def test_offline_rebuild_with_a_bad_epoch_exits_before_reading_the_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = self._seed(tmp)
            argv = ["build", "--offline", "--output-dir", str(output_dir)]
            with (
                mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "gestern"}),
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            ):
                code = build_site.main()
            self.assertEqual(code, 2)
            self.assertIn("SOURCE_DATE_EPOCH must be an integer Unix timestamp, got 'gestern'", stderr.getvalue())
            self.assertFalse((output_dir / "protocols").exists())


class StoreCoverageGapTests(unittest.TestCase):
    """R2 (A4): the cached reports and the store's protocols must name the same sittings."""

    @staticmethod
    def _store(rows: list[tuple[str, str]]) -> sqlite3.Connection:
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE protocols (id TEXT PRIMARY KEY, document_number TEXT, date TEXT)")
        conn.executemany("INSERT INTO protocols (id, document_number) VALUES (?, ?)", rows)
        return conn

    @staticmethod
    def _entries(*pairs: tuple[str, str]) -> list[dict[str, Any]]:
        return [{"report": {"protocol": {"id": pid, "dokumentnummer": number}}} for pid, number in pairs]

    def test_the_same_sittings_pass_whatever_the_order(self) -> None:
        store = self._store([("pp-2", "21/2"), ("pp-1", "21/1")])
        self.assertIsNone(build_site.store_coverage_gap(store, self._entries(("pp-1", "21/1"), ("pp-2", "21/2"))))

    def test_matches_on_the_protocol_id_the_store_is_keyed_by(self) -> None:
        # A report whose id is padded is the same sitting to persist (clean), so not a gap.
        store = self._store([("pp-1", "21/1")])
        self.assertIsNone(build_site.store_coverage_gap(store, self._entries((" pp-1 ", "21/1"))))
        gap = build_site.store_coverage_gap(store, self._entries(("pp-9", "21/1")))
        self.assertIn("1 cached report(s) are not in the store (21/1)", gap)
        self.assertIn("1 stored sitting(s) have no cached report (21/1)", gap)

    def test_names_both_directions_up_to_the_limit_and_counts_the_rest(self) -> None:
        store = self._store([(f"s-{n}", f"21/{n}") for n in range(1, 8)])
        gap = build_site.store_coverage_gap(store, self._entries(("r-1", "20/1")), limit=5)
        self.assertIn("1 cached report(s) are not in the store (20/1). Fix: run --offline --repersist", gap)
        self.assertIn("A cached report the store does not hold can instead be moved out of data/", gap)
        self.assertIn("--exclude-document-number in an online run", gap)
        # Only the offline render adds the concurrent-update note: the online run
        # and the demo build are the writers themselves.
        self.assertNotIn(build_site.CONCURRENT_UPDATE_NOTE, gap)
        self.assertIn("7 stored sitting(s) have no cached report (21/1, 21/2, 21/3, 21/4, 21/5 and 2 more)", gap)

    def test_a_stored_sitting_recorded_as_excluded_is_its_own_case(self) -> None:
        store = self._store([("pp-1", "21/1"), ("pp-2", "21/2"), ("pp-3", "21/3")])
        gap = build_site.store_coverage_gap(store, self._entries(("pp-1", "21/1")), excluded={" 21/2"})
        self.assertIn("1 stored sitting(s) have no cached report (21/3)", gap)
        self.assertIn("1 sitting(s) recorded as excluded are still in the store (21/2)", gap)
        self.assertIsNone(build_site.store_coverage_gap(self._store([("pp-1", "21/1")]), self._entries(("pp-1", "21/1")), excluded={"21/2"}))

    # Value: protects=a cached report with no dokumentnummer that the store lacks is named by its protocol id, not by a blank or a crash; fails_when=the label falls back to None/"" or the sort of mixed labels raises;
    #   why_new=every row above carries a number; unnumbered reports reach the build (cached_report_fix has a placeholder for them); seam=none; no_claim=none beyond protects
    def test_an_unnumbered_report_is_named_by_its_protocol_id(self) -> None:
        gap = build_site.store_coverage_gap(self._store([]), self._entries(("pp-7", None), ("pp-8", "21/8")))
        self.assertIn("2 cached report(s) are not in the store (21/8, pp-7)", gap)

    def test_an_empty_store_and_no_reports_agree(self) -> None:
        self.assertIsNone(build_site.store_coverage_gap(self._store([]), []))


class SourceLinkGuardTests(unittest.TestCase):
    """The rows of overview.html only link to allowlisted https sources."""

    def _page(self, xml_url: str, pdf_url: str) -> str:
        return overview([sitting("21/84", xml_url=xml_url, pdf_url=pdf_url)])

    def test_unsafe_protocol_urls_are_omitted(self) -> None:
        archive = self._page("javascript:alert(1)", "data:text/html,x")
        self.assertNotIn("javascript:", archive)
        self.assertNotIn("data:text", archive)
        self.assertNotIn('href=""', archive)

    # Value: protects=a sitting in the overview links only to its Dossier and the Bundestag's own XML and PDF; fails_when=a link to the cached report, which holds withheld speech text, or to the whole dataset comes back, or the Methodik still says a Dossier links the report; why_new=1,626 links led into data/, which is never uploaded; seam=render_overview, quellen.page; no_claim=the page header and footer
    def test_a_sitting_links_to_nothing_in_data(self) -> None:
        archive = self._page("https://dserver.bundestag.de/btp/21/21084.xml", "https://dserver.bundestag.de/btp/21/21084.pdf")
        (row,) = Page(archive).select("li[data-sitting]")
        self.assertEqual([(link.attrs["href"], link.text()) for link in row.select("a")], [
            ("protocols/plenarprotokoll-21-84.html", "Sitzung 21/84"),
            ("https://dserver.bundestag.de/btp/21/21084.pdf", "PDF"), ("https://dserver.bundestag.de/btp/21/21084.xml", "XML")])
        self.assertNotIn('href="data/', archive)
        self.assertNotIn("Zwischenbericht", quellen.page())


class WeekRadarPageTests(unittest.TestCase):
    """puls.html as a week radar: header, rows, Außerdem line, band states (build order §9-13)."""

    _item = SittingWeekComparisonTests._item
    _entry = SittingWeekComparisonTests._entry
    _pos = staticmethod(WeekRadarDataTests._pos)
    TODAY = date(2026, 9, 15)

    def _week(self) -> list[dict[str, Any]]:
        """Wed/Thu/Fri of KW 24/2026 plus an older week sharing one procedure.

        Wed: Befragung (6, the week's biggest), KI-Antrag (3), Wohngeld (3).
        Thu: bill with two Antrag twins (7, roll-call vote, summary), a four-Antrag
        group (4, returning from KW 21), Zwerg (1), a zero-speech item.
        Fri: Freitag drei (3), an untitled TOP (2 speeches, one recorded speaker).
        """
        wed = self._entry("2026-06-10", "21/82", [
            question_format_item(self._item(1, [("Regierung", 50)] * 2 + [("SPD", 50)] * 4), "Befragung der Bundesregierung (einleitend BMJ)", 4, 3),
            self._item(2, [("SPD", 100)] * 3, [self._pos("K1", "KI-Antrag")]),
            self._item(3, [("CDU/CSU", 100)] * 3, [self._pos("W1", "Wohngeld retten")]),
        ])
        thu = self._entry("2026-06-11", "21/83", [
            dict(
                self._item(
                    1,
                    [("CDU/CSU", 100)] * 3 + [("BÜNDNIS 90/DIE GRÜNEN", 100)] * 2 + [("AfD", 100)] * 2,
                    [self._pos("G1", "Gesetz zur Sache", "Gesetzgebung", "1. Beratung",
                               twins=[("A8", "Begleitantrag eins", "Antrag", "Beratung"), ("A9", "Begleitantrag zwei", "Antrag", "Beratung")])],
                ),
                heading="Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Sache",
                votes=[{"id": "vote-1"}, {"id": "vote-1"}],
                llm_summary={
                    "text": "Die Koalition warb für das Gesetz, die Opposition hielt dagegen.",
                    "source_chunks": [
                        {"id": "R-1", "rede_id": "R1", "source_page": {"page": "100", "quadrant": "A"}},
                        {"id": "R-2", "rede_id": "MISSING", "source_page": {"page": "101"}},
                    ],
                },
            ),
            dict(
                self._item(2, [("SPD", 100)] * 4, [
                    self._pos("A1", "Bildung bezahlbar machen"),
                    self._pos("A2", "Zukunftsinvestitionen statt Kürzungen"),
                    self._pos("A3", "BAföG stärken"),
                    self._pos("A4", "Studienstarthilfe ausweiten"),
                ]),
                heading="Beratung der Anträge zur Bildung",
            ),
            self._item(3, [("SPD", 100)], [self._pos("Z1", "Zwerg")]),
            dict(self._item(4, []), xml_speech_count=0),
        ])
        thu["report"]["protocol"]["verteildatum"] = "2026-06-15"
        thu["report"]["protocol"]["pdf_url"] = "https://dserver.bundestag.de/btp/21/21083.pdf"
        thu["report"]["agenda_items"][0]["xml_speakers"][0]["rede_id"] = "R1"
        fri = self._entry("2026-06-12", "21/84", [
            self._item(1, [("AfD", 100)] * 3, [self._pos("F1", "Freitag drei")]),
            self._item(2, [("Die Linke", 100)] * 2),
        ])
        older = self._entry("2026-05-21", "21/80", [
            self._item(1, [("SPD", 100)] * 2, [self._pos("A2", "Zukunftsinvestitionen statt Kürzungen", "Antrag", "1. Beratung")]),
        ])
        return [fri, thu, wed, older]

    def _render(self, entries=None, *, today=None, features=None, week=None, vote_counts=None) -> str:
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO):
            return puls_page.page(
                entries if entries is not None else self._week(),
                database_href=None,
                features=features or all_selection(),
                today=today or self.TODAY,
                week=week,
                vote_counts=vote_counts,
                coverage=complete_coverage(entries if entries is not None else self._week()),
            )

    @staticmethod
    def _section(markup: str, class_name: str) -> str:
        match = re.search(rf'<section class="{class_name}".*?</section>', markup, re.S)
        assert match, f"no <section class=\"{class_name}\">"
        return match.group(0)

    @staticmethod
    def _rows(radar: str) -> list[str]:
        return radar.split('<li class="radar-row"')[1:]

    # -- header -----------------------------------------------------------

    def test_header_running_week(self) -> None:
        markup = self._render(today=date(2026, 6, 11))
        header = re.search(r'<header class="page-header">(.*?)</header>', markup, re.S).group(1)
        self.assertIn('<span class="eyebrow">Wochenübersicht</span>', header)
        self.assertIn("<h1>Was der Bundestag in KW 24/2026 bisher verhandelt hat</h1>", header)
        self.assertIn(
            '29 Reden in 9 Tagesordnungspunkten · Stand <time datetime="2026-06-11">11.06.2026</time>: '
            "3 Sitzungen erfasst, Woche l&auml;uft",
            header,
        )
        self.assertNotIn("Auswertung vom", header)
        self.assertNotIn("Datenstand", header)

    def test_header_past_week_within_one_iso_week(self) -> None:
        markup = self._render(today=date(2026, 6, 16))  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
        header = re.search(r'<header class="page-header">(.*?)</header>', markup, re.S).group(1)
        self.assertIn('<span class="eyebrow">Wochenübersicht</span>', header)
        self.assertIn("<h1>Was der Bundestag in KW 24/2026 verhandelt hat</h1>", header)
        self.assertIn(
            "29 Reden in 9 Tagesordnungspunkten · Stand: 3 Sitzungen, letztes Protokoll 21/84 vom "
            '<time datetime="2026-06-12">12.06.2026</time> · Auswertung vom <time datetime="2026-06-16">16.06.2026</time>',  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
            header,
        )

    def test_header_older_week_leads_with_its_age(self) -> None:
        # KW 24/2026 seen from KW 28: four ISO weeks, an ordinary sitting break.
        markup = self._render(today=date(2026, 7, 7))
        header = re.search(r'<header class="page-header">(.*?)</header>', markup, re.S).group(1)
        self.assertIn('<span class="eyebrow">Wochenübersicht</span>', header)
        self.assertIn("Letzte Woche mit Dossier: vor 4 Wochen · 29 Reden in 9 Tagesordnungspunkten · 3 Sitzungen, letztes Protokoll 21/84 vom", header)
        self.assertIn('Auswertung vom <time datetime="2026-07-07">07.07.2026</time>', header)
        self.assertNotIn("stale-flag", header)
        # A build dated before the week renders as a past week and warns.
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr:
            early = puls_page.page(
                self._week(), database_href=None, today=date(2026, 6, 1), coverage=complete_coverage(self._week()))
        self.assertIn("Stand: 3 Sitzungen", early)
        self.assertIn("warning: [puls] Auswertung liegt vor der ausgewählten Woche", stderr.getvalue())

    # Value: protects=a week older than STALE_AFTER_WEEKS is flagged as not current in text right after the h1, outside it, and the facts line does not repeat the age; fails_when=the age stays only in the muted facts line, the flag lands inside the heading's accessible name, or a running or recent week is flagged; why_new=the h1 read as current for a months-old week; seam=none; no_claim=visual contrast of the flag
    def test_header_flags_a_stale_week_after_the_h1(self) -> None:
        stale = self._render(today=date(2026, 7, 14))
        header = re.search(r'<header class="page-header">(.*?)</header>', stale, re.S).group(1)
        self.assertIn(
            '<h1>Was der Bundestag in KW 24/2026 verhandelt hat</h1>'
            '<p class="stale-flag">Nicht aktuell: letzte Woche mit Dossier vor 5 Wochen</p>',
            header,
        )
        facts_line = re.search(r'<p class="week-facts">(.*?)</p>', header, re.S).group(1)
        self.assertTrue(facts_line.startswith("29 Reden in 9 Tagesordnungspunkten · 3 Sitzungen, letztes Protokoll"))
        self.assertNotIn("vor 5 Wochen", facts_line)
        self.assertIn(".stale-flag {", stale)
        for today in (date(2026, 6, 11), date(2026, 6, 16), date(2026, 7, 7)):  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
            self.assertNotIn('class="stale-flag"', self._render(today=today), msg=today)

    def test_header_uses_verteildatum_when_the_newest_protocol_has_one(self) -> None:
        entries = self._week()
        entries[0]["report"]["protocol"]["verteildatum"] = "2026-06-15T00:00:00"
        markup = self._render(entries, today=date(2026, 6, 16))  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
        self.assertIn('letztes Protokoll 21/84 verteilt am <time datetime="2026-06-15">15.06.2026</time>', markup)

    def test_sitting_chips_in_date_order_with_stem_fallback(self) -> None:
        entries = self._week()
        del entries[2]["report"]["protocol"]["dokumentnummer"]
        markup = self._render(entries)
        chips = re.search(r'<nav class="week-chips" aria-label="Sitzungen dieser Woche">(.*?)</nav>', markup, re.S).group(1)
        self.assertEqual(
            re.findall(r'<a href="([^"]+)">(.*?)</a>', chips),
            [
                ("protocols/plenarprotokoll-21-82.html", '<time datetime="2026-06-10">Mi 10.06.</time> · plenarprotokoll-21-82'),
                ("protocols/plenarprotokoll-21-83.html", '<time datetime="2026-06-11">Do 11.06.</time> · 21/83'),
                ("protocols/plenarprotokoll-21-84.html", '<time datetime="2026-06-12">Fr 12.06.</time> · 21/84'),
            ],
        )
        self.assertIn('<a href="protocols/plenarprotokoll-21-84.html">Neuestes Protokoll</a>', markup)

    def test_undated_sittings_are_noted_and_warned_about(self) -> None:
        entries = self._week()
        entries.append(self._entry("", "21/90", [self._item(1, [("SPD", 100)])]))
        entries.append(self._entry("kein Datum", "21/91", [self._item(1, [("SPD", 100)])]))
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr:
            markup = puls_page.page(entries, database_href=None, today=self.TODAY)
        self.assertIn('<p class="week-note">2 neuere Sitzungen ohne Datum nicht ber&uuml;cksichtigt</p>', markup)
        self.assertIn("warning: [puls] 2 Sitzungen ohne Datum ausgeschlossen (21/90, 21/91)", stderr.getvalue())
        self.assertRegex(stderr.getvalue(), r"\[puls\] KW 24/2026: 3 Sitzungen, 5 Themen, 1 Frageformat, 2 weitere, today=2026-09-15, 2 Sitzungen ohne gültiges Datum")

    def test_only_undated_sittings_render_the_shell_sentence(self) -> None:
        entries = [self._entry("", "21/90", [self._item(1, [("SPD", 100)])])]
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr:
            markup = puls_page.page(entries, database_href=None, today=self.TODAY)
        self.assertIn("Die erzeugten Sitzungen tragen kein Datum, ein Wochenradar ist nicht möglich.", markup)
        self.assertNotIn("Es wurden noch keine Sitzungen erzeugt.", markup)
        self.assertNotIn('<li class="radar-row"', markup)
        self.assertIn("warning: [puls] kein Wochenradar möglich: keine datierte Sitzung", stderr.getvalue())
        empty = self._render([])
        self.assertIn("Es wurden noch keine Sitzungen erzeugt.", empty)

    def test_zero_speech_week_keeps_the_heading_and_one_note(self) -> None:
        entries = [self._entry("2026-06-12", "21/84", [dict(self._item(1, []), xml_speech_count=0), dict(self._item(2, []), xml_speech_count=0)])]
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr:
            markup = puls_page.page(entries, database_href=None, today=self.TODAY)
        radar = self._section(markup, "radar")
        self.assertIn("<h2 id=\"radar-h2\">Wor&uuml;ber am meisten gesprochen wurde</h2>", radar)
        self.assertIn('<p class="week-note">In dieser Woche wurden keine Reden extrahiert.</p>', radar)
        self.assertNotIn("radar-method", radar)
        self.assertNotIn("radar-row", radar)
        self.assertNotIn("radar-also", radar)
        self.assertIn("0 Reden in 2 Tagesordnungspunkten", markup)
        self.assertIn("warning: [puls] KW 24/2026: keine Reden extrahiert (leere Eingabe oder Extraktion), Abruf prüfen", stderr.getvalue())

    # Value: protects=a week with only Fragestunde/Befragung turns and no Reden still lists those turns in the Außerdem line instead of saying only that nothing was extracted;
    #   fails_when=render_radar_section's zero-Reden branch drops render_radar_also again, or keeps the "keine Reden" note without saying that questions and answers exist;
    #   why_new=test_zero_speech_week only has items with no Beiträge, so the branch never met a question format; seam=none
    def test_a_week_of_only_question_turns_lists_them_in_the_also_line(self) -> None:
        item = dict(
            self._item(1, []),
            heading="Fragestunde",
            question_formats=["fragestunde"],
            xml_speech_count=0,
            xml_contributions=[{"kind": "fragestunde_frage"}] * 2 + [{"kind": "fragestunde_antwort"}] * 3,
        )
        entries = [self._entry("2026-06-12", "21/84", [item])]
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO):
            markup = puls_page.page(entries, database_href=None, today=self.TODAY)
        radar = self._section(markup, "radar")
        self.assertIn("In dieser Woche wurden keine Reden extrahiert, nur Fragen und Antworten aus Frageformaten.", radar)
        self.assertIn("Fragestunde</a> · 2 Fragen, 3 Antworten", radar)
        self.assertNotIn("radar-row", radar)

    # -- radar rows -------------------------------------------------------

    def test_rows_rank_across_the_three_sittings_with_one_denominator(self) -> None:
        markup = self._render()
        radar = self._section(markup, "radar")
        self.assertIn("Anteil an allen 29 Reden; Frageformate wie die Befragung der Bundesregierung (einleitend BMJ) (6 Reden, 4 Fragen, 3 Antworten) werden nicht als Thema gerankt, und ihre Fragen und Antworten sind keine Reden.", radar)
        rows = self._rows(radar)
        self.assertEqual(len(rows), 5)
        self.assertEqual(
            [re.search(r'<strong>(\d+ Reden?)</strong><small>([^<]+)</small>', row).groups() for row in rows],
            [("7 Reden", "24,1% der Woche"), ("4 Reden", "13,8% der Woche"), ("3 Reden", "10,3% der Woche"), ("3 Reden", "10,3% der Woche"), ("3 Reden", "10,3% der Woche")],
        )
        self.assertEqual([re.search(r'style="width:([\d.]+)%"', row).group(1) for row in rows], ["100.00", "57.14", "42.86", "42.86", "42.86"])
        self.assertEqual(
            [re.search(r'class="radar-open"><a href="([^"]+)">', row).group(1) for row in rows],
            [
                "protocols/plenarprotokoll-21-83.html#top-1",
                "protocols/plenarprotokoll-21-83.html#top-2",
                "protocols/plenarprotokoll-21-84.html#top-1",
                "protocols/plenarprotokoll-21-82.html#top-2",
                "protocols/plenarprotokoll-21-82.html#top-3",
            ],
        )
        self.assertIn("Do 11.06. · Tagesordnungspunkt 1 · Debatte im Protokoll öffnen", rows[0])
        self.assertNotIn("Aufmerksamkeit", radar)
        self.assertNotIn("Neu auf der Tagesordnung", radar)
        # No rank ordinals: the rows are an unordered list with ids only.
        self.assertIn('<ul class="radar-list">', radar)
        self.assertNotIn("<ol", radar)

    def test_lead_title_row_with_twins_and_the_heading_in_the_title_attribute(self) -> None:
        row = self._rows(self._section(self._render(), "radar"))[0]
        self.assertIn('<span class="eyebrow">Gesetzgebung · 1. Beratung · mit 2 Anträgen</span>', row)
        self.assertIn(
            '<strong class="radar-title"><a href="protocols/plenarprotokoll-21-83.html#top-1" '
            'title="Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes zur Sache">Gesetz zur Sache</a></strong>',
            row,
        )
        self.assertIn('<p class="radar-siblings">mit: Begleitantrag eins · Begleitantrag zwei</p>', row)
        self.assertNotIn("Erste Beratung des von", row.split("radar-title")[1].split("</strong>")[1])

    def test_equal_weight_row_links_the_label_and_lists_titles_alike(self) -> None:
        row = self._rows(self._section(self._render(), "radar"))[1]
        self.assertNotIn('<strong class="radar-title">', row)
        self.assertIn(
            '<span class="eyebrow"><a href="protocols/plenarprotokoll-21-83.html#top-2" title="Beratung der Anträge zur Bildung">'
            "Antrag · Beratung · 4 Anträge gemeinsam</a></span>",
            row,
        )
        titles = re.search(r'<ul class="radar-titles">(.*?)</ul>', row, re.S).group(1)
        self.assertEqual(
            re.findall(r'<li class="radar-group-title">([^<]+)</li>', titles),
            ["Bildung bezahlbar machen", "Zukunftsinvestitionen statt Kürzungen", "BAföG stärken"],
        )
        self.assertIn(
            '<li class="radar-group-more"><a href="protocols/plenarprotokoll-21-83.html#top-2" title="Studienstarthilfe ausweiten">und 1 weitere</a></li>',
            titles,
        )
        # The heading is only ever a title attribute, never a visible title.
        self.assertEqual(row.count("Beratung der Anträge zur Bildung"), 1)
        self.assertNotIn(">Beratung der Anträge zur Bildung<", row)

    def test_trace_links_only_the_earlier_occurrence(self) -> None:
        rows = self._rows(self._section(self._render(), "radar"))
        self.assertIn(
            '<p class="radar-trace">Fortgesetzt: <a href="protocols/plenarprotokoll-21-80.html#top-1">1. Beratung in KW 21/2026</a> &rarr; Beratung diese Woche</p>',
            rows[1],
        )
        self.assertEqual(sum("radar-trace" in row for row in rows), 1)

    def test_who_stack_legend_short_names(self) -> None:
        rows = self._rows(self._section(self._render(), "radar"))
        self.assertIn('<p class="radar-legend">CDU/CSU 3 · Grüne 2 · AfD 2</p>', rows[0])
        stack = re.search(r'<div aria-hidden="true"><div class="who-stack">(.*?)</div></div>', rows[0]).group(1)
        self.assertEqual(re.findall(r'width:([\d.]+)%', stack), ["42.86", "28.57", "28.57"])
        self.assertIn('title="BÜNDNIS 90/DIE GRÜNEN: 2"', stack)

    def test_summary_block_is_unconditional_and_receipts_point_at_the_dossier(self) -> None:
        with_summaries = self._rows(self._section(self._render(), "radar"))[0]
        self.assertIn('<div class="radar-summary"><p>Die Koalition warb für das Gesetz, die Opposition hielt dagegen.</p>', with_summaries)
        receipts = re.search(r'<p class="radar-receipts">(.*?)</p>', with_summaries).group(1)
        self.assertEqual(
            receipts,
            '<a href="protocols/plenarprotokoll-21-83.html#speech-1-R1">R-1 · S. 100A</a>'
            "<span>R-2 · S. 101</span>"
            '<a href="https://dserver.bundestag.de/btp/21/21083.pdf">Originalprotokoll</a>',
        )
        without = self._rows(self._section(self._render(features=default_selection()), "radar"))[0]
        self.assertIn("radar-summary", without)
        # Rows without a usable summary have no slot at all.
        self.assertEqual(sum("radar-summary" in row for row in self._rows(self._section(self._render(), "radar"))), 1)

    def test_vote_badge_is_unconditional(self) -> None:
        rows = self._rows(self._section(self._render(), "radar"))
        self.assertIn('<a class="badge radar-badge" href="bundestag.html#abstimmen">namentlich abgestimmt</a>', rows[0])
        # A visited badge keeps its amber: the global a:visited rule outranks .radar-badge.
        self.assertIn(".radar-badge:visited {", self._render())
        self.assertEqual(sum("radar-badge" in row for row in rows), 1)
        without = self._rows(self._section(self._render(features=default_selection()), "radar"))
        self.assertEqual(sum("radar-badge" in row for row in without), 1)

    def test_api_titles_and_headings_are_escaped(self) -> None:
        entries = [self._entry("2026-06-12", "21/84", [
            dict(self._item(1, [("SPD", 100)] * 2, [self._pos("X1", "<script>alert(1)</script> & Co")]), heading="<b>fett</b>"),
        ])]
        markup = self._render(entries)
        self.assertNotIn("<script>alert(1)</script>", markup)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; &amp; Co", markup)
        self.assertIn('title="&lt;b&gt;fett&lt;/b&gt;"', markup)

    # -- Außerdem line ----------------------------------------------------

    def test_ausserdem_line_formats_and_remaining(self) -> None:
        radar = self._section(self._render(), "radar")
        self.assertIn(
            '<p class="radar-also">Außerdem, nicht als Thema gerankt: '
            '<a href="protocols/plenarprotokoll-21-82.html#top-1">Befragung der Bundesregierung (einleitend BMJ)</a> · 6 Reden, 4 Fragen, 3 Antworten · 20,7% (Mi 10.06., TOP 1) · '
            'Weitere 2 Tagesordnungspunkte: <a href="protocols/plenarprotokoll-21-83.html">21/83</a> (1) · <a href="protocols/plenarprotokoll-21-84.html">21/84</a> (1)</p>',
            radar,
        )

    # Value: protects=a radar row and an "Außerdem" entry name the item as the Protokoll and the linked card do, not by its place in the file; fails_when=the label is built from the index ("Tagesordnungspunkt 1" for the card "Tagesordnungspunkt 22" in 21/116); why_new=the fixtures gave every item a top_id equal to its index; seam=none
    def test_radar_names_an_item_by_its_printed_label(self) -> None:
        entries = [self._entry("2026-06-10", "21/82", [
            {**self._item(1, [("SPD", 100)] * 3, [self._pos("K1", "KI-Antrag")]), "top_id": "Tagesordnungspunkt 22"},
            {**self._item(2, [("SPD", 100)] * 2, [self._pos("K2", "Bahn-Antrag")]), "top_id": "Zusatzpunkt 5"},
            {**self._item(3, [("SPD", 100)], [self._pos("K3", "Wald-Antrag")]), "top_id": None},
            {**self._item(4, []), "top_id": "Tagesordnungspunkt 2", "heading": "Fragestunde",
             "question_formats": ["fragestunde"], "xml_contributions": [{"kind": "fragestunde_frage"}]},
        ])]
        radar = self._section(self._render(entries), "radar")
        self.assertEqual(re.findall(r'radar-open"><a href="[^"]*#(top-\d+)">([^<]*)</a>', radar), [
            ("top-1", "Mi 10.06. · Tagesordnungspunkt 22 · Debatte im Protokoll öffnen"),
            ("top-2", "Mi 10.06. · Zusatzpunkt 5 · Debatte im Protokoll öffnen"),
            ("top-3", "Mi 10.06. · Debatte im Protokoll öffnen"),
        ])
        self.assertIn("(Mi 10.06., TOP 2)", radar)

    def test_ausserdem_line_formats_only(self) -> None:
        entries = [self._entry("2026-06-10", "21/82", [
            {
                **self._item(1, []),
                "heading": "Fragestunde",
                "question_formats": ["fragestunde"],
                "xml_contributions": [{"kind": "fragestunde_frage"}] * 2 + [{"kind": "fragestunde_antwort"}] * 3,
            },
            self._item(2, [("SPD", 100)] * 3, [self._pos("K1", "KI-Antrag")]),
        ])]
        radar = self._section(self._render(entries), "radar")
        self.assertIn('<p class="radar-also">Außerdem, nicht als Thema gerankt: <a href="protocols/plenarprotokoll-21-82.html#top-1">Fragestunde</a> · 2 Fragen, 3 Antworten (Mi 10.06., TOP 1)</p>', radar)
        self.assertNotIn("Weitere", radar)

    def test_ausserdem_line_remaining_only_and_singular(self) -> None:
        items = [self._item(i, [("SPD", 100)] * (7 - i), [self._pos(f"P{i}", f"Punkt {i}")]) for i in range(1, 7)]
        entries = [self._entry("2026-06-10", "21/82", items)]
        radar = self._section(self._render(entries), "radar")
        self.assertIn('<p class="radar-also">1 weiterer Tagesordnungspunkt: <a href="protocols/plenarprotokoll-21-82.html">21/82</a> (1)</p>', radar)
        self.assertNotIn("Außerdem", radar)

    def test_ausserdem_line_absent_without_formats_or_remaining(self) -> None:
        entries = [self._entry("2026-06-10", "21/82", [self._item(1, [("SPD", 100)] * 2, [self._pos("K1", "KI-Antrag")])])]
        self.assertNotIn("radar-also", self._section(self._render(entries), "radar"))

    # -- Wochenvergleich band ---------------------------------------------

    def test_votes_card_counts_distinct_votes_across_the_week(self) -> None:
        entries = self._week()
        for number, entry in enumerate(entries):
            entry["report"]["protocol"]["id"] = str(number)
        # Friday's two TOPs share vote-2; the store counts a vote once per sitting and the card once per week.
        counts = {"0": SittingVoteCount(frozenset({"vote-2", "vote-3"}), 2, 1), "1": SittingVoteCount(frozenset({"vote-1"}), 1, 1)}
        band = self._section(self._render(entries, vote_counts=counts), "week-compare")
        card = re.search(r'<article class="week-card votes-card" id="abstimmungen">(.*?)</article>', band, re.S).group(1)
        self.assertIn('<span class="eyebrow">Erfasst</span>', card)
        self.assertIn("<h3>Namentliche Abstimmungen</h3>", card)
        self.assertIn('<p class="week-text">3 namentliche Abstimmungen in 3 Tagesordnungspunkten dieser Woche</p>', card)
        self.assertEqual(
            re.findall(r'<li class="vote-row"><a href="([^"]+)">([^<]+)</a></li>', card),
            [
                ("protocols/plenarprotokoll-21-83.html#top-1", "21/83 · 1 Abstimmung"),
                ("protocols/plenarprotokoll-21-84.html#top-1", "21/84 · 2 Abstimmungen"),
            ],
        )
        self.assertNotIn("Vergleichsdaten", card)
        self.assertNotIn("Sitzungsbelege", card)

    def test_votes_card_singulars_and_empty_state(self) -> None:
        voted = self._week()
        voted[1]["report"]["protocol"]["id"] = "thu"
        counts = {"thu": SittingVoteCount(frozenset({"vote-1"}), 1, 1)}
        card = re.search(r'<article class="week-card votes-card".*?</article>', self._render(voted, vote_counts=counts), re.S).group(0)
        self.assertIn("1 namentliche Abstimmung in 1 Tagesordnungspunkt dieser Woche", card)
        entries = [self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100)])])]
        markup = self._render(entries)
        card = re.search(r'<article class="week-card votes-card".*?</article>', markup, re.S).group(0)
        self.assertIn("Keine namentlichen Abstimmungen in dieser Woche erfasst.", card)
        self.assertIn('<a class="feature-link" href="protocols/plenarprotokoll-21-84.html">Sitzungsbelege pr&uuml;fen</a>', card)
        # Not built at all without the votes Baustein; present in both band states with it.
        self.assertNotIn('<article class="week-card votes-card"', self._render(entries, features=default_selection()))
        self.assertIn('id="abstimmungen"', self._section(self._render(entries), "week-compare"))
        self.assertIn('id="abstimmungen"', self._section(self._render(), "week-compare"))

    def test_no_comparison_state_renders_the_current_week_without_deltas(self) -> None:
        entries = [self._entry("2026-06-12", "21/84", [self._item(1, [("SPD", 100), ("AfD", 100)]), self._item(2, [("SPD", 100), ("AfD", 100), ("CDU/CSU", 100)])])]
        band = self._section(self._render(entries), "week-compare")
        self.assertIn('<h2 id="wochenvergleich-h2">Noch keine Vergleichswoche</h2>', band)
        self.assertIn("<h3>Wochenpuls</h3>", band)
        self.assertIn("<h3>Redeanteil der Fraktionen und Gruppen</h3>", band)
        self.assertEqual(re.findall(r"<span>(Reden|Tagesordnungspunkte|Redetext \(Zeichen\))</span>", band), ["Reden", "Tagesordnungspunkte", "Redetext (Zeichen)"])
        metrics = re.search(r'<div class="week-metrics">(.*?)</div>\s*<p class="week-note">', band, re.S).group(1)
        self.assertNotIn('class="week-delta', band)
        self.assertNotIn('class="week-metric-foot"', band)
        self.assertIn("<strong>5</strong>", metrics)
        self.assertIn("<strong>2</strong>", metrics)
        self.assertNotIn("<em>", metrics)
        self.assertNotIn("week-spark", band)
        self.assertNotIn("Debattenprofil", band)
        self.assertIn("Anteil an allen Reden der Woche.", band)
        self.assertIn('<li class="week-row">', band)
        self.assertEqual((band.count("<strong>40,0%</strong>"), band.count("<strong>20,0%</strong>")), (2, 1))

    def test_weekday_comparison_shows_deltas_and_subset_note(self) -> None:
        entries = self._week()
        entries.append(self._entry("2026-05-22", "21/81", [self._item(1, [("SPD", 100)] * 2)]))
        band = self._section(self._render(entries), "week-compare")
        self.assertIn("Für Wochenpuls und Redeanteil verglichen: Do–Fr beider Wochen.", band)
        self.assertIn("Verlauf über alle Wochentage: Reden je Woche, letzte 2 Wochen mit Dossier bis KW 24/2026.", band)
        metrics = re.search(r'<div class="week-metrics">(.*?)</div>\s*<div class="week-spark', band, re.S).group(1)
        self.assertNotIn("n/a", metrics)
        self.assertIn("Anteil an allen Reden der verglichenen Sitzungstage", band)
        self.assertNotIn("Tagesmischung", band)
        shares = re.search(r'<h3>Redeanteil der Fraktionen und Gruppen</h3>(.*?)</article>', band, re.S).group(1)
        self.assertRegex(shares, r'<span class="week-delta (up|down|flat)">')

    def test_equal_sitting_counts_keep_the_delta_chips(self) -> None:
        entries = self._week()
        for datum, document in (("2026-05-20", "21/78"), ("2026-05-22", "21/81")):
            entries.append(self._entry(datum, document, [self._item(1, [("SPD", 100)] * 2)]))
        band = self._section(self._render(entries), "week-compare")
        self.assertNotIn("Werte je Sitzung", band)
        metrics = re.search(r'<div class="week-metrics">(.*?)</div>\s*<div class="week-spark', band, re.S).group(1)
        self.assertNotIn("n/a", metrics)
        self.assertNotIn("je Sitzung</span>", metrics)
        self.assertIn("Anteil an allen Reden der Woche, Ver&auml;nderung in Prozentpunkten gegen&uuml;ber KW 21/2026.", band)

    # -- CSS contract -----------------------------------------------------

    def test_content_hiding_rules_are_screen_scoped(self) -> None:
        # Print must keep every block: display:none is only allowed inside a
        # screen or max-width media block, on pseudo-elements, or on the page
        # actions in print.
        markup = self._render()
        css = re.search(r"<style>(.*?)</style>", markup, re.S).group(1)
        for query, body in re.findall(r"@media([^{]*)\{((?:[^{}]*\{[^{}]*\})*)\s*\}", css, re.S):
            if "screen" in query or "max-width" in query:
                continue
            for selector, rules in re.findall(r"([^{}]+)\{([^{}]*)\}", body):
                if "display:none" in rules.replace(" ", ""):
                    self.assertTrue(
                        "::before" in selector or "::after" in selector or ".page-actions" in selector,
                        msg=f"@media{query.strip()} hides {selector.strip()}",
                    )
        self.assertIn("@media print", css)
        # New rules use tokens only, no hex literals.
        for selector, rules in re.findall(r"([^{}@]+)\{([^{}]*)\}", css):
            if ".radar" in selector or ".who-stack" in selector:
                self.assertNotIn("#", rules, msg=selector.strip())
        self.assertIn(".radar-row a { text-decoration-line:underline; text-decoration-color:transparent;", css)
        self.assertIn(".radar-row a:visited { text-decoration-color:var(--muted); }", css)
        for class_name in (".radar", ".radar-row", ".radar-title", ".radar-titles", ".radar-group-title", ".radar-share", ".who-stack", ".radar-legend", ".radar-trace", ".radar-summary", ".radar-also"):
            self.assertRegex(css, rf"(^|[\s,]){re.escape(class_name)}[\s,][^{{]*{{", msg=class_name)
        self.assertIn('<section class="radar" aria-labelledby="radar-h2">', markup)
        self.assertIn('<section class="week-compare" id="wochenvergleich" aria-labelledby="wochenvergleich-h2">', markup)
        self.assertIn('<div class="radar-bar" aria-hidden="true">', markup)
        self.assertIn('<div aria-hidden="true"><div class="who-stack">', markup)

    def test_format_percent_strings(self) -> None:
        self.assertEqual(pulse_html.format_percent(4.64), "4,6%")
        self.assertEqual(pulse_html.format_percent(28.36), "28,4%")
        self.assertEqual(pulse_html.format_percent(0.0), "0,0%")
        self.assertEqual(pulse_html.format_percent(100.0), "100,0%")


class ContributionsOnAbgeordnetePagesTests(unittest.TestCase):
    """A Person's Beiträge (Kurzintervention, Frage, Antwort ...) are shown beside the
    Reden, never in them."""

    def test_the_panel_lists_kinds_and_stays_out_of_reden(self) -> None:
        mp = {"speech_count": 4, "contribution_counts": {"kurzintervention": 2, "befragung_frage": 40}}  # pregate-literal: EXPORT_FORMAT=40 a number of Fragen, not the export format
        panel = abgeordnete.contributions_section(mp)
        self.assertIn("Weitere Beiträge (keine Reden)", panel)
        self.assertEqual([fact.text() for fact in parse_page(panel).one("dl").all("div")],
                         ["Kurzinterventionen 2", "Fragen in der Befragung der Bundesregierung 40"])  # pregate-literal: EXPORT_FORMAT=40 a number of Fragen, not the export format
        self.assertEqual(abgeordnete.contributions_section({"contribution_counts": {}}), "")

class DossierDatenLinkTests(unittest.TestCase):
    """Dossiers are written before the manifest exists, so their footer
    predicts it from the export's own condition."""

    def _href(self, *, store: bool, data_manifest: str | None = None, env: str | None = None):
        args = SimpleNamespace(data_manifest=data_manifest)
        environ = {"OPEN_PARLAMENT_DATA_MANIFEST": env} if env else {}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, environ, clear=False):
            if not env:
                os.environ.pop("OPEN_PARLAMENT_DATA_MANIFEST", None)
            database_path = Path(tmp) / "open-parlament.sqlite"
            if store:
                database_path.write_bytes(b"")
            return build_site.dossier_database_page_href(args, database_path)

    def test_persisted_store_links_daten(self) -> None:
        self.assertEqual(self._href(store=True), "../database.html")

    def test_missing_store_omits_daten(self) -> None:
        self.assertIsNone(self._href(store=False))

    def test_manifest_override_links_daten_even_without_a_store(self) -> None:
        self.assertEqual(self._href(store=False, data_manifest="m.json"), "../database.html")
        self.assertEqual(self._href(store=False, env="https://example.org/m.json"), "../database.html")

    def test_written_dossier_carries_the_link_only_when_given(self) -> None:
        report = {
            "protocol": {"dokumentnummer": "21/1", "titel": "Protokoll 21/1"},
            "validation_summary": {},
            "agenda_items": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            (output_dir / "data").mkdir()
            (output_dir / "protocols").mkdir()
            footer = lambda entry: re.search(r"<footer>.*?</footer>", entry["page_path"].read_text(encoding="utf-8"), re.S).group(0)
            with_link = _site_store_fixture.write_report_files(report, output_dir, database_page_href="../database.html")
            self.assertIn('<a href="../database.html">Daten</a>', footer(with_link))
            # The site-wide header links Daten on every page regardless; only
            # the footer link follows the build's data state.
            without = _site_store_fixture.write_report_files(report, output_dir)
            self.assertNotIn("database.html", footer(without))



class AgendaItemReuseKeyTests(unittest.TestCase):
    # Value: protects=an online build reusing summaries from a previous (unchecked) cached report survives a malformed index there; fails_when=agenda_item_reuse_keys lets source_index's ValueError escape and the build ends in a traceback; why_new=reuse keys were tested with valid indexes only; seam=none
    def test_a_malformed_previous_index_matches_by_top_id_only(self) -> None:
        for index in ("abc", -1, 2.5, True):
            with self.subTest(index=index):
                self.assertEqual(build_site.agenda_item_reuse_keys({"top_id": "TOP 1", "index": index}), ["top:TOP 1"])
        self.assertEqual(build_site.agenda_item_reuse_keys({"top_id": "TOP 1", "index": " 03 "}), ["top:TOP 1", "index:3"])


def coverage_of(dossiers: dict[str, str], missing: dict[str, str] | None, today: date = date(2026, 12, 22)) -> SittingCoverage:
    """A coverage from {Dokumentnummer: ISO day}: the Dossiers, and the listed
    Sitzungen without one (None: a build without a catalogue)."""
    def rows(sittings: dict[str, str]) -> list[tuple[str, int, date]]:
        return [(number, int(number.split("/")[0]), date.fromisoformat(day)) for number, day in sittings.items()]

    return SittingCoverage.build(rows(dossiers), None if missing is None else rows(dossiers) + rows(missing), today)


def complete_coverage(entries: list[dict[str, Any]]) -> SittingCoverage:
    """The coverage of a build in which every listed Sitzung has its Dossier."""
    rows = []
    for entry in entries:
        protocol = entry["report"]["protocol"]
        day = pulse_html._parse_datum(protocol.get("datum"))
        rows.append((protocol.get("dokumentnummer") or "", 21, day))
    return SittingCoverage.build(rows, rows, date(2026, 12, 22))


class SittingCoveragePagesTests(unittest.TestCase):
    """Each page says when its counts leave out a Sitzung without a Dossier."""

    DOSSIERS = {"18/19": "2014-03-12", "20/1": "2021-10-26", "21/115": "2026-12-10", "21/116": "2026-12-11"}
    COMPLETE = coverage_of(DOSSIERS, {})
    GAP = coverage_of(DOSSIERS, {"18/20": "2014-03-13", "21/117": "2026-12-16"})

    def setUp(self) -> None:
        patcher = mock.patch.object(sys, "stderr", new_callable=io.StringIO)
        patcher.start()
        self.addCleanup(patcher.stop)

    # Value: protects=the Abgeordnete list says which Sitzungen its Reden cover, in figures when the catalogue is known; fails_when=the line is missing on an incomplete build, stands on a complete one, or a call without a coverage passes as complete; why_new=TODOS "Say when a count covers only Sitzungen mit Dossier"; seam=none
    def test_abgeordnete_index_names_the_missing_sitzungen(self) -> None:
        def after_the_count(**kwargs: Any) -> str:
            markup = abgeordnete.index_page([], **kwargs)
            return markup.split('data-component="group-counts"')[1].split("</p>", 1)[1].split("<div data-person-lists>")[0]

        self.assertIn("Ausgewertet sind 4 von 6 Sitzungen seit der 18. Wahlperiode (nur Sitzungen mit Dossier).", after_the_count(coverage=self.GAP))
        self.assertIn("Gezählt sind nur Sitzungen mit Dossier.", after_the_count())
        self.assertNotIn("Dossier", after_the_count(coverage=self.COMPLETE))

    # Value: protects=the start page's week line names the week's missing Sitzungen; fails_when=an incomplete week, or a build without a catalogue, prints the bare count, or a gap in another week reaches the line; why_new=TODOS "Say when a count covers only Sitzungen mit Dossier"; seam=none
    def test_start_page_names_the_weeks_missing_sitzungen(self) -> None:
        week = {"21/115": "2026-12-10", "21/116": "2026-12-11"}  # KW 50
        gap, elsewhere = {"21/114": "2026-12-09"}, {"21/113": "2026-12-03"}
        only = "(nur Sitzungen mit Dossier)"
        for today, missing, expected in (
            (date(2026, 12, 22), gap, f"2 von 3 Sitzungen {only}"),
            (date(2026, 12, 22), None, f"2 Sitzungen {only}"),
            (date(2026, 12, 22), elsewhere, "2 Sitzungen erfasst"),
            (date(2026, 12, 13), gap, f"2 von 3 Sitzungen {only}, Woche läuft"),
            (date(2026, 12, 13), None, f"2 Sitzungen {only}, Woche läuft"),
            (date(2026, 12, 13), {}, "2 Sitzungen bisher erfasst"),
        ):
            with self.subTest(today=today, missing=missing):
                rows = [sitting(number, day) for number, day in week.items()]
                markup = landing(rows, today, coverage=coverage_of(week, missing, today))
                self.assertIn(f'<p class="home-meta">KW 50/2026 · {expected}</p>', markup)

    # Value: protects=a Personenseite names the missing Sitzungen of the Wahlperioden its person belongs to, newest first; fails_when=a Wahlperiode known only from a Rede, a Beitrag, a Stimme, a Mandat or the Überblick is left out, or the gap of a Wahlperiode the page does not show is named; why_new=TODOS "Say when a count covers only Sitzungen mit Dossier"; seam=none
    def test_person_page_names_the_missing_sitzungen_of_its_wahlperioden(self) -> None:
        def notes(mp: dict[str, Any], **kwargs: Any) -> list[str]:
            markup = abgeordnete.person_page({"name": "Ada Example", **mp}, **kwargs)
            between = markup.split('<dl class="figures"')[1].split('<section id="ueberblick"')[0]
            return re.findall(r'<p class="note">(.*?)</p>', between)

        wp18 = "Ausgewertet ist 1 von 2 Sitzungen der 18. Wahlperiode (nur Sitzungen mit Dossier)."
        wp21 = "Ausgewertet sind 2 von 3 Sitzungen der 21. Wahlperiode (nur Sitzungen mit Dossier)."
        rede = [{"document_number": "18/19"}]
        mandate = {"wahlperiode": 21, "valid_from": "2025-03-25", "valid_until": None, "zugehoerigkeiten": []}
        for name, mp, expected in (
            ("Rede", {"speeches": rede}, [wp18]),
            ("Beitrag", {"contribution_links": [{"document_number": "21/115", "id": "c1", "kind": "zwischenfrage"}]}, [wp21]),
            ("Stimme", {"votes": [{"document_number": "21/116", "vote": "yes"}]}, [wp21]),
            ("Überblick", {"wahlperioden": [17, 21]}, [wp21]),
            ("Überblick names an office without a Mandat", {"speeches": [{"document_number": "20/1"}],
             "wahlperioden": [18, 20], "mandate_wahlperioden": [20]}, [wp18]),
            ("Mandat", {"mandates": [mandate], "mandates_stand": "2026-12-01"}, [wp21]),
            ("two", {"speeches": rede, "wahlperioden": [21]}, [f"{wp21} {wp18}"]),
            ("complete Wahlperiode", {"speeches": [{"document_number": "20/1"}]}, []),
            ("no Wahlperiode", {}, ["Ausgewertet sind 4 von 6 Sitzungen seit der 18. Wahlperiode (nur Sitzungen mit Dossier)."]),
        ):
            with self.subTest(name):
                self.assertEqual(notes(mp, coverage=self.GAP), expected)
                self.assertEqual(notes(mp, coverage=self.COMPLETE), [])
                for unknown in ({}, {"coverage": coverage_of(self.DOSSIERS, None)}):
                    self.assertEqual(notes(mp, **unknown), ["Gezählt sind nur Sitzungen mit Dossier."])

    # Value: protects=render_site judges coverage by DIP's whole list in the store and by nothing else; fails_when=protocols (filled from the Dossiers offline) or an old or empty catalogue is taken as complete, or a listed Sitzung before WP 18 or dated today counts as missing; why_new=an offline build without a catalogue would read "N von N"; seam=none
    def test_render_site_takes_the_figures_from_the_stored_catalogue_only(self) -> None:
        protocols = [CurrentPulseOrderTests._protocol(number, str(i), day) for i, (number, day) in enumerate(self.DOSSIERS.items())]
        extra = [CurrentPulseOrderTests._protocol(number, number, day) for number, day in (
            ("17/250", "2013-06-28"), ("18/20", "2014-03-13"), ("21/117", "2026-12-16"), ("21/118", "2026-12-22"))]
        note = "Gezählt sind nur Sitzungen mit Dossier."
        for name, catalog, expected in (
            ("whole list", _site_store_fixture.dip_list(protocols + extra),
             "Ausgewertet sind 4 von 6 Sitzungen seit der 18. Wahlperiode (nur Sitzungen mit Dossier)."),
            ("none", None, note),
            ("empty", _site_store_fixture.dip_list([]), note),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                output_dir = CurrentPulseOrderTests._output_dir(tmp)
                entries = [CurrentPulseOrderTests._entry(output_dir, p) for p in protocols]
                _site_store_fixture.build_site_store(output_dir, _site_store_fixture.persistable(entries), catalog=catalog)
                build_site.render_site(
                    output_dir=output_dir, database_path=output_dir / "data" / "open-parlament.sqlite", protocols=protocols,
                    entries=entries, abg_mps=[], mp_lookup={},
                    today=date(2026, 12, 22),
                )
                index = (output_dir / "abgeordnete" / "index.html").read_text(encoding="utf-8")
                (note,) = re.findall(r'<p class="note">(.*?)</p>', index.split('data-component="group-counts"')[1].split("<div data-person-lists>")[0])
                self.assertIn(expected, note)
                self.assertEqual(len(re.findall("Ausgewertet|Gezählt", note)), 1)

    # Value: protects=the start page, a Personenseite and a Gesetz page print the build's own figures; fails_when=render_site, a feature component or a page writer drops the coverage on the way, so the page falls back to the note without figures; why_new=dropping it in features/bills.py or write_bill_pages failed no test; seam=none
    def test_render_site_hands_its_coverage_to_every_page_that_counts(self) -> None:
        from test_bills import browser_fixture_bills
        dossiers = {"21/115": "2026-12-10", "21/116": "2026-12-11"}
        protocols = [CurrentPulseOrderTests._protocol(number, number, day) for number, day in dossiers.items()]
        gap = CurrentPulseOrderTests._protocol("21/114", "21/114", "2026-12-09")
        bill = {**browser_fixture_bills()[0], "protocol_refs": [{"protocol_number": "21/115"}]}
        person = {"id": "p1", "has_page": True, "name": "Ada Example", "speech_count": 1, "speeches": [{"document_number": "21/115"}]}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(build_site.bill_rows, "collect_bill_pages", return_value=[bill]):
            output_dir = CurrentPulseOrderTests._output_dir(tmp)
            entries = [CurrentPulseOrderTests._entry(output_dir, p) for p in protocols]
            _site_store_fixture.build_site_store(
                output_dir, _site_store_fixture.persistable(entries), catalog=_site_store_fixture.dip_list([*protocols, gap]))
            build_site.render_site(
                output_dir=output_dir, database_path=output_dir / "data" / "open-parlament.sqlite", protocols=protocols,
                entries=entries, abg_mps=[person], mp_lookup={},
                today=date(2026, 12, 22),
            )
            wahlperiode = "Ausgewertet sind 2 von 3 Sitzungen der 21. Wahlperiode (nur Sitzungen mit Dossier)."
            for page, expected in (
                ("index.html", "KW 50/2026 · 2 von 3 Sitzungen (nur Sitzungen mit Dossier)"),
                ("abgeordnete/p1.html", wahlperiode),
                (f"bills/{bill['slug']}.html", wahlperiode),
            ):
                with self.subTest(page):
                    self.assertIn(expected, (output_dir / page).read_text(encoding="utf-8"))


class MethodikCoverageTests(unittest.TestCase):
    RULE = (
        "Nur Sitzungen mit Dossier Ein Dossier ist unsere Auswertung einer Sitzung auf Grundlage "
        "ihres Plenarprotokolls. Zahlen zu Reden, Tagesordnungspunkten und Abstimmungen umfassen nur Sitzungen mit Dossier. "
        "Eine Sitzung ohne Dossier zählt nicht als null, sie fehlt. "
    )

    # Value: protects=the Methodik always states the rule, with each Wahlperiode's figures where the catalogue is known; fails_when=the bullet disappears on a complete build, or a build without a catalogue shows figures; why_new=TODOS "Say when a count covers only Sitzungen mit Dossier"; seam=none
    def test_methodik_states_the_rule_and_the_figures(self) -> None:
        dossiers = [("18/19", 18, date(2014, 3, 12)), ("21/116", 21, date(2026, 12, 11))]
        gap = ("18/20", 18, date(2014, 3, 13))
        today = date(2026, 12, 22)
        for name, kwargs, tail in (
            ("gap", {"coverage": SittingCoverage.build(dossiers, [*dossiers, gap], today, catalog_day="17.12.2026")},
             "Laut DIP-Katalog vom 17.12.2026 gibt es ein Dossier für: 18. Wahlperiode 1 von 2 Sitzungen, 21. Wahlperiode 1 von 1 Sitzung."),
            ("complete", {"coverage": SittingCoverage.build(dossiers, dossiers, today)},
             "Laut DIP-Katalog gibt es ein Dossier für: 18. Wahlperiode 1 von 1 Sitzung, 21. Wahlperiode 1 von 1 Sitzung."),
            ("no catalogue", {"coverage": SittingCoverage.build(dossiers, None, today)},
             "Wie viele Sitzungen fehlen, ist für diesen Build nicht bekannt."),
            ("no coverage", {}, "Wie viele Sitzungen fehlen, ist für diesen Build nicht bekannt."),
        ):
            with self.subTest(name):
                rules = Page(quellen.page(**kwargs)).select('[data-component="subsection"]')
                texts = [rule.text() for rule in rules]
                titles = [rule.select("h3")[0].text() for rule in rules]
                self.assertEqual(texts[titles.index("Nur Sitzungen mit Dossier")], f"{self.RULE}{tail}")
                self.assertLess(titles.index("Nur Sitzungen mit Dossier"), titles.index("Was als Rede zählt"))

    # Value: protects=the catalogue's day is the one in Berlin; fails_when=the UTC day of fetched_at is shown; why_new=fetched_at is stored in UTC, so a fetch after midnight would read as the day before; seam=none
    def test_catalogue_day_is_the_one_in_berlin(self) -> None:
        protocol = CurrentPulseOrderTests._protocol("21/116", "1", "2026-12-11")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sys, "stderr", new_callable=io.StringIO):
            output_dir = CurrentPulseOrderTests._output_dir(tmp)
            entries = [CurrentPulseOrderTests._entry(output_dir, protocol)]
            _site_store_fixture.build_site_store(
                output_dir, _site_store_fixture.persistable(entries),
                catalog=_site_store_fixture.dip_list([protocol], "2026-12-16T23:30:00Z"))
            build_site.render_site(
                output_dir=output_dir, database_path=output_dir / "data" / "open-parlament.sqlite", protocols=[protocol],
                entries=entries, abg_mps=[], mp_lookup={}, today=date(2026, 12, 22),
            )
            sources = (output_dir / "sources.html").read_text(encoding="utf-8")
        self.assertIn("Laut DIP-Katalog vom 17.12.2026 gibt es ein Dossier für: 21. Wahlperiode 1 von 1 Sitzung.", sources)


class PulsCoverageTests(unittest.TestCase):
    """puls.html: the header, the Wochenvergleich and the sparkline name what is missing."""

    ONLY = "(nur Sitzungen mit Dossier)"
    COUNTED = "Gezählt sind nur Sitzungen mit Dossier."
    WEEK = {"21/82": "2026-06-10", "21/84": "2026-06-12"}  # KW 24
    BEFORE = {"21/80": "2026-05-21", "21/81": "2026-05-22"}  # KW 21

    def _page(self, dossiers: dict[str, str], missing: dict[str, str] | None, *, today: date = date(2026, 6, 16), week: tuple[int, int] | None = None) -> str:  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
        item = SittingWeekComparisonTests._item(1, [("SPD", 100)])
        entries = [SittingWeekComparisonTests._entry(day, number, [item]) for number, day in dossiers.items()]
        with mock.patch.object(sys, "stderr", new_callable=io.StringIO):
            return puls_page.page(
                entries, features=default_selection(), today=today, week=week, coverage=coverage_of(dossiers, missing, today)
            )

    @staticmethod
    def _header(markup: str) -> str:
        header = re.search(r'<header class="page-header">(.*?)</header>', markup, re.S).group(1)
        return re.sub(r"</?time[^>]*>", "", header)

    @staticmethod
    def _band(markup: str) -> str:
        return re.search(r'<section class="week-compare".*?</section>', markup, re.S).group(0)

    # Value: protects=the header names the week's missing Sitzungen in every age of the week; fails_when=one branch of week_header_facts prints the bare count on an incomplete build or a note on a complete one; why_new=TODOS "Say when a count covers only Sitzungen mit Dossier"; seam=none
    def test_header_counts_in_every_age_of_the_week(self) -> None:
        gap = {"21/83": "2026-06-11"}
        ages = (
            ("running", date(2026, 6, 14), "Stand 14.06.2026: {}, Woche l&auml;uft"),
            ("last", date(2026, 6, 16), "Stand: {}, letztes Protokoll 21/84"),  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
            ("older", date(2026, 6, 23), "Letzte Woche mit Dossier: vor 2 Wochen · 2 Reden in 2 Tagesordnungspunkten · {}, letztes Protokoll 21/84"),
            ("stale", date(2026, 7, 14), "2 Reden in 2 Tagesordnungspunkten · {}, letztes Protokoll 21/84"),
        )
        for age, today, frame in ages:
            complete = "2 Sitzungen erfasst" if age == "running" else "2 Sitzungen"
            for missing, sittings in ((gap, f"2 von 3 Sitzungen {self.ONLY}"), (None, f"2 Sitzungen {self.ONLY}"), ({}, complete)):
                with self.subTest(age=age, sittings=sittings):
                    header = self._header(self._page(self.WEEK, missing, today=today))
                    self.assertIn(frame.format(sittings), header)
                    self.assertEqual("Nicht aktuell: letzte Woche mit Dossier vor 5 Wochen" in header, age == "stale")

    # Value: protects=a newer Sitzungswoche without any Dossier neither counts into the shown week nor lets the page call the shown week the last one with a Sitzung; fails_when=the age says "mit Sitzung" or the newer week's gap reaches the header; why_new=the store of 2026-12-22 has this state; seam=none
    def test_a_newer_week_without_a_dossier_leaves_the_header_figures_alone(self) -> None:
        header = self._header(self._page(self.WEEK, {"21/85": "2026-06-17"}, today=date(2026, 6, 23)))
        self.assertIn("Letzte Woche mit Dossier: vor 2 Wochen", header)
        self.assertIn(" · 2 Sitzungen, letztes Protokoll 21/84", header)
        self.assertNotIn("mit Sitzung", header)
        self.assertNotIn(" von ", header)

    # Value: protects=a week chosen with --week is never called the last one with a Dossier while a newer one has some; fails_when=the header of an older week reads "letzte Woche mit Dossier" or carries the "Nicht aktuell" flag, or the newest week, chosen or not, loses either; why_new=`--week 2026-24 --today 2026-12-22` called KW 24 the last week although KW 50 had three Dossiers; seam=none
    def test_an_older_chosen_week_is_not_called_the_last_one(self) -> None:
        dossiers = {**self.WEEK, "21/115": "2026-12-10"}  # KW 24 and KW 50
        frame = "{} · 2 Reden in 2 Tagesordnungspunkten · 2 Sitzungen, letztes Protokoll 21/84"
        for today, age in ((date(2026, 12, 22), 28), (date(2026, 6, 23), 2)):
            with self.subTest(today=today):
                header = self._header(self._page(dossiers, {}, today=today, week=(2026, 24)))
                self.assertIn(frame.format(f"Ausgewählte Woche: vor {age} Wochen"), header)
                self.assertNotIn("etzte Woche mit Dossier", header)
                self.assertNotIn("Nicht aktuell", header)
        for week in (None, (2026, 24)):
            with self.subTest(week=week):
                self.assertIn("Letzte Woche mit Dossier: vor 2 Wochen", self._header(self._page(self.WEEK, {}, today=date(2026, 6, 23), week=week)))
                self.assertIn("Nicht aktuell: letzte Woche mit Dossier vor 5 Wochen", self._header(self._page(self.WEEK, {}, today=date(2026, 7, 14), week=week)))

    # Value: protects=the line under the Wochenvergleich heading shows each side's own gap; fails_when=one side's gap is dropped or put on the other, or the note is missing with a gap or present without one; why_new=the two weeks can miss Sitzungen independently; seam=none
    def test_comparison_line_shows_each_sides_own_gap(self) -> None:
        now, before = {"21/83": "2026-06-11"}, {"21/79": "2026-05-20"}
        dossiers = {**self.WEEK, **self.BEFORE}
        for name, missing, expected in (
            ("current", now, f"2 von 3 Sitzungen (21/82, 21/84) gegenüber 2 Sitzungen in KW 21/2026. {self.COUNTED}"),
            ("previous", before, f"2 Sitzungen (21/82, 21/84) gegenüber 2 von 3 Sitzungen in KW 21/2026. {self.COUNTED}"),
            ("both", {**now, **before}, f"2 von 3 Sitzungen (21/82, 21/84) gegenüber 2 von 3 Sitzungen in KW 21/2026. {self.COUNTED}"),
            ("no catalogue", None, f"2 Sitzungen (21/82, 21/84) gegenüber 2 Sitzungen in KW 21/2026. {self.COUNTED}"),
            ("complete", {}, "2 Sitzungen (21/82, 21/84) gegenüber 2 Sitzungen in KW 21/2026."),
        ):
            with self.subTest(name):
                band = self._band(self._page(dossiers, missing))
                self.assertEqual(re.search(r'<p class="week-sub">(.*?)</p>', band).group(1), expected)
                # The heading's line names both weeks, so the sparkline has nothing to add.
                self.assertNotIn("Nicht jede Sitzung hat ein Dossier", band)

    def test_the_note_stands_before_the_weekday_sentence(self) -> None:
        dossiers = {"21/82": "2026-06-10", "21/83": "2026-06-11", "21/80": "2026-05-21"}
        line = re.search(r'<p class="week-sub">(.*?)</p>', self._band(self._page(dossiers, {"21/81": "2026-05-22"}))).group(1)
        self.assertEqual(
            line,
            f"2 Sitzungen (21/82, 21/83) gegenüber 1 von 2 Sitzungen in KW 21/2026. {self.COUNTED} "
            "Für Wochenpuls und Redeanteil verglichen: Do beider Wochen.",
        )

    def test_without_a_comparison_week_the_wochenpuls_carries_the_note(self) -> None:
        start = "Diese Woche; ein Vergleichswert folgt mit der n&auml;chsten Woche mit Sitzung."
        for missing, note in (
            ({"21/83": "2026-06-11"}, f"{start} {self.COUNTED}"), (None, f"{start} {self.COUNTED}"), ({}, start),
            ({"21/79": "2026-05-20"}, start),  # KW 21: a gap outside the shown week is not the card's
        ):
            with self.subTest(missing=missing):
                band = self._band(self._page(self.WEEK, missing))
                self.assertIn(f'<p class="week-note">{note}</p>', band)
                self.assertEqual(band.count(self.COUNTED), note.count(self.COUNTED))

    # Value: protects=the Wochenvergleich says nothing of Sitzungen without a Dossier: no shared Sitzungstag "mit Dossier", and the sparkline's weeks are those mit Dossier in its note, its name and its table; fails_when=a sentence claims all Sitzungstage or calls the plotted weeks "mit Sitzung" while a Sitzung of the range has no Dossier; why_new=both were false in a week with a gap; seam=none
    def test_wochenvergleich_claims_only_sitzungen_mit_dossier(self) -> None:
        # KW 24 has Dossiers for Thursday and Friday, KW 21 for Wednesday only; the Friday of KW 21 has none.
        dossiers = {"21/83": "2026-06-11", "21/84": "2026-06-12", "21/79": "2026-05-20"}
        band = self._band(self._page(dossiers, {"21/81": "2026-05-22"}))
        self.assertIn(f"{self.COUNTED} Kein gemeinsamer Sitzungstag mit Dossier; kein Wochenpuls- oder Redeanteil-Vergleich.</p>", band)
        self.assertIn("Anteil an allen Reden dieser Woche; kein gemeinsamer Sitzungstag mit Dossier f&uuml;r einen Vergleich.", band)
        self.assertIn("Reden je Woche, letzte 2 Wochen mit Dossier bis KW 24/2026.", band)
        self.assertIn('aria-label="Reden je Woche mit Dossier als Säulen;', band)
        self.assertIn("<summary>Verlauf als Tabelle (2 Wochen mit Dossier)</summary>", band)
        self.assertIn('<table aria-label="Reden je Woche mit Dossier">', band)
        self.assertNotIn("Woche mit Sitzung", band)

    # Value: protects=the chart names the plotted range's weeks with a missing Dossier, those it skips for having none included; fails_when=a week without any Dossier stays silent, a week before the first plotted one or after the shown one is named, or the compared weeks are named twice; why_new=the sparkline draws no bar for a week without a Dossier; seam=none
    def test_sparkline_names_the_weeks_with_a_gap(self) -> None:
        dossiers = {**self.WEEK, **self.BEFORE, "21/70": "2026-05-06", "21/60": "2026-04-15"}
        missing = {
            "21/50": "2026-04-08",  # KW 15, before the first plotted week
            "21/71": "2026-05-07",  # KW 19, a second Sitzung of a plotted week
            "21/75": "2026-05-13",  # KW 20, no Dossier at all
            "21/79": "2026-05-20",  # KW 21, the comparison week
            "21/85": "2026-06-17",  # KW 25, after the shown week
        }
        band = self._band(self._page(dossiers, missing, today=date(2026, 6, 23)))
        self.assertIn("letzte 4 Wochen mit Dossier bis KW 24/2026.</p>", band)
        self.assertIn(
            '<p class="week-note">Nicht jede Sitzung hat ein Dossier: '
            "KW 20/2026: 0 von 1 Sitzung; KW 19/2026: 1 von 2 Sitzungen.</p>",
            band,
        )
        for complete in ({}, None):
            self.assertNotIn("Nicht jede Sitzung", self._band(self._page(dossiers, complete)))

    def test_sparkline_names_five_weeks_and_counts_the_rest(self) -> None:
        dossiers = {**self.WEEK, **self.BEFORE, "21/10": "2026-03-04"}
        gaps = ["2026-03-11", "2026-03-18", "2026-03-25", "2026-04-15", "2026-04-22", "2026-04-29", "2026-05-06"]
        for count, tail in ((5, "KW 13/2026: 0 von 1 Sitzung.</p>"), (6, " und 1 weitere.</p>"), (7, " und 2 weitere.</p>")):
            with self.subTest(count):
                missing = {f"21/{11 + i}": day for i, day in enumerate(gaps[7 - count:])}
                note = re.search(r'<p class="week-note">Nicht jede Sitzung.*?</p>', self._band(self._page(dossiers, missing))).group(0)
                self.assertEqual(note.count("0 von 1 Sitzung"), 5)
                self.assertTrue(note.endswith(tail), note)


def write_week_comparison_browser_fixture(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    current = [SittingWeekComparisonTests._entry(
        "2026-06-12", "21/84", [SittingWeekComparisonTests._item(1, [("SPD", 100), ("AfD", 100)])]
    )]
    comparison = current + [
        SittingWeekComparisonTests._entry(
            "2026-05-22", "21/81", [SittingWeekComparisonTests._item(1, [("SPD", 100), ("SPD", 100)])]
        ),
    ]
    with mock.patch.object(sys, "stderr", new_callable=io.StringIO):
        for name, entries in (("current-only", current), ("comparison", comparison)):
            markup = puls_page.page(
                entries, features=default_selection(), today=date(2026, 6, 16)  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
            )
            (output / f"{name}.html").write_text(markup, encoding="utf-8")
        # cut.html: the sparkline table at its widest realistic cells, one kind of cut per week (one cell per week):
        # a plain cut (KW 43), a floor „mindestens 12“ (KW 44), „Anzahl offen“ (KW 45) and two cut sittings (KW 46).
        from test_cut_protocols import CUT, week_entry
        floor = {**CUT, "unplaced_reden": 2,
                 "entries": [dict(CUT["entries"][0], dip_activity_id=f"x{i}") for i in range(12)]}
        cut = [week_entry("2026-10-22", "21/101", protocol_cut=CUT),
               week_entry("2026-10-29", "21/104", protocol_cut=floor),
               week_entry("2026-11-05", "21/105", protocol_cut={**CUT, "unplaced_reden": None, "entries": []},
                          indexed=False),
               week_entry("2026-11-12", "21/107", protocol_cut=CUT),
               week_entry("2026-11-13", "21/108", protocol_cut=CUT)]
        markup = puls_page.page(cut, features=default_selection(), today=date(2026, 11, 16),  # pregate-literal: EXPORT_FORMAT=16 a day of the month, not the constant
                                              week=(2026, 46))
        (output / "cut.html").write_text(markup, encoding="utf-8")


if __name__ == "__main__":
    if "--browser-fixture" in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("--browser-fixture", type=Path, required=True)
        write_week_comparison_browser_fixture(parser.parse_args().browser_fixture)
    else:
        unittest.main()
