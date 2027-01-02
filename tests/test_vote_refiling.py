"""E4: a roll-call page that files an MdB under the wrong group is corrected from
the MdB-Stammdaten, where they prove the group (TODOS.md, "Correct the WP 19/20
roll-call group misattributions (E4) from the MdB-Stammdaten")."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import sqlite3
import tempfile
import time
import unittest
import zipfile
from collections import Counter
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import protocol_cut
import build_site as build
import derive
import persist_store as pulse_store
import stammdaten
from _page import Page
from _votes_fixture import vote_summary

NOW = "2026-11-04T00:00:00+00:00"
STAND = "2026-04-29T08:03:03+00:00"


def row(name: str, party: str, valid_from: str, valid_until: str | None, *, mdb_id: str | None = None, wp: int = 19) -> dict:
    return {"mdb_id": mdb_id or f"id-{name}", "name": name, "wahlperiode": wp, "party": party,
            "valid_from": valid_from, "valid_until": valid_until}


def member(name: str, faction: str, stimme: str = "no") -> dict:
    return {"name": name, "faction": faction, "vote": stimme, "profile_url": None}


def fraction(name: str, *, yes: int = 0, no: int = 0, abstain: int = 0, absent: int = 0) -> dict:
    return {"name": name, "counts": {"yes": yes, "no": no, "abstain": abstain, "absent": absent},
            "total": yes + no + abstain + absent}


def vote(*members: dict, fractions: list[dict] | None = None, day: str = "2018-06-01", vote_id: str = "500") -> dict:
    return {"id": vote_id, "date": day, "title": "Test", "members": list(members), "fractions": fractions or [],
            "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={vote_id}",
            "total": {"yes": 0, "no": 0, "abstain": 0, "absent": 0}}


def whole(the_vote: dict) -> dict:
    """``the_vote`` with a member for every Stimme its chart counts and its list does not name, so list and chart agree
    as they do on the Bundestag's pages (742 of 742 votes, 2026-12-31)."""
    named = Counter((m["faction"], m["vote"]) for m in the_vote["members"])
    for group in the_vote["fractions"]:
        for stimme, count in group["counts"].items():
            the_vote["members"] += [member(f"Füllig, {group['name']} {stimme} {number}", group["name"], stimme)
                                    for number in range(count - named[(group["name"], stimme)])]
    return the_vote


KAMANN = [row("Uwe Kamann", "AfD", "2017-10-24", "2019-01-03"), row("Uwe Kamann", "fraktionslos", "2019-01-03", "2021-10-26")]


def source(rows: list[dict], stand: str = STAND, unrecorded: dict | None = None) -> derive.RefilingSource:
    """The lookup for hand-written rows, each standing for a recorded Fraktion or Gruppe membership unless
    ``unrecorded`` lists its days as rule-3 days, (Wahlperiode, MdB id) to (first day, end) pairs."""
    return derive.refiling_source(rows, stand, unrecorded or {})


def filed(the_vote: dict, rows: list[dict], *, wahlperiode: int = 19, stand: str = STAND) -> list[dict]:
    derive.refile_vote_members(the_vote, wahlperiode, source(rows, stand))
    return [m for m in the_vote["members"] if "refiled_to" in m]


class NameKeyTests(unittest.TestCase):
    # Value: protects=the two spellings of one MdB meet: the page's "Nachname, Titel Vorname" and the
    #   Stammdaten's "Vorname Nachname", whatever the page's titles; fails_when=titles or word order stay in the
    #   key; why_new=E4 needs a name link, no member row carries an MdB id; seam=none
    def test_the_page_spelling_and_the_stammdaten_spelling_are_one_key(self) -> None:
        for page, stammdaten_name in (
            ("Kamann, Uwe", "Uwe Kamann"),
            ("Heßenkemper, Prof. Dr. Heiko", "Heiko Heßenkemper"),
            ("Kaufmann, Prof. Dr.-Ing. habil. Michael", "Michael Kaufmann"),
            ("Michelbach, Dr. h. c. (Univ Kyiv) Hans", "Hans Michelbach"),
            ("Birkwald, Matthias W.", "Matthias W. Birkwald"),
        ):
            self.assertEqual(derive.person_name_key(page), derive.person_name_key(stammdaten_name), page)

    # Value: protects=blank and unbalanced names give no key rather than a crash, and a long run stays fast
    #   (checklist class 8); fails_when=the scan backtracks on a long "(" run; why_new=new scanner of source text; seam=none
    def test_hostile_names_end_in_no_key_quickly(self) -> None:
        self.assertEqual(derive.person_name_key(None), frozenset())
        self.assertEqual(derive.person_name_key("  ,  "), frozenset())
        self.assertEqual(derive.person_name_key("(ohne Klammerende"), frozenset({"(ohne", "klammerende"}))
        started = time.monotonic()
        derive.person_name_key("(" * 200_000 + "a" + ")" * 3)
        # gstack-timing-ok: the bound guards against a regression; derive's old `\([^()]*\)` was already linear on this input
        # (under 0.01 s, measured 2026-12-12), a scan to the next ")" from each "(" would be quadratic
        self.assertLess(time.monotonic() - started, 1.0)

    # Value: protects=a roll-call or Stammdaten name with a bracket inside a bracket keys like the plain name, so the member
    #   is still found; a plain bracket still drops; fails_when=only the innermost pair drops and "(univ" and ")" stay as
    #   words of the key; why_new=TODOS "Turns DIP types otherwise" item 15 (nested brackets); seam=none
    def test_a_nested_bracket_in_a_name_goes_with_its_outer_one(self) -> None:
        plain = derive.person_name_key("Heiko Heßenkemper")
        self.assertEqual(plain, frozenset({"heiko", "hessenkemper"}))
        self.assertEqual(derive.person_name_key("Heiko Heßenkemper (Univ (Kyiv))"), plain)
        self.assertEqual(derive.person_name_key("Heßenkemper, Prof. Dr. Heiko (Univ Kyiv)"), plain)


