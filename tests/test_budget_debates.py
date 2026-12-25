"""The debates on a budget and the positions DIP notes their Einzelpläne on, in every sitting (docs/plans/budget-debates.md).

Labels, headings, pages and notes are those of the sittings named; titles are shortened to "Haushaltsgesetz 2016".
"""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import _support
import build_site
import test_split_sections as split_sections
import test_vote_links as vote_link_tests
import validate_dip_protocol as dip
import vote_link_review
import vote_links

LAW, PLAN = "Haushaltsgesetz 2016", "Finanzplan des Bundes 2015 bis 2019"


def page(first, last):
    return {"start": first and {"page": first}, "end": last and {"page": last}}


def item(top_id, first, last, heading="", **fields):
    """A parsed Tagesordnungspunkt whose first and last Rede begin on these pages."""
    return {"top_id": top_id, "heading": heading, "drucksachen": [], "page_range": page(first, last), **fields}


def noted(number, note, first, last, vorgang_id="LAW", **fields):
    return {"id": number, "vorgang_id": vorgang_id, "titel": LAW, "vorgangstyp": "Gesetzgebung", "abstract": note,
            "vorgangsposition": "2. Beratung (Einzelpläne)",
            "fundstelle": {"anfangsseite": first, "endseite": last, "seite": first}, **fields}


def matched(top, positions):
    return [position["id"] for position in dip.api_fields(top, positions, [], lambda _id: [])["positions"]]


class NumberedDebateTests(unittest.TestCase):
    maxDiff = None

    def test_a_debate_has_the_position_dip_notes_its_einzelplan_on_however_the_number_is_written(self):
        records = [noted("4", "Epl 04 - Bundeskanzlerin und Bundeskanzleramt", 100, 140),
                   noted("5", "Epl 05 - Auswärtiges Amt", 140, 160), noted("12", "Epl 12: Bundesministerium für Verkehr", 160, 180)]
        for top, own in (
            (item("Einzelplan 04", 100, 139), "4"),
            (item("Einzelplan 4", 100, 139), "4"),  # 20/24
            (item("Einzelplan\xa005", 140, 159), "5"),  # 21/25
            (item("Tagesordnungspunkt I (Fortsetzung)", 140, 159, "Einzelplan 05 Auswärtiges Amt"), "5"),  # 18/69
            (item("Tagesordnungspunkt I (Fortsetzung)", 160, 179,
                  "a) Zweite Beratung des Entwurfs eines Gesetzes b) Finanzplan Einzelplan 12 Bundesministerium für Verkehr"), "12"),  # 18/71
            (item("Einzelplan I.17", 160, 179, "hier: Einzelplan 12 Bundesministerium für Verkehr"), "12"),  # 21/44
        ):
            with self.subTest(top["top_id"], heading=top["heading"]):
                self.assertEqual(matched(top, records), [own])

    def test_an_item_does_not_get_the_position_of_another_debate(self):
        records = [noted("1", "Epl 01 - Bundespräsident und Bundespräsidialamt", 100, 140), noted("5", "Epl 05 - Auswärtiges Amt", 140, 160),
                   noted("GO", "Geschäftsordnungsantrag der Fraktion der AfD auf Aussprache zum Epl 02 - Deutscher Bundestag", 100, 101),
                   noted("none", "", 100, 140)]
        for why, top in (
            ("the next debate begins on the page this one ends on", item("Einzelplan 04", 100, 140)),
            ("21/42: 1.7 is the number of the item, not an Einzelplan", item("Einzelplan 1.7", 100, 139, "hier: Einzelplan 17 Bildung")),
            ("20/68: DIP's note is on a motion", item("Einzelplan 02", 100, 101)),
            ("the Einzelplan was debated on other pages", item("Einzelplan 05", 200, 220)),
            ("18/138: nobody spoke to the item, so it has no pages", item("Einzelplan 01", None, None)),
            ("20/151: DIP notes no Einzelplan", item("Einzelplan 10", 100, 139)),
        ):
            with self.subTest(why):
                self.assertEqual(matched(top, records), [])


    def test_another_bill_beraten_over_the_same_pages_is_not_the_budget_for_the_day(self):
        # 18/41: the debate on this bill ends on page 3571, the one DIP notes the Einzelpläne 01 to 03 on.
        records = [noted("9", "Epl 09 - Bundesministerium für Wirtschaft", 100, 120), noted("day", "Rednerlisten s. Einzelpläne", 100, 180),
                   split_sections.position("other", "Lebensversicherungsreformgesetz", 100, 180, vorgang_id="OTHER")]
        self.assertEqual(matched(item("Einzelplan 09", 100, 119), records), ["9", "day"])


