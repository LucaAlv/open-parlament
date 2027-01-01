"""How the parser reads text out of the Plenarprotokoll XML: the one whitespace
rule, the paragraph join and the walk that collects paragraphs (TODOS.md
"Paragraph breaks and block quotes: what the code review left open
(2026-11-23)", items 3 and 4). Every name that applies the rule keeps its own
edge behaviour (None, blank, non-str), pinned here through that name."""

import ast
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

import _support

import derive
import persist_store
import protocol_cut
import protocol_text
import speech_kinds
import stable_ids
import validate_dip_protocol as dip
import vote_link_review as review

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

    # Value: protects=the whitespace rule moves only together with the stamps that name the stored keys and texts it
    #   writes; fails_when=collapse_whitespace changes without a stamp bump, or a stamp is bumped without this pin (update
    #   both, then replay as README "Validate a data correction" says); why_new=TODOS "protocol_text" item 1: the rule was
    #   tied to the stamps only by a docstring; seam=none; no_claim=which stamp a given rule change needs
    def test_the_rule_is_pinned_next_to_the_stamps(self):
        self.assertEqual((stable_ids.KEY_VERSION, speech_kinds.VERSION), (1, 28))
        hostile = [
            ("a\xa0b", "a b"),  # NBSP
            ("a\u2028b", "a b"),  # line separator
            ("a\x1cb", "a b"), ("a\x1db", "a b"), ("a\x1eb", "a b"), ("a\x1fb", "a b"),  # information separators
            ("a\x85b", "a b"),  # next line
            ("a\u3000b", "a b"),  # ideographic space
            ("a\u200bb", "a\u200bb"),  # zero-width space: no whitespace, kept
            ("a" + " \t\n\r\xa0\u2003\x0b\x0c" * 12_500 + "b", "a b"),  # a 100,000-character run
            (" \t\n\xa0\u3000 ", ""),  # blank only
            ("\n\t a  b \xa0\r\n", "a b"),  # both ends
        ]
        for value, expected in hostile:
            with self.subTest(value[:12]):
                self.assertEqual(protocol_text.collapse_whitespace(value), expected)


