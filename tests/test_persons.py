"""scripts/persons.py: what pages, export and facts ask about a Person."""
from __future__ import annotations

import contextlib
import io
import unittest

import _support  # noqa: F401
import facts
import member_rows
import person_registry as registry
import persons
from _registry_fixture import RegistryFixture
from stable_ids import roster_occurrence_id, stable_key


class PersonMapTests(RegistryFixture, unittest.TestCase):
    # Value: protects=metric SQL reads the map of the moment; fails_when=mp_canonical is a copy that a later merge leaves behind; why_new=the facts engine kept a TEMP copy and compared it row by row on every metric; seam=facts.ensure_canonical
    def test_mp_canonical_follows_the_store(self):
        conn = self.open_store()
        ada = self.up(conn, "speech-v1-a", "xml:1", "Ada Example", xml="1")
        bea = self.up(conn, "speech-v1-b", "xml:2", "Bea Example", xml="2")
        facts.ensure_canonical(conn)
        before = persons.person_of(conn)
        self.assertNotEqual(before[ada], before[bea])
        registry.merge(conn, [before[ada], before[bea]])
        after = {row["mp_id"]: row["canonical_id"] for row in conn.execute("SELECT mp_id, canonical_id FROM mp_canonical")}
        self.assertEqual(after, {ada: after[ada], bea: after[ada]})
        self.assertEqual(persons.person_of(conn), after)


class PersonenseiteTests(RegistryFixture, unittest.TestCase):
    def names_with_page(self, conn) -> set[str]:
        """Their names by ``with_page``, after checking that the page list says the same."""
        with contextlib.redirect_stderr(io.StringIO()) as printed:
            pages = persons.with_page(conn)
        self.assertEqual(printed.getvalue(), "")
        with contextlib.redirect_stderr(io.StringIO()):
            people, lookup = member_rows.collect_abgeordnete(conn)
        self.assertEqual({mp["id"] for mp in people if mp["has_page"]}, pages)
        self.assertEqual(set(lookup.values()), pages)
        return {mp["name"] for mp in people if mp["id"] in pages}

    # Value: protects=who has a Personenseite: a speaker, a Beitrag's author, an MdB of DIP's list, a voter with a proven Mandat, and nobody known from a roll call that proves none; a page once earned stays when the next build holds no row of the person; fails_when=one of the rules leaves with_page, the page list or the links decide by another rule, or it prints into the build log; why_new=the rule stood in two functions and the export read the links; seam=persons.with_page, member_rows.collect_abgeordnete
    def test_who_has_a_page(self):
        first = self.open_store()
        self.up(first, stable_key("speech", "s", "1"), "xml:1", "Sam Speaker", xml="1")
        self.up(first, stable_key("contribution", "s", "1"), "xml:2", "Bea Beitrag", xml="2")
        self.up(first, roster_occurrence_id("5"), "dip:5", "Rita Roster", dip="5", mdb=True, party="SPD")
        self.vote_up(first, "v1", "Vera Vote", "SPD", "https://www.bundestag.de/abgeordnete/vera")
        first.execute("INSERT INTO protocols(id, document_number, date, created_at, updated_at) VALUES ('p', '21/1', '2026-06-10', '', '')")
        first.execute("INSERT INTO votes(id, protocol_id, date, yes_count, no_count, abstain_count, absent_count, top_link_step, created_at, updated_at) "
                      "VALUES ('v2', 'p', '2026-06-10', 1, 0, 0, 0, 'none', '', '')")
        self.vote_up(first, "v2", "Mia Mandat", "SPD", "https://www.bundestag.de/abgeordnete/mia")
        registry.reconcile(first)
        self.assertEqual(self.names_with_page(first), {"Sam Speaker", "Bea Beitrag", "Rita Roster", "Mia Mandat"})
        second = self.next_build(first)
        registry.reconcile(second)
        self.assertEqual(self.names_with_page(second), {"Sam Speaker", "Bea Beitrag", "Rita Roster"})


if __name__ == "__main__":
    unittest.main()
