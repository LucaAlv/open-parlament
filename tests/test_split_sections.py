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
import politikfelder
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
        items = dip.parse_protocol_xml(source("19/4"), BORDERS_19_4)["agenda_items"]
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
        self.assertEqual([(item["top_id"], item["source_top_id"], item["heading"][:28]) for item in items],
                         [("Einzelplan 12", "Geschaeftsordnung", ""), ("Einzelplan 16", None, ""),
                          ("Tagesordnungspunkt 1", None, "a) Erste Beratung des von de")])  # printed in <sitzungsbeginn>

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


BORDERS_19_4 = [
    border("19/4", "ID19401700", "11003732", "Tagesordnungspunkt 3", "Damit rufe ich den Punkt 3 der Tagesordnung auf:"),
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


def position(number, title, page, end=None, **fields):
    return {"id": number, "vorgang_id": f"V{number}", "titel": title, "vorgangstyp": "Antrag",
            "fundstelle": {"anfangsseite": page, "endseite": end or page, "seite": page}, **fields}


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

    def test_a_budget_debate_split_off_keeps_the_law_and_the_finanzplan_of_the_day(self):
        # DIP's records of 18/30: the day's law and Finanzplan, whose notes send the reader to the Einzelpläne for the
        # speakers, a position per Einzelplan, and a bill debated with the law on some of the day's pages only.
        law, plan, bill = "Haushaltsgesetz 2014", "Finanzplan des Bundes 2013 bis 2017", "Haushaltsbegleitgesetz 2014"
        with_law = {"mitberaten": [{"id": "58835", "titel": law, "vorgangstyp": "Gesetzgebung"}]}
        records = [
            position("662987", law, 2431, 2580, vorgang_id="58835", abstract="Rednerlisten und Beschlüsse s. Einzelpläne",
                     mitberaten=[{"id": "59300", "titel": plan, "vorgangstyp": "Bericht"}]),
            position("662988", plan, 2431, 2580, vorgang_id="59300", **with_law),
            position("124267", law, 2506, 2526, vorgang_id="58835", abstract="Epl 15 - Bundesministerium für Gesundheit"),
            position("124269", law, 2535, 2560, vorgang_id="58835", abstract="Epl 11 - Bundesministerium für Arbeit und Soziales"),
            position("124271", law, 2560, 2580, vorgang_id="58835", abstract="Epl 16 - Bundesministerium für Umwelt"),
            position("124016", bill, 2550, 2570, vorgang_id="58588", **with_law),
        ]
        entries = speakers("18/30")
        report = report_of(dip.parse_protocol_xml(source("18/30"), entries), records)
        dip.reparse_report_xml(report, dip.parse_protocol_xml(source("18/30"), [*entries, *BORDERS_18_30]), {})
        found = {item["top_id"]: [p["id"] for p in item["api"]["positions"]] for item in report["agenda_items"]}
        self.assertEqual({top_id: found[top_id] for top_id in ("Einzelplan 15", "Tagesordnungspunkt 6", "Einzelplan 11", "Einzelplan 16")},
                         {"Einzelplan 15": ["662987", "662988", "124267"], "Tagesordnungspunkt 6": [],
                          "Einzelplan 11": ["662987", "662988", "124269"], "Einzelplan 16": ["662987", "662988", "124271"]})

    def test_the_closing_round_of_a_budget_is_a_budget_debate_too(self):
        top = {"top_id": "Schlussrunde", "top_source": "section", "heading": "",
               "page_range": {"start": {"page": 2605}, "end": {"page": 2629}}}
        records = [position("1", "Haushaltsgesetz 2014", 2605, 2630, abstract="Schlussrunde"),
                   position("2", "Haushaltsgesetz 2014", 2583, 2605, abstract="Epl 12 - Bundesministerium für Verkehr")]
        found = lambda item: [p["id"] for p in dip.api_fields(item, records, [], lambda _id: [])["positions"]]
        self.assertEqual(found(top), ["1"])
        # Another Einzelplan DIP puts on the same pages is another debate of the same law.
        records.append(position("3", "Haushaltsgesetz 2014", 2605, 2630, vorgang_id="V1", abstract="Epl 16 - Bundesministerium für Umwelt"))
        self.assertEqual(found(top), ["1"])
        self.assertEqual(found({**top, "top_source": None}), ["1"], "20/186: a section the XML parts itself")

    def test_a_second_replay_changes_nothing(self):
        report, split, numbers = self.replay_18_26()
        dip.reparse_report_xml(report, split, numbers)
        once = copy.deepcopy(report)
        dip.reparse_report_xml(report, split, {})
        self.assertEqual(report, once)

    def test_a_replay_without_the_dip_cache_is_made_good_once_the_cache_is_back(self):
        report, split, numbers = self.replay_18_26()
        dip.reparse_report_xml(report, split, {})
        self.assertEqual([[p["id"] for p in item["api"]["positions"]] for item in report["agenda_items"]], [[], ["2"], []])
        dip.reparse_report_xml(report, split, numbers)
        fresh, split, numbers = self.replay_18_26()
        dip.reparse_report_xml(fresh, split, numbers)
        self.assertEqual([item["api"] for item in report["agenda_items"]], [item["api"] for item in fresh["agenda_items"]])
        self.assertEqual([p["id"] for p in report["agenda_items"][2]["api"]["positions"]], ["3"])

    def test_a_vorgang_missing_from_the_dip_cache_keeps_the_drucksachen_the_report_held(self):
        report, split, _numbers = self.replay_18_26()
        paper = {"vorgang_id": "V2", "dokumentnummer": "18/976", "url": "u"}
        report["agenda_items"][0]["api"]["linked_drucksachen"] = [paper]
        report["warnings"] = ["andere Warnung", dip.NO_ACTIVITY_WARNING]
        dip.reparse_report_xml(report, split, {})
        self.assertEqual([item["api"]["linked_drucksachen"] for item in report["agenda_items"]], [[], [paper], []])
        self.assertEqual(report["validation_summary"]["tops_with_api_linked_drucksachen"], 1)
        # What the report warns of is stated for the items it has now, and any other warning stays.
        self.assertEqual(report["warnings"], [dip.NO_POSITION_WARNING, dip.NO_ACTIVITY_WARNING, "andere Warnung"])

    def test_two_new_items_of_one_label_are_told_apart_by_the_rede_that_opens_them(self):
        # As in 18/41 to 18/43 and 18/68 to 18/70, where every Einzelplan is "Tagesordnungspunkt II" or "I".
        same = [{**entry, "item": "Tagesordnungspunkt 13"} for entry in BORDERS_18_26]
        report = report_of(dip.parse_protocol_xml(source("18/26"), []))
        dip.reparse_report_xml(report, dip.parse_protocol_xml(source("18/26"), same[1:]))
        report["agenda_items"][1]["votes"] = [{"id": "x"}]
        for _run in range(2):
            dip.reparse_report_xml(report, dip.parse_protocol_xml(source("18/26"), same))
            self.assertEqual([(item["xml_speakers"][0]["rede_id"], len(item["votes"])) for item in report["agenda_items"][1:]],
                             [("ID1802609500", 0), ("ID1802610000", 1)])

    def test_a_replay_that_only_joins_a_debate_matches_the_dip_records_again(self):
        whole = dip.parse_protocol_xml(source("19/4"), [])
        page = next(speech["source_page"] for item in whole["agenda_items"] for speech in item["speeches"]
                    if speech["rede_id"] == "ID19401700")
        activity = {"id": "A1", "aktivitaetsart": "Rede", "fundstelle": {"seite": page["page"]}}
        mandate = position("1", "Fortsetzung der Beteiligung bewaffneter deutscher Streitkräfte zur Ausbildungsunterstützung",
                           page["page"])
        report = report_of(whole, [mandate], [activity])
        dip.reparse_report_xml(report, dip.parse_protocol_xml(source("19/4"), BORDERS_19_4), {})
        joined = report["agenda_items"][1]
        self.assertEqual((joined["top_id"], [p["id"] for p in joined["api"]["positions"]], joined["api"]["activities_count"]),
                         ("Tagesordnungspunkt 3", ["1"], 1))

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

    def items_on(self, *pages):
        """Items whose Reden stand on ``pages``: None for no Rede, a (first, last) pair, ("section", page) for a debate split off."""
        items = []
        for entry in pages:
            source_of, page = entry if entry and entry[0] == "section" else (None, entry)
            first, last = page if isinstance(page, tuple) else (page, page)
            items.append({"top_source": source_of, "heading": "30 Jahre Grünes Band", "drucksachen": [],
                          "page_range": {"start": first and {"page": first}, "end": last and {"page": last}}})
        dip.bracket_split_remainders(items)
        return items

    def on_item(self, item, *pages):
        return dip.api_fields(item, [position(str(pages), "30 Jahre Grünes Band", *pages)], [], lambda _id: [])["positions"] != []

    def test_the_pages_of_an_item_without_reden_run_from_the_rede_before_it_to_the_debate_split_off(self):
        # 19/143: the votes of Tagesordnungspunkte 26 and 27 on pp. 17898 to 17901, the last Rede before them on 17898.
        items = self.items_on((17890, 17898), None, None, ("section", 17902), None, (17905, 17906))
        self.assertEqual([self.on_item(item, 17900) for item in items], [False, True, True, False, False, False])
        self.assertEqual([self.on_item(items[2], page) for page in (17897, 17898, 17902, 17903)], [False, True, True, False])

    def test_the_final_vote_after_the_last_rede_belongs_to_the_debate_it_closes(self):
        # 18/36: the last Rede of Tagesordnungspunkt 12 begins on p. 3142, its 3. Beratung is on 3144, the debate split off begins on 3145.
        first, _split_off = self.items_on((3138, 3142), ("section", (3145, 3150)))
        self.assertTrue(self.on_item(first, 3144))
        self.assertTrue(self.on_item(first, 3145), "the vote on the page the next debate begins on")
        self.assertFalse(self.on_item(first, 3145, 3152), "the next debate itself")
        self.assertFalse(self.on_item(self.items_on((3138, 3142), (3145, 3150))[0], 3144), "no section was split")

    def test_an_item_left_without_reden_does_not_hold_the_position_of_the_budget_debate_split_off(self):
        # 18/51: nobody speaks to the budget bill on p. 4659, where the debate on Einzelplan 05 begins.
        law = "Haushaltsgesetz 2015"
        bill, _split_off = self.items_on(None, ("section", (4659, 4677)))
        records = [position("day", law, 4659, 4788, abstract="Rednerlisten und Beschlüsse s. Einzelpläne"),
                   position("debate", law, 4659, 4679, abstract="Epl 05 - Auswärtiges Amt")]
        found = lambda heading: [p["id"] for p in dip.api_fields({**bill, "heading": heading}, records, [], lambda _id: [])["positions"]]
        self.assertEqual(found(law), ["day"])
        self.assertEqual(found(f"{law} Einzelplan 05 Auswärtiges Amt"), ["day", "debate"], "an item that names the Einzelplan")

    def test_a_title_alone_does_not_claim_the_position_of_a_drucksache_another_item_prints(self):
        # 18/30: the pages of Tagesordnungspunkt 5 (Wahl der Kommission) reach back over Tagesordnungspunkt 8, which prints 18/1068.
        def found(printed_by_the_other, printed_by_the_item=()):
            page = lambda first, last: {"page_range": {"start": first and {"page": first}, "end": last and {"page": last}}}
            linked = lambda numbers: [{"dokumentnummer": number, "url": "https://dserver.bundestag.de/btd/x.pdf"} for number in numbers]
            items = [{"heading": "Verkehr", "drucksachen": [], **page(2470, 2479)},
                     {"heading": "Endlagersuche", "drucksachen": linked(printed_by_the_other), **page(None, None)},
                     {"heading": "Kommission Lagerung", "drucksachen": linked(printed_by_the_item), **page(None, None)},
                     {"heading": None, "drucksachen": [], "top_source": "section", **page(2483, 2490)}]
            dip.bracket_split_remainders(items)
            records = [position("616782", "Kommission Lagerung hoch radioaktiver Abfallstoffe", 2481)]
            return [index for index, item in enumerate(items, start=1)
                    if dip.api_fields(item, records, [], lambda _id: [{"dokumentnummer": "18/1068"}])["positions"]]
        self.assertEqual(found(["18/1068"]), [2])
        self.assertEqual(found(["18/1070"]), [3], "a Drucksache of another Vorgang")
        self.assertEqual(found(["18/1068"], ["18/1068"]), [2, 3], "both items print it")

    def test_a_debate_printed_before_the_pages_of_the_item_it_follows_leaves_that_item_its_own_page(self):
        # 18/33: the item before Tagesordnungspunkt 16 ends on p. 2853, the debate split off begins on 2826.
        _before, item, _split_off = self.items_on((2849, 2853), None, ("section", (2826, 2830)))
        self.assertEqual([self.on_item(item, page) for page in (2826, 2840, 2853)], [True, False, False])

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

    def test_the_shipped_list_gives_the_debates_of_the_fixtures_their_label(self):
        # A stale border stops a run; a wrong label would not.
        shipped = [entry for entries in reviewed_units.load().values() for entry in entries if entry["kind"] == "section"]
        labels = {(entry["sitting"], entry["rede_id"]): entry["item"] for entry in shipped}
        read = [*BORDERS_18_30, *BORDERS_18_26, *BORDERS_19_143, *BORDERS_19_4]
        self.assertEqual([labels[entry["sitting"], entry["rede_id"]] for entry in read], [entry["item"] for entry in read])
        for entry in shipped:
            # "Einzelplan I.7" (21/42) is a place in the agenda, not the number of a budget plan.
            if entry["item"].startswith("Einzelplan") and not entry["item"].startswith("Einzelplan I."):
                self.assertIn((entry["sitting"].split("/")[0], entry["item"].removeprefix("Einzelplan ")),
                              politikfelder.EINZELPLAN_TO_POLITIKFELDER, entry["sitting"])

    def test_the_shipped_list_gives_each_item_with_a_garbled_name_the_number_the_chair_calls(self):
        """docs/source-errors.md E33; read a second time from each chair's call, 2026-12-31."""
        shipped = {(entry["sitting"], entry["item"]) for entries in reviewed_units.load().values() for entry in entries
                   if entry["kind"] == "section" and "E33" in entry["reason"]}
        called = {"Tagesordnungspunkt": {"18/88": "4", "18/142": "1", "19/122": "27", "19/161": "32", "19/170": "15", "19/172": "1", "19/189": "24", "20/36": "3 5",
                                         "20/54": "25", "20/188": "7", "20/189": "32", "20/191": "7", "20/194": "8", "21/53": "6", "21/57": "11",
                                         "21/99": "13", "21/114": "6"},
                  "Zusatzpunkt": {"18/142": "2", "18/156": "5", "19/67": "1", "19/76": "1", "19/166": "13", "19/218": "34"},
                  "Einzelplan": {"21/42": "I.7"}}
        self.assertEqual(shipped, {(sitting, f"{kind} {number}") for kind, sittings in called.items()
                                   for sitting, numbers in sittings.items() for number in numbers.split()})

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
