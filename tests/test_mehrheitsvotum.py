"""Mehrheitsvotum (CONTEXT.md): the Stimme most MdBs of a Zusammenschluss gave
among Ja, Nein and Enthaltung; none on a tie or when nobody voted. Derived from
the counts at persist and render time, never read from a cached report (E2)."""

from __future__ import annotations

import copy
import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import _site_store_fixture
import data_recipes
import derive
import persist_store as pulse_store
from _support import FIXTURES
from _votes_fixture import fractions_of, vote_summary
from render.pages import abgeordnete


class MajorityVoteTests(unittest.TestCase):
    def test_plurality_among_ja_nein_enthaltung(self) -> None:
        # C6: 40 Ja / 35 Nein / 25 Enthaltung is Ja, the plurality (CONTEXT.md,
        # "Mehrheitsvotum"), even though Ja is below half of the votes cast.
        self.assertEqual(derive.majority_vote({"yes": 40, "no": 35, "abstain": 25}), "yes")
        self.assertEqual(derive.majority_vote({"yes": 3, "no": 9, "abstain": 1}), "no")
        self.assertEqual(derive.majority_vote({"yes": 0, "no": 0, "abstain": 4}), "abstain")

    def test_a_shared_top_count_has_none(self) -> None:
        self.assertIsNone(derive.majority_vote({"yes": 5, "no": 5, "abstain": 1}))
        self.assertIsNone(derive.majority_vote({"yes": 3, "no": 3, "abstain": 3}))
        self.assertIsNone(derive.majority_vote({"yes": 1, "no": 4, "abstain": 4}))

    def test_a_tie_below_the_top_does_not_matter(self) -> None:
        self.assertEqual(derive.majority_vote({"yes": 7, "no": 2, "abstain": 2}), "yes")

    def test_nobody_voted_has_none_and_nicht_abgegeben_is_no_stimme(self) -> None:
        self.assertIsNone(derive.majority_vote({"yes": 0, "no": 0, "abstain": 0}))
        self.assertIsNone(derive.majority_vote({"yes": 0, "no": 0, "abstain": 0, "absent": 9}))
        # Twelve MdBs did not vote; the one Ja is still the Mehrheitsvotum.
        self.assertEqual(derive.majority_vote({"yes": 1, "no": 0, "abstain": 0, "absent": 12}), "yes")

    def test_missing_keys_and_no_counts(self) -> None:
        self.assertEqual(derive.majority_vote({"yes": 2}), "yes")
        self.assertIsNone(derive.majority_vote({}))
        self.assertIsNone(derive.majority_vote(None))
        self.assertEqual(derive.majority_vote({"yes": "3", "no": None}), "yes")


def stale_report() -> dict:
    """The fixture report with a cached leading_vote that contradicts the counts
    in every way an old parser got it wrong."""
    report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
    vote = report["agenda_items"][0]["votes"][0]
    vote["fractions"] = [
        # A tie: max() used to pick "yes".
        {"name": "SPD", "counts": {"yes": 5, "no": 5, "abstain": 0, "absent": 0}, "total": 10, "leading_vote": "yes"},
        # Nobody voted: used to be "absent".
        {"name": "CDU/CSU", "counts": {"yes": 0, "no": 0, "abstain": 0, "absent": 9}, "total": 9, "leading_vote": "absent"},
        # A plurality below half: Ja, though the cached value says otherwise.
        {"name": "FDP", "counts": {"yes": 40, "no": 35, "abstain": 25, "absent": 0}, "total": 100, "leading_vote": "no"},
    ]
    return report


