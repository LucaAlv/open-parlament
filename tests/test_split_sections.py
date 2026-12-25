"""Sections of the source that hold several debates (18/30, 18/26, 18/60, 18/122, 19/4, 19/143): one item per debate.

The fixtures are the real XML, every Rede cut to its Redner line, its first paragraph and what stands
after its last word: there the chair calls the next debate. Only the sections under test are kept.
"""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import _support
import build_site
import reviewed_units
import validate_dip_protocol as dip

FIXTURES = _support.FIXTURES / "split-sections"


def source(sitting):
    return (FIXTURES / f"{sitting.replace('/', '-')}.xml").read_text(encoding="utf-8")


def speakers(sitting):
    return _support.speaker_entries(sitting, source(sitting))


def border(sitting, rede_id, redner_id, item, begins):
    return {"sitting": sitting, "rede_id": rede_id, "redner_id": redner_id, "kind": "section", "item": item,
            "begins": begins, "reason": "test"}


BORDERS_18_30 = [
    border("18/30", "ID1803001100:2", "999990003", "Einzelplan 30", "Dann kommen wir jetzt zum Geschäftsbereich des Bundesministeriums für Bildung"),
    border("18/30", "N49", "999990002", "Einzelplan 17", "Wir setzen die Haushaltsberatungen jetzt fort und kommen zu dem Geschäftsbereich"),
    border("18/30", "ID1803003300", "11002666", "Einzelplan 15", "Wir kommen deshalb zum Geschäftsbereich des Bundesministeriums für Gesundheit"),
    border("18/30", "ID1803004300", "11003644", "Tagesordnungspunkt 6", ""),
    border("18/30", "ID1803005000", "11003196", "Einzelplan 11", "Wir setzen die Haushaltsberatungen fort und kommen nun zum Geschäftsbereich"),
    border("18/30", "ID1803005900", "11002672", "Einzelplan 16", "Wir kommen schließlich zum Geschäftsbereich"),
]


def parsed_18_30(borders=BORDERS_18_30):
    return dip.parse_protocol_xml(source("18/30"), [*speakers("18/30"), *borders])["agenda_items"]


