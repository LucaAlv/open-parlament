"""Erasing a unit's text on request (ADR 0007, docs/plans/text-free-withholding.md):
an ``erase`` entry withholds a unit as ``withhold`` does, but no copy of its words
stays in the report, the store, the export or the site."""
import json
import re
import sqlite3
import tempfile
import unittest
from datetime import date
from unittest import mock
from pathlib import Path

import _support  # noqa: F401  (puts scripts/ on the path, installs an empty reviewed list)
import _site_store_fixture as store_fixture
import persist_store as store
import publish_release as publish
import release_changes
import reviewed_units
import validate_dip_protocol as dip
import validate_store_gate as gate
from render.pages import dossier as dossier_page

REASON = "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 2026-001"


def erase(rid, redner="1", sitting_number="18/7", **extra):
    return {"sitting": sitting_number, "rede_id": rid, "redner_id": redner, "kind": "erase", "reason": REASON, **extra}


def withhold(rid, redner, sitting_number="18/7"):
    return {"sitting": sitting_number, "rede_id": rid, "redner_id": redner, "kind": "withhold", "reason": "Test."}


def marker(redner, last, fraktion="SPD"):
    return (f'<p klasse="redner"><redner id="{redner}"><name><nachname>{last}</nachname>'
            f'<fraktion>{fraktion}</fraktion></name></redner></p>')


ASKER = marker("900", "Gast", "Grüne")
GRANTED = ASKER + '<p>Herzlichen Dank, dass Sie die Frage zulassen. Ich wollte Sie fragen, ob das stimmt?</p>'


def rede(rid, redner, last, nested="", words="Rede von"):
    return f'<rede id="{rid}">{marker(redner, last)}<p klasse="J">{words} {last}.</p>{nested}</rede>'


def sitting(*reden, number="7", anlagen="<anlagen/>"):
    return (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="{number}"><sitzungsverlauf>'
            f'<tagesordnungspunkt top-id="T1"><p klasse="T_NaS">Beratung</p>{"".join(reden)}</tagesordnungspunkt>'
            f'</sitzungsverlauf>{anlagen}</dbtplenarprotokoll>')


THREE = sitting(rede("R1", "101", "Eins"), rede("R2", "102", "Zwei", GRANTED + marker("102", "Zwei") + "<p>Antwort von Zwei.</p>"),
                rede("R3", "103", "Drei"))


TURNS = {"2": "rede", "4": "kurzintervention", "5": "erwiderung"}


def nested_rede(rid="R2"):
    """Markers: 1 Zwei (the Redner), 2 Gast, 3 Zwei, 4 Dritt, 5 Zwei: two nested turns (2, 4) and own markers 3 and 5."""
    return rede(rid, "102", "Zwei", ASKER + "<p>Eine ganze Rede von Gast.</p>" + marker("102", "Zwei") + "<p>Weiter.</p>"
                + marker("903", "Dritt") + "<p>Kurz dazu.</p>" + marker("102", "Zwei") + "<p>Meine Antwort.</p>")


def fields(parsed):
    """Every agenda item as the report keeps it, and the sitting-level Beiträge."""
    return ([dip.xml_top_fields(top) for top in parsed["agenda_items"]],
            parsed["sitting_contributions"], parsed.get("sitting_withheld_contributions", []))