class JointDebateTests(unittest.TestCase):
    maxDiff = None

    def test_a_debate_on_two_einzelplaene_has_the_positions_of_both(self):
        # 19/44: the Reden stand under part b), "Einzelplan 20"; nobody speaks under part a), "Einzelplan 08".
        records = [noted("8", "Epl 08 - Bundesministerium der Finanzen (zusammenberaten mit Epl 20)", 100, 120),
                   noted("20", "Epl 20 - Bundesrechnungshof (zusammenberaten mit Epl 08, Rednerliste s. dort)", 100, 120),
                   noted("12", "Epl 12 - Bundesministerium für Verkehr und digitale Infrastruktur", 120, 140)]
        self.assertEqual(matched(item("Einzelplan 20", 100, 119), records), ["8", "20"])
        self.assertEqual(matched(item("Einzelplan 07, 19", 100, 119), records), [])

    def test_the_opening_debate_has_the_position_of_the_einbringung_and_of_every_einzelplan_debated_with_it(self):
        # 19/178 and 18/49: after the minister's speech.
        records = [noted("intro", "Einbringung Haushaltsgesetz 2021\r\nAllgemeine Finanzdebatte (einschl. Epl 08, 20, 32, 60)", 100, 130),
                   noted("8", "Epl 08 - Bundesministerium der Finanzen (zusammenberaten mit Allgemeiner Finanzdebatte, Rednerliste s. dort)", 100, 130),
                   noted("32", "Epl 32 - Bundesschuld (zusammenberaten mit Allgemeiner Finanzdebatte, Rednerliste s. dort)", 100, 130),
                   noted("12", "Epl 12 - Bundesministerium für Verkehr und digitale Infrastruktur", 130, 150)]
        for label in ("Einzelplan 08", "Allgemeine Finanzdebatte (einschließlich Einzelpläne 08, 20, 32 und 60)", "Allgemeine Finanzdebatte"):
            with self.subTest(label):
                self.assertEqual(matched(item(label, 108, 129), records), ["intro", "8", "32"])


class DebateWithoutAnEinzelplanTests(unittest.TestCase):
    maxDiff = None
    records = [noted("intro", "Einbringung Haushaltsgesetz 2016\r\nAllgemeine Finanzdebatte (einschl. Epl 08, 20, 32 und 60)", 100, 130),
               noted("12", "Epl 12 - Bundesministerium für Verkehr", 130, 150), noted("last", "Schlussrunde", 150, 170)]

    def test_the_opening_debate_and_the_last_round_are_known_by_dips_pages_where_the_item_names_the_law_alone(self):
        for why, top, own in (("18/119", item("Tagesordnungspunkt 1", 100, 129), "intro"),
                              ("18/28", item("Tagesordnungspunkt 1", 100, 128, "Erste Beratung des Entwurfs eines Haushaltsbegleitgesetzes 2014"), "intro"),
                              ("19/113", item("Tagesordnungspunkt 1", 150, 169, "Berichtigung"), "last"),
                              ("21/94", item("Tagesordnungspunkt 3", 150, 169), "last")):
            with self.subTest(why):
                self.assertEqual(matched(top, self.records), [own])

    def test_pages_alone_do_not_make_an_item_a_budget_debate(self):
        for why, top in (("it goes on after the debate", item("Tagesordnungspunkt 2", 150, 171)),
                         ("it began before it", item("Tagesordnungspunkt 2", 99, 129)),
                         ("one page can be the end of the debate before", item("Zusatzpunkt 1", 150, 150)),
                         ("nobody spoke to it", item("Tagesordnungspunkt 2", None, None)),
                         ("it names another Einzelplan", item("Einzelplan 05", 151, 169)),
                         ("DIP's note names an Einzelplan, the item none", item("Zusatzpunkt 1", 131, 149))):
            with self.subTest(why):
                self.assertEqual(matched(top, self.records), [])