class SplitSectionTests(unittest.TestCase):
    maxDiff = None

    def test_18_30_gives_each_debate_its_own_item_under_its_own_label(self):
        self.assertEqual(
            [item["top_id"] for item in parsed_18_30() if item["speeches"]],
            ["Einzelplan 09", "Einzelplan 30", "Einzelplan 17", "Einzelplan 15", "Tagesordnungspunkt 6",
             "Einzelplan 11", "Einzelplan 16"])

    def test_a_split_moves_reden_and_changes_none(self):
        def units(items):
            return [(kind, unit["rede_id"], unit.get("kind"), unit["text"], unit["source_page"])
                    for item in items for kind in ("speeches", "contributions") for unit in item[kind]]

        whole, split = parsed_18_30([]), parsed_18_30()
        self.assertEqual(sorted(units(split), key=str), sorted(units(whole), key=str))
        self.assertEqual([item["index"] for item in split], list(range(1, len(split) + 1)))

    def test_heading_and_drucksachen_stay_with_the_debate_they_were_printed_for(self):
        items = {item["top_id"]: item for item in parsed_18_30()}
        eufor = items["Tagesordnungspunkt 6"]
        self.assertTrue(eufor["heading"].startswith("– Beratung der Beschlussempfehlung und des Berichts des Auswärtigen Ausschusses"))
        self.assertEqual([d["dokumentnummer"] for d in eufor["drucksachen"]], ["18/1081", "18/1095", "18/1097"])
        for label in ("Einzelplan 11", "Einzelplan 16", "Einzelplan 15", "Einzelplan 17"):
            self.assertEqual((items[label]["heading"], items[label]["drucksachen"]), ("", []), label)

    def test_18_26_heading_printed_inside_the_previous_rede_names_the_new_item(self):
        items = dip.parse_protocol_xml(source("18/26"), BORDERS_18_26)["agenda_items"]
        found = {item["top_id"]: (item["heading"], [d["dokumentnummer"] for d in item["drucksachen"]],
                                  [speech["rede_id"] for speech in item["speeches"]]) for item in items}
        self.assertIn("Zukunft der bäuerlichen Milchviehhaltung sichern", found["Tagesordnungspunkt 14"][0])
        # The Inhaltsverzeichnis lists five Reden under each of the two.
        self.assertEqual(found["Tagesordnungspunkt 14"][1:], (["18/976"], [
            "ID1802609500", "ID1802609500:2", "ID1802609700", "ID1802609700:2", "ID1802609700:2:2"]))
        self.assertIn("Den Aufsichtsrat der Deutschen Bahn AG neu und verantwortungsvoll besetzen", found["Tagesordnungspunkt 15"][0])
        self.assertEqual(found["Tagesordnungspunkt 15"][1:], (["18/592"], [
            "ID1802610000", "ID1802610100", "ID1802610100:5", "ID1802610100:5:2", "ID1802610400"]))

    def test_19_4_joins_the_part_a_debate_lost_to_the_section_before_it(self):
        items = dip.parse_protocol_xml(source("19/4"), [
            border("19/4", "ID19401700", "11003732", "Tagesordnungspunkt 3", "Damit rufe ich den Punkt 3 der Tagesordnung auf:"),
        ])["agenda_items"]
        self.assertEqual([item["top_id"] for item in items], ["Tagesordnungspunkt 2", "Tagesordnungspunkt 3"])
        self.assertIn("Fortsetzung der Beteiligung bewaffneter deutscher Streitkräfte zur Ausbildungsunterstützung", items[1]["heading"])
        self.assertEqual(items[1]["speeches"][0]["rede_id"], "ID19401700")
        self.assertIsNone(items[1]["top_source"])

    def test_18_60_debate_without_a_call_begins_at_its_printed_heading(self):
        items = dip.parse_protocol_xml(source("18/60"), [
            *speakers("18/60"),
            border("18/60", "ID1806009700", "11004366", "Tagesordnungspunkt 15", ""),
            border("18/60", "ID1806003400", "11004117", "Tagesordnungspunkt 5", "Beratung des Antrags der Abgeordneten Beate Müller-Gemmeke,"),
        ])["agenda_items"]
        self.assertEqual([(item["top_id"], item["source_top_id"], item["top_source"]) for item in items],
                         [("Tagesordnungspunkt 15", "Tagesordnungspunkt 5", None), ("Tagesordnungspunkt 19", None, None),
                          ("Tagesordnungspunkt 5", None, "section")])
        self.assertEqual([d["dokumentnummer"] for d in items[0]["drucksachen"]], ["18/1620", "18/2857"])
        self.assertIn("Lkw-Maut nachhaltig und ökologisch ausrichten", items[0]["heading"])
        self.assertTrue(items[2]["heading"].startswith("Beratung des Antrags der Abgeordneten Beate Müller-Gemmeke"))
        # The Inhaltsverzeichnis lists five Reden under item 15 and ten under item 5; those of item 19 were handed in in writing.
        self.assertEqual([len(item["speeches"]) for item in items], [5, 0, 10])

    def test_19_143_debate_after_the_votes_without_one_leaves_their_item(self):
        items = dip.parse_protocol_xml(source("19/143"), BORDERS_19_143)["agenda_items"]
        votes, debate = items
        self.assertEqual([(item["top_id"], len(item["speeches"])) for item in items], [("Tagesordnungspunkt 27", 0), ("Tagesordnungspunkt 12", 8)])
        self.assertTrue(debate["heading"].startswith("– Zweite und dritte Beratung"))
        self.assertIn("Änderung des Regionalisierungsgesetzes", debate["heading"])
        self.assertNotIn("Regionalisierungsgesetzes", votes["heading"])
        self.assertIn("19/16909", [paper["dokumentnummer"] for paper in debate["drucksachen"]])
        self.assertNotIn("19/16909", [paper["dokumentnummer"] for paper in votes["drucksachen"]])

    def test_18_122_a_call_the_source_prints_as_a_heading_line_is_no_heading(self):
        items = dip.parse_protocol_xml(source("18/122"), [
            *speakers("18/122"),
            border("18/122", "ID1812200100", "11003516", "Einzelplan 12", ""),
            border("18/122", "ID1812201400", "11002672", "Einzelplan 16", "Ich rufe nun den Geschäftsbereich"),
        ])["agenda_items"]
        self.assertEqual([(item["top_id"], item["source_top_id"], item["heading"]) for item in items],
                         [("Einzelplan 12", "Geschaeftsordnung", ""), ("Einzelplan 16", None, ""), ("Tagesordnungspunkt 1", None, "")])

    def test_an_entry_the_sitting_does_not_bear_out_stops_the_run(self):
        good = BORDERS_18_30[4]
        for change, said in (({"redner_id": "11004092"}, "owned by Redner-ID 11003196"),
                             ({"rede_id": "ID1803099900"}, "no Rede of a TOP"),
                             ({"begins": "Wir setzen die Haushaltsberatungen morgen fort"}, "0 paragraphs"),
                             ({"begins": "D"}, "paragraphs between"),
                             ({"begins": ""}, "stands before it")):
            with self.subTest(change), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, said):
                parsed_18_30([{**good, **change}])


