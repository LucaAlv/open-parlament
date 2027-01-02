"""Recipes pick "the first sitting" by protocol number, not by its text: Plenarprotokoll
21/99 comes before 21/100 (TODOS.md "Recipe SQL disagrees with the site's own counting
rules in edge cases", item 1)."""

from __future__ import annotations

import sqlite3
import unittest

import _support  # noqa: F401
import data_recipes
import persist_store as pulse_store

STAMP = "2026-11-04T00:00:00Z"


def store() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    pulse_store.initialize(conn)
    return conn


def add_sitting(conn: sqlite3.Connection, number: str, *agenda_items: str) -> None:
    """A Plenarprotokoll `number` with one agenda item per id in `agenda_items`."""
    conn.execute(
        "INSERT INTO protocols (id, document_number, date, created_at, updated_at) VALUES (?, ?, '2026-01-01', ?, ?)",
        (f"p{number}", number, STAMP, STAMP),
    )
    for index, item_id in enumerate(agenda_items, 1):
        conn.execute(
            "INSERT INTO agenda_items (id, protocol_id, item_index, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (item_id, f"p{number}", index, STAMP, STAMP),
        )


def add_vote(conn: sqlite3.Connection, vote_id: str, *agenda_items: str) -> None:
    conn.execute(
        "INSERT INTO votes (id, date, title, yes_count, no_count, top_link_step, created_at, updated_at) VALUES (?, '2026-01-01', 'V', 5, 4, 'none', ?, ?)",
        (vote_id, STAMP, STAMP),
    )
    for item_id in agenda_items:
        conn.execute("INSERT INTO agenda_item_votes (agenda_item_id, vote_id, basis) VALUES (?, ?, 'drucksache_xml')", (item_id, vote_id))


def add_position(conn: sqlite3.Connection, position_id: str, *agenda_items: str) -> None:
    """A DIP position of Vorgang pr1 under each of `agenda_items`."""
    conn.execute(
        "INSERT INTO proceeding_positions (id, proceeding_id, created_at, updated_at) VALUES (?, 'pr1', ?, ?)",
        (position_id, STAMP, STAMP),
    )
    for item_id in agenda_items:
        conn.execute("INSERT INTO agenda_item_positions (agenda_item_id, proceeding_position_id, rank) VALUES (?, ?, 1)", (item_id, position_id))


def add_speech(conn: sqlite3.Connection, number: str, item_id: str) -> None:
    conn.execute(
        "INSERT INTO speeches (id, protocol_id, agenda_item_id, sequence, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)",
        (f"s-{item_id}", f"p{number}", item_id, STAMP, STAMP),
    )


class RecipeProtocolOrderTests(unittest.TestCase):
    def test_a_vote_in_two_sittings_belongs_to_the_numerically_first_one(self) -> None:
        conn = store()
        self.addCleanup(conn.close)
        # 21/100 < 21/99 as text; the sitting that came first is 21/99.
        add_sitting(conn, "21/100", "a100")
        add_sitting(conn, "21/99", "a99")
        add_vote(conn, "v1", "a100", "a99")
        row = conn.execute(data_recipes.RECIPES_BY_ID["r4-knappste-abstimmungen"]["sql"]).fetchone()
        self.assertEqual(row["document_number"], "21/99")

    def test_the_wahlperiode_decides_before_the_sitting_number(self) -> None:
        conn = store()
        self.addCleanup(conn.close)
        add_sitting(conn, "20/200", "a20")
        add_sitting(conn, "21/5", "a21")
        add_vote(conn, "v1", "a21", "a20")
        row = conn.execute(data_recipes.RECIPES_BY_ID["r4-knappste-abstimmungen"]["sql"]).fetchone()
        self.assertEqual((row["document_number"], row["wahlperiode"]), ("20/200", 20))

    def test_a_vote_in_one_sitting_still_belongs_to_it(self) -> None:
        conn = store()
        self.addCleanup(conn.close)
        add_sitting(conn, "21/100", "a100")
        add_vote(conn, "v1", "a100")
        row = conn.execute(data_recipes.RECIPES_BY_ID["r4-knappste-abstimmungen"]["sql"]).fetchone()
        self.assertEqual(row["document_number"], "21/100")

    def test_a_proceeding_names_its_numerically_first_sitting(self) -> None:
        conn = store()
        self.addCleanup(conn.close)
        add_sitting(conn, "21/100", "a100")
        add_sitting(conn, "21/99", "a99")
        conn.execute("INSERT INTO proceedings (id, title, created_at, updated_at) VALUES ('pr1', 'T', ?, ?)", (STAMP, STAMP))
        for item_id in ("a100", "a99"):
            add_position(conn, f"pp-{item_id}", item_id)
            add_speech(conn, "21/100" if item_id == "a100" else "21/99", item_id)
        row = conn.execute(data_recipes.RECIPES_BY_ID["r5-vorgaenge-meiste-reden"]["sql"]).fetchone()
        self.assertEqual((row["erste_drucksache"], row["sitzungen"]), ("21/99", 2))

    # Value: protects=r5 counts the Reden of every Tagesordnungspunkt a DIP position lies under, each Rede once, though two positions of the Vorgang share an item; fails_when=r5 reads one item per position, so a Finanzplan debated with 18 Einzelpläne counts the last one's Reden; why_new=13 Vorgänge were undercounted (Finanzplan 2026 bis 2030: 79 of 363 Reden); seam=recipe r5
    def test_a_position_under_several_items_counts_the_reden_of_each(self) -> None:
        conn = store()
        self.addCleanup(conn.close)
        add_sitting(conn, "21/99", "a1", "a2", "a3")
        conn.execute("INSERT INTO proceedings (id, title, created_at, updated_at) VALUES ('pr1', 'T', ?, ?)", (STAMP, STAMP))
        add_position(conn, "pp-1", "a1", "a2")
        add_position(conn, "pp-2", "a2")
        for item_id in ("a1", "a2", "a3"):
            add_speech(conn, "21/99", item_id)
        row = conn.execute(data_recipes.RECIPES_BY_ID["r5-vorgaenge-meiste-reden"]["sql"]).fetchone()
        self.assertEqual((row["reden"], row["sitzungen"]), (2, 1))

    def test_reden_on_the_agenda_do_not_count_for_the_vorgang_they_name(self) -> None:
        """18/44: three Reden on taking a Gesetz off the agenda are no Reden on the Gesetz."""
        conn = store()
        self.addCleanup(conn.close)
        add_sitting(conn, "18/44", "agenda", "debate")
        conn.execute("UPDATE agenda_items SET top_id = 'Zur Geschäftsordnung', heading = '' WHERE id = 'agenda'")
        conn.execute("UPDATE agenda_items SET top_id = 'Zur Geschäftsordnung', heading = 'Beratung' WHERE id = 'debate'")
        conn.execute("INSERT INTO proceedings (id, title, created_at, updated_at) VALUES ('pr1', 'T', ?, ?)", (STAMP, STAMP))
        for item_id in ("agenda", "debate"):
            add_position(conn, f"pp-{item_id}", item_id)
            add_speech(conn, "18/44", item_id)
        row = conn.execute(data_recipes.RECIPES_BY_ID["r5-vorgaenge-meiste-reden"]["sql"]).fetchone()
        self.assertEqual(row["reden"], 1)


if __name__ == "__main__":
    unittest.main()
