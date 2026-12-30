"""A Protokoll XML that is a first edition and stops partway through the sitting
(docs/plans/cut-protocols.md, docs/source-errors.md E16): the notice, DIP's
check of it and the list of what DIP names after the cut."""

import argparse
import copy
import hashlib
import io
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _support  # noqa: F401
import protocol_cut as cut
import reviewed_end_times
import build_site as site
import facts
import validate_store_gate as gate
import persist_store as pulse_store
import validate_dip_protocol as dip
from render.pages import abgeordnete
from render.pages import dossier as dossier_page
from render.pages import puls as puls_page

NOTICE = ('Der gesamte und damit end­gültige Stenografische Bericht der 99. Sitzung wird am '
          '13. Oktober 2026 veröffentlicht.')


def xref(rede_id, page, quadrant):
    return f'<xref ref-type="rede" rid="{rede_id}" pnr="{page}" div="{quadrant}"/>'


def redner(surname):
    return f'<redner id="1"><name><vorname>A</vorname><nachname>{surname}</nachname></name></redner>'


def protocol_root(notice=NOTICE, sitting="99", toc=None):
    """Two Reden in the Sitzungsverlauf, one in an annex printed on a later page."""
    toc = toc if toc is not None else xref("ID1", 10, "A") + xref("ID2", 12, "B") + xref("ID9", 90, "C")
    return dip.ET.fromstring(
        f'<dbtplenarprotokoll wahlperiode="21" sitzung-nr="{sitting}"><vorspann><inhaltsverzeichnis>{toc}'
        f'<p>{notice}</p></inhaltsverzeichnis></vorspann><sitzungsverlauf>'
        f'<rede id="ID1"><p>{redner("Alt")}</p></rede><rede id="ID2"><p>{redner("Berg")}</p></rede><p>{notice}</p>'
        f'</sitzungsverlauf><anlagen><rede id="ID9"/></anlagen></dbtplenarprotokoll>')


class FirstEditionNoticeTests(unittest.TestCase):
    # Value: protects=the notice is read through soft hyphens and gives its date and the last printed Rede;
    #   fails_when=a cut file is read as whole, or the cut lands on an annex Rede; why_new=new rule; seam=parser
    def test_the_notice_gives_the_announced_date_and_the_last_rede_of_the_sitzungsverlauf(self):
        self.assertEqual(cut.first_edition_notice(protocol_root()), {
            "announced": "2026-10-13",
            "last_rede": {"rede_id": "ID2", "page": 12, "quadrant": "B", "surname": "Berg"},
        })

    def test_19_55_spells_the_date_without_a_space(self):
        notice = NOTICE.replace("13. Oktober", "16.Oktober")
        # pregate-literal: VERSION=16 a date, not the speech rule
        self.assertEqual(cut.first_edition_notice(protocol_root(notice))["announced"], "2026-10-16")

    def test_a_file_without_the_notice_has_none(self):
        self.assertIsNone(cut.first_edition_notice(protocol_root(notice="Schluss: 01:07 Uhr")))

    # Value: protects=a notice naming another sitting is never taken for this one's;
    #   fails_when=a file with a foreign notice is marked or passed silently; why_new=new rule; seam=parser
    def test_a_notice_naming_another_sitting_refuses(self):
        with self.assertRaisesRegex(cut.ProtocolCutError, "21/98.*names the 99. Sitzung"):
            cut.first_edition_notice(protocol_root(sitting="98"))

    def test_two_dates_refuse(self):
        root = protocol_root()
        extra = dip.ET.SubElement(root.find("sitzungsverlauf"), "p")
        extra.text = NOTICE.replace("13. Oktober", "14. Oktober")
        with self.assertRaisesRegex(cut.ProtocolCutError, "two dates"):
            cut.first_edition_notice(root)

    # Value: protects=two Reden on one page and quadrant: the last printed is the later one in the Sitzungsverlauf,
    #   not the larger id as text ("ID9" > "ID10") nor the later Inhaltsverzeichnis line; fails_when=the cut's last
    #   Rede and its surname (which unplaced_reden discounts) name the wrong Rede; why_new=TODOS cut-protocols item 6;
    #   seam=parser
    def test_a_tie_on_one_page_and_quadrant_goes_to_the_later_rede_of_the_sitzungsverlauf(self):
        def tied(notice):
            return dip.ET.fromstring(
                f'<dbtplenarprotokoll wahlperiode="21" sitzung-nr="99"><vorspann><inhaltsverzeichnis>'
                f'{xref("ID1", 10, "A")}{xref("ID10", 12, "B")}{xref("ID9", 12, "B")}<p>{notice}</p></inhaltsverzeichnis>'
                f'</vorspann><sitzungsverlauf><rede id="ID1"><p>{redner("Alt")}</p></rede>'
                f'<rede id="ID9"><p>{redner("Neun")}</p></rede><rede id="ID10"><p>{redner("Zehn")}</p></rede>'
                f'</sitzungsverlauf></dbtplenarprotokoll>')
        self.assertEqual(cut.first_edition_notice(tied(NOTICE))["last_rede"],
                         {"rede_id": "ID10", "page": 12, "quadrant": "B", "surname": "Zehn"})
        later = [activity(f"l{n}", "Rede", f"Later Page{n}, MdB", "13A") for n in range(6)]
        self.assertEqual(cut.unmarked_cut_evidence(tied(""), later, 0, "21/99")["last_rede_id"], "ID10")

    # Value: protects=20/210's shape, an Inhaltsverzeichnis without pages: the last Rede by order, no place;
    #   fails_when=the cut falls on page 0 and every DIP Rede counts as after it; why_new=new rule; seam=parser
    def test_an_inhaltsverzeichnis_without_pages_gives_the_last_rede_without_a_place(self):
        toc = xref("ID1", "", "") + xref("ID2", "", "")
        self.assertEqual(cut.first_edition_notice(protocol_root(toc=toc))["last_rede"],
                         {"rede_id": "ID2", "page": None, "quadrant": None, "surname": "Berg"})


def activity(activity_id, kind, title, seite, person="1"):
    return {"id": activity_id, "aktivitaetsart": kind, "titel": title, "person_id": person,
            "fundstelle": {"seite": seite}}


ACTIVITIES = [
    activity("a1", "Rede", "Anna Alt, MdB, SPD", "10A", "11"),
    activity("a2", "Rede", "Bernd Berg, MdB, AfD", "12B", "12"),
    activity("a3", "Rede", "Carla Cut, MdB, SPD", "12B", "13"),
    activity("a4", "Rede", "Dora Dreher, MdB, Die Linke", "12C", "14"),
    activity("a5", "Rede", "Emil Esch, MdB, CDU/CSU", "13A", "15"),
    activity("a6", "Rede", "Petra Pau, Bundestagsvizepräs.", "13B", "16"),
    activity("a7", "Kurzintervention", "Anna Alt, MdB, SPD", "13C", "11"),
    activity("a8", "Rede (zu Protokoll gegeben)", "Emil Esch, MdB, CDU/CSU", "90C", "15"),
    activity("a9", "Rede (zu Protokoll gegeben)", "Dora Dreher, MdB, Die Linke", "91A", "14"),
]


def parsed(notice, reden=2, zu_protokoll=("Dreher",)):
    """What parse_protocol_xml gives, as far as the rule reads it."""
    speeches = [{"rede_id": f"ID{index}"} for index in range(1, reden + 1)]
    written = [{"kind": "zu_protokoll", "speaker": {"display_name": f"Dora {name}"}} for name in zu_protokoll]
    return {"first_edition": notice, "agenda_items": [{"speeches": speeches, "contributions": []}],
            "sitting_contributions": written}


NOTICE_READ = {"announced": "2026-10-13", "last_rede": {"rede_id": "ID2", "page": 12, "quadrant": "B", "surname": "Berg"}}


class ProtocolCutTests(unittest.TestCase):
    # Value: protects=the list after the cut: none in the cut's own quadrant, no chair's farewell, no Kurzintervention,
    #   and a Rede zu Protokoll only where no stored one has the name; fails_when=the 1,189 or 429 move; why_new=new rule; seam=parser
    def test_a_cut_file_lists_what_dip_names_after_its_last_rede(self):
        result = cut.protocol_cut(parsed(NOTICE_READ), ACTIVITIES)
        self.assertEqual({key: result[key] for key in ("announced", "last_rede_id", "page", "quadrant", "place_from")},
                         {"announced": "2026-10-13", "last_rede_id": "ID2", "page": 12, "quadrant": "B",
                          "place_from": "inhaltsverzeichnis"})
        self.assertEqual(result["entries"], [
            {"dip_activity_id": "a4", "kind": "rede", "dip_person_id": "14", "speaker": "Dora Dreher, MdB, Die Linke",
             "page": 12, "quadrant": "C"},
            {"dip_activity_id": "a5", "kind": "rede", "dip_person_id": "15", "speaker": "Emil Esch, MdB, CDU/CSU",
             "page": 13, "quadrant": "A"},
            {"dip_activity_id": "a8", "kind": "zu_protokoll", "dip_person_id": "15", "speaker": "Emil Esch, MdB, CDU/CSU",
             "page": 90, "quadrant": "C"},
        ])

    # Value: protects=a DIP Aktivität repeated across cursor pages counts once, and one without an id is refused;
    #   fails_when=persist stops on UNIQUE(protocol_id, dip_activity_id), or a repeat marks a whole sitting cut;
    #   why_new=ship review of steps 1-6 (Codex); seam=none
    def test_a_repeated_dip_aktivitaet_counts_once(self):
        repeated = [*ACTIVITIES, *copy.deepcopy(ACTIVITIES[3:5])]
        self.assertEqual(cut.protocol_cut(parsed(NOTICE_READ), repeated), cut.protocol_cut(parsed(NOTICE_READ), ACTIVITIES))
        self.assertIsNone(cut.protocol_cut(parsed(NOTICE_READ, reden=5, zu_protokoll=("Dreher", "Esch")), repeated))
        root = protocol_root(notice="")
        late = [activity(f"x{n}", "Rede", f"Late Speaker{n}, MdB", f"{20 + n}A") for n in range(4)]
        self.assertIsNone(cut.unmarked_cut_evidence(root, [*late, *copy.deepcopy(late)], 0, "21/99"))

    def test_a_dip_aktivitaet_without_an_id_is_refused(self):
        blank = [*ACTIVITIES, {**activity("", "Rede", "Fritz Fink, MdB, SPD", "13B", "16")}]
        with self.assertRaisesRegex(cut.ProtocolCutError, "without an id"):
            cut.protocol_cut(parsed(NOTICE_READ), blank)
        written = [*ACTIVITIES, activity("", "Rede (zu Protokoll gegeben)", "Fritz Fink, MdB, SPD", "92A", "16")]
        with self.assertRaisesRegex(cut.ProtocolCutError, "without an id"):
            cut.protocol_cut(parsed(NOTICE_READ), written)

    # Value: protects=only an id-less Aktivität that can become an entry (stored under its DIP id) stops the sitting: a
    #   Kurzintervention or a chair's farewell typed "Rede" never becomes one, so it is kept as it is; fails_when=an
    #   id-less Kurzintervention or chair farewell stops a sitting the rule would have read; why_new=TODOS
    #   cut-protocols item 10 (first half), eng review R5; seam=parser
    def test_an_id_less_dip_aktivitaet_that_can_become_no_entry_is_kept(self):
        expected = cut.protocol_cut(parsed(NOTICE_READ), ACTIVITIES)
        for kind, title in (("Kurzintervention", "Fritz Fink, MdB, SPD"), ("Rede", "Petra Pau, Bundestagsvizepräs.")):
            with self.subTest(kind=kind, title=title):
                extra = [*ACTIVITIES, activity("", kind, title, "13D", "16")]
                self.assertEqual(cut.protocol_cut(parsed(NOTICE_READ), extra), expected)

    # Value: protects=rule 3 refuses an id-less DIP Rede it counts, as protocol_cut does, instead of counting it as often
    #   as DIP lists it (six copies of one gave dip_reden_more=5, a false "looks cut"); an id-less chair farewell,
    #   Kurzintervention or Rede zu Protokoll, which rule 3 does not count, is not refused by it (protocol_cut still
    #   refuses the last, for it builds an entry from one), and a list entry that is no object is skipped; fails_when=a
    #   repeat across cursor pages makes a whole sitting look cut, rule 3 refuses what it does not count, or the
    #   isinstance guard on the list goes (a None or string entry is a traceback); why_new=TODOS "Cut rule 4 and gate check 8" items
    #   7 (Codex) and 11; seam=parser
    def test_rule_3_refuses_an_id_less_dip_rede(self):
        root = protocol_root(notice="")
        late = activity("", "Rede", "Late Speaker, MdB", "20A")
        with self.assertRaisesRegex(cut.ProtocolCutError, "21/99: DIP lists an Aktivität without an id"):
            cut.unmarked_cut_evidence(root, [copy.deepcopy(late) for _ in range(6)], 0, "21/99")
        kept = [activity("", "Rede", "Petra Pau, Bundestagsvizepräs.", "20A"),
                activity("", "Kurzintervention", "Fritz Fink, MdB, SPD", "20B")]
        self.assertIsNone(cut.unmarked_cut_evidence(root, kept * 6, 0, "21/99"))
        zu_protokoll = [activity("", cut.DIP_ZU_PROTOKOLL, "Late Speaker, MdB", "20A") for _ in range(6)]
        self.assertIsNone(cut.unmarked_cut_evidence(root, zu_protokoll, 0, "21/99"))
        # An entry that is no object (DIP's list is cached as sent) is not an Aktivität: skipped, not a traceback,
        # beside the late Reden that make the evidence.
        late_reden = [activity(f"late{n}", "Rede", "Late Speaker, MdB", "20A") for n in range(6)]
        evidence = cut.unmarked_cut_evidence(root, late_reden, 0, "21/99")
        self.assertIsNotNone(evidence)
        self.assertEqual(cut.unmarked_cut_evidence(root, [None, "x", *late_reden], 0, "21/99"), evidence)

    def test_a_file_without_the_notice_is_whole_whatever_dip_lists(self):
        # 18/3's shape: a Fragestunde after the last <rede>, no notice.
        self.assertIsNone(cut.protocol_cut(parsed(None), ACTIVITIES))

    # Value: protects=19/107, which prints the notice and is whole: DIP lists no more Reden (without the chair's) and
    #   Reden zu Protokoll than the file; fails_when=19/107 is marked, or the chair's farewells mark a whole sitting;
    #   why_new=new rule; seam=parser
    def test_a_notice_with_everything_dip_lists_is_whole(self):
        self.assertIsNone(cut.protocol_cut(parsed(NOTICE_READ, reden=5, zu_protokoll=("Dreher", "Esch")), ACTIVITIES))

    def test_one_dip_rede_more_than_the_file_marks_it(self):
        result = cut.protocol_cut(parsed(NOTICE_READ, reden=4, zu_protokoll=("Dreher", "Esch")), ACTIVITIES)
        self.assertEqual([entry["dip_activity_id"] for entry in result["entries"]], ["a4", "a5"])

    # Value: protects=a sitting DIP has not indexed yet is marked, not assumed whole; fails_when=a fresh cut Thursday
    #   counts as complete; why_new=new rule; seam=parser
    def test_no_aktivitaeten_marks_it_with_an_empty_list(self):
        result = cut.protocol_cut(parsed(NOTICE_READ, reden=40, zu_protokoll=("Dreher", "Esch")), [])
        self.assertEqual((result["last_rede_id"], result["entries"]), ("ID2", []))

    # Value: protects=20/210, whose Inhaltsverzeichnis has no pages: the place is DIP's only Rede of that speaker;
    #   fails_when=the 62 Reden of 20/210 go unlisted, or a guess places the cut; why_new=new rule; seam=parser
    def test_without_pages_the_place_is_dips_single_rede_of_the_last_speaker(self):
        notice = {**NOTICE_READ, "last_rede": {"rede_id": "ID2", "page": None, "quadrant": None, "surname": "Berg"}}
        result = cut.protocol_cut(parsed(notice), ACTIVITIES)
        self.assertEqual((result["page"], result["quadrant"], result["place_from"]), (12, "B", "dip"))
        self.assertEqual([entry["dip_activity_id"] for entry in result["entries"]], ["a4", "a5", "a8"])

    # Value: protects=a whole first edition holding a withheld Rede is not marked cut: DIP lists the withheld Rede,
    #   the file prints it; fails_when=such a sitting is marked and CUT_PROTOCOL hides WITHHELD_REDEN;
    #   why_new=TODOS cut-protocols item 2; seam=parser
    def test_withheld_reden_count_as_printed_in_the_whole_test(self):
        whole = parsed(NOTICE_READ, reden=3, zu_protokoll=("Dreher", "Esch"))
        whole["agenda_items"][0]["withheld"] = [{"rede_id": "ID4", "would_be": "speech"}, {"rede_id": "ID5", "would_be": "speech"}]
        self.assertIsNone(cut.protocol_cut(whole, ACTIVITIES))
        whole["agenda_items"][0]["withheld"] = [{"rede_id": "ID4", "would_be": "speech"}]
        self.assertEqual([e["dip_activity_id"] for e in cut.protocol_cut(whole, ACTIVITIES)["entries"]], ["a4", "a5"])

    # Value: protects=only a withheld unit that would be a Rede is printed as one: a would-be Beitrag (a Befragung
    #   question), a unit nobody has reviewed yet or the rest of a Rede printed apart (own_words) is not, so it cannot
    #   make a cut file look whole and drop the Reden DIP lists after the cut; fails_when=a withheld Beitrag fills the
    #   count and the sitting is left unmarked; why_new=TODOS cut-protocols item 15 (Codex, blocking), reads_as; seam=parser
    def test_only_a_withheld_unit_that_would_be_a_rede_counts_as_printed(self):
        cut_file = parsed(NOTICE_READ, reden=3, zu_protokoll=("Dreher", "Esch"))
        for would_be in ("beitrag", "procedural", "unreviewed", "zu_protokoll", "own_words"):
            with self.subTest(would_be=would_be):
                cut_file["agenda_items"][0]["withheld"] = [{"rede_id": "ID4", "would_be": "speech"},
                                                           {"rede_id": "ID5", "would_be": would_be}]
                self.assertEqual(cut.printed_reden(cut_file), 4)
                self.assertEqual([e["dip_activity_id"] for e in cut.protocol_cut(cut_file, ACTIVITIES)["entries"]],
                                 ["a4", "a5"])

    # Value: protects=a withheld unit that would be a Rede zu Protokoll is printed, so DIP's entry for it matches it by
    #   surname and is not listed as unprinted; fails_when=a withheld Rede zu Protokoll is counted nowhere and its DIP
    #   entry lands in unprinted_contributions; why_new=TODOS cut-protocols item 15; seam=parser
    def test_a_withheld_rede_zu_protokoll_matches_dips_entry(self):
        cut_file = parsed(NOTICE_READ)
        self.assertIn("a8", [e["dip_activity_id"] for e in cut.protocol_cut(cut_file, ACTIVITIES)["entries"]])
        cut_file["agenda_items"][0]["withheld"] = [
            {"rede_id": "A1", "would_be": "zu_protokoll", "speaker": {"display_name": "Emil Esch"}}]
        self.assertEqual([e["dip_activity_id"] for e in cut.protocol_cut(cut_file, ACTIVITIES)["entries"]], ["a4", "a5"])
        # With every DIP Rede printed, the withheld one makes the file whole.
        cut_file["agenda_items"][0]["speeches"] = [{"rede_id": f"ID{n}"} for n in range(1, 6)]
        self.assertIsNone(cut.protocol_cut(cut_file, ACTIVITIES))
        # It counts as no Rede.
        self.assertEqual(cut.printed_reden(cut_file), 5)

    # Value: protects=D7 (ADR 0007, O2): an erased written Rede, in a TOP or outside one, is still printed: DIP's entry
    #   matches it by surname, so a whole file stays whole and no unprinted entry is added; fails_when=the rule reads
    #   contributions and withheld only and the erasure marks a whole protocol cut; why_new=withheld_contributions; seam=parser
    def test_an_erased_written_rede_still_counts_as_printed(self):
        whole = parsed(NOTICE_READ, reden=5, zu_protokoll=("Dreher", "Esch"))
        self.assertIsNone(cut.protocol_cut(whole, ACTIVITIES))
        esch = whole["sitting_contributions"].pop()
        whole["sitting_withheld_contributions"] = [{**esch, "rede_id": "annex:1:2", "text": None, "reason": "erased"}]
        self.assertIsNone(cut.protocol_cut(whole, ACTIVITIES))
        dreher = whole["sitting_contributions"].pop()
        whole["agenda_items"][0]["withheld_contributions"] = [{**dreher, "rede_id": "A1", "text": None, "reason": "erased"}]
        self.assertIsNone(cut.protocol_cut(whole, ACTIVITIES))
        # A cut file lists neither as unprinted.
        cut_file = parsed(NOTICE_READ, zu_protokoll=())
        cut_file["sitting_withheld_contributions"] = [{"kind": "zu_protokoll", "speaker": {"display_name": "Emil Esch"}}]
        self.assertEqual([e["dip_activity_id"] for e in cut.protocol_cut(cut_file, ACTIVITIES)["entries"]], ["a4", "a5", "a9"])

    # Value: protects=the rule writes its own count of printed Reden into the report, so gate rule 3 judges an unmarked
    #   file by the number the rule uses (one definition); fails_when=the gate sums the counts on its own again and
    #   drifts from the rule; why_new=TODOS cut-protocols item 15, eng review R1; seam=parser
    def test_the_cut_summary_carries_the_count_of_printed_reden(self):
        cut_file = parsed(NOTICE_READ, reden=3)
        cut_file["agenda_items"][0]["withheld"] = [{"rede_id": "ID4", "would_be": "speech"},
                                                   {"rede_id": "ID5", "would_be": "beitrag"}]
        summary = cut.cut_summary(cut_file, ACTIVITIES)
        self.assertEqual((summary["printed_reden"], summary["cut_rule_version"]), (4, cut.CUT_RULE_VERSION))
        self.assertEqual(cut.cut_summary(parsed(None, reden=2), [])["printed_reden"], 2)

    # Value: protects=a cut place without a quadrant: only a later page is after it, so the last printed Rede and its
    #   page neighbours are never listed as unprinted; a DIP Rede without a quadrant on the cut's page is not after it;
    #   fails_when=the last Rede itself is listed as missing; why_new=TODOS cut-protocols item 3; seam=parser
    def test_a_cut_place_without_a_quadrant_counts_only_later_pages(self):
        notice = {**NOTICE_READ, "last_rede": {"rede_id": "ID2", "page": 12, "quadrant": None, "surname": "Berg"}}
        result = cut.protocol_cut(parsed(notice), ACTIVITIES)
        self.assertEqual([e["dip_activity_id"] for e in result["entries"] if e["kind"] == "rede"], ["a5"])
        bare = [*ACTIVITIES, activity("b1", "Rede", "Fritz Fink, MdB, SPD", "12", "17"),
                activity("b2", "Rede", "Gerd Gans, MdB, SPD", "13", "18")]
        result = cut.protocol_cut(parsed(NOTICE_READ), bare)
        self.assertEqual([e["dip_activity_id"] for e in result["entries"] if e["kind"] == "rede"], ["a4", "b2", "a5"])
        self.assertEqual([cut.after_cut(place, (12, "B")) for place in ((12, ""), (12, "C"), (13, ""), (12, "A"))],
                         [False, True, True, False])
        self.assertEqual([cut.after_cut(place, (12, "")) for place in ((12, "D"), (12, ""), (13, ""), (11, "D"))],
                         [False, False, True, False])

    # Value: protects=a DIP Aktivität that gives its place in anfangsseite and anfangsquadrant (no seite) is placed by
    #   them, and one with a page alone has no quadrant; fails_when=such an entry has no page and is never shown to lie
    #   after the cut, or is listed with a guessed quadrant; why_new=TODOS cut-protocols item 8 (coverage); seam=parser
    def test_a_dip_place_from_the_separate_page_and_quadrant_fields(self):
        separate = [*ACTIVITIES,
                    {"id": "f1", "aktivitaetsart": "Rede", "titel": "Fritz Fink, MdB, SPD", "person_id": "17",
                     "fundstelle": {"anfangsseite": "14", "anfangsquadrant": "c"}},
                    {"id": "f2", "aktivitaetsart": "Rede", "titel": "Gerd Gans, MdB, SPD", "person_id": "18",
                     "fundstelle": {"anfangsseite": "15"}}]
        entries = cut.protocol_cut(parsed(NOTICE_READ), separate)["entries"]
        self.assertEqual([(e["dip_activity_id"], e["page"], e["quadrant"]) for e in entries if e["kind"] == "rede"],
                         [("a4", 12, "C"), ("a5", 13, "A"), ("f1", 14, "C"), ("f2", 15, None)])

    # Value: protects=rule 3 needs both of its counts at RULE3_MIN: 4 DIP Reden after the last <rede>, or 4 more than the
    #   file prints, is no evidence; fails_when=a whole file with a few late DIP Reden stops the gate; why_new=TODOS
    #   cut-protocols item 8 (coverage); seam=parser
    def test_rule_3_needs_both_counts_at_its_threshold(self):
        root = protocol_root(notice="")
        before = [activity(f"b{n}", "Rede", f"Before Page{n}, MdB", "11A") for n in range(6)]
        after = [activity(f"l{n}", "Rede", f"Later Page{n}, MdB", "13A") for n in range(6)]
        self.assertIsNone(cut.unmarked_cut_evidence(root, [*before, *after[:4]], 0, "21/99"))
        self.assertIsNone(cut.unmarked_cut_evidence(root, after, 2, "21/99"))
        self.assertEqual(cut.unmarked_cut_evidence(root, after[:5], 0, "21/99"),
                         {"last_rede_id": "ID2", "dip_reden_after": 5, "dip_reden_more": 5})

    def test_rule_3_counts_only_later_pages_without_a_quadrant(self):
        root = protocol_root(notice="", toc=xref("ID1", 10, "A") + xref("ID2", 12, ""))
        same_page = [activity(f"s{n}", "Rede", f"Same Page{n}, MdB", "12C") for n in range(6)]
        self.assertIsNone(cut.unmarked_cut_evidence(root, same_page, 0, "21/99"))
        later = [activity(f"l{n}", "Rede", f"Later Page{n}, MdB", "13A") for n in range(6)]
        self.assertEqual(cut.unmarked_cut_evidence(root, later, 0, "21/99")["dip_reden_after"], 6)

    # Value: protects=the count of DIP Reden after the cut is exact only where no DIP Rede lies at the cut's place
    #   besides the last printed one; the rest are counted as unplaced, so a page can say "mindestens" there and
    #   nowhere else; fails_when=a reader takes a floor for the number missing, or a dossier says "0 Reden fehlen" for
    #   a sitting DIP lists more Reden of; why_new=code review of steps 7-10, finding 2; seam=parser
    def test_dip_reden_at_the_cut_place_besides_the_last_printed_one_are_unplaced(self):
        # a3 shares 12B with Berg's last printed Rede: before or after it, the quadrant cannot say.
        self.assertEqual(cut.protocol_cut(parsed(NOTICE_READ), ACTIVITIES)["unplaced_reden"], 1)
        alone = [a for a in ACTIVITIES if a["id"] != "a3"]
        self.assertEqual(cut.protocol_cut(parsed(NOTICE_READ), alone)["unplaced_reden"], 0)
        # Without a quadrant the cut's whole page is its place: a3 and a4 are unplaced, Berg's own Rede is not.
        notice = {**NOTICE_READ, "last_rede": {"rede_id": "ID2", "page": 12, "quadrant": None, "surname": "Berg"}}
        self.assertEqual(cut.protocol_cut(parsed(notice), ACTIVITIES)["unplaced_reden"], 2)
        # A DIP Rede without a page, or without a quadrant on the cut's page, cannot be placed either; one on the cut's
        # page in an earlier quadrant is printed.
        extra = [*alone, activity("n1", "Rede", "Nora Nopage, MdB, SPD", ""),
                 activity("n2", "Rede", "Olga Ohne, MdB, SPD", "12"), activity("n3", "Rede", "Paul Prior, MdB, SPD", "12A")]
        self.assertEqual(cut.protocol_cut(parsed(NOTICE_READ, reden=4), extra)["unplaced_reden"], 2)
        # No DIP Rede at the place matches the last speaker: every one there is unplaced.
        stranger = [activity("s1", "Rede", "Sara Stranger, MdB, SPD", "12B"), *ACTIVITIES[3:]]
        self.assertEqual(cut.protocol_cut(parsed(NOTICE_READ, reden=0), stranger)["unplaced_reden"], 1)

    def test_a_sitting_dip_has_not_indexed_has_no_count_of_unplaced_reden(self):
        self.assertIsNone(cut.protocol_cut(parsed(NOTICE_READ, reden=40), [])["unplaced_reden"])

    def test_without_pages_two_dip_reden_of_the_last_speaker_refuse(self):
        notice = {**NOTICE_READ, "last_rede": {"rede_id": "ID2", "page": None, "quadrant": None, "surname": "Berg"}}
        twice = [*ACTIVITIES, activity("b1", "Rede", "Bernd Berg, MdB, AfD", "14A", "12")]
        with self.assertRaisesRegex(cut.ProtocolCutError, "2 DIP Reden of Berg"):
            cut.protocol_cut(parsed(notice), twice)