class RefileRuleTests(unittest.TestCase):
    # Value: protects=the E4 shape: a page listing Kamann as fraktionslos while the Stammdaten say AfD files him
    #   under the AfD, keeps what the page printed, and moves his Stimme between the two groups' counts;
    #   fails_when=the page's faction or fractions are overwritten, or the counts stay; why_new=E4; seam=none
    def test_a_member_the_stammdaten_place_elsewhere_moves_with_his_stimme(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos", "yes"), member("Müller, Max", "AfD"),
                        fractions=[fraction("AfD", no=90), fraction("fraktionslos", yes=2, no=1)]))
        before = copy.deepcopy(the_vote["fractions"])
        moved = filed(the_vote, KAMANN)
        self.assertEqual([(m["name"], m["faction"], m["refiled_to"]) for m in moved], [("Kamann, Uwe", "fraktionslos", "AfD")])
        self.assertEqual(the_vote["fractions"], before)
        self.assertEqual(derive.member_group(the_vote["members"][0]), "AfD")
        self.assertEqual(derive.filed_fractions(the_vote), [
            {"name": "AfD", "counts": {"yes": 1, "no": 90, "abstain": 0, "absent": 0}, "total": 91},
            {"name": "fraktionslos", "counts": {"yes": 1, "no": 1, "abstain": 0, "absent": 0}, "total": 2},
        ])

    # Value: protects=occurrence ids and identity keys stay what the page gives, so a correction creates no new
    #   person binding (checklist class 3); fails_when=the rule writes into faction; why_new=vote_member_key
    #   hashes the faction; seam=none
    def test_the_occurrence_key_does_not_move(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)]))
        key, identity = derive.vote_member_key("500", the_vote["members"][0]), derive.vote_member_identity(the_vote["members"][0])
        self.assertEqual(len(filed(the_vote, KAMANN)), 1)
        self.assertEqual(derive.vote_member_key("500", the_vote["members"][0]), key)
        self.assertEqual(derive.vote_member_identity(the_vote["members"][0]), identity)

    # Value: protects=a group the page does not list at all gets a row, and one left with nobody loses its row;
    #   the vote's counts still add up; fails_when=a zero row or a lost Stimme; why_new=the Pasemann direction; seam=none
    def test_rows_appear_and_disappear_with_their_last_member(self) -> None:
        rows = [row("Frank Pasemann", "fraktionslos", "2020-11-15", "2021-10-26")]
        the_vote = vote(member("Pasemann, Frank", "AfD"), fractions=[fraction("AfD", no=1), fraction("SPD", yes=5)], day="2020-12-01")
        self.assertEqual(len(filed(the_vote, rows)), 1)
        self.assertEqual([(r["name"], r["total"]) for r in derive.filed_fractions(the_vote)], [("SPD", 5), ("fraktionslos", 1)])
        # The page has no fraktionslos row, so no counts "stand there", not even zeros.
        rendered = Page(vote_summary({"index": 1, "votes": [the_vote]}, "complete"))
        said = {group.select(".frak")[0].text(): group.text() for group in rendered.select("li.vote-group")}
        self.assertIn("Nach den MdB-Stammdaten gezählt: Pasemann, Frank (dort AfD). Die Bundestag-Seite führt niemanden unter „fraktionslos“.", said["fraktionslos"])
        self.assertIn("Auf der Bundestag-Seite stehen 0 Ja, 1 Nein,", said["AfD"])

    # Value: protects=the 111 rows of 2024-02-02: the Gruppen start that day, the day alone cannot say whether the
    #   vote came first, so the page stands (C1 cause change_on_vote_day); fails_when=a change on the vote's day
    #   counts as proof; why_new=the naive rule moves votes 897, 898 and 912; seam=none
    def test_a_change_on_the_day_of_the_vote_keeps_the_page(self) -> None:
        rows = [row("Heidi Reichinnek", "fraktionslos", "2023-12-06", "2024-02-02", wp=20),
                row("Heidi Reichinnek", "Gruppe Die Linke", "2024-02-02", "2025-03-25", wp=20)]
        the_vote = whole(vote(member("Reichinnek, Heidi", "fraktionslos"),
                        fractions=[fraction("fraktionslos", no=1), fraction("Gruppe Die Linke", no=1)], day="2024-02-02"))
        self.assertEqual(filed(the_vote, rows, wahlperiode=20), [])
        # A membership that ended on the vote's day is the same case.
        the_vote["date"] = "2023-12-06"
        self.assertEqual(filed(the_vote, [row("Heidi Reichinnek", "Gruppe Die Linke", "2021-10-26", "2023-12-06", wp=20), *rows], wahlperiode=20), [])

    # Value: protects=a vote in the 90 days before the Stand, or after it, keeps the page: the file may not record a
    #   change yet, and its open row is only carried forward (TODOS E4 deferred item 2; checklist class 2);
    #   fails_when=the window is off by one, or the Stand day itself still proves; why_new=the window replaces the
    #   Stand-day guard; seam=refile_vote_members
    def test_only_a_vote_more_than_90_days_before_the_stand_moves(self) -> None:
        rows = [row("Ada Muster", "AfD", "2025-03-25", None, wp=21)]
        for day, moves in (("2026-01-28", True), ("2026-01-29", True), ("2026-01-30", False),
                           ("2026-04-29", False), ("2026-06-25", False)):
            the_vote = whole(vote(member("Muster, Ada", "fraktionslos"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)], day=day))
            self.assertEqual(len(filed(the_vote, rows, wahlperiode=21)), int(moves), day)

    # Value: protects=no proof, no move: namesakes in one Wahlperiode, a name the Stammdaten lack, another
    #   Wahlperiode's row, a day no row covers, no date or an unreadable one, a member listed twice; fails_when=any of
    #   them binds the neighbour (checklist class 7); why_new=the link is a name; seam=none
    def test_without_proof_the_page_stands(self) -> None:
        fractions = [fraction("AfD", no=2), fraction("fraktionslos", no=2)]
        namesakes = [row("Max Muster", "AfD", "2017-10-24", None, mdb_id="a"), row("Max Muster", "SPD", "2017-10-24", None, mdb_id="b")]
        one = member("Muster, Max", "fraktionslos")
        self.assertEqual(filed(whole(vote(one, fractions=fractions)), namesakes), [])
        self.assertEqual(filed(whole(vote(member("Unbekannt, Niemand", "fraktionslos"), fractions=fractions)), KAMANN), [])
        self.assertEqual(filed(whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions)), KAMANN, wahlperiode=20), [])
        self.assertEqual(filed(whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions, day="2017-01-01")), KAMANN), [])
        self.assertEqual(filed(whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions, day="")), KAMANN), [])
        self.assertEqual(filed(whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions, day="1.6.2018")), KAMANN), [])
        self.assertEqual(filed(whole(vote(member("Kamann, Uwe", "fraktionslos"), member("Kamann, Uwe", "fraktionslos"), fractions=fractions)), KAMANN), [])
        self.assertEqual(filed(whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions)), KAMANN, wahlperiode=None), [])

    # Value: protects=a vote whose counts cannot absorb the moves is left as the page has it, whole, and says so;
    #   fails_when=negative counts, or half a vote re-filed; why_new=the page's rows and member list can disagree;
    #   no_claim=which side of such a page is right; seam=none
    # Value (extension): protects=a vote whose second move cannot be absorbed has none of its members marked, and
    #   refile_vote_members says False; fails_when=a member is marked inside the checking loop, before all moves
    #   fit; why_new=every earlier case failed on its first move; seam=none
    def test_counts_that_cannot_absorb_the_move_leave_the_vote_alone(self) -> None:
        for the_vote in (
            vote(member("Kamann, Uwe", "fraktionslos", "no"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1)]),
            vote(member("Kamann, Uwe", "fraktionslos", "unknown"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)]),
            vote(member("Kamann, Uwe", "fraktionslos", "no"), fractions=[]),
        ):
            self.assertEqual(filed(the_vote, KAMANN), [], the_vote["members"])
            self.assertEqual(derive.filed_fractions(the_vote), derive.merge_fractions(the_vote["fractions"]))
        # Two moves out of one group: the first fits, the second cannot, and the vote stays whole, the first member unmarked.
        the_vote = vote(member("Kamann, Uwe", "fraktionslos", "no"), member("Muster, Max", "fraktionslos", "no"),
                        fractions=[fraction("AfD", no=2), fraction("fraktionslos", no=1)])
        two = [*KAMANN, row("Max Muster", "AfD", "2017-10-24", None)]
        self.assertFalse(derive.refile_vote_members(the_vote, 19, source(two)))
        self.assertEqual([m.get("refiled_to") for m in the_vote["members"]], [None, None])
        self.assertEqual(derive.filed_fractions(the_vote), derive.merge_fractions(the_vote["fractions"]))

    # Value: protects=a page whose chart already counts the member in the proved group, where only the list misfiles, does
    #   not count that Stimme twice there (AfD 2 Nein for one member); fails_when=the move checks only that the listed
    #   group has a Stimme to give; why_new=TODOS E4 /gstack-review item 8; seam=refile_vote_members
    def test_a_chart_that_disagrees_with_the_list_takes_no_move(self) -> None:
        chart_is_right = vote(member("Kamann, Uwe", "fraktionslos"), member("Bülow, Marco", "fraktionslos"),
                              fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)])
        self.assertFalse(derive.refile_vote_members(chart_is_right, 19, source(KAMANN)))
        self.assertEqual(derive.filed_fractions(chart_is_right), derive.merge_fractions(chart_is_right["fractions"]))
        # The proved group alone disagrees: its chart may already hold his Stimme, and another name be missing from his list.
        only_the_proved_group = vote(member("Kamann, Uwe", "fraktionslos"), member("Müller, Max", "AfD"),
                                     fractions=[fraction("AfD", no=2), fraction("fraktionslos", no=1)])
        self.assertFalse(derive.refile_vote_members(only_the_proved_group, 19, source(KAMANN)))
        self.assertEqual([m.get("refiled_to") for m in only_the_proved_group["members"]], [None, None])
        # Equal sums are not enough: list and chart have to agree on each Stimme.
        other_stimme = vote(member("Kamann, Uwe", "fraktionslos"), member("Müller, Max", "AfD", "yes"),
                            fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)])
        self.assertFalse(derive.refile_vote_members(other_stimme, 19, source(KAMANN)))
        # Another group's disagreement says nothing about these two.
        elsewhere = vote(member("Kamann, Uwe", "fraktionslos"), member("Müller, Max", "AfD"),
                         fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1), fraction("SPD", yes=3)])
        self.assertTrue(derive.refile_vote_members(elsewhere, 19, source(KAMANN)))
        self.assertEqual([m.get("refiled_to") for m in elsewhere["members"]], ["AfD", None])

    # Value: protects=the correction is worked out from what the page printed on every run: applying it twice
    #   moves nothing twice, and without the Stammdaten or with a file that no longer says so the page returns;
    #   fails_when=a stale refiled_to survives (checklist classes 2 and 3); why_new=write_report_files writes the mark
    #   into the cached report; seam=none
    def test_the_mark_is_recomputed_from_the_page_every_time(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)]))
        filed(the_vote, KAMANN)
        once = derive.filed_fractions(the_vote)
        self.assertEqual(len(filed(the_vote, KAMANN)), 1)
        self.assertEqual(derive.filed_fractions(the_vote), once)
        derive.refile_vote_members(the_vote, 19, None)
        self.assertNotIn("refiled_to", the_vote["members"][0])
        self.assertEqual(derive.filed_fractions(the_vote), derive.merge_fractions(the_vote["fractions"]))
        filed(the_vote, KAMANN)
        self.assertEqual(filed(the_vote, [row("Uwe Kamann", "fraktionslos", "2017-10-24", "2021-10-26")]), [])

    # Value: protects=the Abweichler read the corrected group: Kamann is counted against the AfD's Mehrheitsvotum,
    #   and the groups still add up to the vote (R3, the panel, the archive); fails_when=vote_abweichler or
    #   vote_groups_cover_total read the page's fields; why_new=E4 names them as affected; seam=none
    # Value (extension): protects=Kamann (Ja) is the AfD's one Abweichler against three Nein, not a tie in a group;
    #   fails_when=vote_abweichler reads the page's faction or rows; why_new=the first fixture is a tie, so reverting
    #   passed; seam=none; no_claim=vote_groups_cover_total, which a move cannot change (sums stay)
    def test_abweichler_and_the_vote_total_read_the_filed_groups(self) -> None:
        the_vote = vote(member("Kamann, Uwe", "fraktionslos", "yes"), member("Müller, Max", "AfD", "no"),
                        fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1)])
        the_vote["total"] = {"yes": 1, "no": 1, "abstain": 0, "absent": 0}
        filed(the_vote, KAMANN)
        groups = derive.vote_abweichler(the_vote)
        self.assertEqual([m["name"] for m in groups["AfD"]["members"]], [])  # one Ja, one Nein: a tie has no Mehrheitsvotum
        self.assertEqual(groups["AfD"]["state"], "complete")
        self.assertTrue(derive.vote_groups_cover_total(the_vote))
        self.assertEqual(derive.vote_abweichler_count(the_vote), 0)
        # No tie: three AfD Nein and Kamann's Ja. Under the page's group (fraktionslos) he dissents from no one.
        the_vote = vote(member("Kamann, Uwe", "fraktionslos", "yes"), *(member(f"Müller{i}, Max", "AfD", "no") for i in range(3)),
                        fractions=[fraction("AfD", no=3), fraction("fraktionslos", yes=1)])
        the_vote["total"] = {"yes": 1, "no": 3, "abstain": 0, "absent": 0}
        filed(the_vote, KAMANN)
        groups = derive.vote_abweichler(the_vote)
        self.assertEqual([m["name"] for m in groups["AfD"]["members"]], ["Kamann, Uwe"])
        self.assertEqual(derive.vote_abweichler_count(the_vote), 1)
        self.assertTrue(derive.vote_groups_cover_total(the_vote))