class VoteTests(unittest.TestCase):
    """A budget debate holds the papers of the whole bill, so they do not say that a vote was taken there."""
    maxDiff = None
    papers = [{"vorgang_id": "LAW", "dokumentnummer": number, "herausgeber": "BT"} for number in ("21/500", "21/1061", "21/1064")]
    records = [noted("day", "Rednerlisten und Beschlüsse s. Einzelpläne", 2617, 2658), noted("6", "Epl 06 - Bundesministerium des Innern", 2617, 2636)]

    def linked(self, tops, vote):
        """The items the vote is linked to, over the items an online build makes of ``tops``."""
        items = [{"index": index, "top_id": top["top_id"], "heading": top["heading"], "page_range": top["page_range"],
                  "xml_speech_count": 1, "xml_drucksachen": top["drucksachen"], "called_drucksachen": [], "votes": [],
                  "api": dip.api_fields(top, self.records, [], lambda _id: self.papers)} for index, top in enumerate(tops)]
        (link,) = vote_links.top_links(items, [{"id": "961", **vote}]).values()
        return sorted(link.tops), link.step

    def test_the_final_vote_on_the_budget_stays_with_the_item_that_prints_its_papers(self):
        printed = lambda *numbers: [{"dokumentnummer": number} for number in numbers]
        debate = item("Einzelplan 06", 2617, 2636, drucksachen=printed("21/1061", "21/1064"))
        final = item("Tagesordnungspunkt II", 2658, 2677, "a) Zweite und dritte Beratung", drucksachen=printed("21/500", "21/1061", "21/1064"))
        vote = {"title": "Haushaltsgesetz 2016", "description": "Gesetzentwurf", "document_numbers": ["21/500", "21/1061", "21/1064"]}
        self.assertEqual(self.linked([debate, final], vote), ([1], "narrowed"))

    def test_the_title_of_the_budget_law_does_not_draw_a_vote_to_a_debate(self):
        vote = {"title": LAW, "description": "", "document_numbers": []}
        self.assertEqual(self.linked([item("Einzelplan 06", 2617, 2636), item("Tagesordnungspunkt I", 2657, 2657, LAW)], vote), ([1], "match"))


    def test_a_vote_goes_to_the_item_that_dealt_with_the_bill_or_the_finanzplan_beside_the_debate(self):
        debate = {"id": "6", "vorgang_id": "LAW", "titel": LAW, "budget_debate": True, "mitberaten": [{"id": "PLAN", "titel": PLAN}]}
        reading = {"id": "3", "vorgang_id": "LAW", "titel": LAW, "mitberaten": [{"id": "PLAN", "titel": PLAN}]}
        docs = [("21/500", "LAW"), ("21/501", "PLAN")]
        items = [vote_link_tests.top(1, "Einzelplan 06", docs=docs, positions=[debate]),
                 vote_link_tests.top(2, "Tagesordnungspunkt I", docs=docs, positions=[debate, reading])]
        for number, _vorgang in docs:
            with self.subTest(number):
                (link,) = vote_links.top_links(items, [vote_link_tests.full_vote("1", "Zusatzantrag", number)]).values()
                self.assertEqual(link.tops, {1: "drucksache_vorgang"})

    def test_a_sitting_cut_for_the_vote_link_fixture_gives_the_same_link(self):
        debate = {"id": "6", "vorgang_id": "LAW", "titel": LAW, "budget_debate": True, "mitberaten": []}
        items = [vote_link_tests.top(1, "Einzelplan 06", docs=[("21/500", "LAW")], positions=[debate]),
                 vote_link_tests.top(2, "Tagesordnungspunkt I", docs=[("21/500", "LAW")],
                                     positions=[{"id": "3", "vorgang_id": "LAW", "titel": LAW, "mitberaten": []}])]
        report = {"protocol": {"dokumentnummer": "21/25"}, "agenda_items": items,
                  "sitting_votes": [vote_link_tests.full_vote("1", "Zusatzantrag", "21/500")]}
        for sitting in (report, vote_link_review.fixture_sitting(report)):
            (link,) = vote_links.links(sitting, ()).values()
            self.assertEqual(link.tops, {1: "drucksache_vorgang"})