FIXTURE_NOTICE = ('<p klasse="J">Der gesamte und damit endgültige Stenografische Bericht der 999. Sitzung wird am '
                  '21. Mai 2024 veröffentlicht.</p>')


def cut_fixture_xml():
    """tests/fixtures/protocol.xml (20/999, Reden R1 to R3 on 101 A to 103 B) as a first edition."""
    xml = (_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8")
    return xml.replace("</sitzungsverlauf>", f"{FIXTURE_NOTICE}</sitzungsverlauf>").replace("<xref ", '<xref ref-type="rede" ')


def report_of(parsed, aktivitaeten):
    return {"protocol": {"dokumentnummer": "20/999"},
            "agenda_items": [{"index": top["index"], **dip.xml_top_fields(top), "api": dip.no_api_fields(), "votes": []}
                             for top in parsed["agenda_items"]],
            "api_records": {"aktivitaeten": aktivitaeten}, "validation_summary": {}}


class ParsedReportTests(unittest.TestCase):
    # Value: protects=both paths that read a report's XML record the cut, so an offline replay marks what an online
    #   build marks; fails_when=--offline --repersist leaves protocol_cut unset; why_new=new rule; seam=parser
    def test_a_reparsed_report_records_the_cut_and_the_rule_version(self):
        parsed = dip.parse_protocol_xml(cut_fixture_xml())
        self.assertEqual(parsed["first_edition"]["last_rede"]["rede_id"], "R3")
        printed = [activity(f"r{n}", "Rede", f"{name}, MdB", seite) for n, (name, seite) in
                   enumerate((("Ada Lovelace", "101A"), ("Bruno Beispiel", "102C"), ("Clara Kontrolle", "103B")))]
        report = report_of(parsed, [*printed, activity("x1", "Rede", "Dora Dreher, MdB, Die Linke", "104A", "14")])
        dip.reparse_report_xml(report, parsed)
        summary = report["validation_summary"]
        self.assertEqual((summary["cut_rule_version"], summary["printed_reden"]), (cut.CUT_RULE_VERSION, 3))  # pregate-literal: CUT_RULE_VERSION=3 the 3 is a speech count; the version comes from the constant
        self.assertEqual((summary["protocol_cut"]["page"], summary["protocol_cut"]["quadrant"]), (103, "B"))
        self.assertEqual([e["dip_activity_id"] for e in summary["protocol_cut"]["entries"]], ["x1"])

    # Value: protects=an online build records the cut, the rule's version and its count of printed Reden from DIP's
    #   Aktivitäten, as the offline re-parse does; fails_when=an online build leaves the cut keys out and the sitting
    #   is re-read on every replay, or gate rule 3 finds no count; why_new=TODOS cut-protocols item 8 (coverage), R1;
    #   seam=fetch_text and enrich_with_api stubbed; no_claim=build_report's refusal of a cut the rule cannot read
    #   (session 2's change)
    def test_an_online_build_records_the_cut_the_rule_version_and_the_printed_reden(self):
        import io
        from types import SimpleNamespace

        def enrich(client, protocol, parsed_xml, *args, **kwargs):
            return {"agenda_items": [{**top, "api": dip.no_api_fields()} for top in parsed_xml["agenda_items"]],
                    "api_totals": {}, "api_records": {"aktivitaeten": copy.deepcopy(CUT_AKTIVITAETEN)}, "warnings": [],
                    "sampled_people": [], "sitting_votes": [], "acquisition": {}}

        protocol = {"id": "p1", "dokumentnummer": "20/999",
                    "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/20/20999.xml"}}
        args = SimpleNamespace(api_key="test", sleep=0, person_limit=0, vote_scan_pages=0, limit_tops=None)
        with mock.patch.object(dip, "fetch_text", return_value=cut_fixture_xml()), \
                mock.patch.object(dip, "enrich_with_api", side_effect=enrich), mock.patch("sys.stderr", new_callable=io.StringIO):
            summary = dip.build_report(args, protocol)["validation_summary"]
        self.assertEqual((summary["cut_rule_version"], summary["printed_reden"]), (cut.CUT_RULE_VERSION, 3))  # pregate-literal: CUT_RULE_VERSION=3 the 3 is a speech count; the version comes from the constant
        self.assertEqual(([e["dip_activity_id"] for e in summary["protocol_cut"]["entries"]],
                          summary["protocol_cut"]["unplaced_reden"]), (["x1", "x2"], 0))

    def test_a_whole_file_records_no_cut(self):
        parsed = dip.parse_protocol_xml((_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8"))
        self.assertIsNone(parsed["first_edition"])
        report = report_of(parsed, [])
        dip.reparse_report_xml(report, parsed)
        self.assertEqual(report["validation_summary"]["protocol_cut"], None)

    # Value: protects=a report cached before the rule (or under an older one) is re-read, never taken as whole;
    #   fails_when=--offline --repersist skips the 806 reports and no sitting is marked; why_new=new rule; seam=build
    def test_a_report_without_the_rule_version_is_stale_for_the_cut(self):
        report = _support.stamp_reviewed({"protocol": {"dokumentnummer": "20/999"}, "validation_summary": {}})
        del report["validation_summary"]["cut_rule_version"]
        self.assertIn("cut", site.stale_causes(report))
        report["validation_summary"]["cut_rule_version"] = cut.CUT_RULE_VERSION
        self.assertNotIn("cut", site.stale_causes(report))
        # Rule 1 counted a withheld Rede as missing and placed a quadrant-less cut on page 0 of its quadrant
        # (TODOS cut-protocols items 2, 3 and 9): a report read under it is re-read.
        report["validation_summary"]["cut_rule_version"] = 1
        self.assertIn("cut", site.stale_causes(report))
        # Rule 2 gave no count of the DIP Reden a cut cannot place (code review of steps 7 to 10, finding 2).
        report["validation_summary"]["cut_rule_version"] = 2
        self.assertIn("cut", site.stale_causes(report))
        # Rule 3 counted every withheld unit as a printed Rede and wrote no count of its own (TODOS cut-protocols
        # item 15).
        report["validation_summary"]["cut_rule_version"] = 3  # pregate-literal: CUT_RULE_VERSION=3 rule 3 is the old version this test feeds in on purpose
        self.assertIn("cut", site.stale_causes(report))
        self.assertGreater(cut.CUT_RULE_VERSION, 3)  # pregate-literal: CUT_RULE_VERSION=3 asserts the rule moved past version 3


class RefusalTests(unittest.TestCase):
    """A file or a DIP list the cut rule cannot place stops the run with a fix that fits it: a re-fetch of the
    same files gives the same refusal."""

    PROTOCOL = {"id": "p1", "dokumentnummer": "20/999",
                "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/20/20999.xml"}}
    NO_ID = [{"aktivitaetsart": "Rede", "titel": "Ada Lovelace, MdB", "fundstelle": {"seite": "101A"}}]

    @staticmethod
    def other_sitting():
        xml = cut_fixture_xml()
        assert "Bericht der 999. Sitzung" in xml
        return xml.replace("Bericht der 999. Sitzung", "Bericht der 998. Sitzung")

    # Value: protects=an offline replay a cut refusal stops names the cause and its fix; fails_when=it says the file is
    #   not the Plenarprotokoll XML and to delete it, which a re-fetch undoes; why_new=TODOS cut review item 1;
    #   seam=reparse_cached_xml
    def test_the_replay_gives_the_refusal_its_own_fix(self):
        cases = (("notice names another sitting", self.other_sitting(), [], "names the 998. Sitzung"),
                 ("Aktivität without an id", cut_fixture_xml(), self.NO_ID, "without an id"))
        for name, xml, aktivitaeten, said in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                path = site.xml_cache_path(Path(tmp), "20/999")
                path.parent.mkdir(parents=True)
                path.write_text(xml, encoding="utf-8")
                report = report_of(dip.parse_protocol_xml(cut_fixture_xml()), aktivitaeten)
                with self.assertRaises(site.CachedReportError) as caught:
                    site.reparse_cached_xml(Path(tmp), [{"report": report}])
                self.assertIn(said, str(caught.exception))
                self.assertEqual(caught.exception.fix, f"Fix: {cut.REFUSAL_FIX}")
                self.assertNotIn("is not the Plenarprotokoll XML", str(caught.exception))
                self.assertNotIn("--fetch-xml", str(caught.exception) + caught.exception.fix)

    # Value: protects=an online build refuses the source with the same fix, for the notice at parse time and for DIP's
    #   list after the enrichment; fails_when=the second escapes as a traceback; why_new=TODOS cut review item 1;
    #   seam=fetch_text and enrich_with_api stubbed
    def test_the_online_build_refuses_the_source_with_the_fix(self):
        enrichment = {"agenda_items": [], "warnings": [], "sampled_people": [], "sitting_votes": [],
                      "api_totals": {}, "api_records": {"aktivitaeten": self.NO_ID}}
        args = SimpleNamespace(api_key="test", sleep=0, person_limit=0, vote_scan_pages=0, limit_tops=None)
        cases = (("at parse time", self.other_sitting(), "names the 998. Sitzung"),
                 ("after the enrichment", cut_fixture_xml(), "without an id"))
        for name, xml, said in cases:
            with self.subTest(name), mock.patch.object(dip, "fetch_text", return_value=xml), \
                    mock.patch.object(dip, "enrich_with_api", return_value=enrichment), \
                    mock.patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(dip.DipError) as raised:
                dip.build_report(args, protocol=self.PROTOCOL)
            self.assertTrue(raised.exception.source_rejected)
            self.assertIn(said, str(raised.exception))
            self.assertIn(cut.REFUSAL_FIX, str(raised.exception))

    # Value: protects=an online build refuses a <zitat> the parser cannot unwrap as a source refusal with its fix, as
    #   the replay does; fails_when=the generic branch prints the cause alone and the reader re-fetches the same file;
    #   why_new=TODOS "Cut Protokoll files, steps 1 to 6" item 1 (left); seam=fetch_text stubbed
    def test_the_online_build_gives_a_quote_refusal_its_fix(self):
        args = SimpleNamespace(api_key="test", sleep=0, person_limit=0, vote_scan_pages=0, limit_tops=None)
        for quote, said in (('<p>Er sagte: <zitat><p klasse="Z">1</p></zitat></p>', "a <zitat> inside a <p>"),
                            ("<zitat>Lose Worte</zitat>", "text in a <zitat> outside a paragraph")):
            xml = cut_fixture_xml().replace("</rede>", quote + "</rede>", 1)
            with self.subTest(said), mock.patch.object(dip, "fetch_text", return_value=xml), \
                    mock.patch.object(dip, "enrich_with_api", side_effect=AssertionError("no DIP request")), \
                    mock.patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(dip.DipError) as raised:
                dip.build_report(args, protocol=self.PROTOCOL)
            self.assertTrue(raised.exception.source_rejected)
            self.assertIn(said, str(raised.exception))
            self.assertIn(dip.QUOTE_SHAPE_FIX.format(number="20/999"), str(raised.exception))


CUT = {"announced": "2026-10-13", "last_rede_id": "R3", "page": 103, "quadrant": "B", "place_from": "inhaltsverzeichnis",
       "unplaced_reden": 0, "entries": [
           {"dip_activity_id": "x1", "kind": "rede", "dip_person_id": "8173", "speaker": "Dora Dreher, MdB, Die Linke",
            "page": 104, "quadrant": "A"},
           {"dip_activity_id": "x2", "kind": "zu_protokoll", "dip_person_id": None, "speaker": "Emil Esch, MdB, CDU/CSU",
            "page": None, "quadrant": None},
       ]}


def cut_report(protocol_cut=CUT):
    report = json.loads((_support.FIXTURES / "report.json").read_text(encoding="utf-8"))
    summary = report.setdefault("validation_summary", {})
    summary.update({"protocol_cut": copy.deepcopy(protocol_cut), "cut_rule_version": cut.CUT_RULE_VERSION,
                    "speech_kinds_version": dip.speech_kinds.VERSION})
    return _support.stamp_reviewed(report)


class StoreTests(unittest.TestCase):
    def store(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = pulse_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        return conn

    # Value: protects=a cut sitting is marked in protocols and its DIP entries are rows of their own, never Reden;
    #   fails_when=the mark or the 1,618 rows are lost, or they land in speeches/contributions; why_new=schema 16; seam=persist
    def test_a_cut_sitting_is_marked_and_its_dip_entries_are_stored_apart(self):
        conn = self.store()
        pulse_store.persist_report(conn, cut_report(), None)
        self.assertEqual(tuple(map(tuple, conn.execute("SELECT xml_cut, xml_final_announced, xml_last_rede_id FROM protocols"))),
                         ((1, "2026-10-13", "R3"),))
        rows = [tuple(r) for r in conn.execute(
            "SELECT protocol_id, dip_activity_id, kind, mp_id, dip_person_id, speaker, page, page_quadrant "
            "FROM unprinted_contributions ORDER BY dip_activity_id")]
        self.assertEqual(rows, [
            ("pp-test-1", "x1", "rede", None, "8173", "Dora Dreher, MdB, Die Linke", 104, "A"),
            ("pp-test-1", "x2", "zu_protokoll", None, None, "Emil Esch, MdB, CDU/CSU", None, None),
        ])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM speeches WHERE text LIKE '%Dreher%'").fetchone()[0], 0)

    # Value: protects=the store keeps how many DIP Reden a cut cannot place, and NULL where DIP has not indexed the
    #   sitting, so the export says "mindestens" or "offen" instead of an exact 0; fails_when=an unindexed sitting
    #   exports as 0 Reden missing; why_new=code review of steps 7-10, findings 1 and 2; seam=persist
    def test_the_store_keeps_the_unplaced_reden_and_null_for_a_sitting_dip_has_not_indexed(self):
        conn = self.store()
        pulse_store.persist_report(conn, cut_report({**CUT, "unplaced_reden": 2}), None)
        self.assertEqual(conn.execute("SELECT xml_cut, xml_cut_unplaced_reden FROM protocols").fetchone()[:], (1, 2))
        pulse_store.persist_report(conn, cut_report({**CUT, "unplaced_reden": None, "entries": []}), None)
        self.assertEqual(conn.execute("SELECT xml_cut, xml_cut_unplaced_reden FROM protocols").fetchone()[:], (1, None))
        pulse_store.persist_report(conn, cut_report(None), None)
        self.assertEqual(conn.execute("SELECT xml_cut, xml_cut_unplaced_reden FROM protocols").fetchone()[:], (0, None))

    # Value: protects=a cached report cut under rule 2 (no unplaced_reden key) persists with NULL, and the store's
    #   rule-version check then asks for a replay instead of a KeyError traceback; fails_when=persist stops on
    #   cut["unplaced_reden"]; why_new=TODOS cut-protocols item 16e; seam=persist
    def test_a_cut_from_an_older_rule_without_unplaced_reden_persists_null_and_reads_stale(self):
        conn = self.store()
        old = {key: value for key, value in CUT.items() if key != "unplaced_reden"}
        report = cut_report(old)
        report["validation_summary"]["cut_rule_version"] = 2
        pulse_store.persist_report(conn, report, None)
        self.assertEqual(conn.execute("SELECT xml_cut, xml_cut_unplaced_reden FROM protocols").fetchone()[:], (1, None))
        with self.assertRaisesRegex(RuntimeError, "cut Protokoll files"):
            pulse_store.require_current_speech_rules(conn)

    def test_a_schema_16_store_is_refused(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE protocols (id TEXT PRIMARY KEY, document_number TEXT, xml_header_json TEXT, "
                     "xml_cut INTEGER, sitting_end_corrected TEXT)")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema"):
            pulse_store.initialize(conn)
        conn.close()

    def test_a_whole_sitting_has_no_mark_and_a_repersist_drops_old_rows(self):
        conn = self.store()
        pulse_store.persist_report(conn, cut_report(), None)
        pulse_store.persist_report(conn, cut_report(None), None)
        self.assertEqual(tuple(map(tuple, conn.execute("SELECT xml_cut, xml_final_announced, xml_last_rede_id FROM protocols"))),
                         ((0, None, None),))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM unprinted_contributions").fetchone()[0], 0)

    # Value: protects=the person of an entry resolves by DIP person id after every report and the roster are in,
    #   so the order of sittings never decides it; fails_when=an entry persisted before its person's mps row stays
    #   unbound, or a fresh and an incremental build differ; why_new=new table; seam=persist
    def test_entries_bind_to_the_mps_row_of_their_dip_person_once_all_are_in(self):
        conn = self.store()
        pulse_store.persist_report(conn, cut_report(), None)
        mp_id = conn.execute("SELECT id FROM mps ORDER BY id LIMIT 1").fetchone()[0]
        conn.execute("UPDATE mps SET dip_person_id = '8173' WHERE id = ?", (mp_id,))
        pulse_store.resolve_unprinted_people(conn)
        self.assertEqual([tuple(r) for r in conn.execute(
            "SELECT dip_activity_id, mp_id FROM unprinted_contributions ORDER BY 1")], [("x1", mp_id), ("x2", None)])

    # Value: protects=a store persisted under another cut rule is stale, as one under another speech rule is;
    #   fails_when=a store from an older rule reads as current and its marks are wrong; why_new=new rule; seam=persist
    def test_a_store_under_another_cut_rule_is_stale(self):
        conn = self.store()
        pulse_store.persist_report(conn, cut_report(), None)
        pulse_store.require_current_speech_rules(conn)
        conn.execute("UPDATE speech_rule_inputs SET cut_rule_version = ?", (cut.CUT_RULE_VERSION - 1,))
        with self.assertRaisesRegex(RuntimeError, "cut Protokoll files"):
            pulse_store.require_current_speech_rules(conn)

    def test_a_schema_15_store_is_refused(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE protocols (id TEXT PRIMARY KEY, document_number TEXT, xml_header_json TEXT)")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema"):
            pulse_store.initialize(conn)
        conn.close()


def judged(number="21/99", protocol_cut=None, header=None, **summary):
    """A cached report as completeness_from_reports reads it: parsed, no withheld
    Rede, votes acquired."""
    report = {
        "protocol": {"dokumentnummer": number,
                     "xml_header": {"sitzung_start": "09:00", "sitzung_end": "01:07"} if header is None else header},
        "validation_summary": {"xml_speech_count": 3, "withheld_unit_count": 0, "withheld_rede_count": 0, "protocol_cut": protocol_cut,
                               "cut_rule_version": cut.CUT_RULE_VERSION, "roll_call_scan_end": "list_end", **summary},
        "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": "2026-10-09T10:00:00Z"}},
        "api_records": {"aktivitaeten": copy.deepcopy(ACTIVITIES)},
    }
    return report


class CompletenessTests(unittest.TestCase):
    # Value: protects=a cut sitting is incomplete for speeches with its own reason, and its votes are not touched;
    #   fails_when=the 31 weeks and 20 months of the plan stay complete; why_new=new rule; seam=facts
    def test_a_cut_sitting_is_incomplete_for_speeches_only(self):
        state = facts.completeness_from_reports([judged(protocol_cut=CUT)])["21/99"]
        self.assertEqual((state["speeches"], state["reasons"]["speeches"]), (False, facts.CUT_PROTOCOL))
        self.assertTrue(state["votes"])
        self.assertTrue(state["times"])

    # Value: protects=a cut sitting DIP has not indexed yet carries a reason of its own, so a re-fetch can read its
    #   Aktivitäten (which may show it whole, as 19/107); fails_when=it stays marked with an empty list for good;
    #   why_new=review of steps 1-6; seam=facts
    def test_a_cut_dip_has_not_indexed_has_its_own_reason(self):
        report = judged(protocol_cut=CUT)
        report["api_records"]["aktivitaeten"] = []
        state = facts.completeness_from_reports([report])["21/99"]
        self.assertEqual((state["speeches"], state["reasons"]["speeches"]), (False, facts.CUT_PROTOCOL_UNINDEXED))
        del report["api_records"]
        state = facts.completeness_from_reports([report])["21/99"]
        self.assertEqual(state["reasons"]["speeches"], facts.CUT_PROTOCOL_UNINDEXED)

    def test_a_cut_outranks_withheld_reden(self):
        state = facts.completeness_from_reports([judged(protocol_cut=CUT, withheld_unit_count=2, withheld_rede_count=2)])["21/99"]
        self.assertEqual(state["reasons"]["speeches"], facts.CUT_PROTOCOL)

    # Value: protects=a report cached before the rule never reads as whole; fails_when=an old report with no
    #   protocol_cut key counts its week complete; why_new=new rule; seam=facts
    def test_a_report_without_the_cut_check_is_unknown_and_incomplete(self):
        report = judged()
        del report["validation_summary"]["protocol_cut"]
        state = facts.completeness_from_reports([report])["21/99"]
        self.assertEqual((state["speeches"], state["reasons"]["speeches"]), (False, "no cut check (report predates it)"))

    def test_a_whole_sitting_is_complete(self):
        state = facts.completeness_from_reports([judged()])["21/99"]
        self.assertEqual((state["speeches"], state["votes"], state["times"]), (True, True, True))

    # Value: protects=basis times: a cut file still prints both times, and 18/23, which prints no end, is incomplete
    #   for laengste-sitzung whatever its Reden; fails_when=laengste-sitzung loses the cut weeks or keeps 18/23;
    #   why_new=D2; seam=facts
    def test_times_need_both_times_of_a_parsed_xml(self):
        no_end = facts.completeness_from_reports([judged("18/23", header={"sitzung_start": "09:00", "sitzung_end": ""})])
        self.assertEqual((no_end["18/23"]["times"], no_end["18/23"]["reasons"]["times"]), (False, facts.NO_SITTING_TIMES))
        self.assertTrue(no_end["18/23"]["speeches"])
        unparsed = judged("18/24")
        del unparsed["validation_summary"]["xml_speech_count"]
        state = facts.completeness_from_reports([unparsed])["18/24"]
        self.assertEqual((state["times"], state["reasons"]["times"]), (False, "XML not parsed"))

    # Value: protects=19 WP 19 heads print "13.00", "2.09" or "13.00 Uhr": both times are there, so the sitting
    #   counts for times and the SQL reads its length; fails_when=2019-W07 and 2019-W39 are withheld, or a longer
    #   sitting is skipped (19/124, 9.00 to 2.09, 1,029 minutes); why_new=the times basis; seam=facts
    def test_times_printed_with_a_dot_count(self):
        state = facts.completeness_from_reports([judged("19/124", header={"sitzung_start": "9.00", "sitzung_end": "2.09"}),
                                                 judged("19/117", header={"sitzung_start": "13.00 Uhr", "sitzung_end": "17:05"}),
                                                 judged("19/1", header={"sitzung_start": "ab:cd", "sitzung_end": "17:05"})])
        self.assertEqual((state["19/124"]["times"], state["19/117"]["times"], state["19/1"]["times"]), (True, True, False))
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE protocols (id, document_number, date, pdf_url, xml_header_json, sitting_end_corrected)")
        for number, start, end in (("19/124", "9.00", "2.09"), ("19/117", "13.00 Uhr", "17:05"), ("19/1", "ab:cd", "17:05")):
            conn.execute("INSERT INTO protocols VALUES (?, ?, '2019-11-07', NULL, ?, NULL)",
                         (number, number, json.dumps({"sitzung_start": start, "sitzung_end": end})))
        sql = facts.REGISTRY_BY_ID["laengste-sitzung"]["sql"]
        self.assertEqual(dict(conn.execute(f"SELECT document_number, value FROM ({sql})")),
                         {"19/124": 1029, "19/117": 245, "19/1": None})

    def test_laengste_sitzung_is_judged_by_times(self):
        metric = facts.REGISTRY_BY_ID["laengste-sitzung"]
        self.assertEqual((metric["coverage"], metric["version"]), ("times", 2))
        facts.validate_registry(facts.ALL_REGISTRY)

    # Value: protects=the note a withheld Fakt shows names the cut file, and the times domain has words;
    #   fails_when=gap_note raises a KeyError on times or words a cut as "Reden nicht erfasst"; why_new=new reason; seam=facts
    def test_the_gap_notes_name_the_cut_file_and_missing_times(self):
        self.assertEqual(facts.gap_note([{"document_number": "21/99", "date": "2026-10-08", "reason": facts.CUT_PROTOCOL}],
                                        "speeches"), "Sitzung 21/99: Protokolldatei abgebrochen")
        self.assertEqual(facts.gap_note([{"document_number": "21/99", "date": "2026-10-08",
                                          "reason": facts.CUT_PROTOCOL_UNINDEXED}], "speeches"),
                         "Sitzung 21/99: Protokolldatei abgebrochen")
        self.assertEqual(facts.gap_note([{"document_number": "18/23", "date": "2014-03-20",
                                          "reason": facts.NO_SITTING_TIMES}], "times"),
                         "Sitzung 18/23: Beginn oder Ende nicht im Protokoll")


def end_entry(**overrides):
    entry = {"sitting": "20/999", "xml_end": "12:00", "end": "11:58",
             "pdf_url": "https://dserver.bundestag.de/btp/20/20999.pdf", "pdf_md5": "8eea57bbf4299710b4dabd82d557abfb",
             "pdf_page": 214, "reason": "the PDF prints (Schluss: 11.58 Uhr)"}
    entry.update(overrides)
    return entry


class ReviewedEndTimesListTests(unittest.TestCase):
    # Value: protects=the list is read whole and refuses anything it cannot apply; fails_when=a typo moves a
    #   published duration, or a refusal is a ValueError a caller swallows; why_new=D2 list; seam=list
    def test_the_shipped_list_holds_the_four_corrections(self):
        entries = reviewed_end_times.load()
        self.assertEqual([(e.sitting, e.xml_end, e.end, e.pdf_page) for e in entries], [
            ("19/55", "01:30", "01:28", 214), ("20/178", "23:11", "23:12", 203),
            ("21/89", "23:36", "23:37", 206), ("21/96", "00:16", "00:15", 214)])

    def test_malformed_entries_refuse(self):
        for broken in ({"entries": [end_entry(end="1.28")]}, {"entries": [end_entry(pdf_md5="xyz")]},
                       {"entries": [end_entry(pdf_page=0)]}, {"entries": [end_entry(pdf_url="http://evil.test/a.pdf")]},
                       {"entries": [{**end_entry(), "extra": 1}]}, {"entries": [end_entry(reason="")]},
                       {"entries": [end_entry(sitting="20/999/1")]}, [], {"entries": None}):
            with self.subTest(broken=broken), self.assertRaises(reviewed_end_times.ReviewedEndTimesError):
                reviewed_end_times.check(broken)
        self.assertFalse(issubclass(reviewed_end_times.ReviewedEndTimesError, ValueError))

    # Value: protects=a missing, unreadable or malformed list stops the run with a ReviewedEndTimesError naming the
    #   file, never a raw OSError or a list read as empty; fails_when=a deleted list silently drops the four corrected
    #   ends, or a traceback replaces the fix; why_new=TODOS cut-protocols item 8 (coverage); seam=list
    def test_a_missing_unreadable_or_malformed_list_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "binary.json").write_bytes(b'{"entries": ["\xff"]}')
            (folder / "broken.json").write_text('{"entries": [', encoding="utf-8")
            for name, message in (("absent.json", "is missing; it is checked in"), (".", "cannot be read"),
                                  ("binary.json", "cannot be read"), ("broken.json", "is not valid JSON")):
                with self.subTest(name), self.assertRaisesRegex(reviewed_end_times.ReviewedEndTimesError, message):
                    reviewed_end_times.load(folder / name)

    def test_a_repeated_sitting_and_an_end_equal_to_the_xml_refuse(self):
        with self.assertRaisesRegex(reviewed_end_times.ReviewedEndTimesError, "twice"):
            reviewed_end_times.check({"entries": [end_entry(), end_entry(end="11:57")]})
        with self.assertRaisesRegex(reviewed_end_times.ReviewedEndTimesError, "equals xml_end"):
            reviewed_end_times.check({"entries": [end_entry(end="12:00")]})


