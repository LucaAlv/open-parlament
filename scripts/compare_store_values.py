#!/usr/bin/env python3
"""Compare two site output directories on the values a data correction moves.

    python3 scripts/compare_store_values.py OLD_DIR NEW_DIR [--cohort shared|all]

OLD_DIR and NEW_DIR are output directories of the site build (the ones holding
``data/open-parlament.sqlite`` and the generated pages), the baseline first.
Every commit that changes a stored value quotes this script's output, so a
reader can see the old value, the new value and the delta without re-deriving
them (CLAUDE.md, "When a fix moves a number, report the old and new values").

Two modes, chosen with ``--cohort``:

* ``shared`` (default), the fixed cohort: quantities that come from parsed
  protocols (speech characters, Redeanteil, votes, Mehrheitsvotum, each vote's
  outcome and Abweichler figures, and the vote groups: per group the
  vote_fractions counts, per member the counted and the listed group) are
  compared on the protocols present in both stores, so a newly acquired
  sitting cannot blur the delta of a value fix.
* ``all``, whole-store coverage: the same quantities over every protocol of
  each store, which is what shows what a rebuild added or lost.

Quantities that only exist store-wide (row counts, parties, the stored facts,
generated pages) are labelled ``[whole store]`` in both modes. A quantity with
no evidence in a store (a column the older schema does not have, an Abweichler
count that no compared vote has, a page directory that was not built, an export
of another state of the store) prints ``unavailable``, never 0.

The script only reads: both databases are opened with ``mode=ro`` and no
migration runs.

Exit codes: 0 compared (whether or not anything changed), 2 an input is not a
readable output directory.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NamedTuple, Sequence, TextIO

import facts
import reden
import sqlite_open
import validate_dip_protocol

UNAVAILABLE = "unavailable"
#: Per-protocol tables print at most this many changed protocols.
PER_PROTOCOL_LIMIT = 15
#: A list of changed periods prints at most this many lines.
LIST_LIMIT = 25
#: A changed vote lists at most this many members whose Abweichung moved.
MEMBER_LIMIT = 10
NO_GROUP = "(ohne Zuordnung)"
PARTY_MDBS_NOTE = "MdB per row of parties"
#: Display name of a vote_members row whose mp_id has no mps row.
ORPHAN_NAME = "(no mps row)"


class CompareError(Exception):
    """An input directory that cannot be compared (exit code 2)."""


@dataclass
class Store:
    """One side of the comparison: everything read from an output directory."""

    directory: Path
    conn: sqlite3.Connection
    _columns: dict[str, set[str] | None] = field(default_factory=dict)

    def columns(self, table: str) -> set[str] | None:
        """The table's columns, or None when the table does not exist."""
        if table not in self._columns:
            rows = self.conn.execute(f'PRAGMA table_info("{table}")').fetchall()
            self._columns[table] = {row[1] for row in rows} or None
        return self._columns[table]

    def has(self, table: str, *columns: str) -> bool:
        present = self.columns(table)
        return present is not None and all(column in present for column in columns)

    def close(self) -> None:
        self.conn.close()


def open_store(directory: Path) -> Store:
    path = directory / sqlite_open.STORE_RELATIVE
    if not path.is_file():
        raise CompareError(f"{directory}: no {sqlite_open.STORE_RELATIVE} (pass the site output directory)")
    try:
        conn = sqlite_open.open_readonly(path)
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1")
    except sqlite3.Error as error:
        raise CompareError(f"{path}: not a readable SQLite store ({error})") from error
    return Store(directory=directory, conn=conn)


# ---------------------------------------------------------------- measurement


class Withheld(NamedTuple):
    """What the comparison reads of a withheld unit, a turn nested in one, or an
    erased Beitrag. ``erste-reden`` binds it by ``redner_id`` (an erased unit by
    ``dip_person_id``), and the coverage per Fraktion groups it by ``fraktion``."""

    reason: str
    words: int
    would_be: str | None = None
    redner_id: str | None = None
    fraktion: str | None = None
    dip_person_id: str | None = None

    @property
    def always_stored(self) -> tuple[str, int, str | None, str | None]:
        """What every store with the withheld tables holds (schema 12)."""
        return (self.reason, self.words, self.redner_id, self.fraktion)


@dataclass
class Measured:
    """What one store yields. ``None`` marks a quantity without evidence."""

    tables: dict[str, int] = field(default_factory=dict)
    protocols: set[str] = field(default_factory=set)
    #: document_number -> characters / Reden of that protocol's speeches.
    chars_by_protocol: dict[str, int] | None = None
    unattributed_by_protocol: dict[str, int] | None = None
    #: (document_number, group label) -> Reden; the group is the Redeanteil row.
    reden_by_group: dict[tuple[str, str], int] | None = None
    #: (document_number, sprechrolle) -> Reden.
    reden_by_sprechrolle: dict[tuple[str, str], int] | None = None
    #: (document_number, kind) -> Beiträge (contributions): what is spoken and is no Rede.
    contributions_by_kind: dict[tuple[str, str], int] | None = None
    #: (document_number, reason) -> withheld units (ADR 0005); outside every count above.
    withheld_by_reason: dict[tuple[str, str], int] | None = None
    #: (document_number, rede_id) -> reason, own words, would_be and speaker of each withheld unit;
    #: would_be is None in a store before schema 19.
    withheld_units: dict[tuple[str, str], Withheld] | None = None
    #: (document_number, "<rede_id> marker <n>") -> its unit's reason, the turn's words, would_be and speaker of each
    #: turn nested in a withheld unit; would_be is "unread" where no entry reads the turn, and None in a
    #: store before schema 20. None as a whole: the store has no withheld_turns table.
    withheld_turns: dict[tuple[str, str], Withheld] | None = None
    #: (document_number, "units" | "nested turns") -> how many of them would be a Rede
    #: (``validate_dip_protocol.WOULD_BE_REDE``), which erste-reden counts; None where either table lacks would_be.
    withheld_reden: dict[tuple[str, str], int] | None = None
    #: (document_number, parser key) -> ("erased <kind>", words, None) of each erased Beitrag (ADR 0007).
    withheld_contributions: dict[tuple[str, str], tuple[str, int, str | None]] | None = None
    #: (document_number, "current party" | "no Zusammenschluss") -> Reden that name
    #: none in the Plenarprotokoll and are no Rede in a Sprechrolle.
    reden_without_fraktion: dict[tuple[str, str], int] | None = None
    #: (document_number or None, date, vote id) for every vote.
    votes: list[tuple[str | None, str | None, str]] | None = None
    #: (document_number or None, leading_vote or None) per vote_fractions row.
    leading: list[tuple[str | None, str | None]] | None = None
    #: vote id -> (protocols, (yes, no, abstain, absent)); a count is None where
    #: the store holds NULL (schema 10: the source gave no total).
    vote_totals: dict[str, tuple[list[str | None], tuple[Any, Any, Any, Any]]] | None = None
    #: vote id -> (protocols, application_result, abweichler_count) as persisted.
    vote_figures: dict[str, tuple[list[str | None], str | None, int | None]] | None = None
    #: vote id -> (protocols, votes.inverted: 1 a Ja rejects the Antrag, 0 it accepts it, None not established)
    vote_directions: dict[str, tuple[list[str | None], int | None]] | None = None
    #: vote id -> {member identity_key: (display name, abweichung 1 / 0 / None)}.
    vote_abweichungen: dict[str, dict[str, tuple[str, int | None]]] | None = None
    #: vote id -> {group name: (yes, no, abstain, absent, total)} from vote_fractions.
    vote_group_counts: dict[str, dict[str, tuple[Any, ...]]] | None = None
    #: vote id -> {member key: (display name, party_id name, listed_party_id name)}.
    vote_member_groups: dict[str, dict[str, tuple[str, str | None, str | None]]] | None = None
    #: name -> {"mps": rows of mps, "mdb": of them MdB, "reden": Reden naming it}
    parties: dict[str, dict[str, int]] | None = None
    has_roster: bool = False
    facts_snapshot: dict[str, list[list[Any]]] | None = None
    facts_rows: dict[tuple[str, str, str], tuple[int, int, str | None]] | None = None
    #: (period_kind, period_key, metric_id) -> (value, denominator, percentile)
    fact_values: dict[tuple[str, str, str], tuple[Any, Any, Any]] | None = None
    #: Zusammenführung of the store's mps rows by the rules of this tree (rows,
    #: entries, merges per provenance, name buckets left split).
    zusammenfuehrung: dict[str, int] | None = None
    bill_pages: int | None = None
    person_pages: int | None = None
    r3_rows: int | None = None


