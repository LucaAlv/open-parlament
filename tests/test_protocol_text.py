"""How the parser reads text out of the Plenarprotokoll XML: the one whitespace
rule, the paragraph join and the walk that collects paragraphs (TODOS.md
"Paragraph breaks and block quotes: what the code review left open
(2026-11-23)", items 3 and 4). Every name that applies the rule keeps its own
edge behaviour (None, blank, non-str), pinned here through that name."""

import ast
import re
import sys
import unittest
import xml.etree.ElementTree as ET

import _support

import derive
import persist_store
import protocol_text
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
        self.assertEqual(protocol_text.join_paragraphs(["", " \xa0 ", "a  b", "c"]), "a b\nc")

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

    def test_collapse_whitespace_is_that_rule(self):
        self.assertEqual(protocol_text.collapse_whitespace(ALL_CODE_POINTS), regex_rule(ALL_CODE_POINTS))
        self.assertEqual(protocol_text.collapse_whitespace(" a\xa0\u2003 \n b\t"), "a b")
        self.assertEqual(protocol_text.collapse_whitespace(" \xa0 "), "")


class LeafModuleTests(unittest.TestCase):
    # Value: protects=protocol_text imports only the standard library, so speech_kinds, protocol_cut and stable_ids can
    #   all import it without a cycle; fails_when=it imports a scripts module; why_new=the module is new; seam=parsed source
    def test_imports_only_the_standard_library(self):
        path = _support.SCRIPTS / "protocol_text.py"
        project = {module.stem for module in _support.SCRIPTS.glob("*.py")}
        imported = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        imported.discard("__future__")
        self.assertTrue(imported)
        self.assertEqual(imported & project, set())
        self.assertLessEqual(imported, set(sys.stdlib_module_names))


class ParagraphFlowWalkTests(unittest.TestCase):
    # Value: protects=walk yields every element, in order, and sees each as it yields it, so a caller cannot forget to see
    #   one it skips; fails_when=walk drops, reorders or sees an element after the caller acts on it; why_new=walk replaces
    #   hand-paired see calls; seam=ParagraphFlow
    def test_walk_yields_every_element_and_sees_it_first(self):
        root = ET.fromstring('<rede><p klasse="J">eins</p><kommentar>(Beifall)</kommentar><p klasse="O">zwei</p>'
                             '<p klasse="O">drei</p></rede>')
        flow = protocol_text.ParagraphFlow()
        paragraphs, yielded = [], []
        for child in flow.walk(root):
            yielded.append(child)
            if child.tag == "p":
                flow.add(child, child.text, paragraphs)
        self.assertEqual(yielded, list(root))
        # The O after the kommentar continues, the O after an O opens a paragraph.
        self.assertEqual(paragraphs, ["eins zwei", "drei"])

    def test_walk_is_lazy(self):
        root = ET.fromstring('<rede><p klasse="J">eins</p><kommentar/><p klasse="O">zwei</p></rede>')
        flow = protocol_text.ParagraphFlow()
        walk = flow.walk(root)
        paragraphs = []
        first = next(walk)
        flow.add(first, "eins", paragraphs)
        next(walk)  # the kommentar: seen now, not before
        third = next(walk)
        flow.add(third, "zwei", paragraphs)
        self.assertEqual(paragraphs, ["eins zwei"])


class FlatTextTests(unittest.TestCase):
    # Value: protects=SpeechText.flat_text is the own text on one line exactly as clean_text read it, so the four emit
    #   fields that used clean_text(own_text.text) keep their bytes; fails_when=flat_text keeps a break, a double space or
    #   NBSP; why_new=TODOS "Paragraph breaks and block quotes" item 3; seam=speech_segments
    def test_flat_text_equals_clean_text(self):
        text, _ = dip.speech_segments(rede(
            f'{SPEAKER}<p klasse="J">eins\xa0 zwei\t</p><p klasse="J"> </p><p klasse="J">drei\n  vier</p>'
            '<kommentar>(Beifall)</kommentar><p klasse="O">fünf</p>'))
        self.assertEqual(text.text, "eins zwei\ndrei vier fünf")
        self.assertEqual(text.flat_text, "eins zwei drei vier fünf")
        self.assertEqual(text.flat_text, dip.clean_text(text.text))

    def test_flat_text_of_an_empty_text(self):
        self.assertEqual(dip.SpeechText("", [], 0).flat_text, "")

    # Value: protects=the summons diagnostics' evidence in the parsed report keeps the own text on one line, as
    #   clean_text(own_text.text) wrote it; fails_when=a call site reads own_text.text and puts a line feed into it;
    #   why_new=no test read that evidence: a mutation to .text at either call site passed; seam=none; no_claim=procedural_candidate
    #   and the resumed check, which read single-paragraph texts here
    def test_summons_evidence_holds_the_own_text_on_one_line(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-43.xml").read_text(encoding="utf-8")
        own, _ = dip.speech_segments(ET.fromstring(xml).find(".//rede[@id='ID214301700']"))
        self.assertIn(protocol_text.PARAGRAPH_BREAK, own.text)  # two paragraphs, so a break could leak
        parsed = dip.parse_protocol_xml(xml, reviewed=[])
        evidence = [d["evidence"] for top in parsed["agenda_items"] for d in top["xml_turn_diagnostics"]
                    if str(d["evidence"]).startswith("summons ")]
        self.assertEqual({e.partition(": ")[0] for e in evidence}, {"summons request", "summons interruption"})
        for e in evidence:
            with self.subTest(e[:30]):
                self.assertEqual(e.partition(": ")[2], dip.clean_text(own.text))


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
