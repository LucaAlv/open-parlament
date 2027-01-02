"""What the pages read from the store, as plain rows (docs/plans/a4-site-from-release.md).

A function here takes an open connection to the build store or a release and
returns what its tables hold. It decides nothing a page states: a rule or a
count that needs a definition lives in ``derive`` or ``weekly``."""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Mapping

import derive
import reden
from publication_state import GapReason
from stable_ids import document_sort_key, parse_wahlperiode


@dataclass(frozen=True)
class AgendaItem:
    top_id: str | None
    heading: str | None
    speech_count: int


@dataclass(frozen=True)
class StoredSitting:
    """A Sitzung with a Dossier. ``items`` stand in the order of the sitting."""

    id: str
    number: str
    #: YYYY-MM-DD, None for a protocol without a date.
    date: str | None
    title: str | None
    distributed: str | None
    pdf_url: str | None
    xml_url: str | None
    document_count: int
    items: tuple[AgendaItem, ...]

    @property
    def item_count(self) -> int:
        """Its Tagesordnungspunkte, an interrupted and resumed one once."""
        return len(derive.resumed_parts((item.top_id, item.heading) for item in self.items))

    @property
    def speech_count(self) -> int:
        return sum(item.speech_count for item in self.items)


@dataclass(frozen=True)
class Listed:
    """The Sitzungen DIP lists: how many, and the newest."""

    count: int
    number: str | None
    date: str | None


def newest_first(sittings: Any) -> list[Any]:
    """Rows with ``date`` and ``number``, newest first; of two on one day, the
    higher number first. Undated ones come last."""
    return sorted(sittings, key=lambda row: (row.date or "", document_sort_key(row.number)), reverse=True)


def sittings(conn: sqlite3.Connection) -> list[StoredSitting]:
    """Every Sitzung with a Dossier, newest first."""
    items: dict[str, list[AgendaItem]] = defaultdict(list)
    for protocol_id, top_id, heading, speeches in conn.execute(
        "SELECT ai.protocol_id, ai.top_id, ai.heading, COUNT(s.id) FROM agenda_items ai "
        f"LEFT JOIN {reden.REDEN_SQL} ON s.agenda_item_id = ai.id GROUP BY ai.id ORDER BY ai.protocol_id, ai.item_index"
    ):
        items[protocol_id].append(AgendaItem(top_id, heading, speeches))
    documents = dict(conn.execute(
        "SELECT ai.protocol_id, COUNT(DISTINCT d.document_id) FROM agenda_item_documents d "
        "JOIN agenda_items ai ON ai.id = d.agenda_item_id GROUP BY ai.protocol_id"))
    return newest_first(
        StoredSitting(protocol_id, number, (day or "")[:10] or None, title, distributed, pdf_url, xml_url,
                      documents.get(protocol_id, 0), tuple(items.get(protocol_id, ())))
        for protocol_id, number, day, title, distributed, pdf_url, xml_url in conn.execute(
            "SELECT id, document_number, date, title, verteildatum, pdf_url, xml_url FROM protocols"))


def agenda_places(conn: sqlite3.Connection) -> dict[str, tuple[str, int]]:
    """The key of each Tagesordnungspunkt -> its Sitzung and its place in it,
    the ``#top-<n>`` of the Dossier."""
    return {key: (number, index) for key, number, index in conn.execute(
        "SELECT ai.id, p.document_number, ai.item_index FROM agenda_items ai JOIN protocols p ON p.id = ai.protocol_id")}


