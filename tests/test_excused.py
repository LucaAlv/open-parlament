"""The Anlage "Entschuldigte Abgeordnete" leaves nothing behind but sums per
year and group (docs/plans/praesenz-datenschutz.md). Every name is invented."""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import excused
import persist_store

NOW = "2026-01-01T00:00:00Z"


def annex(*names: str, columns: int = 2, title: str = "Entschuldigte Abgeordnete") -> str:
    """A Protokoll with the list as the Bundestag prints it, notes and dates included."""
    rows = "".join(f"<tr><td>{name}</td><td>SPD</td>{'<td>24.12.2031</td>' if columns == 3 else ''}</tr>" for name in names)
    return ("<dbtplenarprotokoll><sitzungsverlauf/><anlagen><anlage><anlagen-titel>Anlage 1</anlagen-titel><anlagen-text anlagen-typ=\"x\">"
            f"<p>{title}</p><table><tr><th>Abgeordnete(r)</th><th/></tr>{rows}<tr><td>* aufgrund gesetzlichen Mutterschutzes</td></tr></table>"
            "</anlagen-text></anlage></anlagen></dbtplenarprotokoll>")


class ExcusedYears(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.conn = persist_store.connect(Path(directory.name) / "s.sqlite")
        persist_store.initialize(self.conn)
        self.addCleanup(self.conn.close)
        self.conn.commit()
        self.conn.execute("PRAGMA foreign_keys = OFF")  # members without a persons row
        self.xml: dict[str, str | None] = {}

    def votes(self, day: str, wahlperiode: int, count: int, members: dict[str, tuple[str, str]], *listed: str, xml: str | None = "") -> None:
        """``count`` votes in one sitting of ``day``: ``members`` name -> (group, Stimme)."""
        number = f"{wahlperiode}/{len(self.xml) + 1}"
        self.xml[number] = annex(*listed) if xml == "" else xml
        with self.conn as conn:
            conn.execute("INSERT INTO protocols(id, document_number, date, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (number, number, day, NOW, NOW))
            for index in range(count):
                vote = f"{number}#{index}"
                conn.execute("INSERT INTO votes(id, protocol_id, date, top_link_step, created_at, updated_at) VALUES (?, ?, ?, 'none', ?, ?)", (vote, number, day, NOW, NOW))
                for name, (group, stimme) in members.items():
                    conn.execute("INSERT OR IGNORE INTO parties(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)", (group, group, NOW, NOW))
                    conn.execute("INSERT OR IGNORE INTO mps(id, identity_key, person_id, display_name, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)", (name, name, name, name, NOW, NOW))
                    conn.execute("INSERT INTO vote_members(vote_id, mp_id, party_id, vote) VALUES (?, ?, ?, ?)", (vote, name, group, stimme))

    def later_year(self) -> None:
        self.votes("2031-01-15", 22, 0, {})

    def rows(self) -> list[tuple]:
        with self.conn:
            excused.fill(self.conn, self.xml.get)
        return [tuple(row) for row in self.conn.execute(
            "SELECT e.wahlperiode, e.jahr, p.name, e.votes, e.votes_without_list, e.cast_unlisted, e.cast_listed, e.absent_listed, e.absent_unlisted"
            " FROM excused_years e JOIN parties p ON p.id = e.party_id ORDER BY 1, 2, 3")]

    #: Two of each kind, so no count comes down to one person.
    SPD = {"Dr. Ada Muster": ("SPD", "absent"), "Bea Muster-Test": ("SPD", "absent"), "Cem Beispiel": ("SPD", "absent"), "Dora Beispiel": ("SPD", "absent"),
           "Emil Probe": ("SPD", "yes"), "Fee Probe": ("SPD", "no"), "Gül Şahin": ("SPD", "abstain")}

    # Value: protects=the four sums add up to the Stimmen of the year and say who was listed only as a number; fails_when=a
    #   listed member who voted counts as absent, or a title, an accent or a mark behind a name breaks the match;
    #   why_new=no reader of the Anlage; seam=excused.fill
    def test_the_stimmen_of_a_year_fall_into_four_sums(self) -> None:
        self.votes("2030-03-01", 22, 10, self.SPD, "Muster, Dr. Ada", "Muster-Test, Bea*", "Sahin, Gül", "Fremd, Nora")
        self.later_year()
        self.assertEqual(self.rows(), [(22, 2030, "SPD", 10, 0, 20, 10, 20, 20)])

    # Value: protects=a year two releases can be compared on is not published while it grows; fails_when=the running year has a
    #   row; why_new=the difference is one week's absences; seam=excused.fill
    def test_a_year_appears_once_a_later_one_has_begun(self) -> None:
        self.votes("2030-03-01", 22, 10, self.SPD, "Muster, Ada", "Muster-Test, Bea")
        self.assertEqual(self.rows(), [])
        self.later_year()
        self.assertEqual(len(self.rows()), 1)

    # Value: protects=no sum from which a named member's absence follows; fails_when=few votes, or one member with more
    #   missing Stimmen than the other sum holds, still give numbers; why_new=vote_members names who did not vote; seam=excused.fill
    def test_sums_that_would_point_at_a_member_are_withheld(self) -> None:
        self.votes("2030-03-01", 22, 9, self.SPD, "Muster, Ada", "Muster-Test, Bea")
        self.later_year()
        self.assertEqual(self.rows(), [(22, 2030, "SPD", 9, 0, None, None, None, None)])
        for listed in (("Muster, Ada",), ("Muster, Ada", "Muster-Test, Bea", "Beispiel, Cem", "Beispiel, Dora")):
            self.setUp()
            self.votes("2030-03-01", 22, 10, {**self.SPD, "Hal Zuviel": ("SPD", "absent")} if len(listed) == 1 else self.SPD, *listed)
            if len(listed) == 1:  # Ada alone is listed in a second sitting, where nobody else is away
                self.votes("2030-04-01", 22, 5, {"Cem Beispiel": ("SPD", "absent"), "Emil Probe": ("SPD", "yes")}, "Fremd, Nora")
            self.later_year()
            self.assertEqual(self.rows()[0][5:], (None,) * 4, listed)

    # Value: protects=a sitting whose file prints no list does not read as one where nobody was excused; fails_when=its
    #   Stimmen enter the sums; why_new=8 files; seam=excused.fill
    def test_votes_without_a_list_are_counted_apart(self) -> None:
        self.votes("2030-03-01", 22, 10, self.SPD, "Muster, Ada", "Muster-Test, Bea")
        self.votes("2030-03-02", 22, 1, self.SPD, xml=None)
        self.votes("2030-03-03", 22, 2, self.SPD, xml=annex(title="Erklärung nach § 31"))
        self.later_year()
        self.assertEqual(self.rows(), [(22, 2030, "SPD", 10, 3, 30, 0, 20, 20)])

    def test_members_without_a_group_and_namesakes(self) -> None:
        members = {**self.SPD, "Ida Allein": ("fraktionslos", "absent")}
        self.votes("2030-03-01", 22, 10, members, "Muster, Ada", "Muster-Test, Bea", "Allein, Ida")
        self.later_year()
        self.assertEqual([row[2] for row in self.rows()], ["SPD"])

    # Value: protects=neither a name nor a date, a mark or a note of the Anlage leaves the reader; fails_when=the store, an
    #   output or an error holds one; why_new=ADR 0003, health data; seam=excused.fill
    def test_nothing_of_the_anlage_leaves_the_reader_but_sums(self) -> None:
        self.votes("2030-03-01", 22, 10, self.SPD, "Muster, Ada*", "Muster-Test, Bea", "Geheim, Zoe")
        self.xml["22/1"] = annex("Muster, Ada*", "Muster-Test, Bea", "Geheim, Zoe", columns=3)
        self.votes("2030-05-01", 22, 1, self.SPD, xml="<anlagen><anlage>Entschuldigte Abgeordnete Geheim, Zoe</anlagen>")
        self.later_year()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with self.assertRaises(excused.AnnexError) as caught:
                self.rows()
            self.assertIn("22/2", str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)
            self.xml["22/2"] = None
            self.assertEqual(self.rows()[0][5:], (30, 0, 20, 20))
        dump = "\n".join(self.conn.iterdump()) + out.getvalue() + str(caught.exception)
        for word in ("Geheim", "Mutterschutz", "24.12.2031", "gesetzlich"):
            self.assertNotIn(word, dump)


if __name__ == "__main__":
    unittest.main()