def timed_report(end="12:00"):
    report = cut_report(None)
    report["protocol"]["xml_header"].update({"sitzung_start": "09:00", "sitzung_end": end})
    return report


class CorrectedEndTimeStoreTests(unittest.TestCase):
    def store(self):
        return StoreTests.store(self)

    # Value: protects=the corrected end lands beside the XML head, which stays as printed; fails_when=the head is
    #   overwritten (a reader comparing with the XML finds another time) or the entry is not applied; why_new=D2; seam=persist
    def test_persist_applies_an_entry_and_leaves_the_xml_head_alone(self):
        conn = self.store()
        with reviewed_end_times.using(reviewed_end_times.check({"entries": [end_entry()]})):
            pulse_store.persist_report(conn, timed_report(), None)
        row = conn.execute("SELECT sitting_end_corrected, json_extract(xml_header_json, '$.sitzung_end') FROM protocols").fetchone()
        self.assertEqual(tuple(row), ("11:58", "12:00"))

    def test_a_sitting_without_an_entry_keeps_no_correction(self):
        conn = self.store()
        with reviewed_end_times.using(reviewed_end_times.check({"entries": [end_entry(sitting="21/1")]})):
            pulse_store.persist_report(conn, timed_report(), None)
        self.assertIsNone(conn.execute("SELECT sitting_end_corrected FROM protocols").fetchone()[0])

    # Value: protects=an entry whose XML end no longer matches stops the run, so a replaced file is noticed and the
    #   entry deleted and the sitting fetched again; fails_when=a correction is applied to a file it was not read against, or the
    #   advice leaves out the fetch, so that a kept report of the old file loses its correction; why_new=D2; seam=persist
    def test_persist_refuses_an_entry_whose_xml_end_changed(self):
        conn = self.store()
        with reviewed_end_times.using(reviewed_end_times.check({"entries": [end_entry()]})):
            with self.assertRaisesRegex(reviewed_end_times.ReviewedEndTimesError, "20/999 corrects the end 12:00.*prints '12:01'.*--document-number 20/999"):
                pulse_store.persist_report(conn, timed_report("12:01"), None)

    # Value: protects=a store persisted under other entries is stale and asks for a replay; fails_when=an edit of
    #   the list leaves an old duration in the store; why_new=D2; seam=persist
    def test_a_store_under_other_entries_is_stale(self):
        conn = self.store()
        with reviewed_end_times.using(reviewed_end_times.check({"entries": [end_entry()]})):
            pulse_store.persist_report(conn, timed_report(), None)
            pulse_store.require_current_speech_rules(conn)
        with reviewed_end_times.using([]):
            with self.assertRaisesRegex(RuntimeError, "20/999.*reviewed_end_times.json"):
                pulse_store.require_current_speech_rules(conn)

    # Value: protects=laengste-sitzung reads the corrected end: 19/55's shape, 09:00 to 01:28 past midnight, is 988
    #   minutes, and a sitting without an entry keeps the XML's value; fails_when=the SQL reads the head alone;
    #   why_new=D2; seam=facts SQL
    def test_laengste_sitzung_reads_the_corrected_end(self):
        conn = self.store()
        entries = reviewed_end_times.check({"entries": [end_entry(xml_end="01:30", end="01:28")]})
        with reviewed_end_times.using(entries):
            pulse_store.persist_report(conn, timed_report("01:30"), None)
        sql = facts.REGISTRY_BY_ID["laengste-sitzung"]["sql"]
        row = conn.execute(f"SELECT sitzung_end, value FROM ({sql})").fetchone()
        self.assertEqual(tuple(row), ("01:28", 988))
        conn.execute("UPDATE protocols SET sitting_end_corrected = NULL")
        self.assertEqual(tuple(conn.execute(f"SELECT sitzung_end, value FROM ({sql})").fetchone()), ("01:30", 990))


class BackfillTests(unittest.TestCase):
    @staticmethod
    def cut_entry(n, aktivitaeten=ACTIVITIES):
        from test_backfill import COMPLETE_VOTES, report_for
        report = report_for(n, acquisition=COMPLETE_VOTES)
        report["validation_summary"]["protocol_cut"] = copy.deepcopy(CUT)
        report.setdefault("api_records", {})["aktivitaeten"] = copy.deepcopy(aktivitaeten)
        return {"report": report}

    @staticmethod
    def catalog(n, xml_hash=None):
        from test_backfill import catalog_protocol
        protocol = catalog_protocol(f"21/{n}", f"pp-{n}", f"2026-06-{10 + n:02d}")
        if xml_hash is not None:
            protocol["xml_hash"] = xml_hash
        return protocol

    # Value: protects=a backfill does not fetch a cut file again and again; fails_when=every run re-downloads the 33
    #   sittings and they stay cut; why_new=step 5; seam=incomplete_sitting_protocols
    def test_a_cut_sitting_is_left_alone(self):
        acquirable, _waiting, _vote_only, structural, held = site.incomplete_sitting_protocols(
            [self.cut_entry(1)], [self.catalog(1)])
        self.assertEqual(([p["dokumentnummer"] for p in held], acquirable, structural), (["21/1"], [], []))

    # Value: protects=a cut sitting fetched before DIP indexed its Aktivitäten is fetched again, so the rule can read
    #   them; fails_when=it stays out of every backfill once it leaves the --limit window, marked with an empty list;
    #   why_new=review of steps 1-6; seam=incomplete_sitting_protocols
    def test_a_cut_sitting_without_aktivitaeten_is_acquired_again(self):
        acquirable, _waiting, _vote_only, structural, held = site.incomplete_sitting_protocols(
            [self.cut_entry(1, aktivitaeten=[])], [self.catalog(1)])
        self.assertEqual(([p["dokumentnummer"] for p in acquirable], structural, held), (["21/1"], [], []))

    # Value: protects=a cut file the Bundestag replaced is fetched again: DIP's xml_hash no longer matches the md5 of
    #   the cached file; fails_when=a replaced, whole file never reaches the store; why_new=step 5; seam=replaced_cut_files
    def test_a_cut_file_whose_catalog_hash_changed_is_acquired_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            path = site.xml_cache_path(output_dir, "21/1")
            path.parent.mkdir(parents=True)
            path.write_bytes(b"<dbtplenarprotokoll/>")
            md5 = hashlib.md5(b"<dbtplenarprotokoll/>").hexdigest()
            entries = [self.cut_entry(1), self.cut_entry(2)]
            same, _deferred = site.replaced_cut_files(output_dir, entries, [self.catalog(1, md5), self.catalog(2, md5)])
            self.assertEqual(same, set())
            changed, _deferred = site.replaced_cut_files(output_dir, entries, [self.catalog(1, "0" * 32), self.catalog(2, None)])
            self.assertEqual(changed, {"21/1"})
        acquirable, *_rest, held = site.incomplete_sitting_protocols(
            entries, [self.catalog(2), self.catalog(1)], replaced=changed)
        self.assertEqual(([p["dokumentnummer"] for p in acquirable], [p["dokumentnummer"] for p in held]),
                         (["21/1"], ["21/2"]))

    # Value: protects=a run stopped after writing a replaced XML and before its report is fetched again: the report
    #   read another file than the cached one; fails_when=the sitting stays held with an old cut report beside a final
    #   file whose md5 matches DIP's; why_new=ship review of steps 1-6 (Codex); seam=replaced_cut_files
    def test_a_cut_report_read_from_another_file_than_the_cached_one_is_acquired_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            path = site.xml_cache_path(output_dir, "21/1")
            path.parent.mkdir(parents=True)
            path.write_text("<dbtplenarprotokoll/>", encoding="utf-8")
            md5 = hashlib.md5(path.read_bytes()).hexdigest()
            entry = self.cut_entry(1)
            entry["report"]["protocol"]["xml_sha256"] = dip.xml_source_sha256("<dbtplenarprotokoll/>")
            self.assertEqual(site.replaced_cut_files(output_dir, [entry], [self.catalog(1, md5)]), (set(), set()))
            entry["report"]["protocol"]["xml_sha256"] = "0" * 64
            self.assertEqual(site.replaced_cut_files(output_dir, [entry], [self.catalog(1, md5)]), ({"21/1"}, set()))

    def selection(self, tmp, listed, *, record=None, sha=None):
        """What replaced_cut_files says of a cut sitting whose cached XML is ``<dbtplenarprotokoll/>``, with DIP
        listing ``listed`` and the report's record of its last fetch ``record``."""
        path = site.xml_cache_path(Path(tmp), "21/1")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"<dbtplenarprotokoll/>")
        entry = self.cut_entry(1)
        entry["report"]["protocol"].update({"xml_sha256": sha or dip.xml_source_sha256("<dbtplenarprotokoll/>"),
                                            **(record or {})})
        return site.replaced_cut_files(Path(tmp), [entry], [self.catalog(1, listed)],
                                       now=datetime(2026, 11, 20, 12, tzinfo=timezone.utc))

    # Value: protects=a cut sitting whose served XML never matches DIP's hash is not fetched on every backfill, and a
    #   file DIP listed before dserver served it is still read within 7 days; fails_when=every run fetches it, or the
    #   deferral never expires; why_new=TODOS cut review item 7; seam=replaced_cut_files(now)
    def test_a_fetch_that_gave_a_file_unlike_dips_hash_is_left_for_seven_days(self):
        listed, left, fetch = "a" * 32, (set(), {"21/1"}), ({"21/1"}, set())
        cases = (
            ("fetched an hour ago", {"xml_listed_hash": listed, "xml_fetched_at": "2026-11-20T11:00:00Z"}, left),
            ("hash case and spaces", {"xml_listed_hash": f" {listed.upper()} ", "xml_fetched_at": "2026-11-20T11:00:00Z"}, left),
            ("one second short of 7 days", {"xml_listed_hash": listed, "xml_fetched_at": "2026-11-13T12:00:01Z"}, left),
            ("7 days ago", {"xml_listed_hash": listed, "xml_fetched_at": "2026-11-13T12:00:00Z"}, fetch),
            ("DIP lists another hash now", {"xml_listed_hash": "b" * 32, "xml_fetched_at": "2026-11-20T11:00:00Z"}, fetch),
            ("no record", {}, fetch),
            ("no time", {"xml_listed_hash": listed}, fetch),
            ("unreadable time", {"xml_listed_hash": listed, "xml_fetched_at": "gestern"}, fetch),
            ("time ahead of the clock", {"xml_listed_hash": listed, "xml_fetched_at": "2026-11-21T00:00:00Z"}, fetch),
            ("wrong types", {"xml_listed_hash": 7, "xml_fetched_at": 7}, fetch),
        )
        for name, record, expected in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(self.selection(tmp, listed, record=record), expected)
        with self.subTest("a report read from another file is fetched at once"), tempfile.TemporaryDirectory() as tmp:
            record = {"xml_listed_hash": listed, "xml_fetched_at": "2026-11-20T11:00:00Z"}
            self.assertEqual(self.selection(tmp, listed, record=record, sha="0" * 64), fetch)

    # Value: protects=a real fetch records what DIP listed for the file it read and when, and a replay keeps that
    #   record; fails_when=the next backfill has nothing to defer by, or a replay restarts the 7 days;
    #   why_new=TODOS cut review item 7; seam=fetch_text and enrich_with_api stubbed
    def test_an_online_build_records_the_fetch_and_a_replay_keeps_it(self):
        protocol = {"id": "p1", "dokumentnummer": "20/999", "xml_hash": " " + "A" * 32,
                    "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/20/20999.xml"}}
        enrichment = {"agenda_items": [], "warnings": [], "sampled_people": [], "sitting_votes": [],
                      "api_totals": {}, "api_records": {"aktivitaeten": []}}
        args = SimpleNamespace(api_key="test", sleep=0, person_limit=0, vote_scan_pages=0, limit_tops=None)
        with mock.patch.object(dip, "fetch_text", return_value=cut_fixture_xml()), \
                mock.patch.object(dip, "enrich_with_api", return_value=enrichment), \
                mock.patch.object(dip, "utc_now", return_value="2026-11-20T11:00:00Z"), \
                mock.patch("sys.stderr", new_callable=io.StringIO):
            report = dip.build_report(args, protocol=protocol)
        record = ("a" * 32, "2026-11-20T11:00:00Z")
        self.assertEqual((report["protocol"]["xml_listed_hash"], report["protocol"]["xml_fetched_at"]), record)
        parsed = dip.parse_protocol_xml(cut_fixture_xml())
        report["agenda_items"] = report_of(parsed, [])["agenda_items"]
        dip.reparse_report_xml(report, parsed)
        self.assertEqual((report["protocol"]["xml_listed_hash"], report["protocol"]["xml_fetched_at"]), record)

    # Value: protects=the run names the cut files apart from withheld Reden; fails_when=they read as withheld Reden or
    #   as sittings a backfill would fix; why_new=step 5; seam=format_incomplete_report
    def test_the_run_names_the_cut_files_on_a_line_of_their_own(self):
        from test_backfill import catalog_protocol
        gaps = {"21/99": {"date": "2026-10-08", "reasons": {"speeches": facts.CUT_PROTOCOL}},
                "18/3": {"date": "2013-11-18", "reasons": {"speeches": facts.WITHHELD_REDEN}}}
        catalog = [catalog_protocol(n, f"pp-{n}", gap["date"]) for n, gap in gaps.items()]
        text = "\n".join(site.format_incomplete_report({"incomplete_periods": [], "sitting_gaps": gaps},
                                                       output_dir=Path("site"), catalog_protocols=catalog,
                                                       vote_scan_pages=30))
        self.assertIn("1 sittings hold a Protokoll file that stops partway (E16): only a replaced file closes them, "
                      "not a backfill (21/99)", text)
        self.assertIn("1 sittings hold withheld units", text)
        self.assertIn("Fix: none available now", text)

    def test_the_backfill_says_why_it_leaves_each_sitting(self):
        from test_backfill import report_for
        withheld = report_for(2)
        # A withheld unit that would be a Beitrag holds its sitting back as a withheld Rede does
        # (ADR 0005), so it is named for it, not for its times (owner decision 2026-12-14).
        withheld["validation_summary"].update({"withheld_unit_count": 1, "withheld_rede_count": 0})
        no_times = report_for(3)
        entries = [self.cut_entry(1), {"report": withheld}, {"report": no_times}]
        lines = site.unacquirable_lines([self.catalog(n) for n in (1, 2, 3)], entries, {"21/4"}, [self.catalog(4)])
        self.assertEqual([line.split(":")[0] for line in lines], [
            "[backfill] leaving 1 sitting(s) whose Protokoll file stops partway (E16)",
            "[backfill] leaving 1 sitting(s) held back only by withheld units (ADR 0005)",
            "[backfill] leaving 1 sitting(s) whose XML prints no start or end time",
            "[backfill] acquiring 1 cut sitting(s) again"])

    # Value: protects=the run says "acquiring ... again" only of replaced cut sittings it acquires; fails_when=a
    #   sitting outside --protocol-wahlperiode, or one DIP has no XML for, is counted; why_new=TODOS cut review item 5;
    #   seam=unacquirable_lines
    def test_only_the_replaced_sittings_the_run_acquires_are_counted(self):
        lines = site.unacquirable_lines([], [], {"21/4", "21/5", "20/9"}, [self.catalog(4), self.catalog(6)])
        # Both causes of ``replaced_cut_files`` are named: the hash, and a report read from another file.
        self.assertEqual(lines, ["[backfill] acquiring 1 cut sitting(s) again: DIP lists their XML with another hash "
                                 "now, so the file may have been replaced, or the report was read from another file "
                                 "than the cached one (21/4)."])
        self.assertEqual(site.unacquirable_lines([], [], {"20/9"}, [self.catalog(4)]), [])

    # Value: protects=a deferred sitting is named, so the run is not silent about a hash that does not match;
    #   fails_when=it reads only as a file the Bundestag has not replaced, or a sitting acquired for another gap is
    #   named as left alone; why_new=TODOS cut review item 7; seam=unacquirable_lines
    def test_a_deferred_sitting_the_run_leaves_is_named(self):
        lines = site.unacquirable_lines([self.catalog(1)], [self.cut_entry(1)], set(), [self.catalog(2)],
                                        {"21/1", "21/2"})
        self.assertEqual(lines[1:], [
            "[backfill] not fetching 1 cut sitting(s) again yet: their last fetch, made while DIP listed the same hash, "
            "gave a file with another one; the first backfill 7 days after that fetch tries again (21/1)."])

    # Value: protects=a deferred cut sitting held back by votes too is named as deferred, one the run acquires is not;
    #   fails_when=only the sittings in `held` are read for the wait; why_new=TODOS "held back by votes too";
    #   seam=unacquirable_lines
    def test_a_deferred_sitting_held_back_by_votes_too_is_named(self):
        deferred = {"21/1", "21/2", "21/3", "21/9"}
        lines = site.unacquirable_lines([self.catalog(1)], [self.cut_entry(1)], set(), [self.catalog(9)], deferred,
                                        also_left=[self.catalog(3), self.catalog(2), self.catalog(5)])
        waits = [line for line in lines if "not fetching" in line]
        self.assertEqual(len(waits), 1)
        self.assertIn("not fetching 3 cut sitting(s) again yet", waits[0])
        self.assertTrue(waits[0].endswith("(21/1, 21/2, 21/3)."))
        # A vote sitting is not sorted into the cut, withheld or times lines.
        self.assertEqual(len(lines), 2)


