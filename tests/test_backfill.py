"""E6 and DX-B1: backfilling keeps everything else, and every build says what
is incomplete and how to fix it.

Acquisition scope (what an update fetches again) and retained scope (what the
store and the site keep) are separate: the store is rebuilt from the whole
catalog plus every cached dossier, refreshing only the acquired sittings.
"""

from __future__ import annotations

import contextlib
import copy
import io
import itertools
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _facts_fixture
import _support
import _site_store_fixture as store_fixture
import protocol_cut
import build_site as build
import data_export
import member_rows
import facts
import persist_store as pulse_store
import reviewed_end_times
import speech_kinds
import update_store
from test_facts import StoreCase, week_specs
from publication_state import AcquisitionState, Gap, GapReason

STAMP = "2026-09-28T10:00:00Z"


def dip_lists(catalog: list[dict]):
    """DIP's whole list, whatever an earlier run cached: no test asks DIP."""
    return mock.patch.object(build, "fetch_catalog", side_effect=lambda *_args: (copy.deepcopy(catalog), STAMP))

#: What every --exclude-document-number run must say about why (gate step 4).
EXCLUSION_FLAGS = ("--exclusion-reason", "source_defect", "--exclusion-detail", "test fixture")


def setUpModule() -> None:
    # The online persisting builds here reach the Sitzungskalender refresh; never
    # reach bundestag.de from a test.
    patcher = mock.patch.object(build.sitzungskalender, "refresh_if_due")
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


def catalog_protocol(number: str, protocol_id: str, day: str, *, xml: bool = True) -> dict:
    protocol = {"id": protocol_id, "dokumentnummer": number, "datum": day, "titel": f"Protokoll {number}"}
    if xml:
        protocol["fundstelle"] = {"xml_url": f"https://example.test/{protocol_id}.xml"}
    return protocol


def report_for(n: int, *, acquisition: dict | None = None, day: str | None = None) -> dict:
    """A cached dossier report for sitting 21/n, from the repo fixture."""
    report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
    report["protocol"].update(
        {"id": f"pp-{n}", "dokumentnummer": f"21/{n}", "datum": day or f"2026-06-{10 + n:02d}"}
    )
    report["protocol"]["xml_header"].update({"sitzung_start": "09:00", "sitzung_end": "14:08"})
    for item in report["agenda_items"]:
        for speech in item["xml_speakers"]:
            speech["rede_id"] = f"{n}-{speech['rede_id']}"
        for vote in item.get("votes") or []:
            vote["id"] = f"{n}{vote['id']}"
            vote["detail_url"] = f"{vote['detail_url']}{n}"
    report["validation_summary"] = {"xml_speech_count": 3, "withheld_unit_count": 0, "withheld_rede_count": 0, "speech_kinds_version": speech_kinds.VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}  # pregate-literal: CUT_RULE_VERSION=3 the 3 is a speech count; the version comes from the constant
    _support.stamp_reviewed(report)
    if acquisition is not None:
        report["acquisition"] = {"votes": acquisition}
        # The evidence a scan records (how it ended); a report cached before
        # it existed has none and is unverified.
        report["validation_summary"]["roll_call_scan_end"] = "date_passed"
    return report


COMPLETE_VOTES = {"acquisition_state": "complete", "acquired_at": STAMP, "failure_reasons": []}


def write_cached(output_dir: Path, report: dict) -> dict:
    return store_fixture.write_report_files(report, output_dir, {}, None)


