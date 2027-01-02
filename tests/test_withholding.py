"""Withholding refused Reden (coverage gate PR 2, ADR 0005,
docs/plans/coverage-gate-pr2.md): a Rede the parser cannot read, or one on the
reviewed list, is held back with its reason and text, outside every count, and
the rest of the sitting is kept unchanged."""
import contextlib
import io
import json
import re
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _support
import _dossier_fixture
import build_site as build
import sitting_coverage
import data_export
import check_withhold_one
import persist_store as store
import publish_release as publish
import release_changes
from render.pages import dossier as dossier_page
import reviewed_units
import protocol_cut
import vote_links
import speech_kinds as sk
import validate_dip_protocol as dip

ASKER = '<p klasse="redner"><redner id="B"><name><nachname>Gast</nachname><fraktion>Grüne</fraktion></name></redner></p>'


def owner(rid, last="Haupt"):
    return f'<p klasse="redner"><redner id="{rid}-r"><name><nachname>{last}</nachname><fraktion>SPD</fraktion></name></redner></p>'


def rede(rid, last="Haupt", nested=""):
    return f'<rede id="{rid}">{owner(rid, last)}<p klasse="J">Rede von {last}.</p>{nested}</rede>'


GRANTED = ASKER + '<p>Herzlichen Dank, dass Sie die Frage zulassen. Ich wollte Sie fragen, ob das stimmt?</p>'
REFUSED = ASKER + '<p>Herzlichen Dank, dass Sie die Frage nicht zulassen. Eine Bemerkung</p>'


def sitting(*reden, number="7"):
    return (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="{number}"><sitzungsverlauf>'
            f'<tagesordnungspunkt top-id="T1"><p klasse="T_NaS">Beratung</p>{"".join(reden)}</tagesordnungspunkt>'
            '</sitzungsverlauf><anlagen/></dbtplenarprotokoll>')


def report(parsed, number="18/7"):
    return {"protocol": {"id": number, "dokumentnummer": number, "datum": "2015-04-23",
                         "reviewed_digest": parsed["reviewed_digest"]},
            "agenda_items": [dict(index=t["index"], **dip.xml_top_fields(t)) for t in parsed["agenda_items"]],
            "xml_contributions": parsed.get("sitting_contributions", []),
            "validation_summary": {**dip.contribution_summary(parsed["agenda_items"], parsed.get("sitting_contributions")),
                                   **dip.protocol_cut.cut_summary(parsed, [])}}


MINISTER = ('<p klasse="redner"><redner id="M"><name><vorname>Eva</vorname><nachname>Minister</nachname><rolle>'
            '<rolle_lang>Bundesministerin für Arbeit</rolle_lang><rolle_kurz>Bundesministerin</rolle_kurz></rolle></name></redner></p>')


def BEFRAGUNG(*reden):  # noqa: N802 - a sitting() whose TOP is a Befragung der Bundesregierung
    return sitting(*reden).replace('<p klasse="T_NaS">Beratung</p>', '<p klasse="T_NaS">Befragung der Bundesregierung</p>')


def resumed_with_an_unresolved_turn():
    """21/43 with a third speaker's remark left in ID214301700, the Rede resumed
    after a summons request (procedural, validate_dip_protocol pass 1)."""
    xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-43.xml").read_text(encoding="utf-8")
    start = xml.index('<rede id="ID214301700"')
    end = xml.index("</rede>", start)
    remark = ('<p klasse="redner"><redner id="99"><name><nachname>Dritter</nachname><fraktion>SPD</fraktion></name>'
              '</redner>Dritter (SPD):</p><p klasse="J_1">Eine Bemerkung.</p>')
    return xml[:end] + remark + xml[end:]


def by(rid, redner, last, nested=""):
    """A <rede> owned by Redner-ID ``redner`` (empty: a speaker with none)."""
    return rede(rid, last, nested).replace(f'id="{rid}-r"', f'id="{redner}"' if redner else "")


def entry(rid, redner="", sitting_number="18/7"):
    return {"sitting": sitting_number, "rede_id": rid, "redner_id": redner or f"{rid}-r", "kind": "withhold", "reason": "Test."}


