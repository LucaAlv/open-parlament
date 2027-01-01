"""The matching rule of the term series (scripts/terms.py) and the shipped lists."""
from __future__ import annotations

import json
import unittest

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import terms


def lists(**topics) -> terms.TermLists:
    return terms.parse(json.dumps({"version": "test", "topics": [
        {"id": key, "label": key.title(), "include": include, "except": without} for key, (include, without) in topics.items()]}))


class Matching(unittest.TestCase):
    def hits(self, text: str, include=("klima*", "weltklima*"), without=("klimaanlage*",)) -> dict[str, int]:
        return {word: n for (_topic, word), n in lists(klima=(list(include), list(without))).count(text).items()}

    # Value: protects=the published rule on German compounds; fails_when=a stem matches inside a word, a hyphen hides one,
    #   or an exception loses to a pattern; why_new=terms.py; seam=TermLists.count
    def test_a_stem_matches_the_start_of_a_word_only(self) -> None:
        self.assertEqual(self.hits("Klimaschutz, EU-Klimaziel und Weltklimakonferenz."),
                         {"klimaschutz": 1, "klimaziel": 1, "weltklimakonferenz": 1})
        self.assertEqual(self.hits("Der Geschäftsklimaindex, das Betriebsklima und die Klimaanlagen."), {})

    def test_a_pattern_without_star_is_a_whole_word(self) -> None:
        self.assertEqual(self.hits("Die Miete, Mieten und der Mieterbund", include=["miete"], without=[]), {"miete": 1})

    def test_one_word_written_differently_is_one_word_form(self) -> None:
        self.assertEqual(self.hits("KLIMA Klima Kli\u00admaschutz klimaschutz"), {"klima": 2, "klimaschutz": 2})
        self.assertEqual(self.hits("Erdu\u0308berhitzung", include=["erdüberhitz*"], without=[]), {"erdüberhitzung": 1})
        self.assertEqual(self.hits("CO2-Preis, CO₂-Steuer", include=["co2*"], without=[]), {"co2": 2})

    def test_a_word_two_patterns_reach_counts_once_and_each_topic_counts_its_own(self) -> None:
        both = lists(klima=(["klima*", "klimaflüchtling*"], []), migration=(["klimaflüchtling*"], []))
        self.assertEqual(both.count("Klimaflüchtlinge"), {("klima", "klimaflüchtlinge"): 1, ("migration", "klimaflüchtlinge"): 1})

    # Value: protects=the Klima series before September 2019, when the Protokoll XML prints "CO 2" with a space; fails_when=the
    #   two spellings count differently (1,774 of 7,746 mentions were lost, a false step in the series); why_new=landing review,
    #   2026-12-31; seam=TermLists.count
    def test_co2_printed_with_a_space_is_co2(self) -> None:
        self.assertEqual(self.hits("Die CO 2 -Steuer, der CO\n2-Preis und CO2.", include=["co2*"], without=[]), {"co2": 3})
        self.assertEqual(self.hits("CO 2grenzwerte", include=["co2*"], without=[]), {"co2grenzwerte": 1})
        self.assertEqual(self.hits("Das Ziel CO 2030, Co 25 und Taco 2.", include=["co2*"], without=[]), {})

    # Value: protects=what the CO2 rule leaves apart, and an underscore as the end of a word; fails_when="Taco 2" becomes one word, or a
    #   word holds an underscore; why_new=the landing review broke both and no test failed; seam=TermLists.count
    def test_what_stays_apart(self) -> None:
        self.assertEqual(self.hits("Taco 2", include=["taco*"], without=[]), {"taco": 1})
        self.assertEqual(self.hits("CO-2", include=["co*"], without=[]), {"co": 1})
        self.assertEqual(self.hits("Klima_Schutz", include=["klima*", "schutz*"], without=[]), {"klima": 1, "schutz": 1})

    def test_no_text_has_no_hits(self) -> None:
        self.assertEqual(self.hits(""), {})


class Lists(unittest.TestCase):
    # Value: protects=a broken list stops the build with a sentence that names topic and pattern; fails_when=a typo in a list
    #   silently counts nothing; why_new=terms.py; seam=terms.parse
    def test_a_broken_list_is_refused_with_its_topic_and_pattern(self) -> None:
        for include, without, said in (
            (["klima*", "klima*"], [], "klima*"), (["Klima*"], [], "Klima*"), (["*klima"], [], "*klima"), (["klima schutz"], [], "klima schutz"),
            (["klimaschutz*"], ["klima*"], "klimaschutz*"), (["klimaschutz"], ["klimaschutz"], "klimaschutz"), ([], [], "include"),
        ):
            with self.subTest(include=include, without=without), self.assertRaises(terms.TermsError) as refused:
                lists(klima=(include, without))
            self.assertIn("klima", str(refused.exception))
            self.assertIn(said, str(refused.exception))

    def test_unknown_missing_and_double_keys_are_refused(self) -> None:
        topic = {"id": "klima", "label": "Klima", "include": ["klima*"], "except": []}
        for payload in ("{", "[]", {"version": "1"}, {"version": "", "topics": [topic]}, {"version": "1", "topics": []},
                        {"version": "1", "topics": [topic, topic]}, {"version": "1", "topics": [{**topic, "ausser": []}]},
                        {"version": "1", "topics": [{**topic, "id": "Klima und mehr"}]}, {"version": "1", "topics": [topic], "x": 1}):
            with self.subTest(payload=payload), self.assertRaises(terms.TermsError):
                terms.parse(payload if isinstance(payload, str) else json.dumps(payload))


class ShippedLists(unittest.TestCase):
    # Value: protects=what the shipped lists take and leave, per topic; fails_when=an edit drops a side's word or takes in a
    #   word of another subject; why_new=term_lists.json; seam=terms.parse + count; no_claim=the lists are complete
    def test_the_shipped_lists_take_and_leave(self) -> None:
        shipped = terms.parse(terms.PATH.read_text(encoding="utf-8"))
        for topic, taken, left in (
            ("klima", "Klimaschutz Klimakrise Klimawandel Klimahysterie CO2-Abgabe Weltklima Erderhitzung", "Geschäftsklimaindex Klimaanlage Klimatisierung Emission"),
            ("migration", "Migranten Asylrecht Geflüchtete Flüchtlinge Massenmigration Remigration Zuwanderung Rückführung", "flüchtig Ausflüchte Grenze Migräne"),
            ("kernenergie", "Kernkraftwerk Atomkraft Atomausstieg AKW Endlager", "Atomwaffen Atomabkommen Kernfusion"),
            ("rente", "Rente Rentenpaket Rentner Mütterrente Altersarmut", "transparente Referenten Konkurrenten Rentenbank"),
            ("wohnen", "Wohnungsbau Mieterinnen Mietpreisbremse Vermieter Wohneigentum", "Einwohner Wohnort wohnt gewohnt Wohnungseinbruchdiebstahl Wohnungseinbrüche Wohnungsdurchsuchung Wohnraumüberwachung"),
            ("digitalisierung", "Digitalisierung digitale Breitbandausbau Funklöcher Glasfaser", "Netzausbau Internet"),
        ):
            with self.subTest(topic=topic):
                words = lambda text: {word for (t, word) in shipped.count(text) if t == topic}
                self.assertEqual(len(words(taken)), len(taken.split()), words(taken))
                self.assertEqual(words(left), set())


if __name__ == "__main__":
    unittest.main()