def _vote_protocols(store: Store) -> dict[str, list[str]]:
    """vote id -> the document numbers of the sittings it hangs off."""
    if not (store.has("agenda_item_votes") and store.has("agenda_items") and store.has("protocols")):
        return {}
    mapping: dict[str, list[str]] = {}
    for vote_id, number in store.conn.execute(
        "SELECT aiv.vote_id, p.document_number FROM agenda_item_votes aiv "
        "JOIN agenda_items ai ON ai.id = aiv.agenda_item_id "
        "JOIN protocols p ON p.id = ai.protocol_id"
    ):
        mapping.setdefault(str(vote_id), []).append(str(number))
    return mapping


def _count_pages(directory: Path, subdir: str, ignore: Iterable[str] = ("index.html",)) -> int | None:
    folder = directory / subdir
    if not folder.is_dir():
        return None
    pages = [path for path in folder.glob("*.html") if path.name not in set(ignore)]
    if not pages and not any(folder.iterdir()):
        return None
    return len(pages)


def _redeanteil_group_sql(store: Store) -> str:
    """The Redeanteil row a speech belongs to. Once the store carries the
    Sprechrolle, a speech by a Bundesregierung/Bundesrat/weitere speaker is its
    own row and not any Fraktion's (ADR 0001)."""
    return reden.GROUP_SQL if store.has("speeches", "sprechrolle") else "COALESCE(NULLIF(s.fraktion, ''), pa.name)"


def measure(store: Store, *, recipes: bool = True) -> Measured:
    conn = store.conn
    measured = Measured()
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        if name.startswith("sqlite_"):
            continue
        measured.tables[name] = int(conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0])

    if store.has("protocols", "document_number"):
        measured.protocols = {str(n) for (n,) in conn.execute("SELECT document_number FROM protocols")}

    if store.has("speeches", "char_count") and store.has("protocols", "document_number"):
        measured.chars_by_protocol = {
            str(number): int(chars)
            for number, chars in conn.execute(
                "SELECT p.document_number, SUM(s.char_count) FROM speeches s "
                "JOIN protocols p ON p.id = s.protocol_id GROUP BY p.document_number"
            )
        }
    if store.has("speeches", "unattributed_char_count") and store.has("protocols", "document_number"):
        # NULL means the report predates the measurement: no evidence, not 0.
        # SUM skips NULLs, so a protocol with some speeches measured and some
        # not would report a partial sum as its total; only a protocol whose
        # every speech carries a measurement gets a figure.
        measured.unattributed_by_protocol = {
            str(number): int(chars)
            for number, chars in conn.execute(
                "SELECT p.document_number, SUM(s.unattributed_char_count) FROM speeches s "
                "JOIN protocols p ON p.id = s.protocol_id GROUP BY p.document_number "
                "HAVING COUNT(s.unattributed_char_count) = COUNT(*)"
            )
            if chars is not None
        } or None
    if store.has("speeches", "fraktion") and store.has("mps", "party_id") and store.has("parties", "name"):
        group = _redeanteil_group_sql(store)
        measured.reden_by_group = {
            (str(number), str(label) if label else NO_GROUP): int(count)
            for number, label, count in conn.execute(
                f"SELECT p.document_number, {group}, COUNT(*) FROM speeches s "
                "JOIN protocols p ON p.id = s.protocol_id "
                "LEFT JOIN mps m ON m.id = s.mp_id "
                "LEFT JOIN parties pa ON pa.id = m.party_id "
                "GROUP BY p.document_number, 2"
            )
        }
    if store.has("speeches", "sprechrolle"):
        measured.reden_by_sprechrolle = {
            (str(number), str(role)): int(count)
            for number, role, count in conn.execute(
                "SELECT p.document_number, COALESCE(s.sprechrolle, 'keine'), COUNT(*) FROM speeches s "
                "JOIN protocols p ON p.id = s.protocol_id GROUP BY p.document_number, 2"
            )
        }

    if store.has("contributions", "kind"):
        measured.contributions_by_kind = {
            (str(number), str(kind)): int(count)
            for number, kind, count in conn.execute(
                "SELECT p.document_number, c.kind, COUNT(*) FROM contributions c "
                "JOIN protocols p ON p.id = c.protocol_id GROUP BY p.document_number, c.kind"
            )
        }

    if store.has("withheld_units", "reason", "word_count"):
        # Schema 19 added would_be; an older store (the --offline --repersist route) compares without it.
        would_be = "w.would_be" if store.has("withheld_units", "would_be") else "NULL"
        # Schema 18 added dip_person_id, by which erste-reden binds an erased unit; "" is a unit without one,
        # None a store that cannot tell.
        person = "COALESCE(w.dip_person_id, '')" if store.has("withheld_units", "dip_person_id") else "NULL"
        measured.withheld_units = {
            (str(number), str(rede_id)): Withheld(str(reason), int(words), kind, redner_id, fraktion, dip_person)
            for number, rede_id, reason, words, kind, redner_id, fraktion, dip_person in conn.execute(
                f"SELECT p.document_number, w.rede_id, w.reason, w.word_count, {would_be}, w.xml_redner_id, w.fraktion, {person} "
                "FROM withheld_units w JOIN protocols p ON p.id = w.protocol_id")}
        measured.withheld_by_reason = {}
        for (number, _rede_id), unit in measured.withheld_units.items():
            measured.withheld_by_reason[(number, unit.reason)] = measured.withheld_by_reason.get((number, unit.reason), 0) + 1

    if store.has("withheld_turns", "withheld_unit_id", "word_count") and store.has("withheld_units", "reason"):
        # Schema 20 added would_be; an older store compares without it, and a turn no entry reads is "unread".
        has_reading = store.has("withheld_turns", "would_be")
        reading = "COALESCE(t.would_be, 'unread')" if has_reading else "NULL"
        measured.withheld_turns = {
            (str(number), f"{rede_id} marker {marker}"): Withheld(str(reason), int(words), kind, redner_id, fraktion)
            for number, rede_id, marker, reason, words, kind, redner_id, fraktion in conn.execute(
                f"SELECT p.document_number, w.rede_id, t.marker, w.reason, t.word_count, {reading}, t.xml_redner_id, t.fraktion "
                "FROM withheld_turns t "
                "JOIN withheld_units w ON w.id = t.withheld_unit_id JOIN protocols p ON p.id = t.protocol_id")}
    if store.has("withheld_units", "would_be") and store.has("withheld_turns", "would_be"):
        marks = ", ".join("?" * len(validate_dip_protocol.WOULD_BE_REDE))
        measured.withheld_reden = {}
        for table, label in (("withheld_units", "units"), ("withheld_turns", "nested turns")):
            for number, count in conn.execute(
                f"SELECT p.document_number, COUNT(*) FROM {table} x JOIN protocols p ON p.id = x.protocol_id "
                f"WHERE x.would_be IN ({marks}) GROUP BY p.document_number", validate_dip_protocol.WOULD_BE_REDE):
                measured.withheld_reden[(str(number), label)] = int(count)

    if store.has("withheld_contributions", "kind", "word_count"):
        measured.withheld_contributions = {
            (str(number), str(key)): Withheld(f"{reason} {kind}", int(words))
            for number, key, reason, kind, words in conn.execute(
                "SELECT p.document_number, w.rede_id, w.reason, w.kind, w.word_count FROM withheld_contributions w "
                "JOIN protocols p ON p.id = w.protocol_id")
        }

    if store.has("speeches", "sprechrolle", "fraktion") and store.has("mps", "party_id"):
        # ADR 0001: a Rede whose protocol names no Zusammenschluss counts for the
        # speaker's party as the store holds it (an approximation of the
        # Zugehörigkeit on the day); with no party either it counts for none.
        measured.reden_without_fraktion = {
            (str(number), "current party" if party else "no Zusammenschluss"): int(count)
            for number, party, count in conn.execute(
                "SELECT p.document_number, pa.name, COUNT(*) FROM speeches s "
                "JOIN protocols p ON p.id = s.protocol_id "
                "LEFT JOIN mps m ON m.id = s.mp_id LEFT JOIN parties pa ON pa.id = m.party_id "
                "WHERE s.sprechrolle IS NULL AND (s.fraktion IS NULL OR s.fraktion = '') "
                "GROUP BY p.document_number, pa.name IS NOT NULL"
            )
        }

    if store.has("votes", "id", "date"):
        by_vote = _vote_protocols(store)
        measured.votes = []
        for vote_id, date in conn.execute("SELECT id, date FROM votes"):
            for number in by_vote.get(str(vote_id)) or [None]:
                measured.votes.append((number, date, str(vote_id)))
        if store.has("votes", "yes_count", "no_count", "abstain_count", "absent_count"):
            measured.vote_totals = {
                str(vote_id): (by_vote.get(str(vote_id)) or [None], (yes, no, abstain, absent))
                for vote_id, yes, no, abstain, absent in conn.execute(
                    "SELECT id, yes_count, no_count, abstain_count, absent_count FROM votes"
                )
            }
        if store.has("votes", "application_result", "abweichler_count"):
            measured.vote_figures = {
                str(vote_id): (by_vote.get(str(vote_id)) or [None], result, count)
                for vote_id, result, count in conn.execute("SELECT id, application_result, abweichler_count FROM votes")
            }
        if store.has("votes", "inverted"):
            measured.vote_directions = {
                str(vote_id): (by_vote.get(str(vote_id)) or [None], inverted)
                for vote_id, inverted in conn.execute("SELECT id, inverted FROM votes")
            }
        if store.has("vote_members", "vote_id", "mp_id", "abweichung") and store.has("mps", "id", "identity_key", "display_name"):
            measured.vote_abweichungen = {}
            for vote_id, key, name, flag in conn.execute(
                "SELECT vm.vote_id, COALESCE(m.identity_key, vm.mp_id), COALESCE(m.display_name, ?), vm.abweichung "
                "FROM vote_members vm LEFT JOIN mps m ON m.id = vm.mp_id",
                (ORPHAN_NAME,),
            ):
                measured.vote_abweichungen.setdefault(str(vote_id), {})[str(key)] = (str(name), flag)
        if store.has("vote_fractions", "vote_id", "party_id", "yes_count", "no_count", "abstain_count", "absent_count", "total_count") and store.has("parties", "id", "name"):
            measured.vote_group_counts = {}
            for vote_id, group, *counts in conn.execute(
                "SELECT vf.vote_id, pa.name, vf.yes_count, vf.no_count, vf.abstain_count, vf.absent_count, vf.total_count "
                "FROM vote_fractions vf LEFT JOIN parties pa ON pa.id = vf.party_id"
            ):
                measured.vote_group_counts.setdefault(str(vote_id), {})[str(group)] = tuple(counts)
        if store.has("vote_members", "vote_id", "mp_id", "party_id", "listed_party_id") and store.has("mps", "id", "identity_key", "display_name") and store.has("parties", "id", "name"):
            measured.vote_member_groups = {}
            for vote_id, key, name, group, listed in conn.execute(
                "SELECT vm.vote_id, COALESCE(m.identity_key, vm.mp_id), COALESCE(m.display_name, ?), pa.name, lp.name "
                "FROM vote_members vm LEFT JOIN mps m ON m.id = vm.mp_id "
                "LEFT JOIN parties pa ON pa.id = vm.party_id LEFT JOIN parties lp ON lp.id = vm.listed_party_id",
                (ORPHAN_NAME,),
            ):
                measured.vote_member_groups.setdefault(str(vote_id), {})[str(key)] = (str(name), group, listed)
        if store.has("vote_fractions", "vote_id", "leading_vote"):
            measured.leading = []
            for vote_id, leading in conn.execute("SELECT vote_id, leading_vote FROM vote_fractions"):
                for number in by_vote.get(str(vote_id)) or [None]:
                    measured.leading.append((number, leading))

    if store.has("parties", "id", "name") and store.has("mps", "party_id", "is_mdb"):
        measured.parties = {
            str(name): {"mps": int(mps), "mdb": int(mdb), "reden": 0}
            for name, mps, mdb in conn.execute(
                "SELECT pa.name, COUNT(m.id), COUNT(CASE WHEN m.is_mdb = 1 THEN 1 END) FROM parties pa "
                "LEFT JOIN mps m ON m.party_id = pa.id GROUP BY pa.id"
            )
        }
        # No MdB roster in the store (an update without --enrich mp-roster): the
        # MdB counts say nothing, not "0".
        measured.has_roster = bool(conn.execute("SELECT 1 FROM mps WHERE is_mdb = 1 LIMIT 1").fetchone())
        if store.has("speeches", "fraktion"):
            for name, reden in conn.execute(
                "SELECT fraktion, COUNT(*) FROM speeches WHERE fraktion IS NOT NULL AND fraktion <> '' GROUP BY fraktion"
            ):
                measured.parties.setdefault(str(name), {"mps": 0, "mdb": 0, "reden": 0})["reden"] = int(reden)

    try:
        measured.facts_snapshot = facts.read_snapshot(conn)
    except sqlite3.Error:
        measured.facts_snapshot = None
    if store.has("facts", "metric_id", "period_kind", "period_key", "complete", "publishable", "withheld"):
        measured.facts_rows = {
            (str(kind), str(key), str(metric)): (int(complete), int(publishable), withheld)
            for kind, key, metric, complete, publishable, withheld in conn.execute(
                "SELECT period_kind, period_key, metric_id, complete, publishable, withheld FROM facts"
            )
        }
    if store.has("facts", "metric_id", "period_kind", "period_key", "value", "denominator", "percentile"):
        measured.fact_values = {
            (str(kind), str(key), str(metric)): (value, denominator, percentile)
            for kind, key, metric, value, denominator, percentile in conn.execute(
                "SELECT period_kind, period_key, metric_id, value, denominator, percentile FROM facts"
            )
        }

    measured.zusammenfuehrung = _zusammenfuehrung(store)
    measured.bill_pages = _count_pages(store.directory, "bills")
    measured.person_pages = _count_pages(store.directory, "abgeordnete")
    if measured.person_pages is not None and store.has("person_aliases"):
        # Redirect pages: retired keys, keys a name-based guess moved elsewhere, and
        # those of a shared Redner-ID's emptied records.
        redirects = {row[0] for row in store.conn.execute("SELECT id FROM person_aliases")}
        if store.has("person_records", "home_person_id"):
            redirects |= {row[0] for row in store.conn.execute("SELECT DISTINCT home_person_id FROM person_records WHERE home_person_id != person_id")}
            redirects |= _emptied_homes(store)
        measured.person_pages -= sum((store.directory / "abgeordnete" / f"{key}.html").is_file() for key in redirects)
    if recipes:
        measured.r3_rows = _recipe_rows(store, "r3-abweichler")
    return measured


