"""Redner-IDs the Bundestag gives to more than one person (docs/source-errors.md E7).

These tests read the shipped scripts/person_corrections.json, so they cover the
reviewed entries themselves and not a fixture of them."""
from __future__ import annotations
import contextlib
import io
import itertools
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import re
from unittest import mock
import _support
import build_site as build
import member_rows
import derive
import persist_store as store
import person_registry as registry
import reviewed_units
import stable_ids
import validate_dip_protocol as dip
from _registry_fixture import RegistryFixture

PROTOCOL = {"id": "p1", "dokumentnummer": "19/1", "datum": "2018-01-01"}
STAATSSEKRETAERIN = "Parl. Staatssekretärin bei der Bundesministerin für Arbeit und Soziales"

#: Every printed person under the five ids, as the source prints them:
#: (Redner-ID, printed name, Fraktion, role).
SPEAKERS = [
    ("999990108", "Anette Kramme", None, STAATSSEKRETAERIN),
    ("999990108", "Maika Friemann-Jennert", "CDU/CSU", None),
    ("999990124", "Annette Widmann-Mauz", None, "Parl. Staatssekretärin beim Bundesminister für Gesundheit"),
    ("999990124", "Dr. Andreas Bovenschulte", None, "Bürgermeister (Bremen)"),
    ("999990127", "Enak Ferlemann", None, "Parl. Staatssekretär beim Bundesminister für Verkehr und digitale Infrastruktur"),
    ("999990127", "Peter Beuth", None, "Staatsminister (Hessen)"),
    ("999990141", "Dr. Mehmet Daimagüler", None, "Beauftragter der Bundesregierung gegen Antiziganismus"),
    ("999990141", "Judith Gerlach", None, "Staatsministerin (Bayern)"),
    ("10000", "Marja-Liisa Völlers", "SPD", None),
    ("10000", "Olaf in der Beek", "FDP", None),
    # 19/60 prints <fraktion>Bremen</fraktion> here; the parser reads a Land beside its
    # Bundesrat member as no Fraktion (derive.printed_fraktion).
    ("10000", "Dr. Carsten Sieling, Bürgermeister", None, "Bürgermeister (Bremen)"),
]

#: The DIP rows of the people who hold no Redner-ID of their own, as the roster prints them.
ROSTER = [
    ("7189", "Maika Friemann-Jennert, MdB, CDU/CSU", "CDU/CSU"),
    ("7131", "Dr. Andreas Bovenschulte, MdBR (Präsident des Senats), Bremen", None),
    ("1809", "Peter Beuth, Stellv. MdBR (Minister des Innern und für Sport), Hessen", None),
    ("7727", "Dr. Mehmet Daimagüler, Beauftr. d. Bundesregierung", None),
    ("7686", "Judith Gerlach, Stellv. MdBR (Staatsministerin), Bayern", None),
]


def speaker(xml_id, name, fraktion=None, role=None, **extra):
    return {"xml_redner_id": xml_id, "display_name": name, "fraktion": fraktion, "role": role, **extra}


#: One <rede> of each sitting the T4 run acquires (and two stored ones), trimmed from
#: the Bundestag XML to the speaker line and two paragraphs (docs/source-errors.md E7).
T4_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "shared-redner-ids"

#: Where each of those Reden belongs: (sitting, rede_id) -> record identity.
T4_HOMES = {
    ("18/223", "ID1822300400"): "xml:11004167",  # Steinmeier, Bundespräsident, printed under 11004105
    ("18/119", "ID1811903700"): "xml:11004105",  # Dr. Thomas de Maizière, the id's holder
    ("18/100", "ID1810007200"): "xml:11004105",  # the same, printed "Dr. Thomas Maizière"
    ("19/1", "ID19101300"): "xml:11001938",  # Schäuble, Präsident, printed under 11002190
    ("19/37", "ID193701000"): "xml:11002190",  # Dr. Hermann Otto Solms, the id's holder
    ("18/180", "ID1818001000"): "dip:6983",  # Monika Heinold, Ministerin (Schleswig-Holstein)
    ("18/183", "ID1818302300"): "xml:11004741",  # Thomas Heilmann, Senator (Berlin)
}


def t4_units():
    """(sitting, rede_id, speaker, sideless) of every unit the parser reads from the
    fixtures, with the reviewed entries of those Reden, as the build reads them."""
    units = []
    for path in sorted(T4_FIXTURES.glob("*.xml")):
        xml = path.read_text(encoding="utf-8")
        root = ET.fromstring(xml)
        sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
        rede_ids = {rede.get("id") for rede in root.iter("rede")}
        with _support.shipped_reviewed_units():
            reviewed = [entry for entry in reviewed_units.for_sitting(sitting) if entry["rede_id"] in rede_ids and entry["kind"] != reviewed_units.SECTION]
        for item in dip.parse_protocol_xml(xml, reviewed)["agenda_items"]:
            units.extend((sitting, unit["rede_id"], unit["speaker"], unit.get("kind") in derive.SIDELESS_KINDS)
                         for key in ("speeches", "contributions") for unit in item[key])
    return units


def _rede(rede_id, redner_id, first, last, role):
    return (f'<rede id="{rede_id}"><p klasse="redner"><redner id="{redner_id}"><name><vorname>{first}</vorname>'
            f'<nachname>{last}</nachname><rolle><rolle_lang>{role}</rolle_lang><rolle_kurz>{role}</rolle_kurz></rolle></name></redner>'
            f'{first} {last}, {role}: </p><p klasse="J_1">Herr Präsident! Meine Damen und Herren! Wir beraten heute über den '
            f'vorliegenden Antrag und die Frage, wie die Länder und der Bund die Mittel künftig verteilen. </p></rede>')


#: A sitting with two speakers under 999990127 and the profile owner of 11005304.
REPARSE_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<dbtplenarprotokoll wahlperiode="20" sitzung-nr="998" sitzung-datum="01.01.2023" start-seitennr="1">'
    '<sitzungsverlauf><tagesordnungspunkt top-id="Tagesordnungspunkt 1"><p klasse="T_ohne_NaS">Beratung des Antrags zur Verteilung der Mittel </p>'
    + _rede("ID2099800100", "999990127", "Peter", "Beuth", "Staatsminister (Hessen)")
    + _rede("ID2099800200", "999990127", "Enak", "Ferlemann", "Parl. Staatssekretär beim Bundesminister für Verkehr und digitale Infrastruktur")
    + _rede("ID2099800300", "11005304", "Alexander", "Föhr", "Staatssekretär (Hessen)")
    + '</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')


#: The MdBs of the second E15 round, a literal of its own so that a dropped or
#: reordered entry fails: (name, Fraktion, DIP id, MdB-Stammdaten id, placeholder
#: Redner-ID, whether the XML also prints the Stammdaten id). No placeholder: the
#: XML prints no id of their own. No DIP id: DIP holds the person only under a
#: government office (Träger, Warken), so the store has no MdB roster record.
GRUENE = "BÜNDNIS 90/DIE GRÜNEN"
SPLIT_MDBS = [
    ("Carsten Träger", "SPD", None, "11004426", "999190001", True),
    ("Bettina Bähr-Losse", "SPD", "1915", "11004640", "999980100", False),
    ("Rainer Hajek", "CDU/CSU", "1923", "11004641", "999980101", False),
    ("Mathias Edwin Höschel", "CDU/CSU", "1929", "11004642", "999980102", False),
    ("Nina Warken", "CDU/CSU", None, "11004437", "999980202", True),
    ("Christian Natterer", "CDU/CSU", "7172", "11004961", "999990104", False),
    ("Kristina Nordt", "CDU/CSU", "7187", "11004966", "999990107", False),
    ("Christopher Gohl", "FDP", "7190", "11004968", "999990110", False),
    ("Agnes Alpers", "DIE LINKE", "1004", "11004002", None, False),
    ("Bernhard Schulte-Drüggelte", "CDU/CSU", "416", "11003629", None, False),
    ("Boris Gamanov", "AfD", "7901", "11005463", None, False),
    ("Johannes F. Kretschmann", GRUENE, "7879", "11005319", None, False),
    ("Ronald Pofalla", "CDU/CSU", "685", "11001726", None, False),
    ("Uwe Foullong", "DIE LINKE", "7898", "11005460", None, False),
    ("Wolfgang Wetzel", GRUENE, "7168", "11004960", None, False),
    ("Zeki Gökhan", "DIE LINKE", "7218", "11004972", None, False),
    ("Maika Friemann-Jennert", "CDU/CSU", "7189", "11004967", None, False),
]