class ReportTests(unittest.TestCase):
    # Value: protects=every copy of a vote in a report is marked, the TOP's and the sitting's, since the panel
    #   renders each copy and persist keeps the last; fails_when=only iter_report_votes' first copy is marked;
    #   why_new=a vote can sit under two TOPs; seam=none
    def test_every_copy_of_a_vote_is_marked(self) -> None:
        fractions = [fraction("AfD", no=1), fraction("fraktionslos", no=1)]
        report = {
            # pregate-literal: VERSION=19 the Dokumentnummer 19/30, not the speech rule
            "protocol": {"dokumentnummer": "19/30"},
            "agenda_items": [{"votes": [whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions))]},
                             {"votes": [whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions))]}],
            "sitting_votes": [whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=fractions, vote_id="501"))],
        }
        derive.refile_report_votes(report, source(KAMANN))
        copies = [*report["agenda_items"][0]["votes"], *report["agenda_items"][1]["votes"], *report["sitting_votes"]]
        self.assertEqual([c["members"][0].get("refiled_to") for c in copies], ["AfD", "AfD", "AfD"])


class PersistTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.conn = pulse_store.connect(Path(self._tmp.name) / "s.sqlite")
        self.addCleanup(self.conn.close)
        pulse_store.initialize(self.conn)

    def persisted(self, the_vote: dict) -> None:
        with self.conn:
            pulse_store.persist_vote(self.conn, the_vote, protocol_id=None, now=NOW, top_link_step="none")

    def rows(self, sql: str) -> list[tuple]:
        return [tuple(row) for row in self.conn.execute(sql)]

    # Value: protects=the store holds the corrected group and counts with the Mehrheitsvotum computed from them, and
    #   the page's group beside the Stimme; a member the page has right has no second group; fails_when=vote_fractions
    #   keeps the page's counts or leading_vote stays stale (checklist class 6); why_new=E4 and its second column; seam=none
    def test_the_store_holds_the_corrected_figures_and_the_pages_group(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos", "yes"), member("Müller, Max", "fraktionslos", "no"),
                        fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1, no=1)]))
        filed(the_vote, KAMANN)
        self.persisted(the_vote)
        self.assertEqual(self.rows(
            """SELECT m.display_name, p.name, l.name, vm.vote FROM vote_members vm
               JOIN mps m ON m.id = vm.mp_id JOIN parties p ON p.id = vm.party_id LEFT JOIN parties l ON l.id = vm.listed_party_id
               WHERE m.display_name NOT LIKE 'Füllig%' ORDER BY m.display_name"""),
            [("Kamann, Uwe", "AfD", "fraktionslos", "yes"), ("Müller, Max", "fraktionslos", None, "no")])
        self.assertEqual(self.rows(
            """SELECT p.name, yes_count, no_count, total_count, leading_vote FROM vote_fractions vf
               JOIN parties p ON p.id = vf.party_id ORDER BY vf.rank"""),
            [("AfD", 1, 1, 2, None), ("fraktionslos", 0, 1, 1, "no")])

    # Value: protects=the person record keeps the page's group: the identity registry reads mps.party_id as name-and-party
    #   evidence, so a correction of one vote must not move or split a person; fails_when=upsert_mp gets the corrected
    #   group; why_new=the first replay moved Heßenkemper's page and split Pasemann's Reden from his Stimmen; seam=persist_vote
    def test_the_person_record_keeps_the_pages_group(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos", "yes"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1)]))
        filed(the_vote, KAMANN)
        self.persisted(the_vote)
        self.assertEqual(self.rows("SELECT p.name FROM mps m JOIN parties p ON p.id = m.party_id WHERE m.display_name = 'Kamann, Uwe'"), [("fraktionslos",)])
        self.assertEqual(self.rows("SELECT p.name FROM vote_members vm JOIN parties p ON p.id = vm.party_id WHERE vm.listed_party_id IS NOT NULL"), [("AfD",)])

    # Value: protects=the page's own totals stay available from the store: the documented formula gives back each
    #   group's printed count; fails_when=listed_party_id is not kept or the moved Stimme is lost; why_new=E4 "done
    #   when the page's totals stay available as the source's own figures"; seam=none
    def test_the_pages_totals_can_be_read_back(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos", "yes"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1, no=1)]))
        filed(the_vote, KAMANN)
        self.persisted(the_vote)
        self.assertEqual(self.rows(
            """SELECT p.name, vf.yes_count
                 - (SELECT COUNT(*) FROM vote_members vm WHERE vm.vote_id = vf.vote_id AND vm.party_id = vf.party_id
                    AND vm.listed_party_id IS NOT NULL AND vm.vote = 'yes')
                 + (SELECT COUNT(*) FROM vote_members vm WHERE vm.vote_id = vf.vote_id AND vm.listed_party_id = vf.party_id
                    AND vm.vote = 'yes')
               FROM vote_fractions vf JOIN parties p ON p.id = vf.party_id ORDER BY vf.rank"""),
            [("AfD", 0), ("fraktionslos", 1)])

    # Value: protects=folding a duplicate parties row moves the page's group too, so no row is lost to ON DELETE SET
    #   NULL; fails_when=_repoint_party forgets the new column (checklist class 6); why_new=second reference to parties; seam=none
    def test_folding_a_party_keeps_the_pages_group(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)]))
        filed(the_vote, KAMANN)
        self.persisted(the_vote)
        old = self.conn.execute("SELECT id FROM parties WHERE name = 'fraktionslos'").fetchone()[0]
        new = pulse_store.upsert_party(self.conn, "SPD", NOW)
        pulse_store._repoint_party(self.conn, old, new)
        self.assertEqual(self.rows("SELECT listed_party_id FROM vote_members WHERE listed_party_id IS NOT NULL"), [(new,)])


