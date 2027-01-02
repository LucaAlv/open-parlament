"""Registry evidence is a function of the build's input, not of persist order.

A source record can be printed under several names, parties and Redner-IDs (a
Fraktion switcher; two Redner-IDs sharing one trusted abgeordnetenwatch id). The
evidence the registry keeps for it, the grouping it yields and the biography
the store shows must be identical for every order the occurrences are persisted
in, within one build and across an incremental and a fresh one."""
from __future__ import annotations
import copy
import functools
import itertools
import json
import random
import unittest
from unittest import mock
import _support  # noqa: F401
from _registry_fixture import RegistryFixture
import derive
import person_registry as registry
from stable_ids import roster_occurrence_id, speech_occurrence_id


def speech(name):
    return speech_occurrence_id("p1", name)


def occ(key, identity, name, **kw):
    return dict(occurrence=speech(key) if kw.pop("speech", True) else roster_occurrence_id(key), identity=identity, name=name, **kw)


class EvidenceHelpers(RegistryFixture):
    def build(self, occurrences, order, name, previous=None):
        conn = self.next_build(previous) if previous is not None else self.open_store(name)
        for index in order:
            item = dict(occurrences[index])
            self.up(conn, item.pop("occurrence"), item.pop("identity"), item.pop("name"), **item)
        registry.reconcile(conn)
        return conn

    def snapshot(self, conn):
        """Everything order could leak into: evidence bytes, the mps biography row, the grouping."""
        evidence = {row["identity_key"]: row["evidence_json"] for row in conn.execute("SELECT * FROM person_records")}
        mps = {row["identity_key"]: tuple(row) for row in conn.execute(
            "SELECT m.identity_key, m.display_name, p.name AS party, m.xml_redner_id, m.dip_person_id, m.aw_politician_id, m.aw_match, m.profile_url, m.is_mdb,"
            " m.title, m.function, m.wahlperiode, m.person_roles_json"
            " FROM mps m LEFT JOIN parties p ON p.id = m.party_id")}
        return evidence, mps, self.grouping(conn)

    def assert_order_independent(self, occurrences, *, expect_grouping=None, tag=""):
        indexes = range(len(occurrences))
        reference = None
        for order in itertools.permutations(indexes):
            with self.subTest(order=order):
                conn = self.build(occurrences, order, f"fresh{tag}-{'-'.join(map(str, order))}.sqlite")
                snap = self.snapshot(conn)
                conn.close()
                reference = reference or snap
                self.assertEqual(snap[0], reference[0], "evidence differs by persist order")
                self.assertEqual(snap[1], reference[1], "mps biography row differs by persist order")
                self.assertEqual(snap[2], reference[2], "grouping differs by persist order")
        if expect_grouping is not None:
            self.assertEqual(reference[2], {frozenset(group) for group in expect_grouping})
        return reference