class OldReport(unittest.TestCase):
    """A report from before the rule, on the XML of 18/30 with its debates parted."""
    maxDiff = None

    def setUp(self):
        self.parsed = dip.parse_protocol_xml(split_sections.source("18/30"), [
            *split_sections.speakers("18/30"), *split_sections.BORDERS_18_30])
        together = {"mitberaten": [{"id": "PLAN", "titel": PLAN, "vorgangstyp": "Bericht"}]}
        self.records = [
            split_sections.position("election", "Wahl der Mitglieder der Kommission Lagerung hoch radioaktiver Abfallstoffe", 2483),
            split_sections.position("mission", "EUFOR RCA", 2527, 2535),
            noted("11", "Epl 11 - Bundesministerium für Arbeit und Soziales", 2535, 2560),
            noted("9", "Epl 09 - Bundesministerium für Wirtschaft und Energie", 2431, 2459),
            noted("day", "Rednerlisten und Beschlüsse s. Einzelpläne", 2431, 2580, **together)]
        self.report = split_sections.report_of(self.parsed, self.records)
        # What the online run had matched: the mission by a rule of its day, and one budget debate.
        held = {"Tagesordnungspunkt 6": ["mission"], "Einzelplan 11": ["11"]}
        for agenda_item in self.report["agenda_items"]:
            agenda_item["api"]["positions"] = [dip.compact_position(p) for p in self.records if p["id"] in held.get(agenda_item["top_id"], [])]
        self.papers = {"LAW": {"drucksachen": [{"vorgang_id": "LAW", "dokumentnummer": "18/700"}]},
                       "PLAN": {"drucksachen": [{"vorgang_id": "PLAN", "dokumentnummer": "17/14301"}]}}

    def found(self):
        return {agenda_item["top_id"]: ([p["id"] for p in agenda_item["api"]["positions"]],
                                        [d["dokumentnummer"] for d in agenda_item["api"]["linked_drucksachen"]])
                for agenda_item in self.report["agenda_items"] if agenda_item["api"]["positions"]}


class ReplayTests(OldReport):
    def test_a_replay_gives_the_budget_debates_their_positions_and_leaves_every_other_item_alone(self):
        before = copy.deepcopy(self.report["agenda_items"])
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        both = ["18/700", "17/14301"]
        self.assertEqual(self.found(), {"Einzelplan 09": (["9", "day"], both), "Tagesordnungspunkt 6": (["mission"], []),
                                        "Einzelplan 11": (["11", "day"], both)})
        # The election would match its item by title and page today; a replay does not look.
        others = lambda items: [i for i in items if i["top_id"] not in ("Einzelplan 09", "Einzelplan 11")]
        self.assertEqual(others(self.report["agenda_items"]), others(before))
        self.assertEqual(self.report["validation_summary"]["tops_with_api_positions"], 3)

    def test_a_debate_keeps_the_position_and_the_papers_it_held(self):
        motion = split_sections.position("motion", "Entschließungsantrag zur Arbeitsmarktpolitik", 2535, 2560)
        self.report["api_records"]["vorgangspositionen"].insert(3, motion)  # DIP lists it between "11" and "day"
        (debate,) = [i for i in self.report["agenda_items"] if i["top_id"] == "Einzelplan 11"]
        debate["api"]["positions"] = [dip.compact_position(motion)]
        debate["api"]["linked_drucksachen"] = [{"vorgang_id": "LAW", "dokumentnummer": "18/699"}]
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        self.assertEqual(self.found()["Einzelplan 11"], (["11", "motion", "day"], ["18/699", "17/14301"]))

    def test_the_replay_gives_a_debate_what_an_online_build_gives_it(self):
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        replayed = {i["index"]: i["api"] for i in self.report["agenda_items"]}
        for top in self.parsed["agenda_items"]:
            if top["top_id"] in ("Einzelplan 09", "Einzelplan 11"):
                online = dip.api_fields(top, self.records, [], lambda vorgang_id: self.papers[vorgang_id]["drucksachen"])
                self.assertEqual(replayed[top["index"]], online, top["top_id"])

    def test_a_second_replay_changes_nothing_and_a_later_one_adds_the_papers_missing_before(self):
        dip.reparse_report_xml(self.report, self.parsed, {})
        self.assertEqual(self.found()["Einzelplan 09"], (["9", "day"], []))
        once = copy.deepcopy(self.report)
        dip.reparse_report_xml(self.report, self.parsed, {})
        self.assertEqual(self.report, once)
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        self.assertEqual(self.found()["Einzelplan 09"], (["9", "day"], ["18/700", "17/14301"]))