#: DIP's Aktivitäten for cut_fixture_xml() that give CUT under the current rule: the file's three Reden (101 A to
#: 103 B), Dreher's Rede after the cut (x1) and Esch's Rede zu Protokoll, unplaced and with no DIP person (x2).
CUT_AKTIVITAETEN = [
    *(activity(f"r{n}", "Rede", f"{name}, MdB", seite) for n, (name, seite) in
      enumerate((("Ada Lovelace", "101A"), ("Bruno Beispiel", "102C"), ("Clara Kontrolle", "103B")))),
    activity("x1", "Rede", "Dora Dreher, MdB, Die Linke", "104A", "8173"),
    {"id": "x2", "aktivitaetsart": "Rede (zu Protokoll gegeben)", "titel": "Emil Esch, MdB, CDU/CSU", "person_id": None,
     "fundstelle": {}},
]


class GateTests(unittest.TestCase):
    def output(self, xml, report, *, catalog=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        output = Path(tmp.name)
        data = output / "data"
        (data / "xml").mkdir(parents=True)
        number = report["protocol"]["dokumentnummer"]
        (data / "xml" / f"plenarprotokoll-{number.replace('/', '-')}.xml").write_text(xml, encoding="utf-8")
        (data / f"plenarprotokoll-{number.replace('/', '-')}.json").write_text(json.dumps(report), encoding="utf-8")
        (data / "plenarprotokoll-catalog.json").write_text(json.dumps({"protocols": catalog or []}), encoding="utf-8")
        conn = pulse_store.connect(data / "open-parlament.sqlite")
        try:
            pulse_store.persist_report(conn, report, None)
            # The build binds unprinted entries once the roster is in: x1's DIP person is an MdB here.
            conn.execute("UPDATE mps SET dip_person_id = '8173' WHERE id = (SELECT MIN(id) FROM mps)")
            pulse_store.resolve_unprinted_people(conn)
            conn.commit()
        finally:
            conn.close()
        return output, data / "open-parlament.sqlite"

    def gate_report(self, protocol_cut, aktivitaeten=CUT_AKTIVITAETEN):
        report = cut_report(protocol_cut)
        report["api_records"] = {"aktivitaeten": list(aktivitaeten)}
        report["validation_summary"]["xml_speech_count"] = 3
        report["validation_summary"].update({"withheld_unit_count": 0, "withheld_rede_count": 0})
        report["validation_summary"]["printed_reden"] = 3
        return report

    # Value: protects=the mark and the notice agree, and the receipt carries the counts; fails_when=a sitting is
    #   marked whose file is whole, or the 33 and the two counts are missing from the receipt; why_new=step 6; seam=gate
    def test_a_marked_sitting_with_the_notice_passes_and_is_counted(self):
        self.assertEqual(cut.protocol_cut(dip.parse_protocol_xml(cut_fixture_xml()), CUT_AKTIVITAETEN)["entries"],
                         CUT["entries"])
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        result = gate.cut_protocol_check(output, database)
        self.assertEqual((result["problems"], result["sittings"], result["rede"], result["zu_protokoll"], result["marked"]),
                         ([], 1, 1, 1, ["20/999"]))

    # Value: protects=the gate reads a cached XML as the parser does, so a notice the file divides at a soft hyphen is
    #   one for both; fails_when=check 8 reads the raw text and says the marked sitting prints no notice;
    #   why_new=TODOS "Lost spaces in WP 20 and 21" named the call as pinned by no test; seam=gate
    def test_a_notice_divided_at_a_soft_hyphen_is_read(self):
        xml = cut_fixture_xml()
        self.assertEqual(xml.count("veröffentlicht"), 1)
        output, database = self.output(xml.replace("veröffentlicht", "veröffent\u00ad licht"), self.gate_report(CUT))
        result = gate.cut_protocol_check(output, database)
        self.assertEqual((result["problems"], result["marked"]), ([], ["20/999"]))

    # Value: protects=check 8 judges every marked sitting, not only those whose report it happens to read, and a run
    #   that reads no report fails instead of passing with nothing checked; fails_when=a marked sitting without its
    #   cached report, or an empty data/, passes check 8; why_new=TODOS cut-protocols item 4; seam=gate
    def test_a_marked_sitting_without_a_cached_report_fails(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        (output / "data" / "plenarprotokoll-20-999.json").unlink()
        problems = " ".join(gate.cut_protocol_check(output, database)["problems"])
        self.assertIn("20/999: marked cut, but no cached report was read for it", problems)

    # Value: protects=a marked sitting whose document_number is not <WP>/<Nr> is a named problem in both sorts of
    #   check 8 (the unread sittings and the receipt's marked list), and well-formed numbers keep their numeric order;
    #   fails_when=int() on a malformed number ends check 8 in a traceback, or the shared key falls back to text order
    #   (20/10 before 20/9); why_new=TODOS "Cut rule 4 and gate check 8" item 2; seam=gate
    def test_a_malformed_document_number_is_named_not_a_traceback(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        with sqlite3.connect(database) as conn:
            conn.execute("UPDATE protocols SET document_number = '20-999'")
        result = gate.cut_protocol_check(output, database)
        self.assertEqual(result["problems"].count("'20-999': protocols.document_number is not of the form <WP>/<Nr>"), 1)
        self.assertIn("20-999: marked cut, but no cached report was read for it", result["problems"])
        self.assertEqual(result["marked"], ["20-999"])
        self.assertEqual(sorted(["20/10", "x", "20/9", "19/107"], key=gate._sitting_order),
                         ["19/107", "20/9", "20/10", "x"])

    # Value: protects=check 8 matches a report to its sitting by the Dokumentnummer cleaned as persist stores it;
    #   fails_when=check 8 keys a report by str() of the raw number, so a padded one reads as unread and the marked
    #   sitting as "no cached report was read"; why_new=TODOS "Store gate checks 8 and 10" item 1 (check 10 covered the
    #   helper, check 8 did not); seam=gate
    def test_a_padded_dokumentnummer_reads_as_its_sitting(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        path = output / "data" / "plenarprotokoll-20-999.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["protocol"]["dokumentnummer"] = "20/999 "
        path.write_text(json.dumps(report), encoding="utf-8")
        self.assertEqual(gate.cut_protocol_check(output, database)["problems"], [])

    def test_an_empty_data_directory_fails(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        output = Path(tmp.name)
        (output / "data").mkdir()
        conn = pulse_store.connect(output / "data" / "open-parlament.sqlite")
        pulse_store.initialize(conn)
        conn.close()
        result = gate.cut_protocol_check(output, output / "data" / "open-parlament.sqlite")
        self.assertIn("no cached report was read", " ".join(result["problems"]))

    # Value: protects=check 8 re-runs the rule on each marked sitting's cached XML and Aktivitäten: a mark the current
    #   rule no longer gives (the old 19/107 case) fails; fails_when=a whole sitting stays marked after a rule change
    #   because the gate only checks that the notice is printed; why_new=TODOS cut-protocols item 4; seam=gate
    def test_a_marked_sitting_the_rule_now_reads_whole_fails(self):
        printed = [activity(f"r{n}", "Rede", "X Y, MdB", "101A") for n in range(3)]
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT, printed))
        self.assertIn("20/999: marked cut, but the cut rule reads its cached XML and DIP's Aktivitäten whole",
                      " ".join(gate.cut_protocol_check(output, database)["problems"]))

    # Value: protects=the stored count of DIP Reden a cut cannot place is the rule's, NULL included (NULL means DIP has
    #   not indexed the sitting, never 0); fails_when=a page says "mindestens" or an exact count the rule does not give;
    #   why_new=TODOS cut-protocols item 16d; seam=gate
    def test_a_stored_count_of_unplaced_reden_the_rule_does_not_give_fails(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        for stored, shown in ((2, "2"), (None, "None")):
            with self.subTest(stored=stored), sqlite3.connect(database) as conn:
                conn.execute("UPDATE protocols SET xml_cut_unplaced_reden = ?", (stored,))
                conn.commit()
                self.assertIn(f"20/999: xml_cut_unplaced_reden {shown}, the cut rule gives 0",
                              " ".join(gate.cut_protocol_check(output, database)["problems"]))

    # Value: protects=the stored unprinted rows are the rule's, row for row with DIP id, kind, DIP person, page and
    #   quadrant (R4: the DIP person on each row, not the later mp_id binding); fails_when=a stale row, a dropped row,
    #   or a row naming another DIP person passes the gate; why_new=TODOS cut-protocols item 4, eng review R4; seam=gate
    def test_unprinted_rows_the_rule_does_not_give_fail(self):
        without_x2 = [a for a in CUT_AKTIVITAETEN if a["id"] != "x2"]
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT, without_x2))
        self.assertIn("20/999: unprinted_contributions holds rows the cut rule does not give: x2 zu_protokoll",
                      " ".join(gate.cut_protocol_check(output, database)["problems"]))
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        with sqlite3.connect(database) as conn:
            conn.execute("UPDATE unprinted_contributions SET dip_person_id = '9999' WHERE dip_activity_id = 'x1'")
        problems = " ".join(gate.cut_protocol_check(output, database)["problems"])
        self.assertIn("20/999: unprinted_contributions holds rows the cut rule does not give: x1 rede person 9999 104A", problems)
        self.assertIn("20/999: the cut rule gives rows unprinted_contributions does not hold: x1 rede person 8173 104A", problems)

    # Value: protects=a marked sitting whose recompute the rule or the parser refuses is a named problem, not a
    #   traceback that stops the gate; fails_when=an id-less DIP Rede, a stale reviewed entry or a role no rule maps
    #   crashes check 8; why_new=TODOS cut-protocols item 4 (O5: ReviewedUnitsError is no ValueError), and TODOS
    #   "Cut rule 4 and gate check 8" item 1 (SprechrolleError is no ValueError either); seam=gate
    def test_a_marked_sitting_whose_recompute_refuses_is_named(self):
        id_less = [*CUT_AKTIVITAETEN, activity("", "Rede", "Fritz Fink, MdB, SPD", "104B")]
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT, id_less))
        self.assertIn("20/999: the cut rule refuses its cached XML and DIP's Aktivitäten: 20/999: DIP lists an Aktivität "
                      "without an id", " ".join(gate.cut_protocol_check(output, database)["problems"]))
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        with mock.patch.object(dip, "parse_protocol_xml", side_effect=dip.reviewed_units.ReviewedUnitsError("stale entry")):
            self.assertIn("20/999: the cut rule refuses its cached XML and DIP's Aktivitäten: stale entry",
                          " ".join(gate.cut_protocol_check(output, database)["problems"]))
        unmapped = dip.derive.SprechrolleError('no Sprechrolle rule maps the role "X"')
        with mock.patch.object(dip, "parse_protocol_xml", side_effect=unmapped):
            self.assertIn("20/999: the cut rule refuses its cached XML and DIP's Aktivitäten: "
                          'no Sprechrolle rule maps the role "X"',
                          " ".join(gate.cut_protocol_check(output, database)["problems"]))

    # Value: protects=every ProtocolCutError check 8 names carries the fix the replay and the build give it (the same
    #   re-fetch undoes nothing), the notice's refusal and the recompute's alike; a refusal that is no cut-rule one
    #   (a stale reviewed entry) gets none; fails_when=either record ends without REFUSAL_FIX again, or the fix is
    #   appended to every refusal of _recomputed_cut; why_new=TODOS "Cut rule 4 and gate check 8" item 16; seam=gate
    def test_the_cut_rule_refusals_of_check_8_carry_the_fix(self):
        fix = f". Fix: {cut.REFUSAL_FIX}"
        output, database = self.output(RefusalTests.other_sitting(), self.gate_report(CUT))
        [problem] = gate.cut_protocol_check(output, database)["problems"]
        self.assertIn("names the 998. Sitzung", problem)
        self.assertTrue(problem.endswith(fix), problem)
        id_less = [*CUT_AKTIVITAETEN, activity("", "Rede", "Fritz Fink, MdB, SPD", "104B")]
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT, id_less))
        [problem] = gate.cut_protocol_check(output, database)["problems"]
        self.assertIn("20/999: the cut rule refuses its cached XML and DIP's Aktivitäten: 20/999: DIP lists an Aktivität without an id", problem)
        self.assertTrue(problem.endswith(fix), problem)
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        with mock.patch.object(dip, "parse_protocol_xml", side_effect=dip.reviewed_units.ReviewedUnitsError("stale entry")):
            [problem] = gate.cut_protocol_check(output, database)["problems"]
        self.assertEqual(problem, "20/999: the cut rule refuses its cached XML and DIP's Aktivitäten: stale entry")

    # Value: protects=check 8 names a <zitat> refusal of the parser as one, with the fix the replay gives it;
    #   fails_when=the gate's except no longer covers the refusals' own exception class and the gate stops with a
    #   traceback, or the refusal reads as one of the cut rule with no fix; why_new=the case above refuses through
    #   protocol_cut and a stubbed parser, neither through unwrap_quotes; TODOS "Cut Protokoll files, steps 1 to 6"
    #   item 1 (a); seam=gate
    def test_a_marked_sitting_a_quote_refuses_is_named(self):
        for quote, said in (('<p>A<zitat><p>1</p></zitat></p>', "a <zitat> inside a <p>"),
                            ("<zitat>Lose Worte</zitat>", "text in a <zitat> outside a paragraph")):
            with self.subTest(said):
                output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
                path = output / "data" / "xml" / "plenarprotokoll-20-999.xml"
                path.write_text(cut_fixture_xml().replace("</rede>", quote + "</rede>", 1), encoding="utf-8")
                [problem] = gate.cut_protocol_check(output, database)["problems"]
                self.assertTrue(problem.startswith("20/999: the parser refuses a <zitat> of its cached XML: "), problem)
                self.assertIn(said, problem)
                self.assertIn(". Fix: find the <zitat>", problem)
                self.assertIn("--document-number 20/999", problem)
                self.assertNotIn("the cut rule refuses", problem)

    # Value: protects=check 8 names a cached report it cannot read as a JSON object, and a second report of one sitting
    #   (a stray copy), instead of ending in a traceback or judging both; fails_when=json.loads or report.get is
    #   unguarded again, or a copy is judged beside the canonical file; why_new=TODOS "Store gate checks 8 and 10"
    #   item 7 and "Cut rule 4 and gate check 8" item 8; seam=gate; no_claim=the replay refuses such files first
    def test_an_unreadable_or_second_cached_report_is_named(self):
        for name, content, said in (("not JSON", "{", "cannot be read"), ("not UTF-8", b"\xff\xfe{", "cannot be read"),
                                    ("a list", "[]", "is not a JSON object")):
            with self.subTest(name):
                output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
                path = output / "data" / "plenarprotokoll-20-999.json"
                path.write_bytes(content) if isinstance(content, bytes) else path.write_text(content, encoding="utf-8")
                problems = gate.cut_protocol_check(output, database)["problems"]
                self.assertTrue(any(p.startswith("plenarprotokoll-20-999.json: ") and said in p for p in problems), problems)
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        report = output / "data" / "plenarprotokoll-20-999.json"
        (output / "data" / "plenarprotokoll-20-999 copy.json").write_text(report.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(gate.cut_protocol_check(output, database)["problems"],
                         ["20/999: two cached reports, plenarprotokoll-20-999 copy.json and plenarprotokoll-20-999.json: "
                          "keep one and move the other out of data/"])

    # Value: protects=a cached XML that does not parse, or is not UTF-8, is a named problem of its sitting;
    #   fails_when=ET.ParseError (a SyntaxError, outside every except) or UnicodeDecodeError ends check 8 in a
    #   traceback; why_new=TODOS "Cut rule 4 and gate check 8" item 6; seam=gate; no_claim=the replay refuses such a
    #   file first (reparse_cached_xml)
    def test_a_cached_xml_that_cannot_be_read_is_named(self):
        for name, content in (("does not parse", "<dokument"), ("not UTF-8", b"\xff\xfe<dokument/>")):
            with self.subTest(name):
                output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
                path = output / "data" / "xml" / "plenarprotokoll-20-999.xml"
                path.write_bytes(content) if isinstance(content, bytes) else path.write_text(content, encoding="utf-8")
                [problem] = gate.cut_protocol_check(output, database)["problems"]
                self.assertTrue(problem.startswith("20/999: its cached XML plenarprotokoll-20-999.xml cannot be read as XML: "),
                                problem)

    def test_a_marked_sitting_without_the_notice_fails(self):
        xml = (_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8")
        output, database = self.output(xml, self.gate_report(CUT))
        self.assertIn("prints no notice", " ".join(gate.cut_protocol_check(output, database)["problems"]))

    def test_the_notice_without_a_mark_fails_unless_the_rule_reads_it_whole(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(None))
        self.assertIn("not marked", " ".join(gate.cut_protocol_check(output, database)["problems"]))
        printed = [activity(f"r{n}", "Rede", "X Y, MdB", "101A") for n in range(3)]
        output, database = self.output(cut_fixture_xml(), self.gate_report(None, printed))
        result = gate.cut_protocol_check(output, database)
        self.assertEqual((result["problems"], result["notice_but_whole"]), ([], ["20/999"]))

    # Value: protects=rule 3: a file without the notice that looks cut stops the gate for a person; fails_when=a cut
    #   file the Bundestag printed without the notice counts as whole unnoticed; why_new=step 6; seam=gate
    def test_a_file_without_the_notice_that_looks_cut_fails(self):
        xml = (_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8").replace("<xref ", '<xref ref-type="rede" ')
        after = [activity(f"x{n}", "Rede", f"Late Speaker{n}, MdB", f"{110 + n}A") for n in range(8)]
        output, database = self.output(xml, self.gate_report(None, after))
        result = gate.cut_protocol_check(output, database)
        self.assertEqual([entry["dip_reden_after"] for entry in result["rule3"]], [8])
        self.assertIn("look cut by rule 3", " ".join(result["problems"]))
        # A withheld Rede is printed: DIP's 8 against the rule's 4 printed Reden (3 stored, 1 withheld) is 4 more,
        # below rule 3's 5 (item 2).
        report = self.gate_report(None, after)
        report["validation_summary"].update({"withheld_unit_count": 1, "withheld_rede_count": 1, "printed_reden": 4})
        output, database = self.output(xml, report)
        self.assertEqual(gate.cut_protocol_check(output, database)["rule3"], [])
        # A withheld unit that would be a Beitrag is no printed Rede: the rule's count stays 3, and the file looks cut
        # (item 15).
        report["validation_summary"]["printed_reden"] = 3
        output, database = self.output(xml, report)
        self.assertEqual([entry["dip_reden_more"] for entry in gate.cut_protocol_check(output, database)["rule3"]], [5])

    # Value: protects=an id-less DIP Rede in an unmarked sitting is one named problem, not a "looks cut" entry built
    #   from its repeats, and no traceback; fails_when=the ProtocolCutError rule 3 now raises escapes check 8, or the
    #   copies count again; why_new=TODOS "Cut rule 4 and gate check 8" item 7; seam=gate
    def test_an_id_less_dip_rede_in_an_unmarked_sitting_is_named(self):
        xml = (_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8").replace("<xref ", '<xref ref-type="rede" ')
        copies = [activity("", "Rede", "Late Speaker, MdB", "110A") for _ in range(8)]
        output, database = self.output(xml, self.gate_report(None, copies))
        result = gate.cut_protocol_check(output, database)
        self.assertEqual(result["rule3"], [])
        [problem] = result["problems"]
        self.assertRegex(problem, r"^\d+/\d+: DIP lists an Aktivität without an id \(Late Speaker, MdB\)\. Fix: "
                                  + re.escape(cut.REFUSAL_FIX) + "$")

    # Value: protects=an unmarked sitting holding an id-less Rede zu Protokoll, which rule 3 does not count, passes
    #   check 8 (it was persisted by the online build, which never runs rule 3, and then failed every gate run);
    #   fails_when=rule 3 refuses what it does not count again; why_new=TODOS "Cut rule 4 and gate check 8" item 11;
    #   seam=gate
    def test_an_id_less_rede_zu_protokoll_in_an_unmarked_sitting_is_not_a_problem(self):
        xml = (_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8").replace("<xref ", '<xref ref-type="rede" ')
        copies = [activity("", cut.DIP_ZU_PROTOKOLL, "Late Speaker, MdB", "110A") for _ in range(8)]
        output, database = self.output(xml, self.gate_report(None, copies))
        result = gate.cut_protocol_check(output, database)
        self.assertEqual((result["problems"], result["rule3"]), ([], []))

    # Value: protects=the gate names a report without the rule's count of printed Reden instead of judging rule 3 by a
    #   guess; fails_when=the type check is dropped and None - int raises, or the gate sums the counts on its own;
    #   why_new=item 15 (R1: the rule writes printed_reden); seam=none; no_claim=the real parser's output (report built by hand)
    def test_a_report_without_the_count_of_printed_reden_is_named_not_judged(self):
        xml = (_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8")
        for broken in (None, "3", True):
            with self.subTest(printed_reden=broken):
                report = self.gate_report(None)
                if broken is None:
                    del report["validation_summary"]["printed_reden"]
                else:
                    report["validation_summary"]["printed_reden"] = broken
                output, database = self.output(xml, report)
                result = gate.cut_protocol_check(output, database)
                self.assertIn("holds no count of printed Reden", " ".join(result["problems"]))
                self.assertEqual(result["rule3"], [])

    # Value: protects=no unprinted entry is a stored Rede over again; fails_when=a DIP Rede the file prints is listed as
    #   missing; why_new=step 6; seam=gate
    def test_an_unprinted_entry_on_a_stored_redes_place_fails(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        with sqlite3.connect(database) as conn:
            mp_id, page, quadrant = conn.execute("SELECT mp_id, page, page_quadrant FROM speeches LIMIT 1").fetchone()
            conn.execute("UPDATE unprinted_contributions SET mp_id = ?, page = ?, page_quadrant = ? WHERE dip_activity_id = 'x1'",
                         (mp_id, page, quadrant))
        self.assertIn("share person, place and sitting", " ".join(gate.cut_protocol_check(output, database)["problems"]))

    # Value: protects=every unprinted Rede is bound to an mps row, or the gate stops; fails_when=an unbound one drops
    #   out of erste-reden v4 and a later Rede reads as the debut; why_new=ship review of steps 1-6 (Codex); seam=gate
    def test_an_unbound_unprinted_rede_fails(self):
        output, database = self.output(cut_fixture_xml(), self.gate_report(CUT))
        self.assertEqual(gate.cut_protocol_check(output, database)["problems"], [])
        with sqlite3.connect(database) as conn:
            conn.execute("UPDATE unprinted_contributions SET mp_id = NULL WHERE dip_activity_id = 'x1'")
        self.assertIn("1 unprinted Reden are bound to no MdB: 20/999 x1",
                      " ".join(gate.cut_protocol_check(output, database)["problems"]))

    # Value: protects=the corrected end times hold in the store and against DIP's pdf_hash; fails_when=a PDF replaced
    #   since the reading goes unnoticed, or the column holds a time no entry gives; why_new=step 6 (3b); seam=gate
    # Value: protects=without a cached catalog check 9 still names each entry's pdf_md5 as unconfirmed, with "(none)"
    #   for the catalog's hash; fails_when=a missing catalog passes check 9 or prints an empty hash; why_new=TODOS
    #   cut-protocols item 8 (coverage); seam=gate
    def test_without_a_catalog_the_end_time_check_names_no_hash(self):
        entries = reviewed_end_times.check({"entries": [end_entry()]})
        with reviewed_end_times.using(entries):
            output, database = self.output(cut_fixture_xml(), timed_report())
        (output / "data" / "plenarprotokoll-catalog.json").unlink()
        with mock.patch.object(gate.reviewed_end_times, "load", return_value=entries):
            self.assertIn("20/999: pdf_md5 8eea57bbf4299710b4dabd82d557abfb is not the catalog's pdf_hash (none): "
                          "read the PDF again", " ".join(gate.end_time_check(output, database)["problems"]))

    def test_the_end_time_entries_hold_against_the_store_and_the_catalog(self):
        entries = reviewed_end_times.check({"entries": [end_entry()]})
        catalog = [{"dokumentnummer": "20/999", "pdf_hash": "8eea57bbf4299710b4dabd82d557abfb"}]
        with reviewed_end_times.using(entries):
            output, database = self.output(cut_fixture_xml(), timed_report(), catalog=catalog)
        with mock.patch.object(gate.reviewed_end_times, "load", return_value=entries):
            self.assertEqual(gate.end_time_check(output, database)["problems"], [])
            (output / "data" / "plenarprotokoll-catalog.json").write_text(
                json.dumps({"protocols": [{"dokumentnummer": "20/999", "pdf_hash": "0" * 32}]}), encoding="utf-8")
            self.assertIn("read the PDF again", " ".join(gate.end_time_check(output, database)["problems"]))
        with mock.patch.object(gate.reviewed_end_times, "load", return_value=[]):
            self.assertIn("without an entry", " ".join(gate.end_time_check(output, database)["problems"]))



import render_html as pulse_html  # noqa: E402


class CutSentenceTests(unittest.TestCase):
    # Value: protects=the one sentence the Puls week and the person page share (owner, 2026-11-26): which sittings,
    #   how many Reden laut DIP, where they are missing; fails_when=a reader takes a week's Redeanteil or a person's
    #   count for complete; why_new=step 7; seam=renderer
    def test_one_sitting_of_a_week(self):
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/99"], 66, None, "in Redeanteil und Rangfolge dieser Woche", scope="dieser Woche"),
            "In Sitzung 21/99 endet die Protokolldatei vorzeitig; 66 Reden laut DIP fehlen in Redeanteil und Rangfolge dieser Woche.")

    def test_several_sittings_and_both_kinds(self):
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/102", "21/105"], 118, None, "in Redeanteil und Rangfolge dieser Woche",
                                        scope="dieser Woche"),
            "In 2 Sitzungen dieser Woche (21/102, 21/105) endet die Protokolldatei vorzeitig; 118 Reden laut DIP fehlen "
            "in Redeanteil und Rangfolge dieser Woche.")
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/96", "21/99"], 3, 1, "auf dieser Seite"),
            "In 2 Sitzungen (21/96, 21/99) endet die Protokolldatei vorzeitig; 3 Reden und 1 zu Protokoll gegebene Rede "
            "laut DIP fehlen auf dieser Seite.")

    def test_one_missing_rede_is_singular_and_many_sittings_are_cut_short(self):
        self.assertEqual(pulse_html.cut_gap_sentence(["21/99"], 0, 1, "auf dieser Seite"),
                         "In Sitzung 21/99 endet die Protokolldatei vorzeitig; 1 zu Protokoll gegebene Rede laut DIP fehlt "
                         "auf dieser Seite.")
        numbers = [f"21/{n}" for n in range(10, 17)]
        self.assertIn("In 7 Sitzungen (21/10, 21/11, 21/12, 21/13, 21/14 und 2 weitere) endet",
                      pulse_html.cut_gap_sentence(numbers, 9, 0, "auf dieser Seite"))

    # Value: protects=a count that is only a floor (DIP Reden the cut cannot place) says "mindestens"; fails_when=a
    #   reader takes a floor for the number missing; why_new=code review of steps 7-10, finding 2; seam=renderer
    def test_a_floor_says_mindestens(self):
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/99"], 66, None, "in Redeanteil und Rangfolge dieser Woche", scope="dieser Woche",
                                        floor=True),
            "In Sitzung 21/99 endet die Protokolldatei vorzeitig; mindestens 66 Reden laut DIP fehlen in Redeanteil und "
            "Rangfolge dieser Woche.")
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/99"], 1, 2, "auf dieser Seite", floor=True),
            "In Sitzung 21/99 endet die Protokolldatei vorzeitig; mindestens 1 Rede und 2 zu Protokoll gegebene Reden "
            "laut DIP fehlen auf dieser Seite.")

    # Value: protects=a count of zero reads as words, and a floor of zero as an open count; fails_when=a page prints
    #   "0 Reden laut DIP fehlen" or "mindestens 0 Reden"; why_new=TODOS cut review item 11; seam=renderer
    def test_zero_reads_keine_rede_and_a_floor_of_zero_is_open(self):
        week = "in Redeanteil und Rangfolge dieser Woche"
        head = "In Sitzung 21/99 endet die Protokolldatei vorzeitig; "
        for written in (None, 0):
            with self.subTest(written=written):
                self.assertEqual(pulse_html.cut_gap_sentence(["21/99"], 0, written, week),
                                 f"{head}keine Rede laut DIP fehlt {week}.")
                self.assertEqual(pulse_html.cut_gap_sentence(["21/99"], 0, written, week, floor=True),
                                 f"{head}wie viele Reden {week} fehlen, ist offen.")
        self.assertEqual(pulse_html.cut_gap_sentence(["21/99"], 0, 1, "auf dieser Seite", floor=True),
                         f"{head}1 zu Protokoll gegebene Rede laut DIP fehlt auf dieser Seite; ob auch Reden fehlen, ist offen.")
        # A sitting DIP has not indexed may hold more written Reden too; an unplaced Rede is a spoken one.
        two = ["21/105", "21/108"]
        self.assertEqual(
            pulse_html.cut_gap_sentence(two, 0, 1, "auf dieser Seite", floor=True, unindexed=["21/108"]),
            "In 2 Sitzungen (21/105, 21/108) endet die Protokolldatei vorzeitig; mindestens 1 zu Protokoll gegebene Rede "
            "laut DIP fehlt auf dieser Seite; ob auch Reden fehlen, ist offen, und 21/108 hat DIP noch nicht erfasst.")
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/105", "21/108"], 0, 0, "auf dieser Seite", floor=True, unindexed=["21/108"]),
            "In 2 Sitzungen (21/105, 21/108) endet die Protokolldatei vorzeitig; wie viele Reden auf dieser Seite fehlen, "
            "ist offen, und 21/108 hat DIP noch nicht erfasst.")

    def test_a_sitting_dip_has_not_indexed_says_so(self):
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/108"], 0, None, "in Redeanteil und Rangfolge dieser Woche",
                                        scope="dieser Woche", unindexed=["21/108"]),
            "In Sitzung 21/108 endet die Protokolldatei vorzeitig; was fehlt, hat DIP noch nicht erfasst.")
        self.assertEqual(
            pulse_html.cut_gap_sentence(["21/105", "21/108"], 12, None, "in Redeanteil und Rangfolge dieser Woche",
                                        scope="dieser Woche", unindexed=["21/108"]),
            "In 2 Sitzungen dieser Woche (21/105, 21/108) endet die Protokolldatei vorzeitig; 12 Reden laut DIP fehlen "
            "in Redeanteil und Rangfolge dieser Woche, und 21/108 hat DIP noch nicht erfasst.")