class StaleCachedReportTests(unittest.TestCase):
    """F1/E2: a cached report whose leading_vote is wrong gives the same,
    correct value in the database and in the pages."""

    def test_the_database_row_is_derived_from_the_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                pulse_store.persist_report(conn, stale_report())
                rows = {
                    row["name"]: row["leading_vote"]
                    for row in conn.execute(
                        "SELECT p.name, vf.leading_vote FROM vote_fractions vf JOIN parties p ON p.id = vf.party_id"
                    )
                }
            finally:
                conn.close()
        self.assertEqual(rows, {"SPD": None, "CDU/CSU": None, "FDP": "yes"})

    def test_the_vote_panel_shows_no_pill_for_a_tie_or_nobody_voting(self) -> None:
        report = stale_report()
        markup = vote_summary(report["agenda_items"][0], report=report)
        rows = {
            re.search(r"<strong>([^<]+)</strong>", block).group(1): block
            for block in markup.split('<div class="vote-fraction-row">')[1:]
        }
        self.assertEqual(set(rows), {"SPD", "CDU/CSU", "FDP"})
        self.assertNotIn('<em class="vote-pill', rows["SPD"])
        self.assertNotIn('<em class="vote-pill', rows["CDU/CSU"])
        self.assertIn('<em class="vote-pill vote-yes">ja</em>', rows["FDP"])
        # "nicht abgegeben" is a Stimme count, never a Mehrheitsvotum pill.
        self.assertNotIn("vote-absent", "".join(re.findall(r'<em class="vote-pill[^>]*>', markup)))

    def test_the_votes_archive_gives_them_no_position(self) -> None:
        report = stale_report()
        entry = {"report": report, "page_path": Path("plenarprotokoll-20-999.html")}
        rows = _site_store_fixture.archive_rows([entry])
        # SPD (tie) and CDU/CSU (nobody voted) have none; FDP's Ja is a plurality
        # below half of the votes, which the chip's stricter Ja-Mehrheit rejects.
        self.assertEqual(rows[0]["fraction_positions"], {"FDP": "tie"})
        markup = _site_store_fixture.archive_page(rows)
        self.assertNotIn('data-fraktion-chip="SPD"', markup)
        self.assertNotIn('data-fraktion-chip="CDU/CSU"', markup)

    def test_a_party_merge_that_ends_in_a_tie_stores_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                now = pulse_store.utc_now()
                keeper = conn.execute(
                    "INSERT INTO parties(id, name, created_at, updated_at) VALUES ('clean', 'CDU/CSU', ?, ?)", (now, now)
                )
                keeper = "clean"
                duplicate = conn.execute(
                    "INSERT INTO parties(id, name, created_at, updated_at) VALUES ('dirty', \"['CDU/CSU']\", ?, ?)", (now, now)
                )
                duplicate = "dirty"
                conn.execute("INSERT INTO votes(id, top_link_step, created_at, updated_at) VALUES ('v1', 'none', ?, ?)", (now, now))
                for party_id, yes, no in ((keeper, 6, 0), (duplicate, 0, 6)):
                    conn.execute(
                        "INSERT INTO vote_fractions(vote_id, party_id, yes_count, no_count, total_count, leading_vote, rank) "
                        "VALUES ('v1', ?, ?, ?, ?, ?, 1)",
                        (party_id, yes, no, yes + no, "yes" if yes else "no"),
                    )
                conn.commit()
                pulse_store.initialize(conn)
                row = conn.execute("SELECT yes_count, no_count, leading_vote FROM vote_fractions").fetchone()
            finally:
                conn.close()
        self.assertEqual(dict(row), {"yes_count": 6, "no_count": 6, "leading_vote": None})


