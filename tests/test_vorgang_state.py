"""Where a Vorgang stands (DIP's ``beratungsstand``), who brought it in and when it took
effect: what the Vorgang cache keeps, which records an online build asks for again, and
what the store makes of them."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

import _support  # noqa: F401
import _site_store_fixture
from _law_positions_fixture import LOBBYREGISTER, lobbyregister_entry
import build_site as build
import data_recipes
import dip_vorgaenge
import persist_store as pulse_store
import politikfelder as pf
import validate_dip_protocol as dip

TODAY = date(2026, 12, 28)

#: DIP's record of the Saubere-Fahrzeuge-Beschaffungs-Gesetz (302814), cut to the fields read here.
LAW = {
    "id": "302814", "vorgangstyp": "Gesetzgebung", "wahlperiode": 20, "beratungsstand": "Verkündet", "datum": "2024-06-14",
    "initiative": ["Bundesregierung"], "titel": "Erstes Gesetz zur Änderung des Saubere-Fahrzeuge-Beschaffungs-Gesetzes",
    "sachgebiet": ["Umwelt", "Verkehr"], "aktualisiert": "2025-10-31T15:14:36+01:00",
    "verkuendung": [{"jahrgang": "2024", "seite": "1", "ausfertigungsdatum": "2024-06-10", "verkuendungsdatum": "2024-06-13",
                     "fundstelle": "BGBl I 2024, Nr. 193", "einleitungstext": "Gesetz vom 10.06.2024", "pdf_url": "https://www.recht.bund.de/bgbl/1/2024/193/VO"}],
    "inkrafttreten": [{"datum": "2024-06-14"}],
}


def stand(state: str | None, *, asked: str = "2026-12-28", wahlperiode: int = 21, **fields: Any) -> dict[str, Any]:
    return {"sachgebiet": ["Recht"], "stand": {"abgerufen": asked, "beratungsstand": state, "wahlperiode": wahlperiode, **fields}}


def position(vorgang_id: str, typ: str = "Antrag", **fields: Any) -> dict[str, Any]:
    return {"id": f"p{vorgang_id}", "vorgang_id": vorgang_id, "vorgangstyp": typ, **fields}


def report(number: str, day: str, *positions: dict[str, Any], on_item: tuple[dict[str, Any], ...] = ()) -> dict[str, Any]:
    return {"protocol": {"dokumentnummer": number, "datum": day}, "api_records": {"vorgangspositionen": [*positions, *on_item]},
            "agenda_items": [{"index": 1, "api": {"positions": [dip.compact_position(p) for p in on_item]}}]}


class CacheRecordTests(unittest.TestCase):
    # Value: protects=the Vorgang cache keeps DIP's state, initiators, dates, promulgation and effective dates with the day they were asked for; fails_when=vorgang_cache_record keeps the six older fields only, so proceedings.status stays empty; why_new=2,420 Gesetze had no state in any table; seam=none
    def test_the_record_keeps_the_state_with_the_day_it_was_asked(self) -> None:
        kept = dip.vorgang_cache_record(LAW, asked_on=TODAY)["stand"]
        self.assertEqual(kept, {
            "abgerufen": "2026-12-28", "beratungsstand": "Verkündet", "initiative": ["Bundesregierung"], "datum": "2024-06-14",
            "wahlperiode": 20, "verkuendung": LAW["verkuendung"], "inkrafttreten": LAW["inkrafttreten"],
        })

    # Value: protects=an id DIP leaves out of a complete answer is recorded as asked for on that day without a state, so it is not asked for again at every build; fails_when=the empty record has no stand block and state_targets returns the id for ever; why_new=fetch_vorgaenge writes an empty record for such an id; seam=none
    def test_an_id_dip_did_not_return_is_recorded_as_asked(self) -> None:
        kept = dip.vorgang_cache_record({}, asked_on=TODAY)["stand"]
        self.assertEqual((kept["abgerufen"], kept["beratungsstand"], kept["initiative"], kept["verkuendung"]), ("2026-12-28", None, [], []))

    # Value: protects=a malformed list or field in DIP's answer is dropped and the rest of the record is kept; fails_when=a string is stored as a list of letters or a junk entry reaches the store; why_new=the new fields are nested lists; seam=none
    def test_malformed_fields_are_dropped(self) -> None:
        kept = dip.vorgang_cache_record({**LAW, "initiative": "Bundesregierung", "verkuendung": ["x", {"fundstelle": "BGBl"}], "inkrafttreten": None,
                                         "wahlperiode": "zwanzig", "beratungsstand": 7}, asked_on=TODAY)["stand"]
        self.assertEqual((kept["initiative"], kept["verkuendung"], kept["inkrafttreten"], kept["wahlperiode"], kept["beratungsstand"]),
                         ([], [{"fundstelle": "BGBl"}], [], None, None))


class RefetchTests(unittest.TestCase):
    def targets(self, reports: list[dict[str, Any]], records: dict[str, Any]) -> list[str]:
        return dip_vorgaenge.state_targets(reports, {"vorgaenge": records}, today=TODAY)

    # Value: protects=every Vorgang the store will hold is asked for once its record has no state, with or without a Tagesordnungspunkt, and one the store leaves out is not; fails_when=only the Vorgänge on an item are asked for, or the 12,583 oral questions are; why_new=the state is new; seam=none
    def test_a_stored_vorgang_without_a_state_is_asked_for(self) -> None:
        sitting = report("21/5", "2026-12-01", position("1"), position("2", "Mündliche Frage"),
                         position("3", "Petition", beschlussfassung=[{"beschlusstenor": "Annahme"}]), position("5"), on_item=(position("4", "Aktuelle Stunde"),))
        sitting["agenda_items"][0]["api"]["linked_drucksachen"] = [{"vorgang_id": "6", "dokumentnummer": "21/9"}]
        self.assertEqual(self.targets([sitting], {"5": stand("Abgelehnt"), "1": {"sachgebiet": ["Recht"]}}), ["6", "4", "3", "1"])

    # Value: protects=a Vorgang the store holds only because a namentliche Abstimmung is about it gets a state too; fails_when=state_targets reads positions and linked Drucksachen alone, so proceedings.status stays empty for good for such a Vorgang; why_new=a vote's Drucksache can name a Vorgang no position of the sitting names; seam=none
    def test_a_vorgang_known_only_through_a_vote_is_asked_for(self) -> None:
        sitting = {**report("21/5", "2026-12-01"), "sitting_votes": [{"id": "v", "title": "Abstimmung", "document_numbers": ["21/9"]}]}
        cache = {"vorgaenge": {"8": {"sachgebiet": ["Recht"]}}, "dokumentnummern": {"21/9": ["8"]}}
        self.assertEqual(dip_vorgaenge.state_targets([sitting], cache, today=TODAY), ["8"])

    # Value: protects=an open state is asked for again after a week, any state once a later sitting deals with the Vorgang, the newest Vorgang first, so a daily build does not ask for every Vorgang; fails_when=final states are refetched, or an open one stays as it was first read; why_new=beratungsstand changes after the sitting; seam=none
    def test_only_an_open_state_that_may_have_moved_is_asked_for_again(self) -> None:
        dealt = report("21/90", "2026-12-20", *(position(str(number)) for number in (*range(1, 9), 11, 12)))
        older = report("20/9", "2022-01-20", position("9"), position("10"))
        newest = report("22/1", "2026-12-21", position("99"))
        records = {
            "1": stand("Überwiesen"),                               # asked today
            "2": stand("Überwiesen", asked="2026-12-21"),           # a week ago
            "3": stand("Überwiesen", asked="2026-12-22"),           # six days ago, after the sitting
            "4": stand("Überwiesen", asked="2026-12-20"),           # on the day of the sitting
            "5": stand("Abgelehnt", asked="2026-12-21"),            # final
            "12": stand("Abgelehnt", asked="2026-12-19"),           # final, but a later sitting deals with it
            "6": stand("Verkündet", asked="2026-12-21", inkrafttreten=[{"datum": "2023-12-01"}]),  # final
            "11": stand("Verkündet", asked="2026-12-21", inkrafttreten=[]),  # when it takes effect is still to come
            "7": stand(None, asked="2026-12-21"),                   # DIP gave none
            "8": stand("Ein neuer Stand", asked="2026-12-21"),      # unknown to the list
            "9": stand("Überwiesen", asked="2024-01-01", wahlperiode=20),
            "10": stand(None, asked="2024-01-01", wahlperiode=19),
            "99": stand("Abgelehnt"),
        }
        self.assertEqual(self.targets([dealt, older], records), ["12", "11", "9", "8", "7", "4", "2"])
        # Two Wahlperioden later DIP leaves the open ones as they are.
        self.assertEqual(self.targets([dealt, older, newest], records), ["12", "11", "8", "7", "4", "2"])

    # Value: protects=an online build fetches the missing states with the ids it already asks for, a withdrawn promulgation goes, and a second build asks for nothing; fails_when=refresh_vorgang_cache never calls state_targets, or merges the block field by field; why_new=wiring; seam=a client that answers /vorgang
    def test_a_build_fetches_the_state_and_replaces_the_block_whole(self) -> None:
        self.enterContext(mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0))
        client = mock.Mock(list_all=mock.Mock(side_effect=lambda path, params, **_: [{**LAW, "verkuendung": None}]))
        cache = pf.empty_cache()
        cache["vorgaenge"]["302814"] = {**dip.vorgang_cache_record(LAW, asked_on=date(2024, 6, 1))}
        cache["vorgaenge"]["302814"]["stand"]["beratungsstand"] = "Beschlussempfehlung liegt vor"
        entries = [{"report": report("20/174", "2024-06-05", position("302814", "Gesetzgebung"))}]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            for _build in range(2):
                build.refresh_vorgang_cache(client, copy.deepcopy(entries), cache, Path(tmp) / "site")
        self.assertEqual([call.args[1]["f.id"] for call in client.list_all.call_args_list], [["302814"]])
        self.assertEqual((cache["vorgaenge"]["302814"]["stand"]["beratungsstand"], cache["vorgaenge"]["302814"]["stand"]["verkuendung"]), ("Verkündet", []))

    # Value: protects=an id DIP gave no usable answer for is asked for once in a build, not again for its state, so a failing id costs one request and not two; fails_when=the state pass asks for every id without a stand, those just asked for included; why_new=two passes ask by id; seam=a client that fails on /vorgang
    def test_an_id_that_failed_is_not_asked_for_twice_in_a_build(self) -> None:
        self.enterContext(mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0))
        client = mock.Mock(list_all=mock.Mock(side_effect=dip.DipError("DIP 503")))
        entries = [{"report": report("20/174", "2024-06-05", on_item=(position("7"),))}]
        self.assertEqual(pf.fetch_targets([entries[0]["report"]], pf.empty_cache())[0], ["7"])
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            build.refresh_vorgang_cache(client, entries, pf.empty_cache(), Path(tmp) / "site")
        self.assertEqual([call.args[1]["f.id"] for call in client.list_all.call_args_list], [["7"]])

    # Value: protects=an empty answer leaves the labels and the title of a cached Vorgang in place, so its Politikfelder and a vote's context do not move, and asks again no sooner than a week later; fails_when=the empty record's lists overwrite the Sachgebiet; why_new=every open Vorgang is asked for again weekly; seam=a client that answers /vorgang with nothing
    def test_an_empty_answer_keeps_the_cached_labels(self) -> None:
        self.enterContext(mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0))
        client = mock.Mock(list_all=mock.Mock(return_value=[]))
        cache = pf.empty_cache()
        cache["vorgaenge"]["302814"] = dip.vorgang_cache_record({**LAW, "beratungsstand": "Überwiesen"}, asked_on=date(2024, 6, 1))
        entries = [{"report": report("20/174", "2024-06-05", position("302814", "Gesetzgebung"))}]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            for _build in range(2):
                build.refresh_vorgang_cache(client, copy.deepcopy(entries), cache, Path(tmp) / "site")
        record = cache["vorgaenge"]["302814"]
        self.assertEqual((record["sachgebiet"], record["titel"], record["stand"]["beratungsstand"]), (["Umwelt", "Verkehr"], LAW["titel"], None))
        self.assertEqual(client.list_all.call_count, 1)

    # Value: protects=the Drucksache numbers the Politikfelder need are looked up before the 15,000 states of a first fill, which can end the day's quota; fails_when=the states are asked for first and a silent DIP then skips the numbers; why_new=DIP stops answering after about a hundred requests; seam=refresh_vorgang_cache with its fetches recorded
    def test_the_states_are_asked_for_after_the_numbers(self) -> None:
        self.enterContext(mock.patch.object(build, "NUMBER_LOOKUP_PAUSE", 0))
        self.enterContext(mock.patch.object(pf, "fetch_targets", return_value=([], ["20/1"])))
        asked: list[str] = []
        client = mock.Mock(list_all=mock.Mock(side_effect=lambda path, params, **_: asked.append(next(iter(params))) or []))
        entries = [{"report": report("20/174", "2024-06-05", position("302814"))}]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            build.refresh_vorgang_cache(client, entries, pf.empty_cache(), Path(tmp) / "site")
        self.assertEqual((asked[-1], "f.id" in asked[:-1], len(asked) > 1), ("f.id", False, True))


class StoreTests(unittest.TestCase):
    def store(self, *reports: dict[str, Any], cache: dict[str, Any] | None = None, lists: Path | None = None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = pulse_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        for entry in reports:
            pulse_store.persist_report(conn, entry, cache)
        pulse_store.fill_missing_metadata(conn, cache, lists)
        return conn

    def sitting(self, *positions: dict[str, Any]) -> dict[str, Any]:
        """Sitting 19/218 with DIP's positions ``positions`` and none on a Tagesordnungspunkt."""
        entry = lobbyregister_entry()["report"]
        template = entry["api_records"]["vorgangspositionen"][0]
        entry["api_records"]["vorgangspositionen"] = [
            {**{key: value for key, value in template.items() if key != "beschlussfassung"}, **fields} for fields in positions]
        return entry

    # Value: protects=every decision and referral DIP records on a stored position is a row in DIP's order and wording, with its paper, page and note, and a kind of vote DIP does not name stays unknown; fails_when=only the first decision is kept, a blank becomes "", or an unnamed kind of vote reads as a show of hands; why_new=22,285 positions held a decision no table had; seam=persist_report to SQL
    def test_decisions_referrals_and_the_note_are_stored_as_dip_words_them(self) -> None:
        conn = self.store(self.sitting(position(
            "7", id="70", abstract="  Epl 05 -\r\nAuswärtiges Amt ",
            beschlussfassung=[
                {"beschlusstenor": "Annahme ", "dokumentnummer": "19/1, 19/2", "seite": "27602B", "abstimmungsart": "Namentliche Abstimmung",
                 "mehrheit": "Absolute Mehrheit", "abstimm_ergebnis_bemerkung": "361:289:1"},
                "junk",
                {"beschlusstenor": "Überweisung", "seite": " "},
            ],
            ueberweisung=[
                {"ausschuss": "Haushaltsausschuss", "ausschuss_kuerzel": "HHA", "federfuehrung": False, "ueberweisungsart": "gemäß § 96 Geschäftsordnung BT"},
                {"ausschuss": "Rechtsausschuss", "ausschuss_kuerzel": "RA", "federfuehrung": True},
                {"ausschuss": "Innenausschuss"},
            ])))
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT rank, tenor, vote_method, majority, note, document_numbers, page FROM position_decisions WHERE proceeding_position_id = '70' ORDER BY rank")],
            [(1, "Annahme", "Namentliche Abstimmung", "Absolute Mehrheit", "361:289:1", "19/1, 19/2", "27602B"),
             (2, "Überweisung", None, None, None, None, None)])
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT rank, committee, committee_short, is_lead, referral_type FROM position_referrals ORDER BY rank")],
            [(1, "Haushaltsausschuss", "HHA", 0, "gemäß § 96 Geschäftsordnung BT"), (2, "Rechtsausschuss", "RA", 1, None),
             (3, "Innenausschuss", None, None, None)])
        self.assertEqual(conn.execute("SELECT abstract FROM proceeding_positions").fetchone()[0], "Epl 05 - Auswärtiges Amt")

    # Value: protects=a motion referred or decided without a debate is in the store, a question or notice on which nothing was decided is not, so a stored motion without a decision has none in DIP either; fails_when=only a Gesetz is kept without a Tagesordnungspunkt (1,728 decided motions had no row), or every oral question becomes a Vorgang; why_new=the rule kept a Gesetzgebung only; seam=persist_report to SQL
    def test_a_position_without_an_item_is_stored_when_it_can_say_what_became_of_a_vorgang(self) -> None:
        conn = self.store(self.sitting(
            position("1"), position("2", "Entschließungsantrag BT"), position("3", "Gesetzgebung"), position("4", "Mündliche Frage"),
            position("5", "Petition", beschlussfassung=[{"beschlusstenor": "Annahme"}]),
            position("6", "Bericht, Gutachten, Programm", ueberweisung=[{"ausschuss": "Haushaltsausschuss"}]),
            position("7", "Bericht, Gutachten, Programm", beschlussfassung=[], ueberweisung=None)))
        self.assertEqual([row[0] for row in conn.execute("SELECT proceeding_id FROM proceeding_positions ORDER BY 1")], ["1", "2", "3", "5", "6"])

    # Value: protects=a decision the report no longer holds leaves the store when the sitting is persisted again; fails_when=the rows are only added to, so a corrected DIP record keeps its old decision beside the new one; why_new=the rows are keyed by rank; seam=persist_report twice
    def test_a_second_persist_replaces_the_rows(self) -> None:
        two = self.sitting(position("7", beschlussfassung=[{"beschlusstenor": "Überweisung"}, {"beschlusstenor": "Ablehnung der Vorlage"}],
                                    ueberweisung=[{"ausschuss": "Innenausschuss"}]))
        one = self.sitting(position("7", beschlussfassung=[{"beschlusstenor": "Annahme der Vorlage"}]))
        conn = self.store(two, one)
        self.assertEqual([row[0] for row in conn.execute("SELECT tenor FROM position_decisions")], ["Annahme der Vorlage"])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM position_referrals").fetchone()[0], 0)

    # Value: protects=a position on a Tagesordnungspunkt has its decisions too, though the compact copy under the item lacks them; fails_when=decisions are read from the item's compact positions; why_new=two shapes of one position; seam=persist_report to SQL
    def test_a_position_on_an_item_has_its_decisions(self) -> None:
        entry = lobbyregister_entry()["report"]
        entry["agenda_items"][0]["api"]["positions"] = [dip.compact_position(entry["api_records"]["vorgangspositionen"][0])]
        conn = self.store(entry)
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT d.tenor, COUNT(link.agenda_item_id) FROM position_decisions d LEFT JOIN agenda_item_positions link USING (proceeding_position_id) "
            "GROUP BY d.proceeding_position_id ORDER BY 2")], [("Annahme in Ausschussfassung", 0), ("Annahme in Ausschussfassung", 1)])

    # Value: protects=proceedings says where the Vorgang stands, on which day DIP said so, who brought it in and when it was promulgated and takes effect; an unfetched record and a state DIP does not give both read as unknown and are told apart by the day; fails_when=a missing state is stored as a text, or status_as_of is set for a record never fetched; why_new=the state was in no table; seam=persist_report and fill_missing_metadata to SQL
    def test_the_state_of_a_vorgang_is_stored_with_its_day(self) -> None:
        cache = pf.empty_cache()
        cache["vorgaenge"] = {
            LOBBYREGISTER: dip.vorgang_cache_record({**LAW, "id": LOBBYREGISTER}, asked_on=TODAY),
            "2": dip.vorgang_cache_record({"id": "2", "wahlperiode": 19, "vorgangstyp": "Aktuelle Stunde"}, asked_on=TODAY),
            "3": {"sachgebiet": [], "titel": "alter Datensatz ohne Stand"},
        }
        entry = lobbyregister_entry()["report"]
        entry["api_records"]["vorgangspositionen"] += [{**entry["api_records"]["vorgangspositionen"][0], **position(number)} for number in ("2", "3", "4")]
        conn = self.store(entry, cache=cache)
        rows = {row["id"]: (row["wahlperiode"], row["status"], row["status_as_of"], row["last_document_date"], json.loads(row["initiators_json"] or "null"))
                for row in conn.execute("SELECT * FROM proceedings")}
        self.assertEqual(rows, {
            LOBBYREGISTER: (20, "Verkündet", "2026-12-28", "2024-06-14", ["Bundesregierung"]),
            "2": (19, None, "2026-12-28", None, []),
            "3": (None, None, None, None, None), "4": (None, None, None, None, None),
        })
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT proceeding_id, rank, kind, signed_on, promulgated_on, citation, pdf_url FROM proceeding_promulgations")],
            [(LOBBYREGISTER, 1, "Gesetz vom 10.06.2024", "2024-06-10", "2024-06-13", "BGBl I 2024, Nr. 193", "https://www.recht.bund.de/bgbl/1/2024/193/VO")])
        self.assertEqual([tuple(row) for row in conn.execute("SELECT proceeding_id, rank, date, note FROM proceeding_effective_dates")],
                         [(LOBBYREGISTER, 1, "2024-06-14", None)])

    # Value: protects=a position says in which sitting it stands and whether DIP marks it as an addition to or a continuation of another step; fails_when=a Nachtrag counts as a reading of its own, or a decision without a Tagesordnungspunkt has no sitting to join; why_new=335 Nachträge and 145 Fortsetzungen of motions and laws read as steps; seam=persist_report to SQL
    def test_a_position_names_its_sitting_and_an_addition(self) -> None:
        conn = self.store(self.sitting(position("1", nachtrag=True, fortsetzung=False), position("2", nachtrag=None)))
        protocol = conn.execute("SELECT id FROM protocols").fetchone()[0]
        self.assertEqual([tuple(row) for row in conn.execute("SELECT protocol_id, is_supplement, is_continuation FROM proceeding_positions ORDER BY id")],
                         [(protocol, 1, 0), (protocol, None, 0)])

    # Value: protects=a position gives the quarter of the page where it begins and ends, so a debate on no Tagesordnungspunkt can be cited as the Protokoll does ("S. 27594A–27602D"); fails_when=the store keeps the page alone; why_new=the pages of the Gesetze read the quarters from the reports; seam=persist_report to SQL
    def test_a_position_keeps_the_quarters_of_its_pages(self) -> None:
        conn = self.store(lobbyregister_entry()["report"])
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT id, page_start, page_start_quadrant, page_end, page_end_quadrant FROM proceeding_positions ORDER BY id")],
            [("589007", "27594", "A", "27602", "D"), ("589008", "27602", "B", "27602", "B"), ("589266", "27672", "D", "27677", "A")])

    # Value: protects=a motion is found by the number of its Drucksache, also when no Tagesordnungspunkt lists it, and a Drucksache already stored keeps its values; fails_when=the store links a Vorgang to a Drucksache only through an agenda item (1,342 of 5,864 Anträge had none), or the list rewords a stored title; why_new=proceeding_documents; seam=the staged DIP lists to SQL
    def test_a_vorgang_is_linked_to_its_drucksachen(self) -> None:
        def listed(vorgang_id: str, number: str, kind: str, **fields: Any) -> dict[str, Any]:
            return {"compact": {"vorgang_id": vorgang_id, "dokumentnummer": number, "herausgeber": "BT", "drucksachetyp": kind, "datum": "2021-03-01",
                                "titel": "Titel der Liste", "url": f"https://dserver.bundestag.de/btd/19/{number[3:]}.pdf", "urheber": ["Fraktion der FDP"], **fields}}

        entry = self.sitting(position("1"), position("2"))
        entry["agenda_items"][0]["api"]["linked_drucksachen"] = [
            {"vorgang_id": "2", "dokumentnummer": "19/200", "herausgeber": "BT", "drucksachetyp": "Antrag", "datum": "2021-02-01", "titel": "Titel am TOP"}]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "wp19"
            folder.mkdir()
            (folder / "drucksachen-2021-03-01_2021-03-31.json").write_text(json.dumps({"positions": [
                listed("1", "19/100", "Antrag"), listed("1", "19/300", "Beschlussempfehlung"), listed("2", "19/200", "Antrag"),
                listed("2", "19/300", "Beschlussempfehlung"), listed("77", "19/999", "Antrag"), listed("1", "", "Antrag")]}))
            conn = self.store(entry, lists=Path(tmp))
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT link.proceeding_id, d.document_number, d.document_type, d.title FROM proceeding_documents link "
            "JOIN documents d ON d.id = link.document_id WHERE link.proceeding_id IN ('1', '2') ORDER BY 1, 2")], [
            ("1", "19/100", "Antrag", "Titel der Liste"), ("1", "19/300", "Beschlussempfehlung", "Titel der Liste"),
            ("2", "19/200", "Antrag", "Titel am TOP"), ("2", "19/300", "Beschlussempfehlung", "Titel der Liste")])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM documents WHERE document_number = '19/999'").fetchone()[0], 0)

    # Value: protects=a Drucksache that belongs to several Vorgänge of one Tagesordnungspunkt, a joint Beschlussempfehlung, is linked to each of them, also when no staged list names it; fails_when=the links are copied from agenda_item_documents, which keeps one Vorgang per Drucksache; why_new=Beschlussempfehlung 21/9687 and Vorgang 335843 had no link; seam=persist_report to SQL
    def test_a_shared_drucksache_is_linked_to_every_vorgang(self) -> None:
        entry = self.sitting(position("1"), position("2"))
        entry["agenda_items"][0]["api"]["linked_drucksachen"] = [
            {"vorgang_id": number, "dokumentnummer": "19/300", "herausgeber": "BT", "drucksachetyp": "Beschlussempfehlung"} for number in ("1", "2")]
        conn = self.store(entry)
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT link.proceeding_id, d.document_number FROM proceeding_documents link JOIN documents d ON d.id = link.document_id ORDER BY 1")],
            [("1", "19/300"), ("2", "19/300")])

    # Value: protects=a rebuild keeps the state, initiators, promulgation and effective dates the previous store knew, with the day DIP gave them, where the cache has no answer, an older one, or one that left the Vorgang out, and says so; a newer answer replaces them, also one that withdraws a state; fails_when=a lost or restored cache file turns "Verkündet" into unknown or back into "Überwiesen" without a word; why_new=only an offline replay asked, and only whether the cache had any state; seam=rebuild_database_from_entries to SQL, its stderr
    def test_a_known_state_is_kept_until_dip_gives_a_newer_one(self) -> None:
        law = {**LAW, "id": "7"}
        known = ("Verkündet", "2026-12-28", 20, "2024-06-14", '["Bundesregierung"]', "BGBl I 2024, Nr. 193", "2024-06-14")

        def cached(record: dict[str, Any] | None, day: date) -> dict[str, Any]:
            cache = pf.empty_cache()
            cache["vorgaenge"] = {"7": {"sachgebiet": ["Recht"]} if record is None else dip.vorgang_cache_record(record, asked_on=day)}
            return cache

        later, earlier = date(2027, 1, 4), date(2026, 6, 1)
        for name, cache, expected, warned in (
            ("no answer", cached(None, TODAY), known, True),
            ("an older answer", cached({**law, "beratungsstand": "Überwiesen", "verkuendung": [], "inkrafttreten": []}, earlier), known, True),
            ("left out of a newer answer", cached({}, later), known, True),
            ("the same answer", cached(law, TODAY), known, False),
            ("a newer answer", cached({**law, "beratungsstand": None, "verkuendung": [], "inkrafttreten": []}, later),
             (None, "2027-01-04", 20, "2024-06-14", '["Bundesregierung"]', None, None), False),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "site" / "data" / "store.sqlite"
                entries = _site_store_fixture.persistable([{"report": self.sitting(position("7", "Gesetzgebung"))}])
                for given in (cached(law, TODAY), cache, cache):  # twice: a kept state is kept again
                    stderr = io.StringIO()
                    with contextlib.redirect_stderr(stderr):
                        build.rebuild_database_from_entries(path, entries, vorgang_cache=given, today=TODAY)
                    with contextlib.closing(sqlite3.connect(path)) as conn:
                        row = conn.execute(
                            "SELECT p.status, p.status_as_of, p.wahlperiode, p.last_document_date, p.initiators_json, v.citation, e.date FROM proceedings p "
                            "LEFT JOIN proceeding_promulgations v ON v.proceeding_id = p.id LEFT JOIN proceeding_effective_dates e ON e.proceeding_id = p.id "
                            "WHERE p.id = '7'").fetchone()
                self.assertEqual(row, expected)
                (self.assertRegex if warned else self.assertNotRegex)(stderr.getvalue(), r"warning: \[proceedings\] 1 Vorgänge keep the state")

    def rebuilt(self, path: Path, entries: list[dict[str, Any]], *caches: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """Vorgang 7 after one rebuild per cache, and what the last one printed."""
        stderr = io.StringIO()
        for cache in caches:
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                build.rebuild_database_from_entries(path, entries, vorgang_cache=cache, today=TODAY)
        with contextlib.closing(sqlite3.connect(path)) as conn:
            conn.row_factory = sqlite3.Row
            return dict(conn.execute("SELECT * FROM proceedings WHERE id = '7'").fetchone()), stderr.getvalue()

    # Value: protects=a Vorgang the cache has lost altogether, or DIP leaves out when asked again, keeps its Sachgebiet and abstract, and one only a linked Drucksache names its title and type, with a warning; fails_when=a replay over a restored older cache empties them, since no guard asks for them; why_new=until 2026-12-31 the guard for states refused such a replay; seam=rebuild_database_from_entries to SQL, its stderr
    def test_a_vorgang_the_cache_lost_keeps_its_labels(self) -> None:
        cache = pf.empty_cache()
        cache["vorgaenge"]["7"] = dip.vorgang_cache_record({**LAW, "id": "7", "abstract": "Mehr saubere Fahrzeuge."}, asked_on=TODAY)
        linked = self.sitting()
        linked["agenda_items"][0]["api"]["linked_drucksachen"] = [{"vorgang_id": "7", "dokumentnummer": "21/9"}]
        for name, sitting in (("a position", self.sitting(position("7", "Gesetzgebung"))), ("a linked Drucksache", linked)):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "site" / "data" / "store.sqlite"
                entries = _site_store_fixture.persistable([{"report": sitting}])
                columns = ("title", "proceeding_type", "sachgebiet", "abstract", "status")
                before, _ = self.rebuilt(path, entries, cache)
                left_out = {**pf.empty_cache(), "vorgaenge": {"7": dip.vorgang_cache_record({}, asked_on=TODAY)}}
                after, stderr = self.rebuilt(path, entries, pf.empty_cache(), pf.empty_cache(), left_out)
                self.assertEqual((before["proceeding_type"], before["status"]), ("Gesetzgebung", "Verkündet"))
                self.assertEqual([after[column] for column in columns], [before[column] for column in columns])
                self.assertRegex(stderr, r"warning: \[proceedings\] 1 Vorgänge keep ")

    # Value: protects=status_as_of names the last day DIP was asked, also when it left the Vorgang out twice, and an empty answer never hides a state; fails_when=the first empty answer stays for good, or beats the older state of a restored cache; why_new=the previous store's empty answer won over every other; seam=rebuild_database_from_entries to SQL
    def test_an_empty_known_answer_is_never_kept(self) -> None:
        def cached(record: dict[str, Any], day: date) -> dict[str, Any]:
            return {**pf.empty_cache(), "vorgaenge": {"7": dip.vorgang_cache_record(record, asked_on=day)}}
        entries = _site_store_fixture.persistable([{"report": self.sitting(position("7", "Gesetzgebung"))}])
        for name, then, expected in (
            ("left out again", cached({}, date(2027, 1, 4)), (None, "2027-01-04")),
            ("an older state", cached({**LAW, "id": "7"}, date(2026, 6, 1)), ("Verkündet", "2026-06-01")),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                row, stderr = self.rebuilt(Path(tmp) / "site" / "data" / "store.sqlite", entries, cached({}, TODAY), then)
                self.assertEqual((row["status"], row["status_as_of"]), expected)
                self.assertNotIn("[proceedings]", stderr)

    # Value: protects=a replay over a cache without states goes on, because the rebuild keeps them; fails_when=the guard for Politikfelder refuses a store that would lose nothing; why_new=the guard stopped every such replay until 2026-12-31; seam=require_vorgang_cache_for_tags with a store file
    def test_a_replay_over_a_cache_without_states_is_not_refused(self) -> None:
        cache = pf.empty_cache()
        cache["vorgaenge"]["7"] = dip.vorgang_cache_record({**LAW, "id": "7"}, asked_on=TODAY)
        entry = self.sitting(position("7"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store.sqlite"
            conn = pulse_store.connect(path)
            pulse_store.persist_report(conn, entry, cache)
            pulse_store.fill_missing_metadata(conn, cache, None)
            conn.commit()
            conn.close()
            older = {**cache, "vorgaenge": {"7": {key: value for key, value in cache["vorgaenge"]["7"].items() if key != "stand"}}}
            build.require_vorgang_cache_for_tags(path, older, Path(tmp), [{"report": entry}])

    # Value: protects=a store from before the decisions is refused with the command that rebuilds it; fails_when=initialize() adds the tables empty and stamps the new version, so every motion reads as undecided; why_new=schema 23; seam=require_current_schema
    def test_a_store_without_the_decisions_is_refused(self) -> None:
        conn = self.store(self.sitting(position("7")))
        conn.execute("DROP TABLE position_decisions")
        with self.assertRaisesRegex(RuntimeError, "--offline --repersist"):
            pulse_store.require_current_schema(conn)

    # Value: protects=recipe r11 counts each Antrag, Entschließungsantrag and Gesetz once under DIP's own word for where it stands, a joint one under all its initiators, and an unknown state in a row of its own; fails_when=a Vorgang with two initiators counts twice, an unknown state vanishes from the total or reads as rejected, or a Petition counts as a motion; why_new=r11; seam=recipe SQL
    def test_r11_counts_every_motion_once_and_shows_the_unknown(self) -> None:
        def record(number: int, state: str | None, initiators: list[str], typ: str = "Antrag") -> dict[str, Any]:
            return dip.vorgang_cache_record({"id": str(number), "wahlperiode": 19, "beratungsstand": state, "initiative": initiators, "vorgangstyp": typ}, asked_on=TODAY)

        cache = pf.empty_cache()
        cache["vorgaenge"] = {str(number): record(number, *fields) for number, fields in enumerate([
            ("Abgelehnt", ["Fraktion der FDP"]), ("Abgelehnt", ["Fraktion der FDP"]), (None, ["Fraktion der FDP"]),
            ("Angenommen", ["Fraktion der SPD", "Fraktion der CDU/CSU"]), ("Angenommen", ["Petitionsausschuss"]),
        ], 1)}
        conn = self.store(self.sitting(*(position(str(number)) for number in range(1, 5)), position("6"),
                                       position("5", "Petition", beschlussfassung=[{"beschlusstenor": "Annahme"}])), cache=cache)
        rows = [tuple(row) for row in conn.execute(data_recipes.RECIPES_BY_ID["r11-ausgang"]["sql"])]
        self.assertEqual(rows, [
            (19, "Antrag", "Fraktion der FDP", "Abgelehnt", 2, 66.7, 3),
            (19, "Antrag", "Fraktion der FDP", None, 1, 33.3, 3),
            (19, "Antrag", None, None, 1, 100.0, 1),
            (19, "Antrag", "Fraktion der CDU/CSU, Fraktion der SPD", "Angenommen", 1, 100.0, 1),
        ])


if __name__ == "__main__":
    unittest.main()
