"""``--offline --repersist`` (DX-O1, E5, E9): every cached report into a fresh
store, swapped in only when all of them persisted."""

from __future__ import annotations

import contextlib
from datetime import date
import hashlib
import io
import re
import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import protocol_cut
import build_site as build
import sitting_coverage
import data_export
import derive
import facts
import persist_store as pulse_store
import speech_kinds
import stammdaten
from _support import FIXTURES
from stable_ids import roster_occurrence_id, stable_key, vote_member_occurrence_id


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def protocol_xml(number: str) -> str:
    """The smallest download --fetch-xml accepts for a sitting: a Plenarprotokoll root
    carrying that sitting's Wahlperiode and Sitzungsnummer."""
    wahlperiode, _, sitzung = number.partition("/")
    return f'<dbtplenarprotokoll wahlperiode="{wahlperiode}" sitzung-nr="{sitzung}"><sitzungsverlauf><tagesordnungspunkt top-id="TOP1"/></sitzungsverlauf></dbtplenarprotokoll>'


CDU_CSU = "Fraktion der Christlich Demokratischen Union/Christlich - Sozialen Union"
SPD = "Fraktion der Sozialdemokratischen Partei Deutschlands"


def stammdaten_mdb(mdb_id: str, first: str, last: str, *memberships: tuple[str, str, str | None]) -> dict:
    """One MdB-Stammdaten ``MDB`` element as the derivation reads it: a WP 21
    Mandat from the constituent day, open, with these Fraktion/Gruppe memberships."""
    return {
        "ID": mdb_id,
        "NAMEN": [{"VORNAME": first, "NACHNAME": last, "HISTORIE_VON": "25.03.2025"}],
        "BIOGRAFISCHE_ANGABEN": {"GESCHLECHT": "weiblich", "GEBURTSDATUM": "01.02.1970", "BERUF": "Ärztin"},
        "WAHLPERIODEN": [{
            "WP": "21", "MDBWP_VON": "25.03.2025", "MDBWP_BIS": None, "MANDATSART": "Landesliste", "LISTE": "NW",
            "INSTITUTIONEN": [
                {"INSART_LANG": "Fraktion/Gruppe", "INS_LANG": name, "MDBINS_VON": von, "MDBINS_BIS": bis}
                for name, von, bis in memberships
            ],
        }],
    }


def stammdaten_wp21() -> list[dict]:
    """A whole WP 21 Bundestag of 630 seats (rule 6 needs the legal size reached):
    one AfD member who leaves for fraktionslos on 10.11.2025 (a handover day),
    229 CDU/CSU and 400 SPD members throughout."""
    switcher = stammdaten_mdb("11000000", "Erika", "Wechsel",
                              ("Fraktion Alternative für Deutschland", "25.03.2025", "10.11.2025"),
                              ("Fraktionslos", "10.11.2025", None))
    rest = [stammdaten_mdb(f"110{index:05d}", "Max", f"Muster{index}", (CDU_CSU if index <= 229 else SPD, "25.03.2025", None))
            for index in range(1, 630)]
    return [switcher, *rest]


def cached(records: list[dict]) -> stammdaten.Stammdaten:
    """What read_cached_stammdaten returns for a cached file holding ``records``."""
    return stammdaten.Stammdaten(records=records, stand="2026-04-29T08:03:03+00:00", sha256="ab" * 32)


