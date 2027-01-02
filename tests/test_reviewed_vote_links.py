"""The reviewed vote links: the file's refusals, whether an entry still holds,
and the release condition (docs/plans/vote-pr-c.md sections 4 and 5)."""

from __future__ import annotations

import collections
import copy
import json
import tempfile
import unittest
from pathlib import Path

import _support
import build_site
import data_export
import vote_links
import reviewed_vote_links as reviewed
from reviewed_vote_links import ReviewedVoteLinksError, Sitting


def raw(**fields) -> dict:
    entry = {"protocol": "21/45", "vote_id": "980", "top_id": "Tagesordnungspunkt II", "top_occurrence": 1,
             "heading_starts": "Dritte Beratung des von der Bundesregier", "page_start": 5000,
             "verdict": "right", "pattern": "-", "action": "none", "note": "", "evidence": "the chair calls it here",
             "reviewer": "agent pass 1", "source": "sheet 2026-11-21"}
    entry.update(fields)
    return entry


def sitting(links: set[tuple[str, int]], steps: dict[str, str] | None = None) -> Sitting:
    """21/45: TOP I (Haushaltsgesetz), TOP II (third reading), TOP I again (an Einzelplan)."""
    return Sitting("21/45", [("Tagesordnungspunkt I", "Zweite Beratung des Haushaltsgesetzes", 4900),
                             ("Tagesordnungspunkt II", "Dritte Beratung des von der Bundesregierung eingebrachten", 5000),
                             ("Tagesordnungspunkt I", "Einzelplan 04 Bundeskanzleramt", 4950)],
                   {"980", "981", "982"}, links, steps or {})


class FileTests(unittest.TestCase):
    def refused(self, data, message: str) -> None:
        with self.assertRaisesRegex(ReviewedVoteLinksError, message):
            reviewed.check(data)

    def test_a_well_formed_entry_loads_and_round_trips(self) -> None:
        [entry] = reviewed.check({"entries": [raw()]})
        self.assertEqual(entry.key, ("21/45", "980", "Tagesordnungspunkt II", 1))
        self.assertEqual(reviewed.parse(reviewed.dump([entry])), [entry])

    # Value: protects=every malformed entry stops the run with its position and field named (checklist class 9); fails_when=a wrong type, blank, over-long or unknown value is accepted or raises a traceback; why_new=the file is new in PR C; seam=none
    def test_malformed_entries_are_refused_by_name(self) -> None:
        cases = [
            ([], 'exactly one key, "entries"'),
            ({"entries": [raw(extra=1)]}, "exactly the keys"),
            ({"entries": [{k: v for k, v in raw().items() if k != "note"}]}, "exactly the keys"),
            ({"entries": [raw(protocol="21-45")]}, "not the canonical WP/NR"),
            ({"entries": [raw(protocol="21/045")]}, "not the canonical WP/NR"),
            ({"entries": [raw(protocol="21/0")]}, "not the canonical WP/NR"),
            ({"entries": [raw(protocol="01/5")]}, "not the canonical WP/NR"),
            ({"entries": [raw(protocol="٢١/٤٥")]}, "not the canonical WP/NR"),
            ({"entries": [raw(protocol=None)]}, "protocol must be a string"),
            ({"entries": [raw(vote_id="")]}, "vote_id must not be empty"),
            ({"entries": [raw(top_id=" TOP 1")]}, "leading, trailing or repeated whitespace"),
            ({"entries": [raw(top_occurrence=0)]}, "top_occurrence"),
            ({"entries": [raw(top_occurrence=True)]}, "top_occurrence"),
            ({"entries": [raw(top_occurrence="1")]}, "top_occurrence"),
            ({"entries": [raw(heading_starts="x" * 41)]}, "more than 40"),
            ({"entries": [raw(page_start="5000")]}, "page_start"),
            ({"entries": [raw(page_start=-1)]}, "page_start"),
            ({"entries": [raw(verdict="unsure")]}, "verdict 'unsure'"),
            ({"entries": [raw(pattern="E")]}, "pattern 'E'"),
            ({"entries": [raw(action="keep")]}, "action 'keep'"),
            ({"entries": [raw(verdict="wrong")]}, "a wrong link cannot have action none"),
            ({"entries": [raw(action="rule")]}, "a right link cannot have action rule"),
            ({"entries": [raw(verdict="wrong", action="flag", note="unsicher", source="sheet 2026-11-21")]}, "a wrong link cannot have action flag"),
            ({"entries": [raw(verdict="wrong", action="rule")]}, "needs a pattern A to D"),
            ({"entries": [raw(pattern="A")]}, "needs a pattern A to D, and only it"),
            ({"entries": [raw(verdict="wrong", action="drop", note="")]}, "note must not be empty"),
            ({"entries": [raw(action="flag", note="")]}, "note must not be empty"),
            ({"entries": [raw(action="drop", note="ein Einzelfall")]}, "a right link cannot have action drop"),
            ({"entries": [raw(verdict="wrong", pattern="D", action="drop", note="ein Einzelfall")]}, "needs a pattern A to D, and only it"),
            ({"entries": [raw(pattern="A", action="flag", note="unsicher")]}, "needs a pattern A to D, and only it"),
            ({"entries": [raw(verdict="wrong", action="drop", note="ein Einzelfall", source="plan vote-pr-c")]},
             "a drop entry needs the date of its review"),
            ({"entries": [raw(action="flag", note="unsicher", source="plan vote-pr-c")]}, "a flag entry needs the date of its review"),
            ({"entries": [raw(source="by hand")]}, "source"),
            ({"entries": [raw(evidence="x" * 4001)]}, "at most 4000"),
            ({"entries": [raw(), raw(evidence="again")]}, "listed twice"),
        ]
        for data, message in cases:
            with self.subTest(message=message):
                self.refused(data, message)

    # Value: protects=a repeated key inside an object, which json.loads would let the last one win, is refused with the file and key named (TODOS item 21); fails_when=parse accepts a duplicate key; why_new=item 21; seam=none
    def test_a_repeated_json_key_is_refused_by_name(self) -> None:
        good = json.dumps(raw())
        twice = good[:-1] + ', "verdict": "wrong"}'
        for text, message in (
            ('{"entries": [' + twice + "]}", r"repeats the key 'verdict'.*21/45 vote 980"),
            ('{"entries": [], "entries": []}', r"repeats the key 'entries'"),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(ReviewedVoteLinksError, message):
                    reviewed.parse(text, "x.json")

    # Value: protects=a drop and a flag load as acting entries with their review date (vote PR C2); fails_when=the loader still refuses them or loses the date the vote page names; why_new=C2 lets one-off entries act; seam=none
    def test_drop_and_flag_entries_load_with_their_review_date(self) -> None:
        drop, flag = reviewed.check({"entries": [
            raw(verdict="wrong", action="drop", note="gehört zu TOP I"),
            raw(vote_id="981", action="flag", note="Aufruf unklar", source="sheet 2026-11-30")]})
        self.assertEqual((drop.action, drop.reviewed_on), ("drop", "2026-11-21"))
        self.assertEqual((flag.action, flag.reviewed_on), ("flag", "2026-11-30"))
        self.assertEqual(reviewed.parse(reviewed.dump([drop, flag])), [drop, flag])

    def test_a_missing_or_unreadable_file_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ReviewedVoteLinksError, "is missing; it is checked in"):
                reviewed.load(Path(tmp) / "reviewed_vote_links.json")
            broken = Path(tmp) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ReviewedVoteLinksError, "not valid JSON"):
                reviewed.load(broken)
            deep = Path(tmp) / "deep.json"
            deep.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
            with self.assertRaisesRegex(ReviewedVoteLinksError, "not valid JSON|exactly one key"):
                reviewed.load(deep)

    def test_the_shipped_file_holds_the_review(self) -> None:
        entries = reviewed.load()
        self.assertEqual(len(entries), 476)
        self.assertEqual(collections.Counter((e.verdict, e.pattern) for e in entries),
                         {("right", "-"): 420, ("wrong", "-"): 1, ("wrong", "A"): 46, ("wrong", "B"): 2, ("wrong", "C"): 2, ("wrong", "D"): 5})
        self.assertEqual(collections.Counter(e.source for e in entries), {"sheet 2026-11-21": 408, "sheet 2026-12-17": 8, "sheet 2026-12-23": 32, "sheet 2026-12-31": 1, "plan vote-pr-c": 20,
                                                                    "source-errors E23": 2, "source-errors E24": 1, "source-errors E25": 4})
        self.assertEqual(reviewed.load(), reviewed.parse(reviewed.dump(entries)))


