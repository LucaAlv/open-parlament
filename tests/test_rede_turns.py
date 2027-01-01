"""Who speaks in a ``<rede>``: ``rede_turns.read`` gives its printed labels, once, as turns."""
from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET

import _support  # noqa: F401
import rede_turns
import speech_kinds
import validate_dip_protocol as dip
from rede_turns import CHAIR, OTHER, OWNER, UNPLACED


def redner(number, last, *, first="Anna", fraktion="SPD", role=None, words="", attributes=""):
    rolle = f"<rolle><rolle_lang>{role}</rolle_lang></rolle>" if role else ""
    fraktion = f"<fraktion>{fraktion}</fraktion>" if fraktion else ""
    return (f'<p klasse="redner"><redner id="{number}"{attributes}><name><vorname>{first}</vorname><nachname>{last}</nachname>'
            f"{fraktion}{rolle}</name></redner>{first} {last} ({fraktion or role}):{words}</p>")


OWNERS = redner("1", "Meier")
ASKER = redner("2", "Schulz", fraktion="FDP")


def read(body):
    return rede_turns.read(ET.fromstring(f'<rede id="ID1">{body}</rede>'))


def told(turns):
    return [(turn.speaker, turn.marker, turn.words()) for turn in turns if turn.label is not None]


class ReadTests(unittest.TestCase):
    # Value: protects=every rule of the parser asks one place who speaks; fails_when=a label opens no turn or the wrong speaker's; why_new=eight walks kept their own chair and marker state; seam=rede_turns.read
    def test_each_label_opens_a_turn_of_the_person_it_names(self):
        turns = read(OWNERS + "<p>Meine Rede.</p><name>Präsidentin Bärbel Bas:</name><p>Gestatten Sie?</p>" + OWNERS + "<p>Ja.</p>"
                     + ASKER + "<p>Danke.</p><p>Warum?</p>" + OWNERS + "<p>Darum.</p>")
        self.assertEqual(told(turns), [(OWNER, 1, "Meine Rede."), (CHAIR, 0, "Gestatten Sie?"), (OWNER, 2, "Ja."),
                                       (OTHER, 3, "Danke. Warum?"), (OWNER, 4, "Darum.")])
        self.assertEqual([turn.key for turn in turns if turn.marker], ["1", "1", "2", "1"])

    def test_every_element_stands_in_one_turn_in_printed_order(self):
        rede = ET.fromstring('<rede id="ID1"><a id="S1"/>' + OWNERS + "<p>A.</p><kommentar>(Beifall)</kommentar><p klasse=\"O\">B.</p>"
                             "<name>Präsident X:</name><p>C.</p></rede>")
        turns = rede_turns.read(rede)
        self.assertEqual([element for turn in turns for element in turn.printed()], list(rede))
        self.assertEqual((turns[0].label, turns[0].speaker), (None, OWNER))

    def test_the_words_after_the_label_in_its_own_paragraph_open_the_turn(self):
        self.assertEqual(told(read(redner("1", "Meier", words=" Frau Präsidentin!") + "<p>Meine Damen!</p>")),
                         [(OWNER, 1, "Frau Präsidentin! Meine Damen!")])

    def test_a_marker_with_a_presidium_role_is_the_chair(self):  # WP 18 and 19
        for role in ("Vizepräsidentin", "Präsident", "Alterspräsident", "Vizepräsident in", "Präsident Norbert Lammert"):
            with self.subTest(role):
                first, last = ("Norbert", "Lammert") if "Lammert" in role else ("Petra", "Pau")
                turns = read(OWNERS + "<p>A.</p>" + redner("3", last, first=first, role=role) + "<p>Bitte.</p>")
                self.assertEqual(told(turns)[1], (CHAIR, 2, "Bitte."))

    def test_a_guests_or_ministers_role_is_no_chair(self):
        for role in ("Präsidentin des Bundesrates", "Bundeskanzler"):
            with self.subTest(role):
                self.assertEqual(told(read(OWNERS + redner("3", "Dreyer", fraktion=None, role=role) + "<p>A.</p>"))[1][0], OTHER)

    def test_a_marker_a_rule_found_to_be_the_chair_is_the_chair(self):  # mark_roleless_chairs
        self.assertEqual(told(read(OWNERS + redner("3", "Pau", attributes=' sitzungsleitung="1"') + "<p>Bitte.</p>"))[1][0], CHAIR)

    def test_the_owner_with_a_presidium_role_owns_the_rede(self):
        lammert = redner("9", "Lammert", role="Präsident")
        self.assertEqual([turn.speaker for turn in read(lammert + "<p>A.</p>" + lammert + "<p>B.</p>") if turn.marker], [OWNER, OWNER])

    def test_a_marker_that_names_no_one_is_unplaced(self):
        self.assertEqual(told(read(OWNERS + '<p klasse="redner">Zuruf:</p><p>A.</p>'))[1], (UNPLACED, 2, "A."))


def chair_marker(words):
    return redner("9", "Pau", first="Petra", fraktion=None, role="Vizepräsidentin") + f"<p>{words}</p>"


def rede(number, body):
    return f'<rede id="ID{number}">{body}</rede>'


SPEECH = "<p>Sehr geehrte Frau Präsidentin! Eine Rede zur Sache.</p>"
GRANT = "Jetzt hat der Kollege Schulz für eine Kurzintervention das Wort."