class ReadProtocolTests(unittest.TestCase):
    """The text of a Plenarprotokoll XML as the Bundestag prints it: no invisible soft
    hyphen, no space lost after a mark. The words stand in the cached files; what the
    PDF prints was read for the ones named with a page."""

    SHY = "\u00ad"

    def _text(self, text: str, wahlperiode: str = "18", tag: str = "p") -> str:
        text = text.replace("¬", self.SHY)
        root = protocol_text.read_protocol(
            f'<dbtplenarprotokoll wahlperiode="{wahlperiode}" sitzung-nr="1"><{tag}>{text}</{tag}></dbtplenarprotokoll>')
        return protocol_text.printed_text(root.find(tag))

    def test_a_soft_hyphen_goes_and_the_word_stays_whole(self):
        for source, printed in (
            ("wenn der Generalin¬spekteur", "wenn der Generalinspekteur"),
            ("Frau Kramp-¬Karrenbauer", "Frau Kramp-Karrenbauer"),
            ("durch die ¬NATO-Truppen", "durch die NATO-Truppen"),
            ("https://bit.ly/¬2Ha03Ep", "https://bit.ly/2Ha03Ep"),
            ("(SSZ/PESCO)¬¬ einzurichten", "(SSZ/PESCO) einzurichten"),
            ("auf John Maynard ¬ Keynes", "auf John Maynard Keynes"),
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source), printed)

    def test_the_halves_of_a_divided_word_are_joined(self):
        for source, printed in (
            ("280 000 Be¬ schäftigte", "280 000 Beschäftigte"),  # 18/140, p. 13714
            ("an Grenz ¬ übergängen", "an Grenzübergängen"),
            ("In¬stru ¬ menten", "Instrumenten"),
            ("das Gem einde¬ verkehrsfinanzierungsgesetz", "das Gemeindeverkehrsfinanzierungsgesetz"),  # 18/228
            ("nur der Adres ¬sat ist falsch", "nur der Adressat ist falsch"),
            ("Als Blood &amp; Hon ¬our im Jahr", "Als Blood & Honour im Jahr"),  # 19/107
            ("des Verkehrs ¬infrastrukturfinanzierungsgesetzes", "des Verkehrsinfrastrukturfinanzierungsgesetzes"),
            # Divided after a hyphen of its own.
            ("Frau Schielke-¬ Ziesing hat es", "Frau Schielke-Ziesing hat es"),  # 19/80
            ("Dr. Marie-Agnes Strack-¬ Zimmermann [FDP]", "Dr. Marie-Agnes Strack-Zimmermann [FDP]"),  # 19/83, PDF
            ("noch einmal Norbert Walter- ¬Borjans", "noch einmal Norbert Walter-Borjans"),  # 18/156
            ("Nazanin Zaghari- ¬ Ratcliffe", "Nazanin Zaghari-Ratcliffe"),  # 18/189
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source), printed)

    def test_two_words_stay_two(self):
        for source, printed in (
            ("denn das Mantra¬ der schwarzen Null", "denn das Mantra der schwarzen Null"),  # 19/4
            ("das ¬iPhone auf den Markt", "das iPhone auf den Markt"),
            ("Des ¬miass m’r stoppe", "Des miass m’r stoppe"),
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source), printed)

    def test_the_hyphen_of_a_compound_stays_one(self):
        for source, printed in (
            ("innerhalb der NATO¬Kräfte", "innerhalb der NATO-Kräfte"),
            ("Annegret Kramp¬Karrenbauer", "Annegret Kramp-Karrenbauer"),
            ("am NATO¬geführten Einsatz", "am NATO-geführten Einsatz"),  # 19/4, PDF
            ("der EU-Mobilitäts¬Richtlinie", "der EU-Mobilitäts-Richtlinie"),
            ("Schnittstellen zum Steuer¬ und Sozialrecht", "Schnittstellen zum Steuer- und Sozialrecht"),
            ("Ausschuss für Außenhandels¬‑ und Wirtschaftsfragen", "Ausschuss für Außenhandels‑ und Wirtschaftsfragen"),
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source), printed)

    def test_a_name_written_as_one_word_gets_no_hyphen(self):
        for source in ("von Power¬Point-Präsentationen", "mit Prog¬Ress II", "im ARD-Deutschland¬Trend",
                       "Deutsches GeoForschungs¬Zentrum", "Lux¬Leaks", "Street¬Scooter GmbH",
                       "des 26. BAföG¬ÄndG", "www.ohchr.org/en/News¬Events/Pages", "Per¬Page", "Stellungnahme¬Asyl",
                       "Visa¬Einreise"):
            with self.subTest(source):
                self.assertEqual(self._text(source), source.replace("¬", ""))

    def test_a_space_lost_after_a_mark_comes_back(self):
        for source, printed in (
            ("gering ausgeprägt ist.Dort ist nur", "gering ausgeprägt ist. Dort ist nur"),  # 18/17
            ("eine Chance geben?Nein, es muss", "eine Chance geben? Nein, es muss"),  # 18/36
            ("Fachbehandlungen beenden“.Ich gehe", "Fachbehandlungen beenden“. Ich gehe"),  # 18/112
            ("Da kann ich sagen:Sie müssen", "Da kann ich sagen: Sie müssen"),
            ("sicherzustellen,dass", "sicherzustellen, dass"),
            ("unterfüttern;denn", "unterfüttern; denn"),
            ("– so ist es –,dass", "– so ist es –, dass"),
            # After an abbreviation, a number, a bracket or a hyphen.
            ("bei der CDU/CSU, der FDP,der LINKEN", "bei der CDU/CSU, der FDP, der LINKEN"),
            ("der Fraktion DIE LINKE:Die Verhandlungen", "der Fraktion DIE LINKE: Die Verhandlungen"),  # 18/36, PDF
            ("(Ulli Nissen [SPD]:Starbucks!)", "(Ulli Nissen [SPD]: Starbucks!)"),
            ("mit Nein haben gestimmt 70,Enthaltungen 51", "mit Nein haben gestimmt 70, Enthaltungen 51"),  # 18/36, PDF
            ("Rente mit 60,also auch", "Rente mit 60, also auch"),
            ("Drucksache 18/3183.Es gilt", "Drucksache 18/3183. Es gilt"),  # 18/66
            ("2.Mit der Wiederaufblähung", "2. Mit der Wiederaufblähung"),  # 18/89, PDF
            ("auch im Kunst-,Kultur- und", "auch im Kunst-, Kultur- und"),
            # Before a quotation mark, a dash or a word all in capitals.
            ("Antrag nur fordern,„die Ausstattung", "Antrag nur fordern, „die Ausstattung"),
            ("„Profiling“,„ganzheitliche", "„Profiling“, „ganzheitliche"),
            ("müsst ihr doch gar nicht.– Jetzt", "müsst ihr doch gar nicht. – Jetzt"),
            ("Tierdichte stimmt?– Und das", "Tierdichte stimmt? – Und das"),
            ("in der Mandatsbegründung steht:UNMISS ist", "in der Mandatsbegründung steht: UNMISS ist"),
            ("Und das läuft so:erste Lesung", "Und das läuft so: erste Lesung"),
            ("den Ausbau des ÖPNV:mindestens stündliche", "den Ausbau des ÖPNV: mindestens stündliche"),
            ("„Bail-in“ –.Das läppische", "„Bail-in“ –. Das läppische"),
            ("(Zuruf von der CDU/CSU:Wie geht es denn besser?)", "(Zuruf von der CDU/CSU: Wie geht es denn besser?)"),
            ("[CDU/CSU]:Wie geht es denn besser?", "[CDU/CSU]: Wie geht es denn besser?"),  # 19/15
            # WP 20 and 21.
            ("1.Der Bundesrat stellt fest", "1. Der Bundesrat stellt fest"),  # 20/120
            ("eine Regelung?“Starker Rechtsstaat", "eine Regelung?“ Starker Rechtsstaat"),  # 21/112
            ("auch an der Macht –,mit Blick", "auch an der Macht –, mit Blick"),  # 20/131
            ("in „taz,die tageszeitung“", "in „taz, die tageszeitung“"),  # 20/121
            ("ich zitiere –:„Eigentümer von", "ich zitiere –: „Eigentümer von"),  # 20/172
            ("Gerrit Huy,Ulrike Schielke-Ziesing", "Gerrit Huy, Ulrike Schielke-Ziesing"),  # 20/209
        ):
            for wahlperiode in ("18", "19", "20", "21"):
                with self.subTest(source, wahlperiode=wahlperiode):
                    self.assertEqual(self._text(source, wahlperiode), printed)

    def test_a_dot_between_two_capitals_is_a_lost_space_until_wp_19_and_a_name_after(self):
        for source, printed in (
            ("schon erwähnten Morbi-RSA.Mit diesem", "schon erwähnten Morbi-RSA. Mit diesem"),  # 18/34
            ("Defence and Space GmbH.Diese GmbH", "Defence and Space GmbH. Diese GmbH"),  # 18/73
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source, "18"), printed)
                self.assertEqual(self._text(source, "19"), printed)
        # A name no list holds yet.
        self.assertEqual(self._text("das Projekt Neue.Wege", "21"), "das Projekt Neue.Wege")
        for source, printed in (
            ("(Zuruf des Abg.Sebastian Hartmann [SPD])", "(Zuruf des Abg. Sebastian Hartmann [SPD])"),  # 20/149
            ("II.Zu den in der Antwort", "II. Zu den in der Antwort"),  # 20/146
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source, "20"), printed)

    def test_names_and_addresses_keep_their_dots(self):
        for source in ("Stadt.Land.Digital", "die Band Frei.Wild", "Belltower.News", "zum,Supergrundrecht’“", "„Covid.Ex“", "der Verein „Deutscher.Soldat.“",
                       "Kontext:Wochenzeitung", "die Bürger:innen", "www.Make-it.de", "e.V.", "g.U.", "Art.5", "2,5",
                       "www.faz.net/aktuell/waermedaemmung,waermedaemmung100.html",
                       # The rest of an address the file divides with spaces (18/65, 19/91).
                       "Meistver bauter-Daemmstoff-ist-brandgefaehrlich,waermedaemmung 224.html",
                       "Drohnen-Opfer-nicht-mehr-nennen;art1459,561396",
                       "re:publica", "„pro:connect“", "UR:BAN", "MARE:N", "NRW.BANK", "Straßen.NRW", "Weltnetz.TV", "DTEC.Bw",
                       "von A.Öcalan", "K.I.T.T.“", "LL.M.", "2 L 364/18.A", "Mue 15.2.Be 15/2", "1.a) Der", "D,L-Methadon", "0,x Prozent",
                       "H-1,STAREX,GRAND", "01.–15.06.2018", "Hannover Hbf.–Braunschweig", "Furth i. W.–Prag", "Schachtar“(rpl.kiev.ua",
                       "Überweisungsvorschlag:Ausschuss", "name@Bund.De", "z.B.", "Beta.Bund", "Content.Outlook", "Ext.Orga",
                       "Fam.Asyl", "PharmNet.Bund", "Pro!Afrika", "VorOrt.Vernetzt.Verbunden", "Wein.Schöner.Land"):
            for wahlperiode in ("18", "21"):
                with self.subTest(source, wahlperiode=wahlperiode):
                    self.assertEqual(self._text(source, wahlperiode), source)
        for source in ("„Aller.Land“,", "Balkon.Solar", "„Blickpunkt:Film“.", "„Frauen.Leben.Landwirtschaft.“", "ID.Buzz",
                       "„Logbuch:Netzpolitik“-Podcast", "(NRW.Energy4Climate):", "des Research.Table vom", "Sensor.Community",
                       "„Smarte.Land.Regionen“", "bei Table.Media", "Der im iga.Report 40"):
            with self.subTest(source):
                self.assertEqual(self._text(source, "20"), source)

    def test_a_compound_divided_after_its_hyphen_is_one_word(self):
        for source, printed in (
            ("deshalb seitens der CDU/CSU- Fraktion den", "deshalb seitens der CDU/CSU-Fraktion den"),  # 18/10
            ("Frau Winkelmeier- Becker", "Frau Winkelmeier-Becker"),
            ("in Sachsen- Anhalt", "in Sachsen-Anhalt"),
            ("die Investor-Staat- Schiedsverfahren", "die Investor-Staat-Schiedsverfahren"),
            ("im Rahmen der G‑7- Präsidentschaft", "im Rahmen der G‑7-Präsidentschaft"),  # 20/24
            ("die 40-, 50- und 60- Jährige", "die 40-, 50- und 60-Jährige"),  # 18/95
            ("das GKV- Finanzstruktur- und Qualitäts-Weiterentwicklungsgesetz", "das GKV-Finanzstruktur- und Qualitäts-Weiterentwicklungsgesetz"),
            ("über die Cloud-\n          Infrastruktur", "über die Cloud-Infrastruktur"),  # 20/71
            ("bei Abgeordneten des BÜND- NISSES 90/DIE GRÜNEN", "bei Abgeordneten des BÜNDNISSES 90/DIE GRÜNEN"),
        ):
            for wahlperiode in ("18", "21"):
                with self.subTest(source, wahlperiode=wahlperiode):
                    self.assertEqual(self._text(source, wahlperiode), printed)

    def test_a_hyphen_that_ends_a_word_keeps_its_space(self):
        for source in ("Bundes- und Landesebene", "Groß-, Mittel- und Kleinbetriebe",
                       "die Steuer - Das ist", "liebe Gen- Ich hätte mich fast versprochen",  # 20/122
                       "der sogenannten Kommerz- Kommerzionalisierung –",  # 20/48
                       "grundlegende Lese- Und Schreibfähigkeiten",  # 18/33
                       "(§ 356 -neu- KAGB)",  # 18/143
                       "(Zuruf des Abg- Gereon Bollmann [AfD])",  # 21/39
                       "an allen Entscheidungen- Gesamtschutzquote (in Prozent)"):  # 19/208, two lines of a table
            with self.subTest(source):
                self.assertEqual(self._text(source), source)

    def test_the_dash_between_two_notes_set_as_a_hyphen_is_a_dash(self):
        """In a ``<kommentar>`` a Fraktion ends a note, and the next one opens with a name or a word like "Zuruf"."""
        for source, printed in (
            ("(Beifall bei der SPD- Ulli Nissen [SPD]: Super!)", "(Beifall bei der SPD – Ulli Nissen [SPD]: Super!)"),  # 19/228
            ("(Zurufe von der CDU/CSU und der FDP- Gegenruf des Abg. Dr. Götz Frömming [AfD]: 30 000!)",
             "(Zurufe von der CDU/CSU und der FDP – Gegenruf des Abg. Dr. Götz Frömming [AfD]: 30 000!)"),  # 19/234
            ("(Beifall bei Abgeordneten der FDP- Zuruf des Abg. Martin Reichardt [AfD])",
             "(Beifall bei Abgeordneten der FDP – Zuruf des Abg. Martin Reichardt [AfD])"),  # 20/55
            ("(Beifall beim BÜNDNIS 90/DIE GRÜNEN- Kay-Uwe Ziegler [AfD]: Unwahrheiten!)",
             "(Beifall beim BÜNDNIS 90/DIE GRÜNEN – Kay-Uwe Ziegler [AfD]: Unwahrheiten!)"),  # 20/31
            ("(Beifall bei der FDP- Carsten Schneider [Erfurt] [SPD]: Wie viel?)",
             "(Beifall bei der FDP – Carsten Schneider [Erfurt] [SPD]: Wie viel?)"),  # 19/200
            ("(Beifall bei Abgeordneten der AfD- Stefan Schmidt [BÜNDNIS\u00a090/DIE GRÜNEN]: Fracking, ja?)",
             "(Beifall bei Abgeordneten der AfD – Stefan Schmidt [BÜNDNIS 90/DIE GRÜNEN]: Fracking, ja?)"),  # 21/67
            ("(Zuruf von der SPD: Und die CDU/CSU- Fraktion?)", "(Zuruf von der SPD: Und die CDU/CSU-Fraktion?)"),
            ("(Max Straubinger [CDU/CSU]: Das ist SPD- Politik [so geht es])", "(Max Straubinger [CDU/CSU]: Das ist SPD-Politik [so geht es])"),
        ):
            with self.subTest(source):
                self.assertEqual(self._text(source, tag="kommentar"), printed)

    def test_a_hyphen_before_a_note_word_is_no_dash_outside_a_stage_direction(self):
        self.assertEqual(self._text("Der SPD- Zuruf von Frau Nissen [SPD] war laut"), "Der SPD-Zuruf von Frau Nissen [SPD] war laut")

    def test_attributes_stay_as_the_file_has_them(self):
        """Ids, page numbers and links are keys, no wording."""
        root = protocol_text.read_protocol(
            '<dbtplenarprotokoll wahlperiode="18"><a href="x\u00ady ist.Dort">Kon\u00adtext</a></dbtplenarprotokoll>')
        self.assertEqual((root[0].get("href"), root[0].text), ("x\u00ady ist.Dort", "Kontext"))

    def test_the_tail_of_an_element_is_read_too(self):
        self.assertEqual(self._text("ein<a>wort</a>Kon¬text ist.Das gilt"), "einwortKontext ist. Das gilt")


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

    # Value: protects=the resumed-summons check reads the own text on one line, so the phrase is found when the print
    #   breaks the paragraph inside it; fails_when=the check's "unterbreche den eigenen Redner" regex reads own_text.text,
    #   where the break is a line feed; why_new=TODOS "protocol_text" item 2; seam=none; no_claim=procedural_candidate,
    #   which no input tells apart (TODOS)
    def test_the_resumed_summons_is_found_across_a_paragraph_break(self):
        xml = (_support.FIXTURES / "offline-v5/plenarprotokoll-21-43.xml").read_text(encoding="utf-8")
        phrase = "ich unterbreche den eigenen Redner"
        self.assertEqual(xml.count(phrase), 1)
        xml = xml.replace(phrase, 'ich unterbreche den</p><p klasse="J">eigenen Redner')
        parsed = dip.parse_protocol_xml(xml, reviewed=[])
        evidence = [d["evidence"] for top in parsed["agenda_items"] for d in top["xml_turn_diagnostics"]]
        self.assertTrue(any(str(e).startswith("summons request: ") for e in evidence))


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


