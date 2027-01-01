"""DIP's own record of an office holder and the person who gives the Reden
(docs/stable-ids.md, "DIP records and DIP's activities")."""
from __future__ import annotations
import contextlib
import io
import itertools
import unittest
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as build
import member_rows
import persist_store as store
import person_registry as registry
import stable_ids
from _registry_fixture import RegistryFixture
from test_registry_contracts import report

HAHN = ("8208", "Florian Hahn, Staatsmin., Auswärtiges Amt")


def sitting(pid, speakers, activities, sampled=()):
    """A report whose Reden are given by ``speakers`` (Redner-ID, printed name) and
    whose DIP activities name ``activities`` (DIP id, titel); every DIP person named
    is sampled, as a build does."""
    r = report(pid, names=[name for _, name in speakers])
    for speech, (redner_id, _) in zip(r["agenda_items"][0]["xml_speakers"], speakers):
        speech["speaker"].update(xml_redner_id=redner_id, fraktion=None)
    r["api_records"] = {"aktivitaeten": [
        {"id": f"{pid}-a{index}", "aktivitaetsart": "Rede", "person_id": dip_id, "titel": titel}
        for index, (dip_id, titel) in enumerate(activities)]}
    r["sampled_people"] = [{"id": dip_id, "titel": titel} for dip_id, titel in {**dict(activities), **dict(sampled)}.items()]
    return r


#: The people DIP gives two records: (name, Redner-ID, the record that speaks for
#: the person, the other record), a literal of its own so that a dropped or turned
#: entry fails. For the five MdBs the roster's record speaks: it holds the biography.
TWO_DIP_RECORDS = [
    ("Dr. Carsten Linnemann", "11004098", "1173", ("8250", "Bundesmin., Bundesministerium für Gesundheit")),
    ("Steffen Bilger", "11004011", "1013", ("8251", "Bundesmin., Bundesministerium für Verkehr")),
    ("Johannes Steiniger", "11004418", "1624", ("8255", "Parl. Staatssekr., Bundesministerium für Wirtschaft und Energie")),
    ("Dr. Lars Castellucci", "11004257", "1537", ("8247", "Beauftr. d. Bundesregierung")),
    ("Henning Otte", "11003821", "615", ("8226", "Wehrbeauftr. d. Dt. Bundestages")),
    ("Alexander Schweitzer", "999990149", "8281", ("7793", "MdBR (Ministerpräsident), Rheinland-Pfalz")),
]