class ProblemsTests(unittest.TestCase):
    def entry(self, **fields):
        return reviewed.check({"entries": [raw(**fields)]})[0]

    def test_a_holding_entry_has_no_problem(self) -> None:
        self.assertEqual(reviewed.problems([self.entry()], sitting({("980", 1)})), [])
        wrong = self.entry(verdict="wrong", pattern="A", action="rule", top_id="Tagesordnungspunkt I", top_occurrence=2,
                           heading_starts="Einzelplan 04 Bundeskanzleramt", page_start=4950)
        self.assertEqual(reviewed.problems([wrong], sitting({("980", 1)})), [])

    def test_each_way_an_entry_stops_holding_is_named(self) -> None:
        made = sitting({("980", 1), ("980", 2)})
        cases = [
            (self.entry(), sitting(set()), "the rule no longer makes the link"),
            (self.entry(verdict="wrong", pattern="A", action="rule", top_id="Tagesordnungspunkt I", top_occurrence=2,
                        heading_starts="Einzelplan 04 Bundeskanzleramt", page_start=4950), made, "reviewed wrong, but the rule makes the link"),
            (self.entry(vote_id="999"), made, "holds no vote 999"),
            (self.entry(top_occurrence=2), made, "holds no such TOP"),
            (self.entry(heading_starts="Zweite Beratung"), made, "the TOP's heading starts 'Dritte Beratung des von der Bundesregier', not 'Zweite Beratung'"),
            (self.entry(page_start=5001), made, "starts on page 5000, not 5001"),
        ]
        for entry, state, message in cases:
            with self.subTest(message=message):
                [problem] = reviewed.problems([entry], state)
                self.assertIn(message, problem)

    # Value: protects=a drop holds where its link is gone and the store keeps its record, a flag where the link stays with the entry's note (plan section 4 table); fails_when=problems reads a drop or flag by its verdict alone; why_new=vote PR C2; seam=none
    def test_a_holding_drop_and_flag_have_no_problem(self) -> None:
        key = ("21/45", "980", "Tagesordnungspunkt II", 1)
        drop = self.entry(verdict="wrong", action="drop", note="gehört nicht dazu")
        dropped = sitting(set())
        dropped.reviews = {key: ("drop", "gehört nicht dazu", "2026-11-21")}
        self.assertEqual(reviewed.problems([drop], dropped), [])
        flag = self.entry(action="flag", note="Aufruf unklar")
        flagged = sitting({("980", 1)})
        flagged.notes = {("980", 1): "Aufruf unklar"}
        flagged.reviews = {key: ("flag", "Aufruf unklar", "2026-11-21")}
        self.assertEqual(reviewed.problems([flag], flagged), [])
        right_flag = self.entry(action="flag", note="Aufruf unklar")
        self.assertEqual(reviewed.problems([right_flag], flagged), [])

    # Value: protects=an entry for a headingless section pins it: a section that gained a heading, or an entry holding only a shorter prefix, is named (TODOS item 20); fails_when=problems compares the heading as a prefix, so "" matches every heading; why_new=item 20; seam=none
    def test_an_entry_of_a_headingless_section_notices_a_heading(self) -> None:
        headingless = Sitting("21/45", [("Zusatzpunkt 1", "", None)], {"980"}, {("980", 0)})
        entry = self.entry(top_id="Zusatzpunkt 1", heading_starts="", page_start=None)
        self.assertEqual(reviewed.problems([entry], headingless), [])
        gained = Sitting("21/45", [("Zusatzpunkt 1", "Aktuelle Stunde", None)], {"980"}, {("980", 0)})
        [problem] = reviewed.problems([entry], gained)
        self.assertIn("the TOP's heading starts 'Aktuelle Stunde', not ''", problem)
        shorter = self.entry(heading_starts="Dritte Beratung")
        [problem] = reviewed.problems([shorter], sitting({("980", 1)}))
        self.assertIn("the TOP's heading starts 'Dritte Beratung des von der Bundesregier', not 'Dritte Beratung'", problem)

    # Value: protects=a blank item_index in an export raises a ValueError naming the item, not a TypeError from the sort (TODOS items 21, 38); fails_when=the sort compares None; why_new=items 21, 38; seam=none
    def test_a_blank_item_index_is_a_value_error_naming_the_item(self) -> None:
        for blank in ("", None):
            with self.subTest(blank=blank):
                with self.assertRaisesRegex(ValueError, "agenda item a has no item_index"):
                    reviewed.sittings_of_rows([("p1", "21/45")], [("a", "p1", blank, "Tagesordnungspunkt I", "Zweite Beratung", "4900"),
                                                                ("b", "p1", "1", "Tagesordnungspunkt II", "Dritte", "5000")], [], [], [], [], [])

    # Value: protects=a stale drop or flag in the store fails the store gate and the release like a stale verdict (plan section 4: "the store gate and the release refuse for any entry"); fails_when=a made dropped link, a lost or re-noted flag, or a review the file no longer names passes; why_new=vote PR C2; seam=none
    def test_each_way_a_drop_or_flag_stops_holding_is_named(self) -> None:
        key = ("21/45", "980", "Tagesordnungspunkt II", 1)
        drop = self.entry(verdict="wrong", action="drop", note="gehört nicht dazu")
        flag = self.entry(action="flag", note="Aufruf unklar")

        def state(links, notes=None, reviews=None):
            made = sitting(links)
            made.notes, made.reviews = notes or {}, reviews or {}
            return made

        cases = [
            ([drop], state({("980", 1)}, reviews={key: ("drop", "gehört nicht dazu", "2026-11-21")}), "dropped, but the link is made"),
            ([drop], state(set()), "holds no record of the drop"),
            ([flag], state(set(), reviews={key: ("flag", "Aufruf unklar", "2026-11-21")}), "flagged, but the link is not made"),
            ([flag], state({("980", 1)}, {("980", 1): "anders"}, {key: ("flag", "Aufruf unklar", "2026-11-21")}), "carries the note 'anders'"),
            ([flag], state({("980", 1)}, {("980", 1): "Aufruf unklar"}), "holds no record of the flag"),
            ([], state(set(), reviews={key: ("drop", "gehört nicht dazu", "2026-11-21")}), "no acting entry of the file names it"),
            ([drop], state(set(), reviews={key: ("drop", "gehört nicht dazu", "2026-11-20")}), "record of the drop with the entry's note and date"),
            ([flag], state({("980", 1)}, {("980", 1): "Aufruf unklar"}, {key: ("flag", "Aufruf unklar", "2026-11-20")}), "record of the flag with the entry's note and date"),
            ([], state({("980", 1)}, {("980", 1): "Aufruf unklar"}), "no acting entry of the file names it"),
            ([self.entry()], state({("980", 1)}, {("980", 1): "Aufruf unklar"}), "no acting entry of the file names it"),
        ]
        for entries, made, message in cases:
            with self.subTest(message=message):
                found = reviewed.problems(entries, made)
                self.assertEqual(len(found), 1, found)
                self.assertIn(message, found[0])

    def test_store_rows_carry_the_notes_and_the_review_records(self) -> None:
        sittings = reviewed.sittings_of_rows(
            [("p1", "21/45")],
            [("a", "p1", "0", "Tagesordnungspunkt I", "Zweite Beratung", "4900"),
             ("b", "p1", "1", "Tagesordnungspunkt II", "Dritte Beratung", "5000")],
            [("980", "p1", "match"), ("981", "p1", "none")],
            [("b", "980", "Aufruf unklar"), ("a", "980", "")],
            [("980", "21/45", "Tagesordnungspunkt II", "1", "flag", "Aufruf unklar", "2026-11-22"),
             ("981", "21/45", "Tagesordnungspunkt I", "1", "drop", "gehört nicht dazu", "2026-11-21")], [], [])
        made = sittings["21/45"]
        self.assertEqual(made.notes, {("980", 1): "Aufruf unklar"})
        self.assertEqual(made.reviews, {("21/45", "980", "Tagesordnungspunkt II", 1): ("flag", "Aufruf unklar", "2026-11-22"),
                                        ("21/45", "981", "Tagesordnungspunkt I", 1): ("drop", "gehört nicht dazu", "2026-11-21")})

    def test_an_entry_of_another_sitting_is_not_checked_here(self) -> None:
        self.assertEqual(reviewed.problems([self.entry(protocol="21/44")], sitting(set())), [])