#: Office holders the XML prints under two or three Redner-IDs, a literal of its own
#: so that a dropped or reordered entry fails: (name, DIP record the entry names or
#: None, [(Redner-ID, Fraktion, role)...]), as the sources print them. An id of the
#: MdB-Stammdaten stands first; Schwesig, Wanka, Pegel, Backhaus, Dreyer and
#: Fritsche have none. Second reading 2026-12-25 (docs/plans/person-matching/report.md).
VERTEIDIGUNG = "Bundesministerin der Verteidigung"
OFFICE_HOLDERS = [
    ("Heiko Maas", None, [("11004809", None, "Bundesminister des Auswärtigen"),
                          ("999990001", None, "Bundesminister der Justiz und für Verbraucherschutz")]),
    ("Olaf Scholz", None, [("11003231", None, "Bundeskanzler"), ("999990062", None, "Erster Bürgermeister (Hamburg)"),
                           ("999990073", None, "Bundesminister der Finanzen")]),
    ("Dr. Günter Krings", None, [("11003574", "CDU/CSU", None),
                                 ("999990112", None, "Parl. Staatssekretär beim Bundesminister des Innern")]),
    ("Julia Klöckner", None, [("11003566", "CDU/CSU", None),
                              ("999990072", None, "Bundesministerin für Ernährung und Landwirtschaft")]),
    ("Svenja Schulze", None, [("11005217", "SPD", None),
                              ("999990074", None, "Bundesministerin für Umwelt, Naturschutz und nukleare Sicherheit")]),
    ("Boris Pistorius", ("7650", "Bundesmin., Bundesministerium der Verteidigung"),
     [("11005543", None, "Bundesminister der Verteidigung"), ("999990093", None, "Bundesminister der Verteidigung"),
      ("999990038", None, "Minister (Niedersachsen)")]),
    ("Nancy Faeser", None, [("11005452", "SPD", None),
                            ("999990119", None, "Bundesministerin des Innern und für Heimat")]),
    ("Manuela Schwesig", ("1959", "MdBR (Ministerpräsidentin), Mecklenburg-Vorpommern"),
     [("999990099", None, "Ministerpräsidentin (Mecklenburg-Vorpommern)"),
      ("999990002", None, "Bundesministerin für Familie, Senioren, Frauen und Jugend")]),
    ("Dr. Johanna Wanka", ("1457", "Bundesmin., Bundesministerium für Bildung und Forschung"),
     [("999990030", None, "Bundesministerin für Bildung und Forschung"),
      ("999990003", None, "Bundesministerin für Bildung und Forschung")]),
    ("Horst Seehofer", ("6988", "Bundesmin., Bundesministerium des Innern, für Bau und Heimat"),
     [("11002140", None, "Bundesminister des Innern, für Bau und Heimat"),
      ("999990075", None, "Bundesminister des Innern, für Bau und Heimat")]),
    ("Dr. Volker Wissing", ("7517", "Bundesmin., Bundesministerium für Digitales und Verkehr"),
     [("11003702", None, "Bundesminister für Digitales und Verkehr"),
      ("999990079", None, "Staatsminister (Rheinland-Pfalz)")]),
    ("Dr. Ralf Brauksiepe", None, [("11003055", "CDU/CSU", None),
                                   ("999990116", None, "Parl. Staatssekretär bei der " + VERTEIDIGUNG)]),
    ("Annegret Kramp-Karrenbauer", ("7118", "Bundesmin., Bundesministerium der Verteidigung"),
     [("11003023", None, VERTEIDIGUNG), ("999990083", None, VERTEIDIGUNG)]),
    ("Michael Müller", None, [("11005161", "SPD", None), ("999990106", None, "Regierender Bürgermeister (Berlin)")]),
    ("Dr. Hans-Peter Bartels", ("1882", "Wehrbeauftr. d. Dt. Bundestages"),
     [("11003031", "SPD", None), ("999990006", None, "Wehrbeauftragter des Deutschen Bundestages")]),
    ("Bodo Ramelow", ("8174", "Bundestagsvizepräs."),
     [("11003824", "Die Linke", None), ("999990081", None, "Ministerpräsident (Thüringen)")]),
    ("Christian Pegel", ("7788", "Stellv. MdBR (Minister für Inneres, Bau und Digitalisierung), Mecklenburg-Vorpommern"),
     [("999990145", None, "Minister (Mecklenburg-Vorpommern)"), ("999990059", None, "Minister (Mecklenburg-Vorpommern)")]),
    ("Dr. Till Backhaus", ("7668", "Stellv. MdBR (Minister für Klimaschutz, Landwirtschaft, ländliche Räume und Umwelt), "
                                   "Mecklenburg-Vorpommern"),
     [("999990060", None, "Minister (Mecklenburg-Vorpommern)"), ("999990098", None, "Minister (Mecklenburg-Vorpommern)")]),
    ("Malu Dreyer", ("1451", "MdBR (Ministerpräsidentin), Rheinland-Pfalz"),
     # As Präsidentin des Bundesrates in 18/223: an Ansprache, which has no Sprechrolle.
     [("999950000", None, None), ("999990102", None, "Ministerpräsidentin (Rheinland-Pfalz)")]),
    ("Klaus-Dieter Fritsche", ("1801", "Staatssekr., Bundeskanzleramt"),
     [("999990013", None, "Staatssekretär im Bundeskanzleramt"), ("999990101", None, "Staatssekretär im Bundeskanzleramt")]),
]


def mandate_owners(conn, names):
    """``registry.mandate_owners`` over the store's current records, for the given
    MdB-Stammdaten ids and names."""
    rows = [dict(row) for row in conn.execute(
        "SELECT m.id, m.person_id, m.display_name, m.aw_politician_id, m.aw_match, m.dip_person_id, m.xml_redner_id, "
        "r.partition, r.evidence_json FROM mps m LEFT JOIN person_records r ON r.id = m.id")]
    return registry.mandate_owners(rows, {row["id"]: row["person_id"] for row in rows}, names)


