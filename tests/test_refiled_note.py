"""The Dossier's note on re-filed members never prints a missing group as "None"."""

from __future__ import annotations

import unittest

import _support  # noqa: F401
from _page import Page
from _votes_fixture import vote_summary


class RefiledNoteTests(unittest.TestCase):
    # Value: protects=a re-filed member whose own group is missing reads "dort Unbekannt", the label the list of Einzelstimmen uses; fails_when=the note interpolates the missing faction; why_new=the note read "(dort None)"; seam=vote_summary
    def test_the_note_names_the_group_the_bundestag_lists(self) -> None:
        for faction, named in ((None, "Unbekannt"), ("", "Unbekannt"), ("fraktionslos", "fraktionslos")):
            with self.subTest(faction=faction):
                vote = {"id": "7", "title": "Wald", "detail_url": "https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=7", "total": {}, "fractions": [{"name": str(faction or "Unbekannt"), "counts": {"no": 1}, "total": 1}],
                        "members": [{"name": "Kamann, Uwe", "faction": faction, "vote": "no", "refiled_to": "AfD"}]}
                text = Page(vote_summary({"votes": [vote]})).text()
                self.assertIn(f"Kamann, Uwe (dort {named})", text)
                self.assertNotIn("None", text)


if __name__ == "__main__":
    unittest.main()