class GateTests(unittest.TestCase):
    """The release condition (section 5): every contested vote's links reviewed right."""

    def entries(self, *fields: dict):
        return reviewed.check({"entries": [raw(**f) for f in fields]})

    # Value: protects=a vote a later step decided, or one linked to two TOPs, cannot be released without a reviewed entry for each link; fails_when=the gate keys on two or more TOPs only (decision 6 as first written) or skips a step; why_new=owner decision of 2026-11-21 (plan section 13); seam=none
    def test_an_unreviewed_contested_vote_is_refused_for_each_step_and_two_links(self) -> None:
        for step in ("call", "einzelplan", "narrowed"):
            with self.subTest(step=step):
                result = reviewed.gate([], {"21/45": sitting({("981", 1)}, {"981": step})})
                self.assertEqual(result["refusals"], [f"21/45 vote 981 Tagesordnungspunkt II #1: contested link ({step}, 1 TOP(s)) has no reviewed entry"])
                self.assertEqual(result["contested"], 1)
        two = reviewed.gate([], {"21/45": sitting({("981", 0), ("981", 1)}, {"981": "match"})})
        self.assertEqual(len(two["refusals"]), 2)
        plain = reviewed.gate([], {"21/45": sitting({("982", 0)}, {"982": "match"})})
        self.assertEqual((plain["refusals"], plain["contested"]), ([], 0))

    # Value: protects=the sentence of DATA.md that every link only a printed, unlinked Drucksache number makes was reviewed one by one; fails_when=a heading read anew links a vote by such a number and the release goes out without an entry; why_new=TODOS item 55, the gate asked only for later steps and several TOPs; seam=sittings_of_rows and gate
    def test_a_link_only_a_printed_number_makes_needs_an_entry(self) -> None:
        def refusals(*documents, top: str = "Tagesordnungspunkt 7", heading: str = "Beratung des Antrags", entries=()) -> list[str]:
            sittings = reviewed.sittings_of_rows(
                [("p1", "21/45")], [("a", "p1", "0", top, heading, "4900")], [("980", "p1", "match")], [("a", "980", "")], [],
                [("a", *document) for document in documents], [("980", "BT-21/10"), ("980", "BT-21/11")])
            result = reviewed.gate(entries, sittings)
            self.assertEqual(result["contested"], 1 if result["refusals"] or entries else 0)
            return result["refusals"]

        printed, linked, dip = ("BT-21/10", "xml", ""), ("BT-21/11", "xml", "https://dserver.bundestag.de/btd/21/000/2100011.pdf"), ("BT-21/10", "api", "https://x")
        refused = ["21/45 vote 980 Tagesordnungspunkt 7 #1: link on a printed Drucksache number alone has no reviewed entry"]
        self.assertEqual(refusals(printed), refused)
        self.assertEqual(refusals(printed, ("BT-21/99", "api", "https://x"), ("BT-21/98", "xml", "https://x")), refused, "papers the vote does not name prove nothing")
        self.assertEqual(refusals(printed, linked), [])
        self.assertEqual(refusals(printed, dip), [])
        self.assertEqual(refusals(), [], "a link by title")
        # In a budget debate the rule passes over the papers DIP lists for the whole day (20/42, vote 779).
        for place in ({"top": "Einzelplan 11"}, {"heading": "a) hier: Einzelplan 04 Bundeskanzler und Bundeskanzleramt"},
                      {"heading": "Beratung der Einzelpläne 04 und 05"}):
            with self.subTest(place):
                self.assertEqual(len(refusals(printed, dip, **place)), 1)
        entry = self.entries({"top_id": "Tagesordnungspunkt 7", "heading_starts": "Beratung des Antrags", "page_start": 4900})
        self.assertEqual(refusals(printed, entries=entry), [])

    # Value: protects=the refusal says why a link needs its entry; fails_when=_settled_by_a_printed_number drops one of its conditions; why_new=TODOS item 57; seam=gate
    def test_a_printed_number_is_named_only_where_it_alone_asks_for_the_entry(self) -> None:
        def refusals(links: set, step: str) -> list[str]:
            made = sitting(links, {"980": step})
            made.printed_only = set(links)
            return reviewed.gate([], {"21/45": made})["refusals"]

        where = "21/45 vote 980 Tagesordnungspunkt II #1: "
        self.assertEqual(refusals({("980", 1)}, "match"), [where + "link on a printed Drucksache number alone has no reviewed entry"])
        self.assertEqual(refusals({("980", 1)}, "einzelplan"), [where + "contested link (einzelplan, 1 TOP(s)) has no reviewed entry"])
        self.assertEqual(refusals({("980", 0), ("980", 1)}, "match"),
                         ["21/45 vote 980 Tagesordnungspunkt I #1: contested link (match, 2 TOP(s)) has no reviewed entry",
                          where + "contested link (match, 2 TOP(s)) has no reviewed entry"])

    def test_a_reviewed_contested_vote_passes_and_a_wrong_or_stale_entry_is_refused(self) -> None:
        state = {"21/45": sitting({("980", 1)}, {"980": "narrowed"})}
        self.assertEqual(reviewed.gate(self.entries({}), state)["refusals"], [])
        wrong_made = self.entries({"verdict": "wrong", "pattern": "A", "action": "rule"})
        refusals = reviewed.gate(wrong_made, state)["refusals"]
        self.assertIn("21/45 vote 980 Tagesordnungspunkt II #1: contested link is reviewed wrong", refusals)
        self.assertIn("21/45 vote 980 Tagesordnungspunkt II #1: reviewed wrong, but the rule makes the link", refusals)
        moved_page = reviewed.gate(self.entries({"page_start": 4999}), state)["refusals"]
        self.assertEqual(moved_page, ["21/45 vote 980 Tagesordnungspunkt II #1: the TOP starts on page 5000, not 4999"])
        # A plain vote's stale entry refuses too: the release ships no broken review.
        plain = {"21/45": sitting(set(), {"980": "none"})}
        self.assertEqual(reviewed.gate(self.entries({}), plain)["refusals"],
                         ["21/45 vote 980 Tagesordnungspunkt II #1: reviewed right, but the rule no longer makes the link"])

    # Value: protects=a contested link reviewed as unsure (flag) may be released with its note, and a dropped link leaves nothing to gate (decision 2); fails_when=the gate refuses a flagged link or a holding drop; why_new=vote PR C2; seam=none
    def test_a_flagged_contested_link_and_a_holding_drop_pass(self) -> None:
        key = ("21/45", "980", "Tagesordnungspunkt II", 1)
        flagged = sitting({("980", 1)}, {"980": "narrowed"})
        flagged.notes, flagged.reviews = {("980", 1): "unsicher"}, {key: ("flag", "unsicher", "2026-11-21")}
        result = reviewed.gate(self.entries({"action": "flag", "note": "unsicher"}), {"21/45": flagged})
        self.assertEqual((result["refusals"], result["contested"]), ([], 1))
        dropped = sitting(set(), {"980": "none"})
        dropped.reviews = {key: ("drop", "nicht dazu", "2026-11-21")}
        result = reviewed.gate(self.entries({"verdict": "wrong", "action": "drop", "note": "nicht dazu"}), {"21/45": dropped})
        self.assertEqual((result["refusals"], result["contested"]), ([], 0))

    # Value: protects=a drop on one of a vote's two TOPs leaves the other link gated, so a drop entry cannot stand in for the review of the link the vote keeps; fails_when=contested() counts only the links left after the drops (TODOS item 41 of vote PR C2); why_new=code review of vote PR C2; seam=none
    def test_a_drop_on_one_of_two_tops_leaves_the_other_link_gated(self) -> None:
        drop = {"top_id": "Tagesordnungspunkt I", "heading_starts": "Zweite Beratung des Haushaltsgesetzes", "page_start": 4900,
                "verdict": "wrong", "action": "drop", "note": "nicht dazu"}
        kept = sitting({("980", 1)}, {"980": "match"})
        kept.reviews = {("21/45", "980", "Tagesordnungspunkt I", 1): ("drop", "nicht dazu", "2026-11-21")}
        result = reviewed.gate(self.entries(drop), {"21/45": kept})
        self.assertEqual(result["refusals"],
                         ["21/45 vote 980 Tagesordnungspunkt II #1: contested link (match, 1 TOP(s)) has no reviewed entry"])
        self.assertEqual(result["contested"], 1)
        result = reviewed.gate(self.entries(drop, {}), {"21/45": kept})
        self.assertEqual((result["refusals"], result["contested"]), ([], 1))

    # Value: protects=an entry for another TOP, another occurrence of the same TOP id or another vote never satisfies a contested link (TODOS item 22); fails_when=by_link leaves the TOP id, the occurrence or the vote out of its key; why_new=item 22; seam=none
    def test_an_entry_of_another_top_occurrence_or_vote_does_not_review_the_link(self) -> None:
        # Vote 980 sits on TOP II (position 1); the contested key is (21/45, 980, TOP II, 1).
        missing = "21/45 vote 980 Tagesordnungspunkt II #1: contested link (narrowed, 1 TOP(s)) has no reviewed entry"
        state = {"21/45": sitting({("980", 1)}, {"980": "narrowed"})}
        other_top = {"top_id": "Tagesordnungspunkt I", "heading_starts": "Zweite Beratung des Haushaltsgesetzes", "page_start": 4900,
                     "verdict": "wrong", "pattern": "A", "action": "rule"}
        other_vote = {"vote_id": "981", "verdict": "wrong", "pattern": "A", "action": "rule",
                      "heading_starts": "Dritte Beratung des von der Bundesregier"}
        for name, fields in (("TOP", other_top), ("vote", other_vote)):
            with self.subTest(name=name):
                refusals = reviewed.gate(self.entries(fields), state)["refusals"]
                self.assertEqual(refusals, [missing])
        # The same TOP id twice: the review of TOP I #2 does not cover the contested link on TOP I #1.
        occurrence = {"top_id": "Tagesordnungspunkt I", "top_occurrence": 2, "heading_starts": "Einzelplan 04 Bundeskanzleramt",
                      "page_start": 4950, "verdict": "wrong", "pattern": "A", "action": "rule"}
        first = {"21/45": sitting({("980", 0)}, {"980": "narrowed"})}
        self.assertEqual(reviewed.gate(self.entries(occurrence), first)["refusals"],
                         ["21/45 vote 980 Tagesordnungspunkt I #1: contested link (narrowed, 1 TOP(s)) has no reviewed entry"])

    # Value: protects=a vote on two TOPs with a right entry for one and a wrong entry for the other is refused for the second link, whatever the file order; fails_when=by_link keys on (protocol, vote_id) so the last entry decides both links; why_new=item 22; seam=none
    def test_a_wrong_entry_on_the_second_top_of_a_contested_vote_is_refused(self) -> None:
        state = {"21/45": sitting({("980", 0), ("980", 1)}, {"980": "match"})}
        wrong_first = {"top_id": "Tagesordnungspunkt I", "heading_starts": "Zweite Beratung des Haushaltsgesetzes", "page_start": 4900,
                       "verdict": "wrong", "pattern": "A", "action": "rule"}
        right_last = {}
        refusals = reviewed.gate(self.entries(wrong_first, right_last), state)["refusals"]
        self.assertIn("21/45 vote 980 Tagesordnungspunkt I #1: contested link is reviewed wrong", refusals)
        self.assertNotIn("21/45 vote 980 Tagesordnungspunkt II #1: contested link is reviewed wrong", refusals)

    def test_entries_of_sittings_outside_the_store_are_skipped_and_counted(self) -> None:
        result = reviewed.gate(self.entries({}, {"protocol": "18/1"}), {"21/45": sitting({("980", 1)})})
        self.assertEqual((result["reviewed"], result["skipped"], result["refusals"]), (1, 1, []))




