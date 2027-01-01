"""One treatment per turn inside a Rede: turns in, treatments out (``nested_turns``)."""
from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET

import _support  # noqa: F401
import nested_turns
import speech_kinds as sk
from nested_turns import MERGED_ERWIDERUNG, MERGED_REDE, MERGED_ZWISCHENFRAGE, OPEN, PROCEDURAL, REFUSED, Nested, Rede

OWNER, ASKER = "1", "2"


def turn(words, *, speaker=ASKER, fraktion="SPD", role=None, marker=2, **evidence):
    return Nested({"xml_redner_id": speaker, "last_name": "Gast", "fraktion": fraktion, "role": role}, marker, [words], **evidence)


def redner(key, last="Meier"):
    return ET.fromstring(f'<redner id="{key}"><name><nachname>{last}</nachname><fraktion>SPD</fraktion></name></redner>')


def rede(rid, kind=None, parent=None, *, key=OWNER, last="Meier", words="", chair="", unique=True):
    return Rede(rid, sk.RedeLabel(kind, parent), redner(key, last), words, chair, unique)


def told(treatments):
    return [(treatment.treatment, treatment.target) for treatment in treatments]


class SettleTests(unittest.TestCase):
    # Value: protects=a turn its neighbours explain is no Beitrag and withholds nothing; fails_when=a rule stops
    #   reading its exchange; why_new=the rules were reachable only through a whole sitting's XML; seam=nested_turns.settle
    def test_the_chair_and_an_elections_acceptance_are_procedural(self):
        chair = turn("Bitte.", role="Vizepräsidentin", chair=True)
        accepts = turn("Ich nehme die Wahl an.", prompt="Nehmen Sie die Wahl an?")
        treatments = nested_turns.settle(rede("R1"), [chair, accepts])
        self.assertEqual(told(treatments), [(PROCEDURAL, None)] * 2)
        self.assertEqual(treatments[0].evidence, "Sitzungsleitung: Vizepräsidentin")

    def test_an_answer_inside_a_kurzintervention_belongs_to_the_erwiderung_after_it(self):
        kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, chair="Möchten Sie antworten?")
        answer = turn("Das ist falsch.", speaker=OWNER)
        reply = rede("E", sk.ERWIDERUNG, "R")
        self.assertEqual(told(nested_turns.settle(kurz, [answer], after=reply, main_key=OWNER)), [(MERGED_ERWIDERUNG, "E")])

    def test_an_answer_no_erwiderung_takes_stays_open_and_is_refused(self):
        kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, chair="Möchten Sie antworten?")
        for after in (None, rede("E", sk.ERWIDERUNG, "other"), rede("E", sk.ERWIDERUNG, "R", unique=False), rede("R2")):
            with self.subTest(after=after and after.label):
                answer = turn("Stimmt das denn?", speaker=OWNER, authorized=True)
                [settled] = nested_turns.settle(kurz, [answer], after=after, main_key=OWNER)
                self.assertEqual(settled.treatment, OPEN)
                self.assertEqual([(t.treatment, t.reason) for t in nested_turns.read_open([answer])], [(REFUSED, "refused_nested_contribution")])

    def test_declining_to_answer_is_procedural(self):
        kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER)
        declines = turn("Nein.", speaker=OWNER, announcement="Möchten Sie darauf antworten?")
        self.assertEqual(told(nested_turns.settle(kurz, [declines], main_key=OWNER)), [(PROCEDURAL, None)])

    # Value: protects=the words that only accept the chair's offer stay out of the Erwiderung's text; fails_when=the rule goes,
    #   or takes them without the offer or without that Redner's Erwiderung; why_new=mutation gap; seam=nested_turns.settle
    def test_accepting_the_offer_to_answer_is_procedural(self):
        offer = "Herr Meier, möchten Sie antworten?"
        kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, chair=offer)
        mine, anothers = rede("E", sk.ERWIDERUNG, "R"), rede("E", sk.ERWIDERUNG, "R", key="3")
        for words in ("Ja.", "Sehr gerne."):
            for announcement, after, expected in ((offer, mine, (PROCEDURAL, None)), ("Herr Meier, bitte.", mine, (MERGED_ERWIDERUNG, "E")),
                                                  (offer, anothers, (OPEN, None)), (offer, None, (OPEN, None))):
                with self.subTest(words, announcement=announcement, after=after and after.key):
                    accepts = turn(words, speaker=OWNER, announcement=announcement)
                    self.assertEqual(told(nested_turns.settle(kurz, [accepts], after=after, main_key=OWNER)), [expected])

    # Value: protects=an answer joins only the Erwiderung of the one who gave it; fails_when=the Redner is not compared;
    #   why_new=mutation gap; seam=nested_turns.settle
    def test_an_answer_joins_no_other_persons_erwiderung(self):
        kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, chair="Möchten Sie antworten?")
        answer = turn("Das ist falsch.", speaker=OWNER)
        self.assertEqual(told(nested_turns.settle(kurz, [answer], after=rede("E", sk.ERWIDERUNG, "R", key="3"), main_key=OWNER)), [(OPEN, None)])

    def test_asking_that_somebody_else_answers_is_procedural(self):  # 20/191
        granted = "Sind Sie einverstanden, dass der Abgeordnete Kraft antwortet? – Gut."
        asks = "Darf auch Herr Kraft antworten?"
        for chair, expected in ((granted, PROCEDURAL), ("Nein, Herr Kraft.", OPEN)):
            with self.subTest(chair):
                kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, chair=chair)
                request = turn(asks, speaker=OWNER, announcement="Möchten Sie antworten?")
                reply = rede("E", sk.ERWIDERUNG, "R", key="3", last="Kraft")
                self.assertEqual(told(nested_turns.settle(kurz, [request], after=reply, main_key=OWNER)), [(expected, None)])

    # Value: protects=a request is procedural only where the person asked for then answers; fails_when=the Redner or the name of
    #   the Erwiderung is not compared; why_new=mutation gap; seam=nested_turns.settle
    def test_a_request_for_somebody_who_does_not_answer_stays_open(self):  # 20/191
        request = turn("Darf auch Herr Kraft antworten?", speaker=OWNER, announcement="Möchten Sie antworten?")
        kraft = "Sind Sie einverstanden, dass der Abgeordnete Kraft antwortet? – Gut."
        for why, chair, key, last in (("the Redner answers", kraft, OWNER, "Kraft"), ("another name asked for", kraft + " Herr Schulz?", "3", "Schulz"),
                                      ("another name let answer", kraft.replace("Kraft", "Schulz"), "3", "Kraft")):
            with self.subTest(why):
                kurz = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, chair=chair)
                reply = rede("E", sk.ERWIDERUNG, "R", key=key, last=last)
                self.assertEqual(told(nested_turns.settle(kurz, [request], after=reply, main_key=OWNER)), [(OPEN, None)])

    def test_haggling_over_an_offered_kurzintervention_is_procedural(self):  # 20/113
        haggles = turn("Eine einzige? Ja, warum sollte ich mehrere Kurzinterventionen machen?",
                       announcement="Herr Gast, Sie können eine Kurzintervention machen, eine einzige.")
        after = rede("K", sk.KURZINTERVENTION, "R", key=ASKER, last="Gast")
        self.assertEqual(told(nested_turns.settle(rede("R"), [haggles], after=after)), [(PROCEDURAL, None)])
        self.assertEqual(told(nested_turns.settle(rede("other"), [haggles], after=after)), [(OPEN, None)])
        for key, last in (("3", "Gast"), (ASKER, "Schulz")):  # the Kurzintervention is somebody else's, or the offer was
            with self.subTest(key=key, last=last):
                after = rede("K", sk.KURZINTERVENTION, "R", key=key, last=last)
                self.assertEqual(told(nested_turns.settle(rede("R"), [haggles], after=after)), [(OPEN, None)])

    # Value: protects=an offer counts only where the chair addresses it to the one who then speaks, as a sentence of its own;
    #   fails_when=the offer is quoted or meant for somebody else and the next two Reden become Kurzintervention and Erwiderung;
    #   why_new=sharing the matcher had dropped the address and the sentence end; seam=speech_kinds.offers_one_kurzintervention
    def test_only_an_offer_addressed_to_the_speaker_counts(self):  # 20/113
        for chair, offered in (
                ("Herr Gast, Sie können eine Kurzintervention machen, eine einzige. Mehr lasse ich nicht zu.", True),
                ("Herr Meier, Sie können eine Kurzintervention machen, eine einzige. Danach spricht Herr Gast.", False),
                ("Ich sagte: „Sie können eine Kurzintervention machen, eine einzige“, und Herr Gast hat das gehört.", False),
                ("Herr Gast, Sie können eine Kurzintervention machen, eine einzige, wenn Herr Meier verzichtet.", False)):
            with self.subTest(chair):
                self.assertIs(sk.offers_one_kurzintervention(redner(ASKER, "Gast"), chair), offered)

    def test_the_interrupted_redner_goes_on_with_their_rede(self):  # 21/43, a Herbeirufung
        before = rede("R1", key=OWNER)
        summons = rede("R2", key="3", words="Ich unterbreche den eigenen Redner und beantrage die Herbeirufung.", chair="Sie können weiterreden.")
        turns = [turn("Alles gut.", speaker=OWNER), turn("Also:", speaker=OWNER, announcement="Sie können weiterreden."),
                 turn("Und weiter.", speaker=OWNER)]
        self.assertTrue(nested_turns.resumes(summons, before))
        self.assertEqual(told(nested_turns.settle(summons, turns, before=before)),
                         [(PROCEDURAL, None), (MERGED_REDE, "R1"), (MERGED_REDE, "R1")])

    # Value: protects=only a request to summon somebody, right after a Rede, gives its text to that Rede; fails_when=a condition
    #   of resumes goes, so a Rede loses its own words; why_new=mutation gap; seam=nested_turns.resumes
    def test_only_a_summons_after_a_rede_resumes_it(self):
        words, chair = "Ich unterbreche den eigenen Redner und beantrage die Herbeirufung.", "Sie können weiterreden."
        before = rede("R1")
        summons = rede("R2", key="3", words=words, chair=chair)
        self.assertTrue(nested_turns.resumes(summons._replace(label=sk.RedeLabel(sk.ANSPRACHE), read_unit=True), before))
        for why, now, earlier in (
                ("no Rede before", summons, None),
                ("a Kurzintervention before", summons, rede("K", sk.KURZINTERVENTION, "R0")),
                ("the id before printed twice", summons, rede("R1", unique=False)),
                ("itself no Rede", summons._replace(label=sk.RedeLabel(sk.KURZINTERVENTION, "R1")), before),
                ("no interruption", summons._replace(words="Ich beantrage die Herbeirufung."), before),
                ("no Herbeirufung", summons._replace(words="Ich unterbreche den eigenen Redner."), before),
                ("the Redner does not go on", summons._replace(chair="Danke."), before)):
            with self.subTest(why):
                self.assertFalse(nested_turns.resumes(now, earlier))

    def test_somebody_elses_turn_in_a_summons_is_refused(self):
        summons = rede("R2", key="3", words="Ich unterbreche den eigenen Redner und beantrage die Herbeirufung.", chair="Sie können weiterreden.")
        asks = turn("Warum?", announcement="Sie können weiterreden.")
        self.assertEqual(told(nested_turns.settle(summons, [asks], before=rede("R1"))), [(OPEN, None)])
        self.assertEqual([t.treatment for t in nested_turns.read_open([asks])], [REFUSED])