def dossier_report(protocol_cut=CUT, aktivitaeten=("present",)):
    report = cut_report(protocol_cut)
    report["protocol"]["xml_header"] = {**report["protocol"].get("xml_header", {}), "start_page": "101"}
    report["api_records"] = {"aktivitaeten": [{"id": "z"}] if aktivitaeten else []}
    return report


class DossierNoteTests(unittest.TestCase):
    # Value: protects=the dossier's "Von DIP genannt, nicht gedruckt" list prints although its <details> is closed; fails_when=the print rule for .cut-list is missing; why_new=TODOS.md "What the site lists on screen should not vanish on paper"; seam=renderer; no_claim=the printed result, see run_bills_browser_check.mjs
    def test_the_cut_list_opts_into_printing_open(self):
        self.assertRegex(
            dossier_page.page(dossier_report()),
            r"@media print \{[^@]*\.cut-list::details-content \{ content-visibility:visible; display:block; \}",
        )

    # Value: protects=a cut sitting's dossier says where the file stops, how much DIP lists after it, links the PDF
    #   at that page and lists DIP's speakers without making them look like Reden; fails_when=a reader takes the
    #   dossier's Redeanteil or ranking for the whole sitting; why_new=step 7; seam=renderer
    def test_the_note_names_the_place_the_counts_the_pdf_page_and_dips_speakers(self):
        html = dossier_page.page(dossier_report())
        note = html[html.index('<section class="cut-gap"'):html.index("</section>", html.index('<section class="cut-gap"'))]
        self.assertIn("Protokolldatei endet vorzeitig", note)
        self.assertIn("endet nach der Rede auf Seite 103 B", note)
        self.assertIn("den endgültigen Bericht kündigt sie für den 13.10.2026 an", note)
        self.assertIn("Laut DIP fehlen danach 1 Rede und 1 zu Protokoll gegebene Rede", note)
        self.assertIn('href="https://www.bundestag.de/pp.pdf#P.103"', note)
        self.assertIn("Von DIP genannt, nicht gedruckt (2)", note)
        self.assertIn("<li>Dora Dreher, MdB, Die Linke · S. 104 A</li>", note)
        self.assertIn("<li>Emil Esch, MdB, CDU/CSU · zu Protokoll</li>", note)
        self.assertNotIn("speech-card", note)
        self.assertNotIn("<a href=\"../abgeordnete", note)

    # Value: protects=the link says "ab Seite" only where it opens at that page; fails_when=a cut without a page links the
    #   cover and promises a page; why_new=TODOS cut review item 12; seam=renderer
    def test_the_pdf_link_names_a_page_only_where_it_opens_there(self):
        html = dossier_page.page(dossier_report({**CUT, "page": None, "quadrant": None}))
        self.assertIn('<a href="https://www.bundestag.de/pp.pdf">Vollständiges Protokoll als PDF ↗</a>', html)
        self.assertNotIn("Im PDF ab Seite", html)

    # Value: protects=a link to a printed page opens that page: the PDF's own anchor P.<page>, which DIP links to, and not a
    #   page counted from the XML head, which leaves out the Inhaltsverzeichnis at the front (20/97: S. 11593 is file page 21,
    #   the count gave 13); fails_when=the target needs the start page; why_new=26,733 wrong links; seam=renderer
    def test_a_printed_page_links_to_the_pdfs_own_anchor(self):
        pdf = "https://dserver.bundestag.de/btp/20/20097.pdf"
        for start_page in ("11581", None, "S. 101"):
            protocol = {"pdf_url": pdf, "xml_header": {"start_page": start_page}}
            for page, href in ((11593, pdf + "#P.11593"), ("11593", pdf + "#P.11593"), (None, pdf), (0, pdf), ("", pdf), ("S. 3", pdf), (-1, pdf)):
                with self.subTest(start_page=start_page, page=page):
                    self.assertEqual(dossier_page.pdf_page_href(protocol, page), href)
        self.assertIsNone(dossier_page.pdf_page_href({"pdf_url": "javascript:alert(1)"}, 11593))

    def test_a_whole_sitting_has_no_note(self):
        self.assertNotIn("<section class=\"cut-gap\"", dossier_page.page(dossier_report(None)))

    def test_unindexed_and_dip_placed_cuts_say_so(self):
        unindexed = {**CUT, "entries": []}
        self.assertIn("DIP hat diese Sitzung noch nicht erfasst; wie viel fehlt, ist offen.",
                      dossier_page.page(dossier_report(unindexed, aktivitaeten=())))
        placed = {**CUT, "place_from": "dip"}
        self.assertIn("endet nach der Rede auf Seite 103 B (Seite laut DIP)", dossier_page.page(dossier_report(placed)))
        no_quadrant = {**CUT, "quadrant": None}
        self.assertIn("endet nach der Rede auf Seite 103.", dossier_page.page(dossier_report(no_quadrant)))

    # Value: protects=a cut whose count is a floor says "mindestens" and why; fails_when=the dossier says "fehlen danach
    #   0 Reden" for a sitting DIP lists more Reden of; why_new=code review of steps 7-10, finding 2; seam=renderer
    def test_unplaced_dip_reden_make_the_count_a_floor(self):
        html = dossier_page.page(dossier_report({**CUT, "unplaced_reden": 2}))
        self.assertIn("Laut DIP fehlen danach mindestens 1 Rede und 1 zu Protokoll gegebene Rede; keine Zahl auf dieser Seite "
                      "enthält sie. 2 weitere Reden nennt DIP an der Stelle des Abbruchs, ohne dass sich sagen lässt, ob sie "
                      "davor oder danach liegen.", html)
        self.assertNotIn("mindestens", dossier_page.page(dossier_report()))


class PulsWeekSentenceTests(unittest.TestCase):
    # Value: protects=a Puls week holding a cut sitting says its Redeanteil and Rangfolge lack the Reden DIP lists;
    #   fails_when=the week's shares read as complete; why_new=step 7; seam=renderer
    def test_the_week_names_its_cut_sitting(self):
        import io
        from datetime import date
        from test_build_site import SittingWeekComparisonTests as W
        entries = [W._entry("2026-06-11", "21/83", [W._item(1, [("SPD", 100)])]),
                   W._entry("2026-06-12", "21/84", [W._item(1, [("CDU/CSU", 100)])])]
        for entry in entries:
            entry["report"]["validation_summary"].update({"xml_top_count": 1, "xml_speech_count": 1})
        entries[0]["report"]["validation_summary"]["protocol_cut"] = copy.deepcopy(CUT)
        entries[0]["report"]["api_records"] = {"aktivitaeten": [{"id": "z"}]}
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            html = puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=(2026, 24))
        self.assertIn("In Sitzung 21/83 endet die Protokolldatei vorzeitig; 1 Rede laut DIP fehlt in den Zahlen und "
                      "in der Rangfolge dieser Woche. Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, "
                      "sind nicht mitgezählt.", html)
        entries[0]["report"]["validation_summary"]["protocol_cut"]["unplaced_reden"] = 1
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            html = puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=(2026, 24))
        self.assertIn("In Sitzung 21/83 endet die Protokolldatei vorzeitig; mindestens 1 Rede laut DIP fehlt", html)
        entries[0]["report"]["validation_summary"]["protocol_cut"] = None
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            html = puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=(2026, 24))
        self.assertNotIn("Protokolldatei", html)

    # Value: protects=with no comparison week the Wochenpuls card still says its Reden and Tagesordnungspunkte stop
    #   at a cut; fails_when=the single week's figures read as the whole week; why_new=TODOS "The shown week's
    #   Wochenpuls figures lose a cut sitting's part unnamed"; seam=puls.page
    def test_a_single_weeks_wochenpuls_card_names_its_cut_sitting(self):
        html = front_page([week_entry("2026-06-11", "21/83", protocol_cut=CUT), week_entry("2026-06-12", "21/84")],
                          (2026, 24))
        start = html.index("<h3>Wochenpuls</h3>")
        card = html[start:html.index("</article>", start)]
        self.assertIn('<p class="week-note week-cut">In Sitzung 21/83 endet die Protokolldatei vorzeitig; 1 Rede laut '
                      "DIP fehlt in den Werten aus KW 24/2026. Tagesordnungspunkte, die erst nach dem Abbruch "
                      "aufgerufen wurden, sind nicht mitgezählt.</p>", card)


def week_entry(datum, number, party="SPD", *, protocol_cut=None, indexed=True, positions=None, dip_positions=None):
    """A sitting of the Puls week fixtures with one Rede; ``protocol_cut`` marks it cut, ``positions`` are its
    Tagesordnungspunkt's DIP positions, and ``dip_positions`` DIP's list of the sitting's Vorgangspositionen
    (``api_records.vorgangspositionen``, page and quadrant included; see ``dip_position``)."""
    from test_build_site import SittingWeekComparisonTests as W
    entry = W._entry(datum, number, [W._item(1, [(party, 100)], positions)])
    entry["report"]["validation_summary"].update(
        {"xml_top_count": 1, "xml_speech_count": 1, "protocol_cut": copy.deepcopy(protocol_cut)})
    if protocol_cut:
        entry["report"]["api_records"] = {"aktivitaeten": [{"id": "z"}] if indexed else []}
    if dip_positions is not None:
        entry["report"].setdefault("api_records", {})["vorgangspositionen"] = copy.deepcopy(dip_positions)
    return entry


def stored_position(vorgang_id, vorgangsposition, typ="Gesetzgebung"):
    """A position on a stored Tagesordnungspunkt (``api.positions``)."""
    return {"vorgang_id": vorgang_id, "titel": f"Vorgang {vorgang_id}", "vorgangsposition": vorgangsposition,
            "vorgangstyp": typ}


def dip_position(vorgang_id, vorgangsposition, page, quadrant="A", titel=None, typ="Gesetzgebung"):
    """One of DIP's Vorgangspositionen of a sitting as the report keeps it, at a page and quadrant."""
    return {"vorgang_id": vorgang_id, "titel": titel or f"Vorgang {vorgang_id}", "vorgangsposition": vorgangsposition,
            "vorgangstyp": typ, "fundstelle": {"anfangsseite": page, "anfangsquadrant": quadrant}}


def front_page(entries, week):
    with mock.patch("sys.stderr", new_callable=io.StringIO):
        return puls_page.page(entries, database_href=None, today=date(2026, 9, 15), week=week)


class PulsWeekFloorTests(unittest.TestCase):
    # Value: protects=a week holding a cut sitting DIP has not indexed gives its count of the others as a floor, as
    #   DATA.md and the Daten page do; fails_when=the sentence gives an exact count; why_new=TODOS cut review item 16a;
    #   seam=puls.page
    def test_an_unindexed_sitting_makes_the_weeks_count_a_floor(self):
        unindexed = {**CUT, "unplaced_reden": None, "entries": []}
        html = front_page([week_entry("2026-06-11", "21/83", protocol_cut=CUT),
                           week_entry("2026-06-12", "21/84", protocol_cut=unindexed, indexed=False)], (2026, 24))
        self.assertIn("In 2 Sitzungen dieser Woche (21/83, 21/84) endet die Protokolldatei vorzeitig; mindestens 1 Rede "
                      "laut DIP fehlt in den Zahlen und in der Rangfolge dieser Woche, und 21/84 hat DIP noch nicht "
                      "erfasst. Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, sind nicht "
                      "mitgezählt.", html)


    # Value: protects=a week holding a cut sitting with Reden DIP lists but cannot place gives its count as a floor;
    #   fails_when=week_cut_note drops the unplaced_reden term and the sentence states an exact count;
    #   why_new=PulsWeekFloorTests covers only the unindexed cause of the floor; seam=none;
    #   no_claim=the Daten page and DATA.md wording (separate renderers)
    def test_unplaced_reden_make_the_weeks_count_a_floor(self):
        html = front_page([week_entry("2026-06-11", "21/83", protocol_cut={**CUT, "unplaced_reden": 2})], (2026, 24))
        self.assertIn("In Sitzung 21/83 endet die Protokolldatei vorzeitig; mindestens 1 Rede laut DIP fehlt in "
                      "den Zahlen und in der Rangfolge dieser Woche. Tagesordnungspunkte", html)