class ApplyTests(unittest.TestCase):
    """``apply`` on a vote the rule links to two TOPs of a synthetic sitting."""

    ITEMS = [{"top_id": "Tagesordnungspunkt I", "heading": "Zweite Beratung des Haushaltsgesetzes", "page_range": {"start": {"page": 4900}}},
             {"top_id": "Tagesordnungspunkt II", "heading": "Dritte Beratung des von der Bundesregierung eingebrachten",
              "page_range": {"start": {"page": 5000}}}]

    def entry(self, position: int, **fields) -> reviewed.Entry:
        item = self.ITEMS[position]
        base = {"top_id": item["top_id"], "heading_starts": item["heading"][:40], "page_start": item["page_range"]["start"]["page"],
                "verdict": "wrong", "action": "drop", "note": "gehört nicht dazu"}
        return reviewed.check({"entries": [raw(**{**base, **fields})]})[0]

    def placed(self, step: str = "match") -> dict:
        import vote_links
        return {"980": vote_links.TopLink({0: "title", 1: "title"}, step)}

    # Value: protects=a drop removes only its own TOP; a vote left a TOP keeps the rule's deciding step, one left none falls to step none; fails_when=apply resets the step or drops every TOP of the vote; why_new=oracle tests drop a vote's only TOP; seam=none; no_claim=real sittings (synthetic items)
    def test_a_drop_on_one_of_two_tops_keeps_the_other_link_and_its_step(self) -> None:
        first, second = self.entry(0), self.entry(1)
        links, applied = reviewed.apply("21/45", self.ITEMS, self.placed("narrowed"), [first])
        self.assertEqual((links["980"].tops, links["980"].step), ({1: "title"}, "narrowed"))
        self.assertEqual([(r.entry, r.position) for r in applied], [(first, 0)])
        links, applied = reviewed.apply("21/45", self.ITEMS, self.placed("narrowed"), [first, second])
        self.assertEqual((links["980"].tops, links["980"].step), ({}, "none"))
        self.assertEqual([r.position for r in applied], [0, 1])

    # Value: protects=a drop whose section gained a heading since the review is refused, not applied to a section it never saw (TODOS item 20); fails_when=apply compares the heading as a prefix; why_new=item 20; seam=none
    def test_a_drop_whose_section_gained_a_heading_stops_the_run(self) -> None:
        pinned_headingless = self.entry(0, heading_starts="")
        with self.assertRaisesRegex(ReviewedVoteLinksError, "the TOP's heading starts 'Zweite Beratung des Haushaltsgesetzes', not ''"):
            reviewed.apply("21/45", self.ITEMS, self.placed(), [pinned_headingless])

    # Value: protects=the caller's links are not mutated and entries of another sitting apply to nothing; fails_when=apply edits placed in place or reads another sitting's entry; why_new=no other test passes placed twice; seam=none; no_claim=real sittings (synthetic items)
    def test_apply_leaves_its_input_alone_and_skips_other_sittings(self) -> None:
        placed = self.placed()
        reviewed.apply("21/45", self.ITEMS, placed, [self.entry(0)])
        self.assertEqual(placed, self.placed())
        self.assertEqual(reviewed.apply("21/45", self.ITEMS, placed, [self.entry(0, protocol="21/44")]), (placed, []))