BORDERS_18_26 = [
    border("18/26", "ID1802609500", "11003604", "Tagesordnungspunkt 14", "Ich rufe den Tagesordnungspunkt 14 auf:"),
    border("18/26", "ID1802610000", "11004089", "Tagesordnungspunkt 15", "Ich rufe den Tagesordnungspunkt 15 auf:"),
]


BORDERS_19_143 = [
    border("19/143", "ID1914305000", "11003625", "Tagesordnungspunkt 12", "Ich rufe den Tagesordnungspunkt 12 auf:"),
]


def report_of(parsed, positions=(), activities=(), known=()):
    """A cached report as an online run left it, with the records DIP gave for the sitting; the first item
    got the positions named in ``known``."""
    items = [{"index": top["index"], **dip.xml_top_fields(top), "api": dip.no_api_fields(), "votes": []}
             for top in parsed["agenda_items"]]
    items[0]["api"]["positions"] = [dict(position) for position in positions if position["id"] in known]
    header = parsed["xml_protocol"]
    return {"protocol": {"dokumentnummer": f"{header['wahlperiode']}/{header['sitzung_nr']}",
                         "reviewed_digest": parsed["reviewed_digest"]},
            "agenda_items": items, "api_records": {"vorgangspositionen": list(positions), "aktivitaeten": list(activities)},
            "validation_summary": {"xml_top_count": len(items)}}


def position(number, title, page):
    return {"id": number, "vorgang_id": f"V{number}", "titel": title, "vorgangstyp": "Antrag",
            "fundstelle": {"anfangsseite": page, "endseite": page, "seite": page}}