class WeekCutNoteBranchTests(unittest.TestCase):
    """Every branch of cut_gap_sentence, read off the rendered page in the three notes that say Tagesordnungspunkte
    stop at the cut too: the page head (the Zahlen of the facts line and the Rangfolge), the Wochenpuls card (KW 24)
    and the compared week's note (KW 23). Both weeks hold the same sittings on the same weekdays, so whole weeks are
    compared."""

    HEAD = "in den Zahlen und in der Rangfolge dieser Woche"
    CARD = "in den Werten aus KW 24/2026"
    COMPARED = "in den Vergleichswerten aus KW 23/2026"
    COUNTED = "Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, sind nicht mitgezählt."
    MISSING = "Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, fehlen {where}."
    ZU_PROTOKOLL_ONLY = {**CUT, "entries": [CUT["entries"][1]]}
    UNINDEXED = {**CUT, "unplaced_reden": None, "entries": []}

    @staticmethod
    def notes(html):
        """The page head's note, the Wochenpuls card's and the compared week's, each the whole paragraph."""
        def note(part):
            found = re.findall(r'<p class="week-note week-cut">(.*?)</p>', part)
            return found[0] if found else None
        compare = html[html.index('id="wochenvergleich"'):]
        return (note(html[:html.index('class="radar"')]),
                note(WeekComparisonCutTests.card(compare, "Wochenpuls")),
                note(compare[:compare.index('<div class="week-grid">')]))

    def page(self, sittings):
        """KW 23 and KW 24, each holding ``sittings``: (weekday offset, number in KW 23, number in KW 24, cut)."""
        entries = []
        for monday, column in (("2026-06-01", 1), ("2026-06-08", 2)):
            for offset, *numbers, protocol_cut in sittings:
                datum = (date.fromisoformat(monday) + timedelta(days=offset)).isoformat()
                entries.append(week_entry(datum, numbers[column - 1], protocol_cut=protocol_cut,
                                          indexed=protocol_cut is not self.UNINDEXED))
        return front_page(entries, (2026, 24))

    def assert_reads(self, sittings, first, *, every_unindexed=False):
        """Each note is ``first`` (with ``{where}``, ``{scope}`` and the week's sitting numbers as ``{a}``, ``{b}``),
        then the Tagesordnungspunkte sentence: „nicht mitgezählt“, or where DIP has indexed no cut sitting, with the
        note's own place."""
        head, card, compared = self.notes(self.page(sittings))
        numbers = {"a": sittings[0][2], "b": sittings[-1][2]}
        earlier = {"a": sittings[0][1], "b": sittings[-1][1]}
        for note, where, scope, names in ((head, self.HEAD, "dieser Woche", numbers),
                                          (card, self.CARD, "dieser Woche", numbers),
                                          (compared, self.COMPARED, "der Vergleichswoche", earlier)):
            second = self.MISSING.format(where=where) if every_unindexed else self.COUNTED
            self.assertEqual(note, f"{first.format(where=where, scope=scope, **names)} {second}")

    # Value: protects=every branch of the cut sentence is followed by the Tagesordnungspunkte sentence in the form that
    #   is true for it, read where it renders; the page head names the facts line's Zahlen with the Rangfolge, and
    #   states its place once; fails_when=a note claims Tagesordnungspunkte are missing from a place it does not name,
    #   or names a place twice; why_new=TODOS "The Puls facts line counts a cut week's Reden and Tagesordnungspunkte
    #   without a note" and the 2026-12-13 review (a, b, d); seam=puls.page
    def test_reden_missing(self):
        self.assert_reads([(2, "21/80", "21/83", CUT)],
                          "In Sitzung {a} endet die Protokolldatei vorzeitig; 1 Rede laut DIP fehlt {where}.")

    def test_only_reden_zu_protokoll_after_the_cut(self):
        self.assert_reads([(2, "21/80", "21/83", self.ZU_PROTOKOLL_ONLY)],
                          "In Sitzung {a} endet die Protokolldatei vorzeitig; keine Rede laut DIP fehlt {where}.")

    def test_an_open_floor(self):
        self.assert_reads([(2, "21/80", "21/83", {**self.ZU_PROTOKOLL_ONLY, "unplaced_reden": 1})],
                          "In Sitzung {a} endet die Protokolldatei vorzeitig; wie viele Reden {where} fehlen, ist offen.")

    def test_one_of_two_sittings_unindexed(self):
        self.assert_reads([(2, "21/80", "21/83", CUT), (3, "21/81", "21/84", self.UNINDEXED)],
                          "In 2 Sitzungen {scope} ({a}, {b}) endet die Protokolldatei vorzeitig; mindestens 1 Rede laut "
                          "DIP fehlt {where}, und {b} hat DIP noch nicht erfasst.")

    def test_every_cut_sitting_unindexed(self):
        self.assert_reads([(2, "21/80", "21/83", self.UNINDEXED)],
                          "In Sitzung {a} endet die Protokolldatei vorzeitig; was fehlt, hat DIP noch nicht erfasst.",
                          every_unindexed=True)

    # Value: protects=two reports of one sitting, one unindexed, read as one unindexed sitting in both sentences, as
    #   cut_gap_sentence counts distinct sittings; fails_when=the second sentence counts reports and reads „nicht
    #   mitgezählt“ after „was fehlt, hat DIP noch nicht erfasst“; why_new=plan test 7; seam=puls.page
    def test_two_reports_of_one_sitting_one_unindexed(self):
        self.assert_reads([(2, "21/80", "21/83", CUT), (2, "21/80", "21/83", self.UNINDEXED)],
                          "In Sitzung {a} endet die Protokolldatei vorzeitig; was fehlt, hat DIP noch nicht erfasst.",
                          every_unindexed=True)

    # Value: protects=on a week whose radar ranks no row (no Rede extracted) the page head names the Zahlen only, in
    #   both forms of the second sentence; fails_when=it names a Rangfolge the page does not show; why_new=the
    #   2026-12-13 review (c); seam=puls.page
    def test_a_week_with_no_rangfolge(self):
        from test_build_site import SittingWeekComparisonTests as W
        for protocol_cut, first, second in (
                (CUT, "1 Rede laut DIP fehlt in den Zahlen dieser Woche.", self.COUNTED),
                (self.UNINDEXED, "was fehlt, hat DIP noch nicht erfasst.",
                 self.MISSING.format(where="in den Zahlen dieser Woche"))):
            with self.subTest(first):
                entry = week_entry("2026-06-10", "21/83", protocol_cut=protocol_cut,
                                   indexed=protocol_cut is not self.UNINDEXED)
                entry["report"]["agenda_items"] = [W._item(1, [])]
                html = front_page([entry], (2026, 24))
                self.assertIn('<p class="week-note week-cut">In Sitzung 21/83 endet die Protokolldatei vorzeitig; '
                              f"{first} {second}</p>", html[:html.index('class="radar"')])
                self.assertNotIn('<ul class="radar-list">', html)


class WeekComparisonCutTests(unittest.TestCase):
    """KW 24/2026 against KW 23/2026: the deltas shift by what the earlier week's cut files lack."""

    @staticmethod
    def comparison(entries):
        html = front_page(entries, (2026, 24))
        start = html.index('id="wochenvergleich"')
        return html[start:html.index("</section>", start)]

    @staticmethod
    def head(section):
        """The section above its cards, where the comparison note stands."""
        return section[:section.index('<div class="week-grid">')]

    @staticmethod
    def note(number):
        return (f'<p class="week-note week-cut">In Sitzung {number} endet die Protokolldatei vorzeitig; 1 Rede laut DIP '
                "fehlt in den Vergleichswerten aus KW 23/2026. Tagesordnungspunkte, die erst nach dem Abbruch "
                "aufgerufen wurden, sind nicht mitgezählt.</p>")

    @staticmethod
    def card_note(sentence):
        """The Wochenpuls card's note of the shown week's cut sittings, whose first sentence is ``sentence``: it
        names the shown week, KW 24/2026, never the compared week whose figures stand beside its values."""
        return (f'<p class="week-note week-cut">{sentence} in den Werten aus KW 24/2026. Tagesordnungspunkte, die erst '
                "nach dem Abbruch aufgerufen wurden, sind nicht mitgezählt.</p>")

    # Value: protects=a Wochenvergleich against a week holding a cut sitting names it; fails_when=Redeanteil deltas
    #   shift with no word of it; why_new=TODOS cut review item 11; seam=puls.page
    def test_the_comparison_names_the_earlier_weeks_cut_sitting(self):
        section = self.comparison([week_entry("2026-06-04", "21/81", protocol_cut=CUT),
                                   week_entry("2026-06-11", "21/83")])
        self.assertIn(self.note("21/81"), section)
        whole = self.comparison([week_entry("2026-06-04", "21/81"), week_entry("2026-06-11", "21/83")])
        self.assertNotIn("Protokolldatei", whole)
        own = self.comparison([week_entry("2026-06-04", "21/81"),
                               week_entry("2026-06-11", "21/83", protocol_cut=CUT)])
        # The cards name their own figures' cut sittings; the comparison note above them names none here.
        self.assertNotIn("Protokolldatei", self.head(own))

    # Value: protects=with unequal sitting counts only the compared weekdays' cuts are named, and with no shared
    #   weekday every cut of the week whose figures stand beside this one's; fails_when=the note names a sitting no
    #   compared figure holds, or drops one it does; why_new=TODOS cut review item 11; seam=puls.page
    def test_only_the_compared_sittings_are_named(self):
        thursday = week_entry("2026-06-11", "21/83")
        outside = self.comparison([week_entry("2026-06-03", "21/80", protocol_cut=CUT),
                                   week_entry("2026-06-04", "21/81"), thursday])
        self.assertNotIn("Protokolldatei", self.head(outside))
        inside = self.comparison([week_entry("2026-06-03", "21/80", protocol_cut=CUT),
                                  week_entry("2026-06-04", "21/81", protocol_cut=CUT), thursday])
        self.assertIn(self.note("21/81"), inside)
        self.assertNotIn("21/80 ", inside.split('week-cut">')[1].split("</p>")[0] + " ")
        no_shared = self.comparison([week_entry("2026-06-02", "21/79", protocol_cut=CUT),
                                     week_entry("2026-06-03", "21/80"), thursday])
        self.assertIn(self.note("21/79"), no_shared)

    @staticmethod
    def card(section, title):
        start = section.index(f"<h3>{title}</h3>")
        return section[start:section.index("</article>", start)]

    # Value: protects=a week like KW 46/2026 (21/108 cut) says on its Wochenpuls card that its Reden and
    #   Tagesordnungspunkte stop at the cut, and the compared week's note says its TOPs do too; fails_when=the card's
    #   TOP or Reden figure, or the TOP delta, reads as the whole week; why_new=TODOS "The shown week's Wochenpuls
    #   figures lose a cut sitting's part unnamed"; seam=puls.page
    def test_the_wochenpuls_card_names_the_shown_weeks_cut_sitting(self):
        section = self.comparison([week_entry("2026-06-02", "21/79"), week_entry("2026-06-03", "21/80", protocol_cut=CUT),
                                   week_entry("2026-06-04", "21/81"), week_entry("2026-06-09", "21/82"),
                                   week_entry("2026-06-10", "21/83", protocol_cut=CUT), week_entry("2026-06-11", "21/84")])
        card = self.card(section, "Wochenpuls")
        note = self.card_note("In Sitzung 21/83 endet die Protokolldatei vorzeitig; 1 Rede laut DIP fehlt")
        self.assertIn(note, card)
        # Directly under the figures it covers, above the sparkline and its own note.
        self.assertLess(card.index('<div class="week-metrics">'), card.index(note))
        self.assertLess(card.index(note), card.index('class="week-spark"'))
        self.assertIn(self.note("21/80"), self.head(section))
        whole = self.card(self.comparison([week_entry("2026-06-03", "21/80"), week_entry("2026-06-10", "21/83")]),
                          "Wochenpuls")
        self.assertNotIn("Protokolldatei", whole)

    # Value: protects=on a weekday basis the card names only the shown week's cut sittings on the compared weekdays,
    #   whose figures it shows; fails_when=the note names a sitting no shown figure holds, or drops one it does;
    #   why_new=TODOS "The shown week's Wochenpuls figures lose a cut sitting's part unnamed"; seam=puls.page
    def test_the_card_names_only_the_compared_weekdays_cut_sittings(self):
        card = self.card(self.comparison([week_entry("2026-06-03", "21/80"), week_entry("2026-06-04", "21/81"),
                                          week_entry("2026-06-09", "21/82", protocol_cut=CUT),
                                          week_entry("2026-06-10", "21/83", protocol_cut=CUT),
                                          week_entry("2026-06-11", "21/84", protocol_cut=CUT)]), "Wochenpuls")
        self.assertIn(self.card_note("In 2 Sitzungen der verglichenen Sitzungstage (21/83, 21/84) endet die "
                                     "Protokolldatei vorzeitig; 2 Reden laut DIP fehlen"), card)

    # Value: protects=with no shared weekday the card's figures are the whole shown week, so every cut sitting of it
    #   is named; fails_when=a cut sitting drops out of the note; why_new=TODOS "The shown week's Wochenpuls figures
    #   lose a cut sitting's part unnamed" (basis None, outside-voice review 9); seam=puls.page
    def test_with_no_shared_weekday_the_card_names_every_cut_sitting_of_the_week(self):
        card = self.card(self.comparison([week_entry("2026-06-04", "21/81"),
                                          week_entry("2026-06-09", "21/82", protocol_cut=CUT),
                                          week_entry("2026-06-10", "21/83", protocol_cut=CUT)]), "Wochenpuls")
        self.assertIn(self.card_note("In 2 Sitzungen dieser Woche (21/82, 21/83) endet die Protokolldatei vorzeitig; "
                                     "2 Reden laut DIP fehlen"), card)

    @staticmethod
    def page_head(entries):
        """The page above the radar: the head and its note, which speaks for the Zahlen and the Rangfolge."""
        html = front_page(entries, (2026, 24))
        return html[:html.index('class="radar"')]

    @staticmethod
    def share_note(sentence):
        return f'<p class="week-note week-cut">{sentence} in den Anteilen aus KW 24/2026.</p>'

    # Value: protects=on a weekday basis the Redeanteil card names only the cut sittings on the compared weekdays,
    #   whose Reden its shares hold, while the page head names every cut sitting of the week for the Rangfolge;
    #   fails_when=the card names a sitting its shares do not hold, or the page head claims the Redeanteil;
    #   why_new=TODOS "The Puls page-head cut note names the whole week where the Redeanteil card shows only the
    #   compared days" (option b); seam=puls.page
    def test_the_redeanteil_card_names_only_the_compared_weekdays_cut_sittings(self):
        entries = [week_entry("2026-06-03", "21/80"), week_entry("2026-06-04", "21/81"),
                   week_entry("2026-06-09", "21/82", protocol_cut=CUT),
                   week_entry("2026-06-10", "21/83", protocol_cut=CUT),
                   week_entry("2026-06-11", "21/84", protocol_cut=CUT)]
        card = self.card(self.comparison(entries), "Redeanteil der Fraktionen und Gruppen")
        note = self.share_note("In 2 Sitzungen der verglichenen Sitzungstage (21/83, 21/84) endet die Protokolldatei "
                               "vorzeitig; 2 Reden laut DIP fehlen")
        self.assertIn(note, card)
        self.assertNotIn("21/82", card)
        # After the card's own note on what the shares are.
        self.assertLess(card.index("Anteil an allen Reden der verglichenen Sitzungstage"), card.index(note))
        head = self.page_head(entries)
        self.assertIn('<p class="week-note week-cut">In 3 Sitzungen dieser Woche (21/82, 21/83, 21/84) endet die '
                      "Protokolldatei vorzeitig; 3 Reden laut DIP fehlen in den Zahlen und in der Rangfolge dieser "
                      "Woche. Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, sind nicht "
                      "mitgezählt.</p>", head)
        self.assertNotIn("Redeanteil", head.split('week-cut">')[1].split("</p>")[0])

    # Value: protects=comparing whole weeks, or with no shared weekday, the Redeanteil card's shares are the whole
    #   shown week, so every cut sitting of it is named; a week without a cut has no note; fails_when=a cut sitting
    #   drops out of the card's note; why_new=TODOS "The Puls page-head cut note names the whole week …";
    #   seam=puls.page
    def test_on_whole_weeks_the_redeanteil_card_names_every_cut_sitting_of_the_week(self):
        title = "Redeanteil der Fraktionen und Gruppen"
        totals = self.card(self.comparison([week_entry("2026-06-03", "21/80"), week_entry("2026-06-04", "21/81"),
                                            week_entry("2026-06-10", "21/83", protocol_cut=CUT),
                                            week_entry("2026-06-11", "21/84", protocol_cut=CUT)]), title)
        self.assertIn(self.share_note("In 2 Sitzungen dieser Woche (21/83, 21/84) endet die Protokolldatei vorzeitig; "
                                      "2 Reden laut DIP fehlen"), totals)
        no_shared = self.card(self.comparison([week_entry("2026-06-04", "21/81"),
                                               week_entry("2026-06-09", "21/82", protocol_cut=CUT),
                                               week_entry("2026-06-10", "21/83", protocol_cut=CUT)]), title)
        self.assertIn(self.share_note("In 2 Sitzungen dieser Woche (21/82, 21/83) endet die Protokolldatei vorzeitig; "
                                      "2 Reden laut DIP fehlen"), no_shared)
        whole = self.card(self.comparison([week_entry("2026-06-04", "21/81"), week_entry("2026-06-11", "21/83")]),
                          title)
        self.assertNotIn("Protokolldatei", whole)
        # The compared week's cut is the head note's, not the card's.
        before = self.card(self.comparison([week_entry("2026-06-04", "21/81", protocol_cut=CUT),
                                            week_entry("2026-06-11", "21/83")]), title)
        self.assertNotIn("Protokolldatei", before)

    # Value: protects=with no comparison week the Redeanteil card names the shown week's cut sittings;
    #   fails_when=the single week's shares read as complete; why_new=TODOS "The Puls page-head cut note names the
    #   whole week …" (option b: the card carries its own note); seam=puls.page
    def test_a_single_weeks_redeanteil_card_names_its_cut_sitting(self):
        html = front_page([week_entry("2026-06-11", "21/83", protocol_cut=CUT), week_entry("2026-06-12", "21/84")],
                          (2026, 24))
        card = self.card(html, "Redeanteil der Fraktionen und Gruppen")
        self.assertIn(self.share_note("In Sitzung 21/83 endet die Protokolldatei vorzeitig; 1 Rede laut DIP fehlt"), card)
        whole = front_page([week_entry("2026-06-11", "21/83"), week_entry("2026-06-12", "21/84")], (2026, 24))
        self.assertNotIn("Protokolldatei", whole)

    # Value: protects=when an older week is shown, the Wochenpuls and Redeanteil cards leave out a later week's cut
    #   sitting, with a comparison week and without one; fails_when=a card names a sitting its figures do not hold;
    #   why_new=the 2026-12-13 review (a), plan test 8; seam=puls.page
    def test_the_cards_leave_out_a_later_weeks_cut_sitting(self):
        later = week_entry("2026-06-18", "21/85", protocol_cut=CUT)
        compared = self.comparison([week_entry("2026-06-04", "21/81"), week_entry("2026-06-11", "21/83"), later])
        single = front_page([week_entry("2026-06-11", "21/83"), later], (2026, 24))
        for name, page in (("compared", compared), ("single", single)):
            for title in ("Wochenpuls", "Redeanteil der Fraktionen und Gruppen"):
                with self.subTest(name, card=title):
                    self.assertNotIn("Protokolldatei", self.card(page, title))

    # Value: protects=two cut sittings on one weekday are both named on the Wochenpuls and Redeanteil cards, on a
    #   weekday basis; fails_when=one of them drops out of a card's note; why_new=the 2026-12-13 review (a), plan
    #   test 9; seam=puls.page
    def test_two_cut_sittings_on_one_weekday_are_both_named(self):
        section = self.comparison([week_entry("2026-06-03", "21/80"), week_entry("2026-06-04", "21/81"),
                                   week_entry("2026-06-10", "21/82", protocol_cut=CUT),
                                   week_entry("2026-06-10", "21/83", protocol_cut=CUT),
                                   week_entry("2026-06-11", "21/84")])
        sentence = ("In 2 Sitzungen der verglichenen Sitzungstage (21/82, 21/83) endet die Protokolldatei vorzeitig; "
                    "2 Reden laut DIP fehlen")
        self.assertIn(self.card_note(sentence), self.card(section, "Wochenpuls"))
        self.assertIn(self.share_note(sentence), self.card(section, "Redeanteil der Fraktionen und Gruppen"))

    # Value: protects=the page head, the radar's note, names only the shown week's cut sittings; fails_when=a cut
    #   sitting of an earlier or later week is named for this week's Rangfolge; why_new=TODOS "The Puls page-head cut
    #   note names the whole week …"; seam=puls.page
    def test_the_page_head_names_only_the_shown_weeks_cut_sittings(self):
        for other in ("2026-06-04", "2026-06-18"):
            with self.subTest(other=other):
                head = self.page_head([week_entry(other, "21/80", protocol_cut=CUT), week_entry("2026-06-11", "21/83")])
                self.assertNotIn("Protokolldatei", head)

    @staticmethod
    def position(vorgang_id, vorgangsposition):
        return {"vorgang_id": vorgang_id, "titel": f"Vorgang {vorgang_id}", "vorgangsposition": vorgangsposition,
                "vorgangstyp": "Gesetzgebung"}

    def returning_card(self, *, earlier_cut=None, compared_cut=None, shown_cut=CUT, second_shown_cut=None, later_cut=None,
                       returns=True, extra=()):
        """The returning card of KW 24/2026 against KW 23/2026: KW 22 (21/78) holds V and R, KW 24 holds R (when
        ``returns``) in 21/83 and nothing in 21/84, and KW 25 (21/85) holds R again; ``extra`` sittings are added."""
        entries = [week_entry("2026-05-28", "21/78", protocol_cut=earlier_cut,
                              positions=[self.position("V", "1. Beratung"), self.position("R", "1. Beratung")]),
                   week_entry("2026-06-04", "21/81", protocol_cut=compared_cut),
                   week_entry("2026-06-10", "21/83", protocol_cut=shown_cut,
                              positions=[self.position("R" if returns else "N", "2. Beratung")]),
                   week_entry("2026-06-11", "21/84", protocol_cut=second_shown_cut),
                   week_entry("2026-06-18", "21/85", protocol_cut=later_cut,
                              positions=[self.position("R", "3. Beratung")]), *extra]
        return self.card(self.comparison(entries), "Wieder auf der Tagesordnung")

    @staticmethod
    def returning_note(head):
        return (f'<p class="week-note week-cut">{head} endet die Protokolldatei vorzeitig; Tagesordnungspunkte, die erst '
                "danach aufgerufen wurden, fehlen in diesen Angaben.</p>")

    # Value: protects=the „Wieder auf der Tagesordnung“ card, which reads the stored Tagesordnungspunkte of the shown
    #   and earlier weeks, names their cut sittings, with no count, and its count stays as it was; fails_when=a
    #   Vorgang called after a cut is missing from the card with no word of it, a later week's cut is named, or the
    #   count moves; why_new=TODOS "„Wieder auf der Tagesordnung“ and the Wochenradar lose a cut sitting's later
    #   Vorgänge unnamed"; seam=puls.page
    def test_the_returning_card_names_the_cut_sittings_it_reads(self):
        count = ('<p class="week-note">1 von 1 Vorgängen dieser Woche standen schon in einer früheren Woche mit '
                 "Sitzung auf der Tagesordnung.</p>")
        shown = self.returning_card()
        self.assertIn(count, shown)
        self.assertIn("Vorgang R", shown)
        note = self.returning_note("In Sitzung 21/83 dieser Woche")
        self.assertIn(note, shown)
        self.assertLess(shown.index(count), shown.index(note))
        self.assertNotRegex(note, r"\d+ (Rede|Tagesordnungspunkt)")
        # The shown week's cut sittings are always named; earlier ones are counted, since on real data they run
        # back years (33 in the reference store) and a list of five would hide this week's behind „weitere“.
        self.assertIn(self.returning_note("In 2 Sitzungen dieser Woche (21/83, 21/84)"),
                      self.returning_card(second_shown_cut=CUT))
        self.assertIn(self.returning_note("In 2 Sitzungen dieser Woche (21/83, 21/84) und in 2 Sitzungen früherer "
                                          "Wochen"),
                      self.returning_card(earlier_cut=CUT, compared_cut=CUT, second_shown_cut=CUT))
        # A single earlier cut sitting is named with its week, also one in a week older than the compared one.
        earlier = self.returning_card(earlier_cut=CUT, shown_cut=None)
        self.assertIn(count, earlier)
        self.assertIn(self.returning_note("In Sitzung 21/78 (KW 22/2026)"), earlier)
        self.assertIn(self.returning_note("In 2 Sitzungen früherer Wochen"),
                      self.returning_card(earlier_cut=CUT, compared_cut=CUT, shown_cut=None))
        self.assertIn(self.returning_note("In Sitzung 21/83 dieser Woche und in Sitzung 21/78 (KW 22/2026)"),
                      self.returning_card(earlier_cut=CUT))
        # A later week's cut is not read by the card, so it is not named.
        later = self.returning_card(shown_cut=None, later_cut=CUT)
        self.assertIn(count, later)
        self.assertNotIn("Protokolldatei", later)
        self.assertNotIn("Protokolldatei", self.returning_card(shown_cut=None))
        # With nothing returning the card still says what its reading lacks.
        none = self.returning_card(returns=False)
        self.assertIn("Kein Vorgang dieser Woche stand zuvor schon einmal auf der Tagesordnung", none)
        self.assertIn(self.returning_note("In Sitzung 21/83 dieser Woche"), none)

    # Value: protects=the returning card names several earlier cut sittings of one week with that week, alone and
    #   after the shown week's, and counts two reports of one sitting once, shown or earlier; fails_when=one week reads
    #   „früherer Wochen“, or a sitting is counted twice and the shown one drops „dieser Woche“; why_new=the
    #   2026-12-13 review (b, d), plan test 10; seam=puls.page
    def test_the_returning_card_counts_distinct_sittings_and_names_one_earlier_week(self):
        friday = week_entry("2026-06-05", "21/82", protocol_cut=CUT)
        self.assertIn(self.returning_note("In 2 Sitzungen aus KW 23/2026 (21/81, 21/82)"),
                      self.returning_card(shown_cut=None, compared_cut=CUT, extra=[friday]))
        self.assertIn(self.returning_note("In Sitzung 21/83 dieser Woche und in 2 Sitzungen aus KW 23/2026 (21/81, "
                                          "21/82)"),
                      self.returning_card(compared_cut=CUT, extra=[friday]))
        self.assertIn(self.returning_note("In Sitzung 21/78 (KW 22/2026)"),
                      self.returning_card(earlier_cut=CUT, shown_cut=None,
                                          extra=[week_entry("2026-05-28", "21/78", protocol_cut=CUT)]))
        self.assertIn(self.returning_note("In Sitzung 21/83 dieser Woche"),
                      self.returning_card(extra=[week_entry("2026-06-10", "21/83", protocol_cut=CUT)]))

    # Value: protects=the Wochenpuls sparkline names the cut sittings of every week it plots, an older one included;
    #   fails_when=a week's bar reads low with no word that the file stops early; why_new=TODOS "The Puls sparkline
    #   spans cut weeks without naming them"; seam=puls.page
    def test_the_sparkline_names_the_cut_sittings_of_every_plotted_week(self):
        card = self.card(self.comparison([week_entry("2026-05-21", "21/77", protocol_cut=CUT),
                                          week_entry("2026-06-04", "21/81"), week_entry("2026-06-11", "21/83")]),
                         "Wochenpuls")
        self.assertIn('<p class="week-note week-cut">In Sitzung 21/77 endet die Protokolldatei vorzeitig; 1 Rede laut DIP '
                      "fehlt in diesem Verlauf. Gestrichelt: die fehlenden Reden.</p>", card)
        several = self.card(self.comparison([week_entry("2026-05-21", "21/77", protocol_cut=CUT),
                                             week_entry("2026-06-04", "21/81", protocol_cut=CUT),
                                             week_entry("2026-06-11", "21/83")]), "Wochenpuls")
        self.assertIn("In 2 Sitzungen der gezeigten Wochen (21/77, 21/81) endet die Protokolldatei vorzeitig; 2 Reden "
                      "laut DIP fehlen in diesem Verlauf.", several)
        whole = self.card(self.comparison([week_entry("2026-05-21", "21/77"), week_entry("2026-06-04", "21/81"),
                                           week_entry("2026-06-11", "21/83")]), "Wochenpuls")
        self.assertNotIn("Protokolldatei", whole)
        self.assertNotIn("spark-gap", whole)

    # Value: protects=each sparkline point carries its week's cut sittings and the Reden DIP lists after them, its
    #   value stays the stored count, and the bars scale by value plus cap; fails_when=a cap overflows the track or
    #   the point's value counts DIP's Reden; why_new=TODOS "The Puls sparkline spans cut weeks without naming them";
    #   seam=renderer
    def test_sparkline_points_carry_the_cut_and_scale_with_it(self):
        weeks = {(2026, 21): [week_entry("2026-05-21", "21/77", protocol_cut=CUT),
                              week_entry("2026-05-22", "21/78", protocol_cut={**CUT, "unplaced_reden": 1})],
                 (2026, 23): [week_entry("2026-06-04", "21/81")]}
        points = pulse_html.week_sparkline_points(weeks, (2026, 23))
        self.assertEqual([(p["value"], p["cut_sittings"], p["cut_reden"], p["cut_open"]) for p in points],
                         [(2, ["21/77", "21/78"], 2, True), (1, [], 0, False)])
        html = pulse_html.render_sparkline([{"label": "A", "value": 30, "cut_sittings": ["21/77"], "cut_reden": 10,
                                             "cut_open": False},
                                            {"label": "B", "value": 40, "cut_sittings": [], "cut_reden": 0,
                                             "cut_open": False}])
        self.assertIn('<span class="spark-gap" style="height:25.0%"></span><span class="spark-bar" style="height:75.0%">',
                      html)
        self.assertIn('<span class="spark-week"><span class="spark-bar" style="height:100.0%">', html)
        # Value: protects=a cap never pushes past the track when the bar sits at its 6% floor, and the table names
        #   every cut file of a week; fails_when=the min() clamp is dropped, or the table cell drops a sitting;
        #   why_new=the cases above have no floored bar and one cut file per week; seam=none; no_claim=CSS rendering
        #   (HTML only)
        floored_points = [{"label": "A", "value": 0, "cut_sittings": ["21/77", "21/78", "21/79"], "cut_reden": 50,
                           "cut_open": False}]
        self.assertIn('<span class="spark-week"><span class="spark-gap" style="height:94.0%"></span>'
                      '<span class="spark-bar" style="height:6.0%">', pulse_html.render_sparkline(floored_points))
        self.assertIn('<tr><th scope="row">A</th><td class="num">0</td><td class="num">50</td>'
                      '<td>21/77, 21/78, 21/79</td></tr>', pulse_html.render_sparkline_table(floored_points))

    # Value: protects=the Debattenprofil card, which compares whole weeks, names the cut sittings of both, whose TOPs
    #   after the cut the store lacks; fails_when=its deltas shift with no word on the card; why_new=TODOS "The Puls
    #   sparkline spans cut weeks without naming them" (the Debattenprofil question); seam=puls.page
    def test_the_debattenprofil_names_the_cut_sittings_of_both_weeks(self):
        tail = " endet die Protokolldatei vorzeitig; Tagesordnungspunkte, die erst danach aufgerufen wurden, fehlen im Debattenprofil.</p>"
        one = self.card(self.comparison([week_entry("2026-06-04", "21/81"),
                                         week_entry("2026-06-11", "21/83", protocol_cut=CUT)]), "Debattenprofil")
        self.assertIn('<p class="week-note week-cut">In Sitzung 21/83' + tail, one)
        both = self.card(self.comparison([week_entry("2026-06-03", "21/80", protocol_cut=CUT),
                                          week_entry("2026-06-04", "21/81"),
                                          week_entry("2026-06-11", "21/83", protocol_cut=CUT)]), "Debattenprofil")
        self.assertIn("In 2 Sitzungen beider Wochen (21/80, 21/83)" + tail, both)
        whole = self.card(self.comparison([week_entry("2026-06-04", "21/81"), week_entry("2026-06-11", "21/83")]),
                          "Debattenprofil")
        self.assertNotIn("Protokolldatei", whole)

    def spark_card(self, cut_week_cut, *, indexed=True, more=()):
        """The Wochenpuls card of KW 21 (21/77 cut by ``cut_week_cut``), KW 23 and KW 24."""
        return self.card(self.comparison([week_entry("2026-05-21", "21/77", protocol_cut=cut_week_cut, indexed=indexed),
                                          *more, week_entry("2026-06-04", "21/81"),
                                          week_entry("2026-06-11", "21/83")]), "Wochenpuls")

    # Value: protects=a cut week's bar gets a dashed cap as tall as the Reden DIP lists after the cut, and keeps its
    #   stored count; fails_when=a cut week's dip looks like a quiet week, or the mark moves a figure;
    #   why_new=TODOS "The Puls sparkline spans cut weeks without naming them"; seam=puls.page
    def test_a_cut_weeks_bar_carries_a_dashed_cap(self):
        card = self.spark_card(CUT)
        self.assertEqual(card.count('class="spark-gap"'), 1)
        self.assertIn('<span class="spark-week"><span class="spark-gap"', card)
        self.assertIn('<tr><th scope="row">KW 21/2026</th><td class="num">1</td><td class="num">1</td>'
                      '<td>21/77</td></tr>', card)
        self.assertIn('<tr><th scope="row">KW 23/2026</th><td class="num">1</td><td class="num">–</td>'
                      '<td>–</td></tr>', card)
        self.assertNotIn(" open", card)

    # Value: protects=a cut whose count is open (DIP has not indexed it, or holds Reden it cannot place and lists none
    #   after the cut) outlines the bar instead of sizing a cap, and a floor keeps its cap with "mindestens";
    #   fails_when=an open count draws as zero or as exact; why_new=eng review D1; seam=puls.page
    def test_an_open_count_outlines_the_bar_and_a_floor_says_mindestens(self):
        unindexed = self.spark_card({**CUT, "unplaced_reden": None, "entries": []}, indexed=False)
        self.assertNotIn("spark-gap", unindexed)
        self.assertIn('<span class="spark-week"><span class="spark-bar open"', unindexed)
        self.assertIn('<tr><th scope="row">KW 21/2026</th><td class="num">1</td><td class="num">Anzahl offen</td>'
                      '<td>21/77</td></tr>', unindexed)
        self.assertIn("In Sitzung 21/77 endet die Protokolldatei vorzeitig; was fehlt, hat DIP noch nicht erfasst. "
                      "Gestrichelt umrandet: Wochen, in denen offen ist, wie viele fehlen.</p>", unindexed)
        unplaced = self.spark_card({**CUT, "unplaced_reden": 1, "entries": []})
        self.assertIn('<span class="spark-bar open"', unplaced)
        self.assertIn("In Sitzung 21/77 endet die Protokolldatei vorzeitig; wie viele Reden in diesem Verlauf fehlen, "
                      "ist offen. Gestrichelt umrandet:", unplaced)
        floor = self.spark_card({**CUT, "unplaced_reden": 2})
        self.assertEqual(floor.count('class="spark-gap"'), 1)
        self.assertNotIn(" open", floor)
        self.assertIn('<tr><th scope="row">KW 21/2026</th><td class="num">1</td><td class="num">mindestens 1</td>'
                      '<td>21/77</td></tr>', floor)
        self.assertIn("mindestens 1 Rede laut DIP fehlt in diesem Verlauf. Gestrichelt: die fehlenden Reden, soweit DIP "
                      "sie zählt.</p>", floor)

    # Value: protects=the legend names only the marks drawn, and a cut with no Rede after it (only zu Protokoll
    #   Reden) is named with no mark; fails_when=a legend explains a mark the chart lacks, or omits one it has;
    #   why_new=design review D5; seam=puls.page
    def test_the_legend_names_the_marks_drawn(self):
        only_written = {**CUT, "entries": [entry for entry in CUT["entries"] if entry["kind"] == "zu_protokoll"]}
        card = self.spark_card(only_written)
        self.assertIn("In Sitzung 21/77 endet die Protokolldatei vorzeitig; keine Rede laut DIP fehlt in diesem "
                      "Verlauf.</p>", card)
        self.assertNotIn("Gestrichelt", card)
        self.assertNotIn("spark-gap", card)
        self.assertNotIn(" open", card)
        both = self.spark_card(CUT, more=[week_entry("2026-05-28", "21/79", protocol_cut={**CUT, "unplaced_reden": None,
                                                                                          "entries": []},
                                                     indexed=False)])
        self.assertIn("Gestrichelt: die fehlenden Reden. Gestrichelt umrandet: Wochen, in denen offen ist, wie viele "
                      "fehlen.</p>", both)

    # Value: protects=each sparkline week's Reden, missing Reden and cut sittings are in a table a reader without a
    #   mouse reaches, in the wording the bars' marks stand for, and every cut sitting is named by its week;
    #   fails_when=a week, its count or a cut sitting is readable only on hover, or an open count reads as exact;
    #   why_new=TODOS "The Puls sparkline's bars are readable only on hover"; seam=renderer
    def test_the_sparkline_table_gives_each_weeks_values(self):
        only_written = {**CUT, "entries": [entry for entry in CUT["entries"] if entry["kind"] == "zu_protokoll"]}
        weeks = {(2026, 20): [week_entry("2026-05-14", "21/75")],
                 (2026, 21): [week_entry("2026-05-21", "21/77", protocol_cut=CUT)],
                 (2026, 22): [week_entry("2026-05-28", "21/79", protocol_cut={**CUT, "unplaced_reden": 2})],
                 (2026, 23): [week_entry("2026-06-04", "21/81", protocol_cut={**CUT, "unplaced_reden": None,
                                                                              "entries": []}, indexed=False)],
                 (2026, 24): [week_entry("2026-06-10", "21/82", protocol_cut=CUT),
                              week_entry("2026-06-11", "21/83", protocol_cut=CUT)],
                 (2026, 25): [week_entry("2026-06-18", "21/85", protocol_cut=only_written)]}
        table = pulse_html.render_sparkline_table(pulse_html.week_sparkline_points(weeks, (2026, 25)))
        self.assertTrue(table.startswith('<details class="spark-table"><summary>Verlauf als Tabelle '
                                         '(6 Wochen mit Dossier)</summary>'))
        self.assertIn('<th scope="col">Woche</th><th scope="col" class="num">Reden</th>'
                      '<th scope="col" class="num">Laut DIP fehlende Reden</th>'
                      '<th scope="col">Vorzeitig endende Protokolldateien</th>', table)
        rows = ['<tr><th scope="row">KW 20/2026</th><td class="num">1</td><td class="num">–</td><td>–</td></tr>',
                '<tr><th scope="row">KW 21/2026</th><td class="num">1</td><td class="num">1</td><td>21/77</td></tr>',
                '<tr><th scope="row">KW 22/2026</th><td class="num">1</td><td class="num">mindestens 1</td>'
                '<td>21/79</td></tr>',
                '<tr><th scope="row">KW 23/2026</th><td class="num">1</td><td class="num">Anzahl offen</td>'
                '<td>21/81</td></tr>',
                '<tr><th scope="row">KW 24/2026</th><td class="num">2</td><td class="num">2</td>'
                '<td>21/82, 21/83</td></tr>',
                '<tr><th scope="row">KW 25/2026</th><td class="num">1</td><td class="num">0</td><td>21/85</td></tr>']
        self.assertIn("<tbody>" + "".join(rows) + "</tbody>", table)
        whole = pulse_html.render_sparkline_table(pulse_html.week_sparkline_points(
            {(2026, 20): [week_entry("2026-05-14", "21/75")]}, (2026, 20)))
        self.assertIn('<thead><tr><th scope="col">Woche</th><th scope="col" class="num">Reden</th></tr></thead>'
                      '<tbody><tr><th scope="row">KW 20/2026</th><td class="num">1</td></tr></tbody>', whole)
        self.assertEqual(pulse_html.render_sparkline_table([]), "")

    # Value: protects=the Wochenpuls sparkline is an image with a label pointing to its table, and the table closes the
    #   card with one row per plotted week; fails_when=the bars are announced as nothing, or the values live only in
    #   `title`; why_new=TODOS "The Puls sparkline's bars are readable only on hover"; seam=puls.page
    def test_the_sparkline_is_a_labelled_image_with_its_table(self):
        card = self.spark_card(CUT)
        start = card.index('<div class="week-spark')
        chart = card[start:card.index("</div>", start)]
        self.assertTrue(chart.startswith(
            '<div class="week-spark" role="img" aria-label="Reden je Woche mit Dossier als Säulen; die Werte stehen in '
            'der Tabelle „Verlauf als Tabelle“ unter dem Diagramm.">'))
        self.assertNotIn("title=", chart)
        self.assertTrue(card.rstrip().endswith("</details>"))
        table = card[card.index('<details class="spark-table">'):]
        self.assertIn("(3 Wochen mit Dossier)", table)
        self.assertEqual(table.count('<th scope="row">'), 3)
        self.assertNotIn("<details class=\"spark-table\" open", card)