def _emptied_homes(store: Store) -> set[str]:
    """The person keys whose page is the redirect of a shared Redner-ID's emptied record."""
    if not (store.has("mps", "id") and store.has("person_records", "id", "identity_key", "evidence_json", "partition")):
        return set()
    import person_registry as registry

    conn = store.conn
    conn.row_factory = sqlite3.Row
    try:
        emptied = registry.emptied_records(conn)
        return {row["home_person_id"] for row in conn.execute("SELECT id, home_person_id FROM person_records") if row["id"] in emptied}
    finally:
        conn.row_factory = None


def _zusammenfuehrung(store: Store) -> dict[str, int] | None:
    """Re-run this tree's matching rules over the store's mps rows and return the
    statistics (rows, entries, merges per provenance, name buckets left split).
    A simulation on raw rows: it ignores reviewed corrections and the registry's
    durable/recomputed split, so its person count can differ from the stored one."""
    if not (store.has("mps", "id", "display_name") and store.has("parties")):
        return None
    import person_registry as registry

    conn = store.conn
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(row) for row in conn.execute("SELECT m.*, p.name AS party FROM mps m LEFT JOIN parties p ON p.id=m.party_id")]
        vote_ids, wahlperioden, days = {}, {}, {}
        if store.has("vote_members", "mp_id", "vote_id"):
            vote_ids, wahlperioden, days = registry._vote_evidence(conn)
        spoken = {}
        if store.has("speeches", "mp_id", "protocol_id") and store.has("contributions", "mp_id", "protocol_id"):
            spoken = registry._spoken_wahlperioden(conn)
        dip_activity_ids = {}
        if store.has("person_records", "id", "evidence_json"):
            dip_activity_ids = {record["id"]: json.loads(record["evidence_json"]).get("dip_activity_ids", ())
                                for record in conn.execute("SELECT id, evidence_json FROM person_records")}
        for row in rows:
            row["vote_ids"] = vote_ids.get(row["id"], set())
            row["vote_wahlperioden"] = wahlperioden.get(row["id"], set())
            row["vote_days"] = days.get(row["id"], set())
            row["spoken_wahlperioden"] = spoken.get(row["id"], set())
            row["dip_activity_ids"] = dip_activity_ids.get(row["id"], ())
        mandates = registry.load_mandates(conn) if store.has("mdb_zugehoerigkeiten") and store.has("mdb_stammdaten_stand") else None
        components, totals = registry.match_rows(rows, mandates=mandates)
        return dict(rows=len(rows), entries=len(components), merges_ext_id=totals["ext_id"],
                    merges_corroborated_name=totals["corroborated_name"],
                    merges_dip_activity=totals["dip_activity"], merges_unique_name=totals["unique_name"],
                    merges_stammdaten_name=totals["stammdaten_name"],
                    buckets_split_namesakes=totals["buckets_split_namesakes"], buckets_split_3plus=totals["buckets_split_3plus"])
    except sqlite3.Error:
        return None
    finally:
        conn.row_factory = None