class SharedRednerIdTests(RegistryFixture, unittest.TestCase):
    def build(self, conn=None, speakers=SPEAKERS, roster=(), extra=None):
        self.stores = getattr(self, "stores", 0) + 1
        conn = conn or self.open_store(f"build-store-{self.stores}.sqlite")
        registry.begin_build(conn)
        for dip, name, party in roster:
            self.up(conn, f"roster:{dip}", f"dip:{dip}", name, dip=dip, mdb=True, party=party)
        self.results = {}
        for index, entry in enumerate(speakers):
            occurrence = f"occ-{entry[1]}-{index}"
            self.results[occurrence] = store.resolve_speaker(
                conn, speaker(*entry, **(extra or {})), store.utc_now(), "p1", f"ID{index}", occurrence, PROTOCOL)
        registry.reconcile(conn)
        return conn

    def person_of(self, conn, occurrence):
        return conn.execute("SELECT person_id FROM person_bindings WHERE id=?", (occurrence,)).fetchone()[0]

    def person_of_identity(self, conn, identity):
        return conn.execute("SELECT person_id FROM person_records WHERE identity_key=?", (identity,)).fetchone()[0]

    # Value: protects=each of the five shared ids files every printed person apart and off the shared record; fails_when=an entry is dropped from person_corrections.json or a printed name stops matching its label; why_new=the store filed 43 units under the wrong person; seam=none
    def test_each_shared_id_gives_each_printed_person_their_own_record(self):
        conn = self.build(roster=ROSTER)
        for occurrence in (row[0] for row in conn.execute("SELECT id FROM person_bindings WHERE id LIKE 'occ-%'")):
            printed = occurrence.split("-", 1)[1].rsplit("-", 1)[0]
            record = conn.execute(
                "SELECT r.evidence_json FROM person_bindings b JOIN person_records r ON r.id=b.record_id WHERE b.id=?",
                (occurrence,)).fetchone()[0]
            self.assertIn(printed, [pair[0] for pair in json.loads(record)["pairs"]])
        persons = {self.person_of(conn, f"occ-{entry[1]}-{index}") for index, entry in enumerate(SPEAKERS)}
        self.assertEqual(len(persons), len(SPEAKERS))
        for xml_id in ("999990108", "999990124", "999990127", "999990141", "10000"):
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM person_records WHERE identity_key=?", (f"xml:{xml_id}",)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mps WHERE xml_redner_id=?", (xml_id,)).fetchone()[0], 0)

    # Value: protects=one page per person: a role occurrence under a shared id lands on the person of the speaker's own id, not on a new page beside it; fails_when=own_ids is dropped so the partition forks a second person for Kramme, Widmann-Mauz or Ferlemann; why_new=a plain partition files the right person but on a page of its own; seam=none
    def test_people_with_their_own_redner_id_get_no_second_page(self):
        pairs = [("999990108", "Anette Kramme", None, STAATSSEKRETAERIN, "11003162", "Anette Kramme", "SPD"),
                 ("999990124", "Annette Widmann-Mauz", None, "Parl. Staatssekretärin beim Bundesminister für Gesundheit", "11003259", "Annette Widmann-Mauz", "CDU/CSU"),
                 ("999990127", "Enak Ferlemann", None, "Parl. Staatssekretär beim Bundesminister für Verkehr und digitale Infrastruktur", "11003525", "Enak Ferlemann", "CDU/CSU")]
        speakers = [entry for shared, name, fraktion, role, own, own_name, party in pairs
                    for entry in ((shared, name, fraktion, role), (own, own_name, party, None))]
        conn = self.build(speakers=speakers)
        for index, (_, name, *_rest) in enumerate(pairs):
            self.assertEqual(self.person_of(conn, f"occ-{name}-{index * 2}"), self.person_of(conn, f"occ-{name}-{index * 2 + 1}"))
        self.assertEqual(conn.execute("SELECT COUNT(DISTINCT person_id) FROM person_bindings").fetchone()[0], 3)

    # Value: protects=the shipped same_person entries join an MdB's provisional and own Redner-ID and their roster record into one person, each record keeping its printed id, and refuse the build when the XML gives a listed id to someone else; fails_when=an entry is dropped or names a wrong id, or a reused provisional id files two people as one; why_new=14 MdBs were two persons and an empty roster page (docs/source-errors.md E15); seam=none
    def test_the_shipped_same_person_entries_join_both_redner_ids_and_the_roster(self):
        gruene = "BÜNDNIS 90/DIE GRÜNEN"
        roster = [("7173", f"Dr. Janosch Dahmen, MdB, {gruene}", gruene), ("319", "Uda Carmen Freia Heller, MdB, CDU/CSU", "CDU/CSU")]
        speakers = [("999990105", "Dr. Janosch Dahmen", gruene, None), ("11004962", "Dr. Janosch Dahmen", gruene, None),
                    ("11003550", "Uda Heller", "CDU/CSU", None)]
        conn = self.build(speakers=speakers, roster=roster)
        self.assertEqual(self.grouping(conn), {frozenset({"xml:999990105", "xml:11004962", "dip:7173"}), frozenset({"xml:11003550", "dip:319"})})
        self.assertEqual({row[0] for row in conn.execute("SELECT xml_redner_id FROM mps") if row[0]}, {"999990105", "11004962", "11003550"})
        with self.assertRaisesRegex(registry.RegistryError, "999990105"):
            self.build(speakers=[*speakers, ("999990105", "Bea Fremd", "SPD", None)], roster=roster)

    # Value: protects=people with no Redner-ID of their own land on their DIP person, whose page already exists; fails_when=the dip: form of own_ids binds a separate record, or a replay keeps the occurrence on the old xml record; why_new=Beuth, Gerlach, Bovenschulte, Daimagüler and Friemann-Jennert hold only a DIP id; seam=none
    def test_people_with_only_a_dip_id_land_on_their_dip_person(self):
        conn = self.build(roster=ROSTER)
        for printed, index, dip in (("Dr. Andreas Bovenschulte", 3, "7131"), ("Peter Beuth", 5, "1809"), ("Dr. Mehmet Daimagüler", 6, "7727"), ("Judith Gerlach", 7, "7686")):
            self.assertEqual(self.person_of(conn, f"occ-{printed}-{index}"), self.person_of_identity(conn, f"dip:{dip}"), printed)
        row = conn.execute("SELECT display_name, xml_redner_id, dip_person_id FROM mps WHERE identity_key='dip:1809'").fetchone()
        self.assertEqual(tuple(row), ("Peter Beuth", None, "1809"))

    # Value: protects=each person keeps the name-found profile of their own name and gets no one else's; fails_when=the fold picks one profile for the id's speakers (Ferlemann showed Beuth's), a Redner-ID lookup under a shared id survives, or reparse copies a profile across the id; why_new=the store linked Ferlemann to peter-beuth and Daimagüler to judith-gerlach; seam=build_site.py enrich_report_with_profiles
    def test_a_profile_stays_with_its_own_person(self):
        conn = self.open_store("profiles.sqlite")
        registry.begin_build(conn)
        now = store.utc_now()
        beuth = {"id": 135405, "match": "name", "url": "https://www.abgeordnetenwatch.de/profile/peter-beuth"}
        store.resolve_speaker(conn, speaker("999990127", "Peter Beuth", None, "Staatsminister (Hessen)", abgeordnetenwatch=beuth), now, "p1", "ID1", "occ-beuth", PROTOCOL)
        store.resolve_speaker(conn, speaker("999990127", "Enak Ferlemann", None, "Parl. Staatssekretär beim Bundesminister für Verkehr und digitale Infrastruktur",
                                            abgeordnetenwatch={"id": 7, "match": "ext_id", "url": "https://aw.example/7"}), now, "p1", "ID2", "occ-ferlemann", PROTOCOL)
        registry.reconcile(conn)
        rows = {row["identity_key"]: row for row in conn.execute("SELECT identity_key, aw_politician_id, profile_url FROM mps")}
        self.assertEqual(rows["dip:1809"]["aw_politician_id"], 135405)
        self.assertEqual((rows["xml:11003525"]["aw_politician_id"], rows["xml:11003525"]["profile_url"]), (None, None))
        self.assertFalse(registry.redner_id_profile_reaches(speaker("999990127", "Enak Ferlemann"), "p1", "ID1"))
        self.assertFalse(registry.redner_id_profile_reaches(speaker("10000", "Olaf in der Beek"), "p1", "ID1"))
        # The partition with a reviewed profile owner: the owner's occurrences only.
        self.assertTrue(registry.redner_id_profile_reaches(speaker("11005304", "Dr. Alexander Föhr"), "p1", "ID1"))
        self.assertFalse(registry.redner_id_profile_reaches(speaker("11005304", "Dirk-Ulrich Mende"), "p1", "ID1"))
        # A garbled printed name counts under its reviewed occurrence's name.
        garbled = speaker("11005304", "Dirk-UlrichAlexander Mende Föhr")
        self.assertTrue(registry.redner_id_profile_reaches(garbled, "5570", "ID2010305900"))
        self.assertFalse(registry.redner_id_profile_reaches(garbled, "5585", "ID2011606700"))
        self.assertFalse(registry.redner_id_profile_reaches(garbled, "p1", "ID1"))
        self.assertTrue(registry.redner_id_profile_reaches(speaker("11003525", "Enak Ferlemann"), "p1", "ID1"))

    # Value: protects=the garbled name of 20/82 becomes Dr. Lena Kreck on her DIP person; fails_when=the reviewed occurrence or the label is dropped; why_new=the store shows a person called "Dr. Dirk-UlrichLena Mende Kreck"; seam=none
    def test_the_garbled_kreck_record_is_lena_kreck(self):
        conn = self.open_store("kreck.sqlite")
        registry.begin_build(conn)
        store.resolve_speaker(conn, speaker("999990134", "Dr. Dirk-UlrichLena Mende Kreck", None, "Senatorin (Berlin)"), store.utc_now(), "5546", "ID208205200", "occ-kreck", PROTOCOL)
        registry.reconcile(conn)
        row = conn.execute("SELECT identity_key, display_name FROM mps").fetchone()
        self.assertEqual(tuple(row), ("dip:7642", "Dr. Lena Kreck"))

    # Value: protects=each of the 17 MdBs is one person, whose page gets the Mandat, and every record keeps its printed id; fails_when=a same_person entry is dropped, names a wrong id or, where no record holds the Stammdaten id itself, puts another id first (Träger's and Warken's hold it; test_each_shipped_same_person_entry_starts_with_the_stammdaten_id covers them); why_new=8 had a placeholder id only or beside their own and 9 no Redner-ID, so their pages said "Nicht zugeordnet" (docs/source-errors.md E15); seam=none
    def test_the_shipped_entries_give_each_split_mdb_one_person_with_their_mandat(self):
        roster = [(dip_id, f"{name}, MdB, {party}", party) for name, party, dip_id, *_ in SPLIT_MDBS if dip_id]
        speakers, expected = [], set()
        for name, party, dip_id, mdb_id, placeholder, prints_own in SPLIT_MDBS:
            printed = [placeholder] * bool(placeholder) + [mdb_id] * prints_own
            speakers += [(redner_id, name, party, None) for redner_id in printed]
            expected.add(frozenset({*([f"dip:{dip_id}"] if dip_id else []), *(f"xml:{redner_id}" for redner_id in printed)}))
        conn = self.build(speakers=speakers, roster=roster)
        self.assertEqual(self.grouping(conn), expected)
        self.assertEqual({row[0] for row in conn.execute("SELECT xml_redner_id FROM mps") if row[0]},
                         {speaker_[0] for speaker_ in speakers})
        owners = mandate_owners(conn, {mdb_id: [name] for name, _, _, mdb_id, *_ in SPLIT_MDBS})
        self.assertEqual(owners, {mdb_id: self.person_of_identity(conn, f"dip:{dip_id}" if dip_id else f"xml:{mdb_id}")
                                  for _, _, dip_id, mdb_id, *_ in SPLIT_MDBS})

    # Value: protects=each office holder is one person across the Redner-IDs of their offices and their DIP record, and every record keeps its printed id; fails_when=a same_person entry is dropped or misses an id; why_new=Scholz and Pistorius stood on three persons, Maas and 17 others on two, so every count per person was split; seam=none
    def test_the_shipped_entries_give_each_office_holder_one_person(self):
        roster = [(dip[0], f"{name}, {dip[1]}", None) for name, dip, _ in OFFICE_HOLDERS if dip]
        speakers = [(redner_id, name, fraktion, role) for name, _, printed in OFFICE_HOLDERS for redner_id, fraktion, role in printed]
        conn = self.build(speakers=speakers, roster=roster)
        self.assertEqual(self.grouping(conn), {
            frozenset({*([f"dip:{dip[0]}"] if dip else []), *(f"xml:{redner_id}" for redner_id, *_ in printed)})
            for _, dip, printed in OFFICE_HOLDERS})
        self.assertEqual({row[0] for row in conn.execute("SELECT xml_redner_id FROM mps") if row[0]}, {entry[0] for entry in speakers})

    # Value: protects=Lösekrug-Möller's units under the shared 999990109 join her own Redner-ID and DIP record, apart from Ostermann's; fails_when=the partition is dropped, or either name leads to the other's id; why_new=she stood on two persons, and a same_person entry may not name a shared id; seam=none
    def test_loesekrug_moellers_units_under_the_shared_id_are_on_her_own_person(self):
        role = "Parl. Staatssekretärin bei der Bundesministerin für Arbeit und Soziales"
        conn = self.build(
            speakers=[("11003482", "Gabriele Lösekrug-Möller", "SPD", None), ("999990109", "Gabriele Lösekrug-Möller", None, role),
                      ("999990109", "Tim Ostermann", "CDU/CSU", None)],
            roster=[("1733", "Gabriele Lösekrug-Möller, Parl. Staatssekr., Bundesministerium für Arbeit und Soziales", None)])
        self.assertEqual(self.grouping(conn), {frozenset({"xml:11003482", "dip:1733"}), frozenset({"xml:11004367"})})

    # Value: protects=Mende's Reden, printed under Föhr's 11005304, sit on the person who holds Mende's Mandat; fails_when=his own id leaves the partition, or Föhr loses his; why_new=his page said "Nicht zugeordnet", because no record of his held the number the MdB-Stammdaten give him; seam=none
    def test_mende_printed_under_foehrs_id_has_his_own_mandat(self):
        conn = self.build(speakers=[("11005304", "Alexander Föhr", "CDU/CSU", None), ("11005304", "Dirk-Ulrich Mende", "SPD", None)])
        foehr, mende = (self.person_of(conn, f"occ-{name}") for name in ("Alexander Föhr-0", "Dirk-Ulrich Mende-1"))
        self.assertNotEqual(foehr, mende)
        self.assertEqual(mandate_owners(conn, {"11005303": ["Dirk-Ulrich Mende"], "11005304": ["Alexander Föhr"]}),
                         {"11005303": mende, "11005304": foehr})

    # Value: protects=Friemann-Jennert's Rede under the shared 999990108 sits on the person that holds her Mandat, apart from Kramme; fails_when=her entry is dropped or joins the shared id's other speaker; why_new=her id partition names only her DIP id; seam=none
    def test_friemann_jennerts_rede_under_the_shared_id_is_on_the_person_with_her_mandat(self):
        conn = self.build(speakers=SPEAKERS[:2], roster=ROSTER[:1])
        kramme, jennert = (self.person_of(conn, f"occ-{entry[1]}-{index}") for index, entry in enumerate(SPEAKERS[:2]))
        self.assertNotEqual(kramme, jennert)
        self.assertEqual(mandate_owners(conn, {"11004967": ["Maika Friemann-Jennert"]}), {"11004967": jennert})

    # Value: protects=every shipped entry with a Redner-ID starts with an MdB-Stammdaten number, the only id mandate_owners reads, but for the six people who have none; fails_when=an entry lists a placeholder or a DIP id first; why_new=the wrong order gives no Mandat and raises nothing; seam=none
    def test_each_shipped_same_person_entry_starts_with_the_stammdaten_id(self):
        entries = json.loads(registry.CORRECTIONS_PATH.read_text(encoding="utf-8"))["same_person"]
        without_number = {entry["ids"][0] for entry in entries
                          if any(own_id.startswith("xml:") for own_id in entry["ids"])
                          and not re.fullmatch(r"xml:11\d{6}", entry["ids"][0])}
        # Schwesig, Wanka, Pegel, Backhaus, Dreyer and Fritsche: no MdB-Stammdaten entry, so no number.
        self.assertEqual(without_number, {"xml:999990099", "xml:999990030", "xml:999990145", "xml:999990060",
                                          "xml:999950000", "xml:999990013"})

    # Value: protects=the unit keeps the Fraktion and Sprechrolle the parser read from the source, which is why per-Fraktion counts hold, and 19/60's "Bremen" is no Fraktion; fails_when=the correction rewrites more than the id, or the parser passes the Land name on; why_new=Fraktion counts are claimed unchanged, and the store held "Bremen" as a Fraktion; seam=validate_dip_protocol.parse_redner
    def test_fraktion_and_sprechrolle_stay_as_printed(self):
        sieling = dip.parse_redner(ET.fromstring(
            '<p klasse="redner"><redner id="10000"><name><titel>Dr.</titel><vorname>Carsten Sieling,</vorname>'
            "<nachname>Bürgermeister</nachname><fraktion>Bremen</fraktion></name></redner>"
            "Dr. Carsten Sieling, Bürgermeister (Bremen):</p>").find("redner"))
        self.assertEqual((sieling["fraktion"], sieling["role"]), SPEAKERS[-1][2:])
        conn = self.build()
        fraktionen = {occurrence.split("-", 1)[1].rsplit("-", 1)[0]: result[1:] for occurrence, result in self.results.items()}
        self.assertEqual(fraktionen["Marja-Liisa Völlers"], ("SPD", None))
        self.assertEqual(fraktionen["Olaf in der Beek"], ("FDP", None))
        self.assertEqual(fraktionen["Maika Friemann-Jennert"], ("CDU/CSU", None))
        self.assertEqual(fraktionen["Anette Kramme"], (None, "bundesregierung"))
        self.assertEqual(fraktionen["Dr. Carsten Sieling, Bürgermeister"], (None, "bundesrat"))
        conn.close()

    # Value: protects=Völlers keeps her own units: those printed under 10000 land on the person of her own Redner-ID, away from in der Beek and Sieling, and her roster record joins; fails_when=own_ids is dropped so her 10000 units sit on a stub page and the third record in her name+party bucket keeps her roster apart; why_new=the wrong-person count alone does not show this; seam=none
    def test_voellers_keeps_her_own_units_on_her_own_person(self):
        speakers = [
            ("10000", "Marja-Liisa Völlers", "SPD", None),
            ("10000", "Marja-Liisa Völlers", "SPD", None),
            ("11004942", "Marja-Liisa Völlers", "SPD", None),
            ("10000", "Olaf in der Beek", "FDP", None),
            ("11004667", "Olaf in der Beek", "FDP", None),
            ("10000", "Dr. Carsten Sieling, Bürgermeister", None, "Bürgermeister (Bremen)"),
            ("11004157", "Dr. Carsten Sieling", "SPD", None),
        ]
        roster = [("6968", "Marja-Liisa Völlers, MdB, SPD", "SPD"), ("2064", "Olaf in der Beek, MdB, FDP", "FDP")]
        conn = self.build(speakers=speakers, roster=roster)
        voellers = {self.person_of(conn, f"occ-Marja-Liisa Völlers-{index}") for index in range(3)}
        self.assertEqual(voellers, {self.person_of_identity(conn, "dip:6968")})
        in_der_beek = {self.person_of(conn, "occ-Olaf in der Beek-3"), self.person_of(conn, "occ-Olaf in der Beek-4")}
        self.assertEqual(in_der_beek, {self.person_of_identity(conn, "dip:2064")})
        sieling = {self.person_of(conn, "occ-Dr. Carsten Sieling, Bürgermeister-5"), self.person_of(conn, "occ-Dr. Carsten Sieling-6")}
        self.assertEqual(len(sieling), 1)
        self.assertEqual(len(voellers | in_der_beek | sieling), 3)
        # The page shows the plain name and the party, not the printed role and "Bremen".
        row = conn.execute("SELECT m.display_name, p.name FROM mps m JOIN parties p ON p.id=m.party_id WHERE m.identity_key='xml:11004157'").fetchone()
        self.assertEqual(tuple(row), ("Dr. Carsten Sieling", "SPD"))

    def build_t4(self, conn=None, units=None, profile=None):
        conn = conn or self.open_store(f"t4-{getattr(self, 'stores', 0)}.sqlite")
        self.stores = getattr(self, "stores", 0) + 1
        registry.begin_build(conn)
        self.up(conn, "roster:6983", "dip:6983", "Monika Heinold, MdBR (Finanzministerin), Schleswig-Holstein", dip="6983", mdb=True)
        for sitting, rede_id, printed, sideless in units or t4_units():
            printed = {**printed, "abgeordnetenwatch": profile} if profile else printed
            store.resolve_speaker(conn, printed, store.utc_now(), sitting, rede_id, f"{sitting}/{rede_id}", PROTOCOL, sideless=sideless)
        registry.reconcile(conn)
        return conn

    def home_of(self, conn, occurrence):
        return conn.execute("SELECT r.identity_key FROM person_bindings b JOIN person_records r ON r.id=b.record_id WHERE b.id=?",
                            (occurrence,)).fetchone()[0]

    # Value: protects=the T4 run's name check meets the three ids the Bundestag printed for two people in the 83 sittings, read from the real XML; fails_when=the parser stops reading the printed Redner-ID or name, so the refusal the WP 18 run hit is no longer reproduced; why_new=the WP 18 run refused on 11004105 and 999990055, and 19/1 would refuse the WP 19 run on 11002190; seam=validate_dip_protocol.parse_protocol_xml
    def test_the_t4_sittings_refuse_without_their_entries(self):
        self.assertEqual({(sitting, rede_id) for sitting, rede_id, *_ in t4_units()}, set(T4_HOMES))
        with self.correction_file({}):
            with self.assertRaisesRegex(registry.RegistryError, "Redner-IDs printed for more than one person: "
                                        r"11002190 \(Dr. Hermann Otto Solms, Dr. Wolfgang Schäuble\); "
                                        r"11004105 \(Dr. Frank-Walter Steinmeier, Dr. Thomas Maizière, Dr. Thomas de Maizière\); "
                                        r"999990055 \(Monika Heinold, Thomas Heilmann\)\."):
                self.build_t4()

    # Value: protects=each speaker of the three ids lands under their own id: Steinmeier and Schäuble on their MdB ids, Heilmann on his WP 19 id, Heinold on her DIP person, while de Maizière and Solms keep the id that is theirs; fails_when=an entry is dropped, a label misses a printed spelling ("Maizière"), or the holder's occurrences are partitioned off their own record; why_new=the three entries and the holder are new; seam=none
    def test_the_t4_shared_ids_file_each_speaker_under_their_own_id(self):
        conn = self.build_t4()
        self.assertEqual({key: self.home_of(conn, "/".join(key)) for key in T4_HOMES}, T4_HOMES)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM person_records WHERE partition IS NOT NULL").fetchone()[0], 0)
        self.assertEqual(self.person_of(conn, "18/119/ID1811903700"), self.person_of(conn, "18/100/ID1810007200"))
        self.assertEqual(self.person_of(conn, "18/180/ID1818001000"), self.person_of_identity(conn, "dip:6983"))

    # Value: protects=the holder keeps the abgeordnetenwatch profile its Redner-ID found and stays a join key, and the speaker printed under it does not get it; fails_when=the holder's record is marked partitioned or loses its ext_id profile, or Steinmeier's occurrence keeps de Maizière's profile; why_new=a holder is new; seam=build_site.py reparse_cached_xml (redner_id_profile_reaches)
    def test_a_holder_keeps_the_profile_of_its_id(self):
        profile = {"id": 79042, "match": "ext_id", "url": "https://www.abgeordnetenwatch.de/profile/thomas-de-maiziere"}
        units = [unit for unit in t4_units() if unit[2]["xml_redner_id"] == "11004105"]
        conn = self.build_t4(units=units, profile=profile)
        # A trusted profile keys the record by its abgeordnetenwatch id, as for any MdB.
        self.assertEqual({self.home_of(conn, occurrence) for occurrence in ("18/119/ID1811903700", "18/100/ID1810007200")}, {"aw:79042"})
        rows = {row["identity_key"]: row for row in conn.execute("SELECT identity_key, aw_politician_id, aw_match FROM mps")}
        self.assertEqual((rows["aw:79042"]["aw_politician_id"], rows["aw:79042"]["aw_match"]), (79042, "ext_id"))
        self.assertIsNone(rows["xml:11004167"]["aw_politician_id"])
        self.assertTrue(registry.redner_id_profile_reaches(speaker("11004105", "Dr. Thomas de Maizière"), "p1", "ID1"))
        steinmeier = registry.corrected_speaker(speaker("11004105", "Dr. Frank-Walter Steinmeier", abgeordnetenwatch=profile), "p1", "ID1")
        self.assertEqual((steinmeier["xml_redner_id"], steinmeier["abgeordnetenwatch"]), ("11004167", {}))
        holder = registry.corrected_speaker(speaker("11004105 999990001", "Dr. Thomas de Maizière", abgeordnetenwatch=profile), "p1", "ID1")
        self.assertEqual((holder["xml_redner_id"], holder["abgeordnetenwatch"]), ("11004105 999990001", profile))

    # Value: protects=a store that bound Steinmeier's address to de Maizière's record replays with it moved off and with de Maizière's record, occurrences and person unchanged; fails_when=the holder's record counts as a shared record, so all of his occurrences move to a new record (the 719 replay would move his page), or Steinmeier's binding stays; why_new=the stored 719 hold de Maizière's and Solms's Reden under the ids now listed; seam=none
    def test_a_holder_record_survives_a_replay(self):
        with self.correction_file({}):
            old = self.open_store("t4-old.sqlite")
            registry.begin_build(old)
            for sitting, rede_id, printed, sideless in t4_units():
                store.resolve_speaker(old, printed, store.utc_now(), sitting, rede_id, f"{sitting}/{rede_id}", PROTOCOL, sideless=sideless)
        before = {row["identity_key"]: (row["id"], row["home_person_id"]) for row in old.execute("SELECT id, identity_key, home_person_id FROM person_records")}
        replayed = self.build_t4(self.next_build(old))
        self.assertEqual({key: self.home_of(replayed, "/".join(key)) for key in T4_HOMES}, T4_HOMES)
        for identity in ("xml:11004105", "xml:11002190"):
            row = replayed.execute("SELECT id, home_person_id FROM person_records WHERE identity_key=?", (identity,)).fetchone()
            self.assertEqual(tuple(row), before[identity], identity)
        self.assertEqual(self.occurrence_groups(replayed), self.occurrence_groups(self.build_t4()))

    # Value: protects=Friemann-Jennert keeps her Rede on the page of her roster record while Kramme's answers leave it; fails_when=her own id stops resolving to dip:7189; why_new=she holds no Redner-ID of her own and the shared one held 14 answers that are not hers; seam=none
    def test_friemann_jennert_keeps_her_rede_and_loses_the_answers(self):
        speakers = [("999990108", "Maika Friemann-Jennert", "CDU/CSU", None), ("999990108", "Anette Kramme", None, STAATSSEKRETAERIN)]
        conn = self.build(speakers=speakers, roster=[("7189", "Maika Friemann-Jennert, MdB, CDU/CSU", "CDU/CSU")])
        roster_person = self.person_of_identity(conn, "dip:7189")
        self.assertEqual(self.person_of(conn, "occ-Maika Friemann-Jennert-0"), roster_person)
        self.assertNotEqual(self.person_of(conn, "occ-Anette Kramme-1"), roster_person)

    # Value: protects=a name nobody reviewed under a listed id stops the build; fails_when=an unlabelled name joins one of the listed people; why_new=the five entries are new; seam=none
    def test_an_unreviewed_name_under_a_listed_id_is_refused(self):
        for xml_id in ("999990108", "999990124", "999990127", "999990141", "10000", "11004105", "11002190", "999990055"):
            with self.subTest(xml_id):
                with self.assertRaisesRegex(registry.RegistryError, f"Shared Redner-ID {xml_id}"):
                    self.build(speakers=[(xml_id, "Erika Mustermann", "SPD", None)])

    # Value: protects=a Redner-ID found on a new person stops the build and names both; fails_when=the guard is dropped or reads only one name, and a later sitting (the 85 excluded ones were never scanned) files two people as one again; why_new=the list of shared ids was only found by a one-off scan; seam=none
    def test_an_unlisted_id_printed_for_two_people_is_refused(self):
        speakers = [("11009999", "Erika Mustermann", "SPD", None), ("11009999", "Max Beispiel", "FDP", None)]
        for order in itertools.permutations(speakers):
            with self.assertRaisesRegex(registry.RegistryError, r"11009999 \(Erika Mustermann, Max Beispiel\)"):
                self.build(speakers=list(order))

    # Value: protects=the guard stays quiet for people the Bundestag prints under two names: surname changes, a dropped given name, a particle; fails_when=the name comparison requires equal surnames, so a routine update refuses over a marriage; why_new=these are the name changes the scan of the 716 files showed; seam=none
    def test_a_name_change_is_not_a_shared_id(self):
        for left, right in (("Julia Obermeier", "Julia Bartz"), ("Ronja Schmitt", "Ronja Kemmer"), ("Katharina Willkomm", "Katharina Kloke"),
                            ("Barbara Lenk", "Barbara Benkstein"), ("Jan Köstering", "Jan Krampe"), ("Marina Kermer", "Angela Kermer"),
                            ("Ursula Leyen", "Ursula von der Leyen"), ("Uli Grötsch", "Ulrich Grötsch"), ("Heidrun Bluhm", "Heidrun Bluhm-Förster"),
                            ("Unbekannt", "Albert Weiler")):
            with self.subTest(left):
                self.build(speakers=[("11009999", left, "SPD", None), ("11009999", right, "SPD", None)])

    # Value: protects=the particle rule: "von" alone does not make two people one, and neither does a title; fails_when=particles or titles count as shared words, so two people slip past the guard; why_new=the guard's word sets; seam=none
    def test_a_particle_or_title_does_not_make_two_people_one(self):
        with self.assertRaisesRegex(registry.RegistryError, "11009999"):
            self.build(speakers=[("11009999", "Dr. Anna von Berg", "SPD", None), ("11009999", "Dr. Max von Tal", "SPD", None)])

    # Value: protects=a role word the XML puts into the name fields ("Dr. Carsten Sieling, Bürgermeister") makes no two people one; fails_when=role words count as shared words, so two Bürgermeister or two Senatorinnen under one id pass the guard, or a feminine ending ("ministerin", "präsidentin") or the strip of brackets and commas around an office is dropped; why_new=TODOS "Shared Redner-IDs" item 12; seam=none
    def test_a_role_word_does_not_make_two_people_one(self):
        for left, right in (("Dr. Carsten Sieling, Bürgermeister", "Dr. Andreas Bovenschulte, Bürgermeister"),
                            ("Elke Breitenbach, Senatorin", "Dr. Lena Kreck, Senatorin"),
                            ("Peter Beuth, Staatsminister", "Thomas Schmidt, Staatsminister"),
                            ("Anette Kramme, Parl. Staatssekretärin", "Rita Schwarzelühr-Sutter, Parl. Staatssekretärin"),
                            ("Winfried Kretschmann, Ministerpräsident", "Bodo Ramelow, Ministerpräsident"),
                            ("Reinhold Gall, Innenminister", "Thomas Strobl, Innenminister"),
                            ("Michael Müller, Regierender Bürgermeister", "Klaus Wowereit, Regierender Bürgermeister"),
                            # A feminine office is its own ending: "ministerin" does not end in "minister".
                            ("Dr. Barbara Hendricks, Bundesministerin", "Svenja Schulze, Bundesministerin"),
                            ("Malu Dreyer, Ministerpräsidentin", "Manuela Schwesig, Ministerpräsidentin"),
                            # An office in brackets or before a further comma is still an office.
                            ("Dr. Carsten Sieling (Bürgermeister)", "Dr. Andreas Bovenschulte (Bürgermeister)"),
                            ("Dr. Carsten Sieling, Bürgermeister,", "Dr. Andreas Bovenschulte, Bürgermeister,")):
            with self.subTest(left), self.assertRaisesRegex(registry.RegistryError, "11009999"):
                self.build(speakers=[("11009999", left, None, None), ("11009999", right, None, None)])
        # One person printed with and without the role, or with a surname that is no role ("Meister"), passes.
        for left, right in (("Dr. Carsten Sieling, Bürgermeister", "Dr. Carsten Sieling"), ("Dr. Michael Meister", "Michael Meister, Staatsminister")):
            with self.subTest(left):
                self.build(speakers=[("11009999", left, None, None), ("11009999", right, None, None)])

    # Value: protects=a name that is only an office is still compared, the compound offices
    #   Wehrbeauftragte, Vizekanzler, Staatsrätin and Bevollmächtigte prove nothing, and a surname
    #   that ends like an office ("Karl Bürgermeister") still joins its own initial; fails_when=an
    #   office-only name empties and is skipped (fail-open), a compound office counts as a shared
    #   word, a shared office-like word links two different surnames (fail-open, Codex
    #   2026-11-20), or a given name plus an office-like surname loses the surname (fail-closed);
    #   why_new=TODOS "Redner-ID name check" items 2, 3 and 4; seam=none
    def test_an_office_only_name_and_compound_offices_are_compared(self):
        for left, right in (("Bürgermeister", "Anna Beispiel"), ("Senatorin", "Dr. Lena Kreck"),
                            ("Dr. Hans-Peter Bartels, Wehrbeauftragter", "Reinhold Robbe, Wehrbeauftragter"),
                            ("Olaf Scholz, Vizekanzler", "Robert Habeck, Vizekanzler"),
                            ("Anna Muster, Staatsrätin", "Bea Probe, Staatsrätin"), ("Max Muster, Staatsrat", "Erik Probe, Staatsrat"),
                            ("Max Muster, Landesbevollmächtigter", "Erik Probe, Landesbevollmächtigter"),
                            ("Anna Muster, Bevollmächtigte", "Bea Probe, Bevollmächtigte"),
                            # An office in brackets after a lone surname is still an office.
                            ("Sieling (Bürgermeister)", "Bovenschulte (Bürgermeister)"),
                            ("Karl (Bürgermeister)", "Anna (Bürgermeister)"),
                            # An office printed before the surname is dropped; it is not that surname.
                            ("Bürgermeister Sieling", "Bürgermeister Bovenschulte"),
                            # Two surnames sharing an office-like word, or two given names with
                            # one, are two people; only a given name and its initial agree.
                            ("Sieling Bürgermeister", "Bovenschulte Bürgermeister"),
                            ("Karl Bürgermeister", "Anna Bürgermeister"), ("Karl Bürgermeister", "B. Bürgermeister")):
            with self.subTest(left), self.assertRaisesRegex(registry.RegistryError, "11009999"):
                self.build(speakers=[("11009999", left, None, None), ("11009999", right, None, None)])
        for left, right in (("Karl Bürgermeister", "K. Bürgermeister"), ("Dr. Karl Bürgermeister", "Bürgermeister, Karl"),
                            ("Bürgermeister", "Bürgermeister")):
            with self.subTest(left):
                self.build(speakers=[("11009999", left, None, None), ("11009999", right, None, None)])

    # Value: protects=the name check reads only records that hold a Redner-ID: a record keyed by a DIP id that two printed names reach is not refused; fails_when=the guard compares names on every record, so a reviewed own dip: id or a DIP-only speaker printed under two names stops the build; why_new=TODOS "Shared Redner-IDs" item 14; seam=none
    def test_a_record_with_no_redner_id_and_two_unrelated_names_is_not_refused(self):
        conn = self.build(speakers=[(None, "Erika Mustermann", None, None), (None, "Max Beispiel", None, None)],
                          extra={"dip_person_id": "4242"})
        pairs = json.loads(conn.execute("SELECT evidence_json FROM person_records WHERE identity_key='dip:4242'").fetchone()[0])["pairs"]
        self.assertEqual(sorted(pair[0] for pair in pairs), ["Erika Mustermann", "Max Beispiel"])

    # Value: protects=reconcile reads the records' evidence twice before the guesses, not three times, each read with the full vote_members join; fails_when=the name check loads its own copy again; why_new=TODOS "Shared Redner-IDs" item 7; seam=none
    def test_reconcile_loads_the_records_once_before_the_guesses(self):
        conn = self.open_store("loads.sqlite")
        registry.begin_build(conn)
        for index, entry in enumerate(SPEAKERS):
            store.resolve_speaker(conn, speaker(*entry), store.utc_now(), "p1", f"ID{index}", f"occ-{index}", PROTOCOL)
        with mock.patch.object(registry, "_load_rows", wraps=registry._load_rows) as loads:
            registry.reconcile(conn)
        self.assertEqual(loads.call_count, 2)

    # Value: protects=a re-parse gives no speaker of a shared id with no reviewed profile owner the profile another speaker of that id carried, while the profile owner of 11005304 still gets the profile found for its id in another sitting; fails_when=the redner_id_profile_reaches check in reparse_cached_xml is dropped (Ferlemann shows Beuth's profile) or blocks every partitioned id (Föhr loses his); why_new=TODOS "Shared Redner-IDs" item 6: the clause was tested only through a direct call; seam=build_site.reparse_cached_xml
    def test_a_reparse_copies_no_profile_across_a_shared_id(self):
        beuth = {"id": 135405, "match": "name", "url": "https://www.abgeordnetenwatch.de/profile/peter-beuth"}
        foehr = {"id": 177000, "match": "ext_id", "url": "https://www.abgeordnetenwatch.de/profile/alexander-foehr"}
        protocol = {"id": "fixture-20-998", "dokumentnummer": "20/998", "datum": "2023-01-01"}
        raw_xml = REPARSE_XML
        parsed = dip.parse_protocol_xml(raw_xml)

        class NoApi:
            def list_all(self, path, params):
                return []

        with contextlib.redirect_stderr(io.StringIO()):
            enrichment = dip.enrich_with_api(NoApi(), protocol, parsed, person_limit=0, vote_scan_pages=0)
        cached = {"protocol": protocol, "agenda_items": enrichment["agenda_items"], "api_records": enrichment["api_records"],
                  "warnings": enrichment["warnings"], "validation_summary": {}, "xml_contributions": parsed.get("sitting_contributions", [])}
        for item in cached["agenda_items"]:
            for key in build.SPEAKER_LISTS:
                for unit in item.get(key) or []:
                    unit["speaker"].pop("abgeordnetenwatch", None)
                    if unit["speaker"].get("last_name") == "Beuth":
                        unit["speaker"]["abgeordnetenwatch"] = beuth
        # Föhr's profile was resolved in another sitting, under the same Redner-ID.
        elsewhere = {"report": {"agenda_items": [{"xml_speakers": [{"speaker": {
            "xml_redner_id": "11005304", "first_name": "Alexander", "last_name": "Föhr", "display_name": "Alexander Föhr",
            "abgeordnetenwatch": foehr}}]}]}}
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "site"
            cache_path = build.xml_cache_path(output_dir, "20/998")
            cache_path.parent.mkdir(parents=True)
            cache_path.write_text(raw_xml, encoding="utf-8")
            report_path, _, _ = build.report_paths(output_dir, "20/998")
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(cached), encoding="utf-8")
            entries = build.load_existing_detail_entries(output_dir, [protocol])
            self.assertEqual(build.reparse_cached_xml(output_dir, entries, [*entries, elsewhere]), 1)
        profiles = {}
        for item in entries[0]["report"]["agenda_items"]:
            for unit in item.get("xml_speakers") or []:
                profiles[unit["speaker"]["last_name"]] = unit["speaker"].get("abgeordnetenwatch")
        self.assertEqual(profiles, {"Beuth": beuth, "Ferlemann": None, "Föhr": foehr})

    # Value: protects=a store built before the fix replays like a fresh build: every occurrence leaves the contaminated record, also where the new key is a dip: one that names no conflicting Redner-ID; fails_when=bind keeps a bound occurrence on xml:<shared id> because no hard id contradicts, so Beuth's Reden stay on Ferlemann's record; why_new=the replay's old bindings differ from a fresh build's; seam=none
    def test_an_old_contaminated_store_replays_like_a_fresh_build(self):
        with self.correction_file({}):
            old = self.open_store("old.sqlite")
            registry.begin_build(old)
            for index, entry in enumerate(SPEAKERS):
                occurrence = f"occ-{entry[1]}-{index}"
                store.resolve_speaker(old, speaker(*entry), store.utc_now(), "p1", f"ID{index}", occurrence, PROTOCOL)
            self.assertEqual(old.execute("SELECT COUNT(*) FROM person_records WHERE identity_key LIKE 'xml:%'").fetchone()[0], 5)
        replayed = self.build(self.next_build(old), roster=ROSTER)
        fresh = self.build(self.open_store("fresh.sqlite"), roster=ROSTER)
        self.assertEqual(self.occurrence_groups(replayed), self.occurrence_groups(fresh))
        self.assertEqual(replayed.execute("SELECT COUNT(*) FROM person_bindings b JOIN person_records r ON r.id=b.record_id WHERE r.identity_key LIKE 'xml:9999%' OR r.identity_key='xml:10000'").fetchone()[0], 0)
        self.assertEqual(replayed.execute("SELECT COUNT(*) FROM mps WHERE identity_key LIKE 'xml:9999%' OR identity_key='xml:10000'").fetchone()[0], 0)

    # Value: protects=the emptied record of a shared Redner-ID gets no Personenseite: it was several people, never one; fails_when=a replay keeps a page headed Gabriele Lösekrug-Möller that says no Rede was recognised, beside her own; why_new=an occurrence id no build issues any more stayed bound to the record of 999990109 and kept its page; seam=none
    def test_the_emptied_record_of_a_shared_id_gets_no_page(self):
        def persist(conn, *keys):
            for key in keys:
                store.resolve_speaker(conn, speaker("999990109", "Gabriele Lösekrug-Möller", None, STAATSSEKRETAERIN), store.utc_now(),
                                      "p1", "ID1", stable_ids.stable_key("contribution", "p1", key), PROTOCOL)

        with self.correction_file({}):
            old = self.open_store("old-pages.sqlite")
            registry.begin_build(old)
            persist(old, "still-issued", "retired")
        replayed = self.next_build(old)
        persist(replayed, "still-issued")
        registry.reconcile(replayed)
        pages = [mp["name"] for mp in member_rows.collect_abgeordnete(replayed)[0] if mp["has_page"]]
        self.assertEqual(pages, ["Gabriele Lösekrug-Möller"])

    # Value: protects=a Personenseite lists DIP's Wahlperioden only for an MdB, one DIP no longer lists included; fails_when=the list of an office record, which counts offices, reads as Christian Pegel's Mandate, or a former MdB's page loses theirs because their record is stale; why_new=joining the office records brought the field to 13 more pages; seam=none
    def test_the_wahlperioden_of_an_office_record_are_not_a_persons(self):
        conn = self.open_store("offices.sqlite")
        registry.begin_build(conn)
        store.resolve_speaker(conn, speaker("999990145", "Christian Pegel", None, "Minister (Mecklenburg-Vorpommern)"), store.utc_now(),
                              "p1", "ID1", stable_ids.stable_key("contribution", "p1", "1"), PROTOCOL)
        self.up(conn, "roster:7788", "dip:7788", "Christian Pegel, Stellv. MdBR", dip="7788", wahlperiode="[18, 19, 20, 21]")
        self.up(conn, "roster:1", "dip:1", "Erika Beispiel, MdB, SPD", dip="1", mdb=True, party="SPD", wahlperiode="[19, 20]")
        registry.reconcile(conn)
        self.assertEqual({mp["name"]: mp["wahlperioden"] for mp in member_rows.collect_abgeordnete(conn)[0]},
                         {"Christian Pegel": [], "Erika Beispiel": [19, 20]})
        replayed = self.next_build(conn)  # DIP lists neither any more
        registry.reconcile(replayed)
        self.assertEqual({mp["name"]: mp["wahlperioden"] for mp in member_rows.collect_abgeordnete(replayed)[0]},
                         {"Christian Pegel": [], "Erika Beispiel": [19, 20]})

    # Value: protects=grouping does not depend on which occurrence is persisted first; fails_when=the result reads "the name already bound to an id" as the first one seen; why_new=the guard and the partitions are new order-sensitive surfaces; seam=none
    def test_grouping_does_not_depend_on_persist_order(self):
        groups = set()
        for order in (SPEAKERS, list(reversed(SPEAKERS)), SPEAKERS[5:] + SPEAKERS[:5]):
            conn = self.build(self.open_store(f"order-{len(groups)}-{order[0][1]}.sqlite"), speakers=order)
            names = {}
            for row in conn.execute("SELECT id, person_id FROM person_bindings"):
                names.setdefault(row[1], set()).add(row[0].split("-", 1)[1].rsplit("-", 1)[0])
            groups.add(frozenset(frozenset(members) for members in names.values()))
        self.assertEqual(len(groups), 1)

    # Value: protects=a page and a store read the same corrected speaker, and the cached report is not rewritten; fails_when=corrected_speaker mutates its input or leaves the shared id; why_new=own_ids is new; seam=none
    def test_corrected_speaker_gives_the_own_id_on_a_copy(self):
        printed = speaker("10000", "Olaf in der Beek", "FDP", abgeordnetenwatch={"id": 5, "match": "ext_id"})
        corrected = registry.corrected_speaker(printed, "p1", "ID1")
        self.assertEqual((corrected["xml_redner_id"], corrected["dip_person_id"]), ("11004667", None))
        self.assertEqual(corrected["abgeordnetenwatch"], {})
        self.assertEqual(printed["xml_redner_id"], "10000")
        beuth = registry.corrected_speaker(speaker("999990127", "Peter Beuth"), "p1", "ID1")
        self.assertEqual((beuth["xml_redner_id"], beuth["dip_person_id"]), (None, "1809"))
        self.assertEqual(registry.corrected_speaker(speaker("10000", "Erika Mustermann"), "p1", "ID1")["xml_redner_id"], "10000")

    # Value: protects=these tests read the shipped corrections file, not a fixture of it; fails_when=CORRECTIONS_PATH points elsewhere, so the five entries go untested; why_new=the module docstring claims it; seam=none
    def test_reads_the_shipped_corrections_file(self):
        shipped = Path(__file__).resolve().parents[1] / "scripts/person_corrections.json"
        self.assertEqual(registry.CORRECTIONS_PATH.resolve(), shipped)

    # Value: protects=a malformed own_ids stops the build with a diagnostic; fails_when=the loader accepts a shape corrected_speaker misreads; why_new=own_ids is new; seam=none
    def test_malformed_own_ids_are_refused(self):
        base = {"xml_redner_id": "9", "labels": {"Ada Example": "ada"}}
        for own_ids, message in (
            ([], "own_ids must be an object"),
            ({"bea": "xml:1"}, "own_ids owner 'bea' is not one of its label owners"),
            ({"ada": 1}, "own id of partition owner 'ada' must be a nonempty string"),
            ({"ada": "1"}, "must read xml:<Redner-ID> or dip:<DIP id>"),
            ({"ada": "aw:1"}, "must read xml:<Redner-ID> or dip:<DIP id>"),
        ):
            with self.subTest(message), self.correction_file({"partitions": [{**base, "own_ids": own_ids}]}):
                with self.assertRaisesRegex(registry.RegistryError, message):
                    registry.corrections()
        # A repeated own id files two reviewed people under one record; a dip: own id for
        # the profile owner keys its record aw:N while it holds the roster's dip:N; a dip:
        # own id the roster reads differently ("0" as none, "007" as "7") misses its row.
        two = {"Ada Example": "ada", "Bea Example": "bea"}
        for partitions, message in (
            ([{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "dip:5", "bea": "dip:5"}}], "own id dip:5 is named twice"),
            ([{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "xml:5", "bea": "xml:5"}}], "own id xml:5 is named twice"),
            ([{**base, "own_ids": {"ada": "xml:5"}}, {"xml_redner_id": "8", "labels": {"Cid Example": "cid"}, "own_ids": {"cid": "xml:5"}}],
             "own id xml:5 is named twice"),
            ([{"xml_redner_id": "9", "labels": two, "profile_owner": "ada", "own_ids": {"ada": "dip:5"}}],
             "own id dip:5 of partition owner 'ada' is a DIP id, but 'ada' is the profile owner"),
            ([{**base, "own_ids": {"ada": "dip:0"}}], "own id 'dip:0' of partition owner 'ada' is not a canonical DIP id"),
            ([{**base, "own_ids": {"ada": "dip:007"}}], "own id 'dip:007' of partition owner 'ada' is not a canonical DIP id"),
        ):
            with self.subTest(message), self.correction_file({"partitions": partitions}):
                with self.assertRaisesRegex(registry.RegistryError, message):
                    registry.corrections()
        # The profile owner may leave under an xml: own id, and another owner under a dip: one.
        with self.correction_file({"partitions": [{"xml_redner_id": "9", "labels": two, "profile_owner": "ada",
                                                   "own_ids": {"ada": "xml:5", "bea": "dip:7"}}]}):
            self.assertEqual(registry.corrections()["partitions"][0]["own_ids"], {"ada": "xml:5", "bea": "dip:7"})

    # Value: protects=a holder is unambiguous: one per id, every other owner leaves under an own id, the holder owns the profile, and an own id never lands on another listed id; fails_when=the loader accepts a shape that leaves a partition record beside the holder's live record, or two owners for one record; why_new=holders are new; seam=none
    def test_malformed_holders_are_refused(self):
        two = {"Ada Example": "ada", "Bea Example": "bea"}
        for partitions, message in (
            ([{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "xml:9", "bea": "xml:9"}}], "Redner-ID 9 names two holders"),
            ([{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "xml:9"}}], "owner 'bea' of Redner-ID 9 needs an own id beside its holder 'ada'"),
            ([{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "xml:9", "bea": "xml:1"}, "profile_owner": "bea"}],
             "Redner-ID 9: the profile owner 'bea' is not its holder 'ada'"),
            ([{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "xml:8"}}, {"xml_redner_id": "8", "labels": {"Cid Example": "cid"}}],
             "own id xml:8 of partition owner 'ada' is itself partitioned"),
        ):
            with self.subTest(message), self.correction_file({"partitions": partitions}):
                with self.assertRaisesRegex(registry.RegistryError, message):
                    registry.corrections()
        for extra in ({}, {"profile_owner": None}):  # left out or null: the holder owns the profile
            with self.subTest(extra), self.correction_file({"partitions": [{"xml_redner_id": "9", "labels": two, "own_ids": {"ada": "xml:9", "bea": "dip:1"}, **extra}]}):
                self.assertEqual(registry.corrections()["partitions"][0]["profile_owner"], "ada")