class ReadersSkipANullMehrheitsvotumTests(unittest.TestCase):
    """Every reader of the Abweichung counts the persisted
    ``vote_members.abweichung``, which is 0 where the Mehrheitsvotum is NULL
    and for nobody in fraktionslos."""

    #: SPD ties (no Mehrheitsvotum), nobody in the CDU/CSU voted, the FDP's
    #: Mehrheitsvotum is Ja and fraktionslos has a "minority".
    BASE = [
        ("Sara SPD", "SPD", "yes"), ("Sven SPD", "SPD", "no"),
        ("Carl CDU", "CDU/CSU", "absent"), ("Cora CDU", "CDU/CSU", "absent"),
        ("Fia FDP", "FDP", "yes"), ("Fynn FDP", "FDP", "yes"),
        ("Frieda Frei", "fraktionslos", "yes"), ("Fritz Frei", "fraktionslos", "yes"), ("Fred Frei", "fraktionslos", "no"),
    ]

    @staticmethod
    def roll_call(vote_id: str, rows: list[tuple[str, str, str]]) -> dict:
        members = [{"name": name, "faction": faction, "vote": stimme} for name, faction, stimme in rows]
        for member in members:
            # One profile per name, so a member who changes Fraktion stays one MdB.
            member["profile_url"] = f"https://www.bundestag.de/abgeordnete/{member['name'].replace(' ', '-').lower()}"
        fractions = fractions_of(members)
        return {
            "id": vote_id, "title": f"Abstimmung {vote_id}", "date": "2024-05-15",
            "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={vote_id}",
            "document_numbers": ["20/123"],  # printed under TOP 1 of the fixture: vote_links places the vote there
            "fractions": fractions, "members": members,
            "total": {key: sum(row["counts"][key] for row in fractions) for key in derive.VOTE_COUNT_KEYS},
        }

    def store(self, tmp: str, *votes: list[tuple[str, str, str]]) -> sqlite3.Connection:
        conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
        pulse_store.initialize(conn)
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        report["agenda_items"][0]["votes"] = [self.roll_call(str(901 + index), rows) for index, rows in enumerate(votes)]
        with conn:
            pulse_store.persist_report(conn, report)
        return conn

    RECIPE = next(r for r in data_recipes.RECIPES if r["id"] == "r3-abweichler")

    def r3_rows(self, conn: sqlite3.Connection) -> list[tuple]:
        conn.execute("DROP TABLE IF EXISTS temp.mp_canonical")
        conn.execute("CREATE TEMP TABLE mp_canonical AS SELECT id AS mp_id, person_id AS canonical_id, 1 AS has_page, NULL AS accented_name FROM mps")
        sql = self.RECIPE["sql"].rstrip().removesuffix("LIMIT 5;")
        return [tuple(row) for row in conn.execute(sql)]

    def test_r3_abweichler_skips_a_null_mehrheitsvotum_and_excludes_fraktionslos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = self.store(tmp, self.BASE)
            try:
                # The SPD's Nein has no Mehrheitsvotum to break, the FDP agrees
                # on Ja, and fraktionslos is no Zusammenschluss: nobody deviates.
                self.assertEqual(self.r3_rows(conn), [])
            finally:
                conn.close()
        with tempfile.TemporaryDirectory() as tmp:
            # ...whereas a Nein against the FDP's Ja counts.
            conn = self.store(tmp, [*self.BASE, ("Fiete FDP", "FDP", "yes"), ("Flo FDP", "FDP", "no")])
            try:
                self.assertEqual([row[3:] for row in self.r3_rows(conn)], [("FDP", 1)])
            finally:
                conn.close()

    # Value: protects=a Fraktion switcher's deviations are counted per Fraktion with a fixed row order, each row naming the Fraktion it was measured against; fails_when=r3 groups by person only (an arbitrary vote row names the Fraktion) or the order has non-unique ties; why_new=every fixture member had one Fraktion; seam=none; no_claim=a real switcher in the reference store
    def test_r3_counts_a_fraktion_switcher_once_per_fraktion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Wanda votes Nein against the FDP's Ja, then, in the SPD, against its Ja.
            conn = self.store(
                tmp,
                [("Fia FDP", "FDP", "yes"), ("Fynn FDP", "FDP", "yes"), ("Wanda Wechsel", "FDP", "no")],
                [("Sara SPD", "SPD", "yes"), ("Sven SPD", "SPD", "yes"), ("Wanda Wechsel", "SPD", "no")],
            )
            try:
                rows = self.r3_rows(conn)
                self.assertEqual([row[2:] for row in rows], [("Wanda Wechsel", "FDP", 1), ("Wanda Wechsel", "SPD", 1)])
                self.assertEqual(rows[0][0], rows[1][0])
            finally:
                conn.close()

    def test_r3_title_and_metric_wording_say_anders_als_die_mehrheit(self) -> None:
        self.assertIn("anders als die Mehrheit der eigenen Fraktion oder Gruppe", self.RECIPE["title"])
        import facts

        metric = facts.REGISTRY_BY_ID["meiste-abweichler"]
        self.assertIn("anders stimmten als die Mehrheit ihrer Fraktion oder Gruppe", metric["unit"])
        self.assertNotIn("Fraktionslinie", metric["caveat"])
        self.assertNotIn("gegen die Linie", metric["unit"])

    def test_meiste_abweichler_skips_a_null_mehrheitsvotum(self) -> None:
        import facts

        metric = facts.REGISTRY_BY_ID["meiste-abweichler"]
        cases = [
            # The SPD's Nein breaks no Mehrheitsvotum (a tie), the FDP agrees.
            (self.BASE, 0),
            # A Nein against the FDP's Ja counts.
            ([*self.BASE, ("Fiete FDP", "FDP", "yes"), ("Flo FDP", "FDP", "no")], 1),
        ]
        for rows, expected in cases:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp:
                conn = self.store(tmp, rows)
                try:
                    self.assertEqual([row["value"] for row in conn.execute(metric["sql"]).fetchall()], [expected])
                finally:
                    conn.close()


