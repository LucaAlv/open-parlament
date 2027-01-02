"""Mandate and Zugehörigkeiten on the Personenseite: who gets which MdB-Stammdaten
entry (``person_registry.mandate_owners``), what ``collect_abgeordnete`` hands on and
how the page shows it."""
from __future__ import annotations

import contextlib
import html
import io
import json
import re
import unittest
from typing import Any
from unittest import mock

import _support  # puts scripts/ on sys.path
from _registry_fixture import RegistryFixture
from _render_page import Element, parse
import build_site as build
import member_rows
import person_registry as registry
import persist_store as store
from render import shell
from render.pages import abgeordnete
from render.pages import quellen

STAND = "2026-04-29T08:03:03+00:00"
FOEHR, MENDE = "Alexander Föhr", "Dirk-Ulrich Mende"
LABELS = {FOEHR: "foehr", MENDE: "mende"}


def stretch(mdb_id: str, name: str, wahlperiode: int, party: str, valid_from: str, valid_until: str | None) -> dict[str, Any]:
    return {"mdb_id": mdb_id, "name": name, "wahlperiode": wahlperiode, "party": party,
            "valid_from": valid_from, "valid_until": valid_until}


#: How a Mandat was won, as ``mdb_mandate`` holds it; nothing of it where the store has no row.
NO_ELECTION = dict.fromkeys(("mandatsart", "wahlkreis_nummer", "wahlkreis_name", "wahlkreis_land", "landesliste"))
DIREKT = {**NO_ELECTION, "mandatsart": "Direktwahl", "wahlkreis_nummer": 86, "wahlkreis_name": "Aachen I", "wahlkreis_land": "NW"}
LISTE = {**NO_ELECTION, "mandatsart": "Landesliste", "landesliste": "BE"}


class MandateFixture(RegistryFixture):
    def load(self, conn, *rows: dict[str, Any], **background: Any) -> None:
        store.persist_seat_counts(conn, rows, [], stand=STAND, sha256="0" * 64, now=store.utc_now(), **background)

    def collect(self, conn) -> tuple[dict[str, dict[str, Any]], str]:
        """The collected persons by name, and what the collection logged."""
        registry.reconcile(conn)
        log = io.StringIO()
        with contextlib.redirect_stderr(log):
            mps, _lookup = member_rows.collect_abgeordnete(conn)
        return {mp["name"]: mp for mp in mps}, log.getvalue()


