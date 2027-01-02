"""The chair's words on a vote by show of hands (``show_of_hands``). Every quoted passage is from a Protokoll."""
from __future__ import annotations

import gzip
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import data_recipes
import show_of_hands as hands  # noqa: E402

WP18 = ("CDU/CSU", "SPD", "Die Linke", "Grüne")
WP19 = ("CDU/CSU", "SPD", "AfD", "FDP", "Die Linke", "Grüne")
GROKO = ("CDU/CSU", "SPD")


def read(text: str, present=WP19, government=GROKO) -> list[tuple]:
    return [(vote.outcome, *(None if side is None else set(side) for side in (vote.yes, vote.no, vote.abstain)))
            for vote in hands.read_votes(text, present, government)]


class ReadVotesTests(unittest.TestCase):
    def check(self, text: str, *expected: tuple, **chamber) -> None:
        self.assertEqual(read(text, **chamber), list(expected))

    def test_the_result_names_the_groups(self) -> None:
        self.check("Wer stimmt für diese Beschlussempfehlung? – Wer stimmt dagegen? – Wer enthält sich? – Die Sammelübersicht 348 ist mit den "
                   "Stimmen von CDU/CSU, SPD und Bündnis 90/Die Grünen gegen die Stimmen der Fraktion Die Linke angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD", "Grüne"}, {"Die Linke"}, None), present=WP18)
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Enthaltungen? – Der Gesetzentwurf ist mit den Stimmen der Koalitionsfraktionen und der "
                   "AfD-Fraktion gegen die Stimmen der Fraktionen Die Linke und Bündnis 90/Die Grünen bei Enthaltung der FDP-Fraktion angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD", "AfD"}, {"Die Linke", "Grüne"}, {"FDP"}))

    def test_the_answers_to_the_questions_name_the_groups(self) -> None:
        self.check("Wer stimmt für die Beschlussempfehlung? – CDU/CSU, SPD, FDP und AfD. Gegenprobe! – Die Linke. Enthaltungen? – Die Grünen. "
                   "Die Beschlussempfehlung ist angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD", "FDP", "AfD"}, {"Die Linke"}, {"Grüne"}))

    def test_sentences_after_the_result_name_the_groups(self) -> None:
        self.check("Wer stimmt für den Antrag? – Wer stimmt dagegen? – Wer enthält sich? – Der Antrag ist angenommen. Zugestimmt haben die Fraktionen "
                   "der SPD, von Bündnis 90/Die Grünen, CDU/CSU und FDP, dagegengestimmt hat die AfD, enthalten hat sich die Fraktion Die Linke.",
                   ("angenommen", {"SPD", "Grüne", "CDU/CSU", "FDP"}, {"AfD"}, {"Die Linke"}))

    def test_the_rest_of_the_house_is_who_was_not_named(self) -> None:
        self.check("Wer stimmt für diesen Entschließungsantrag? – Die Linke. Wer stimmt dagegen? – Das sind alle übrigen Fraktionen. "
                   "Enthaltungen? – Keine. Der Entschließungsantrag ist abgelehnt.",
                   ("abgelehnt", {"Die Linke"}, set(WP19) - {"Die Linke"}, set()))
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Wer enthält sich? – Dann ist dieser Entschließungsantrag bei Enthaltung der Fraktion "
                   "Bündnis 90/Die Grünen gegen die Stimmen der Linken mit den Stimmen des übrigen Hauses angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD", "AfD", "FDP"}, {"Die Linke"}, {"Grüne"}))

    def test_with_the_votes_of_against_a_motion_means_those_who_rejected_it(self) -> None:
        """ "Mit den Stimmen der Koalition … abgelehnt": the groups after "mit den Stimmen" carried the result, a no."""
        self.check("Wer stimmt für diesen Entschließungsantrag? – Wer ist dagegen? – Wer enthält sich? – Der Entschließungsantrag ist mit den Stimmen "
                   "der Koalitionsfraktionen gegen die Stimmen der Fraktion Die Linke bei Enthaltung von Bündnis 90/Die Grünen abgelehnt.",
                   ("abgelehnt", {"Die Linke"}, {"CDU/CSU", "SPD"}, {"Grüne"}), present=WP18)

    def test_the_majority_says_which_side_the_votes_of_a_rejected_motion_were_on(self) -> None:
        """19/66: this chair names first who voted for the motion. 19/61 says it the same way, 18/209 the other way round."""
        seats = {"CDU/CSU": 246, "SPD": 153, "AfD": 92, "FDP": 80, "Die Linke": 69, "Grüne": 67}
        self.check("Wer stimmt für diesen Änderungsantrag? – Wer stimmt dagegen? – Wer enthält sich? – Dann ist der Änderungsantrag mit den Stimmen "
                   "von FDP und AfD gegen die Stimmen der übrigen Fraktionen abgelehnt.",
                   ("abgelehnt", {"FDP", "AfD"}, {"CDU/CSU", "SPD", "Die Linke", "Grüne"}, None), present=seats)
        [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen? – Der Antrag ist mit den Stimmen der AfD abgelehnt.", seats, GROKO)
        self.assertTrue(vote.unread, "a minority rejects nothing")

    def test_the_verb_can_stand_after_the_group(self) -> None:
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Enthaltungen? – Die AfD hat dagegengestimmt, alle anderen dafür. Damit ist die "
                   "Sammelübersicht angenommen.", ("angenommen", set(WP19) - {"AfD"}, {"AfD"}, None))
        self.check("Wer stimmt dagegen? Wer stimmt dafür? – Enthaltungen? – Keine. Der Gesetzentwurf ist in zweiter Beratung abgelehnt. Zugestimmt "
                   "hat die Fraktion der AfD, alle anderen Fraktionen des Hauses haben dagegengestimmt.",
                   ("abgelehnt", {"AfD"}, set(WP19) - {"AfD"}, set()))

    def test_a_group_that_took_no_part_is_on_no_side(self) -> None:
        [vote] = hands.read_votes("Wer stimmt dafür? – Das sind die Koalitionsfraktionen. Wer stimmt dagegen? – Die übrigen Fraktionen. Die Linke ist "
                                  "nicht anwesend. Der Antrag ist angenommen.", WP18, GROKO)
        self.assertEqual((vote.yes, vote.no, vote.absent), ({"CDU/CSU", "SPD"}, {"Grüne"}, {"Die Linke"}))

    def test_all_but_one_group(self) -> None:
        self.check("Wer stimmt dafür? – Alle Fraktionen bis auf die AfD. Wer stimmt dagegen? – Die AfD-Fraktion. Damit ist der Antrag angenommen.",
                   ("angenommen", set(WP19) - {"AfD"}, {"AfD"}, None))

    def test_members_without_a_group_and_single_members_do_not_hide_the_groups(self) -> None:
        self.check("Wer stimmt dafür? – Die Ampelfraktionen und der fraktionslose Abgeordnete. Wer stimmt dagegen? – Die AfD-Fraktion und Herr Farle. "
                   "Enthaltungen? – CDU/CSU und Linke. Der Antrag ist angenommen.",
                   ("angenommen", {"SPD", "Grüne", "FDP"}, {"AfD"}, {"CDU/CSU", "Die Linke"}), government=("SPD", "Grüne", "FDP"))

    def test_a_few_votes_from_a_group_are_not_the_group(self) -> None:
        for answer in ("Zwei Stimmen aus der CDU/CSU-Fraktion.", "Drei Mitglieder der SPD-Fraktion.", "Stimmen aus der SPD-Fraktion.",
                       "Eine Stimme in der AfD.", "In den Reihen der SPD."):
            with self.subTest(answer):
                [vote] = hands.read_votes(f"Wer stimmt dafür? – Die Koalition. Wer stimmt dagegen? – {answer} Der Antrag ist angenommen.", WP19, GROKO)
                self.assertTrue(vote.unread)
                self.assertEqual((vote.outcome, vote.yes, vote.no), ("angenommen", None, None))

    def test_no_abstentions_is_not_no_votes_against(self) -> None:
        """18/231."""
        self.check("Wer stimmt für diesen Entschließungsantrag? – Wer stimmt dagegen? – Keine Enthaltungen. Der Entschließungsantrag ist abgelehnt. "
                   "Zugestimmt haben die Linke und Bündnis 90/Die Grünen, dagegen waren CDU/CSU und SPD.",
                   ("abgelehnt", {"Die Linke", "Grüne"}, {"CDU/CSU", "SPD"}, set()), present=WP18)

    def test_the_same_result_as_just_said_is_this_votes_own(self) -> None:
        """20/97."""
        self.check("Wer stimmt für diese Beschlussempfehlung? – Das sind die Koalitionsfraktionen, die Fraktionen der CDU/CSU und AfD. Wer stimmt "
                   "dagegen? – Das ist die Fraktion Die Linke. Enthält sich jemand? – Das ist nicht der Fall. Die Beschlussempfehlung ist angenommen "
                   "mit dem genannten Stimmverhältnis.",
                   ("angenommen", {"SPD", "Grüne", "FDP", "CDU/CSU", "AfD"}, {"Die Linke"}, set()), government=("SPD", "Grüne", "FDP"))

    def test_the_motion_named_after_the_groups_is_not_one_of_them(self) -> None:
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Wer enthält sich? – Bei Gegenstimmen der AfD und Zustimmung aller anderen Fraktionen des "
                   "Hauses ist die Sammelübersicht 419 angenommen.", ("angenommen", set(WP19) - {"AfD"}, {"AfD"}, None))

    def test_the_side_against_can_be_asked_for_first(self) -> None:
        """20/203: "Der Rest des Hauses" leaves out the group that had just voted against."""
        seats, ruling = hands.chamber("2024-12-04")
        [vote] = hands.read_votes("Ich stelle den Antrag zur Abstimmung. Wer stimmt gegen die Überweisung? – Das ist die AfD-Fraktion. Wer stimmt für die "
                                  "Überweisung? – Das ist der Rest des Hauses. Enthaltungen? – Sehe ich keine. BSW hat nicht teilgenommen. Die Überweisung "
                                  "ist beschlossen.", seats, ruling)
        self.assertEqual((vote.yes, vote.no, vote.abstain, vote.absent),
                         ({"SPD", "Grüne", "FDP", "CDU/CSU", "Die Linke"}, {"AfD"}, set(), {"BSW"}))

    def test_a_vote_the_chair_starts_again_is_read_once_and_from_its_second_start(self) -> None:
        """20/126."""
        self.check("Wer stimmt dagegen? – AfD, CDU/CSU. Wer enthält sich? – Die Linke? Dann machen wir das Ganze noch mal, damit es ordentlich ist. Wer stimmt "
                   "für die beantragte Überweisung? – Das sind die Regierungskoalition und Die Linke. Wer stimmt dagegen? – CDU/CSU und AfD. Enthaltungen gibt "
                   "es keine. Dann ist die Überweisung so beschlossen.",
                   ("angenommen", {"SPD", "Grüne", "FDP", "Die Linke"}, {"CDU/CSU", "AfD"}, set()), government=("SPD", "Grüne", "FDP"))

    def test_all_fraktionen_says_nothing_of_a_gruppe(self) -> None:
        """20/163."""
        seats, ruling = hands.chamber("2024-04-12")
        [vote] = hands.read_votes("Wer stimmt für diesen Entschließungsantrag? – Das ist die CDU/CSU. Wer stimmt dagegen? – Das sind alle übrigen Fraktionen. "
                                  "Wer enthält sich? – Die Gruppe Die Linke. Damit ist der Entschließungsantrag abgelehnt.", seats, ruling)
        self.assertEqual((vote.yes, vote.no, vote.abstain), ({"CDU/CSU"}, {"SPD", "Grüne", "FDP", "AfD"}, {"Die Linke"}))

    def test_all_fraktionen_but_one_says_nothing_of_a_gruppe_either(self) -> None:
        """20/169."""
        seats, ruling = hands.chamber("2024-05-15")
        [vote] = hands.read_votes("Wer stimmt für diese Beschlussempfehlung? – Das sind alle Fraktionen außer der CDU/CSU-Fraktion. Wer stimmt dagegen? – Das "
                                  "ist die CDU/CSU-Fraktion. Enthaltungen? – Sehe ich keine. Dann ist die Beschlussempfehlung angenommen.", seats, ruling)
        self.assertEqual((vote.yes, vote.no, vote.abstain), ({"SPD", "Grüne", "FDP", "AfD"}, {"CDU/CSU"}, set()))

    def test_einstimmig_at_the_start_of_a_sentence_and_einvernehmlich(self) -> None:
        """19/134 and 18/68."""
        self.check("bitte diejenigen, die dem Gesetzentwurf zustimmen wollen, sich zu erheben. – Wer stimmt dagegen? – Enthaltungen? – Einstimmig angenommen.",
                   ("angenommen", set(WP19), set(), None))
        self.check("Wer stimmt dem zu? – Wer stimmt dagegen? – Niemand. Enthaltungen? – Auch niemand. Dann ist das einvernehmlich so beschlossen.",
                   ("angenommen", set(WP18), set(), set()), present=WP18)

    def test_a_gruppe_named_after_the_fraktion_left_out_is_read_on_no_side(self) -> None:
        """20/154: "und die Gruppe Die Linke" can go with "alle" or with "außer"."""
        seats, ruling = hands.chamber("2024-02-23")
        [vote] = hands.read_votes("Wer stimmt dafür? – Das sind alle Fraktionen außer der AfD sowie die Gruppe Die Linke. Wer stimmt dagegen? – Das ist die "
                                  "AfD-Fraktion. Damit ist die Beschlussempfehlung angenommen.", seats, ruling)
        self.assertEqual((vote.outcome, vote.unread), ("angenommen", True))

    def test_einstimmig_in_the_absence_of_a_group(self) -> None:
        """20/203."""
        seats, ruling = hands.chamber("2024-12-04")
        [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen? – Enthaltungen? – Einstimmig angenommen bei Abwesenheit des BSW.", seats, ruling)
        self.assertEqual((vote.yes, vote.no, vote.abstain, vote.absent), (set(seats) - {"BSW"}, set(), None, {"BSW"}))

    def test_gegen_den_antrag_haben_gestimmt(self) -> None:
        """19/102."""
        self.check("Wer stimmt für diesen Antrag? – Wer stimmt dagegen? – Wer enthält sich? – Der Antrag ist abgelehnt. Zugestimmt hat die Fraktion Die Linke. "
                   "Gegen den Antrag haben gestimmt die Fraktionen von SPD, CDU/CSU, FDP und AfD. Enthalten hat sich die Fraktion Bündnis 90/Die Grünen.",
                   ("abgelehnt", {"Die Linke"}, {"SPD", "CDU/CSU", "FDP", "AfD"}, {"Grüne"}))

    def test_wordings_of_the_side_against(self) -> None:
        wp21 = ("CDU/CSU", "AfD", "SPD", "Grüne", "Die Linke")
        for text, present, expected in (
            # 19/235
            ("Wer stimmt dafür? – Wer stimmt dagegen? – Enthaltungen: keine. Die Beschlussempfehlung ist angenommen bei Gegenstimme der AfD und Zustimmung "
             "aller anderen Fraktionen des Hauses.", WP19, ("angenommen", set(WP19) - {"AfD"}, {"AfD"}, set())),
            # 21/108
            ("Wer stimmt dafür? – Die Unionsfraktion, die AfD-Fraktion, die SPD-Fraktion. Neinstimmen? – Bündnis 90/Die Grünen, Die Linke. Enthaltungen? – "
             "Sehe ich nicht. Damit ist auch diese Sammelübersicht angenommen.", wp21,
             ("angenommen", {"CDU/CSU", "AfD", "SPD"}, {"Grüne", "Die Linke"}, set())),
            # 19/189
            ("Wer stimmt für diesen Überweisungsvorschlag? – Wer stimmt dagegen? – Enthaltungen? – Ich sehe keine. Der Überweisungsvorschlag ist abgelehnt. "
             "Die AfD hat zugestimmt. Der Rest des Hauses war dagegen.", WP19, ("abgelehnt", {"AfD"}, set(WP19) - {"AfD"}, set())),
            # 19/61
            ("Wer stimmt für diese Beschlussempfehlung? – Gegenstimmen? – Enthaltungen? – Mit den Stimmen von CDU/CSU, Grünen, SPD und FDP gegen die Stimmen der "
             "Fraktionen Die Linke und AfD ist die Beschlussempfehlung damit angenommen und der Antrag abgelehnt.", WP19,
             ("angenommen", {"CDU/CSU", "Grüne", "SPD", "FDP"}, {"Die Linke", "AfD"}, None)),
            # 20/21
            ("Wer stimmt für diese Beschlussempfehlung? – Wer stimmt dagegen? – Wer enthält sich? – Die Beschlussempfehlung ist angenommen bei Zustimmung durch die "
             "Koalitionsfraktionen; dagegen haben gestimmt die CDU/CSU und die AfD, die Fraktion Die Linke hat sich enthalten.", WP19,
             ("angenommen", {"SPD", "Grüne", "FDP"}, {"CDU/CSU", "AfD"}, {"Die Linke"})),
        ):
            with self.subTest(text[-60:]):
                self.check(text, expected, present=present, government=("SPD", "Grüne", "FDP"))

    def test_einstimmig_is_the_whole_house(self) -> None:
        self.check("Wer stimmt dafür? – Gegenstimmen? – Enthaltungen? – Keine. Die Sammelübersicht 337 ist einstimmig angenommen.",
                   ("angenommen", set(WP19), set(), set()))

    def test_a_vote_whose_groups_are_not_named_has_none(self) -> None:
        self.check("Wer stimmt für den Überweisungsvorschlag? – Wer stimmt dagegen? – Enthaltungen? – Der Überweisungsvorschlag ist angenommen.",
                   ("angenommen", None, None, None))

    def test_two_votes_in_one_stretch_stay_apart(self) -> None:
        self.check("Wer stimmt für diesen Entschließungsantrag? – Die AfD. Wer stimmt dagegen? – Der Rest des Hauses. Wer enthält sich? – Niemand. Der "
                   "Entschließungsantrag ist abgelehnt.\nWir kommen zum Antrag der Fraktion der FDP auf Drucksache 19/3182. Wer stimmt für den Antrag? – "
                   "Die FDP. Wer stimmt dagegen? – Die Koalition. Wer enthält sich? – Die Opposition im Übrigen. Der Antrag ist abgelehnt.",
                   ("abgelehnt", {"AfD"}, set(WP19) - {"AfD"}, set()),
                   ("abgelehnt", {"FDP"}, {"CDU/CSU", "SPD"}, {"AfD", "Die Linke", "Grüne"}))

    def test_words_the_reader_does_not_know_make_it_say_nothing(self) -> None:
        """18/39, and a group that split."""
        for words in ("Der Entschließungsantrag ist mit den Stimmen aller Fraktionen mit Ausnahme der Stimmen der Fraktion Bündnis 90/Die Grünen, die "
                      "für ihren Antrag gestimmt hat, abgelehnt.",
                      "Der Antrag ist mit den Stimmen der Koalition und Teilen der Fraktion Die Linke abgelehnt."):
            with self.subTest(words):
                [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen? – Wer enthält sich? – " + words, WP18, GROKO)
                self.assertEqual((vote.outcome, vote.yes, vote.no, vote.abstain, vote.unread), ("abgelehnt", None, None, None, True))

    def test_the_yes_of_a_vote_carried_against_named_groups_is_a_conclusion(self) -> None:
        [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen? – Die AfD-Fraktion. Enthaltungen? – Keine. Die Beschlussempfehlung ist "
                                  "angenommen.", WP19, GROKO)
        self.assertEqual((vote.yes, vote.no, vote.abstain), (None, {"AfD"}, set()))
        self.assertEqual(vote.rest(WP19), ("yes", frozenset(WP19) - {"AfD"}))


class ChamberTests(unittest.TestCase):
    # Value: protects=a group or a coalition is never read into a sitting it was not part of; fails_when=a date in hands.CHAMBERS moves.
    def test_who_sat_and_who_governed_on_the_day(self) -> None:
        for day, groups, government in (
            ("2014-05-08", WP18, GROKO), ("2019-05-16", WP19, GROKO),
            ("2023-12-05", ("SPD", "CDU/CSU", "Grüne", "FDP", "AfD", "Die Linke"), ("SPD", "Grüne", "FDP")),
            ("2023-12-06", ("SPD", "CDU/CSU", "Grüne", "FDP", "AfD"), ("SPD", "Grüne", "FDP")),
            ("2024-02-02", ("SPD", "CDU/CSU", "Grüne", "FDP", "AfD", "Die Linke", "BSW"), ("SPD", "Grüne", "FDP")),
            ("2024-12-19", ("SPD", "CDU/CSU", "Grüne", "FDP", "AfD", "Die Linke", "BSW"), ("SPD", "Grüne")),
            ("2025-06-05", ("CDU/CSU", "AfD", "SPD", "Grüne", "Die Linke"), GROKO),
        ):
            with self.subTest(day):
                seats, ruling = hands.chamber(day)
                self.assertEqual((set(seats), set(ruling)), (set(groups), set(government)))

    def test_the_governments_are_those_of_the_published_table(self) -> None:
        rows = {since: {"Grüne" if group == "BÜNDNIS 90/DIE GRÜNEN" else group for group in groups}
                for _wahlperiode, since, _until, groups, _url in data_recipes.REGIERUNGSFRAKTIONEN}
        mine = {}
        for since, _seats, government in hands.CHAMBERS:
            if government and set(government) not in list(mine.values())[-1:]:
                mine[since] = set(government)
            elif not government:
                mine[since] = set()
        self.assertEqual({since: groups for since, groups in mine.items() if groups}, rows)

    def test_no_coalition_is_read_while_the_old_government_stays_in_office(self) -> None:
        for day in ("2013-11-28", "2021-11-18", "2025-04-08"):
            with self.subTest(day):
                seats, ruling = hands.chamber(day)
                self.assertEqual(set(ruling), set())
                [vote] = hands.read_votes("Wer stimmt dafür? – Die Koalition. Wer stimmt dagegen? – Die AfD. Der Antrag ist angenommen.", seats, ruling)
                self.assertTrue(vote.unread)


class SampleTests(unittest.TestCase):
    # Value: protects=the error rate docs/plans/show-of-hands.md states: no change of the grammar brings a wrong side into the 451 annotated votes;
    # fails_when=a wording is read as the wrong side, or many votes stop being read.
    def test_the_annotated_votes(self) -> None:
        with gzip.open(Path(__file__).parent / "fixtures" / "show_of_hands_sample.json.gz", "rt", encoding="utf-8") as file:
            sample = json.load(file)
        same = refused = left_out = 0
        for entry in sample:
            seats, ruling = hands.chamber(entry["date"])
            vote = next(iter(hands.read_votes(entry["text"], seats, ruling)), hands.Vote(unread=True))
            refused += vote.unread
            for side in ("yes", "no", "abstain"):
                told, read = entry[side], getattr(vote, side)
                if told is None or read is None:
                    left_out += told is not None and not vote.unread
                    continue
                with self.subTest(entry["sitting"], side=side, text=entry["text"][:200]):
                    self.assertEqual(set(read), set(told))
                same += 1
        self.assertEqual(len(sample), 451)
        self.assertGreaterEqual(same, 1000)
        self.assertLessEqual(refused, 35)
        self.assertLessEqual(left_out, 50)


class StretchTests(unittest.TestCase):
    def test_only_the_chairs_words_are_read_and_a_speaker_ends_the_stretch(self) -> None:
        root = ET.fromstring("""<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="Tagesordnungspunkt 1">
          <rede id="ID1"><p klasse="redner"><redner id="1"><name><vorname>A</vorname><nachname>B</nachname></name></redner>A B (SPD):</p>
            <p klasse="J_1">Wer stimmt dafür?</p><name>Vizepräsidentin Petra Pau:</name><p klasse="J_1">Wer stimmt dagegen? –</p>
            <kommentar>(Zuruf)</kommentar><p klasse="J">Die AfD.</p></rede>
          <p klasse="J">Der Antrag ist abgelehnt.</p></tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>""")
        self.assertEqual(hands.chair_stretches(root), ["Wer stimmt dagegen? –\nDie AfD.\nDer Antrag ist abgelehnt."])


if __name__ == "__main__":
    unittest.main()