class StaleReportTests(unittest.TestCase):
    """An acting entry on a link only a printed number makes, met by a report from before those were read."""

    # Value: protects=a verdict on a link only the new parse makes does not stop the run that would re-parse the report; fails_when=load_existing_detail_entries applies the entries strictly to a report stale for "votes"; why_new=the loader places votes before the re-parse; seam=load_existing_detail_entries, reparse_cached_xml
    def test_a_drop_on_a_link_the_stale_report_lacks_acts_after_the_reparse(self) -> None:
        import test_vote_links as parity

        case = parity.OnlineReplayParityTests()
        entry = raw(protocol="20/999", vote_id="1", top_id="Zusatzpunkt 3", heading_starts="Beratung des Antrags", page_start=None,
                    verdict="wrong", action="drop", note="nicht dazu")
        entries = reviewed.check({"entries": [entry]})
        old = _support.stamp_reviewed(case.before_the_change("20/777"))
        current = copy.deepcopy(old)
        current["validation_summary"]["vote_inputs_version"] = vote_links.INPUTS_VERSION

        def load(report: dict) -> dict:
            with tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                (data / "plenarprotokoll-20-999.json").write_text(json.dumps(report), encoding="utf-8")
                [loaded] = build_site.load_existing_detail_entries(Path(tmp), [{"dokumentnummer": "20/999"}])
            return loaded["report"]

        with reviewed.using(entries):
            loaded = load(old)
            self.assertEqual([vote["id"] for vote in loaded["sitting_votes"]], ["1"])
            replayed = case.replay(loaded)
            links, reviews = vote_links.reviewed_links(replayed)
            self.assertEqual((links["1"], [review.entry.key for review in reviews]), (({}, "none"), [entries[0].key]))
            self.assertEqual(replayed["api_records"]["unmatched_roll_call_vote_ids"], ["1"])
            with self.assertRaisesRegex(ReviewedVoteLinksError, "the rule does not make this link"):
                load(current)
        with reviewed.using([]):
            self.assertEqual(vote_links.links(replayed)["1"], ({2: "drucksache_xml"}, "match"))

    # Value: protects=a stale report without a cached XML is refused with the command that fetches it, not with "delete the entry"; fails_when=the no-XML branch of reparse_cached_xml applies the entries strictly; why_new=sibling path of the loader; seam=reparse_cached_xml
    def test_a_stale_report_without_xml_is_refused_for_its_xml(self) -> None:
        import test_vote_links as parity

        entry = raw(protocol="20/999", vote_id="1", top_id="Zusatzpunkt 3", heading_starts="Beratung des Antrags", page_start=None,
                    verdict="wrong", action="drop", note="nicht dazu")
        old = [{"report": _support.stamp_reviewed(parity.OnlineReplayParityTests().before_the_change("20/777"))}]
        with reviewed.using(reviewed.check({"entries": [entry]})), tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build_site.reparse_cached_xml(Path(tmp), old), 0)
            with self.assertRaisesRegex(build_site.CachedReportError, "no cached XML"):
                build_site.require_parsed_reports(old)