class StaleReportTests(OldReport):
    """An online update re-reads only the cached reports that are stale."""

    def test_a_report_from_before_the_rule_is_stale_until_it_is_replayed(self):
        self.report["validation_summary"]["speech_kinds_version"] = build_site.speech_kinds.VERSION
        self.report = _support.stamp_reviewed(self.report)
        self.report["protocol"]["reviewed_digest"] = build_site.reviewed_units.sitting_digest("18/30")
        self.assertEqual(build_site.stale_causes(self.report), ("budget",))
        self.assertEqual(build_site.stale_clauses([{"report": self.report}]),
                         ["1 lack the DIP position of a budget debate (docs/plans/budget-debates.md) (18/30)"])
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        self.assertNotIn("budget", build_site.stale_causes(self.report))


    def test_a_report_whose_budget_positions_are_not_marked_is_stale(self):
        """Without the mark ``vote_links`` reads the papers of the bill as those of the debate."""
        dip.reparse_report_xml(self.report, self.parsed, self.papers)
        for agenda_item in self.report["agenda_items"]:
            for position in agenda_item["api"]["positions"]:
                position.pop("budget_debate", None)
        self.assertTrue(dip.lacks_budget_positions(self.report))


class PapersOfTheBillTests(OldReport):
    """The DIP cache holds no Vorgang of the newest Wahlperiode (``dip_cache.DipCache.save``)."""

    def sitting(self, day, *papers):
        """The cached report of another day of the same budget, as an online run left it with these papers."""
        records = [noted("other", "Epl 05 - Auswärtiges Amt", 10, 20)]
        api = dip.api_fields(item("Einzelplan 05", 10, 19), records, [], lambda _id: [{"vorgang_id": "LAW", "dokumentnummer": paper} for paper in papers])
        return {"report": {"protocol": {"dokumentnummer": "18/99", "datum": day}, "agenda_items": [{"api": api}], "api_records": {"vorgangspositionen": records}}}

    def replay(self, *others, cached=None):
        build_site.reviewed_units.use([*split_sections.speakers("18/30"), *split_sections.BORDERS_18_30])
        self.addCleanup(build_site.reviewed_units.use, _support.DEMO_ENTRIES)
        entry = {"report": self.report}
        with tempfile.TemporaryDirectory() as tmp:
            path = build_site.xml_cache_path(Path(tmp), "18/30")
            path.parent.mkdir(parents=True)
            path.write_text(split_sections.source("18/30"), encoding="utf-8")
            if cached:
                (Path(tmp) / "data" / "dip-vorgang-drucksachen-cache.json").write_text(json.dumps({"vorgaenge": cached}), encoding="utf-8")
            build_site.reparse_cached_xml(Path(tmp), [entry], profiles_from=[entry, *others])
        return self.found()["Einzelplan 09"][1]

    def test_the_newest_cached_sitting_that_holds_the_papers_gives_them(self):
        self.assertEqual(self.replay(self.sitting("2015-09-11", "18/1", "18/2"), self.sitting("2014-04-11", "18/1"),
                                     self.sitting("2015-11-27")), ["18/1", "18/2"])

    def test_the_papers_of_the_finanzplan_come_from_the_other_sitting_too(self):
        other = self.sitting("2015-09-11", "18/1")
        other["report"]["api_records"]["vorgangspositionen"][0]["mitberaten"] = [{"id": "PLAN", "titel": PLAN, "vorgangstyp": "Bericht"}]
        other["report"]["agenda_items"][0]["api"]["linked_drucksachen"] += [
            {"vorgang_id": "PLAN", "dokumentnummer": "17/14301"}, {"vorgang_id": "UNRELATED", "dokumentnummer": "18/9"}]
        self.assertEqual(self.replay(other), ["18/1", "17/14301"])

    def test_the_dip_cache_goes_before_another_sitting(self):
        self.assertEqual(self.replay(self.sitting("2015-09-11", "18/1"), cached=self.papers), ["18/700", "17/14301"])


if __name__ == "__main__":
    unittest.main()
