"""The readings of a Gesetz or motion DIP names for the Reden of an agenda item (docs/plans/spoken-readings.md).

Pages, labels and speakers are those of the sittings named; titles are shortened.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import _support
import build_site
import derive
import test_split_sections as split_sections
import validate_dip_protocol as dip

HEATING = "Gesetz zur Änderung des Gebäudeenergiegesetzes [Heizungsgesetz]"


def rede(name, page, quadrant):
    return {"speaker": {"display_name": name}, "source_page": {"page": page, "quadrant": quadrant}}


def item(top_id, *reden, heading="", **fields):
    """A parsed Tagesordnungspunkt with these Reden."""
    places = [speech["source_page"] for speech in reden]
    return {"top_id": top_id, "heading": heading, "drucksachen": [], "speeches": list(reden),
            "page_range": {"start": places[0] if places else None, "end": places[-1] if places else None}, **fields}


def reading(number, label, first, last, first_quadrant=None, last_quadrant=None, vorgang_id="298723", title=HEATING, **fields):
    return {"id": number, "vorgang_id": vorgang_id, "titel": title, "vorgangstyp": "Gesetzgebung", "vorgangsposition": label,
            "fundstelle": {"anfangsseite": first, "endseite": last, "seite": first, "anfangsquadrant": first_quadrant, "endquadrant": last_quadrant}, **fields}


def activity(name, place, *readings, kind="Rede"):
    """What DIP records of a Rede: who, where, and the steps of which Vorgänge it was held on."""
    return {"id": f"{name} {place}", "aktivitaetsart": kind, "titel": f"{name}, MdB", "fundstelle": {"seite": place},
            "vorgangsbezug": [{"id": vorgang_id, "vorgangsposition": label} for vorgang_id, label in readings]}


def matched(top, positions, activities):
    return [position["id"] for position in dip.api_fields(top, positions, activities, lambda _id: [])["positions"]]


class OnlineTests(unittest.TestCase):
    def test_an_item_has_the_reading_dip_names_for_its_reden(self):
        """20/109: the heading names another subject of the joint debate, and links no Drucksache of the Gesetz."""
        top = item("Zusatzpunkt 14", rede("Dr. Robert Habeck", 13175, "B"), rede("Jens Spahn", 13176, "D"),
                   heading="Abschaffung der Modernisierungsumlage zum Schutz der Mieterinnen und Mieter")
        self.assertEqual(matched(top, [reading("635014", "1. Beratung", 13175, 13198)],
                                 [activity("Dr. Robert Habeck", "13175B", ("298723", "1. Beratung"))]), ["635014"])

    def test_a_motion_debated_under_an_item_that_names_another_subject_is_on_it(self):
        """18/33: Zusatzpunkt 12 prints the Antrag on water; DIP lists its first four speakers on the one on nutrients too."""
        top = item("Zusatztagesordnungspunkt 12", rede("Friedrich Ostendorff", 2849, "A"), heading="Wasserqualität für die Zukunft sichern")
        for kind in ("Antrag", "Entschließungsantrag BT", "Untersuchungsausschuss", "Bericht, Gutachten, Programm", "Große Anfrage"):
            with self.subTest(kind):
                record = reading("125145", "Beratung", 2848, 2853, title="Den Umgang mit Nährstoffen an die Umwelt anpassen", vorgangstyp=kind)
                self.assertEqual(matched(top, [record], [activity("Friedrich Ostendorff", "2849A", ("298723", "Beratung"))]), ["125145"])

    def test_a_debate_on_no_motion_is_on_the_item_of_its_reden(self):
        """19/23: the Aussprache goes on under an item that prints no heading."""
        top = item("Tagesordnungspunkt 3", rede("Dr. Christian Lindner", 1981, "C"), rede("Anja Hajduk", 1994, "D"))
        for kind in ("Regierungserklärung", "Vereinbarte Debatte", "Aktuelle Stunde", "Ansprache/Erklärung/Mitteilung"):
            with self.subTest(kind):
                record = reading("1", "Aussprache", 1981, 1995, "C", "D", title="Regierungsprogramm", vorgangstyp=kind)
                self.assertEqual(matched(top, [record], [activity("Dr. Christian Lindner", "1981C", ("298723", "Aussprache"))]), ["1"])

    def test_the_block_before_or_after_is_not_the_debate_of_an_item(self):
        """19/23: DIP has a position for every block of the Regierungserklärung, all with one label, and two meet in a
        quarter page. 18/11: an item that holds several blocks has the position of each."""
        speaker = activity("Kai Whittaker", "2020A", ("298723", "Aussprache"))
        top = item("Tagesordnungspunkt 3", rede("Dr. Christian Lindner", 2015, "B"), rede("Kai Whittaker", 2020, "A"), rede("Anja Hajduk", 2031, "A"))
        opening = activity("Dr. Christian Lindner", "2015B", ("298723", "Aussprache"))
        records = [reading(number, "Aussprache", *pages, title="Regierungsprogramm", vorgangstyp="Regierungserklärung") for number, *pages in (
            ("before", 1997, 2015, "C", "B"), ("first", 2015, 2020, "B", "A"), ("second", 2020, 2031, "A", "D"), ("after", 2031, 2046, "A", "B"))]
        closing = activity("Anja Hajduk", "2031A", ("298723", "Aussprache"))
        self.assertEqual(matched(top, records, [opening, speaker, closing]), ["first", "second"])
        # A block that begins and ends in the quarter page of the last Rede is the item's own.
        last = reading("last", "Aussprache", 2031, 2031, "A", "A", title="Regierungsprogramm", vorgangstyp="Regierungserklärung")
        self.assertEqual(matched(top, [*records, last], [opening, speaker, closing]), ["first", "second", "last"])

    def test_the_title_of_a_debate_on_no_motion_does_not_bring_the_block_after_the_item(self):
        """20/11: the first block prints the heading all blocks share in DIP and ends on the page where the second begins."""
        top = {**item("Tagesordnungspunkt 2", rede("Dr. Robert Habeck", 561, "D"), rede("Dr. Nina Scheer", 581, "C")),
               "heading": "Vereinbarte Debatte zur Politik der Bundesregierung"}
        records = [reading(number, "Aussprache", *pages, title=top["heading"], vorgangstyp="Vereinbarte Debatte") for number, *pages in (
            ("day", 561, 694, "D", "D"), ("own", 561, 581, "D", "D"), ("after", 581, 597, "D", "C"))]
        self.assertEqual(matched(top, records, []), ["day", "own"])

    def test_an_address_within_a_debate_is_not_what_the_item_debates(self):
        """18/215: the farewell to the foreign minister stands inside the debate on a mission of the Bundeswehr;
        20/76: the honour for Wolfgang Schäuble is an item of its own."""
        farewell = [reading("1", "Ansprache", 21522, 21522, "C", "D", vorgangstyp="Ansprache/Erklärung/Mitteilung")]
        named = [activity("Dr. Frank-Walter Steinmeier", "21522C", ("298723", "Ansprache"))]
        debate = item("Tagesordnungspunkt 6", rede("Niels Annen", 21520, "B"), rede("Dr. Frank-Walter Steinmeier", 21522, "C"), rede("Jan van Aken", 21531, "A"))
        self.assertEqual(matched(debate, farewell, named), [])
        self.assertEqual(matched(item("Verabschiedung", rede("Dr. Frank-Walter Steinmeier", 21522, "C")), farewell, named), ["1"])

    def test_a_rede_of_the_next_debate_on_the_same_page_does_not_bring_its_reading(self):
        top = item("Tagesordnungspunkt 5", rede("Jens Spahn", 13170, "A"), rede("Lisa Badum", 13175, "A"))
        records = [reading("635014", "1. Beratung", 13175, 13198)]
        for other in (activity("Lisa Badum", "13175B", ("298723", "1. Beratung")),  # another place
                      activity("Dr. Robert Habeck", "13175A", ("298723", "1. Beratung"))):  # another speaker
            with self.subTest(other["id"]):
                self.assertEqual(matched(top, records, [other]), [])

    def test_only_the_row_of_a_reading_that_holds_the_rede_is_its_debate(self):
        """19/154: DIP lists the vote on a reading, taken pages later, as a second row with the same label."""
        top = item("Tagesordnungspunkt 6", rede("Hubertus Heil", 19159, "A"))
        records = [reading("debate", "2. Beratung", 19159, 19169), reading("vote", "2. Beratung", 19191, 19191),
                   reading("third", "3. Beratung", 19159, 19169), reading("earlier", "2. Beratung", 19150, 19158)]
        self.assertEqual(matched(top, records, [activity("Hubertus Heil", "19159A", ("298723", "2. Beratung"))]), ["debate"])

    def test_a_speaker_on_the_agenda_and_the_step_of_another_vorgang_bring_no_reading(self):
        """20/109: the speakers on putting the Gesetz on the agenda did not debate it."""
        top = item("Zusatzpunkt 14", rede("Jens Spahn", 13175, "B"))
        label = "Geschäftsordnungsantrag auf Aufsetzung der 1. Beratung auf die TO"
        for record, spoken in (
            (reading("635056", label, 13169, 13175), activity("Jens Spahn", "13175B", ("298723", label), kind="Zur Geschäftsordnung BT")),
            (reading("7", "Beratung", 13175, 13198, vorgang_id="9", vorgangstyp="Antrag"), activity("Jens Spahn", "13175B", ("298723", "Beratung"))),
        ):
            with self.subTest(record["vorgangsposition"]):
                self.assertEqual(matched(top, [record], [spoken]), [])

    def test_a_reading_that_names_the_reden_itself_is_their_debate(self):
        """18/63: the debate is on more Vorgänge than the four DIP names for a Rede, but each reading names its first four
        Aktivitäten. One that lists speakers on the agenda, or Reden of another item, stays out."""
        top = item("Tagesordnungspunkt 5", rede("Klaus-Peter Flosbach", 5811, "B"), rede("Alexander Ulrich", 5813, "B"))
        spoken = lambda place, kind="Rede": [{"seite": place, "aktivitaetsart": kind, "titel": "Klaus-Peter Flosbach, MdB, CDU/CSU"}]
        records = [reading("131579", "2. Beratung", 5810, 5832, aktivitaet_anzeige=spoken("5811B")),
                   reading("agenda", "2. Beratung", 5810, 5832, vorgang_id="1", aktivitaet_anzeige=spoken("5811B", "Zur Geschäftsordnung BT")),
                   reading("other", "2. Beratung", 5810, 5832, vorgang_id="2", aktivitaet_anzeige=spoken("5832B"))]
        self.assertEqual(matched(top, records, [activity("Klaus-Peter Flosbach", "5811B", ("131577", "2. Beratung"))]), ["131579"])

    def test_a_rede_without_a_printed_page_brings_no_reading(self):
        """20/210: the Inhaltsverzeichnis gives no pages, so nothing says which Aktivität is which Rede."""
        top = {**item("Tagesordnungspunkt 1"), "speeches": [{"speaker": {"display_name": "Jens Spahn"}, "source_page": None}]}
        records = [reading("635014", "1. Beratung", 13175, 13198)]
        self.assertEqual(matched(top, records, [activity("Jens Spahn", "", ("298723", "1. Beratung"))]), [])

    def test_a_reading_without_pages_is_the_debate_only_of_the_reden_it_names(self):
        top = item("Zusatzpunkt 14", rede("Jens Spahn", 13176, "D"))
        spoken = [activity("Jens Spahn", "13176D", ("298723", "1. Beratung"))]
        unplaced = {**reading("635014", "1. Beratung", None, None), "fundstelle": {}}
        self.assertEqual(matched(top, [unplaced], spoken), [])
        named = {**unplaced, "aktivitaet_anzeige": [{"seite": "13176D", "aktivitaetsart": "Rede", "titel": "Jens Spahn, MdB, CDU/CSU"}]}
        self.assertEqual(matched(top, [named], spoken), ["635014"])

    def test_a_budget_debate_is_left_to_the_note_of_its_einzelplan(self):
        """20/184: all Einzelpläne of the day have one label, and one ends on the page the next begins on."""
        top = item("Einzelplan 05", rede("Annalena Baerbock", 23896, "C"), rede("Jürgen Hardt", 23898, "A"))
        label = "1. Beratung (Einzelpläne)"
        records = [reading("4", label, 23849, 23896, abstract="Epl 04 - Bundeskanzler und Bundeskanzleramt"),
                   reading("5", label, 23896, 23917, abstract="Epl 05 - Auswärtiges Amt")]
        self.assertEqual(matched(top, records, [activity("Annalena Baerbock", "23896C", ("298723", label))]), ["5"])


class AgendaDebateTests(unittest.TestCase):
    """A debate zur Geschäftsordnung prints no heading and no Drucksache: DIP names the motion for its speakers."""

    MOTION = "Geschäftsordnungsantrag auf Absetzung von der TO"

    def debate(self, label="Zur Geschäftsordnung", heading=""):
        return item(label, rede("Britta Haßelmann", 3927, "C"), rede("Dr. Petra Sitte", 3930, "A"), heading=heading)

    def motion(self, number="1", first=3927, last=3931, first_quadrant="B", last_quadrant="A", **fields):
        return reading(number, self.MOTION, first, last, first_quadrant, last_quadrant, **fields)

    def go(self, place="3927C"):
        return activity("Britta Haßelmann", place, ("298723", self.MOTION), kind="Zur Geschäftsordnung BT")

    def test_it_has_the_motion_dip_names_for_its_speakers(self):
        """18/44"""
        for label in ("Zur Geschäftsordnung", "Geschäftsordnung", "Geschaeftsordnung", "Antraege der Erweiterung der Tagesordnung"):
            with self.subTest(label):
                self.assertEqual(matched(self.debate(label), [self.motion()], [self.go()]), ["1"])

    def test_it_has_the_motion_that_lists_its_speakers_itself(self):
        listed = [{"aktivitaetsart": "Zur Geschäftsordnung BT", "titel": "Britta Haßelmann, MdB", "seite": "3927C"}]
        self.assertEqual(matched(self.debate(), [self.motion(aktivitaet_anzeige=listed)], []), ["1"])

    def test_a_position_that_lists_its_speakers_counts_wherever_dip_puts_it(self):
        """18/6: Die Linke wanted the election on page 311 off the agenda, and DIP lists the four speakers of pages 279 to 281 there."""
        listed = [{"aktivitaetsart": "Zur Geschäftsordnung BT", "titel": "Britta Haßelmann, MdB", "seite": "3927C"}]
        election = reading("election", "Wahl", 3961, 3961, "C", "D", aktivitaet_anzeige=listed)
        self.assertEqual(matched(self.debate(), [election], [activity("Britta Haßelmann", "3927C", ("298723", "Wahl"), kind="Zur Geschäftsordnung BT")]), ["election"])

    def test_the_debate_before_it_on_the_same_page_is_not_its_motion(self):
        """21/109: the second reading ends on the page where the debate on the agenda begins, and goes on after it with the same step."""
        before = self.motion("before", 3913, 3927, "A", "B")
        self.assertEqual(matched(self.debate(), [before, self.motion(first_quadrant="C")], [self.go()]), ["1"])

    def test_a_step_of_the_same_vorgang_elsewhere_in_the_sitting_is_not_its_motion(self):
        records = [self.motion("later", 3931, 3940, "B", "C"), self.motion("next debate", 3930, 3931, "B", "A"), self.motion()]
        self.assertEqual(matched(self.debate(), records, [self.go()]), ["1"])

    def test_an_item_with_another_subject_does_not_take_the_motion(self):
        self.assertEqual(matched(self.debate("Tagesordnungspunkt 5"), [self.motion()], [self.go()]), [])
        self.assertEqual(matched(self.debate(heading="Beratung des Berichts"), [self.motion()], [self.go()]), [])

    def test_the_motion_gives_the_debate_no_subject(self):
        """The speakers argue about the agenda: the Gesetz is debated under its own item."""
        api = dip.api_fields(self.debate(), [self.motion()], [self.go()], lambda _id: [])
        debate = {**self.debate(), "api": api}
        self.assertEqual(derive.agenda_procedures(debate), ([], None))
        self.assertIsNone(derive.debated_vorgang(debate))
        self.assertEqual(dip.dip_match_warnings([{**debate, "xml_speech_count": 0}]), [])


class OldReport(unittest.TestCase):
    """A report from before the rule, on the XML of 18/30: Tagesordnungspunkt 6 (Strässer 2527 A, Buchholz 2528 B)
    is debated with a Gesetz that neither its heading nor its Drucksachen name."""
    maxDiff = None

    def setUp(self):
        self.parsed = dip.parse_protocol_xml(split_sections.source("18/30"), [
            *split_sections.speakers("18/30"), *split_sections.BORDERS_18_30])
        self.records = [split_sections.position("mission", "EUFOR RCA", 2527, 2535),
                        reading("bill", "2. Beratung", 2527, 2535, vorgang_id="LAW", mitberaten=[{"id": "Vmission"}]),
                        split_sections.position("election", "Wahl der Mitglieder der Kommission Lagerung hoch radioaktiver Abfallstoffe", 2483)]
        self.report = split_sections.report_of(self.parsed, self.records, [
            activity("Christine Buchholz", "2528B", ("LAW", "2. Beratung"))])
        (self.debate,) = [i for i in self.report["agenda_items"] if i["top_id"] == "Tagesordnungspunkt 6"]
        self.debate["api"]["positions"] = [dip.compact_position(self.records[0])]
        self.debate["api"]["linked_drucksachen"] = [{"vorgang_id": "Vmission", "dokumentnummer": "18/1081"}]
        self.papers = {"LAW": {"drucksachen": [{"vorgang_id": "LAW", "dokumentnummer": "18/700"}]}}

    def held(self):
        return ([p["id"] for p in self.debate["api"]["positions"]],
                [d["dokumentnummer"] for d in self.debate["api"]["linked_drucksachen"]])


class ReplayTests(OldReport):
    def test_a_replay_gives_the_debate_its_reading_and_papers(self):
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        self.assertEqual(self.held(), (["mission", "bill"], ["18/700", "18/1081"]))

    def test_the_replay_gives_the_debate_what_an_online_build_gives_it_and_a_second_one_changes_nothing(self):
        papers = {"Vmission": {"drucksachen": [{"vorgang_id": "Vmission", "dokumentnummer": "18/1081"}]}, **self.papers}
        dip.reparse_report_xml(self.report, self.parsed, papers)
        (top,) = [t for t in self.parsed["agenda_items"] if t["index"] == self.debate["index"]]
        records = self.report["api_records"]
        # The mission has its item by title and page, which needs neither the replay nor this rule.
        online = dip.api_fields({**top, "heading": "EUFOR RCA"}, records["vorgangspositionen"], records["aktivitaeten"],
                                lambda vorgang_id: papers[vorgang_id]["drucksachen"])
        for field in ("positions", "linked_drucksachen"):
            self.assertEqual(self.debate["api"][field], online[field], field)
        once = copy.deepcopy(self.report)
        dip.reparse_report_xml(self.report, self.parsed, papers)
        self.assertEqual(self.report, once)

    def test_a_replay_that_adds_no_position_still_corrects_the_warnings_on_the_items(self):
        """19/223 lacked a true warning and 21/10 kept a false one: both were written when the sitting was fetched."""
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        right, counts = list(self.report["warnings"]), dict(self.report["validation_summary"])
        self.assertIn(dip.NO_POSITION_WARNING, right)
        for stale in (["another warning"], [dip.NO_POSITION_WARNING, dip.NO_ACTIVITY_WARNING, "another warning"]):
            with self.subTest(stale):
                self.report["warnings"] = stale
                self.report["validation_summary"]["tops_with_api_positions"] = 99
                dip.reparse_report_xml(self.report, self.parsed, self.papers)
                self.assertCountEqual(self.report["warnings"], [*right, "another warning"])
                self.assertEqual(self.report["validation_summary"], counts)

    def test_a_replay_keeps_the_warnings_of_a_report_that_holds_no_list_of_positions(self):
        """Without DIP's positions nothing can be matched, so nothing is counted again."""
        del self.report["api_records"]["vorgangspositionen"]
        self.report["warnings"] = ["another warning"]
        self.report["validation_summary"]["tops_with_api_positions"] = 99
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        self.assertIn("another warning", self.report["warnings"])
        self.assertNotIn(dip.NO_POSITION_WARNING, self.report["warnings"])
        self.assertEqual(self.report["validation_summary"]["tops_with_api_positions"], 99)

    def test_the_second_part_of_an_interrupted_debate_has_the_papers_the_first_part_holds(self):
        """21/102 Tagesordnungspunkt 8: the DIP cache keeps no Vorgang of the newest Wahlperiode."""
        (first,) = [i for i in self.report["agenda_items"] if i["top_id"] == "Einzelplan 11"]
        first["api"]["positions"] = [dip.compact_position(self.records[1])]
        first["api"]["linked_drucksachen"] = self.papers["LAW"]["drucksachen"]
        dip.reparse_report_xml(self.report, self.parsed, {})
        self.assertEqual(self.held(), (["mission", "bill"], ["18/700", "18/1081"]))