def _exported_from(directory: Path) -> str | None:
    """The SHA-256 of the store the export was made from, as its manifest says."""
    return json.loads((directory / "data" / "exports" / "datenstand.json").read_text(encoding="utf-8")).get("source_sha256")


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _recipe_rows(store: Store, recipe_id: str) -> int | None:
    """Row count of a Daten recipe (without its LIMIT) run on the store's own
    Verteilkopie, the copy that carries the derived ``mp_canonical`` table. The
    SQL is the recipe as this tree defines it."""
    import data_manifest
    import data_recipes

    copy = data_manifest.distribution_copy(store.directory / "data" / "exports")
    if copy is None or _exported_from(store.directory) not in (None, _sha256(store.directory / sqlite_open.STORE_RELATIVE)):
        return None  # no copy, or one of an earlier state of this store

    recipe = data_recipes.RECIPES_BY_ID.get(recipe_id)
    if recipe is None:
        return None
    sql = re.sub(r"\s+LIMIT\s+\d+\s*;?\s*$", "", str(recipe["sql"]).strip(), flags=re.IGNORECASE)
    with tempfile.TemporaryDirectory() as scratch:
        unpacked = Path(scratch) / "copy.sqlite"
        try:
            with gzip.open(copy, "rb") as source, unpacked.open("wb") as target:
                shutil.copyfileobj(source, target)
        except (gzip.BadGzipFile, EOFError, zlib.error):
            return None  # a truncated or corrupt copy is no evidence, as a missing one; a disk error is not caught
        conn = sqlite_open.open_readonly(unpacked)
        try:
            return len(conn.execute(sql).fetchall())
        except sqlite3.Error:
            return None
        finally:
            conn.close()


# --------------------------------------------------------------------- report


def _shared(old: Measured, new: Measured) -> set[str]:
    return old.protocols & new.protocols


def _in(cohort: set[str] | None, number: str | None) -> bool:
    if cohort is None:
        return True
    return number is not None and number in cohort


def _fmt(value: Any) -> str:
    if value is None:
        return UNAVAILABLE
    if isinstance(value, float):
        return f"{value:.1f}"
    if isinstance(value, int):
        return f"{value:,}".replace(",", ".")
    return str(value)


def _delta(old: Any, new: Any) -> str:
    if old is None or new is None or isinstance(old, str) or isinstance(new, str):
        return ""
    change = new - old
    if change == 0:
        return "="
    return f"{change:+,}".replace(",", ".") if isinstance(change, int) else f"{change:+.1f}"


class Report:
    def __init__(self, out: TextIO) -> None:
        self.out = out

    def heading(self, title: str) -> None:
        print(f"\n== {title}", file=self.out)

    def row(self, label: str, old: Any, new: Any, *, indent: int = 2) -> None:
        delta = _delta(old, new)
        print(
            f"{' ' * indent}{label:<44} {_fmt(old):>14} -> {_fmt(new):<14} {delta}".rstrip(),
            file=self.out,
        )

    def line(self, text: str) -> None:
        print(f"  {text}", file=self.out)


def _compare_maps(
    report: Report,
    old: Mapping[str, Any] | None,
    new: Mapping[str, Any] | None,
    *,
    only_changed: bool = False,
    limit: int | None = None,
    order: Callable[[str], Any] | None = None,
) -> None:
    if old is None and new is None:
        report.row("(all)", None, None)
        return
    # A side without evidence still shows the other side's figures, against
    # "unavailable", so a new quantity reads as what it is, not as a jump from 0.
    keys = sorted(set(old or {}) | set(new or {}), key=order) if order else sorted(set(old or {}) | set(new or {}))
    rows = [
        (key, None if old is None else old.get(key, 0), None if new is None else new.get(key, 0)) for key in keys
    ]
    if only_changed:
        rows = [row for row in rows if row[1] != row[2]]
    if limit is not None and len(rows) > limit:
        # Against a side without evidence the other side's figure is the whole move.
        rows.sort(key=lambda row: -abs((0 if row[2] is None else row[2]) - (0 if row[1] is None else row[1])))
        rest = len(rows) - limit
        rows = rows[:limit]
    else:
        rest = 0
    for key, was, now in rows:
        report.row(key, was, now)
    if rest:
        report.line(f"... {rest} more changed")


def _filter_by_protocol(
    mapping: dict[Any, int] | None, cohort: set[str] | None, position: int = 0
) -> dict[Any, int] | None:
    if mapping is None:
        return None
    return {key: value for key, value in mapping.items() if _in(cohort, key[position] if isinstance(key, tuple) else key)}


def _collapse(mapping: dict[tuple[str, str], int] | None, cohort: set[str] | None) -> dict[str, int] | None:
    if mapping is None:
        return None
    total: Counter[str] = Counter()
    for (number, label), count in mapping.items():
        if _in(cohort, number):
            total[label] += count
    return dict(total)


def _share_rows(report: Report, old: dict[str, int] | None, new: dict[str, int] | None) -> None:
    if old is None and new is None:
        report.row("(all)", None, None)
        return
    old_total = sum(old.values()) or 1 if old is not None else 1
    new_total = sum(new.values()) or 1 if new is not None else 1
    labels = set(old or {}) | set(new or {})
    for label in sorted(labels, key=lambda name: -((new or {}).get(name, 0) + (old or {}).get(name, 0))):
        report.row(
            f"{label} (Reden)",
            None if old is None else old.get(label, 0),
            None if new is None else new.get(label, 0),
        )
        report.row(
            f"{label} (Anteil %)",
            None if old is None else round(100 * old.get(label, 0) / old_total, 1),
            None if new is None else round(100 * new.get(label, 0) / new_total, 1),
            indent=4,
        )


