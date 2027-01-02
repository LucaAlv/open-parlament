"""The name a speaker line prints, with its Namenszusatz ("von der", "de", "Graf")."""
from __future__ import annotations

import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import validate_dip_protocol as dip  # noqa: E402


def line(label: str, *, first: str, last: str, title: str = "", particle: str = "", group: str = "CDU/CSU", redner_id: str = "11004092") -> dict:
    """One speaker line as the Protokoll prints it, parsed."""
    fields = (("titel", title), ("vorname", first), ("namenszusatz", particle), ("nachname", last), ("fraktion", group))
    name = "".join(f"<{tag}>{text}</{tag}>" for tag, text in fields if text)
    return dip.parse_redner(ET.fromstring(f'<p klasse="redner"><redner id="{redner_id}"><name>{name}</name></redner>{label}</p>').find("redner"))


class SpeakerNameTests(unittest.TestCase):
    # Value: protects=the site and the data name a person as the Protokoll prints them; fails_when=the parser drops <namenszusatz> again; why_new=149 Reden named "Dr. Ursula Leyen" and the like; seam=none
    def test_the_namenszusatz_field_belongs_to_the_name(self):
        for first, particle, last, name in (("Ursula", "von der", "Leyen", "Ursula von der Leyen"), ("Philipp", "Graf", "Lerchenfeld", "Philipp Graf Lerchenfeld")):
            with self.subTest(name):
                self.assertEqual(line(f"{name} (CDU/CSU):", first=first, last=last, particle=particle)["display_name"], name)

    # Value: protects=the field alone is enough, whatever the label says; fails_when=the parser skips <namenszusatz> and finds the words in the label only; why_new=the test above passes without the field, because its label holds the same words; seam=none
    def test_the_namenszusatz_field_is_read_without_the_help_of_the_label(self):
        for label in ("", "Frau Bundesministerin:"):
            with self.subTest(label):
                self.assertEqual(line(label, first="Ursula", last="Leyen", particle="von der")["display_name"], "Ursula von der Leyen")

    def test_a_namenszusatz_the_first_name_already_ends_with_is_said_once(self):
        for first, particle, last, name in (("Alexander Graf", "Graf", "Lambsdorff", "Alexander Graf Lambsdorff"),
                                            ("Christian Freiherr von", "Freiherr", "Stetten", "Christian Freiherr von Stetten")):
            with self.subTest(name):
                self.assertEqual(line(f"{name} (FDP):", first=first, last=last, particle=particle, group="FDP")["display_name"], name)

    # Value: protects=the names WP 18 prints only in the label (18/10 ID1801002700); fails_when=the parser reads the fields alone; why_new=43 Reden and 16 Beiträge have no <namenszusatz>; seam=none
    def test_a_namenszusatz_printed_only_in_the_label_belongs_to_the_name(self):
        for label, title, first, last, name in (
                ("Dr. Ursula von der Leyen, Bundesministerin der Verteidigung: ", "Dr.", "Ursula", "Leyen", "Dr. Ursula von der Leyen"),
                ("Kees de Vries (CDU/CSU):", "", "Kees", "Vries", "Kees de Vries"),
                ("Jan van Aken (DIE LINKE):", "", "Jan", "Aken", "Jan van Aken")):
            with self.subTest(name):
                self.assertEqual(line(label, title=title, first=first, last=last)["display_name"], name)

    def test_other_words_of_the_label_are_no_part_of_the_name(self):
        for label, title, first, last, name in (
                ("Präsident Dr. Wolfgang Schäuble:", "Dr.", "Wolfgang", "Schäuble", "Dr. Wolfgang Schäuble"),
                ("Dr. h. c. Hans Michelbach (CDU/CSU):", "Dr. h. c. (Univ Kyiv)", "Hans", "Michelbach", "Dr. h. c. (Univ Kyiv) Hans Michelbach"),
                ("Hans Peter Muster (SPD):", "", "Hans", "Muster", "Hans Muster"),
                ("Kees Vries (CDU/CSU): Kees de Vries", "", "Kees", "Vries", "Kees Vries"),
                ("Jan van Aken-Muster (DIE LINKE):", "", "Jan", "Aken", "Jan Aken"),
                ("Karl-Jan van Aken (DIE LINKE):", "", "Jan", "Aken", "Jan Aken"),
                ("", "", "Kees", "Vries", "Kees Vries")):
            with self.subTest(label):
                self.assertEqual(line(label, title=title, first=first, last=last)["display_name"], name)

    # Value: protects=Albert Weiler is named in 19/67 and 19/69; fails_when=a title alone is taken for the name; why_new=1 Rede and 2 Beiträge were stored under "Dr. h. c."; seam=none
    def test_a_speaker_whose_fields_hold_a_title_alone_has_the_name_of_the_label(self):
        self.assertEqual(line("Dr. h. c. (NUACA) Albert Weiler (CDU/CSU):", title="Dr. h. c.", first="", last="")["display_name"], "Dr. h. c. Albert Weiler")
        self.assertEqual(line("", title="Dr. h. c.", first="", last="")["display_name"], "Dr. h. c.")

    def test_the_last_name_stays_the_word_others_name_the_person_by(self):
        speaker = line("Dr. Ursula von der Leyen (CDU/CSU):", title="Dr.", first="Ursula", particle="von der", last="Leyen")
        self.assertEqual((speaker["first_name"], speaker["last_name"]), ("Ursula", "Leyen"))


if __name__ == "__main__":
    unittest.main()
