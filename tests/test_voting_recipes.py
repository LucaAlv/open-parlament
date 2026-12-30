"""Recipes r8, r9 and r10: Mehrheitsvotum of two groups, uniform Stimmen, and who
stood on the side of the result (docs/data-methods.md, "Abstimmungsmuster")."""

from __future__ import annotations

import re
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as build
import data_manifest
import data_recipes
import derive
import persist_store as pulse_store

GRUENE, CDU, SPD, FDP, AFD, LINKE = "BÜNDNIS 90/DIE GRÜNEN", "CDU/CSU", "SPD", "FDP", "AfD", "Die Linke"


class VotingRecipeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.conn = pulse_store.connect(Path(tmp.name) / "store.sqlite")
        self.addCleanup(self.conn.close)
        pulse_store.initialize(self.conn)
        build._write_regierungsfraktionen(self.conn)
        self.count = 0

    def vote(self, sitting: str, day: str | None, groups: dict[str, tuple[int, ...]], *, result: str | None = "accepted",
             scope: str = "proposition", inverted: int | None = None, complete: bool = True) -> None:
        """One namentliche Abstimmung; ``groups`` maps a name to its Ja, Nein, Enthaltung (and nicht abgegeben)."""
        self.count += 1
        vote_id, now = f"v{self.count}", pulse_store.utc_now()
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                              " VALUES (?, ?, ?, 'Sitzung', '{}', ?, ?)", (f"p{sitting}", sitting, day, now, now))
            totals = [sum((*counts, 0)[index] for counts in groups.values()) for index in range(3)]
            self.conn.execute(
                "INSERT INTO votes(id, protocol_id, date, title, yes_count, no_count, abstain_count, result_raw, result_scope, inverted,"
                " abweichler_count, top_link_step, created_at, updated_at) VALUES (?, ?, ?, 'Titel', ?, ?, ?, ?, ?, ?, ?, 'none', ?, ?)",
                (vote_id, f"p{sitting}", day, *totals, result, scope, inverted, 0 if complete else None, now, now))
            for rank, (name, counts) in enumerate(groups.items(), 1):
                yes, no, abstain, absent = (*counts, 0)[:4]
                self.conn.execute("INSERT OR IGNORE INTO parties(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)", (name, name, now, now))
                self.conn.execute(
                    "INSERT INTO vote_fractions(vote_id, party_id, yes_count, no_count, abstain_count, absent_count, total_count, leading_vote, rank)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (vote_id, name, yes, no, abstain, absent, yes + no + abstain + absent,
                     derive.majority_vote({"yes": yes, "no": no, "abstain": abstain}), rank))

    def rows(self, recipe_id: str) -> list[dict]:
        cursor = self.conn.cursor()
        cursor.row_factory = sqlite3.Row
        return [dict(row) for row in cursor.execute(data_recipes.RECIPES_BY_ID[recipe_id]["sql"])]

    def r8(self) -> dict[tuple, dict]:
        return {(row["wahlperiode"], row["fraktion_a"], row["fraktion_b"]): row for row in self.rows("r8-gleiches-mehrheitsvotum")}

    def r9(self) -> dict[tuple, dict]:
        return {(row["wahlperiode"], row["fraktion"]): row for row in self.rows("r9-einheitliche-stimmen")}

    def r10(self) -> list[tuple]:
        return [(row["wahlperiode"], row["regierung_seit"], row["fraktionen_wie_ergebnis"], row["regierungsfraktionen_wie_ergebnis"],
                 row["abstimmungen"]) for row in self.rows("r10-mehrheitsvotum-und-ergebnis")]

    # Value: protects=the share of equal Mehrheitsvoten: equal, Ja against Nein and one Enthaltung are three cases that add up to
    #   the denominator, and a tie or a group nobody voted for leaves it; fails_when=an Enthaltung counts as opposition, two NULL
    #   majorities count as equal, or a vote without one stays in the denominator; why_new=r8; seam=recipe SQL
    def test_r8_counts_equal_opposed_and_one_enthaltung_and_leaves_out_a_missing_mehrheitsvotum(self) -> None:
        for cdu, spd in (((9, 1, 0), (5, 0, 0)), ((0, 0, 9), (1, 1, 5)), ((9, 0, 0), (0, 5, 0)), ((9, 0, 0), (0, 0, 5)),
                         ((4, 4, 0), (5, 0, 0)), ((9, 0, 0), (0, 0, 0, 5)), ((4, 4, 0), (2, 2, 0))):
            self.vote("21/50", "2026-01-15", {SPD: spd, CDU: cdu})
        row = self.r8()[(21, CDU, SPD)]
        self.assertEqual({name: row[name] for name in ("abstimmungen", "gleich", "ja_gegen_nein", "eine_enthaltung", "ohne_mehrheitsvotum")},
                         {"abstimmungen": 4, "gleich": 2, "ja_gegen_nein": 1, "eine_enthaltung": 1, "ohne_mehrheitsvotum": 3})
        self.assertEqual((row["gleich_prozent"], row["ja_gegen_nein_prozent"]), (50.0, 25.0))
        self.vote("21/50", "2026-01-15", {AFD: (1, 1, 0), FDP: (3, 0, 0)})
        only_none = self.r8()[(21, AFD, FDP)]
        self.assertEqual((only_none["abstimmungen"], only_none["gleich"], only_none["gleich_prozent"], only_none["ohne_mehrheitsvotum"]),
                         (0, None, None, 1))

    # Value: protects=who is a group: a Fraktion and a Gruppe of one party stay apart, Fraktionen of the same name in two
    #   Wahlperioden are not pooled, and fraktionslose and Unbekannt are in no pair; fails_when=a join by party pools them or the
    #   fraktionslose become a group with a position; why_new=r8, r9; seam=recipe SQL
    def test_r8_and_r9_keep_fraktion_gruppe_and_wahlperiode_apart(self) -> None:
        self.vote("20/10", "2022-01-20", {SPD: (5, 0, 0), LINKE: (0, 5, 0), "fraktionslos": (0, 2, 0), "Unbekannt": (1, 0, 0)})
        self.vote("20/160", "2024-03-21", {SPD: (5, 0, 0), derive.GRUPPE_DIE_LINKE: (5, 0, 0), derive.GRUPPE_BSW: (0, 0, 0, 9)})
        self.vote("21/10", "2025-06-26", {SPD: (5, 0, 0), LINKE: (5, 0, 0)})
        self.assertEqual({key: row["gleich_prozent"] for key, row in self.r8().items()}, {
            (21, LINKE, SPD): 100.0, (20, LINKE, SPD): 0.0, (20, derive.GRUPPE_DIE_LINKE, SPD): 100.0,
            (20, derive.GRUPPE_BSW, derive.GRUPPE_DIE_LINKE): None, (20, derive.GRUPPE_BSW, SPD): None})
        self.assertEqual(list(self.r8()), sorted(self.r8(), key=lambda key: (-key[0], key[1], key[2])))
        self.assertEqual({key: (row["abstimmungen"], row["ohne_stimme"]) for key, row in self.r9().items()}, {
            (21, LINKE): (1, 0), (21, SPD): (1, 0), (20, LINKE): (1, 0), (20, SPD): (2, 0),
            (20, derive.GRUPPE_DIE_LINKE): (1, 0), (20, derive.GRUPPE_BSW): (0, 1)})
        self.assertIsNone(self.r9()[(20, derive.GRUPPE_BSW)]["einheitlich_prozent"])

    # Value: protects=uniform means one kind of Stimme among those given: a nicht abgegebene Stimme does not break it, an
    #   Enthaltung beside Ja does without making it Ja and Nein, and a tie counts as a vote but not in the share of Stimmen like
    #   the majority; fails_when=absent members make a group divided, or a tie counts half its Stimmen as like the majority;
    #   why_new=r9; seam=recipe SQL
    def test_r9_counts_the_kinds_of_stimme_given(self) -> None:
        for counts in ((10, 0, 0, 4), (0, 0, 10), (9, 0, 1), (8, 2, 0), (3, 3, 0), (0, 0, 0, 10)):
            self.vote("21/50", "2026-01-15", {SPD: counts})
        row = self.r9()[(21, SPD)]
        self.assertEqual((row["abstimmungen"], row["einheitlich"], row["ja_und_nein"], row["gleichstand"], row["ohne_stimme"]), (5, 2, 2, 1, 1))
        self.assertEqual((row["einheitlich_prozent"], row["ja_und_nein_prozent"]), (40.0, 40.0))
        # 10 + 10 + 9 + 8 of 40 Stimmen; the tie's 6 are in neither.
        self.assertEqual((row["wie_mehrheit_prozent"], row["stimmen_je_abstimmung"]), (92.5, 9.2))
        self.assertEqual((row["mitglieder_min"], row["mitglieder_max"]), (6, 14))

    # Value: protects=what a Ja meant for an Antrag changes no figure of r8 and r9; fails_when=either reads votes.inverted or the
    #   outcome of the Antrag, so an unknown direction would move it; why_new=inverted is NULL for most votes; seam=recipe SQL
    def test_the_direction_of_a_vote_moves_neither_r8_nor_r9(self) -> None:
        self.vote("21/50", "2026-01-15", {SPD: (5, 1, 0), CDU: (0, 9, 0), AFD: (4, 0, 0)}, result="rejected")
        before = self.r8(), self.r9()
        with self.conn:
            self.conn.execute("UPDATE votes SET inverted = 1, result_scope = 'application', result_raw = NULL")
        self.assertEqual((self.r8(), self.r9()), before)

    # Value: protects=the side of the result is that of the ballot: Ja where it was accepted, Nein where rejected, turned back
    #   only where the source gives the Antrag's outcome of a rejecting recommendation; fails_when=every inverted vote is turned,
    #   or none; a vote without a result or with incomplete groups gets a pattern, or vanishes uncounted; why_new=r10; seam=recipe SQL
    def test_r10_side_of_the_result(self) -> None:
        groups = {CDU: (9, 0, 0), SPD: (5, 0, 0), AFD: (0, 4, 0), LINKE: (0, 0, 3)}
        flipped = {name: (no, yes, abstain) for name, (yes, no, abstain) in groups.items()}
        cases = ((groups, "accepted", "proposition", None), (groups, "accepted", "proposition", 1), (flipped, "rejected", "proposition", None),
                 (groups, "rejected", "application", 1), (flipped, "rejected", "application", None))
        for votes, result, scope, inverted in cases:
            self.vote("21/50", "2026-01-15", votes, result=result, scope=scope, inverted=inverted)
        self.vote("21/50", "2026-01-15", groups, result=None)
        self.vote("21/50", "2026-01-15", groups, complete=False)
        self.vote("21/50", "2026-01-15", {CDU: (9, 0, 0), SPD: (2, 2, 0), AFD: (4, 0, 0)})
        self.assertEqual(self.r10(), [(21, "2025-05-06", "CDU/CSU, SPD", "alle", 5), (21, "2025-05-06", "AfD, CDU/CSU", "einige", 1)])
        self.assertEqual({(row["abstimmungen_abschnitt"], row["ohne_ergebnis"], row["anteil_prozent"])
                          for row in self.rows("r10-mehrheitsvotum-und-ergebnis")}, {(6, 2, 83.3), (6, 2, 16.7)})

    # Value: protects=which Fraktionen governed on the day of a vote: the FDP until the day before its ministers were dismissed,
    #   nobody before a government was appointed in the Wahlperiode, and nobody in a later Wahlperiode until a row is
    #   entered; fails_when=a caretaker government lends its Fraktionen, the change falls on the wrong day, or the open last row
    #   leaks into WP 22; why_new=r10; seam=recipe SQL
    def test_r10_reads_the_government_of_the_day(self) -> None:
        ja = {SPD: (5, 0, 0), GRUENE: (5, 0, 0), FDP: (0, 5, 0)}
        for sitting, day in (("20/3", "2021-12-07"), ("20/4", "2021-12-08"), ("20/196", "2024-11-06"), ("20/197", "2024-11-07"),
                             ("20/214", "2025-03-18")):
            self.vote(sitting, day, ja)
        self.vote("20/205", "2024-12-16", {SPD: (5, 0, 0), GRUENE: (0, 0, 5), CDU: (0, 9, 0), FDP: (0, 5, 0)}, result="rejected")
        self.vote("22/9", "2029-05-10", {SPD: (5, 0, 0), CDU: (9, 0, 0)})
        self.vote("20/5", None, {SPD: (5, 0, 0)})
        both = "BÜNDNIS 90/DIE GRÜNEN, SPD"
        self.assertEqual(self.r10(), [
            (22, None, "CDU/CSU, SPD", None, 1),
            (20, "2024-11-07", both, "alle", 2), (20, "2024-11-07", "CDU/CSU, FDP", "keine", 1),
            (20, "2021-12-08", both, "einige", 2),
            (20, None, both, None, 1), (20, None, "SPD", None, 1)])
        self.assertEqual({row["regierung_seit"]: row["regierungsfraktionen"] for row in self.rows("r10-mehrheitsvotum-und-ergebnis")},
                         {None: None, "2024-11-07": both, "2021-12-08": "BÜNDNIS 90/DIE GRÜNEN, FDP, SPD"})

    # Value: protects=the hand-kept list of Regierungsfraktionen can be read by the SQL: canonical names in name order, real
    #   dates, periods of one Wahlperiode that follow each other without gap or overlap, only the last one open; fails_when=an
    #   entry spells a Fraktion otherwise and silently matches nothing, or two rows cover a day; why_new=the list is new; seam=none
    def test_the_regierungsfraktionen_are_canonical_and_do_not_overlap(self) -> None:
        by_wahlperiode: dict[int, list[tuple]] = {}
        for wahlperiode, start, end, fraktionen, _url in data_recipes.REGIERUNGSFRAKTIONEN:
            with self.subTest(wahlperiode=wahlperiode, start=start):
                self.assertEqual(date.fromisoformat(start).isoformat(), start)
                self.assertTrue(end is None or date.fromisoformat(end) > date.fromisoformat(start))
                self.assertEqual(list(fraktionen), sorted(set(fraktionen)))
                self.assertLessEqual(set(fraktionen), set(derive.STAMMDATEN_ZUSAMMENSCHLUESSE.values()) - derive.NO_ZUSAMMENSCHLUSS)
            by_wahlperiode.setdefault(wahlperiode, []).append((start, end))
        for periods in by_wahlperiode.values():
            self.assertEqual([end for _start, end in periods], [start for start, _end in periods[1:]] + [None])

    # Value: protects=the Stand the methods give is the one r10's caveat gives; fails_when=a change of government moves one of the
    #   two only; seam=none
    def test_the_methods_give_the_same_stand(self) -> None:
        text = (data_manifest.REPO_ROOT / "docs/data-methods.md").read_text(encoding="utf-8")
        self.assertIn(f"Stand {data_recipes.REGIERUNGSFRAKTIONEN_STAND},", text.split("**Regierungsfraktionen.**", 1)[1].split("\n", 1)[0])
        self.assertIn(f"(Stand {data_recipes.REGIERUNGSFRAKTIONEN_STAND})", data_recipes.RECIPES_BY_ID["r10-mehrheitsvotum-und-ergebnis"]["caveat"])

    # Value: protects=the mark for a share over few votes sits at the threshold; fails_when=it is off by one or reads the rows of
    #   a pattern instead of the period's votes; why_new=r8 to r10; seam=recipe SQL
    def test_few_votes_are_marked_below_the_threshold(self) -> None:
        for expected, votes in ((1, data_recipes.FEW_VOTES - 1), (0, 1)):
            for index in range(votes):
                self.vote("21/50", "2026-01-15", {CDU: (9, 0, 0), SPD: (5, 0, 0) if index % 2 else (0, 5, 0)})
            for recipe_id in ("r8-gleiches-mehrheitsvotum", "r9-einheitliche-stimmen", "r10-mehrheitsvotum-und-ergebnis"):
                with self.subTest(recipe=recipe_id, votes=self.count):
                    self.assertEqual({row["wenige_abstimmungen"] for row in self.rows(recipe_id)}, {expected})

    # Value: protects=the published wording claims no group decision, presence or alliance (CONTEXT.md, Mehrheitsvotum, nicht
    #   abgegeben, Regierungsfraktion), and no absolute majority: a Mehrheitsvotum is the most frequent Stimme, in vote 636 with 30
    #   of 65; fails_when=a text says Fraktionslinie, Koalition, abwesend, mehrheitlich or the like; why_new=r8 to r10; seam=none
    def test_the_texts_use_the_neutral_terms(self) -> None:
        recipes = [recipe for recipe in data_recipes.RECIPES if recipe["id"].split("-")[0] in {"r8", "r9", "r10"}]
        self.assertEqual(len(recipes), 3)
        for recipe in recipes:
            text = " ".join([recipe["title"], recipe["caveat"], recipe["method"], *(column["meaning"] for column in recipe["columns"])])
            with self.subTest(recipe=recipe["id"]):
                self.assertIsNone(re.search(r"Linie|disziplin|Koalition|Ampel|Lager|Bündnispartner|abwesend|Geschlossenheit|Rebell|Votum der Fraktion|mehrheitlich", text))

    # Value: protects=what r9 calls the number of members: vote_fractions.total_count, counted after members were moved to the
    #   Zusammenschluss the MdB-Stammdaten prove, so in WP 19 not what the Bundestag's list says (AfD 87 to 92, listed 84 to 91);
    #   fails_when=the text sends a reader to the list to check it; why_new=r9; seam=none
    def test_r9_does_not_call_the_corrected_number_of_members_that_of_the_list(self) -> None:
        columns = {column["name"]: column["meaning"] for column in data_recipes.RECIPES_BY_ID["r9-einheitliche-stimmen"]["columns"]}
        for name in ("mitglieder_min", "mitglieder_max"):
            with self.subTest(column=name):
                self.assertIn("nach der Berichtigung aus den MdB-Stammdaten", columns[name])
                self.assertNotIn("laut Abstimmungsliste", columns[name])

    # Value: protects=the caveat speaks of r9's counts, not of the dataset, which does hold reasons: Marieluise Beck explains her Ja
    #   in vote 380 in a stored Erklärung zur Abstimmung; fails_when=a text says the reasons are not in the data; why_new=r9; seam=none
    def test_r9_does_not_say_the_dataset_holds_no_reasons(self) -> None:
        caveat = data_recipes.RECIPES_BY_ID["r9-einheitliche-stimmen"]["caveat"]
        self.assertIn("Warum ein Mitglied anders als die übrigen stimmte oder keine Stimme abgab, zeigen diese Zahlen nicht.", caveat)
        self.assertNotIn("nicht in den Daten", caveat)

    # Value: protects=before the first listed day of a Wahlperiode the government of the one before was in office; before a later day
    #   of the same Wahlperiode (2024-11-07) it was not, and r10 names Regierungsfraktionen there; fails_when=a text says it of every
    #   listed day, or that every period begins with an appointment; why_new=the list is new; seam=none
    def test_only_the_first_day_of_a_wahlperiode_follows_a_government_of_the_one_before(self) -> None:
        self.assertGreater(len(data_recipes.REGIERUNGSFRAKTIONEN), len({row[0] for row in data_recipes.REGIERUNGSFRAKTIONEN}))
        text = (data_manifest.REPO_ROOT / "docs/data-methods.md").read_text(encoding="utf-8")
        self.assertIn("Vor dem ersten Tag, den die Tabelle für eine Wahlperiode nennt, war eine Bundesregierung aus der vorigen Wahlperiode im Amt", text)
        self.assertNotIn("Vor diesen Tagen", text)
        method = data_recipes.RECIPES_BY_ID["r10-mehrheitsvotum-und-ergebnis"]["method"]
        self.assertIn("ernannt oder die einer Fraktion entlassen wurden", method)
        self.assertIn("Für Abstimmungen vor der ersten Ernennung in einer Wahlperiode gibt es keine Regierungsfraktionen", method)

    # Value (download for newcomers, PR 2): protects=the size of the selection in the caveats is the one the methods define;
    #   fails_when=one of the two is measured again and the other keeps the old figure; seam=none
    def test_the_caveats_and_the_methods_give_the_same_roll_call_share(self) -> None:
        text = (data_manifest.REPO_ROOT / "docs/data-methods.md").read_text(encoding="utf-8")
        self.assertIn("Gemessen am 28.12.2026", text)
        self.assertIn("DIP nennt dort 9.315 Beschlüsse", text)
        self.assertIn("733 davon (7,9 %)", text)
        for recipe_id in ("r8-gleiches-mehrheitsvotum", "r9-einheitliche-stimmen", "r10-mehrheitsvotum-und-ergebnis"):
            caveat = data_recipes.RECIPES_BY_ID[recipe_id]["caveat"]
            self.assertIn("Von den 9.315 Beschlüssen", caveat)
            self.assertIn("im Bestand vom 28.12.2026 nennt, fielen 733 namentlich (7,9 %)", caveat)
        for language, sample in (("de", "Sitzungen im Bestand vom {{roll_call_day}}"), ("en", "sittings stored on {{roll_call_day}}")):
            self.assertIn(sample, (data_manifest.REPO_ROOT / f"docs/start-guide.{language}.md").read_text(encoding="utf-8"))

    # Value: protects=the caveat names the one Wahlperiode whose Fraktionen and Gruppen existed for different spans; the page shows WP
    #   21 only, where every pair has the same votes; fails_when=it says so of any Wahlperiode, so a reader takes a Fraktion of WP 21
    #   for a shorter-lived one; why_new=r8; seam=none
    def test_r8_names_the_wahlperiode_whose_groups_did_not_all_exist_equally_long(self) -> None:
        caveat = data_recipes.RECIPES_BY_ID["r8-gleiches-mehrheitsvotum"]["caveat"]
        self.assertIn("In der 20. Wahlperiode bestanden nicht alle Fraktionen und Gruppen gleich lang", caveat)
        self.assertNotIn("einer Wahlperiode bestanden", caveat)


if __name__ == "__main__":
    unittest.main()