class ParserTests(unittest.TestCase):
    # Value: protects=a located refusal withholds only its Rede; the others keep id, sequence and text;
    #   fails_when=the refusal still refuses the sitting, or a neighbour renumbers; why_new=no withholding before; seam=none
    def test_a_located_refusal_withholds_its_rede_and_keeps_the_rest(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei", REFUSED), rede("R3", "Drei", GRANTED)))
        top = parsed["agenda_items"][0]
        self.assertEqual([(s["rede_id"], s["sequence"]) for s in top["speeches"]], [("R1", 1), ("R3", 3)])
        [held] = top["withheld"]
        self.assertEqual((held["rede_id"], held["sequence"], held["reason"]), ("R2", 2, "refused_nested_contribution"))
        self.assertIn("unresolved nested contribution at R2 marker 2", held["reason_detail"])
        self.assertEqual(held["text"], "Rede von Zwei.")
        self.assertEqual(held["word_count"], 3)
        self.assertEqual([(t["marker"], t["speaker"]["last_name"]) for t in held["nested_turns"]], [(2, "Gast")])
        self.assertEqual(held["nested_word_count"], 10)
        self.assertEqual([c["rede_id"] for c in top["contributions"]], ["nested:R3:2"])
        self.assertEqual(parsed["agenda_items"][0]["speeches"][1]["text"], "Rede von Drei.")
        self.assertEqual(dip.contribution_summary(parsed["agenda_items"])["withheld_rede_count"], 1)
        self.assertEqual(dip.contribution_summary(parsed["agenda_items"])["withheld_word_count"], 3)

    # Value: protects=a withheld unit counts as a withheld Rede only where it would be stored as one (would_be speech
    #   or unreviewed), while completeness still counts every unit (owner decision 2026-12-14); fails_when=one count
    #   serves both, so a unit read as a Beitrag reads as a withheld Rede, or a sitting whose withheld units are all
    #   Beiträge reads complete; why_new=TODOS "Which withheld units count as withheld Reden outside erste-reden";
    #   seam=contribution_summary
    def test_the_summary_counts_withheld_units_and_withheld_reden_apart(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei"), rede("R3", "Drei")),
                                        reviewed=[entry("R2"), {**entry("R3"), "reads_as": "erwiderung"}])
        self.assertEqual([(w["rede_id"], w["would_be"]) for w in parsed["agenda_items"][0]["withheld"]],
                         [("R2", "speech"), ("R3", "beitrag")])
        summary = dip.contribution_summary(parsed["agenda_items"])
        self.assertEqual((summary["withheld_unit_count"], summary["withheld_rede_count"]), (2, 1))
        self.assertEqual(dip.WOULD_BE_REDE, ("speech", "unreviewed"))

    # Value: protects=the Dossier calls withheld units Reden exactly where they count as withheld Reden (would_be speech
    #   or unreviewed, owner decision 2026-12-14); fails_when=an undecided unit is called an Einheit while the counts take
    #   it for a Rede; why_new=the noun read "speech" alone; seam=withheld_noun
    def test_the_dossier_calls_withheld_units_reden_by_the_rede_rule(self):
        for values, noun in ((["speech", "unreviewed"], "Reden"), (["speech", "own_words"], "Einheiten"),
                             (["beitrag"], "Einheit"), (["unreviewed"], "Rede")):
            with self.subTest(values):
                self.assertEqual(dossier_page.withheld_noun([{"would_be": value} for value in values], len(values)), noun)

    # Value: protects=the refusal is caught by type, so a withheld Rede is never confused with a refused sitting;
    #   fails_when=LocatedRefusal is no ValueError, or a stale list entry passes for one; why_new=new type; seam=none
    def test_located_refusals_are_typed(self):
        self.assertTrue(issubclass(dip.LocatedRefusal, ValueError))
        self.assertFalse(issubclass(reviewed_units.ReviewedUnitsError, ValueError))
        self.assertTrue(issubclass(dip.UnreviewedUnitError, dip.LocatedRefusal))

    # Value: protects=a Rede withheld after it emitted nested units leaves none behind (commit on finish);
    #   fails_when=nested units or same-asker merges of the withheld Rede reach the TOP; why_new=new path; seam=none
    def test_a_withheld_rede_leaves_no_nested_unit_or_merge_diagnostic(self):
        nested = (GRANTED + owner("R2", "Zwei") + '<p>Antwort.</p>' + ASKER + '<p>Und noch eine Frage dazu?</p>'
                  + '<p klasse="redner"><redner id="C"><name><nachname>Andere</nachname><fraktion>FDP</fraktion></name></redner></p>'
                  '<p>Eine Bemerkung ohne Fragezeichen.</p>')
        good = dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei", GRANTED + owner("R2", "Zwei") + '<p>Antwort.</p>'
                                                                + ASKER + '<p>Und noch eine Frage dazu?</p>')))
        self.assertIn("merged_zwischenfrage", [d["treatment"] for d in good["agenda_items"][0]["xml_turn_diagnostics"]])
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei", nested)))
        top = parsed["agenda_items"][0]
        self.assertEqual([w["rede_id"] for w in top["withheld"]], ["R2"])
        self.assertEqual(top["contributions"], [])
        self.assertNotIn("merged_zwischenfrage", [d["treatment"] for d in top["xml_turn_diagnostics"]])

    # Value: protects=D4: a refused split part is withheld alone, the outer Rede stays stored (real 18/10 source);
    #   fails_when=the whole outer Rede is withheld or the part vanishes; why_new=new path; seam=none
    def test_a_refused_split_part_is_withheld_alone(self):
        parsed = dip.parse_protocol_xml((_support.ROOT / "tests/fixtures/withholding/18-10-top3.xml").read_text(encoding="utf-8"),
                                        reviewed=_support.NAME_ENTRIES_18_10_TOP3)
        top = parsed["agenda_items"][0]
        # N4 is Neu's Rede, which the source prints as <name> outside any <rede>;
        # M1 (Annen) and M6 (Beyer) are printed as speaker markers outside any <rede>.
        self.assertEqual([s["rede_id"] for s in top["speeches"]], ["M1", "N4", "M6", "ID1801002600"])
        [held] = top["withheld"]
        self.assertEqual((held["rede_id"], held["sequence"], held["reason"]), ("ID1801002600:2", 5, "refused_nested_contribution"))
        self.assertEqual((held["word_count"], held["nested_word_count"]), (608, 123))
        # The part is the main speaker's text after the split; the Kurzintervention inside it stays apart.
        self.assertEqual(held["speaker"]["last_name"], "Bartz")
        self.assertEqual([(t["marker"], t["speaker"]["last_name"]) for t in held["nested_turns"]], [(4, "Liebich")])

    # Value: protects=D7: text pass 1 gave to the previous Rede stays there when the resumed Rede is withheld, and
    #   text merged into a withheld Rede goes with it; fails_when=the moved words are lost or counted twice; why_new=new rule; seam=reviewed
    def test_moved_text_follows_the_d7_rule(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-43.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        top = next(t for t in base["agenda_items"] if any(d["treatment"] == "merged_rede" for d in t["xml_turn_diagnostics"]))
        original = next(s for s in top["speeches"] if s["rede_id"] == "ID214301600")
        resumed = dip.parse_protocol_xml(xml, reviewed=[entry("ID214301700", "", "21/43") | {"redner_id": self._owner(xml, "ID214301700")}])
        top_r = resumed["agenda_items"][top["index"] - 1]
        self.assertEqual(next(s for s in top_r["speeches"] if s["rede_id"] == "ID214301600")["text"], original["text"])
        [held] = top_r["withheld"]
        self.assertEqual((held["rede_id"], held["text"]), ("ID214301700", ""))
        self.assertNotIn(original["text"][-40:], " ".join(t["text"] for t in held["nested_turns"]))
        target = dip.parse_protocol_xml(xml, reviewed=[entry("ID214301600", "", "21/43") | {"redner_id": self._owner(xml, "ID214301600")}])
        [held] = target["agenda_items"][top["index"] - 1]["withheld"]
        self.assertEqual(held["text"], original["text"])

    # Value: protects=the Befragung's located refusal withholds its Rede too, by its own reason code;
    #   fails_when=the question-speaker site raises a plain ValueError again; why_new=only counted in source before; seam=none
    def test_an_unresolved_question_speaker_is_withheld(self):
        minister = ('<p klasse="redner"><redner id="M"><name><vorname>Eva</vorname><nachname>Minister</nachname><rolle>'
                    '<rolle_lang>Bundesministerin für Arbeit</rolle_lang><rolle_kurz>Bundesministerin</rolle_kurz></rolle></name></redner></p>')
        xml = sitting(f'<rede id="R1">{minister}<p>Einleitung.</p>'
                      '<p klasse="redner"><redner id="X"><name><nachname>Ohne</nachname></name></redner></p><p>Eine Frage?</p></rede>'
                      ).replace("<p klasse=\"T_NaS\">Beratung</p>", "<p klasse=\"T_NaS\">Befragung der Bundesregierung</p>")
        [held] = dip.parse_protocol_xml(xml, reviewed=[])["agenda_items"][0]["withheld"]
        self.assertEqual((held["rede_id"], held["reason"]), ("R1", "refused_nested_question_speaker"))
        self.assertIn("unresolved nested question-format speaker at R1 marker 2", held["reason_detail"])
        # The minister's opening report is a Rede, so the withheld unit would be one.
        self.assertEqual(held["would_be"], "speech")

    # Value: protects=each withheld unit records what it would be if accepted, the one input the cut rule reads to
    #   count it as a printed Rede, match it as a Rede zu Protokoll, or neither (TODOS cut-protocols item 15, R2, R3);
    #   fails_when=a would-be Beitrag, procedural step, or a unit nobody has reviewed is counted as a printed Rede and a
    #   cut file reads as whole, or a withheld Rede zu Protokoll is listed as unprinted, or a reviewed entry's reads_as
    #   is ignored for the parser's misreading; why_new=item 15, reads_as; seam=parser
    def test_a_withheld_unit_records_what_it_would_be(self):
        member_with_unresolved = (f'<rede id="R2">{owner("R2", "Frager")}<p>Eine Frage an die Ministerin?</p>'
                                  '<p klasse="redner"><redner id="X"><name><nachname>Ohne</nachname></name></redner></p>'
                                  '<p>Noch eine Frage?</p></rede>')
        presidium = ('<rede id="R2"><p klasse="redner"><redner id="P"><name><nachname>Bulmahn</nachname><rolle>'
                     '<rolle_lang>Vizepräsidentin</rolle_lang></rolle></name></redner></p><p>Abschied.</p></rede>')
        oath = f'<rede id="R2">{owner("R2", "Neu")}<p>Ich schwöre es, so wahr mir Gott helfe.</p></rede>'
        listed = {"sitting": "18/7", "rede_id": "R2", "redner_id": "R2-r", "kind": "zu_protokoll", "reason": "Test."}
        kurz = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        cases = {
            # (xml, reviewed entries, the withheld unit's reason, would_be, kind)
            "speech": (sitting(rede("R1"), rede("R2", "Zwei", REFUSED)), [], "refused_nested_contribution", "speech", None),
            "reviewed speech": (sitting(rede("R1"), rede("R2", "Zwei")), [entry("R2")], "reviewed", "speech", None),
            # A non-opening member's <rede> in a Befragung is a Frage, a Beitrag.
            "beitrag": (BEFRAGUNG(rede("R1", "Minister", "").replace(owner("R1", "Minister"), MINISTER),
                                  member_with_unresolved), [], "refused_nested_question_speaker", "beitrag", "befragung_frage"),
            "zu_protokoll": (sitting(rede("R1"), rede("R2", "Zwei", REFUSED)), [listed], "refused_nested_contribution",
                             "zu_protokoll", "zu_protokoll"),
            # The resumed Rede after a summons request (21/43 ID214301700) is procedural; another speaker's turn
            # left in it is withheld with it.
            "procedural": (resumed_with_an_unresolved_turn(), [], "refused_nested_contribution", "procedural", None),
            # ADR 0004: an unlisted presidium <rede> and an unlisted oath answer are undecided (R3).
            "unreviewed presidium": (sitting(rede("R1"), presidium), [], "unreviewed_presidium", "unreviewed",
                                     "unreviewed_presidium"),
            "unreviewed oath": (sitting(rede("R1"), oath), [], "unreviewed_presidium", "unreviewed", None),
            # A withhold entry decides that the unit is withheld, not what it would be (Codex, /ship 2026-11-28).
            "withheld presidium": (sitting(rede("R1"), presidium), [entry("R2", "P")], "reviewed", "unreviewed",
                                   "unreviewed_presidium"),
            "withheld oath": (sitting(rede("R1"), oath), [entry("R2")], "reviewed", "unreviewed", None),
            # Unless the entry states what the unit is (reads_as), where the label is the misreading it was filed
            # against: 18/158's Zwischenfragen and continuations printed as a <rede> of their own.
            "reviewed zwischenfrage": (sitting(rede("R1"), rede("R2", "Zwei")), [{**entry("R2"), "reads_as": "zwischenfrage"}],
                                       "reviewed", "beitrag", "zwischenfrage"),
            # The rest of R1's Rede, printed as a <rede> of its own: same Redner-ID (check_withheld_readings).
            "reviewed own words": (sitting(rede("R1"), by("R2", "R1-r", "Haupt")), [{**entry("R2", "R1-r"), "reads_as": "own_words"}],
                                   "reviewed", "own_words", None),
            # The other way: a <rede> the rules read as a Kurzintervention is a Rede after all.
            "reviewed rede": (kurz, [{**entry("ID216604700", "11004672", "21/66"), "reads_as": "rede"}], "reviewed", "speech", None),
        }
        for label, (xml, reviewed, reason, would_be, kind) in cases.items():
            with self.subTest(label):
                parsed = dip.parse_protocol_xml(xml, reviewed=reviewed)
                [held] = [w for top in parsed["agenda_items"] for w in top["withheld"]]
                self.assertEqual((held["reason"], held["would_be"], held["kind"]), (reason, would_be, kind))

    # Value: protects=a reading reaches the neighbouring labels: on the 21/66 fixture, reading the Kurzintervention
    #   ID216604700 as a Rede leaves ID216604800 a Rede, not an Erwiderung to it; fails_when=the reading is applied
    #   after classification (TODOS.md "reads_as: what the review of 2026-11-30 leaves open", item 1: erwiderung 1,
    #   printed_reden 5); why_new=item 1; seam=parser
    def test_a_rede_reading_reaches_the_neighbouring_labels(self):
        kurz = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        parsed = dip.parse_protocol_xml(kurz, reviewed=[{**entry("ID216604700", "11004672", "21/66"), "reads_as": "rede"}])
        self.assertEqual(dip.printed_kind_counts(parsed).get("erwiderung", 0), 0)
        self.assertEqual(protocol_cut.printed_reden(parsed), 6)
        self.assertIn("ID216604800", [s["rede_id"] for top in parsed["agenda_items"] for s in top["speeches"]])

    # Value: protects=a zwischenfrage or own_words reading is checked against the file, for a withhold and an erase entry
    #   alike: own_words needs the Rede before it in the TOP by the same speaker; zwischenfrage needs its first nested
    #   turn by the Redner of the Rede before it, or, with no nested turn, a Rede before it by another speaker; a speaker
    #   without identity matches no one and is told apart from no one; fails_when=a mistaken reading removes a Rede from printed_reden with nothing
    #   raised; why_new=TODOS.md "reads_as: what the review of 2026-11-30 leaves open" item 3, owner decision D2; seam=parser
    def test_a_reading_is_checked_against_the_file(self):
        answer = '<p klasse="redner"><redner id="A"><name><nachname>Eins</nachname><fraktion>SPD</fraktion></name></redner></p><p>Ja.</p>'
        other = '<p klasse="redner"><redner id="C"><name><nachname>Drei</nachname><fraktion>SPD</fraktion></name></redner></p><p>Ja.</p>'
        passes = {
            "own words after its speaker's Rede": (sitting(by("R1", "A", "Eins"), by("R2", "A", "Eins")), {"R2": ("A", "own_words")}),
            "own words after a withheld Zwischenfrage": (
                sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei"), by("R3", "A", "Eins")),
                {"R2": ("B", "zwischenfrage"), "R3": ("A", "own_words")}),
            "zwischenfrage answered by the Redner": (sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei", answer)),
                                                     {"R2": ("B", "zwischenfrage")}),
            "zwischenfrage after another speaker's Rede": (sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei")),
                                                           {"R2": ("B", "zwischenfrage")}),
            # Value: protects=a withheld unit that would be a Rede counts as the Rede before a reading; fails_when=reden
            #   is built from the stored speeches only (TODOS.md item 7); why_new=no case had a withheld Rede before the
            #   read unit; seam=none
            "own words after its speaker's withheld Rede": (sitting(by("R1", "A", "Eins"), by("R2", "A", "Eins")),
                                                            {"R1": ("A", "rede"), "R2": ("A", "own_words")}),
        }
        refuses = {
            "own words after another speaker's Rede": (sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei")),
                                                       {"R2": ("B", "own_words")}, "the Rede before it in this TOP is R1 by A"),
            # Value: protects=the Rede before a reading is the nearest one, not the first in the TOP; fails_when=before[-1]
            #   becomes before[0] (TODOS.md item 7); why_new=no case had two Reden before the read unit; seam=none;
            #   no_claim=withheld Reden in `reden` ("own words after its speaker's withheld Rede"), the `asked and` guard
            #   (test_a_nested_turn_without_identity_answers_no_one) and the reviewed_kind guard (test_erase)
            "own words after its speaker's Rede and another's": (
                sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei"), by("R3", "A", "Eins")),
                {"R3": ("A", "own_words")}, "the Rede before it in this TOP is R2 by B"),
            "own words first in its TOP": (sitting(by("R1", "A", "Eins")), {"R1": ("A", "own_words")}, "no Rede comes before it"),
            "zwischenfrage answered by another speaker": (sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei", other)),
                                                          {"R2": ("B", "zwischenfrage")}, "its first nested turn is by C"),
            "zwischenfrage after its own speaker's Rede": (sitting(by("R1", "A", "Eins"), by("R2", "A", "Eins")),
                                                           {"R2": ("A", "zwischenfrage")}, "the Rede before it in this TOP is R1 by A"),
            "zwischenfrage first in its TOP": (sitting(by("R1", "A", "Eins")), {"R1": ("A", "zwischenfrage")},
                                               "no Rede comes before it"),
            "own words between speakers without identity": (sitting(by("R1", "", "Eins"), by("R2", "", "Eins")),
                                                            {"R2": ("", "own_words")}, "the Rede before it in this TOP is R1 by \\(none\\)"),
            # Value: protects=a zwischenfrage without nested turns needs both identities present and different (D-5,
            #   identity only); fails_when=a missing identity counts as "another speaker" and the reading passes whoever
            #   spoke (TODOS.md item 5: a withhold probe moved printed_reden 2 -> 1); why_new=no case had a speaker
            #   without identity on either side of a zwischenfrage; seam=parser
            "zwischenfrage after a Rede without identity": (sitting(by("R1", "", "Eins"), by("R2", "B", "Zwei")),
                                                            {"R2": ("B", "zwischenfrage")},
                                                            "the Rede before it in this TOP is R1 by \\(none\\)"),
            "zwischenfrage without identity after another's Rede": (sitting(by("R1", "A", "Eins"), by("R2", "", "Zwei")),
                                                                    {"R2": ("", "zwischenfrage")},
                                                                    "its own speaker is \\(none\\)"),
        }
        reason = "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 2026-001"
        for kind in ("withhold", "erase"):
            def entries(readings):
                return [{**entry(rid, redner or "0"), "kind": kind, "reads_as": reading,
                         **({"reason": reason, "redner_id": redner} if kind == "erase" else {})}
                        for rid, (redner, reading) in readings.items()]
            for label, (xml, readings) in passes.items():
                with self.subTest(kind=kind, case=label):
                    parsed = dip.parse_protocol_xml(xml, reviewed=entries(readings))
                    held = {w["rede_id"]: w["would_be"] for w in parsed["agenda_items"][0]["withheld"]}
                    self.assertEqual(held, {rid: dip.WITHHOLD_READING[reading][0] for rid, (_, reading) in readings.items()})
            for label, (xml, readings, message) in refuses.items():
                if kind == "withhold" and not all(redner for redner, _ in readings.values()):
                    continue  # a withhold entry names a Redner-ID; only an erase entry names a speaker without one
                with self.subTest(kind=kind, case=label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                    dip.parse_protocol_xml(xml, reviewed=entries(readings))

    # Value: protects=a zwischenfrage's first nested turn by a speaker without identity answers no one, even after a
    #   Rede by a speaker without identity; fails_when=`asked and` is dropped and "" == "" passes (TODOS.md item 7);
    #   why_new=no XML reaches it: speech_segments makes no nested segment for a <redner> without an id, so the records
    #   are built by hand (decision D4, 2026-12-08); the guard still holds if the parser ever emits such a turn; seam=none
    def test_a_nested_turn_without_identity_answers_no_one(self):
        nobody = {"xml_redner_id": None, "dip_person_id": None}
        speeches = [{"sequence": 1, "rede_id": "R1", "speaker": nobody}]
        withheld = [{"sequence": 2, "rede_id": "R2", "speaker": {"xml_redner_id": "B"}, "would_be": "beitrag",
                     "nested_turns": [{"speaker": nobody}]}]
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "its first nested turn is by \\(none\\)"):
            dip.check_withheld_readings("18/7", speeches, withheld, {"R2": "zwischenfrage"})

    # Value: protects=would_be names only a status from the closed set the readers know (speech, beitrag, zu_protokoll,
    #   procedural, unreviewed); a label kind with no status row refuses, as the emit path does;
    #   fails_when=an unknown label kind passes through as a would_be no reader counts; why_new=reads_as, wave 2; seam=none
    def test_would_be_refuses_a_kind_with_no_status(self):
        self.assertEqual(dip.would_be(sk.RedeLabel(None), False), "speech")
        self.assertEqual(dip.would_be(sk.RedeLabel(sk.KURZINTERVENTION, "R1"), False), "beitrag")
        self.assertEqual(dip.would_be(sk.RedeLabel(sk.ZU_PROTOKOLL), False), "zu_protokoll")
        self.assertEqual(dip.would_be(sk.RedeLabel(None), True), "procedural")
        self.assertEqual(dip.would_be(sk.RedeLabel(sk.UNREVIEWED_PRESIDIUM), False, dip.UnreviewedUnitError("x", rede_id="R1")),
                         "unreviewed")
        with self.assertRaisesRegex(dip.ReconciliationError, "18/7 R1 became zwischenfrage, which has no status"):
            dip.would_be(sk.RedeLabel(sk.ZWISCHENFRAGE), False, unit="18/7 R1")

    # Value: protects=WOULD_BE_VALUES is exactly the closed set a withheld unit's would_be can take, the vocabulary the
    #   store column, the data dictionary and erste-reden's filter read; fails_when=a REDE_STATUS row, a procedural or
    #   unreviewed unit or a withhold reading yields a value the tuple lacks, or the tuple names one no path yields;
    #   why_new=withheld_units.would_be (schema 19); seam=none
    def test_would_be_values_are_every_would_be_and_nothing_else(self):
        produced = {dip.would_be(sk.RedeLabel(kind), False) for kind in sk.REDE_STATUS}
        produced |= {dip.would_be(sk.RedeLabel(None), True),
                     dip.would_be(sk.RedeLabel(sk.UNREVIEWED_PRESIDIUM), False, dip.UnreviewedUnitError("x", rede_id="R1"))}
        produced |= {value for value, _kind in dip.WITHHOLD_READING.values()}
        self.assertEqual(set(dip.WOULD_BE_VALUES), produced)
        self.assertEqual(len(dip.WOULD_BE_VALUES), len(produced))
        self.assertEqual(set(dip.WOULD_BE_VALUES),
                         {"speech", "beitrag", "zu_protokoll", "procedural", "unreviewed", "own_words"})

    # Value: protects=Codex's scenario for item 15: in a Befragung, a member's question withheld for an unresolved
    #   speaker is a Beitrag, so the file prints one Rede, not two; withheld_unit_count still counts it (completeness),
    #   withheld_rede_count does not (owner decision 2026-12-14);
    #   fails_when=the withheld question counts as a printed Rede and a cut file reads whole; why_new=item 15; seam=parser
    def test_a_withheld_befragung_question_is_no_printed_rede(self):
        member_with_unresolved = (f'<rede id="R2">{owner("R2", "Frager")}<p>Eine Frage an die Ministerin?</p>'
                                  '<p klasse="redner"><redner id="X"><name><nachname>Ohne</nachname></name></redner></p>'
                                  '<p>Noch eine Frage?</p></rede>')
        parsed = dip.parse_protocol_xml(BEFRAGUNG(f'<rede id="R1">{MINISTER}<p>Einleitung.</p></rede>',
                                                  member_with_unresolved), reviewed=[])
        top = parsed["agenda_items"][0]
        self.assertEqual(([s["rede_id"] for s in top["speeches"]], [w["rede_id"] for w in top["withheld"]]), (["R1"], ["R2"]))
        self.assertEqual(protocol_cut.cut_summary(parsed, [])["printed_reden"], 1)
        summary = dip.contribution_summary(parsed["agenda_items"])
        self.assertEqual((summary["withheld_unit_count"], summary["withheld_rede_count"]), (1, 0))

    # Value: protects=a withheld Rede reconciles as withheld, and a Rede left with no status still refuses the sitting;
    #   fails_when=withholding skips record_status or the reconciliation stops checking; why_new=PR 1 had no withheld status; seam=none
    def test_a_withheld_rede_reconciles_and_a_missing_status_still_refuses(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei", REFUSED)), reviewed=[])
        self.assertEqual([w["rede_id"] for w in parsed["agenda_items"][0]["withheld"]], ["R2"])
        with self.assertRaisesRegex(dip.ReconciliationError, "R2 \\(TOP T1\\) has no status"):
            dip.reconcile_reden("18/7", {"R1": "TOP T1", "R2": "TOP T1"}, {"R1": "speech"}, set())
        dip.reconcile_reden("18/7", {"R1": "TOP T1", "R2": "TOP T1"}, {"R1": "speech", "R2": sk.WITHHELD_STATUS}, set())

    # Value: protects=re-reading a cached report from its XML withholds exactly what a fresh build withholds (the list is a
    #   repository file); fails_when=the offline replay drops xml_withheld or the digest; why_new=new report fields; seam=none
    def test_replay_equals_fresh(self):
        xml = sitting(rede("R1"), rede("R2", "Zwei", REFUSED))
        fresh = report(dip.parse_protocol_xml(xml, reviewed=[entry("R1")]))
        cached = report(dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei")), reviewed=[]))
        dip.reparse_report_xml(cached, dip.parse_protocol_xml(xml, reviewed=[entry("R1")]))
        self.assertEqual(cached["agenda_items"][0]["xml_withheld"], fresh["agenda_items"][0]["xml_withheld"])
        self.assertEqual(cached["protocol"]["reviewed_digest"], fresh["protocol"]["reviewed_digest"])
        self.assertEqual(cached["validation_summary"]["withheld_rede_count"], 2)

    @staticmethod
    def _owner(xml, rid):
        rede_element = next(r for r in dip.ET.fromstring(xml).iter("rede") if r.get("id") == rid)
        return dip.derive.first_redner_id(rede_element.find("./p[@klasse='redner']/redner").get("id"))


class ReviewedListTests(unittest.TestCase):
    def setUp(self):
        # The shipped list, not the empty one _support installs for synthetic XML.
        reviewed_units.use(None)
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)

    # Value: protects=a listed unit is withheld with reason reviewed, even when it parses; fails_when=the list is ignored; why_new=new list; seam=reviewed
    def test_a_listed_rede_is_withheld(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), rede("R2", "Zwei")), reviewed=[entry("R1")])
        top = parsed["agenda_items"][0]
        self.assertEqual([s["rede_id"] for s in top["speeches"]], ["R2"])
        self.assertEqual([(w["rede_id"], w["reason"], w["reason_detail"]) for w in top["withheld"]], [("R1", "reviewed", "Test.")])
        self.assertEqual(parsed["reviewed_digest"], reviewed_units.digest([entry("R1")]))

    # Value: protects=a stale or misapplied entry stops the run with the entry named, never a silent no-op;
    #   fails_when=an unmatched id, a wrong owner or an annex id is skipped, or a reads_as silently decides a presidium,
    #   oath, procedural or Befragung question-format unit; why_new=new list, reads_as; seam=reviewed
    def test_a_stale_or_misapplied_entry_refuses(self):
        annex = ('<anlage><anlagen-text anlagen-typ="Zu Protokoll gegebene Reden">'
                 f'{rede("A1", "Schrift")}</anlagen-text></anlage>')
        presidium = ('<rede id="R2"><p klasse="redner"><redner id="P"><name><nachname>Bulmahn</nachname><rolle>'
                     '<rolle_lang>Vizepräsidentin</rolle_lang></rolle></name></redner></p><p>Abschied.</p></rede>')
        oath = f'<rede id="R2">{owner("R2", "Neu")}<p>Ich schwöre es, so wahr mir Gott helfe.</p></rede>'
        resumed = resumed_with_an_unresolved_turn()
        question = BEFRAGUNG(f'<rede id="R1">{MINISTER}<p>Einleitung.</p></rede>', rede("R2", "Frager"))
        presidium_kind = "a presidium unit's kind comes from a presidium entry"
        cases = {"missing": (sitting(rede("R1")), [entry("R9")], "R9, which names no Rede"),
                 "owner": (sitting(rede("R1")), [entry("R1", "OTHER")], "names Redner-ID OTHER"),
                 "annex": (sitting(rede("R1")).replace("<anlagen/>", f"<anlagen>{annex}</anlagen>"), [entry("A1")], "annex Rede"),
                 # reads_as says what a member's unit is; it decides no presidium, oath or procedural unit
                 # (ADR 0004), and no kind a Befragung's question format decides.
                 "reading on a presidium unit": (sitting(rede("R1"), presidium), [{**entry("R2", "P"), "reads_as": "rede"}],
                                                 presidium_kind),
                 # A presidium <rede> a presidium entry has reviewed keeps that entry's kind (TODOS.md
                 # "reads_as can override a reviewed presidium kind"); only a handed list holds both entries.
                 "reading on a reviewed Ansprache": (
                     sitting(rede("R1"), presidium),
                     [{**entry("R2", "P"), "kind": "ansprache"}, {**entry("R2", "P"), "reads_as": "rede"}], presidium_kind),
                 "reading on an oath": (sitting(rede("R1"), oath), [{**entry("R2"), "reads_as": "rede"}], presidium_kind),
                 "reading on a procedural unit": (
                     resumed, [{**entry("ID214301700", ParserTests._owner(resumed, "ID214301700"), "21/43"), "reads_as": "rede"}],
                     presidium_kind),
                 "reading in a Befragung": (question, [{**entry("R2"), "reads_as": "rede"}],
                                            "a Befragung's question format decides its kinds")}
        for label, (xml, entries, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                dip.parse_protocol_xml(xml, reviewed=entries)
        # An Erklärung is no question-format kind, so a Befragung leaves it to the entry.
        parsed = dip.parse_protocol_xml(question, reviewed=[{**entry("R2"), "reads_as": "erklaerung"}])
        [held] = parsed["agenda_items"][0]["withheld"]
        self.assertEqual((held["would_be"], held["kind"]), ("beitrag", "erklaerung"))

    # Value: protects=a handed entry without redner_id stops the run as the reviewed list's own refusal, naming the
    #   entry; fails_when=it raises a bare KeyError, with or without reads_as; why_new=a handed list skips
    #   reviewed_units._check; seam=parser
    def test_a_handed_entry_without_redner_id_is_refused(self):
        bare = {"sitting": "18/7", "rede_id": "R1", "kind": "withhold", "reason": "Test."}
        cases = {"withhold": (bare, "18/7 withhold R1 has no redner_id"),
                 "withhold with reads_as": ({**bare, "reads_as": "rede"}, "18/7 withhold R1 has no redner_id"),
                 "erase": ({**bare, "kind": "erase"}, "18/7 erase R1 has no redner_id")}
        for label, (handed, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                dip.parse_protocol_xml(sitting(rede("R1")), reviewed=[handed])

    # Value: protects=a handed list is one sitting's entries: an entry of another sitting stops the run, naming both
    #   sittings; fails_when=it is applied to the unit with the same rede_id; why_new=parse_protocol_xml keys a handed
    #   list on rede_id alone; seam=parser
    def test_a_handed_entry_of_another_sitting_is_refused(self):
        other = entry("R1", sitting_number="18/8")
        cases = {"withhold": (other, "18/7 withhold R1 is an entry of sitting 18/8"),
                 "erase": ({**other, "kind": "erase"}, "18/7 erase R1 is an entry of sitting 18/8")}
        for label, (handed, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                dip.parse_protocol_xml(sitting(rede("R1")), reviewed=[handed])

    # Value: protects=a reading whose unit changed hands stops the run on the owner mismatch, naming the entry's
    #   Redner-ID, not on whichever reading guard the unit would trip first; fails_when=mark_read_units marks the unit
    #   before the owner is checked and the run stops on the presidium guard; why_new=TODOS.md "reads_as: what the review
    #   of 2026-11-30 leaves open" item 9c; seam=parser
    def test_a_stale_reading_stops_on_the_owner_mismatch(self):
        presidium = ('<rede id="R2"><p klasse="redner"><redner id="P"><name><nachname>Bulmahn</nachname><rolle>'
                     '<rolle_lang>Vizepräsidentin</rolle_lang></rolle></name></redner></p><p>Abschied.</p></rede>')
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "18/7 R2 names Redner-ID OTHER"):
            dip.parse_protocol_xml(sitting(rede("R1"), presidium), reviewed=[{**entry("R2", "OTHER"), "reads_as": "rede"}])

    # Value: protects=a reading on 21/43 ID214301700 (Brandner's summons request) meets the summons recognition: it is
    #   refused as a presidium unit's, so Frömming's continuation (4,525 chars, 1,327 without it) stays attached, and a
    #   withhold entry without a reading leaves it attached too; fails_when=the reading counts as a label, the request
    #   goes unrecognised and the reading is accepted (zwischenfrage) or refused by the wrong check (own_words), and
    #   ID214301600 drops to 1,327 chars; why_new=TODOS.md "reads_as: what the review of 2026-11-30 leaves open" item 9b;
    #   seam=parser
    def test_a_reading_on_the_summons_request_is_refused_and_leaves_the_continuation_attached(self):
        resumed = resumed_with_an_unresolved_turn()
        owner_id = ParserTests._owner(resumed, "ID214301700")

        def frömming(reviewed):
            parsed = dip.parse_protocol_xml(resumed, reviewed=reviewed)
            [speech] = [s for top in parsed["agenda_items"] for s in top["speeches"] if s["rede_id"] == "ID214301600"]
            return speech["char_count"]
        self.assertEqual(frömming([]), 4525)
        self.assertEqual(frömming([entry("ID214301700", owner_id, "21/43")]), 4525)
        for reading in ("zwischenfrage", "own_words"):
            with self.subTest(reading), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                                               "a presidium unit's kind comes from a presidium entry"):
                dip.parse_protocol_xml(resumed, reviewed=[{**entry("ID214301700", owner_id, "21/43"), "reads_as": reading}])

    # Value: protects=a list handed to parse_protocol_xml skips reviewed_units._check, so a bad reading on a withhold or
    #   erase entry there stops the run as the file's would, naming the entry; fails_when=it dies with a bare KeyError or
    #   TypeError, or an empty reading falls back to the label silently; why_new=TODOS.md "reads_as: what the review of
    #   2026-11-30 leaves open" item 4; seam=parser
    def test_a_handed_list_with_a_bad_reading_refuses(self):
        xml = sitting(rede("R1"), rede("R2", "Zwei"))
        erase = {"sitting": "18/7", "rede_id": "R2", "redner_id": "R2-r", "kind": "erase",
                 "reason": "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 2026-001"}
        for base in (entry("R2"), erase):
            for reading in ("gastrede", ["rede"], ""):
                with self.subTest(kind=base["kind"], reading=reading), self.assertRaisesRegex(
                        reviewed_units.ReviewedUnitsError, "18/7 R2: reads_as .* is not one of erklaerung"):
                    dip.parse_protocol_xml(xml, reviewed=[{**base, "reads_as": reading}])

    # Value: protects=a list handed to parse_protocol_xml with an erase and a withhold entry for one unit stops the run on
    #   that pair, as reviewed_units._check does for a file, whichever of the two carries reads_as; fails_when=the pair
    #   reaches the emit loop and stops on the unmatched-entry message, the erase branch having skipped the withhold
    #   entry and the reading guards on the way; why_new=TODOS.md "reads_as: what the review of 2026-11-30 leaves open"
    #   item 9d; seam=parser
    def test_a_handed_list_with_an_erase_and_a_withhold_entry_for_one_unit_refuses(self):
        xml = sitting(rede("R1"), rede("R2", "Zwei"))
        erase = {"sitting": "18/7", "rede_id": "R2", "redner_id": "R2-r", "kind": "erase",
                 "reason": "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 2026-001"}
        reading = {"reads_as": "zwischenfrage"}
        pairs = {"reading on the withhold entry": [{**entry("R2"), **reading}, erase],
                 "reading on the erase entry": [entry("R2"), {**erase, **reading}],
                 "no reading": [entry("R2"), erase]}
        for label, reviewed in pairs.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                                             "18/7 R2 has both erase and withhold entries.*"
                                                             "reads_as, and its turns where it has them, onto it"):
                dip.parse_protocol_xml(xml, reviewed=reviewed)

    # Value: protects=a malformed list stops the run before any sitting; fails_when=a shape slips through; why_new=new file; seam=path
    def test_a_malformed_list_refuses_whole(self):
        good = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "x"}
        bad = {"not an object": [], "extra key": {"entries": [], "x": 1}, "missing field": {"entries": [{**good, "reason": None}]},
               "unknown kind": {"entries": [{**good, "kind": "gastrede"}]}, "bad sitting": {"entries": [{**good, "sitting": "18-7"}]},
               "bad id": {"entries": [{**good, "rede_id": "R 1"}]}, "twice": {"entries": [good, good]},
               "unknown reading": {"entries": [{**good, "reads_as": "gastrede"}]},
               "reading not a string": {"entries": [{**good, "reads_as": ["rede"]}]},
               "reading on another kind": {"entries": [{**good, "kind": "procedural", "reads_as": "rede"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            for label, payload in bad.items():
                path = Path(tmp) / f"{label}.json"
                path.write_text(json.dumps(payload), encoding="utf-8")
                with self.subTest(label), self.assertRaises(reviewed_units.ReviewedUnitsError):
                    reviewed_units.load(path)
            path = Path(tmp) / "unknown reading.json"
            with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "own_words, rede, zu_protokoll, zwischenfrage"):
                reviewed_units.load(path)

    # Value: protects=a withhold entry may state what the unit is (reads_as) or leave the parser's label to stand, since
    #   check_withhold_one builds entries without it; fails_when=either shape is refused; why_new=reads_as; seam=path
    def test_a_withhold_entry_loads_with_or_without_its_reading(self):
        plain = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "x"}
        read = {**plain, "rede_id": "R2", "reads_as": "zwischenfrage"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "list.json"
            path.write_text(json.dumps({"entries": [plain, read]}), encoding="utf-8")
            self.assertEqual(reviewed_units.load(path), {"18/7": [plain, read]})

    # Value: protects=a withhold entry's reading is refused on an annex block's key at the file check, as an erase
    #   entry's is (one read-key rule for both); fails_when=A2 with reads_as passes the check and refuses only at parse
    #   as an unmatched entry; why_new=TODOS.md "reads_as" item 8 (the ship review's adversarial pass, 2026-12-08);
    #   seam=reviewed
    def test_a_withhold_reading_on_an_annex_block_is_refused_at_the_check(self):
        plain = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "x"}
        for key in ("A2", "A1:2"):
            with self.subTest(key), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "names an annex block"):
                reviewed_units._check({"entries": [{**plain, "rede_id": key, "reads_as": "rede"}]}, Path("list.json"))
        for key in ("ABC1", "A12x", "R1:2"):
            with self.subTest(key):
                reviewed_units._check({"entries": [{**plain, "rede_id": key, "reads_as": "rede"}]}, Path("list.json"))
        reviewed_units._check({"entries": [{**plain, "rede_id": "A2"}]}, Path("list.json"))

    # Value: protects=a missing reviewed list stops the run instead of releasing every reviewed Rede (P3c); fails_when=load reads FileNotFoundError as no entries; why_new=red team at PR 2's ship; seam=path
    def test_a_missing_list_is_refused_and_an_empty_one_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "is missing; it is checked in, restore it"):
                reviewed_units.load(Path(tmp) / "absent.json")
            empty = Path(tmp) / "empty.json"
            empty.write_text('{"entries": []}', encoding="utf-8")
            self.assertEqual(reviewed_units.load(empty), {})

    # Value: protects=the 86 shipped exclusion reasons load through the real loader, every one with a known code;
    #   fails_when=the file drifts from the loader's shape and the owner's store refuses on its next run; why_new=W5; seam=none
    def test_the_shipped_exclusion_record_loads(self):
        record = _support.ROOT / "docs/plans/coverage-gate-pr2/coverage-exclusions.json"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "data").mkdir()
            (Path(tmp) / "data" / sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME).write_bytes(record.read_bytes())
            entries = build.load_coverage_exclusions(Path(tmp))
        self.assertEqual(len(entries), 86)
        by_reason = {}
        for row in entries:
            by_reason.setdefault(row["reason"], []).append(row["document_number"])
        self.assertEqual(by_reason["source_defect"], ["18/20"])
        self.assertEqual(sorted(by_reason["awaiting_rule"]), ["18/62", "18/90"])  # the ten ADR 0004 sittings parse since v0.40.0.0
        self.assertEqual(len(by_reason["awaiting_acquisition"]), 83)
        self.assertIn("19/36", by_reason["awaiting_acquisition"])

    # Value: protects=the committed list loads and each N7 and N8 entry names its sitting's real unit (W8);
    #   fails_when=an entry is malformed or its owner drifts; why_new=new entries; seam=none
    def test_the_committed_list_is_well_formed(self):
        entries = reviewed_units.load(_support.ROOT / "scripts/reviewed_units.json")
        withhold = {number: [e for e in units if e["kind"] == reviewed_units.WITHHOLD] for number, units in entries.items()}
        self.assertEqual(sorted(number for number, units in withhold.items() if units),
                         ["18/127", "18/158", "18/159", "18/160", "18/83", "19/18", "19/25", "21/106"])
        # 18/29's entry became an erklaerung on 2026-11-23, 18/2's Reden are split since 2026-12-31 (ADR 0002).
        self.assertEqual(sum(len(v) for v in withhold.values()), 22)
        # N8 (the review of the restored sittings, 2026-11-15): 18/158's Zwischenfragen printed as their own <rede>,
        # and the two Redner continuations printed after them; 19/18's unsplit Dröge Rede. 2026-12-09 (TODOS
        # "reads_as" item 2): nine more swaps, an asker's Zwischenfrage withheld by refusal as its own unit with the
        # Redner's answer and the rest of the Rede nested in it (21/106's split off by split_nested_reden, not the XML).
        self.assertEqual(sorted(e["rede_id"] for e in withhold["18/158"]),
                         ["ID1815821700", "ID1815821800", "ID1815822100", "ID1815822200", "ID1815824500",
                          "ID1815826800", "ID1815828300", "ID1815828500", "ID1815828700",
                          "ID1815830200", "ID1815831300", "ID1815832200", "ID1815832700"])
        self.assertEqual([(e["rede_id"], e["redner_id"]) for e in withhold["19/18"]],
                         [("ID191802600", "11003753"), ("ID191806600", "11004263")])
        swaps = {("18/127", "ID1812705000", "11004409"), ("18/158", "ID1815826800", "11004080"),
                 ("18/158", "ID1815828300", "11004093"), ("18/158", "ID1815828500", "11004439"),
                 ("18/158", "ID1815828700", "11003764"), ("18/159", "ID1815914100", "11004091"),
                 ("18/160", "ID1816000400", "11003763"), ("19/18", "ID191806600", "11004263"),
                 ("21/106", "ID2110609100:4", "11005448")}
        listed = {(number, e["rede_id"], e["redner_id"]): e for number, units in withhold.items() for e in units}
        self.assertLessEqual(swaps, set(listed))
        for key in swaps:
            self.assertEqual(listed[key]["reads_as"], "zwischenfrage", key)
            self.assertTrue(listed[key]["reason"].startswith("Swap:"), key)
        # Each states the reading it was reviewed for: the three that hold whole Reden of their owner are Reden;
        # 18/158's and 19/25's Zwischenfragen printed as a <rede> are Zwischenfragen, and 18/158's two continuations
        # are the rest of a stored Rede (TODOS "A unit withheld by the reviewed list keeps the parser's reading").
        readings = {}
        for units in withhold.values():
            for unit in units:
                readings.setdefault(unit["reads_as"], []).append(unit["rede_id"])
        self.assertEqual({reading: len(ids) for reading, ids in readings.items()}, {"rede": 3, "zwischenfrage": 17, "own_words": 2})
        self.assertEqual(sorted(readings["own_words"]), ["ID1815821800", "ID1815822200"])
        # Generated by /gstack-ship test coverage audit, 2026-12-14.
        # Value: protects=the three shipped turn readings (owner decision 2026-12-14) that make 18/83 and 19/18 print
        #   52 and 57 Reden and clear 18/83's Kind warning; fails_when=an edit drops
        #   or changes a turns reading, e.g. by following the erase/withhold conflict message that omits turns (TODOS
        #   "Withheld Reden and nested readings" item 10); why_new=item 12: deleting turns left the suite green;
        #   seam=none; no_claim=that each reading fits its sitting's XML (only turn_readings on the real XML checks that)
        self.assertEqual({(number, e["rede_id"]): e["turns"] for number, units in withhold.items() for e in units
                          if reviewed_units.TURNS in e},
                         {("18/83", "ID1808301300:3"): {"2": "rede"},
                          ("18/83", "ID1808302100:2:2:2"): {"3": "zwischenfrage", "6": "zwischenfrage",
                                                            "8": "kurzintervention", "9": "erwiderung"},
                          ("19/18", "ID191802600"): {"3": "zwischenfrage", "6": "zwischenfrage", "8": "rede",
                                                     "9": "own_words", "10": "own_words", "11": "own_words"}})

    # Value: protects=the digest names a sitting's entries regardless of order, and changes with any field;
    #   fails_when=reordering or rewording leaves the store stale silently; why_new=R3; seam=none
    def test_the_digest_is_order_free_and_field_sensitive(self):
        a, b = entry("R1"), entry("R2")
        self.assertEqual(reviewed_units.digest([a, b]), reviewed_units.digest([b, a]))
        self.assertNotEqual(reviewed_units.digest([a]), reviewed_units.digest([{**a, "reason": "Anders."}]))
        self.assertNotEqual(reviewed_units.digest([]), reviewed_units.digest([a]))


    # Value: protects=R3 offline: a cached report parsed under other reviewed entries than the file holds for its sitting is re-read from XML, one under the current entries is not;
    #   fails_when=unparsed_reports ignores reviewed_digest (a list edit leaves a published Rede counted) or flags every report; why_new=test_a_changed_reviewed_list covers the store, not the cache; seam=none
    def test_a_cached_report_under_other_reviewed_entries_is_reread(self):
        def cached(number, digest, version=sk.VERSION):
            return {"report": {"protocol": {"dokumentnummer": number, "reviewed_digest": digest}, "validation_summary": {"speech_kinds_version": version, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": build.dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}}}
        listed, unlisted = "18/2", "18/9"
        fresh = [cached(listed, reviewed_units.sitting_digest(listed)), cached(unlisted, reviewed_units.digest([]))]
        self.assertEqual(build.unparsed_reports(fresh), [])
        stale = [cached(listed, reviewed_units.digest([])), cached(unlisted, reviewed_units.digest([entry("R1")])),
                 cached(unlisted, reviewed_units.digest([]), version=sk.VERSION - 1)]
        self.assertEqual(build.unparsed_reports(stale), stale)


    # Value: protects=a report without reviewed_digest is stale, not current (P3b), and every stale report says which input made it so (P3a); fails_when=unparsed_reports reads an absent digest as fresh, or the refusal blames the speech rule for a reviewed-list change; why_new=Codex and the adversarial pass at PR 2's ship; seam=stale_causes
    def test_stale_reports_name_their_cause_and_an_absent_digest_is_stale(self):
        def cached(number, digest="absent", version=sk.VERSION):
            protocol = {"dokumentnummer": number, "xml_url": f"https://example.test/{number}.xml"}
            if digest != "absent":
                protocol["reviewed_digest"] = digest
            return {"report": {"protocol": protocol, "validation_summary": {"speech_kinds_version": version, "vote_inputs_version": vote_links.INPUTS_VERSION, "heading_paragraphs_version": build.dip.HEADING_PARAGRAPHS_VERSION, "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None}}}

        no_digest, other_list = cached("18/7"), cached("18/2", reviewed_units.digest([]))
        old_rule, both = cached("18/5", reviewed_units.digest([]), sk.VERSION - 1), cached("18/9", version=sk.VERSION - 1)  # pregate-literal: VERSION=9 a sitting number (18/9), not the speech rule
        self.assertEqual(build.stale_causes(no_digest["report"]), ("reviewed",))
        self.assertEqual(build.stale_causes(other_list["report"]), ("reviewed",))
        self.assertEqual(build.stale_causes(old_rule["report"]), ("rule",))
        self.assertEqual(build.stale_causes(both["report"]), ("rule", "reviewed"))
        self.assertEqual(build.unparsed_reports([no_digest]), [no_digest])
        with self.assertRaises(build.CachedReportError) as caught:
            build.require_parsed_reports([no_digest, other_list])
        message = str(caught.exception)
        self.assertIn("2 were parsed under other entries of scripts/reviewed_units.json than it holds now (18/2, 18/7)", message)
        self.assertNotIn("speech-counting rule", message)
        with self.assertRaises(build.CachedReportError) as caught:
            build.require_parsed_reports([old_rule, both])
        message = str(caught.exception)
        self.assertIn(f"2 predate the current speech-counting rule ({sk.VERSION}) (18/5, 18/9)", message)  # pregate-literal: VERSION=9 a sitting number (18/9), not the speech rule
        self.assertIn("1 were parsed under other entries of scripts/reviewed_units.json than it holds now (18/9)", message)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(build.warn_unparsed_reports([no_digest, old_rule, cached("18/13", reviewed_units.digest([]))]), 2)
        self.assertIn("2 of 3 cached reports", stderr.getvalue())
        self.assertIn("1 predate the current speech-counting rule", stderr.getvalue())
        self.assertIn("1 were parsed under other entries of scripts/reviewed_units.json", stderr.getvalue())

    # Value: protects=the committed demo fixture carries the reviewed digest the parse gives 21/84, so it is not stale under P3b and drifts loudly; fails_when=extract_demo_fixture drops the key or the list changes for 21/84 without a regenerated fixture; why_new=P3b; seam=none
    def test_the_demo_fixture_carries_the_reviewed_digest_of_its_sitting(self):
        fixture = json.loads((_support.FIXTURES / "demo-report-21-84.json").read_text(encoding="utf-8"))
        self.assertEqual(fixture["protocol"]["reviewed_digest"], _support.shipped_digest("21/84"))


THIRD = '<p klasse="redner"><redner id="C"><name><nachname>Dritt</nachname><fraktion>FDP</fraktion></name></redner></p>'


def nested_unit(rid="R2"):
    """A unit whose markers are 1 its Redner (Zwei), 2 Gast, 3 Zwei, 4 Dritt, 5 Zwei: two nested turns (2, 4) and
    two own markers after its opening (3, 5)."""
    return rede(rid, "Zwei", ASKER + '<p>Eine ganze Rede von Gast.</p>' + owner(rid, "Zwei") + '<p>Weiter.</p>'
                + THIRD + '<p>Kurz dazu.</p>' + owner(rid, "Zwei") + '<p>Meine Antwort.</p>')


def read_turns(turns, rid="R2"):
    return {**entry(rid), "reads_as": "rede", "turns": turns}


class NestedTurnReadingTests(unittest.TestCase):
    """A reading per nested turn on a withhold entry (owner decision 2026-12-14, TODOS.md "A withheld unit's nested
    Reden and Beiträge count nowhere")."""

    # Value: protects=a nested whole Rede counts as a withheld Rede and as a printed Rede, a nested Beitrag and a Beitrag
    #   in the unit's own text that the entry names count as printed Beiträge; fails_when=a turn's reading is dropped
    #   on the way to the report, or an own marker's reading is lost; why_new=nested turns counted nowhere; seam=parser
    def test_a_turn_reading_counts_the_turn_as_what_it_is(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()),
                                        reviewed=[read_turns({"2": "rede", "4": "kurzintervention", "5": "erwiderung"})])
        [held] = parsed["agenda_items"][0]["withheld"]
        self.assertEqual([(t["marker"], t["would_be"], t["kind"]) for t in held["nested_turns"]],
                         [(2, "speech", None), (4, "beitrag", "kurzintervention")])
        self.assertEqual(held["own_turns"], [{"marker": 5, "would_be": "beitrag", "kind": "erwiderung"}])
        summary = dip.contribution_summary(parsed["agenda_items"])
        self.assertEqual((summary["withheld_unit_count"], summary["withheld_rede_count"]), (1, 2))
        self.assertEqual(protocol_cut.printed_reden(parsed), 3)
        self.assertEqual(dip.printed_kind_counts(parsed), {"kurzintervention": 1, "erwiderung": 1})
        # Without a turn reading the turns count nowhere, as before.
        plain = dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()), reviewed=[{**entry("R2"), "reads_as": "rede"}])
        [held] = plain["agenda_items"][0]["withheld"]
        self.assertEqual([(t["would_be"], t["kind"]) for t in held["nested_turns"]], [(None, None), (None, None)])
        self.assertEqual(held["own_turns"], [])
        self.assertEqual((protocol_cut.printed_reden(plain), dip.printed_kind_counts(plain)), (2, {}))
        self.assertEqual(dip.contribution_summary(plain["agenda_items"])["withheld_rede_count"], 1)

    # Value: protects=the Dossier counts and names a nested Rede the entry reads, as the gap note and DATA.md count it
    #   (18/83 ID1808301300:3: one unit, two Reden); fails_when=the line counts units only and says "(1 Rede)" while the sitting
    #   withholds two; why_new=fresh-eyes review of /land, 2026-12-14; seam=top_withheld
    def test_the_dossier_names_a_nested_rede_as_a_withheld_rede(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()),
                                        reviewed=[read_turns({"2": "rede", "4": "kurzintervention", "5": "erwiderung"})])
        line = re.sub(r"<[^>]+>", "", dossier_page.top_withheld(dip.xml_top_fields(parsed["agenda_items"][0]), {"id": "18/7"}))
        self.assertRegex(line, r"^Zurückgehalten, nicht mitgezählt \(2 Reden\): Zwei \(SPD\): auf der geprüften Liste; "
                               r"Gast \([^)]+\): ganze Rede in dieser Einheit\. ")
        self.assertIn("Text und Grund in withheld_units, die ganzen Reden anderer Redner darin in withheld_turns.", line)
        # The Kurzintervention read in the unit is no Rede and is not listed; without readings the line is as before.
        self.assertNotIn("Dritt", line)
        plain = dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()), reviewed=[{**entry("R2"), "reads_as": "rede"}])
        line = re.sub(r"<[^>]+>", "", dossier_page.top_withheld(dip.xml_top_fields(plain["agenda_items"][0]), {"id": "18/7"}))
        self.assertEqual(line, "Zurückgehalten, nicht mitgezählt (1 Rede): Zwei (SPD): auf der geprüften Liste. "
                               "Text und Grund in withheld_units.")
        # A TOP that also withholds a Beitrag counts its units and the nested Reden apart (19/18: three units, one of
        # them a Beitrag, and Dröge's Rede nested in Ernst's): a nested Rede is no unit of its own.
        speaker = {"display_name": "Gast", "fraktion": "Grüne"}
        mixed = {"xml_withheld": [
            {"reason": "reviewed", "rede_id": "R2", "would_be": "speech", "speaker": {"display_name": "Zwei", "fraktion": "SPD"},
             "nested_turns": [{"marker": 2, "would_be": "speech", "speaker": speaker}]},
            {"reason": "reviewed", "rede_id": "R3", "would_be": "beitrag", "speaker": speaker}]}
        line = re.sub(r"<[^>]+>", "", dossier_page.top_withheld(mixed, {"id": "18/7"}))
        self.assertIn("Zurückgehalten, nicht mitgezählt (2 Einheiten und 1 ganze Rede darin): ", line)

    # Value: protects=the rest of a nested Rede after the chair's remark counts as that Rede, not as a second one
    #   (19/18 Dröge); fails_when=own_words on a turn counts as a Rede, or is accepted after another speaker's Rede;
    #   why_new=nested turns counted nowhere; seam=parser
    def test_a_turn_read_as_own_words_goes_on_with_its_speakers_rede(self):
        twice = rede("R2", "Zwei", ASKER + '<p>Eine ganze Rede.</p>' + ASKER + '<p>Noch ein Satz.</p>')
        parsed = dip.parse_protocol_xml(sitting(rede("R1"), twice), reviewed=[read_turns({"2": "rede", "3": "own_words"})])
        [held] = parsed["agenda_items"][0]["withheld"]
        self.assertEqual([(t["marker"], t["would_be"]) for t in held["nested_turns"]], [(2, "speech"), (3, "own_words")])
        self.assertEqual(dip.contribution_summary(parsed["agenda_items"])["withheld_rede_count"], 2)
        self.assertEqual(protocol_cut.printed_reden(parsed), 3)
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                    "18/7 R2: turn 4 is read as own_words, but the Rede before it in the unit is not Dritt's"):
            dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()), reviewed=[read_turns({"2": "rede", "4": "own_words"})])

    # Value: protects=a turn reading that does not fit the unit stops the run with the entry named; fails_when=an unread
    #   nested turn, a marker the unit lacks, the unit's opening, an own marker read as no Beitrag, or a malformed reading
    #   in a handed list passes silently; why_new=turn readings are new; seam=parser
    def test_a_turn_reading_that_does_not_fit_the_unit_refuses(self):
        xml = sitting(rede("R1"), nested_unit())
        cases = {
            "unread turn": ({"2": "rede"}, "turn 4 \\(Dritt\\) has no reading"),
            "no such marker": ({"2": "rede", "4": "kurzintervention", "9": "erwiderung"}, "marker 9 is no turn of this unit"),
            "the opening": ({"1": "erwiderung", "2": "rede", "4": "kurzintervention"}, "marker 1 opens the unit"),
            "own marker as a rede": ({"2": "rede", "4": "kurzintervention", "3": "rede"},
                                     "marker 3 is the unit's own Redner's; only a Beitrag kind"),
            "own marker as a zwischenfrage": ({"2": "rede", "4": "kurzintervention", "3": "zwischenfrage"},
                                              "marker 3 is the unit's own Redner's; only a Beitrag kind"),
            "unknown reading": ({"2": "gastrede", "4": "kurzintervention"}, "turns: 'gastrede' is not one of"),
            "not an object": (["rede"], "turns must be an object"),
            "empty": ({}, "turns must be an object"),
            "bad marker": ({"02": "rede"}, "turns: marker '02' is not"),
        }
        for label, (turns, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, f"18/7 R2: {message}"):
                dip.parse_protocol_xml(xml, reviewed=[read_turns(turns)])

    # Value: protects=each nested turn's reading reaches the store (withheld_turns.would_be), NULL where no entry reads it;
    #   fails_when=persist drops the reading, so erste-reden never sees a nested Rede; why_new=turn readings are new;
    #   seam=persist_report
    def test_a_turn_reading_is_stored(self):
        for reviewed, expected in (([read_turns({"2": "rede", "4": "kurzintervention", "5": "erwiderung"})],
                                    [(2, "speech"), (4, "beitrag")]),
                                   ([{**entry("R2"), "reads_as": "rede"}], [(2, None), (4, None)])):
            with self.subTest(expected), tempfile.TemporaryDirectory() as tmp:
                conn = store.connect(Path(tmp) / "store.sqlite")
                try:
                    store.persist_report(conn, report(dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()),
                                                                             reviewed=reviewed)))
                    self.assertEqual([tuple(row) for row in conn.execute("SELECT marker, would_be FROM withheld_turns ORDER BY marker")],
                                     expected)
                    with self.assertRaises(sqlite3.IntegrityError):
                        conn.execute("UPDATE withheld_turns SET would_be = 'rede'")
                finally:
                    conn.close()

    # Generated by /gstack-ship test coverage audit, 2026-12-14.
    # Value: protects=an erase entry with reads_as and turns stands in for the withhold entry it replaces (D1): the erased
    #   record keeps every turn reading, so the nested Rede still counts as withheld and printed; turns without reads_as
    #   is refused, from the file and from a handed list; fails_when=the erase path stops passing the entry to
    #   turn_readings, so erasing such a unit drops the nested Rede (a false debut returns), or
    #   _check_erase refuses or ignores turns; why_new=TODOS "Withheld Reden and nested readings" item 12 (an erase entry
    #   with turns end to end); seam=none; no_claim=persist and erste-reden of an erased unit (synthetic XML, parser only)
    def test_an_erase_entry_keeps_its_turn_readings(self):
        turns = {"2": "rede", "4": "kurzintervention", "5": "erwiderung"}
        erase = {"sitting": "18/7", "rede_id": "R2", "redner_id": "R2-r", "kind": "erase",
                 "reason": "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 2026-001", "reads_as": "rede", "turns": turns}
        xml = sitting(rede("R1"), nested_unit())
        withheld = dip.parse_protocol_xml(xml, reviewed=[read_turns(turns)])
        erased = dip.parse_protocol_xml(xml, reviewed=[erase])
        [held], [gone] = withheld["agenda_items"][0]["withheld"], erased["agenda_items"][0]["withheld"]
        self.assertEqual((gone["reason"], gone["would_be"], gone["text"]), ("erased", "speech", None))
        self.assertEqual([(t["marker"], t["would_be"], t["kind"]) for t in gone["nested_turns"]],
                         [(t["marker"], t["would_be"], t["kind"]) for t in held["nested_turns"]])
        self.assertEqual([(t["marker"], t["would_be"]) for t in gone["nested_turns"]], [(2, "speech"), (4, "beitrag")])
        self.assertEqual(gone["own_turns"], held["own_turns"])
        summary = dip.contribution_summary(erased["agenda_items"])
        self.assertEqual((summary["withheld_unit_count"], summary["withheld_rede_count"]), (1, 2))
        self.assertEqual((protocol_cut.printed_reden(erased), dip.printed_kind_counts(erased)),
                         (protocol_cut.printed_reden(withheld), dip.printed_kind_counts(withheld)))
        # The file check wants a real Redner-ID (the synthetic XML's "R2-r" is none); it checks shape, not the unit.
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        filed = {**erase, "redner_id": "11003790"}
        reviewed_units.use([filed])
        self.assertEqual(reviewed_units.for_sitting("18/7")[0]["turns"], turns)
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "must have exactly the keys"):
            reviewed_units.use([{key: value for key, value in filed.items() if key != "reads_as"}])
        # A handed list skips the file check, so the parser refuses turns without reads_as on either kind of entry.
        for unread in ({key: value for key, value in erase.items() if key != "reads_as"}, {**entry("R2"), "turns": turns}):
            with self.subTest(unread["kind"]), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                                                      "18/7 R2: turns stands only beside reads_as"):
                dip.parse_protocol_xml(xml, reviewed=[unread])

    # Value: protects=the list file accepts turns on a withhold entry and refuses a malformed one before any sitting;
    #   fails_when=turns is refused as an extra key, or a bad shape loads; why_new=turn readings are new; seam=path
    def test_the_list_checks_turn_readings(self):
        plain = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "x"}
        good = {**plain, "reads_as": "rede", "turns": {"2": "rede", "4": "own_words"}}
        self.assertEqual(reviewed_units._check({"entries": [good]}, Path("list.json")), {"18/7": [good]})
        for label, bad in {"unknown reading": {**good, "turns": {"2": "gastrede"}},
                           "not an object": {**good, "turns": "2 rede"}, "empty": {**good, "turns": {}},
                           "bad marker": {**good, "turns": {"x": "rede"}},
                           "on another kind": {**plain, "kind": "procedural", "turns": {"2": "rede"}},
                           "on an annex block": {**good, "rede_id": "A2"}}.items():
            with self.subTest(label), self.assertRaises(reviewed_units.ReviewedUnitsError):
                reviewed_units._check({"entries": [bad]}, Path("list.json"))

    # Value: protects=TODOS "Withheld Reden and nested readings" items 9 and 16: a marker key past 4 digits, one with a
    #   non-ASCII digit, and a zu_protokoll reading are refused on a withhold and an erase entry, and a long marker
    #   reaches the parser as ReviewedUnitsError, not the ValueError int() raises (which --repersist reports as corrupt
    #   XML); fails_when=TURN_MARKER_RE takes any length or \d, or turns accepts zu_protokoll, or reads_as stops
    #   accepting it; why_new=the cap and TURN_READINGS are new; seam=list file + parser;
    #   no_claim=that a Rede zu Protokoll nested in a withheld unit would be printed by the cut check
    def test_turn_marker_and_reading_limits(self):
        plain = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "x"}
        erased = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "erase",
                  "reason": "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 2026-001"}
        for kind, base in {"withhold": plain, "erase": erased}.items():
            good = {**base, "reads_as": "rede", "turns": {"2": "rede"}}
            reviewed_units._check({"entries": [good]}, Path("list.json"))
            for label, turns, message in (("5,000 digits", {"1" * 5000: "rede"}, "at most 4 digits"),
                                          ("5 digits", {"12345": "rede"}, "at most 4 digits"),
                                          ("non-ASCII digit", {"1\u0663": "rede"}, "not a marker number"),
                                          ("zu_protokoll", {"2": "zu_protokoll"}, "zu_protokoll")):
                with self.subTest(kind=kind, case=label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message) as raised:
                    reviewed_units._check({"entries": [{**good, "turns": turns}]}, Path("list.json"))
                self.assertLess(len(str(raised.exception)), 300)
            self.assertEqual(reviewed_units._check({"entries": [{**good, "reads_as": "zu_protokoll"}]}, Path("list.json")),
                             {"18/7": [{**good, "reads_as": "zu_protokoll"}]})
        long_marker = {**entry("R2"), "reads_as": "rede", "turns": {"1" * 5000: "rede"}}
        with self.assertRaises(reviewed_units.ReviewedUnitsError):
            dip.parse_protocol_xml(sitting(rede("R1"), nested_unit()), reviewed=[long_marker])

    # Value: protects=TODOS "Withheld Reden and nested readings" item 15: a key written twice anywhere in the list file
    #   (turns, an entry, the top level) stops the load naming the key, instead of the last one silently winning;
    #   fails_when=json.loads keeps the last of two equal keys; why_new=no object_pairs_hook; seam=path
    def test_a_key_written_twice_in_the_list_file_is_refused(self):
        entry_text = ('{"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "x", '
                      '"reads_as": "rede", "turns": %s}')
        cases = {"marker twice": ('{"entries": [' + entry_text % '{"3": "rede", "3": "zwischenfrage"}' + ']}', "'3'"),
                 "entry key twice": ('{"entries": [' + (entry_text % '{"3": "rede"}')[:-1] + ', "reason": "y"}]}', "'reason'"),
                 "entries twice": ('{"entries": [], "entries": []}', "'entries'")}
        with tempfile.TemporaryDirectory() as tmp:
            for label, (text, key) in cases.items():
                path = Path(tmp) / f"{label.replace(' ', '-')}.json"
                path.write_text(text, encoding="utf-8")
                with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, f"{path.name}.*{key}"):
                    reviewed_units.load(path)