class AbweichlerParityTests(unittest.TestCase):
    """C1: ``derive.vote_abweichler`` names the same (vote, MdB) pairs the store
    holds with ``vote_members.abweichung = 1``, r3's predicate. r3 itself counts per MdB and Fraktion."""

    R3_PAIRS = (
        "SELECT vm.vote_id, m.display_name, p.name\n"
        "FROM vote_members vm\n"
        "JOIN mps m ON m.id = vm.mp_id\n"
        "JOIN parties p ON p.id = vm.party_id\n"
        "WHERE vm.abweichung = 1"
    )

    @staticmethod
    def roll_call(vote_id: str, rows: list[tuple[str, str, str]]) -> dict:
        members = [{"name": name, "faction": faction, "vote": stimme} for name, faction, stimme in rows]
        return {
            "id": vote_id,
            "title": f"Abstimmung {vote_id}",
            "date": "2024-05-15",
            "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={vote_id}",
            "document_numbers": [],
            "total": {},
            "fractions": fractions_of(members),
            "members": members,
        }

    def report(self) -> dict:
        report = json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))
        report["agenda_items"][0]["votes"] = [
            {**self.roll_call("901", [
                # SPD: Ja majority; one Nein (counts), one Enthaltung (never).
                ("Ada Eins", "SPD", "yes"), ("Bea Eins", "SPD", "yes"), ("Cem Eins", "SPD", "yes"),
                ("Dora Eins", "SPD", "no"), ("Emil Eins", "SPD", "abstain"),
                # CDU/CSU: Nein majority; one Ja (counts).
                ("Finn Eins", "CDU/CSU", "no"), ("Gus Eins", "CDU/CSU", "no"), ("Hanna Eins", "CDU/CSU", "yes"),
                # fraktionslos: a "minority" is never an Abweichung.
                ("Ida Eins", "fraktionslos", "yes"), ("Jan Eins", "fraktionslos", "yes"), ("Kai Eins", "fraktionslos", "no"),
            ]), "document_numbers": ["20/123"]},  # printed under TOP 1 of the fixture: vote_links places the vote there
        ]
        report["sitting_votes"] = [
            self.roll_call("902", [
                # FDP: Enthaltung majority, so no Ja or Nein is an Abweichung.
                ("Lia Zwei", "FDP", "abstain"), ("Max Zwei", "FDP", "abstain"), ("Nia Zwei", "FDP", "yes"),
                # Grüne (a spelling variant): Nein majority, one Ja.
                ("Ole Zwei", "Grüne", "no"), ("Pia Zwei", "BÜNDNIS 90/DIE GRÜNEN", "no"), ("Quinn Zwei", "Grüne", "yes"),
                # A tie has no Mehrheitsvotum.
                ("Rosa Zwei", "AfD", "yes"), ("Sam Zwei", "AfD", "no"),
            ]),
        ]
        return report

    def test_python_pairs_equal_the_r3_predicate_per_vote(self) -> None:
        report = self.report()
        python = {
            (str(vote["id"]), row["name"], group)
            for _, vote in derive.iter_report_votes(report)
            for group, entry in derive.vote_abweichler(vote).items()
            for row in entry["members"]
        }
        with tempfile.TemporaryDirectory() as tmp:
            conn = pulse_store.connect(Path(tmp) / "pulse.sqlite")
            try:
                pulse_store.initialize(conn)
                with conn:
                    pulse_store.persist_report(conn, report)
                stored = {tuple(row) for row in conn.execute(self.R3_PAIRS)}
            finally:
                conn.close()
        self.assertEqual(
            python,
            {("901", "Dora Eins", "SPD"), ("901", "Hanna Eins", "CDU/CSU"), ("902", "Quinn Zwei", "BÜNDNIS 90/DIE GRÜNEN")},
        )
        self.assertEqual(stored, python)
        # Every group is complete, so per-group parity holds too.
        states = {entry["state"] for _, vote in derive.iter_report_votes(report) for entry in derive.vote_abweichler(vote).values()}
        self.assertEqual(states, {"complete"})