def strings(value):
    """Every string anywhere in a parsed structure."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


class EntryTests(unittest.TestCase):
    def tearDown(self):
        reviewed_units.use(_support.DEMO_ENTRIES)

    # Value: protects=D4/D8/D9: an erase entry names a unit by the parser's key, a position-built key with its text
    #   fingerprint, and a speaker with no Redner-ID by dip:<n> or empty; fails_when=a valid entry is refused; why_new=erase kind; seam=reviewed
    def test_well_formed_erase_entries_load(self):
        reviewed_units.use([
            erase("R1"),
            erase("R2:3", text_sha256="0123456789abcdef"),
            erase("nested:R3:2", text_sha256="0123456789abcdef"),
            erase("nested:R3:4:6", text_sha256="0123456789abcdef"),
            erase("annex:2:1", redner="dip:1828", text_sha256="fedcba9876543210"),
            erase("fragestunde:4:12", redner="", text_sha256="fedcba9876543210"),
            erase("N2", redner="", text_sha256="fedcba9876543210"),
        ])
        self.assertEqual(len(reviewed_units.for_sitting("18/7")), 7)

    # Value: protects=the validator refuses each entry the plan names as malformed: a free-text reason (it could
    #   name the requester), erase and withhold on one unit, a position-built key (B<n>, a Rede before the first
    #   TOP, included) without its fingerprint, a malformed fingerprint, a fingerprint on an XML key, a malformed identity;
    #   fails_when=one of them loads and the parse acts on it; why_new=erase kind; seam=reviewed
    def test_malformed_erase_entries_are_refused(self):
        withhold = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "Test."}
        cases = {
            "free-text reason": ([erase("R1") | {"reason": "Verlangen von Erika Mustermann"}], "reason"),
            "reason without register number": ([erase("R1") | {"reason": "Lösch- oder Widerspruchsverlangen nach DSGVO"}], "reason"),
            "erase and withhold": ([erase("R1"), withhold], "both erase and withhold"),
            "split part without hash": ([erase("R1:2")], "text_sha256"),
            "fragestunde key without hash": ([erase("fragestunde:1:3")], "text_sha256"),
            "opening key without hash": ([erase("B1")], "a position-built key carries text_sha256"),
            "short hash": ([erase("R1:2", text_sha256="0123")], "text_sha256"),
            "upper-case hash": ([erase("R1:2", text_sha256="0123456789ABCDEF")], "text_sha256"),
            "hash on an XML key": ([erase("R1", text_sha256="0123456789abcdef")], "text_sha256"),
            "bad identity": ([erase("R1", redner="dip:")], "redner_id"),
            "bad key": ([erase("fragestunde:x:3", text_sha256="0123456789abcdef")], "rede_id"),
            "twice": ([erase("R1"), erase("R1")], "listed twice"),
        }
        for label, (entries, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                reviewed_units.use(entries)

    # Value: protects=an erase entry may carry the withhold entry's reads_as on every key that can name a Rede of a TOP
    #   (a <rede> id, a split part, the N<n> a name_rede entry makes) and on no other (not an annex block's A<n>); erase beside withhold names the
    #   reading to move; fails_when=a reading is refused where it stands in for a withhold entry, or accepted on a
    #   Beitrag, annex or Fragestunde key that no reading reaches; why_new=TODOS.md "An erase entry loses the reviewed
    #   reading of a withheld unit"; seam=reviewed
    def test_an_erase_entry_may_carry_a_reading_where_a_withhold_entry_could(self):
        reviewed_units.use([
            erase("R1", reads_as="zwischenfrage"),
            erase("R2:3", text_sha256="0123456789abcdef", reads_as="own_words"),
            erase("N2", redner="", text_sha256="fedcba9876543210", reads_as="rede"),
            # Value: protects=only an annex block's exact A<n> key is refused a reading, not every <rede> id that starts
            #   with A; fails_when=the A[1-9]\d*$ lookahead loses its anchor or widens to any A-prefixed key (TODOS.md
            #   reads_as item 8); why_new=only A1 was refused, nothing pinned the keys beside it; seam=none;
            #   no_claim=whether real <rede> ids ever start with A
            erase("ABC1", reads_as="rede"),
            erase("A12x", reads_as="rede"),
        ])
        self.assertEqual([e.get("reads_as") for e in reviewed_units.for_sitting("18/7")],
                         ["zwischenfrage", "own_words", "rede", "rede", "rede"])
        withhold = {"sitting": "18/7", "rede_id": "R1", "redner_id": "1", "kind": "withhold", "reason": "Test."}
        hashed = {"text_sha256": "0123456789abcdef"}
        cases = {
            "unknown reading": ([erase("R1", reads_as="gastrede")], "reads_as 'gastrede' is not one of"),
            "reading not a string": ([erase("R1", reads_as=["rede"])], "reads_as must be a string"),
            "empty reading": ([erase("R1", reads_as="")], "reads_as '' is not one of"),
            "reading on a nested turn": ([erase("nested:R3:2", reads_as="rede", **hashed)], "a withheld Rede of a TOP"),
            "reading on an annex place": ([erase("annex:2:1", reads_as="rede", **hashed)], "a withheld Rede of a TOP"),
            "reading on a Fragestunde turn": ([erase("fragestunde:4:12", reads_as="rede", **hashed)], "a withheld Rede of a TOP"),
            "reading on an annex block": ([erase("A1", reads_as="rede", **hashed)], "a withheld Rede of a TOP"),
            "reading on a part of an annex block": ([erase("A1:2", reads_as="rede", **hashed)], "a withheld Rede of a TOP"),
            "erase and withhold": ([erase("R1"), withhold], "move the withhold entry's reads_as, and its turns where it has them, onto it"),
        }
        for label, (entries, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                reviewed_units.use(entries)

    # Value: protects=the digest covers the fingerprint, so a changed hash forces the Sitzung's re-parse;
    #   fails_when=digest skips the new key; why_new=erase kind; seam=reviewed
    def test_the_digest_covers_the_fingerprint(self):
        a = erase("R1:2", text_sha256="0123456789abcdef")
        self.assertNotEqual(reviewed_units.digest([a]), reviewed_units.digest([a | {"text_sha256": "fedcba9876543210"}]))


class ParserTests(unittest.TestCase):
    # Value: protects=requirements 1, 2 and 5: an erased TOP Rede leaves speeches, is withheld with reason erased,
    #   keeps speaker, page and every count, its other speakers' turns keep marker and counts with no text, no
    #   string of it survives in the parse, and every other unit is byte-identical to the parse without the entry;
    #   fails_when=text survives anywhere, a count moves, or a neighbour changes; why_new=erase kind; seam=parser
    def test_an_erased_rede_keeps_counts_and_no_text(self):
        base = dip.parse_protocol_xml(THREE, reviewed=[])
        parsed = dip.parse_protocol_xml(THREE, reviewed=[erase("R2", "102")])
        top = parsed["agenda_items"][0]
        self.assertEqual([s["rede_id"] for s in top["speeches"]], ["R1", "R3"])
        self.assertEqual(top["contributions"], [])
        [held] = top["withheld"]
        self.assertEqual((held["rede_id"], held["sequence"], held["reason"], held["reason_detail"]), ("R2", 2, "erased", REASON))
        self.assertEqual((held["text"], held["paragraphs"]), (None, []))
        self.assertEqual((held["speaker"]["last_name"], held["char_count"], held["word_count"], held["nested_word_count"]),
                         ("Zwei", 32, 6, 14))
        self.assertEqual([(t["marker"], t["speaker"]["last_name"], t["word_count"], t["text"]) for t in held["nested_turns"]],
                         [(2, "Gast", 14, None)])
        everything = json.dumps(fields(parsed), ensure_ascii=False)
        for passage in ("Rede von Zwei", "Antwort von Zwei", "ob das stimmt"):
            self.assertNotIn(passage, everything)
        # Every other unit as without the entry.
        base_top = base["agenda_items"][0]
        self.assertEqual([s for s in base_top["speeches"] if s["rede_id"] != "R2"], top["speeches"])
        self.assertEqual(base_top["xml_turn_diagnostics"], top["xml_turn_diagnostics"])
        self.assertEqual(dip.contribution_summary(parsed["agenda_items"])["withheld_rede_count"], 1)

    # Value: protects=Code quality 3: a withheld and an erased record of one Rede carry the same counts;
    #   fails_when=the erased record recomputes counts from emptied text; why_new=erase kind; seam=parser
    def test_withheld_and_erased_records_carry_the_same_counts(self):
        [held] = dip.parse_protocol_xml(THREE, reviewed=[withhold("R2", "102")])["agenda_items"][0]["withheld"]
        [erased] = dip.parse_protocol_xml(THREE, reviewed=[erase("R2", "102")])["agenda_items"][0]["withheld"]
        for key in ("char_count", "word_count", "nested_word_count", "paragraph_count", "sequence", "would_be", "source_page"):
            self.assertEqual(held[key], erased[key], key)
        self.assertEqual([(t["marker"], t["char_count"], t["word_count"]) for t in held["nested_turns"]],
                         [(t["marker"], t["char_count"], t["word_count"]) for t in erased["nested_turns"]])

    # Value: protects=D9 and Scope finding 4: a split part a located refusal already withholds is erased in its place,
    #   one record, reason erased, no text, the outer Rede stored (real 18/10 source); fails_when=two records, the
    #   refusal's reason wins, or the outer Rede goes too; why_new=erase kind; seam=parser
    def test_an_erased_split_part_already_withheld_is_one_text_free_record(self):
        xml = (_support.ROOT / "tests/fixtures/withholding/18-10-top3.xml").read_text(encoding="utf-8")
        plain = dip.parse_protocol_xml(xml, reviewed=_support.NAME_ENTRIES_18_10_TOP3)
        [refused] = plain["agenda_items"][0]["withheld"]
        entry = erase("ID1801002600:2", "11004249", "18/10", text_sha256=reviewed_units.text_sha256(refused["text"]))
        parsed = dip.parse_protocol_xml(xml, reviewed=_support.NAME_ENTRIES_18_10_TOP3 + [entry])
        top = parsed["agenda_items"][0]
        self.assertIn("ID1801002600", [s["rede_id"] for s in top["speeches"]])
        [held] = top["withheld"]
        self.assertEqual((held["rede_id"], held["reason"], held["text"]), ("ID1801002600:2", "erased", None))
        self.assertEqual((held["word_count"], held["nested_word_count"]), (608, 123))
        self.assertNotIn(refused["text"][100:160], json.dumps(fields(parsed), ensure_ascii=False))

    # Value: protects=owner decision D1 (2026-12-06): an erase entry with reads_as stands in for the withhold entry it
    #   replaces, so the erased record is the withheld one minus its text, with would_be and Kind from the reading;
    #   fails_when=the erasure drops the reading and the unit counts as the printed Rede its label says; why_new=TODOS.md
    #   "An erase entry loses the reviewed reading of a withheld unit"; seam=parser
    def test_an_erased_unit_keeps_the_reading_its_entry_states(self):
        xml = sitting(rede("R1", "101", "Eins"), rede("R2", "102", "Zwei"))
        [held] = dip.parse_protocol_xml(xml, reviewed=[{**withhold("R2", "102"), "reads_as": "zwischenfrage"}]
                                        )["agenda_items"][0]["withheld"]
        [erased] = dip.parse_protocol_xml(xml, reviewed=[erase("R2", "102", reads_as="zwischenfrage")])["agenda_items"][0]["withheld"]
        self.assertEqual((erased["reason"], erased["would_be"], erased["kind"], erased["text"]),
                         ("erased", "beitrag", "zwischenfrage", None))
        apart = {"reason", "reason_detail", "text", "paragraphs"}
        self.assertEqual({k: v for k, v in erased.items() if k not in apart}, {k: v for k, v in held.items() if k not in apart})

    # Value: protects=D1 on a unit the rules label a Beitrag: the 21/66 Kurzintervention read as a Rede and erased is a
    #   withheld Rede, as withheld with that reading, not an erased Beitrag; fails_when=the label's Beitrag path wins and the
    #   erasure moves printed_reden and the Kind counts; why_new=TODOS.md "An erase entry loses the reviewed reading";
    #   seam=parser
    def test_an_erased_kurzintervention_read_as_a_rede_stays_a_withheld_rede(self):
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        read = dip.parse_protocol_xml(xml, reviewed=[{**withhold("ID216604700", "11004672", "21/66"), "reads_as": "rede"}])
        parsed = dip.parse_protocol_xml(xml, reviewed=[erase("ID216604700", "11004672", "21/66", reads_as="rede")])
        top = parsed["agenda_items"][0]
        [held] = top["withheld"]
        self.assertEqual((held["rede_id"], held["reason"], held["would_be"], held["kind"], held["text"]),
                         ("ID216604700", "erased", "speech", None, None))
        self.assertEqual(top["withheld_contributions"], [])
        self.assertEqual(dip.printed_kind_counts(parsed), dip.printed_kind_counts(read))
        self.assertEqual(dip.protocol_cut.cut_summary(parsed, [])["printed_reden"],
                         dip.protocol_cut.cut_summary(read, [])["printed_reden"])

    # Value: protects=an erase entry's reading meets the guards a withhold entry's does: no reading on a presidium <rede>
    #   a presidium entry reviewed (erase and ansprache load together), on a procedural unit, or in a Befragung other than
    #   an Erklärung; fails_when=an erasure re-reads an Ansprache or a procedural step as a printed Rede;
    #   why_new=TODOS.md "reads_as can override a reviewed presidium kind", reached through erase entries; seam=parser
    def test_an_erase_entry_reading_meets_the_withhold_guards(self):
        import test_withholding as tw
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        chair = ('<rede id="R2"><p klasse="redner"><redner id="77"><name><nachname>Bulmahn</nachname><rolle>'
                 '<rolle_lang>Vizepräsidentin</rolle_lang></rolle></name></redner></p><p>Abschied.</p></rede>')
        ansprache = {"sitting": "18/7", "rede_id": "R2", "redner_id": "77", "kind": "ansprache", "reason": "Test."}
        reviewed_units.use([ansprache, erase("R2", "77", reads_as="rede")])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "a presidium unit's kind comes from a presidium entry"):
            dip.parse_protocol_xml(sitting(rede("R1", "101", "Eins"), chair))
        # Value: protects=the reviewed_kind guard on its own: a guest's <rede>, which presidium_owner does not refuse,
        #   reviewed as an Ansprache; fails_when=rede.get("reviewed_kind") is dropped from withheld_reading (TODOS.md
        #   item 7: the chair case above is also refused by presidium_owner); why_new=mutation gap; seam=parser
        guest = {**ansprache, "redner_id": "205"}
        reviewed_units.use([guest, erase("R2", "205", reads_as="rede")])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "a presidium unit's kind comes from a presidium entry"):
            dip.parse_protocol_xml(sitting(rede("R1", "101", "Eins"), rede("R2", "205", "Gast")))
        resumed = tw.resumed_with_an_unresolved_turn()
        owner = tw.ParserTests._owner(resumed, "ID214301700")
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "a presidium unit's kind comes from a presidium entry"):
            dip.parse_protocol_xml(resumed, reviewed=[erase("ID214301700", owner, "21/43", reads_as="rede")])
        question = tw.BEFRAGUNG(f'<rede id="R1">{tw.MINISTER}<p>Einleitung.</p></rede>', tw.rede("R2", "Frager"))
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "a Befragung's question format decides its kinds"):
            dip.parse_protocol_xml(question, reviewed=[erase("R2", "R2-r", reads_as="rede")])

    # Value: protects=an erase entry's reading whose unit changed hands stops the run on the identity mismatch, not on the
    #   reading guard the unit would trip first; fails_when=mark_read_units marks the unit before the identity is checked
    #   and the run stops on the presidium guard; why_new=TODOS.md "reads_as: what the review of 2026-11-30 leaves open"
    #   item 9c; seam=parser
    def test_a_stale_erase_reading_stops_on_the_identity_mismatch(self):
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        chair = ('<rede id="R2"><p klasse="redner"><redner id="77"><name><nachname>Bulmahn</nachname><rolle>'
                 '<rolle_lang>Vizepräsidentin</rolle_lang></rolle></name></redner></p><p>Abschied.</p></rede>')
        reviewed_units.use([erase("R2", "999", reads_as="rede")])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "18/7 erase R2 names identity 999"):
            dip.parse_protocol_xml(sitting(rede("R1", "101", "Eins"), chair))

    # Value: protects=a position-built erase key that lands on a unit a reading guard refuses says the key may have
    #   moved, since the run stops before check_erase_entry compares text_sha256; an XML key and a withhold entry, which
    #   have no fingerprint to check, say nothing of it; fails_when=the guard message alone sends the reader to the unit
    #   the key now names; why_new=TODOS.md "reads_as: what the review of 2026-11-30 leaves open" item 10a; seam=parser
    def test_a_positional_erase_key_on_a_reading_guard_says_to_check_the_fingerprint(self):
        part = ('<name>Vizepräsidentin Edelgard Bulmahn: </name><p>Das Wort hat der Kollege Zwei.</p>'
                + marker("102", "Zwei") + "<p>Frau Präsidentin! Liebe Kolleginnen und Kollegen! Zur Sache.</p>")
        xml = sitting(rede("R1", "101", "Eins", part))
        fingerprint = {"text_sha256": "0000000000000000"}
        kurz = {"sitting": "18/7", "rede_id": "R1:2", "redner_id": "102", "kind": "kurzintervention", "reason": "Test."}
        cases = {"Fragestunde": ("Fragestunde", [], "stands in a Fragestunde"),
                 "Befragung": ("Befragung der Bundesregierung", [], "stands in a Befragung"),
                 "listed": ("Beratung", [kurz], "is listed as a kurzintervention")}

        def refusal(heading, entries):
            with self.assertRaises(reviewed_units.ReviewedUnitsError) as caught:
                dip.parse_protocol_xml(xml.replace("Beratung", heading), reviewed=entries)
            return str(caught.exception)

        hint = "R1:2 is built from positions, so it may now name another unit: check its text_sha256 first"
        for label, (heading, listed, guard) in cases.items():
            with self.subTest(label):
                message = refusal(heading, listed + [erase("R1:2", "102", reads_as="rede", **fingerprint)])
                self.assertIn(guard, message)
                self.assertIn(hint, message)
        for label, handed in (("XML key", erase("R1", "101", reads_as="rede")),
                              ("withhold", {**withhold("R1:2", "102"), "reads_as": "rede"})):
            with self.subTest(label):
                message = refusal("Fragestunde", [handed])
                self.assertIn("stands in a Fragestunde", message)
                self.assertNotIn("text_sha256", message)

    # Value: protects=a unit a unit-kind entry lists (here a Kurzintervention) keeps that kind: an erase entry's reads_as
    #   beside it stops the run, and so does a withhold entry's in a list handed to parse_protocol_xml, which skips
    #   reviewed_units._check; fails_when=the reading overrides the reviewed kind and the withheld unit comes out would_be
    #   speech, kind None (TODOS.md item 6); why_new=_check keys erase entries apart, so the pair loads; seam=parser
    def test_a_reading_cannot_override_a_listed_unit_kind(self):
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        xml = sitting(rede("R1", "101", "Eins"), rede("R2", "102", "Zwei"), rede("R3", "103", "Drei"))
        kurz = {"sitting": "18/7", "rede_id": "R2", "redner_id": "102", "kind": "kurzintervention", "reason": "Test."}
        top = dip.parse_protocol_xml(xml, reviewed=[kurz])["agenda_items"][0]
        self.assertEqual([(c["rede_id"], c["kind"]) for c in top["contributions"]], [("R2", "kurzintervention")])
        reviewed_units.use([kurz, erase("R2", "102", reads_as="rede")])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "18/7 R2 is listed as a kurzintervention"):
            dip.parse_protocol_xml(xml)
        reviewed_units.use(_support.DEMO_ENTRIES)
        handed = {**withhold("R2", "102"), "reads_as": "rede"}
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "18/7 R2 is listed as a kurzintervention"):
            dip.parse_protocol_xml(xml, reviewed=[kurz, handed])

    # Value: protects=D9: a position-built key whose fingerprint does not match stops the run and prints the new value;
    #   fails_when=a shifted key erases another unit silently; why_new=erase kind; seam=parser
    def test_a_wrong_fingerprint_stops_the_run_with_the_new_value(self):
        xml = (_support.ROOT / "tests/fixtures/withholding/18-10-top3.xml").read_text(encoding="utf-8")
        [refused] = dip.parse_protocol_xml(xml, reviewed=_support.NAME_ENTRIES_18_10_TOP3)["agenda_items"][0]["withheld"]
        entry = erase("ID1801002600:2", "11004249", "18/10", text_sha256="0000000000000000")
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                    "set text_sha256 to " + reviewed_units.text_sha256(refused["text"])):
            dip.parse_protocol_xml(xml, reviewed=_support.NAME_ENTRIES_18_10_TOP3 + [entry])

    # Value: protects=O6 / D6: an erased stored Rede whose same asker spoke twice more keeps one text-free turn per
    #   marker (3, 5, 7), as withholding does, and leaves no Zwischenfrage behind (real 20/21 source);
    #   fails_when=the turns merge into one or keep text; why_new=erase kind; seam=parser
    def test_an_erased_rede_keeps_one_text_free_turn_per_marker(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-20-21.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        question = next(c for c in base["agenda_items"][0]["contributions"] if c["rede_id"] == "nested:ID202111200:3")
        parsed = dip.parse_protocol_xml(xml, reviewed=[erase("ID202111200", owner(xml, "ID202111200"), "20/21")])
        top = parsed["agenda_items"][0]
        [held] = top["withheld"]
        self.assertEqual([(t["marker"], t["text"]) for t in held["nested_turns"]], [(3, None), (5, None), (7, None)])
        self.assertNotIn("nested:ID202111200:3", [c["rede_id"] for c in top["contributions"]])
        self.assertNotIn("merged_zwischenfrage", [d["treatment"] for d in top["xml_turn_diagnostics"]])
        self.assertNotIn(question["text"][:80], json.dumps(fields(parsed), ensure_ascii=False))

    # Value: protects=D3 and D5: an erased nested Zwischenfrage leaves contributions for withheld_contributions with its
    #   counts, its host Rede stays stored, the merged follow-ups' diagnostics keep no text, and the D7 rule does not
    #   fire on merged_zwischenfrage; withheld_rede_count does not move; fails_when=the Beitrag lands in withheld,
    #   merged text survives in a diagnostic, or the rule refuses; why_new=erase kind; seam=parser
    def test_an_erased_nested_zwischenfrage_is_a_withheld_contribution(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-20-21.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        question = next(c for c in base["agenda_items"][0]["contributions"] if c["rede_id"] == "nested:ID202111200:3")
        merged = [d["text"] for d in base["agenda_items"][0]["xml_turn_diagnostics"] if d["treatment"] == "merged_zwischenfrage"]
        entry = erase("nested:ID202111200:3", dip.unit_identity(question["speaker"]), "20/21",
                      text_sha256=reviewed_units.text_sha256(question["text"]))
        parsed = dip.parse_protocol_xml(xml, reviewed=[entry])
        top = parsed["agenda_items"][0]
        self.assertIn("ID202111200", [s["rede_id"] for s in top["speeches"]])
        self.assertEqual(top["withheld"], [])
        [held] = top["withheld_contributions"]
        self.assertEqual((held["kind"], held["rede_id"], held["reason"], held["text"], held["paragraphs"]),
                         ("zwischenfrage", "nested:ID202111200:3", "erased", None, []))
        self.assertEqual((held["char_count"], held["sequence"]), (question["char_count"], question["sequence"]))
        self.assertEqual([d["text"] for d in top["xml_turn_diagnostics"] if d["treatment"] == "merged_zwischenfrage"], [None, None])
        everything = json.dumps(fields(parsed), ensure_ascii=False)
        for passage in [question["text"][:60], *(t[:60] for t in merged)]:
            self.assertNotIn(passage, everything)
        self.assertEqual(dip.contribution_summary(parsed["agenda_items"])["withheld_rede_count"],
                         dip.contribution_summary(base["agenda_items"])["withheld_rede_count"])
        others = [c for c in base["agenda_items"][0]["contributions"] if c["rede_id"] != "nested:ID202111200:3"]
        self.assertEqual(top["contributions"], others)

    # Value: protects=D7 as amended by the code review of 2026-11-29 (owner approved): merged_rede gives the
    #   continuation of the resumed Rede back to its own speaker's previous Rede, so the moved words are the target
    #   speaker's, never the erased owner's. Erasing the procedural source ID214301700 (Brandner) needs one entry,
    #   ID214301600 (Frömming) stays stored unchanged, and the source's own words and every diagnostic naming it keep no
    #   text (real 21/43 source). The refusal itself stays for a future rule listed in MOVED_OUT_TREATMENTS;
    #   fails_when=the entry refuses, the target changes, or the source's words survive; why_new=D7 amendment; seam=parser
    def test_an_erased_resumed_rede_leaves_the_continuation_with_its_speaker(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-43.xml").read_text(encoding="utf-8")
        source = erase("ID214301700", owner(xml, "ID214301700"), "21/43")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        top_index = next(t["index"] for t in base["agenda_items"]
                         if any(d["treatment"] == "merged_rede" for d in t["xml_turn_diagnostics"]))
        base_top = base["agenda_items"][top_index - 1]
        own = [d["text"] for d in base_top["xml_turn_diagnostics"]
               if d["source_rede_id"] == "ID214301700" and d["treatment"] == "procedural"]
        parsed = dip.parse_protocol_xml(xml, reviewed=[source])
        top = parsed["agenda_items"][top_index - 1]
        self.assertEqual([(w["rede_id"], w["reason"], w["text"]) for w in top["withheld"]],
                         [("ID214301700", "erased", None)])
        self.assertEqual(top["speeches"], base_top["speeches"])
        self.assertEqual([(d["text"], d["evidence"]) for d in top["xml_turn_diagnostics"]
                          if d["source_rede_id"] == "ID214301700"],
                         [(None, None)] * sum(d["source_rede_id"] == "ID214301700" for d in base_top["xml_turn_diagnostics"]))
        everything = json.dumps(fields(parsed), ensure_ascii=False)
        for passage in own:
            self.assertNotIn(passage[:40], everything)
        with mock.patch.object(dip, "MOVED_OUT_TREATMENTS", frozenset({"merged_rede"})):
            with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "into ID214301600 \\(merged_rede"):
                dip.parse_protocol_xml(xml, reviewed=[source])

    # Value: protects=D7 as amended by the code review of 2026-11-29 (owner approved): merged_erwiderung moves the
    #   Erwiderung speaker's own reply out of a Kurzintervention, so erasing the Kurzintervention needs one entry and
    #   the reply stays in the stored Erwiderung, unchanged; the Kurzintervention's own words leave everywhere, and the
    #   diagnostics naming it keep no text (real 21/66 source, the one D7 refusal of the corpus run);
    #   fails_when=the entry still refuses, or the Erwiderung loses or changes text; why_new=D7 amendment; seam=parser
    def test_an_erased_kurzintervention_leaves_its_reply_in_the_erwiderung(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-66.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        top = base["agenda_items"][0]
        kurz = next(c for c in top["contributions"] if c["rede_id"] == "ID216607300")
        reply = next(c for c in top["contributions"] if c["rede_id"] == "ID216607400")
        moved = [d["text"] for d in top["xml_turn_diagnostics"] if d["treatment"] == "merged_erwiderung"]
        self.assertTrue(moved and all(m in reply["text"] for m in moved))
        parsed = dip.parse_protocol_xml(xml, reviewed=[erase("ID216607300", dip.unit_identity(kurz["speaker"]), "21/66")])
        erased_top = parsed["agenda_items"][0]
        [held] = erased_top["withheld_contributions"]
        self.assertEqual((held["kind"], held["rede_id"], held["text"]), ("kurzintervention", "ID216607300", None))
        self.assertEqual(next(c for c in erased_top["contributions"] if c["rede_id"] == "ID216607400"), reply)
        self.assertEqual([(d["text"], d["evidence"]) for d in erased_top["xml_turn_diagnostics"]
                          if d["treatment"] == "merged_erwiderung"], [(None, None)] * len(moved))
        everything = json.dumps(fields(parsed), ensure_ascii=False)
        self.assertNotIn(kurz["text"][:60], everything)
        self.assertNotIn(kurz["text"][-60:], everything)


class BeitragTests(unittest.TestCase):
    """Owner decision 1 (2026-11-29): any unit can be erased; a Beitrag lands in withheld_contributions."""

    def parsed_with(self, fixture, entries):
        xml = (_support.FIXTURES / fixture).read_text(encoding="utf-8")
        return dip.parse_protocol_xml(xml, reviewed=[]), dip.parse_protocol_xml(xml, reviewed=entries)

    def assert_erased_beitrag(self, base, parsed, holder, key, kind):
        """``holder`` gives the stored and the erased Beiträge of the TOP from a parse."""
        [unit] = [c for c in holder(base)[0] if c["rede_id"] == key]
        [held] = holder(parsed)[1]
        self.assertEqual((held["kind"], held["rede_id"], held["reason"], held["text"], held["paragraphs"]),
                         (kind, key, "erased", None, []))
        self.assertEqual((held["char_count"], held["sequence"], held["speaker"]), (unit["char_count"], unit["sequence"], unit["speaker"]))
        self.assertEqual(holder(parsed)[0], [c for c in holder(base)[0] if c is not unit])
        self.assertNotIn(unit["text"][:60], json.dumps(fields(parsed), ensure_ascii=False))
        self.assertEqual(dip.contribution_summary(parsed["agenda_items"])["withheld_rede_count"], 0)

    # Value: protects=owner decision 1 for a Befragung turn printed as its own <rede> with another speaker's turn in
    #   it (8 of 806 Sitzungen in the corpus check): the host's own words are erased into withheld_contributions and
    #   the nested Beitrag, another speaker's, stays stored unchanged, as every other unit does (requirement 5);
    #   fails_when=the entry refuses, or the nested Beitrag is erased or changed too; why_new=T7 corpus run; seam=parser
    def test_an_erased_beitrag_rede_keeps_the_other_speakers_turn_stored(self):
        xml = (_support.FIXTURES / "a1-historical-18-84.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        top = next(t for t in base["agenda_items"] if any(c["rede_id"] == "ID1808400600" for c in t["contributions"]))
        host = next(c for c in top["contributions"] if c["rede_id"] == "ID1808400600")
        answer = next(c for c in top["contributions"] if c["rede_id"] == "nested:ID1808400600:2")
        parsed = dip.parse_protocol_xml(xml, reviewed=[erase("ID1808400600", dip.unit_identity(host["speaker"]), "18/84")])
        erased_top = parsed["agenda_items"][top["index"] - 1]
        [held] = erased_top["withheld_contributions"]
        self.assertEqual((held["kind"], held["rede_id"], held["text"], held["char_count"], held["sequence"]),
                         ("befragung_frage", "ID1808400600", None, host["char_count"], host["sequence"]))
        self.assertEqual(erased_top["contributions"], [c for c in top["contributions"] if c is not host])
        self.assertIn(answer, erased_top["contributions"])
        self.assertEqual(erased_top["withheld"], top["withheld"])
        self.assertNotIn(host["text"][:60], json.dumps(fields(parsed), ensure_ascii=False))

    # Value: protects=D4/D9: a Fragestunde turn is named fragestunde:<TOP index>:<sequence> with its fingerprint and
    #   erased into withheld_contributions; a key shifted by two onto the same asker's next question stops the run;
    #   fails_when=the turn stays, or the shifted key erases the wrong question; why_new=erase kind; seam=parser
    def test_a_fragestunde_turn_is_erased_by_its_position_and_fingerprint(self):
        xml = (_support.FIXTURES / "speech-kinds-befragung-fragestunde.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        first = next(c for c in base["agenda_items"][1]["contributions"] if c["rede_id"] is None and c["sequence"] == 1)
        third = next(c for c in base["agenda_items"][1]["contributions"] if c["rede_id"] is None and c["sequence"] == 3)
        self.assertEqual(dip.unit_identity(first["speaker"]), dip.unit_identity(third["speaker"]))
        fingerprint = reviewed_units.text_sha256(first["text"])
        parsed = dip.parse_protocol_xml(xml, reviewed=[erase("fragestunde:2:1", "11004792", "21/6", text_sha256=fingerprint)])
        top = parsed["agenda_items"][1]
        [held] = top["withheld_contributions"]
        self.assertEqual((held["kind"], held["rede_id"], held["text"], held["char_count"]),
                         ("fragestunde_frage", "fragestunde:2:1", None, first["char_count"]))
        self.assertEqual(top["contributions"], [c for c in base["agenda_items"][1]["contributions"] if c is not first])
        self.assertNotIn(first["text"][:60], json.dumps(fields(parsed), ensure_ascii=False))
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                    "set text_sha256 to " + reviewed_units.text_sha256(third["text"])):
            dip.parse_protocol_xml(xml, reviewed=[erase("fragestunde:2:3", "11004792", "21/6", text_sha256=fingerprint)])

    # Value: protects=D6: a Kurzintervention <rede> erased in pass 2 is a Beitrag, in withheld_contributions, never
    #   withheld; the Erwiderung stays; fails_when=it lands in withheld and counts as a withheld Rede; why_new=erase kind; seam=parser
    def test_an_erased_kurzintervention_is_a_withheld_contribution(self):
        base, parsed = self.parsed_with("speech-kinds-kurzintervention.xml", [erase("ID216604700", "11004672", "21/66")])
        self.assert_erased_beitrag(base, parsed, lambda p: (p["agenda_items"][0]["contributions"],
                                                            p["agenda_items"][0]["withheld_contributions"]),
                                   "ID216604700", "kurzintervention")
        self.assertEqual(parsed["agenda_items"][0]["withheld"], [])

    # Value: protects=the Dossier's Kind notice: a Kurzintervention erased (ADR 0007) or withheld (ADR 0005) is still
    #   printed, so the count compared with DIP keeps it; fails_when=the notice says "Die XML zählt N, DIP N+1" while
    #   the XML prints N+1; why_new=code review of 2026-11-29; seam=parser
    def test_an_erased_or_withheld_kurzintervention_stays_in_the_count_compared_with_dip(self):
        for entry in (erase("ID216604700", "11004672", "21/66"), withhold("ID216604700", "11004672", "21/66")):
            with self.subTest(kind=entry["kind"]):
                base, parsed = self.parsed_with("speech-kinds-kurzintervention.xml", [entry])
                activities = [{"aktivitaetsart": "Kurzintervention"}, {"aktivitaetsart": "Erwiderung"}]
                self.assertEqual(dip.printed_kind_counts(base), {"erwiderung": 1, "kurzintervention": 1})
                self.assertEqual(dip.printed_kind_counts(parsed), dip.printed_kind_counts(base))
                self.assertEqual(dip.kind_mismatch_warnings(
                    dip.speech_kinds.dip_mismatches(dip.printed_kind_counts(parsed), activities)), [])

    # Value: protects=a withheld unit its entry reads as a Beitrag (reads_as) is printed under that Kind, so a Zwischenfrage
    #   printed as a <rede> raises no DIP Kind warning and a Kurzintervention printed as a Rede clears the one DIP lists;
    #   fails_when=the reading is counted nowhere, or under the label's Kind; why_new=reads_as; seam=parser
    def test_a_withheld_unit_counts_under_the_kind_its_entry_reads(self):
        xml = sitting(rede("R1", "101", "Eins"), rede("R2", "102", "Zwei"))
        one_kurzintervention = [{"aktivitaetsart": "Kurzintervention"}]
        for reading, counts, activities in (("zwischenfrage", {"zwischenfrage": 1}, []),
                                            ("kurzintervention", {"kurzintervention": 1}, one_kurzintervention)):
            with self.subTest(reading):
                parsed = dip.parse_protocol_xml(xml, reviewed=[{**withhold("R2", "102"), "reads_as": reading}])
                self.assertEqual(dip.printed_kind_counts(parsed), counts)
                self.assertEqual(dip.kind_mismatch_warnings(
                    dip.speech_kinds.dip_mismatches(dip.printed_kind_counts(parsed), activities)), [])
        # Read by its label, the same unit is a Rede, and DIP's Kurzintervention goes unmatched.
        plain = dip.parse_protocol_xml(xml, reviewed=[withhold("R2", "102")])
        self.assertEqual(dip.kind_mismatch_warnings(
            dip.speech_kinds.dip_mismatches(dip.printed_kind_counts(plain), one_kurzintervention)),
            ["Die XML zählt 0 Kurzinterventionen, DIP 1."])

    # Value: protects=D3: an annex Rede (a written Rede given zu Protokoll) is erased by its key into its TOP's
    #   withheld_contributions; fails_when=annex Reden cannot be erased (P5); why_new=erase kind; seam=parser
    def test_an_erased_annex_rede_is_a_withheld_contribution(self):
        base, parsed = self.parsed_with("a1-written-18-100.xml", [erase("ID1810010500", "11003507", "18/100")])
        self.assert_erased_beitrag(base, parsed, lambda p: (p["agenda_items"][0]["contributions"],
                                                            p["agenda_items"][0]["withheld_contributions"]),
                                   "ID1810010500", "zu_protokoll")

    # Value: protects=D8: a guest's Ansprache has no identity, so its entry's redner_id is empty; it lands in the
    #   sitting's withheld_contributions; an entry giving an identity for it stops the run;
    #   fails_when=units without a Redner-ID cannot be erased (O3); why_new=erase kind; seam=parser
    def test_a_guest_ansprache_is_erased_with_an_empty_identity(self):
        body = (KUBICKI + '<p>Unser Gast.</p><name>Wolf Biermann:</name><p>Ein Lied für den Bundestag.</p>'
                + '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Danke.</p>' + rede("ID1", "11000001", "Meier"))
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        guest = {"sitting": "18/30", "rede_id": "N2", "redner_id": "", "kind": "name_ansprache", "reason": "Test.",
                 "name": "Wolf Biermann"}
        fingerprint = reviewed_units.text_sha256("Ein Lied für den Bundestag.")
        parsed = dip.parse_protocol_xml(xml, reviewed=[guest, erase("N2", "", "18/30", text_sha256=fingerprint)])
        [held] = parsed["sitting_withheld_contributions"]
        self.assertEqual((held["kind"], held["rede_id"], held["text"], held["speaker"]["display_name"]),
                         ("ansprache", "N2", None, "Wolf Biermann"))
        self.assertNotIn("Ein Lied", json.dumps(fields(parsed), ensure_ascii=False))
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "names identity 11000009, but the unit's speaker is \\(none\\)"):
            dip.parse_protocol_xml(xml, reviewed=[guest, erase("N2", "11000009", "18/30", text_sha256=fingerprint)])

    # Value: protects=D8: a speaker the Bundestag gave no Redner-ID is named dip:<n>; the erased Rede keeps that
    #   identity for erste-reden; fails_when=such a speaker cannot be erased; why_new=erase kind; seam=parser
    def test_a_dip_identified_speaker_is_erased_by_dip_identity(self):
        body = ('<name>Vizepräsidentin Edelgard Bulmahn: </name><p>Das Wort hat Senatorin Blankau-Rosenfeldt.</p>'
                '<name>Jutta Blankau-Rosenfeldt, Senatorin (Hamburg) : </name>\n'
                '<p>Frau Präsidentin! Liebe Kolleginnen und Kollegen! Eine Rede zur Sache mit Inhalt.</p>')
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        senator = {"sitting": "18/30", "rede_id": "N2", "redner_id": "dip:1828", "kind": "name_rede", "reason": "Test.",
                   "name": "Jutta Blankau-Rosenfeldt, Senatorin (Hamburg)"}
        plain = dip.parse_protocol_xml(xml, reviewed=[senator])
        fingerprint = reviewed_units.text_sha256(plain["agenda_items"][0]["speeches"][0]["text"])
        parsed = dip.parse_protocol_xml(xml, reviewed=[senator, erase("N2", "dip:1828", "18/30", text_sha256=fingerprint)])
        [held] = parsed["agenda_items"][0]["withheld"]
        self.assertEqual((held["reason"], held["speaker"]["dip_person_id"], held["text"]), ("erased", "1828", None))
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "names identity dip:1829"):
            dip.parse_protocol_xml(xml, reviewed=[senator, erase("N2", "dip:1829", "18/30", text_sha256=fingerprint)])

    # Value: protects=a reading on an erase entry whose key names a Beitrag (an annex Rede's plain id, a guest's
    #   Ansprache N<n>), which _check cannot tell apart from a Rede of a TOP, stops the run; a name_rede N<n> Rede of a TOP
    #   takes it; fails_when=apply_erasures erases the Beitrag and drops the reading silently, or refuses a Rede the
    #   reading reaches; why_new=TODOS.md "An erase entry loses the reviewed reading"; seam=parser
    def test_a_reading_on_an_erased_beitrag_stops_the_run(self):
        annex = (_support.FIXTURES / "a1-written-18-100.xml").read_text(encoding="utf-8")
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "erase ID1810010500 carries reads_as"):
            dip.parse_protocol_xml(annex, reviewed=[erase("ID1810010500", "11003507", "18/100", reads_as="rede")])
        body = (KUBICKI + '<p>Unser Gast.</p><name>Wolf Biermann:</name><p>Ein Lied für den Bundestag.</p>'
                + '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Danke.</p>' + rede("ID1", "11000001", "Meier"))
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        guest = {"sitting": "18/30", "rede_id": "N2", "redner_id": "", "kind": "name_ansprache", "reason": "Test.",
                 "name": "Wolf Biermann"}
        fingerprint = reviewed_units.text_sha256("Ein Lied für den Bundestag.")
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "erase N2 carries reads_as"):
            dip.parse_protocol_xml(xml, reviewed=[guest, erase("N2", "", "18/30", text_sha256=fingerprint, reads_as="rede")])
        body = ('<name>Vizepräsidentin Edelgard Bulmahn: </name><p>Das Wort hat Senatorin Blankau-Rosenfeldt.</p>'
                '<name>Jutta Blankau-Rosenfeldt, Senatorin (Hamburg) : </name>\n'
                '<p>Frau Präsidentin! Liebe Kolleginnen und Kollegen! Eine Rede zur Sache mit Inhalt.</p>')
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        senator = {"sitting": "18/30", "rede_id": "N2", "redner_id": "dip:1828", "kind": "name_rede", "reason": "Test.",
                   "name": "Jutta Blankau-Rosenfeldt, Senatorin (Hamburg)"}
        fingerprint = reviewed_units.text_sha256(
            dip.parse_protocol_xml(xml, reviewed=[senator])["agenda_items"][0]["speeches"][0]["text"])
        parsed = dip.parse_protocol_xml(xml, reviewed=[senator, erase("N2", "dip:1828", "18/30", text_sha256=fingerprint,
                                                                      reads_as="kurzintervention")])
        [held] = parsed["agenda_items"][0]["withheld"]
        self.assertEqual((held["reason"], held["would_be"], held["kind"]), ("erased", "beitrag", "kurzintervention"))

    # Value: protects=D3/D7: an erase entry for a Beitrag <rede> that holds a turn no rule reads stops the run, since the
    #   located refusal would withhold the unit whole, with that turn's text; fails_when=the entry is applied and the
    #   other speaker's unread words are kept in a withheld record, or the unit is erased silently; why_new=the
    #   "holds a turn no rule reads" refusal had no test; seam=none; no_claim=erasure of readable Beiträge (tests above)
    def test_an_erased_beitrag_rede_with_an_unreadable_turn_stops_the_run(self):
        import test_withholding as tw
        member = (f'<rede id="R2">{tw.owner("R2", "Frager")}<p>Eine Frage an die Ministerin?</p>'
                  '<p klasse="redner"><redner id="X"><name><nachname>Ohne</nachname></name></redner></p>'
                  '<p>Noch eine Frage?</p></rede>')
        xml = tw.BEFRAGUNG(tw.rede("R1", "Minister", "").replace(tw.owner("R1", "Minister"), tw.MINISTER), member)
        [held] = dip.parse_protocol_xml(xml, reviewed=[])["agenda_items"][0]["withheld"]
        self.assertEqual((held["rede_id"], held["would_be"]), ("R2", "beitrag"))
        identity = dip.unit_identity(held["speaker"])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "erase R2: this .* holds a turn no rule reads"):
            dip.parse_protocol_xml(xml, reviewed=[erase("R2", identity, "18/7")])

    # Value: protects=a stale erase entry stops the run, never a silent no-op; fails_when=an unmatched key is skipped;
    #   why_new=erase kind; seam=parser
    def test_an_entry_naming_nothing_stops_the_run(self):
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "erase R9 names no unit"):
            dip.parse_protocol_xml(THREE, reviewed=[erase("R9", "109")])


def report(parsed, number="18/7"):
    """A cached report as test_withholding builds one."""
    return {"protocol": {"id": number, "dokumentnummer": number, "datum": "2015-04-23",
                         "reviewed_digest": parsed["reviewed_digest"]},
            "agenda_items": [dict(index=t["index"], **dip.xml_top_fields(t)) for t in parsed["agenda_items"]],
            "xml_contributions": parsed.get("sitting_contributions", []),
            "xml_withheld_contributions": parsed.get("sitting_withheld_contributions", []),
            "validation_summary": {**dip.contribution_summary(parsed["agenda_items"], parsed.get("sitting_contributions")),
                                   **dip.protocol_cut.cut_summary(parsed, [])}}


class ReportTests(unittest.TestCase):
    # Value: protects=requirement 1 for the cached report JSON: a report cached before the entry and replayed under it
    #   (reparse_report_xml, the --offline path) holds none of the erased words, also not in xml_turn_diagnostics or a
    #   sitting-level Beitrag; fails_when=the replay keeps an old field or misses the sitting list; why_new=erase kind; seam=parser
    def test_a_replayed_report_holds_no_erased_text(self):
        body = (KUBICKI + '<p>Unser Gast.</p><name>Wolf Biermann:</name><p>Ein Lied für den Bundestag.</p>'
                + '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Danke.</p>' + rede("ID1", "11000001", "Meier"))
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        guest = {"sitting": "18/30", "rede_id": "N2", "redner_id": "", "kind": "name_ansprache", "reason": "Test.",
                 "name": "Wolf Biermann"}
        entries = [guest, erase("N2", "", "18/30", text_sha256=reviewed_units.text_sha256("Ein Lied für den Bundestag.")),
                   erase("ID1", "11000001", "18/30")]
        cached = report(dip.parse_protocol_xml(xml, reviewed=[guest]), "18/30")
        self.assertIn("Ein Lied", json.dumps(cached, ensure_ascii=False))
        dip.reparse_report_xml(cached, dip.parse_protocol_xml(xml, reviewed=entries))
        everything = json.dumps(cached, ensure_ascii=False)
        self.assertNotIn("Ein Lied", everything)
        self.assertNotIn("Rede von Meier", everything)
        self.assertEqual([c["rede_id"] for c in cached["xml_withheld_contributions"]], ["N2"])
        self.assertEqual(cached["validation_summary"]["withheld_rede_count"], 1)


GUEST = {"sitting": "18/30", "rede_id": "N2", "redner_id": "", "kind": "name_ansprache", "reason": "Test.", "name": "Wolf Biermann"}


def mixed_sitting():
    """18/30 with a guest's Ansprache outside any <rede>, a Rede with a Zwischenfrage, and a second such Rede."""
    body = (KUBICKI + '<p>Unser Gast.</p><name>Wolf Biermann:</name><p>Ein Lied für den Bundestag.</p>'
            + '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Danke.</p>'
            + rede("ID1", "11000001", "Meier", GRANTED + marker("11000001", "Meier") + "<p>Antwort von Meier.</p>")
            + rede("ID2", "11000002", "Zwei", GRANTED.replace("ob das stimmt", "ob das wirklich stimmt")
                   + marker("11000002", "Zwei") + "<p>Antwort von Zwei.</p>"))
    return (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
            f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')


def mixed_entries(xml):
    plain = dip.parse_protocol_xml(xml, reviewed=[GUEST])
    question = next(c for c in plain["agenda_items"][0]["contributions"] if c["rede_id"] == "nested:ID2:2")
    return [GUEST, erase("ID1", "11000001", "18/30"),
            erase("N2", "", "18/30", text_sha256=reviewed_units.text_sha256("Ein Lied für den Bundestag.")),
            erase("nested:ID2:2", "900", "18/30", text_sha256=reviewed_units.text_sha256(question["text"]))]


class StoreTests(unittest.TestCase):
    def persisted(self, entries):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "store.sqlite"
        conn = store.connect(path)
        self.addCleanup(conn.close)
        xml = mixed_sitting()
        store.persist_report(conn, report(dip.parse_protocol_xml(xml, reviewed=entries(xml)), "18/30"))
        conn.commit()
        return conn, path

    # Value: protects=D3 and requirement 2 in the store: an erased Rede is a withheld_units row with reason erased,
    #   NULL text and its counts, its turn NULL text; an erased Beitrag is a withheld_contributions row (TOP or
    #   sitting) with kind, key, speaker and counts, never in contributions; no row in the store holds an erased
    #   passage; fails_when=a table keeps text or a Beitrag lands in withheld_units; why_new=schema 18; seam=store
    def test_erased_units_are_stored_without_text(self):
        conn, _path = self.persisted(mixed_entries)
        row = conn.execute("SELECT rede_id, reason, reason_detail, xml_redner_id, speaker_name, word_count, nested_word_count, text "
                           "FROM withheld_units").fetchone()
        self.assertEqual(tuple(row), ("ID1", "erased", REASON, "11000001", "Meier", 6, 14, None))
        self.assertEqual([tuple(r) for r in conn.execute("SELECT marker, xml_redner_id, word_count, text FROM withheld_turns")],
                         [(2, "900", 14, None)])
        rows = [tuple(r) for r in conn.execute(
            "SELECT agenda_item_id IS NULL, kind, rede_id, reason, xml_redner_id, speaker_name, word_count, text "
            "FROM withheld_contributions ORDER BY rede_id")]
        self.assertEqual(rows, [(1, "ansprache", "N2", "erased", None, "Wolf Biermann", 5, None),
                                (0, "zwischenfrage", "nested:ID2:2", "erased", "900", "Gast", 15, None)])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM contributions").fetchone()[0], 0)
        dump = "\n".join(conn.iterdump())
        for passage in ("Ein Lied", "Antwort von Meier", "Rede von Meier", "ob das wirklich stimmt", "ob das stimmt"):
            self.assertNotIn(passage, dump)
        self.assertEqual(store.erased_rows_with_text(conn), [])
        # A replay replaces the sitting's erased Beiträge, the sitting-level one included.
        store.persist_report(conn, report(dip.parse_protocol_xml(mixed_sitting(), reviewed=[GUEST]), "18/30"))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM withheld_contributions").fetchone()[0], 0)

    # Value: protects=a withheld Rede's and an erased Beitrag's name on the Dossier carries the exact id its stored
    #   row has (no doubled "withheld-" prefix), also when the protocol id and the keys hold NBSP or a whitespace run
    #   that persist_store cleans; fails_when=the page builds its anchor from the raw key while the row is built from
    #   the cleaned one, or the span id repeats its prefix; why_new=TODOS "The erased-Beitrag anchor uses raw keys,
    #   the stored row cleaned ones"; seam=store+render; no_claim=a parser emits such keys today (it does not)
    def test_a_withheld_name_carries_its_stored_rows_id_for_a_key_with_whitespace(self):
        xml = mixed_sitting()
        cached = report(dip.parse_protocol_xml(xml, reviewed=mixed_entries(xml)), " 18/30\xa0")
        item = cached["agenda_items"][0]
        [unit] = item["xml_withheld"]
        [beitrag] = item["xml_withheld_contributions"]
        [guest] = cached["xml_withheld_contributions"]
        unit["rede_id"], beitrag["rede_id"], guest["rede_id"] = "ID\xa0 1", " nested:ID2:2\xa0", "N\xa02"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        store.persist_report(conn, cached)
        [(unit_id, unit_key)] = conn.execute("SELECT id, rede_id FROM withheld_units").fetchall()
        rows = dict(conn.execute("SELECT rede_id, id FROM withheld_contributions").fetchall())
        self.assertEqual((unit_key, sorted(rows)), ("ID 1", ["N 2", "nested:ID2:2"]))
        self.assertIn(f'<span id="{unit_id}">Meier (SPD): Text auf Verlangen entfernt</span>',
                      dossier_page.render_top_withheld(item, cached["protocol"]))
        self.assertIn(f'<span id="{rows["nested:ID2:2"]}">Gast (Grüne), Zwischenfrage</span>',
                      dossier_page.render_withheld_contributions(item, cached["protocol"]))
        self.assertIn(f'<span id="{rows["N 2"]}">Wolf Biermann, Ansprache</span>',
                      dossier_page.render_withheld_contributions(cached, cached["protocol"]))
        # A card whose parent key differs from the row's raw key only in whitespace still finds it (D2).
        item["xml_contributions"] = [*item["xml_contributions"], {
            "kind": "zwischenfrage", "rede_id": "nested:ID9:2", "sequence": 99, "parent_rede_id": "nested:ID2:2",
            "speaker": {"display_name": "Gast"}}, {
            "kind": "kurzintervention", "rede_id": "ID8", "sequence": 98, "parent_rede_id": "ID 1",
            "speaker": {"display_name": "Gast"}}]
        cards = dossier_page.render_contribution_details(item, cached["protocol"], None)
        self.assertIn(f'<a href="#{rows["nested:ID2:2"]}">Enthaltender Beitrag</a> (Text auf Verlangen entfernt)', cards)
        self.assertIn(f'<a href="#{unit_id}">Bezugsrede</a> (Text auf Verlangen entfernt)', cards)

    # Value: protects=D2: one query finds an erased row that holds text in each of the three tables, which the gate
    #   and the export both refuse on; fails_when=a table is left out of the shared query; why_new=schema 18; seam=store
    def test_erased_rows_with_text_finds_each_table(self):
        conn, path = self.persisted(mixed_entries)
        for table, where in (("withheld_units", "rede_id = 'ID1'"), ("withheld_turns", "marker = 2"),
                             ("withheld_contributions", "rede_id = 'N2'")):
            with self.subTest(table):
                conn.execute(f"UPDATE {table} SET text = 'Wortlaut' WHERE {where}")
                conn.commit()
                [hit] = store.erased_rows_with_text(conn)
                self.assertIn(table, hit)
                self.assertEqual(gate.erased_rows_with_text(path), [hit])
                conn.execute(f"UPDATE {table} SET text = NULL WHERE {where}")
                conn.commit()
        self.assertEqual(gate.erased_rows_with_text(path), [])

    # Value: protects=D3: the gate flags an erased Beitrag that is also a stored Beitrag (by key, or by its place for a
    #   Fragestunde turn); fails_when=an erased Beitrag is counted unnoticed; why_new=schema 18; seam=store
    def test_the_gate_flags_an_erased_beitrag_also_counted(self):
        conn, path = self.persisted(mixed_entries)
        self.assertEqual(gate.erased_beitrag_also_counted(path), [])
        conn.execute("INSERT INTO contributions(id, protocol_id, agenda_item_id, kind, rede_id, sequence, created_at, updated_at) "
                     "SELECT 'c1', protocol_id, agenda_item_id, kind, rede_id, sequence, 'x', 'x' FROM withheld_contributions "
                     "WHERE rede_id = 'nested:ID2:2'")
        conn.commit()
        self.assertEqual(gate.erased_beitrag_also_counted(path), ["18/30 nested:ID2:2"])

    # Value: protects=TODOS (v), D3: the gate flags an erased Beitrag that is also a stored Rede in speeches, whose text
    #   counts there; fails_when=the shared query reads contributions only, so the gate and the export pass it;
    #   why_new=the test above stores the duplicate as a Beitrag; seam=store
    def test_the_gate_flags_an_erased_beitrag_also_stored_as_a_rede(self):
        conn, path = self.persisted(mixed_entries)
        conn.executescript("CREATE TEMP TABLE dup AS SELECT * FROM speeches WHERE rede_id = 'ID2'; "
                           "UPDATE dup SET id = 'dup', rede_id = 'N2', sequence = 999; "
                           "INSERT INTO speeches SELECT * FROM dup; DROP TABLE dup;")
        conn.commit()
        self.assertEqual(gate.erased_beitrag_also_counted(path), ["18/30 N2"])
        self.assertEqual(store.erased_beitraege_also_counted(conn), ["18/30 N2"])

    # Value: protects=D3 for the Fragestunde branch of the gate query: a stored Beitrag with no key is the erased turn
    #   when TOP and sequence agree, and another turn of the TOP is not; fails_when=the place match is dropped (a
    #   counted Fragestunde turn passes unnoticed) or loosened to the TOP alone (every Fragestunde erasure flags);
    #   why_new=the existing test reaches only the key branch; seam=none; no_claim=the key branch (test above)
    def test_the_gate_flags_a_counted_fragestunde_turn_by_its_place(self):
        conn, path = self.persisted(mixed_entries)
        conn.execute("UPDATE withheld_contributions SET rede_id = 'fragestunde:1:7', kind = 'fragestunde_frage', "
                     "sequence = 7 WHERE rede_id = 'nested:ID2:2'")
        conn.commit()
        insert = ("INSERT INTO contributions(id, protocol_id, agenda_item_id, kind, rede_id, sequence, created_at, updated_at) "
                  "SELECT 'c1', protocol_id, agenda_item_id, 'fragestunde_frage', NULL, ?, 'x', 'x' FROM withheld_contributions "
                  "WHERE rede_id = 'fragestunde:1:7'")
        conn.execute(insert, (8,))
        conn.commit()
        self.assertEqual(gate.erased_beitrag_also_counted(path), [])
        conn.execute("UPDATE contributions SET sequence = 7")
        conn.commit()
        self.assertEqual(gate.erased_beitrag_also_counted(path), ["18/30 fragestunde:1:7"])

    # Value: protects=run_gate counts the owner's store before the replay that upgrades it: a store without the schema 18
    #   withheld_contributions table reads as None, and counts the erased Beiträge once present; fails_when=store_counts
    #   queries the table unconditionally (OperationalError on a schema 17 store); why_new=the existing test drops only
    #   the schema 12 tables; seam=none
    def test_counts_a_store_from_before_the_erased_beitraege(self):
        conn, path = self.persisted(mixed_entries)
        conn.execute("CREATE TABLE IF NOT EXISTS facts (id TEXT)")  # the facts engine's table, which persist alone leaves out
        conn.commit()
        self.assertEqual(gate.store_counts(path)["withheld_contributions"], 2)
        conn.execute("DROP TABLE withheld_contributions")
        conn.commit()
        self.assertIsNone(gate.store_counts(path)["withheld_contributions"])

    # Value: protects=D8 in the gate: an erased Rede with no Redner-ID passes only when it carries a DIP identity or
    #   its entry names none; fails_when=the gate makes units without a Redner-ID impossible to erase, or lets an erased
    #   row bind no one silently; why_new=D8; seam=store
    def test_the_no_redner_id_check_passes_an_erased_row_without_identity_only_by_its_entry(self):
        conn, path = self.persisted(mixed_entries)
        conn.execute("UPDATE withheld_units SET xml_redner_id = NULL")
        conn.commit()
        self.assertEqual(gate.withheld_without_redner_id(path), ["18/30 ID1"])
        conn.execute("UPDATE withheld_units SET dip_person_id = '1828'")
        conn.commit()
        self.assertEqual(gate.withheld_without_redner_id(path), [])
        conn.execute("UPDATE withheld_units SET dip_person_id = NULL")
        conn.commit()
        reviewed_units.use([erase("ID1", "", "18/30")])
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        self.assertEqual(gate.withheld_without_redner_id(path), [])

    # Value: protects=D8 in the gate: only an erased Rede passes on a DIP identity; a refused or reviewed Rede of a
    #   speaker with no Redner-ID binds no one in erste-reden when that identity has no mps row, so the owner reads it;
    #   fails_when=a refused non-MdB Rede passes unread; why_new=code review of 2026-11-29; seam=store
    def test_the_no_redner_id_check_passes_a_dip_identity_only_for_an_erased_row(self):
        conn, path = self.persisted(mixed_entries)
        conn.execute("UPDATE withheld_units SET xml_redner_id = NULL, dip_person_id = '1828', reason = 'reviewed'")
        conn.commit()
        self.assertEqual(gate.withheld_without_redner_id(path), ["18/30 ID1"])
        conn.execute("UPDATE withheld_units SET reason = 'erased'")
        conn.commit()
        self.assertEqual(gate.withheld_without_redner_id(path), [])

    # Value: protects=D8: an erased Rede of a dip: speaker stores that identity, so erste-reden can bind it;
    #   fails_when=dip_person_id is dropped at persist; why_new=schema 18; seam=store
    def test_an_erased_dip_speaker_keeps_the_dip_identity(self):
        senator = {"sitting": "18/30", "rede_id": "N2", "redner_id": "dip:1828", "kind": "name_rede", "reason": "Test.",
                   "name": "Jutta Blankau-Rosenfeldt, Senatorin (Hamburg)"}
        body = ('<name>Vizepräsidentin Edelgard Bulmahn: </name><p>Das Wort hat Senatorin Blankau-Rosenfeldt.</p>'
                '<name>Jutta Blankau-Rosenfeldt, Senatorin (Hamburg) : </name>\n<p>Eine Rede zur Sache mit Inhalt.</p>')
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        fingerprint = reviewed_units.text_sha256("Eine Rede zur Sache mit Inhalt.")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(conn.close)
        store.persist_report(conn, report(dip.parse_protocol_xml(
            xml, reviewed=[senator, erase("N2", "dip:1828", "18/30", text_sha256=fingerprint)]), "18/30"))
        self.assertEqual(tuple(conn.execute("SELECT xml_redner_id, dip_person_id, text FROM withheld_units").fetchone()),
                         (None, "1828", None))
        # An erased Rede stores what its record says it would be (schema 19).
        self.assertEqual(conn.execute("SELECT would_be FROM withheld_units").fetchone()[0], "speech")

    # Value: protects=a schema 18 store (withheld_units without would_be) is refused with the repersist instruction, so
    #   erste-reden never reads a store that cannot tell a withheld Beitrag from a withheld Rede; fails_when=initialize
    #   stamps 19 on a store whose withheld units carry no would_be; why_new=schema 19; seam=store
    def test_a_schema_18_store_is_refused(self):
        conn, _path = self.persisted(lambda xml: [GUEST])
        store.require_current_schema(conn)
        conn.execute("ALTER TABLE withheld_units DROP COLUMN would_be")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            store.require_current_schema(conn)

    # Value: protects=a schema 17 store (withheld_units without dip_person_id) is refused with the repersist instruction;
    #   fails_when=initialize stamps 18 on a store with no withheld_contributions; why_new=schema 18; seam=store
    def test_a_schema_17_store_is_refused(self):
        conn, _path = self.persisted(lambda xml: [GUEST])
        store.require_current_schema(conn)
        conn.execute("ALTER TABLE withheld_units DROP COLUMN dip_person_id")
        with self.assertRaisesRegex(RuntimeError, "Old build-store schema.*--offline --repersist"):
            store.require_current_schema(conn)


def page_text(page):
    """A rendered page with its tags removed: the line as a reader sees it."""
    return re.sub(r"<[^>]+>", "", page)


class SiteTests(unittest.TestCase):
    # Value: protects=the Dossier names an erased Rede's speaker and says its text is removed, and stops pointing at
    #   withheld_units for a text that is not there; fails_when=the line claims the text is kept; why_new=erase kind; seam=render
    def test_the_dossier_says_an_erased_redes_text_is_removed(self):
        erased = dip.xml_top_fields(dip.parse_protocol_xml(THREE, reviewed=[erase("R2", "102")])["agenda_items"][0])
        line = page_text(dossier_page.render_top_withheld(erased, {"id": "18/7"}))
        self.assertIn("Zurückgehalten, nicht mitgezählt (1 Rede): Zwei (SPD): Text auf Verlangen entfernt", line)
        self.assertNotIn("Text und Grund in withheld_units", line)
        both = dip.xml_top_fields(dip.parse_protocol_xml(
            THREE, reviewed=[erase("R2", "102"), withhold("R1", "101")])["agenda_items"][0])
        line = page_text(dossier_page.render_top_withheld(both, {"id": "18/7"}))
        self.assertIn("Eins (SPD): auf der geprüften Liste; Zwei (SPD): Text auf Verlangen entfernt", line)
        self.assertIn("Text und Grund in withheld_units, außer wo der Text auf Verlangen entfernt ist", line)
        # Value: protects=the Reden line names a merged record's speaker as the cards do (derive.undouble);
        #   fails_when=withheld_speaker_name reverts to the raw display_name and prints "SvenjaSvenja SchulzeSchulze";
        #   why_new=TODOS "No test pins the undoubled name on the withheld lines"; seam=none; no_claim=whitespace-only names
        doubled = {"xml_withheld": [{"reason": "erased", "would_be": "speech",
                                     "speaker": {"display_name": "SvenjaSvenja SchulzeSchulze", "fraktion": "SPD"}}]}
        line = page_text(dossier_page.render_top_withheld(doubled, {"id": "18/7"}))
        self.assertIn("(1 Rede): Svenja Schulze (SPD): Text auf Verlangen entfernt", line)
        self.assertNotIn("SvenjaSvenja", line)
        # Value: protects=a name or Fraktion holding markup is escaped inside its span on the Reden line;
        #   fails_when=the per-entry esc() goes and the name's text becomes page markup; why_new=TODOS "No test pins
        #   the escaping of a name on the withheld lines"; seam=render
        from stable_ids import withheld_occurrence_id
        marked = {"xml_withheld": [{"reason": "erased", "rede_id": "R9",
                                    "speaker": {"display_name": 'A & <B> "C"', "fraktion": "X&Y"}}]}
        line = dossier_page.render_top_withheld(marked, {"id": "18/7"})
        self.assertIn(f'<span id="{withheld_occurrence_id("18/7", "R9")}">'
                      'A &amp; &lt;B&gt; &quot;C&quot; (X&amp;Y): Text auf Verlangen entfernt</span>', line)
        self.assertNotIn("<B>", line)

    # Value: protects=D1 (owner, 2026-12-06): an erased Beitrag is named in its TOP with its kind, without its text, and
    #   points at withheld_contributions; two read in Protokoll order; fails_when=the erased Kurzintervention leaves no
    #   trace on the page, or its words reach it; why_new=TODOS (c); seam=render
    # Value (extension): protects=the Beiträge line undoubles a merged record's name, and a page with no Beitrag outside
    #   a TOP opens no sitting section; fails_when=the line prints "GastGast ZweiZwei", or the section's condition renders
    #   an empty "Beiträge ohne gesicherte TOP-Zuordnung" on every page; why_new=TODOS undoubled-name gap, and no test
    #   asserted the section absent; seam=none; no_claim=placement order of the line within the TOP card
    def test_the_dossier_names_an_erased_beitrag_in_its_top(self):
        import render_html as html
        from stable_ids import withheld_contribution_id
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        [unit] = [c for c in base["agenda_items"][0]["contributions"] if c["rede_id"] == "ID216604700"]
        page = store_fixture.dossier(report(dip.parse_protocol_xml(xml, reviewed=[ERASE_MOVED]), "21/66"))
        self.assertIn("Auf Verlangen entfernt, nicht mitgezählt (1 Beitrag): Lorenz Gösta Beutin (Die Linke), "
                      "Kurzintervention. Grund in withheld_contributions.", page_text(page))
        self.assertNotIn(html.esc(unit["text"][:60]), page)
        self.assertIn(f'<span id="{withheld_contribution_id("21/66", ERASE_MOVED["rede_id"])}">', page)
        self.assertNotIn("ohne gesicherte TOP-Zuordnung", page)
        rows = [{"kind": "ansprache", "rede_id": "N9", "sequence": 9, "reason": "erased",
                 "speaker": {"display_name": "GastGast ZweiZwei"}},
                {"kind": "kurzintervention", "rede_id": "R3", "sequence": 3, "reason": "erased",
                 "speaker": {"display_name": "Eins Eins", "fraktion": "SPD"}}]
        line = dossier_page.render_withheld_contributions({"index": 1, "xml_withheld_contributions": rows}, {"id": "18/7"})
        self.assertIn("(2 Beiträge): Eins Eins (SPD), Kurzintervention; Gast Zwei, Ansprache. "
                      "Grund in withheld_contributions.", page_text(line))
        self.assertNotIn("GastGast", line)
        # Value: protects=a name or Fraktion holding markup is escaped inside its span on the Beiträge line;
        #   fails_when=the per-entry esc() goes; why_new=TODOS "No test pins the escaping of a name on the withheld
        #   lines"; seam=render
        marked = [{"kind": "kurzintervention", "rede_id": "R9", "sequence": 1, "reason": "erased",
                   "speaker": {"display_name": 'A & <B> "C"', "fraktion": "X&Y"}}]
        marked_line = dossier_page.render_withheld_contributions({"index": 1, "xml_withheld_contributions": marked}, {"id": "18/7"})
        self.assertIn(f'<span id="{withheld_contribution_id("18/7", "R9")}">'
                      'A &amp; &lt;B&gt; &quot;C&quot; (X&amp;Y), Kurzintervention</span>', marked_line)
        self.assertNotIn("<B>", marked_line)
        self.assertEqual(line.count('<span id="withheld-contribution-v'), 2)

    # Value: protects=D1/D2 (owner, 2026-12-06): a sitting whose only Beitrag without a TOP was erased still opens the
    #   section "Beiträge ohne gesicherte TOP-Zuordnung" and names it there; fails_when=the section needs a stored
    #   Beitrag to render and the erased guest Ansprache vanishes, or its words reach the page; why_new=TODOS (c); seam=render
    def test_the_dossier_opens_the_sitting_section_for_a_lone_erased_beitrag(self):
        body = (KUBICKI + '<p>Unser Gast.</p><name>Wolf Biermann:</name><p>Ein Lied für den Bundestag.</p>'
                + '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Danke.</p>' + rede("ID1", "11000001", "Meier"))
        xml = (f'<dbtplenarprotokoll wahlperiode="18" sitzung-nr="30"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
               f'<p klasse="T_NaS">Haushaltsgesetz 2014</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')
        fingerprint = reviewed_units.text_sha256("Ein Lied für den Bundestag.")
        parsed = dip.parse_protocol_xml(xml, reviewed=[GUEST, erase("N2", "", "18/30", text_sha256=fingerprint)])
        page = store_fixture.dossier(report(parsed, "18/30"))
        from stable_ids import withheld_contribution_id
        self.assertIn(f'<span id="{withheld_contribution_id("18/30", "N2")}">', page)
        self.assertIn("Beiträge ohne gesicherte TOP-Zuordnung", page)
        self.assertIn("Wolf Biermann, Ansprache", page_text(page))
        self.assertNotIn("Schriftliche Beiträge", page)
        self.assertNotIn("Ein Lied", page)

    # Value: protects=a TOP whose only unit is an erased Beitrag points at the line above it instead of saying the XML
    #   has no Reden and nothing else; fails_when=the card says "Keine Reden im XML" beside the erased line; why_new=TODOS (c); seam=render
    # Value (extension): protects=a TOP with no erased Beitrag prints no erased-Beitrag line; fails_when=the empty guard
    #   in render_withheld_contributions goes and every TOP card reads "Auf Verlangen entfernt, nicht mitgezählt
    #   (0 Beiträge)"; why_new=no test reached the empty branch (mutant survived test_erase and test_a1_followups);
    #   seam=none; no_claim=the sitting section's own guard (pinned in test_the_dossier_names_an_erased_beitrag_in_its_top)
    def test_a_top_with_only_an_erased_beitrag_points_above(self):
        import render_html as html
        row = {"kind": "kurzintervention", "rede_id": "R3", "sequence": 3, "reason": "erased",
               "speaker": {"display_name": "Eins Eins", "fraktion": "SPD"}}
        item = {"index": 1, "xml_withheld_contributions": [row]}
        self.assertIn("Keine Reden; weitere Beiträge siehe oben", dossier_page.render_speech_details(item, html.item_stats(item)))
        for empty in ({"index": 1}, {"index": 1, "xml_withheld_contributions": []}):
            self.assertIn("Keine Reden im XML", dossier_page.render_speech_details(empty, html.item_stats(empty)))
            self.assertEqual(dossier_page.render_withheld_contributions(empty, {"id": "18/7"}), "")

    # Value: protects=D3 (owner, 2026-12-06): a stored Befragung answer whose containing Beitrag was erased links to the
    #   erased Beitrag's name in the line and says its text is removed; fails_when=the card silently loses
    #   "Enthaltender Beitrag", or the link and the line disagree on the id; why_new=TODOS (c); seam=render
    def test_a_turn_whose_beitrag_was_erased_links_to_its_line(self):
        from stable_ids import contribution_occurrence_id, withheld_contribution_id
        xml = (_support.FIXTURES / "a1-historical-18-84.xml").read_text(encoding="utf-8")
        base = dip.parse_protocol_xml(xml, reviewed=[])
        top = next(t for t in base["agenda_items"] if any(c["rede_id"] == "ID1808400600" for c in t["contributions"]))
        host = next(c for c in top["contributions"] if c["rede_id"] == "ID1808400600")
        parsed = dip.parse_protocol_xml(xml, reviewed=[erase("ID1808400600", dip.unit_identity(host["speaker"]), "18/84")])
        item = dict(index=top["index"], **dip.xml_top_fields(parsed["agenda_items"][top["index"] - 1]))
        answer = next(c for c in item["xml_contributions"] if c["rede_id"] == "nested:ID1808400600:2")
        key = contribution_occurrence_id("18/84", None, answer["sequence"], answer["rede_id"])
        cards = dossier_page.render_contribution_details(item, {"id": "18/84"}, None)
        self.assertNotIn('id="contribution-contribution-', cards)
        start = cards.index(f'id="{key}"')
        card = cards[start:cards.index("</details>", start)]
        anchor = withheld_contribution_id('18/84', 'ID1808400600')
        self.assertIn(f'<a href="#{anchor}">Enthaltender Beitrag</a> (Text auf Verlangen entfernt)', card)
        line = dossier_page.render_withheld_contributions(item, {"id": "18/84"})
        self.assertIn(f'<span id="{anchor}">', line)
        self.assertIn("Dr. Petra Sitte (DIE LINKE), Frage in der Befragung der Bundesregierung", page_text(line))


    # Value: protects=D1 (owner, 2026-12-07: „zurückgehalten“) and D2: a Kurzintervention and its Erwiderung stay
    #   stored when the Rede they answer is withheld (ADR 0005) or erased (ADR 0007), and each card links to that
    #   Rede's name on the withheld-Reden line, saying it is withheld or its text removed; fails_when=the card silently
    #   loses „Bezugsrede“, the link and the line disagree on the id, or the label repeats the reason's long clause;
    #   why_new=TODOS "A Kurzintervention or Erwiderung whose Rede was withheld loses its Bezugsrede link without a
    #   word" (11 cards in the 2026-11-30 store); seam=render; no_claim=a parent in another TOP or at sitting level
    # Value (extension): protects=the card links the withheld Rede it answers, not any withheld Rede of the TOP, and a
    #   card whose parent is in no unit of the TOP links nothing; fails_when=the withheld branch links the first or last
    #   withheld row whatever its key; why_new=TODOS "Parent-link tests on a Beitrag card miss four cases" (1); seam=render
    def test_a_kurzintervention_links_to_its_withheld_bezugsrede(self):
        from stable_ids import contribution_occurrence_id, withheld_occurrence_id
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        anchor = withheld_occurrence_id("21/66", "ID216604600")
        for entry, note in ((withhold("ID216604600", "11004038", "21/66"), "zurückgehalten"),
                            (erase("ID216604600", "11004038", "21/66"), "Text auf Verlangen entfernt")):
            with self.subTest(entry["kind"]):
                decoys = [withhold("ID216604500", "11004752", "21/66"), withhold("ID216604900", "11004659", "21/66")]
                parsed = dip.parse_protocol_xml(xml, reviewed=[entry, *decoys])
                item = dict(index=1, **dip.xml_top_fields(parsed["agenda_items"][0]))
                self.assertEqual([row["rede_id"] for row in item["xml_withheld"]],
                                 ["ID216604500", "ID216604600", "ID216604900"])
                orphan = {"kind": "kurzintervention", "sequence": 99, "rede_id": "ID999", "parent_rede_id": "ID998",
                          "speaker": {}, "paragraphs": ["Text."]}
                item["xml_contributions"] = [*item["xml_contributions"], orphan]
                cards = dossier_page.render_contribution_details(item, {"id": "21/66"}, None)
                start = cards.index(f'id="{contribution_occurrence_id("21/66", None, 99, "ID999")}"')
                card = cards[start:cards.index("</details>", start)]
                self.assertNotIn('href="#', card)
                self.assertNotIn("Bezugsrede", card)
                for rid in ("ID216604700", "ID216604800"):
                    [c] = [c for c in item["xml_contributions"] if c["rede_id"] == rid]
                    start = cards.index(f'id="{contribution_occurrence_id("21/66", None, c["sequence"], rid)}"')
                    card = cards[start:cards.index("</details>", start)]
                    self.assertIn(f'<a href="#{anchor}">Bezugsrede</a> ({note})', card)
                line = dossier_page.render_top_withheld(item, {"id": "21/66"})
                self.assertIn(f'<span id="{anchor}">Dr. Thomas Gebhart (CDU/CSU): ', line)

    # Value: protects=a Beitrag card names and links its parent by what the parent is: „Enthaltende Rede“ for a
    #   nested turn (a Zwischenfrage among them) in a counted Rede, „Bezugsrede“ for a Kurzintervention, „Enthaltender Beitrag“ for a
    #   turn in a stored Beitrag, each to that card's id, and a key differing only in whitespace on either side still
    #   finds its parent; fails_when=parent_label is fixed to one wording or reads the raw rede_id, a parent branch is
    #   dropped, or either side of a lookup compares raw keys; why_new=TODOS "Parent-link tests on a Beitrag card miss
    #   four cases" (2, 3) and "Two parent lookups on a Beitrag card still compare raw keys"; seam=render
    def test_a_beitrag_card_labels_and_links_its_parent_by_kind(self):
        import render_html as html
        from stable_ids import contribution_occurrence_id
        def turn(kind, sequence, rede_id, parent=None):
            return {"kind": kind, "sequence": sequence, "rede_id": rede_id, "parent_rede_id": parent,
                    "speaker": {}, "paragraphs": ["Text."]}
        r1, r2 = {"rede_id": "R1"}, {"rede_id": " R2\xa0"}
        item = {"index": 1, "xml_speakers": [r1, r2], "xml_contributions": [
            turn("zwischenfrage", 1, "nested:R1:1", "R1"),
            turn("befragung_antwort", 2, "\xa0nested:R1:2", "R1"),
            turn("kurzintervention", 3, "K1", " R1\xa0"),
            turn("befragung_frage", 4, "B1"),
            turn("befragung_antwort", 5, "nested:B1:2", "B1\xa0"),
            turn("zwischenfrage", 6, "nested:R2:1", "R2"),
            turn("befragung_frage", 7, "B2\xa0"),
            turn("befragung_antwort", 8, "nested:B2:2", "B2"),
            turn("erwiderung", 9, "nested:K1:2", "R1")]}  # 18/42: printed in K1, answers for R1
        cards = dossier_page.render_contribution_details(item, {"id": "21/1"}, None)
        def card(sequence, rede_id):
            start = cards.index(f'id="{contribution_occurrence_id("21/1", None, sequence, rede_id)}"')
            return cards[start:cards.index("</details>", start)]
        speech1, speech2 = html.speech_anchor(item, r1, 0), html.speech_anchor(item, r2, 1)
        beitrag1, beitrag2 = (contribution_occurrence_id("21/1", None, 4, "B1"), contribution_occurrence_id("21/1", None, 7, "B2"))
        for sequence, rede_id, link in ((1, "nested:R1:1", f'<a href="#{speech1}">Enthaltende Rede</a>'),
                                        (2, "nested:R1:2", f'<a href="#{speech1}">Enthaltende Rede</a>'),
                                        (3, "K1", f'<a href="#{speech1}">Bezugsrede</a>'),
                                        (5, "nested:B1:2", f'<a href="#{beitrag1}">Enthaltender Beitrag</a>'),
                                        (6, "nested:R2:1", f'<a href="#{speech2}">Enthaltende Rede</a>'),
                                        (8, "nested:B2:2", f'<a href="#{beitrag2}">Enthaltender Beitrag</a>'),
                                        (9, "nested:K1:2", f'<a href="#{speech1}">Bezugsrede</a>')):
            with self.subTest(rede_id):
                self.assertIn(link, card(sequence, rede_id))
        self.assertIn(f'id="{beitrag1}"', cards)
        self.assertIn(f'id="{beitrag2}"', cards)
        self.assertEqual(speech2, "speech-1-R2")

    # Value: protects=a card whose withheld parent would not be a Rede (would_be other than "speech", e.g. a unit read as
    #   a Zwischenfrage) calls it „Bezugseinheit“, as withheld_noun calls it „Einheit“ on the line it links to; one
    #   that would be a Rede keeps „Bezugsrede“; a nested turn of such a unit (an erased one keeps its turns) calls it
    #   „Enthaltende Einheit“, or „Enthaltende Rede“ where it would be a Rede; fails_when=the card calls every withheld
    #   parent a Rede (TODOS.md "reads_as" item 8), or a nested turn's withheld parent loses „Enthaltende“;
    #   why_new=no stored card points at such a unit yet (22 in the replay of 2026-12-06); seam=render
    def test_a_card_names_a_withheld_parent_by_what_it_would_be(self):
        from stable_ids import contribution_occurrence_id, withheld_occurrence_id
        for kind, rede_id, unit_label, rede_label in (("kurzintervention", "K1", "Bezugseinheit", "Bezugsrede"),
                                                      ("zwischenfrage", "nested:W1:3", "Enthaltende Einheit", "Enthaltende Rede")):
            for would_be in ("beitrag", "speech", "own_words"):
                label = rede_label if would_be == "speech" else unit_label
                item = {"index": 1, "xml_speakers": [],
                        "xml_contributions": [{"kind": kind, "sequence": 2, "rede_id": rede_id, "parent_rede_id": "W1",
                                               "speaker": {}, "paragraphs": ["Text."]}],
                        "xml_withheld": [{"rede_id": "W1", "sequence": 1, "reason": "reviewed", "would_be": would_be}]}
                cards = dossier_page.render_contribution_details(item, {"id": "21/1"}, None)
                start = cards.index(f'id="{contribution_occurrence_id("21/1", None, 2, rede_id)}"')
                card = cards[start:cards.index("</details>", start)]
                with self.subTest(rede_id=rede_id, would_be=would_be):
                    self.assertIn(f'<a href="#{withheld_occurrence_id("21/1", "W1")}">{label}</a> (zurückgehalten)', card)

    # Value: protects=a card whose parent key is blank links nothing, rather than the withheld row whose key is also
    #   blank; fails_when=the parent lookup runs on a whitespace-only key and the withheld id functions read both as None;
    #   why_new=TODOS "A whitespace-only parent key could match a withheld row with a blank key"; seam=render
    def test_a_blank_parent_key_links_nothing(self):
        item = {"index": 1,
                "xml_contributions": [{"kind": "kurzintervention", "sequence": 1, "rede_id": "K1",
                                       "parent_rede_id": " \xa0 ", "speaker": {}, "paragraphs": ["Text."]}],
                "xml_withheld": [{"reason": "withheld", "rede_id": None, "speaker": {}}],
                "xml_withheld_contributions": [{"kind": "kurzintervention", "rede_id": "", "sequence": 2,
                                                "reason": "erased", "speaker": {}}]}
        cards = dossier_page.render_contribution_details(item, {"id": "21/1"}, None)
        self.assertIn('id="contribution-v1-', cards)
        for absent in ('href="#', "Bezugsrede", "Enthaltender Beitrag"):
            self.assertNotIn(absent, cards)

    # Value: protects=on a whole Dossier page the card's „Bezugsrede“ link and the withheld line's span carry one id, so
    #   the link lands; fails_when=dossier.page passes the cards and render_top_withheld different protocols; why_new=TODOS
    #   "Parent-link tests on a Beitrag card miss four cases" (4); seam=render
    def test_a_dossier_page_links_a_kurzintervention_to_its_withheld_rede(self):
        from stable_ids import withheld_occurrence_id
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        page = store_fixture.dossier(report(dip.parse_protocol_xml(
            xml, reviewed=[withhold("ID216604600", "11004038", "21/66")]), "21/66"))
        anchor = withheld_occurrence_id("21/66", "ID216604600")
        self.assertIn(f'<a href="#{anchor}">Bezugsrede</a>', page)
        self.assertIn(f'<span id="{anchor}">', page)


def unit(rede_id, reason, number="18/7", would_be="speech"):
    return {"document_number": number, "rede_id": rede_id, "reason": reason, "would_be": would_be}


def nested(rede_id, marker, number="18/7"):
    """A withheld_nested_reden entry: the turn at ``marker`` of a withheld unit, read as a whole Rede."""
    return {"document_number": number, "rede_id": rede_id, "marker": marker}


def release(current, previous, beitraege=(), previous_beitraege=(), nested_reden=(), previous_nested_reden=()):
    fmt = release_changes.NESTED_LIST_FORMAT
    return release_changes.assemble(
        version="2026.11.02", released=date(2026, 11, 2),
        manifest={"tag": "2026.11.02", "export_format": fmt, "withheld_reden": list(current),
                  "withheld_beitraege": list(beitraege), "withheld_nested_reden": list(nested_reden)},
        previous_manifest={"tag": "2026.11.01", "export_format": fmt, "withheld_reden": list(previous),
                           "withheld_beitraege": list(previous_beitraege),
                           "withheld_nested_reden": list(previous_nested_reden)},
        authored={"summary": "Test."})


#: The Kurzintervention fixture's own <rede> ID216604700: under KIND_REDE the erase entry withholds a Rede,
#: without it an erased Beitrag.
KIND_REDE = {"sitting": "21/66", "rede_id": "ID216604700", "redner_id": "11004672", "kind": "rede", "reason": "Test."}
ERASE_MOVED = erase("ID216604700", "11004672", "21/66")


def kurzintervention_lists(*entries):
    """The (withheld_reden, withheld_beitraege) manifest lists of the Kurzintervention fixture parsed under ``entries``."""
    parsed = dip.parse_protocol_xml((_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8"),
                                    reviewed=list(entries))
    items = [dip.xml_top_fields(top) for top in parsed["agenda_items"]]
    reden = [row for item in items for row in item.get("xml_withheld", [])]
    beitraege = [row for item in items for row in item.get("xml_withheld_contributions", [])]
    beitraege += parsed.get("sitting_withheld_contributions", [])
    return tuple([unit(row["rede_id"], row["reason"], "21/66") for row in rows] for rows in (reden, beitraege))


#: The words that open the three groups of the cap's refusal.
GROUP_WITHHELD = "Withheld or erased"
GROUP_NOW_WITHHELD = "No longer listed as erased, now withheld for another reason"
GROUP_UNLISTED = "No longer listed as erased under this key"


def cap_groups(problem):
    """The keys the cap's refusal names as (withheld or erased, no longer listed as erased but now withheld for
    another reason, no longer listed as erased under this key)."""
    rest, _, unlisted = problem.partition(GROUP_UNLISTED)
    rest, _, now_withheld = rest.partition(GROUP_NOW_WITHHELD)
    withheld = rest.partition(GROUP_WITHHELD)[2]
    return tuple(set(re.findall(r"\d+/\d+:[\w:]+", part)) for part in (withheld, now_withheld, unlisted))


class ReleaseTests(unittest.TestCase):
    # Value: protects=D10 (O5): a key whose reason turns to erased, or back, is listed in the changelog (machine and
    #   Markdown, with nothing added or released), counts against the cap and is named for --confirm-withheld, whose
    #   message no longer sends the owner to a text that is gone; fails_when=the key-set diff lets the erasure ship
    #   silently; why_new=erase kind; seam=release
    def test_a_change_of_reason_to_or_from_erased_is_listed_and_capped(self):
        reviewed, erased = unit("R1", "reviewed"), unit("R1", "erased")
        changes = release([erased], [reviewed])
        self.assertEqual((changes["withheld_reden_added"], changes["withheld_reden_released"]), ([], []))
        self.assertEqual(changes["withheld_reason_changed"], [{**erased, "previous_reason": "reviewed"}])
        markdown = release_changes.render_markdown(changes)
        self.assertIn("Grund geändert: 18/7 R1 (reviewed → erased)", markdown)
        back = release([reviewed], [erased])
        self.assertEqual(back["withheld_reason_changed"], [{**reviewed, "previous_reason": "erased"}])
        # Two others newly withheld plus the change: three, over the cap. A key that turned to erased is
        # still listed as erased, so it is named with the newly withheld ones.
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        over = release([erased, *others], [reviewed])
        problem = publish.withheld_cap_problem(over, [])
        self.assertEqual(cap_groups(problem), ({"18/7:R1", "18/7:R2", "18/7:R3"}, set(), set()))
        self.assertNotIn(GROUP_UNLISTED, problem)
        self.assertNotIn("read each in withheld_units", problem)
        self.assertIsNone(publish.withheld_cap_problem(over, ["18/7:R1", "18/7:R2", "18/7:R3"]))
        # One that turned from erased is named apart (TODOS (o)), with the read its text now needs (TODOS (w)).
        problem = publish.withheld_cap_problem(release([reviewed, *others], [erased]), [])
        self.assertEqual(cap_groups(problem), ({"18/7:R2", "18/7:R3"}, {"18/7:R1"}, set()))
        # A change between two reasons that keep the text is no erasure.
        self.assertEqual(release([unit("R1", "refused_nested_contribution")], [reviewed])["withheld_reason_changed"], [])

    # Value: protects=TODOS "Store gate: compare each stored withheld_units.would_be" (release tooling): an edited
    #   reads_as flips a withheld unit's would_be (and moves erste-reden) with its reason unchanged; the release lists
    #   the flip on its own (machine and Markdown) and does not count it against the cap, since it withholds no new
    #   text. A key whose reason and would_be both change is in both lists and counts once; fails_when=the flip ships
    #   with nothing in changes.json or CHANGES.md, or counts toward WITHHELD_CAP; why_new=the manifest carried only
    #   the reason; seam=release
    def test_a_change_of_would_be_is_listed_and_not_capped(self):
        speech, beitrag = unit("R1", "reviewed"), unit("R1", "reviewed", would_be="beitrag")
        changes = release([beitrag], [speech])
        self.assertEqual(changes["withheld_would_be_changed"], [{**beitrag, "previous_would_be": "speech"}])
        for name in ("withheld_reden_added", "withheld_reden_released", "withheld_reason_changed",
                     "withheld_beitraege_added", "withheld_beitraege_released"):
            self.assertEqual(changes[name], [], name)
        markdown = release_changes.render_markdown(changes)
        self.assertIn("Zurückgehaltene Einheiten", markdown)
        self.assertNotIn("Zurückgehaltene Reden", markdown)
        self.assertIn("- Einordnung geändert: 18/7 R1 (speech → beitrag)", markdown)
        self.assertNotIn("Grund geändert", markdown)
        self.assertEqual(release_changes.capped_units(changes), {})
        # Two others newly withheld plus the flip: two at the cap, so nothing to confirm.
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        self.assertIsNone(publish.withheld_cap_problem(release([beitrag, *others], [speech]), []))
        # Reason and would_be both changed: each list says its own true line, and the cap counts the key once.
        erased = unit("R1", "erased", would_be="beitrag")
        both = release([erased], [speech])
        self.assertEqual(both["withheld_reason_changed"], [{**erased, "previous_reason": "reviewed"}])
        self.assertEqual(both["withheld_would_be_changed"], [{**erased, "previous_would_be": "speech"}])
        self.assertEqual(list(release_changes.capped_units(both)), ["18/7 R1"])
        markdown = release_changes.render_markdown(both)
        self.assertIn("Grund geändert: 18/7 R1 (reviewed → erased)", markdown)
        self.assertIn("Einordnung geändert: 18/7 R1 (speech → beitrag)", markdown)

    # Value: protects=TODOS "Withheld Reden and nested readings" item 14: a nested turn newly read as a whole Rede of
    #   another speaker raises the withheld-Reden count, so the release lists it by sitting, Rede-ID and marker, with no
    #   unit added or changed; fails_when=the count rises between two releases and CHANGES.md says nothing;
    #   why_new=the manifest listed units only; seam=release
    def test_a_nested_rede_that_newly_counts_is_listed(self):
        unit_r1 = unit("R1", "reviewed")
        changes = release([unit_r1], [unit_r1], nested_reden=[nested("R1", 2), nested("R1", 10), nested("R1", 3)],
                          previous_nested_reden=[nested("R1", 2)])
        self.assertEqual(changes["withheld_nested_reden_added"], [nested("R1", 3), nested("R1", 10)])
        self.assertEqual(changes["withheld_nested_reden_removed"], [])
        for name in ("withheld_reden_added", "withheld_reden_released", "withheld_reason_changed", "withheld_would_be_changed"):
            self.assertEqual(changes[name], [], name)
        markdown = release_changes.render_markdown(changes)
        self.assertIn("\nReden anderer Redner in zurückgehaltenen Einheiten (siehe withheld_turns):\n\n"
                      "- unter diesem Schlüssel neu als zurückgehaltene Rede gezählt: 18/7 R1, Marker 3\n"
                      "- unter diesem Schlüssel neu als zurückgehaltene Rede gezählt: 18/7 R1, Marker 10\n", markdown)
        self.assertNotIn("Zurückgehaltene Einheiten", markdown)
        self.assertNotIn("nicht mehr als zurückgehaltene Rede gezählt", markdown)

    # Value: protects=item 14: a nested Rede whose reading was removed or changed lowers the count, so its key is listed
    #   as no longer counted; the line speaks of the key, since a renumbered marker moves it without a new reading;
    #   fails_when=the count falls with nothing in changes.json or CHANGES.md; why_new=as above; seam=release
    def test_a_nested_rede_that_no_longer_counts_is_listed(self):
        unit_r1 = unit("R1", "reviewed")
        changes = release([unit_r1], [unit_r1], previous_nested_reden=[nested("R1", 2)])
        self.assertEqual((changes["withheld_nested_reden_added"], changes["withheld_nested_reden_removed"]),
                         ([], [nested("R1", 2)]))
        markdown = release_changes.render_markdown(changes)
        self.assertIn("- unter diesem Schlüssel nicht mehr als zurückgehaltene Rede gezählt: 18/7 R1, Marker 2\n", markdown)
        self.assertNotIn("neu als zurückgehaltene Rede gezählt", markdown)

    # Value: protects=item 14: a changed reading (another turn of the same unit is now the Rede) leaves the count as it
    #   was and still shows both keys; two equal lists give no block; fails_when=the diff compares counts or unit keys
    #   instead of markers, or prints an empty block on every release; why_new=as above; seam=release
    def test_a_changed_nested_reading_names_both_markers(self):
        unit_r1 = unit("R1", "reviewed")
        changes = release([unit_r1], [unit_r1], nested_reden=[nested("R1", 3)], previous_nested_reden=[nested("R1", 2)])
        self.assertEqual((changes["withheld_nested_reden_added"], changes["withheld_nested_reden_removed"]),
                         ([nested("R1", 3)], [nested("R1", 2)]))
        markdown = release_changes.render_markdown(changes)
        self.assertIn("neu als zurückgehaltene Rede gezählt: 18/7 R1, Marker 3\n"
                      "- unter diesem Schlüssel nicht mehr als zurückgehaltene Rede gezählt: 18/7 R1, Marker 2\n", markdown)
        same = release([unit_r1], [unit_r1], nested_reden=[nested("R1", 3)], previous_nested_reden=[nested("R1", 3)])
        self.assertEqual((same["withheld_nested_reden_added"], same["withheld_nested_reden_removed"]), ([], []))
        self.assertNotIn("Reden anderer Redner", release_changes.render_markdown(same))

    # Value: protects=owner decision 2026-12-19 (ADR 0005, D9): a nested Rede that newly counts is listed, not capped: the
    #   owner wrote the reading and it withholds no new text, so two new units plus a nested Rede stay at the cap;
    #   fails_when=a nested key reaches capped_units and a release asks to confirm what --confirm-withheld cannot name;
    #   why_new=as above; seam=release
    def test_a_nested_rede_is_never_capped(self):
        new_units = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        changes = release([unit("R1", "reviewed"), *new_units], [unit("R1", "reviewed")],
                          nested_reden=[nested("R1", 3), nested("R2", 2)], previous_nested_reden=[nested("R1", 2)])
        self.assertEqual(set(release_changes.capped_units(changes)), {"18/7 R2", "18/7 R3"})
        self.assertIsNone(publish.withheld_cap_problem(changes, []))

    # Value: protects=TODOS (j), owner 2026-11-29: a released erased Rede counts against the cap and is named for
    #   --confirm-withheld as a released erased Beitrag is, since a withdrawn erase entry ships the words again; a
    #   released Rede withheld for any other reason still does not count. TODOS (o): the refusal names the units no
    #   longer listed as erased apart from the rest, omits an empty group and names no confirmed key;
    #   fails_when=removing an erase entry passes with no confirmation, or the owner is sent to the register to check an
    #   erasure that was lifted; why_new=the cap counted erased Beiträge released but not erased Reden; seam=release
    def test_a_released_erased_rede_is_capped(self):
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        over = release(others, [unit("R1", "erased")])
        problem = publish.withheld_cap_problem(over, [])
        self.assertIn("3 withheld units", problem)
        self.assertEqual(cap_groups(problem), ({"18/7:R2", "18/7:R3"}, set(), {"18/7:R1"}))
        self.assertIsNone(publish.withheld_cap_problem(over, ["18/7:R1", "18/7:R2", "18/7:R3"]))
        self.assertIsNone(publish.withheld_cap_problem(release(others, [unit("R1", "reviewed")]), []))
        # A released erased Rede, a released erased Beitrag and a change from erased, beside a newly withheld
        # Rede; the released reviewed R5 is in no group and not counted. R4, now withheld as reviewed, ships its
        # text in withheld_units and is named for the read (TODOS (w)).
        beitrag = unit("fragestunde:2:4", "erased", "21/6")
        mixed = release([unit("R2", "reviewed"), unit("R4", "reviewed")],
                        [unit("R1", "erased"), unit("R4", "erased"), unit("R5", "reviewed")], [], [beitrag])
        problem = publish.withheld_cap_problem(mixed, [])
        self.assertIn("4 withheld units", problem)
        self.assertEqual(cap_groups(problem), ({"18/7:R2"}, {"18/7:R4"}, {"18/7:R1", "21/6:fragestunde:2:4"}))
        self.assertNotIn("18/7:R5", problem)
        # A confirmed key appears nowhere, and an empty group goes with its heading.
        for confirmed, gone, kept in ((["18/7:R2"], GROUP_WITHHELD, GROUP_UNLISTED),
                                      (["18/7:R4"], GROUP_NOW_WITHHELD, GROUP_UNLISTED),
                                      (["18/7:R1", "21/6:fragestunde:2:4"], GROUP_UNLISTED, GROUP_WITHHELD)):
            with self.subTest(gone):
                problem = publish.withheld_cap_problem(mixed, confirmed)
                self.assertIn("4 withheld units", problem)
                self.assertIn(kept, problem)
                self.assertNotIn(gone, problem)
                for key in confirmed:
                    self.assertNotIn(key, problem)

    # Value: protects=TODOS (ag): the cap's cells the tests beside this one leave open: a newly erased Rede and a newly
    #   erased Beitrag each count and are named until confirmed, an erased Beitrag now a reviewed Rede passes once
    #   confirmed, and a released reviewed Rede named in --confirm-withheld stands in for no capped key;
    #   fails_when=a newly erased unit passes unconfirmed, a confirmed set still refuses, or confirming an uncounted key
    #   lets an unconfirmed erasure through; why_new=only the released and changed erasures had cells; seam=release
    def test_a_newly_erased_unit_is_capped_until_each_is_confirmed(self):
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        beitrag = unit("fragestunde:1:7", "erased", "21/6")
        for name, changes, keys in (
                ("a newly erased Rede", release([unit("R1", "erased"), *others], []), "18/7:R1"),
                ("a newly erased Beitrag", release(others, [], [beitrag], []), "21/6:fragestunde:1:7")):
            with self.subTest(name):
                problem = publish.withheld_cap_problem(changes, [])
                self.assertIn("3 withheld units", problem)
                self.assertEqual(cap_groups(problem), ({keys, "18/7:R2", "18/7:R3"}, set(), set()))
                self.assertNotIn(GROUP_UNLISTED, problem)
                self.assertIsNone(publish.withheld_cap_problem(changes, [keys, "18/7:R2", "18/7:R3"]))
        with self.subTest("(t) an erased Beitrag now a reviewed Rede, confirmed"):
            changes = release([{**beitrag, "reason": "reviewed"}, *others], [], [], [beitrag])
            self.assertIsNone(publish.withheld_cap_problem(changes, ["21/6:fragestunde:1:7", "18/7:R2", "18/7:R3"]))
        with self.subTest("a released reviewed Rede confirmed stands in for no capped key"):
            changes = release([unit("R1", "erased"), *others], [unit("R5", "reviewed")])
            problem = publish.withheld_cap_problem(changes, ["18/7:R5", "18/7:R2", "18/7:R3"])
            self.assertIn("3 withheld units", problem)
            self.assertEqual(cap_groups(problem), ({"18/7:R1"}, set(), set()))
            self.assertIsNone(publish.withheld_cap_problem(changes, ["18/7:R5", "18/7:R1", "18/7:R2", "18/7:R3"]))

    # Value: protects=TODOS (t), (w), ADR 0005: a key no longer listed as erased but now withheld as a Rede for another
    #   reason ships its text in withheld_units, so the refusal asks for that read, not only whether the erase entry was
    #   withdrawn on purpose; whether it left the erased Beiträge (t) or kept its key in withheld_reden (w);
    #   fails_when=the owner confirms a Rede whose text ships without being sent to read it; why_new=(o) split the
    #   groups by erased or not, not by what ships; seam=release
    def test_a_key_now_withheld_for_another_reason_is_named_for_the_read(self):
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        beitrag = unit("fragestunde:1:7", "erased", "21/6")
        for name, changes, key in (
                ("(t) an erased Beitrag now a reviewed Rede",
                 release([{**beitrag, "reason": "reviewed"}, *others], [], [], [beitrag]), "21/6:fragestunde:1:7"),
                ("(w) an erased Rede now reviewed", release([unit("R1", "reviewed"), *others], [unit("R1", "erased")]),
                 "18/7:R1")):
            with self.subTest(name):
                problem = publish.withheld_cap_problem(changes, [])
                self.assertIn("3 withheld units", problem)
                self.assertEqual(cap_groups(problem), ({"18/7:R2", "18/7:R3"}, {key}, set()))
                self.assertIn("then read its text in withheld_units, where it ships", problem)
                self.assertNotIn(GROUP_UNLISTED, problem)

    # Value: protects=TODOS (u): a key no longer listed as erased under its key may have been renumbered, or its
    #   sitting left the export, with the erase entry still in scripts/reviewed_units.json; the heading says so and
    #   what to confirm then, besides the withdrawn entry whose text ships again; fails_when=the owner reads every such
    #   key as a withdrawn entry and stops, or confirms, without knowing which; why_new=only the docstring named the
    #   causes; seam=release
    def test_a_key_no_longer_listed_as_erased_names_each_cause(self):
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        problem = publish.withheld_cap_problem(release(others, [unit("R1", "erased")]), [])
        self.assertEqual(cap_groups(problem), ({"18/7:R2", "18/7:R3"}, set(), {"18/7:R1"}))
        for words in ("names the unit under a new key, the key was renumbered and the unit stays erased under the new one",
                      "its sitting left the export and nothing of it ships",
                      "If the entry is gone, check that it was withdrawn on purpose: its text ships again"):
            self.assertIn(words, problem)

    # Value: protects=TODOS (l): a key that moves between the withheld Reden and the erased Beiträge (the rede Kind entry
    #   removed or added while the erase entry stays, read by the real parser) counts once and is named once, in both
    #   directions and after a reviewed Rede; and CHANGES.md says where the unit is listed now (TODOS (n)), not that
    #   it left; fails_when=the cap counts the two lists apart, over-asking and naming the key twice, or the changelog
    #   calls a still-erased unit released; why_new=the hand-made manifests above never list one key twice;
    #   seam=parser+release
    def test_a_key_that_moves_between_the_two_lists_counts_once(self):
        rede_erased, beitrag_erased = kurzintervention_lists(KIND_REDE, ERASE_MOVED), kurzintervention_lists(ERASE_MOVED)
        rede_reviewed = ([unit("ID216604700", "reviewed", "21/66")], [])
        self.assertEqual(rede_erased, ([unit("ID216604700", "erased", "21/66")], []))
        self.assertEqual(beitrag_erased, ([], [unit("ID216604700", "erased", "21/66")]))
        others = [unit("R2", "reviewed"), unit("R3", "reviewed")]
        confirmed = ["21/66:ID216604700", "18/7:R2", "18/7:R3"]
        to_beitrag = "jetzt als entfernter Beitrag geführt: 21/66 ID216604700 (zuvor: {})"
        for name, previous, current, line in (
                ("Rede to Beitrag", rede_erased, beitrag_erased, to_beitrag.format("erased")),
                ("Beitrag to Rede", beitrag_erased, rede_erased, "jetzt als entfernte Einheit geführt: 21/66 ID216604700"),
                ("reviewed Rede to Beitrag", rede_reviewed, beitrag_erased, to_beitrag.format("reviewed"))):
            with self.subTest(name):
                def moved(count):
                    return release(current[0] + others[:count], previous[0], current[1], previous[1])
                self.assertIsNone(publish.withheld_cap_problem(moved(1), []))
                problem = publish.withheld_cap_problem(moved(2), [])
                self.assertIn("3 withheld units", problem)
                self.assertEqual(problem.count("21/66:ID216604700"), 1)
                # A moved key is still listed as erased (TODOS (o)).
                self.assertEqual(cap_groups(problem), ({"21/66:ID216604700", "18/7:R2", "18/7:R3"}, set(), set()))
                markdown = release_changes.render_markdown(moved(1))
                self.assertIn(f"- {line}\n", markdown)
                for false in ("nicht mehr zurückgehalten: 21/66 ID216604700", "nicht mehr entfernt: 21/66 ID216604700",
                              "nicht mehr als entfernt geführt: 21/66 ID216604700"):
                    self.assertNotIn(false, markdown)
                self.assertIsNone(publish.withheld_cap_problem(moved(2), confirmed))

    # Value: protects=TODOS (n): CHANGES.md gives a released Rede the reason it had, and calls an erased unit that left
    #   its list, without moving to the other as erased, no longer listed as erased under this key, since it may be
    #   renumbered or now be withheld for another reason; fails_when=the reason is dropped, or the line claims the
    #   erasure ended; why_new=the moved cases are the test above; seam=release
    def test_the_changelog_says_what_a_released_unit_was(self):
        unlisted = "- unter diesem Schlüssel nicht mehr als entfernt geführt: "
        markdown = release_changes.render_markdown(release([], [unit("R1", "erased"), unit("R2", "reviewed")]))
        self.assertIn(unlisted + "18/7 R1 (zuvor: erased)\n", markdown)
        # TODOS (s): a non-erased Rede may still be withheld under a new key, or its sitting may have left the export,
        # so its line, like the erased one, speaks of the key only.
        self.assertIn("- unter diesem Schlüssel nicht mehr zurückgehalten: 18/7 R2 (zuvor: reviewed)\n", markdown)
        self.assertNotIn("- nicht mehr zurückgehalten", markdown)
        old, new = (unit(f"fragestunde:1:{n}", "erased", "21/6") for n in (7, 8))
        for name, changes, key in (
                ("a Beitrag now withheld as a reviewed Rede",
                 release([{**old, "reason": "reviewed"}], [], [], [old]), "21/6 fragestunde:1:7"),
                ("a renumbered unit", release([], [], [new], [old]), "21/6 fragestunde:1:7")):
            with self.subTest(name):
                markdown = release_changes.render_markdown(changes)
                self.assertIn(unlisted + key + "\n", markdown)
                self.assertNotIn("nicht mehr entfernt", markdown)
                self.assertNotIn("jetzt als entfernte", markdown)

    # Value: protects=D10 for Beiträge: the manifest's list of erased Beiträge gives the changelog its added and released
    #   keys, which count against the cap; a previous manifest before the list held none; fails_when=an erased Beitrag
    #   leaves contributions with no trace in the release; why_new=withheld_contributions; seam=release
    def test_erased_beitraege_are_listed_and_capped(self):
        beitrag = unit("fragestunde:2:4", "erased", "21/6")
        changes = release([], [], [beitrag])
        self.assertEqual(changes["withheld_beitraege_added"], [beitrag])
        self.assertIn("Beitrag entfernt: 21/6 fragestunde:2:4", release_changes.render_markdown(changes))
        over = release([unit("R1", "reviewed"), unit("R2", "reviewed")], [], [beitrag])
        self.assertIn("21/6:fragestunde:2:4", publish.withheld_cap_problem(over, []))
        self.assertEqual(release([], [], [], [beitrag])["withheld_beitraege_released"], [beitrag])
        # ADR 0007 "Releases": a released erased Beitrag counts against the cap and is
        # named for --confirm-withheld as an added one is.
        released_over = release([unit("R1", "reviewed"), unit("R2", "reviewed")], [], [], [beitrag])
        self.assertIn("21/6:fragestunde:2:4", publish.withheld_cap_problem(released_over, []))
        older = release_changes.assemble(
            version="2026.11.02", released=date(2026, 11, 2),
            manifest={"tag": "2026.11.02", "export_format": release_changes.ERASED_LIST_FORMAT, "withheld_reden": [],
                      "withheld_beitraege": [beitrag]},
            previous_manifest={"tag": "2026.11.01", "export_format": release_changes.ERASED_LIST_FORMAT - 1,
                               "withheld_reden": []},
            authored={"summary": "Test.", "schema_changes": [
                {"table": "withheld_contributions", "column": None, "change": "table-added", "description": "x"}]})
        self.assertEqual(older["withheld_beitraege_added"], [beitrag])
        with self.assertRaisesRegex(release_changes.ChangesError, "withheld_beitraege"):
            release_changes.assemble(version="2026.11.02", released=date(2026, 11, 2),
                                     manifest={"tag": "2026.11.02", "withheld_reden": []}, previous_manifest=None, authored=None)


class EraseOneTests(unittest.TestCase):
    # Value: protects=T5: the corpus check erases one Rede and, apart, one Beitrag per TOP and passes an untouched
    #   sitting; fails_when=the erase mode reports a false difference; why_new=--kind erase; seam=check_withhold_one
    def test_an_untouched_sitting_passes_both_erase_sets(self):
        import check_withhold_one
        result = check_withhold_one.check_sitting_erase(THREE, [])
        self.assertEqual(result["erase-rede"], {"erased": 1, "problems": [], "refusals": []})
        self.assertEqual(result["erase-beitrag"], {"erased": 1, "problems": [], "refusals": []})
        real = check_withhold_one.check_sitting_erase(
            (_support.FIXTURES / "speech-kinds-befragung-fragestunde.xml").read_text(encoding="utf-8"), [])
        self.assertTrue(real and all(row["problems"] == [] for row in real.values()), real)
        self.assertEqual(real["erase-beitrag"]["erased"], 2)

    # Value: protects=D2 caveat and Performance 1: an expected D7 refusal is re-run TOP by TOP, so it is counted and
    #   named while every other TOP of the Sitzung is still checked. No treatment refuses today (D7 as amended
    #   2026-11-29), so the test lists merged_rede the way a future rule would be listed; fails_when=one refusal hides
    #   the other TOPs or counts as a failure; why_new=--kind erase; seam=check_withhold_one
    def test_a_d7_refusal_is_isolated_to_its_top(self):
        import check_withhold_one
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-43.xml").read_text(encoding="utf-8")
        # The excerpt holds one TOP; a second one shows that the refusal hides nothing else.
        second = f'<tagesordnungspunkt top-id="T9"><p klasse="T_NaS">Beratung</p>{rede("R1", "101", "Eins")}{rede("R2", "102", "Zwei")}</tagesordnungspunkt>'
        xml = xml.replace("</sitzungsverlauf>", second + "</sitzungsverlauf>", 1)
        base = dip.parse_protocol_xml(xml, reviewed=[])
        merged = next(t["index"] for t in base["agenda_items"]
                      if any(d["treatment"] == "merged_rede" for d in t["xml_turn_diagnostics"]))
        other = next(t for t in base["agenda_items"] if t["index"] != merged and t["speeches"])
        picks = {merged: "ID214301700", other["index"]: other["speeches"][0]["rede_id"]}
        with mock.patch.object(dip, "MOVED_OUT_TREATMENTS", frozenset({"merged_rede"})):
            row = check_withhold_one.check_erase_picks(xml, "21/43", [], base, picks)
        self.assertEqual(row["problems"], [])
        [refusal] = row["refusals"]
        self.assertIn("into ID214301600 (merged_rede", refusal)
        self.assertEqual(row["erased"], 1)
        # A difference the erasure does not explain is still a problem.
        forced = dip.parse_protocol_xml(xml, reviewed=[erase(picks[other["index"]], dip.unit_identity(other["speeches"][0]["speaker"]), "21/43")])
        forced["agenda_items"][other["index"] - 1]["speeches"][0]["text"] = "verändert"
        self.assertEqual(check_withhold_one.compare_erased(base, forced, {other["index"]: picks[other["index"]]}),
                         [f"{other['top_id']} R2: changed"])


    # Value: protects=TODOS "Withheld Reden and nested readings" item 10: the corpus check erases a unit a withhold entry
    #   names, moving the entry's reads_as and turns onto the erase entry as the conflict message tells, so the
    #   erase-reviewed pick set passes and the unit keeps its readings; fails_when=the erase entry is built without them
    #   (the erased unit loses its turn readings) or the withhold entry stays beside it (the conflict refusal);
    #   why_new=the pick sets only picked stored units, so the conflict was never reached; seam=check_withhold_one;
    #   no_claim=the real sittings (run --kind erase on 18/2, 18/83, 19/18)
    def test_a_reviewed_unit_is_erased_with_its_readings(self):
        import check_withhold_one
        held = {**withhold("R2", "102"), "reads_as": "rede", "turns": TURNS}
        xml = sitting(rede("R1", "101", "Eins"), nested_rede())
        result = check_withhold_one.check_sitting_erase(xml, [held])
        self.assertEqual(result["erase-reviewed"], {"erased": 1, "problems": [], "refusals": []})
        base = dip.parse_protocol_xml(xml, reviewed=[held])
        picked = check_withhold_one.erase_picks(base, "erase-reviewed")
        self.assertEqual(picked, {1: "R2"})
        # Without the readings the erased record would count differently: the comparison names it.
        lost = dip.parse_protocol_xml(xml, reviewed=[erase("R2", "102")])
        self.assertEqual(check_withhold_one.compare_erased(base, lost, picked), ["T1 R2: readings changed"])
        # Extended by /gstack-ship test coverage audit, 2026-12-19.
        # Value: protects=the erase corpus check names each reading an erased unit loses alone (unit, nested turn, own
        #   marker) and leaves the TOP's other withhold entry in force; fails_when=_readings stops comparing one of the
        #   three, or check_erase_picks drops entries it does not replace; why_new=the case above loses all three at
        #   once and lists one entry; seam=none; no_claim=the real sittings (synthetic XML)
        for part, changed in (("unit", {"reads_as": "kurzintervention", "turns": TURNS}),
                              ("nested turn", {"reads_as": "rede", "turns": {**TURNS, "2": "zwischenfrage"}}),
                              ("own marker", {"reads_as": "rede", "turns": {**TURNS, "5": "erklaerung"}})):
            with self.subTest(part):
                other = dip.parse_protocol_xml(xml, reviewed=[erase("R2", "102", **changed)])
                self.assertEqual(check_withhold_one.compare_erased(base, other, picked), ["T1 R2: readings changed"])
        two = sitting(rede("R1", "101", "Eins"), nested_rede(), rede("R3", "103", "Drei"))
        kept = check_withhold_one.check_sitting_erase(two, [held, {**withhold("R3", "103"), "reads_as": "rede"}])
        self.assertEqual(kept["erase-reviewed"], {"erased": 1, "problems": [], "refusals": []})
        # A sitting with no reviewed unit has no such pick set.
        self.assertNotIn("erase-reviewed", check_withhold_one.check_sitting_erase(THREE, []))

    # Value: protects=ADR 0007 D6 in the corpus check: a reviewed Beitrag whose withhold entry has no reads_as is erased
    #   into withheld_contributions, and the check passes it; with that erased Beitrag gone, or under another Kind, it
    #   names it; fails_when=compare_erased expects every withheld unit to stay in withheld; why_new=each of the 23
    #   entries has reads_as, so no sitting showed the false failure (Codex review, 2026-12-19); seam=check_withhold_one
    def test_a_reviewed_beitrag_without_reads_as_is_erased_into_the_withheld_contributions(self):
        import check_withhold_one
        xml = (_support.FIXTURES / "speech-kinds-kurzintervention.xml").read_text(encoding="utf-8")
        held = withhold("ID216604700", "11004672", "21/66")
        result = check_withhold_one.check_sitting_erase(xml, [held])
        self.assertEqual(result["erase-reviewed"], {"erased": 1, "problems": [], "refusals": []})
        base = dip.parse_protocol_xml(xml, reviewed=[held])
        picked = check_withhold_one.erase_picks(base, "erase-reviewed")
        forced = dip.parse_protocol_xml(xml, reviewed=[erase("ID216604700", "11004672", "21/66")])
        top = forced["agenda_items"][0]
        [record] = top["withheld_contributions"]
        label, plain = top["top_id"], frozenset({"ID216604700"})
        record["kind"] = "erwiderung"
        self.assertEqual(check_withhold_one.compare_erased(base, forced, picked, plain),
                         [f"{label} ID216604700: erased as erwiderung, withheld as kurzintervention"])
        top["withheld_contributions"] = []
        self.assertEqual(check_withhold_one.compare_erased(base, forced, picked, plain),
                         [f"{label}: erased Beiträge [], picked ID216604700"])
        # Another speaker's turn in it was withheld with it, and is stored as its own Beitrag once only the host is
        # erased; any other Beitrag that appears is still named.
        xml = (_support.FIXTURES / "a1-historical-18-84.xml").read_text(encoding="utf-8")
        plain_parse = dip.parse_protocol_xml(xml, reviewed=[])
        host = next(c for top in plain_parse["agenda_items"] for c in top["contributions"] if c["rede_id"] == "ID1808400600")
        identity = dip.unit_identity(host["speaker"])
        held = withhold("ID1808400600", identity, "18/84")
        result = check_withhold_one.check_sitting_erase(xml, [held])
        self.assertEqual(result["erase-reviewed"], {"erased": 1, "problems": [], "refusals": []})
        base = dip.parse_protocol_xml(xml, reviewed=[held])
        forced = dip.parse_protocol_xml(xml, reviewed=[erase("ID1808400600", identity, "18/84")])
        top = next(t for t in forced["agenda_items"] if t["withheld_contributions"])
        answer = next(c for c in top["contributions"] if c["rede_id"] == "nested:ID1808400600:2")
        top["contributions"].append({**answer, "rede_id": "nested:ID1808400600:9"})
        self.assertEqual(check_withhold_one.compare_erased(base, forced, {top["index"]: "ID1808400600"}, frozenset({"ID1808400600"})),
                         [f"{top['top_id']} nested:ID1808400600:9: appeared"])


KUBICKI = '<name>Vizepräsident Wolfgang Kubicki:</name>'


def owner(xml, rid):
    rede_element = next(r for r in dip.ET.fromstring(xml).iter("rede") if r.get("id") == rid)
    return dip.derive.first_redner_id(rede_element.find("./p[@klasse='redner']/redner").get("id"))


if __name__ == "__main__":
    unittest.main()