def compare(
    old_dir: Path, new_dir: Path, *, cohort: str = "shared", out: TextIO | None = None, recipes: bool = True
) -> None:
    out = out or sys.stdout
    old_store = open_store(old_dir)
    try:
        new_store = open_store(new_dir)
    except BaseException:
        old_store.close()
        raise
    try:
        old = measure(old_store, recipes=recipes)
        new = measure(new_store, recipes=recipes)
    finally:
        old_store.close()
        new_store.close()

    shared = _shared(old, new)
    scope: set[str] | None = shared if cohort == "shared" else None
    report = Report(out)
    print(f"compare_store_values: old={old_dir} new={new_dir}", file=out)
    only_old, only_new = len(old.protocols - new.protocols), len(new.protocols - old.protocols)
    if cohort == "shared":
        print(
            f"cohort: shared ({len(shared)} protocols in both; {only_old} only in old, {only_new} only in new)",
            file=out,
        )
    else:
        print(
            f"cohort: all (whole-store coverage; {len(old.protocols)} old, {len(new.protocols)} new protocols)",
            file=out,
        )

    report.heading("Row counts per table [whole store]")
    for table in sorted(set(old.tables) | set(new.tables)):
        report.row(table, old.tables.get(table), new.tables.get(table))

    report.heading("parties [whole store]: mps rows, MdB, Reden naming it")
    _party_rows(report, old, new)

    report.heading(f"vote_fractions.leading_vote [{cohort}]")
    if old.leading is None or new.leading is None:
        report.row("(all)", None if old.leading is None else "present", None if new.leading is None else "present")
    else:
        was = Counter(value or "NULL" for number, value in old.leading if _in(scope, number))
        now = Counter(value or "NULL" for number, value in new.leading if _in(scope, number))
        _compare_maps(report, dict(was), dict(now))

    report.heading(f"votes [{cohort}]")
    _vote_rows(report, old, new, scope)

    report.heading(f"vote totals (Ja, Nein, Enthaltung, nicht abgegeben) [{cohort}]")
    _vote_total_rows(report, old, new, scope)

    report.heading(
        f"vote outcome and Abweichler (votes.application_result, votes.abweichler_count, "
        f"vote_members.abweichung) [{cohort}]"
    )
    _vote_figure_rows(report, old, new, scope)

    report.heading(f"vote direction (votes.inverted) [{cohort}]")
    _vote_direction_rows(report, old, new, scope)

    report.heading(
        f"vote groups (vote_fractions counts, vote_members.party_id, listed_party_id) per vote and group [{cohort}]"
    )
    _vote_group_rows(report, old, new, scope)

    report.heading(f"speeches.char_count sum [{cohort}]")
    old_chars = _filter_by_protocol(old.chars_by_protocol, scope)
    new_chars = _filter_by_protocol(new.chars_by_protocol, scope)
    report.row(
        "sum over protocols",
        None if old_chars is None else sum(old_chars.values()),
        None if new_chars is None else sum(new_chars.values()),
    )
    if old_chars is not None and new_chars is not None:
        changed = sum(1 for key in set(old_chars) | set(new_chars) if old_chars.get(key) != new_chars.get(key))
        report.line(f"{changed} protocols changed; largest moves:")
        _compare_maps(report, old_chars, new_chars, only_changed=True, limit=PER_PROTOCOL_LIMIT)

    report.heading(f"unattributed characters per protocol [{cohort}]")
    old_un = _filter_by_protocol(old.unattributed_by_protocol, scope)
    new_un = _filter_by_protocol(new.unattributed_by_protocol, scope)
    report.row(
        "sum over protocols",
        None if old_un is None else sum(old_un.values()),
        None if new_un is None else sum(new_un.values()),
    )
    if old_un is not None and new_un is not None:
        _compare_maps(report, old_un, new_un, only_changed=True, limit=PER_PROTOCOL_LIMIT)

    report.heading(f"speeches per Sprechrolle [{cohort}]")
    _compare_maps(
        report,
        _collapse(old.reden_by_sprechrolle, scope),
        _collapse(new.reden_by_sprechrolle, scope),
    )

    report.heading(f"contributions (Beiträge that are no Rede) per kind [{cohort}]")
    _compare_maps(
        report,
        _collapse(old.contributions_by_kind, scope),
        _collapse(new.contributions_by_kind, scope),
    )

    report.heading(f"withheld units (ADR 0005, outside every count) per reason [{cohort}]")
    _compare_maps(
        report,
        _collapse(old.withheld_by_reason, scope),
        _collapse(new.withheld_by_reason, scope),
    )
    report.heading(f"withheld Reden: units and nested turns that would be one [{cohort}]")
    _compare_maps(report, _collapse(old.withheld_reden, scope), _collapse(new.withheld_reden, scope))
    report.heading(f"withheld units added, released or changed (protocol, rede_id: reason, would_be, own words, speaker) [{cohort}]")
    _withheld_rows(report, old.withheld_units, new.withheld_units, scope)
    report.heading(f"turns nested in withheld units added, released or changed (protocol, rede_id marker: reason, would_be, words, speaker) [{cohort}]")
    _withheld_rows(report, old.withheld_turns, new.withheld_turns, scope)
    report.heading(f"erased Beiträge (ADR 0007) added, released or changed (protocol, key: kind, words) [{cohort}]")
    _withheld_rows(report, old.withheld_contributions, new.withheld_contributions, scope)

    report.heading(f"Redeanteil: Reden and share per Zusammenschluss and Sprechrolle [{cohort}]")
    _share_rows(report, _collapse(old.reden_by_group, scope), _collapse(new.reden_by_group, scope))

    report.heading(f"Reden with no Zusammenschluss in the Plenarprotokoll, no Sprechrolle [{cohort}]")
    _compare_maps(
        report,
        _collapse(old.reden_without_fraktion, scope),
        _collapse(new.reden_without_fraktion, scope),
    )

    report.heading("Daten recipe r3-abweichler [whole store]")
    report.row("rows without LIMIT (recipe of this tree)", old.r3_rows, new.r3_rows)

    report.heading("Zusammenführung of the mps rows, by the rules of this tree [whole store]")
    labels = (
        ("rows", "mps rows"),
        ("entries", "Personen after Zusammenführung"),
        ("merges_ext_id", "merges by Personenkennung (ext_id)"),
        ("merges_corroborated_name", "merges by corroborated name-found id (corroborated_name)"),
        ("merges_dip_activity", "merges by the person DIP names in an activity (dip_activity)"),
        ("merges_unique_name", "merges by unique name + party (unique_name)"),
        ("merges_stammdaten_name", "merges by name and Mandat days in the MdB-Stammdaten (stammdaten_name)"),
        ("buckets_split_namesakes", "name buckets left split: two on one side"),
        ("buckets_split_3plus", "name buckets left split: 3+ records"),
    )
    for key, label in labels:
        report.row(
            label,
            None if old.zusammenfuehrung is None else old.zusammenfuehrung.get(key),
            None if new.zusammenfuehrung is None else new.zusammenfuehrung.get(key),
        )

    report.heading("generated pages [whole store]")
    report.row("bills/ pages", old.bill_pages, new.bill_pages)
    report.row("abgeordnete/ pages (Personenseiten)", old.person_pages, new.person_pages)

    report.heading("stored facts [whole store]")
    _facts_rows(report, old, new)
    _fact_value_rows(report, old, new)


@dataclass(frozen=True)
class Move:
    """A sitting or vote both stores hold (or the new one lost) whose values differ."""

    where: str
    names: tuple[str, ...]
    #: Whether every old value still stands and the new store only holds more.
    only_adds: bool

    def __str__(self) -> str:
        return f"{self.where}: {', '.join(self.names)}"


def _grouped(rows: Iterable[tuple[Any, Any, Any]]) -> dict[str, dict[str, Any]]:
    """(key, label, value) rows as key -> {label: value}."""
    grouped: dict[str, dict[str, Any]] = {}
    for key, label, value in rows:
        grouped.setdefault(str(key), {})[str(label)] = value
    return grouped


def _counted(rows: Iterable[tuple[Any, Any]]) -> dict[str, Counter[Any]]:
    """(key, value) rows as key -> how often each value occurs."""
    counted: dict[str, Counter[Any]] = {}
    for key, value in rows:
        counted.setdefault(str(key), Counter())[value] += 1
    return counted


def _sitting_quantities(store: Store, measured: Measured) -> dict[str, dict[str, Any]]:
    """Quantity -> document number -> value; a quantity the store cannot tell is left out."""
    quantities: dict[str, dict[str, Any]] = {}
    for name, mapping in (
        ("unattributed characters", {(number, ""): value for number, value in (measured.unattributed_by_protocol or {}).items()} or None),
        ("Reden per Zusammenschluss", measured.reden_by_group),
        ("Reden per Sprechrolle", measured.reden_by_sprechrolle),
        ("Reden with no Zusammenschluss", measured.reden_without_fraktion),
        ("Beiträge per kind", measured.contributions_by_kind),
        ("erased Beiträge", measured.withheld_contributions),
    ):
        if mapping is not None:
            quantities[name] = _grouped((number, label, value) for (number, label), value in mapping.items())
    # What a store cannot tell is left out, so an older store names no sitting for it: the reading and the DIP
    # person are quantities of their own, there only where the column is (a store before schema 18 has no
    # withheld_units.dip_person_id, one before schema 19 no withheld_units.would_be, one before schema 20 no
    # withheld_turns.would_be).
    for table, units, subject in (("withheld_units", measured.withheld_units, "units"),
                                  ("withheld_turns", measured.withheld_turns, "turns")):
        if units is not None:
            quantities[f"withheld {subject}"] = _grouped(
                (number, label, value.always_stored) for (number, label), value in units.items())
            for column in ("would_be", "dip_person_id"):
                if store.has(table, column):
                    quantities[f"{column} of withheld {subject}"] = _grouped(
                        (number, label, getattr(value, column)) for (number, label), value in units.items())
    if measured.votes is not None:
        quantities["votes"] = _counted((number, vote_id) for number, _date, vote_id in measured.votes if number is not None)
    if measured.leading is not None:
        quantities["leading votes"] = _counted((number, leading) for number, leading in measured.leading if number is not None)
    if measured.reden_by_group is not None and store.has("speeches", "char_count", "rede_id") and store.has("mps", "id", "xml_redner_id"):
        # Per Rede, not summed: two Reden of one group can move against each other.
        quantities["characters and Zusammenschluss of each Rede"] = _grouped(
            (number, rede_id, (group, chars)) for number, rede_id, group, chars in store.conn.execute(
                f"SELECT p.document_number, s.rede_id, {_redeanteil_group_sql(store)}, s.char_count FROM speeches s "
                "JOIN protocols p ON p.id = s.protocol_id LEFT JOIN mps m ON m.id = s.mp_id "
                "LEFT JOIN parties pa ON pa.id = m.party_id"))
        # By the Bundestag's Redner-ID, else by the source's own record (mps.id): never by
        # person_id, which changes when two records are joined into one person.
        quantities["speaker of each Rede"] = _grouped(store.conn.execute(
            "SELECT p.document_number, s.rede_id, COALESCE(m.xml_redner_id, m.id) FROM speeches s "
            "JOIN protocols p ON p.id = s.protocol_id LEFT JOIN mps m ON m.id = s.mp_id"))
    if store.has("contributions", "kind", "mp_id", "speaker_name", "fraktion", "sprechrolle", "char_count") and store.has("mps", "id", "xml_redner_id"):
        # Counted, not keyed: a turn of a Fragestunde has no Rede-ID.
        quantities["speaker and characters of each Beitrag"] = _counted(
            (number, tuple(values)) for number, *values in store.conn.execute(
                "SELECT p.document_number, c.kind, COALESCE(m.xml_redner_id, m.id, c.speaker_name), c.fraktion, c.sprechrolle, c.char_count "
                "FROM contributions c JOIN protocols p ON p.id = c.protocol_id LEFT JOIN mps m ON m.id = c.mp_id"))
    if store.has("protocols", "date", "xml_header_json", "sitting_end_corrected"):
        quantities["date and times"] = {
            str(number): (day, header.get("sitzung_start"), end or header.get("sitzung_end"))
            for number, day, text, end in store.conn.execute("SELECT document_number, date, xml_header_json, sitting_end_corrected FROM protocols")
            for header in (json.loads(text),)
        }
    if store.has("protocols", "xml_cut", "xml_cut_unplaced_reden") and store.has("unprinted_contributions", "kind"):
        missing = {str(number): {"unplaced": unplaced} for number, unplaced in store.conn.execute(
            "SELECT document_number, xml_cut_unplaced_reden FROM protocols WHERE xml_cut = 1")}
        for number, kind, count in store.conn.execute(
            "SELECT p.document_number, u.kind, COUNT(*) FROM unprinted_contributions u JOIN protocols p ON p.id = u.protocol_id GROUP BY 1, 2"
        ):
            missing.setdefault(str(number), {})[kind] = count
        quantities["Reden missing from a cut file"] = missing
    return quantities