class ChairMarkerReaderTests(unittest.TestCase):
    """WP 18 and 19 print the chair inside a Rede as a marker: each reader takes its words as the chair's."""

    def labels(self, *reden):
        top = ET.fromstring(f'<tagesordnungspunkt top-id="T1">{"".join(reden)}</tagesordnungspunkt>')
        return [(label.kind, label.parent_rede_id) for label in speech_kinds.classify_reden(top, frozenset())]

    def parsed(self, body):
        return dip.parse_protocol_xml(
            '<dbtplenarprotokoll wahlperiode="19" sitzung-nr="1"><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
            f'<p klasse="T_NaS">Klimaschutz</p>{body}</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>', [])["agenda_items"][0]

    # Value: protects=a Kurzintervention the chair announces in a marker is no Rede (18/85); fails_when=trailing_sitzungsleitung_text
    #   reads <name> chairs only; why_new=mutation gap; seam=classify_reden
    def test_the_last_words_of_a_rede_announce_a_kurzintervention(self):
        self.assertEqual(self.labels(rede(1, OWNERS + SPEECH + chair_marker(GRANT)), rede(2, ASKER + "<p>Danke.</p>")),
                         [(None, None), (speech_kinds.KURZINTERVENTION, "ID1")])
        # Words of the chair the Redner speaks after are not the last ones.
        self.assertEqual(self.labels(rede(1, OWNERS + SPEECH + chair_marker(GRANT) + OWNERS + "<p>Danke.</p>"), rede(2, ASKER + "<p>Danke.</p>")),
                         [(None, None), (None, None)])

    # Value: protects=the chair's offer inside the Rede before is part of the exchange; fails_when=classify_reden collects the
    #   words of <name> chairs only; why_new=mutation gap; seam=classify_reden
    def test_an_offer_inside_the_rede_belongs_to_the_exchange(self):
        offer = "Herr Schulz, Sie können eine Kurzintervention machen, eine einzige."
        end = "<name>Präsident X:</name><p>Eine kurze Kurzintervention.</p>"
        self.assertEqual(self.labels(rede(1, OWNERS + SPEECH + chair_marker(offer) + OWNERS + "<p>Gut.</p>" + end), rede(2, ASKER + "<p>Danke.</p>")),
                         [(None, None), (speech_kinds.KURZINTERVENTION, "ID1")])

    # Value: protects=the chair's words printed in the marker's own paragraph count like those under it; fails_when=classify_reden
    #   reads the paragraphs under the marker alone; why_new=read since nested_turns; seam=classify_reden
    def test_an_offer_on_the_chair_markers_own_line_belongs_to_the_exchange(self):
        offer = redner("9", "Pau", first="Petra", fraktion=None, role="Vizepräsidentin",
                       words=" Herr Schulz, Sie können eine Kurzintervention machen, eine einzige.")
        end = "<name>Präsident X:</name><p>Eine kurze Kurzintervention.</p>"
        self.assertEqual(self.labels(rede(1, OWNERS + SPEECH + offer + OWNERS + "<p>Gut.</p>" + end), rede(2, ASKER + "<p>Danke.</p>")),
                         [(None, None), (speech_kinds.KURZINTERVENTION, "ID1")])

    # Value: protects=an answer printed in the Kurzintervention goes to the Erwiderung; fails_when=chair_evidence of
    #   parse_protocol_xml reads <name> chairs only; why_new=mutation gap; seam=parse_protocol_xml
    def test_an_answer_the_chair_asks_for_joins_the_erwiderung(self):
        question = "Frau Meier, möchten Sie antworten?"
        item = self.parsed(rede(1, OWNERS + SPEECH + chair_marker(GRANT))
                           + rede(2, ASKER + "<p>Eine Bemerkung.</p>" + chair_marker(question) + OWNERS + "<p>Ich antworte gern darauf.</p>")
                           + rede(3, OWNERS + "<p>Das ist falsch.</p>"))
        self.assertEqual([(d["treatment"], d["evidence"].strip(), d.get("target_rede_id")) for d in item["xml_turn_diagnostics"]
                          if d["treatment"] == "merged_erwiderung"], [("merged_erwiderung", question, "ID3")])

    # Value: protects=a recommendation the chair reads out after a Rede reaches the votes; fails_when=chair_paragraph_texts reads
    #   <name> chairs only, or a Redner's words with the chair's; why_new=mutation gap; seam=chair_paragraph_texts
    def test_what_the_chair_says_in_a_rede_is_chair_text(self):
        root = ET.fromstring('<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="T1">'
                             + rede(1, OWNERS + SPEECH + chair_marker("Wir stimmen ab.") + OWNERS + "<p>Halt!</p>" + chair_marker("Bitte."))
                             + "</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>")
        self.assertEqual(dip.chair_paragraph_texts(root), [("T1", "Wir stimmen ab."), ("T1", "Bitte.")])

    # Value: protects=a Rede printed inside the one before is a Rede wherever its salutation stands; fails_when=split_nested_reden
    #   looks in the first paragraph under the label only; why_new=mutation gap; seam=split_nested_reden
    def test_a_rede_inside_another_opens_with_the_first_words_of_its_turn(self):
        salutation = "Sehr geehrte Frau Präsidentin!"
        for where, turn in (("in the label's paragraph", redner("2", "Schulz", words=f" {salutation}") + "<p>Zur Sache.</p>"),
                            ("under the label", ASKER + f"<p>{salutation}</p>"),
                            ("after an empty paragraph", ASKER + f"<p/><p>{salutation}</p>")):
            with self.subTest(where):
                top = ET.fromstring('<tagesordnungspunkt top-id="T1">' + rede(
                    1, OWNERS + SPEECH + chair_marker("Nächster Redner ist der Kollege Schulz.") + turn) + "</tagesordnungspunkt>")
                dip.split_nested_reden(top)
                self.assertEqual([part.get("id") for part in top], ["ID1", "ID1:3"])


if __name__ == "__main__":
    unittest.main()