#: A page anchor as the XML prints it where a new page begins inside a paragraph.
PAGE_ANCHOR = '<a typ="druckseitennummer" id="S23771"><seite>23771</seite></a>'


class PageAnchorReaderTests(unittest.TestCase):
    # Value: protects=each reader reads a page anchor's <seite> number as no word, as the stored text does;
    #   fails_when=the reader goes back to itertext(); why_new=TODOS "Annex guards" item 3: no test put an anchor in
    #   these four readers; seam=none; no_claim=held-store neutrality (proved by an old-against-new replay, not here)
    def test_speech_kinds_text_skips_the_page_number(self):
        self.assertEqual(speech_kinds._text(ET.fromstring(f"<nachname>Beck{PAGE_ANCHOR}</nachname>")), "Beck")

    def test_called_drucksachen_reads_no_page_number_into_the_drucksache(self):
        top = ET.fromstring(
            '<tagesordnungspunkt top-id="Zusatzpunkt 10"><p klasse="J">Abstimmung über den Antrag auf Drucksache '
            f'18/12639{PAGE_ANCHOR} der Fraktion DIE LINKE.</p></tagesordnungspunkt>')
        self.assertEqual(dip.called_drucksachen(top, heading="", speech_count=0), ["18/12639"])

    def test_first_edition_notice_reads_through_a_page_anchor(self):
        notice = ('Der gesamte und damit endgültige Stenografische Bericht der 99. Sitzung wird am '
                  f'{PAGE_ANCHOR}13. Oktober 2026 veröffentlicht.')
        root = ET.fromstring(
            '<dbtplenarprotokoll wahlperiode="21" sitzung-nr="99"><sitzungsverlauf>'
            '<rede id="ID1"><p><redner id="1"><name><nachname>Alt</nachname></name></redner></p></rede>'
            f'<p>{notice}</p></sitzungsverlauf></dbtplenarprotokoll>')
        self.assertEqual(protocol_cut.first_edition_notice(root)["announced"], "2026-10-13")

    def test_vote_link_review_text_skips_the_page_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plenarprotokoll-21-99.xml"
            path.write_text(f'<dbtplenarprotokoll><p>Mit Ja haben gestimmt{PAGE_ANCHOR} 380.</p></dbtplenarprotokoll>',
                            encoding="utf-8")
            self.assertEqual(review.protocol_text(path), "Mit Ja haben gestimmt 380.")