class RadarCutTraceTests(unittest.TestCase):
    """The Wochenradar's „Fortgesetzt“ trace where a Vorgang's first call stood after an earlier week's cut (CUT
    stops at page 103 B). KW 24/2026 is shown; its TOP continues Vorgang V."""

    @staticmethod
    def trace(html):
        """The radar rows' trace lines."""
        return re.findall(r'<p class="radar-trace">(.*?)</p>', html)

    AFTER_CUT = ('Fortgesetzt: 1. Beratung in KW 22/2026 (laut DIP, <a href="protocols/plenarprotokoll-21-78.html'
                 '#cut-gap-title">nach dem Abbruch der Protokolldatei von Sitzung 21/78</a>) &rarr; 2. Beratung diese '
                 "Woche")

    # Value: protects=a radar row whose Vorgang was first called after an earlier week's cut names that call from
    #   DIP's record, the cut sitting and its dossier's cut section, and the returning card's count stays as it was;
    #   fails_when=the row reads as new, or links a Tagesordnungspunkt the dossier does not hold; why_new=TODOS "The
    #   Wochenradar's „Fortgesetzt“ trace reads earlier weeks' cut sittings unnamed" (KW 46/2025, KW 50/2019);
    #   seam=puls.page
    def test_a_first_call_after_an_earlier_weeks_cut_is_named(self):
        html = front_page([week_entry("2026-05-28", "21/78", protocol_cut=CUT,
                                      dip_positions=[dip_position("V", "1. Beratung", 105)]),
                           week_entry("2026-06-04", "21/81"),
                           week_entry("2026-06-10", "21/83", positions=[stored_position("V", "2. Beratung")])],
                          (2026, 24))
        self.assertEqual(self.trace(html), [self.AFTER_CUT])
        card = WeekComparisonCutTests.card(html, "Wieder auf der Tagesordnung")
        self.assertIn("Kein Vorgang dieser Woche stand zuvor schon einmal auf der Tagesordnung", card)

    def shown(self, earlier, **shown_week):
        """The traces of KW 24/2026 after ``earlier`` sittings, its TOP continuing V (2. Beratung)."""
        shown_week.setdefault("positions", [stored_position("V", "2. Beratung")])
        return self.trace(front_page([*earlier, week_entry("2026-06-10", "21/83", **shown_week)], (2026, 24)))

    # Value: protects=the trace follows the row's lead Vorgang to its first call after an earlier cut, though another
    #   Vorgang of the same TOP has an older stored call (KW 46/2025, 21/40 TOP 3); fails_when=the row's trace names
    #   the other Vorgang's call; why_new=plan test 2; seam=puls.page
    def test_the_trace_follows_the_lead_vorgang(self):
        traces = self.shown([week_entry("2026-05-13", "21/75", positions=[stored_position("O", "Beratung", "Antrag")]),
                             week_entry("2026-05-28", "21/78", protocol_cut=CUT,
                                        dip_positions=[dip_position("V", "1. Beratung", 105)])],
                            positions=[stored_position("V", "2. Beratung"), stored_position("O", "Beratung", "Antrag")])
        self.assertEqual(traces, [self.AFTER_CUT])

    # Value: protects=a DIP position before the cut, or in the cut's own quadrant, is not credited to the cut;
    #   fails_when=a position no stored TOP carries reads as called after the cut; why_new=plan test 3 (mutation:
    #   drop the after_cut filter); seam=puls.page
    def test_a_position_before_the_cut_is_not_credited_to_it(self):
        for page, quadrant in ((102, "D"), (103, "B")):
            with self.subTest(page=page, quadrant=quadrant):
                self.assertEqual(self.shown([week_entry("2026-05-28", "21/78", protocol_cut=CUT, dip_positions=[
                    dip_position("V", "1. Beratung", page, quadrant)])]), [])

    # Value: protects=a call after the shown week's own cut makes no trace: the trace names an earlier week only;
    #   fails_when=the row continues itself; why_new=plan test 4 (mutation: <= for < in topic_row);
    #   seam=puls.page
    def test_a_call_after_the_shown_weeks_own_cut_makes_no_trace(self):
        self.assertEqual(self.shown([week_entry("2026-06-04", "21/81")], protocol_cut=CUT,
                                    dip_positions=[dip_position("V", "3. Beratung", 105)]), [])

    # Value: protects=a Vorgang stored before an earlier cut and listed again after it keeps the link to its stored
    #   Tagesordnungspunkt; fails_when=the trace names the cut where the dossier holds the call;
    #   why_new=plan test 12 (mutation: put the after-cut positions first); seam=puls.page
    def test_a_stored_call_before_the_cut_keeps_its_link(self):
        traces = self.shown([week_entry("2026-05-28", "21/78", protocol_cut=CUT,
                                        positions=[stored_position("V", "1. Beratung")],
                                        dip_positions=[dip_position("V", "1. Beratung", 106)])])
        self.assertEqual(traces, ['Fortgesetzt: <a href="protocols/plenarprotokoll-21-78.html#top-1">1. Beratung in '
                                  "KW 22/2026</a> &rarr; 2. Beratung diese Woche"])

    # Value: protects=a position whose title names a Tagesordnungspunkt the file prints after the one holding its
    #   last Rede is not called „nach dem Abbruch“ (19/55, TOP 16), while a matching heading before that one changes
    #   nothing; fails_when=the trace says a call the file prints came after its cut; why_new=plan test 13;
    #   seam=puls.page
    def test_a_position_named_by_a_later_printed_top_is_not_after_the_cut(self):
        from test_build_site import SittingWeekComparisonTests as W
        bees = "Erste Beratung des Entwurfs eines Gesetzes zur Förderung der Bienen"

        def cut_sitting(before):
            entry = week_entry("2026-05-28", "21/78", protocol_cut=CUT, dip_positions=[
                dip_position("V", "1. Beratung", 105, titel="Gesetz zur Förderung der Bienen")])
            items = entry["report"]["agenda_items"]
            items[0]["xml_speakers"][0]["rede_id"] = CUT["last_rede_id"]
            printed = {**W._item(0 if before else 2, []), "heading": bees}
            items.insert(0 if before else 1, printed)
            return entry

        self.assertEqual(self.shown([cut_sitting(before=False)]), [])
        self.assertEqual(self.shown([cut_sitting(before=True)]), [self.AFTER_CUT])

    def called_beside(self, heading, titel, *, printed=(), decided=None):
        """The traces where V, called at page 105 as ``titel`` and decided on Drucksache ``decided``, follows a cut
        whose file still prints a Tagesordnungspunkt ``heading`` with the Drucksachen ``printed`` after its last
        Rede."""
        from test_build_site import SittingWeekComparisonTests as W
        position = dip_position("V", "1. Beratung", 105, titel=titel)
        if decided is not None:
            position["beschlussfassung"] = [{"beschlusstenor": "Überweisung", "dokumentnummer": decided}]
        entry = week_entry("2026-05-28", "21/78", protocol_cut=CUT, dip_positions=[position])
        items = entry["report"]["agenda_items"]
        items[0]["xml_speakers"][0]["rede_id"] = CUT["last_rede_id"]
        items.append({**W._item(2, []), "heading": heading,
                      "xml_drucksachen": [{"dokumentnummer": number} for number in printed]})
        return self.shown([entry])

    # Value: protects=a call after the cut whose title only resembles a later printed Tagesordnungspunkt (one law of
    #   the two it amends) keeps its trace; fails_when=the fuzzy title rule alone takes it for the printed one and the
    #   row reads as new, with no note; why_new=TODOS "What the ship review of the Puls radar cut notes left" (1);
    #   seam=puls.page
    def test_a_call_that_only_resembles_a_later_printed_top_is_after_the_cut(self):
        self.assertEqual(self.called_beside(
            "Erste Beratung des Entwurfs eines Gesetzes zur Änderung des Einkommensteuergesetzes und des "
            "Umsatzsteuergesetzes", "Gesetz zur Änderung des Einkommensteuergesetzes"), [self.AFTER_CUT])

    # Value: protects=19/55's Vorgang 239068, whose Tagesordnungspunkt 16 the file prints after its last Rede without
    #   a page or a Drucksache, is not called „nach dem Abbruch“; fails_when=the rule asks for a shared number or page;
    #   why_new=the heading and title are the store's own, the one position it leaves out; seam=puls.page
    def test_the_printed_top_of_19_55_is_not_after_the_cut(self):
        name = ("zur Umsetzung der Richtlinie (EU) 2016/2341 des Europäischen Parlaments und des Rates vom 14. Dezember "
                "2016 über die Tätigkeiten und die Beaufsichtigung von Einrichtungen der betrieblichen Altersversorgung "
                "(EbAV) (Neufassung)")
        self.assertEqual(self.called_beside(
            f"Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines Gesetzes {name}",
            f"Gesetz {name}"), [])

    # Value: protects=a printed heading names a call only by its whole name: an ordinal or another law's name before it,
    #   or more of the name after it, makes another law; the law's short name and the next part of the heading do not;
    #   fails_when=a boundary of the name is dropped or read too widely; why_new=TODOS as above, (3), the substring
    #   match; seam=puls.page
    def test_a_later_printed_top_names_a_call_by_its_whole_name(self):
        bees = "Gesetz zur Förderung der Bienen"
        for heading, titel, traces in (
                ("Beratung des Entwurfs eines Zweiten Gesetzes zur Förderung der Bienen", bees, [self.AFTER_CUT]),
                ("Zweites Gesetz zur Förderung der Bienen", bees, [self.AFTER_CUT]),
                ("Beratung des Entwurfs eines 2. Gesetzes zur Förderung der Bienen", bees, [self.AFTER_CUT]),
                ("Entwurf eines Gesetzes zur Förderung der Bienen, der Hummeln und der Wespen", bees, [self.AFTER_CUT]),
                ("Entwurf eines Gesetzes zur Änderung des Gesetzes zur Förderung der Bienen", bees, [self.AFTER_CUT]),
                ("Entwurf eines Gesetzes zur Förderung der Bienen – Strafbarkeit des Diebstahls", bees, [self.AFTER_CUT]),
                ("Entwurf eines Gesetzes zur Änderung des Grundgesetzes (Artikel 109 und 115)",
                 "Gesetz zur Änderung des Grundgesetzes", [self.AFTER_CUT]),
                ("Entwurf eines Gesetzes zur Förderung der Bienen (Bienenförderungsgesetz)", bees, []),
                ("Entwurf eines Gesetzes zur Förderung der Bienen – Bericht des Haushaltsausschusses", bees, []),
                ("Entwurf eines Gesetzes zur Förderung der Bienen – zu dem Antrag der Fraktion", bees, []),
                ("Entwurf eines Gesetzes zur Förderung der Bienen Beschlussempfehlung und Bericht des Ausschusses", bees, []),
                ("a) Entwurf eines Gesetzes zur Förderung der Bienen b) Beratung des Antrags der Fraktion", bees, []),
                ("Entwurf eines Zweiten Gesetzes zur Förderung der Bienen", "Zweites " + bees, [])):
            with self.subTest(heading=heading, titel=titel):
                self.assertEqual(self.called_beside(heading, titel), traces)

    # Value: protects=a call the file prints under its full title is not called „nach dem Abbruch“ for what stands
    #   around the title; fails_when=a word in -ten that is no ordinal, a two-letter list mark or a „hier:“ note reads
    #   as part of the name; why_new=the wording of stored headings (19/26, 19/224, 19/49) no other fixture holds;
    #   seam=puls.page
    def test_a_printed_title_names_the_call_whatever_surrounds_it(self):
        for heading, titel in (
                ("Beratung der Unterrichtung durch den Wehrbeauftragten Jahresbericht 2017 (59. Bericht)",
                 "Jahresbericht 2017 (59. Bericht)"),
                ("aa) Beratung des Antrags der Fraktion DIE LINKE Kükentöten wirklich beenden – Aufzucht männlicher "
                 "Küken fördern bb) Beratung des Antrags der Fraktion der FDP",
                 "Kükentöten wirklich beenden - Aufzucht männlicher Küken fördern"),
                ("Vorschlag für eine Verordnung über den Schutz der Bienen hier: Stellungnahme gegenüber der "
                 "Bundesregierung", "Vorschlag für eine Verordnung über den Schutz der Bienen")):
            with self.subTest(heading=heading):
                self.assertEqual(self.called_beside(heading, titel), [])

    # Value: protects=where the later printed heading words the matter differently, a Drucksache of DIP's decision that
    #   it prints names the call, in either spelling of the number, and another Drucksache does not; fails_when=a
    #   similar title is enough, or the numbers are compared as text; why_new=TODOS as above, (1), the shared
    #   Drucksache; seam=puls.page
    def test_a_shared_drucksache_names_a_call_worded_differently(self):
        heading = ("Beratung der Beschlussempfehlung des Petitionsausschusses (2. Ausschuss) Sammelübersicht 607 zu "
                   "Petitionen")
        titel = "Sammelübersicht 607 des Petitionsausschusses (2. Ausschuss) über Anträge zu Petitionen"
        for printed, decided, traces in (("20/301", "20/301", []), ("20/0301", "20/301", []),
                                         ("20/301", "20/300, 20/301", []),
                                         ("20/302", "20/301", [self.AFTER_CUT]), ("20/302", None, [self.AFTER_CUT]),
                                         ("", "", [self.AFTER_CUT])):
            with self.subTest(printed=printed, decided=decided):
                self.assertEqual(self.called_beside(heading, titel, printed=[printed], decided=decided), traces)

    # Value: protects=a Drucksache two Tagesordnungspunkte share does not name a call of another title;
    #   fails_when=the shared number alone leaves the call out; why_new=the number is only half of the rule;
    #   seam=puls.page
    def test_a_shared_drucksache_alone_does_not_name_a_call(self):
        self.assertEqual(self.called_beside("Beratung des Antrags Mehr Bienen in den Städten", "Bericht zur Fischerei",
                                            printed=["20/301"], decided="20/301"), [self.AFTER_CUT])

    # Value: protects=of one Vorgang's several calls after a cut the trace names the earliest by page, whatever order
    #   DIP lists them in; fails_when=positions_after_cut drops its page sort and the trace names a later call;
    #   why_new=every other fixture lists one after-cut position; seam=none; no_claim=DIP's own list order
    def test_the_trace_names_the_earliest_call_after_the_cut(self):
        traces = self.shown([week_entry("2026-05-28", "21/78", protocol_cut=CUT, dip_positions=[
            dip_position("V", "2. Beratung", 107), dip_position("V", "1. Beratung", 105)])])
        self.assertEqual(traces, [self.AFTER_CUT])

    # Value: protects=a Vorgang DIP lists after a cut only as a mitberaten twin is traced to that cut, as a stored
    #   twin is to its TOP; fails_when=the after-cut path reads positions without their twins and the row reads as new;
    #   why_new=no fixture gives an after-cut position a twin; seam=none; no_claim=the twin's own Vorgangsposition
    def test_a_twin_called_after_the_cut_is_traced_to_it(self):
        position = {**dip_position("O", "1. Beratung", 105),
                    "mitberaten": [{"id": "V", "titel": "Vorgang V", "vorgangstyp": "Gesetzgebung"}]}
        traces = self.shown([week_entry("2026-05-28", "21/78", protocol_cut=CUT, dip_positions=[position])])
        self.assertEqual(traces, [self.AFTER_CUT.replace("1. Beratung in KW 22/2026", "KW 22/2026")])

    # Value: protects=an earlier cut with no page (20/210 shape, DIP not indexed) builds Puls, credits no call to the
    #   cut and is named by the radar's note; fails_when=positions_after_cut reads a None page
    #   and the build crashes; why_new=every fixture cut has a page; seam=none; no_claim=where such a cut lies
    def test_a_cut_without_a_page_credits_no_call(self):
        pageless = {**CUT, "page": None, "quadrant": None, "unplaced_reden": None, "entries": []}
        html = front_page([week_entry("2026-05-28", "21/78", protocol_cut=pageless, indexed=False,
                                      dip_positions=[dip_position("V", "1. Beratung", 105)]),
                           week_entry("2026-06-10", "21/83", positions=[stored_position("V", "2. Beratung")])],
                          (2026, 24))
        self.assertEqual(self.trace(html), [])
        self.assertIn('<p class="week-note week-cut">In Sitzung 21/78 (KW 22/2026)' + RadarCutNoteTests.TAIL, html)