class EvidenceOrderTests(EvidenceHelpers, unittest.TestCase):
    # Value: protects=a Fraktion switcher joins the roster record of the party it is listed under, whichever occurrence is persisted last; fails_when=bind keeps only the last occurrence's name and party so the name+party bucket depends on persist order; why_new=no test persists one record under two parties; seam=none
    def test_a_fraktion_switcher_groups_the_same_in_every_order(self):
        occurrences = [
            occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("b", "xml:1", "Ada Example", xml="1", party="CDU/CSU"),
            occ("d", "dip:d1", "Ada Example", dip="d1", mdb=True, party="CDU/CSU", speech=False),
        ]
        self.assert_order_independent(occurrences, expect_grouping=[{"xml:1", "dip:d1"}])

    # Value: protects=two Redner-IDs on one trusted aw id link the xml-keyed record of either id (both, not just the smaller) in every order, and show one biography name; fails_when=bind keeps only the last occurrence's Redner-ID or name; why_new=the shared aw id case was only reproduced by hand; seam=none
    def test_two_redner_ids_sharing_an_aw_id_group_the_same_in_every_order(self):
        occurrences = [
            occ("a", "aw:5", "Ada Example", xml="1", aw=5, match="ext_id", party="SPD"),
            occ("b", "aw:5", "Dr. Ada Example", xml="2", aw=5, match="ext_id", party="SPD"),
            occ("c", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("d", "xml:2", "Dr. Ada Example", xml="2", party="SPD"),
        ]
        self.assert_order_independent(occurrences, expect_grouping=[{"aw:5", "xml:1", "xml:2"}])

    # Value: protects=an incremental build and a fresh one agree on evidence and grouping for a multi-name record in any persist order; fails_when=evidence from an earlier build or insertion order survives the first touch; why_new=the randomized invariants persist one name per record; seam=none
    def test_incremental_and_fresh_builds_agree_for_multi_name_records(self):
        occurrences = [
            occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("b", "xml:1", "Ada Example", xml="1", party="CDU/CSU"),
            occ("d", "dip:d1", "Ada Example", dip="d1", mdb=True, party="CDU/CSU", speech=False),
        ]
        fresh = self.snapshot(self.build(occurrences, (0, 1, 2), "fresh.sqlite"))
        for first_order, second_order in itertools.product(itertools.permutations(range(3)), repeat=2):
            with self.subTest(first=first_order, second=second_order):
                first = self.build(occurrences, first_order, f"i1-{first_order}-{second_order}.sqlite")
                second = self.build(occurrences, second_order, "", previous=first)
                snap = self.snapshot(second)
                self.assertEqual(snap[0], fresh[0])
                self.assertEqual(snap[1], fresh[1])
                self.assertEqual(snap[2], fresh[2])
                fresh_second = self.build(occurrences, second_order, f"f-{first_order}-{second_order}.sqlite")
                self.assertEqual(self.occurrence_groups(second), self.occurrence_groups(fresh_second))
                for conn in (first, second, fresh_second):
                    conn.close()

    # Value: protects=replay is a fixed point once evidence has its folded shape: a third build over the same input changes no byte; fails_when=evidence carries insertion-order state between builds; why_new=the fixed-point invariant never covered multi-name records; seam=none
    def test_replaying_the_same_input_is_a_fixed_point(self):
        occurrences = [
            occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("b", "xml:1", "Ada Example", xml="1", party="CDU/CSU"),
            occ("d", "dip:d1", "Ada Example", dip="d1", mdb=True, party="CDU/CSU", speech=False),
        ]
        first = self.build(occurrences, (0, 1, 2), "one.sqlite")
        second = self.build(occurrences, (2, 1, 0), "", previous=first)
        third = self.build(occurrences, (1, 0, 2), "", previous=second)
        self.assertEqual(self.snapshot(second), self.snapshot(third))
        self.assertEqual(self.snapshot(first)[2], self.snapshot(third)[2])

    # Value: protects=an attribute the source stopped supplying leaves the record's evidence when the input returns without it, and a vanished occurrence leaves no trace of its name; fails_when=first-touch reset is skipped so earlier names or Redner-IDs keep matching; why_new=vanished attributes were only tested for ids; seam=none
    def test_vanished_attributes_leave_evidence_and_reappear_with_input(self):
        both = [
            occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("b", "xml:1", "Ada Example", xml="1", party="CDU/CSU"),
        ]
        first = self.build(both, (0, 1), "one.sqlite")
        only_spd = self.build(both[:1], (0,), "", previous=first)
        evidence = json.loads(only_spd.execute("SELECT evidence_json FROM person_records WHERE identity_key='xml:1'").fetchone()[0])
        self.assertEqual(evidence["party"], "SPD")
        self.assertNotIn("CDU/CSU", json.dumps(evidence))
        back = self.build(both, (1, 0), "", previous=only_spd)
        self.assertEqual(self.snapshot(back), self.snapshot(first))

    # Value: protects=a union of a record's name/party pairs never bridges two partitions or contradicting hard ids; fails_when=pair-set matching ignores the partition guard or the id re-check; why_new=pair sets give a record several buckets; seam=none
    def test_pair_sets_do_not_bridge_contradicting_ids(self):
        occurrences = [
            occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("b", "xml:1", "Ada Example", xml="1", party="CDU/CSU"),
            occ("d1", "dip:d1", "Ada Example", dip="d1", mdb=True, party="SPD", speech=False),
            occ("d2", "dip:d2", "Ada Example", dip="d2", mdb=True, party="CDU/CSU", speech=False),
        ]
        snap = self.assert_order_independent(occurrences)
        groups = snap[2]
        # The switcher is ambiguous between two roster records: it joins neither, and the two DIP ids stay apart.
        self.assertIn(frozenset({"xml:1"}), groups)
        self.assertIn(frozenset({"dip:d1"}), groups)
        self.assertIn(frozenset({"dip:d2"}), groups)


class EvidenceDecisionTests(EvidenceHelpers, unittest.TestCase):
    # Value: protects=a record that lost one occurrence to another record but kept another carries the same evidence whichever occurrence is persisted first; fails_when=the vacated mark is set on a record this build already touched; why_new=the mark was written by whichever occurrence happened to move second; seam=none
    def test_a_record_that_lost_an_occurrence_is_not_marked_by_persist_order(self):
        before = [occ("a", "xml:1", "Ada Example", xml="1", party="SPD"), occ("b", "xml:1", "Ada Example", xml="1", party="SPD")]
        after = [occ("a", "xml:9", "Ada Example", xml="9", party="SPD"), occ("b", "xml:1", "Ada Example", xml="1", party="SPD")]
        first = self.build(before, (0, 1), "one.sqlite")
        reference = None
        for order in itertools.permutations(range(2)):
            with self.subTest(order=order):
                snap = self.snapshot(self.build(after, order, "", previous=first))
                reference = reference or snap
                self.assertEqual(snap, reference)
                self.assertNotIn("vacated", reference[0]["xml:1"])

    # Value: protects=whether an occurrence stays on its record is decided against the record's evidence from before the build, not against what other occurrences already folded in; fails_when=bind compares the bound record's current (partly rebuilt) evidence; why_new=a Redner-ID written earlier in the same build decided the move; seam=none
    def test_an_occurrence_stays_or_moves_whatever_the_persist_order(self):
        before = [occ("a", "aw:5", "Ada Example", xml="1", aw=5, match="ext_id", party="SPD"),
                  occ("b", "aw:5", "Ada Example", xml="2", aw=5, match="ext_id", party="SPD")]
        # The profile of the first occurrence vanished: its identity is now xml:1, but its Redner-ID is still one the record held.
        after = [occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
                 occ("b", "aw:5", "Ada Example", xml="2", aw=5, match="ext_id", party="SPD")]
        first = self.build(before, (0, 1), "one.sqlite")
        reference = None
        for order in itertools.permutations(range(2)):
            with self.subTest(order=order):
                conn = self.build(after, order, "", previous=first)
                snap = self.snapshot(conn)
                reference = reference or snap
                self.assertEqual(snap, reference)
                self.assertEqual(len(self.occurrence_groups(conn)), 1)

    # Value: protects=the fold of occurrence evidence is commutative, associative, idempotent; names, parties, Redner-IDs kept as sets; a trusted aw unit chosen whole; roster biography beats a smaller cached value; fails_when=any field takes the last value or an untrusted lookup wins on id order; why_new=this is the contract the order-independence rests on; seam=none
    def test_fold_is_commutative_associative_and_idempotent(self):
        items = [
            dict(display_name="Ada Example", party="SPD", xml_redner_id="2", is_mdb=False, ever_mdb=False, function="Abgeordnete", title="Dr."),
            dict(display_name="Dr. Ada Example", party="CDU/CSU", xml_redner_id="1", is_mdb=True, ever_mdb=True,
                 aw_politician_id=7, aw_match="ext_id", profile_url="https://example.test/7", function="Minister", title="Prof. Dr."),
            # The untrusted lookup has the smaller id, so only the trusted-first rule (not id order) picks the other unit.
            dict(display_name="Ada Example", xml_redner_id="1", aw_politician_id=5, aw_match="name", profile_url="https://example.test/5"),
        ]
        folded = {json.dumps(functools.reduce(registry._fold, (dict(i) for i in order), {}), sort_keys=True)
                  for order in itertools.permutations(items)}
        self.assertEqual(len(folded), 1)
        result = json.loads(next(iter(folded)))
        self.assertEqual(result["pairs"], [["Ada Example", "SPD"], ["Ada Example", None], ["Dr. Ada Example", "CDU/CSU"]])
        self.assertEqual(result["xml_redner_ids"], ["1", "2"])
        self.assertEqual(result["xml_redner_id"], "1")  # the flat id is the smallest of the set
        self.assertEqual((result["display_name"], result["party"]), ("Dr. Ada Example", "CDU/CSU"))
        self.assertEqual((result["aw_politician_id"], result["aw_match"], result["profile_url"]), (7, "ext_id", "https://example.test/7"))
        # A roster occurrence (is_mdb) is the authority for biography attributes even when a cached value is the smaller string.
        self.assertEqual((result["function"], result["title"]), ("Minister", "Prof. Dr."))
        self.assertEqual(result["roster_bio"], {"function": "Minister", "title": "Prof. Dr."})
        self.assertTrue(result["is_mdb"] and result["ever_mdb"])
        once = registry._fold({}, dict(items[0]))
        self.assertEqual(registry._fold(once, dict(items[0])), once)
        a, b, c = (registry._fold({}, dict(i)) for i in items)
        self.assertEqual(registry._fold(registry._fold(a, b), c), registry._fold(a, registry._fold(b, c)))

    # Value: protects=the name and party a record shows prefer a real name over the Unbekannt placeholder, a party over none, then the fullest name, in every fold order; fails_when=a placeholder or party-less pair wins or the tie-break reads fold order; why_new=the fold test only covers one title-versus-plain tie; seam=none
    def test_the_shown_name_and_party_follow_the_representative_rules(self):
        cases = [
            ([dict(display_name="Unbekannt", party="SPD"), dict(display_name="Bea Beta", party="CDU/CSU")], ("Bea Beta", "CDU/CSU")),
            ([dict(display_name="Ada Example", party=None), dict(display_name="Ada Example", party="SPD")], ("Ada Example", "SPD")),
            ([dict(display_name="Ada Example", party="SPD"), dict(display_name="Prof. Dr. Ada Example", party="SPD")], ("Prof. Dr. Ada Example", "SPD")),
            # The best name has no party: the party is still the best of the pairs that name one.
            ([dict(display_name="Unbekannt", party="SPD"), dict(display_name="Ada Example", party=None),
              dict(display_name="Unbekannt", party="CDU/CSU")], ("Ada Example", "CDU/CSU")),
        ]
        for items, expected in cases:
            for order in itertools.permutations(items):
                with self.subTest(expected=expected, order=order):
                    result = functools.reduce(registry._fold, (dict(i) for i in order), {})
                    self.assertEqual((result["display_name"], result.get("party")), expected)

    # Value: protects=a name-found aw profile joins the record holding that id when any one printed name of the record matches, and not when none does; fails_when=corroboration compares whole name sets or only the first name; why_new=pass 1b was only tested with one name per record; seam=none
    def test_any_shared_printed_name_corroborates_a_name_found_profile(self):
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=pairs, person_id=rid, live=True, **kw)
        holder = row("b", [["Ada Beispiel", "SPD"]], xml_redner_id="2", aw_politician_id=5, aw_match="ext_id")
        renamed = row("a", [["Ada Example", "SPD"], ["Ada Beispiel", "SPD"]], xml_redner_id="1", aw_politician_id=5, aw_match="name")
        components, _ = registry.match_rows([renamed, holder])
        self.assertEqual(len(components), 1)
        stranger = row("a", [["Ada Example", "SPD"], ["Ada Muster", "SPD"]], xml_redner_id="1", aw_politician_id=5, aw_match="name")
        components, _ = registry.match_rows([stranger, holder])
        self.assertEqual(len(components), 2)

    # Value: protects=a record's several name/party pairs never join records of two partitions or with contradicting hard ids; fails_when=pair-set matching skips the partition guard or the id re-check in match_rows; why_new=pair sets give one record several buckets; seam=none
    def test_pair_sets_respect_partitions_and_hard_ids(self):
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=pairs, person_id=rid, live=True, **kw)
        ada = [["Ada Example", "SPD"], ["Ada Example", "CDU/CSU"]]
        components, _ = registry.match_rows([
            row("a", ada, xml_redner_id="1", partition="x"),
            row("b", [["Ada Example", "SPD"]], dip_person_id="d1", is_mdb=True, partition="y"),
        ])
        self.assertEqual(len(components), 2)
        components, _ = registry.match_rows([
            row("a", ada, xml_redner_id="1"),
            row("b", [["Ada Example", "SPD"]], xml_redner_id="2", dip_person_id="d1", is_mdb=True),
        ])
        self.assertEqual(len(components), 2)  # contradicting Redner-IDs: no join
        components, _ = registry.match_rows([
            row("a", ada, xml_redner_id="1"),
            row("b", [["Ada Example", "CDU/CSU"]], dip_person_id="d1", is_mdb=True),
        ])
        self.assertEqual(len(components), 1)

    @staticmethod
    def _roster_and_speaker(roster_name, speaker_name, *, roster_wp="[19, 20]", spoken=(20,), party="SPD"):
        def row(rid, name, **kw):
            return dict(id=rid, display_name=name, party=party, person_id=rid, live=True, **kw)
        return (row("r", roster_name, dip_person_id="d1", is_mdb=True, wahlperiode=roster_wp),
                row("s", speaker_name, xml_redner_id="1", spoken_wahlperioden=set(spoken)))

    @staticmethod
    def _grouped(rows):
        found = set()
        for order in itertools.permutations(rows):
            components, _ = registry.match_rows([dict(row) for row in order])
            found.add(tuple(sorted(tuple(sorted(r["id"] for r in members)) for members in components.values())))
        return found

    # Value: protects=a DIP roster record joins the speaker and the roll-call record of the same MdB where only the bracketed Wahlkreis or an accent differs (Achim Post (Minden), Aniko/Anikó Glogowski-Merten), while an umlaut still tells two names apart; fails_when=the name+party bucket keys on the printed spelling, or folds umlauts too; why_new=41 of the 56 empty Personenseiten of 2026-11-23 were this; seam=none
    def test_a_bracketed_wahlkreis_or_an_accent_does_not_keep_a_roster_record_apart(self):
        voter = lambda name: dict(id="v", display_name=name, party="SPD", person_id="v", live=True, vote_ids={"x"}, vote_wahlperioden={20})  # noqa: E731
        for roster, spoken, vote in (
            ("Achim Post (Minden), MdB, SPD", "Achim Post", "Post, Achim"),
            ("Dr. Hans-Peter Friedrich (Hof), MdB, CDU/CSU", "Dr. Hans-Peter Friedrich", "Friedrich, Dr. Hans-Peter"),
            ("Aniko Glogowski-Merten, MdB, FDP", "Anikó Glogowski-Merten", "Glogowski-Merten, Anikó"),
            ("Zada Salihovic, MdB, DIE LINKE", "Zada Salihović", "Salihovic, Zada"),
            ("Sevim Dagdelen, MdB, BSW (Gruppe)", "Sevim Dağdelen", "Dagdelen, Sevim"),
        ):
            with self.subTest(roster):
                self.assertEqual(self._grouped([*self._roster_and_speaker(roster, spoken), voter(vote)]), {(("r", "s", "v"),)})
        for left, right in (("Ada Müller, MdB, SPD", "Ada Muller"), ("Ada Schön (Köln), MdB, SPD", "Ada Schon")):
            with self.subTest(left):
                self.assertEqual(self._grouped(self._roster_and_speaker(left, right)), {(("r",), ("s",))})

    # Value: protects=two real people never merge because a bracketed Wahlkreis was dropped: Dagmar Schmidt (Meschede), SPD, WP 13-16, and Dagmar Schmidt (Wetzlar), SPD, WP 18-21, are two people; fails_when=a bracket is folded away without the Wahlperioden, the other bracket or the second roster record blocking the join; why_new=the bracket is what the source prints to tell namesakes apart; seam=none
    def test_a_namesake_with_another_wahlkreis_never_joins(self):
        roster, speaker = self._roster_and_speaker("Dagmar Schmidt (Meschede), MdB, SPD", "Dagmar Schmidt", roster_wp="[13, 14, 15, 16]", spoken=(18, 19))
        wetzlar = dict(roster, id="w", dip_person_id="d2", display_name="Dagmar Schmidt (Wetzlar), MdB, SPD", wahlperiode="[18, 19, 20, 21]")
        voter = dict(id="v", display_name="Schmidt, Dagmar", party="SPD", person_id="v", live=True, vote_ids={"x"}, vote_wahlperioden={18})
        # No Wahlperiode in common: the speaker is someone else, and a voter between them is ambiguous.
        self.assertEqual(self._grouped([roster, speaker]), {(("r",), ("s",))})
        self.assertEqual(self._grouped([roster, speaker, voter]), {(("r",), ("s",), ("v",))})
        # Nor does a voter of other Wahlperioden join the roster record alone.
        self.assertEqual(self._grouped([roster, voter]), {(("r",), ("v",))})
        # Two roster records under one name: no unique partner, whichever period fits.
        self.assertEqual(self._grouped([roster, wetzlar, speaker]), {(("r",), ("s",), ("w",))})
        # Both sides print a Wahlkreis and they differ: the mark itself is the evidence.
        marked = dict(speaker, display_name="Dagmar Schmidt (Wetzlar)", spoken_wahlperioden={16})
        self.assertEqual(self._grouped([roster, marked]), {(("r",), ("s",))})
        # Control: the Wetzlar record and the speaker share Wahlperioden, so they join.
        self.assertEqual(self._grouped([wetzlar, speaker, voter]), {(("s", "v", "w"),)})
        # Control: the guard reads names the fold made equal, not names printed alike.
        plain = self._roster_and_speaker("Ada Example, MdB, SPD", "Ada Example", roster_wp="[13]", spoken=(20,))
        self.assertEqual(self._grouped(plain), {(("r", "s"),)})
        # A speaker whose Wahlperioden the store does not know contradicts nothing.
        self.assertEqual(self._grouped(self._roster_and_speaker("Achim Post (Minden), MdB, SPD", "Achim Post", spoken=())), {(("r", "s"),)})

    # Value: protects=two roll-call records with different Wahlkreiszusätze are two people, also where one bare speaker of both Wahlperioden is the only record they could join, through one party's bucket or two; fails_when=the guard asks the marks of the speaker and each voter only, so all three become one person; why_new=TODOS "Roster duplicates" item 1; seam=match_rows
    def test_two_differently_marked_voters_never_join_one_bare_speaker(self):
        def voter(rid, name, wp, party="SPD"):
            return dict(id=rid, display_name=name, party=party, person_id=rid, live=True, vote_ids={rid}, vote_wahlperioden={wp})
        speaker = dict(id="s", display_name="Ada Schmidt", party="SPD", person_id="s", live=True, xml_redner_id="1", spoken_wahlperioden={18, 19},
                       pairs=[["Ada Schmidt", "SPD"], ["Ada Schmidt", "FDP"]])
        koeln = voter("k", "Schmidt (Köln), Ada", 18)
        for bonn in (voter("b", "Schmidt (Bonn), Ada", 19), voter("b", "Schmidt (Bonn), Ada", 19, "FDP")):
            with self.subTest(bonn["party"]):
                self.assertEqual(self._grouped([speaker, koeln, bonn]), {(("b",), ("k",), ("s",))})
        # Control: one mark, or a mark beside a bare name, contradicts nothing, whatever the Wahlperiode.
        for other in ("Schmidt (Köln), Ada", "Schmidt, Ada"):
            with self.subTest(other):
                self.assertEqual(self._grouped([speaker, koeln, voter("b", other, 19)]), {(("b", "k", "s"),)})

    # Value: protects=records whose names fold to nothing share no bucket, and a Wahlperiode text that is no list of Wahlperioden names none; fails_when=two nameless records of one party join, or "2021-03" reads as Wahlperiode 3; why_new=TODOS "Roster duplicates" item 5; seam=name_party_keys and match_rows
    def test_a_name_of_marks_only_and_a_date_as_wahlperiode_say_nothing(self):
        self.assertEqual(registry.name_party_keys({"display_name": "\u0301", "party": "SPD"}), set())
        # Printed differently with no Wahlperiode in common, the two would be namesakes; a date is no Wahlperiode.
        for wahlperiode, joined in (("[3]", False), ("2021-03", True)):
            with self.subTest(wahlperiode):
                rows = self._roster_and_speaker("Achim Post (Minden), MdB, SPD", "Achim Post", roster_wp=wahlperiode, spoken=(20,))
                self.assertEqual(self._grouped(rows), {(("r", "s"),)} if joined else {(("r",), ("s",))})

    # Value: protects=the Wahlperioden the namesake guard compares come from the sittings a record gave a Rede or Beitrag in, as reconcile loads them; fails_when=reconcile hands match_rows no spoken Wahlperioden, so the guard never fires in a build; why_new=the guard tests above pass the set in by hand; seam=none
    def test_reconcile_reads_the_spoken_wahlperioden_of_a_record(self):
        def build(roster_wp, table):
            conn = self.open_store(f"spoken-{roster_wp[0]}-{table}.sqlite")
            registry.begin_build(conn)
            self.up(conn, roster_occurrence_id("1"), "dip:1", "Dagmar Schmidt (Meschede), MdB, SPD", dip="1", mdb=True, party="SPD", wahlperiode=roster_wp)
            speaker = self.up(conn, speech("s"), "xml:1", "Dagmar Schmidt", xml="1", party="SPD")
            conn.execute("INSERT INTO protocols(id, document_number, created_at, updated_at) VALUES ('p1', '18/3', '', '')")
            conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, heading, created_at, updated_at) VALUES ('a1', 'p1', 1, 'x', '', '')")
            if table == "speeches":
                conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, created_at, updated_at)"
                             " VALUES ('s1', 'p1', 'a1', 'r1', 1, ?, '', '')", (speaker,))
            else:
                conn.execute("INSERT INTO contributions(id, protocol_id, agenda_item_id, kind, rede_id, sequence, mp_id, created_at, updated_at)"
                             " VALUES ('c1', 'p1', 'a1', 'zwischenfrage', 'r1', 1, ?, '', '')", (speaker,))
            registry.reconcile(conn)
            return len(self.grouping(conn))
        for table in ("speeches", "contributions"):
            with self.subTest(table):
                self.assertEqual((build([13, 14], table), build([18, 19], table)), (2, 1))

    # Value: protects=a former roster record the build no longer lists joins its speaker across a bracketed Wahlkreis, and not a namesake of other Wahlperioden; fails_when=the stale-partner pass compares printed spellings or skips the namesake guard; why_new=_stale_roster_partners is a second entry point of the same name match; seam=none
    def test_a_stale_roster_record_follows_the_same_name_rule(self):
        for wp, joined in (("[18, 19]", True), ("[13, 14]", False)):
            roster, speaker = self._roster_and_speaker("Dagmar Schmidt (Wetzlar), MdB, SPD", "Dagmar Schmidt", roster_wp=wp, spoken=(18,))
            roster.update(live=False, ever_mdb=True, is_mdb=False)
            rows = [roster, speaker]
            components, _ = registry.match_rows([speaker])
            with self.subTest(wp):
                self.assertEqual([row["id"] for row, _ in registry._stale_roster_partners(rows, components)], ["r"] if joined else [])

    @staticmethod
    def _pass3_world(voter_id="v", anchor_ids=("a", "b"), voter_pairs=(("Ada Example", "SPD"), ("Ada Example", "CDU/CSU"))):
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=[list(p) for p in pairs], person_id=rid, live=True, **kw)
        roster = row(anchor_ids[0], [("Ada Example", "SPD")], dip_person_id="d1", is_mdb=True)
        speaker = row(anchor_ids[1], [("Ada Example", "CDU/CSU")], xml_redner_id="222")
        voter = row(voter_id, voter_pairs, vote_ids={"v1"})
        return roster, speaker, voter

    # Value: protects=a roll-call record printed under two parties, each matching a different roster or speaker record, joins neither, in any row order and under any hash seed; fails_when=pass 3 attaches it to whichever name+party bucket it visits first; why_new=pass 3 judged one bucket at a time and a record now sits in one bucket per pair; seam=none
    def test_a_roll_call_record_with_two_candidate_anchors_joins_neither(self):
        for voter_id, anchor_ids in itertools.product(("v", "0", "z"), (("a", "b"), ("b", "a"))):
            world = self._pass3_world(voter_id, anchor_ids)
            for rows in itertools.permutations(world):
                with self.subTest(voter=voter_id, anchors=anchor_ids, order=[r["id"] for r in rows]):
                    components, _ = registry.match_rows(list(rows))
                    self.assertEqual(len(components), 3)
        # Control: the same voter printed under one party attaches to the anchor of that party.
        roster, speaker, voter = self._pass3_world(voter_pairs=(("Ada Example", "SPD"),))
        components, _ = registry.match_rows([voter, speaker, roster])
        self.assertEqual(sorted(sorted(r["id"] for r in members) for members in components.values()), [["a", "v"], ["b"]])

    @staticmethod
    def _switcher_rows(**voters):
        """A roster/speaker anchor printed under two parties, and one roll-call record per party."""
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=[list(p) for p in pairs], person_id=rid, live=True, **kw)
        anchor = row("a", [("Ada Example", "SPD"), ("Ada Example", "CDU/CSU")], xml_redner_id="1")
        return [anchor] + [row(rid, [("Ada Example", party)], **kw) for rid, (party, kw) in voters.items()]

    # Value: protects=two roll-call records that voted in the same roll call, or hold contradicting trusted aw ids, do not both attach to one party-switching anchor through its two name+party buckets, while differing profile links (one per legislative period) do not block either; fails_when=voters of different buckets are never compared, or their profile links are compared; why_new=collecting attaches across buckets removed the sequential check, and comparing profiles across buckets detached 41 real roll-call records on the reference cache; seam=none
    def test_roll_call_records_in_different_buckets_of_one_anchor_are_compared_for_roll_calls_and_ids(self):
        conflicts = {
            "same roll call": (dict(vote_ids={"x"}), dict(vote_ids={"x"})),
            "different trusted aw ids": (dict(vote_ids={"x"}, aw_politician_id=6, aw_match="ext_id"), dict(vote_ids={"y"}, aw_politician_id=7, aw_match="ext_id")),
        }
        for label, (first, second) in conflicts.items():
            rows = self._switcher_rows(v=("SPD", first), w=("CDU/CSU", second))
            for order in itertools.permutations(rows):
                with self.subTest(label, order=[r["id"] for r in order]):
                    components, _ = registry.match_rows(list(order))
                    self.assertEqual(len(components), 3)
        # Control: voters of the two buckets with different roll calls and different profile links both attach.
        rows = self._switcher_rows(
            v=("SPD", dict(vote_ids={"x"}, profile_url="https://example.test/u1")),
            w=("CDU/CSU", dict(vote_ids={"y"}, profile_url="https://example.test/u2")))
        for order in itertools.permutations(rows):
            components, _ = registry.match_rows(list(order))
            self.assertEqual(sorted(sorted(r["id"] for r in members) for members in components.values()), [["a", "v", "w"]])

    # Value: protects=a party-switching anchor keeps the roll-call record of a bucket that accepts it when another bucket holds two voters with different profile links; fails_when=one bucket's profile ambiguity drops the voters of the anchor's other buckets; why_new=on the reference cache 41 roll-call records detached from their person (Helferich, Hoffmann, Merten ...) when voters were judged per anchor instead of per bucket; seam=none
    def test_an_ambiguous_bucket_of_a_switcher_does_not_detach_the_voter_of_its_other_bucket(self):
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=[list(p) for p in pairs], person_id=rid, live=True, **kw)
        anchor = row("aw", [("Matthias Helferich", "AfD"), ("Matthias Helferich", "fraktionslos")], xml_redner_id="11005079",
                     aw_politician_id=145751, aw_match="ext_id", profile_url="https://aw.example.test/helferich")
        afd = row("afd", [("Helferich, Matthias", "AfD")], vote_ids={"1000", "1001"}, profile_url="https://bt.example.test/h-1044860")
        free_old = row("free-old", [("Helferich, Matthias", "fraktionslos")], vote_ids={"760"}, profile_url="https://bt.example.test/h-860592")
        free_new = row("free-new", [("Helferich, Matthias", "fraktionslos")], vote_ids={"949"}, profile_url="https://bt.example.test/h20-860592")
        for order in itertools.permutations([anchor, afd, free_old, free_new]):
            with self.subTest(order=[r["id"] for r in order]):
                components, _ = registry.match_rows(list(order))
                self.assertEqual(sorted(sorted(r["id"] for r in m) for m in components.values()),
                                 [["afd", "aw"], ["free-new"], ["free-old"]])

    @staticmethod
    def _member_number_rows(*voters):
        """A speaker anchor and one roll-call record per (profile URL, Wahlperioden of its votes)."""
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=[list(p) for p in pairs], person_id=rid, live=True, **kw)
        rows = [row("a", [("Ada Example", "SPD")], xml_redner_id="1")]
        for index, (url, wahlperioden) in enumerate(voters):
            extra = {"vote_wahlperioden": set(wahlperioden)} if wahlperioden is not None else {}
            rows.append(row(f"v{index}", [("Example, Ada", "SPD")], vote_ids={f"vote-{index}"}, profile_url=url, **extra))
        return rows

    # Value: protects=bundestag.de gives one MdB a new member number per Wahlperiode, and links one number under /biografien/ and /biografien20/, so two roll-call records of one name+party conflict only when they hold different numbers in the same Wahlperiode; fails_when=voter profile URLs are compared as strings across Wahlperioden (the 423 persons the WP 18/19 links split in the A3 pilot) or within one; why_new=A3 Phase 4 owner decision C (2026-10-29), measured on full: no number in two Wahlperioden, none of 2,148 records with two numbers in one; seam=none
    def test_bundestag_member_numbers_conflict_only_within_one_wahlperiode(self):
        bio = "https://www.bundestag.de/abgeordnete/biografien/E/example_ada-{}?subview=na"
        bio20 = "https://www.bundestag.de/abgeordnete/biografien20/E/example_ada-{}?subview=na"
        cases = {
            "a new number in the next Wahlperiode": ([(bio20.format(857000), {20}), (bio.format(1043000), {21})], 1),
            "one number under both WP 20 paths": ([(bio.format(857000), {20}), (bio20.format(857000), {20})], 1),
            "a WP 18 redirect and a WP 21 biography": ([("https://www.bundestag.de/redirect/258124?subview=na", {18}), (bio.format(1043380), {21})], 1),
            "a name change keeps the number": ([(bio.format(1045564), {21}), (bio.format(1045564).replace("example_ada", "beispiel_ada"), {21})], 1),
            "two numbers in one Wahlperiode": ([(bio.format(857000), {20}), (bio.format(857001), {20})], 3),
            "two WP 18 redirects": ([("https://www.bundestag.de/redirect/258124?subview=na", {18}), ("https://www.bundestag.de/redirect/258125?subview=na", {18})], 3),
            "no Wahlperiode known compares across all": ([(bio20.format(857000), None), (bio.format(1043000), None)], 3),
        }
        for label, (voters, expected) in cases.items():
            for order in itertools.permutations(self._member_number_rows(*voters)):
                with self.subTest(label, order=[r["id"] for r in order]):
                    components, _ = registry.match_rows(list(order))
                    self.assertEqual(len(components), expected)

    # Value: protects=a WP 19 web-archive link is no identity evidence, because the archive links one MdB under two numbers in one Wahlperiode (517852-517852 and akbulut_goekay-857082; 449 of 731 pilot members); fails_when=archive numbers are compared and split WP 19 voters from their person; why_new=A3 Phase 4 owner decision C (2026-10-29); seam=none
    def test_web_archive_links_are_no_profile_evidence(self):
        archive = "https://www.bundestag.de/webarchiv/abgeordnete/biografien19/A/{}?subview=na"
        rows = self._member_number_rows((archive.format("517852-517852"), {19}), (archive.format("akbulut_goekay-857082"), {19}))
        components, _ = registry.match_rows(rows)
        self.assertEqual(len(components), 1)

    # Value: protects=the member number is read from every bundestag.de biography form and from nothing else; fails_when=a slug digit, an archive link, another host or a non-biography path yields a number; why_new=A3 Phase 4 owner decision C (2026-10-29); seam=none
    def test_member_number_forms(self):
        cases = {
            "https://www.bundestag.de/abgeordnete/biografien/K/krampe_jan-1045564?subview=na": "1045564",
            "https://www.bundestag.de/abgeordnete/biografien20/W/warken_nina-858188": "858188",
            "https://www.bundestag.de/redirect/258124?subview=na": "258124",
            "https://bundestag.de/redirect/258124": "258124",
            "https://www.bundestag.de/webarchiv/abgeordnete/biografien19/A/akbulut_goekay-857082?subview=na": None,
            "https://www.bundestag.de/redirect/parlament": None,
            "https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=853": None,
            "https://www.abgeordnetenwatch.de/profile/jan-koestering": None,
            "https://evil.example/abgeordnete/biografien/K/x-1": None,
        }
        for url, expected in cases.items():
            with self.subTest(url):
                self.assertEqual(registry.bundestag_member_number(url), expected)

    # Value: protects=the registry reads each record's Wahlperioden and days from the roll calls it voted in, a roll call without a day included; fails_when=vote_wahlperioden or vote_days stays empty in a real build and the number rule silently falls back to comparing across all Wahlperioden; why_new=A3 Phase 4 owner decision C (2026-10-29); seam=none
    def test_vote_evidence_reads_the_wahlperiode_of_each_roll_call(self):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE protocols (id TEXT PRIMARY KEY, document_number TEXT);
            CREATE TABLE votes (id TEXT PRIMARY KEY, protocol_id TEXT, date TEXT);
            CREATE TABLE vote_members (vote_id TEXT, mp_id TEXT);
            INSERT INTO protocols VALUES ('p20', '20/63'), ('p21', '21/90');
            INSERT INTO votes VALUES ('x', 'p20', '2022-10-20'), ('y', 'p21', '2026-07-01'), ('z', NULL, NULL);
            INSERT INTO vote_members VALUES ('x', 'm1'), ('y', 'm1'), ('z', 'm2');
        """)
        vote_ids, wahlperioden, days = registry._vote_evidence(conn)
        self.assertEqual(vote_ids, {"m1": {"x", "y"}, "m2": {"z"}})
        self.assertEqual(wahlperioden, {"m1": {20, 21}})
        self.assertEqual(days, {"m1": {"2022-10-20", "2026-07-01"}, "m2": {None}})

    # Value: protects=a roll-call record whose name+party is ambiguous between several anchors in one of its buckets joins none, however unambiguous its other bucket is; fails_when=only buckets with exactly one anchor count as candidates; why_new=the pass-3 candidate collection ignored buckets it could not attach in; seam=none
    def test_an_ambiguous_bucket_vetoes_a_roll_call_record_with_several_parties(self):
        def row(rid, pairs, **kw):
            return dict(id=rid, display_name=pairs[0][0], party=pairs[0][1], pairs=[list(p) for p in pairs], person_id=rid, live=True, **kw)
        anchors = [row("a1", [("Anna Alt", "SPD")], xml_redner_id="1"),
                   row("a2", [("Anna Alt", "CDU/CSU")], xml_redner_id="2"),
                   row("a3", [("Anna Alt", "CDU/CSU")], xml_redner_id="3")]
        voter = row("v", [("Anna Alt", "SPD"), ("Anna Alt", "CDU/CSU")], vote_ids={"x"})
        for order in itertools.permutations([*anchors, voter]):
            with self.subTest(order=[r["id"] for r in order]):
                components, _ = registry.match_rows(list(order))
                self.assertEqual(len(components), 4)
        # Control: the same voter printed under the SPD pair alone attaches to a1.
        components, _ = registry.match_rows([*anchors, row("v", [("Anna Alt", "SPD")], vote_ids={"x"})])
        self.assertEqual(sorted(sorted(r["id"] for r in m) for m in components.values()), [["a1", "v"], ["a2"], ["a3"]])

    # Value: protects=pass 3 gives the same grouping under different PYTHONHASHSEED values, which reorder the name+party keys of a multi-pair record; fails_when=bucket or key iteration order decides an attach; why_new=every other order test runs in one interpreter and so cannot see hash-order dependence; seam=none
    def test_pass_3_grouping_does_not_depend_on_the_hash_seed(self):
        import os
        import subprocess
        import sys
        script = (
            "import sys, json; sys.path[:0] = [sys.argv[1], sys.argv[2]]\n"
            "import person_registry as registry\n"
            "from test_registry_evidence import EvidenceDecisionTests as T\n"
            "components, _ = registry.match_rows(list(T._pass3_world()))\n"
            "print(json.dumps(sorted(sorted(r['id'] for r in m) for m in components.values())))\n"
        )
        here = os.path.dirname(os.path.abspath(__file__))
        results = set()
        for seed in ("0", "1", "2", "3", "4", "5"):
            out = subprocess.run([sys.executable, "-c", script, os.path.join(here, "..", "scripts"), here],
                                 env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True, text=True, check=True)
            results.add(out.stdout.strip())
        self.assertEqual(results, {'[["a"], ["b"], ["v"]]'})

    # Value: protects=a record that folds a roll-call "surname, given name" form with the plain printed name shows the plain name; fails_when=the longest name wins and the comma form becomes the heading; why_new=roll-call names entered the registry with the v0.14 merge; seam=none
    def test_the_shown_name_prefers_a_plain_form_over_a_comma_form(self):
        for items in itertools.permutations([dict(display_name="Schmidt, Carolin", party="SPD"),
                                             dict(display_name="Carolin Schmidt", party="SPD"),
                                             dict(display_name="Dr. Carolin Schmidt, MdB, SPD", party="SPD")]):
            result = functools.reduce(registry._fold, (dict(i) for i in items), {})
            self.assertEqual(result["display_name"], "Carolin Schmidt")

    # Value: protects=a stale roster record printed under two parties joins neither live speaker its keys match, while one printed under a single party still joins its speaker; fails_when=the stale-partner pass takes one of several name+party keys and so joins whichever speaker that key reaches; why_new=staged roster tests give the stale record one name and party; seam=none
    def test_a_stale_roster_record_with_two_parties_joins_no_speaker(self):
        def groups(roster_parties):
            roster = [occ(f"d{i}", "dip:d1", "Ada Example", dip="d1", mdb=True, party=party, speech=False)
                      for i, party in enumerate(roster_parties)]
            then = [occ("s1", "xml:1", "Ada Example", xml="1", party="FDP"), occ("s2", "xml:2", "Ada Example", xml="2", party="AfD")]
            now = [occ("s1", "xml:1", "Ada Example", xml="1", party="SPD"), occ("s2", "xml:2", "Ada Example", xml="2", party="CDU/CSU")]
            first = self.build(then + roster, range(2 + len(roster)), "one.sqlite")
            self.assertEqual(len(self.grouping(first)), 3)  # nothing joins while the speakers sit in other parties
            second = self.build(now, (0, 1), "", previous=first)  # the roster no longer lists d1: stale
            return self.grouping(second)

        self.assertEqual(groups(["SPD"]), {frozenset({"xml:1", "dip:d1"}), frozenset({"xml:2"})})
        self.assertEqual(groups(["SPD", "CDU/CSU"]), {frozenset({"xml:1"}), frozenset({"xml:2"}), frozenset({"dip:d1"})})


class RandomEvidenceTests(EvidenceHelpers, unittest.TestCase):
    # Value: protects=every mps column a record shows (party, biography attributes, abgeordnetenwatch unit) is the same whichever occurrence is persisted last; fails_when=upsert_mp COALESCEs the last occurrence's value over the folded evidence; why_new=the order tests varied only name, party and ids, never biography columns or a party-less representative; seam=none
    def test_the_mps_row_is_order_independent_for_every_column(self):
        scenarios = {
            "party-less best name": [
                occ("a", "xml:1", "Unbekannt", xml="1", party="SPD"),
                occ("b", "xml:1", "Ada Example", xml="1"),
                occ("c", "xml:1", "Unbekannt", xml="1", party="CDU/CSU"),
            ],
            "biography attributes": [
                occ("a", "xml:1", "Ada Example", xml="1", party="SPD", function="Bundesminister", title="Dr."),
                occ("b", "xml:1", "Ada Example", xml="1", party="SPD", function="Abgeordnete", wahlperiode="[20]"),
                occ("c", "xml:1", "Ada Example", xml="1", party="SPD", wahlperiode="[19]", person_roles_json='["a"]'),
                occ("d", "xml:1", "Ada Example", xml="1", party="SPD", person_roles_json='["b"]'),
            ],
            "a cached dossier's older biography beside the live roster": [
                occ("1", "dip:1", "Ada Example", dip="1", party="SPD", title="Dr.", wahlperiode="[19, 20]", function="Abgeordnete", speech=False),
                occ("2", "dip:1", "Ada Example", dip="1", party="SPD", mdb=True, title="Prof. Dr.", wahlperiode="[20, 21]", function="Bundesministerin", speech=False),
            ],
            "trusted aw unit without a profile beside a named unit with one": [
                occ("a", "xml:1", "Ada Example", xml="1", party="SPD", aw=5, match="ext_id"),
                occ("b", "xml:1", "Ada Example", xml="1", party="SPD", aw=7, match="name", profile_url="https://example.test/7"),
            ],
        }
        for index, (label, occurrences) in enumerate(scenarios.items()):
            with self.subTest(label):
                self.assert_order_independent(occurrences, tag=str(index))

    # Value: protects=who is who does not move when the birth year, gender, profession, Wahlkreis and Bundesland leave the evidence
    #   (schema 28): a build on an older store whose evidence holds them gives every record and occurrence the same person, and its
    #   new evidence holds none of them; fails_when=one of the five is read as proof or as contradiction; why_new=no test named
    #   them as evidence without a say; seam=none; no_claim=that a known store holds any (the store of 2027-01-02 holds none)
    def test_old_evidence_with_the_five_background_fields_moves_no_person(self):
        occurrences = [
            occ("1", "dip:1", "Ada Example", dip="1", party="SPD", mdb=True, speech=False),
            occ("a", "xml:1", "Ada Example", xml="1", party="SPD"),
            occ("b", "xml:2", "Ada Example", xml="2", party="CDU/CSU"),
            occ("c", "xml:3", "Bo Beispiel", xml="3", party="SPD"),
        ]
        old = [{"birth_year": year, "gender": gender, "profession": "Ärztin", "wahlkreis": "Köln I", "bundesland": land}
               for year, gender, land in ((1980, "w", "NRW"), (1950, "m", "Hessen"), (1980, "w", "NRW"), (1980, "w", "NRW"))]
        found = []
        for filled in (False, True):
            first = self.build(occurrences, range(4), f"filled-{filled}.sqlite")
            if filled:
                for (identity, evidence), fields in zip(first.execute("SELECT identity_key, evidence_json FROM person_records ORDER BY identity_key").fetchall(), old):
                    first.execute("UPDATE person_records SET evidence_json=? WHERE identity_key=?", (json.dumps({**json.loads(evidence), **fields}), identity))
            found.append(self.snapshot(self.build(occurrences, range(4), "", previous=first)))
        plain, filled = found
        self.assertEqual(filled[1:], plain[1:])
        self.assertEqual(len(plain[2]), 3)
        for evidence in filled[0].values():
            self.assertFalse(set(old[0]) & json.loads(evidence).keys())

    # Value: protects=the live roster's biography (title, Wahlperioden, function) is what the mps row shows, not an older value cached in a dossier's sampled people, in either persist order; fails_when=a biography value is chosen by string order or persist order instead of roster authority; why_new=the order tests only compared orders with each other, which a smallest-value rule also passes; seam=none
    def test_the_live_roster_biography_beats_an_older_cached_dossier_value(self):
        occurrences = [
            occ("1", "dip:1", "Ada Example", dip="1", party="SPD", title="Dr.", wahlperiode="[19, 20]", function="Abgeordnete", speech=False),
            occ("2", "dip:1", "Ada Example", dip="1", party="SPD", mdb=True, title="Prof. Dr.", wahlperiode="[20, 21]", speech=False),
        ]
        _, mps, _ = self.assert_order_independent(occurrences, tag="roster")
        (row,) = mps.values()
        columns = ("identity_key", "display_name", "party", "xml_redner_id", "dip_person_id", "aw_politician_id", "aw_match",
                   "profile_url", "is_mdb", "title", "function", "wahlperiode")
        shown = dict(zip(columns, row))
        self.assertEqual((shown["title"], shown["wahlperiode"]), ("Prof. Dr.", "[20, 21]"))
        self.assertEqual(shown["function"], "Abgeordnete")  # the roster supplied none, so the cached value stands in

    # Value: protects=the abgeordnetenwatch fields of a record are chosen as one unit, also when the winner lacks a profile URL or no unit has an id; fails_when=the fold keeps the loser's profile_url or lets the last occurrence win; why_new=the fold test only used units with all three fields; seam=none
    def test_fold_chooses_the_aw_fields_as_one_unit(self):
        base = dict(display_name="Ada Example", party="SPD")
        cases = {
            "winner has no url": ([dict(base, aw_politician_id=5, aw_match="ext_id"),
                                   dict(base, aw_politician_id=7, aw_match="name", profile_url="u7")], (5, "ext_id", None)),
            "no unit has an id": ([dict(base, profile_url="u1"), dict(base, profile_url="u2")], (None, None, "u1")),
            "an id beats a bare profile": ([dict(base, profile_url="u1"), dict(base, aw_politician_id=3, aw_match="name")], (3, "name", None)),
        }
        for label, (items, expected) in cases.items():
            for order in itertools.permutations(items):
                with self.subTest(label, order=[i.get("aw_politician_id") for i in order]):
                    result = functools.reduce(registry._fold, (dict(i) for i in order), {})
                    self.assertEqual((result.get("aw_politician_id"), result.get("aw_match"), result.get("profile_url")), expected)

    # Value: protects=a record's abgeordnetenwatch trust comes from this build's occurrences: a trusted lookup that is absent or found only by name in a later build is not inherited; fails_when=bind keeps the earlier build's aw unit on first touch; why_new=third ship round (9) asked whether a later occurrence inherits an earlier aw_match; seam=none
    def test_trust_is_read_from_this_builds_occurrences(self):
        first = self.build([occ("a", "aw:5", "Ada Example", xml="7", aw=5, match="ext_id", party="SPD")], [0], "trusted.sqlite")
        for label, later, expected in (
            ("lookup absent", occ("a", "xml:7", "Ada Example", xml="7", party="SPD"), (None, None)),
            ("found by name only", occ("a", "xml:7", "Ada Example", xml="7", aw=5, match="name", party="SPD"), (5, "name")),
        ):
            with self.subTest(label):
                conn = self.build([later], [0], None, previous=first)
                (evidence,) = [json.loads(row[0]) for row in conn.execute("SELECT evidence_json FROM person_records")]
                self.assertEqual((evidence.get("aw_politician_id"), evidence.get("aw_match")), expected)
                self.assertNotIn("aw:5", registry.mp_keys({**evidence, "partition": None}))

    # Value: protects=two different trusted abgeordnetenwatch ids on one record give it no trusted id at all, in every fold order, so it joins neither aw person durably; fails_when=_aw_choice picks one of them by string order and pass 1 merges the record into that person; why_new=third-pass follow-up (6) recorded the string-order choice; seam=none
    def test_contradicting_trusted_aw_ids_give_a_record_no_trust(self):
        items = [dict(display_name="Ada Example", xml_redner_id="7", aw_politician_id=aw, aw_match="ext_id", profile_url=f"https://example.test/{aw}")
                 for aw in (5, 6)] + [dict(display_name="Ada Example", xml_redner_id="7")]
        folded = {json.dumps(functools.reduce(registry._fold, (dict(i) for i in order), {}), sort_keys=True)
                  for order in itertools.permutations(items)}
        self.assertEqual(len(folded), 1)
        result = json.loads(next(iter(folded)))
        self.assertEqual((result.get("aw_politician_id"), result.get("aw_match"), result.get("profile_url")), (None, registry.AW_CONFLICT, None))
        self.assertEqual(result["trusted_aw_ids"], [5, 6])
        # Bindings stay on their records (an aw id is no hard id): Redner-ID 7's record then holds lookups 5 and 6,
        # and Redner-ID 9's record, bound before its lookup existed, holds 5.
        first = self.build([occ("a", "aw:5", "Ada Example", xml="7", aw=5, match="ext_id", party="SPD"),
                            occ("c", "xml:9", "Bea Beta", xml="9", party="CDU/CSU")], [0, 1], "two-trusted.sqlite")
        conn = self.build([occ("a", "aw:6", "Ada Example", xml="7", aw=6, match="ext_id", party="SPD"),
                           occ("b", "aw:5", "Ada Example", xml="7", aw=5, match="ext_id", party="SPD"),
                           occ("c", "aw:5", "Bea Beta", xml="9", aw=5, match="ext_id", party="CDU/CSU")], [0, 1, 2], None, previous=first)
        records = {row[0]: (json.loads(row[1]), row[2]) for row in conn.execute("SELECT identity_key, evidence_json, person_id FROM person_records")}
        self.assertEqual(sorted(records), ["aw:5", "xml:9"])
        self.assertEqual(records["aw:5"][0]["aw_match"], registry.AW_CONFLICT)
        self.assertEqual(records["xml:9"][0]["aw_match"], "ext_id")
        self.assertNotEqual(records["aw:5"][1], records["xml:9"][1])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM person_aliases").fetchone()[0], 0)
        # Value: protects=a record whose lookups contradict is not joined through an aw identity it once presented by the recomputed pass 1a either; fails_when=pass 1a reads the aw identities of an AW_CONFLICT record; why_new=pass 1a's id guard cannot see the blanked aw ids; seam=none
        conflicted = dict(id="a", person_id="a", live=True, display_name="Ada Example", aw_match=registry.AW_CONFLICT,
                          trusted_aw_ids=[5, 6], identities=["aw:5", "aw:6"])
        holder = dict(id="b", person_id="b", live=True, display_name="Bea Beta", aw_politician_id=6, aw_match="ext_id", identities=["aw:6"])
        components, totals = registry.match_rows([conflicted, holder])
        self.assertEqual((len(components), totals["same_identity"]), (2, 0))

    # Value: protects=grouping and evidence of a seeded world with multi-name, multi-party and multi-Redner-ID records are independent of persist order and of incremental versus fresh builds; fails_when=any evidence or match step reads insertion order; why_new=combinations of the hand-written shapes; seam=none
    # These worlds print unrelated names under one Redner-ID on purpose, to stress the
    # fold; the name check would refuse them before the fold's result is compared.
    @mock.patch.object(registry, "require_reviewed_redner_ids", new=lambda rows: None)
    def test_random_worlds_are_order_independent(self):
        names = ["Ada Example", "Dr. Ada Example", "Bea Beta", "Cem Gamma"]
        parties = ["SPD", "CDU/CSU", "DIE LINKE"]
        for seed in range(12):
            rng = random.Random(seed)
            occurrences = []
            for index in range(rng.randint(2, 5)):
                aw = {"aw": 100 + index, "match": "ext_id"} if rng.random() < 0.3 else {}
                for sub in range(rng.randint(1, 3)):
                    xml = str(index + 1) if rng.random() < 0.8 else str(index + 50)
                    identity = f"aw:{aw['aw']}" if aw else f"xml:{xml}"
                    occurrences.append(occ(f"s{index}-{sub}", identity, rng.choice(names), xml=xml, party=rng.choice(parties), **aw))
                if rng.random() < 0.5:
                    occurrences.append(occ(f"d{index}", f"dip:d{index}", rng.choice(names), dip=f"d{index}", mdb=True, party=rng.choice(parties), speech=False))
            reference = None
            for shuffle in range(4):
                order = list(range(len(occurrences)))
                random.Random(seed * 10 + shuffle).shuffle(order)
                first = self.build(occurrences, order, f"r{seed}-{shuffle}.sqlite")
                incremental = self.build(occurrences, list(reversed(order)), "", previous=first)
                for conn in (first, incremental):
                    snap = self.snapshot(conn)
                    reference = reference or snap
                    with self.subTest(seed=seed, shuffle=shuffle):
                        self.assertEqual(snap[0], reference[0])
                        self.assertEqual(snap[1], reference[1])
                        self.assertEqual(snap[2], reference[2])
                first.close()
                incremental.close()


class StammdatenNameTests(unittest.TestCase):
    """Pass 4 of ``match_rows``: roll-call records without an MdB id join the
    one MdB of the MdB-Stammdaten their printed name and vote days fit."""
    STAND = "2026-04-29T08:03:03+00:00"
    BIO = "https://www.bundestag.de/abgeordnete/biografien/E/example_ada-{}?subview=na"

    @staticmethod
    def record(rid, *names, party=None, votes=None, **ids):
        """One record; ``votes`` maps the roll calls it voted in to their days."""
        return dict(id=rid, person_id=rid, live=True, pairs=[[name, party] for name in names], display_name=names[0], party=party,
                    vote_ids=set(votes or ()), vote_days=set((votes or {}).values()), **ids)

    @classmethod
    def mandates(cls, *stretches):
        """``(mdb_id, name, valid_from, valid_until)`` rows as the pass reads them."""
        return registry.read_mandates([dict(zip(("mdb_id", "name", "valid_from", "valid_until"), row)) for row in stretches], cls.STAND)

    def groups(self, rows, mandates):
        """The records per person, the same for every order of the rows."""
        results = set()
        for order in itertools.islice(itertools.permutations(rows), 24):
            components, totals = registry.match_rows([dict(row) for row in order], mandates=mandates)
            results.add((tuple(sorted("".join(sorted(row["id"] for row in members)) for members in components.values())),
                         tuple(totals["voters_unmatched"])))
        self.assertEqual(len(results), 1, "the grouping depends on the order of the rows")
        groups, self.unmatched = results.pop()
        return list(groups)

    # Value: protects=two roll-call records with different Wahlkreiszusätze stay two people also where the MdB-Stammdaten list one
    #   bare name whose Mandate cover both; fails_when=the pass asks for shared roll calls and official ids only; why_new=/land
    #   review of 2026-12-28, pass 3 refused the join and this pass made it; seam=match_rows
    def test_two_differently_marked_voters_never_join_through_the_mandates(self):
        speaker = self.record("s", "Ada Schmidt", party="SPD", xml_redner_id="11000001")
        mandates = self.mandates(("11000001", "Ada Schmidt", "2013-10-22", None))
        def voter(rid, name, day):
            return self.record(rid, name, party="SPD", votes={rid: day})
        koeln = voter("k", "Schmidt (Köln), Ada", "2014-01-01")
        self.assertEqual(self.groups([speaker, koeln, voter("b", "Schmidt (Bonn), Ada", "2018-01-01")], mandates), ["b", "k", "s"])
        self.assertEqual(self.groups([speaker, koeln, voter("b", "Schmidt, Ada", "2018-01-01")], mandates), ["bks"])

    # Value: protects=the Stimmen of an MdB the roll call prints with a title, a second given name, a particle, a hyphen or
    #   another Zusammenschluss than their Reden stand on their person; fails_when=the pass is dropped or a spelling must
    #   match letter for letter; why_new=pass 3 needs an equal name and party, so Merkel's 245 and von der Leyen's 318
    #   roll calls stood on persons without a page; seam=match_rows
    def test_a_roll_call_spelling_joins_the_mdb_it_names(self):
        for printed, spoken, listed in (
            ("Merkel, Dr. Angela Dorothea", ["Dr. Angela Merkel"], "Angela Merkel"),
            ("Leyen, Dr. Ursula von der", ["Dr. Ursula von der Leyen"], "Ursula von der Leyen"),
            ("Bulmahn, Dr. h.c. Edelgard", ["Edelgard Bulmahn"], "Edelgard Bulmahn"),
            ("Kaufmann, Prof. Dr.-Ing. habil. Michael", ["Dr. Michael Kaufmann"], "Michael Kaufmann"),
            ("Hoffmann, Dr. forest Christoph", ["Dr. Christoph Hoffmann"], "Christoph Hoffmann"),
            ("Link, Michael", ["Michael Georg Link"], "Michael Georg Link"),
            ("Santos Firnhaber, Catarina", ["Catarina dos Santos Firnhaber"], "Catarina dos Santos Firnhaber"),
            ("Alabali Radovan, Reem", ["Reem Alabali Radovan", "Reem Alabali-Radovan"], "Reem Alabali-Radovan"),
            ("Hinz, Priska", ["Priska Hinz"], "Priska Hinz (Herborn)"),
            ("Ahmetovic, Adis", ["Adis Ahmetović"], "Adis Ahmetović"),
        ):
            with self.subTest(printed):
                speaker = self.record("s", *spoken, xml_redner_id="11000001")
                voter = self.record("v", printed, party="CDU/CSU", votes={"1": "2022-05-19", "2": "2024-01-31"})
                mandates = self.mandates(("11000001", listed, "2021-10-26", "2025-03-26"))
                self.assertEqual(self.groups([speaker, voter], mandates), ["sv"])
                self.assertEqual(self.unmatched, ())
                self.assertEqual(self.groups([speaker, voter], None), ["s", "v"], "without the Stammdaten nothing joins")

    # Value: protects=an MdB whom only the Stammdaten join to the roster record keeps it, and the biography, when DIP files
    #   the activities under a new office record; fails_when=pass 5 runs before pass 4; why_new=the build tests of
    #   test_dip_office_records.py have no Stammdaten, so they pin only that it runs after pass 2; seam=match_rows
    def test_an_office_record_does_not_take_a_speaker_the_stammdaten_joined(self):
        rows = [self.record("o", "Erika Beispiel", dip_person_id="9000"),
                self.record("r", "Erika Beispiel", party="SPD", dip_person_id="500", is_mdb=1),
                self.record("s", "Erika Beispiel", xml_redner_id="11000001", dip_activity_ids=["9000"]),
                self.record("v", "Erika Beispiel", party="SPD", votes={"1": "2022-05-19"})]
        mandates = self.mandates(("11000001", "Erika Beispiel", "2021-10-26", "2025-03-26"))
        self.assertEqual(self.groups(rows, mandates), ["o", "rsv"])
        self.assertEqual(registry.match_rows(rows, mandates=mandates)[1]["dip_contradicted"], ["Erika Beispiel"])

    # Value: protects=nobody gets the Stimmen of a namesake; fails_when=one shared word, a surname read as a given name, a
    #   Wahlkreiszusatz that contradicts, a day outside the Mandat or the file's Stand counts as a fit; why_new=a wrong
    #   join shows two people as one, which CONTEXT.md ranks worse than a split; seam=match_rows
    def test_a_name_or_day_that_does_not_fit_joins_nobody(self):
        held = ("2021-10-26", "2025-03-26")
        day = {"1": "2022-05-19"}
        cases = {
            "another given name": ("Müller, Erna", day, "Karl Müller", held),
            "another surname": ("Meier, Karl", day, "Karl Müller", held),
            "one part of a double surname": ("Meier, Karl", day, "Karl Müller-Meier", held),
            "a double surname the file lacks": ("Müller-Meier, Karl", day, "Karl Meier", held),
            "a double surname with a space the file lacks": ("Müller Meier, Karl", day, "Karl Meier", held),
            "a surname that is the other's given name": ("Heinz, Karl", day, "Karl Heinz Müller", held),
            "surname and given name swapped": ("Peter, Karl", day, "Peter Karl", held),
            "a surname alone": ("Müller", day, "Karl Müller", held),
            "another Wahlkreiszusatz": ("Müller (Köln), Karl", day, "Karl Müller (Bonn)", held),
            "one day before the Mandat": ("Müller, Karl", {"1": "2022-05-19", "2": "2021-10-25"}, "Karl Müller", held),
            "the first day after the Mandat": ("Müller, Karl", {"1": "2022-05-19", "2": "2025-03-26"}, "Karl Müller", held),
            "a roll call without a day": ("Müller, Karl", {"1": "2022-05-19", "2": None}, "Karl Müller", held),
            "only days after the Stand": ("Müller, Karl", {"1": "2026-04-30"}, "Karl Müller", ("2025-03-25", None)),
        }
        for label, (printed, votes, listed, days) in cases.items():
            with self.subTest(label):
                rows = [self.record("s", listed, xml_redner_id="11000001", party="SPD"), self.record("v", printed, party="CDU/CSU", votes=votes)]
                self.assertEqual(self.groups(rows, self.mandates(("11000001", listed, *days))), ["s", "v"])
                self.assertEqual(self.unmatched, (" ".join(reversed(printed.split(", "))),))
        # Control: a Mandat open at the Stand covers a later roll call of a record the file already proves.
        rows = [self.record("s", "Karl Müller", xml_redner_id="11000001"),
                self.record("v", "Müller, Karl", party="SPD", votes={"1": "2026-04-29", "2": "2026-12-11"})]
        self.assertEqual(self.groups(rows, self.mandates(("11000001", "Karl Müller", "2025-03-25", None))), ["sv"])

    # Value: protects=a roll-call name two MdBs of that day fit joins neither, and joins the one who held a Mandat when the
    #   other did not; fails_when=the first or the closer name wins, or the days do not decide; why_new=pass 3 never met two
    #   MdBs behind one spelling; seam=match_rows
    def test_a_name_two_mdbs_fit_joins_neither(self):
        rows = [self.record("a", "Karl Otto Müller", xml_redner_id="11000001"), self.record("b", "Karl Emil Müller", xml_redner_id="11000002"),
                self.record("v", "Müller, Karl", party="SPD", votes={"1": "2022-05-19"})]
        both = self.mandates(("11000001", "Karl Otto Müller", "2021-10-26", None), ("11000002", "Karl Emil Müller", "2021-10-26", None))
        self.assertEqual(self.groups(rows, both), ["a", "b", "v"])
        self.assertEqual(self.unmatched, ("Karl Müller",))
        later = self.mandates(("11000001", "Karl Otto Müller", "2021-10-26", None), ("11000002", "Karl Emil Müller", "2025-03-25", None))
        self.assertEqual(self.groups(rows, later), ["av", "b"])

    # Value: protects=a member who changed the surname keeps the Stimmen under every name mdb_zugehoerigkeiten holds, and one
    #   under a name it does not hold stays apart and is named, also when the MdB-Stammdaten file lists both names
    #   (docs/stable-ids.md); fails_when=only the newest name counts, or a shared given name is enough; why_new=the table
    #   takes the name of a Zugehörigkeit's first day, so Obermeier/Bartz fits under Bartz only; seam=match_rows over
    #   derive.mdb_zugehoerigkeiten
    def test_a_changed_surname_joins_only_under_a_name_the_table_holds(self):
        rows = [self.record("s", "Julia Bartz", xml_redner_id="11000001"),
                self.record("v", "Obermeier, Dr. h.c. Julia", party="CDU/CSU", votes={"1": "2016-05-19"})]
        def period(number, first, last):
            membership = {"INSART_LANG": derive.STAMMDATEN_FRAKTION_ART, "MDBINS_VON": first, "MDBINS_BIS": last,
                          "INS_LANG": "Fraktion der Christlich Demokratischen Union/Christlich - Sozialen Union"}
            return {"WP": number, "MDBWP_VON": first, "MDBWP_BIS": last, "INSTITUTIONEN": [membership]}
        def table(*periods):
            names = [{"VORNAME": "Julia", "NACHNAME": "Bartz", "HISTORIE_VON": "22.10.2013"},
                     {"VORNAME": "Julia", "NACHNAME": "Obermeier", "HISTORIE_VON": "23.01.2015"}]
            mdb = {"ID": "11000001", "NAMEN": names, "WAHLPERIODEN": list(periods)}
            return registry.read_mandates(derive.mdb_zugehoerigkeiten([mdb], since_wahlperiode=18), self.STAND)
        renamed_inside, reelected = period("18", "22.10.2013", "24.10.2017"), period("19", "24.10.2017", "26.10.2021")
        self.assertEqual(self.groups(rows, table(renamed_inside)), ["s", "v"])
        self.assertEqual(self.unmatched, ("Dr. h.c. Julia Obermeier",))
        self.assertEqual(self.groups(rows, table(renamed_inside, reelected)), ["sv"])

    # Value: protects=two records in one roll call are never one MdB, and records whose official ids contradict stay apart,
    #   whichever of them fits the name; fails_when=the pass skips the guards of pass 3, or joins the first of two
    #   contradicting records; why_new=each MdB casts one Stimme per roll call, and a provisional Redner-ID waits for the
    #   owner's decision; seam=match_rows
    def test_a_shared_roll_call_or_a_contradicting_id_joins_nobody(self):
        mandates = self.mandates(("11000001", "Karl Müller", "2021-10-26", None))
        speaker = self.record("s", "Karl Müller", xml_redner_id="11000001", dip_person_id="7")
        def voter(rid, day="2022-05-19", vote="1", **ids):
            return self.record(rid, "Müller, Dr. h.c. Karl", party="SPD", votes={vote: day}, **ids)
        cases = {
            "the MdB's own Stimme in the same roll call": ([speaker, self.record("w", "Müller, Karl", party="AfD", votes={"1": "2022-05-19"}, dip_person_id="7"), voter("v")], ["sw", "v"]),
            "two records in one roll call": ([speaker, voter("v"), voter("w")], ["s", "v", "w"]),
            "another DIP id": ([speaker, voter("v", dip_person_id="8")], ["s", "v"]),
            "another Redner-ID": ([speaker, voter("v", xml_redner_id="999990001")], ["s", "v"]),
            "two biography numbers in one Wahlperiode": ([speaker, voter("v", profile_url=self.BIO.format(1), vote_wahlperioden={20}),
                                                          voter("w", vote="2", profile_url=self.BIO.format(2), vote_wahlperioden={20})], ["s", "v", "w"]),
        }
        for label, (rows, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(self.groups(rows, mandates), expected)
                self.assertTrue(self.unmatched)
        # Control: records of different roll calls join, each Wahlperiode with a biography number of its own, beside
        # the abgeordnetenwatch profile of the Reden.
        rows = [{**speaker, "profile_url": "https://www.abgeordnetenwatch.de/profile/karl-mueller"}, voter("v", profile_url=self.BIO.format(1), vote_wahlperioden={20}), voter("w", vote="2", profile_url=self.BIO.format(2), vote_wahlperioden={21})]
        self.assertEqual(self.groups(rows, mandates), ["svw"])

    # Value: protects=an MdB id two persons claim takes no Stimmen; fails_when=the first claim wins, or only partitions
    #   that differ count as a doubt; why_new=shared Redner-IDs (E7) are the known
    #   case of two people under one number; seam=match_rows
    def test_an_mdb_id_two_persons_claim_takes_no_stimmen(self):
        for reviewed in ("mueller", None):
            with self.subTest(first=reviewed):
                rows = [self.record("a", "Karl Otto Müller", xml_redner_id="11000001", partition=reviewed),
                        self.record("b", "Karl Otto Meier", xml_redner_id="11000001", partition="meier"),
                        self.record("v", "Müller, Dr. h.c. Karl Otto", party="SPD", votes={"1": "2022-05-19"})]
                self.assertEqual(self.groups(rows, self.mandates(("11000001", "Karl Otto Müller", "2021-10-26", None))), ["a", "b", "v"])
                self.assertEqual(self.unmatched, ("Dr. h.c. Karl Otto Müller",))

    # Value: protects=the roll-call records of an MdB who never spoke are one person, and count as matched; fails_when=the
    #   pass needs a speaker, so the two spellings stay two persons; why_new=8 MdBs of the store have Stimmen and no Rede;
    #   seam=match_rows
    def test_the_records_of_an_mdb_without_a_rede_join_each_other(self):
        rows = [self.record("v", "Trabert, Gerhard", party="Die Linke", votes={"1": "2025-06-25"}),
                self.record("w", "Trabert, Prof. Dr. h.c. Gerhard", party="Die Linke", votes={"2": "2025-06-26"})]
        self.assertEqual(self.groups(rows, self.mandates(("11000001", "Gerhard Trabert", "2025-03-25", None))), ["vw"])
        self.assertEqual(self.unmatched, ())


if __name__ == "__main__":
    unittest.main()
