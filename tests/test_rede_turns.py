"""Who speaks in a ``<rede>``: ``rede_turns.read`` gives its printed labels, once, as turns."""
from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET

import _support  # noqa: F401
import rede_turns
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


if __name__ == "__main__":
    unittest.main()