def _vote_quantities(store: Store, measured: Measured) -> dict[str, dict[str, Any]]:
    """Quantity -> vote id -> value. No quantity holds a member's name: a new
    title in it moves no figure."""
    quantities: dict[str, dict[str, Any]] = {}
    if measured.votes is not None:
        quantities["date"] = {vote_id: day for _number, day, vote_id in measured.votes}
    if measured.vote_totals is not None:
        quantities["totals"] = {vote_id: totals for vote_id, (_numbers, totals) in measured.vote_totals.items()}
    if measured.vote_figures is not None:
        quantities["outcome or number of Abweichler"] = {vote_id: figures[1:] for vote_id, figures in measured.vote_figures.items()}
    if measured.vote_directions is not None:
        quantities["direction"] = {vote_id: inverted for vote_id, (_numbers, inverted) in measured.vote_directions.items()}
    if store.has("votes", "result_raw", "result_scope"):
        quantities["result as the ballot's or the Antrag's"] = {
            str(vote_id): tuple(values) for vote_id, *values in store.conn.execute("SELECT id, result_raw, result_scope FROM votes")}
    for name, table, column in (("Vorgang", "vote_proceedings", "proceeding_id"), ("Politikfeld", "vote_politikfelder", "politikfeld")):
        if store.has(table, "vote_id", column, "rank"):
            # In the stored order: a page names the first Vorgang.
            listed: dict[str, list[str]] = {}
            for vote_id, value in store.conn.execute(f"SELECT vote_id, {column} FROM {table} ORDER BY vote_id, rank, {column}"):
                listed.setdefault(str(vote_id), []).append(str(value))
            quantities[name] = dict(listed)
    if measured.vote_group_counts is not None:
        quantities["counts per Zusammenschluss"] = dict(measured.vote_group_counts)
    if store.has("vote_members", "mp_id", "party_id", "listed_party_id", "vote") and store.has("parties", "name"):
        # By the roll-call page's own member (mps.id), which a merge of two person records keeps.
        quantities["Stimme and Zusammenschluss of each member"] = _grouped(
            (vote_id, member, tuple(values)) for vote_id, member, *values in store.conn.execute(
                "SELECT vm.vote_id, vm.mp_id, vm.vote, pa.name, lp.name FROM vote_members vm "
                "LEFT JOIN parties pa ON pa.id = vm.party_id LEFT JOIN parties lp ON lp.id = vm.listed_party_id"))
    if store.has("vote_members", "mp_id", "abweichung"):
        quantities["Abweichler"] = _counted(store.conn.execute(
            "SELECT vote_id, mp_id FROM vote_members WHERE abweichung = 1"))
    return quantities


def _only_adds(old: Any, new: Any) -> bool:
    if old is None:
        return True
    if isinstance(old, Counter) and isinstance(new, Counter):
        return old <= new
    if isinstance(old, dict) and isinstance(new, dict):
        return all(label in new and new[label] == value for label, value in old.items())
    return old == new


def shared_moves(old_dir: Path, new_dir: Path) -> list[Move]:
    """What differs in the sittings and votes both stores hold, and what the new
    store lost. Empty when the new store only holds further sittings and votes."""
    sides = []
    for directory in (old_dir, new_dir):
        store = open_store(directory)
        try:
            measured = measure(store, recipes=False)
            sides.append((measured, _sitting_quantities(store, measured), _vote_quantities(store, measured)))
        finally:
            store.close()
    (old, old_sittings, old_votes), (new, new_sittings, new_votes) = sides
    moves = []
    for prefix, before, after, held, kept in (
        ("", old_sittings, new_sittings, old.protocols, new.protocols),
        ("vote ", old_votes, new_votes, {row[2] for row in old.votes or []}, {row[2] for row in new.votes or []}),
    ):
        for key in sorted(held, key=lambda text: ([int(part) for part in re.findall(r"[0-9]+", text)], text)):
            if key not in kept:
                moves.append(Move(f"{prefix}{key}", ("no longer in the store",), False))
                continue
            pairs = {name: (before[name].get(key), after[name].get(key)) for name in sorted(before.keys() & after.keys())}
            differing = {name: pair for name, pair in pairs.items() if pair[0] != pair[1]}
            if differing:
                moves.append(Move(f"{prefix}{key}", tuple(differing), all(_only_adds(*pair) for pair in differing.values())))
    return moves


def _withheld_differs(was: Withheld | None, now: Withheld | None) -> bool:
    """Whether one side lacks the unit, or its reason, words, Redner-ID or Fraktion
    differ, or both sides carry a would_be or a DIP person and it differs (a store
    before schema 19 has no would_be, one before schema 18 no DIP person)."""
    if was is None or now is None:
        return was is not now
    return was.always_stored != now.always_stored or any(
        None not in pair and pair[0] != pair[1]
        for pair in ((was.would_be, now.would_be), (was.dip_person_id, now.dip_person_id)))


def _withheld_rows(
    report: Report,
    old: dict[tuple[str, str], Withheld] | None,
    new: dict[tuple[str, str], Withheld] | None,
    scope: set[str] | None,
    limit: int = 40,
) -> None:
    """Each withheld unit, turn nested in one, or erased Beitrag one side holds and
    the other does not, or holds with another reason, word count, would_be or speaker;
    nothing when both sides agree. A side whose table is missing is unavailable,
    not empty: one unavailable row stands for the other side's rows, which
    would otherwise all read as newly withheld."""
    if old is None or new is None:
        report.row("(all)", None if old is None else "present", None if new is None else "present")
        return
    keys = sorted(key for key in set(old or {}) | set(new or {}) if _in(scope, key[0]))
    changed = [key for key in keys if _withheld_differs((old or {}).get(key), (new or {}).get(key))]
    for number, rede_id in changed[:limit]:
        was, now = (old or {}).get((number, rede_id)), (new or {}).get((number, rede_id))
        report.line(f"{number} {rede_id}: {_withheld_text(was)} -> {_withheld_text(now)}")
    if len(changed) > limit:
        report.line(f"... {len(changed) - limit} more changed")
    if not changed:
        report.line("(none changed)")


def _withheld_text(value: Withheld | None) -> str:
    if value is None:
        return "not withheld"
    reading = "" if value.would_be is None else f", would_be {value.would_be}"
    speaker = "".join(f", {label} {text}" for label, text in (
        ("Redner-ID", value.redner_id), ("Fraktion", value.fraktion), ("DIP person", value.dip_person_id)) if text)
    return f"{value.reason}{reading}, {value.words} words{speaker}"


def _party_rows(report: Report, old: Measured, new: Measured) -> None:
    """Every parties name that is on one side only or whose figures moved. A
    name that disappears (SPDSPD) or appears is exactly what a spelling fix
    changes, so it is listed even when its counts would be equal."""
    if old.parties is None or new.parties is None:
        report.row("(all)", None if old.parties is None else "present", None if new.parties is None else "present")
        return
    shown = False
    for name in sorted(set(old.parties) | set(new.parties)):
        was, now = old.parties.get(name), new.parties.get(name)
        for key, label in (("mps", "mps rows"), ("mdb", "MdB"), ("reden", "Reden")):
            before = None if was is None else was[key]
            after = None if now is None else now[key]
            if key == "mdb":
                before = before if old.has_roster else None
                after = after if new.has_roster else None
            if was is not None and now is not None and before == after:
                continue
            shown = True
            report.row(
                f"{name}: {label}",
                "no row" if was is None else before,
                "no row" if now is None else after,
            )
    if not shown:
        report.line("(no parties name or count changed)")


