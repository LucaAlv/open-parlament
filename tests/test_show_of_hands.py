"""The chair's words on a vote by show of hands (``show_of_hands``). Every quoted passage is from a Protokoll, unless its test says it is made up."""
from __future__ import annotations

import gzip
import json
import sys
import time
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

    def test_a_question_against_is_never_the_question_for(self) -> None:
        wp21 = ("CDU/CSU", "AfD", "SPD", "Grüne", "Die Linke")
        for text, present, expected in (
            # 21/47
            ("Ich bitte diejenigen, die dem Gesetzentwurf zustimmen wollen, sich zu erheben. – Das sind die Unionsfraktion und die SPD-Fraktion. Wer dagegenstimmen "
             "möchte, möge sich bitte erheben. – Das sind die AfD-Fraktion, die Fraktion Bündnis 90/Die Grünen und die Fraktion Die Linke. Der Gesetzentwurf ist "
             "angenommen.", wp21, ("angenommen", {"CDU/CSU", "SPD"}, {"AfD", "Grüne", "Die Linke"}, None)),
            # 21/53
            ("Wer stimmt dafür? – Das sind die Koalition und die Linke. Und nun erheben sich bitte die, die dagegenstimmen wollen. – Das ist Bündnis 90/Die Grünen. "
             "Enthaltungen? – Die AfD. Der Gesetzentwurf ist angenommen.", wp21, ("angenommen", {"CDU/CSU", "SPD", "Die Linke"}, {"Grüne"}, {"AfD"})),
            # 19/189
            ("Wer stimmt dafür? – Die Koalition. Bitte erheben Sie sich, wenn Sie dagegenstimmen wollen. – Das sind FDP und Linke. Der Gesetzentwurf ist angenommen.",
             WP19, ("angenommen", {"CDU/CSU", "SPD"}, {"FDP", "Die Linke"}, None)),
            # 21/50 and 19/236
            ("Wer stimmt dafür? – Union, SPD, AfD. Dagegen stimmt? – Die Linke. Und es enthält sich? – Die Fraktion Bündnis 90/Die Grünen. Der Antrag ist angenommen.",
             wp21, ("angenommen", {"CDU/CSU", "SPD", "AfD"}, {"Die Linke"}, {"Grüne"})),
        ):
            with self.subTest(text[:80]):
                self.check(text, expected, present=present)

    def test_wer_gegen_and_nicht_dafuer_ask_for_the_side_against(self) -> None:
        """A question against read as one in favour counted one vote twice (18/204, 19/3) and would put the AfD in favour."""
        self.check("Wer will für diesen Antrag stimmen? – Wer will nicht dafür stimmen? – Das ist zweifellos die Mehrheit. Enthaltungen? – "
                   "Damit ist dieser Antrag abgelehnt.", ("abgelehnt", None, None, None))
        self.check("Wer für die Überweisung dieses Gesetzentwurfs ist, den bitte ich um das Handzeichen. – Wer gegen die Überweisung des "
                   "Gesetzentwurfs ist, den bitte ich um das Handzeichen. – Das ist die AfD. Dann ist die Überweisung beschlossen.",
                   ("angenommen", None, {"AfD"}, None))
        self.check("Wer ist dafür, dass er nicht herbeizitiert wird? – Die AfD.", (None, {"AfD"}, None, None))

    def test_a_question_for_is_found_in_every_wording(self) -> None:
        """18/133, 20/154, 21/108, and 20/156, whose matter holds the word "gegen"."""
        for question in ("Wer für diesen Antrag stimmt, den bitte ich um ein Handzeichen.", "Wer will zustimmen und steht dafür auf?", "Zustimmung?",
                         "Wer stimmt für den Einspruch gegen den ersten Ordnungsruf?"):
            with self.subTest(question):
                self.check(f"{question} – Das ist die AfD-Fraktion. Wer stimmt dagegen? – Das sind die übrigen Mitglieder des Hauses. Damit ist das abgelehnt.",
                           ("abgelehnt", {"AfD"}, set(WP19) - {"AfD"}, None))

    def test_a_request_that_is_no_vote_opens_none(self) -> None:
        """20/99, 19/61 and 19/73."""
        for text in ("Ich bitte diejenigen, die dieser Debatte nicht folgen können oder wollen, jetzt zügig das Plenum zu verlassen.",
                     "Jetzt bitte ich Sie alle, für die weiteren Abstimmungen Platz zu nehmen.", "Ich bitte diejenigen, die der Debatte folgen wollen, Platz zu nehmen.",
                     "Wer möchte antworten?",
                     "Wer dafür stimmt, geht durch die Tür mit „Ja“."):
            with self.subTest(text):
                self.check(text)

    def test_the_result_of_the_vote_before_is_taken_over_only_where_it_fits(self) -> None:
        """Made up."""
        first = "Wer stimmt für die Sammelübersicht 1? – Die Koalition. Wer stimmt dagegen? – Die AfD. Die Sammelübersicht 1 ist angenommen.\n"
        one = ("angenommen", {"CDU/CSU", "SPD"}, {"AfD"}, None)
        self.check(first + "Wer stimmt für die Sammelübersicht 2? – Wer stimmt dagegen? – Die Sammelübersicht 2 ist mit dem gleichen Stimmverhältnis angenommen.",
                   one, one)
        self.check(first + "Wer stimmt für den Antrag? – Wer stimmt dagegen? – Der Antrag ist mit dem gleichen Stimmverhältnis abgelehnt.",
                   one, ("abgelehnt", None, None, None))
        self.check(first + "Wer stimmt für die Sammelübersicht 2? – CDU/CSU, SPD und FDP. Wer stimmt dagegen? – Die AfD. Die Sammelübersicht 2 ist mit der "
                   "gleichen Mehrheit angenommen.", one, ("angenommen", {"CDU/CSU", "SPD", "FDP"}, {"AfD"}, None))

    def test_a_vote_nobody_won_is_refused(self) -> None:
        """Made up."""
        [vote] = hands.read_votes("Wer stimmt dafür? – Niemand. Wer stimmt dagegen? – Die AfD. Der Antrag ist angenommen.", WP19, GROKO)
        self.assertTrue(vote.unread)

    def test_a_vote_by_name_or_by_door_opens_none(self) -> None:
        """Made up, one sentence for each word that rules a show of hands out."""
        for text in ("Ich bitte diejenigen, die zustimmen, durch die rechte Tür zu gehen.", "Ich bitte diejenigen, die noch nicht abgestimmt haben, das zu tun und dafür aufzustehen.",
                     "Ich bitte diejenigen, die dafür ihre Stimme noch nicht abgegeben haben, nach vorn.", "Wer dafür ist, den bitte ich, die blaue Stimmkarte zu nehmen.",
                     "Wer dafür ist, den bitte ich, den Stimmzettel anzukreuzen.", "Wer zustimmen will, den bitte ich, mit Ja zu stimmen.",
                     "Wer stimmt dafür, dass Herr Müller das Wort erhält?", "Ich bitte alle, die dafür nicht gebraucht werden, den Saal zu verlassen.",
                     "Ich bitte alle, die dafür noch stehen, Platz zu nehmen.", "Ich bitte alle, die dafür noch stehen, ihre Plätze einzunehmen.",
                     "Wer spricht, den bitte ich dafür um Ihre Zustimmung."):
            with self.subTest(text):
                self.check(text)

    def test_the_rest_of_nobody_named_is_not_the_whole_house(self) -> None:
        """19/128, 19/183 and 20/203: the movers stand without their name."""
        for words in ("Zugestimmt hat die antragstellende Fraktion. Die übrigen Fraktionen haben dagegengestimmt.",
                      "Der Antrag ist mit den Stimmen aller Fraktionen gegen die Stimmen der Antragsteller abgelehnt."):
            with self.subTest(words):
                [vote] = hands.read_votes(f"Wer stimmt dafür? – Wer stimmt dagegen? – Der Antrag ist abgelehnt. {words}", WP19, GROKO)
                self.assertEqual((vote.yes, vote.no), (None, None))
        [vote] = hands.read_votes("Wer stimmt dafür? – Das sind die antragstellenden Fraktionen und Die Linke. Wer stimmt dagegen? – Die AfD. Der Antrag ist "
                                  "angenommen.", WP19, GROKO)
        self.assertTrue(vote.unread)

    def test_sides_without_a_verb(self) -> None:
        """18/167 and 20/44."""
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Der Antrag ist angenommen: CDU/CSU, SPD dafür, dagegen Bündnis 90/Die Grünen und die Linke.",
                   ("angenommen", {"CDU/CSU", "SPD"}, {"Grüne", "Die Linke"}, None), present=WP18)
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Der Antrag ist angenommen. Zugestimmt haben die Koalitionsfraktionen, dagegen CDU/CSU und AfD.",
                   ("angenommen", {"SPD", "Grüne", "FDP"}, {"CDU/CSU", "AfD"}, None), government=("SPD", "Grüne", "FDP"))

    def test_nobody_against_is_not_nobody_in_favour(self) -> None:
        """19/65 and 21/115."""
        for answer in ("Das ist wieder einstimmig. Keine Gegenstimmen? – Keine Enthaltungen?", "Keiner dagegen."):
            with self.subTest(answer):
                [vote] = hands.read_votes(f"Wer stimmt dafür? – {answer} – Die Sammelübersicht 128 ist damit angenommen.", WP19, GROKO)
                self.assertNotEqual(vote.yes, frozenset())
                self.assertEqual(vote.no, frozenset())

    def test_not_unanimous_is_not_unanimous(self) -> None:
        """18/190."""
        self.check("Wer stimmt für die Beschlussempfehlung? – Wer stimmt dagegen? – Die Beschlussempfehlung ist nicht einstimmig angenommen, sondern zugestimmt haben die "
                   "CDU/CSU und die SPD, und dagegen waren das Bündnis 90/Die Grünen und die Linke.",
                   ("angenommen", {"CDU/CSU", "SPD"}, {"Grüne", "Die Linke"}, None), present=WP18)

    def test_the_result_in_other_words(self) -> None:
        for result, outcome in (("Das ist dann so nicht beschlossen.", "abgelehnt"),  # 20/181
                                ("Auch dieser Antrag hat keine Mehrheit.", "abgelehnt")):  # 18/204
            with self.subTest(result):
                [vote] = hands.read_votes(f"Wer stimmt für diesen Antrag? – Wer stimmt dagegen? – {result}", WP19, GROKO)
                self.assertEqual(vote.outcome, outcome)

    def test_of_two_results_the_one_on_the_matter_voted_on_counts(self) -> None:
        """18/143: accepting the Beschlussempfehlung rejects the motion."""
        self.check("Wer stimmt für die Beschlussempfehlung? – Wer stimmt dagegen? – Damit ist der Antrag mit der Mehrheit der Koalitionsfraktionen abgelehnt bzw. die "
                   "Beschlussempfehlung angenommen.", ("angenommen", {"CDU/CSU", "SPD"}, None, None), present=WP18)
        self.check("Wer stimmt dafür? – Zugestimmt haben CDU/CSU und SPD, abgelehnt haben die Grünen. Damit ist der Antrag angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD"}, {"Grüne"}, None), present=WP18)

    def test_a_result_on_the_motion_is_not_that_of_its_beschlussempfehlung(self) -> None:
        """19/58: the AfD voted against the Beschlussempfehlung, and for the motion."""
        [vote] = hands.read_votes("Wer stimmt für diese Beschlussempfehlung? – Gegenstimmen? – Damit ist der Antrag von der Mehrheit des Hauses gegen die Stimmen der AfD "
                                  "abgelehnt.\nFür die Aussprache sind 30 Minuten vorgesehen. Dann ist das so beschlossen.", WP19, GROKO)
        self.assertEqual((vote.outcome, vote.yes, vote.no, vote.unread), (None, None, None, True))

    def test_a_vote_decided_by_hammelsprung_has_no_result_by_show_of_hands(self) -> None:
        """21/60."""
        [vote] = hands.read_votes("Wer stimmt dafür? – Die Koalition. Wer stimmt dagegen? – Die Opposition. Der Sitzungsvorstand ist sich über das Ergebnis nicht einig. Wir "
                                  "kommen zum Hammelsprung.\nDer Antrag ist mit 300 Stimmen angenommen.", WP19, GROKO)
        self.assertEqual(vote.outcome, None)
        [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen?\nDas Präsidium ist sich über die Mehrheitsverhältnisse nicht einig.\nDer Antrag ist mit 217 zu "
                                  "291 Stimmen abgelehnt.", WP19, GROKO)  # 19/80
        self.assertEqual(vote.outcome, None)

    def test_only_the_group_called_absent_is_absent(self) -> None:
        seats, ruling = hands.chamber("2024-06-13")
        for text, yes, no, absent in (
            # 20/176
            ("Wer stimmt dafür? – Die Koalition und die CDU/CSU. Wer stimmt dagegen? – Das ist die Gruppe Die Linke; BSW nicht anwesend. Der Antrag ist angenommen.",
             {"SPD", "Grüne", "FDP", "CDU/CSU"}, {"Die Linke"}, {"BSW"}),
            # 20/203 and 20/211: said after the result
            ("Wer stimmt dafür? – Der Rest des Hauses. Wer stimmt dagegen? – Die AfD-Fraktion. Der Antrag ist angenommen. Das BSW ist nicht anwesend.",
             {"SPD", "Grüne", "FDP", "CDU/CSU", "Die Linke"}, {"AfD"}, {"BSW"}),
            ("Wer stimmt dafür? – Wer stimmt dagegen? – Der Antrag ist einstimmig angenommen, wobei die Gruppe BSW wieder fehlt.",
             set(seats) - {"BSW"}, set(), {"BSW"}),
        ):
            with self.subTest(text[:60]):
                [vote] = hands.read_votes(text, seats, ruling)
                self.assertEqual((vote.yes, vote.no, vote.absent), (yes, no, absent))

    def test_oppositionsfraktionen_are_no_gruppen(self) -> None:
        """20/160."""
        seats, ruling = hands.chamber("2024-03-22")
        [vote] = hands.read_votes("Wer stimmt dafür? – Die Koalition. Wer stimmt dagegen? – Die Oppositionsfraktionen. Der Antrag ist angenommen.", seats, ruling)
        self.assertEqual(vote.no, {"CDU/CSU", "AfD"})

    def test_all_groups_of_the_coalition_are_not_the_whole_house(self) -> None:
        self.check("Wer stimmt dafür? – Alle Koalitionsfraktionen. Wer stimmt dagegen? – Die AfD. Der Antrag ist angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD"}, {"AfD"}, None))

    def test_the_group_before_an_abstention_answers_the_question(self) -> None:
        """18/204."""
        self.check("Wer stimmt dafür? – Die Grünen. Wer ist dagegen? – Die Koalition, und die Linke enthält sich. Der Antrag ist abgelehnt.",
                   ("abgelehnt", {"Grüne"}, {"CDU/CSU", "SPD"}, {"Die Linke"}), present=WP18)

    def test_a_sentence_without_end_is_refused_at_once(self) -> None:
        for run in ("a und ", "a, ", "Die AfD, ", "Alle Fraktionen bis auf "):
            with self.subTest(run):
                start = time.perf_counter()
                [vote] = hands.read_votes("Wer stimmt dafür? – " + run * 20000, WP19, GROKO)
                self.assertTrue(vote.unread)
                self.assertLess(time.perf_counter() - start, 2)

    def test_the_last_group_of_a_list_stays_with_its_own_verb(self) -> None:
        for text, expected in (
            # 20/106
            ("Dagegen haben gestimmt AfD und Linke, die anderen Fraktionen dafür.", ("angenommen", {"CDU/CSU", "SPD", "FDP", "Grüne"}, {"AfD", "Die Linke"}, None)),
            # 19/66, with the result turned round
            ("Enthaltung von FDP und Linken, alle übrigen Fraktionen haben zugestimmt.", ("angenommen", {"CDU/CSU", "SPD", "AfD", "Grüne"}, None, {"FDP", "Die Linke"})),
            ("Zugestimmt haben CDU/CSU und SPD, die FDP und die AfD haben dagegengestimmt.", ("angenommen", {"CDU/CSU", "SPD"}, {"FDP", "AfD"}, None)),
        ):
            with self.subTest(text):
                self.check(f"Wer stimmt dafür? – Wer stimmt dagegen? – Wer enthält sich? – Der Antrag ist angenommen. {text}", expected)

    def test_an_insertion_between_dashes_or_lines_does_not_end_the_list(self) -> None:
        # 21/10
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Damit ist das angenommen mit den Stimmen von SPD, Bündnis 90/Die Grünen, CDU/CSU – und der AfD-Fraktion.",
                   ("angenommen", {"SPD", "Grüne", "CDU/CSU", "AfD"}, None, None))
        # 20/182
        self.check("Wer stimmt dafür? – Wer stimmt dagegen? – Der Gesetzentwurf ist mit den Stimmen der Koalitionsfraktionen gegen die Stimmen der FDP-Fraktion,\n"
                   "der AfD-Fraktion und des fraktionslosen Abgeordneten Seitz angenommen.", ("angenommen", {"CDU/CSU", "SPD"}, {"FDP", "AfD"}, None))
        # 20/134
        [vote] = hands.read_votes("Wer stimmt dafür? – Das sind – jedenfalls in ihrer Mehrheit – die Abgeordneten der Koalitionsfraktionen. Der Antrag ist angenommen.", WP19, GROKO)
        self.assertTrue(vote.unread)

    def test_a_question_for_with_an_insertion_or_without_a_verb_of_voting(self) -> None:
        """18/106, 18/46 and 18/5."""
        for question in ("Ich bitte diejenigen – Sie wissen es –, die dem Gesetzentwurf zustimmen wollen, sich jetzt zu erheben.",
                         "Wer dies möchte, den bitte ich um das Handzeichen.", "1)Anlage 2Wer stimmt für den Entschließungsantrag?"):
            with self.subTest(question):
                self.check(f"{question} – Die Koalition. Wer stimmt dagegen? – Die AfD. Das ist angenommen.", ("angenommen", {"CDU/CSU", "SPD"}, {"AfD"}, None))

    def test_a_group_said_to_have_voted_otherwise_is_not_on_the_side_asked_for(self) -> None:
        """20/188 and 19/140."""
        seats, ruling = hands.chamber("2024-09-26")
        [vote] = hands.read_votes("Wer stimmt dafür? – Die Ampelfraktionen. Wer ist dagegen? – Die AfD-Fraktion. Die Gruppe Die Linke hat dafürgestimmt? – Dann tragen wir das nach. "
                                  "Der Antrag ist angenommen.", seats, ruling)
        self.assertEqual((vote.yes, vote.no), ({"SPD", "Grüne", "FDP", "Die Linke"}, {"AfD"}))
        [vote] = hands.read_votes("Wer stimmt dafür? – Das sind Die Linke, Grüne, FDP und AfD. Alle bei der AfD? – Wer stimmt dagegen? – Die Koalition.", WP19, GROKO)
        self.assertFalse(vote.yes and "SPD" in vote.yes)

    def test_a_result_the_chair_takes_back_is_refused(self) -> None:
        """19/11 and 20/214."""
        for said in ("Der Antrag ist angenommen gegen die Stimmen der AfD. – Entschuldigung. – Und gegen die Stimmen der Grünen.",
                     "Die Linke hat zugestimmt. – Sie hat den Antrag abgelehnt, Entschuldigung. Der Antrag ist abgelehnt."):
            with self.subTest(said):
                [vote] = hands.read_votes(f"Wer stimmt dafür? – Wer stimmt dagegen? – {said}", WP19, GROKO)
                self.assertTrue(vote.unread)

    def test_the_next_items_result_is_not_this_votes(self) -> None:
        """19/11."""
        [vote] = hands.read_votes("Wer ist für die Federführung beim Ausschuss Digitale Agenda? – Die FDP. Wer ist dagegen? – Das ist die Mehrheit.\nFür die Aussprache sind 38 Minuten "
                                  "vorgesehen. Dann ist das so beschlossen.", WP19, GROKO)
        self.assertIsNone(vote.outcome)

    def test_both_gruppen_and_a_group_absent_at_the_start_of_the_sentence(self) -> None:
        """20/194 and 20/203."""
        seats, ruling = hands.chamber("2024-10-18")
        [vote] = hands.read_votes("Wer stimmt dafür? – Das sind die Regierungskoalition, CDU/CSU und die beiden Gruppen. Wer stimmt dagegen? – Die AfD. Das ist angenommen.", seats, ruling)
        self.assertEqual((vote.yes, vote.no), (set(seats) - {"AfD"}, {"AfD"}))
        [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen? – Bei Abwesenheit des BSW einstimmig angenommen.", seats, ruling)
        self.assertEqual((vote.yes, vote.absent), (set(seats) - {"BSW"}, {"BSW"}))

    def test_the_rest_without_anybody_else_named_is_refused(self) -> None:
        """20/115: the reader takes "von allen übrigen Fraktionen" for a part of the abstention."""
        [vote] = hands.read_votes("Wer stimmt dafür? – Wer stimmt dagegen? – Wer enthält sich? – Die Sammelübersicht 376 ist bei Enthaltung der Fraktion Die Linke von allen übrigen "
                                  "Fraktionen angenommen.", WP19, GROKO)
        self.assertTrue(vote.unread)

    def test_two_different_accounts_of_one_side_are_refused(self) -> None:
        [vote] = hands.read_votes("Wer stimmt dafür? – Die Koalition. Wer stimmt dagegen? – Die AfD. Der Antrag ist mit den Stimmen von CDU/CSU, SPD und FDP gegen die Stimmen der AfD "
                                  "angenommen.", WP19, GROKO)
        self.assertTrue(vote.unread)

    def test_einstimmig_as_the_answer(self) -> None:
        """19/189, and 20/160, where the groups the chair counted stay its count."""
        self.check("Wer stimmt dafür? – Das ist wieder einstimmig. Der Antrag ist angenommen.", ("angenommen", set(WP19), set(), None))
        self.check("Wer stimmt dafür? – Die Koalition und die AfD. Das scheint mir einstimmig zu sein. Der Antrag ist angenommen.",
                   ("angenommen", {"CDU/CSU", "SPD", "AfD"}, set(), None))

    def test_what_the_named_groups_make_impossible_is_refused(self) -> None:
        seats, ruling = hands.chamber("2024-06-13")
        [vote] = hands.read_votes("Wer stimmt dafür? – Das ist die CDU/CSU. Wer stimmt dagegen? – Die Koalition, Die Linke und die AfD. Damit ist das angenommen.", seats, ruling)
        self.assertTrue(vote.unread)

    def test_the_words_of_a_vote_reach_to_its_last_result(self) -> None:
        """19/71: the same sentence stands twice."""
        text = ("Wer stimmt für den Änderungsantrag? – Wer stimmt dagegen? – Der Änderungsantrag ist abgelehnt. Zugestimmt hat die AfD. Der Änderungsantrag ist "
                "abgelehnt mit den Stimmen aller anderen Fraktionen. Wir kommen zum Gesetzentwurf.")
        [vote] = hands.read_votes(text, WP19, GROKO)
        self.assertTrue(vote.words.startswith("Wer stimmt für"))
        self.assertIn("Zugestimmt hat die AfD", vote.words)
        self.assertNotIn("Gesetzentwurf", vote.words)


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
    # Value: protects=the error rate docs/plans/show-of-hands.md states: no change of the grammar brings a wrong side into the 651 annotated votes;
    # fails_when=a wording is read as the wrong side, or many votes stop being read.
    def test_the_annotated_votes(self) -> None:
        with gzip.open(Path(__file__).parent / "fixtures" / "show_of_hands_sample.json.gz", "rt", encoding="utf-8") as file:
            sample = json.load(file)
        #: 19/5: "einstimmig", then "Es gibt eine Enthaltung bei der AfD". One member is read as the group, the one wrong vote of sample 3.
        known = {("19/5", "yes"), ("19/5", "abstain")}
        same = refused = left_out = 0
        for entry in sample:
            seats, ruling = hands.chamber(entry["date"])
            vote = next(iter(hands.read_votes(entry["text"], seats, ruling)), hands.Vote(unread=True))
            refused += vote.unread
            if vote.outcome is not None:
                with self.subTest(entry["sitting"], result=vote.outcome, text=entry["text"][:200]):
                    self.assertEqual(vote.outcome, entry["outcome"])
            for side in ("yes", "no", "abstain"):
                told, read = entry[side], getattr(vote, side)
                if told is None or read is None:
                    left_out += told is not None and not vote.unread
                    continue
                if set(read) != set(told) and entry["sample"] == 3 and (entry["sitting"], side) in known:
                    known.remove((entry["sitting"], side))
                    continue
                with self.subTest(entry["sitting"], side=side, text=entry["text"][:200]):
                    self.assertEqual(set(read), set(told))
                same += 1
        self.assertEqual(known, set(), "read right now: take it off the list and out of docs/plans/show-of-hands.md")
        self.assertEqual(len(sample), 651)
        self.assertGreaterEqual(same, 1400)
        self.assertLessEqual(refused, 65)
        self.assertLessEqual(left_out, 65)


class StretchTests(unittest.TestCase):
    def test_only_the_chairs_words_are_read_and_a_speaker_ends_the_stretch(self) -> None:
        root = ET.fromstring("""<dbtplenarprotokoll><sitzungsverlauf><tagesordnungspunkt top-id="Tagesordnungspunkt 1">
          <rede id="ID1"><p klasse="redner"><redner id="1"><name><vorname>A</vorname><nachname>B</nachname></name></redner>A B (SPD):</p>
            <p klasse="J_1">Wer stimmt dafür?</p><name>Vizepräsidentin Petra Pau:</name><p klasse="J_1">Wer stimmt dagegen? –</p>
            <kommentar>(Zuruf)</kommentar><p klasse="J">Die AfD.</p></rede>
          <p klasse="J">Der Antrag ist abgelehnt.</p></tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>""")
        self.assertEqual(hands.chair_stretches(root), ["Wer stimmt dagegen? –\nDie AfD.\nDer Antrag ist abgelehnt."])

    def test_a_label_printed_as_a_paragraph_starts_the_chairs_words(self) -> None:
        """20/4: the vote at the opening of a sitting."""
        root = ET.fromstring("""<dbtplenarprotokoll><sitzungsverlauf><p klasse="N">Präsidentin Bärbel Bas:</p><p klasse="J_1">Wer stimmt dafür?</p>
          </sitzungsverlauf></dbtplenarprotokoll>""")
        self.assertEqual(hands.chair_stretches(root), ["Wer stimmt dafür?"])


if __name__ == "__main__":
    unittest.main()
