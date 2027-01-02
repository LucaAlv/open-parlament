"""What a roll-call vote was about, read from the chair's announcements in the
Plenarprotokoll, and one interpretation for every copy of a vote, online and on replay.

The XML fixture holds the chair's paragraphs verbatim from 20/157 (vote 906), 20/66
(votes 809-811), 20/194 (vote 926) and 21/83 (vote 1005), cached on 2026-10-23; the vote
fixture holds their roll-call listing fields. Sources, hashes and editing:
tests/fixtures/vote_interpretation_sources.json. See docs/plans/fix-vote-interpretation.md.
"""
from __future__ import annotations

import contextlib
import copy
import csv
import gzip
import hashlib
import io
import json
import re
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import _site_store_fixture
import build_site as build
import data_export
import derive
import dip_decisions
import politikfelder
import speech_kinds
import protocol_cut
import vote_links
import validate_dip_protocol as dip
from _page import Page
from _support import FIXTURES, ROOT
from _votes_fixture import vote_summary

LEGEND = "Ja = Antrag ablehnen · Nein = Antrag annehmen"
EXCERPT_906 = (
    "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf der Drucksache 20/10433, "
    "den Antrag der Unionsfraktion auf der Drucksache 20/9143 abzulehnen."
)
PROTOCOL_XML = (FIXTURES / "vote_interpretation_protocol.xml").read_text(encoding="utf-8")
VOTES = json.loads((FIXTURES / "vote_interpretation_votes.json").read_text(encoding="utf-8"))
DIP_OUTCOMES = json.loads((ROOT / "tests/fixtures/dip_vote_outcomes.json").read_text(encoding="utf-8"))
INTERPRETATION_KEYS = (
    "inverted", "inversion_source", "inversion_excerpt", "procedure_type",
    "result_raw", "result_source", "result_scope",
)


def archive_badge(archive: str, vote_id: str) -> str:
    """The result as the vote's row on votes/index.html words it."""
    (row,) = [row for row in Page(archive).select("[data-row]") if any(link.endswith(f"#vote-{vote_id}") for link in row.links())]
    return row.select("p")[0].text()


def vote(vote_id: str, **fields) -> dict:
    return {**copy.deepcopy(VOTES[vote_id]), **fields}


def recommendations() -> list[dict]:
    return dip.parse_vote_recommendations(dip.ET.fromstring(PROTOCOL_XML))


def interpret(votes: list[dict], records: list[dict] | None) -> list[dict]:
    dip.interpret_sitting_votes([{"votes": votes}], [], records)
    return votes


def record(direction: str, antrag: list[str], recommendation: list[str]) -> dict:
    return {"top_id": "T", "paragraph": 0, "direction": direction, "antrag_numbers": antrag,
            "recommendation_numbers": recommendation, "excerpt": f"{direction} {antrag}"}