def _vote_rows(report: Report, old: Measured, new: Measured, scope: set[str] | None) -> None:
    def summarise(measured: Measured) -> tuple[int | None, str | None]:
        if measured.votes is None:
            return None, None
        ids = {vote_id for number, _date, vote_id in measured.votes if _in(scope, number)}
        dates = [date for number, date, _id in measured.votes if _in(scope, number) and date]
        return len(ids), (max(dates) if dates else None)

    old_count, old_max = summarise(old)
    new_count, new_max = summarise(new)
    report.row("votes", old_count, new_count)
    report.row("newest vote date", old_max, new_max)


def _totals_text(totals: tuple[Any, ...]) -> str:
    return "/".join("NULL" if value is None else str(value) for value in totals)


def _vote_total_rows(report: Report, old: Measured, new: Measured, scope: set[str] | None) -> None:
    """Votes with a count the store holds as NULL, and every vote both stores
    hold whose total moved, with old and new values (a 0 that became NULL
    included)."""
    def in_scope(measured: Measured) -> dict[str, tuple[Any, ...]] | None:
        if measured.vote_totals is None:
            return None
        return {
            vote_id: totals for vote_id, (numbers, totals) in measured.vote_totals.items()
            if any(_in(scope, number) for number in numbers)
        }

    was, now = in_scope(old), in_scope(new)
    report.row(
        "votes with a NULL count",
        None if was is None else sum(None in totals for totals in was.values()),
        None if now is None else sum(None in totals for totals in now.values()),
    )
    if was is None or now is None:
        return
    moved = sorted(vote_id for vote_id in set(was) & set(now) if was[vote_id] != now[vote_id])
    report.line(f"{len(moved)} votes in both stores changed their total")
    for vote_id in moved[:LIST_LIMIT]:
        report.row(vote_id, _totals_text(was[vote_id]), _totals_text(now[vote_id]))


def _figures_in_scope(
    measured: Measured, scope: set[str] | None
) -> tuple[dict[str, tuple[Any, Any]] | None, dict[str, dict[str, tuple[str, int | None]]] | None]:
    """(vote id -> (application_result, abweichler_count), vote id -> members)
    for the votes in scope; a member table without the figure columns is None."""
    if measured.vote_figures is None:
        return None, None
    figures = {
        vote_id: (result, count)
        for vote_id, (numbers, result, count) in measured.vote_figures.items()
        if any(_in(scope, number) for number in numbers)
    }
    if measured.vote_abweichungen is None:
        return figures, None
    return figures, {vote_id: measured.vote_abweichungen.get(vote_id, {}) for vote_id in figures}


def _flag_text(flag: int | None | str) -> str:
    return "NULL" if flag is None else str(flag)


def _vote_figure_rows(report: Report, old: Measured, new: Measured, scope: set[str] | None) -> None:
    """The persisted outcome and Abweichler figures: their distribution, then
    every vote both stores hold whose outcome, Abweichler count or member
    Abweichungen moved, with old and new values. A member whose row one side lacks
    is no flag move: those rows are listed apart, under "member rows on one side
    only", and a vote one store lacks under "votes only in old/new"."""
    old_figures, old_members = _figures_in_scope(old, scope)
    new_figures, new_members = _figures_in_scope(new, scope)

    def outcomes(figures: dict[str, tuple[Any, Any]] | None) -> dict[str, int] | None:
        return None if figures is None else dict(Counter(f"application_result {result or 'NULL'}" for result, _ in figures.values()))

    def measured_sum(figures: dict[str, tuple[Any, Any]] | None) -> int | None:
        """The sum over the votes with a count; None when there are votes and none
        of them has one. The next row says how many have none."""
        if figures is None:
            return None
        counts = [count for _, count in figures.values() if count is not None]
        return sum(counts) if counts or not figures else None

    _compare_maps(report, outcomes(old_figures), outcomes(new_figures))
    report.row(
        "abweichler_count sum",
        measured_sum(old_figures),
        measured_sum(new_figures),
    )
    report.row(
        "votes with a NULL abweichler_count",
        None if old_figures is None else sum(count is None for _, count in old_figures.values()),
        None if new_figures is None else sum(count is None for _, count in new_figures.values()),
    )

    def flags(members: dict[str, dict[str, tuple[str, int | None]]] | None, value: int | None) -> int | None:
        if members is None:
            return None
        return sum(flag == value for rows in members.values() for _name, flag in rows.values())

    for value, label in ((1, "vote_members.abweichung = 1"), (0, "vote_members.abweichung = 0"), (None, "vote_members.abweichung NULL")):
        report.row(label, flags(old_members, value), flags(new_members, value))
    if old_figures is None or new_figures is None:
        return

    def member_changes(vote_id: str) -> tuple[list[str], list[str]]:
        """(Abweichung moves where both sides hold the member's row, rows found on
        one side only). A member-list change is no flag move."""
        if old_members is None or new_members is None:
            return [], []
        was, now = old_members.get(vote_id, {}), new_members.get(vote_id, {})
        moves, one_sided = [], []
        for key in sorted(set(was) | set(now)):
            name = (now.get(key) or was.get(key))[0]
            if key in was and key in now:
                if was[key][1] != now[key][1]:
                    moves.append(f"{name} ({key}) {_flag_text(was[key][1])} -> {_flag_text(now[key][1])}")
            elif key in was:
                one_sided.append(f"{name} ({key}) only in old, abweichung {_flag_text(was[key][1])}")
            else:
                one_sided.append(f"{name} ({key}) only in new, abweichung {_flag_text(now[key][1])}")
        return moves, one_sided

    moved, listed_only = [], []
    for vote_id in sorted(set(old_figures) & set(new_figures)):
        changes, one_sided = member_changes(vote_id)
        if old_figures[vote_id] != new_figures[vote_id] or changes:
            moved.append((vote_id, changes))
        if one_sided:
            listed_only.append((vote_id, one_sided))
    report.line(f"{len(moved)} votes in both stores changed their outcome, Abweichler count or Abweichungen")
    for vote_id, changes in moved[:LIST_LIMIT]:
        (old_result, old_count), (new_result, new_count) = old_figures[vote_id], new_figures[vote_id]
        report.line(
            f"{vote_id}: application_result {old_result or 'NULL'} -> {new_result or 'NULL'}; "
            f"abweichler_count {_flag_text(old_count)} -> {_flag_text(new_count)}"
            + (f"; abweichung moved for {len(changes)} members" if changes else "")
        )
        for change in changes[:MEMBER_LIMIT]:
            report.line(f"  {change}")
        if len(changes) > MEMBER_LIMIT:
            report.line(f"  ... {len(changes) - MEMBER_LIMIT} more members")
    if len(moved) > LIST_LIMIT:
        report.line(f"... {len(moved) - LIST_LIMIT} more votes")
    if listed_only:
        rows = sum(len(rows) for _vote, rows in listed_only)
        report.line(
            f"member rows on one side only (the member list changed): "
            f"{rows} rows in {len(listed_only)} votes"
        )
        for vote_id, rows_of_vote in listed_only[:LIST_LIMIT]:
            report.line(f"{vote_id}: {len(rows_of_vote)} member rows on one side only")
            for text in rows_of_vote[:MEMBER_LIMIT]:
                report.line(f"  {text}")
            if len(rows_of_vote) > MEMBER_LIMIT:
                report.line(f"  ... {len(rows_of_vote) - MEMBER_LIMIT} more members")
        if len(listed_only) > LIST_LIMIT:
            report.line(f"... {len(listed_only) - LIST_LIMIT} more votes")
    # A vote one store holds and the other lacks moves the distribution rows above
    # with no line of its own, so name it.
    only_old, only_new = sorted(set(old_figures) - set(new_figures)), sorted(set(new_figures) - set(old_figures))
    report.line(f"votes only in old: {len(only_old)}; only in new: {len(only_new)}")
    for label, ids in (("only in old", only_old), ("only in new", only_new)):
        if ids:
            more = f" ... {len(ids) - LIST_LIMIT} more" if len(ids) > LIST_LIMIT else ""
            report.line(f"  {label}: {', '.join(ids[:LIST_LIMIT])}{more}")