class DipOfficeRecordTests(RegistryFixture, unittest.TestCase):
    def build(self, *reports, previous=None):
        if previous is None:
            self.builds += 1
            conn = self.open_store(f"build-{self.builds}.sqlite")
            registry.begin_build(conn)
        else:
            conn = self.next_build(previous)
        for r in reports:
            store.persist_report(conn, r)
        self.totals = registry.reconcile(conn)
        return conn

    # Value: protects=the record DIP keeps for an office stands on the person who gives the Reden, by DIP's own activity in a sitting; fails_when=the activities are not read, or the join retires a key; why_new=43 people's pages left out 88 Reden DIP lists, because the row hung on a second person; seam=none
    def test_an_office_record_joins_the_speaker_dip_names_in_the_sitting(self):
        conn = self.build(sitting("s1", [("11004049", "Florian Hahn"), ("2", "Ada Example")], [HAHN]))
        self.assertEqual(self.grouping(conn), {frozenset({"dip:8208", "xml:11004049"}), frozenset({"xml:2"})})
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM person_aliases").fetchone()[0], 0)

    # Value: protects=any name the sitting prints for a speaker can be the one DIP names, and an activity without a DIP person decides nothing; fails_when=only the last printed name is read, or such an activity counts as a namesake; why_new=every other case prints one name per speaker and names a DIP person per activity; seam=none
    def test_every_printed_name_counts_and_an_activity_without_a_person_does_not(self):
        r = sitting("s1", [("1", "Florian Hahn"), ("1", "Staatsminister Hahn")], [HAHN])
        r["api_records"]["aktivitaeten"].append({"id": "s1-x", "aktivitaetsart": "Rede", "person_id": None, "titel": HAHN[1]})
        self.assertEqual(self.grouping(self.build(r)), {frozenset({"dip:8208", "xml:1"})})

    # Value: protects=a DIP record joins only a speaker whose printed name is its own, titles and accents aside; fails_when=a shared surname is enough, or an accent or title keeps one person apart; why_new=DIP files a Rede of Till Steffen under Staatssekretär Thomas Steffen (21/18), and prints Francois for François de Rugy (19/9); seam=none
    def test_only_the_speaker_of_its_name_joins(self):
        for printed, titel, joined in (
                ("Dr. Till Steffen", "Dr. Thomas Steffen, Staatssekr., Bundesministerium für Wirtschaft und Energie", False),
                ("Dr. Thomas Steffen", "Thomas Steffen, Staatssekr., Bundesministerium für Wirtschaft und Energie", True),
                ("François de Rugy", "Francois de Rugy, Gast", True),
                ("Karl Müller", "Karl Muller, Gast", False),
                ("Karl Müller", "Müller, Gast", False),
                ("Karl Heinz Müller", "Karl Müller, Gast", True),
                ("Karl Heinz Müller", "Karl Peter Müller, Gast", False)):
            with self.subTest(printed=printed, titel=titel):
                conn = self.build(sitting("s1", [("1", printed)], [("70", titel)]))
                self.assertEqual(frozenset({"dip:70", "xml:1"}) in self.grouping(conn), joined)

    # Value: protects=a sitting with two people of one name proves nothing for either, and leaves what another sitting proves; fails_when=the first of two namesakes is taken, or DIP's two namesakes read as a contradiction; why_new=the name is only unambiguous within a sitting that prints it once; seam=none
    def test_two_of_one_name_in_the_sitting_prove_nothing(self):
        two_speakers = sitting("s1", [("1", "Michael Müller"), ("2", "Dr. Michael Müller")], [("70", "Michael Müller, MdBR, Berlin")])
        two_dip_persons = sitting("s1", [("1", "Michael Müller")], [("70", "Michael Müller, MdBR, Berlin"), ("71", "Michael Müller, Gast")])
        for case in (two_speakers, two_dip_persons):
            conn = self.build(case)
            self.assertTrue(all(len(members) == 1 for members in self.grouping(conn)))
        conn = self.build(two_dip_persons, sitting("s2", [("1", "Michael Müller")], [("70", "Michael Müller, MdBR, Berlin")]))
        self.assertEqual(self.grouping(conn), {frozenset({"dip:70", "xml:1"}), frozenset({"dip:71"})})

    # Value: protects=an office holder who only answers questions is joined too; fails_when=the names of the Beiträge are not read; why_new=many Parl. Staatssekretäre give no Rede in a sitting; seam=none
    def test_a_speaker_who_only_answers_in_the_fragestunde_joins(self):
        r = sitting("s1", [("2", "Ada Example")], [("1211", "Cornelia Pieper, Staatsmin., Auswärtiges Amt")])
        r["agenda_items"][0]["xml_contributions"] = [
            {"kind": "fragestunde_antwort", "sequence": 1, "speaker": {"display_name": "Cornelia Pieper", "xml_redner_id": "11003208"},
             "char_count": 4, "text": "Nein"}]
        self.assertIn(frozenset({"dip:1211", "xml:11003208"}), self.grouping(self.build(r)))

    # Value: protects=sittings that contradict each other join nobody and are named; fails_when=one DIP id joins two Redner-IDs, or one speaker two DIP persons, in whichever order the sittings come; why_new=a rule without a reviewer must stop where the source disagrees with itself; seam=none
    def test_contradicting_sittings_join_nobody_and_are_named(self):
        one_dip_two_speakers = [sitting("s1", [("1", "Florian Hahn")], [HAHN]), sitting("s2", [("2", "Florian Hahn")], [HAHN])]
        one_speaker_two_dip = [sitting("s1", [("1", "Florian Hahn")], [HAHN]), sitting("s2", [("1", "Florian Hahn")], [("99", "Florian Hahn, Gast")])]
        for case in (one_dip_two_speakers, one_speaker_two_dip):
            for reports in itertools.permutations(case):
                conn = self.build(*reports)
                self.assertTrue(all(len(members) == 1 for members in self.grouping(conn)), self.grouping(conn))
                self.assertEqual(self.totals["dip_contradicted"], ["Florian Hahn"])

    # Value: protects=the join follows DIP's activities: a replay groups like a fresh build, whatever the order, and drops the join when they no longer support it; fails_when=the join retires a key, or evidence of an earlier build survives; why_new=nobody reviews these joins, so a wrong one must be undone by a corrected source; seam=none
    def test_the_join_is_recomputed_from_the_sittings_of_the_build(self):
        proof = [sitting("s1", [("1", "Florian Hahn")], [HAHN]), sitting("s2", [("2", "Ada Example"), ("1", "Florian Hahn")], [HAHN])]
        withdrawn = [sitting("s1", [("1", "Florian Hahn")], [], [HAHN]), sitting("s2", [("2", "Ada Example"), ("1", "Florian Hahn")], [], [HAHN])]
        joined = {frozenset({"dip:8208", "xml:1"}), frozenset({"xml:2"})}
        apart = {frozenset({"dip:8208"}), frozenset({"xml:1"}), frozenset({"xml:2"})}
        for order in itertools.permutations(range(2)):
            first = self.build(*(proof[i] for i in order))
            self.assertEqual(self.grouping(first), joined)
            replayed = self.build(*(proof[i] for i in reversed(order)), previous=first)
            self.assertEqual(self.grouping(replayed), joined)
            self.assertEqual(self.person_of_records(replayed), self.person_of_records(first))
            self.assertEqual(self.grouping(self.build(*(withdrawn[i] for i in order), previous=replayed)), apart)

    # Value: protects=the page of the person who gives the Reden names the ones DIP lists behind the cut of a Protokoll file; fails_when=the entry stays on the office record's person, which has no page; why_new=88 such entries of 43 people, Florian Hahn among them, stood on no page; seam=none
    def test_the_speakers_page_names_the_reden_dip_lists_under_the_office_record(self):
        r = sitting("s1", [("1", "Florian Hahn")], [HAHN])
        r["validation_summary"]["protocol_cut"] = {
            "announced": "Schluss", "last_rede_id": "s1-r0", "unplaced_reden": 0, "entries": [
                {"dip_activity_id": "x1", "kind": "rede", "dip_person_id": HAHN[0], "speaker": HAHN[1], "page": 9, "quadrant": "A"}]}
        conn = self.build(r)
        store.resolve_unprinted_people(conn)
        pages = {mp["name"]: (mp.get("unprinted") or {}).get("rede") for mp in member_rows.collect_abgeordnete(conn)[0] if mp["has_page"]}
        self.assertEqual(pages, {"Florian Hahn": 1})

    # Value: protects=a person with two DIP records is one person, and an MdB's roster record still gives the page its biography; fails_when=a dip_successors entry is dropped, or points from the MdB record to the office record; why_new=two DIP ids contradict, so no rule joins them, and the entry the other way round would take the MdB's biography; seam=none
    def test_the_shipped_entries_join_two_dip_records_of_one_person(self):
        r = sitting("s1", [(redner_id, name) for name, redner_id, *_ in TWO_DIP_RECORDS],
                    # DIP can name both records of one person in a sitting: they are no namesakes.
                    [("615", "Henning Otte, MdB, CDU/CSU"),
                     *((dip_id, f"{name}, {office}") for name, _, _, (dip_id, office) in TWO_DIP_RECORDS)],
                    [("8281", "Alexander Schweitzer, Bundesmin., Bundesministerium für Arbeit und Soziales")])
        self.builds += 1
        conn = self.open_store(f"build-{self.builds}.sqlite")
        registry.begin_build(conn)
        for name, _, dip_id, _ in TWO_DIP_RECORDS[:5]:
            self.up(conn, stable_ids.roster_occurrence_id(dip_id), f"dip:{dip_id}", f"{name}, MdB, CDU/CSU", dip=dip_id, mdb=True,
                    party="CDU/CSU", wahlperiode="[19, 20]")
        store.persist_report(conn, r)
        self.assertEqual(registry.reconcile(conn)["dip_contradicted"], [])
        self.assertEqual(self.grouping(conn), {frozenset({f"xml:{redner_id}", f"dip:{dip_id}", f"dip:{other[0]}"})
                                               for _, redner_id, dip_id, other in TWO_DIP_RECORDS})
        self.assertEqual({(mp["name"].split(",")[0], tuple(mp["wahlperioden"])) for mp in member_rows.collect_abgeordnete(conn)[0]},
                         {(name, (19, 20)) for name, *_ in TWO_DIP_RECORDS[:5]} | {("Alexander Schweitzer", ())})

    # Value: protects=an MdB keeps the one page with biography and Reden when DIP issues a new office record and files the activities under it; fails_when=the activity joins the speaker before the roster record of its name and Fraktion is considered, live or no longer listed, or nothing names the case; why_new=for each of the five shipped MdB entries the rule alone would have moved all Reden to a page without biography, in silence; seam=none
    def test_an_unreviewed_office_record_leaves_the_mdbs_page_whole(self):
        def erika(dip_id, titel):
            r = sitting("s1", [("1", "Erika Beispiel")], [(dip_id, titel)])
            r["agenda_items"][0]["xml_speakers"][0]["speaker"]["fraktion"] = "SPD"
            return r

        def roster(conn):
            self.up(conn, stable_ids.roster_occurrence_id("500"), "dip:500", "Erika Beispiel, MdB, SPD", dip="500", mdb=True, party="SPD", wahlperiode="[20, 21]")

        office = erika("9000", "Erika Beispiel, Bundesmin., Bundesministerium für Verkehr")
        for listed_again in (True, False):
            with self.subTest(listed_again=listed_again):
                self.builds += 1
                conn = self.open_store(f"build-{self.builds}.sqlite")
                registry.begin_build(conn)
                roster(conn)
                store.persist_report(conn, erika("500", "Erika Beispiel, MdB, SPD"))
                registry.reconcile(conn)
                conn = self.next_build(conn)
                if listed_again:
                    roster(conn)
                store.persist_report(conn, office)
                totals = registry.reconcile(conn)
                self.assertEqual(self.grouping(conn), {frozenset({"dip:500", "xml:1"}), frozenset({"dip:9000"})})
                self.assertEqual(totals["dip_contradicted"], ["Erika Beispiel"])

    # Value: protects=the build log names the speakers DIP's activities contradict, whom another match may still have joined, and says nothing without one; fails_when=a contradiction leaves a person split in silence; why_new=the log line is the only sign that a reviewed entry is needed; seam=none
    def test_the_log_names_the_speakers_dip_contradicts(self):
        def logged(totals):
            log = io.StringIO()
            with contextlib.redirect_stderr(log):
                build.log_contradicted_dip_persons(totals)
            return log.getvalue()

        self.build(sitting("s1", [("1", "Florian Hahn")], [HAHN]))
        self.assertEqual(logged(self.totals), "")
        self.build(sitting("s1", [("1", "Florian Hahn")], [HAHN]), sitting("s2", [("2", "Florian Hahn")], [HAHN]))
        self.assertEqual(logged(self.totals), "DIP persons: 1 speaker not joined through DIP's activities, which contradict each other or the speaker's own DIP record "
                                              "(review: dip_successors or same_person): Florian Hahn\n")


if __name__ == "__main__":
    unittest.main()