class ReadOpenTests(unittest.TestCase):
    # Value: protects=who asked is a Zwischenfrage and anything unread withholds its Rede; fails_when=a flag of the
    #   evidence is dropped or wins in the wrong order; why_new=nine flags met in one condition; seam=nested_turns.read_open
    def read(self, *turns, **options):
        return [t.treatment for t in nested_turns.read_open(list(turns), **options)]

    def test_a_question_or_a_granted_floor_is_a_zwischenfrage(self):
        for asked in (turn("Warum?"), turn("Danke.", authorized=True), turn("Danke.", granted=True),
                      turn("Danke.", announcement="Gestatten Sie eine Zwischenfrage?"),
                      turn("Danke.", announcement="Ich lasse die Frage zu."),
                      turn("Sie haben mich genannt.", chair_floor=True)):
            with self.subTest(asked):
                self.assertEqual(self.read(asked), [sk.ZWISCHENFRAGE])

    def test_a_turn_nobody_granted_or_that_somebody_refused_is_refused(self):
        for unread in (turn("Unsinn."), turn("Warum?", refused=True), turn("Warum?", recipient_mismatch=True),
                       turn("Warum?", incomplete_exchange=True), turn("Warum?", fraktion=None),
                       turn("Warum?", fraktion=None, role="Bundeskanzler"), turn("Warum?", role="Bundeskanzler"),
                       turn("Sie haben mich genannt."), turn("Wort " * 60 + "Sie haben mich genannt.", chair_floor=True)):
            with self.subTest(unread):
                self.assertEqual(self.read(unread), [REFUSED])
        self.assertEqual(self.read(turn("Warum?", refused=True, granted=True)), [sk.ZWISCHENFRAGE])

    def test_the_same_asker_in_one_exchange_asks_one_zwischenfrage(self):
        first, again, new = turn("Warum?", exchange=1), turn("Nein, wirklich.", exchange=1), turn("Und wann?", exchange=2)
        self.assertEqual(self.read(first, again, new), [sk.ZWISCHENFRAGE, MERGED_ZWISCHENFRAGE, sk.ZWISCHENFRAGE])
        other = turn("Und wer?", speaker="3", exchange=1)
        self.assertEqual(self.read(first, other), [sk.ZWISCHENFRAGE, sk.ZWISCHENFRAGE])

    def test_a_refusal_by_the_redner_ends_the_askers_floor(self):
        self.assertEqual(self.read(turn("Warum?"), turn("Aber.", grant_epoch=1)), [sk.ZWISCHENFRAGE, REFUSED])

    def test_the_first_refused_turn_ends_the_reading(self):
        self.assertEqual(self.read(turn("Unsinn."), turn("Warum?")), [REFUSED])

    def test_a_befragung_reads_the_speakers_side(self):
        turns = [turn("Warum?"), turn("Darum.", fraktion=None, role="Bundeskanzler")]
        self.assertEqual(self.read(*turns, befragung=True), [sk.BEFRAGUNG_FRAGE, sk.BEFRAGUNG_ANTWORT])
        [unread] = nested_turns.read_open([turn("Ja?", fraktion=None)], befragung=True)
        self.assertEqual((unread.treatment, unread.reason), (REFUSED, "refused_nested_question_speaker"))


if __name__ == "__main__":
    unittest.main()