class LabelTests(unittest.TestCase):
    # Value: protects=the panel shows a count the source did not print as unknown; fails_when=it prints "Nein 0";
    #   why_new=the store keeps NULL there, the pills printed 0; seam=render_vote_pills
    def test_a_count_the_source_does_not_give_is_shown_as_a_dash(self) -> None:
        import render_html as html

        self.assertEqual(
            re.findall(r"vote-(\w+)\">[^<]*<strong>([^<]*)</strong>", html.render_vote_pills({"yes": 300, "no": None, "abstain": 0})),
            [("yes", "300"), ("no", "–"), ("abstain", "0"), ("absent", "–")])

    # Value: protects=the bar beside the pills shares out only a tally the source gives whole; fails_when=300 Ja with an
    #   unknown Nein fills the bar with Ja; why_new=the bar summed a missing count as 0; seam=render_vote_stack
    def test_a_vote_total_with_a_missing_count_draws_an_empty_bar(self) -> None:
        import render_html as html

        for total in ({"yes": 300, "no": None, "abstain": None, "absent": None}, {"yes": 300, "no": 200, "abstain": 5}, {}):
            self.assertEqual(html.render_vote_stack(total), '<div class="vote-stack empty"></div>', total)
        self.assertEqual(
            re.findall(r'vote-(\w+)" style="width:([\d.]+)%', html.render_vote_stack({"yes": 300, "no": 100, "abstain": 0, "absent": 100})),
            [("yes", "60.00"), ("no", "20.00"), ("absent", "20.00")])

    def test_an_uncast_stimme_is_labelled_nicht_abgegeben_everywhere(self) -> None:
        import render_html as html

        self.assertEqual(html.VOTE_LABELS["absent"], "nicht abgegeben")
        page = abgeordnete.person_page(
            {
                "id": 1, "name": "Ada", "party": "SPD", "profile_url": "https://www.abgeordnetenwatch.de/profile/ada",
                "wahlperioden": [], "function": [], "person_roles": [], "speeches": [], "speech_count": 0,
                "total_chars": 0,
                "votes": [{"vote": "absent", "title": "T", "date": "2026-01-01"}],
            },
        )
        self.assertRegex(page, r'<p class="cast v-abs"[^>]*><i [^>]*></i><span>nicht abgegeben</span></p>')
        self.assertNotIn("Abwesend", page)


if __name__ == "__main__":
    unittest.main()