class SplitReplayTests(unittest.TestCase):
    maxDiff = None

    def replay_18_26(self):
        whole = dip.parse_protocol_xml(source("18/26"), [])
        start = whole["agenda_items"][0]["page_range"]["start"]["page"]
        pages = {speech["rede_id"]: speech["source_page"]["page"] for speech in whole["agenda_items"][0]["speeches"]
                 if speech["source_page"]}
        milk = position("2", "Zukunft der bäuerlichen Milchviehhaltung sichern", pages["ID1802609500"])
        rail = position("3", "Verkehrspolitik", pages["ID1802610000"])  # DIP's title differs: only its Drucksache says it
        activity = {"id": "A1", "aktivitaetsart": "Rede", "fundstelle": {"seite": pages["ID1802610400"]}}
        self.assertLess(int(start), int(pages["ID1802610400"]))
        report = report_of(whole, [milk, rail], [activity], known=("2",))
        split = dip.parse_protocol_xml(source("18/26"), BORDERS_18_26)
        for top in split["agenda_items"]:
            for paper in top["drucksachen"]:
                paper["url"] = "https://dserver.bundestag.de/btd/x.pdf"  # the archive's XML links them
        return report, split, {"V3": {"wahlperiode": 18, "drucksachen": [{"vorgang_id": "V3", "dokumentnummer": "18/592"}]}}

    def test_a_replay_gives_each_new_item_the_dip_records_of_its_own_debate(self):
        report, split, numbers = self.replay_18_26()
        dip.reparse_report_xml(report, split, numbers)
        self.assertEqual(
            [(item["index"], item["top_id"], [p["id"] for p in item["api"]["positions"]],
              [d["dokumentnummer"] for d in item["api"]["linked_drucksachen"]]) for item in report["agenda_items"]],
            [(1, "Tagesordnungspunkt 13", [], []), (2, "Tagesordnungspunkt 14", ["2"], []),
             (3, "Tagesordnungspunkt 15", ["3"], ["18/592"])])
        self.assertEqual([item["api"]["activities_count"] for item in report["agenda_items"]], [0, 0, 1])
        self.assertEqual(report["validation_summary"]["xml_top_count"], 3)
        self.assertEqual(report["validation_summary"]["tops_with_api_positions"], 2)

    def test_a_second_replay_changes_nothing(self):
        report, split, numbers = self.replay_18_26()
        dip.reparse_report_xml(report, split, numbers)
        once = copy.deepcopy(report)
        dip.reparse_report_xml(report, split, {})
        self.assertEqual(report, once)

    def test_an_item_left_without_reden_keeps_the_dip_records_of_the_pages_it_is_printed_on(self):
        whole = dip.parse_protocol_xml(source("19/143"), [])
        first_page = whole["agenda_items"][0]["page_range"]["start"]["page"]
        # DIP puts the votes on pp. 17900 to 17902 and the debate on 17902; only the debate has Reden.
        self.assertEqual(int(first_page), 17902)
        votes = position("1", "30 Jahre Grünes Band", first_page)
        later = position("2", "30 Jahre Grünes Band", first_page + 1)
        activity = {"id": "A1", "aktivitaetsart": "Rede", "fundstelle": {"seite": first_page}}
        report = report_of(whole, [votes, later], [activity], known=("1", "2"))
        dip.reparse_report_xml(report, dip.parse_protocol_xml(source("19/143"), BORDERS_19_143), {})
        self.assertEqual([(item["top_id"], [p["id"] for p in item["api"]["positions"]], item["api"]["activities_count"])
                          for item in report["agenda_items"]],
                         [("Tagesordnungspunkt 27", ["1"], 0), ("Tagesordnungspunkt 12", [], 1)])

    def test_the_offline_build_reads_the_drucksachen_of_a_new_match_from_the_dip_cache(self):
        report, _split, numbers = self.replay_18_26()
        rail = report["api_records"]["vorgangspositionen"][1]
        rail["titel"] = "Den Aufsichtsrat der Deutschen Bahn AG neu und verantwortungsvoll besetzen"
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        reviewed_units.use(BORDERS_18_26)
        with tempfile.TemporaryDirectory() as tmp:
            path = build_site.xml_cache_path(Path(tmp), "18/26")
            path.parent.mkdir(parents=True)
            path.write_text(source("18/26"), encoding="utf-8")
            (Path(tmp) / "data" / "dip-vorgang-drucksachen-cache.json").write_text(json.dumps({"vorgaenge": numbers}), encoding="utf-8")
            self.assertEqual(build_site.reparse_cached_xml(Path(tmp), [{"report": report}]), 1)
        self.assertEqual([d["dokumentnummer"] for d in report["agenda_items"][2]["api"]["linked_drucksachen"]], ["18/592"])

    def test_a_replay_finds_the_renamed_item_by_the_label_the_xml_gives_it(self):
        entries = speakers("18/30")
        report = report_of(dip.parse_protocol_xml(source("18/30"), entries))
        self.assertEqual(report["agenda_items"][-1]["top_id"], "Einzelplan 15")
        report["agenda_items"][-1]["votes"] = [{"id": "261"}]
        for _run in range(2):
            dip.reparse_report_xml(report, dip.parse_protocol_xml(source("18/30"), [*entries, *BORDERS_18_30]))
            votes = {item["top_id"]: item["votes"] for item in report["agenda_items"] if item["votes"]}
            self.assertEqual(votes, {"Tagesordnungspunkt 6": [{"id": "261"}]})


class SectionEntryTests(unittest.TestCase):
    def tearDown(self):
        reviewed_units.use(_support.DEMO_ENTRIES)

    def test_a_section_entry_stands_beside_another_entry_of_its_rede(self):
        page = {"sitting": "18/30", "rede_id": "ID1803003300", "redner_id": "11002666", "kind": "page", "page": "2513A",
                "printed": "", "source": "pdf", "dip": "", "reason": "test"}
        both = [page, BORDERS_18_30[2], BORDERS_18_30[1], BORDERS_18_30[3]]
        reviewed_units.use(both)
        self.assertEqual(reviewed_units.for_sitting("18/30"), both)

    def test_a_malformed_section_entry_stops_the_run(self):
        good = BORDERS_18_30[2]
        for change, said in (({"item": ""}, "item must be a nonempty string"),
                             ({"item": "Einzelplan 15:"}, "without a colon"),
                             ({"begins": " Wir kommen"}, "without outer spaces"),
                             ({"rede_id": "nested:ID1803003300:1"}, "rede_id"),
                             ({"page": "2513A"}, "must have exactly the keys")):
            with self.subTest(change), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, said):
                reviewed_units.use([{**good, **change}])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "listed twice"):
            reviewed_units.use([good, {**good, "item": "Einzelplan 16"}])


if __name__ == "__main__":
    unittest.main()