class MandateJoinTests(MandateFixture, unittest.TestCase):
    FOEHR_ROW = stretch("11005304", FOEHR, 20, "CDU/CSU", "2023-03-01", "2025-03-26")
    MENDE_ROW = stretch("11005303", MENDE, 20, "SPD", "2023-01-25", "2025-03-26")

    # Value: protects=neither holder of the shared Redner-ID 11005304 gets the other's Mandat; fails_when=the join trusts
    #   the number alone, the persist order or the partition's optional profile_owner; why_new=the Stammdaten give
    #   11005304 to Föhr and 11005303, which no protocol prints, to Mende; seam=collect_abgeordnete
    def test_a_shared_redner_id_gives_its_mandat_to_the_person_the_stammdaten_name(self):
        for owner in ({"profile_owner": "foehr"}, {}):
            for names in ((FOEHR, MENDE), (MENDE, FOEHR)):
                partition = {"partitions": [{"xml_redner_id": "11005304", "labels": LABELS, **owner}]}
                with self.subTest(owner=owner, first=names[0]), self.correction_file(partition):
                    conn = self.open_store(f"{len(owner)}-{names[0]}.sqlite")
                    for name in names:
                        self.up(conn, f"speech-{name}", "xml:11005304", name, xml="11005304", mdb=True)
                    self.load(conn, self.FOEHR_ROW, self.MENDE_ROW)
                    people, _ = self.collect(conn)
                    self.assertEqual([(m["mdb_id"], m["valid_from"]) for m in people[FOEHR]["mandates"]],
                                     [("11005304", "2023-03-01")])
                    self.assertIsNone(people[MENDE]["mandates"])

    # Value: protects=a number printed for someone the Stammdaten do not name gives nobody a Mandat; fails_when=the
    #   name check is dropped for ids without a partition; why_new=the next shared Redner-ID is unreviewed when it
    #   first appears; seam=collect_abgeordnete
    def test_an_id_printed_for_another_name_matches_nobody(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000001", "Erna Fremd", xml="11000001", mdb=True)
        self.load(conn, stretch("11000001", "Otto Amt", 20, "SPD", "2021-10-26", None))
        people, _ = self.collect(conn)
        self.assertIsNone(people["Erna Fremd"]["mandates"])

    # Value: protects=nobody gets the Mandat of a namesake by given name, whether or not the holder of the id is in the
    #   store; fails_when=one shared word is enough; why_new=a build of some sittings can hold the wrong speaker alone,
    #   so a second claim never shows the doubt; seam=collect_abgeordnete
    def test_a_shared_given_name_alone_claims_no_mandat(self):
        labels = {"Karl Müller": "mueller", "Karl Meier": "meier"}
        for names in (("Karl Meier",), ("Karl Müller", "Karl Meier")):
            with self.subTest(names=names), self.correction_file(
                    {"partitions": [{"xml_redner_id": "11000002", "labels": labels}]}):
                conn = self.open_store(f"{len(names)}.sqlite")
                for name in names:
                    self.up(conn, f"speech-{name}", "xml:11000002", name, xml="11000002", mdb=True)
                self.load(conn, stretch("11000002", "Karl Müller", 20, "SPD", "2021-10-26", None))
                people, _ = self.collect(conn)
                self.assertEqual({name: bool(mp["mandates"]) for name, mp in people.items()},
                                 {name: name == "Karl Müller" for name in names})

    # Value: protects=an id two persons can both claim by name goes to neither; fails_when=the first or last claim
    #   wins; why_new=two holders of one id can share both given names; seam=collect_abgeordnete
    def test_an_id_two_persons_claim_goes_to_neither(self):
        labels = {"Karl Otto Müller": "mueller", "Karl Otto Meier": "meier"}
        with self.correction_file({"partitions": [{"xml_redner_id": "11000002", "labels": labels}]}):
            conn = self.open_store()
            for name in labels:
                self.up(conn, f"speech-{name}", "xml:11000002", name, xml="11000002", mdb=True)
            self.load(conn, stretch("11000002", "Karl Otto Müller", 20, "SPD", "2021-10-26", None))
            people, log = self.collect(conn)
        self.assertEqual([mp["mandates"] for mp in people.values()], [None, None])
        self.assertIn("mandates: 0 of 1 MdB ids matched to a person; 1 unmatched: 11000002 Karl Otto Müller", log)

    # Value: protects=a person keeps the Mandat when the Protokoll and the Stammdaten differ only by an accent;
    #   fails_when=the surname must match letter for letter; why_new=the two print Ahmetović differently;
    #   seam=collect_abgeordnete
    def test_an_accent_does_not_cost_the_mandat(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000003", "Adis Ahmetović", xml="11000003", mdb=True)
        self.load(conn, stretch("11000003", "Adis Ahmetovic", 20, "SPD", "2021-10-26", None))
        people, _ = self.collect(conn)
        self.assertTrue(people["Adis Ahmetović"]["mandates"])

    # Value: protects=a record this build did not read claims no Mandat; fails_when=the pooled stale evidence enters the
    #   join, where a reviewed same_person entry still leads from its DIP id to the Redner-ID; why_new=collect_abgeordnete
    #   adds stale records to its rows; seam=collect_abgeordnete
    def test_a_stale_record_claims_nothing(self):
        entry = {"ids": ["xml:11000009", "dip:9"], "evidence": "test", "reviewed": "2026-11-23"}
        with self.correction_file({"same_person": [entry]}):
            previous = self.open_store()
            self.up(previous, "roster-1", "dip:9", "Stella Stale", dip="9", mdb=True)
            registry.reconcile(previous)
            conn = self.next_build(previous)
            self.load(conn, stretch("11000009", "Stella Stale", 20, "SPD", "2021-10-26", None))
            people, log = self.collect(conn)
        self.assertFalse(people["Stella Stale"]["mandates"])
        self.assertIn("mandates: 0 of 1 MdB ids matched", log)


class RollCallNameTests(MandateFixture, unittest.TestCase):
    """Pass 4 of the Namensabgleich through the store: ``reconcile`` reads the
    MdB-Stammdaten and the days of the roll calls (the rule itself:
    tests/test_registry_evidence.py, StammdatenNameTests)."""
    MAAS = stretch("11000010", "Heiko Maas", 19, "SPD", "2017-10-24", "2021-10-27")
    BIO = "https://www.bundestag.de/abgeordnete/{}/M/maas_heiko-857754?subview=na"

    def ballot(self, conn, vote: str, day: str, name: str, party: str, folder: str) -> str:
        record = self.vote_up(conn, vote, name, party, self.BIO.format(folder))
        conn.execute("UPDATE votes SET date = ? WHERE id = ?", (day, vote))
        return record

    def persist(self, conn, order: int = 1) -> None:
        """A minister whose Rede prints no Fraktion, his roster record and his two ballots."""
        steps = [lambda: self.up(conn, "speech-1", "xml:11000010", "Heiko Maas", xml="11000010"),
                 lambda: self.up(conn, "roster-1", "dip:1984", "Heiko Maas, MdB, SPD", dip="1984", mdb=True, party="SPD"),
                 lambda: self.ballot(conn, "v1", "2018-02-01", "Maas, Heiko", "SPD", "biografien"),
                 lambda: self.ballot(conn, "v2", "2020-05-14", "Maas, Dr. h.c. Heiko", "SPD", "biografien20")]
        for step in steps[::order]:
            step()

    # Value: protects=Reden, Mandat, biography and Stimmen of one MdB stand on one page, in any persist order;
    #   fails_when=reconcile does not hand the Stammdaten or the roll-call days to the match, or moves the ballot without
    #   the roster record it already joined; why_new=Maas had 73 Reden on one page and 319 roll calls on another;
    #   seam=collect_abgeordnete
    def test_a_minister_gets_his_stimmen_and_his_roster_record(self):
        for order in (1, -1):
            with self.subTest(order=order):
                conn = self.open_store(f"order{order}.sqlite")
                self.persist(conn, order)
                self.load(conn, self.MAAS)
                people, _ = self.collect(conn)
                self.assertEqual(list(people), ["Heiko Maas"])
                maas = people["Heiko Maas"]
                self.assertEqual((sorted(vote["vote_id"] for vote in maas["votes"]), maas["is_mdb"], [m["mdb_id"] for m in maas["mandates"]]),
                                 (["v1", "v2"], True, ["11000010"]))

    # Value: protects=the join is a guess: it retires no person key, the page it replaced redirects, a replay groups like a
    #   fresh build, and without the Stammdaten a replay takes it back; fails_when=the pass runs among the durable merges or
    #   reads an earlier grouping; why_new=a durable alias would keep a wrong join for good; seam=reconcile
    def test_the_join_is_recomputed_and_leaves_no_alias(self):
        first = self.open_store()
        self.persist(first)
        registry.reconcile(first)
        apart = self.grouping(first)
        old_page = first.execute("SELECT person_id FROM person_records WHERE identity_key = 'dip:1984'").fetchone()[0]
        replay, fresh = self.next_build(first), self.open_store("fresh.sqlite")
        for conn in (replay, fresh):
            self.persist(conn)
            self.load(conn, self.MAAS)
            registry.reconcile(conn)
        self.assertEqual(self.grouping(replay), self.grouping(fresh))
        self.assertEqual((len(apart), len(self.grouping(fresh))), (3, 1))
        self.assertEqual(replay.execute("SELECT COUNT(*) FROM person_aliases").fetchone()[0], 0)
        person = replay.execute("SELECT DISTINCT person_id FROM person_records").fetchone()[0]
        with contextlib.redirect_stderr(io.StringIO()):
            mps, _lookup = member_rows.collect_abgeordnete(replay)
        self.assertEqual([mp["id"] for mp in mps], [person])
        self.assertIn(old_page, mps[0]["aliases"])
        without = self.next_build(replay)
        self.persist(without)
        registry.reconcile(without)
        self.assertEqual(self.grouping(without), apart)

    # Value: protects=the build log names every roll-call name no MdB of the Stammdaten fits, and says nothing without a
    #   file; fails_when=an unmatched name is only counted, or a build without Stammdaten names everybody; why_new=the three
    #   MdBs who entered after the Stand are the store's only ones, and a wrong or stale file would show here first;
    #   seam=build_site.log_unmatched_voters
    def test_the_log_names_the_roll_call_names_no_mdb_fits(self):
        def logged(totals):
            log = io.StringIO()
            with contextlib.redirect_stderr(log):
                build.log_unmatched_voters(totals)
            return log.getvalue()

        conn = self.open_store()
        self.persist(conn)
        self.ballot(conn, "v2", "2020-05-14", "Neu, Nora", "SPD", "biografien/neu")
        self.assertEqual(logged(registry.reconcile(conn)), "")
        self.load(conn, self.MAAS)
        totals = registry.reconcile(conn)
        self.assertEqual(logged(totals), "roll-call names: 1 fit no single MdB of the MdB-Stammdaten: Nora Neu\n")
        self.assertTrue(logged({"voters_unmatched": [f"Ada N{n}" for n in range(42)]}).endswith(", Ada N39 and 2 more\n"))


class MandateCollectTests(MandateFixture, unittest.TestCase):
    # Value: protects=one Mandat per Wahlperiode, newest first, with every Zugehörigkeit and the stored exclusive ends;
    #   fails_when=a switch starts a new Mandat, the Mandat ends with its first stretch, or an open end is closed;
    #   why_new=the store holds no Mandate, only Zugehörigkeiten; seam=collect_abgeordnete
    def test_mandates_are_the_unbroken_zugehoerigkeiten_of_a_wahlperiode(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000003", "Petra Wechsel", xml="11000003")
        self.load(conn,
                  stretch("11000003", "Petra Wechsel", 20, "SPD", "2021-10-26", "2024-06-01"),
                  stretch("11000003", "Petra Wechsel", 20, "CDU/CSU", "2024-06-01", "2025-03-26"),
                  stretch("11000003", "Petra Neuname", 21, "CDU/CSU", "2025-03-25", None))
        people, _ = self.collect(conn)
        self.assertEqual(people["Petra Wechsel"]["mandates"], [
            {"mdb_id": "11000003", "wahlperiode": 21, "valid_from": "2025-03-25", "valid_until": None, **NO_ELECTION,
             "zugehoerigkeiten": [{"party": "CDU/CSU", "valid_from": "2025-03-25", "valid_until": None}]},
            {"mdb_id": "11000003", "wahlperiode": 20, "valid_from": "2021-10-26", "valid_until": "2025-03-26", **NO_ELECTION,
             "zugehoerigkeiten": [{"party": "SPD", "valid_from": "2021-10-26", "valid_until": "2024-06-01"},
                                  {"party": "CDU/CSU", "valid_from": "2024-06-01", "valid_until": "2025-03-26"}]},
        ])
        self.assertEqual(people["Petra Wechsel"]["mandates_stand"], STAND)

    # Value: protects=a person gets birth year, gender and profession of the MdB id that is theirs, and each Mandat how it was won;
    #   a namesake without a Mandat gets neither; fails_when=the join goes by name, one Wahlperiode's Wahlkreis stands at another, or
    #   someone without an entry reads as an empty string; why_new=the fields left mps (schema 28); seam=collect_abgeordnete
    def test_the_background_of_an_mdb_reaches_the_person_with_the_mandat(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000003", "Petra Wechsel", xml="11000003")
        self.up(conn, "speech-2", "xml:999990009", "Petra Wechsel", xml="999990009", party=None)
        self.load(conn,
                  stretch("11000003", "Petra Wechsel", 20, "SPD", "2021-10-26", "2025-03-26"),
                  stretch("11000003", "Petra Wechsel", 21, "SPD", "2025-03-25", None),
                  angaben=[{"mdb_id": "11000003", "birth_year": 1970, "gender": "weiblich", "profession": "Ärztin"}],
                  mandate=[{"mdb_id": "11000003", "wahlperiode": 20, **LISTE}, {"mdb_id": "11000003", "wahlperiode": 21, **DIREKT}])
        registry.reconcile(conn)
        with contextlib.redirect_stderr(io.StringIO()):
            mps = member_rows.collect_abgeordnete(conn)[0]
        mdb, guest = sorted(mps, key=lambda mp: not mp["mandates"])
        self.assertEqual((mdb["birth_year"], mdb["gender"], mdb["profession"]), (1970, "weiblich", "Ärztin"))
        self.assertEqual([{field: mandate[field] for field in NO_ELECTION} for mandate in mdb["mandates"]], [DIREKT, LISTE])
        self.assertEqual((guest["birth_year"], guest["gender"], guest["profession"]), (None, None, None))
        self.assertFalse({"wahlkreis", "bundesland"} & mdb.keys())

    # Value: protects=a person who holds Mandate under two MdB ids gets birth year, gender and profession from the entry of the newest
    #   Mandat; fails_when=the entry of the older Mandat, or of the higher id, is taken; why_new=decision 8 of
    #   docs/plans/mdb-background.md, which no test held; seam=collect_abgeordnete; no_claim=that a known store has such a person
    def test_two_mdb_ids_of_one_person_give_the_entry_of_the_newest_mandat(self):
        for number, (newest, older) in enumerate((("11000004", "11000009"), ("11000009", "11000004"))):
            entry = {"ids": [f"xml:{newest}", f"xml:{older}"], "evidence": "test", "reviewed": "2027-01-02"}
            with self.subTest(newest=newest), self.correction_file({"same_person": [entry]}):
                conn = self.open_store(f"{number}.sqlite")
                for mdb_id in (newest, older):
                    self.up(conn, f"speech-{mdb_id}", f"xml:{mdb_id}", "Nora Zweimal", xml=mdb_id)
                self.load(conn,
                          stretch(newest, "Nora Zweimal", 21, "SPD", "2025-03-25", None),
                          stretch(older, "Nora Zweimal", 19, "SPD", "2017-10-24", "2021-10-27"),
                          angaben=[{"mdb_id": newest, "birth_year": 1970, "gender": "weiblich", "profession": "Ärztin"},
                                   {"mdb_id": older, "birth_year": 1971, "gender": None, "profession": "Studentin"}])
                people, _ = self.collect(conn)
                nora = people["Nora Zweimal"]
                self.assertEqual([mandate["mdb_id"] for mandate in nora["mandates"]], [newest, older])
                self.assertEqual((nora["birth_year"], nora["gender"], nora["profession"]), (1970, "weiblich", "Ärztin"))

    # Value: protects=a person the protocols know only under a reviewed placeholder Redner-ID still gets the Mandat;
    #   fails_when=the join reads the printed number alone; why_new=same_person names 999… ids for late arrivals;
    #   seam=collect_abgeordnete
    def test_a_person_known_under_a_placeholder_id_gets_the_mandat_of_the_real_one(self):
        entry = {"ids": ["xml:11000004", "xml:999980004"], "evidence": "test", "reviewed": "2026-11-23"}
        with self.correction_file({"same_person": [entry]}):
            conn = self.open_store()
            self.up(conn, "speech-1", "xml:999980004", "Nora Nachrückerin", xml="999980004")
            self.load(conn, stretch("11000004", "Nora Nachrückerin", 19, "SPD", "2019-11-01", "2021-10-27"))
            people, _ = self.collect(conn)
        self.assertEqual([m["mdb_id"] for m in people["Nora Nachrückerin"]["mandates"]], ["11000004"])

    # Value: protects=the data tell "no sign of a Mandat" ([]) from "a Mandat we cannot show" (null), with and without
    #   a loaded file; fails_when=both read the same, so the file claims someone held no Mandat; why_new=
    #   abgeordnete.json is read without the page's wording; seam=collect_abgeordnete
    def test_an_unknown_mandat_is_null_and_no_sign_of_one_is_an_empty_list(self):
        for loaded in (True, False):
            with self.subTest(loaded=loaded):
                conn = self.open_store(f"{loaded}.sqlite")
                self.up(conn, "roster-1", "dip:1", "Rita Roster", dip="1", mdb=True)
                self.vote_up(conn, "v1", "Viktor Votum", "SPD", "https://example.test/viktor")
                self.up(conn, "speech-1", "xml:999990009", "Gerd Gast", xml="999990009")
                if loaded:
                    self.load(conn, stretch("11000005", "Uwe Unbekannt", 20, "SPD", "2021-10-26", None))
                people, _ = self.collect(conn)
                self.assertEqual({name: mp["mandates"] for name, mp in people.items()},
                                 {"Rita Roster": None, "Viktor Votum": None, "Gerd Gast": []})
                self.assertEqual({mp["mandates_stand"] for mp in people.values()}, {STAND if loaded else None})

    # Value: protects=the build log counts and names the MdB ids that reach no page, and says nothing without a file;
    #   fails_when=the count is dropped, counts stretches instead of ids, or a build without Stammdaten warns;
    #   why_new=Done when "the join's unmatched ids are counted in the build log"; seam=collect_abgeordnete
    def test_the_log_counts_matched_and_unmatched_ids(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000006", "Ada Eins", xml="11000006")
        _, log = self.collect(conn)
        self.assertEqual(log, "")
        self.load(conn,
                  stretch("11000006", "Ada Eins", 20, "SPD", "2021-10-26", "2025-03-26"),
                  stretch("11000006", "Ada Eins", 21, "SPD", "2025-03-25", None),
                  stretch("11000008", "Cleo Drei", 21, "SPD", "2025-03-25", None),
                  stretch("11000007", "Bea Zwei", 20, "SPD", "2021-10-26", "2025-03-26"),
                  stretch("11000007", "Bea Zwo", 21, "SPD", "2025-03-25", None))
        _, log = self.collect(conn)
        self.assertEqual(log, "mandates: 1 of 3 MdB ids matched to a person; "
                              "2 unmatched: 11000007 Bea Zwo, 11000008 Cleo Drei\n")
        with mock.patch.object(member_rows, "UNMATCHED_MANDATES_LISTED", 1):
            _, log = self.collect(conn)
        self.assertEqual(log, "mandates: 1 of 3 MdB ids matched to a person; 2 unmatched: 11000007 Bea Zwo and 1 more\n")
        conn.execute("DELETE FROM mdb_zugehoerigkeiten WHERE mdb_id != '11000006'")
        _, log = self.collect(conn)
        self.assertEqual(log, "mandates: 1 of 1 MdB ids matched to a person\n")


class MembershipTests(MandateFixture, unittest.TestCase):
    """Who sits today (``membership``), and each person's latest Zugehörigkeit (``party``)."""
    KLINGE = stretch("11000020", "Lars Klinge", 21, "SPD", "2025-03-25", None)
    GRUEN = "BÜNDNIS 90/DIE GRÜNEN"

    def sitting(self, conn, number: str, day: str) -> str:
        conn.execute("INSERT OR IGNORE INTO protocols(id, document_number, date, created_at, updated_at) VALUES (?, ?, ?, '', '')",
                     (f"pr-{number}", number, day))
        return f"pr-{number}"

    def roll_call(self, conn, vote: str, day: str, *ballots: tuple[str, str], number: str = "21/50", counted: int | None = None) -> None:
        """One namentliche Abstimmung; ``counted`` is how many the page's totals add up to (default: everyone listed)."""
        for name, party in ballots:
            surname = name.split(",")[0].lower()
            record = self.vote_up(conn, vote, name, party, f"https://www.bundestag.de/abgeordnete/biografien/X/{surname}-{sum(map(ord, surname))}")
            conn.execute("UPDATE vote_members SET party_id = (SELECT id FROM parties WHERE name = ?) WHERE vote_id = ? AND mp_id = ?",
                         (party, vote, record))
        conn.execute("UPDATE votes SET protocol_id = ?, date = ?, yes_count = ?, no_count = 0, abstain_count = 0, absent_count = 0 WHERE id = ?",
                     (self.sitting(conn, number, day), day, len(ballots) if counted is None else counted, vote))

    def states(self, people: dict[str, dict[str, Any]]) -> dict[str, str | None]:
        return {name: mp["membership"] for name, mp in people.items()}

    # Value: protects=the list of current MdBs is the newest roll call: a minister DIP does not call MdB is on it, someone
    #   who left is not although the Stammdaten and DIP still list the Mandat, and someone who entered after the Stand is;
    #   fails_when=membership is read from the DIP roster or the Stammdaten while a roll call exists; why_new=Merz stood
    #   among the other Redner, Habeck among the current MdBs; seam=collect_abgeordnete
    def test_the_newest_roll_call_says_who_sits_today(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000020", "Lars Klinge", xml="11000020")
        self.up(conn, "roster-2", "dip:2", "Robert Weg, MdB, BÜNDNIS 90/DIE GRÜNEN", dip="2", mdb=True, party=self.GRUEN, wahlperiode=[20, 21])
        self.up(conn, "speech-2", "xml:11000021", "Robert Weg", xml="11000021", party=self.GRUEN)
        self.up(conn, "speech-3", "xml:11000022", "Nora Neu", xml="11000022", party="CDU/CSU")
        self.up(conn, "speech-4", "xml:999990009", "Gerd Gast", xml="999990009")
        self.load(conn, self.KLINGE, stretch("11000021", "Robert Weg", 21, self.GRUEN, "2025-03-25", None))
        self.roll_call(conn, "v9", "2026-01-30", ("Klinge, Lars", "SPD"), ("Weg, Robert", self.GRUEN))
        self.roll_call(conn, "v10", "2026-12-11", ("Klinge, Lars", "SPD"), ("Neu, Nora", "CDU/CSU"))
        people, _ = self.collect(conn)
        self.assertEqual(self.states(people), {"Lars Klinge": "current", "Robert Weg": "former", "Nora Neu": "current", "Gerd Gast": None})
        self.assertEqual({json.dumps(mp["membership_basis"]) for mp in people.values()},
                         {'{"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}'})
        self.assertFalse(people["Lars Klinge"]["is_mdb"], "is_mdb stays the DIP roster's biography flag")
        self.assertEqual(people["Robert Weg"]["mandate_wahlperioden"], [21])

    # Value: protects=an MdB who has only voted has a page, under the name as people say it, so the list of current MdBs is
    #   complete; fails_when=a page needs a Rede or a roster row, or the heading keeps the roll call's "surname, given name";
    #   why_new=Gerhard Trabert sits in the Bundestag with 100 roll calls and had no page; seam=collect_abgeordnete
    def test_an_mdb_who_only_voted_has_a_page(self):
        conn = self.open_store()
        self.roll_call(conn, "v1", "2026-12-11", ("Trabert, Dr. Gerhard", "Die Linke"))
        registry.reconcile(conn)
        mps, lookup = member_rows.collect_abgeordnete(conn)
        self.assertEqual([(mp["name"], mp["membership"], mp["has_page"]) for mp in mps],
                         [("Dr. Gerhard Trabert", "current", True)])
        self.assertIn(mps[0]["id"], lookup.values())
        self.assertTrue(mps[0]["has_page"])

    # Value: protects=nobody is called a former MdB who may sit in the Bundestag: not someone who entered after the roll call
    #   (a later Mandat in the Stammdaten, a returning MdB's later Rede for a Fraktion, or only DIP's list), nor someone DIP lists for an
    #   office; a person who left stays former when they speak later for the Bundesregierung; fails_when=everyone with any
    #   sign of a Mandat who is not on the roll call is former; why_new=the next roll call can be weeks away, and DIP
    #   lists the Wehrbeauftragte Königshaus as an MdB of WP 18; seam=collect_abgeordnete
    def test_only_a_proven_and_ended_mandat_makes_a_former_mdb(self):
        conn = self.open_store()
        self.load(conn, stretch("11000031", "Spät Stamm", 21, "SPD", "2026-12-15", None),
                  stretch("11000032", "Otto Amt", 20, "SPD", "2021-10-26", "2025-03-26"),
                  stretch("11000033", "Rita Rede", 19, "SPD", "2017-10-24", "2021-10-27"),
                  stretch("11000036", "Stella Still", 19, "SPD", "2017-10-24", "2021-10-27"))
        for number, name in (("31", "Spät Stamm"), ("32", "Otto Amt"), ("33", "Rita Rede"), ("35", "Hugo Wehr"), ("36", "Stella Still")):
            self.up(conn, f"speech-{number}", f"xml:110000{number}", name, xml=f"110000{number}")
        self.up(conn, "roster-34", "dip:34", "Dora Dip, MdB, SPD", dip="34", mdb=True, party="SPD", wahlperiode=[21])
        self.up(conn, "roster-35", "dip:35", "Hugo Wehr, MdB, FDP", dip="35", mdb=True, party="FDP", wahlperiode=[18])
        self.roll_call(conn, "v1", "2026-12-11", ("Alt, Anna", "SPD"))
        later = self.sitting(conn, "21/117", "2027-01-13")
        conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, created_at, updated_at) VALUES ('a1', ?, 1, '', '')", (later,))
        for sequence, name, fraktion, side in ((1, "Rita Rede", "SPD", None), (2, "Otto Amt", None, "Bundesregierung")):
            conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, mp_id, fraktion, sprechrolle, sequence, created_at, updated_at) "
                         "SELECT ?, ?, 'a1', id, ?, ?, ?, '', '' FROM mps WHERE display_name = ?", (name, later, fraktion, side, sequence, name))
        people, _ = self.collect(conn)
        self.assertEqual(self.states(people), {"Spät Stamm": None, "Otto Amt": "former", "Rita Rede": None, "Dora Dip": None,
                                               "Hugo Wehr": None, "Stella Still": "former", "Anna Alt": "current"})
        self.assertTrue(people["Stella Still"]["has_page"], "a row of the list links to a page")

    # Value: protects=before the first roll call of a new Wahlperiode the open Mandate and DIP's newcomers say who sits, and
    #   without the Stammdaten DIP alone; a list shorter than the page's totals makes nobody a former MdB; fails_when=the
    #   last roll call of the old Wahlperiode stays the measure after an election, the Stammdaten hide a newcomer, an MdB
    #   in an office DIP does not call MdB is former, or an incomplete list counts; why_new=WP 22 begins one day and its
    #   first roll call comes weeks later; seam=collect_abgeordnete
    def test_the_measure_before_the_first_roll_call_and_after_a_cut_list(self):
        mia, nils, olga = "Mia Amt", "Nils Neu", "Olga Alt"
        dip, file = ("dip",), ("dip", "stammdaten")
        for number, (sources, stated, basis, expected) in enumerate((
            (file, 1, ("roll_call", "2026-02-01"), {mia: "current", nils: None, olga: "former"}),
            (file, 2, ("stammdaten", "2026-04-29"), {mia: "current", nils: "current", olga: "former"}),
            (file, None, ("stammdaten", "2026-04-29"), {mia: "current", nils: "current", olga: "former"}),
            (dip, None, ("dip", None), {mia: None, nils: "current", olga: "former"}),
            ((), None, None, {mia: None, olga: None}),
        )):
            with self.subTest(sources=sources, stated=stated):
                conn = self.open_store(f"{number}.sqlite")
                self.up(conn, "speech-1", "xml:11000041", mia, xml="11000041")
                self.up(conn, "roster-3", "dip:3", f"{olga}, MdB, SPD", dip="3", mdb=True, party="SPD", wahlperiode=[20])
                if "dip" in sources:
                    self.up(conn, "roster-2", "dip:2", f"{nils}, MdB, SPD", dip="2", mdb=True, party="SPD", wahlperiode=[21])
                if "stammdaten" in sources:
                    self.load(conn, stretch("11000041", mia, 20, "SPD", "2021-10-26", "2025-03-26"),
                              stretch("11000041", mia, 21, "SPD", "2025-03-25", None))
                self.roll_call(conn, "v1", "2025-01-30", ("Amt, Mia", "SPD"), ("Alt, Olga", "SPD"), number="20/210")
                self.sitting(conn, "21/1", "2025-03-25")
                if stated:
                    self.roll_call(conn, "v2", "2026-02-01", ("Amt, Mia", "SPD"), number="21/40", counted=stated)
                people, _ = self.collect(conn)
                found = people[olga]["membership_basis"]
                self.assertEqual((found["source"], found["date"]) if found else None, basis)
                states = self.states(people)
                self.assertEqual({name: states[name] for name in expected}, expected)

    # Value: protects=the Fraktion of a page and of the list is the person's latest Zugehörigkeit: the Stammdaten's last one,
    #   or a roll call's from after the day they prove; the record's own only where neither says anything; fails_when=DIP's
    #   or the speaker record's Fraktion wins, a roll call older than a switch in the Stammdaten wins, or a switch after the
    #   Stand is missed; why_new=Caren Lay's page read "Gruppe Die Linke" in WP 21, Volker Wissing's "FDP";
    #   seam=collect_abgeordnete
    def test_the_fraktion_is_the_latest_zugehoerigkeit(self):
        conn = self.open_store()
        see, frei, wechsel, spaeter, rede = "Cara See", "Volker Frei", "Wilma Wechsel", "Sven Später", "Rita Rede"
        for name, number, party in ((see, "51", "Gruppe Die Linke"), (frei, "52", "FDP"), (wechsel, "53", "SPD"), (spaeter, "54", "SPD"),
                                    (rede, "55", "FDP")):
            self.up(conn, f"speech-{number}", f"xml:110000{number}", name, xml=f"110000{number}", party=party)
        self.load(conn,
                  stretch("11000051", see, 20, "Gruppe Die Linke", "2024-02-02", "2025-03-26"),
                  stretch("11000051", see, 21, "Die Linke", "2025-03-25", None),
                  stretch("11000052", frei, 20, "FDP", "2021-10-26", "2024-11-08"),
                  stretch("11000052", frei, 20, "fraktionslos", "2024-11-08", "2025-03-26"),
                  stretch("11000053", wechsel, 21, "SPD", "2025-03-25", "2026-03-01"),
                  stretch("11000053", wechsel, 21, "fraktionslos", "2026-03-01", None),
                  stretch("11000054", spaeter, 21, "SPD", "2025-03-25", None))
        # Newest first, so no record's own Fraktion is that of its newest roll call.
        self.roll_call(conn, "v3", "2026-12-11", ("Später, Sven", "CDU/CSU"), ("Neu, Nora", "SPD"), ("See, Cara", "Die Linke"))
        self.roll_call(conn, "v2", "2026-01-30", ("Wechsel, Wilma", "SPD"), ("Später, Sven", "SPD"), ("Neu, Nora", "FDP"), ("See, Cara", "Die Linke"))
        self.roll_call(conn, "v1", "2024-01-30", ("Frei, Volker", "FDP"), number="20/150")
        people, _ = self.collect(conn)
        self.assertEqual({name: mp["party"] for name, mp in people.items()},
                         {see: "Die Linke", frei: "fraktionslos", wechsel: "fraktionslos", spaeter: "CDU/CSU", "Nora Neu": "SPD", rede: "FDP"})


def mandate(wahlperiode: int, valid_from: str, valid_until: str | None, *zugehoerigkeiten: tuple[str, str, str | None]) -> dict[str, Any]:
    return {**LISTE, "mdb_id": "11000001", "wahlperiode": wahlperiode, "valid_from": valid_from, "valid_until": valid_until,
            "zugehoerigkeiten": [{"party": party, "valid_from": von, "valid_until": until} for party, von, until in zugehoerigkeiten]}


def person(**fields: Any) -> dict[str, Any]:
    return {"id": "p-1", "name": "Ada Beispiel", "is_mdb": True, "mandates_stand": STAND, **fields}


def text_of(markup: str) -> str:
    """The words a reader sees, with one space between cells and lines."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def section(markup: str, heading: str) -> str | None:
    """The markup of the page section under ``heading``, or None without one."""
    return next((body for body in re.findall(r"<section[^>]*>(.*?)</section>", markup, re.S) if f"<h2>{heading}</h2>" in body), None)


class MandateSectionTests(unittest.TestCase):
    CAPTION = "Mandate und Zugehörigkeit"
    ORIGIN = "Quelle: MdB-Stammdaten des Deutschen Bundestages, Stand 29.04.2026 Mandate und Zugehörigkeit"
    SINCE = "Mandate sind ab der 18. Wahlperiode erfasst; Änderungen nach dem 29.04.2026 fehlen."
    SWITCH = "Am Tag eines Wechsels zählt die neue Zugehörigkeit."
    BARTSCH = [
        mandate(21, "2025-03-25", None, ("Die Linke", "2025-03-25", None)),
        mandate(20, "2021-10-26", "2025-03-26", ("Die Linke", "2021-10-26", "2023-12-06"),
                ("fraktionslos", "2023-12-06", "2024-02-02"), ("Gruppe Die Linke", "2024-02-02", "2025-03-26")),
    ]

    def shown(self, **fields: Any) -> str:
        """The words of the section with what the sources say about the person."""
        return text_of(section(abgeordnete.person_page(person(**fields)), "Überblick"))

    # Value: protects=each Mandat and Zugehörigkeit with its last day, not the stored exclusive end; fails_when=an end is
    #   one day late, an open Mandat gets an end, or a stretch is missing; why_new=valid_until is the first day after;
    #   seam=person_page
    def test_the_table_shows_last_days_and_every_stretch(self):
        markup = abgeordnete.person_page(person(mandates=self.BARTSCH))
        table = re.search(r"<tbody>(.*?)</tbody>", section(markup, "Überblick"), re.S).group(1)
        rows = [[text_of(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)] for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)]
        self.assertEqual(rows, [
            ["seit 25.03.2025", "Landesliste Berlin", "Die Linke"],
            ["26.10.2021 bis 25.03.2025", "Landesliste Berlin",
             "Die Linke bis 05.12.2023 fraktionslos 06.12.2023 bis 01.02.2024 Gruppe Die Linke ab 02.02.2024"],
        ])
        self.assertEqual(re.findall(r'<th scope="row">(\d+\.)', table), ["21.", "20."])
        self.assertIn('<time datetime="2023-12-05">05.12.2023</time>', table)

    # Value: protects=birth year and profession under the Stammdaten's own origin line, and per Wahlperiode how the Mandat was won: a
    #   Landesliste Mandat names the Wahlkreis as the one the person stood in, and both Länder where they differ; fails_when=the page
    #   says that a list member won a Wahlkreis, prints a Land code, or names abgeordnetenwatch.de; why_new=schema 28; seam=person_page
    def test_the_sheet_says_who_the_mdb_is_and_how_each_mandat_was_won(self):
        mandates = [{**mandate(21, "2025-03-25", None, ("SPD", "2025-03-25", None)), **DIREKT, "landesliste": "NW"},
                    {**mandate(20, "2021-10-26", "2025-03-26", ("SPD", "2021-10-26", "2025-03-26")), **LISTE},
                    {**mandate(19, "2017-10-24", "2021-10-27", ("SPD", "2017-10-24", "2021-10-27")), **DIREKT, "mandatsart": "Landesliste", "landesliste": "NW"},
                    {**mandate(18, "2013-10-22", "2017-10-25", ("SPD", "2013-10-22", "2017-10-25")), **DIREKT, "mandatsart": "Landesliste", "landesliste": "BW"}]
        markup = section(abgeordnete.person_page(person(mandates=mandates, birth_year=1970, profession="Ärztin", gender="weiblich")), "Überblick")
        table = re.search(r"<tbody>(.*?)</tbody>", markup, re.S).group(1)
        self.assertEqual([text_of(re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)[1]) for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)], [
            "Direkt gewählt im Wahlkreis 86 Aachen I, Nordrhein-Westfalen",
            "Landesliste Berlin",
            "Landesliste Nordrhein-Westfalen, angetreten im Wahlkreis 86 Aachen I",
            "Landesliste Baden-Württemberg, angetreten im Wahlkreis 86 Aachen I, Nordrhein-Westfalen",
        ])
        self.assertIn("Quelle: MdB-Stammdaten des Deutschen Bundestages, Stand 29.04.2026 Geburtsjahr 1970 Beruf Ärztin Mandate und Zugehörigkeit",
                      text_of(markup))
        self.assertNotIn("abgeordnetenwatch", markup)
        for missing in ("birth_year", "profession"):
            words = self.shown(**{"mandates": mandates, "birth_year": 1970, "profession": "Ärztin", missing: None})
            self.assertEqual([label for label in ("Geburtsjahr", "Beruf") if label in words], ["Beruf" if missing == "birth_year" else "Geburtsjahr"])

    # Value: protects=the origin line always, the note on days of change only where there is one; fails_when=the Stand is
    #   missing or a single Zugehörigkeit speaks of a change; why_new=the plan's text table; seam=person_page
    def test_the_origin_line_and_the_note_on_changes(self):
        both = self.shown(mandates=self.BARTSCH)
        self.assertIn(self.ORIGIN, both)
        self.assertIn(f"{self.SINCE} {self.SWITCH}", both)
        single = self.shown(mandates=self.BARTSCH[:1])
        self.assertIn(self.ORIGIN, single)
        self.assertIn(self.SINCE, single)
        self.assertNotIn(self.SWITCH, single)

    # Value: protects=a Wahlperiode the page shows votes of but the Stammdaten know no Mandat in is named;
    #   fails_when=a member who entered after the Stand reads as no member; why_new=Breilmann and Zschau in WP 21;
    #   seam=person_page
    def test_votes_in_a_wahlperiode_without_a_mandat_are_named(self):
        votes = [{"vote_id": f"v{n}", "vote": "yes", "date": day, "title": "T", "document_number": number}
                 for n, (number, day) in enumerate((("21/90", "2026-06-01"), ("20/10", "2022-01-01"), (None, "2022-01-01")))]
        note = ("Für die 21. Wahlperiode nennen die MdB-Stammdaten (Stand 29.04.2026) kein Mandat; diese Seite führt aber "
                "Stimmen aus namentlichen Abstimmungen dieser Wahlperiode.")
        shown = self.shown(mandates=self.BARTSCH[1:], votes=votes)
        self.assertEqual(shown.count("kein Mandat"), 1)
        self.assertIn(note, shown)
        self.assertNotIn("kein Mandat", self.shown(mandates=self.BARTSCH, votes=votes))

    # Value: protects=the three states without a table: not assigned, no file loaded, no sign of a Mandat; fails_when=a
    #   page claims that someone held no Mandat, or shows an empty table; why_new=29 pages have a Mandat and no entry;
    #   seam=person_page
    def test_the_states_without_a_table(self):
        self.assertIn("Mandate nicht zugeordnet Dieser Seite ist kein Eintrag der MdB-Stammdaten (Stand 29.04.2026) zugeordnet.",
                      self.shown(mandates=None))
        self.assertIn("Mandate nicht verfügbar Dieser Datenstand enthält keine MdB-Stammdaten.",
                      self.shown(mandates=None, is_mdb=False, mandat_in_protocols=True, mandates_stand=None))
        self.assertNotIn("Mandat", self.shown(mandates=[], is_mdb=False))
        for fields in ({"mandates": None}, {"mandates": [], "is_mdb": False}):
            self.assertNotIn(self.CAPTION, self.shown(**fields))

    # Value: protects=the Überblick does not deny Stammdaten the table below it shows, and the page names the
    #   MdB-Stammdaten exactly where their rows stand; fails_when=both statements stand on one page; why_new=140 pages
    #   have Mandate and no biography; seam=person_page
    def test_overview_and_origin_agree_with_the_section(self):
        denial, origin = "Keine weiteren Stammdaten verfügbar.", "Quelle: MdB-Stammdaten"
        bare = abgeordnete.person_page(person(mandates=self.BARTSCH))
        self.assertNotIn(denial, bare)
        self.assertIn(origin, text_of(bare))
        unmatched = abgeordnete.person_page(person(mandates=None))
        self.assertIn(denial, section(unmatched, "Überblick"))
        self.assertNotIn(origin, text_of(unmatched))

    # Value: protects=the page names a source exactly where it supplied something: DIP, the protocols, bundestag.de; fails_when=a source is named by default; why_new=every page named DIP and
    #   abgeordnetenwatch.de, though no page of the store of 2026-12-24 has a field from the second and 239 have none
    #   from the first; seam=person_page
    # Extended by /gstack-ship test coverage audit.
    # Value: protects=a profile is linked once, under the sheet, and named by its host: no field of the page comes from it (schema 28);
    #   fails_when=a profile reads as the source of the fields beside it, or is linked twice or not at all;
    #   why_new=only a bundestag.de profile without fields was tested; seam=none;
    #   no_claim=that the address opens (no request)
    def test_the_page_names_only_sources_that_supplied_something(self):
        def sources(**fields: Any) -> list[str]:
            page = text_of(abgeordnete.person_page(person(mandates=[], is_mdb=False, **fields)).split("<h1>", 1)[1])
            return re.findall(r"Quelle: (Personendaten des DIP|abgeordnetenwatch\.de|Plenarprotokolle des Bundestages|bundestag\.de)", page)

        self.assertEqual(sources(), [])
        self.assertEqual(sources(wahlperioden=[21]), ["Personendaten des DIP"])
        self.assertEqual(sources(speeches=[speech("21/5", "T")]), ["Plenarprotokolle des Bundestages"])
        self.assertEqual(sources(votes=[vote("21/5", "yes")]), ["bundestag.de"])

        def profile_links(url: str, **fields: Any) -> list[str]:
            page = abgeordnete.person_page(person(mandates=[], is_mdb=False, profile_url=url, **fields))
            return [text_of(words) for words in re.findall(rf'<a [^>]*href="{re.escape(url)}"[^>]*>(.*?)</a>', page)]

        watch, bundestag = "https://www.abgeordnetenwatch.de/profile/ada", "https://www.bundestag.de/abgeordnete/ada"
        self.assertEqual(profile_links(watch), ["Profil auf abgeordnetenwatch.de"])
        self.assertEqual(profile_links(watch, wahlperioden=[21]), ["Profil auf abgeordnetenwatch.de"])
        self.assertEqual(profile_links(bundestag, wahlperioden=[21]), ["Profil auf bundestag.de"])

    # Value: protects=dates as the site writes them and an excerpt that shows where it was cut; fails_when=an ISO date is
    #   printed, or a cut sentence reads as a whole one; why_new=both stood on 1,600 pages; seam=person_page
    def test_rows_print_german_dates_and_mark_a_cut_excerpt(self):
        speeches = [{**speech("21/5", "Kurz"), "snippet": "Danke."}, {**speech("21/5", "Lang"), "char_count": 900, "snippet": ("x" * 222 + " Meine Damen und Herren")[:240]}]
        markup = abgeordnete.person_page(person(speeches=speeches, votes=[vote("21/5", "yes")]))
        text = text_of(markup.split("<h1>", 1)[1])
        self.assertEqual(text.count("01.05.2025"), 3)
        self.assertNotIn("2025-05-01", text)
        self.assertIn("Danke. ", text)
        self.assertNotIn("Danke. …", text)
        self.assertIn("Meine Damen und …", text)
        self.assertNotIn("und H", text)

    # Value: protects=an excerpt cut right after a word shows the cut too: the store strips the space behind it, so it is
    #   239 long; fails_when=the cut is read from the length alone; why_new=8,979 excerpts printed as whole; seam=excerpt
    def test_an_excerpt_cut_after_a_word_is_marked_and_keeps_the_word(self):
        cut = "x" * 224 + " zu stellen ab."
        self.assertEqual(len(cut), 239)
        self.assertEqual(abgeordnete.excerpt({"snippet": cut, "char_count": 3466}), cut + " …")
        self.assertEqual(abgeordnete.excerpt({"snippet": cut, "char_count": 239}), cut)

    # Value: protects=the sources page says when a shown end is a day early: only for a Mandat of the same Wahlperiode;
    #   fails_when=the sentence also covers the constituent day, where the old Mandat keeps its last day; why_new=1,944
    #   Mandate contradicted the wider sentence; seam=quellen.page
    def test_the_sources_page_limits_the_earlier_end_to_one_wahlperiode(self):
        self.assertIn("Beginnt am letzten Tag eines Mandats in derselben Wahlperiode ein anderes desselben Zusammenschlusses, "
                      "steht dort der Vortag als Ende.", quellen.page())

    # Value: protects=source text never becomes markup; fails_when=a party name is written unescaped; why_new=a new
    #   renderer of store text; seam=person_page
    def test_names_are_escaped(self):
        markup = abgeordnete.person_page(person(mandates=[mandate(21, "2025-03-25", None, ("<b>A&B</b>", "2025-03-25", None))]))
        self.assertIn("&lt;b&gt;A&amp;B&lt;/b&gt;", markup)
        self.assertNotIn("<b>A", markup)


def vote(number: str | None, direction: str, day: str = "2025-05-01", title: str = "T") -> dict[str, Any]:
    return {"vote_id": f"{number}-{title}-{direction}", "vote": direction, "date": day, "title": title, "document_number": number}


def speech(number: str | None, heading: str, day: str = "2025-05-01") -> dict[str, Any]:
    return {"document_number": number, "heading": heading, "date": day, "page": 1}


class WahlperiodeGroupTests(MandateFixture, unittest.TestCase):
    def groups(self, markup: str, heading: str) -> list[tuple[str, bool, str]]:
        """(summary text, starts open, body) of each Wahlperiode under a page heading."""
        return [(text_of(summary), "open" in attributes.split(), body) for attributes, summary, body in re.findall(
            r'<details class="fold"([^>]*)><summary>(.*?)</summary>(.*?)</details>', section(markup, heading) or "", re.S)]

    # Value: protects=both lists in one group per Wahlperiode, newest first and alone open, the unknown one last, rows in
    #   their order; fails_when=a row moves to another group, is dropped or reordered; why_new=a page was one list of up
    #   to 742 votes; seam=person_page
    def test_lists_are_grouped_by_wahlperiode(self):
        markup = abgeordnete.person_page(person(
            mandates=[], speech_count=5,
            speeches=[speech("21/5", "Rede A"), speech("21/4", "Rede B"), speech(None, "Rede C"), speech("9/9", "Rede D"), speech("20/9", "Rede E")],
            votes=[vote("21/5", "yes", title="Stimme A"), vote("20/9", "absent", title="Stimme B"), vote("20/8", "no", title="Stimme C")],
            vote_tally={"yes": 1, "no": 1, "abstain": 0, "absent": 1}))
        speeches = self.groups(markup, "Reden im Bundestag")
        self.assertEqual([group[:2] for group in speeches], [
            ("21. Wahlperiode · 2 Reden", True), ("20. Wahlperiode · 1 Rede", False), ("9. Wahlperiode · 1 Rede", False),
            ("Wahlperiode unbekannt · 1 Rede", False)])
        self.assertEqual([re.findall(r"Rede [A-E]", body) for _, _, body in speeches],
                         [["Rede A", "Rede B"], ["Rede E"], ["Rede D"], ["Rede C"]])
        votes = self.groups(markup, "Namentliche Abstimmungen")
        self.assertEqual([group[:2] for group in votes], [
            ("21. Wahlperiode · 1 Stimme abgegeben", True), ("20. Wahlperiode · 1 Stimme abgegeben, 1 nicht abgegeben", False)])
        self.assertEqual([re.findall(r"Stimme [A-C]", body) for _, _, body in votes], [["Stimme A"], ["Stimme B", "Stimme C"]])
        self.assertIn("<summary><h3>21. Wahlperiode", markup)

    # Value: protects=the group counts add up to the figures in the page head; fails_when=nicht abgegebene Stimmen are
    #   counted as cast or a group is left out; why_new=two counts of one thing on one page; seam=store+renderer
    def test_group_counts_add_up_to_the_page_head(self):
        conn = self.open_store()
        mp_id = self.up(conn, "speech-1", "xml:11000006", "Ada Eins", xml="11000006", party="SPD")
        sittings = {"pp-20": ("20/9", "2025-02-01"), "pp-21": ("21/1", "2025-03-25")}
        for protocol_id, (number, day) in sittings.items():
            conn.execute("INSERT INTO protocols(id, document_number, date, created_at, updated_at) VALUES (?, ?, ?, '', '')",
                         (protocol_id, number, day))
        directions = [("pp-20", "yes"), ("pp-20", "no"), ("pp-20", "absent"), ("pp-21", "abstain"), ("pp-21", "absent"), (None, "yes")]
        for index, (protocol_id, direction) in enumerate(directions):
            conn.execute("INSERT INTO votes(id, protocol_id, date, title, top_link_step, created_at, updated_at) "
                         "VALUES (?, ?, '2025-03-25', 'T', 'none', '', '')", (f"v{index}", protocol_id))
            conn.execute("INSERT INTO vote_members(vote_id, mp_id, vote) VALUES (?, ?, ?)", (f"v{index}", mp_id, direction))
        people, _ = self.collect(conn)
        markup = abgeordnete.person_page(people["Ada Eins"])
        # 2025-03-25 is the last day of WP 20 and the first of WP 21: the sitting's number decides, not the date.
        self.assertEqual([summary for summary, _, _ in self.groups(markup, "Namentliche Abstimmungen")], [
            "21. Wahlperiode · 1 Stimme abgegeben, 1 nicht abgegeben",
            "20. Wahlperiode · 2 Stimmen abgegeben, 1 nicht abgegeben",
            "Wahlperiode unbekannt · 1 Stimme abgegeben"])
        self.assertIn("Stimmen in namentlichen Abstimmungen 4 ", text_of(markup))

    # Value: protects=a page without Reden or votes keeps its sentence and gets no empty group; fails_when=grouping
    #   swallows the empty state; why_new=both lists now go through one helper; seam=person_page
    def test_empty_lists_keep_their_sentence(self):
        markup = abgeordnete.person_page(person())
        self.assertNotIn("<details", markup)
        self.assertIn("In den erfassten Plenarprotokollen wurden keine Reden erkannt.", markup)
        self.assertIn("Keine namentlichen Abstimmungen erfasst.", markup)

    # Value: protects=a printed Personenseite holds every row, as it did before the groups; fails_when=the print rule is
    #   dropped or moved out of @media print; why_new=closed details print closed; seam=site.css;
    #   no_claim=the rule's effect in a browser (checked by hand)
    def test_printing_opens_every_group(self):
        css = (_support.SCRIPTS / "render" / "assets" / "site.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"@media print \{[^@]*\.fold::details-content \{ content-visibility: visible; [^}]*\}")


class PersonRowTests(MandateFixture, unittest.TestCase):
    """What one row of a Personenseite says about a Rede, a Beitrag or a Stimme."""

    @staticmethod
    def rows(heading: str, **fields: Any) -> list[Element]:
        page = parse(abgeordnete.person_page(person(mandates=[], **fields)))
        (part,) = [part for part in page.all("section") if part.one("h2").text() == heading]
        return part.all("li", class_="vrow")

    # Value: protects=a Rede is titled by its subject, names the procedure and leads to the Rede; fails_when=a title opens with a procedure
    #   and fifteen names, an Antrag's wording stands without the Fraktion that tabled it, or the link ends at the top of a Dossier of 200
    #   Reden; why_new=all three on 1,600 pages; seam=person_page
    def test_a_rede_is_titled_by_its_subject_and_links_to_itself(self):
        (row,) = self.rows("Reden im Bundestag", speeches=[{
            **speech("21/5", "4. a) Beratung des Antrags der Abgeordneten Karl Muster, Eva Beispiel, weiterer Abgeordneter und der Fraktion der "
                             "AfD Windkraft im Wald b) Beratung des Antrags der Fraktion der SPD Anderes"),
            "rede_id": "ID2100500100", "item_index": 3, "page": "14405"}])
        link = row.one("h4").one("a")
        self.assertEqual(link.text(), "Windkraft im Wald")
        self.assertEqual(link["href"], "../protocols/plenarprotokoll-21-5.html#speech-3-ID2100500100")
        self.assertEqual(row.one("p", class_="note").text(), "BT-PlPr. 21/5, S. 14405 · Beratung des Antrags der Fraktion der AfD und weitere Punkte")

    # Value: protects=the page says who the person is before it says how old its data is; fails_when=the release and the newest Sitzung
    #   stand between a name and its Fraktion; why_new=DESIGN.md Page head, changed 2026-12-27; seam=person_page
    def test_the_fraktion_stands_right_under_the_name(self):
        head = parse(abgeordnete.person_page(person(), newest=shell.Sitting("21/5", "2025-05-15"))).one("div", class_="page-head")
        self.assertEqual([" ".join(sorted(child.classes)) or child.tag for child in head.children if isinstance(child, Element)],
                         ["back", "h1", "person-line", "stand"])

    # Value: protects=a source named in words is set as words, a numbered place in mono; fails_when=a sentence such as "Plenarprotokolle
    #   des Bundestages, bei jeder Rede genannt" is set in the typewriter face; why_new=DESIGN.md Typography, changed 2026-12-27; seam=person_page
    def test_sources_named_in_words_are_set_as_words(self):
        page = parse(abgeordnete.person_page(person(speeches=[speech("21/5", "Wald")], speech_count=1, votes=[vote("21/5", "yes")], wahlperioden=[21])))
        named = {item.text(): "words" in item.classes for item in page.all("span", class_="ref")}
        self.assertEqual(named, dict.fromkeys(named, True))
        self.assertIn("Plenarprotokolle des Bundestages, bei jeder Rede genannt", named)

    # Value: protects=the head counts what the page lists: Reden, the other Beiträge, and Stimmen of whoever could cast one;
    #   fails_when=889 Beiträge go unmentioned, or a member of a Landesregierung stands there with "0 Stimmen"; why_new=both; seam=person_page
    def test_the_head_counts_what_the_page_holds(self):
        def figures(**fields: Any) -> tuple[list[str], list[str]]:
            page = parse(abgeordnete.person_page(person(**fields)))
            return ([item.text() for item in page.one("dl", class_="figures").all("div")],
                    [heading.text() for heading in page.all("h2")])

        guest, sections = figures(is_mdb=False, speech_count=3, contribution_count=1200, contribution_counts={"zwischenfrage": 1200})
        self.assertEqual(guest, ["Reden 3", "Weitere Beiträge 1.200"])
        self.assertNotIn("Namentliche Abstimmungen", sections)
        mdb, sections = figures(speech_count=3)
        self.assertEqual(mdb, ["Reden 3", "Stimmen in namentlichen Abstimmungen 0"])
        self.assertIn("Namentliche Abstimmungen", sections)
        voted, _ = figures(is_mdb=False, votes=[vote("21/5", "yes")], vote_tally={"yes": 1})
        self.assertEqual(voted, ["Reden 0", "Stimmen in namentlichen Abstimmungen 1"])

    # Value: protects=a Rede under an item without a heading is titled by the item's label; fails_when=4,439 rows read only
    #   "Tagesordnungspunkt" again; why_new=TODOS.md; seam=store+renderer
    def test_a_rede_without_a_heading_is_titled_by_the_label(self):
        (named, bare) = self.rows("Reden im Bundestag", speeches=[{**speech("21/5", ""), "top_id": "Einzelplan 10"}, speech("21/5", "")])
        self.assertEqual([row.one("h4").text() for row in (named, bare)], ["Einzelplan 10", "Tagesordnungspunkt ohne Bezeichnung"])

    # Value: protects=an excerpt says something about the Rede; fails_when=61,000 excerpts open with the same greeting, words of the Rede
    #   itself are cut with it, or the cut is not marked; why_new=the greeting took up to a third of an excerpt; seam=excerpt
    def test_an_excerpt_starts_after_the_greeting(self):
        body = "Der Haushalt ist nicht zu Ende gedacht, und das merkt man."
        for greeting in ("Sehr geehrte Frau Präsidentin! ", "Vielen Dank. – Herr Präsident! Liebe Kolleginnen und Kollegen! ",
                         "Frau Präsidentin! Sehr geehrter Herr Minister Dr. Müller-Elmau! Meine sehr verehrten Damen und Herren! "):
            with self.subTest(greeting):
                self.assertEqual(abgeordnete.excerpt({"snippet": greeting + body}), "… " + body)
        for whole in (body, "Herr Merz, Sie haben gelogen! Das ist ein starkes Stück.", "Danke. Bitte."):
            with self.subTest(whole):
                self.assertEqual(abgeordnete.excerpt({"snippet": whole}), whole)

    # Value: protects=a Ja on a vote about the recommendation to reject an Antrag says what it meant; fails_when=the row reads "Ja" beside the
    #   Antrag's title, or the note stands on a vote that is not known to be inverted; why_new=113 of 742 votes are; seam=store+renderer
    def test_a_stimme_on_an_inverted_vote_says_what_it_meant(self):
        conn = self.open_store()
        mp_id = self.up(conn, "speech-1", "xml:11000006", "Ada Eins", xml="11000006", party="SPD")
        for index, (direction, inverted) in enumerate((("yes", 1), ("no", 1), ("abstain", 1), ("absent", 1), ("yes", None), ("yes", 0))):
            conn.execute("INSERT INTO votes(id, date, title, top_link_step, inverted, created_at, updated_at) "
                         "VALUES (?, '2025-03-25', 'T', 'none', ?, '', '')", (f"v{index}", inverted))
            conn.execute("INSERT INTO vote_members(vote_id, mp_id, vote) VALUES (?, ?, ?)", (f"v{index}", mp_id, direction))
        people, _ = self.collect(conn)
        page = parse(abgeordnete.person_page(people["Ada Eins"]))
        self.assertEqual(sorted(item.text() for item in page.all("p", class_="cast")), [
            "Enthaltung", "Ja", "Ja", "Ja (hier: gegen den Antrag)", "Nein (hier: für den Antrag)", "nicht abgegeben"])


class AbgeordneteJsonTests(MandateFixture, unittest.TestCase):
    # Value: protects=data/abgeordnete.json holds every collected value, on one line; fails_when=it is indented again
    #   (35 MB of spaces at full size) or a value is left out; why_new=TODOS "write abgeordnete.json without indent";
    #   seam=write_abgeordnete_pages
    def test_the_json_is_compact_and_complete(self):
        conn = self.open_store()
        self.up(conn, "speech-1", "xml:11000006", "Ada Größe", xml="11000006")
        self.load(conn, stretch("11000006", "Ada Größe", 20, "SPD", "2021-10-26", None))
        people, _ = self.collect(conn)
        mps = list(people.values())
        (self.root / "site" / "data").mkdir(parents=True)
        build.write_abgeordnete_pages(self.root / "site", mps)
        text = (self.root / "site" / "data" / "abgeordnete.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(text), mps)
        self.assertEqual(text.count("\n"), 1)
        self.assertIn('"name":"Ada Größe","party":', text)


if __name__ == "__main__":
    unittest.main()
