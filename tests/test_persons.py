"""scripts/persons.py: what pages, export and facts ask about a Person."""
from __future__ import annotations

import unittest

import _support  # noqa: F401
import facts
import person_registry as registry
import persons
from _registry_fixture import RegistryFixture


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


if __name__ == "__main__":
    unittest.main()