class PanelTests(unittest.TestCase):
    # Value: protects=the dossier panel shows the same groups as the store, Kamann under the AfD, and says where it
    #   differs from the linked Bundestag page; fails_when=the panel reads the page's fields, or a reader checking the
    #   source finds an unexplained difference; why_new=the panel renders from the report; seam=vote_summary
    # Value (extension): protects=the panel's group rows are the filed ones: the AfD row gains the Ja, an emptied group
    #   has no row; fails_when=the rows are built with merge_fractions; why_new=the member grid was
    #   asserted, the tally rows never; seam=vote_summary
    def test_the_panel_shows_the_filed_groups_and_names_the_difference(self) -> None:
        the_vote = whole(vote(member("Kamann, Uwe", "fraktionslos", "yes"), member("Müller, Max", "fraktionslos", "no"),
                        fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1, no=1)]))
        filed(the_vote, KAMANN)
        rendered = vote_summary({"index": 1, "votes": [the_vote]}, "complete")
        groups = {group.select("h5")[0].text(): group.text() for group in Page(rendered).select("section.member-group")}
        self.assertIn("Kamann, Uwe", groups["AfD"])
        self.assertNotIn("Kamann, Uwe", groups["fraktionslos"])
        # The sheet names the Bundestag's page, which lists him elsewhere: his row says where, and no other row does.
        members = {item.text() for item in Page(rendered).select("section.member-group")[0].select("li")} | {item.text() for item in Page(rendered).select("section.member-group")[1].select("li")}
        self.assertEqual({text for text in members if "dort" in text}, {"Kamann, Uwe (dort fraktionslos) Ja"})
        rows = {row.select(".frak")[0].text(): row.text() for row in Page(rendered).select("li.vote-group")}
        # Each row that differs says so with both numbers, and where the Bundestag lists the Stimme.
        self.assertIn("1 Ja, 1 Nein", rows["AfD"])
        self.assertIn("Nach den MdB-Stammdaten gezählt: Kamann, Uwe (dort fraktionslos). Auf der Bundestag-Seite stehen 0 Ja, 1 Nein,", rows["AfD"])
        self.assertIn("ohne Kamann, Uwe (hier AfD). Auf der Bundestag-Seite stehen 1 Ja, 1 Nein,", rows["fraktionslos"])
        # The group he left with nobody has a row too: the Bundestag's page prints his Ja there.
        sole = vote(member("Kamann, Uwe", "fraktionslos", "yes"), member("Müller, Max", "AfD", "no"),
                    fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1)])
        filed(sole, KAMANN)
        rows = {row.select(".frak")[0].text(): row.text() for row in Page(vote_summary({"index": 1, "votes": [sole]}, "complete")).select("li.vote-group")}
        self.assertIn("1 Ja, 1 Nein", rows["AfD"])
        self.assertIn("0 Ja, 0 Nein", rows["fraktionslos"])
        self.assertNotIn("Mehrheit", rows["fraktionslos"])

    # Value: protects=a vote with nothing moved has no such line; fails_when=the note renders unconditionally;
    #   why_new=the note is new; seam=vote_summary
    def test_no_note_without_a_move(self) -> None:
        the_vote = vote(member("Müller, Max", "fraktionslos", "no"), fractions=[fraction("fraktionslos", no=1)])
        rendered = vote_summary({"index": 1, "votes": [the_vote]}, "complete")
        self.assertNotIn("MdB-Stammdaten", rendered)


class CachedStammdatenTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.database = Path(self._tmp.name) / "data" / "s.sqlite"

    def records(self) -> stammdaten.Stammdaten:
        kamann = {"ID": "11004700", "NAMEN": [{"VORNAME": "Uwe", "NACHNAME": "Kamann", "HISTORIE_VON": "24.10.2017"}],
                  "WAHLPERIODEN": [{"WP": "19", "MDBWP_VON": "24.10.2017", "MDBWP_BIS": "26.10.2021", "INSTITUTIONEN": [
                      {"INSART_LANG": "Fraktion/Gruppe", "INS_LANG": "Fraktion Alternative für Deutschland",
                       "MDBINS_VON": "24.10.2017", "MDBINS_BIS": "02.01.2019"}]}]}
        return stammdaten.Stammdaten(records=[kamann], stand=STAND, sha256="ab" * 32)

    def entry(self) -> dict:
        return {"report": {"protocol": {"dokumentnummer": "19/30"}, "agenda_items": [{"votes": [
            vote(member("Kamann, Uwe", "fraktionslos"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", no=1)])]}]}}

    @staticmethod
    def filed_from(records: list[dict], the_vote: dict) -> list[tuple[str, str]]:
        derive.refile_vote_members(the_vote, 19, derive.stammdaten_refiling_source(records, STAND, since_wahlperiode=18))
        return [(m["name"], m["refiled_to"]) for m in the_vote["members"] if "refiled_to" in m]

    @staticmethod
    def mdb(institutionen: list[dict], *, von: str = "24.10.2017") -> dict:
        return {"ID": "11009990", "NAMEN": [{"VORNAME": "Ada", "NACHNAME": "Muster", "HISTORIE_VON": von}],
                "WAHLPERIODEN": [{"WP": "19", "MDBWP_VON": von, "MDBWP_BIS": "26.10.2021", "INSTITUTIONEN": institutionen}]}

    @staticmethod
    def record(ins_lang: str, von: str, bis: str | None = None) -> dict:
        return {"INSART_LANG": "Fraktion/Gruppe", "INS_LANG": ins_lang, "MDBINS_VON": von, "MDBINS_BIS": bis}

    # Value: protects=a Mandat the file lists before any Fraktion or Gruppe record is no proof of fraktionslos: the
    #   page's SPD row stands (TODOS E4 deferred item 2); fails_when=_proved_group treats an uncovered Mandat
    #   stretch with no record in the Wahlperiode as fraktionslos; why_new=a refreshed file can enter a Mandat before
    #   its Fraktion; seam=stammdaten_refiling_source
    # Value (extension): protects=the same holds for the days before an MdB's first record when the record comes in
    #   later (Mandat from 24.10.2017, SPD entered from 01.12.2017); fails_when=only a Wahlperiode with no record at
    #   all is guarded; why_new=a late entry is the same lag
    def test_a_mandat_with_no_record_yet_is_no_proof_of_fraktionslos(self) -> None:
        spd = "Fraktion der Sozialdemokratischen Partei Deutschlands"
        page = lambda day: vote(member("Muster, Ada", "SPD"), fractions=[fraction("SPD", no=1)], day=day)  # noqa: E731
        self.assertEqual(self.filed_from([self.mdb([])], page("2018-06-01")), [])
        self.assertEqual(self.filed_from([self.mdb([self.record(spd, "01.12.2017")])], page("2017-11-21")), [])
        # The record proves SPD from its first day on.
        page_fraktionslos = vote(member("Muster, Ada", "fraktionslos"), fractions=[fraction("fraktionslos", no=1)], day="2018-06-01")
        self.assertEqual(self.filed_from([self.mdb([self.record(spd, "01.12.2017")])], page_fraktionslos), [("Muster, Ada", "SPD")])

    # Value: protects=fraktionslos stays provable from an explicit Fraktionslos record (Petry, Mieruch from the
    #   Mandat's first day), but the days after a Fraktion record ends with no record after it prove nothing: the
    #   file may not have entered the next one yet (TODOS E4 deferred item 9, tail); fails_when=the guard drops every
    #   fraktionslos row, or a rule-3 tail moves a page's AfD row; why_new=rule 2 of the window decision;
    #   seam=stammdaten_refiling_source
    def test_a_fraktionslos_record_proves_fraktionslos_and_an_uncovered_tail_does_not(self) -> None:
        afd = lambda day: vote(member("Muster, Ada", "AfD"), fractions=[fraction("AfD", no=1)], day=day)  # noqa: E731
        self.assertEqual(self.filed_from([self.mdb([self.record("Fraktionslos", "24.10.2017")])], afd("2018-06-01")),
                         [("Muster, Ada", "fraktionslos")])
        left = [self.record("Fraktion Alternative für Deutschland", "24.10.2017", "02.01.2019")]
        self.assertEqual(self.filed_from([self.mdb(left)], afd("2019-06-01")), [])
        # The record itself still proves its own days.
        fraktionslos = vote(member("Muster, Ada", "fraktionslos"), fractions=[fraction("fraktionslos", no=1)], day="2018-06-01")
        self.assertEqual(self.filed_from([self.mdb(left)], fraktionslos), [("Muster, Ada", "AfD")])

    # Value: protects=a gap between two records (A ends 31.03.2019, B starts 01.05.2019) proves nothing for its days,
    #   while both records prove theirs, and the same gap entered as Fraktionslos does prove fraktionslos (TODOS E4
    #   deferred item 9, gap); fails_when=a rule-3 gap day moves a page row, or the guard reaches the records around
    #   it; why_new=rule 2 of the window decision; seam=stammdaten_refiling_source
    def test_a_gap_between_two_records_proves_nothing_for_its_days(self) -> None:
        afd, spd = "Fraktion Alternative für Deutschland", "Fraktion der Sozialdemokratischen Partei Deutschlands"
        page = lambda group, day: vote(member("Muster, Ada", group), fractions=[fraction(group, no=1)], day=day)  # noqa: E731
        gap = [self.record(afd, "24.10.2017", "31.03.2019"), self.record(spd, "01.05.2019")]
        self.assertEqual(self.filed_from([self.mdb(gap)], page("SPD", "2019-04-15")), [])
        self.assertEqual(self.filed_from([self.mdb(gap)], page("AfD", "2019-06-01")), [("Muster, Ada", "SPD")])
        entered = [*gap, self.record("Fraktionslos", "01.04.2019", "30.04.2019")]
        self.assertEqual(self.filed_from([self.mdb(entered)], page("SPD", "2019-04-15")), [("Muster, Ada", "fraktionslos")])

    # Value: protects=the lead-in of a second Mandat in the Wahlperiode, before its record, proves nothing, and the
    #   record proves its days (TODOS E4 deferred item 9, re-entry); fails_when=the guard is keyed to the first record
    #   of the Wahlperiode, which the first Mandat already passed; why_new=rule 2 of the window decision;
    #   seam=stammdaten_refiling_source
    def test_a_re_entry_mandat_before_its_record_proves_nothing(self) -> None:
        spd = "Fraktion der Sozialdemokratischen Partei Deutschlands"
        mdb = self.mdb([])
        mdb["WAHLPERIODEN"] = [
            {"WP": "19", "MDBWP_VON": "24.10.2017", "MDBWP_BIS": "31.12.2019", "INSTITUTIONEN": [self.record(spd, "24.10.2017", "31.12.2019")]},
            {"WP": "19", "MDBWP_VON": "01.06.2020", "MDBWP_BIS": "26.10.2021", "INSTITUTIONEN": [self.record(spd, "01.09.2020")]},
        ]
        page = lambda group, day: vote(member("Muster, Ada", group), fractions=[fraction(group, no=1)], day=day)  # noqa: E731
        self.assertEqual(self.filed_from([mdb], page("SPD", "2020-07-01")), [])
        self.assertEqual(self.filed_from([mdb], page("fraktionslos", "2020-10-01")), [("Muster, Ada", "SPD")])

    # Value: protects=the day an explicit Fraktionslos record takes over from rule-3 days is a change day and proves
    #   nothing, though the seat rows merge the two into one fraktionslos row that hides the boundary; the day after
    #   proves fraktionslos; fails_when=_proved_group reads only the merged seat rows; why_new=Codex plan review
    #   finding 6; seam=stammdaten_refiling_source
    def test_the_day_a_record_takes_over_from_uncovered_days_proves_nothing(self) -> None:
        records = [self.record("Fraktion Alternative für Deutschland", "24.10.2017", "31.12.2018"), self.record("Fraktionslos", "01.02.2019")]
        afd = lambda day: vote(member("Muster, Ada", "AfD"), fractions=[fraction("AfD", no=1)], day=day)  # noqa: E731
        self.assertEqual(self.filed_from([self.mdb(records)], afd("2019-01-15")), [])
        self.assertEqual(self.filed_from([self.mdb(records)], afd("2019-02-01")), [])
        self.assertEqual(self.filed_from([self.mdb(records)], afd("2019-02-02")), [("Muster, Ada", "fraktionslos")])

    # Value: protects=the seat rows do not change with the refiling guard: rule-3 days still count as fraktionslos
    #   seats and merge with an adjacent Fraktionslos record; fails_when=the evidence split leaks into
    #   mdb_zugehoerigkeiten or party_seats; why_new=_mandate_stretches now tags its stretches; seam=mdb_zugehoerigkeiten
    def test_the_seat_rows_are_unchanged_by_the_guard(self) -> None:
        afd, spd = "Fraktion Alternative für Deutschland", "Fraktion der Sozialdemokratischen Partei Deutschlands"
        spans = lambda records: [(r["party"], r["valid_from"], r["valid_until"])  # noqa: E731
                                 for r in derive.mdb_zugehoerigkeiten([self.mdb(records)], since_wahlperiode=18)]
        self.assertEqual(spans([self.record(afd, "24.10.2017", "31.03.2019"), self.record(spd, "01.05.2019")]), [
            ("AfD", "2017-10-24", "2019-04-01"), ("fraktionslos", "2019-04-01", "2019-05-01"), ("SPD", "2019-05-01", "2021-10-27")])
        self.assertEqual(spans([self.record(afd, "24.10.2017", "31.12.2018"), self.record("Fraktionslos", "01.02.2019")]), [
            ("AfD", "2017-10-24", "2019-01-01"), ("fraktionslos", "2019-01-01", "2021-10-27")])
        self.assertEqual(spans([self.record(afd, "24.10.2017", "02.01.2019")]), [
            ("AfD", "2017-10-24", "2019-01-03"), ("fraktionslos", "2019-01-03", "2021-10-27")])
        self.assertEqual(derive.party_seats(derive.mdb_zugehoerigkeiten([self.mdb([])], since_wahlperiode=18)), [
            {"party": "fraktionslos", "wahlperiode": 19, "valid_from": "2017-10-24", "valid_until": "2021-10-27", "seats": 1}])

    # Value: protects=an MdB with two Mandate in one Wahlperiode (left and came back) keeps the proof of the first
    #   one: a page row on a day of the first Mandat is still re-filed, in either element order; fails_when=
    #   the later Mandat's lead-in or record hides the earlier Mandat's days; why_new=Codex reproduced it in the ship review; seam=stammdaten_refiling_source
    def test_a_second_mandat_in_the_wahlperiode_keeps_the_first_mandats_proof(self) -> None:
        spd = "Fraktion der Sozialdemokratischen Partei Deutschlands"
        first = {"WP": "19", "MDBWP_VON": "24.10.2017", "MDBWP_BIS": "31.12.2019",
                 "INSTITUTIONEN": [self.record(spd, "24.10.2017", "31.12.2019")]}
        second = {"WP": "19", "MDBWP_VON": "01.06.2020", "MDBWP_BIS": "26.10.2021",
                  "INSTITUTIONEN": [self.record(spd, "01.06.2020")]}
        for periods in ([first, second], [second, first]):
            mdb = self.mdb([])
            mdb["WAHLPERIODEN"] = periods
            page = vote(member("Muster, Ada", "fraktionslos"), fractions=[fraction("fraktionslos", no=1)], day="2018-06-01")
            self.assertEqual(self.filed_from([mdb], page), [("Muster, Ada", "SPD")])

    # Value: protects=a rebuild from cached reports files the Stimmen from the cached Stammdaten into the store, a vote
    #   whose counts cannot absorb the move stays as the page has it, and stderr names it; fails_when=the rebuild
    #   skips the refiling, or drops the refused warning; why_new=only the refiling step was called directly;
    #   seam=rebuild_database_from_entries, read_cached_stammdaten patched and seat counts skipped (one MdB, no legal size)
    def test_a_rebuild_files_the_votes_and_names_a_refused_one(self) -> None:
        good = vote(member("Kamann, Uwe", "fraktionslos", "yes"), member("Müller, Max", "AfD", "no"),
                    fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1)], vote_id="501")
        refused = vote(member("Kamann, Uwe", "fraktionslos", "no"), fractions=[fraction("AfD", no=1), fraction("fraktionslos", yes=1)],
                       vote_id="502")
        report = {"validation_summary": {"speech_kinds_version": pulse_store.speech_kinds.VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None},
                  "protocol": {"id": "p19-30", "dokumentnummer": "19/30", "datum": "2018-06-01"},
                  "agenda_items": [{"index": 1, "heading": "Test", "votes": [good, refused]}]}
        entries = [{"report": report, "report_path": Path(self._tmp.name) / "plenarprotokoll-19-30.json"}]
        self.database.parent.mkdir(parents=True)
        err = io.StringIO()
        with mock.patch.object(build, "read_cached_stammdaten", return_value=self.records()), \
                mock.patch.object(build, "rebuild_seat_counts"), contextlib.redirect_stderr(err):
            build.rebuild_database_from_entries(self.database, entries, preserve_roster=False)
        conn = sqlite3.connect(self.database)
        self.addCleanup(conn.close)
        self.assertEqual(
            conn.execute("""SELECT substr(v.detail_url, -3), p.name, l.name FROM vote_members vm JOIN votes v ON v.id = vm.vote_id
                            JOIN mps m ON m.id = vm.mp_id JOIN parties p ON p.id = vm.party_id
                            LEFT JOIN parties l ON l.id = vm.listed_party_id
                            WHERE m.display_name = 'Kamann, Uwe' ORDER BY 1""").fetchall(),
            [("501", "AfD", "fraktionslos"), ("502", "fraktionslos", None)])
        self.assertIn("refile: 1 Stimmen in 1 Abstimmungen", err.getvalue())
        self.assertRegex(err.getvalue(), r"warning: \[refile\] list and chart of 1 votes disagree on a group of a move.*502")


def stammdaten_zip(path: Path, kamann: str, *, version: int = 1777449783) -> bytes:
    """A WP 19 MdB-Stammdaten zip of two AfD MdBs from the constituent day, Uwe Kamann with the INSTITUTION
    elements ``kamann`` and Max Müller an AfD member throughout; with BUNDESTAG_SIZES[19] = 2 it passes the seat
    rules."""
    def mdb(mdb_id: str, vorname: str, nachname: str, institutionen: str) -> str:
        return (f"<MDB><ID>{mdb_id}</ID><NAMEN><NAME><NACHNAME>{nachname}</NACHNAME><VORNAME>{vorname}</VORNAME>"
                f"<HISTORIE_VON>24.10.2017</HISTORIE_VON></NAME></NAMEN><WAHLPERIODEN><WAHLPERIODE><WP>19</WP>"
                f"<MDBWP_VON>24.10.2017</MDBWP_VON><MDBWP_BIS>26.10.2021</MDBWP_BIS><INSTITUTIONEN>{institutionen}"
                f"</INSTITUTIONEN></WAHLPERIODE></WAHLPERIODEN></MDB>")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("MDB_STAMMDATEN.XML", f"<DOCUMENT><VERSION>{version}</VERSION>"
                         + mdb("11004700", "Uwe", "Kamann", kamann) + mdb("11009991", "Max", "Müller", institution(AFD, "24.10.2017"))
                         + "</DOCUMENT>")
    return path.read_bytes()


AFD = "Fraktion Alternative für Deutschland"


def institution(ins_lang: str, von: str, bis: str = "") -> str:
    return (f"<INSTITUTION><INSART_LANG>Fraktion/Gruppe</INSART_LANG><INS_LANG>{ins_lang}</INS_LANG>"
            f"<MDBINS_VON>{von}</MDBINS_VON><MDBINS_BIS>{bis}</MDBINS_BIS></INSTITUTION>")


#: Kamann leaves the AfD on 02.01.2019 and is entered Fraktionslos from the next day.
KAMANN_LEAVES = institution(AFD, "24.10.2017", "02.01.2019") + institution("Fraktionslos", "03.01.2019")
#: A file that keeps Kamann in the AfD throughout.
KAMANN_STAYS = institution(AFD, "24.10.2017")


class RebuildStammdatenTests(unittest.TestCase):
    """The rebuild reads the cached file once and refuses to drop the correction a store holds
    (TODOS E4 deferred items 1 and 3), at the public entry point."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.database = Path(self._tmp.name) / "data" / "s.sqlite"
        self.database.parent.mkdir(parents=True)
        self.cache = stammdaten.cache_path(self.database)
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        self.leaves = stammdaten_zip(Path(self._tmp.name) / "leaves.zip", KAMANN_LEAVES)
        self.stays = stammdaten_zip(Path(self._tmp.name) / "stays.zip", KAMANN_STAYS, version=1780000000)
        # One report object across rebuilds, as the offline path reuses it: a stale mark must not survive.
        the_vote = vote(member("Kamann, Uwe", "AfD", "yes"), member("Müller, Max", "AfD", "no"),
                        fractions=[fraction("AfD", yes=1, no=1)], day="2019-06-01", vote_id="501")
        report = {"validation_summary": {"speech_kinds_version": pulse_store.speech_kinds.VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None},
                  "protocol": {"id": "p19-30", "dokumentnummer": "19/30", "datum": "2019-06-01"},
                  "agenda_items": [{"index": 1, "heading": "Test", "votes": [the_vote]}]}
        self.entries = [{"report": report, "report_path": Path(self._tmp.name) / "plenarprotokoll-19-30.json"}]

    def rebuild(self, **options) -> str:
        err = io.StringIO()
        with mock.patch.dict(derive.BUNDESTAG_SIZES, {19: 2}), contextlib.redirect_stderr(err):
            build.rebuild_database_from_entries(self.database, self.entries, preserve_roster=False, **options)
        return err.getvalue()

    def state(self) -> dict:
        conn = sqlite3.connect(self.database)
        try:
            return {
                "sha256": [row[0] for row in conn.execute("SELECT sha256 FROM mdb_stammdaten_stand")],
                "moved": conn.execute("""SELECT m.display_name, p.name, l.name FROM vote_members vm JOIN mps m ON m.id = vm.mp_id
                                         JOIN parties p ON p.id = vm.party_id JOIN parties l ON l.id = vm.listed_party_id""").fetchall(),
                "kamann": conn.execute("""SELECT p.name, z.valid_from FROM mdb_zugehoerigkeiten z JOIN parties p ON p.id = z.party_id
                                          WHERE z.mdb_id = '11004700' ORDER BY z.valid_from""").fetchall(),
                "seats": conn.execute("""SELECT p.name, ps.valid_from, ps.seats FROM party_seats ps JOIN parties p ON p.id = ps.party_id
                                         ORDER BY ps.valid_from, p.name""").fetchall(),
            }
        finally:
            conn.close()

    def sha(self, body: bytes) -> str:
        return hashlib.sha256(body).hexdigest()

    # Value: protects=a store built with a file is not rebuilt without it by accident: the rebuild refuses, names the
    #   flag and leaves the store's bytes; with without_stammdaten the rebuild drops the Stand, the seat tables and
    #   every move, and clears the marks the reused report still carried (TODOS E4 deferred item 1); fails_when=a
    #   missing file only warns, or the flag keeps a stale mark; why_new=item 1; seam=rebuild_database_from_entries
    def test_a_rebuild_without_the_file_over_a_store_built_with_it_is_refused(self) -> None:
        self.cache.write_bytes(self.leaves)
        self.rebuild()
        self.assertEqual(self.state()["moved"], [("Kamann, Uwe", "fraktionslos", "AfD")])
        self.cache.unlink()
        before = self.database.read_bytes()
        with self.assertRaisesRegex(build.DatabaseRebuildError, r"--without-stammdaten") as refused:
            self.rebuild()
        self.assertIn(self.sha(self.leaves)[:12], str(refused.exception))
        self.assertIn(str(self.cache), str(refused.exception))
        self.assertEqual(self.database.read_bytes(), before)
        err = self.rebuild(without_stammdaten=True)
        self.assertEqual(self.state(), {"sha256": [], "moved": [], "kamann": [], "seats": []})
        self.assertIn("keine Sitzzahlen (MdB-Stammdaten nicht geladen)", err)

    # Value: protects=without a file and without a store built from one, a rebuild goes on with the warning: a fresh
    #   local build, a store built without a file, and a store whose schema predates the Stand table (the --repersist
    #   upgrade); fails_when=item 1's refusal reaches a store that never held the correction; why_new=item 1's
    #   contract; seam=rebuild_database_from_entries
    def test_a_rebuild_without_a_file_goes_on_where_no_file_was_used(self) -> None:
        self.assertIn("keine Sitzzahlen", self.rebuild())
        self.assertIn("keine Sitzzahlen", self.rebuild())
        self.assertEqual(self.state()["sha256"], [])
        conn = sqlite3.connect(self.database)
        conn.execute("DROP TABLE mdb_stammdaten_stand")
        conn.commit()
        conn.close()
        self.assertIn("keine Sitzzahlen", self.rebuild(upgrade=True))

    # Value: protects=the flag only permits a rebuild without a file; a cached file is still read and used;
    #   fails_when=without_stammdaten hides the file; why_new=item 1's contract (Codex plan review 5);
    #   seam=rebuild_database_from_entries
    def test_the_flag_does_not_hide_a_cached_file(self) -> None:
        self.cache.write_bytes(self.leaves)
        self.rebuild(without_stammdaten=True)
        self.assertEqual(self.state()["sha256"], [self.sha(self.leaves)])
        self.assertEqual(self.state()["moved"], [("Kamann, Uwe", "fraktionslos", "AfD")])

    # Value: protects=one rebuild reads the cached file once, so the moves, the Zugehörigkeiten, the seat counts and the
    #   Stand all come from one file even when a refresh replaces it mid-rebuild (TODOS E4 deferred item 3);
    #   fails_when=the seat step reads the file again; why_new=item 3; seam=rebuild_database_from_entries with
    #   persist_report wrapped to swap the cache
    def test_one_rebuild_reads_one_file(self) -> None:
        self.cache.write_bytes(self.leaves)
        real_read, real_persist = stammdaten.read_zip, pulse_store.persist_report
        reads = []

        def counting_read(path, *args, **kwargs):
            reads.append(path)
            return real_read(path, *args, **kwargs)

        def swapping_persist(*args, **kwargs):
            self.cache.write_bytes(self.stays)
            return real_persist(*args, **kwargs)

        with mock.patch.object(stammdaten, "read_zip", side_effect=counting_read), \
                mock.patch.object(pulse_store, "persist_report", side_effect=swapping_persist):
            self.rebuild()
        self.assertEqual(len(reads), 1)
        self.assertEqual(self.state(), {
            "sha256": [self.sha(self.leaves)],
            "moved": [("Kamann, Uwe", "fraktionslos", "AfD")],
            "kamann": [("AfD", "2017-10-24"), ("fraktionslos", "2019-01-03")],
            "seats": [("AfD", "2017-10-24", 2), ("AfD", "2019-01-03", 1), ("fraktionslos", "2019-01-03", 1)],
        })

    # Value: protects=an unreadable cached file stops the rebuild as DatabaseRebuildError with the store's bytes
    #   unchanged; fails_when=StammdatenError escapes the CLI's handler, or a half-built store is swapped in;
    #   why_new=moved from refile_entry_votes to the public entry point (item 3); seam=rebuild_database_from_entries
    def test_an_unreadable_file_stops_the_rebuild(self) -> None:
        self.cache.write_bytes(self.leaves)
        self.rebuild()
        self.cache.write_bytes(b"not a zip")
        before = self.database.read_bytes()
        with self.assertRaisesRegex(build.DatabaseRebuildError, "cannot be read"):
            self.rebuild()
        self.assertEqual(self.database.read_bytes(), before)


class StoreSchemaTests(unittest.TestCase):
    # Value: protects=a store from before the column is refused with the upgrade instruction rather than read;
    #   fails_when=require_current_schema does not look for it; why_new=schema 11; seam=require_current_schema
    def test_a_store_without_the_column_is_old(self) -> None:
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE vote_members (vote_id TEXT, mp_id TEXT, party_id TEXT, vote TEXT)")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema"):
            pulse_store.require_current_schema(conn)


if __name__ == "__main__":
    unittest.main()
