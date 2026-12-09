"""How the parser reads text out of the Plenarprotokoll XML: the one whitespace
rule, the paragraph join and the walk that collects paragraphs (TODOS.md
"Paragraph breaks and block quotes: what the code review left open
(2026-11-23)", items 3 and 4). Every name that applies the rule keeps its own
edge behaviour (None, blank, non-str), pinned here through that name."""

import re
import sys
import unittest
import xml.etree.ElementTree as ET

import _support

import derive
import persist_store
import speech_kinds
import stable_ids
import validate_dip_protocol as dip

#: Every code point but the surrogates, each between two "x", in one string.
ALL_CODE_POINTS = "".join(f"x{chr(cp)}x" for cp in range(sys.maxunicode + 1) if not 0xD800 <= cp <= 0xDFFF)


def regex_rule(value):
    """The rule as the protocol readers wrote it before the shared module."""
    return re.sub(r"\s+", " ", value).strip()


class EdgeBehaviourTests(unittest.TestCase):
    # Value: protects=each name that collapses whitespace keeps its own answer for None, blank, 0 and a non-str once it
    #   delegates to one rule, so no stored key, id or text moves; fails_when=a delegating name changes its edge (blank to
    #   None, 0 to "0", a raise to a str); why_new=TODOS "Paragraph breaks and block quotes" item 3; seam=none
    def test_speech_kinds_clean_and_dip_clean_text(self):
        for clean in (speech_kinds._clean, dip.clean_text):
            with self.subTest(clean.__module__):
                for value in (None, "", 0, "  \t\n "):
                    self.assertEqual(clean(value), "")
                self.assertEqual(clean("a\xa0 \n b "), "a b")
                with self.assertRaises(AttributeError):
                    clean(5)

    def test_derive_clean_text(self):
        self.assertEqual(derive.clean_text(None), "")
        self.assertEqual(derive.clean_text(0), "0")
        self.assertEqual(derive.clean_text(5), "5")
        self.assertEqual(derive.clean_text(" \xa0\t "), "")
        self.assertEqual(derive.clean_text("a\xa0 \n b "), "a b")

    def test_key_text_and_persist_clean(self):
        for clean in (stable_ids.key_text, persist_store.clean):
            with self.subTest(clean.__module__):
                self.assertIsNone(clean(None))
                self.assertIsNone(clean(" \xa0\t "))
                self.assertEqual(clean(0), "0")
                self.assertEqual(clean("a\xa0 \n b "), "a b")


class ParagraphJoinTests(unittest.TestCase):
    # Value: protects=a stored wording collapses whitespace inside each paragraph, drops blank paragraphs and keeps one
    #   break between the rest; fails_when=a blank paragraph leaves an empty line or NBSP survives; why_new=the join moves
    #   module; seam=none
    def test_join_paragraphs(self):
        self.assertEqual(speech_kinds.join_paragraphs(["", " \xa0 ", "a  b", "c"]), "a b\nc")

    def test_clean_wording_keeps_breaks(self):
        self.assertEqual(persist_store.clean_wording(" a \xa0b\n\n c\t\n"), "a b\nc")
        self.assertIsNone(persist_store.clean_wording(" \n\xa0 "))
        self.assertIsNone(persist_store.clean_wording(None))


class RuleEquivalenceTests(unittest.TestCase):
    # Value: protects=the str.split rule the copies delegate to reads every code point as the regex the protocol readers
    #   used; fails_when=a Python version or a rewrite makes the two disagree on some whitespace character; why_new=the
    #   move relies on it; seam=none
    def test_split_rule_equals_the_regex_over_every_code_point(self):
        self.assertEqual(" ".join(ALL_CODE_POINTS.split()), regex_rule(ALL_CODE_POINTS))


SPEAKER = ('<p klasse="redner"><redner id="11000001"><name><vorname>Anna</vorname><nachname>Beck</nachname>'
           '<fraktion>SPD</fraktion></name></redner>Anna Beck (SPD):</p>')


def rede(body):
    return ET.fromstring(f'<rede id="ID2000100100">{body}</rede>')


class WalkSkipTests(unittest.TestCase):
    # Value: protects=an element the walk skips is still seen, so a repeated own speaker marker ends the open paragraph
    #   and an empty <p> changes nothing; fails_when=the walk pairs see with add and so stops seeing skipped elements;
    #   why_new=TODOS "Paragraph breaks and block quotes" item 4; seam=speech_segments
    def test_a_skipped_repeated_marker_ends_the_paragraph(self):
        text, _ = dip.speech_segments(rede(
            f'{SPEAKER}<p klasse="J">eins</p><kommentar>(Beifall)</kommentar>{SPEAKER}<p klasse="O">zwei</p>'))
        self.assertEqual(text.paragraphs, ["eins", "zwei"])

    def test_a_skipped_empty_paragraph_changes_nothing(self):
        text, _ = dip.speech_segments(rede(
            f'{SPEAKER}<p klasse="J">eins</p><kommentar>(Beifall)</kommentar><p klasse="O"/><p klasse="O">zwei</p>'))
        self.assertEqual(text.paragraphs, ["eins zwei"])


if __name__ == "__main__":
    unittest.main()