class RadarCutNoteTests(unittest.TestCase):
    """The radar's note of the earlier cut sittings whose part after the cut DIP has not recorded, so its „Fortgesetzt“
    lines can lack a call."""

    TAIL = (" endet die Protokolldatei vorzeitig; was danach aufgerufen wurde, ist bei DIP noch nicht vollständig "
            "erfasst und kann in den Angaben „Fortgesetzt“ fehlen.</p>")
    RECORDED = [dip_position("Q", "Beratung", 99)]

    @classmethod
    def radar(cls, earlier, *, shown_parties=(("SPD", 100),), **shown):
        """The radar section of KW 24/2026 after ``earlier`` sittings."""
        from test_build_site import SittingWeekComparisonTests as W
        entry = week_entry("2026-06-10", "21/83", **shown)
        entry["report"]["agenda_items"] = [W._item(1, list(shown_parties))]
        html = front_page([*earlier, entry], (2026, 24))
        start = html.index('<section class="radar"')
        return html[start:html.index("</section>", start)]

    def cut(self, datum, number, *, indexed=True, recorded=True):
        return week_entry(datum, number, protocol_cut=CUT if indexed else {**CUT, "unplaced_reden": None, "entries": []},
                          indexed=indexed, dip_positions=self.RECORDED if recorded else [])

    # Value: protects=where DIP's record of an earlier cut sitting is missing (no Aktivitäten, or no
    #   Vorgangspositionen), the radar says its „Fortgesetzt“ lines can lack a call, naming the sitting with its week,
    #   several with their own week or as earlier weeks', right under the method text; fails_when=a row reads as new
    #   with no word of it, or the note names a recorded, shown or later sitting; why_new=plan test 5;
    #   seam=puls.page
    def test_an_earlier_cut_sitting_without_dips_record_is_named(self):
        one = self.radar([self.cut("2026-05-28", "21/78", indexed=False)])
        note = '<p class="week-note week-cut">In Sitzung 21/78 (KW 22/2026)' + self.TAIL
        self.assertIn(note, one)
        self.assertLess(one.index('radar-method'), one.index(note))
        self.assertLess(one.index(note), one.index('<ul class="radar-list">'))
        self.assertIn(note, self.radar([self.cut("2026-05-28", "21/78", recorded=False)]))
        self.assertIn('<p class="week-note week-cut">In 2 Sitzungen früherer Wochen (21/75, 21/78)' + self.TAIL,
                      self.radar([self.cut("2026-05-13", "21/75", recorded=False),
                                  self.cut("2026-05-28", "21/78", indexed=False)]))
        self.assertIn('<p class="week-note week-cut">In 2 Sitzungen aus KW 22/2026 (21/77, 21/78)' + self.TAIL,
                      self.radar([self.cut("2026-05-27", "21/77", recorded=False),
                                  self.cut("2026-05-28", "21/78", indexed=False)]))
        # Two reports of one sitting are one sitting.
        self.assertIn('<p class="week-note week-cut">In Sitzung 21/78 (KW 22/2026)' + self.TAIL,
                      self.radar([self.cut("2026-05-28", "21/78", indexed=False),
                                  self.cut("2026-05-28", "21/78", recorded=False)]))

    # Value: protects=no note where every earlier cut sitting has DIP's record, for the shown week's or a later week's
    #   cut sittings, or with no row shown; fails_when=the note stands where no „Fortgesetzt“ line can lack a call;
    #   why_new=plan test 5; seam=puls.page
    def test_no_note_where_no_trace_can_lack_a_call(self):
        for name, earlier, shown, parties in (
                ("recorded", [self.cut("2026-05-28", "21/78")], {}, (("SPD", 100),)),
                ("shown week", [], {"protocol_cut": CUT, "dip_positions": []}, (("SPD", 100),)),
                ("no rows", [self.cut("2026-05-28", "21/78", indexed=False)], {}, ())):
            with self.subTest(name):
                self.assertNotIn("Fortgesetzt“ fehlen", self.radar(earlier, shown_parties=parties, **shown))
        later = front_page([week_entry("2026-06-10", "21/83"), self.cut("2026-06-17", "21/85", indexed=False)],
                           (2026, 24))
        self.assertNotIn("Fortgesetzt“ fehlen", later)


class PersonPageTests(unittest.TestCase):
    # Value: protects=a person page names the Reden and Reden zu Protokoll DIP lists for that person in cut files,
    #   pooled over every row of the person; fails_when=a person's Reden count reads as complete; why_new=step 7;
    #   seam=store+renderer
    def test_the_store_pools_a_persons_unprinted_rows_and_the_page_says_so(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = pulse_store.connect(Path(tmp.name) / "s.sqlite")
        self.addCleanup(conn.close)
        report = cut_report(copy.deepcopy(CUT))
        report["validation_summary"]["protocol_cut"]["entries"][1]["dip_person_id"] = "8173"
        pulse_store.persist_report(conn, report, None)
        conn.execute("UPDATE mps SET dip_person_id = '8173' WHERE id = (SELECT MIN(id) FROM mps)")
        pulse_store.resolve_unprinted_people(conn)
        conn.commit()
        mps, _ = site.collect_abgeordnete(conn)
        person = next(mp for mp in mps if mp.get("unprinted"))
        self.assertEqual(person["unprinted"], {"rede": 1, "zu_protokoll": 1, "sittings": ["20/999"], "floor": False,
                                               "unindexed": []})
        self.assertIn("In Sitzung 20/999 endet die Protokolldatei vorzeitig; 1 Rede und 1 zu Protokoll gegebene Rede "
                      "laut DIP fehlen auf dieser Seite.", abgeordnete.person_page(person))
        others = [mp for mp in mps if not mp.get("unprinted")]
        self.assertTrue(others)
        self.assertNotIn("Protokolldatei", abgeordnete.person_page(others[0]))
        # A sitting whose cut leaves DIP Reden unplaced: one of them may be this person's, so the count is a floor.
        conn.execute("UPDATE protocols SET xml_cut_unplaced_reden = 1")
        person = next(mp for mp in site.collect_abgeordnete(conn)[0] if mp.get("unprinted"))
        self.assertTrue(person["unprinted"]["floor"])
        self.assertIn("vorzeitig; mindestens 1 Rede und 1 zu Protokoll gegebene Rede laut DIP fehlen",
                      abgeordnete.person_page(person))


    # Value: protects=a page that names unprinted Reden also names every cut sitting of the person's Wahlperioden whose
    #   speakers nobody can tell (unindexed, or unplaced Reden), and calls its count a floor; fails_when=it gives an
    #   exact count while one of those Reden may be the person's; why_new=TODOS cut review item 16b; seam=store+renderer
    def test_a_persons_note_adds_the_open_cut_sittings_of_their_wahlperioden(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = pulse_store.connect(Path(tmp.name) / "s.sqlite")
        self.addCleanup(conn.close)
        report = cut_report(copy.deepcopy(CUT))
        report["validation_summary"]["protocol_cut"]["entries"][1]["dip_person_id"] = "8173"
        pulse_store.persist_report(conn, report, None)
        conn.execute("UPDATE mps SET dip_person_id = '8173' WHERE id = (SELECT MIN(id) FROM mps)")
        pulse_store.resolve_unprinted_people(conn)
        for number, day, unplaced in (("20/998", "2024-05-01", 2), ("20/1000", "2024-06-01", None),
                                      ("20/997", "2024-04-01", 0), ("19/5", "2017-11-21", None)):
            conn.execute(
                "INSERT INTO protocols(id, document_number, date, created_at, updated_at, xml_cut, xml_cut_unplaced_reden) "
                "VALUES (?, ?, ?, 'now', 'now', 1, ?)", (f"pp-{number}", number, day, unplaced))
        conn.commit()
        mps = site.collect_abgeordnete(conn)[0]
        noted = [mp for mp in mps if mp.get("unprinted")]
        self.assertEqual([mp["unprinted"] for mp in noted], [
            {"rede": 1, "zu_protokoll": 1, "sittings": ["20/998", "20/999", "20/1000"], "floor": True,
             "unindexed": ["20/1000"]}])
        self.assertIn("In 3 Sitzungen (20/998, 20/999, 20/1000) endet die Protokolldatei vorzeitig; mindestens 1 Rede und "
                      "mindestens 1 zu Protokoll gegebene Rede laut DIP fehlen auf dieser Seite, und 20/1000 hat DIP noch "
                      "nicht erfasst.", abgeordnete.person_page(noted[0]))
        # A namentliche Abstimmung is a Wahlperiode the person belongs to as well (only MdBs vote).
        voter = conn.execute("SELECT mp_id FROM unprinted_contributions WHERE mp_id IS NOT NULL").fetchone()[0]
        conn.execute("INSERT INTO protocols(id, document_number, date, created_at, updated_at) "
                     "VALUES ('pp-19/9', '19/9', '2017-12-01', 'now', 'now')")
        conn.execute("INSERT INTO votes(id, protocol_id, date, top_link_step, created_at, updated_at) "
                     "VALUES ('v-19', 'pp-19/9', '2017-12-01', 'none', 'now', 'now')")
        conn.execute("INSERT INTO vote_members(vote_id, mp_id, vote) VALUES ('v-19', ?, 'yes')", (voter,))
        voted = next(mp for mp in site.collect_abgeordnete(conn)[0] if mp.get("unprinted"))
        self.assertEqual((voted["unprinted"]["sittings"], voted["unprinted"]["unindexed"]),
                         (["19/5", "20/998", "20/999", "20/1000"], ["19/5", "20/1000"]))
        # data/abgeordnete.json writes these entries whole; document_number is the sitting that gives a vote its Wahlperiode.
        self.assertEqual(set(voted["votes"][0]), {"vote_id", "vote", "date", "title", "topic", "detail_url", "document_number"})
        # A person with no unprinted row of their own gets no note (TODOS.md; ADR 0006).
        self.assertTrue(any(mp["speech_count"] and not mp.get("unprinted") for mp in mps))


class SparklineTableHeaderTests(unittest.TestCase):
    """The Wochenpuls card's „Verlauf als Tabelle“: its header, its scroll region and its print rule."""

    @staticmethod
    def two_sitting_table():
        weeks = {(2026, 23): [week_entry("2026-06-04", "21/81")],
                 (2026, 24): [week_entry("2026-06-10", "21/82", protocol_cut=CUT),
                              week_entry("2026-06-11", "21/83", protocol_cut=CUT)]}
        return pulse_html.render_sparkline_table(pulse_html.week_sparkline_points(weeks, (2026, 24)))

    # Value: protects=the cut-sitting column's header is plural, since a week's cell can name several sittings;
    #   fails_when=the header reads „Protokolldatei“ over „21/82, 21/83“; why_new=TODOS "Wording of the Puls cut
    #   notes' Tagesordnungspunkte sentence and the sparkline table's header" item 2; seam=renderer
    def test_the_cut_sitting_header_is_plural(self):
        table = self.two_sitting_table()
        self.assertIn('<th scope="col">Vorzeitig endende Protokolldateien</th>', table)
        self.assertIn("<td>21/82, 21/83</td>", table)
        self.assertNotIn(">Vorzeitig endende Protokolldatei<", table)

    # Value: protects=a table wider than a phone scrolls inside its own focusable, named region, never the page;
    #   fails_when=the wrapper is dropped, loses tabindex or its name, or becomes a <section> (which would cut
    #   WeekComparisonCutTests.comparison short); why_new=TODOS "The opened Puls sparkline table widens the page on
    #   narrow phones"; seam=renderer; no_claim=the layout itself (tests/week_comparison_browser_check.js)
    def test_the_table_sits_in_a_focusable_scroll_region(self):
        table = self.two_sitting_table()
        self.assertIn('</summary><div class="spark-table-scroll" tabindex="0" role="region" '
                      'aria-label="Verlauf als Tabelle"><table aria-label="Reden je Woche mit Dossier">', table)
        self.assertTrue(table.endswith("</table></div></details>"))
        self.assertNotIn("<section", table)

    # Value: protects=a printed puls.html shows the collapsed table's rows; fails_when=the print block loses the
    #   ::details-content override, the wrapper's visible overflow or the summary's caption style;
    #   why_new=TODOS "The Puls sparkline's table does not print"; seam=puls.page;
    #   no_claim=the rules' effect (the print step of tests/run_bills_browser_check.mjs)
    def test_the_print_block_opens_the_table(self):
        html = front_page([week_entry("2026-05-21", "21/77", protocol_cut=CUT), week_entry("2026-06-04", "21/81"),
                           week_entry("2026-06-11", "21/83")], (2026, 24))
        self.assertIn('<details class="spark-table">', html)
        css = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
        blocks = [body for query, body in re.findall(r"@media([^{]*)\{((?:[^{}]*\{[^{}]*\})*)\s*\}", css, re.S)
                  if "print" in query and ".page-actions" in body]
        self.assertEqual(len(blocks), 1)
        for selector in (".spark-table::details-content", ".spark-table-scroll", ".spark-table summary"):
            self.assertIn(selector, blocks[0])


def write_browser_fixture(output: Path) -> None:
    """A cut dossier that also holds an agenda item with only a label, for run_bills_browser_check.mjs."""
    report = dossier_report()
    item = copy.deepcopy(report["agenda_items"][0])
    item.update({"index": max(entry["index"] for entry in report["agenda_items"]) + 1, "top_id": "Zur Geschäftsordnung", "heading": ""})
    report["agenda_items"].append(item)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(dossier_page.page(report), encoding="utf-8")


if __name__ == "__main__":
    if "--browser-fixture" in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("--browser-fixture", type=Path, required=True)
        write_browser_fixture(parser.parse_args().browser_fixture)
    else:
        unittest.main()