def _vote_direction_rows(report: Report, old: Measured, new: Measured, scope: set[str] | None) -> None:
    """How many votes have which direction, then every vote both stores hold whose direction moved."""
    def in_scope(measured: Measured) -> dict[str, int | None] | None:
        if measured.vote_directions is None:
            return None
        return {vote_id: inverted for vote_id, (numbers, inverted) in measured.vote_directions.items()
                if any(_in(scope, number) for number in numbers)}

    was, now = in_scope(old), in_scope(new)
    counts = [None if side is None else dict(Counter(f"inverted {_flag_text(value)}" for value in side.values())) for side in (was, now)]
    _compare_maps(report, *counts)
    if was is None or now is None:
        return
    moved = sorted(vote_id for vote_id in was.keys() & now.keys() if was[vote_id] != now[vote_id])
    report.line(f"{len(moved)} votes in both stores changed their direction")
    for vote_id in moved[:LIST_LIMIT]:
        report.line(f"{vote_id}: inverted {_flag_text(was[vote_id])} -> {_flag_text(now[vote_id])}")
    if len(moved) > LIST_LIMIT:
        report.line(f"... {len(moved) - LIST_LIMIT} more votes")


def _vote_group_rows(report: Report, old: Measured, new: Measured, scope: set[str] | None) -> None:
    """Per (vote, group): the vote_fractions counts, and per member the group a
    Stimme counts for (party_id) and the group the page listed (listed_party_id),
    for every vote both stores hold. A re-filing that flips no Mehrheitsvotum and
    no Abweichler shows here."""
    if old.vote_group_counts is None or new.vote_group_counts is None or old.vote_figures is None or new.vote_figures is None:
        # a side is present only when it holds both the group counts and the vote figures
        report.row(
            "(all)",
            None if old.vote_group_counts is None or old.vote_figures is None else "present",
            None if new.vote_group_counts is None or new.vote_figures is None else "present",
        )
        return

    def votes_in_scope(measured: Measured) -> set[str]:
        assert measured.vote_figures is not None
        return {v for v, (numbers, _r, _c) in measured.vote_figures.items() if any(_in(scope, n) for n in numbers)}

    shared = sorted(votes_in_scope(old) & votes_in_scope(new))
    count_moves = []
    for vote_id in shared:
        was, now = old.vote_group_counts.get(vote_id, {}), new.vote_group_counts.get(vote_id, {})
        parts = []
        for group in sorted(set(was) | set(now)):
            before, after = was.get(group), now.get(group)
            if before != after:
                parts.append(
                    f"{group} {_totals_text(before) if before else 'no row'} -> {_totals_text(after) if after else 'no row'}"
                )
        if parts:
            count_moves.append((vote_id, parts))
    report.line(
        f"{len(count_moves)} of {len(shared)} shared votes changed a group's vote_fractions counts "
        f"(Ja/Nein/Enthaltung/nicht abgegeben/total)"
    )
    for vote_id, parts in count_moves[:LIST_LIMIT]:
        more = f"; ... {len(parts) - MEMBER_LIMIT} more groups" if len(parts) > MEMBER_LIMIT else ""
        report.line(f"{vote_id}: {'; '.join(parts[:MEMBER_LIMIT])}{more}")
    if len(count_moves) > LIST_LIMIT:
        report.line(f"... {len(count_moves) - LIST_LIMIT} more votes")

    if old.vote_member_groups is None or new.vote_member_groups is None:
        report.row(
            "vote_members party_id / listed_party_id",
            None if old.vote_member_groups is None else "present",
            None if new.vote_member_groups is None else "present",
        )
        return
    member_moves = []
    for vote_id in shared:
        was, now = old.vote_member_groups.get(vote_id, {}), new.vote_member_groups.get(vote_id, {})
        parts = [
            f"{now[key][0]} ({key}) group {was[key][1] or 'NULL'} -> {now[key][1] or 'NULL'}, "
            f"listed {was[key][2] or 'NULL'} -> {now[key][2] or 'NULL'}"
            for key in sorted(set(was) & set(now))
            if was[key][1:] != now[key][1:]
        ]
        if parts:
            member_moves.append((vote_id, parts))
    report.line(f"{len(member_moves)} of {len(shared)} shared votes changed a member's party_id or listed_party_id")
    for vote_id, parts in member_moves[:LIST_LIMIT]:
        report.line(f"{vote_id}: {len(parts)} members")
        for text in parts[:MEMBER_LIMIT]:
            report.line(f"  {text}")
        if len(parts) > MEMBER_LIMIT:
            report.line(f"  ... {len(parts) - MEMBER_LIMIT} more members")
    if len(member_moves) > LIST_LIMIT:
        report.line(f"... {len(member_moves) - LIST_LIMIT} more votes")


def _number(value: Any) -> str:
    if value is None:
        return UNAVAILABLE
    return f"{round(float(value), 6):g}" if isinstance(value, (int, float)) else str(value)


def _fact_value_rows(report: Report, old: Measured, new: Measured) -> None:
    """D6: value, denominator and percentile of every (period, metric) both
    stores hold, so a shift behind an unchanged winner is listed too."""
    if old.fact_values is None or new.fact_values is None:
        report.row("fakt values", None, None)
        return
    shared = sorted(set(old.fact_values) & set(new.fact_values))
    moved = [key for key in shared if old.fact_values[key] != new.fact_values[key]]
    report.line(f"fakt values moved: {len(moved)} of {len(shared)} shared (period, metric)")
    for kind, period, metric in moved[:LIST_LIMIT]:
        parts = []
        for name, before, after in zip(("value", "denominator", "percentile"),
                                       old.fact_values[(kind, period, metric)], new.fact_values[(kind, period, metric)]):
            if before == after:
                continue
            change = ""
            if isinstance(before, (int, float)) and isinstance(after, (int, float)):
                change = " " + f"{round(float(after) - float(before), 6):+g}"
            parts.append(f"{name} {_number(before)} -> {_number(after)}{change}")
        report.line(f"  {kind} {period} {metric}: {'; '.join(parts)}")
    if len(moved) > LIST_LIMIT:
        report.line(f"  ... {len(moved) - LIST_LIMIT} more")


def _facts_rows(report: Report, old: Measured, new: Measured) -> None:
    if old.facts_rows is None or new.facts_rows is None:
        report.row("publishable periods", None, None)
        return
    for kind in ("week", "month"):
        def posted(rows: Mapping[tuple[str, str, str], tuple[int, int, Any]]) -> int:
            return len({(k, p) for (k, p, _m), (_c, publishable, _w) in rows.items() if publishable and k == kind})

        report.row(f"publishable {kind}s", posted(old.facts_rows), posted(new.facts_rows))
    newly_incomplete = sorted(
        (key, new.facts_rows[key][2])
        for key, (complete, _p, _w) in old.facts_rows.items()
        if complete and key in new.facts_rows and not new.facts_rows[key][0]
    )
    if newly_incomplete:
        periods: dict[tuple[str, str], str] = {}
        for (kind, period, _metric), reason in newly_incomplete:
            periods.setdefault((kind, period), str(reason or "no reason stored"))
        report.line(f"{len(periods)} periods newly incomplete:")
        for (kind, period), reason in list(periods.items())[:LIST_LIMIT]:
            report.line(f"  {kind} {period}: {reason}")
        if len(periods) > LIST_LIMIT:
            report.line(f"  ... {len(periods) - LIST_LIMIT} more")
    winners = (
        facts.changed_winners(old.facts_snapshot, new.facts_snapshot)
        if old.facts_snapshot is not None and new.facts_snapshot is not None
        else None
    )
    if winners is None:
        report.row("changed winners", None, None)
    elif not winners:
        report.line("changed winners: none")
    else:
        report.line(f"changed winners: {len(winners)}")
        for line in winners[:LIST_LIMIT]:
            report.line(f"  {line}")
        if len(winners) > LIST_LIMIT:
            report.line(f"  ... {len(winners) - LIST_LIMIT} more")


# ------------------------------------------------------------------------ cli


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="compare_store_values.py",
        description=(
            "Print old value, new value and delta for the quantities a data correction moves, "
            "comparing two site output directories. Read-only. "
            "Exit codes: 0 compared, 2 an input is not a readable output directory."
        ),
    )
    parser.add_argument("old_dir", type=Path, help="baseline output directory (holds data/open-parlament.sqlite)")
    parser.add_argument("new_dir", type=Path, help="output directory after the change")
    parser.add_argument(
        "--cohort",
        choices=("shared", "all"),
        default="shared",
        help=(
            "shared (default): compare parsed-protocol quantities on the protocols both stores hold, "
            "so newly acquired sittings do not blur a value fix; all: whole-store coverage. "
            "Row counts, parties, generated pages and stored facts are always whole-store."
        ),
    )
    parser.add_argument(
        "--no-recipes",
        action="store_true",
        help="skip the Daten recipe row count (it unpacks each store's Verteilkopie)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        compare(args.old_dir, args.new_dir, cohort=args.cohort, recipes=not args.no_recipes)
    except CompareError as error:
        print(f"ERROR [compare]: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
