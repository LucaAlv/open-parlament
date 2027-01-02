"""The page of one namentliche Abstimmung, votes/abstimmung-<id>.html
(docs/plans/vote-pages.md)."""
from __future__ import annotations

import unittest
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path

import derive

RECOMMENDATION = "Beschlussempfehlung des Finanzausschusses (7. Ausschuss) zu dem Antrag der Fraktion Die Linke (Drucksachen 21/2691 und 21/627)"


def stored(**changes: Any) -> dict[str, Any]:
    """A vote as ``features.votes`` reads it from the store, as far as the verdict needs it."""
    vote = {"description": "Gesetzentwurf der Bundesregierung", "vote_heading": None, "title": None, "inverted": None,
            "result_raw": "accepted", "result_scope": "proposition", "result_source": "dip", "application_result": "accepted"}
    return {**vote, **changes}


class VerdictTests(unittest.TestCase):
    # Value: protects=what a vote's page says was decided, for every combination the store can hold (docs/plans/vote-page-states.md a and e); fails_when=a bare "Angenommen" stands on a recommendation, an inverted vote reads as accepted, or a failed recommendation decides the Antrag; why_new=the verdict is new, the badge worded five of these cases; seam=derive.vote_verdict
    def test_the_verdict_names_what_was_decided(self) -> None:
        against = {"description": RECOMMENDATION, "inverted": True}
        cases = {
            # 990: the recommendation to reject passed
            "against, decided": ({**against, "application_result": "rejected"}, "Antrag abgelehnt", "against"),
            # 996: bundestag.de states the result on the Antrag itself
            "against, on the Antrag": ({**against, "result_raw": "rejected", "result_scope": "application", "application_result": "rejected"}, "Antrag abgelehnt", "against"),
            # DIP records what became of the Antrag after a recommendation to reject failed
            "against, failed, DIP decides": ({**against, "result_raw": "rejected", "application_result": "accepted"}, "Antrag angenommen", "against"),
            "against, failed": ({**against, "result_raw": "rejected", "result_source": "derived", "application_result": None}, "Empfehlung abgelehnt", "against_failed"),
            "against, no result": ({**against, "result_raw": None, "application_result": None}, "Ergebnis nicht verfügbar", "against"),
            # 611
            "for": ({"description": RECOMMENDATION, "inverted": False}, "Beschlussempfehlung angenommen", "for"),
            # 673: the listing names no subject, the direction is established
            "for, listing without a subject": ({"description": "Fortsetzung der Beteiligung", "inverted": False}, "Beschlussempfehlung angenommen", "for"),
            # 846
            "for, on the Antrag": ({"description": RECOMMENDATION, "inverted": False, "result_scope": "application"}, "Antrag angenommen", "for"),
            # 948
            "direction open": ({"description": RECOMMENDATION}, "Beschlussempfehlung angenommen", "open"),
            # 574
            "recommendation on no Antrag": ({"description": "Beschlussempfehlung des Vermittlungsausschusses zu dem Gesetz zur Änderung des Grundgesetzes"},
                                            "Beschlussempfehlung angenommen", "recommendation"),
            "Vorlage": ({}, "Angenommen", "vorlage"),
            "Vorlage, rejected": ({"result_raw": "rejected", "application_result": "rejected"}, "Abgelehnt", "vorlage"),
            # 514
            "no subject": ({"description": "Einspruch gemäß Paragraf 39", "result_raw": "rejected", "application_result": "rejected"}, "Abgelehnt", "neutral"),
            "no result": ({"result_raw": None, "application_result": None}, "Ergebnis nicht verfügbar", "vorlage"),
        }
        for name, (changes, words, case) in cases.items():
            with self.subTest(name):
                verdict = derive.vote_verdict(stored(**changes))
                self.assertEqual((verdict.words, verdict.case), (words, case))


if __name__ == "__main__":
    unittest.main()