class ChairAnnouncementTests(unittest.TestCase):
    # Value: protects=adjacent chair evidence without speech or TOP leakage;
    # fails_when=paragraphs lose recommendation identity or cross a speaker boundary;
    # why_new=existing fixture announcements each fit one paragraph; seam=none;
    # no_claim=fixture parsing, not current external availability.
    def test_adjacent_chair_paragraphs_share_only_uninterrupted_recommendation_evidence(self) -> None:
        announcement = '<p klasse="J">Wir stimmen über die Beschlussempfehlung auf Drucksache 20/20 ab.</p>'
        direction = '<p klasse="J">Der Ausschuss empfiehlt, den Antrag auf Drucksache 20/10 abzulehnen.</p>'
        for label, body, expected in (
            ("adjacent", announcement + direction, True),
            ("split sentence", '<p klasse="J">Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/20,</p>'
             '<p klasse="J">den Antrag auf Drucksache 20/10 abzulehnen.</p>', True),
            ("speech boundary", announcement + '<rede><p klasse="redner">Abgeordneter X</p><p>Ein Redebeitrag.</p></rede>' + direction, None),
            ("page anchor before the chair's label", announcement + '<rede><a id="S2" name="S2" typ="druckseitennummer"/><name>Präsident X:</name>'
             + direction + '</rede>', True),
            ("TOP boundary", announcement + '</tagesordnungspunkt><tagesordnungspunkt top-id="T2">' + direction, None),
            ("negated continuation", announcement + direction.replace("abzulehnen", "nicht abzulehnen"), None),
        ):
            with self.subTest(label=label):
                xml = '<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="T1">' + body + '</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>'
                records = dip.parse_vote_recommendations(dip.ET.fromstring(xml))
                item = {"id": "1", "title": "Klimaschutz", "document_numbers": ["20/20", "20/10"]}
                interpret([item], records)
                self.assertIs(item["inverted"], expected)
                if expected:
                    self.assertEqual(item["inversion_source"], "bundestag-protocol")
                    self.assertEqual(records[0]["recommendation_numbers"], ["20/20"])

    # Value: protects=a recommendation clause the chair reads after a footnote mark; fails_when=chair_text drops a
    #   <fussnote>'s tail again and the clause, so the vote's inversion is missed; why_new=TODOS "chair_text drops the
    #   text after a footnote"; seam=parse_vote_recommendations
    def test_a_recommendation_after_a_footnote_is_read_without_the_footnote(self) -> None:
        xml = ('<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="T1"><p klasse="J">Wir kommen zur '
               'Abstimmung. <sup>1)</sup><fussnote>1)Anlage 3</fussnote>' + EXCERPT_906 + '</p></tagesordnungspunkt>'
               '</sitzungsverlauf></dbtplenarprotokoll>')
        records = dip.parse_vote_recommendations(dip.ET.fromstring(xml))
        self.assertEqual([(r["direction"], r["antrag_numbers"], r["recommendation_numbers"], r["excerpt"]) for r in records],
                         [("reject", ["20/9143"], ["20/10433"], EXCERPT_906)])

    # Value: protects=the chair's own words settle the direction where the Antrag is an Entschließungsantrag (777) or its
    #   Drucksache stands in the sentence before (774), before DIP records a decision; fails_when=either shape is skipped, or
    #   a number from an unrelated, earlier or ambiguous sentence is taken; why_new=only DIP covered both; seam=parse_vote_recommendations
    def test_the_antrag_may_be_an_entschliessungsantrag_or_be_numbered_one_sentence_earlier(self) -> None:
        def read(*sentences: str) -> list[tuple]:
            xml = ('<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="T1"><p klasse="J">' + " ".join(sentences)
                   + '</p></tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
            return [(r["direction"], r["antrag_numbers"], r["recommendation_numbers"]) for r in dip.parse_vote_recommendations(dip.ET.fromstring(xml))]

        self.assertEqual(read("Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/1835, den Entschließungsantrag der Fraktion der CDU/CSU auf Drucksache 20/524 abzulehnen."),
                         [("reject", ["20/524"], ["20/1835"])])
        self.assertEqual(read("Der Ausschuss empfiehlt die Ablehnung des Entschließungsantrags auf Drucksache 20/524."), [("reject", ["20/524"], [])])
        intro = "Beschlussempfehlung des Ausschusses für Gesundheit zu dem Antrag der Fraktion der AfD auf Drucksache 20/699 mit dem Titel „Nicht jetzt“."
        says = "Der Ausschuss empfiehlt unter Buchstabe b seiner Beschlussempfehlung auf Drucksache 20/1890, den Antrag der Fraktion der AfD abzulehnen."
        self.assertEqual(read(intro, says), [("reject", ["20/699"], ["20/1890"])])
        self.assertEqual(read(intro, says.replace("abzulehnen", "anzunehmen")), [("accept", ["20/699"], ["20/1890"])])
        for label, sentences in (
            ("no number anywhere", (says,)),
            ("two Anträge", (intro.replace("dem Antrag der Fraktion der AfD auf Drucksache 20/699", "den Anträgen auf Drucksachen 20/699 und 20/700"), says)),
            # Two Anträge of one Fraktion: nothing says which of them Buchstabe b is about.
            ("two Anträge, each in the singular", (intro.replace(" mit dem Titel", " sowie zu dem Antrag der Fraktion der AfD auf Drucksache 20/700 mit dem Titel"), says)),
            ("one Antrag on two Drucksachen", (intro.replace("20/699", "20/699, 20/700"), says)),
            ("a further Antrag without a number", (intro, "Tagesordnungspunkt 15 d: Antrag der Fraktion der AfD mit dem Titel „Später“.", says)),
            ("another recommendation, neither to accept nor to reject, in between",
             (intro, "Der Ausschuss empfiehlt, den Antrag der Fraktion der AfD auf Drucksache 20/1014 für erledigt zu erklären.", says)),
            ("a second recommendation about the same announcement", (intro, says, says)),
            ("another Fraktion's Antrag", (intro.replace("der AfD", "der SPD"), says)),
            ("another Antrag in between", (intro, "Der Ausschuss empfiehlt, den Antrag auf Drucksache 20/1014 abzulehnen.", says)),
            ("an Antrag without a Beschlussempfehlung", ("Wir stimmen ab über den Antrag der Fraktion der AfD auf Drucksache 20/699.", says)),
        ):
            with self.subTest(label):
                self.assertEqual(read(*sentences)[-1:], [("reject", [], ["20/1890"])])

    def test_only_the_chairs_announcements_about_an_antrag_are_read(self) -> None:
        records = recommendations()
        self.assertEqual(
            [(r["direction"], r["antrag_numbers"], r["recommendation_numbers"]) for r in records],
            [
                ("reject", ["20/9143"], ["20/10433"]),
                ("reject", ["20/3943"], ["20/4360"]),
                ("reject", ["20/4053"], ["20/4360"]),
                # "Zusatzpunkt 3. Abstimmung ..." reads as an ordinal, not a sentence end:
                # the merged sentence still yields this one record.
                ("reject", ["21/2234"], ["21/5130"]),
            ],
        )
        # The speech and the annex repeat "lehne den Antrag ... ab" and "den Antrag ... anzunehmen";
        # the Gesetzentwurf announcements (accepted in 20/66, rejected in 20/194) name no Antrag.
        text = " ".join(r["excerpt"] for r in records)
        self.assertNotIn("lehne den Antrag", text)
        self.assertNotIn("20/11752", text)
        self.assertEqual(records[0]["excerpt"], EXCERPT_906)

    def test_the_wording_around_a_recommendation_is_read_clause_by_clause(self) -> None:
        def parse(paragraph: str) -> list[dict]:
            xml = (
                '<dbtplenarprotokoll wahlperiode="20" sitzung-nr="1"><sitzungsverlauf>'
                f'<tagesordnungspunkt top-id="T1"><p klasse="J">{paragraph}</p></tagesordnungspunkt>'
                "</sitzungsverlauf></dbtplenarprotokoll>"
            )
            return dip.parse_vote_recommendations(dip.ET.fromstring(xml))

        # Gesetzentwurf accepted and Antrag rejected in one sentence: two clauses, one record.
        both = parse(
            "Der Ausschuss empfiehlt unter Buchstabe a seiner Beschlussempfehlung auf Drucksache 20/1, den Gesetzentwurf "
            "auf Drucksache 20/2 anzunehmen, und unter Buchstabe b den Antrag der Fraktion X auf Drucksache 20/3 abzulehnen."
        )
        self.assertEqual([(r["direction"], r["antrag_numbers"], r["recommendation_numbers"]) for r in both],
                         [("reject", ["20/3"], ["20/1"])])
        # Accepting and rejecting the same Antrag, and a negation, are conflicts, never rejections.
        for paragraph in (
            "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/1, den Antrag auf Drucksache 20/3 anzunehmen und abzulehnen.",
            "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/1, den Antrag auf Drucksache 20/3 nicht abzulehnen.",
        ):
            with self.subTest(paragraph=paragraph):
                self.assertEqual([r["direction"] for r in parse(paragraph)], ["conflict"])
        # "empfiehlt" without an Antrag, or a quoted title that ends in a period, adds nothing.
        self.assertEqual(parse("Der Ausschuss empfiehlt, den Gesetzentwurf auf Drucksache 20/2 abzulehnen."), [])
        titled = parse(
            "Wir setzen fort. Der Ausschuss empfiehlt die Ablehnung des Antrags auf Drucksache 20/3 mit dem Titel „Noch mehr. Und mehr“."
        )
        self.assertEqual([r["antrag_numbers"] for r in titled], [["20/3"]])
        # The words of a quoted title are not the chair's: "Kein ..." negates nothing.
        negated_title = parse(
            "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/1 die Ablehnung des Antrags "
            "auf Drucksache 20/3 mit dem Titel „Kein Heizungsgesetz durch die Hintertür – CO2-Bepreisung nicht abschaffen“."
        )
        self.assertEqual([(r["direction"], r["antrag_numbers"]) for r in negated_title], [("reject", ["20/3"])])
        self.assertIn("Kein Heizungsgesetz", negated_title[0]["excerpt"])
        # The dative plural names Anträge too.
        plural = parse("Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/1, den Anträgen auf Drucksachen 20/3 und 20/4 nicht zu folgen und sie abzulehnen.")
        self.assertEqual([(r["direction"], r["antrag_numbers"]) for r in plural], [("conflict", ["20/3", "20/4"])])

    def test_wording_the_parser_cannot_split_stays_conservative(self) -> None:
        def parse(paragraph: str) -> list[dict]:
            xml = (
                '<dbtplenarprotokoll wahlperiode="20" sitzung-nr="1"><sitzungsverlauf>'
                f'<tagesordnungspunkt top-id="T1"><p klasse="J">{paragraph}</p></tagesordnungspunkt>'
                "</sitzungsverlauf></dbtplenarprotokoll>"
            )
            return dip.parse_vote_recommendations(dip.ET.fromstring(xml))

        # Clauses split only at "unter Buchstabe" and ";": an accept and a reject joined by
        # a plain "und" stay one clause, a conflict for both Anträge, never a rejection.
        joined = parse(
            "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 20/1, den Antrag auf Drucksache 20/3 "
            "abzulehnen und den Antrag auf Drucksache 20/4 anzunehmen."
        )
        self.assertEqual([(r["direction"], r["antrag_numbers"]) for r in joined], [("conflict", ["20/3", "20/4"])])
        # A sentence ending in a number reads as an ordinal ("12. Der ..."): the two sentences merge,
        # the earlier Drucksache joins the recommendation's, and no vote fits the record.
        merged = parse(
            "Abgestimmt wird über Drucksache 20/9 unter Nummer 12. Der Ausschuss empfiehlt in seiner "
            "Beschlussempfehlung auf Drucksache 20/1, den Antrag auf Drucksache 20/3 abzulehnen."
        )
        self.assertEqual([r["recommendation_numbers"] for r in merged], [["20/9", "20/1"]])
        (unfit,) = interpret([{"id": "1", "title": "Beschlussempfehlung", "document_numbers": ["20/1", "20/3"]}], merged)
        self.assertIsNone(unfit["inverted"])

    def test_vote_906_is_inverted_from_the_announcement(self) -> None:
        (taurus,) = interpret([vote("906")], recommendations())
        self.assertTrue(taurus["inverted"])
        self.assertEqual(taurus["inversion_source"], "bundestag-protocol")
        self.assertEqual(taurus["inversion_excerpt"], EXCERPT_906)
        # 494 Ja, 188 Nein: the recommendation to reject was accepted, so the Antrag was rejected.
        self.assertEqual((taurus["result_raw"], taurus["result_source"]), ("accepted", "derived"))
        self.assertEqual(derive.vote_outcome(taurus), "rejected")
        panel = vote_summary({"votes": [taurus]})
        self.assertIn(LEGEND, panel)
        self.assertIn("Antrag: Abgelehnt", panel)
        self.assertNotIn("Kein Ergebnis verfügbar", panel)
        self.assertEqual(taurus["total"], VOTES["906"]["total"])
        # The groups' positions are told against the Antrag; raw counts and Abweichler are unchanged.
        self.assertIn("gegen den Antrag", panel)
        self.assertNotIn("für den Antrag", panel)  # FDP and Gruppe BSW voted for the recommendation
        self.assertIn("Kubicki", panel)
        self.assertIn("Strack-Zimmermann", panel)
        self.assertEqual(taurus["fractions"], VOTES["906"]["fractions"])

    def test_vote_1005_shows_the_antrag_outcome_instead_of_no_result(self) -> None:
        (bafoeg,) = interpret([vote("1005")], recommendations())
        self.assertEqual((bafoeg["inverted"], bafoeg["inversion_source"]), (True, "bundestag-protocol"))
        self.assertIn("Drucksache 21/5130, den Antrag der Fraktion Bündnis 90/Die Grünen auf Drucksache 21/2234", bafoeg["inversion_excerpt"])
        self.assertEqual((bafoeg["result_raw"], bafoeg["result_source"]), ("accepted", "derived"))
        panel = vote_summary({"votes": [bafoeg]})
        self.assertIn(LEGEND, panel)
        self.assertIn("Antrag: Abgelehnt", panel)
        self.assertNotIn("Kein Ergebnis verfügbar", panel)

    def test_an_announcement_proves_an_inversion_only_for_a_vote_on_the_recommendation(self) -> None:
        # The Antrag's number alone fits a vote on the Antrag itself just as well.
        unnamed = [record("reject", ["20/10"], [])]
        on_the_antrag = {"id": "1", "title": "Klimaschutz (Antrag)", "document_numbers": ["20/10"],
                         "description": "Namentliche Abstimmung über den Antrag der AfD (Drucksache 20/10)"}
        (antrag_vote,) = interpret([on_the_antrag], unnamed)
        self.assertEqual((antrag_vote["inverted"], antrag_vote["inversion_source"]), (None, None))
        self.assertEqual(antrag_vote["result_raw"], None)  # no tally in this sketch
        unknown = {"id": "2", "title": "Klimaschutz", "document_numbers": ["20/10", "20/20"]}
        self.assertEqual(dip.protocol_recommendation_evidence(unknown, unnamed, [unknown]), ("conflict", None))
        # A listing that opens with the Beschlussempfehlung (915, 958, 1001, 1002, 1004), or an
        # announcement naming its Drucksache among the vote's (1003), shows the recommendation.
        listed = {"id": "3", "title": "x", "description": "Beschlussempfehlung des Ausschusses zu dem Antrag", "document_numbers": ["20/10", "20/20"]}
        self.assertEqual(dip.protocol_recommendation_evidence(listed, unnamed, [listed])[0], "reject")
        named = [record("reject", ["20/10"], ["20/20"])]
        self.assertEqual(dip.protocol_recommendation_evidence(unknown, named, [unknown])[0], "reject")

    def test_a_described_vorlage_is_recognised_behind_the_beschreibung_prefix(self) -> None:
        for description, expected in (
            ("Beschreibung: Beschlussempfehlung des Ausschusses", "beschlussempfehlung"),
            ("Beschreibung: Antrag der Fraktion X", "vorlage"),
            ("Teile des Gesetzentwurfs der Bundesregierung", "vorlage"),
        ):
            with self.subTest(description):
                self.assertEqual(derive.abstimmungsgegenstand({"description": description}), expected)

    def test_a_bundled_announcement_is_attributed_by_its_documents(self) -> None:
        # 809-811 share Drucksache 20/4360; the announcement names the Antrag 20/4053 of 811 only.
        votes = {vote_id: vote(vote_id) for vote_id in ("809", "810", "811")}
        interpret(list(votes.values()), recommendations())
        self.assertTrue(votes["811"]["inverted"])
        self.assertIn("Buchstabe d", votes["811"]["inversion_excerpt"])
        for vote_id in ("809", "810"):
            self.assertIsNone(votes[vote_id]["inverted"], vote_id)
            self.assertIsNone(votes[vote_id]["inversion_source"], vote_id)

    def test_a_rejected_gesetzentwurf_is_not_an_inversion_even_under_a_misleading_title(self) -> None:
        control = vote("926")
        interpret([control], recommendations())
        self.assertIsNone(control["inverted"])
        # The listing names the Vorlage itself: a title or DIP text saying "Ablehnung eines Antrags" cannot override it.
        misleading = vote("926", title="Ablehnung eines Antrags")
        documents = [{"dokumentnummer": "20/13044", "titel": "Ablehnung des Antrags", "drucksachetyp": "Beschlussempfehlung"}]
        dip.interpret_vote(misleading, documents=documents)
        self.assertIsNone(misleading["inverted"])
        # The outcome is the Gesetzentwurf's, not inverted.
        self.assertEqual(derive.vote_outcome({**misleading, "result_raw": "accepted"}), "accepted")

    def test_conflicting_or_shared_announcements_leave_the_direction_unknown(self) -> None:
        numbers = ["20/10", "20/20"]
        for label, records in (
            ("rejected and accepted", [record("reject", ["20/10"], ["20/20"]), record("accept", ["20/10"], ["20/20"])]),
            ("a conflict", [record("conflict", ["20/10"], ["20/20"])]),
        ):
            with self.subTest(label):
                (single,) = interpret([{"id": "1", "title": "Beschlussempfehlung", "document_numbers": numbers}], records)
                self.assertIsNone(single["inverted"])
        # One announcement that fits two votes of the sitting belongs to neither.
        twins = interpret(
            [{"id": "1", "title": "Beschlussempfehlung", "document_numbers": numbers},
             {"id": "2", "title": "Beschlussempfehlung", "document_numbers": numbers}],
            [record("reject", ["20/10"], ["20/20"])],
        )
        self.assertEqual([twin["inverted"] for twin in twins], [None, None])
        # ...unless the other one is a vote on a Vorlage.
        votes = interpret(
            [{"id": "1", "title": "Beschlussempfehlung", "document_numbers": numbers},
             {"id": "2", "title": "x", "description": "Antrag der Fraktion X", "document_numbers": numbers}],
            [record("reject", ["20/10"], ["20/20"])],
        )
        self.assertEqual([item["inverted"] for item in votes], [True, None])

    def test_an_announcement_naming_other_documents_is_no_evidence(self) -> None:
        (single,) = interpret(
            [{"id": "1", "title": "Beschlussempfehlung", "document_numbers": ["20/10", "20/20"]}],
            [record("reject", ["20/10", "20/99"], ["20/20"]), record("reject", ["20/10"], ["20/98"])],
        )
        self.assertIsNone(single["inverted"])

    def test_the_title_evidence_is_the_fallback_and_never_overrides_the_announcement(self) -> None:
        titled = {"id": "1", "title": "Ablehnung eines Antrags", "document_numbers": ["20/10", "20/20"]}
        (without,) = interpret([copy.deepcopy(titled)], [])
        self.assertTrue(without["inverted"])
        self.assertEqual(without["inversion_source"], "bundestag-roll-call")
        (accepted,) = interpret([copy.deepcopy(titled)], [record("accept", ["20/10"], ["20/20"])])
        self.assertIsNone(accepted["inverted"])
        (rejected,) = interpret([copy.deepcopy(titled)], [record("reject", ["20/10"], ["20/20"])])
        self.assertEqual(rejected["inversion_source"], "bundestag-protocol")
        # Protocol evidence of a rejection does not outvote a DIP text that accepts the Antrag.
        contradicted = copy.deepcopy(titled)
        dip.interpret_vote(
            contradicted, documents=[{"dokumentnummer": "20/10", "titel": "Annahme des Antrags"}],
            protocol_evidence=("reject", record("reject", ["20/10"], ["20/20"])),
        )
        self.assertIsNone(contradicted["inverted"])


def decision(note: object, number: object = "20/10", **fields: object) -> dict:
    return {"abstimmungsart": "Namentliche Abstimmung", "beschlusstenor": "Ablehnung der Vorlage",
            "abstimm_ergebnis_bemerkung": note, "dokumentnummer": number, "seite": "1A", **fields}


def interpret_with_decisions(votes: list[dict], decisions: list[dict], records: list[dict] | None = None, vorgangstyp: str = "Antrag") -> list[dict]:
    position = {"id": "1", "titel": "Ein Titel", "vorgangstyp": vorgangstyp, "beschlussfassung": decisions}
    item = {"votes": votes, "api": {"raw": {"positions": [position]}}}
    dip.interpret_sitting_votes([item], [], [] if records is None else records)
    return votes


class DipDecisionEvidenceTests(unittest.TestCase):
    """DIP's Beschlussfassung of a Vorgangsposition names a rejecting recommendation
    outright; its tally and Drucksache prove which vote it speaks of. Notes verbatim."""

    # Value: protects=two votes with one tally on papers that both decisions name still get their outcome from DIP when the decisions agree; fails_when=a tie leaves both without a result, or decisions that differ, or fewer decisions than votes, give one; why_new=decisions_on_vote leaves every tie open; seam=interpret_sitting_votes
    def test_tied_decisions_give_the_outcome_only_where_they_agree(self) -> None:
        def outcomes(*tenors: str, papers: tuple[tuple[str, ...], ...] = (("20/10",), ("20/10",)), decided: str = "20/10") -> set[tuple[object, object]]:
            votes = [{"id": str(n), "title": f"Vorlage {n}", "description": "", "document_numbers": list(papers[n - 1]),
                      "total": {"yes": 350, "no": 300, "abstain": 5, "absent": 9}} for n in (1, 2)]
            positions = [{"id": str(n), "titel": f"Gesetz {n}", "vorgang_id": str(n), "vorgangstyp": "Gesetzgebung",
                          "beschlussfassung": [decision("350:300:5", decided, beschlusstenor=tenor, mehrheit="Absolute Mehrheit")]}
                         for n, tenor in enumerate(tenors)]
            dip.interpret_sitting_votes([{"votes": votes, "api": {"raw": {"positions": positions}}}], [], [])
            return {(item["result_raw"], item["result_source"]) for item in votes}

        self.assertEqual({raw for raw, _ in outcomes("Ablehnung der Vorlage", "Ablehnung der Vorlage")}, {"rejected"})
        for tenors in (("Ablehnung der Vorlage", "Annahme der Vorlage"), ("Ablehnung der Vorlage",) * 3, ("Ablehnung der Vorlage",)):
            self.assertEqual({raw for raw, _ in outcomes(*tenors)}, {"accepted"}, tenors)
        # Both decisions name the second vote's two papers: they are on that vote, and say nothing of the first.
        self.assertEqual(outcomes("Ablehnung der Vorlage", "Ablehnung der Vorlage", papers=(("20/10",), ("20/10", "20/11")), decided="20/10, 20/11"),
                         {("accepted", "derived"), ("rejected", "dip")})

    REJECTING = "574:71:1 (Annahme der Beschlussempfehlung auf Ablehnung)"
    TOTAL = {"yes": 574, "no": 71, "abstain": 1, "absent": 90}

    def ballot(self, **fields: object) -> dict:
        return {"id": "774", "description": "Beschlussempfehlung des Ausschusses zu dem Antrag der Fraktion X",
                "detail_url": "https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=774",
                "document_numbers": ["20/10", "20/20"], "total": dict(self.TOTAL),
                "result_raw": "accepted", "result_source": "derived", **fields}

    def test_each_shape_the_chair_does_not_settle_reads_as_a_rejection(self) -> None:
        # 774 names no Antrag number (the sentence before, which does, is left out here), 638 has no document numbers,
        # 695 and 801 have no recommendation wording. The chair's sentences are verbatim.
        for label, numbers, paragraph, number in (
            ("774", ["20/1890", "20/699"], "Der Ausschuss für Gesundheit empfiehlt unter Buchstabe b seiner Beschlussempfehlung auf Drucksache 20/1890, den Antrag der Fraktion der AfD abzulehnen.", "20/699"),
            ("638", [], "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 19/9107, den Antrag der Fraktion der AfD auf Drucksache 19/5532 abzulehnen.", "19/5532"),
            ("695", ["19/22832", "19/23471"], "Wir stimmen jetzt über die Beschlussempfehlung des Ausschusses namentlich ab.", "19/22832"),
            ("801", ["20/2347", "20/2712"], "Wir kommen zur Abstimmung über die Beschlussempfehlung des Wirtschaftsausschusses auf Drucksache 20/2712 zu dem Entschließungsantrag der Fraktion der CDU/CSU auf Drucksache 20/2347.", "20/2347"),
        ):
            with self.subTest(label):
                xml = ('<dbtplenarprotokoll wahlperiode="20" sitzung-nr="1"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
                       f'<p klasse="J">{paragraph}</p></tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
                records = dip.parse_vote_recommendations(dip.ET.fromstring(xml))
                (item,) = interpret_with_decisions([self.ballot(document_numbers=numbers)], [decision(self.REJECTING, number)], records)
                self.assertIs(item["inverted"], True)
                self.assertEqual(item["inversion_source"], "bundestag-dip-beschlussfassung")
                self.assertEqual(item["inversion_excerpt"], f"Drucksache {number}: {self.REJECTING}")
                self.assertEqual(derive.vote_outcome(item), "rejected")
                self.assertIn("der Antrag wurde abgelehnt", vote_summary({"votes": [item]}))

    def test_every_wording_of_the_note_counts_and_a_note_without_it_does_not(self) -> None:
        for note, expected in (
            ("574:71:1 (Annahme der  Beschlussempfehlung auf Ablehnung)", True),
            ("574:71:1 (Abstimmung über Beschlussempfehlung auf Ablehnung)", True),
            ("574:71:1 (Annahme der Beschlussempfehlung auf Ablehnung der Vorlage)", True),
            ("574:71:1 (Annahme der Beschlussempfehlung auf Ablehnung); Berichtigung (Abstimmungsergebnis und Namensliste)", True),
            ("574:71:1 (Annahme der Beschlussempfehlung auf Ablehnung; korrigierte Abstimmungsliste s. PlPr 18/213, S. 21408B)", True),
            ("574:71:1", None),
            ("574:71:1 (korrigierte Abstimmungsliste s. PlPr 19/89, S. 10672D)", None),
            ("einstimmig", None),
        ):
            with self.subTest(note):
                (item,) = interpret_with_decisions([self.ballot()], [decision(note)])
                self.assertIs(item["inverted"], expected)

    def test_a_decision_binds_only_by_its_tally_and_its_drucksache(self) -> None:
        for label, ballot, decisions, expected in (
            ("other tally", {}, [decision("575:71:1 (Annahme der Beschlussempfehlung auf Ablehnung)")], None),
            ("other Enthaltungen", {}, [decision("574:71:2 (Annahme der Beschlussempfehlung auf Ablehnung)")], None),
            ("other Drucksache", {}, [decision(self.REJECTING, "20/99")], None),
            ("no Drucksache", {}, [decision(self.REJECTING, None)], None),
            ("several numbers in one field (vote 892)", {}, [decision(self.REJECTING, "20/10, 20/20")], True),
            ("no tally on the vote", {"total": {}}, [decision("0:0:0 (Annahme der Beschlussempfehlung auf Ablehnung)")], None),
            # A count the vote does not give is unknown, not 0 (TODOS.md "Vote direction", item 10).
            ("no Enthaltungen figure on the vote", {"total": {"yes": 574, "no": 71}},
             [decision("574:71:0 (Annahme der Beschlussempfehlung auf Ablehnung)")], None),
            ("a null Enthaltungen figure on the vote", {"total": {"yes": 574, "no": 71, "abstain": None}},
             [decision("574:71:0 (Annahme der Beschlussempfehlung auf Ablehnung)")], None),
            ("a second decision on it says nothing", {}, [decision(self.REJECTING), decision("574:71:1")], None),
            ("no document numbers, tally unique", {"document_numbers": []}, [decision(self.REJECTING, "19/5532")], True),
            ("no document numbers, tally twice", {"document_numbers": []},
             [decision(self.REJECTING, "19/5532"), decision(self.REJECTING, "19/5533")], None),
            ("the same decision under two TOPs", {"document_numbers": []},
             [decision(self.REJECTING, "19/5532"), decision(self.REJECTING, "19/5532")], True),
        ):
            with self.subTest(label):
                (item,) = interpret_with_decisions([self.ballot(**ballot)], decisions)
                self.assertIs(item["inverted"], expected)

    # Value: protects=a vote bound by its tally alone needs that tally to be unique, and a rival whose missing count could match still counts as a rival; fails_when=the rival check compares tallies with a missing count as unknown-equals-nothing; why_new=Codex reproduced the false attribution in the v0.46.9.0 ship review; seam=none
    def test_a_rival_with_a_missing_count_still_blocks_a_tally_only_bind(self) -> None:
        note = "574:71:0 (Annahme der Beschlussempfehlung auf Ablehnung)"
        target = self.ballot(document_numbers=[], total={"yes": 574, "no": 71, "abstain": 0})
        rival = self.ballot(id="775", document_numbers=["20/10"], total={"yes": 574, "no": 71})
        interpret_with_decisions([target, rival], [decision(note, "20/10")])
        self.assertEqual([target["inverted"], rival["inverted"]], [None, None])

    def test_the_excerpt_does_not_depend_on_the_order_of_the_positions(self) -> None:
        decisions = [decision(self.REJECTING, "20/20"), decision(self.REJECTING, "20/10")]
        excerpts = [interpret_with_decisions([self.ballot()], order)[0]["inversion_excerpt"] for order in (decisions, decisions[::-1])]
        self.assertEqual(excerpts, [f"Drucksache 20/10: {self.REJECTING}"] * 2)
        (without,) = interpret_with_decisions([self.ballot(document_numbers=[])], [decision(self.REJECTING, None)])
        self.assertEqual(without["inversion_excerpt"], self.REJECTING)

        votes = [self.ballot(document_numbers=[]), self.ballot(id="775", document_numbers=["20/10", "20/20"])]
        interpret_with_decisions(votes, [decision(self.REJECTING)])
        self.assertEqual([item["inverted"] for item in votes], [None, True])

    def test_a_decision_never_overrides_other_attributable_evidence(self) -> None:
        for label, ballot, records, source in (
            ("chair accepts", {}, [record("accept", ["20/10"], ["20/20"])], None),
            ("chair conflicts", {}, [record("conflict", ["20/10"], ["20/20"])], None),
            ("chair rejects leads", {}, [record("reject", ["20/10"], ["20/20"])], "bundestag-protocol"),
            ("a vote on the Vorlage itself", {"description": "Antrag der Fraktion X"}, [], None),
            ("a title that accepts", {"title": "Annahme des Antrags"}, [], None),
        ):
            with self.subTest(label):
                (item,) = interpret_with_decisions([self.ballot(**ballot)], [decision(self.REJECTING)], records)
                self.assertEqual(item["inversion_source"], source)
                self.assertIs(item["inverted"], True if source else None)

    # Value: protects=a recommendation to accept is stored as established (0), with what shows it, and only where that is proven; fails_when=an accepting chair or DIP decision is stored as unknown, or an unproven one as accepting; why_new=147 of the 155 votes on a Beschlussempfehlung not inverted had the proof and read as unknown; seam=interpret_sitting_votes
    def test_a_recommendation_to_accept_is_established_by_the_chair_or_by_the_accepted_vorlage(self) -> None:
        chair = [record("accept", ["20/10"], ["20/20"])]
        accepted = decision("574:71:1", beschlusstenor="Annahme der Vorlage")
        for label, ballot, decisions, records, expected in (
            ("the chair says so", {}, [], chair, (False, "bundestag-protocol")),
            ("DIP records the Vorlage as accepted", {}, [accepted], [], (False, dip.DIP_DECISION_SOURCE)),
            ("both", {}, [accepted], chair, (False, "bundestag-protocol")),
            ("a consent", {}, [decision("574:71:1", beschlusstenor="Zustimmung")], [], (False, dip.DIP_DECISION_SOURCE)),
            ("no evidence", {}, [], [], (None, None)),
            ("no Beschlusstenor", {}, [decision("574:71:1", beschlusstenor=None)], [], (None, None)),
            ("another vote's tally", {}, [decision("575:71:1", beschlusstenor="Annahme der Vorlage")], [], (None, None)),
            ("two decisions that differ", {}, [accepted, decision("574:71:1", "20/20", beschlusstenor="Ablehnung der Vorlage")], [], (None, None)),
            ("the chair accepts, DIP names a rejection", {}, [decision(self.REJECTING)], chair, (None, None)),
            ("the chair accepts, the title names a rejection", {"title": "Beschlussempfehlung: Ablehnung des Antrags"}, [], chair, (None, None)),
            ("one of two accepted decisions names a rejection", {}, [accepted, decision(self.REJECTING, "20/20", beschlusstenor="Annahme der Vorlage")], [], (None, None)),
            ("a vote on the Vorlage itself", {"description": "Antrag der Fraktion X"}, [accepted], [], (None, None)),
            ("a listing that names no subject", {"description": "Klimaschutz"}, [accepted], [], (None, None)),
            ("a ballot that failed", {"total": {"yes": 71, "no": 574, "abstain": 1}}, [decision("71:574:1", beschlusstenor="Annahme der Vorlage")], [], (None, None)),
        ):
            with self.subTest(label):
                (item,) = interpret_with_decisions([self.ballot(**ballot)], decisions, records)
                self.assertEqual((item["inverted"], item["inversion_source"]), expected)
                self.assertEqual(item["inversion_excerpt"] is None, expected[0] is None)

    # Value: protects=DIP's acceptance proves a recommendation to accept only where it speaks of the Vorlage the committee reports on; fails_when=the acceptance of the Beschlussempfehlung itself, of a Vermittlungsvorschlag or of an Entschließung is stored as a recommendation to accept; why_new=vote 989 (21/50) is on a recommendation to reject Wahleinsprüche, DIP records "Annahme der Vorlage" on that very Beschlussempfehlung and it was stored as 0; seam=interpret_sitting_votes
    def test_only_an_accepted_vorlage_proves_a_recommendation_to_accept(self) -> None:
        for label, tenor, vorgangstyp, expected in (
            ("an Antrag", "Annahme der Vorlage", "Antrag", False),
            ("a Verordnung", "Zustimmung mit Änderungsmaßgaben", "Rechtsverordnung", False),
            ("a budget, by the committee's version (778)", "Annahme in Ausschussfassung", "Gesetzgebung", False),
            ("the Beschlussempfehlung is the Vorlage (989, 816)", "Annahme der Vorlage", "Wahlprüfungsverfahren", None),
            ("the Vermittlungsvorschlag (574, 647, 822, 902)", "Annahme", "Gesetzgebung", None),
            ("an Entschließung (1034)", "Annahme einer Entschließung", "Bericht, Gutachten, Programm", None),
            ("an Entschließung on an Antrag", "Zustimmung zu einer Entschließung", "Antrag", None),
            ("an Änderungsantrag", "Annahme des Änderungsantrags", "Antrag", None),
            ("no Vorgangstyp", "Annahme der Vorlage", "", None),
        ):
            with self.subTest(label):
                (item,) = interpret_with_decisions([self.ballot()], [decision("574:71:1", beschlusstenor=tenor)], vorgangstyp=vorgangstyp)
                self.assertIs(item["inverted"], expected)
                self.assertEqual(item["inversion_excerpt"], None if expected is None else f"Drucksache 20/10: 574:71:1 ({tenor})")

    # Value: protects=an acceptance bound by its tally alone, on a Drucksache the vote does not name, gives no direction; fails_when=dip_acceptance_evidence is read without the subject check of decisions_on_vote; why_new=the acceptance is a second reader of that check, 611 before its number was read is the case; seam=interpret_sitting_votes
    def test_an_acceptance_on_another_drucksache_gives_no_direction(self) -> None:
        (item,) = interpret_with_decisions([self.ballot()], [decision("574:71:1", "20/99", beschlusstenor="Annahme der Vorlage")])
        self.assertEqual((item["inverted"], item["result_source"]), (None, "dip"))

    # Value: protects=a direction the chair established survives a replay without the XML, whichever way it goes; fails_when=only a rejection is carried over, so a DIP decision or a title re-opens what the chair accepted; why_new=item 14 of "Vote direction"; seam=interpret_sitting_votes
    def test_without_the_xml_an_accepting_announcement_is_kept(self) -> None:
        (item,) = interpret_with_decisions([self.ballot()], [], [record("accept", ["20/10"], ["20/20"])])
        excerpt = item["inversion_excerpt"]
        dip.interpret_sitting_votes([{"votes": [item]}], [], None)
        self.assertEqual((item["inverted"], item["inversion_source"], item["inversion_excerpt"]), (False, "bundestag-protocol", excerpt))

    def test_hostile_or_malformed_decisions_add_nothing_and_never_raise(self) -> None:
        for bad in (
            decision("9" * 5000 + ":71:1 (Annahme der Beschlussempfehlung auf Ablehnung)"),
            decision(None), decision(574), decision(["574:71:1"]), decision(self.REJECTING, 20),
            decision(":::" * 1000), "not a decision", None,
            # Digits outside ASCII are no tally, though int() reads them (item 15).
            decision("٥٧٤:٧١:١ (Annahme der Beschlussempfehlung auf Ablehnung)"),
            decision("５７４:７１:１ (Annahme der Beschlussempfehlung auf Ablehnung)"),
        ):
            with self.subTest(str(bad)[:30]):
                (item,) = interpret_with_decisions([self.ballot()], [bad])
                self.assertIsNone(item["inverted"])

    # Value: protects=a malformed Vorgang position or beschlussfassung in a cached DIP record adds nothing and the well-formed decisions beside it still count; fails_when=vote_decisions iterates a non-list beschlussfassung or calls .get on a non-dict position; why_new=both raised a TypeError or AttributeError (TODOS.md "Vote direction", item 15); seam=none
    def test_a_malformed_position_or_beschlussfassung_is_skipped(self) -> None:
        positions = ["not a position", None, 7, {"beschlussfassung": 5}, {"beschlussfassung": "574:71:1"},
                     {"beschlussfassung": decision(self.REJECTING)}, {"beschlussfassung": [decision(self.REJECTING)]}]
        decisions = dip_decisions.vote_decisions([{"api": {"raw": {"positions": positions}}}])
        self.assertEqual(decisions, [dip_decisions.DipDecision((574, 71, 1), frozenset({"20/10"}), self.REJECTING, "Ablehnung der Vorlage", "", "", "")])

    # Value: protects=the decision's parts are read by name; fails_when=vote_decisions returns anonymous tuples again; why_new=readers indexed decision[0], [1], [2] (item 17); seam=none
    def test_a_decision_names_its_tally_drucksachen_and_note(self) -> None:
        (found,) = dip_decisions.vote_decisions([{"api": {"raw": {"positions": [{"beschlussfassung": [decision(self.REJECTING, "20/10, 20/20")]}]}}}])
        self.assertEqual((found.tally, found.numbers, found.note), ((574, 71, 1), frozenset({"20/10", "20/20"}), self.REJECTING))

    def test_without_cached_xml_the_decision_still_counts(self) -> None:
        item = {"votes": [self.ballot()], "api": {"raw": {"positions": [{"beschlussfassung": [decision(self.REJECTING)]}]}}}
        dip.interpret_sitting_votes([item], [], None)
        self.assertEqual(item["votes"][0]["inversion_source"], "bundestag-dip-beschlussfassung")

    def test_interpreting_again_changes_nothing(self) -> None:
        item = {"agenda_items": [{"votes": [self.ballot()], "api": {"raw": {"positions": [{"beschlussfassung": [decision(self.REJECTING)]}]}}}]}
        dip.interpret_report_votes(item, [])
        first = json.loads(json.dumps(item))
        dip.interpret_report_votes(first, [])
        self.assertEqual(first, json.loads(json.dumps(item)))

    # Vote 883 (20/141): the Protokoll file stops before the vote (docs/source-errors.md E16), so DIP's
    # Vorgangsposition on it stands in the sitting's list and under no TOP. Figures and note verbatim.
    CUT_NOTE = "550:63:0 (Annahme der Beschlussempfehlung auf Ablehnung)"

    def cut_ballot(self, **fields: object) -> dict:
        return self.ballot(**{"id": "883", "title": "EU-Gebäuderichtlinie (Beschlussempfehlung)",
                              "document_numbers": ["20/9305", "20/9559"], "total": {"yes": 550, "no": 63, "abstain": 0, "absent": 123},
                              "official_result": "accepted", "result_raw": "accepted", "result_source": "official",
                              "result_scope": "proposition", **fields})

    def replay_cut(self, ballot: dict, positions: object = None, tops: list[dict] | None = None) -> dict:
        report = {"agenda_items": tops or [], "sitting_votes": [ballot], "api_records": {"vorgangspositionen": positions}}
        dip.interpret_report_votes(report, [])
        return ballot

    def test_a_decision_no_top_holds_is_read_from_the_sittings_positions(self) -> None:
        position = {"id": "645378", "titel": "EU-Gebäuderichtlinie stoppen", "beschlussfassung": [decision(self.CUT_NOTE, "20/9305")]}
        item = self.replay_cut(self.cut_ballot(), [position])
        self.assertIs(item["inverted"], True)
        self.assertEqual(item["inversion_source"], "bundestag-dip-beschlussfassung")
        self.assertEqual(item["inversion_excerpt"], f"Drucksache 20/9305: {self.CUT_NOTE}")
        self.assertEqual(derive.vote_outcome(item), "rejected")
        self.assertEqual((item["result_raw"], item["result_source"], item["result_scope"]), ("accepted", "official", "proposition"))

    def test_the_sittings_positions_count_a_repeated_decision_once_and_a_second_one_as_a_rival(self) -> None:
        held = {"beschlussfassung": [decision(self.CUT_NOTE, "20/9305")]}
        top = {"votes": [], "api": {"raw": {"positions": [held]}}}
        for label, positions, expected in (
            ("the same decision", [held], True),
            ("another with that tally", [{"beschlussfassung": [decision(self.CUT_NOTE, "20/1")]}], None),
        ):
            with self.subTest(label):
                item = self.replay_cut(self.cut_ballot(document_numbers=[]), positions, [copy.deepcopy(top)])
                self.assertIs(item["inverted"], expected)

    def test_a_missing_or_malformed_list_of_the_sittings_positions_adds_nothing(self) -> None:
        top = {"votes": [], "api": {"raw": {"positions": [{"beschlussfassung": [decision(self.CUT_NOTE, "20/9305")]}]}}}
        for label, records in (("no api_records", None), ("no list", {}), ("null", {"vorgangspositionen": None}),
                               ("junk", {"vorgangspositionen": ["not a position", None, 7, {"beschlussfassung": 5}]})):
            with self.subTest(label):
                for tops, expected in (([], None), ([copy.deepcopy(top)], True)):
                    ballot = self.cut_ballot()
                    report = {"agenda_items": tops, "sitting_votes": [ballot], "api_records": records}
                    dip.interpret_report_votes(report, [])
                    self.assertIs(ballot["inverted"], expected)



class DipOutcomeTests(unittest.TestCase):
    """How a ballot ended by the decision DIP records on it, where bundestag.de gives no result."""

    #: The 25 votes that had no result in the reference store of 2026-12-20: the tally, DIP's Beschlusstenor
    #: and mehrheit on it, the ballot's outcome, the Vorlage's outcome, and the procedure type.
    VOTES_WITHOUT_A_RESULT = {
        "257": ("55:470:58", "Ablehnung der Vorlage", None, "rejected", "rejected", "constitutional_amendment"),
        "258": ("530:0:55", "Annahme in Ausschussfassung", None, "accepted", "accepted", None),
        "307": ("54:538:0", "Ablehnung des Änderungsantrags", None, "rejected", "rejected", "constitutional_amendment"),
        "308": ("56:482:54", "Ablehnung des Änderungsantrags", None, "rejected", "rejected", "constitutional_amendment"),
        "309": ("482:54:56", "Annahme der Vorlage", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        "465": ("117:481:4", "Ablehnung des Änderungsantrags", None, "rejected", "rejected", "constitutional_amendment"),
        "466": ("483:66:54", "Annahme in Ausschussfassung", None, "accepted", "accepted", "constitutional_amendment"),
        "467": ("115:484:4", "Ablehnung des Änderungsantrags", None, "rejected", "rejected", "constitutional_amendment"),
        "468": ("117:482:4", "Ablehnung des Änderungsantrags", None, "rejected", "rejected", "constitutional_amendment"),
        "469": ("54:481:62", "Ablehnung des Änderungsantrags", None, "rejected", "rejected", None),
        "471": ("536:65:0", "Annahme in Ausschussfassung", None, "accepted", "accepted", "constitutional_amendment"),
        "472": ("455:87:61", "Annahme in Ausschussfassung", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        "473": ("455:145:3", "Annahme in Ausschussfassung", None, "accepted", "accepted", "constitutional_amendment"),
        "478": ("455:146:2", "Annahme in Ausschussfassung", None, "accepted", "accepted", "constitutional_amendment"),
        "481": ("502:57:20", "Annahme der Vorlage", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        "560": ("578:87:3", "Annahme in Ausschussfassung", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        "574": ("574:74:0", "Annahme", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        "612": ("62:479:60", "Ablehnung der Vorlage", None, "rejected", "rejected", None),
        "613": ("138:463:0", "Ablehnung der Vorlage", None, "rejected", "rejected", None),
        "623": ("495:139:10", "Annahme der Vorlage", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        # The only one of them on a Beschlussempfehlung to reject: a Ja majority for it rejects the Antrag.
        "624": ("517:125:0", "Ablehnung der Vorlage", None, "accepted", "rejected", None),
        "679": ("388:173:119", "Annahme der Vorlage", "Absolute Mehrheit", "accepted", "accepted", None),
        "680": ("87:580:3", "Ablehnung der Vorlage", None, "rejected", "rejected", None),
        "685": ("571:67:0", "Annahme der Vorlage", "Zweidrittelmehrheit", "accepted", "accepted", "constitutional_amendment"),
        "971": ("128:432:0", "Ablehnung der Vorlage", None, "rejected", "rejected", "constitutional_amendment"),
    }

    def test_every_vote_that_had_no_result_takes_dips_decision(self) -> None:
        seen = set()
        for sitting, evidence in DIP_OUTCOMES.items():
            report = copy.deepcopy(evidence["report"])
            positions = [position for item in report["agenda_items"] for position in item["api"]["raw"]["positions"]]
            recorded = {
                (note.group(0), entry["beschlusstenor"], entry.get("mehrheit"))
                for position in [*positions, *report["api_records"]["vorgangspositionen"]]
                for entry in position.get("beschlussfassung") or []
                if (note := re.search(r"[0-9]+:[0-9]+:[0-9]+", entry["abstimm_ergebnis_bemerkung"]))
            }
            dip.interpret_report_votes(report, evidence["recommendations"])
            for _, item in derive.iter_report_votes(report):
                with self.subTest(vote=item["id"], sitting=sitting):
                    tally, tenor, majority, ballot, vorlage, procedure = self.VOTES_WITHOUT_A_RESULT[item["id"]]
                    self.assertEqual(":".join(str(item["total"][key]) for key in ("yes", "no", "abstain")), tally)
                    self.assertIn((tally, tenor, majority), recorded)
                    self.assertEqual((item["result_raw"], item["result_source"], item["result_scope"]), (ballot, "dip", "proposition"))
                    self.assertEqual(derive.vote_outcome(item), vorlage)
                    self.assertEqual(item["procedure_type"], procedure)
                    seen.add(item["id"])
        self.assertEqual(seen, set(self.VOTES_WITHOUT_A_RESULT))

    def outcome(self, tally: str, tenor: object, *, ballot: dict | None = None, records: list[dict] | None = None,
                note: str = "", others: list[dict] | None = None, **fields: object) -> tuple:
        """(result_raw, result_source, the Vorlage's outcome) of one ballot with one DIP decision on it."""
        yes, no, abstain = map(int, tally.split(":"))
        item = {"id": "1", "title": "Thema", "description": "Gesetzentwurf der Fraktion X", "document_numbers": ["20/10", "20/20"],
                "total": {"yes": yes, "no": no, "abstain": abstain, "absent": 0}, **(ballot or {})}
        interpret_with_decisions([item, *(others or [])], [decision(note or tally, beschlusstenor=tenor, **fields)], records)
        return item["result_raw"], item["result_source"], derive.vote_outcome(item)

    RECOMMENDATION = {"description": "Beschlussempfehlung des Ausschusses zu dem Antrag der Fraktion X"}

    def test_the_tally_is_read_wherever_the_note_gives_exactly_one(self) -> None:
        for note, expected in (
            ("400:200:3", "dip"),
            ("Artikel 125c GG (400:200:3)", "dip"),
            ("Artikel 5; 400:200:3", "dip"),
            ("Art. 1 Nr. 6 - 8, 10, 11; 400:200:3; einstimmig", "dip"),
            ("400:200:3 (korrigierte Abstimmungsliste s. PlPr 18/213, S. 21408B)", "dip"),
            # Four figures are an election's; several tallies share one Beschlusstenor.
            ("400:200:3:7", "derived"), ("7:400:200:3", "derived"), ("7: 400:200:3", "derived"), ("7 :400:200:3", "derived"), ("400:200:3: 7", "derived"),
            ("Artikel 1 (400:200:3), Artikel 2 (300:299:4)", "derived"),
            ("1400:200:3", "derived"), ("400:200:31", "derived"), ("9" * 5000 + ":400:200:3", "derived"), ("18/400:200:3", "derived"),
        ):
            with self.subTest(note[:40]):
                self.assertEqual(self.outcome("400:200:3", "Annahme der Vorlage", note=note)[1], expected)

    def test_a_long_note_costs_no_time(self) -> None:
        for note in ("1:" * 20_000, "1 " * 20_000, "1:1" + " " * 20_000, "1:1:1" + " " * 20_000 + ":", ":::" * 20_000):
            start = time.perf_counter()
            self.outcome("400:200:3", "Annahme" + " " * 20_000, note=note)
            # gstack-timing-ok: the bound is the contract; each of these notes takes under 2 ms (2026-12-24)
            self.assertLess(time.perf_counter() - start, 2.0, note[:10])

    def test_the_tenor_on_the_vorlage_is_turned_once_for_a_recommendation_to_reject(self) -> None:
        rejecting = [record("reject", ["20/10"], ["20/20"])]
        note = "517:125:0 (Annahme der Beschlussempfehlung auf Ablehnung)"
        for label, records, note_ in (("the chair and DIP say it", rejecting, note), ("the chair alone", rejecting, "517:125:0"),
                                      ("DIP alone", [], note)):
            with self.subTest(label):
                self.assertEqual(self.outcome("517:125:0", "Ablehnung der Vorlage", ballot=self.RECOMMENDATION, records=records, note=note_),
                                 ("accepted", "dip", "rejected"))
        # A recommendation to accept needs no turning.
        self.assertEqual(self.outcome("517:125:0", "Annahme der Vorlage", ballot=self.RECOMMENDATION), ("accepted", "dip", "accepted"))

    def test_a_decision_that_does_not_settle_the_ballot_leaves_it_to_the_count(self) -> None:
        for label, tally, tenor, fields, expected in (
            ("no Beschlusstenor", "400:200:3", None, {}, ("accepted", "derived", "accepted")),
            ("another tenor", "400:200:3", "Überweisung", {}, ("accepted", "derived", "accepted")),
            # A vote on an Einspruch falls with its Zurückweisung (514); a vote on rejecting the Bundesrat's passes with it.
            ("an Einspruch fell", "85:549:2", "Zurückweisung des Einspruchs", {}, ("rejected", "dip", "rejected")),
            ("the motion to reject an Einspruch passed", "400:200:3", "Zurückweisung des Einspruchs",
             {"ballot": {"description": "Antrag auf Zurückweisung des Einspruchs des Bundesrates"}, "mehrheit": "Absolute Mehrheit"}, (None, None, None)),
            ("a tenor on the recommendation", "400:200:3", "Ablehnung der Beschlussempfehlung", {}, ("accepted", "derived", "accepted")),
            ("accepted with more Nein than Ja", "200:400:3", "Annahme der Vorlage", {}, ("rejected", "derived", "rejected")),
            ("accepted in a tie", "200:200:3", "Annahme der Vorlage", {}, ("rejected", "derived", "rejected")),
            # More Ja than Nein for a recommendation whose direction nothing establishes: "Ablehnung"
            # is then the Vorlage's, and the ballot passed.
            ("direction not established", "400:200:3", "Ablehnung der Vorlage", {"ballot": self.RECOMMENDATION}, ("accepted", "derived", "accepted")),
            ("the listing refuses the direction", "400:200:3", "Ablehnung der Vorlage",
             {"note": "400:200:3 (Annahme der Beschlussempfehlung auf Ablehnung)"}, ("accepted", "derived", "accepted")),
            ("a rejection despite more Ja, on the Vorlage itself", "400:200:3", "Ablehnung der Vorlage", {}, ("rejected", "dip", "rejected")),
            ("a rejection despite more Ja, special majority named", "340:300:3", "Ablehnung der Vorlage",
             {"ballot": self.RECOMMENDATION, "mehrheit": "Absolute Mehrheit"}, ("rejected", "dip", "rejected")),
            # Ja for rejecting the Antrag won, so "Annahme der Vorlage" cannot be about this ballot.
            ("the Vorlage accepted against a passed rejection", "400:200:3", "Annahme der Vorlage",
             {"ballot": self.RECOMMENDATION, "records": [record("reject", ["20/10"], ["20/20"])], "mehrheit": "Absolute Mehrheit"},
             (None, None, None)),
            # The count never stands in where DIP names a special majority.
            ("special majority, no tenor", "400:200:3", None, {"mehrheit": "Zweidrittelmehrheit"}, (None, None, None)),
        ):
            with self.subTest(label):
                self.assertEqual(self.outcome(tally, tenor, **fields), expected)

    def test_two_decisions_that_disagree_leave_it_to_the_count(self) -> None:
        item = {"id": "1", "description": "Gesetzentwurf", "document_numbers": ["20/10"], "total": {"yes": 400, "no": 200, "abstain": 3}}
        interpret_with_decisions([item], [decision("400:200:3", beschlusstenor=tenor) for tenor in ("Annahme der Vorlage", "Ablehnung der Vorlage")])
        self.assertEqual((item["result_raw"], item["result_source"]), ("accepted", "derived"))

    # Value: protects=of two votes with one tally that share a Drucksache each takes the outcome of its own decision, and none where both fit alike; fails_when=a shared Drucksache binds a decision although it fits the other vote better, so the two decisions contradict and neither counts, or one decision speaks for both; why_new=a decision's numbers can hold the Beschlussempfehlung too (889); seam=none
    def test_two_votes_with_one_tally_and_a_shared_drucksache_read_their_own_decision(self) -> None:
        def read(*decisions: dict) -> list[tuple]:
            votes = [{"id": number, "title": f"Thema {number}", "document_numbers": [f"20/{number}0", "20/30"],
                      "total": {"yes": 400, "no": 200, "abstain": 3}} for number in ("1", "2")]
            interpret_with_decisions(votes, list(decisions))
            return [(vote["result_raw"], vote["result_source"], derive.vote_outcome(vote)) for vote in votes]

        adopted = decision("400:200:3", "20/10, 20/30", beschlusstenor="Annahme der Vorlage")
        note = "400:200:3 (Annahme der Beschlussempfehlung auf Ablehnung)"
        self.assertEqual(read(adopted, decision(note, "20/20, 20/30")), [("accepted", "dip", "accepted"), ("accepted", "dip", "rejected")])
        self.assertEqual(read(adopted), [("accepted", "dip", "accepted"), ("accepted", "derived", "accepted")])
        self.assertEqual(read(decision(note, "20/30")), [("accepted", "derived", "accepted")] * 2)

    def test_bundestag_de_stays_first(self) -> None:
        for official in ("accepted", "rejected"):
            self.assertEqual(self.outcome("400:200:3", "Annahme der Vorlage", ballot={"official_result": official})[:2], (official, "official"))

    def test_a_tally_without_a_shared_drucksache_gives_the_outcome_only_where_it_is_unique(self) -> None:
        note = "400:200:3 (Annahme der Beschlussempfehlung auf Ablehnung)"
        other = {"id": "2", "title": "Thema 2", "document_numbers": ["20/99"], "total": {"yes": 300, "no": 299, "abstain": 1}}
        twin = {**other, "document_numbers": ["20/50"], "total": {"yes": 400, "no": 200, "abstain": 3}}
        for label, number, others, expected in (
            ("DIP names the Änderungsantrag, the listing the bill (469)", "20/99", [], "dip"),
            ("DIP names no Drucksache (682)", None, [], "dip"),
            ("the Drucksache is another vote's (300)", "20/99", [other], "derived"),
            ("another vote has the same tally", "20/77", [twin], "derived"),
        ):
            with self.subTest(label):
                self.assertEqual(self.outcome("400:200:3", "Annahme der Vorlage", dokumentnummer=number, others=copy.deepcopy(others))[1], expected)
        # A vote with no document numbers rests on the tally alone, also where a later vote lists the Drucksache too (863, 866).
        self.assertEqual(self.outcome("400:200:3", "Annahme der Vorlage", ballot={"document_numbers": []}, dokumentnummer="20/99", others=[other]),
                         ("accepted", "dip", "accepted"))
        # It never says what the ballot was on: that needs the shared Drucksache.
        self.assertEqual(self.outcome("400:200:3", "Ablehnung der Vorlage", ballot=self.RECOMMENDATION, note=note, dokumentnummer="20/99"),
                         ("accepted", "derived", "accepted"))

    def test_the_procedure_type_is_the_own_vorgangs(self) -> None:
        amendment = {"titel": "Gesetz zur Änderung des Grundgesetzes (Artikel 21)", "vorgangstyp": "Gesetzgebung"}
        ordinary = {"titel": "Klimanotstand anerkennen", "vorgangstyp": "Antrag"}

        def typed(position: dict, **fields: object) -> str | None:
            item = {"id": "1", "title": "Thema", "document_numbers": ["20/10"], "total": {"yes": 138, "no": 463, "abstain": 0}}
            report = {"agenda_items": [], "sitting_votes": [item], "api_records": {"vorgangspositionen": [
                {**position, "beschlussfassung": [decision("138:463:0", **fields)]}, {**amendment, "beschlussfassung": []}]}}
            dip.interpret_report_votes(report, [])
            self.assertEqual(item["result_source"], "dip")
            return item["procedure_type"]

        self.assertEqual(typed(amendment), "constitutional_amendment")
        self.assertIsNone(typed(ordinary))
        self.assertIsNone(typed({**ordinary, "mitberaten": [{"id": "V2", **amendment}]}))
        # An amendment needs two thirds: DIP naming the majority of the members rules it out.
        self.assertIsNone(typed(amendment, mehrheit="Absolute Mehrheit"))
        # Vote 938: the title of the Vertrauensfrage names no Vertrauen, only the Vorgangstyp does.
        self.assertEqual(typed({"titel": "Antrag des Bundeskanzlers Olaf Scholz gemäß Artikel 68 des Grundgesetzes",
                                "vorgangstyp": "Vertrauensantrag des Bundeskanzlers"}), "confidence")

    def test_before_dip_records_a_decision_the_one_vorgang_with_all_its_drucksachen_types_the_vote(self) -> None:
        amendment = {"vorgang_id": "A", "titel": "Gesetz zur Änderung des Grundgesetzes (Artikel 23)", "vorgangstyp": "Gesetzgebung"}
        rules = {"vorgang_id": "B", "titel": "Änderung der Geschäftsordnung", "vorgangstyp": "Geschäftsordnung"}
        # 18/26: Beschlussempfehlung 18/997 is on both, 18/481 and 18/838 on one each (votes 257 and 258).
        documents = [{"vorgang_id": vorgang, "dokumentnummer": number}
                     for vorgang, number in (("A", "18/838"), ("A", "18/997"), ("B", "18/481"), ("B", "18/997"))]
        for numbers, expected in ((["18/838", "18/997"], ("constitutional_amendment", None)), (["18/481", "18/997"], (None, "derived")),
                                  (["18/997"], (None, "derived")), ([], (None, "derived"))):
            with self.subTest(numbers=numbers):
                item = {"id": "1", "title": "Minderheitenrechte", "document_numbers": numbers, "total": {"yes": 530, "no": 0, "abstain": 55}}
                dip.interpret_sitting_votes([{"votes": [item], "api": {"linked_drucksachen": documents, "raw": {"positions": [amendment, rules]}}}], [], [])
                self.assertEqual((item["procedure_type"], item["result_source"]), expected)

    def test_a_replay_without_the_decision_does_not_keep_dips_word(self) -> None:
        item = {"id": "1", "document_numbers": ["20/10"], "total": {"yes": 400, "no": 200, "abstain": 3}}
        interpret_with_decisions([item], [decision("400:200:3", beschlusstenor="Annahme der Vorlage")])
        self.assertEqual(item["result_source"], "dip")
        interpret([item], [])
        self.assertEqual((item["result_raw"], item["result_source"]), ("accepted", "derived"))


class ContradictoryOfficialResultTests(unittest.TestCase):
    """bundestag.de's roll-call box can name the Antrag where the ballot was on the
    Beschlussempfehlung (vote 990, docs/source-errors.md E6)."""

    def inverted(self, official: str, yes: int, no: int) -> dict:
        (item,) = interpret(
            [{"id": "990", "title": "Ablehnung der Streichung von Erbschaftsteuer-Privilegien",
              "detail_url": "https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=990",
              "description": "Beschlussempfehlung des Finanzausschusses zu dem Antrag der Fraktion Die Linke (Drucksachen 21/2691 und 21/627)",
              "document_numbers": ["21/2691", "21/627"], "total": {"yes": yes, "no": no, "abstain": 0},
              "official_result": official, "result_scope": "application"}],
            [record("reject", ["21/627"], ["21/2691"])],
        )
        return item

    def test_vote_990_a_ja_majority_for_rejecting_cannot_have_accepted_the_antrag(self) -> None:
        item = self.inverted("accepted", 507, 47)
        self.assertEqual((item["result_raw"], item["result_source"], item["result_scope"]), ("accepted", "official", "proposition"))
        self.assertEqual(derive.vote_outcome(item), "rejected")
        markup = vote_summary({"votes": [item]})
        self.assertIn("der Antrag wurde abgelehnt", markup)
        self.assertNotIn("der Antrag wurde angenommen", markup)
        self.assertIn(">Antrag: Abgelehnt<", markup)

    def test_an_official_result_the_tally_does_not_contradict_keeps_its_scope(self) -> None:
        for official, yes, no, expected in (
            ("rejected", 507, 47, "rejected"),    # the shape of vote 996: "Antrag abgelehnt", Ja for rejecting
            ("accepted", 47, 507, "accepted"),    # the recommendation fell: the Antrag can stand
            ("rejected", 47, 507, "rejected"),    # the Antrag can still fall in its own vote
            ("accepted", 50, 50, "accepted"),     # a tie proves nothing
        ):
            with self.subTest(official=official, yes=yes, no=no):
                item = self.inverted(official, yes, no)
                self.assertEqual(item["result_scope"], "application")
                self.assertEqual(derive.vote_outcome(item), expected)

    def test_an_antrag_voted_directly_keeps_its_application_scope(self) -> None:
        (item,) = interpret(
            [{"id": "1", "description": "Antrag der Fraktion X (Drucksache 20/1)", "document_numbers": ["20/1"],
              "total": {"yes": 400, "no": 100, "abstain": 0}, "official_result": "accepted", "result_scope": "application"}],
            [],
        )
        self.assertEqual((item["result_scope"], derive.vote_outcome(item)), ("application", "accepted"))

    def test_the_rule_holds_through_a_saved_report_and_a_second_pass(self) -> None:
        for official, yes, no in (("accepted", 507, 47), ("rejected", 507, 47)):
            with self.subTest(official=official):
                item = self.inverted(official, yes, no)
                values = {key: item.get(key) for key in INTERPRETATION_KEYS}
                saved = json.loads(json.dumps(item))
                interpret([saved], [record("reject", ["21/627"], ["21/2691"])])
                self.assertEqual({key: saved.get(key) for key in INTERPRETATION_KEYS}, values)

    def test_a_title_the_chair_refutes_leaves_the_official_scope_alone(self) -> None:
        # The fetch reads the title alone; the sitting's evidence comes after it.
        item = {"id": "1", "title": "Ablehnung des Antrags", "document_numbers": ["20/10", "20/20"],
                "total": {"yes": 60, "no": 40, "abstain": 0}, "official_result": "accepted", "result_scope": "application"}
        dip.interpret_vote(item)
        self.assertIs(item["inverted"], True)
        interpret([item], [record("accept", ["20/10"], ["20/20"])])
        self.assertIsNone(item["inverted"])
        self.assertEqual((item["result_scope"], derive.vote_outcome(item)), ("application", "accepted"))

    # Value: protects=a DIP decision alone establishes the ballot's subject well enough to read an official "Antrag angenommen" on a Ja majority as the ballot's word; fails_when=the gate leaves DIP_DECISION_SOURCE out; why_new=the ship review of 2026-11-09 asked for this case; seam=none
    def test_a_dip_decision_alone_reads_the_box_as_the_ballots_word(self) -> None:
        ballot = DipDecisionEvidenceTests().ballot(official_result="accepted", result_scope="application")
        (item,) = interpret_with_decisions([ballot], [decision(DipDecisionEvidenceTests.REJECTING)])
        self.assertEqual((item["inverted"], item["inversion_source"]), (True, dip.DIP_DECISION_SOURCE))
        self.assertEqual((item["result_raw"], item["result_source"], item["result_scope"]), ("accepted", "official", "proposition"))
        self.assertEqual(derive.vote_outcome(item), "rejected")

    # Value: protects=a saved vote like 990 reads as a fresh fetch would once its evidence is gone: the page's own scope outlives
    #   the re-scope; fails_when=the re-scope is written over the only record of what the box said, so "Antrag angenommen" stays
    #   about the ballot with nothing to prove it; why_new=TODOS "Vote direction", item 8; seam=interpret_sitting_votes
    def test_the_pages_scope_outlives_the_rescope(self) -> None:
        ballot = DipDecisionEvidenceTests().ballot(official_result="accepted", official_scope="application", result_scope="application")
        (item,) = interpret_with_decisions([ballot], [decision(DipDecisionEvidenceTests.REJECTING)])
        self.assertEqual((item["result_scope"], item["official_scope"]), ("proposition", "application"))
        (item,) = interpret_with_decisions([json.loads(json.dumps(item))], [])
        self.assertEqual((item["inverted"], item["result_scope"], derive.vote_outcome(item)), (None, "application", "accepted"))

    # Value: protects=the store gate names a vote whose printed result DIP's decision on the same ballot contradicts, whichever of
    #   Antrag and Beschlussempfehlung the page speaks of; fails_when=the two are compared without turning an Antrag's result
    #   round, or a computed result counts as printed; why_new=TODOS "Vote direction", item 7; seam=official_results_against_dip
    def test_a_printed_result_dip_contradicts_is_named(self) -> None:
        def against(scope: str, official: str | None, tenor: str) -> tuple[int, list[str]]:
            ballot = DipDecisionEvidenceTests().ballot(official_result=official, official_scope=scope, result_scope=scope)
            position = {"id": "1", "titel": "T", "vorgangstyp": "Antrag", "beschlussfassung": [decision(DipDecisionEvidenceTests.REJECTING, beschlusstenor=tenor)]}
            report = {"agenda_items": [{"votes": [ballot], "api": {"raw": {"positions": [position]}}}]}
            dip.interpret_report_votes(report, [])
            return dip.official_results_against_dip(report)

        for scope, official in (("proposition", "accepted"), ("application", "rejected")):
            self.assertEqual(against(scope, official, "Ablehnung der Vorlage"), (1, []))
        compared, problems = against("proposition", "rejected", "Ablehnung der Vorlage")
        self.assertEqual((compared, len(problems)), (1, 1))
        self.assertIn("vote 774: bundestag.de prints rejected, DIP records accepted (Ablehnung der Vorlage)", problems[0])
        self.assertEqual(against("proposition", None, "Ablehnung der Vorlage"), (0, []))
        self.assertEqual(against("proposition", "accepted", ""), (0, []))

        # Two votes with one tally on one paper: neither decision is bound to one of them, but both decisions say the same.
        tied = [{"id": number, "title": f"Vorlage {number}", "description": "", "document_numbers": ["20/10"], "total": {"yes": 350, "no": 300, "abstain": 5},
                 "official_result": official, "official_scope": "proposition", "result_raw": official, "result_source": "official", "result_scope": "proposition"}
                for number, official in (("774", "accepted"), ("775", "rejected"))]
        positions = [{"id": str(n), "titel": f"Gesetz {n}", "vorgang_id": str(n), "vorgangstyp": "Gesetzgebung",
                      "beschlussfassung": [decision("350:300:5", beschlusstenor="Annahme der Vorlage")]} for n in (1, 2)]
        report = {"agenda_items": [{"votes": tied, "api": {"raw": {"positions": positions}}}]}
        dip.interpret_report_votes(report, [])
        compared, problems = dip.official_results_against_dip(report)
        self.assertEqual((compared, [line[:8] for line in problems]), (2, ["vote 775"]))

    # Value: protects=bundestag.de's "Antrag angenommen" stays about the Antrag unless the chair or DIP says the ballot was on a recommendation to reject; fails_when=_read_contradicted_official_result tests inverted alone again, so a roll-call title or a Drucksache title re-scopes the official word; why_new=item 11 of "Vote direction: what the 2026-11-07 fix left open"; seam=none
    def test_an_inversion_read_only_from_a_title_leaves_the_official_scope_alone(self) -> None:
        for label, fields, documents, source in (
            ("roll-call title", {"title": "Ablehnung des Antrags"}, [], "bundestag-roll-call"),
            ("Drucksache title", {}, [{"dokumentnummer": "20/20", "titel": "Beschlussempfehlung: Ablehnung des Antrags"}], "bundestag-dip"),
        ):
            with self.subTest(label):
                vote_ = {"id": "1", "document_numbers": ["20/10", "20/20"], "total": {"yes": 60, "no": 40, "abstain": 0},
                         "official_result": "accepted", "result_scope": "application", **fields}
                item = {"votes": [vote_], "api": {"linked_drucksachen": documents}}
                dip.interpret_sitting_votes([item], [], [])
                self.assertEqual((vote_["inverted"], vote_["inversion_source"]), (True, source))
                self.assertEqual((vote_["result_source"], vote_["result_scope"]), ("official", "application"))

    # Value: protects=a title that agrees with DIP's decision never weakens the re-scope DIP alone gives; fails_when=the gate keys on the recorded inversion_source, which a title outranks; why_new=Codex and the native adversarial pass reproduced it in the v0.46.9.0 ship review (votes 983, 1001, 1002, 1025-1028 carry this evidence mix); seam=none
    def test_a_title_that_agrees_with_dip_keeps_the_ballots_word(self) -> None:
        ballot = DipDecisionEvidenceTests().ballot(title="Ablehnung des Antrags", official_result="accepted",
                                                   result_scope="application")
        (item,) = interpret_with_decisions([ballot], [decision(DipDecisionEvidenceTests.REJECTING)])
        self.assertEqual((item["inverted"], item["inversion_source"]), (True, "bundestag-roll-call"))
        self.assertEqual((item["result_source"], item["result_scope"]), ("official", "proposition"))
        self.assertEqual(derive.vote_outcome(item), "rejected")

    def test_every_copy_of_the_vote_reads_the_same(self) -> None:
        first = self.inverted("accepted", 507, 47)
        second = {**copy.deepcopy(first), "result_scope": "application"}
        third = {**copy.deepcopy(first), "result_scope": "application"}
        interpret([second, third], [record("reject", ["21/627"], ["21/2691"])])
        self.assertEqual({key: second.get(key) for key in INTERPRETATION_KEYS}, {key: third.get(key) for key in INTERPRETATION_KEYS})
        self.assertEqual(second["result_scope"], "proposition")


class CopiesAndReplayTests(unittest.TestCase):
    def test_debate_links_are_shared_and_conflicts_fail_closed_in_any_order(self) -> None:
        url = "https://www.bundestag.de/dokumente/textarchiv/992936"
        for other, expected in (({}, url), ({"debate_url": None}, None),
                                ({"debate_url": "https://www.bundestag.de/dokumente/textarchiv/1181880"}, None)):
            for reverse in (False, True):
                copies = [vote("906", debate_url=url), vote("906", **other)]
                if reverse:
                    copies.reverse()
                report = {"agenda_items": [{"votes": copies}], "sitting_votes": [vote("906")],
                          "api_records": {"matched_roll_call_votes": [vote("906")]}}
                dip.interpret_report_votes(report, recommendations())
                all_copies = [*copies, *report["sitting_votes"], *report["api_records"]["matched_roll_call_votes"]]
                self.assertTrue(all(copy_["debate_url"] == expected for copy_ in all_copies))
                saved = json.loads(json.dumps(report))
                dip.interpret_report_votes(report, recommendations())
                self.assertEqual(report, saved)

    # Value: protects=one evidence-based interpretation for every duplicate vote;
    # fails_when=a sparse first copy hides later document evidence or conflicting text;
    # why_new=existing duplicates differed only in official-result fields; seam=none;
    # no_claim=report interpretation on local fixtures, not live acquisition.
    def test_later_copy_evidence_is_shared_without_ignoring_conflicts(self) -> None:
        for label, later_fields, expected in (
            ("complete later copy", {}, True),
            ("conflicting title", {"title": "Annahme des Antrags"}, None),
            ("direct Vorlage", {"description": "Antrag der Fraktion X"}, None),
        ):
            with self.subTest(label=label):
                first = vote("906", document_numbers=[], description="Eine namentliche Abstimmung")
                later = vote("906", **later_fields)
                before_counts = copy.deepcopy([first["total"], later["total"]])
                interpret([first, later], recommendations())
                self.assertIs(first["inverted"], expected)
                self.assertIs(later["inverted"], expected)
                self.assertEqual({key: first.get(key) for key in INTERPRETATION_KEYS},
                                 {key: later.get(key) for key in INTERPRETATION_KEYS})
                self.assertEqual([first["total"], later["total"]], before_counts)

    def test_every_copy_of_a_vote_gets_one_interpretation_and_a_second_pass_changes_nothing(self) -> None:
        official = vote("996", official_result="rejected", result_scope="application")
        bare = vote("996")  # a copy after JSON reload that lost the official fields
        elsewhere = vote("906")
        dip.interpret_sitting_votes(
            [{"votes": [bare]}, {"votes": [official, elsewhere]}], [copy.deepcopy(bare)], recommendations()
        )
        first = [{key: item.get(key) for key in (*INTERPRETATION_KEYS, "official_result")} for item in (bare, official)]
        self.assertEqual(first[0], first[1])
        self.assertEqual(first[0]["result_source"], "official")
        self.assertEqual(first[0]["result_scope"], "application")
        self.assertEqual(derive.vote_outcome(bare), "rejected")
        self.assertTrue(bare["inverted"])  # 996's title: "Ablehnung eines Antrags ..."
        before = copy.deepcopy([bare, official, elsewhere])
        dip.interpret_sitting_votes(
            [{"votes": [bare]}, {"votes": [official, elsewhere]}], [], recommendations()
        )
        self.assertEqual([bare, official, elsewhere], before)

    def test_without_the_xml_a_protocol_inversion_is_kept_and_a_present_xml_decides_again(self) -> None:
        stored = interpret([vote("906")], recommendations())[0]
        self.assertTrue(stored["inverted"])
        # A report whose XML is gone is read again from what it holds: the inversion stays.
        interpret([stored], None)
        self.assertTrue(stored["inverted"])
        self.assertEqual(stored["inversion_source"], "bundestag-protocol")
        self.assertEqual(derive.vote_outcome(stored), "rejected")
        # ...also over a title that would invert it on its own (1005: "Ablehnung eines Antrags ...").
        bafoeg = interpret([vote("1005")], recommendations())[0]
        interpret([bafoeg], None)
        self.assertEqual((bafoeg["inverted"], bafoeg["inversion_source"]), (True, "bundestag-protocol"))
        self.assertIn("21/5130", bafoeg["inversion_excerpt"])
        # A present XML is the source: one that now accepts the Antrag, or announces nothing
        # attributable, decides on its own. The plan's "missing source evidence must not silently
        # clear" is the missing XML above (docs/plans/fix-vote-interpretation.md, step 4).
        for label, records in (("accepts", [record("accept", ["20/9143"], ["20/10433"])]), ("silent", [])):
            with self.subTest(label):
                again = copy.deepcopy(stored)
                interpret([again], records)
                self.assertEqual((again["inverted"], again["inversion_source"]), (False, "bundestag-protocol") if records else (None, None))

    def test_special_majority_votes_stay_unknown_without_an_official_result(self) -> None:
        amendment = {"id": "9", "title": "Beschlussempfehlung", "document_numbers": ["20/1"], "total": {"yes": 400, "no": 200}}
        interpret([amendment], [])
        self.assertEqual((amendment["result_raw"], amendment["result_source"]), ("accepted", "derived"))
        item = {
            "votes": [amendment],
            "api": {
                "linked_drucksachen": [{"vorgang_id": "V", "dokumentnummer": "20/1", "titel": "Antrag", "drucksachetyp": "Antrag"}],
                "raw": {"positions": [{"vorgang_id": "V", "titel": "Entwurf eines Gesetzes zur Änderung des Grundgesetzes", "vorgangstyp": "Gesetzgebung"}]},
            },
        }
        dip.interpret_sitting_votes([item], [], [])
        self.assertEqual(amendment["procedure_type"], "constitutional_amendment")
        self.assertEqual((amendment["result_raw"], amendment["result_source"]), (None, None))


class OnlineAndReplayAgreeTests(unittest.TestCase):
    """The votes an online enrichment interprets and the same report replayed from its
    saved JSON and cached XML end up with identical interpretation. Only the page fetch
    is faked: the detail fetch reads 996's real Beschluss section."""

    def setUp(self) -> None:
        positions = [{
            "id": "p1", "vorgang_id": "V1", "vorgangstyp": "Antrag", "titel": "Antrag der Fraktion der CDU/CSU Taurus",
            "vorgangsposition": "Beschlussempfehlung", "dokumentart": "Drucksache", "fundstelle": {"seite": "20084"},
            "mitberaten": [{"id": "V2", "titel": "Entwurf eines Gesetzes zur Änderung des Grundgesetzes", "vorgangstyp": "Gesetzgebung"}],
        }]
        documents = {
            "V1": [self.document("V1", "20/10433", "Beschlussempfehlung und Bericht", "Beschlussempfehlung"),
                   self.document("V1", "20/9143", "Antrag", "Antrag")],
            "V2": [self.document("V2", "20/7777", "Gesetzentwurf", "Gesetzentwurf")],
        }

        class FakeClient:
            def list_all(self, path: str, params: dict[str, str]) -> list:
                if path == "/vorgangsposition" and "f.vorgang" in params:
                    return documents.get(params["f.vorgang"], [])
                return positions if path == "/vorgangsposition" else []

        self.client = FakeClient()
        taurus = vote("906")
        amendment = {"id": "9001", "date": "2024-03-14", "title": "Grundgesetz", "description": "Beschlussempfehlung zum Gesetzentwurf",
                     "document_numbers": ["20/7777"], "total": {"yes": 500, "no": 100, "abstain": 0, "absent": 0}}
        # 996 names no Drucksache of this sitting's TOPs: a sitting-level vote.
        einbuergerung = {key: value for key, value in vote("996", date="2024-03-14").items() if key not in ("fractions", "members")}
        self.candidates = [taurus, amendment, einbuergerung]
        self.page_996 = (FIXTURES / "roll_call_detail_996.html").read_text(encoding="utf-8")
        self.page_996 += (FIXTURES / "vote_debate_1005.html").read_text(encoding="utf-8")

    @staticmethod
    def document(vorgang: str, number: str, kind: str, position: str) -> dict:
        return {"id": f"{vorgang}-{number}", "vorgang_id": vorgang, "dokumentart": "Drucksache", "vorgangsposition": position,
                "titel": f"{kind} {number}", "fundstelle": {"dokumentnummer": number, "drucksachetyp": kind, "herausgeber": "BT"}}

    def enrich(self, parsed: dict) -> dict:
        def fetch_html(url: str) -> str:
            # The detail page of 996; every other page (details, member and Namenslisten) is empty.
            return self.page_996 if url == dip.roll_call_vote_url("996") else ""

        protocol = {"id": "157", "dokumentnummer": "20/157", "datum": "2024-03-14"}
        listing = dip.RollCallCandidateFetch(self.candidates, True, 3, False, scan_end="date_passed")
        dip._namenslisten_entries = dip._namenslisten_outage_at = None
        self.addCleanup(setattr, dip, "_namenslisten_entries", None)
        with contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(dip, "fetch_roll_call_vote_candidates", return_value=listing), \
                mock.patch.object(dip, "fetch_html", side_effect=fetch_html), \
                mock.patch.object(dip, "overlaps", return_value=True):
            return dip.enrich_with_api(
                self.client, protocol, parsed, person_limit=0,  # type: ignore[arg-type]
                votes=dip.fetch_sitting_votes(protocol, 1),
            )

    def test_a_replay_of_the_saved_report_interprets_every_vote_as_the_online_build_did(self) -> None:
        parsed = dip.parse_protocol_xml(PROTOCOL_XML)
        online = self.enrich(parsed)

        def copies(report: dict) -> list[dict]:
            records = report["api_records"]
            return [*(v for item in report["agenda_items"] for v in item["votes"]), *report["sitting_votes"],
                    *records["sitting_votes"], *records["matched_roll_call_votes"]]

        self.assertEqual({v["id"] for item in online["agenda_items"] for v in item["votes"]}, {"906", "9001"})
        self.assertEqual([v["id"] for v in online["sitting_votes"]], ["996"])
        online_values = {v["id"]: {key: v.get(key) for key in INTERPRETATION_KEYS} for v in copies(online)}
        # Every online copy of a vote holds the same interpretation, the matched list's too.
        for vote_ in copies(online):
            self.assertEqual({key: vote_.get(key) for key in INTERPRETATION_KEYS}, online_values[vote_["id"]], vote_["id"])
            self.assertEqual(vote_["debate_url"], "https://www.bundestag.de/dokumente/textarchiv/1181880" if vote_["id"] == "996" else None)
        self.assertTrue(online_values["906"]["inverted"])
        self.assertEqual(online_values["9001"]["procedure_type"], "constitutional_amendment")
        # The amendment is only beraten with 906's Antrag, so it says nothing about 906.
        self.assertIsNone(online_values["906"]["procedure_type"])
        # 996: the page's own Antrag outcome, scoped to the Antrag, not inverted a second time.
        self.assertEqual({key: online_values["996"][key] for key in ("inverted", "result_raw", "result_source", "result_scope")},
                         {"inverted": True, "result_raw": "rejected", "result_source": "official", "result_scope": "application"})
        saved = json.loads(json.dumps({key: online[key] for key in ("agenda_items", "sitting_votes", "api_records")}))
        # A replay starts from what an older build stored: no interpretation at all, except the
        # official result of the page, which a replay cannot fetch again.
        for vote_ in copies(saved):
            for key in INTERPRETATION_KEYS:
                if not (vote_["id"] == "996" and key in ("result_raw", "result_source", "result_scope")):
                    vote_.pop(key, None)
            vote_.pop("official_result", None)
        dip.interpret_report_votes(saved, parsed["vote_recommendations"])
        for vote_ in copies(saved):
            self.assertEqual({key: vote_.get(key) for key in INTERPRETATION_KEYS}, online_values[vote_["id"]], vote_["id"])
            self.assertEqual(vote_["debate_url"], "https://www.bundestag.de/dokumente/textarchiv/1181880" if vote_["id"] == "996" else None)

    def vorgaenge(self, report: dict) -> dict[str, list[str]]:
        """What vote_proceedings gets for each vote of the report, whatever the caches hold."""
        contexts = politikfelder.report_vote_vorgaenge({"protocol": {"dokumentnummer": "20/157"}, **report}, politikfelder.empty_cache())
        return {vote_id: context.vorgang_ids for vote_id, context in contexts.items()}

    def test_a_dip_decision_reaches_the_online_build_and_survives_the_replay(self) -> None:
        # Value: protects=the online enrichment hands the Vorgang positions' beschlussfassung to the vote rules and the saved report keeps it, so a replay re-derives the same inversion; fails_when=enrich_with_api stops passing the raw positions on, or a slimmed saved report drops beschlussfassung (online inverted, replay not); why_new=the unit tests feed interpret_sitting_votes a hand-built item and never run enrich_with_api or a JSON round trip; seam=none; no_claim=does not prove DIP's live JSON field names (fixture notes are verbatim, the shape is assumed)
        note = "311:222:3 (Annahme der Beschlussempfehlung auf Ablehnung)"
        positions = self.client.list_all("/vorgangsposition", {})
        positions[0]["beschlussfassung"] = [{"abstimm_ergebnis_bemerkung": note, "dokumentnummer": "20/7777", "beschlusstenor": "Ablehnung der Vorlage"}]
        ballot = {"id": "9002", "date": "2024-03-14", "title": "Grundgesetz", "document_numbers": ["20/7777"],
                  "description": "Beschlussempfehlung des Ausschusses zu dem Antrag der Fraktion der CDU/CSU",
                  "total": {"yes": 311, "no": 222, "abstain": 3, "absent": 0}}
        self.candidates.append(ballot)
        parsed = dip.parse_protocol_xml(PROTOCOL_XML)
        online = self.enrich(parsed)
        found = [v for item in online["agenda_items"] for v in item["votes"] if v["id"] == "9002"]
        self.assertTrue(found)
        for item in found:
            self.assertEqual((item["inverted"], item["inversion_source"]), (True, "bundestag-dip-beschlussfassung"))
            self.assertEqual(item["inversion_excerpt"], f"Drucksache 20/7777: {note}")
        self.assertEqual(self.vorgaenge(online)["9002"], [str(positions[0]["vorgang_id"])])
        saved = json.loads(json.dumps({key: online[key] for key in ("agenda_items", "sitting_votes", "api_records")}))
        for item in (v for top in saved["agenda_items"] for v in top["votes"] if v["id"] == "9002"):
            for key in INTERPRETATION_KEYS:
                item.pop(key, None)
        dip.interpret_report_votes(saved, parsed["vote_recommendations"])
        for item in (v for top in saved["agenda_items"] for v in top["votes"] if v["id"] == "9002"):
            self.assertEqual((item["inverted"], item["inversion_source"], item["inversion_excerpt"]),
                             (True, "bundestag-dip-beschlussfassung", f"Drucksache 20/7777: {note}"))
        self.assertEqual(self.vorgaenge(saved), self.vorgaenge(online))

    def test_a_decision_no_top_holds_reads_the_same_online_and_on_replay(self) -> None:
        # Vote 883's shape: no TOP of the (cut) Protokoll names the vote or its DIP position.
        note = "550:63:0 (Annahme der Beschlussempfehlung auf Ablehnung)"
        positions = self.client.list_all("/vorgangsposition", {})
        positions.append({"id": "645378", "vorgang_id": "306000", "titel": "Keine weitere Wohnkostenbelastung - EU-Gebäuderichtlinie stoppen",
                          "beschlussfassung": [{"abstimm_ergebnis_bemerkung": note, "dokumentnummer": "20/9305"}]})
        self.candidates.append({"id": "883", "date": "2024-03-14", "title": "EU-Gebäuderichtlinie (Beschlussempfehlung)",
                                "description": "Beschlussempfehlung des Ausschusses zu dem Antrag der Fraktion der AfD",
                                "document_numbers": ["20/9305", "20/9559"],
                                "total": {"yes": 550, "no": 63, "abstain": 0, "absent": 123}})
        parsed = dip.parse_protocol_xml(PROTOCOL_XML)
        online = self.enrich(parsed)
        self.assertNotIn("645378", [str(position.get("id")) for top in online["agenda_items"]
                                    for position in ((top.get("api") or {}).get("raw") or {}).get("positions") or []])
        (ballot,) = [v for v in online["sitting_votes"] if v["id"] == "883"]
        values = {key: ballot.get(key) for key in INTERPRETATION_KEYS}
        self.assertEqual((values["inverted"], values["inversion_source"], values["inversion_excerpt"]),
                         (True, "bundestag-dip-beschlussfassung", f"Drucksache 20/9305: {note}"))
        saved = json.loads(json.dumps({key: online[key] for key in ("agenda_items", "sitting_votes", "api_records")}))
        copies = [v for v in (*saved["sitting_votes"], *saved["api_records"]["sitting_votes"],
                              *saved["api_records"]["matched_roll_call_votes"]) if v["id"] == "883"]
        for item in copies:
            for key in INTERPRETATION_KEYS:
                item.pop(key, None)
        dip.interpret_report_votes(saved, parsed["vote_recommendations"])
        for item in copies:
            self.assertEqual({key: item.get(key) for key in INTERPRETATION_KEYS}, values)
        self.assertEqual([self.vorgaenge(report)["883"] for report in (online, saved)], [["306000"]] * 2)

    # Value: protects=an online build without a vote scan (--no-votes) reads the votes it carries from this run's DIP records and XML, as the next replay does; fails_when=the cached votes are copied as they stand, so a decision DIP recorded since, or a rule changed since, is in the report but not on its vote until the next --repersist, and stale_causes names nothing; why_new=DIP's decision now gives the outcome and the Vorgang the procedure_type; seam=fetch_report
    def test_a_build_without_a_scan_interprets_the_votes_it_carries_again(self) -> None:
        parsed = dip.parse_protocol_xml(PROTOCOL_XML)
        ballot = {"id": "9002", "date": "2024-03-14", "title": "Grundgesetz", "document_numbers": ["20/7777"],
                  "description": "Beschlussempfehlung des Ausschusses zu dem Antrag der Fraktion der CDU/CSU",
                  "total": {"yes": 311, "no": 222, "abstain": 3, "absent": 0}}
        self.candidates.append(ballot)
        cached = json.loads(json.dumps(self.enrich(parsed)))
        before = {str(v["id"]): v for _, v in derive.iter_report_votes(cached)}
        # The one Vorgang with 20/7777 amends the Grundgesetz: no outcome before DIP records one.
        self.assertEqual([before["9002"][key] for key in ("result_raw", "procedure_type", "inverted")], [None, "constitutional_amendment", None])
        self.assertEqual(self.vorgaenge(cached)["9002"], [])
        # 906 as an older rule left it: the chair's announcement in this run's XML says otherwise.
        for v in [v for _, v in derive.iter_report_votes(cached) if v["id"] == "906"]:
            v.update(inverted=None, inversion_source=None, inversion_excerpt=None, procedure_type="constitutional_amendment", result_raw=None, result_source=None)
        # Since then DIP has recorded its decision on 9002.
        self.client.list_all("/vorgangsposition", {})[0]["beschlussfassung"] = [{
            "abstimm_ergebnis_bemerkung": "311:222:3 (Annahme der Beschlussempfehlung auf Ablehnung)",
            "dokumentnummer": "20/7777", "beschlusstenor": "Ablehnung der Vorlage"}]
        protocol = {"id": "157", "dokumentnummer": "20/157", "datum": "2024-03-14",
                    "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/20/20157.xml"}}
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(dip, "load_local_env"), mock.patch.object(dip, "ApiClient", return_value=self.client), \
                mock.patch.object(dip, "fetch_text", return_value=PROTOCOL_XML), mock.patch.object(dip, "overlaps", return_value=True), \
                mock.patch.object(build, "write_report", side_effect=lambda report, *_args, **_kwargs: {"report": report}):
            fresh = build.fetch_report(
                protocol=protocol, output_dir=Path(tmp), api_key="k", sleep=0, person_limit=0, vote_scan_pages=0,
                roll_call_list_id=None, summary_mode="off", summary_provider="auto", anthropic_api_key=None,
                gemini_api_key=None, summary_model=None, existing_report=cached,
            )["report"]
        self.assertEqual(build.stale_causes(fresh), ())

        def values(report: dict) -> dict[str, dict]:
            return {str(v["id"]): {key: v.get(key) for key in INTERPRETATION_KEYS} for _, v in derive.iter_report_votes(report)}

        carried = values(fresh)
        self.assertEqual(set(carried), {"906", "996", "9001", "9002"})
        self.assertEqual([carried["9002"][key] for key in ("result_raw", "result_source", "procedure_type", "inverted")], ["accepted", "dip", None, True])
        self.assertEqual(self.vorgaenge(fresh)["9002"], [str(self.client.list_all("/vorgangsposition", {})[0]["vorgang_id"])])
        self.assertEqual([carried["906"][key] for key in ("inverted", "inversion_source", "inversion_excerpt", "procedure_type", "result_source")],
                         [True, "bundestag-protocol", EXCERPT_906, None, "derived"])
        # The page's own word cannot be fetched again: it is kept.
        self.assertEqual((carried["996"]["result_raw"], carried["996"]["result_source"]), ("rejected", "official"))
        dip.interpret_report_votes(fresh, parsed["vote_recommendations"])
        self.assertEqual(values(fresh), carried)


FIELDS = ("inverted", "inversion_source", "inversion_excerpt", "result_raw", "result_source", "result_scope", "debate_url")


class RepairedReportsTests(unittest.TestCase):
    """A report cached before votes were interpreted, replayed with ``--offline --repersist``:
    the saved JSON, the store, the export and the panels agree, vote by vote."""

    @classmethod
    def legacy_report(cls) -> dict:
        def legacy(vote_id: str, **fields) -> dict:
            return {key: value for key, value in vote(vote_id, **fields).items()
                    if key not in (*INTERPRETATION_KEYS, "official_result")}

        def top(index: int, top_id: str, votes: list[dict], *numbers: str) -> dict:
            # A Drucksache of a DIP Vorgang of the TOP, shared with its votes:
            # the evidence vote_links places them by on the replay.
            linked = [{"dokumentnummer": number, "herausgeber": "BT"} for number in numbers]
            return {"index": index, "top_id": top_id, "heading": top_id, "votes": votes, "api": {"linked_drucksachen": linked}}

        recorded = legacy("996")  # an official Antrag result an earlier targeted refresh stored
        recorded.update(official_result="rejected", result_raw="rejected", result_source="official", result_scope="application")
        return {
            "protocol": {"id": "pp-157", "dokumentnummer": "20/157", "datum": "2024-03-14", "titel": "Plenarprotokoll 20/157"},
            "sampled_people": [],
            "agenda_items": [
                top(1, "Tagesordnungspunkt 7", [legacy("906")]),
                top(2, "Tagesordnungspunkt 10", [legacy("811"), legacy("810")], "20/4360"),
                top(3, "Tagesordnungspunkt 8", [legacy("1005")], "21/2234"),
                # 811 under a second TOP too; the replay moves it to TOP 10 alone, the
                # headingless section where the chair names its Drucksachen (vote_links step 2).
                top(4, "Tagesordnungspunkt 12", [legacy("811"), legacy("926")], "20/4053", "20/11752"),
            ],
            "api_records": {"sitting_votes": [recorded]},
        }

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.output_dir = Path(self._tmp.name) / "site"
        (self.output_dir / "data" / "xml").mkdir(parents=True)
        (self.output_dir / "protocols").mkdir()
        self.database = self.output_dir / "data" / "open-parlament.sqlite"
        (self.output_dir / "data" / "xml" / "plenarprotokoll-20-157.xml").write_text(PROTOCOL_XML, encoding="utf-8")
        self.report_path = self.output_dir / "data" / "plenarprotokoll-20-157.json"
        self.report_path.write_text(json.dumps(self.legacy_report()), encoding="utf-8")

    def repersist(self) -> tuple[list[dict], object]:
        protocols = build.load_cached_protocols(self.output_dir)
        with contextlib.redirect_stderr(io.StringIO()):
            entries, rebuilt = build.repersist_cached_reports(self.output_dir, self.database, protocols)
            stored = build.StoredDossiers(self.database)
            build.rebuild_cached_detail_pages(self.output_dir, protocols, cached_entries=entries, stored=stored)
        return entries, rebuilt

    def stored_votes(self) -> dict[str, dict]:
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row
        try:
            return {row["id"]: dict(row) for row in conn.execute(f"SELECT id, {', '.join(FIELDS)}, yes_count, no_count FROM votes")}
        finally:
            conn.close()

    def saved_votes(self) -> dict[str, list[dict]]:
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        found: dict[str, list[dict]] = {}
        for item in report["agenda_items"]:
            for saved in item["votes"]:
                found.setdefault(saved["id"], []).append(saved)
        for saved in report.get("sitting_votes") or []:
            found.setdefault(saved["id"], []).append(saved)
        return found

    def test_a_legacy_report_the_store_the_export_and_the_panels_agree(self) -> None:
        self.assertFalse(self.database.exists())
        entries, _ = self.repersist()
        saved = self.saved_votes()
        stored = self.stored_votes()
        self.assertEqual(set(saved), {"906", "811", "810", "926", "996", "1005"})
        self.assertEqual(len(saved["811"]), 1)
        # Every copy of a vote in the saved JSON holds the same interpretation, and the store holds it too.
        for vote_id, copies in saved.items():
            values = [{field: copy_.get(field) for field in FIELDS} for copy_ in copies]
            self.assertTrue(all(value == values[0] for value in values), vote_id)
            expected = {**values[0], "inverted": None if values[0]["inverted"] is None else int(values[0]["inverted"])}
            self.assertEqual({field: stored[vote_id][field] for field in FIELDS}, expected, vote_id)
        by_id = {vote_id: copies[0] for vote_id, copies in saved.items()}
        # The announcements recover 906, 811 and 1005; the Gesetzentwürfe 810 and 926 stay uninverted.
        self.assertEqual({vote_id for vote_id, item in by_id.items() if item["inverted"]}, {"906", "811", "996", "1005"})
        for vote_id in ("906", "811", "1005"):
            self.assertEqual(by_id[vote_id]["inversion_source"], "bundestag-protocol", vote_id)
        self.assertEqual(by_id["906"]["inversion_excerpt"], EXCERPT_906)
        self.assertTrue(by_id["811"]["inversion_excerpt"].startswith("Der Ausschuss empfiehlt unter Buchstabe d"))
        self.assertEqual(by_id["996"]["inversion_source"], "bundestag-roll-call")  # no announcement in the cached XML
        # A derived result stays derived; the recorded official Antrag result and its scope survive.
        self.assertEqual((by_id["906"]["result_raw"], by_id["906"]["result_source"], by_id["906"]["result_scope"]),
                         ("accepted", "derived", "proposition"))
        self.assertEqual((by_id["996"]["result_raw"], by_id["996"]["result_source"], by_id["996"]["result_scope"]),
                         ("rejected", "official", "application"))
        # Final counts are untouched, the groups' and the members' too.
        self.assertEqual({vote_id: (row["yes_count"], row["no_count"]) for vote_id, row in stored.items()}, {
            vote_id: (VOTES[vote_id]["total"]["yes"], VOTES[vote_id]["total"]["no"]) for vote_id in stored})
        conn = sqlite3.connect(self.database)
        try:
            fraction_counts = sorted(conn.execute(
                "SELECT yes_count, no_count, abstain_count, absent_count FROM vote_fractions WHERE vote_id = '906'"))
            member_votes = sorted(row[0] for row in conn.execute("SELECT vote FROM vote_members WHERE vote_id = '906'"))
        finally:
            conn.close()
        self.assertEqual(fraction_counts, sorted(
            (f["counts"]["yes"], f["counts"]["no"], f["counts"]["abstain"], f["counts"]["absent"]) for f in VOTES["906"]["fractions"]))
        self.assertEqual(member_votes, sorted(member["vote"] for member in VOTES["906"]["members"]))
        # The downloadable distribution carries the same values: the SQLite copy and the votes CSV.
        with contextlib.redirect_stderr(io.StringIO()):
            manifest = data_export.export_distribution_data(
                self.database, self.output_dir / "exports", readiness={"votes": "ready"},
                license_text="", commit="test",
            )
        generation = self.output_dir / "exports" / manifest["generation"]
        sqlite_gz = next(f["name"] for f in manifest["files"] if f["name"].endswith(".sqlite.gz"))
        unpacked = Path(self._tmp.name) / "distribution.sqlite"
        with gzip.open(generation / sqlite_gz, "rb") as source:
            unpacked.write_bytes(source.read())
        conn = sqlite3.connect(unpacked)
        try:
            distributed = {row[0]: row[1:] for row in conn.execute(f"SELECT id, {', '.join(FIELDS)} FROM votes")}
        finally:
            conn.close()
        csv_name = next(f["name"] for f in manifest["files"] if f["name"].startswith("votes-") and f["name"].endswith(".csv.gz"))
        with gzip.open(generation / csv_name, "rt", encoding="utf-8", newline="") as handle:
            exported = {row["id"]: row for row in csv.DictReader(handle)}
        for vote_id, row in stored.items():
            self.assertEqual(distributed[vote_id], tuple(row[field] for field in FIELDS), vote_id)
            for field in FIELDS:
                self.assertEqual(exported[vote_id][field], "" if row[field] is None else str(row[field]), (vote_id, field))
        # The dossier panels show the legend and the Antrag's outcome in every occurrence of an inverted vote only...
        page = (self.output_dir / "protocols" / "plenarprotokoll-20-157.html").read_text(encoding="utf-8")
        leads = re.findall(r'<p class="vote-lead">(.*?)</p>', page)
        for vote_id in ("906", "996", "1005"):
            counts = by_id[vote_id]["total"]
            lead = next(text for text in leads if f'{counts["yes"]} Ja, {counts["no"]} Nein' in text)
            self.assertIn("der Antrag wurde abgelehnt", lead, vote_id)
            self.assertIn("Empfehlung lautete, den Antrag abzulehnen", lead, vote_id)
            self.assertIn("Enthaltungen", lead, vote_id)
            self.assertEqual("aus den Stimmenzahlen berechnet" in lead, vote_id != "996", vote_id)
        inverted_occurrences = sum(len(copies) for vote_id, copies in saved.items() if by_id[vote_id]["inverted"])
        self.assertEqual(page.count(LEGEND), inverted_occurrences)
        self.assertEqual(page.count("Antrag: Abgelehnt"), inverted_occurrences)
        self.assertNotIn("Kein Ergebnis verfügbar", page)
        # 906's groups are told against the Antrag, with FDP's two Abweichler named.
        self.assertEqual(page.count(">gegen den Antrag<"), 2)
        self.assertIn("Kubicki", page)
        self.assertIn("Strack-Zimmermann", page)
        # ...and so do the archive rows, where a computed result stays marked.
        archive = _site_store_fixture.archive_page(_site_store_fixture.archive_rows(entries))

        def badge(vote_id: str) -> str:
            return archive_badge(archive, vote_id)

        self.assertEqual(badge("906"), "Antrag: Abgelehnt (berechnet)")
        self.assertEqual(badge("811"), "Antrag: Abgelehnt (berechnet)")
        self.assertEqual(badge("1005"), "Antrag: Abgelehnt (berechnet)")
        self.assertEqual(badge("996"), "Antrag: Abgelehnt")
        self.assertEqual(badge("810"), "Angenommen (berechnet)")
        self.assertEqual(badge("926"), "Abgelehnt (berechnet)")

    def test_the_archive_badge_reads_the_stored_listing_not_only_the_title(self) -> None:
        # stored_votes hands the archive what the panel has: a Beschlussempfehlung the title does not name.
        self.repersist()
        conn = sqlite3.connect(self.database)
        with conn:
            # As persist writes a vote with no inversion: the outcome is result_raw.
            conn.execute("UPDATE votes SET inverted = NULL, inversion_source = NULL, inversion_excerpt = NULL, "
                         "application_result = result_raw WHERE id = '906'")
        conn.close()
        self.assertIsNone(derive.abstimmungsgegenstand({"title": VOTES["906"]["title"]}))
        archive = _site_store_fixture.archive_page(build.votes_archive_rows(self.database))
        self.assertTrue(archive_badge(archive, "906").startswith("Beschlussempfehlung: Angenommen"))

    def test_a_second_repair_changes_nothing(self) -> None:
        self.repersist()
        first = {"saved": self.saved_votes(), "stored": self.stored_votes(), "report": self.report_path.read_bytes()}
        _, rebuilt = self.repersist()
        self.assertFalse(rebuilt.replaced)
        self.assertEqual({"saved": self.saved_votes(), "stored": self.stored_votes(), "report": self.report_path.read_bytes()}, first)

    def test_debate_url_replays_through_json_store_distribution_and_panels(self) -> None:
        report = self.legacy_report()
        url = "https://www.bundestag.de/dokumente/textarchiv/992936"
        report["agenda_items"][1]["votes"][0]["debate_url"] = url  # 811's copy under TOP 10; the replay keeps only it.
        report["api_records"]["sitting_votes"][0]["debate_url"] = url
        self.report_path.write_text(json.dumps(report), encoding="utf-8")
        self.test_a_legacy_report_the_store_the_export_and_the_panels_agree()
        self.assertEqual(self.stored_votes()["811"]["debate_url"], url)
        self.assertEqual(self.stored_votes()["996"]["debate_url"], url)
        self.assertTrue(all(copy_["debate_url"] == url for copy_ in self.saved_votes()["811"]))
        page = (self.output_dir / "protocols/plenarprotokoll-20-157.html").read_text()
        self.assertEqual(page.count("Bericht und Debatte beim Bundestag"), 2)  # 811 under TOP 10, 996 among the sitting votes
        self.assertEqual(page.count('class="vote-lead"'), sum(len(copies) for copies in self.saved_votes().values()))
        self.test_a_second_repair_changes_nothing()

    def test_a_fresh_absence_clears_cached_links_before_persistence(self) -> None:
        report = self.legacy_report()
        report["agenda_items"][0]["votes"][0]["debate_url"] = "https://www.bundestag.de/dokumente/textarchiv/992936"
        fresh = copy.deepcopy(report)
        fresh["agenda_items"][0]["votes"][0]["debate_url"] = None
        build.carry_forward_vote_provenance(fresh, report)
        self.report_path.write_text(json.dumps(fresh), encoding="utf-8")
        self.repersist()
        self.assertIsNone(self.stored_votes()["906"]["debate_url"])

    def test_a_report_without_cached_xml_keeps_what_the_announcement_gave_it(self) -> None:
        self.repersist()
        (self.output_dir / "data" / "xml" / "plenarprotokoll-20-157.xml").unlink()
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        report["validation_summary"] = {"speech_kinds_version": speech_kinds.VERSION, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}
        self.report_path.write_text(json.dumps(report), encoding="utf-8")
        before = self.stored_votes()
        self.repersist()
        self.assertEqual(self.stored_votes(), before)
        self.assertEqual(before["906"]["inversion_source"], "bundestag-protocol")

    def test_a_cached_xml_of_another_sitting_stops_the_repair_and_leaves_the_store_alone(self) -> None:
        self.repersist()
        stored = self.stored_votes()
        digest = hashlib.sha256(self.database.read_bytes()).hexdigest()
        saved = self.report_path.read_bytes()
        xml = self.output_dir / "data" / "xml" / "plenarprotokoll-20-157.xml"
        xml.write_text(PROTOCOL_XML.replace('sitzung-nr="157"', 'sitzung-nr="158"'), encoding="utf-8")
        with self.assertRaises(build.CachedReportError), contextlib.redirect_stderr(io.StringIO()):
            build.repersist_cached_reports(self.output_dir, self.database, build.load_cached_protocols(self.output_dir))
        self.assertEqual(hashlib.sha256(self.database.read_bytes()).hexdigest(), digest)
        self.assertEqual(self.stored_votes(), stored)
        self.assertEqual(self.report_path.read_bytes(), saved)


if __name__ == "__main__":
    unittest.main()