class PapersOfTheReadingTests(OldReport):
    """19/201, the Jugendschutzgesetz: the DIP cache lacks its Vorgang, and no other item of the sitting holds one of its
    Drucksachen. The staged DIP lists name them."""

    def replay(self, *staged, cached=None, beside=()):
        build_site.reviewed_units.use([*split_sections.speakers("18/30"), *split_sections.BORDERS_18_30])
        self.addCleanup(build_site.reviewed_units.use, _support.DEMO_ENTRIES)
        with tempfile.TemporaryDirectory() as tmp:
            path = build_site.xml_cache_path(Path(tmp), "18/30")
            path.parent.mkdir(parents=True)
            path.write_text(split_sections.source("18/30"), encoding="utf-8")
            if staged:
                lists = Path(tmp) / "data" / "dip-bulk" / "wp18"
                lists.mkdir(parents=True)
                (lists / "drucksachen-2014.json").write_text(json.dumps({"positions": [{"compact": paper} for paper in staged]}), encoding="utf-8")
            if cached:
                (Path(tmp) / "data" / "dip-vorgang-drucksachen-cache.json").write_text(json.dumps({"vorgaenge": cached}), encoding="utf-8")
            build_site.reparse_cached_xml(Path(tmp), [{"report": report} for report in (self.report, *beside)])
        return self.held()[1]

    def test_the_staged_dip_lists_give_the_papers_the_cache_lacks(self):
        staged = [{"vorgang_id": "LAW", "dokumentnummer": "18/700"}, {"vorgang_id": "UNRELATED", "dokumentnummer": "18/9"}]
        self.assertEqual(self.replay(*staged), ["18/700", "18/1081"])

    def test_the_staged_lists_give_the_papers_of_every_kind_of_vorgang(self):
        """21/106 Tagesordnungspunkt 27: four motions of the current Wahlperiode, which the cache leaves out."""
        self.report["api_records"]["vorgangspositionen"] = [r for r in self.records if r["vorgang_id"] == "Vmission"]
        self.debate["api"]["linked_drucksachen"] = []
        self.assertEqual(self.replay({"vorgang_id": "Vmission", "dokumentnummer": "18/1081"}), ["18/1081"])

    def test_the_dip_cache_goes_before_the_staged_lists(self):
        staged = {"vorgang_id": "LAW", "dokumentnummer": "18/999"}
        self.assertEqual(self.replay(staged, cached=self.papers), ["18/700", "18/1081"])

    def test_the_papers_another_item_of_the_sitting_holds_go_before_the_staged_lists_and_after_the_dip_cache(self):
        """An online build reads the cache too, and each fetch writes to it, so it is never older than the report."""
        (first,) = [i for i in self.report["agenda_items"] if i["top_id"] == "Einzelplan 11"]
        first["api"]["positions"] = [dip.compact_position(self.records[1])]
        first["api"]["linked_drucksachen"] = self.papers["LAW"]["drucksachen"]
        other, before = {"vorgang_id": "LAW", "dokumentnummer": "18/999"}, copy.deepcopy(self.report)
        for source, held, paper in (("staged lists", {"staged": [other]}, "18/700"),
                                    ("DIP cache", {"staged": [], "cached": {"LAW": {"drucksachen": [other]}}}, "18/999")):
            with self.subTest(source):
                self.report = copy.deepcopy(before)
                (self.debate,) = [i for i in self.report["agenda_items"] if i["top_id"] == "Tagesordnungspunkt 6"]
                self.assertEqual(self.replay(*held.pop("staged"), **held), [paper, "18/1081"])

    def test_the_staged_lists_give_the_papers_of_a_vorgang_beraten_with_the_reading_too(self):
        self.debate["api"]["linked_drucksachen"] = []
        staged = [{"vorgang_id": "LAW", "dokumentnummer": "18/700"}, {"vorgang_id": "Vmission", "dokumentnummer": "18/1081"}]
        self.assertEqual(self.replay(*staged), ["18/700", "18/1081"])

    def test_an_item_whose_pages_move_keeps_its_papers_when_another_sitting_lacks_them(self):
        """21/109 Tagesordnungspunkt 26: 21/101 holds no paper of the same Gesetz, so the staged lists are read for it. They
        are older than the report of 21/109 and lack the motions of votes 1043 and 1044."""
        self.debate["api"]["linked_drucksachen"] = [{"vorgang_id": "LAW", "dokumentnummer": n} for n in ("18/700", "18/701")]
        self.debate["page_range"] = {"start": {"page": 2515, "quadrant": "A"}, "end": {"page": 2523, "quadrant": "D"}}
        elsewhere = {"protocol": {"dokumentnummer": "18/22"}, "agenda_items": [], "api_records": {"vorgangspositionen": [self.records[1]]}}
        self.assertEqual(self.replay({"vorgang_id": "LAW", "dokumentnummer": "18/700"}, beside=[elsewhere]), ["18/700", "18/701"])

    def test_a_reading_whose_papers_no_source_holds_is_linked_without_them(self):
        self.assertEqual(self.replay(), ["18/1081"])
        self.assertEqual(self.held()[0], ["mission", "bill"])


class StaleReportTests(OldReport):
    """An online update re-reads only the cached reports that are stale."""

    def test_a_report_from_before_the_rule_is_stale_until_it_is_replayed(self):
        self.report["validation_summary"]["speech_kinds_version"] = build_site.speech_kinds.VERSION
        self.report = _support.stamp_reviewed(self.report)
        self.report["protocol"]["reviewed_digest"] = build_site.reviewed_units.sitting_digest("18/30")
        self.assertEqual(build_site.stale_causes(self.report), ("readings",))
        self.assertEqual(build_site.stale_clauses([{"report": self.report}]),
                         ["1 lack the DIP position of a debated reading (docs/plans/spoken-readings.md) (18/30)"])
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        self.assertNotIn("readings", build_site.stale_causes(self.report))


if __name__ == "__main__":
    unittest.main()