class ReparseCachedXmlTests(unittest.TestCase):
    """A rule change in the parser reaches the cached reports and the store from the
    cached XML, with no re-fetch (A1)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.output_dir = Path(self._tmp.name) / "site"
        (self.output_dir / "data" / "xml").mkdir(parents=True)
        (self.output_dir / "protocols").mkdir()
        self.database = self.output_dir / "data" / "open-parlament.sqlite"
        xml = (FIXTURES / "speech-kinds-befragung-fragestunde.xml").read_text(encoding="utf-8")
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").write_text(xml, encoding="utf-8")
        # The report as the parser of before A1 wrote it: every <rede> a Rede.
        # Dobrindt's opening report (Rede) carries the profile resolved online; Kraft's
        # only sitting item in the report is a Rede of an older parse.
        self.dobrindt = {"id": 4711, "url": "https://www.abgeordnetenwatch.de/profile/dobrindt", "match": "ext_id"}
        self.kraft = {"id": 815, "url": "https://www.abgeordnetenwatch.de/profile/kraft", "match": "ext_id"}
        stale = {
            "rede_id": "OLD",
            "speaker": {"xml_redner_id": "11003516", "first_name": "Alexander", "last_name": "Dobrindt",
                        "display_name": "Alexander Dobrindt", "abgeordnetenwatch": self.dobrindt},
            "char_count": 5,
            "text": "alt",
        }
        stale_kraft = {
            "rede_id": "OLDK",
            "speaker": {"xml_redner_id": "11004792", "first_name": "Rainer", "last_name": "Kraft",
                        "display_name": "Dr. Rainer Kraft", "abgeordnetenwatch": self.kraft},
            "char_count": 5,
            "text": "alt",
        }
        self.report = {
            "protocol": {"id": "5709", "dokumentnummer": "21/6", "datum": "2025-05-14"},
            "validation_summary": {"xml_speech_count": 1},
            "warnings": ["Die XML zählt 9 Erwiderungen, DIP 0.", "Anderes."],
            "api_records": {"aktivitaeten": [{"aktivitaetsart": "Kurzintervention"}]},
            "agenda_items": [
                {"index": 1, "top_id": "Tagesordnungspunkt 1", "heading": "Befragung der Bundesregierung",
                 "xml_speech_count": 1, "xml_speakers": [stale], "xml_speakers_first": [stale]},
                {"index": 2, "top_id": "Tagesordnungspunkt 2", "heading": "Fragestunde",
                 "xml_speech_count": 1, "xml_speakers": [stale_kraft]},
            ],
        }
        (self.output_dir / "data" / "plenarprotokoll-21-6.json").write_text(json.dumps(self.report), encoding="utf-8")

    def entries(self) -> list[dict]:
        return build.load_existing_detail_entries(self.output_dir, [{"dokumentnummer": "21/6"}])

    def test_the_report_is_reparsed_from_its_cached_xml(self) -> None:
        entries = self.entries()
        self.assertEqual(build.reparse_cached_xml(self.output_dir, entries), 1)
        report = entries[0]["report"]
        befragung, fragestunde = report["agenda_items"]
        self.assertEqual([s["speaker"]["display_name"] for s in befragung["xml_speakers"]], ["Alexander Dobrindt", "Verena Hubertz"])
        self.assertEqual(befragung["xml_speech_count"], 2)
        self.assertEqual(befragung["question_formats"], ["befragung"])
        self.assertEqual(befragung["xml_contributions"][0]["kind"], "befragung_frage")
        self.assertEqual(fragestunde["xml_contributions"][0]["kind"], "fragestunde_frage")
        summary = report["validation_summary"]
        self.assertEqual(summary["xml_speech_count"], 2)
        self.assertGreater(summary["xml_contribution_counts"]["fragestunde_antwort"], 0)
        # The DIP check is refreshed: the stale warning goes, the unrelated one stays.
        self.assertEqual(
            summary["contribution_dip_mismatches"], [{"kind": "kurzintervention", "xml": 0, "dip": 1}]
        )
        self.assertEqual(
            report["warnings"],
            ["Anderes.", "Die XML zählt 0 Kurzinterventionen, DIP 1."],
        )

    # Value: protects=a cached report whose agenda index is text ("1", " 02 ") is reparsed from its own XML like an int one; fails_when=check_xml_belongs_to_report compares the raw index with the XML's int index and refuses the XML as another protocol's; why_new=the loader accepts text indexes, every reparse test used ints; seam=none
    def test_a_report_with_text_indexes_is_reparsed_from_its_cached_xml(self) -> None:
        self.report["agenda_items"][0]["index"] = "1"
        self.report["agenda_items"][1]["index"] = " 02 "
        (self.output_dir / "data" / "plenarprotokoll-21-6.json").write_text(json.dumps(self.report), encoding="utf-8")
        entries = self.entries()
        self.assertEqual(build.reparse_cached_xml(self.output_dir, entries), 1)
        befragung, fragestunde = entries[0]["report"]["agenda_items"]
        self.assertEqual([s["speaker"]["display_name"] for s in befragung["xml_speakers"]], ["Alexander Dobrindt", "Verena Hubertz"])
        self.assertEqual(fragestunde["xml_contributions"][0]["kind"], "fragestunde_frage")

    # Value: protects=a reparsed report holds exactly what a fresh build of the same XML holds, for every XML-derived key of an agenda item, the heading included (a T_ZP_NaS heading the parser learned to read reaches cached reports);
    #   fails_when=enrich_with_api gains an XML-derived item key that reparse_report_xml does not refresh, or the reparse stops refreshing the heading, so a repersisted store and an online build disagree;
    #   why_new=the heading fix of A1 reached question_formats but not the stored heading, and no test compared a reparse with a fresh build; seam=none
    def test_a_reparse_leaves_every_xml_derived_key_as_a_fresh_build_writes_it(self) -> None:
        import copy

        import validate_dip_protocol as dip

        class FakeClient:
            def list_all(self, path: str, params: dict[str, str]) -> list:
                return []

        parsed = dip.parse_protocol_xml((self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").read_text(encoding="utf-8"))
        with contextlib.redirect_stderr(io.StringIO()):
            fresh = dip.enrich_with_api(
                FakeClient(),  # type: ignore[arg-type]
                {"id": "5709", "dokumentnummer": "21/6", "datum": "2025-05-14"},
                parsed, person_limit=0,
            )
        dip_side = {"index", "api", "votes"}
        source_identity = {"top_id"}
        stale = copy.deepcopy(fresh)
        for item in stale["agenda_items"]:
            for key in item:
                if key not in dip_side | source_identity:
                    item[key] = "STALE"
        stale["protocol"] = {"id": "5709", "dokumentnummer": "21/6", "datum": "2025-05-14"}
        dip.reparse_report_xml(stale, parsed)
        for refreshed, built in zip(stale["agenda_items"], fresh["agenda_items"]):
            self.assertEqual(
                {k: v for k, v in refreshed.items() if k not in dip_side},
                {k: v for k, v in built.items() if k not in dip_side},
            )
        self.assertEqual([item["heading"] for item in stale["agenda_items"]], ["Befragung der Bundesregierung", "Fragestunde"])

    # Value: protects=a cached AI summary whose cited Rede the reparse turned into a Beitrag (or otherwise changed) is dropped, one whose source still matches is kept;
    #   fails_when=reparse_report_xml keeps an llm_summary whose source_fingerprint no longer matches the re-read Reden, so a dossier or the week radar quotes a turn that has no speech anchor;
    #   why_new=no repersist test carried an llm_summary through a parse-rule change; seam=none
    def test_a_summary_whose_source_changed_is_dropped_by_the_reparse(self) -> None:
        import validate_dip_protocol as dip

        entries = self.entries()
        build.reparse_cached_xml(self.output_dir, entries)
        report = entries[0]["report"]
        befragung, fragestunde = report["agenda_items"]
        current = dip.summary_source_fingerprint(
            {"top_id": befragung["top_id"], "heading": befragung["heading"], "speeches": befragung["xml_speakers"]}
        )
        befragung["llm_summary"] = {"text": "Bleibt.", "source_chunks": [{"id": "S1"}], "source_fingerprint": current}
        fragestunde["llm_summary"] = {"text": "Geht.", "source_chunks": [{"id": "S1"}], "source_fingerprint": "old-parse"}
        report["summary_generation"] = {"available_top_count": 2}
        build.reparse_cached_xml(self.output_dir, entries)
        self.assertEqual(befragung["llm_summary"]["text"], "Bleibt.")
        self.assertNotIn("llm_summary", fragestunde)
        self.assertEqual(report["summary_generation"]["available_top_count"], 1)

    def test_the_profiles_resolved_online_survive_the_reparse(self) -> None:
        entries = self.entries()
        build.reparse_cached_xml(self.output_dir, entries)
        befragung, fragestunde = entries[0]["report"]["agenda_items"]
        # Dobrindt's Reden and the Antworten he gives carry the profile ...
        for speech in [*befragung["xml_speakers"], *befragung["xml_contributions"]]:
            if speech["speaker"]["last_name"] == "Dobrindt":
                self.assertEqual(speech["speaker"]["abgeordnetenwatch"], self.dobrindt)
        # ... and so does a Fragestunde question of an MdB, by the Redner-ID.
        kraft = [c for c in fragestunde["xml_contributions"] if c["speaker"]["last_name"] == "Kraft"]
        self.assertTrue(kraft)
        self.assertTrue(all(c["speaker"]["abgeordnetenwatch"] == self.kraft for c in kraft))
        # A speaker nobody resolved stays unresolved.
        curio = next(c for c in befragung["xml_contributions"] if c["speaker"]["last_name"] == "Curio")
        self.assertNotIn("abgeordnetenwatch", curio["speaker"])

    # Value: protects=a Person whose profile a cached report holds only from another sitting gets it back on a Frage of this sitting, matched by Redner-ID;
    #   fails_when=attach_speaker_profiles loses its by_redner_id fallback or reparse_cached_xml stops collecting profiles across reports;
    #   why_new=test_the_profiles_resolved_online_survive_the_reparse matches Kraft by identity within the report, so the cross-report Redner-ID path never runs; seam=none
    def test_a_profile_resolved_in_another_sitting_reaches_a_person_who_only_asks_a_frage(self) -> None:
        report_path = self.output_dir / "data" / "plenarprotokoll-21-6.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        kraft_here = report["agenda_items"][1]["xml_speakers"][0]
        kraft_elsewhere = json.loads(json.dumps(kraft_here))  # still carries the profile
        del kraft_here["speaker"]["abgeordnetenwatch"]
        report_path.write_text(json.dumps(report), encoding="utf-8")
        # 21/5 has no cached XML: it is not re-parsed, it only supplies the profile.
        other = {
            "protocol": {"id": "5708", "dokumentnummer": "21/5", "datum": "2025-05-13"},
            "agenda_items": [{"index": 1, "heading": "Aktuelle Stunde", "xml_speakers": [kraft_elsewhere]}],
        }
        (self.output_dir / "data" / "plenarprotokoll-21-5.json").write_text(json.dumps(other), encoding="utf-8")

        entries = build.load_existing_detail_entries(
            self.output_dir, [{"dokumentnummer": "21/6"}, {"dokumentnummer": "21/5"}]
        )
        self.assertEqual(build.reparse_cached_xml(self.output_dir, entries), 1)

        this_sitting = next(e for e in entries if e["report"]["protocol"]["dokumentnummer"] == "21/6")
        fragestunde = this_sitting["report"]["agenda_items"][1]
        kraft = [c for c in fragestunde["xml_contributions"] if c["speaker"]["last_name"] == "Kraft"]
        self.assertTrue(kraft)
        self.assertTrue(all(c["speaker"]["abgeordnetenwatch"] == self.kraft for c in kraft))

    # Value: protects=--fetch-xml counts a missing xml_url or failed download without stopping, exits 1 on any, and hints at --offline --repersist only if none failed;
    #   fails_when=one failed download aborts the run, a failure is counted as fetched, or the command exits 0 with failures;
    #   why_new=test_the_xml_of_a_cached_report_can_be_fetched covers only the successful download and never runs the --fetch-xml command or its hint; seam=none
    def test_fetch_xml_counts_failures_and_the_command_exits_1_on_any(self) -> None:
        entries = [
            {"report": {"protocol": {"dokumentnummer": "21/1"}}},
            {"report": {"protocol": {"dokumentnummer": "21/2", "xml_url": "https://dserver.bundestag.de/2.xml"}}},
            {"report": {"protocol": {"dokumentnummer": "21/3", "xml_url": "https://dserver.bundestag.de/3.xml"}}},
        ]

        def fetch(url: str) -> str:
            if url.endswith("2.xml"):
                raise build.dip.DipError("HTTP 404")
            return protocol_xml("21/3")

        stderr = io.StringIO()
        with mock.patch.object(build.dip, "fetch_text", side_effect=fetch), contextlib.redirect_stderr(stderr):
            self.assertEqual(build.fetch_missing_xml(self.output_dir, entries, pause=0), (1, 2))
        xml_dir = self.output_dir / "data" / "xml"
        self.assertEqual(sorted(p.name for p in xml_dir.glob("plenarprotokoll-21-[123].xml")), ["plenarprotokoll-21-3.xml"])
        self.assertIn("21/1 has no xml_url", stderr.getvalue())
        self.assertIn("21/2: HTTP 404", stderr.getvalue())

        # The command, over the one cached report (21/6), whose XML is not cached and
        # whose protocol names an xml_url.
        report_path = self.output_dir / "data" / "plenarprotokoll-21-6.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["protocol"]["xml_url"] = "https://dserver.bundestag.de/6.xml"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        (xml_dir / "plenarprotokoll-21-6.xml").unlink()
        for name, side_effect, code, said in (
            ("failing", build.dip.DipError("HTTP 500"), 1, "21/6: HTTP 500"),
            ("working", None, 0, "fetch-xml: 1 fetched, 0 failed, 0 already cached"),
        ):
            with self.subTest(name):
                (xml_dir / "plenarprotokoll-21-6.xml").unlink(missing_ok=True)
                argv = ["build", "--fetch-xml", "--output-dir", str(self.output_dir)]
                err = io.StringIO()
                with mock.patch.object(sys, "argv", argv), mock.patch.object(
                    build.dip, "fetch_text", side_effect=side_effect, return_value=protocol_xml("21/6")
                ), mock.patch.object(build.time, "sleep"), contextlib.redirect_stderr(err):
                    self.assertEqual(build.main(), code)
                self.assertIn(said, err.getvalue())
                if code:
                    self.assertIn("fetch-xml: 0 fetched, 1 failed, 0 already cached", err.getvalue())
                # The next-step hint only follows a run that failed nowhere.
                self.assertEqual("next, run --offline --repersist" in err.getvalue(), code == 0)

    def test_the_xml_of_a_cached_report_can_be_fetched_and_a_missing_one_is_said(self) -> None:
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").unlink()
        report_path = self.output_dir / "data" / "plenarprotokoll-21-6.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["protocol"]["xml_url"] = "https://www.bundestag.de/resource/blob/x/21006.xml"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        stderr = io.StringIO()
        with mock.patch.object(build.dip, "fetch_text", return_value=protocol_xml("21/6")) as fetch, \
                contextlib.redirect_stderr(stderr):
            fetched, failed = build.fetch_missing_xml(self.output_dir, self.entries(), pause=0)
            # Nothing is fetched twice.
            self.assertEqual(build.fetch_missing_xml(self.output_dir, self.entries(), pause=0), (0, 0))
        self.assertEqual((fetched, failed), (1, 0))
        fetch.assert_called_once_with("https://www.bundestag.de/resource/blob/x/21006.xml")
        self.assertEqual(
            (self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").read_text(encoding="utf-8"),
            protocol_xml("21/6"),
        )
        # A repersist over a pre-A1 report with no cached XML refuses to persist its old
        # counts, names it and the fix, and leaves the store as it was.
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").unlink()
        self.database.write_bytes(b"previous store")
        with self.assertRaises(build.CachedReportError) as caught:
            build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        self.assertIn("1 cached reports have no cached XML in data/xml/ to re-read them from: 1 predate the current speech-counting rule", str(caught.exception))
        self.assertIn("(21/6)", str(caught.exception))
        self.assertIn("--fetch-xml", caught.exception.fix)
        self.assertEqual(self.database.read_bytes(), b"previous store")

    # Value: protects=a cached report from before A1 is counted and named once with the two commands that fix it, and a current report stays silent;
    #   fails_when=the warning drops the count, --fetch-xml or --offline --repersist, fires for a marked report, or the return count is wrong;
    #   why_new=the warning text was only checked as a side effect of repersist_cached_reports on one report; seam=none
    def test_warn_unparsed_reports_names_the_stale_count_and_the_fix(self) -> None:
        current = {"report": _support.stamp_reviewed({"validation_summary": {"speech_kinds_version": speech_kinds.VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}})}
        old = {"report": _support.stamp_reviewed({"validation_summary": {"xml_speech_count": 1}})}
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(build.warn_unparsed_reports([current, old]), 1)
        message = stderr.getvalue()
        self.assertEqual(message.count("warning:"), 1)
        self.assertIn("1 of 2 cached reports are stale", message)
        self.assertIn("1 predate the current speech-counting rule", message)
        self.assertIn("--fetch-xml", message)
        self.assertIn("--offline --repersist", message)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(build.warn_unparsed_reports([current, current]), 0)
        self.assertEqual(stderr.getvalue(), "")

    # Value: protects=re-parsing from cached XML stamps the report with the current speech_kinds_version and a report without XML keeps none, so only it is warned about;
    #   fails_when=reparse_report_xml stops writing the marker, or a report without cached XML gets one;
    #   why_new=no test read the marker after a reparse; the warning depends on it to clear; seam=none
    def test_a_reparse_stamps_the_speech_kinds_version_and_a_report_without_xml_keeps_none(self) -> None:
        bare = {"protocol": {"id": "5710", "dokumentnummer": "21/7", "datum": "2025-05-15"}, "agenda_items": []}
        (self.output_dir / "data" / "plenarprotokoll-21-7.json").write_text(json.dumps(bare), encoding="utf-8")
        entries = build.load_existing_detail_entries(
            self.output_dir, [{"dokumentnummer": "21/6"}, {"dokumentnummer": "21/7"}]
        )
        self.assertEqual(build.warn_unparsed_reports(entries), 2)
        self.assertEqual(build.reparse_cached_xml(self.output_dir, entries), 1)
        reparsed, without_xml = (entry["report"] for entry in entries)
        self.assertEqual(reparsed["validation_summary"]["speech_kinds_version"], speech_kinds.VERSION)
        self.assertNotIn("speech_kinds_version", without_xml.get("validation_summary") or {})
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(build.warn_unparsed_reports(entries), 1)
        self.assertIn("1 of 2 cached reports are stale", stderr.getvalue())

    # Value: protects=a cached XML that is not XML stops the re-parse with an error naming the file and --fetch-xml, and the repersist leaves the store file untouched;
    #   fails_when=reparse_cached_xml lets the ParseError escape unwrapped, drops the path or the --fetch-xml fix, or the store is replaced before the error;
    #   why_new=only the unreadable report JSON path was tested; a bad cached XML is a separate failure with its own message; seam=none
    def test_a_cached_xml_that_is_not_xml_stops_the_reparse_and_leaves_the_store_untouched(self) -> None:
        build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        before, stat = self.database.read_bytes(), self.database.stat()
        xml_path = self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml"
        xml_path.write_text("<html>maintenance", encoding="utf-8")
        with self.assertRaises(build.CachedReportError) as caught:
            build.reparse_cached_xml(self.output_dir, self.entries())
        self.assertIn(str(xml_path), str(caught.exception))
        self.assertIn("run --fetch-xml", str(caught.exception))
        with self.assertRaises(build.CachedReportError):
            build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        after = self.database.stat()
        self.assertEqual(before, self.database.read_bytes())
        self.assertEqual((stat.st_ino, stat.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    # Value: protects=a cached XML of another sitting, a non-protocol, without agenda items or short of a report's item stops the reparse before any change or marker;
    #   fails_when=check_xml_belongs_to_report drops one of its four checks, or the error is not turned into a CachedReportError naming the file;
    #   why_new=the ParseError test covers ill-formed XML; these well-formed files parse and would stamp the marker over a report holding the old rule; seam=none
    def test_a_cached_xml_that_is_not_this_sittings_protocol_stops_the_reparse_unmarked(self) -> None:
        build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        before, stat = self.database.read_bytes(), self.database.stat()
        xml_path = self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml"
        sitzungsverlauf = "<sitzungsverlauf>{}</sitzungsverlauf>"
        cases = {
            "another sitting": (FIXTURES / "speech-kinds-befragung-fragestunde.xml")
            .read_text(encoding="utf-8")
            .replace('wahlperiode="21" sitzung-nr="6"', 'wahlperiode="20" sitzung-nr="9"'),
            "not a protocol": "<html><body>Wartung</body></html>",
            "no agenda items": f'<dbtplenarprotokoll wahlperiode="21" sitzung-nr="6">{sitzungsverlauf.format("")}</dbtplenarprotokoll>',
            "an agenda item of the report missing": (
                '<dbtplenarprotokoll wahlperiode="21" sitzung-nr="6">'
                + sitzungsverlauf.format('<tagesordnungspunkt top-id="Tagesordnungspunkt 1"/>')
                + "</dbtplenarprotokoll>"
            ),
        }
        for name, xml in cases.items():
            with self.subTest(name):
                xml_path.write_text(xml, encoding="utf-8")
                entries = self.entries()
                with self.assertRaises(build.CachedReportError) as caught:
                    build.reparse_cached_xml(self.output_dir, entries)
                self.assertIn(str(xml_path), str(caught.exception))
                self.assertIn("21/6", str(caught.exception))
                report = entries[0]["report"]
                self.assertNotIn("speech_kinds_version", report["validation_summary"])
                self.assertEqual(report["agenda_items"][0]["xml_speakers"][0]["rede_id"], "OLD")
                self.assertEqual(report["agenda_items"][1]["xml_speakers"][0]["rede_id"], "OLDK")
                with self.assertRaises(build.CachedReportError):
                    build.repersist_cached_reports(
                        self.output_dir, self.database, build.load_cached_protocols(self.output_dir)
                    )
                after = self.database.stat()
                self.assertEqual(before, self.database.read_bytes())
                self.assertEqual((stat.st_ino, stat.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        with self.subTest("no agenda items, and the report holds none either"):
            # Nothing is missing then, so only the emptiness check stops a marker over nothing.
            bare = {"protocol": {"id": "5710", "dokumentnummer": "21/7", "datum": "2025-05-15"}, "agenda_items": []}
            (self.output_dir / "data" / "plenarprotokoll-21-7.json").write_text(json.dumps(bare), encoding="utf-8")
            (self.output_dir / "data" / "xml" / "plenarprotokoll-21-7.xml").write_text(
                f'<dbtplenarprotokoll wahlperiode="21" sitzung-nr="7">{sitzungsverlauf.format("")}</dbtplenarprotokoll>',
                encoding="utf-8",
            )
            entries = build.load_existing_detail_entries(self.output_dir, [{"dokumentnummer": "21/7"}])
            with self.assertRaises(build.CachedReportError) as caught:
                build.reparse_cached_xml(self.output_dir, entries)
            self.assertIn("plenarprotokoll-21-7.xml", str(caught.exception))
            self.assertNotIn("speech_kinds_version", entries[0]["report"].get("validation_summary") or {})

    # Value: protects=--fetch-xml refuses a well-formed download that is not the wanted sitting's Plenarprotokoll (maintenance page, other sitting): failed, not cached;
    #   fails_when=fetch_missing_xml checks only that the text parses, or not the root tag, Wahlperiode and Sitzungsnummer, so a wrong file becomes the cache;
    #   why_new=the ill-formed download test stops at ParseError; a well-formed wrong root is a separate branch of the same check; seam=none
    def test_a_well_formed_download_of_the_wrong_document_is_counted_failed_and_never_cached(self) -> None:
        xml_dir = self.output_dir / "data" / "xml"
        (xml_dir / "plenarprotokoll-21-6.xml").unlink()
        entries = [{"report": {"protocol": {"dokumentnummer": "21/6", "xml_url": "https://dserver.bundestag.de/6.xml"}}}]
        for name, text, said in (
            ("not a protocol", "<html><body>Wartung</body></html>", "it is not the Plenarprotokoll XML of 21/6"),
            ("another sitting", protocol_xml("21/7"), "it is the XML of 21/7, not of 21/6"),
            ("the right numbers on the wrong root", '<html wahlperiode="21" sitzung-nr="6"/>', "it is not the Plenarprotokoll XML of 21/6"),
        ):
            with self.subTest(name):
                stderr = io.StringIO()
                with mock.patch.object(build.dip, "fetch_text", return_value=text), contextlib.redirect_stderr(stderr):
                    self.assertEqual(build.fetch_missing_xml(self.output_dir, entries, pause=0), (0, 1))
                self.assertEqual(list(xml_dir.iterdir()), [])
                self.assertIn(f"warning: 21/6: {said}", stderr.getvalue())

    # Value: protects=--fetch-xml refuses a download that is not XML (an error page served with HTTP 200): counted failed, named by document number, nothing cached;
    #   fails_when=fetch_missing_xml stops parsing the text before writing, so an HTML page becomes the cached XML the next repersist trips over;
    #   why_new=the fetch tests only return valid XML or raise DipError; a 200 with a non-XML body is a separate branch; seam=none
    def test_a_download_that_is_not_xml_is_counted_failed_and_never_cached(self) -> None:
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").unlink()
        entries = [{"report": {"protocol": {"dokumentnummer": "21/6", "xml_url": "https://dserver.bundestag.de/6.xml"}}}]
        stderr = io.StringIO()
        with mock.patch.object(build.dip, "fetch_text", return_value="<html>maintenance"), contextlib.redirect_stderr(stderr):
            self.assertEqual(build.fetch_missing_xml(self.output_dir, entries, pause=0), (0, 1))
        self.assertEqual(list((self.output_dir / "data" / "xml").iterdir()), [])
        self.assertIn("warning: 21/6:", stderr.getvalue())

    def test_a_report_without_cached_xml_is_left_alone(self) -> None:
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-6.xml").unlink()
        entries = self.entries()
        self.assertEqual(build.reparse_cached_xml(self.output_dir, entries), 0)
        self.assertEqual(entries[0]["report"]["agenda_items"][0]["xml_speakers"][0]["rede_id"], "OLD")

    def _cache_listed_sitting(self) -> None:
        """21/7 cached before it was listed: its XML holds a role no rule maps, and
        the record of a later run lists it as excluded (D2)."""
        xml = (FIXTURES / "speech-kinds-befragung-fragestunde.xml").read_text(encoding="utf-8")
        xml = xml.replace('sitzung-nr="6"', 'sitzung-nr="7"').replace("Bundesminister des Innern", "Hofnarr")
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-7.xml").write_text(xml, encoding="utf-8")
        report = json.loads(json.dumps(self.report))
        report["protocol"] = {"id": "5710", "dokumentnummer": "21/7", "datum": "2025-05-15",
                              "xml_url": "https://dserver.bundestag.de/7.xml"}
        (self.output_dir / "data" / "plenarprotokoll-21-7.json").write_text(json.dumps(report), encoding="utf-8")
        record = {"exclusions": [{"document_number": "21/7", "date": "2025-05-15", "reason": "source_defect", "reason_detail": "test fixture",  # pregate-literal: SCHEMA_VERSION=21 the Wahlperiode of 21/7, not the schema
                                  "recorded_at": "2026-10-22T00:00:00Z"}]}
        (self.output_dir / "data" / sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME).write_text(json.dumps(record), encoding="utf-8")

    # Value (D2): protects=a sitting on the exclusion record stays out of the store when an
    # offline repersist re-reads the cache it was written to before it was listed;
    # fails_when=repersist re-parses every cached report, so the listed sitting's unmapped role
    # stops the run or its units reach the store; seam=repersist_cached_reports.
    def test_repersist_leaves_out_a_recorded_exclusion_cached_before_it_was_listed(self) -> None:
        self._cache_listed_sitting()
        entries, _ = build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        self.assertEqual([e["report"]["protocol"]["dokumentnummer"] for e in entries], ["21/6"])
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual([r[0] for r in conn.execute("SELECT DISTINCT protocol_id FROM speeches")], [
                conn.execute("SELECT id FROM protocols WHERE document_number = '21/6'").fetchone()[0]])
        finally:
            conn.close()

    # Value (D2): protects=--fetch-xml spends no download on a sitting the record excludes;
    # fails_when=the fetch reads every cached report; seam=main(--fetch-xml) with the fetch stubbed.
    def test_fetch_xml_skips_a_recorded_exclusion(self) -> None:
        self._cache_listed_sitting()
        (self.output_dir / "data" / "xml" / "plenarprotokoll-21-7.xml").unlink()
        stderr = io.StringIO()
        argv = ["build", "--fetch-xml", "--output-dir", str(self.output_dir)]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(
            build.dip, "fetch_text", return_value=protocol_xml("21/7")
        ) as fetch, contextlib.redirect_stderr(stderr):
            code = build.main()
        self.assertEqual(code, 0, stderr.getvalue())
        fetch.assert_not_called()
        self.assertFalse((self.output_dir / "data" / "xml" / "plenarprotokoll-21-7.xml").exists())

    def test_repersist_stores_reden_and_contributions_apart(self) -> None:
        build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM speeches").fetchone()[0], 2)
            kinds = dict(conn.execute("SELECT kind, COUNT(*) FROM contributions GROUP BY kind"))
            self.assertGreater(kinds["befragung_frage"], 0)
            self.assertGreater(kinds["fragestunde_antwort"], 0)
            # A Beitrag names its speaker like a Rede does: MdB row, Fraktion, Sprechrolle.
            row = conn.execute(
                "SELECT c.speaker_name, c.fraktion, c.sprechrolle, c.mp_id, c.rede_id, c.page FROM contributions c "
                "WHERE c.kind = 'befragung_antwort' ORDER BY c.sequence LIMIT 1"
            ).fetchone()
            self.assertEqual(row[0], "Alexander Dobrindt")
            self.assertEqual(row[2], "bundesregierung")
            self.assertIsNotNone(row[3])
            # A Fragestunde turn has neither a rede_id nor a page.
            turn = conn.execute(
                "SELECT rede_id, page, agenda_item_id FROM contributions WHERE kind = 'fragestunde_frage' LIMIT 1"
            ).fetchone()
            self.assertEqual((turn[0], turn[1]), (None, None))
            self.assertIsNotNone(turn[2])
        finally:
            conn.close()


class RepersistTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.output_dir = Path(self._tmp.name) / "site"
        (self.output_dir / "data").mkdir(parents=True)
        (self.output_dir / "protocols").mkdir()
        self.database = self.output_dir / "data" / "open-parlament.sqlite"
        for fixture, slug in (("report.json", "20-999"), ("demo-report-21-84.json", "21-84")):
            report = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
            report.setdefault("validation_summary", {})["speech_kinds_version"] = speech_kinds.VERSION
            report.setdefault("validation_summary", {})["cut_rule_version"] = protocol_cut.CUT_RULE_VERSION
            report.setdefault("validation_summary", {}).setdefault("protocol_cut", None)
            _support.stamp_reviewed(report)
            (self.output_dir / "data" / f"plenarprotokoll-{slug}.json").write_text(
                json.dumps(report), encoding="utf-8"
            )

    def protocols(self) -> list[dict]:
        return build.load_cached_protocols(self.output_dir)

    def repersist(self, **kwargs):
        return build.repersist_cached_reports(self.output_dir, self.database, self.protocols(), **kwargs)

    def count(self, table: str) -> int:
        conn = sqlite3.connect(self.database)
        try:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        finally:
            conn.close()

    def test_every_cached_report_lands_in_a_fresh_store(self) -> None:
        entries, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        self.assertEqual(len(entries), 2)
        self.assertEqual(self.count("protocols"), 2)
        # Rows of a protocol that is no longer cached do not survive a re-persist.
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("INSERT INTO protocols(id, document_number, created_at, updated_at) VALUES ('x', '99/1', 't', 't')")
            conn.commit()
        finally:
            conn.close()
        before = sha(self.database)
        with self.assertRaisesRegex(build.DatabaseRebuildError, "Missing cached evidence"):
            self.repersist()
        self.assertEqual(before, sha(self.database))
        self.assertEqual(self.count("protocols"), 3)

    # Value (D2): protects=a reviewed exclusion of a sitting that is already stored drops it from
    # the store instead of stopping the rebuild (and every later replay, since the record is
    # durable) as missing cached evidence, while an unlisted stored sitting without its report
    # still stops it; fails_when=the retention check ignores the exclusion record;
    # seam=repersist_cached_reports on a real store.
    def test_a_recorded_exclusion_of_a_stored_sitting_leaves_the_store(self) -> None:
        self.repersist()
        self.assertEqual(self.count("protocols"), 2)
        record = {"exclusions": [{"document_number": "21/84", "date": "2025-01-01", "reason": "source_defect", "reason_detail": "test fixture",  # pregate-literal: SCHEMA_VERSION=21 the Wahlperiode of 21/84, not the schema
                                  "recorded_at": "2026-11-01T00:00:00Z"}]}  # pregate-literal: SCHEMA_VERSION=11 a recorded_at date (2026-11-01), not the schema
        (self.output_dir / "data" / sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME).write_text(json.dumps(record), encoding="utf-8")
        entries, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        self.assertEqual([e["report"]["protocol"]["dokumentnummer"] for e in entries], ["20/999"])
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual([r[0] for r in conn.execute("SELECT document_number FROM protocols")], ["20/999"])
            conn.execute("INSERT INTO protocols(id, document_number, created_at, updated_at) VALUES ('x', '99/1', 't', 't')")
            conn.commit()
        finally:
            conn.close()
        before = sha(self.database)
        with self.assertRaisesRegex(build.DatabaseRebuildError, r"Missing cached evidence for protocols \['x'\]"):
            self.repersist()
        self.assertEqual(before, sha(self.database))

    # Value: protects=an exclusion saved while a repersist re-reads the cached XML waits for the next one: the store never holds
    #   a sitting beside its own exclusion; fails_when=the record is read again for the rebuild after the reports were chosen;
    #   why_new=Codex review of 7b809e51; seam=repersist_cached_reports on a real store
    def test_an_exclusion_saved_during_a_repersist_waits_for_the_next_one(self) -> None:
        record = {"exclusions": [{"document_number": "21/84", "date": "2025-01-01", "reason": "source_defect", "reason_detail": "test fixture"}]}  # pregate-literal: SCHEMA_VERSION=21 the Wahlperiode of 21/84, not the schema
        reparse = build.reparse_cached_xml

        def edited_meanwhile(*args, **kwargs):
            (self.output_dir / "data" / sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME).write_text(json.dumps(record), encoding="utf-8")
            return reparse(*args, **kwargs)

        with mock.patch.object(build, "reparse_cached_xml", side_effect=edited_meanwhile):
            self.repersist()
        self.assertEqual((self.count("protocols"), self.count("coverage_exclusions")), (2, 0))
        self.repersist()
        self.assertEqual((self.count("protocols"), self.count("coverage_exclusions")), (1, 1))

    def test_the_roster_rows_are_preserved(self) -> None:
        conn = pulse_store.connect(self.database)
        try:
            pulse_store.initialize(conn)
            now = pulse_store.utc_now()
            with conn:
                pulse_store.upsert_mp(
                    conn,
                    now=now,
                    display_name="Ada Lovelace",
                    party_id=pulse_store.upsert_party(conn, "SPD", now),
                    identity_key="dip:ada",
                    occurrence_id="fixture:dip:ada",
                    dip_person_id="ada",
                    is_mdb=True,
                )
        finally:
            conn.close()
        self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mps WHERE identity_key = 'dip:ada' AND is_mdb = 1").fetchone()[0], 1)
        finally:
            conn.close()

    # Value: protects=a replay binds every source occurrence it persists (preserved roster row, sampled person, roll-call member) to its person; fails_when=any of those three paths stops passing its occurrence key so a roster/vote correction or sticky rebind has nothing to attach to; why_new=the staged-roster test covers only the online ingest path, the others were never asserted; seam=none
    def test_a_replay_binds_roster_sampled_and_roll_call_occurrences(self) -> None:
        conn = pulse_store.connect(self.database)
        try:
            pulse_store.initialize(conn)
            now = pulse_store.utc_now()
            with conn:  # a roster row from an earlier build, seeded without a binding
                pulse_store.upsert_mp(
                    conn, now=now, display_name="Ada Lovelace", party_id=pulse_store.upsert_party(conn, "SPD", now),
                    identity_key="dip:ada",
                    occurrence_id="fixture:dip:ada", dip_person_id="ada", is_mdb=True,
                )
        finally:
            conn.close()
        self.repersist()
        conn = pulse_store.connect(self.database)
        try:
            bound = {row["id"] for row in conn.execute("SELECT id FROM person_bindings")}
            members = conn.execute(
                "SELECT vm.vote_id, m.display_name, p.name AS party FROM vote_members vm "
                "JOIN mps m ON m.id = vm.mp_id JOIN parties p ON p.id = vm.party_id"
            ).fetchall()
        finally:
            conn.close()
        self.assertIn(roster_occurrence_id("ada"), bound)  # preserved by the replay
        self.assertIn(roster_occurrence_id("dip-ada"), bound)  # sampled_people of the fixture report
        self.assertEqual(len(members), 2)
        for member in members:
            self.assertIn(vote_member_occurrence_id(member["vote_id"], member["display_name"], member["party"]), bound)

    # Value: protects=each source's occurrence key is built from the canonical source value, case by case: a sampled DIP person id " 07 ", a preserved roster id stored as " 08 " and a roll-call member listed under a faction spelling ("Grüne") give the keys of "7", "8" and the Zusammenschluss name; fails_when=a call site builds its key from the raw id or faction, so one person gets a second occurrence when a source changes its spelling; why_new=A.2 test follow-ups: table-driven occurrence-id cases for vote members, sampled people and the preserved roster; seam=none
    def test_occurrence_keys_use_the_canonical_source_values(self) -> None:
        conn = pulse_store.connect(self.database)
        try:
            pulse_store.initialize(conn)
            now = pulse_store.utc_now()
            with conn:
                pulse_store.upsert_mp(conn, now=now, display_name="Bea Roster", party_id=pulse_store.upsert_party(conn, "SPD", now),
                                      identity_key="dip:8",
                                      occurrence_id="fixture:dip:8", dip_person_id="8", is_mdb=True)
                conn.execute("UPDATE mps SET dip_person_id = ' 08 ' WHERE identity_key = 'dip:8'")
        finally:
            conn.close()
        path = self.output_dir / "data" / "plenarprotokoll-20-999.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["sampled_people"][0]["id"] = " 07 "
        member = report["agenda_items"][0]["votes"][0]["members"][0]
        member["faction"] = "Grüne"
        path.write_text(json.dumps(report), encoding="utf-8")
        self.repersist()
        conn = pulse_store.connect(self.database)
        try:
            bound = {row["id"] for row in conn.execute("SELECT id FROM person_bindings")}
            (vote_id,) = conn.execute("SELECT DISTINCT vm.vote_id FROM vote_members vm JOIN mps m ON m.id = vm.mp_id WHERE m.display_name = ?",
                                      (member["name"],)).fetchone()
        finally:
            conn.close()
        cases = {
            "sampled person ' 07 '": stable_key("roster", "7"),
            "preserved roster ' 08 '": stable_key("roster", "8"),
            "roll-call member under 'Grüne'": vote_member_occurrence_id(vote_id, member["name"], "BÜNDNIS 90/DIE GRÜNEN"),
        }
        for label, key in cases.items():
            with self.subTest(label):
                self.assertIn(key, bound)
        self.assertNotIn(vote_member_occurrence_id(vote_id, member["name"], "Grüne"), bound)

    # Value: protects=the replay judges completeness against the cached sitting catalog the build wrote; fails_when=repersist_cached_reports stops passing the catalog so no period is ever complete and the replay publishes no Fakten; why_new=the staged-rebuild test spies the engine call but nothing exercised the repersist caller that loads the file; seam=none
    def test_the_replay_hands_the_cached_catalog_to_the_facts_engine(self) -> None:
        (self.output_dir / "data" / facts.CATALOG_FILENAME).write_text(
            json.dumps({"authoritative": True, "fetched_at": "2026-03-05T06:00:00Z",
                        "protocols": [{"id": "s84", "dokumentnummer": "21/84", "datum": "2026-03-04"}]}),
            encoding="utf-8",
        )
        with mock.patch.object(facts, "compute_and_store", wraps=facts.compute_and_store) as engine:
            self.repersist()
        catalog = engine.call_args.kwargs["catalog"]
        self.assertIsNotNone(catalog)
        self.assertTrue(catalog.authoritative)
        self.assertEqual([sitting["document_number"] for sitting in catalog.sittings], ["21/84"])

    def test_malformed_cached_json_aborts_and_leaves_the_store_alone(self) -> None:
        self.repersist()
        before = sha(self.database)
        (self.output_dir / "data" / "plenarprotokoll-21-99.json").write_text("{not json", encoding="utf-8")
        with self.assertRaises(build.CachedReportError) as caught:
            self.repersist()
        self.assertIn("plenarprotokoll-21-99.json", str(caught.exception))
        self.assertEqual(before, sha(self.database))
        self.assertEqual(list(build.registry.private_dir(self.database).glob(f"{self.database.name}.*.tmp*")), [])

    def test_non_object_cached_json_aborts_and_leaves_the_store_alone(self) -> None:
        self.repersist()
        before = sha(self.database)
        (self.output_dir / "data" / "plenarprotokoll-21-99.json").write_text("[]", encoding="utf-8")
        with self.assertRaises(build.CachedReportError) as caught:
            self.repersist()
        self.assertIn("top-level JSON value is not an object", str(caught.exception))
        self.assertEqual(before, sha(self.database))
        self.assertEqual(list(build.registry.private_dir(self.database).glob(f"{self.database.name}.*.tmp*")), [])

    def test_null_agenda_items_with_current_rules_and_no_xml_leaves_the_store_alone(self) -> None:
        self.repersist()
        before = sha(self.database)
        report_path = self.output_dir / "data" / "plenarprotokoll-21-84.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["agenda_items"] = None
        report_path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaises(build.CachedReportError) as caught:
            self.repersist()
        self.assertIn("agenda_items must contain objects", str(caught.exception))
        self.assertEqual(before, sha(self.database))
        self.assertEqual(list(build.registry.private_dir(self.database).glob(f"{self.database.name}.*.tmp*")), [])

    def test_a_report_that_fails_to_persist_leaves_an_old_schema_store_byte_identical(self) -> None:
        # An older schema: a column the current initialize() would add is
        # missing. The source must be read as it is, not migrated, so even a
        # failed run cannot change its bytes.
        conn = pulse_store.connect(self.database)
        try:
            pulse_store.initialize(conn)
            conn.execute("ALTER TABLE mps DROP COLUMN person_roles_json")
            conn.commit()
        finally:
            conn.close()
        before = sha(self.database)
        real = pulse_store.persist_report

        def failing(store, report, *args):
            if (report.get("protocol") or {}).get("dokumentnummer") == "21/84":
                raise ValueError("boom")
            return real(store, report, *args)

        with mock.patch.object(pulse_store, "persist_report", side_effect=failing):
            with self.assertRaises(build.DatabaseRebuildError) as caught:
                self.repersist()
        self.assertIn("21/84", str(caught.exception))
        self.assertIn("boom", str(caught.exception))
        self.assertEqual(before, sha(self.database))
        self.assertNotIn("person_roles_json", self.columns("mps"))
        self.assertEqual(list(build.registry.private_dir(self.database).glob(f"{self.database.name}.*.tmp*")), [])

    def columns(self, table: str) -> set[str]:
        conn = sqlite3.connect(self.database)
        try:
            return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        finally:
            conn.close()

    def test_a_second_run_with_a_different_clock_keeps_the_file(self) -> None:
        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        stat = self.database.stat()
        before = sha(self.database)
        with mock.patch.object(pulse_store, "utc_now", return_value="2099-01-01T00:00:00Z"):
            _, rebuilt = self.repersist()
        self.assertFalse(rebuilt.replaced)
        after = self.database.stat()
        self.assertEqual((stat.st_ino, stat.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertEqual(before, sha(self.database))

    # Value: protects=the unchanged-replay check compares content, not insert order: two stores holding the same rows in another order (with and without a primary key) have equal digests, and a renamed column does not; fails_when=_content_digests reads rows unordered or leaves the column names out of a table's digest; why_new=A.2 test follow-ups: every replay test rebuilt the same input in the same order; seam=none
    def test_content_digests_ignore_insert_order_but_see_column_names(self) -> None:
        def store(name: str, rows: list[tuple[str, str]], column: str = "v") -> Path:
            path = self.output_dir / name
            conn = sqlite3.connect(path)
            try:
                conn.execute(f"CREATE TABLE keyed (id TEXT PRIMARY KEY, {column} TEXT)")
                conn.execute("CREATE TABLE unkeyed (a TEXT, b TEXT)")
                conn.executemany("INSERT OR IGNORE INTO keyed VALUES (?, ?)", rows)
                conn.executemany("INSERT INTO unkeyed VALUES (?, ?)", rows)
                conn.commit()
            finally:
                conn.close()
            return path

        rows = [("b", "2"), ("a", "1"), ("c", "3")]
        forward = build._content_digests(store("forward.sqlite", rows))
        self.assertIsNotNone(forward)
        self.assertEqual(forward, build._content_digests(store("reversed.sqlite", list(reversed(rows)))))
        renamed = build._content_digests(store("renamed.sqlite", rows, column="w"))
        self.assertNotEqual(forward["keyed"], renamed["keyed"])
        self.assertEqual(forward["unkeyed"], renamed["unkeyed"])
        # The rows are summed, not sorted: a changed, deleted or repeated row
        # still changes the digest, and so do values swapped between rows.
        for label, changed in (("changed", [("b", "2"), ("a", "9"), ("c", "3")]), ("deleted", rows[:2]),
                               ("duplicated", rows + rows[:1]), ("swapped", [("a", "2"), ("b", "1"), ("c", "3")])):
            with self.subTest(label):
                self.assertNotEqual(forward["unkeyed"], build._content_digests(store(f"{label}.sqlite", changed))["unkeyed"])
        # A pair of equal rows does not cancel out (as it would in an XOR).
        twice_a = build._content_digests(store("twice-a.sqlite", [("a", "1"), ("a", "1"), ("b", "2")]))
        twice_c = build._content_digests(store("twice-c.sqlite", [("c", "3"), ("c", "3"), ("b", "2")]))
        self.assertNotEqual(twice_a["unkeyed"], twice_c["unkeyed"])

    # Value: protects=the "sqlite_schema" digest reads the CREATE text as a set: a store whose tables and index were created in another order has an equal digest, and one with an extra index does not; fails_when=_content_digests hashes the CREATE rows in sqlite_schema's rowid order (drops the sort), so a store whose DDL matches the rebuild's is replaced only because its tables were created in another order; why_new=every DDL test compares a store against a rebuild that creates its tables in the same order; seam=none; no_claim=trigger DDL (no current schema defines a trigger)
    def test_the_schema_digest_ignores_creation_order_but_sees_an_index(self) -> None:
        statements = ["CREATE TABLE keyed (id TEXT PRIMARY KEY, v TEXT)", "CREATE TABLE unkeyed (a TEXT, b TEXT)",
                      "CREATE INDEX idx_unkeyed_a ON unkeyed (a)"]

        def store(name: str, ddl: list[str]) -> Path:
            path = self.output_dir / name
            conn = sqlite3.connect(path)
            try:
                for statement in ddl:
                    conn.execute(statement)
                conn.commit()
            finally:
                conn.close()
            return path

        forward = build._content_digests(store("schema-forward.sqlite", statements))
        self.assertIsNotNone(forward)
        reordered = [statements[1], statements[2], statements[0]]
        self.assertEqual(forward, build._content_digests(store("schema-reordered.sqlite", reordered)))
        indexed = build._content_digests(
            store("schema-indexed.sqlite", statements + ["CREATE INDEX idx_keyed_v ON keyed (v)"]))
        self.assertNotEqual(forward["sqlite_schema"], indexed["sqlite_schema"])
        self.assertEqual({k: v for k, v in forward.items() if k != "sqlite_schema"},
                         {k: v for k, v in indexed.items() if k != "sqlite_schema"})

    def schema_sql(self, name: str) -> str | None:
        conn = sqlite3.connect(self.database)
        try:
            row = conn.execute("SELECT sql FROM sqlite_schema WHERE name = ?", (name,)).fetchone()
            return row[0] if row else None
        finally:
            conn.close()

    # Value: protects=a constraint the code relies on reaches the store a --repersist keeps: a store whose rows equal the rebuild's but whose withheld_units lacks the would_be CHECK is replaced, and the replacement carries the CHECK; fails_when=_content_digests leaves the DDL out, so keep_if_unchanged keeps the store without the CHECK; why_new=TODOS.md "--repersist keeps a store across a DDL-only change"; seam=none
    def test_a_store_lacking_a_check_is_replaced(self) -> None:
        self.repersist()
        sql = self.schema_sql("withheld_units")
        stripped = re.sub(r" CHECK \(would_be IN \([^)]*\)\)", "", sql)
        self.assertNotEqual(sql, stripped)
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("PRAGMA writable_schema = ON")
            conn.execute("UPDATE sqlite_schema SET sql = ? WHERE name = 'withheld_units'", (stripped,))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(stripped, self.schema_sql("withheld_units"))
        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        self.assertEqual(sql, self.schema_sql("withheld_units"))

    # Value: protects=a new index reaches the store a --repersist keeps; fails_when=_content_digests leaves index DDL out; why_new=TODOS.md "--repersist keeps a store across a DDL-only change"; seam=none
    def test_a_store_lacking_an_index_is_replaced(self) -> None:
        self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("DROP INDEX idx_mps_person")
            conn.commit()
        finally:
            conn.close()
        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        self.assertIsNotNone(self.schema_sql("idx_mps_person"))

    # Value: protects=the DDL replace on its own: a store an older build migrated with ALTER TABLE ADD COLUMN, whose column list and rows equal a fresh store's (only the CREATE text differs), is replaced once, then kept, not replaced on every run; fails_when=the "sqlite_schema" digest is left out of _content_digests (the first half) or sees something that differs between two fresh rebuilds of the same input (the second); why_new=TODOS.md "--repersist keeps a store across a DDL-only change"; seam=none
    def test_an_alter_migrated_store_is_replaced_once_then_kept(self) -> None:
        self.repersist()
        fresh = build._content_digests(self.database)
        # mps.is_mdb is the last column before the timestamps: dropping it and
        # letting initialize() ALTER it back puts it after updated_at, which the
        # per-table digest leaves out, so only the CREATE text differs.
        conn = pulse_store.connect(self.database)
        try:
            saved = conn.execute("SELECT id, is_mdb FROM mps").fetchall()
            conn.execute("ALTER TABLE mps DROP COLUMN is_mdb")
            pulse_store.initialize(conn)
            conn.executemany("UPDATE mps SET is_mdb = ? WHERE id = ?", [(is_mdb, mp_id) for mp_id, is_mdb in saved])
            conn.commit()
        finally:
            conn.close()
        self.assertTrue(self.schema_sql("mps").rstrip().endswith("is_mdb INTEGER NOT NULL DEFAULT 0)"))
        migrated = build._content_digests(self.database)
        self.assertNotEqual(fresh["sqlite_schema"], migrated["sqlite_schema"])
        self.assertEqual({k: v for k, v in fresh.items() if k != "sqlite_schema"},
                         {k: v for k, v in migrated.items() if k != "sqlite_schema"})
        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        _, rebuilt = self.repersist()
        self.assertFalse(rebuilt.replaced)

    def digest_store(self, name: str, *statements: str) -> Path:
        path = self.output_dir / name
        conn = sqlite3.connect(path)
        try:
            conn.execute("CREATE TABLE keyed (id TEXT PRIMARY KEY, v TEXT)")
            for statement in statements:
                conn.execute(statement)
            conn.commit()
        finally:
            conn.close()
        return path

    # Value: protects=a table whose name only looks like SQLite's reserved prefix (sqliteXguard: LIKE reads the underscore of 'sqlite_%' as a wildcard) counts in the store digest, its CREATE text and its rows alike; fails_when=_content_digests filters with NOT LIKE 'sqlite_%'; why_new=TODOS.md "The store digest's DDL entry" item 1; seam=none; no_claim=a table SQLite itself reserves (persist cannot create one)
    def test_content_digests_see_a_table_named_like_the_sqlite_prefix(self) -> None:
        plain = build._content_digests(self.digest_store("plain.sqlite"))
        guard = build._content_digests(self.digest_store("guard.sqlite", "CREATE TABLE sqliteXguard (a TEXT)"))
        other = build._content_digests(self.digest_store(
            "guard-row.sqlite", "CREATE TABLE sqliteXguard (a TEXT)", "INSERT INTO sqliteXguard VALUES ('x')"))
        self.assertIn("sqliteXguard", guard)
        self.assertNotEqual(plain["sqlite_schema"], guard["sqlite_schema"])
        self.assertNotEqual(guard["sqliteXguard"], other["sqliteXguard"])

    # Value: protects=a changed, missing or extra view counts in the store digest, so a --repersist replaces a store whose view differs from the rebuild's; fails_when=_content_digests leaves 'view' out of the schema query; why_new=TODOS.md "The store digest's DDL entry" item 2; seam=none
    def test_content_digests_see_a_view(self) -> None:
        none = build._content_digests(self.digest_store("no-view.sqlite"))
        view = build._content_digests(self.digest_store("view.sqlite", "CREATE VIEW v_keyed AS SELECT id FROM keyed"))
        changed = build._content_digests(self.digest_store("view-changed.sqlite", "CREATE VIEW v_keyed AS SELECT v FROM keyed"))
        self.assertNotEqual(none["sqlite_schema"], view["sqlite_schema"])
        self.assertNotEqual(view["sqlite_schema"], changed["sqlite_schema"])

    # Value: protects=SQLite's own tables (sqlite_stat1 after ANALYZE) stay out of the store digest and iter_tables under the new substr prefix test; fails_when=the prefix test stops matching (e.g. substr(name, 0, 7)), so ANALYZE alone changes the digest; why_new=the branch's tests cover only names that must count, none that must not; seam=none; no_claim=sqlite_sequence (persist uses no AUTOINCREMENT)
    def test_sqlite_own_tables_stay_out_of_the_digest_and_iter_tables(self) -> None:
        plain = build._content_digests(self.digest_store("plain.sqlite", "INSERT INTO keyed VALUES ('a', 'b')"))
        path = self.digest_store("analyzed.sqlite", "INSERT INTO keyed VALUES ('a', 'b')", "ANALYZE")
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        try:
            self.assertEqual(conn.execute("SELECT count(*) FROM sqlite_master WHERE name = 'sqlite_stat1'").fetchone()[0], 1)
            self.assertEqual([table["name"] for table in data_export.iter_tables(conn)], ["keyed"])
        finally:
            conn.close()
        self.assertEqual(build._content_digests(path), plain)

    # Value: protects=a --repersist still keeps a store whose rows and DDL equal the rebuild's when the SQLite library predates 3.33 and has no sqlite_schema alias (the digest reads sqlite_master); fails_when=_content_digests reads sqlite_schema, so on that SQLite it returns None and every --repersist replaces the store; why_new=TODOS.md "The store digest's DDL entry" item 3; seam=a read-only connection that refuses the name sqlite_schema; no_claim=iter_tables and the export hash (the export refuses SQLite older than 3.35 first)
    def test_a_store_is_kept_on_a_sqlite_without_the_sqlite_schema_alias(self) -> None:
        class Pre333(sqlite3.Connection):
            def execute(self, sql, *args):
                if "sqlite_schema" in sql:
                    raise sqlite3.OperationalError("no such table: sqlite_schema")
                return super().execute(sql, *args)

        def open_old(path: Path) -> sqlite3.Connection:
            return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, factory=Pre333)

        self.repersist()
        with mock.patch.object(build.sqlite_open, "open_readonly", open_old):
            _, rebuilt = self.repersist()
        self.assertFalse(rebuilt.replaced)

    def test_a_content_change_replaces_the_file(self) -> None:
        self.repersist()
        path = self.output_dir / "data" / "plenarprotokoll-21-84.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["protocol"]["titel"] = "Ein anderer Titel"
        path.write_text(json.dumps(report), encoding="utf-8")
        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)

    def run_main(self, *extra: str, offline: bool = True) -> tuple[int, str]:
        argv = ["build", *(["--offline"] if offline else []), "--output-dir", str(self.output_dir), *extra]
        err = io.StringIO()
        # What follows the re-persist (Daten export, page rendering) is not under
        # test here, and the fixture MPs carry profile URLs the renderer refuses.
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(err), contextlib.redirect_stdout(
            io.StringIO()
        ), mock.patch.object(build, "run_data_pipeline", return_value=(None, None, [], None)) as pipeline, mock.patch.object(
            build, "render_site", return_value=self.output_dir / "index.html"
        ) as render:
            code = build.main()
        self.pipeline = pipeline
        self.render = render
        return code, err.getvalue()

    # Value: protects=an --offline --repersist build never reaches DIP for Vorgänge and still says how the Politikfelder came out; fails_when=the offline path calls refresh_vorgang_cache, or prints no Politikfeld line, so a cache miss (not_fetched) passes unseen; why_new=no test covered the offline side of the fetch; seam=none
    def test_an_offline_repersist_fetches_nothing_and_logs_the_politikfeld_sources(self) -> None:
        with mock.patch.object(build, "refresh_vorgang_cache") as refresh:
            code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        refresh.assert_not_called()
        self.assertIn("politikfelder: TOPs:", err)
        self.assertIn("politikfelder: Abstimmungen:", err)
        self.assertIn("not_fetched", err)  # no cache in this fixture: every tag is a cache miss, and the build says so
        self.assertIn("Fix: run an online update.", err)

    # Value: protects=an --offline --repersist build fills the type of a Drucksache only the XML names from the lists staged in data/dip-bulk; fails_when=repersist_cached_reports drops dip_bulk_dir, which means "no fill asked for", so nothing warns; why_new=every test of the fill called the rebuild itself; seam=main to SQL
    def test_an_offline_repersist_fills_drucksachen_from_the_staged_lists(self) -> None:
        path = self.output_dir / "data" / "plenarprotokoll-20-999.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["agenda_items"][0]["xml_drucksachen"] = [{"dokumentnummer": "20/7", "url": None}]
        path.write_text(json.dumps(report), encoding="utf-8")
        _support.stage_drucksache(self.output_dir, "20/7", "Antrag")
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        with contextlib.closing(sqlite3.connect(self.database)) as conn:
            self.assertEqual(conn.execute("SELECT document_type FROM documents WHERE document_number = '20/7'").fetchall(), [("Antrag",)])

    # Value: protects=an --offline --repersist build runs the C1 seat cross-check on the store it
    #   just rebuilt and writes its report into the private directory; fails_when=main stops calling
    #   log_seat_crosscheck, or calls it before the rebuild, so the report describes the old store;
    #   why_new=C1 step 5 wires the cross-check; seam=main with read_cached_stammdaten patched
    def test_an_offline_repersist_writes_the_seat_crosscheck(self) -> None:
        with mock.patch.object(build, "read_cached_stammdaten", return_value=cached(stammdaten_wp21())):
            code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        self.assertIn("stammdaten: cross-check of ", err)
        report = json.loads(stammdaten.crosscheck_path(self.database).read_text(encoding="utf-8"))
        self.assertEqual(report["sha256"], "ab" * 32)

    # Value: protects=a plain --offline render with an unreadable cached MdB-Stammdaten file stops with exit 1 and
    #   names the file before any page is rendered; fails_when=main drops the DatabaseRebuildError handler (a
    #   traceback) or renders the pages with panels the store disagrees with; why_new=E4 added this branch to main;
    #   seam=main with read_cached_stammdaten raising
    def test_an_offline_render_with_an_unreadable_stammdaten_file_stops(self) -> None:
        with mock.patch.object(build, "read_cached_stammdaten", side_effect=derive.StammdatenError("kaputt")):
            code, err = self.run_main()
        self.assertEqual(code, 1, err)
        self.assertIn("ERROR [cached input]: The cached MdB-Stammdaten cannot be read: kaputt", err)
        # Removing the file and re-running a plain --offline would leave the panels and the store filing
        # Stimmen from different files (TODOS E4 /gstack-review item 3): the fix names the rebuild.
        self.assertIn("--offline --repersist --without-stammdaten", err)
        self.assertNotIn("remove it, then re-run", err)
        self.render.assert_not_called()

    # Value: protects=--offline --repersist over a store built with a MdB-Stammdaten file, with no file cached,
    #   exits 1 naming --without-stammdaten and leaves the store's bytes; with the flag it rebuilds without the
    #   Stand (TODOS E4 deferred item 1); fails_when=main does not pass the flag, or the refusal escapes as a
    #   traceback; why_new=item 1; seam=main with read_cached_stammdaten patched
    def test_a_repersist_without_the_file_over_a_store_built_with_it_needs_the_flag(self) -> None:
        with mock.patch.object(build, "read_cached_stammdaten", return_value=cached(stammdaten_wp21())):
            code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        before = self.database.read_bytes()
        with mock.patch.object(build, "read_cached_stammdaten", return_value=None):
            code, err = self.run_main("--repersist")
            self.assertEqual(code, 1, err)
            self.assertIn("--without-stammdaten", err)
            self.assertIn("ab" * 6, err)
            self.assertEqual(self.database.read_bytes(), before)
            code, err = self.run_main("--repersist", "--without-stammdaten")
        self.assertEqual(code, 0, err)
        conn = sqlite3.connect(self.database)
        try:
            self.assertIsNone(conn.execute("SELECT stand FROM mdb_stammdaten_stand").fetchone())
        finally:
            conn.close()

    # Value: protects=--without-stammdaten and --enrich mdb-stammdaten contradict each other and are refused with
    #   exit 2 before anything runs; fails_when=the pair is accepted and the fetched file is used against the
    #   operator's intent, or silently ignored; why_new=item 1; seam=main
    def test_without_stammdaten_and_enrich_mdb_stammdaten_are_refused_together(self) -> None:
        before = self.database.read_bytes() if self.database.exists() else None
        code, err = self.run_main("--without-stammdaten", "--enrich", "mdb-stammdaten", offline=False)
        self.assertEqual(code, 2, err)
        self.assertIn("--without-stammdaten", err)
        self.assertEqual(self.database.read_bytes() if self.database.exists() else None, before)

    # Value: protects=an operator who adds --without-stammdaten to a plain --offline render, which rebuilds no store,
    #   hears that the flag does nothing there; fails_when=it is accepted and ignored (checklist class 9);
    #   why_new=TODOS E4 /gstack-review item 11; seam=main
    def test_without_stammdaten_is_refused_where_no_store_is_rebuilt(self) -> None:
        code, err = self.run_main("--without-stammdaten")
        self.assertEqual(code, 2, err)
        self.assertIn("--offline renders the store as it is", err)
        self.assertIn("--repersist", err)
        self.render.assert_not_called()

    # Value: protects=a plain --offline render refuses, before any page is rendered, when the cached
    #   MdB-Stammdaten file is not the one the store was built with (another sha256, no file for a store built
    #   with one, a file for a store built without), and names --offline --repersist; the matching file and
    #   no file on either side render; fails_when=the render files the panels from the file on disk while the
    #   store holds the moves of the file it was built with (a refresh swapped the cache and the rebuild then
    #   failed); why_new=TODOS E4 /gstack-review item 3; seam=main with read_cached_stammdaten patched
    def test_an_offline_render_refuses_a_stammdaten_file_the_store_was_not_built_with(self) -> None:
        built_with = cached(stammdaten_wp21())
        other = stammdaten.Stammdaten(records=built_with.records, stand=built_with.stand, sha256="cd" * 32)
        with mock.patch.object(build, "read_cached_stammdaten", return_value=built_with):
            code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        for label, on_disk, refused in (("same file", built_with, False), ("other file", other, True),
                                        ("no file", None, True)):
            with self.subTest(label), mock.patch.object(build, "read_cached_stammdaten", return_value=on_disk):
                code, err = self.run_main()
                if refused:
                    self.assertEqual(code, 1, err)
                    self.assertIn("ERROR [cached input]:", err)
                    self.assertIn("ab" * 6, err)
                    self.assertIn("Fix: run --offline --repersist", err)
                    if on_disk is None:  # the rebuild without the file needs the flag (E4 item 1)
                        self.assertIn("--offline --repersist --without-stammdaten", err)
                    self.render.assert_not_called()
                else:
                    self.assertEqual(code, 0, err)
                    self.render.assert_called_once()
        with mock.patch.object(build, "read_cached_stammdaten", return_value=None):
            code, err = self.run_main("--repersist", "--without-stammdaten")
        self.assertEqual(code, 0, err)
        for label, on_disk, refused in (("file for a store built without", built_with, True), ("none on either side", None, False)):
            with self.subTest(label), mock.patch.object(build, "read_cached_stammdaten", return_value=on_disk):
                code, err = self.run_main()
                self.assertEqual(code, 1 if refused else 0, err)
                if refused:
                    self.assertIn("Fix: run --offline --repersist", err)
                    self.render.assert_not_called()

    # Value: protects=a store the offline Stammdaten check cannot query (mdb_stammdaten_stand missing) stops the
    #   render with the rebuild pointer, not a bare "cannot be read"; fails_when=the message loses the
    #   --offline --repersist remedy; why_new=TODOS C1 deferred item 40; seam=build.stammdaten_store_mismatch
    def test_a_store_without_the_stammdaten_stand_table_names_the_rebuild(self) -> None:
        with mock.patch.object(build, "read_cached_stammdaten", return_value=None):
            code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("DROP TABLE mdb_stammdaten_stand")
            conn.commit()
        finally:
            conn.close()
        message = build.stammdaten_store_mismatch(self.database, None)
        self.assertIn("cannot be read", message)
        self.assertIn("Fix: run --offline --repersist", message)

    # Value: protects=the Vorgang cache file in the site directory is loaded by main and its Sachgebiete reach the store on --offline --repersist; fails_when=main stops loading or passing the cache, so every tag silently becomes not_fetched; why_new=other tests hand the cache to persist_report directly or have none; seam=none
    def test_an_offline_repersist_reads_the_cache_file_and_stores_sachgebiet_tags(self) -> None:
        cache = {
            "version": 1,
            "vorgaenge": {"vorgang-1": {"sachgebiet": ["Verkehr"]}, "fixture-procedure-21-6354": {"sachgebiet": ["Gesundheit"]}},
            "dokumentnummern": {},
        }
        (self.output_dir / "data" / "dip-vorgang-cache.json").write_text(json.dumps(cache), encoding="utf-8")
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        conn = sqlite3.connect(self.database)
        try:
            tags = dict(conn.execute("SELECT politikfeld, source FROM agenda_item_politikfelder WHERE politikfeld != 'untagged'"))
            sachgebiet = {r[0] for r in conn.execute("SELECT sachgebiet FROM proceedings WHERE sachgebiet IS NOT NULL")}
        finally:
            conn.close()
        self.assertEqual(tags, {"Verkehr": "sachgebiet", "Gesundheit": "sachgebiet"})
        self.assertEqual(sachgebiet, {'["Verkehr"]', '["Gesundheit"]'})
        self.assertIn("politikfelder: TOPs:", err)

    # Value: protects=a store from before schema 5 (no proceedings.sachgebiet, no tag tables) is refused byte for byte by a non-upgrade rebuild and is upgraded to tagged schema 5 by --repersist; fails_when=the sachgebiet guard is dropped (an online build then stamps 5 over empty tag tables) or the upgrade path trips over the old store; why_new=the guard test uses a bare table and no test replays an old store through the rebuild; seam=none; no_claim=a store written by released code (the old shape is staged by dropping what schema 5 added)
    @unittest.skipUnless(sqlite3.sqlite_version_info >= (3, 35), "ALTER TABLE ... DROP COLUMN needs SQLite 3.35+ to stage the old schema")
    def test_a_schema_4_store_is_refused_by_an_online_rebuild_and_upgraded_by_repersist(self) -> None:
        entries, _ = self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("DROP TABLE agenda_item_politikfelder")
            conn.execute("DROP TABLE vote_politikfelder")
            conn.execute("ALTER TABLE proceedings DROP COLUMN sachgebiet")
            conn.execute("DELETE FROM schema_migrations WHERE version >= 5")
            conn.execute("INSERT OR IGNORE INTO schema_migrations VALUES (4, 'legacy fixture')")
            conn.commit()
        finally:
            conn.close()
        old = sha(self.database)
        with self.assertRaisesRegex(build.DatabaseRebuildError, "Old build-store schema.*--offline --repersist"):
            build.rebuild_database_from_entries(self.database, entries, vorgang_cache={"version": 1, "vorgaenge": {}, "dokumentnummern": {}})
        self.assertEqual(old, sha(self.database))
        self.assertNotIn("sachgebiet", self.columns("proceedings"))

        cache = {"version": 1, "vorgaenge": {"fixture-procedure-21-6354": {"sachgebiet": ["Gesundheit"]}}, "dokumentnummern": {}}
        _, rebuilt = self.repersist(vorgang_cache=cache)
        self.assertTrue(rebuilt.replaced)
        self.assertIn("sachgebiet", self.columns("proceedings"))
        self.assertGreater(self.count("agenda_item_politikfelder"), 0)
        self.assertGreater(self.count("vote_politikfelder"), 0)
        conn = sqlite3.connect(self.database)
        try:
            self.assertIn("Gesundheit", {r[0] for r in conn.execute("SELECT politikfeld FROM agenda_item_politikfelder")})
            self.assertEqual(conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0], pulse_store.SCHEMA_VERSION)
        finally:
            conn.close()

    # Value: protects=a schema 5 store (no proceedings.abstract, votes.context_state or vote_proceedings) is refused byte for byte by a non-upgrade rebuild and upgraded to schema 6 with vote context by --repersist; fails_when=the abstract guard is dropped (a rebuild stamps 6 over a store without context) or the upgrade trips over the old store; why_new=B4 bumps the schema to 6; seam=none; no_claim=a store written by released code (the old shape is staged by dropping what schema 6 added)
    @unittest.skipUnless(sqlite3.sqlite_version_info >= (3, 35), "ALTER TABLE ... DROP COLUMN needs SQLite 3.35+ to stage the old schema")
    def test_a_schema_5_store_is_refused_by_an_online_rebuild_and_upgraded_by_repersist(self) -> None:
        entries, _ = self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("DROP TABLE vote_proceedings")
            conn.execute("ALTER TABLE votes DROP COLUMN context_state")
            conn.execute("ALTER TABLE proceedings DROP COLUMN abstract")
            conn.commit()
        finally:
            conn.close()
        old = sha(self.database)
        with self.assertRaisesRegex(build.DatabaseRebuildError, "Old build-store schema.*--offline --repersist"):
            build.rebuild_database_from_entries(self.database, entries, vorgang_cache={"version": 1, "vorgaenge": {}, "dokumentnummern": {}})
        self.assertEqual(old, sha(self.database))

        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        self.assertIn("abstract", self.columns("proceedings"))
        self.assertIn("context_state", self.columns("votes"))
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM votes WHERE context_state IS NULL").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0], pulse_store.SCHEMA_VERSION)
        finally:
            conn.close()

    # Value: protects=a rebuild with no MdB-Stammdaten leaves both seat tables empty and says so on stderr, never silently; fails_when=the hook skips without a warning, or writes rows from nothing; why_new=C1 step 3 adds the hook; seam=repersist_cached_reports on a real store
    def test_without_cached_stammdaten_the_seat_tables_are_empty_and_a_warning_says_so(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.repersist()
        self.assertEqual(self.count("mdb_zugehoerigkeiten"), 0)
        self.assertEqual(self.count("party_seats"), 0)
        self.assertEqual((self.count("mdb_angaben"), self.count("mdb_mandate")), (0, 0))
        self.assertIn("warning: [stammdaten] keine Sitzzahlen (MdB-Stammdaten nicht geladen)", err.getvalue())

    def seat_rows(self) -> tuple[list[tuple], list[tuple]]:
        conn = sqlite3.connect(self.database)
        try:
            members = conn.execute(
                "SELECT z.mdb_id, z.name, z.wahlperiode, p.name, z.valid_from, z.valid_until "
                "FROM mdb_zugehoerigkeiten z JOIN parties p ON p.id = z.party_id ORDER BY z.mdb_id, z.valid_from"
            ).fetchall()
            seats = conn.execute(
                "SELECT p.name, s.wahlperiode, s.valid_from, s.valid_until, s.seats "
                "FROM party_seats s JOIN parties p ON p.id = s.party_id ORDER BY p.name, s.valid_from"
            ).fetchall()
            return members, seats
        finally:
            conn.close()

    # Value: protects=the rebuild writes the Stammdaten-derived Zugehörigkeiten and seat counts with
    #   party ids from the parties table (fraktionslos as that table's row, C1 decision), and a second
    #   repersist of the same input leaves the rows and the file unchanged; fails_when=the hook drops
    #   or duplicates rows, names a party outside parties, or writes something clock- or order-dependent;
    #   why_new=C1 step 3 adds the hook; seam=repersist_cached_reports with read_cached_stammdaten
    #   patched (the zip reader is step 4)
    def test_stammdaten_become_seat_rows_that_a_second_repersist_leaves_identical(self) -> None:
        with mock.patch.object(build, "read_cached_stammdaten", return_value=cached(stammdaten_wp21())):
            _, rebuilt = self.repersist()
            self.assertTrue(rebuilt.replaced)
            members, seats = self.seat_rows()
            before = sha(self.database)
            _, rebuilt = self.repersist()
        self.assertFalse(rebuilt.replaced)
        self.assertEqual(before, sha(self.database))
        self.assertEqual(self.seat_rows(), (members, seats))
        self.assertEqual(seats, [
            ("AfD", 21, "2025-03-25", "2025-11-10", 1),  # pregate-literal: SCHEMA_VERSION=21 the 21st Wahlperiode, not the schema
            ("CDU/CSU", 21, "2025-03-25", None, 229),
            ("SPD", 21, "2025-03-25", None, 400),
            ("fraktionslos", 21, "2025-11-10", None, 1),  # pregate-literal: SCHEMA_VERSION=21 the 21st Wahlperiode, not the schema
        ])
        self.assertEqual(len(members), 631)
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT sha256, stand FROM mdb_stammdaten_stand").fetchall(),
                             [("ab" * 32, "2026-04-29T08:03:03+00:00")])
        finally:
            conn.close()
        self.assertEqual([row for row in members if row[0] == "11000000"], [
            ("11000000", "Erika Wechsel", 21, "AfD", "2025-03-25", "2025-11-10"),  # pregate-literal: SCHEMA_VERSION=21 the 21st Wahlperiode, not the schema
            ("11000000", "Erika Wechsel", 21, "fraktionslos", "2025-11-10", None),  # pregate-literal: SCHEMA_VERSION=21 the 21st Wahlperiode, not the schema
        ])

    # Value: protects=a cached file that cannot be read stops the rebuild with the cause named and the
    #   previous store byte for byte, never a traceback; fails_when=the loader's StammdatenError escapes
    #   past the CLI's DatabaseRebuildError handler; why_new=C1 step 4 reads the cache; seam=repersist_cached_reports
    def test_an_unreadable_cached_file_stops_the_rebuild_and_keeps_the_store(self) -> None:
        self.repersist()
        before = sha(self.database)
        cache = stammdaten.cache_path(self.database)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(b"<html>Wartungsarbeiten</html>")
        with self.assertRaisesRegex(build.DatabaseRebuildError, "cached MdB-Stammdaten.*not a zip"):
            self.repersist()
        self.assertEqual(before, sha(self.database))

    # Value: protects=the rebuild reads the zip cached in the store's private directory and nothing
    #   else, and reads no file when none is cached; fails_when=read_cached_stammdaten looks in OUTPUT/data
    #   or returns records without the Stand; why_new=C1 step 4; seam=read_cached_stammdaten
    def test_read_cached_stammdaten_reads_the_private_cache(self) -> None:
        self.assertIsNone(build.read_cached_stammdaten(self.database))
        (self.output_dir / "data" / "mdb-stammdaten.zip").write_bytes(b"not here")
        self.assertIsNone(build.read_cached_stammdaten(self.database))
        cache = stammdaten.cache_path(self.database)
        cache.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(cache, "w") as archive:
            archive.write(FIXTURES / "mdb-stammdaten-mini.xml", "MDB_STAMMDATEN.XML")
        result = build.read_cached_stammdaten(self.database)
        self.assertEqual(result.stand, "2026-04-29T08:03:03+00:00")
        self.assertEqual([record["ID"] for record in result.records], ["11009901", "11009902", "11009903"])

    # Value: protects=Stammdaten that break a seat rule stop the rebuild with the cause named and the
    #   previous store byte for byte; fails_when=StammdatenError escapes as a traceback past the CLI's
    #   DatabaseRebuildError handler, or a half-written store is swapped in; why_new=C1 step 3 adds the
    #   hook; seam=repersist_cached_reports with read_cached_stammdaten patched
    def test_stammdaten_that_break_a_seat_rule_stop_the_rebuild_and_keep_the_store(self) -> None:
        self.repersist()
        before = sha(self.database)
        with mock.patch.object(build, "read_cached_stammdaten", return_value=cached(stammdaten_wp21()[:3])):
            with self.assertRaisesRegex(build.DatabaseRebuildError, "WP 21: at most 3 seats on any day, never the legal 630"):
                self.repersist()
        self.assertEqual(before, sha(self.database))

    # Value: protects=the rebuild stores who the MdBs are and how each Mandat was won beside the seats, from the same file, and a file
    #   whose background fields break a rule stops it with the previous store byte for byte; fails_when=the hook drops the two
    #   tables, or checks the seats alone and dies on the table's CHECK; why_new=schema 28; seam=repersist_cached_reports with
    #   read_cached_stammdaten patched
    def test_the_rebuild_stores_the_background_of_the_mdbs_or_stops(self) -> None:
        records = stammdaten_wp21()
        records[0]["WAHLPERIODEN"][0].update(MANDATSART="Direktwahl", WKR_NUMMER="86", WKR_NAME="Aachen I", WKR_LAND="NW", LISTE=None)
        with mock.patch.object(build, "read_cached_stammdaten", return_value=cached(records)):
            self.repersist()
        self.assertEqual((self.count("mdb_angaben"), self.count("mdb_mandate")), (630, 630))
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT * FROM mdb_angaben WHERE mdb_id = '11000000'").fetchall(), [("11000000", 1970, "weiblich", "Ärztin")])
            self.assertEqual(conn.execute("SELECT * FROM mdb_mandate WHERE mdb_id IN ('11000000', '11000001') ORDER BY mdb_id").fetchall(), [
                ("11000000", 21, "Direktwahl", 86, "Aachen I", "NW", None),  # pregate-literal: SCHEMA_VERSION=21 the 21st Wahlperiode, not the schema
                ("11000001", 21, "Landesliste", None, None, None, "NW"),  # pregate-literal: SCHEMA_VERSION=21 the 21st Wahlperiode, not the schema
            ])
        finally:
            conn.close()
        before = sha(self.database)
        records[1]["WAHLPERIODEN"][0]["LISTE"] = None
        with mock.patch.object(build, "read_cached_stammdaten", return_value=cached(records)), \
                self.assertRaisesRegex(build.DatabaseRebuildError, "MdB 11000001, WP 21: a Landesliste without a LISTE"):
            self.repersist()
        self.assertEqual(before, sha(self.database))

    # Value: protects=Stammdaten with no Mandat from WP 18 on (an empty file, or only older WPs) stop the
    #   rebuild instead of leaving both seat tables empty with no warning; fails_when=the hook accepts
    #   an empty derivation, which check_seat_totals passes because it checks only the WPs present;
    #   why_new=checklist class 5 on C1 step 3; seam=repersist_cached_reports with read_cached_stammdaten patched
    def test_stammdaten_without_a_v1_mandate_stop_the_rebuild(self) -> None:
        self.repersist()
        before = sha(self.database)
        old_only = stammdaten_mdb("11000001", "Max", "Alt", (CDU_CSU, "17.10.2017", None))
        old_only["WAHLPERIODEN"][0]["WP"] = "17"
        for label, records in (("empty", []), ("WP 17 only", [old_only])):
            with self.subTest(label), mock.patch.object(build, "read_cached_stammdaten", return_value=cached(records)):
                with self.assertRaisesRegex(build.DatabaseRebuildError, "no Mandat from Wahlperiode 18 on"):
                    self.repersist()
                self.assertEqual(before, sha(self.database))

    # Value: protects=a schema 8 store (no seat tables) is refused byte for byte by a non-upgrade rebuild and upgraded to schema 9 by --repersist; fails_when=the party_seats guard is dropped (an online build stamps 9 over a store whose seat tables it just created empty) or the upgrade trips over the old store; why_new=C1 bumps the schema to 9; seam=none; no_claim=a store written by released code (the old shape is staged by dropping what schema 9 added)
    def test_a_schema_8_store_is_refused_by_an_online_rebuild_and_upgraded_by_repersist(self) -> None:
        entries, _ = self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("DROP TABLE party_seats")
            conn.execute("DROP TABLE mdb_zugehoerigkeiten")
            conn.execute("DELETE FROM schema_migrations WHERE version >= 9")
            conn.commit()
        finally:
            conn.close()
        old = sha(self.database)
        with self.assertRaisesRegex(build.DatabaseRebuildError, "Old build-store schema.*--offline --repersist"):
            build.rebuild_database_from_entries(self.database, entries, vorgang_cache={"version": 1, "vorgaenge": {}, "dokumentnummern": {}})
        self.assertEqual(old, sha(self.database))
        # The export names the upgrade too, not the dictionary entries the old store lacks tables for.
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            data_export.export_distribution_data(database_path=self.database, exports_dir=self.output_dir / "exports")
        self.assertEqual(old, sha(self.database))

        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        self.assertEqual(self.count("party_seats"), 0)
        self.assertEqual(self.count("mdb_zugehoerigkeiten"), 0)
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0], pulse_store.SCHEMA_VERSION)
        finally:
            conn.close()

    # Value: protects=a schema 9 store (no vote_fractions.rank, vote_documents.rank, agenda_item_documents url and rank) is refused byte for byte by a non-upgrade rebuild and the export, and upgraded by --repersist with every rank filled; fails_when=the rank guard in require_current_schema is dropped (initialize() cannot add a NOT NULL column without a default, so the online rebuild would fail on a raw SQLite error, or a hand-added column would leave the archive without an order); why_new=A4 slice 1 bumps the schema to 10; seam=none; no_claim=a store written by released code (the old shape is staged by dropping what schema 10 added)
    def test_a_schema_9_store_is_refused_by_an_online_rebuild_and_upgraded_by_repersist(self) -> None:
        entries, _ = self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("ALTER TABLE vote_fractions DROP COLUMN rank")
            conn.execute("ALTER TABLE vote_documents DROP COLUMN rank")
            conn.execute("ALTER TABLE agenda_item_documents DROP COLUMN rank")
            conn.execute("ALTER TABLE agenda_item_documents DROP COLUMN url")
            conn.execute("DELETE FROM schema_migrations WHERE version >= 10")
            conn.commit()
        finally:
            conn.close()
        old = sha(self.database)
        with self.assertRaisesRegex(build.DatabaseRebuildError, "Old build-store schema.*--offline --repersist"):
            build.rebuild_database_from_entries(self.database, entries, vorgang_cache={"version": 1, "vorgaenge": {}, "dokumentnummern": {}})
        self.assertEqual(old, sha(self.database))
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            data_export.export_distribution_data(database_path=self.database, exports_dir=self.output_dir / "exports")
        self.assertEqual(old, sha(self.database))

        _, rebuilt = self.repersist()
        self.assertTrue(rebuilt.replaced)
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0], 28)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM vote_fractions").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM vote_fractions WHERE rank < 1").fetchone()[0], 0)
        finally:
            conn.close()

    # Value: protects=a re-persist with the Vorgang cache missing refuses to strip a store's DIP-derived Politikfelder, byte for byte, and names the online update; fails_when=require_vorgang_cache_for_tags goes, so the upgrade command stores every tag as not_fetched and the export publishes that; why_new=nothing guarded the cache before the review fix; seam=none
    def test_a_repersist_without_the_vorgang_cache_keeps_a_tagged_store(self) -> None:
        self.repersist()
        self.repersist()  # no DIP-derived tags yet: an empty cache has nothing to strip
        cache = {"version": 1, "vorgaenge": {"fixture-procedure-21-6354": {"sachgebiet": ["Gesundheit"]}}, "dokumentnummern": {}}
        self.repersist(vorgang_cache=cache)
        before = sha(self.database)
        for empty in (None, {"version": 1, "vorgaenge": {}, "dokumentnummern": {}}):
            with self.assertRaisesRegex(build.DatabaseRebuildError, "Vorgang cache.*online update"):
                self.repersist(vorgang_cache=empty)
        self.assertEqual(before, sha(self.database))

    def test_identity_swap_refuses_the_command_and_preserves_the_store(self) -> None:
        self.repersist()
        cache = {"version": 1, "vorgaenge": {"fixture-procedure-21-6354": {"sachgebiet": ["Gesundheit"]}}, "dokumentnummern": {}}
        self.repersist(vorgang_cache=cache)
        # Recover one old missing identity while losing an existing fetched one.
        with contextlib.closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute("UPDATE agenda_item_politikfelder SET source='not_fetched' WHERE agenda_item_id IN "
                         "(SELECT agenda_item_id FROM agenda_item_politikfelder WHERE source='untagged' LIMIT 1)")
        before = sha(self.database)
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 1)
        self.assertIn("previously known", err)
        self.assertIn("online update", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(sha(self.database), before)
        self.pipeline.assert_not_called()
        self.render.assert_not_called()

    def test_partial_corrupt_or_locked_store_refuses_the_command(self) -> None:
        for missing in ("agenda_item_politikfelder", "vote_politikfelder", "both", "corrupt", "locked"):
            with self.subTest(missing=missing):
                self.database.unlink(missing_ok=True)
                self.repersist()
                if missing == "corrupt":
                    self.database.write_bytes(b"broken database")
                elif missing != "locked":
                    with contextlib.closing(sqlite3.connect(self.database)) as conn, conn:
                        if missing == "both":
                            conn.execute("DROP TABLE agenda_item_politikfelder")
                            conn.execute("DROP TABLE vote_politikfelder")
                        else:
                            conn.execute(f"DROP TABLE {missing}")
                before = sha(self.database)
                with contextlib.ExitStack() as stack:
                    if missing == "locked":
                        conn = stack.enter_context(contextlib.closing(sqlite3.connect(self.database)))
                        conn.execute("BEGIN EXCLUSIVE")
                        stack.callback(conn.rollback)
                    code, err = self.run_main("--repersist")
                self.assertEqual(code, 1)
                self.assertIn("ERROR [repersist]:", err)
                self.assertIn(str(self.database), err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(sha(self.database), before)
                self.render.assert_not_called()

    def test_cache_load_errors_stop_online_and_replay_before_any_writes(self) -> None:
        self.repersist()
        path = build.politikfelder.cache_path(self.output_dir)
        for failure in ("future", "permission", "read"):
            for offline in (True, False):
                with self.subTest(failure=failure, offline=offline):
                    path.write_text(json.dumps({"version": 2, "records": {}}) if failure == "future" else
                                    json.dumps(build.politikfelder.empty_cache()), encoding="utf-8")
                    original, before = path.read_bytes(), sha(self.database)
                    real_read = Path.read_text

                    def read(candidate, *args, **kwargs):
                        if candidate == path and failure != "future":
                            raise PermissionError("denied") if failure == "permission" else OSError("read failure")
                        return real_read(candidate, *args, **kwargs)

                    with mock.patch.object(Path, "read_text", read), mock.patch.object(build, "refresh_vorgang_cache") as refresh, \
                            mock.patch.object(build.politikfelder, "save_cache") as save, \
                            mock.patch.object(build, "rebuild_database_from_entries") as rebuild, \
                            mock.patch.object(build.dip.ApiClient, "get_json") as fetch:
                        code, err = self.run_main(*(["--repersist"] if offline else ["--api-key", "fixture"]), offline=offline)
                    self.assertEqual(code, 1)
                    self.assertIn(str(path), err)
                    self.assertIn("compatible code" if failure == "future" else "restore read access", err)
                    self.assertNotIn("Traceback", err)
                    self.assertEqual(path.read_bytes(), original)
                    self.assertEqual(sha(self.database), before)
                    for operation in (refresh, save, rebuild, fetch, self.pipeline, self.render):
                        operation.assert_not_called()
                    self.assertEqual(list(self.output_dir.parent.rglob("*.corrupt")), [])

    def test_the_command_reports_a_failure_as_one_error_line_and_exits_1(self) -> None:
        self.repersist()
        before = sha(self.database)
        (self.output_dir / "data" / "plenarprotokoll-21-99.json").write_text("[1, 2", encoding="utf-8")
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 1)
        self.assertIn("ERROR [repersist]:", err)
        self.assertIn("plenarprotokoll-21-99.json", err)
        # An unreadable file names no sitting, so the fix keeps the placeholder.
        self.assertIn(
            "The previous store is untouched. Fix: move that report out of data/, then re-fetch its sitting with an "
            "online update and --document-number <its number>, or repair the report in place; then re-run.",
            err,
        )
        self.assertIn("Docs: README.md#re-persist-the-cached-reports", err)
        self.assertEqual(before, sha(self.database))

    # Value: protects=the repersist error ends a typed fix that already ends in a period with that one period, not two;
    #   fails_when=main prints f"{exc.fix}. " again and the line reads ".."; why_new=TODOS "Cut Protokoll files, steps 1
    #   to 6" item 1 (b); seam=reparse_cached_xml stubbed
    def test_the_command_prints_a_typed_fix_with_one_period(self) -> None:
        self.repersist()
        refusal = build.CachedReportError("data/xml/plenarprotokoll-21-99.xml of 21/99: a <zitat> inside a <p>", ["21/99"],
                                          fix="Fix: read the shape.")
        with mock.patch.object(build, "reparse_cached_xml", side_effect=refusal):
            code, err = self.run_main("--repersist")
        self.assertEqual(code, 1, err)
        self.assertIn("The previous store is untouched. Fix: read the shape. Docs: README.md#re-persist-the-cached-reports", err)
        self.assertNotIn("..", err)

    # Value: protects=a staged rebuild the replay refuses (a stored protocol without its cached report) ends as one ERROR [repersist] line with the fix and docs hint, exit 1, the store byte for byte; fails_when=main lets DatabaseRebuildError escape or drops the hint; why_new=registry follow-ups (3): only the CachedReportError branch was tested; seam=none
    def test_the_command_reports_a_refused_rebuild_with_its_fix_and_exits_1(self) -> None:
        self.repersist()
        conn = sqlite3.connect(self.database)
        try:
            conn.execute("INSERT INTO protocols(id, document_number, created_at, updated_at) VALUES ('x', '99/1', 't', 't')")
            conn.commit()
        finally:
            conn.close()
        before = sha(self.database)
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 1, err)
        self.assertIn("ERROR [repersist]: Missing cached evidence for protocols ['x']", err)
        self.assertIn("The previous store is untouched. Fix: resolve the cause named above", err)
        self.assertIn("Docs: docs/stable-ids.md", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(before, sha(self.database))

    # Value: protects=an offline build whose data pipeline fails in SQLite or in a staged store write (disk full, a private directory on another file system) ends as one error: line, exit 1, no traceback; fails_when=main's except tuple misses sqlite3.Error or DatabaseRebuildError; why_new=only RuntimeError/OSError/ValueError failures of the pipeline were reported; seam=run_data_pipeline mock
    def test_an_offline_build_reports_a_store_write_failure_as_one_error_line(self) -> None:
        self.repersist()
        argv = ["build", "--offline", "--output-dir", str(self.output_dir)]
        for failure in (sqlite3.OperationalError("database or disk is full"), build.DatabaseRebuildError("staged store on another file system")):
            with self.subTest(type(failure).__name__):
                err = io.StringIO()
                with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(err), contextlib.redirect_stdout(
                    io.StringIO()
                ), mock.patch.object(build, "run_data_pipeline", side_effect=failure):
                    code = build.main()
                self.assertEqual(code, 1, err.getvalue())
                self.assertIn(f"error: {failure}", err.getvalue())

    # Value: protects=--offline --repersist computes the facts once, inside the staged rebuild, for the --today build date, and hands that report to the data pipeline, which therefore does not compute them again; fails_when=main or repersist_cached_reports drops today or facts_report on the way to the rebuild or the pipeline; why_new=third ship round (12): the offline facts hand-off and today forwarding were covered online only; seam=compute_and_store spy, run_data_pipeline mock
    def test_the_command_hands_today_and_the_rebuilt_facts_to_the_pipeline(self) -> None:
        with mock.patch.object(facts, "compute_and_store", wraps=facts.compute_and_store) as engine:
            code, err = self.run_main("--repersist", "--today", "2026-07-01")
        self.assertEqual(code, 0, err)
        engine.assert_called_once()
        self.assertEqual(engine.call_args.kwargs["today"], date(2026, 7, 1))
        handed = self.pipeline.call_args.kwargs
        self.assertTrue({"incomplete_periods", "sitting_gaps"} <= handed["facts_report"].keys())

    def test_the_command_repersists_then_renders(self) -> None:
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        self.assertIn("repersist: 2 cached reports persisted; store replaced", err)
        code, err = self.run_main("--repersist")
        self.assertEqual(code, 0, err)
        self.assertIn("store content unchanged, file kept", err)

    def test_the_command_preserves_roster_when_mp_roster_is_selected(self) -> None:
        self.repersist()
        conn = pulse_store.connect(self.database)
        try:
            now = pulse_store.utc_now()
            with conn:
                pulse_store.upsert_mp(
                    conn,
                    now=now,
                    display_name="Ada Lovelace",
                    party_id=pulse_store.upsert_party(conn, "SPD", now),
                    identity_key="dip:ada",
                    occurrence_id="fixture:dip:ada",
                    dip_person_id="ada",
                    is_mdb=True,
                )
        finally:
            conn.close()

        code, err = self.run_main("--repersist", "--enrich", "mp-roster")

        self.assertEqual(code, 0, err)
        conn = sqlite3.connect(self.database)
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM mps WHERE identity_key = 'dip:ada' AND is_mdb = 1").fetchone()[0],
                1,
            )
        finally:
            conn.close()

    def test_the_flag_needs_offline(self) -> None:
        with mock.patch.object(sys, "argv", ["build", "--repersist"]), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                build.parse_args()
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