def sitting_xml(rede_id, xml_id, first, last, title=""):
    """The 18/223 fixture with its one <rede> given to another printed speaker."""
    xml = (T4_FIXTURES / "18-223-steinmeier.xml").read_text(encoding="utf-8")
    name = f"<name>{f'<titel>{title}</titel>' if title else ''}<vorname>{first}</vorname><nachname>{last}</nachname></name>"
    xml = re.sub(r'<redner id="11004105">.*?</redner>[^<]*', f'<redner id="{xml_id}">{name}</redner>{first} {last}:', xml, count=1)
    return xml.replace("ID1822300400", rede_id)


class ReparseProfileTests(unittest.TestCase):
    """reparse_cached_xml gives a re-parsed speaker the profile a cached report holds
    for its Redner-ID only where that profile is the speaker's own (item 17 of
    TODOS.md "Shared Redner-IDs: what the fix leaves open")."""

    def reparsed_profile(self, xml_id, source_name, target_name, profile,
                         source_at=("src", "ID180100100"), target_at=("5099", "ID1822300400")):
        source = {"protocol": {"id": source_at[0], "dokumentnummer": "18/1"}, "agenda_items": [{"index": 1, "xml_speakers": [
            {"rede_id": source_at[1], "speaker": {"xml_redner_id": xml_id, "display_name": source_name,
                                                    "first_name": source_name.split()[-2], "last_name": source_name.split()[-1],
                                                    "abgeordnetenwatch": profile}}]}]}
        *given, last = target_name.split()
        title = "Dr." if given[0] == "Dr." else ""
        xml = sitting_xml(target_at[1], xml_id, " ".join(given[1:] if title else given), last, title)
        parsed = dip.parse_protocol_xml(xml)
        items = [{"index": i + 1, **dip.xml_top_fields(top), "api": {"positions": [{"id": top["top_id"]}]}}
                 for i, top in enumerate(parsed["agenda_items"])]
        target = {"protocol": {"id": target_at[0], "dokumentnummer": "18/223"}, "agenda_items": items,
                  "validation_summary": {"xml_top_count": len(items)}}
        with tempfile.TemporaryDirectory() as tmp:
            path = build.xml_cache_path(Path(tmp), "18/223")
            path.parent.mkdir(parents=True)
            path.write_text(xml, encoding="utf-8")
            self.assertEqual(build.reparse_cached_xml(Path(tmp), [{"report": target}], profiles_from=[{"report": source}]), 1)
        [speech] = target["agenda_items"][0]["xml_speakers"]
        self.assertEqual(derive.first_redner_id(speech["speaker"]["xml_redner_id"]), xml_id)
        return speech["speaker"].get("abgeordnetenwatch")

    # Value: protects=a name-found profile of a partition's profile owner stays off the other owners' occurrences, and theirs off the owner's, while the owner's other occurrences and an unpartitioned id still get it; fails_when=reparse_cached_xml copies a profile found under a Redner-ID with a profile_owner to every speaker printed under it (de Maizière's name-found profile on Steinmeier's Rede), or the shared-id check is dropped (Beuth's on Ferlemann's); why_new=corrected_speaker drops only an ext_id profile for a non-owner, and the clause was only tested through a direct call; seam=build_site.py reparse_cached_xml
    def test_a_profile_found_under_a_redner_id_reaches_only_its_own_person(self):
        maiziere = {"id": 79042, "match": "name", "url": "https://www.abgeordnetenwatch.de/profile/thomas-de-maiziere"}
        steinmeier = {"id": 13001, "match": "name", "url": "https://www.abgeordnetenwatch.de/profile/frank-walter-steinmeier"}
        foehr = {"id": 123, "match": "ext_id", "url": "https://www.abgeordnetenwatch.de/profile/alexander-foehr"}
        beuth = {"id": 135405, "match": "name", "url": "https://www.abgeordnetenwatch.de/profile/peter-beuth"}
        for xml_id, source, target, profile, expected in (
            ("11004105", "Dr. Thomas de Maizière", "Dr. Frank-Walter Steinmeier", maiziere, None),
            ("11004105", "Dr. Frank-Walter Steinmeier", "Dr. Thomas de Maizière", steinmeier, None),
            ("11004105", "Dr. Thomas de Maizière", "Dr. Thomas de Maizière", maiziere, maiziere),
            ("11002190", "Dr. Hermann Otto Solms", "Dr. Wolfgang Schäuble", {**maiziere, "id": 1}, None),
            ("11005304", "Alexander Föhr", "Alexander Föhr", foehr, foehr),
            ("11005304", "Alexander Föhr", "Dirk-Ulrich Mende", foehr, None),
            ("999990127", "Peter Beuth", "Enak Ferlemann", beuth, None),
            ("11003516", "Alexander Dobrindt", "Alexander Dobrindt", foehr, foehr),
        ):
            with self.subTest(xml_id=xml_id, source=source, target=target):
                self.assertEqual(self.reparsed_profile(xml_id, source, target, profile), expected)

    # Value: protects=a garbled printed name under 11005304 ("Dirk-UlrichAlexander Mende Föhr") counts as
    #   its reviewed occurrence's name on both sides of a re-parse: the profile is taken from, and copied
    #   to, an occurrence reviewed as Alexander Föhr, the profile owner; fails_when=reparse_cached_xml or
    #   redner_id_profiles stops passing the report's protocol id or the speech's rede_id to
    #   redner_id_profile_reaches (attach_speaker_profiles defaults protocol_id to None), so only the
    #   printed name is read; why_new=every other re-parse row reads a printed name, and the reviewed
    #   occurrence is only tested through a direct call; seam=none
    def test_a_reparse_reads_a_garbled_name_under_its_reviewed_occurrence(self):
        foehr = {"id": 177000, "match": "ext_id", "url": "https://www.abgeordnetenwatch.de/profile/alexander-foehr"}
        garbled = "Dirk-UlrichAlexander Mende Föhr"
        for source, target, sides in (
            ("Alexander Föhr", garbled, {"target_at": ("5570", "ID2010305900")}),
            (garbled, "Alexander Föhr", {"source_at": ("5583", "ID2011411000")}),
        ):
            with self.subTest(source=source, target=target):
                self.assertEqual(self.reparsed_profile("11005304", source, target, foehr, **sides), foehr)

    # Value: protects=the profile check finds a reviewed occurrence by the rede id persist and the
    #   protocol page key it by (whitespace collapsed; no rede_id: a Rede's synthetic id, a Beitrag none), on both the taking and the copying side;
    #   fails_when=attach_speaker_profiles or redner_id_profiles passes the raw rede_id again, so a
    #   reviewed occurrence printed with stray whitespace is read by its garbled printed name;
    #   why_new=TODOS "Shared Redner-IDs" item 20; seam=none
    def test_the_profile_check_reads_the_rede_id_persist_reads(self):
        foehr = {"id": 177000, "match": "ext_id", "url": "https://www.abgeordnetenwatch.de/profile/alexander-foehr"}

        def garbled(**extra):
            return {"rede_id": " ID2010305900\xa0", "sequence": 1,
                    "speaker": speaker("11005304", "Dirk-UlrichAlexander Mende Föhr", **extra)}

        for key in ("xml_speakers", "xml_contributions"):
            with self.subTest(key=key):
                source = {"protocol": {"id": "5570"}, "agenda_items": [{"index": 1, key: [garbled(abgeordnetenwatch=foehr)]}]}
                self.assertEqual(build.redner_id_profiles([{"report": source}]), {"11005304": foehr})
                target = {"index": 1, key: [garbled()]}
                build.attach_speaker_profiles(target, {}, {"11005304": foehr}, "5570")
                self.assertEqual(target[key][0]["speaker"].get("abgeordnetenwatch"), foehr)

        # With no rede_id a Rede is keyed by its synthetic id and a Beitrag by none: persist
        # keys a Beitrag by its own (absent) id, never a synthetic one.
        for key, expected in (("xml_speakers", stable_ids.synthetic_rede_id("5570", 1, 1)), ("xml_contributions", None)):
            with self.subTest(key=key, rede_id="absent"):
                target = {"index": 1, key: [{"speaker": speaker("11005304", "Alexander Föhr")}]}
                with mock.patch.object(registry, "redner_id_profile_reaches", return_value=True) as reaches:
                    build.attach_speaker_profiles(target, {}, {"11005304": foehr}, "5570")
                self.assertEqual(reaches.call_args.args[2], expected)

        # The first-five list carries no sequence: a Rede printed with a blank id after a
        # withheld Rede is keyed by its xml_speakers sequence (2), as persist keys it, not
        # by its list position (1), on both the taking and the copying side.
        def blank_after_withheld():
            return {"rede_id": " ", "sequence": 2, "speaker": speaker("11005304", "Alexander Föhr")}

        item = {"index": 1, "xml_speakers": [blank_after_withheld()],
                "xml_speakers_first": [{k: v for k, v in blank_after_withheld().items() if k != "sequence"}]}
        with mock.patch.object(registry, "redner_id_profile_reaches", return_value=False) as reaches:
            build.attach_speaker_profiles(item, {}, {"11005304": foehr}, "5570")
            build.redner_id_profiles([{"report": {"protocol": {"id": "5570"}, "agenda_items": [
                {**item, "xml_speakers_first": [{**item["xml_speakers_first"][0], "speaker": speaker(
                    "11005304", "Alexander Föhr", abgeordnetenwatch=foehr)}]}]}}])
        self.assertEqual({call.args[2] for call in reaches.call_args_list}, {stable_ids.synthetic_rede_id("5570", 1, 2)})


if __name__ == "__main__":
    unittest.main()