class RetainedScopeTests(unittest.TestCase):
    """E6: backfilling one sitting keeps every other protocol, speech, vote and page."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output_dir = Path(self.tmp.name) / "site"
        for name in ("protocols", "data"):
            (self.output_dir / name).mkdir(parents=True)
        self.catalog = [
            catalog_protocol("21/3", "pp-3", "2026-06-13"),
            catalog_protocol("21/2", "pp-2", "2026-06-12"),
            catalog_protocol("21/1", "pp-1", "2026-06-11"),
        ]
        self.cached = [write_cached(self.output_dir, report_for(n, acquisition=COMPLETE_VOTES)) for n in (1, 2, 3)]
        self.database = self.output_dir / "data" / "open-parlament.sqlite"
        build.rebuild_database_from_entries(self.database, self.cached)

    def counts(self) -> dict[str, int]:
        conn = sqlite3.connect(self.database)
        try:
            return {
                table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("protocols", "agenda_items", "speeches", "votes", "vote_members")
            }
        finally:
            conn.close()

    def fetch_roster(self, _client, wahlperioden) -> dict[int, list[dict]]:
        self.order.append("roster")
        return {wahlperiode: [] for wahlperiode in wahlperioden}

    def run_main(self, *extra: str, generated: list[dict]):
        self.order: list[str] = []
        self.rebuild_cache: list[object] = []
        real_rebuild = build.rebuild_database_from_entries

        def rebuild(*args, **kwargs):
            self.order.append("rebuild")
            self.rebuild_cache.append(kwargs.get("vorgang_cache"))
            self.rebuild_options = kwargs
            return real_rebuild(*args, **kwargs)

        def refresh_cache(_client, entries, *_args, **_kwargs):
            self.order.append("refresh")
            self.targets = build.politikfelder.fetch_targets([entry["report"] for entry in entries], build.politikfelder.empty_cache())
            return {"missing": 0}

        # Every run asks for the whole list: the one a run before it cached would be merged with a fresh Wahlperiode.
        (self.output_dir / "data" / build.facts.CATALOG_FILENAME).unlink(missing_ok=True)
        argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(self.output_dir), *extra]
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(build, "fetch_protocols", return_value=copy.deepcopy(self.catalog)) as fetch,
            mock.patch.object(build, "build_dossiers_with_progress", return_value=generated) as build_dossiers,
            mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)) as pipeline,
            mock.patch.object(build, "refresh_vorgang_cache", side_effect=refresh_cache) as refresh,  # never reach DIP from a test
            mock.patch.object(build, "fetch_roster", side_effect=self.fetch_roster),
            mock.patch.object(build, "rebuild_database_from_entries", side_effect=rebuild),
            mock.patch.object(build, "render_site", return_value=self.output_dir / "index.html") as render_site,
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            code = build.main()
        self.pipeline = pipeline
        self.refresh = refresh
        return code, fetch, build_dossiers, render_site, stderr.getvalue()

    def test_backfilling_one_sitting_keeps_every_other_protocol_speech_vote_and_page(self) -> None:
        before = self.counts()
        self.assertEqual(before["protocols"], 3)
        self.assertGreaterEqual(before["speeches"], 9)
        self.assertGreaterEqual(before["votes"], 3)
        refreshed = write_cached(self.output_dir, report_for(2, acquisition={**COMPLETE_VOTES, "acquired_at": "2026-09-29T10:00:00Z"}))
        pages_before = {p.name: p.read_bytes() for p in (self.output_dir / "protocols").glob("*.html")}

        code, _fetch, build_dossiers, render_site, stderr = self.run_main("--document-number", "21/2", generated=[refreshed])

        self.assertEqual(code, 0, stderr)
        # Only the named sitting was acquired ...
        self.assertEqual([p["dokumentnummer"] for p in build_dossiers.call_args.args[0]], ["21/2"])
        # ... and nothing else left the store, the site or the cache.
        self.assertEqual(self.counts(), before)
        self.assertEqual(
            sorted(entry["slug"] for entry in render_site.call_args.kwargs["entries"]), ["21-1", "21-2", "21-3"]
        )
        self.assertEqual(sorted(p.name for p in (self.output_dir / "protocols").glob("*.html")), sorted(pages_before))
        for n in (1, 2, 3):
            self.assertTrue((self.output_dir / "data" / f"plenarprotokoll-21-{n}.json").exists())

    # Value: protects=an online update that keeps a sitting's cached report corrects a vote number cached misread ("20/20/123" as 20/20, vote 746) before it asks DIP for numbers and stores the vote; fails_when=only --repersist corrects it, so the update stores the other paper and never fetches the right one; why_new=review of the vote 746 fix found the update skipped it; seam=main with refresh_vorgang_cache faked
    def test_an_update_corrects_a_misread_vote_number_of_a_kept_sitting(self) -> None:
        kept = report_for(3, acquisition=COMPLETE_VOTES)
        [vote] = kept["agenda_items"][0]["votes"]
        vote.update(document_numbers=["20/20"], description="Antrag (Drucksache 20/20/123)")
        kept["agenda_items"][0]["votes"], kept["sitting_votes"] = [], [vote]
        write_cached(self.output_dir, kept)
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))

        code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[refreshed])

        self.assertEqual(code, 0, stderr)
        [asked] = [entry["report"] for entry in self.refresh.call_args.args[1]
                   if entry["report"]["protocol"]["dokumentnummer"] == "21/3"]
        self.assertEqual([v["document_numbers"] for v in asked["agenda_items"][0]["votes"]], [["20/123"]])
        conn = sqlite3.connect(self.database)
        try:
            stored = conn.execute(
                "SELECT d.document_number FROM vote_documents v JOIN documents d ON d.id = v.document_id WHERE v.vote_id = ?", (vote["id"],)).fetchall()
        finally:
            conn.close()
        self.assertEqual(stored, [("20/123",)])

    # Value: protects=an online update matches a kept sitting's DIP records by the current rule and asks DIP for a Vorgang only that finds, so the next replay does not refuse the store; fails_when=a report matched by an older rule counts as current, or is re-read only after DIP was asked; why_new=no test follows the matching from a kept report to the list of Vorgänge to fetch; seam=build_site.main, politikfelder.fetch_targets
    def test_an_update_asks_for_the_vorgang_the_current_matching_finds(self) -> None:
        def p(klasse: str, text: str) -> str:
            return f'<p klasse="{klasse}">{text}</p>'

        xml = ('<dbtplenarprotokoll wahlperiode="21" sitzung-nr="9"><vorspann><inhaltsverzeichnis><ivz-block><ivz-eintrag>'
               '<ivz-eintrag-inhalt>Erika Muster (SPD)</ivz-eintrag-inhalt><xref ref-type="rede" rid="ID210900100" pnr="100" div="A">'
               '<a href="S100" typ="druckseitennummer"><seite>100</seite> <seitenbereich>A</seitenbereich></a></xref>'
               '</ivz-eintrag></ivz-block></inhaltsverzeichnis></vorspann><sitzungsverlauf><tagesordnungspunkt top-id="Zusatzpunkt 2">'
               + p("T_fett", "Haltung zur Lage der Milchbauern")
               + '<rede id="ID210900100"><p klasse="redner"><redner id="11000001"><name><vorname>Erika</vorname><nachname>Muster</nachname>'
               '<fraktion>SPD</fraktion></name></redner>Erika Muster (SPD):</p>' + p("J_1", "Meine Damen und Herren!") + "</rede>"
               "</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>")
        xml_path = build.xml_cache_path(self.output_dir, "21/9")
        xml_path.parent.mkdir(parents=True, exist_ok=True)
        xml_path.write_text(xml, encoding="utf-8")
        [top] = build.dip.parse_protocol_xml(xml)["agenda_items"]
        page = top["page_range"]["start"]["page"]
        kept = report_for(9, acquisition=COMPLETE_VOTES, day="2026-06-10")
        kept["protocol"].pop("xml_sha256", None)
        kept["agenda_items"] = [{"index": top["index"], **build.dip.xml_top_fields(top), "api": build.dip.no_api_fields(), "votes": []}]
        kept["api_records"] = {"aktivitaeten": [], "vorgangspositionen": [{
            "id": "7", "vorgang_id": "70791", "vorgangstyp": "Aktuelle Stunde", "titel": "Haltung zur Lage der Milchbauern",
            "fundstelle": {"anfangsseite": page, "endseite": page, "seite": page}}]}
        kept["validation_summary"].pop("dip_match_version", None)
        self.assertEqual(build.stale_causes(kept), ("matching",))
        self.assertEqual(build.stale_clauses([{"report": kept}]), ["1 hold DIP records matched with their items by an older rule (1) (21/9)"])
        self.catalog.append(catalog_protocol("21/9", "pp-9", "2026-06-10"))
        write_cached(self.output_dir, kept)

        code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))])

        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.order, ["refresh", "rebuild"])
        self.assertIn("70791", self.targets[0])  # read when DIP is asked, not after the run
        reports = [entry["report"] for entry in self.refresh.call_args.args[1]]
        self.assertEqual([build.stale_causes(report) for report in reports], [()] * len(reports))

    def keep_a_sitting_whose_re_read_heading_finds_a_vorgang(self) -> dict:
        """21/9, cached with a cut heading: read again, its item matches the Vorgang 70791."""
        def p(klasse: str, text: str) -> str:
            return f'<p klasse="{klasse}">{text}</p>'

        xml = ('<dbtplenarprotokoll wahlperiode="21" sitzung-nr="9"><vorspann><inhaltsverzeichnis><ivz-block><ivz-eintrag>'
               '<ivz-eintrag-inhalt>Erika Muster (SPD)</ivz-eintrag-inhalt><xref ref-type="rede" rid="ID210900100" pnr="100" div="A">'
               '<a href="S100" typ="druckseitennummer"><seite>100</seite> <seitenbereich>A</seitenbereich></a></xref>'
               '</ivz-eintrag></ivz-block></inhaltsverzeichnis></vorspann><sitzungsverlauf><tagesordnungspunkt top-id="Zusatzpunkt 2">'
               + p("T_fett", "Aktuelle Stunde") + p("O", "auf Verlangen der Fraktion der SPD") + p("T_fett", "Haltung zur Lage der Milchbauern")
               + '<rede id="ID210900100"><p klasse="redner"><redner id="11000001"><name><vorname>Erika</vorname><nachname>Muster</nachname>'
               '<fraktion>SPD</fraktion></name></redner>Erika Muster (SPD):</p>' + p("J_1", "Meine Damen und Herren!") + "</rede>"
               "</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>")
        xml_path = build.xml_cache_path(self.output_dir, "21/9")
        xml_path.parent.mkdir(parents=True, exist_ok=True)
        xml_path.write_text(xml, encoding="utf-8")
        [top] = build.dip.parse_protocol_xml(xml)["agenda_items"]
        page = top["page_range"]["start"]["page"]
        kept = report_for(9, acquisition=COMPLETE_VOTES, day="2026-06-10")
        kept["protocol"].pop("xml_sha256", None)
        kept["agenda_items"] = [{"index": top["index"], **build.dip.xml_top_fields(top), "heading": "Aktuelle Stunde", "heading_paragraphs": [],
                                 "api": build.dip.no_api_fields(), "votes": []}]
        kept["api_records"] = {"aktivitaeten": [], "vorgangspositionen": [{
            "id": "7", "vorgang_id": "70791", "vorgangstyp": "Aktuelle Stunde", "titel": "Aktuelle Stunde Haltung zur Lage der Milchbauern",
            "fundstelle": {"anfangsseite": page, "endseite": page, "seite": page}}]}
        kept["validation_summary"]["heading_paragraphs_version"] = build.dip.HEADING_PARAGRAPHS_VERSION - 1
        self.catalog.append(catalog_protocol("21/9", "pp-9", "2026-06-10"))
        return write_cached(self.output_dir, kept)

    # Value: protects=an online update asks DIP for the Vorgang a re-read heading gives an item of a kept sitting (18/142 Zusatzpunkt 2),
    #   before it writes the store; fails_when=the rule changes without its version, or the re-read comes after the requests: the
    #   next replay then refuses the store for a lost Politikfeld; why_new=20 such Vorgänge on 2026-12-31; seam=main, DIP mocked
    def test_an_update_asks_for_the_vorgang_a_re_read_heading_finds(self) -> None:
        self.keep_a_sitting_whose_re_read_heading_finds_a_vorgang()

        code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))])

        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.order, ["refresh", "rebuild"])
        ids, _numbers = build.politikfelder.fetch_targets(
            [entry["report"] for entry in self.refresh.call_args.args[1]], build.politikfelder.empty_cache())
        self.assertIn("70791", ids)

    # Value: protects=a store of an older schema goes on when today's rules also find a Vorgang it lacks: --fetch-vorgaenge asks DIP for it and writes no store, and the replay then upgrades it; fails_when=the mode refuses the old schema as an online build does, leaves the Vorgang out, or touches the store; why_new=each of the two steps named the other one as its fix (2026-12-31); seam=main three times, DIP answered here
    def test_the_vorgaenge_of_an_old_store_are_fetched_before_its_replay(self) -> None:
        kept = self.keep_a_sitting_whose_re_read_heading_finds_a_vorgang()
        build.rebuild_database_from_entries(self.database, [*self.cached, kept])
        with contextlib.closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute("ALTER TABLE withheld_turns DROP COLUMN would_be")
        (self.output_dir / "data" / build.facts.CATALOG_FILENAME).write_text(
            json.dumps(build.catalog_payload(self.catalog, full_fetched_at=STAMP)), encoding="utf-8")
        before, asked = self.database.read_bytes(), []

        def answer(_client, path, params=None):
            asked.append(path)
            ids = (params or {}).get("f.id") or []
            return {"numFound": len(ids), "documents": [{"id": one, "sachgebiet": ["Landwirtschaft und Ernährung"], "abstract": "Milch."} for one in ids]}

        def run(*mode: str) -> tuple[int, str]:
            with (
                mock.patch.object(sys, "argv", ["build", "--api-key", "k", "--output-dir", str(self.output_dir), *mode]),
                mock.patch.object(build.dip.ApiClient, "get_json", answer), mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0),
                mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
                mock.patch.object(build, "render_site", return_value=self.output_dir / "index.html"),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr, mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                return build.main(), stderr.getvalue()

        code, stderr = run("--offline", "--repersist")
        self.assertEqual(code, 1, stderr)
        self.assertIn("previously known TOPs", stderr)
        code, stderr = run("--fetch-vorgaenge")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.database.read_bytes(), before)
        self.assertIn("/vorgang", asked)
        asked.clear()
        code, stderr = run("--offline", "--repersist")
        self.assertEqual((code, asked), (0, []), stderr)
        self.assertEqual(self.counts()["protocols"], 4)

    # Value: protects=the daily update learns from the exit code that DIP left a Vorgang open, so it does not start the replay that refuses; fails_when=--fetch-vorgaenge ends with exit 0 after a silent DIP, or asks without a key; why_new=the test above covers only a DIP that answers; seam=main, DIP silent at ApiClient.get_json
    def test_fetch_vorgaenge_fails_when_dip_leaves_one_open(self) -> None:
        self.keep_a_sitting_whose_re_read_heading_finds_a_vorgang()
        (self.output_dir / "data" / build.facts.CATALOG_FILENAME).write_text(
            json.dumps(build.catalog_payload(self.catalog, full_fetched_at=STAMP)), encoding="utf-8")
        before = self.database.read_bytes()
        for key, said in (("k", "Fix: run the same command again once DIP answers"), ("", "Provide a DIP API key")):
            with (
                self.subTest(key=key), mock.patch.dict(os.environ), mock.patch.object(build.dip, "load_local_env"),
                mock.patch.object(sys, "argv", ["build", "--api-key", key, "--output-dir", str(self.output_dir), "--fetch-vorgaenge"]),
                mock.patch.object(build.dip.ApiClient, "get_json", side_effect=build.dip.DipError("timed out")) as asked,
                mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr, mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                os.environ.pop("DIP_API_KEY", None)
                self.assertEqual(build.main(), 1, stderr.getvalue())
                self.assertIn(said, stderr.getvalue())
                self.assertEqual(asked.called, bool(key))
        self.assertEqual(self.database.read_bytes(), before)

    # Value: protects=a sitting fetched again without its votes keeps the cached ones, and their misread number is corrected before the store takes them; fails_when=the update corrects only the sittings it keeps, so the rebuild refuses the refreshed report and stores nothing, or the cached vote is not carried over; why_new=the test above covers the kept sitting; seam=reuse_existing_dossier_enrichments, then main with build_dossiers_with_progress faked
    def test_an_update_corrects_a_misread_vote_number_of_a_refreshed_sitting(self) -> None:
        cached, report = (report_for(2, acquisition=COMPLETE_VOTES) for _ in range(2))
        [vote] = cached["agenda_items"][0]["votes"]
        vote.update(document_numbers=["20/20"], description="Antrag (Drucksache 20/20/123)")
        report["agenda_items"][0]["votes"] = []
        build.reuse_existing_dossier_enrichments(report, cached, votes=True, profiles=False)
        code, *_rest, stderr = self.run_main("--document-number", "21/2", "--vote-scan-pages", "0", generated=[write_cached(self.output_dir, report)])
        self.assertEqual(code, 0, stderr)
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            stored = conn.execute(
                "SELECT d.document_number FROM vote_documents v JOIN documents d ON d.id = v.document_id WHERE v.vote_id = ?", (vote["id"],)).fetchall()
        self.assertEqual(stored, [("20/123",)])

    # Value: protects=the online build fills the type of a Drucksache only the XML names from the lists staged in data/dip-bulk; fails_when=main's online call drops dip_bulk_dir, which means "no fill asked for", so nothing warns; why_new=every test of the fill called the rebuild itself; seam=main to SQL
    def test_an_online_build_fills_drucksachen_from_the_staged_lists(self) -> None:
        report = report_for(2, acquisition=COMPLETE_VOTES)
        report["agenda_items"][0]["xml_drucksachen"] = [{"dokumentnummer": "20/7", "url": None}]
        _support.stage_drucksache(self.output_dir, "20/7", "Antrag")
        code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[write_cached(self.output_dir, report)])
        self.assertEqual(code, 0, stderr)
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            self.assertEqual(conn.execute("SELECT document_type FROM documents WHERE document_number = '20/7'").fetchall(), [("Antrag",)])

    # Value: protects=the online build hands --without-stammdaten to its rebuild, as --offline --repersist does,
    #   and leaves it off by default (TODOS E4 deferred item 1, sibling path); fails_when=main's online call drops
    #   the flag, so an online build over a store built with a file can never be rebuilt without it; why_new=item 1;
    #   seam=main with rebuild_database_from_entries wrapped
    def test_the_online_build_passes_without_stammdaten_to_the_rebuild(self) -> None:
        refreshed = write_cached(self.output_dir, report_for(2, acquisition={**COMPLETE_VOTES, "acquired_at": "2026-09-29T10:00:00Z"}))
        for extra, expected in (((), False), (("--without-stammdaten",), True)):
            with self.subTest(extra=extra):
                code, *_rest, stderr = self.run_main("--document-number", "21/2", *extra, generated=[refreshed])
                self.assertEqual(code, 0, stderr)
                self.assertIs(self.rebuild_options["without_stammdaten"], expected)

    # Value: protects=an online build whose staged rebuild is refused (here: another writer holds the store lock) exits 1 with an error line and leaves the store as it was; fails_when=main lets DatabaseRebuildError escape as a traceback (only SprechrolleError and DipError are caught around the rebuild); why_new=only the offline --repersist path and rebuild_database_from_entries itself were tested for rebuild failures; seam=none
    def test_an_online_build_reports_a_refused_rebuild_instead_of_a_traceback(self) -> None:
        import fcntl

        before = self.database.read_bytes()
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        lock = build.registry.writer_lock_path(self.database)
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)  # a second open file description conflicts, in-process too
            try:
                code, _fetch, _build_dossiers, _render_site, stderr = self.run_main(
                    "--document-number", "21/2", generated=[refreshed]
                )
            except build.DatabaseRebuildError as exc:
                self.fail(f"main raised DatabaseRebuildError instead of reporting it: {exc}")
        self.assertEqual(code, 1, stderr)
        self.assertIn("Another writer", stderr)
        self.assertEqual(before, self.database.read_bytes())

    # Value: protects=an online build with --enrich mp-roster ingests the roster into the staged store and computes the facts once, against this build's authoritative sitting catalog; fails_when=main drops roster_ingest or catalog= on the staged rebuild call, or the data pipeline recomputes the facts the rebuild already computed; why_new=the staged rebuild is tested through its function, and the only main()-level test stops at the writer lock; seam=none
    def test_an_online_build_ingests_the_roster_into_the_staged_store_and_forwards_the_catalog(self) -> None:
        (self.output_dir / "data" / facts.CATALOG_FILENAME).write_text(
            json.dumps({"authoritative": True, "protocols": [{"dokumentnummer": "21/84", "datum": "2026-03-04"}]}),
            encoding="utf-8",
        )
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        seen = {}

        def fake_ingest(_client, staged, **_kwargs):
            seen["database"] = staged.execute("PRAGMA database_list").fetchone()[2]
            return {"fetched": 0, "mdb": 0, "enriched": 0}

        with (
            mock.patch.object(build, "ingest_mdb_roster", side_effect=fake_ingest),
            mock.patch.object(facts, "compute_and_store", wraps=facts.compute_and_store) as engine,
        ):
            code, _fetch, _build_dossiers, _render_site, stderr = self.run_main(
                "--document-number", "21/2", "--enrich", "mp-roster", generated=[refreshed]
            )
        self.assertEqual(code, 0, stderr)
        self.assertNotEqual(Path(seen["database"]), self.database)  # the staged copy, not the published store
        self.assertIn("roster: 0 MdBs", stderr)
        self.assertEqual(engine.call_count, 1)
        self.assertTrue(engine.call_args.kwargs["catalog"].authoritative)
        # The data pipeline gets the rebuild's catalog and facts report, so it does not compute the facts again.
        handed = self.pipeline.call_args.kwargs
        self.assertIs(handed["catalog"], engine.call_args.kwargs["catalog"])
        self.assertTrue({"incomplete_periods", "sitting_gaps"} <= handed["facts_report"].keys())

    # Value: protects=--enrich mdb-stammdaten refreshes the cached file for this store before the staged
    #   rebuild reads it, and an online build without it fetches nothing; fails_when=main skips the refresh,
    #   runs it after the rebuild (the new file would reach only the next build), or fetches by default;
    #   why_new=C1 step 4; seam=stammdaten.refresh is a spy
    def test_enrich_mdb_stammdaten_refreshes_the_cache_before_the_rebuild(self) -> None:
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        with mock.patch.object(build.stammdaten, "refresh", side_effect=lambda *a, **k: self.order.append("stammdaten")) as refresh:
            code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[refreshed])
            self.assertEqual(code, 0, stderr)
            refresh.assert_not_called()
            code, *_rest, stderr = self.run_main("--document-number", "21/2", "--enrich", "mdb-stammdaten", generated=[refreshed])
        self.assertEqual(code, 0, stderr)
        refresh.assert_called_once_with(self.database, since_wahlperiode=build.V1_FIRST_WAHLPERIODE)
        self.assertLess(self.order.index("stammdaten"), self.order.index("rebuild"))

    # Value: protects=an online build runs the C1 seat cross-check once, on the database path it just rebuilt
    #   and before the next build steps read it; fails_when=main stops calling log_seat_crosscheck on the online
    #   path (the merge with the --no-persist removal rewired that call site) or calls it before the rebuild, so
    #   the report would describe the previous store; why_new=TODOS C1 deferred item 3 (only the offline
    #   --repersist path is tested); seam=none (log_seat_crosscheck is wrapped by a spy); no_claim=the report content (test_seat_crosscheck)
    def test_an_online_build_runs_the_seat_crosscheck_after_the_rebuild(self) -> None:
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        with mock.patch.object(build, "log_seat_crosscheck", side_effect=lambda *a, **k: self.order.append("crosscheck")) as crosscheck:
            code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[refreshed])
        self.assertEqual(code, 0, stderr)
        crosscheck.assert_called_once_with(self.database)
        self.assertLess(self.order.index("rebuild"), self.order.index("crosscheck"))

    # Value: protects=a roster fetch that fails during an online build exits 1 with the staged-rebuild error, never swaps the store and names the roster; fails_when=the roster failure escapes as a traceback or is swallowed so protocols persist without the roster; why_new=the user confirmed the abort as intended, so the exit code, the message and the untouched store must be pinned at main(); seam=none
    def test_an_online_build_aborts_cleanly_when_the_roster_fetch_fails(self) -> None:
        before = self.database.read_bytes()
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        with mock.patch.object(self, "fetch_roster", side_effect=build.dip.DipError("DIP 503")):
            code, _fetch, _build_dossiers, _render_site, stderr = self.run_main(
                "--document-number", "21/2", "--enrich", "mp-roster", generated=[refreshed]
            )
        self.assertEqual(code, 1, stderr)
        self.assertIn("Abgeordnetenkader could not be fetched: DIP 503", stderr)
        self.assertIn("previous store is untouched", stderr)
        self.assertEqual(before, self.database.read_bytes())

    # Value: protects=the roster, without which the rebuild is refused, is fetched before the states of about 15,000 Vorgänge, which can end DIP's quota, and the staged store is filled from that answer; fails_when=the first fill makes DIP silent, the roster fetch after it fails, and the day's sittings never reach the store; why_new=schema 23 asks for every stored Vorgang; seam=main with both fetches recorded
    def test_the_roster_is_fetched_before_the_vorgaenge(self) -> None:
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        with mock.patch.object(build, "ingest_mdb_roster", return_value={"fetched": 0, "mdb": 0, "enriched": 0}) as ingest:
            code, *_rest, stderr = self.run_main("--document-number", "21/2", "--enrich", "mp-roster", generated=[refreshed])
            self.assertEqual((code, self.order), (0, ["roster", "refresh", "rebuild"]), stderr)
            self.assertEqual(ingest.call_args.kwargs["persons"], {18: [], 19: [], 20: [], 21: []})
            code, *_rest, stderr = self.run_main("--document-number", "21/2", generated=[refreshed])
        self.assertEqual((code, self.order), (0, ["refresh", "rebuild"]), stderr)

    def seed_roster_row(self) -> None:
        conn = pulse_store.connect(self.database)
        try:
            now = pulse_store.utc_now()
            with conn:  # a roster row an earlier build ingested
                pulse_store.upsert_mp(conn, now=now, display_name="Ada Lovelace", party_id=pulse_store.upsert_party(conn, "SPD", now),
                                      identity_key="dip:ada",
                                      occurrence_id="fixture:dip:ada", dip_person_id="ada", is_mdb=True)
        finally:
            conn.close()

    def roster_rows(self) -> int:
        conn = sqlite3.connect(self.database)
        try:
            return conn.execute("SELECT COUNT(*) FROM mps WHERE dip_person_id = 'ada' AND is_mdb = 1").fetchone()[0]
        finally:
            conn.close()

    # Value: protects=an online build without mp-roster (the default selection) keeps the roster rows of the previous store, fetches no roster, and hands the facts engine the build date and the votes it persisted; with --enrich mp-roster the fetched roster replaces the preserved rows; fails_when=main passes a constant preserve_roster, drops today, or the rebuild's built set ignores persisted votes; why_new=A.2 test follow-ups: the roster wiring with mp-roster not selected and built forwarding were never asserted at main(); seam=ingest_mdb_roster and compute_and_store are spies
    def test_an_online_build_without_mp_roster_preserves_the_roster_and_forwards_today_and_built(self) -> None:
        self.seed_roster_row()
        refreshed = write_cached(self.output_dir, report_for(2, acquisition=COMPLETE_VOTES))
        with (
            mock.patch.object(build, "ingest_mdb_roster") as ingest,
            mock.patch.object(facts, "compute_and_store", wraps=facts.compute_and_store) as engine,
        ):
            code, *_rest, stderr = self.run_main("--document-number", "21/2", "--today", "2026-07-01", generated=[refreshed])
        self.assertEqual(code, 0, stderr)
        ingest.assert_not_called()
        self.assertEqual(self.roster_rows(), 1)
        self.assertEqual(engine.call_args.kwargs["today"], date(2026, 7, 1))
        self.assertEqual(engine.call_args.kwargs["built"], {"votes"})
        with mock.patch.object(build, "ingest_mdb_roster", return_value={"fetched": 0, "mdb": 0, "enriched": 0}) as ingest:
            code, *_rest, stderr = self.run_main("--document-number", "21/2", "--enrich", "mp-roster", generated=[refreshed])
        self.assertEqual(code, 0, stderr)
        ingest.assert_called_once()
        self.assertEqual(self.roster_rows(), 0)

    def test_the_catalog_is_fetched_whole_and_the_store_keeps_dossiers_cut_by_detail_limit(self) -> None:
        before = self.counts()
        code, fetch, build_dossiers, _render_site, stderr = self.run_main("--detail-limit", "1", generated=[])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(fetch.call_args.args[1:], (0, [], None))
        self.assertEqual(len(build_dossiers.call_args.args[0]), 1)
        self.assertEqual(self.counts(), before)

    def test_a_failed_acquisition_keeps_the_previous_dossier_of_that_sitting(self) -> None:
        before = self.counts()
        code, _fetch, _build_dossiers, render_site, stderr = self.run_main("--document-number", "21/2", generated=[])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.counts(), before)
        self.assertEqual(len(render_site.call_args.kwargs["entries"]), 3)
        # The online build fills the Vorgang cache once, from every sitting it is about to persist,
        # and hands that same cache to the persist: a refresh after it would store the first build's
        # tags as not_fetched while every other test stays green.
        self.refresh.assert_called_once()
        self.assertEqual(len(self.refresh.call_args.args[1]), 3)
        self.assertEqual(self.order, ["refresh", "rebuild"])
        self.assertIs(self.refresh.call_args.args[2], self.rebuild_cache[0])
        self.assertIsNotNone(self.rebuild_cache[0])

    # Value: protects=an online build that keeps a cached report from before A1 with no cached XML persists nothing and names it;
    #   fails_when=the online path warns and persists the old Reden counts next to correctly classified ones;
    #   why_new=only --offline --repersist refused pre-A1 reports; the online merge kept them with a warning; seam=none
    def test_a_kept_report_from_before_a1_without_xml_stops_the_persist(self) -> None:
        old = report_for(1, acquisition=COMPLETE_VOTES)
        del old["validation_summary"]["speech_kinds_version"]
        write_cached(self.output_dir, old)
        before = (self.database).read_bytes()
        code, _fetch, _build_dossiers, render_site, stderr = self.run_main("--document-number", "21/2", generated=[])
        self.assertEqual(code, 1)
        self.assertIn("ERROR [persist]: 1 cached reports have no cached XML in data/xml/ to re-read them from: "
                      "1 predate the current speech-counting rule", stderr)
        self.assertIn("(21/1)", stderr)
        self.assertIn("Fix: run --fetch-xml, then --offline --repersist", stderr)
        # Value (ship coverage audit): protects=a fix that does not end in a period gets exactly one at the end of
        #   the ERROR [persist] line; fails_when=fix_sentence returns every fix unchanged and the line ends unterminated;
        #   why_new=the typed-fix test below covers only a fix that already ends in one; seam=none;
        #   no_claim=reparse refusal is the real require_parsed_reports one; the repersist line is not run here
        self.assertRegex(stderr, r"ERROR \[persist\]: [^\n]*[^.]\.\n")
        self.assertEqual(self.database.read_bytes(), before)
        render_site.assert_not_called()

    # Value: protects=the persist error ends a typed fix that already ends in a period with that one period, not two;
    #   fails_when=main appends "." after every fix again and prints "..";
    #   why_new=TODOS "Cut Protokoll files, steps 1 to 6" item 1 (b); seam=reparse_cached_xml stubbed
    def test_a_typed_fix_ending_in_a_period_is_printed_with_one(self) -> None:
        refusal = build.CachedReportError("data/xml/plenarprotokoll-21-1.xml of 21/1: a <zitat> inside a <p>", ["21/1"],
                                          fix="Fix: read the shape.")
        with mock.patch.object(build, "reparse_cached_xml", side_effect=refusal):
            code, _fetch, _build_dossiers, _render_site, stderr = self.run_main("--document-number", "21/2", generated=[])
        self.assertEqual(code, 1)
        self.assertIn("Fix: read the shape.\n", stderr)
        self.assertNotIn("..", stderr)

    # Value: protects=an online build that keeps a cached report from before A1 re-reads it from its cached XML and persists the new counts;
    #   fails_when=the online path skips the re-parse, or refuses a kept report it could re-read;
    #   why_new=the refusal test covers a kept report without XML only; seam=none
    def test_a_kept_report_from_before_a1_with_xml_is_re_read_and_persisted(self) -> None:
        old = report_for(1, acquisition=COMPLETE_VOTES)
        del old["validation_summary"]["speech_kinds_version"]
        write_cached(self.output_dir, old)
        old["agenda_items"][0]["top_id"] = "Tagesordnungspunkt 1"
        old["agenda_items"][1].update(top_id="Tagesordnungspunkt 2", heading="Fragestunde")
        write_cached(self.output_dir, old)
        xml = (_support.FIXTURES / "speech-kinds-befragung-fragestunde.xml").read_text(encoding="utf-8")
        (self.output_dir / "data" / "xml").mkdir(exist_ok=True)
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-1.xml").write_text(
            xml.replace('sitzung-nr="6"', 'sitzung-nr="1"'), encoding="utf-8"
        )
        code, _fetch, _build_dossiers, render_site, stderr = self.run_main("--document-number", "21/2", generated=[])
        self.assertEqual(code, 0, stderr)
        self.assertNotIn("predate the current speech-counting rule", stderr)
        kept = next(e["report"] for e in render_site.call_args.kwargs["entries"] if e["slug"] == "21-1")
        self.assertEqual(kept["validation_summary"]["speech_kinds_version"], speech_kinds.VERSION)
        conn = sqlite3.connect(self.database)
        try:
            contributions = conn.execute(
                "SELECT COUNT(*) FROM contributions c JOIN protocols p ON p.id = c.protocol_id WHERE p.document_number = '21/1'"
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertGreater(contributions, 0)


def cut_output(root: Path, xml: bytes = b"<dbtplenarprotokoll/>", **record: str) -> Path:
    """An output directory holding 21/1 as a cut sitting (E16): its report, with ``record`` as the last fetch's
    keys, and ``xml`` as its cached file."""
    from test_cut_protocols import ACTIVITIES, CUT
    output_dir = root / "site"
    for name in ("protocols", "data/xml"):
        (output_dir / name).mkdir(parents=True)
    report = report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11")
    report["validation_summary"]["protocol_cut"] = copy.deepcopy(CUT)
    report["api_records"] = {"aktivitaeten": copy.deepcopy(ACTIVITIES)}
    report["protocol"].update({"xml_sha256": build.dip.xml_source_sha256("<dbtplenarprotokoll/>"), **record})
    write_cached(output_dir, report)
    build.xml_cache_path(output_dir, "21/1").write_bytes(xml)
    return output_dir



class SilentDipTests(unittest.TestCase):
    """DIP goes silent in the middle of an online build with the roster, and the build runs again."""

    def setUp(self) -> None:
        RetainedScopeTests.setUp(self)
        self.catalog[:0] = [catalog_protocol("21/5", "pp-5", "2026-06-15"), catalog_protocol("21/4", "pp-4", "2026-06-14")]
        self.asked: list[str] = []
        self.before_answer = lambda _url: None

    def run_main(self, *, silent: tuple[str, ...] = (), failure=TimeoutError("timed out"), vorgaenge: bool = False) -> int:
        """The update's build; DIP does not answer for the sittings and the person lists ("WP 20") in
        ``silent``: each request ends in ``failure``. ``vorgaenge`` asks for those of the sittings too."""
        def answer(what: str, value):
            self.asked.append(what)
            if what in silent:
                raise build.dip.DipError(f"DIP API request failed for {what}: timed out")
            return value

        def build_report(args, protocol):
            number = protocol["dokumentnummer"]
            self.before_answer(protocol["fundstelle"]["xml_url"])
            args.xml_sink["text"] = "<new/>"
            return answer(number, report_for(int(number.partition("/")[2]), acquisition=COMPLETE_VOTES))

        def read(request, *_args):
            path, _, query = request.full_url.partition("?")
            wahlperiode = urllib.parse.parse_qs(query).get("f.wahlperiode", [None])[0]
            what = f"WP {wahlperiode}" if path.endswith("/person") else path.rpartition("/")[2]
            self.asked.append(what)
            if what in silent:
                raise failure
            return json.dumps({"numFound": 1, "documents": [{
                "id": f"9{wahlperiode}", "vorname": "Ada", "nachname": f"Test{wahlperiode}", "funktion": ["MdB"],
                "fraktion": ["SPD"], "wahlperiode": [int(wahlperiode)], "titel": f"Ada Test{wahlperiode}, MdB, SPD"}]}).encode()

        argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(self.output_dir),
                "--backfill-incomplete", "--enrich", "mp-roster"]
        with (
            mock.patch.object(sys, "argv", argv), dip_lists(self.catalog),
            mock.patch.object(build.dip, "build_report", side_effect=build_report),
            mock.patch.object(build.dip, "_read_logged", side_effect=read), mock.patch.object(build.dip.time, "sleep"),
            mock.patch.object(build, "refresh_vorgang_cache", **({"wraps": build.refresh_vorgang_cache} if vorgaenge else {"return_value": {"missing": 0}})),
            mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
            mock.patch.object(build, "render_site", return_value=self.output_dir / "index.html"),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as self.stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            return build.main()

    def stored(self) -> set[str]:
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            return {number for (number,) in conn.execute("SELECT document_number FROM protocols")}

    # Value: protects=a build that DIP cut off keeps the finished sittings and person lists, and the next one asks only for the rest, sittings first; fails_when=a finished sitting or a list of today is fetched again, or the finished sitting never reaches the store; why_new=three updates ended so on 2026-12-28 and 2026-12-30; seam=build_site.main twice over one site, DIP answered here
    def test_the_next_run_asks_only_for_what_is_missing(self) -> None:
        before = self.stored()
        self.assertNotEqual(self.run_main(silent=("21/4", "WP 20")), 0)
        self.assertEqual(list(dict.fromkeys(self.asked)), ["21/5", "21/4", "WP 18", "WP 19", "WP 20"])
        self.assertEqual(self.stored(), before)  # as a whole or not at all
        self.asked.clear()
        self.assertEqual(self.run_main(), 0, self.stderr.getvalue())
        self.assertEqual(self.asked, ["21/4", "WP 18", "WP 19", "WP 20", "WP 21"])  # of 18 and 19 only the count
        self.assertEqual(self.stored(), before | {"21/4", "21/5"})
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM mps WHERE is_mdb = 1 AND display_name LIKE 'Ada Test%'").fetchone()[0], 4)

    # Value: protects=an update that DIP cut off after the person lists does not swap its sittings in without their Vorgänge; fails_when=
    #   only the roster, which is fetched before them (or comes from today's lists), stops a build that DIP no longer answers;
    #   why_new=PRs 371 and 377 each rested on another order of the two; seam=main, DIP's answers are faked at the socket
    def test_a_build_without_the_vorgaenge_of_its_sittings_leaves_the_store_as_it_was(self) -> None:
        before = self.stored()
        cache = build.dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21)
        for wahlperiode in range(18, 22):
            cache.keep_person_list(wahlperiode, [{"id": f"9{wahlperiode}", "wahlperiode": [wahlperiode]}])
        cache.save()
        refused = urllib.error.HTTPError("https://dip.example", 400, "Bad Request", None, io.BytesIO(b"challenge"))
        for failure in (TimeoutError("timed out"), refused):
            with self.subTest(failure=failure):
                self.asked.clear()
                code = self.run_main(silent=("vorgang", "vorgangsposition"), failure=failure, vorgaenge=True)
                self.assertNotEqual(code, 0)
                self.assertLess(self.asked.index("WP 21"), self.asked.index("vorgang"))
                self.assertIn("previous store is untouched", self.stderr.getvalue())
                self.assertEqual(self.stored(), before)

    # Value: protects=an update that DIP cut off for good still names the sittings it lost, and the update job reads it as a stopped build; fails_when=
    #   the roster or the Vorgänge stop the build before the [summary], or the summary passes for a build that only skipped sittings;
    #   why_new=both exits stood before the only place that prints it; seam=main, DIP's answers are faked at the socket
    def test_a_build_without_the_roster_or_the_vorgaenge_still_prints_its_summary(self) -> None:
        before = self.database.read_bytes()
        for what, silent, stopped_by in (("roster", ("21/4", "WP 18"), "Abgeordnetenkader could not be fetched"),
                                         ("Vorgänge", ("21/4", "vorgang", "vorgangsposition"), "DIP did not answer for")):
            with self.subTest(what):
                code = self.run_main(silent=silent, vorgaenge=what == "Vorgänge")
                stderr = self.stderr.getvalue()
                self.assertEqual(code, 1, stderr)
                self.assertIn("sitting(s) not acquired:\n  source_unavailable: 21/4\n", stderr)
                self.assertLess(stderr.index("sitting(s) not acquired"), stderr.index(stopped_by))
                self.assertIsNone(update_store.skipped_sittings(stderr))
                self.assertEqual(self.database.read_bytes(), before)

    # Value: protects=a slow dserver ends an update with what it has: the slow sitting is stored, the next is not asked for, and the summary says why; fails_when=
    #   the slow file is lost, the run ends in a traceback, or the update job takes it for a build that only skipped sittings;
    #   why_new=nothing in main caught the pacer's stop; seam=main with the real pacer, dserver's answer is faked
    def test_a_slow_dserver_ends_the_run_with_its_summary(self) -> None:
        clock = [0.0]

        def slow(_url):
            clock[0] += 11
            return "<new/>"

        real, pacer = build.dip.XmlPacer, []
        def paced():
            pacer.append(real(clock=lambda: clock[0], sleep=lambda _seconds: None))
            return pacer[0]
        self.before_answer = lambda url: pacer[0].fetch(url)
        with mock.patch.object(build.dip, "XmlPacer", side_effect=paced), mock.patch.object(build.dip, "fetch_text", side_effect=slow) as asked:
            code = self.run_main()
        stderr = self.stderr.getvalue()
        self.assertEqual(code, 1, stderr)
        asked.assert_called_once_with("https://example.test/pp-5.xml")
        self.assertEqual(self.stored(), {"21/1", "21/2", "21/3", "21/5"})
        self.assertIn("[summary] 1 of 2 sitting(s) not acquired:\n  source_unavailable: 21/4\n", stderr)
        self.assertIn("pp-5.xml took 11.0 s", stderr[stderr.index("[summary]"):])
        self.assertIn("re-run the same command once dserver.bundestag.de answers quickly again;", stderr)
        self.assertIsNone(update_store.skipped_sittings(stderr))

    # Value: protects=a file of dserver that times out as the last one leaves a finished run: the update job goes on without that sitting, and the operator learns which servers to wait for;
    #   fails_when=the build reports the pacer's slow answer instead of a refused request, or its advice names DIP alone; why_new=the pacer's own test does not see what main prints; seam=main with the real pacer, dserver's answers are faked
    def test_a_slow_last_file_is_a_skipped_sitting_and_no_stop(self) -> None:
        clock = [0.0]

        def answer(url):
            if url.endswith("pp-4.xml"):
                clock[0] += 11
                raise build.dip.DipError("timed out")
            return "<new/>"

        pacer = build.dip.XmlPacer(clock=lambda: clock[0], sleep=lambda _seconds: None)
        self.before_answer = pacer.fetch
        with mock.patch.object(build.dip, "XmlPacer", return_value=pacer), mock.patch.object(build.dip, "fetch_text", side_effect=answer) as asked:
            code = self.run_main()
        stderr = self.stderr.getvalue()
        self.assertEqual((code, asked.call_args.args), (1, ("https://example.test/pp-4.xml",)), stderr)
        self.assertEqual(update_store.skipped_sittings(stderr), {"21/4": "source_unavailable"}, stderr)
        self.assertIn("re-run the same command once DIP and dserver.bundestag.de answer;", stderr)

    # Value: protects=an update stores its sittings when DIP goes silent while it gives the states of about 15,000 Vorgänge; fails_when=
    #   a state DIP did not give counts as a missing Vorgang, so the first fill of the states blocks every new sitting;
    #   why_new=the other half of the rule above; seam=main, DIP's answers are faked at the socket
    def test_missing_states_alone_do_not_stop_the_update(self) -> None:
        before = self.stored()
        cache = build.politikfelder.empty_cache()
        cache["vorgaenge"]["vorgang-1"] = {"sachgebiet": ["Recht"], "abstract": "Ein Antrag."}
        cache["dokumentnummern"]["20/123"] = ["vorgang-1"]
        build.politikfelder.save_cache(self.output_dir, cache)
        self.assertEqual(self.run_main(silent=("vorgang",), vorgaenge=True), 0, self.stderr.getvalue())
        self.assertIn("vorgang", self.asked)
        self.assertEqual(self.stored(), before | {"21/4", "21/5"})


class RefusedSourceTests(unittest.TestCase):
    """A fetched file the build refuses: of a sitting the site holds, and of a new one."""

    def setUp(self) -> None:
        RetainedScopeTests.setUp(self)
        self.catalog.insert(0, catalog_protocol("21/4", "pp-4", "2026-06-14"))
        self.xml = self.output_dir / "data" / "xml" / "plenarprotokoll-21-1.xml"
        self.xml.parent.mkdir()
        self.xml.write_text("<old/>", encoding="utf-8")
        self.old_report = self.output_dir / "data" / "plenarprotokoll-21-1.json"

    def rows(self, number: str) -> list[tuple]:
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            return conn.execute(
                "SELECT s.id, s.fraktion, s.text FROM speeches s JOIN protocols p ON p.id = s.protocol_id "
                "WHERE p.document_number = ? ORDER BY s.id", (number,)).fetchall()

    def run_main(self, source: dict[str, object]) -> tuple[int, str]:
        """An online build that fetches 21/1 and 21/4; ``source`` says what each file gives."""
        def build_report(args, protocol):
            args.xml_sink["text"] = "<new/>"
            outcome = source[protocol["dokumentnummer"]]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(self.output_dir),
                "--document-number", "21/1", "--document-number", "21/4"]
        with (
            mock.patch.object(sys, "argv", argv),
            dip_lists(self.catalog) as self.fetch,
            mock.patch.object(build.dip, "build_report", side_effect=build_report),
            mock.patch.object(build, "refresh_vorgang_cache", return_value={}),  # never reach DIP from a test
            mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
            mock.patch.object(build, "render_site", return_value=self.output_dir / "index.html"),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            return build.main(), stderr.getvalue()

    @staticmethod
    def end_entry(n: int) -> reviewed_end_times.Entry:
        """A corrected end time of 21/n that fits ``report_for(n)``."""
        return reviewed_end_times.Entry(f"21/{n}", "14:08", "14:06", f"https://dserver.bundestag.de/btp/21/2100{n}.pdf",
                                        "0" * 32, 1, "the PDF prints (Schluss: 14.06 Uhr)")

    @staticmethod
    def with_another_end(n: int) -> dict:
        """The file of 21/n as republished with an end time ``end_entry(n)`` does not name."""
        report = report_for(n, acquisition={**COMPLETE_VOTES, "records": 1})
        report["protocol"]["xml_header"]["sitzung_end"] = "14:05"
        return report

    @staticmethod
    def with_unmapped_role(n: int) -> dict:
        report = report_for(n, acquisition={**COMPLETE_VOTES, "records": 1})
        report["agenda_items"][0]["xml_speakers"][0]["speaker"]["role"] = "Oberaufseher"
        return report

    # Value: protects=one old sitting whose file is refused keeps its report, XML and rows, and the new sitting still reaches the store; fails_when=the refusal ends the run, the old report is dropped or overwritten, or the run exits 0; why_new=a refused old sitting kept every new one out (TODOS "Scheduled data-release workflow"); seam=main over a real store, dip.build_report faked
    def test_a_refused_old_sitting_keeps_its_report_while_the_new_one_is_stored(self) -> None:
        for name, outcome in (
            ("refused file", build.dip.DipError("21/1: protocol source rejected: why", source_rejected=True)),
            ("unmapped role", self.with_unmapped_role(1)),
            ("corrected end time", self.with_another_end(1)),
        ):
            with self.subTest(name), reviewed_end_times.using([self.end_entry(1)]):
                self.setUp()
                before = self.rows("21/1"), json.loads(self.old_report.read_text(encoding="utf-8"))
                code, stderr = self.run_main({"21/1": outcome, "21/4": report_for(4, acquisition=COMPLETE_VOTES)})
                self.assertEqual(code, 1, stderr)
                self.assertTrue(self.rows("21/4"))
                self.assertEqual((self.rows("21/1"), json.loads(self.old_report.read_text(encoding="utf-8"))), before)
                self.assertEqual(self.xml.read_text(encoding="utf-8"), "<old/>")
                self.assertIn("[summary] 1 of 2 sitting(s) not acquired:\n  source_refused: 21/1\n", stderr)
                self.assertNotIn("once DIP answers", stderr)
                self.assertNotIn("store is untouched", stderr)  # it was replaced

    # Value: protects=a new sitting nobody can vouch for stops the run with one line and leaves nothing of it on disk; fails_when=the refusal escapes as a traceback, or its report stays in data/ and blocks the next replay; why_new=an unmapped role was found only at the rebuild, after the report was written; seam=main over a real store, dip.build_report faked
    def test_a_refused_new_sitting_ends_the_run_with_one_error_line(self) -> None:
        for name, outcome, expected in (
            ("unmapped role", self.with_unmapped_role(4), "ERROR [sprechrolle]: 1 speaker role(s) map to no Sprechrolle"),
            ("reviewed list", build.reviewed_units.ReviewedUnitsError("reviewed_units.json entry 3: why"), "ERROR [reviewed-units]: reviewed_units.json entry 3: why"),
            ("corrected end time", self.with_another_end(4), "ERROR [reviewed-end-times]: scripts/reviewed_end_times.json: the entry of 21/4 corrects the end 14:08"),
        ):
            with self.subTest(name), reviewed_end_times.using([self.end_entry(4)]):
                self.setUp()
                before = self.database.read_bytes()
                code, stderr = self.run_main({"21/1": report_for(1, acquisition=COMPLETE_VOTES), "21/4": outcome})
                self.assertEqual(code, 1, stderr)
                self.assertEqual([line for line in stderr.splitlines() if "error" in line.lower()], [stderr.splitlines()[-1]])
                self.assertIn(expected, stderr.splitlines()[-1])
                self.assertEqual(self.database.read_bytes(), before)
                self.assertFalse((self.output_dir / "data" / "plenarprotokoll-21-4.json").exists())
                self.assertFalse((self.output_dir / "data" / "xml" / "plenarprotokoll-21-4.xml").exists())

    # Value: protects=a broken reviewed_end_times.json stops an online build before it asks DIP for anything, with one line that names the file; fails_when=it is found at the first sitting and every cached one counts as source_refused, or only at the rebuild, or as a traceback; why_new=nothing read the list before the rebuild; seam=main over a real store, the list's path patched
    def test_a_malformed_end_time_list_stops_the_run_before_any_fetch(self) -> None:
        broken = Path(self.tmp.name) / "reviewed_end_times.json"
        broken.write_text('{"entries": [{"sitting": "21/1"}]}', encoding="utf-8")
        self.addCleanup(reviewed_end_times.use, [])
        reviewed_end_times.use(None)
        before = self.database.read_bytes(), self.old_report.read_bytes()
        with mock.patch.object(reviewed_end_times, "PATH", broken):
            code, stderr = self.run_main({n: report_for(int(n[3:]), acquisition=COMPLETE_VOTES) for n in ("21/1", "21/4")})
        self.assertEqual(code, 1, stderr)
        self.fetch.assert_not_called()
        self.assertRegex(stderr, r"\AERROR \[reviewed-end-times\]: reviewed_end_times\.json entry 1 must have exactly the keys .*\n\Z")
        self.assertEqual((self.database.read_bytes(), self.old_report.read_bytes()), before)


class BackfillSelectionTests(unittest.TestCase):
    def entries(self, *reports: dict) -> list[dict]:
        return [{"report": report} for report in reports]

    def test_only_missing_or_incompletely_acquired_sittings_are_selected(self) -> None:
        entries = self.entries(
            report_for(1, acquisition=COMPLETE_VOTES),
            report_for(2),  # cached before acquisition metadata existed
            report_for(3, acquisition={"acquisition_state": "partial", "failure_reasons": ["scan_budget_exhausted"]}),
        )
        catalog = [
            catalog_protocol("21/5", "pp-5", "2026-06-15"),
            catalog_protocol("21/4", "pp-4", "2026-06-14", xml=False),
            catalog_protocol("21/3", "pp-3", "2026-06-13"),
            catalog_protocol("21/2", "pp-2", "2026-06-12"),
            catalog_protocol("21/1", "pp-1", "2026-06-11"),
            catalog_protocol("20/9", "pp-old", "2020-01-01"),
        ]
        acquirable, waiting, vote_only, structural, _withheld = build.incomplete_sitting_protocols(entries, catalog)
        self.assertEqual([p["dokumentnummer"] for p in acquirable], ["21/5", "21/3", "21/2"])
        self.assertEqual([p["dokumentnummer"] for p in waiting], ["21/4"])

    # Value: protects=the backfill reaches WP 18/19 although no WP 18 sitting is stored (D3);
    # fails_when=selection still starts at the earliest stored sitting; why_new=no test selects
    # WP 18; seam=incomplete_sitting_protocols; no_claim=live DIP catalog.
    def test_the_v1_floor_selects_wp18_sittings_before_any_is_stored(self) -> None:
        catalog = [
            catalog_protocol("21/1", "pp-1", "2026-06-11"),
            catalog_protocol("20/9", "pp-20-9", "2020-01-01"),
            catalog_protocol("18/2", "pp-18-2", "2013-10-28"),
            catalog_protocol("18/1", "pp-18-1", "2013-10-22"),
            catalog_protocol("17/253", "pp-17", "2013-09-03", xml=False),
        ]
        stored = self.entries(report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11"))
        for entries, expected in ((stored, ["20/9", "18/2", "18/1"]), ([], ["21/1", "20/9", "18/2", "18/1"])):
            with self.subTest(stored=bool(entries)):
                acquirable, waiting, _vote_only, _structural, _withheld = build.incomplete_sitting_protocols(entries, catalog)
                self.assertEqual([p["dokumentnummer"] for p in acquirable], expected)
                self.assertEqual(waiting, [])

    # Value (Former-MPs answer): protects=the roster spans every v1 period by default;
    # fails_when=the default stays WP 21; seam=roster_periods.
    def test_the_roster_spans_every_v1_wahlperiode_unless_given(self) -> None:
        catalog = [catalog_protocol("21/3", "a", "2026-06-13"), catalog_protocol("18/1", "b", "2013-10-22")]
        self.assertEqual(build.roster_periods(SimpleNamespace(roster_wahlperiode=None), catalog), [18, 19, 20, 21])
        self.assertEqual(build.roster_periods(SimpleNamespace(roster_wahlperiode=[21, 20, 21]), catalog), [20, 21])

    def test_the_v1_floor_is_the_first_wp18_sitting_of_the_catalog(self) -> None:
        catalog = [catalog_protocol("18/2", "a", "2013-10-28"), catalog_protocol("18/1", "b", "2013-10-22"),
                   catalog_protocol("17/253", "c", "2013-09-03")]
        self.assertEqual(build.V1_FIRST_WAHLPERIODE, 18)
        self.assertEqual(build.v1_coverage_floor(catalog), "2013-10-22")
        self.assertIsNone(build.v1_coverage_floor([catalog_protocol("21/1", "d", "2026-06-11")]))

    def test_with_votes_off_sittings_held_back_only_by_votes_are_skipped(self) -> None:
        entries = self.entries(
            report_for(1, acquisition=COMPLETE_VOTES),
            report_for(2),  # only its votes are unknown
            {**report_for(3, acquisition=COMPLETE_VOTES), "validation_summary": {}},  # speeches not parsed
        )
        catalog = [catalog_protocol(f"21/{n}", f"pp-{n}", f"2026-06-{10 + n:02d}") for n in (4, 3, 2, 1)]
        acquirable, _waiting, vote_only, _structural, _withheld = build.incomplete_sitting_protocols(entries, catalog, votes=False)
        self.assertEqual([p["dokumentnummer"] for p in acquirable], ["21/4", "21/3"])
        self.assertEqual([p["dokumentnummer"] for p in vote_only], ["21/2"])
        acquirable, _waiting, vote_only, _structural, _withheld = build.incomplete_sitting_protocols(entries, catalog)
        self.assertEqual([p["dokumentnummer"] for p in acquirable], ["21/4", "21/3", "21/2"])
        self.assertEqual(vote_only, [])

    def test_backfill_with_votes_off_says_what_it_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("protocols", "data"):
                (output_dir / name).mkdir(parents=True)
            write_cached(output_dir, report_for(1, acquisition=COMPLETE_VOTES))
            write_cached(output_dir, report_for(2))
            catalog = [catalog_protocol("21/2", "pp-2", "2026-06-12"), catalog_protocol("21/1", "pp-1", "2026-06-11")]
            argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir),
                    "--backfill-incomplete", "--no-votes"]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(build, "fetch_protocols", return_value=catalog),
                mock.patch.object(build, "refresh_vorgang_cache", return_value={}),  # never reach DIP from a test
                mock.patch.object(build, "build_dossiers_with_progress", return_value=[]) as build_dossiers,
                mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
                mock.patch.object(build, "render_site", return_value=output_dir / "index.html"),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build.main()
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(build_dossiers.call_args.args[0], [])
        self.assertIn("skipping 1 sitting(s) held back only by votes", stderr.getvalue())
        self.assertIn("add --enrich votes", stderr.getvalue())

    # Value: protects=a backfill never re-acquires a sitting for its withheld Reden (ADR 0005 "Facts"); fails_when=_structural_gap judges only votes-only gaps, so every sitting with a withheld Rede is selected on every run; why_new=P1 makes these sittings incomplete; seam=incomplete_sitting_protocols
    def test_a_sitting_held_back_only_by_withheld_reden_is_not_reacquired(self) -> None:
        def withheld(report: dict, count: int) -> dict:
            report["validation_summary"].update({"withheld_unit_count": count, "withheld_rede_count": count})
            return report

        entries = self.entries(
            withheld(report_for(1, acquisition=COMPLETE_VOTES), 2),
            withheld(report_for(2, acquisition={"acquisition_state": "partial", "failure_reasons": ["request_failed"]}), 1),
            withheld(report_for(3, acquisition={"acquisition_state": "not_requested", "failure_reasons": []}), 1),
        )
        catalog = [catalog_protocol(f"21/{n}", f"pp-{n}", f"2026-06-{10 + n:02d}") for n in (3, 2, 1)]
        acquirable, waiting, vote_only, structural, withheld = build.incomplete_sitting_protocols(entries, catalog)
        self.assertEqual([p["dokumentnummer"] for p in withheld], ["21/1"])
        # Its votes gap is still acquirable; the withheld Reden stay withheld.
        self.assertEqual([p["dokumentnummer"] for p in acquirable], ["21/3", "21/2"])
        self.assertEqual((waiting, vote_only, structural), ([], [], []))
        # With votes off, a votes gap beside withheld Reden is a votes-only gap.
        acquirable, _waiting, vote_only, structural, withheld = build.incomplete_sitting_protocols(
            entries, catalog, votes=False
        )
        self.assertEqual([p["dokumentnummer"] for p in vote_only], ["21/3", "21/2"])
        self.assertEqual([p["dokumentnummer"] for p in withheld], ["21/1"])
        self.assertEqual((acquirable, structural), ([], []))

    # Value: protects=the backfill run says it leaves withheld-Reden sittings and acquires none of them; fails_when=main calls them roll-call gaps or acquires them; why_new=main's own message is the sibling of the selection; seam=main
    def test_backfill_says_it_leaves_sittings_held_back_only_by_withheld_reden(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("protocols", "data"):
                (output_dir / name).mkdir(parents=True)
            report = report_for(1, acquisition=COMPLETE_VOTES)
            report["validation_summary"].update({"withheld_unit_count": 2, "withheld_rede_count": 2})
            write_cached(output_dir, report)
            catalog = [catalog_protocol("21/1", "pp-1", "2026-06-11")]
            argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir),
                    "--backfill-incomplete"]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(build, "fetch_protocols", return_value=catalog),
                mock.patch.object(build, "refresh_vorgang_cache", return_value={}),  # never reach DIP from a test
                mock.patch.object(build, "build_dossiers_with_progress", return_value=[]) as build_dossiers,
                mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
                mock.patch.object(build, "render_site", return_value=output_dir / "index.html"),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build.main()
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(build_dossiers.call_args.args[0], [])
        self.assertIn("leaving 1 sitting(s) held back only by withheld units (ADR 0005)", stderr.getvalue())
        self.assertNotIn("a rescan at these settings cannot fix", stderr.getvalue())

    def test_nothing_is_selected_when_every_sitting_is_complete(self) -> None:
        entries = self.entries(report_for(1, acquisition=COMPLETE_VOTES), report_for(2, acquisition=COMPLETE_VOTES))
        catalog = [catalog_protocol("21/2", "pp-2", "2026-06-12"), catalog_protocol("21/1", "pp-1", "2026-06-11")]
        self.assertEqual(build.incomplete_sitting_protocols(entries, catalog), ([], [], [], [], []))

    def test_backfill_incomplete_acquires_exactly_those_ignoring_detail_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("protocols", "data"):
                (output_dir / name).mkdir(parents=True)
            write_cached(output_dir, report_for(1, acquisition=COMPLETE_VOTES))
            write_cached(output_dir, report_for(2))
            catalog = [
                catalog_protocol("21/4", "pp-4", "2026-06-14"),
                catalog_protocol("21/3", "pp-3", "2026-06-13", xml=False),
                catalog_protocol("21/2", "pp-2", "2026-06-12"),
                catalog_protocol("21/1", "pp-1", "2026-06-11"),
            ]
            argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir),
                    "--backfill-incomplete", "--detail-limit", "1"]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(build, "fetch_protocols", return_value=catalog),
                mock.patch.object(build, "refresh_vorgang_cache", return_value={}),  # never reach DIP from a test
                mock.patch.object(build, "build_dossiers_with_progress", return_value=[]) as build_dossiers,
                mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
                mock.patch.object(build, "render_site", return_value=output_dir / "index.html"),
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build.main()
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual([p["dokumentnummer"] for p in build_dossiers.call_args.args[0]], ["21/4", "21/2"])
        self.assertIn("[backfill] 2 incomplete or missing sitting(s) to acquire", stderr.getvalue())
        self.assertIn("1 not acquirable yet (DIP has no XML): 21/3", stderr.getvalue())

    def run_backfill_main(self, output_dir: Path, catalog: list[dict], *extra: str):
        argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir), *extra,
                *EXCLUSION_FLAGS * ("--exclude-document-number" in extra)]
        with (
            mock.patch.object(sys, "argv", argv),
            dip_lists(catalog),
            mock.patch.object(build, "refresh_vorgang_cache", return_value={}),  # never reach DIP from a test
            mock.patch.object(build, "build_dossiers_with_progress", return_value=[]) as build_dossiers,
            mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
            mock.patch.object(build, "render_site", return_value=output_dir / "index.html"),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            code = build.main()
        acquired = build_dossiers.call_args and [p["dokumentnummer"] for p in build_dossiers.call_args.args[0]]
        return code, acquired, stderr.getvalue()

    # Value: protects=the backfill wires the cut-file selection through: it acquires a replaced file, leaves one its
    #   last fetch already gave, and counts only what it acquires; fails_when=main drops the deferral or the scope;
    #   why_new=TODOS cut review items 5 and 7; the selection tests call the functions alone; seam=main (argv)
    def test_a_backfill_fetches_a_cut_file_again_only_when_it_could_have_changed(self) -> None:
        listed = "a" * 32  # pregate-literal: EXPORT_FORMAT=32 the length of an MD5 hex digest, not the export format
        catalog = [{**catalog_protocol("21/1", "pp-1", "2026-06-11"), "xml_hash": listed},
                   catalog_protocol("20/9", "pp-20-9", "2021-12-15"),
                   catalog_protocol("18/1", "pp-18-1", "2013-10-22")]  # the v1 floor, so 20/9 is judged
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = cut_output(Path(tmp))
            code, acquired, stderr = self.run_backfill_main(
                output_dir, catalog, "--backfill-incomplete", "--protocol-wahlperiode", "20")
            self.assertEqual((code, acquired), (0, ["20/9"]), stderr)
            self.assertNotIn("cut sitting(s) again", stderr)
            code, acquired, stderr = self.run_backfill_main(output_dir, catalog, "--backfill-incomplete")
            self.assertEqual(acquired, ["21/1", "20/9", "18/1"], stderr)
            self.assertIn("acquiring 1 cut sitting(s) again", stderr)
        with tempfile.TemporaryDirectory() as tmp:
            fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            output_dir = cut_output(Path(tmp), xml_listed_hash=listed, xml_fetched_at=fetched)
            code, acquired, stderr = self.run_backfill_main(output_dir, catalog, "--backfill-incomplete")
            self.assertEqual((code, acquired), (0, ["20/9", "18/1"]), stderr)
            self.assertIn("not fetching 1 cut sitting(s) again yet", stderr)

    # Value: protects=a damaged cached XML of a cut sitting stops the backfill with the file and a fix that repairs
    #   it; fails_when=it is hashed with replacement characters and the sitting fetched on every run, or the run
    #   ends in a traceback; why_new=TODOS cut review item 10; seam=main (argv)
    def test_a_cut_file_that_is_not_utf_8_stops_the_backfill_and_is_named(self) -> None:
        catalog = [{**catalog_protocol("21/1", "pp-1", "2026-06-11"), "xml_hash": "a" * 32}]  # pregate-literal: EXPORT_FORMAT=32 the length of an MD5 hex digest, not the export format
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = cut_output(Path(tmp), xml=b"<dbtplenarprotokoll>\xff</dbtplenarprotokoll>")
            code, acquired, stderr = self.run_backfill_main(output_dir, catalog, "--backfill-incomplete")
            path = build.xml_cache_path(output_dir, "21/1")
        self.assertEqual((code, acquired), (1, None), stderr)
        self.assertIn(f"ERROR [cached input]: {path}, the cached XML of 21/1, is not valid UTF-8", stderr)
        self.assertIn(f"Fix: delete {path}, run --fetch-xml, then run the backfill again", stderr)

    # Value: protects=excluding a cut sitting still lets the backfill run past its damaged file; fails_when=the cut
    #   check reads an excluded sitting's cache and stops every backfill; why_new=Codex review of the reader edges;
    #   seam=main (argv)
    def test_an_excluded_cut_sitting_with_a_damaged_file_does_not_stop_the_backfill(self) -> None:
        catalog = [{**catalog_protocol("21/1", "pp-1", "2026-06-11"), "xml_hash": "a" * 32},  # pregate-literal: EXPORT_FORMAT=32 the length of an MD5 hex digest, not the export format
                   catalog_protocol("18/1", "pp-18-1", "2013-10-22")]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = cut_output(Path(tmp), xml=b"<dbtplenarprotokoll>\xff</dbtplenarprotokoll>")
            code, acquired, stderr = self.run_backfill_main(
                output_dir, catalog, "--backfill-incomplete", "--exclude-document-number", "21/1")
        self.assertEqual((code, acquired), (0, ["18/1"]), stderr)

    # Value: protects=a deferred sitting the run fetches after all, as --dossier-document-number names it, is not
    #   reported as left alone; fails_when=the run says "not fetching" of a sitting it fetches;
    #   why_new=Codex review of the reader edges; seam=main (argv)
    def test_a_deferred_sitting_named_as_a_dossier_is_not_called_deferred(self) -> None:
        listed = "a" * 32  # pregate-literal: EXPORT_FORMAT=32 the length of an MD5 hex digest, not the export format
        catalog = [{**catalog_protocol("21/1", "pp-1", "2026-06-11"), "xml_hash": listed}]
        with tempfile.TemporaryDirectory() as tmp:
            fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            output_dir = cut_output(Path(tmp), xml_listed_hash=listed, xml_fetched_at=fetched)
            code, acquired, stderr = self.run_backfill_main(
                output_dir, catalog, "--backfill-incomplete", "--dossier-document-number", "21/1")
        self.assertEqual((code, acquired), (0, ["21/1"]), stderr)
        self.assertNotIn("not fetching", stderr)

    # Value (D4): protects=a WP-by-WP backfill acquires exactly that WP, and --limit without
    # the flag takes the newest N overall; fails_when=the scope flag is ignored by the backfill
    # or its default narrows --limit to WP 21 again; seam=main (argv), fixture catalog.
    def test_protocol_wahlperiode_scopes_the_backfill_and_defaults_to_all(self) -> None:
        catalog = [
            catalog_protocol("21/2", "pp-2", "2026-06-12"),
            catalog_protocol("21/1", "pp-1", "2026-06-11"),
            catalog_protocol("20/9", "pp-20-9", "2021-12-15"),
            catalog_protocol("19/1", "pp-19-1", "2017-10-24"),
            catalog_protocol("18/2", "pp-18-2", "2013-10-28"),
            catalog_protocol("18/1", "pp-18-1", "2013-10-22"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("protocols", "data"):
                (output_dir / name).mkdir(parents=True)
            write_cached(output_dir, report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11"))
            code, acquired, stderr = self.run_backfill_main(
                output_dir, catalog, "--backfill-incomplete", "--protocol-wahlperiode", "18")
            self.assertEqual(code, 0, stderr)
            self.assertEqual(acquired, ["18/2", "18/1"])
            self.assertIn("judged from 2013-10-22", stderr)
            self.assertIn("WP 18: 2", stderr)
            code, acquired, stderr = self.run_backfill_main(output_dir, catalog, "--backfill-incomplete")
            self.assertEqual(acquired, ["21/2", "20/9", "19/1", "18/2", "18/1"])
            self.assertIn("WP 18: 2, WP 19: 1, WP 20: 1, WP 21: 1", stderr)
            code, acquired, stderr = self.run_backfill_main(output_dir, catalog, "--limit", "3")
            self.assertEqual(code, 0, stderr)
            self.assertEqual(acquired, ["21/2", "21/1", "20/9"])

    # Value (plan 2.3, TODOS "Harden the vote acquisition" item 5): protects=an unattended
    # backfill that lost sittings to a DIP outage fails loudly and says which; fails_when=a
    # skipped sitting still exits 0 or goes unnamed; seam=main (argv), DIP calls stubbed.
    def test_a_skipped_sitting_is_summarised_and_exits_nonzero(self) -> None:
        catalog = [catalog_protocol("21/3", "pp-3", "2026-06-13"), catalog_protocol("21/2", "pp-2", "2026-06-12"),
                   catalog_protocol("21/1", "pp-1", "2026-06-11")]

        def fake_write(protocol, **_kwargs):
            if protocol["dokumentnummer"] == "21/2":
                raise build.dip.DipError("DIP answered 403 (bot challenge)")
            return {"report": report_for(int(protocol["dokumentnummer"].split("/")[1]), acquisition=COMPLETE_VOTES)}

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("protocols", "data"):
                (output_dir / name).mkdir(parents=True)
            write_cached(output_dir, report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11"))
            argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir),
                    "--backfill-incomplete"]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(build, "fetch_protocols", return_value=catalog),
                mock.patch.object(build, "refresh_vorgang_cache", return_value={}),  # never reach DIP from a test
                mock.patch.object(build, "fetch_report", side_effect=fake_write),
                mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
                mock.patch.object(build, "render_site", return_value=output_dir / "index.html") as render,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(sys, "stdout", new_callable=io.StringIO),
            ):
                code = build.main()
        self.assertEqual(code, 1, stderr.getvalue())
        render.assert_called_once()  # the site is still written from what was acquired
        self.assertIn("[summary] 1 of 2 sitting(s) not acquired", stderr.getvalue())
        self.assertIn("source_unavailable: 21/2", stderr.getvalue())

    # Value (D2, owner decision 2026-10-22): protects=a listed sitting stays out of the store
    # whatever the parser says, and an unreviewed refusal still stops the run (D4);
    # fails_when=a listed sitting is fetched, persisted from its cached report, or ends the
    # run on an unmapped role, an unlisted refusal is passed, or the record loses the entry;
    # seam=main (argv), DIP calls stubbed.
    def test_a_listed_sitting_is_skipped_before_acquisition(self) -> None:
        catalog = [catalog_protocol("21/3", "pp-3", "2026-06-13"), catalog_protocol("21/2", "pp-2", "2026-06-12"),
                   catalog_protocol("21/1", "pp-1", "2026-06-11")]
        rejected = {"21/2"}
        written: list[str] = []

        def fake_write(protocol, **_kwargs):
            number = protocol["dokumentnummer"]
            written.append(number)
            if number in rejected:
                raise build.dip.DipError("21/2: protocol source rejected: 21/2 T4 marker 3", source_rejected=True)
            if number == "21/3":
                raise build.derive.SprechrolleError('no Sprechrolle rule maps the role "Vizepräsidentin"')
            return {"report": report_for(int(number.split("/")[1]), acquisition=COMPLETE_VOTES)}

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            for name in ("protocols", "data"):
                (output_dir / name).mkdir(parents=True)
            write_cached(output_dir, report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11"))
            record = output_dir / "data" / "coverage-exclusions.json"

            def run(*extra):
                written.clear()
                argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir),
                        "--backfill-incomplete", "--sleep", "0", *extra,
                        *EXCLUSION_FLAGS * ("--exclude-document-number" in extra)]
                with (
                    mock.patch.object(sys, "argv", argv),
                    dip_lists(catalog),
                    mock.patch.object(build, "fetch_report", side_effect=fake_write),
                    mock.patch.object(build, "refresh_vorgang_cache"),
                    mock.patch.object(build, "rebuild_database_from_entries") as rebuild,
                    mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None)),
                    mock.patch.object(build, "render_site", return_value=output_dir / "index.html"),
                    mock.patch.object(member_rows, "collect_abgeordnete", return_value=([], {})),
                    mock.patch.object(build, "StoredDossiers", return_value=defaultdict(lambda: build.dossier_page.Stored({"protocol": {"dokumentnummer": "21/1"}}))),
                    mock.patch.object(build.facts, "open_readonly"),
                    mock.patch.object(build.pulse_store, "require_current_schema"),
                    mock.patch.object(build.pulse_store, "require_build_store"),
                    mock.patch.object(build, "store_coverage_gap", return_value=None),  # the store is mocked out
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                    mock.patch.object(sys, "stdout", new_callable=io.StringIO),
                ):
                    try:
                        code = build.main()
                    except build.derive.SprechrolleError as exc:
                        code = repr(exc)
                persisted = sorted(
                    entry["report"]["protocol"]["dokumentnummer"] for entry in rebuild.call_args.args[1]
                ) if rebuild.called else None
                excluded_for_rebuild[:] = sorted(entry["document_number"] for entry in rebuild.call_args.kwargs["exclusions"]) if rebuild.called else []
                return code, persisted, stderr.getvalue()

            # The rebuild is told which sittings are listed, so a listed sitting that is
            # already stored leaves the store instead of reading as missing evidence.
            excluded_for_rebuild: list[str] = []

            # An unlisted refusal still stops the run before the store is rebuilt (D4).
            code, persisted, stderr = run("--exclude-document-number", "21/3")
            self.assertEqual(code, 1, stderr)
            self.assertIsNone(persisted)
            self.assertIn("21/2 T4 marker 3", stderr)
            self.assertNotIn("21/3", written)

            # Listed: 21/3 (unmapped role) and 21/1 (parses, cached) are neither fetched nor
            # persisted; 21/2's refusal is never reached.
            code, persisted, stderr = run("--exclude-document-number", "21/3", "--exclude-document-number", "21/2",
                                          "--exclude-document-number", "21/1")
            self.assertEqual(code, 0, stderr)
            self.assertEqual(written, [])
            self.assertEqual(persisted, [])
            self.assertEqual(excluded_for_rebuild, ["21/1", "21/2", "21/3"])
            entries = json.loads(record.read_text(encoding="utf-8"))["exclusions"]
            self.assertEqual([(e["document_number"], e["date"], e["reason"]) for e in entries],
                             [("21/1", "2026-06-11", "source_defect"), ("21/2", "2026-06-12", "source_defect"),
                              ("21/3", "2026-06-13", "source_defect")])
            self.assertIn("excluded: 21/3, 21/2, 21/1", stderr)

            # The record is the durable list (owner decision 2026-10-23, option A): a run that
            # forgets the flag still skips every recorded sitting, refusal or not.
            rejected.clear()
            code, persisted, stderr = run()
            self.assertEqual(code, 0, stderr)
            self.assertEqual(written, [])
            self.assertEqual(persisted, [])
            self.assertIn("excluded: 21/3, 21/2, 21/1", stderr)
            self.assertIn("[backfill] 0 incomplete or missing sitting(s) to acquire", stderr)

            # Only --include-document-number takes a sitting off the list: it is acquired and
            # leaves the record.
            code, persisted, stderr = run("--include-document-number", "21/2", "--include-document-number", "21/1")
            self.assertEqual(code, 0, stderr)
            self.assertEqual(written, ["21/2"])
            self.assertEqual(persisted, ["21/1", "21/2"])
            self.assertEqual(excluded_for_rebuild, ["21/3"])
            self.assertEqual([e["document_number"] for e in json.loads(record.read_text(encoding="utf-8"))["exclusions"]],
                             ["21/3"], stderr)

    def run_exclusion_main(self, output_dir: Path, catalog: list[dict], *extra: str, rebuild_effect=None, pipeline_effect=None, rendered=None, during_rebuild=None, during_fetch=None):
        """main() with the store rebuild mocked; returns the exit code, stderr and what the
        rebuild saw of the record at the moment it ran (None when the record did not exist).
        ``rendered``, when given, collects what the record held each time render_site ran.
        ``during_rebuild`` and ``during_fetch``, when given, are the text someone saves as the record meanwhile."""
        record = output_dir / "data" / "coverage-exclusions.json"
        seen: list[object] = []

        def render(**_kwargs):
            if rendered is not None:
                rendered.append(json.loads(record.read_text(encoding="utf-8")) if record.exists() else None)
            return output_dir / "index.html"

        def rebuild(*_args, **_kwargs):
            if during_fetch is None:
                seen.append(json.loads(record.read_text(encoding="utf-8")) if record.exists() else None)
            if rebuild_effect is not None:
                raise rebuild_effect
            if during_rebuild is not None:
                record.write_text(during_rebuild, encoding="utf-8")
            return SimpleNamespace(facts_report=None)

        def fetch(*_args, **_kwargs):
            if during_fetch is not None:
                record.write_text(during_fetch, encoding="utf-8")

        argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(output_dir),
                "--backfill-incomplete", "--sleep", "0", *extra,
                *EXCLUSION_FLAGS * ("--exclude-document-number" in extra)]
        with (
            mock.patch.object(sys, "argv", argv),
            dip_lists(catalog),
            mock.patch.object(build, "fetch_report", side_effect=lambda protocol, **_kw: {
                "report": report_for(int(protocol["dokumentnummer"].split("/")[1]), acquisition=COMPLETE_VOTES)}),
            mock.patch.object(build, "refresh_vorgang_cache", side_effect=fetch),
            mock.patch.object(build, "rebuild_database_from_entries", side_effect=rebuild) as rebuild_mock,
            mock.patch.object(build, "run_data_pipeline", return_value=(None, None, set(), None), side_effect=pipeline_effect),
            mock.patch.object(build, "render_site", side_effect=render),
            mock.patch.object(member_rows, "collect_abgeordnete", return_value=([], {})),
            mock.patch.object(build, "StoredDossiers", return_value=defaultdict(lambda: build.dossier_page.Stored({"protocol": {"dokumentnummer": "21/1"}}))),  # the store is mocked out
            mock.patch.object(build.facts, "open_readonly"),
            mock.patch.object(build.pulse_store, "require_current_schema"),
            mock.patch.object(build.pulse_store, "require_build_store"),
            mock.patch.object(build, "store_coverage_gap", return_value=None),  # the store is mocked out
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            code = build.main()
        return code, stderr.getvalue(), seen, rebuild_mock.called

    def exclusion_site(self, tmp: str) -> tuple[Path, list[dict]]:
        output_dir = Path(tmp) / "site"
        for name in ("protocols", "data"):
            (output_dir / name).mkdir(parents=True)
        write_cached(output_dir, report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11"))
        catalog = [catalog_protocol("21/2", "pp-2", "2026-06-12"), catalog_protocol("21/1", "pp-1", "2026-06-11")]
        return output_dir, catalog

    # Value (TODOS "A3 /gstack-ship review", exclusion record (f)): protects=the record lists
    # only what the store holds: it is written after the staged rebuild, so a run whose rebuild
    # fails leaves it as it was (and a plain --offline render never meets an excluded sitting
    # the store still holds); fails_when=write_coverage_exclusions runs before the rebuild
    # again, in the --exclude or the --include direction; seam=main (argv), rebuild mocked.
    # Extended by /gstack-ship test coverage audit.
    # Value: protects=overview.html of the run that excludes or takes back a sitting lists the record as that run leaves it;
    # fails_when=render_site moves above write_coverage_exclusions, so the list lags one build; why_new=render_site is
    # mocked here and its own test cannot see main's order; seam=none; no_claim=the rendered list (render_site mocked)
    def test_the_exclusion_record_is_written_after_the_store_rebuild(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir, catalog = self.exclusion_site(tmp)
            record = output_dir / "data" / "coverage-exclusions.json"
            rendered: list[object] = []
            code, stderr, seen, _ = self.run_exclusion_main(output_dir, catalog, "--exclude-document-number", "21/2", rendered=rendered)
            self.assertEqual(code, 0, stderr)
            self.assertEqual(seen, [None])  # not yet there when the rebuild ran
            self.assertEqual([[e["document_number"] for e in (held or {}).get("exclusions", [])] for held in rendered], [["21/2"]])  # there when the site rendered
            self.assertEqual([e["document_number"] for e in json.loads(record.read_text(encoding="utf-8"))["exclusions"]], ["21/2"])
            record.unlink()
            for effect in (build.DatabaseRebuildError("roster outage"), build.derive.SprechrolleError("unmapped role")):
                with self.subTest(effect=type(effect).__name__):
                    code, stderr, seen, called = self.run_exclusion_main(
                        output_dir, catalog, "--exclude-document-number", "21/2", rebuild_effect=effect)
                    self.assertEqual(code, 1, stderr)
                    self.assertTrue(called)
                    self.assertFalse(record.exists(), "a failed rebuild must not record the exclusion")
            # The symmetric direction: an inclusion leaves the record only when the store holds the sitting.
            before = {"exclusions": [{"document_number": "21/2", "date": "2026-06-12", "reason": "source_defect", "reason_detail": "test fixture",
                                      "recorded_at": STAMP}]}
            record.write_text(json.dumps(before), encoding="utf-8")
            code, stderr, seen, _ = self.run_exclusion_main(
                output_dir, catalog, "--include-document-number", "21/2", rebuild_effect=build.DatabaseRebuildError("x"))
            self.assertEqual(code, 1, stderr)
            self.assertEqual(json.loads(record.read_text(encoding="utf-8")), before)
            rendered.clear()
            code, stderr, seen, _ = self.run_exclusion_main(output_dir, catalog, "--include-document-number", "21/2", rendered=rendered)
            self.assertEqual(code, 0, stderr)
            self.assertEqual(seen, [before])  # still listed while the rebuild ran
            self.assertEqual(rendered, [{"exclusions": []}])  # gone when the site rendered
            self.assertEqual(json.loads(record.read_text(encoding="utf-8")), {"exclusions": []})

    # Value: protects=DIP's cached list changes with the store and only then: a later offline run judges by the list the store
    #   was built with; fails_when=the file waits for render_site, so a failed export leaves it older than the store and a
    #   repersist puts the old list back; why_new=Codex review of 7b809e51; seam=main (argv), rebuild mocked
    def test_the_cached_list_is_written_with_the_store(self) -> None:
        for step, effects, listed in (("export", {"pipeline_effect": build.PIPELINE_ERRORS[0]("disk full")}, ["21/2", "21/1"]),
                                      ("rebuild", {"rebuild_effect": build.DatabaseRebuildError("roster outage")}, None)):
            with self.subTest(step), tempfile.TemporaryDirectory() as tmp:
                output_dir, catalog = self.exclusion_site(tmp)
                code, stderr, _, _ = self.run_exclusion_main(output_dir, catalog, **effects)
                self.assertEqual(code, 1, stderr)
                path = output_dir / "data" / build.facts.CATALOG_FILENAME
                held = [p["dokumentnummer"] for p in json.loads(path.read_text(encoding="utf-8"))["protocols"]] if path.exists() else None
                self.assertEqual(held, listed)

    # Value: protects=an edit of the exclusion record saved while a run fetches or rebuilds is kept, beside what the run itself
    # changed, and the run says that the store lacks it; fails_when=the run writes over the edit the record it planned, takes
    # the edit for a sitting the store now holds, or stops because it finds an entry gone; seam=main (argv), rebuild mocked.
    def test_an_edit_of_the_exclusion_record_during_the_run_is_kept(self) -> None:
        def entry(number: str, detail: str = "test fixture") -> dict:
            return {"document_number": number, "date": "2026-06-01", "reason": "source_defect", "reason_detail": detail, "recorded_at": STAMP}

        cases = {
            "an entry added": ([entry("21/7")], [entry("21/7"), entry("21/9")], [("21/2", None), ("21/7", "test fixture"), ("21/9", "test fixture")]),
            "an entry removed": ([entry("21/7")], [], [("21/2", None)]),
            "a reason changed": ([entry("21/7")], [entry("21/7", "by hand")], [("21/2", None), ("21/7", "by hand")]),
            "a stored sitting added": ([entry("21/7")], [entry("21/7"), entry("21/1")], [("21/1", "test fixture"), ("21/2", None), ("21/7", "test fixture")]),
        }
        for (name, (before, edited, kept)), when in itertools.product(cases.items(), ("during_fetch", "during_rebuild")):
            with self.subTest(name, when=when), tempfile.TemporaryDirectory() as tmp:
                output_dir, catalog = self.exclusion_site(tmp)
                record = output_dir / "data" / "coverage-exclusions.json"
                record.write_text(json.dumps({"exclusions": before}), encoding="utf-8")
                code, stderr, _, _ = self.run_exclusion_main(
                    output_dir, catalog, "--exclude-document-number", "21/2", **{when: json.dumps({"exclusions": edited})})
                self.assertEqual(code, 0, stderr)
                held = {e["document_number"]: e["reason_detail"] for e in json.loads(record.read_text(encoding="utf-8"))["exclusions"]}
                self.assertEqual(set(held), {number for number, _ in kept})
                self.assertEqual([held[number] for number, detail in kept if detail], [detail for _, detail in kept if detail])
                self.assertRegex(stderr, r"warning: coverage-exclusions\.json was changed .*21/[179].*--offline --repersist")

    # Value: protects=a record saved half-typed during a run is left as it is, and the run names what to put right in it and still
    # writes its reports and pages; fails_when=the run ends in a traceback, or its advice brings the sitting it left out back
    # into the store, because it does not say that the entry is missing; seam=main (argv), rebuild mocked.
    def test_a_record_broken_during_the_run_is_left_and_named(self) -> None:
        held = {"document_number": "21/7", "date": "2026-06-01", "reason": "source_defect", "reason_detail": "test fixture", "recorded_at": STAMP}
        for when, (flag, number, advice) in itertools.product(("during_fetch", "during_rebuild"), (
            ("--exclude-document-number", "21/2", r'add \{"document_number": "21/2", .*"reason": "source_defect", "reason_detail": .*\}, then run'),
            ("--include-document-number", "21/7", r"take 21/7 out, then run"),
        )):
            with self.subTest(flag, when=when), tempfile.TemporaryDirectory() as tmp:
                output_dir, catalog = self.exclusion_site(tmp)
                record = output_dir / "data" / "coverage-exclusions.json"
                record.write_text(json.dumps({"exclusions": [held]}), encoding="utf-8")
                catalog.append(catalog_protocol("21/7", "pp-7", "2026-06-01"))
                code, stderr, _, _ = self.run_exclusion_main(output_dir, catalog, flag, number, **{when: '{"exclusions": ['})
                self.assertEqual(code, 0, stderr)
                self.assertEqual(record.read_text(encoding="utf-8"), '{"exclusions": [')
                self.assertRegex(stderr, r"warning: .*coverage-exclusions\.json cannot be read.*" + advice + " --offline --repersist")

    # Value (gate-edges ship review, CRITICAL): protects=an online run judges a second cached
    # report of a sitting by its own exclusion list, not the record on disk: a sitting the run
    # takes back with --include-document-number stops the run on a stray copy (else the copy
    # that sorts last is stored and written over the canonical report), and a copy of one the
    # run excludes with --exclude-document-number does not stop it; fails_when=the loader reads
    # only the on-disk record, which still lists the taken-back sitting and not yet the newly
    # excluded one; seam=main (argv), rebuild mocked.
    def test_a_stray_copy_is_judged_by_the_runs_exclusion_list(self) -> None:
        stale = report_for(1, acquisition=COMPLETE_VOTES, day="2026-06-11")
        stale["protocol"]["titel"] = "stale copy"
        record_of = {"exclusions": [{"document_number": "21/1", "date": "2026-06-11", "reason": "source_defect",
                                     "reason_detail": "test fixture", "recorded_at": STAMP}]}
        with tempfile.TemporaryDirectory() as tmp:
            output_dir, catalog = self.exclusion_site(tmp)
            data = output_dir / "data"
            canonical = (data / "plenarprotokoll-21-1.json").read_text(encoding="utf-8")
            (data / "plenarprotokoll-21-1_old.json").write_text(json.dumps(stale), encoding="utf-8")
            (data / "coverage-exclusions.json").write_text(json.dumps(record_of), encoding="utf-8")
            code, stderr, _, called = self.run_exclusion_main(output_dir, catalog, "--include-document-number", "21/1")
            self.assertEqual(code, 1, stderr)
            self.assertIn("both hold the report of 21/1", stderr)
            self.assertFalse(called)
            self.assertEqual((data / "plenarprotokoll-21-1.json").read_text(encoding="utf-8"), canonical)
        with tempfile.TemporaryDirectory() as tmp:
            output_dir, catalog = self.exclusion_site(tmp)
            data = output_dir / "data"
            (data / "plenarprotokoll-21-1_old.json").write_text(json.dumps(stale), encoding="utf-8")
            code, stderr, _, called = self.run_exclusion_main(output_dir, catalog, "--exclude-document-number", "21/1")
            self.assertEqual(code, 0, stderr)
            self.assertTrue(called)

    # Value (TODOS "A3 pre-landing review", exclusion record (a)): protects=a mistyped
    # --exclude-document-number ends the run before any dossier or store write instead of
    # passing as an exclusion that recorded nothing; fails_when=an unknown number is dropped
    # silently, or a known one (spelled with blanks) is refused; seam=main (argv).
    def test_an_exclusion_flag_naming_no_sitting_is_refused_before_any_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir, catalog = self.exclusion_site(tmp)
            record = output_dir / "data" / "coverage-exclusions.json"
            code, stderr, _, called = self.run_exclusion_main(
                output_dir, catalog, "--exclude-document-number", "21/2", "--exclude-document-number", "21/99")
            self.assertEqual(code, 2, stderr)
            self.assertIn("names no sitting DIP lists: '21/99'", stderr)
            self.assertNotIn("'21/2'", stderr)
            self.assertFalse(called)
            self.assertFalse(record.exists())
            self.assertFalse((output_dir / "data" / "plenarprotokoll-21-2.json").exists())
            code, stderr, _, _ = self.run_exclusion_main(output_dir, catalog, "--exclude-document-number", " 21/2 ")
            self.assertEqual(code, 0, stderr)
            self.assertTrue(record.exists())

    # Value (D2 option A): protects=a number cannot be both excluded and included, and an
    # inclusion needs an online run that can acquire it; an exclusion needs one that can
    # record it; fails_when=the conflict is resolved silently one way, or --offline or
    # --fetch-xml ignores --exclude-document-number without a word; seam=parse_args.
    def test_include_document_number_conflicts_are_refused(self) -> None:
        for argv in (["build", "--exclude-document-number", "21/2", "--include-document-number", "21/2"],
                     ["build", "--offline", "--include-document-number", "21/2"],
                     ["build", "--offline", "--exclude-document-number", "21/2"],
                     ["build", "--fetch-xml", "--exclude-document-number", "21/2"],
                     ["build", "--fetch-vorgaenge", "--exclude-document-number", "21/2"],
                     ["build", "--fetch-vorgaenge", "--include-document-number", "21/2"]):
            with self.subTest(argv=argv), mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO), self.assertRaises(SystemExit):
                build.parse_args()
        with mock.patch.object(sys, "argv", ["build", "--include-document-number", "21/2"]):
            self.assertEqual(build.parse_args().include_document_number, ["21/2"])

    def test_a_backfill_waits_between_dip_requests_unless_told_otherwise(self) -> None:
        cases = (
            (["--backfill-incomplete"], build.BACKFILL_SLEEP_SECONDS),
            (["--backfill-incomplete", "--sleep", "0"], 0.0),
            (["--fetch-vorgaenge"], build.BACKFILL_SLEEP_SECONDS),
            ([], 0.0),
            (["--sleep", "1.5"], 1.5),
        )
        self.assertGreater(build.BACKFILL_SLEEP_SECONDS, 0)
        for extra, expected in cases:
            with self.subTest(extra=extra), mock.patch.object(sys, "argv", ["build", *extra]):
                self.assertEqual(build.parse_args().sleep, expected)

    # Value (plan 2.4): protects=a WP 18 backfill's vote scan reaches 2013 instead of leaving
    # every old sitting partial, while each sitting's scan still ends at its own date;
    # fails_when=the backfill keeps the 30-page default or a deep budget scans past the target;
    # seam=apply_to_args and fetch_roll_call_vote_candidates; no_claim=live list depth.
    def test_a_backfill_scans_the_roll_call_list_down_to_its_oldest_target(self) -> None:
        selection = build.EnrichmentSelection(frozenset({"votes"}), ())
        for backfill, given, expected in ((True, None, build.BACKFILL_VOTE_SCAN_PAGES), (True, 40, 40),
                                          (False, None, 30)):
            args = SimpleNamespace(vote_scan_pages=given, backfill_incomplete=backfill)
            build.apply_to_args(args, selection)
            self.assertEqual(args.vote_scan_pages, expected)
        self.assertGreaterEqual(build.BACKFILL_VOTE_SCAN_PAGES, 90)  # 2013 sat at list offset 720 (2026-10-19)

        def page(index: int) -> list[dict]:
            # Ten entries a page, one day apart, newest first from 2026-01-01.
            return [{"date": (date(2026, 1, 1).toordinal() - (index * 10 + n)), "id": f"{index}-{n}", "title": f"v{index}-{n}"}
                    for n in range(10)]

        fetched: list[int] = []

        def fake_parse(html: str) -> list[dict]:
            index = int(html)
            return [{**entry, "date": date.fromordinal(entry["date"]).isoformat()} for entry in page(index)] if index < 120 else []

        def fake_fetch(url: str) -> str:
            index = int(url.split("offset=")[1].split("&")[0]) // 10
            fetched.append(index)
            return str(index)

        target = date.fromordinal(date(2026, 1, 1).toordinal() - 755).isoformat()  # on page 75
        with mock.patch.object(build.dip, "fetch_html", side_effect=fake_fetch), \
                mock.patch.object(build.dip, "parse_roll_call_list_page", side_effect=fake_parse):
            deep = build.dip.fetch_roll_call_vote_candidates(target, build.BACKFILL_VOTE_SCAN_PAGES, include_diagnostics=True)
            fetched.clear()
            shallow = build.dip.fetch_roll_call_vote_candidates(target, 30, include_diagnostics=True)
        self.assertEqual(deep.scan_end, "date_passed")
        self.assertEqual(deep.pages_fetched, 76)
        self.assertEqual(len(deep.candidates), 1)
        self.assertEqual(shallow.scan_end, "budget_exhausted")
        self.assertEqual(len(fetched), 30)

    def test_backfill_incomplete_cannot_be_combined_with_document_number_or_offline(self) -> None:
        for extra, message in (
            (["--document-number", "21/1"], "cannot be combined with --document-number"),
            (["--offline"], "needs the network"),
            (["--fetch-vorgaenge"], "--fetch-vorgaenge asks DIP"),
        ):
            with self.subTest(extra=extra), mock.patch.object(
                sys, "argv", ["build", "--backfill-incomplete", *extra]
            ), mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr, self.assertRaises(SystemExit):
                build.parse_args()
            self.assertIn(message, stderr.getvalue())

    # Value: protects=--fetch-vorgaenge never runs beside a mode that reads caches only or does other work; fails_when=--offline is taken and DIP is asked all the same, or one of the two modes is dropped without a word; why_new=review of 2027-01-02; seam=parse_args
    def test_fetch_vorgaenge_refuses_another_mode(self) -> None:
        for extra in (["--offline"], ["--offline", "--repersist"], ["--fetch-xml"]):
            with self.subTest(extra=extra), mock.patch.object(sys, "argv", ["build", "--fetch-vorgaenge", *extra]), \
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr, self.assertRaises(SystemExit):
                build.parse_args()
            self.assertIn("--fetch-vorgaenge asks DIP", stderr.getvalue())


class IncompleteReportTests(StoreCase):
    """DX-B1: every build prints the incomplete weeks and months, the missing
    sittings and the exact backfill command."""

    def report_for_week(self, *, extra: tuple[str, ...] = ("21/50", "21/51"), completeness=None):
        seeded = self.seed(week_specs(10))
        listed = seeded["catalog_sittings"] + [
            {"document_number": number, "date": facts.date.fromisocalendar(2025, 7, 2 + offset).isoformat()}
            for offset, number in enumerate(extra)
        ]
        conn = self.writable()
        report = facts.compute_and_store(
            conn,
            facts.ALL_REGISTRY,
            completeness or seeded["completeness"],
            catalog=_facts_fixture.catalog_for(listed),
            built={"votes"},
            out=io.StringIO(),
        )
        catalog_protocols = [
            catalog_protocol(s["document_number"], f"c{i}", s["date"]) for i, s in enumerate(listed)
        ]
        return report, catalog_protocols

    def lines(self, report, catalog_protocols, **kwargs) -> list[str]:
        return build.format_incomplete_report(
            report,
            output_dir=Path(".context/site"),
            catalog_protocols=catalog_protocols,
            vote_scan_pages=30,  # pregate-literal: EXPORT_FORMAT=30 the roll-call pages scanned per sitting, not the export format
            **kwargs,
        )

    def test_a_seeded_incomplete_week_is_named_with_its_missing_sittings_and_the_command(self) -> None:
        report, catalog_protocols = self.report_for_week()
        text = "\n".join(self.lines(report, catalog_protocols))
        self.assertIn("warning: [facts] 1 weeks and 1 months are incomplete", text)
        self.assertIn("2 listed sittings are not in the store: 21/50, 21/51", text)
        self.assertIn("incomplete weeks: 2025-W07 (missing 21/50, 21/51)", text)
        self.assertIn(
            "Fix: python3 scripts/build_site.py --output-dir .context/site --backfill-incomplete",
            text,
        )
        self.assertIn("(acquires 2 sittings; every other cached dossier is kept)", text)
        self.assertIn("Docs: README.md#backfill-incomplete-sittings", text)

    def test_sittings_dip_has_no_xml_for_are_named_and_left_out_of_the_fix(self) -> None:
        report, catalog_protocols = self.report_for_week()
        for protocol in catalog_protocols:
            if protocol["dokumentnummer"] == "21/51":
                protocol.pop("fundstelle", None)
        text = "\n".join(self.lines(report, catalog_protocols))
        self.assertIn("not acquirable yet (DIP has no XML for them): 21/51", text)
        self.assertIn("(acquires 1 sittings;", text)

    def test_only_sittings_without_xml_left_means_no_command(self) -> None:
        report, catalog_protocols = self.report_for_week(extra=("21/51",))
        for protocol in catalog_protocols:
            protocol.pop("fundstelle", None)
        text = "\n".join(self.lines(report, catalog_protocols))
        self.assertIn("Fix: none available now", text)
        self.assertNotIn("--backfill-incomplete", text)

    # Value: protects=the build's incomplete report names withheld Reden as a parser or reviewed-list matter, once, and offers no backfill for them; fails_when=they are counted per count or sent to the backfill command; why_new=A3; seam=format_incomplete_report
    def test_withheld_reden_are_named_once_and_left_out_of_the_fix(self) -> None:
        gaps = {
            "18/3": {"date": "2013-11-18", "gaps": {"speeches": Gap(GapReason.WITHHELD_UNITS)}},
            "18/6": {"date": "2013-12-17", "gaps": {"speeches": Gap(GapReason.WITHHELD_UNITS)}},
            "18/7": {"date": "2013-12-18", "gaps": {"speeches": Gap(GapReason.WITHHELD_UNITS),
                                                     "votes": Gap(GapReason.PARTIAL_FETCH, AcquisitionState.PARTIAL)}},
        }
        catalog = [catalog_protocol(n, f"pp-{n}", gap["date"]) for n, gap in gaps.items()]
        text = "\n".join(self.lines({"incomplete_periods": [], "sitting_gaps": gaps}, catalog))
        self.assertEqual(text.count("hold withheld units"), 1)
        self.assertIn(
            "3 sittings hold withheld units (ADR 0005): a parser rule or the reviewed list releases them, "
            "not a backfill (18/3, 18/6, 18/7)",
            text,
        )
        self.assertIn("speeches: withheld_units (3×)", text)
        self.assertIn("votes: partial (partial_fetch) (1×)", text)
        self.assertNotIn("sittings a backfill cannot fix now", text)
        self.assertIn("(acquires 1 sittings;", text)

    def test_incompletely_acquired_sittings_are_counted_by_reason(self) -> None:
        seeded = self.seed(week_specs(10))
        completeness = {n: dict(state) for n, state in seeded["completeness"].items()}
        for number in ("21/3", "21/4"):
            completeness[number]["votes"] = Gap(GapReason.SCAN_BUDGET_EXHAUSTED, AcquisitionState.PARTIAL)
        completeness["21/6"]["votes"] = Gap(GapReason.NOT_RECORDED)
        conn = self.writable()
        report = facts.compute_and_store(
            conn, facts.ALL_REGISTRY, completeness, catalog=seeded["catalog"], built={"votes"}, out=io.StringIO()
        )
        text = "\n".join(self.lines(report, []))
        self.assertIn("3 sittings are in the store but not fully acquired:", text)
        self.assertIn("votes: partial (scan_budget_exhausted) (2×)", text)
        self.assertIn("votes: no acquisition record (report predates it) (1×)", text)
        # A budget-exhausted scan is only fixed by a wider scan.
        self.assertIn("--backfill-incomplete --vote-scan-pages 60", text)

    def test_the_printed_fix_lifts_a_vote_veto_instead_of_repeating_it(self) -> None:
        seeded = self.seed(week_specs(10))
        completeness = {n: {**st, "votes": Gap(GapReason.NOT_REQUESTED, AcquisitionState.NOT_REQUESTED)} for n, st in seeded["completeness"].items()}
        conn = self.writable()
        report = facts.compute_and_store(
            conn, facts.ALL_REGISTRY, completeness, catalog=seeded["catalog"], built={"votes"}, out=io.StringIO()
        )
        off = "\n".join(build.format_incomplete_report(
            report, output_dir=Path("out"), catalog_protocols=[], vote_scan_pages=0))
        self.assertIn("--backfill-incomplete --enrich votes", off)
        self.assertNotIn("--vote-scan-pages", off)
        on = "\n".join(build.format_incomplete_report(
            report, output_dir=Path("out"), catalog_protocols=[], vote_scan_pages=30))
        self.assertNotIn("--enrich votes", on)

    def test_run_data_pipeline_passes_the_real_scan_setting_not_a_default(self) -> None:
        args = SimpleNamespace(vote_scan_pages=0, data_base_url=None, data_manifest=None,
                               data_license=None, data_issues_url=None, force_export=False)
        seeded = self.seed(week_specs(3))
        with (
            mock.patch.object(data_export, "export_distribution_data", return_value={}),
            mock.patch.object(build.bill_rows, "collect_bill_pages", return_value=[]),
            mock.patch.object(build, "derive_feature_readiness", return_value={}),
            mock.patch.object(build, "run_facts_engine", return_value={}),
            mock.patch.object(build, "format_incomplete_report", return_value=[]) as fmt,
        ):
            build.run_data_pipeline(
                args=args, output_dir=Path(self.tmp.name), database_path=self.path, entries=[], protocols=[],
                abg_mps=[], mp_lookup={}, catalog=seeded["catalog"],
            )
        self.assertEqual(fmt.call_args.kwargs["vote_scan_pages"], 0)

    # Value: protects=a release export cites the commit whose code made it: a checkout that moved to another commit after the
    #   build started is refused before the export, and a local build is not; fails_when=git is asked for the commit only
    #   just before the export, so one commit's code writes an export that cites another; why_new=TODOS, release pipeline
    #   item 15 (d); seam=run_data_pipeline with the start commit main records
    def test_a_release_export_refuses_a_checkout_that_moved_during_the_build(self) -> None:
        seeded = self.seed(week_specs(3))
        for tag, start, refused in (("2026.12.28", "a" * 12, True), ("2026.12.28", "b" * 12, False), ("local", "a" * 12, False)):
            args = SimpleNamespace(vote_scan_pages=0, data_base_url=None, data_manifest=None, data_license=None, data_issues_url=None,
                                   force_export=False, data_tag=tag, start_commit=start)
            with (
                self.subTest(tag=tag, start=start),
                mock.patch.object(build, "resolve_commit", return_value="b" * 12),
                mock.patch.object(data_export, "export_distribution_data", return_value={}) as export,
                mock.patch.object(build.bill_rows, "collect_bill_pages", return_value=[]),
                mock.patch.object(build, "derive_feature_readiness", return_value={}),
                mock.patch.object(build, "run_facts_engine", return_value={}),
                mock.patch.object(build, "format_incomplete_report", return_value=[]),
            ):
                run = lambda: build.run_data_pipeline(  # noqa: E731
                    args=args, output_dir=Path(self.tmp.name), database_path=self.path, entries=[], protocols=[],
                    abg_mps=[], mp_lookup={}, catalog=seeded["catalog"], facts_report={})
                if refused:
                    with self.assertRaisesRegex(RuntimeError, "started at commit aaaaaaaaaaaa and the checkout is now at bbbbbbbbbbbb"):
                        run()
                    export.assert_not_called()
                else:
                    run()
                    self.assertEqual(export.call_args.kwargs["commit"], "b" * 12)

    # Value: protects=a data pipeline handed the staged rebuild's facts report prints that report and does not run the facts engine again, even when the computed report is empty; only no report (None) computes it; fails_when=the hand-over check is dropped so every rebuild computes the facts twice (about 7 s on the reference store), or an empty result reads as "not computed"; why_new=the main()-level test mocks the whole pipeline; handoff 08 made None the only "not computed"; seam=none
    def test_run_data_pipeline_reuses_a_handed_over_facts_report(self) -> None:
        args = SimpleNamespace(vote_scan_pages=None, data_base_url=None, data_manifest=None,
                               data_license=None, data_issues_url=None, force_export=False)
        seeded = self.seed(week_specs(3))
        computed = {"incomplete_periods": [], "sitting_gaps": {}}
        for handed in ({"incomplete_periods": [], "sitting_gaps": {}}, {}, None):
            with (
                self.subTest(handed=handed),
                mock.patch.object(data_export, "export_distribution_data", return_value={}),
                mock.patch.object(build.bill_rows, "collect_bill_pages", return_value=[]),
                mock.patch.object(build, "derive_feature_readiness", return_value={}),
                mock.patch.object(build, "run_facts_engine", return_value=computed) as engine,
                mock.patch.object(build, "format_incomplete_report", return_value=[]) as fmt,
            ):
                build.run_data_pipeline(
                    args=args, output_dir=Path(self.tmp.name), database_path=self.path, entries=[], protocols=[],
                    abg_mps=[], mp_lookup={}, catalog=seeded["catalog"], facts_report=handed,
                )
                if handed is None:
                    engine.assert_called_once()
                    self.assertIs(fmt.call_args.args[0], computed)
                else:
                    engine.assert_not_called()
                    self.assertIs(fmt.call_args.args[0], handed)

    def test_a_complete_store_prints_nothing(self) -> None:
        seeded = self.seed(week_specs(10))
        conn = self.writable()
        report = facts.compute_and_store(
            conn, facts.ALL_REGISTRY, seeded["completeness"], catalog=seeded["catalog"], built={"votes"}, out=io.StringIO()
        )
        self.assertEqual(self.lines(report, []), [])

    def test_long_lists_are_cut_to_the_newest_periods(self) -> None:
        seeded = self.seed(week_specs(10))
        completeness = {n: {**state, "votes": Gap(GapReason.NOT_REQUESTED, AcquisitionState.NOT_REQUESTED)} for n, state in seeded["completeness"].items()}
        conn = self.writable()
        report = facts.compute_and_store(
            conn, facts.ALL_REGISTRY, completeness, catalog=seeded["catalog"], built={"votes"}, out=io.StringIO()
        )
        text = "\n".join(self.lines(report, [], shown_periods=3))
        self.assertIn("incomplete weeks (newest 3 of 10):", text)
        self.assertIn("2025-W12", text)
        self.assertNotIn("2025-W03 (", text)

    def test_run_data_pipeline_prints_the_report_on_every_build(self) -> None:
        report, catalog_protocols = self.report_for_week()
        entries = [{"report": {"protocol": {"dokumentnummer": n}, "validation_summary": {"xml_speech_count": 3, "withheld_unit_count": 0, "withheld_rede_count": 0},
                               "acquisition": {"votes": COMPLETE_VOTES}}} for n in self.seeded["completeness"]]
        args = SimpleNamespace(vote_scan_pages=None, data_base_url=None, data_manifest=None,
                               data_license=None, data_issues_url=None, force_export=False)
        stderr = io.StringIO()
        listed = self.seeded["catalog_sittings"] + [{"document_number": "21/50", "date": "2025-02-12"}]
        with (
            mock.patch.object(data_export, "export_distribution_data", return_value={}),
            mock.patch.object(build.bill_rows, "collect_bill_pages", return_value=[]),
            mock.patch.object(build, "derive_feature_readiness", return_value={}),
            mock.patch.object(sys, "stderr", stderr),
        ):
            build.run_data_pipeline(
                args=args,
                output_dir=Path(self.tmp.name),
                database_path=self.path,
                entries=entries,
                protocols=catalog_protocols,
                abg_mps=[],
                mp_lookup={},
                catalog=_facts_fixture.catalog_for(listed),
            )
        output = stderr.getvalue()
        self.assertIn("warning: [facts]", output)
        self.assertIn("--output-dir " + self.tmp.name, output)
        self.assertIn("--backfill-incomplete", output)


if __name__ == "__main__":
    unittest.main()


class GapPrimitiveTests(unittest.TestCase):
    """The pure functions behind the incomplete report."""

    PERSISTED = [
        {"document_number": "21/1", "date": "2025-01-02"},
        {"document_number": "21/2", "date": "2025-01-09"},
    ]
    # pregate-literal: VERSION=16 a sitting date, not the speech rule
    LISTED = PERSISTED + [{"document_number": "21/3", "date": "2025-01-16"}]  # pregate-literal: EXPORT_FORMAT=16 a sitting date (2025-01-16), not the export format

    BUDGET = Gap(GapReason.SCAN_BUDGET_EXHAUSTED, AcquisitionState.PARTIAL)

    def completeness(self) -> dict:
        return {"21/1": _facts_fixture.sitting_state(votes=self.BUDGET)}

    def test_sitting_gaps_name_missing_unreported_and_partial_sittings_oldest_first(self) -> None:
        catalog = facts.sitting_catalog(self.LISTED, authoritative=True)
        gaps = facts.sitting_gaps(self.PERSISTED, self.completeness(), catalog)
        self.assertEqual(list(gaps), ["21/1", "21/2", "21/3"])
        self.assertEqual(gaps["21/1"]["gaps"], {"votes": self.BUDGET})
        self.assertEqual(gaps["21/2"]["gaps"], {"dossier": Gap(GapReason.NO_REPORT)})
        self.assertEqual(gaps["21/3"], {"date": "2025-01-16", "gaps": {"dossier": Gap(GapReason.NOT_PERSISTED)}})  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant

    # Value (CRITICAL, D3): protects=Fakt completeness keeps one meaning whatever the backfill
    # floor; fails_when=the floor leaks into expected_sittings/build_periods; seam=facts.
    def test_the_backfill_floor_reaches_gaps_but_not_the_fakt_periods(self) -> None:
        listed = [{"document_number": "18/1", "date": "2013-10-22"}, *self.LISTED]
        catalog = facts.sitting_catalog(listed, authoritative=True)
        self.assertNotIn("18/1", facts.sitting_gaps(self.PERSISTED, self.completeness(), catalog))
        floored = facts.sitting_gaps(self.PERSISTED, self.completeness(), catalog, lower_bound="2013-10-22")
        self.assertEqual(floored["18/1"], {"date": "2013-10-22", "gaps": {"dossier": Gap(GapReason.NOT_PERSISTED)}})
        self.assertEqual(floored["21/3"], {"date": "2025-01-16", "gaps": {"dossier": Gap(GapReason.NOT_PERSISTED)}})  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
        weeks, months = facts.build_periods(self.PERSISTED, catalog)
        self.assertEqual(min(week.key for week in weeks), (2025, 1))
        self.assertEqual(min(month.key for month in months), (2025, 1))
        self.assertEqual(facts.sitting_gaps([], {}, catalog, lower_bound="2013-10-22")["18/1"]["gaps"],
                         {"dossier": Gap(GapReason.NOT_PERSISTED)})

    def test_without_an_authoritative_catalog_nothing_can_be_listed(self) -> None:
        for catalog in (None, facts.sitting_catalog(self.LISTED, authoritative=False)):
            with self.subTest(catalog=catalog):
                self.assertEqual(facts.sitting_gaps(self.PERSISTED, self.completeness(), catalog), {})
                self.assertEqual(facts.incomplete_periods(self.PERSISTED, self.completeness(), catalog), [])

    def test_a_sitting_without_a_dossier_is_named_once_under_dossier_in_every_period(self) -> None:
        catalog = facts.sitting_catalog(self.LISTED, authoritative=True)
        periods = facts.incomplete_periods(self.PERSISTED, self.completeness(), catalog)
        self.assertEqual({p["period_kind"] for p in periods}, {"week", "month"})
        for period in periods:
            missing = [s for s in period["sittings"] if s["document_number"] == "21/3"]
            if missing:
                self.assertEqual(missing[0]["gaps"], {"dossier": Gap(GapReason.NOT_PERSISTED)}, period["period_key"])
        month = next(p for p in periods if p["period_kind"] == "month")
        self.assertEqual([s["document_number"] for s in month["sittings"]], ["21/1", "21/2", "21/3"])

    # Value: protects=a period names every component a sitting lacks; fails_when=incomplete_periods keeps only the
    #   first or the last component's gap, so the build log hides the others
    def test_a_period_keeps_the_gap_of_every_component_of_a_sitting(self) -> None:
        cut = Gap(GapReason.CUT_PROTOCOL)
        completeness = {"21/1": _facts_fixture.sitting_state(votes=self.BUDGET, speeches=cut), "21/2": _facts_fixture.sitting_state()}
        catalog = facts.sitting_catalog(self.PERSISTED, authoritative=True)
        periods = facts.incomplete_periods(self.PERSISTED, completeness, catalog)
        self.assertEqual({p["period_kind"] for p in periods}, {"week", "month"})
        for period in periods:
            self.assertEqual([s["gaps"] for s in period["sittings"]], [{"votes": self.BUDGET, "speeches": cut}])

    # Value: protects=a component nobody judged is unknown, and unknown is a gap; fails_when=a completeness map without
    #   "times" crashes the build or counts the sitting as complete for times
    def test_a_component_the_map_does_not_name_is_a_gap(self) -> None:
        completeness = {n: {"votes": None, "speeches": None} for n in ("21/1", "21/2")}
        catalog = facts.sitting_catalog(self.PERSISTED, authoritative=True)
        unknown = {"times": Gap(GapReason.NOT_RECORDED)}
        gaps = facts.sitting_gaps(self.PERSISTED, completeness, catalog)
        self.assertEqual([gap["gaps"] for gap in gaps.values()], [unknown, unknown])
        week = facts.build_periods(self.PERSISTED, catalog)[0][0]
        self.assertEqual([gap["gaps"] for gap in facts.period_gaps(week, completeness, "times")], [unknown])
        self.assertTrue(facts.week_is_complete(week, completeness, "votes"))

    def test_a_period_only_the_catalog_knows_takes_its_date_and_newest_wahlperiode_from_the_catalog(self) -> None:
        catalog = facts.sitting_catalog(
            self.PERSISTED
            + [
                {"document_number": "20/300", "date": "2025-03-04"},
                {"document_number": "21/9", "date": "2025-03-05"},
            ],
            authoritative=True,
        )
        weeks, months = facts.build_periods(self.PERSISTED, catalog)
        week = next(w for w in weeks if not w.protocols)
        month = next(m for m in months if not m.protocols)
        self.assertEqual((week.wahlperiode, month.wahlperiode), (21, 21))
        self.assertEqual(week.first_date, date(2025, 3, 4))
        self.assertEqual(month.first_date, date(2025, 3, 4))
        self.assertFalse(facts.week_is_complete(week, {}, "votes"))

    def test_sitting_catalog_dedups_by_number_reads_both_spellings_and_counts_the_unplaceable(self) -> None:
        catalog = facts.sitting_catalog(
            [
                {"dokumentnummer": " 21/2 ", "datum": "2025-01-09T00:00:00"},
                {"document_number": "21/2", "date": "2025-01-09"},
                {"dokumentnummer": "21/1", "datum": "2025-01-02"},
                {"dokumentnummer": "21/4", "datum": "kein Datum"},
                {"dokumentnummer": "", "datum": "2025-01-10"},
            ],
            authoritative=True,
        )
        self.assertEqual([s["document_number"] for s in catalog.sittings], ["21/1", "21/2"])
        self.assertEqual(catalog.unusable, 2)