def chair_root(*paragraphs, tail=""):
    """A sitting whose one TOP holds the given chair paragraphs, ``tail`` after the last."""
    root = ET.fromstring('<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="TOP 1"/>'
                         '</sitzungsverlauf></dbtplenarprotokoll>')
    top = root.find("./sitzungsverlauf/tagesordnungspunkt")
    top.extend(paragraphs)
    paragraphs[-1].tail = tail
    return root


class BracketTests(unittest.TestCase):
    # Value: protects=a printed name loses its outermost bracket pairs, and a bracket inside one goes with it, so
    #   person_name_key and speech_kinds read "Beck (Köln (Nord))" as "Beck"; fails_when=an inner pair is dropped alone and
    #   leaves "(nord" and ")" as words, or an unmatched bracket is dropped; why_new=the function moved here from
    #   speech_kinds so derive can import it; the words rather than the exact spacing, and a pair between two words, from the
    #   name-key-hygiene leftovers; seam=none; no_claim=how many spaces a pair leaves
    def test_an_outermost_pair_goes_with_what_it_holds(self) -> None:
        for name, expected in (
            ("Beck (Köln (Nord))", ["Beck"]),
            ("Petra (A (B) (C)) Pau", ["Petra", "Pau"]),
            ("Heiko Heßenkemper (Univ Kyiv)", ["Heiko", "Heßenkemper"]),
            ("Heiko Heßenkemper", ["Heiko", "Heßenkemper"]),
            # A pair still separates the words around it.
            ("Beck(Köln)Pau", ["Beck", "Pau"]),
            ("", []),
        ):
            with self.subTest(name):
                self.assertEqual(protocol_text.without_brackets(name).split(), expected)

    # Value: protects=an unmatched bracket stays as text; fails_when=an unclosed "(" or a stray ")" is dropped with the
    #   words after it; why_new=the function moved here from speech_kinds; seam=none
    def test_an_unmatched_bracket_stays_as_text(self) -> None:
        for name in ("(ohne Klammerende", "Beck)", ") Beck (", "a)(b"):
            with self.subTest(name):
                self.assertEqual(protocol_text.without_brackets(name), name)

    # Value: protects=an unclosed "(" or stray ")" beside a matched pair stays as text while the pair drops; fails_when=the pair
    #   is cut from the first unclosed "(" (the old `[^)]` scan) or a stray ")" closes from the start; why_new=existing rows hold
    #   no pair beside an unmatched bracket; seam=none; no_claim=nested pairs (test above)
    def test_an_unmatched_bracket_beside_a_pair_stays_as_text(self) -> None:
        for name, expected in (("(ohne (Klammer) Ende", "(ohne   Ende"), ("A ) (b) c", "A )   c")):
            with self.subTest(name):
                self.assertEqual(protocol_text.without_brackets(name), expected)

    # Value: protects=a long run of unclosed "(" and deep nesting stay linear (checklist class 8); fails_when=the scan
    #   backtracks over the run, quadratic in its length (14 to 21 s for 200,000 in a regex scan to the next ")");
    #   why_new=the function moved here from speech_kinds; seam=none
    def test_a_hostile_name_stays_fast(self) -> None:
        for case, hostile in (("unclosed run", "(" * 200_000 + "a"), ("deep nesting", "(" * 100_000 + "a" + ")" * 100_000 + " Beck")):
            with self.subTest(case):
                started = time.monotonic()
                protocol_text.without_brackets(hostile)
                # gstack-timing-ok: the bound is the contract; a quadratic scan takes 14 to 21 s here, the linear pass 0.03 s
                self.assertLess(time.monotonic() - started, 1.0)