def warning_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Protocol id -> its notes on the reading of the protocol (``protocol_warnings``);
    a Sitzung without one is left out."""
    return dict(conn.execute("SELECT protocol_id, COUNT(*) FROM protocol_warnings GROUP BY protocol_id"))


_LISTED_PROTOCOLS = (
    "SELECT document_number, date FROM sittings UNION ALL SELECT document_number, date FROM protocols "
    "WHERE document_number NOT IN (SELECT document_number FROM sittings WHERE document_number IS NOT NULL)")


def listed_protocols(conn: sqlite3.Connection) -> int | None:
    """How many Plenarprotokolle DIP lists, its Sonderdrucke included, plus those
    with a Dossier the list does not name. None when the build had no whole list."""
    if conn.execute("SELECT 1 FROM sitting_catalog_stand").fetchone() is None:
        return None
    return len(conn.execute(_LISTED_PROTOCOLS).fetchall())


def listed_numbers(conn: sqlite3.Connection) -> list[str]:
    """The document numbers of the Plenarprotokolle ``listed_protocols`` counts,
    newest first; without a whole list, of those with a Dossier."""
    rows = [row for row in conn.execute(_LISTED_PROTOCOLS) if row[0]]
    return [number for number, _day in sorted(rows, key=lambda row: ((row[1] or "")[:10], document_sort_key(row[0])), reverse=True)]


def listed_sittings(conn: sqlite3.Connection) -> Listed:
    """The Sitzungen of DIP's list and those with a Dossier the list does not
    name; without a list, those with a Dossier. A Sonderdruck ("SDr 1998/01"),
    which DIP lists too, is no numbered Sitzung."""
    rows = [row for row in conn.execute(_LISTED_PROTOCOLS) if parse_wahlperiode(row[0]) is not None]
    if not rows:
        return Listed(0, None, None)
    number, day = max(rows, key=lambda row: ((row[1] or "")[:10], document_sort_key(row[0] or "")))
    return Listed(len(rows), number, (day or "")[:10] or None)


@dataclass(frozen=True)
class Acquired:
    """One component of one Sitzung (``protocol_acquisition``)."""

    #: How the fetch ended, None where nothing recorded it.
    state: str | None
    #: What is still missing (a ``GapReason`` value), None for nothing.
    gap: str | None
    acquired_at: str | None
    attempted_at: str | None

    @property
    def shown_state(self) -> str | None:
        """``state`` as a page may say it: a fetch that calls itself complete and
        left no evidence of it is a part, as for the facts. What it could not place
        (``votes_without_item``) is fetched all the same."""
        unproven = self.gap in {GapReason.NO_ACQUIRED_AT.value, GapReason.NO_SCAN_END.value}
        return "partial" if self.state == "complete" and unproven else self.state


def acquisitions(conn: sqlite3.Connection) -> dict[str, dict[str, Acquired]]:
    """Protocol id -> component -> how completely it is fetched."""
    rows: dict[str, dict[str, Acquired]] = defaultdict(dict)
    for protocol_id, component, *row in conn.execute(
            "SELECT protocol_id, component, state, gap, acquired_at, attempted_at FROM protocol_acquisition"):
        rows[protocol_id][component] = Acquired(*row)
    return dict(rows)


def by_component(sittings: Mapping[str, Mapping[str, Acquired]]) -> dict[str, list[Acquired]]:
    """``acquisitions`` turned round: component -> its row of every Sitzung."""
    rows: dict[str, list[Acquired]] = defaultdict(list)
    for components in sittings.values():
        for component, row in components.items():
            rows[component].append(row)
    return dict(rows)


def readiness(conn: sqlite3.Connection) -> dict[str, str]:
    """How far the optional sources were fetched: "ready", "partial" or "unavailable".
    Votes go by how the scan of each sitting ended, never by what it brought, because
    most agenda items have no roll-call vote; a scan without evidence of its end
    is not a whole one. Profiles need one in the store: the roster can bring them
    without a sitting's lookups, and lookups that all failed end like any others."""
    acquired = by_component(acquisitions(conn))
    votes, profiles = acquired.get("votes", []), acquired.get("profiles", [])
    scanned = any(row.state in {"complete", "partial"} for row in votes)
    proven = all(row.shown_state == "complete" for row in votes)
    looked_up = bool(profiles) and all(row.state == "complete" for row in profiles)
    linked, roster = (conn.execute(f"SELECT 1 FROM mps WHERE {held} LIMIT 1").fetchone() is not None
                      for held in ("aw_politician_id IS NOT NULL", "is_mdb = 1"))
    return {
        "votes": "unavailable" if not scanned else "ready" if proven else "partial",
        "aw-profiles": "unavailable" if not linked else "ready" if looked_up else "partial",
        "mp-roster": "ready" if roster else "unavailable",
    }


def coverage_exclusions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The Sitzungen kept out whole, in sitting order: number, date (None without
    a usable one), reason code and detail."""
    rows = conn.execute("SELECT document_number, date, reason, reason_detail FROM coverage_exclusions").fetchall()
    return sorted(
        (dict(zip(("document_number", "date", "reason", "reason_detail"), row)) for row in rows),
        key=lambda row: document_sort_key(row["document_number"]))


def seat_order(conn: sqlite3.Connection) -> list[str]:
    """The Zusammenschlüsse by their seats, most first, each by its newest row of
    ``party_seats``: those of the newest Wahlperiode, then those that sat last in
    an earlier one. Empty without the MdB-Stammdaten."""
    newest: dict[str, tuple[int, str, int]] = {}
    for name, wahlperiode, valid_from, seats in conn.execute(
        "SELECT p.name, ps.wahlperiode, ps.valid_from, ps.seats FROM party_seats ps JOIN parties p ON p.id = ps.party_id"
    ):
        newest[name] = max(newest.get(name, (0, "", 0)), (wahlperiode, valid_from, seats))
    return sorted(newest, key=lambda name: (-newest[name][0], -newest[name][2], name))