class ReviewParagraphTests(unittest.TestCase):
    """What DATA.md says about who reviewed the links must match the entries."""

    def test_the_paragraph_names_the_agent_readers_not_a_hand_review(self) -> None:
        import data_export

        entries = reviewed.load()
        # The sheet's verdicts were read by agents (vote-links-review-summary.md, "Outcome of passes 1 and 2").
        self.assertTrue(all("Sonnet" in entry.reviewer for entry in entries if entry.source == "sheet 2026-11-21"))
        text = data_export.vote_link_review_paragraph(entries)
        self.assertNotIn("von Hand", text)
        self.assertIn("KI-Agenten", text)

    # Value: protects=DATA.md states the sample's size, verdicts and reader as they were and the links reviewed for later sittings apart; fails_when=a later batch is counted into the Sonnet sample; why_new=the 2026-12-17 batch made it say 416 sampled links; seam=none
    def test_the_paragraph_keeps_later_sittings_out_of_the_sample(self) -> None:
        import data_export

        later = [entry for entry in reviewed.load()
                 if entry.source not in ("sheet 2026-11-21", "plan vote-pr-c", "sheet 2026-12-23")]
        self.assertTrue(all(entry.reviewer.startswith("Claude Opus") for entry in later))
        text = data_export.vote_link_review_paragraph(reviewed.load())
        self.assertIn("408 Verknüpfungen einer Stichprobe", text)
        self.assertIn("gelesen von KI-Agenten (Claude Sonnet): 356 richtig, 52 falsch.", text)
        self.assertIn("(A 43, B 2, C 2, D 5;", text)
        self.assertIn("Für später hinzugekommene Sitzungen wurden 8 Verknüpfungen ebenso geprüft, gelesen von einem KI-Agenten "
                      "(Claude Opus): 6 richtig, 2 falsch; die Regel stellt 2 davon nicht mehr her.", text)
        sample = [entry for entry in reviewed.load() if entry.source != "sheet 2026-12-17"]
        self.assertNotIn("später hinzugekommene", data_export.vote_link_review_paragraph(sample))

    # Value: protects=DATA.md does not file a link a restored heading made in an old sitting (18/30, vote 261) under the later sittings; fails_when=its source counts as a later sheet or as nothing; why_new=docs/source-errors.md E23; seam=none
    def test_the_paragraph_names_the_links_of_restored_headings_apart(self) -> None:
        import data_export

        restored = [raw(source="source-errors E23", reviewer="Claude Opus 5.6 (one reader, 2026-12-23)")]
        text = data_export.vote_link_review_paragraph(reviewed.check({"entries": restored}))
        self.assertIn("Als der Parser die Überschriften las, die einige Protokolle an ungewöhnlicher Stelle drucken, wurde 1 neue "
                      "Verknüpfung geprüft, gelesen von einem KI-Agenten (Claude Opus): 1 richtig, 0 falsch.", text)
        self.assertNotIn("später hinzugekommene", text)
        two = data_export.vote_link_review_paragraph(reviewed.check({"entries": [*restored, raw(vote_id="981", source="source-errors E23")]}))
        self.assertIn("wurden 2 neue Verknüpfungen geprüft, gelesen von einem KI-Agenten (Claude Opus): 2 richtig, 0 falsch.", two)
        self.assertNotIn("Überschriften", data_export.vote_link_review_paragraph(reviewed.check({"entries": [raw()]})))

    # Value: protects=DATA.md gives the links a split section made (18/212, vote 450) their own cause; fails_when=they count as links of restored headings or of later sittings; why_new=docs/source-errors.md E25; seam=none
    def test_the_paragraph_names_the_links_of_split_sections_apart(self) -> None:
        import data_export

        split = [raw(source="source-errors E25", reviewer="Claude Opus 5.6 (one reader, 2026-12-25)")]
        text = data_export.vote_link_review_paragraph(reviewed.check({"entries": split}))
        self.assertIn("Als der Parser Abschnitte teilte, in denen die XML mehrere Debatten unter einem Tagesordnungspunkt führt, wurde "
                      "1 neue Verknüpfung geprüft, gelesen von einem KI-Agenten (Claude Opus): 1 richtig, 0 falsch.", text)
        self.assertNotIn("später hinzugekommene", text)
        self.assertNotIn("Überschriften", text)
        self.assertNotIn("Abschnitte teilte", data_export.vote_link_review_paragraph(reviewed.check({"entries": [raw()]})))

    # Value: protects=DATA.md says that the link a corrected Drucksache number made (19/234, vote 746) was reviewed, and why it is new; fails_when=its source is refused, counted as a restored heading or a later sheet, or left out; why_new=docs/source-errors.md E24; seam=none
    def test_the_paragraph_names_the_link_of_a_corrected_number_apart(self) -> None:
        import data_export

        text = data_export.vote_link_review_paragraph(reviewed.load())
        self.assertIn("Als die Drucksachennummer einer Abstimmung berichtigt war, die bundestag.de mit doppelter Wahlperiode "
                      "druckt, wurde 1 neue Verknüpfung geprüft, gelesen von einem KI-Agenten (Claude Opus): 1 richtig, 0 falsch.", text)
        self.assertIn("wurden 2 neue Verknüpfungen geprüft", text)
        self.assertIn("Für später hinzugekommene Sitzungen wurden 8 Verknüpfungen", text)
        self.assertNotIn("doppelter Wahlperiode", data_export.vote_link_review_paragraph(reviewed.check({"entries": [raw()]})))

    # Value: protects=DATA.md says why the second link of an old vote (19/5, vote 495) was reviewed; fails_when=its sheet counts into the sample or as a later sitting, or is left out; why_new=docs/plans/spoken-readings.md, "Motions and reports"; seam=none
    def test_the_paragraph_names_the_link_of_a_debated_motion_apart(self) -> None:
        import data_export

        text = data_export.vote_link_review_paragraph(reviewed.load())
        self.assertIn("Als die Regel einen Antrag auch dem Tagesordnungspunkt zuordnete, unter dem laut DIP zu ihm gesprochen wurde, "
                      "wurde 1 neue Verknüpfung geprüft, gelesen von einem KI-Agenten (Claude Opus): 1 richtig, 0 falsch.", text)
        self.assertNotIn("zu ihm gesprochen", data_export.vote_link_review_paragraph(reviewed.check({"entries": [raw()]})))

    # Value: protects=DATA.md says why the links of the printed Drucksachen were reviewed and that they are not links of later sittings; fails_when=their sheet is counted as later sittings or left out; why_new=the 2026-12-23 sheet; seam=none
    def test_the_paragraph_tells_the_printed_drucksachen_from_later_sittings(self) -> None:
        import data_export

        text = data_export.vote_link_review_paragraph(reviewed.load())
        self.assertIn("Als die Regel auch die im Protokoll nur gedruckten Drucksachen las, wurden 32 Verknüpfungen früherer Sitzungen "
                      "geprüft, die sie neu herstellte oder für die eine Prüfung noch fehlte; ein KI-Agent (Claude Opus) las die "
                      "Belege, die Projektleitung bestätigte die Urteile: 30 richtig, 2 falsch.", text)
        self.assertIn("Als Einzelfall ist 1 Verknüpfung entfernt, als nicht sicher geprüft sind 0 markiert", text)
        without = [entry for entry in reviewed.load() if entry.source != "sheet 2026-12-23"]
        self.assertNotIn("gedruckten Drucksachen", data_export.vote_link_review_paragraph(without))

    # Value: protects=DATA.md counts the one-off drops and flags from the entries, and says nothing of them while none acts; fails_when=the paragraph omits acting entries or names them when there are none; why_new=vote PR C2; seam=none
    def test_the_paragraph_counts_drops_and_flags_only_when_there_are_some(self) -> None:
        import data_export

        quiet = [entry for entry in reviewed.load() if entry.action not in ("drop", "flag")]
        self.assertNotIn("Einzelfall", data_export.vote_link_review_paragraph(quiet))
        acting = reviewed.check({"entries": [raw(verdict="wrong", action="drop", note="nicht dazu"),
                                             raw(vote_id="981", action="flag", note="unsicher")]})
        self.assertIn("Als Einzelfall ist 1 Verknüpfung entfernt, als nicht sicher geprüft ist 1 markiert",
                      data_export.vote_link_review_paragraph(acting))

    # Value: protects=the counts of drops and flags agree with their noun and verb in German (TODOS item 45); fails_when=one drop reads "sind 1 Verknüpfungen"; why_new=item 45; seam=none
    def test_the_paragraph_inflects_the_drop_and_flag_counts(self) -> None:
        import data_export

        def drop(vote_id): return raw(vote_id=vote_id, verdict="wrong", action="drop", note="nicht dazu")
        def flag(vote_id): return raw(vote_id=vote_id, action="flag", note="unsicher")
        cases = (
            ([drop("1"), drop("2"), flag("3")], "Als Einzelfall sind 2 Verknüpfungen entfernt, als nicht sicher geprüft ist 1 markiert"),
            ([drop("1")], "Als Einzelfall ist 1 Verknüpfung entfernt, als nicht sicher geprüft sind 0 markiert"),
            ([flag("1")], "Als Einzelfall sind 0 Verknüpfungen entfernt, als nicht sicher geprüft ist 1 markiert"),
            ([flag("1"), flag("2")], "Als Einzelfall sind 0 Verknüpfungen entfernt, als nicht sicher geprüft sind 2 markiert"),
        )
        for fields, expected in cases:
            with self.subTest(expected=expected):
                self.assertIn(expected, data_export.vote_link_review_paragraph(reviewed.check({"entries": fields})))


if __name__ == "__main__":
    unittest.main()