class ChairTextCopyTests(unittest.TestCase):
    # Value: protects=a chair paragraph is copied without serializing it, so deep nesting and a text tail read without a
    #   crash, and a footnote's text is left out while the words after it stay; fails_when=chair_text copies through
    #   ET.tostring again (RecursionError past ~1,000 levels, ParseError "junk after document element" on a tail), or
    #   clearing a <fussnote> drops its tail again (18/6 loses "Frau Andrea Voßhoff hat damit ..."); why_new=TODOS
    #   "Annex guards" item 5 and "chair_text drops the text after a footnote"; seam=chair_paragraph_texts
    def test_deep_nesting_raises_no_recursion_error(self):
        paragraph = inner = ET.Element("p", klasse="J")
        for _ in range(5000):
            inner = ET.SubElement(inner, "b")
            inner.tail = "t"
        inner.text = "Kern"
        self.assertEqual(dip.chair_paragraph_texts(chair_root(paragraph)), [("TOP 1", "Kern" + "t" * 5000)])

    def test_a_chair_paragraph_followed_by_text_reads_its_own_text(self):
        paragraph = ET.fromstring('<p klasse="J">Ich rufe <b>auf</b>.</p>')
        self.assertEqual(dip.chair_paragraph_texts(chair_root(paragraph, tail="Schwanz")), [("TOP 1", "Ich rufe auf.")])

    def test_the_words_after_a_footnote_stay_and_the_footnote_text_goes(self):
        # The chair paragraph of 18/6 (plenarprotokoll-18-6.xml) that announces the Datenschutz election.
        paragraph = ET.fromstring(
            '<p klasse="J">Mit Ja haben gestimmt 403, mit Nein haben gestimmt 151, Enthaltungen 31. '
            '<sup>1)</sup><fussnote>1)Anlage 2</fussnote>Frau Andrea Voßhoff hat damit die erforderliche Mehrheit '
            'erhalten und ist zur Bundesbeauftragten für den Datenschutz und die Informationsfreiheit gewählt. </p>')
        self.assertEqual(dip.chair_paragraph_texts(chair_root(paragraph)), [(
            "TOP 1", "Mit Ja haben gestimmt 403, mit Nein haben gestimmt 151, Enthaltungen 31. Frau Andrea Voßhoff hat "
                     "damit die erforderliche Mehrheit erhalten und ist zur Bundesbeauftragten für den Datenschutz und "
                     "die Informationsfreiheit gewählt.")])

    # Value: protects=the copy chair_text edits owns its attribute dicts, root and nested; fails_when=_copy_element shares
    #   `attrib` with the source (an edit of the copy then rewrites the parsed protocol); why_new=TODOS
    #   "protocol-text-followups: what the /ship review of 2026-12-10 leaves open" item 4; seam=_copy_element;
    #   no_claim=through chair_paragraph_texts, since under the C ElementTree clear() replaces a shared dict instead
    #   of emptying it
    def test_a_copy_owns_its_attributes(self):
        source = ET.fromstring('<p klasse="J"><b><fussnote typ="F">1)Anlage 2</fussnote></b></p>')
        copy = dip._copy_element(source)
        copy.set("klasse", "X")
        copy.find(".//fussnote").set("typ", "X")
        copy.find(".//fussnote").set("neu", "X")
        self.assertEqual((source.attrib, source.find(".//fussnote").attrib), ({"klasse": "J"}, {"typ": "F"}))


if __name__ == "__main__":
    unittest.main()