class StoreTests(unittest.TestCase):
    def setUp(self):
        reviewed_units.use(None)
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)

    def persisted(self, xml, reviewed=None, number="18/7"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "store.sqlite"
        conn = store.connect(path)
        self.addCleanup(conn.close)
        store.persist_report(conn, report(dip.parse_protocol_xml(xml, reviewed=reviewed), number))
        return conn

    # Value: protects=a withheld Rede is stored with its turns, bound to no person, outside speeches and contributions;
    #   fails_when=it reaches a count, binds an MP, or its turns are lost; why_new=D2/R2 tables; seam=none
    def test_a_withheld_rede_is_stored_apart_and_bound_to_no_person(self):
        conn = self.persisted(sitting(rede("R1"), rede("R2", "Zwei", REFUSED), rede("R3", "Drei")), reviewed=[])
        self.assertEqual([tuple(r) for r in conn.execute("SELECT rede_id, sequence FROM speeches ORDER BY sequence")], [("R1", 1), ("R3", 3)])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM contributions").fetchone()[0], 0)
        row = conn.execute("SELECT rede_id, sequence, reason, xml_redner_id, speaker_name, fraktion, word_count, nested_word_count, text "
                           "FROM withheld_units").fetchone()
        self.assertEqual(tuple(row), ("R2", 2, "refused_nested_contribution", "R2-r", "Zwei", "SPD", 3, 10, "Rede von Zwei."))
        self.assertEqual([tuple(r) for r in conn.execute("SELECT marker, xml_redner_id, speaker_name, word_count FROM withheld_turns")],
                         [(2, "B", "Gast", 10)])
        # Two stored Reden bind two people; the withheld Rede and its turn bind none.
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM person_bindings").fetchone()[0], 2)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM person_bindings WHERE id LIKE 'withheld%'").fetchone()[0], 0)

    # Value: protects=each withheld unit stores what it would be if accepted, as its report record says, so erste-reden can
    #   tell a withheld Rede from a withheld Beitrag; fails_when=persist drops would_be or stores the parser's label where a
    #   reviewed entry's reads_as says otherwise; why_new=schema 19; seam=store
    def test_a_withheld_unit_stores_what_it_would_be(self):
        xml = sitting(rede("R1"), rede("R2", "Zwei", REFUSED), rede("R3", "Drei"))
        parsed = dip.parse_protocol_xml(xml, reviewed=[{**entry("R3"), "reads_as": "zwischenfrage"}])
        records = {w["rede_id"]: w["would_be"] for top in parsed["agenda_items"] for w in top["withheld"]}
        self.assertEqual(records, {"R2": "speech", "R3": "beitrag"})
        conn = self.persisted(xml, reviewed=[{**entry("R3"), "reads_as": "zwischenfrage"}])
        self.assertEqual(dict(conn.execute("SELECT rede_id, would_be FROM withheld_units")), records)

    # Value: protects=R3: a store persisted under other reviewed entries than the file holds is refused downstream;
    #   fails_when=a list edit leaves a published Rede counted; why_new=R3; seam=none
    def test_a_changed_reviewed_list_makes_the_store_stale(self):
        conn = self.persisted(sitting(rede("R1")), reviewed=[], number="18/2")
        with self.assertRaisesRegex(RuntimeError, "18/2 predate the current scripts/reviewed_units.json"):
            store.require_current_speech_rules(conn)
        conn.execute("UPDATE speech_rule_inputs SET reviewed_digest = ?", (reviewed_units.sitting_digest("18/2"),))
        store.require_current_speech_rules(conn)

    # Value: protects=a schema 19 store (withheld_turns without would_be) is refused with the repersist instruction, so
    #   erste-reden never reads a store that cannot hold a nested Rede; fails_when=require_current_schema stops checking
    #   the column; why_new=schema 20 (turn readings); seam=require_current_schema
    def test_a_schema_19_store_without_turn_readings_is_refused(self):
        conn = self.persisted(sitting(rede("R1")), reviewed=[])
        store.require_current_schema(conn)
        conn.execute("ALTER TABLE withheld_turns DROP COLUMN would_be")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            store.require_current_schema(conn)

    # Value: protects=a schema 11 store (speech_rule_inputs without reviewed_digest) is refused with the repersist instruction, never stamped 12 with no withheld Reden;  # pregate-literal: SCHEMA_VERSION=12 the schema that added reviewed_digest, on purpose
    #   fails_when=require_current_schema stops checking reviewed_digest; why_new=schema 12 is new; seam=none
    def test_a_schema_11_store_without_reviewed_digest_is_refused(self):
        conn = self.persisted(sitting(rede("R1")), reviewed=[])
        store.require_current_schema(conn)
        conn.execute("ALTER TABLE speech_rule_inputs DROP COLUMN reviewed_digest")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            store.require_current_schema(conn)

    # Value: protects=N9: a withheld Rede counts against the Zusammenschluss its stored neighbours count under, told apart by
    #   the Sitzung (WP 20 Gruppe Die Linke); fails_when=the coverage share reads the printed name alone and finds no stored
    #   words; why_new=codex review of PR 2; seam=none
    def test_withheld_coverage_names_the_zusammenschluss_by_the_sitzung(self):
        xml = (sitting(rede("R1"), rede("R2", "Zwei", REFUSED)).replace('wahlperiode="18"', 'wahlperiode="20"')
               .replace("<fraktion>SPD</fraktion>", "<fraktion>DIE LINKE</fraktion>"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        filed = report(dip.parse_protocol_xml(xml, reviewed=[]), "20/200")
        filed["protocol"]["datum"] = "2024-11-01"
        store.persist_report(conn, filed)
        self.assertEqual(conn.execute("SELECT fraktion FROM speeches").fetchone()[0], "Gruppe Die Linke")
        [row] = data_export._withheld_coverage(conn)["by_fraktion"]
        self.assertEqual((row["fraktion"], row["words_withheld"], row["words_stored"], row["share"]), ("Gruppe Die Linke", 3, 3, 0.5))

    # Value: protects=N9 counts a withheld unit as a withheld Rede only where it would be stored as one (speech,
    #   unreviewed), and its words where they are words of a Rede the share's denominator (speeches) also counts:
    #   speech, unreviewed and own_words (the rest of a Rede counted where it begins); the manifest still lists every
    #   unit (owner decision 2026-12-14); fails_when=a Beitrag, a procedural unit or a Rede zu Protokoll (stored in
    #   contributions, not speeches) counts as a withheld Rede or adds words; why_new=TODOS "Which withheld units count
    #   as withheld Reden outside erste-reden"; seam=_withheld_coverage
    def test_withheld_coverage_counts_only_the_units_that_would_be_reden(self):
        units = {"R2": "speech", "R3": "unreviewed", "R4": "own_words", "R5": "zu_protokoll", "R6": "beitrag",
                 "R7": "procedural"}
        xml = sitting(rede("R1"), *(rede(rid, f"Name{rid}") for rid in units))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        store.persist_report(conn, report(dip.parse_protocol_xml(xml, reviewed=[entry(rid) for rid in units])))
        conn.executemany("UPDATE withheld_units SET would_be = ? WHERE rede_id = ?", [(v, k) for k, v in units.items()])
        coverage = data_export._withheld_coverage(conn)
        [year] = coverage["by_year"]
        # Each unit holds three words ("Rede von NameR2."); R1 is the stored Rede.
        self.assertEqual((year["reden_stored"], year["words_stored"], year["reden_withheld"], year["words_withheld"]),
                         (1, 3, 2, 9))
        self.assertEqual([(r["fraktion"], r["reden_withheld"], r["words_withheld"]) for r in coverage["by_fraktion"]],
                         [("SPD", 2, 9)])
        self.assertEqual([(r["document_number"], r["reden_withheld"], r["words_withheld"]) for r in coverage["by_sitting"]],
                         [("18/7", 2, 9)])
        self.assertEqual(coverage["unit_count"], 6)
        self.assertEqual([unit["rede_id"] for unit in coverage["units"]], list(units))

    # Value: protects=a whole Rede of another speaker nested in a withheld unit, which its entry reads as one, counts in
    #   N9 as a withheld Rede of its own Fraktion with its words, and so does the rest of it (own_words); a nested Beitrag
    #   does not (owner decision 2026-12-14); fails_when=the codebook and the Daten page count fewer withheld Reden than
    #   the report and the gap note; why_new=turn readings; seam=_withheld_coverage
    def test_withheld_coverage_counts_a_nested_rede(self):
        unit = rede("R2", "Zwei", ASKER + '<p>Eine ganze Rede von Gast.</p>' + THIRD + '<p>Kurz dazu.</p>' + ASKER
                    + '<p>Und noch etwas.</p>')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        reviewed = [read_turns({"2": "rede", "3": "kurzintervention", "4": "own_words"})]
        store.persist_report(conn, report(dip.parse_protocol_xml(sitting(rede("R1"), unit), reviewed=reviewed)))
        coverage = data_export._withheld_coverage(conn)
        [year] = coverage["by_year"]
        # R2's own words (3) and Gast's two turns (5 + 3); Dritt's Kurzintervention (2) is no Rede.
        self.assertEqual((year["reden_withheld"], year["words_withheld"]), (2, 11))
        self.assertEqual([(r["fraktion"], r["reden_withheld"], r["words_withheld"]) for r in coverage["by_fraktion"]],
                         [("BÜNDNIS 90/DIE GRÜNEN", 1, 8), ("SPD", 1, 3)])
        self.assertEqual([(r["reden_withheld"], r["words_withheld"]) for r in coverage["by_sitting"]], [(2, 11)])
        self.assertEqual(coverage["unit_count"], 1)

    # Value: protects=D5: the run summary names every withheld Rede the new store adds, and the ones it releases;
    #   fails_when=a new withheld Rede passes silently; why_new=D5; seam=none
    def test_the_run_summary_lists_newly_withheld_reden(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "old.sqlite", Path(tmp) / "new.sqlite"
            for path, xml in ((old, sitting(rede("R1"), rede("R2", "Zwei"))), (new, sitting(rede("R1"), rede("R2", "Zwei", REFUSED)))):
                conn = store.connect(path)
                store.persist_report(conn, report(dip.parse_protocol_xml(xml, reviewed=[])))
                conn.close()
            lines = build.newly_withheld_lines(old, new)
            self.assertIn("[summary] 1 newly withheld unit(s)", lines[0])
            self.assertIn("18/7 R2, Zwei (SPD): refused_nested_contribution", lines[1])
            released = build.newly_withheld_lines(new, old)
            self.assertIn("[summary] 1 unit(s) no longer in withheld_units", released[0])
            self.assertIn("18/7 R2, Zwei (SPD): was refused_nested_contribution: ", released[1])
            self.assertNotIn("--confirm-withheld", "\n".join(released))
            self.assertEqual(build.newly_withheld_lines(Path(tmp) / "missing.sqlite", old), [])

    # Value: protects=TODOS (k): the run summary gives each released Rede the speaker, reason and detail it had, and,
    #   when one was erased, says that a release may need --confirm-withheld; fails_when=an operator who lifts an
    #   erasure learns of the cap only when publish refuses; why_new=the test above releases no erased Rede; seam=none
    def test_the_run_summary_names_why_a_released_rede_was_withheld(self):
        import test_erase as te
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "old.sqlite", Path(tmp) / "new.sqlite"
            for path, xml, entries in ((old, sitting(rede("R1"), rede("R2", "Zwei", REFUSED)), [te.erase("R1", "R1-r")]),
                                       (new, sitting(rede("R1"), rede("R2", "Zwei")), [])):
                conn = store.connect(path)
                store.persist_report(conn, report(dip.parse_protocol_xml(xml, reviewed=entries)))
                conn.close()
            header, erased, refused, cap = build.newly_withheld_lines(old, new)
            self.assertEqual(header, "[summary] 2 unit(s) no longer in withheld_units:")
            self.assertEqual(erased, f"  18/7 R1, Haupt (SPD): was erased: {te.REASON}")
            self.assertIn("18/7 R2, Zwei (SPD): was refused_nested_contribution: ", refused)
            # Only the erased R1 counts toward the cap (TODOS (q): one closing line, not a promise per section).
            self.assertTrue(cap.startswith("[summary] 1 of these counts toward the withheld cap"), cap)
            self.assertIn("--confirm-withheld", cap)


def persisted_store(path, xml, entries, number):
    """A build store at ``path`` holding the one sitting ``xml`` parsed under ``entries``."""
    import test_erase as te
    conn = store.connect(path)
    store.persist_report(conn, te.report(dip.parse_protocol_xml(xml, reviewed=entries), number))
    conn.commit()
    conn.close()
    return path


class RunSummaryErasureTests(unittest.TestCase):
    """The run summary reads both withheld stores and the reason changes (ADR 0007, TODOS (p), (q))."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def stores(self, xml, number, **entries):
        return {name: persisted_store(self.dir / f"{name}.sqlite", xml, listed, number) for name, listed in entries.items()}

    # Value: protects=TODOS (p): the run summary names an added and a released erased Beitrag and a key whose reason
    #   turned to or from erased, the units CHANGES.md lists and publish counts toward the cap; fails_when=one or two such
    #   units reach a release with no line on stderr, since publish asks only above the cap; why_new=the summary read
    #   withheld_units keys only; seam=build summary
    def test_the_run_summary_names_erased_beitraege_and_reason_changes(self):
        import test_erase as te
        xml = te.mixed_sitting()
        paths = self.stores(xml, "18/30", plain=[te.GUEST], withheld=[te.GUEST, te.withhold("ID1", "11000001", "18/30")],
                            mixed=te.mixed_entries(xml))
        added = build.newly_withheld_lines(paths["plain"], paths["mixed"])
        self.assertIn("[summary] 2 newly erased Beiträge, outside every count (ADR 0007):", added)
        self.assertIn(f"  18/30 N2, Wolf Biermann: erased: {te.REASON}", added)
        self.assertIn(f"  18/30 nested:ID2:2, Gast (Grüne): erased: {te.REASON}", added)
        self.assertTrue(added[-1].startswith("[summary] 3 of these count toward the withheld cap"), added[-1])
        # Value: protects=TODOS (ag): the newly erased Rede ID1 is named under the Reden heading with its reason and
        #   detail, besides the two erased Beiträge; fails_when=the summary counts the erased Rede toward the cap but
        #   lists no line for it, so the owner sees three units and two names; why_new=the asserts above counted it
        #   only; seam=none
        self.assertIn("[summary] 1 newly withheld unit(s), outside every count (ADR 0005):", added)
        self.assertIn(f"  18/30 ID1, Meier (SPD): erased: {te.REASON}", added)
        released = build.newly_withheld_lines(paths["mixed"], paths["plain"])
        self.assertIn("[summary] 2 erased Beiträge no longer in withheld_contributions:", released)
        self.assertIn(f"  18/30 N2, Wolf Biermann: was erased: {te.REASON}", released)
        changed = build.newly_withheld_lines(paths["withheld"], paths["mixed"])
        self.assertIn("[summary] 1 withheld unit(s) whose reason turned to or from erased:", changed)
        self.assertIn(f"  18/30 ID1, Meier (SPD): was reviewed, now erased: {te.REASON}", changed)
        self.assertTrue(changed[-1].startswith("[summary] 3 of these count toward the withheld cap"), changed[-1])
        back = build.newly_withheld_lines(paths["mixed"], paths["withheld"])
        self.assertIn("  18/30 ID1, Meier (SPD): was erased, now reviewed: Test.", back)
        # Value: protects=the build store this run replaces may predate schema 18 (no withheld_contributions): the
        #   summary reads its withheld Reden and no erased Beiträge, as before the table existed; fails_when=_withheld_rows
        #   queries a table the old store lacks, and the rebuild dies with OperationalError after the new store is built,
        #   before it replaces the old one; why_new=the tests above use stores of the current schema; seam=none;
        #   no_claim=what else of the build reads a schema 17 store
        older = self.dir / "schema17.sqlite"
        older.write_bytes(paths["withheld"].read_bytes())
        conn = sqlite3.connect(older)
        conn.execute("DROP TABLE withheld_contributions")
        conn.commit()
        conn.close()
        self.assertEqual(build.newly_withheld_lines(older, paths["mixed"]), changed)

    # Value: protects=TODOS "Store gate: compare each stored withheld_units.would_be" (release tooling): a withheld
    #   unit whose would_be changed with its reason kept (an edited reads_as, which moves erste-reden) gets its own
    #   block in the run summary and no cap line, since it withholds no new text. A previous store of schema 18 (no
    #   would_be, the --offline --repersist route) still gives its reason changes and no would_be block;
    #   fails_when=the flip passes the rebuild with nothing on stderr, or the old store aborts the rebuild with a
    #   ChangesError after the new store is built; why_new=the summary compared reasons only; seam=build summary
    def test_the_run_summary_names_a_would_be_change(self):
        import test_erase as te
        xml = te.mixed_sitting()
        paths = self.stores(xml, "18/30", withheld=[te.GUEST, te.withhold("ID1", "11000001", "18/30")],
                            mixed=te.mixed_entries(xml))
        flipped = self.dir / "flipped.sqlite"
        flipped.write_bytes(paths["withheld"].read_bytes())
        conn = sqlite3.connect(flipped)
        self.assertEqual(conn.execute("SELECT would_be FROM withheld_units WHERE rede_id = 'ID1'").fetchall(), [("speech",)])
        conn.execute("UPDATE withheld_units SET would_be = 'beitrag' WHERE rede_id = 'ID1'")
        conn.commit()
        conn.close()
        self.assertEqual(build.newly_withheld_lines(paths["withheld"], flipped), [
            "[summary] 1 withheld unit(s) whose would_be changed:",
            "  18/30 ID1, Meier (SPD): reviewed, would_be was speech, now beitrag: Test."])
        self.assertEqual(build.newly_withheld_lines(paths["withheld"], paths["withheld"]), [])
        # A schema 18 store this build replaces: no would_be column, so no would_be change, the reason changes as before.
        older = self.dir / "schema18.sqlite"
        older.write_bytes(paths["withheld"].read_bytes())
        conn = sqlite3.connect(older)
        conn.execute("ALTER TABLE withheld_units DROP COLUMN would_be")
        conn.commit()
        conn.close()
        self.assertEqual(build.newly_withheld_lines(older, flipped), [])
        self.assertEqual(build.newly_withheld_lines(older, paths["mixed"]),
                         build.newly_withheld_lines(paths["withheld"], paths["mixed"]))

    NEWLY = "[summary] 1 nested turn(s) inside withheld units newly counted as withheld Reden (withheld_turns):"
    NO_LONGER = "[summary] 1 nested turn(s) no longer counted as withheld Reden under this key (withheld_turns):"

    def nested_stores(self, **entries):
        """One store per name, holding R1 and the withheld ``nested_unit`` R2 (or, for None, both Reden stored plain)."""
        return {name: persisted_store(self.dir / f"{name}.sqlite",
                                      sitting(rede("R1"), rede("R2", "Zwei") if listed is None else nested_unit()),
                                      listed or [], "18/7")
                for name, listed in entries.items()}

    # Value: protects=TODOS "Withheld Reden and nested readings" item 14: adding, changing or removing a turns reading
    #   moves the withheld-Reden count with no unit changed, so the run summary names the turn by marker with its own
    #   speaker, and asks for no confirmation; fails_when=an edited reading passes the rebuild with nothing on stderr, the
    #   line names the unit's speaker, or the turn reaches the cap line; why_new=the summary compared units only;
    #   seam=build summary
    def test_the_run_summary_names_an_edited_nested_reading(self):
        paths = self.nested_stores(unread=[{**entry("R2"), "reads_as": "rede"}], read=[read_turns({"2": "rede", "4": "kurzintervention"})],
                                   zwischenfrage=[read_turns({"2": "zwischenfrage", "4": "kurzintervention"})])
        counted = [self.NEWLY, "  18/7 R2 marker 2, Gast (Grüne)"]
        dropped = [self.NO_LONGER, "  18/7 R2 marker 2, Gast (Grüne)"]
        for label, old, new, expected in (
                ("added", "unread", "read", counted),
                ("changed to a Rede", "zwischenfrage", "read", counted),
                ("changed to a Zwischenfrage", "read", "zwischenfrage", dropped),
                ("removed", "read", "unread", dropped),
                ("unread to Zwischenfrage, which counts in neither", "unread", "zwischenfrage", []),
                ("unchanged", "read", "read", [])):
            with self.subTest(label):
                self.assertEqual(build.newly_withheld_lines(paths[old], paths[new]), expected)

    # Value: protects=item 14: a unit withheld or released together with its nested Rede names both, and only the unit
    #   counts toward the cap; a first build names the nested Rede too; fails_when=the summary shows a unit and hides
    #   the second withheld Rede it brings, or the cap line counts two; why_new=as above; seam=build summary
    def test_the_run_summary_names_a_unit_and_its_nested_rede(self):
        paths = self.nested_stores(plain=None, read=[read_turns({"2": "rede", "4": "kurzintervention"})])
        added = build.newly_withheld_lines(paths["plain"], paths["read"])
        self.assertIn("[summary] 1 newly withheld unit(s)", added[0])
        self.assertIn("  18/7 R2, Zwei (SPD): reviewed", added[1])
        self.assertEqual(added[2:4], [self.NEWLY, "  18/7 R2 marker 2, Gast (Grüne)"])
        self.assertTrue(added[4].startswith("[summary] 1 of these counts toward the withheld cap"), added[4])
        self.assertEqual(len(added), 5)
        released = build.newly_withheld_lines(paths["read"], paths["plain"])
        self.assertIn("[summary] 1 unit(s) no longer in withheld_units:", released[0])
        self.assertEqual(released[2:], [self.NO_LONGER, "  18/7 R2 marker 2, Gast (Grüne)"])
        first = build.newly_withheld_lines(self.dir / "missing.sqlite", paths["read"])
        self.assertEqual(first[2:], [self.NEWLY, "  18/7 R2 marker 2, Gast (Grüne)"])

    # Value: protects=item 14: a store of before schema 20 (no withheld_turns.would_be, or no withheld_turns) did not
    #   record which nested turns counted, so the summary says the change is not known; fails_when=such a store reads as
    #   "none counted" and every nested Rede as new, or the rebuild dies on the missing column after the new store is
    #   built; why_new=as above; seam=build summary
    def test_the_run_summary_says_when_nested_changes_are_not_known(self):
        paths = self.nested_stores(read=[read_turns({"2": "rede", "4": "kurzintervention"})])
        for label, statement in (("no column", "ALTER TABLE withheld_turns DROP COLUMN would_be"),
                                 ("no table", "DROP TABLE withheld_turns")):
            with self.subTest(label):
                older = self.dir / "older.sqlite"
                older.write_bytes(paths["read"].read_bytes())
                conn = sqlite3.connect(older)
                conn.execute(statement)
                conn.commit()
                conn.close()
                self.assertEqual(build.newly_withheld_lines(older, paths["read"]), [
                    "[summary] not known which nested turns newly count as withheld Reden: the store this build replaced "
                    "does not record it (no withheld_turns.would_be)"])

    # Value: protects=TODOS (p), (l): a key that moves between the erased Rede and the erased Beiträge (the rede Kind
    #   entry removed or added, read by the real parser) is named once on each side with where it is now, and counts once;
    #   fails_when=the move reads as an erasure lifted, or the key counts twice; why_new=the summary read one list;
    #   seam=build summary
    def test_the_run_summary_names_a_moved_key_once_per_side(self):
        import test_erase as te
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        paths = self.stores(xml, "21/66", rede=[te.KIND_REDE, te.ERASE_MOVED], beitrag=[te.ERASE_MOVED])
        speaker = "Lorenz Gösta Beutin (Die Linke)"
        to_beitrag = build.newly_withheld_lines(paths["rede"], paths["beitrag"])
        self.assertIn(f"  21/66 ID216604700, {speaker}: was erased: {te.REASON}, now an erased Beitrag", to_beitrag)
        self.assertIn(f"  21/66 ID216604700, {speaker}: erased: {te.REASON}", to_beitrag)
        self.assertEqual("\n".join(to_beitrag).count("ID216604700"), 2)
        self.assertTrue(to_beitrag[-1].startswith("[summary] 1 of these counts toward the withheld cap"), to_beitrag[-1])
        to_rede = build.newly_withheld_lines(paths["beitrag"], paths["rede"])
        self.assertIn(f"  21/66 ID216604700, {speaker}: was erased: {te.REASON}, now an erased unit", to_rede)
        self.assertEqual("\n".join(to_rede).count("ID216604700"), 2)
        # Value: protects=TODOS (p), (t): an erased Beitrag whose erase entry was withdrawn while the rede Kind entry
        #   withholds the key as a Rede for another reason says that reason, and a reviewed Rede that becomes an erased
        #   Beitrag says it is one now; fails_when=where_now_rede calls every Rede it finds erased (a lifted erasure, whose
        #   text now ships in withheld_units, reads as still erased), or the released line drops where the key went;
        #   why_new=the moves above are erased on both sides; seam=none; no_claim=what the cap asks for such a key
        #   (test_erase.test_a_key_now_withheld_for_another_reason_is_named_for_the_read)
        paths.update(self.stores(xml, "21/66", reviewed=[te.KIND_REDE, te.withhold("ID216604700", "11004672", "21/66")]))
        lifted = build.newly_withheld_lines(paths["beitrag"], paths["reviewed"])
        self.assertIn(f"  21/66 ID216604700, {speaker}: was erased: {te.REASON}, now a withheld unit (reviewed)", lifted)
        self.assertNotIn("now an erased unit", "\n".join(lifted))
        erased_now = build.newly_withheld_lines(paths["reviewed"], paths["beitrag"])
        self.assertIn(f"  21/66 ID216604700, {speaker}: was reviewed: Test., now an erased Beitrag", erased_now)

    # Value: protects=TODOS (q): the summary's cap line says which baseline it counted against (the store this build
    #   replaced) and that a release counts against the last published release, instead of promising what a release
    #   counts; fails_when=an operator reads the summary's count as the release's; why_new=the hint per section
    #   promised a count the cap computes from other manifests; seam=build summary
    def test_the_run_summary_cap_line_names_both_baselines(self):
        import test_erase as te
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        paths = self.stores(xml, "21/66", rede=[te.KIND_REDE, te.ERASE_MOVED], beitrag=[te.ERASE_MOVED])
        lines = build.newly_withheld_lines(paths["rede"], paths["beitrag"])
        self.assertEqual(
            lines[-1],
            "[summary] 1 of these counts toward the withheld cap against the store this build replaced; a release counts "
            "against the last published release instead and, above 2, needs each confirmed with --confirm-withheld "
            "(ADR 0005, ADR 0007); publish_release.py without --publish names them")
        self.assertNotIn("if the last published release lists", "\n".join(lines))
        self.assertEqual(sum("--confirm-withheld" in line for line in lines), 1)
        # Value: protects=TODOS (ak): a first build (no store to replace) lists what it withholds but says nothing of a
        #   cap, since there was no store to count against and an initial release has no cap; fails_when=the closing
        #   line counts every withheld unit "against the store this build replaced" when there was none;
        #   why_new=a missing store read as an empty one; seam=none
        first = build.newly_withheld_lines(self.dir / "missing.sqlite", paths["rede"])
        self.assertIn(f"  21/66 ID216604700, Lorenz Gösta Beutin (Die Linke): erased: {te.REASON}", first)
        self.assertFalse([line for line in first if "withheld cap" in line or "--confirm-withheld" in line], first)


class OutputTests(unittest.TestCase):
    # Value: protects=the data dictionary lists exactly the parser's reason codes; fails_when=a code is added on one side; why_new=red flag 8; seam=none
    def test_reason_codes_match_the_data_dictionary(self):
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))
        unit = dictionary["tables"]["withheld_units"]["columns"]["reason"]["unit"]
        self.assertEqual(unit, "Einer der Codes " + ", ".join(sk.WITHHELD_REASONS) + ".")
        self.assertEqual(set(dip.WITHHELD_REASONS), set(sk.WITHHELD_REASONS))

    # Value: protects=the data dictionary lists exactly the would_be codes a withheld unit can carry and explains each;
    #   fails_when=a code is added to WOULD_BE_VALUES and the dictionary is not rewritten; why_new=withheld_units.would_be
    #   (schema 19); seam=none
    def test_would_be_codes_match_the_data_dictionary(self):
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))
        column = dictionary["tables"]["withheld_units"]["columns"]["would_be"]
        self.assertEqual(column["unit"], "Einer der Codes " + ", ".join(dip.WOULD_BE_VALUES) + ".")
        for code in dip.WOULD_BE_VALUES:
            with self.subTest(code):
                self.assertIn(f"{code}: ", column["meaning"])

    # Value: protects=the reason column's meaning explains every code it may hold, in speech_kinds' own words
    #   (Code quality 2 of the text-free withholding review: unreviewed_name_speaker had gone missing from it);
    #   fails_when=a code is added to WITHHELD_REASONS and the meaning is not rewritten; why_new=ADR 0007; seam=none
    def test_the_reason_meaning_names_every_code(self):
        dictionary = json.loads((_support.SCRIPTS / "data_dictionary.json").read_text(encoding="utf-8"))
        meaning = dictionary["tables"]["withheld_units"]["columns"]["reason"]["meaning"]
        for code, (_label, text) in sk.WITHHELD_REASONS.items():
            with self.subTest(code):
                self.assertIn(f"{code}: {text}", meaning)

    # Value: protects=the Dossier names a withheld Rede, its speaker and reason, instead of dropping a speaker;
    #   fails_when=the line is missing or an all-withheld TOP reads "Keine Reden im XML"; why_new=new line; seam=none
    def test_the_dossier_names_a_withheld_rede(self):
        parsed = dip.parse_protocol_xml(sitting(rede("R2", "Zwei", REFUSED)), reviewed=[])
        item = dip.xml_top_fields(parsed["agenda_items"][0])
        line = re.sub(r"<[^>]+>", "", dossier_page.top_withheld(item, {"id": "18/7"}))
        self.assertIn("Zurückgehalten, nicht mitgezählt (1 Rede): Zwei (SPD): ein Beitrag eines anderen Redners", line)
        self.assertEqual(dossier_page.top_withheld({"xml_withheld": []}, {"id": "18/7"}), "")
        # A name of blanks alone is no name.
        item["xml_withheld"][0]["speaker"]["display_name"] = " \xa0 "
        self.assertIn("(1 Rede): Unbekannter Redner (SPD):", re.sub(r"<[^>]+>", "", dossier_page.top_withheld(item, {"id": "18/7"})))
        # A TOP whose only Rede is withheld says so instead of "Keine Reden im XML".
        self.assertIn("Keine gezählten Reden; zurückgehaltene Rede siehe oben",
                      dossier_page.no_reden(item, dossier_page.places(item)))

    # Value: protects=a reason is true of a Rede and of a Beitrag, both of which a nested turn can hold back; fails_when=it calls the
    #   withheld text a Rede; seam=speech_kinds.WITHHELD_REASONS
    def test_the_reason_for_a_nested_turn_calls_nothing_a_rede(self):
        for reason in ("refused_nested_contribution", "refused_nested_question_speaker"):
            for text in sk.WITHHELD_REASONS[reason]:
                self.assertNotRegex(text, r"\bRede\b")

    # Value: protects=the Dossier calls withheld units Reden only where each would be one (would_be "speech"); a unit
    #   read as a Zwischenfrage or another Beitrag kind makes the line and the empty-cards fallback say Einheit(en);
    #   fails_when=the 8 zwischenfrage and 2 own_words readings show as Reden (TODOS.md "reads_as" item 8);
    #   why_new=the noun counted rows only; seam=none
    def test_the_dossier_calls_a_unit_read_as_a_beitrag_an_einheit(self):
        def line_and_fallback(xml, readings):
            reviewed = [{**entry(rid, redner), "reads_as": reading} for rid, (redner, reading) in readings.items()]
            item = dip.xml_top_fields(dip.parse_protocol_xml(xml, reviewed=reviewed)["agenda_items"][0])
            return (re.sub(r"<[^>]+>", "", dossier_page.top_withheld(item, {"id": "18/7"})),
                    dossier_page.no_reden(item, dossier_page.places(item)))
        line, _ = line_and_fallback(sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei")), {"R2": ("B", "zwischenfrage")})
        self.assertIn("Zurückgehalten, nicht mitgezählt (1 Einheit): Zwei (SPD)", line)
        line, fallback = line_and_fallback(sitting(by("R1", "A", "Eins"), by("R2", "B", "Zwei")),
                                           {"R1": ("A", "rede"), "R2": ("B", "zwischenfrage")})
        self.assertIn("Zurückgehalten, nicht mitgezählt (2 Einheiten): Eins (SPD)", line)
        self.assertIn("Keine gezählten Reden; zurückgehaltene Einheiten siehe oben", fallback)

    # Value: protects=D5/D9 end to end: a release names each newly withheld Rede and refuses more than the cap unless
    #   each is confirmed; an older manifest without the list counts as none; fails_when=the layers do not hand data on; why_new=R4; seam=none
    def test_the_release_lists_and_caps_newly_withheld_reden(self):
        units = [{"document_number": "18/7", "rede_id": f"R{i}", "reason": "refused_nested_contribution", "would_be": "speech"}
                 for i in range(1, 4)]
        # pregate-literal: VERSION=16 export format 16, not the speech rule
        previous = {"tag": "2026.11.01", "export_format": 16}
        for count, expect_problem in ((1, False), (3, True)):
            manifest = {"tag": "2026.11.02", "export_format": 17, "withheld_reden": units[:count]}
            changes = release_changes.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=manifest,
                                               previous_manifest=previous, authored={"summary": "Test.", "schema_changes": [
                                                   {"table": "withheld_units", "column": None, "change": "table-added", "description": "x"}]})
            self.assertEqual(len(changes["withheld_reden_added"]), count)
            problem = publish.withheld_cap_problem(changes, [])
            self.assertEqual(bool(problem), expect_problem)
            if expect_problem:
                self.assertIn("18/7:R1, 18/7:R2, 18/7:R3", problem)
                self.assertIsNone(publish.withheld_cap_problem(changes, ["18/7:R1", "18/7:R2", "18/7:R3"]))
                self.assertIn("neu zurückgehalten: 18/7 R3", release_changes.render_markdown(changes))
        initial = release_changes.assemble(version="2026.11.02", released=date(2026, 11, 2),
                                           manifest={"tag": "2026.11.02", "withheld_reden": units, "withheld_beitraege": [],
                                                     "withheld_nested_reden": [],
                                                     "tables": [{"name": "votes", "columns": [{"name": "result_source", "codes": ["dip"]}]}]},
                                           previous_manifest=None, authored=None)
        self.assertIsNone(publish.withheld_cap_problem(initial, []))

    # Value: protects=D9 boundary: exactly the cap passes unconfirmed, a partial confirmation names only the missing Rede, and a release shows what it lets go;
    #   fails_when=the cap is off by one, one confirmation excuses all, or the released line is dropped; why_new=the table test covers 1 and 3 with no or full confirmation; seam=none; no_claim=run_release wiring (test_publish)
    def test_the_release_cap_boundary_and_partial_confirmation(self):
        units = [{"document_number": "18/7", "rede_id": f"R{i}", "reason": "refused_nested_contribution", "would_be": "speech"}
                 for i in range(1, 4)]
        previous = {"tag": "2026.11.01", "export_format": 17, "withheld_reden": [units[2]]}

        def assemble(current):
            return release_changes.assemble(version="2026.11.02", released=date(2026, 11, 2),
                                            manifest={"tag": "2026.11.02", "export_format": 17, "withheld_reden": current},
                                            previous_manifest={**previous, "withheld_reden": previous["withheld_reden"]}, authored={"summary": "Test."})
        at_cap = assemble(units[:2] + [units[2]])
        self.assertEqual([u["rede_id"] for u in at_cap["withheld_reden_added"]], ["R1", "R2"])
        self.assertIsNone(publish.withheld_cap_problem(at_cap, []))
        over = release_changes.assemble(version="2026.11.02", released=date(2026, 11, 2),
                                        manifest={"tag": "2026.11.02", "export_format": 17, "withheld_reden": units},
                                        previous_manifest={"tag": "2026.11.01", "export_format": 17, "withheld_reden": []}, authored={"summary": "Test."})
        problem = publish.withheld_cap_problem(over, ["18/7:R1", "18/7:R2"])
        self.assertIn("3 withheld units", problem)
        self.assertIn("18/7:R3", problem)
        for confirmed in ("18/7:R1", "18/7:R2"):
            self.assertNotIn(confirmed, problem)
        released = assemble([units[0]])
        self.assertEqual([u["rede_id"] for u in released["withheld_reden_released"]], ["R3"])
        self.assertIn("- unter diesem Schlüssel nicht mehr zurückgehalten: 18/7 R3", release_changes.render_markdown(released))

class WithholdOneTests(unittest.TestCase):
    # Value: protects=the D6 check catches a change to any other unit and passes an untouched sitting;
    #   fails_when=compare() misses a moved neighbour; why_new=W6 script; seam=none
    def test_compare_flags_only_unexplained_changes(self):
        xml = sitting(rede("R1"), rede("R2", "Zwei", GRANTED), rede("R3", "Drei"))
        result = check_withhold_one.check_sitting(xml)
        self.assertEqual(result["middle"], {"withheld": 1, "problems": []})
        base = dip.parse_protocol_xml(xml, reviewed=[])
        forced = dip.parse_protocol_xml(xml, reviewed=[entry("R2", "", "18/7")])
        forced["agenda_items"][0]["speeches"][0]["text"] = "verändert"
        self.assertEqual(check_withhold_one.compare(base, forced, {1: "R2"}), ["T1 R1: text changed"])

    # Value: protects=the D6 check passes a sitting that already withholds a Rede (a located refusal) when the pick
    #   is withheld beside it, and still flags a Rede withheld beyond those two;
    #   fails_when=compare() expects the pick alone (false failures on every T4 sitting, Codex at ship); why_new=the 718
    #   replay had no baseline withholding; seam=none
    def test_compare_keeps_what_the_plain_parse_already_withheld(self):
        xml = sitting(rede("R1"), rede("R2", "Zwei", REFUSED), rede("R3", "Drei"), rede("R4", "Vier"))
        result = check_withhold_one.check_sitting(xml)
        self.assertEqual(result["middle"], {"withheld": 1, "problems": []})
        real = check_withhold_one.check_sitting((_support.ROOT / "tests/fixtures/withholding/18-10-top3.xml").read_text(encoding="utf-8"),
                                               _support.NAME_ENTRIES_18_10_TOP3)
        self.assertTrue(real and all(row["problems"] == [] for row in real.values()), real)
        base = dip.parse_protocol_xml(xml, reviewed=[])
        forced = dip.parse_protocol_xml(xml, reviewed=[entry("R3"), entry("R4")])
        self.assertIn("T1: withheld ['R2', 'R3', 'R4'], picked R3, withheld before ['R2']",
                      check_withhold_one.compare(base, forced, {1: "R3"}))


if __name__ == "__main__":
    unittest.main()
