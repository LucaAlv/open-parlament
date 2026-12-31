"""The Anlage "Entschuldigte Abgeordnete" of the Protokolle, as sums per
calendar year and Fraktion or Gruppe, and as nothing else.

The list names people, and its asterisks and notes speak about their health and
family (docs/plans/praesenz-datenschutz.md, ADR 0003). So names stay inside
``fill``: no caller, table, log or error gets one, and the marks, the notes and
the column "entschuldigt bis" are never read."""
from __future__ import annotations

import re
import sqlite3
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from typing import Callable

#: With fewer votes, a year's sums often come down to single members: all three
#: cells the test below caught on the baseline held 2 to 8 votes, and the next
#: smallest holds 11.
MINIMUM_VOTES = 10

_TITLE = "ntschuldigte"
_BRACKETS = re.compile(r"\(.*?\)")
_NAME_PARTS = re.compile(
    r"\b(?:Dr|Prof|h|c|Graf|Freiherr|Frhr|Freifrau|Baron|von|der|de|zu|Ing|jur|med|rer|nat|pol|phil|mult|iur)\b\.?", re.IGNORECASE)


class AnnexError(ValueError):
    """The Anlagen of a Protokoll are not readable XML. Names the Sitzung only."""


def _key(name: str) -> str:
    """A name without title, particle, accent, mark and order: "Muster, Dr. Ada*" is "Ada Muster"."""
    plain = unicodedata.normalize("NFKD", _NAME_PARTS.sub(" ", _BRACKETS.sub("", name)))
    letters = "".join(character for character in plain if not unicodedata.combining(character)).lower()
    return " ".join(sorted(re.findall(r"[a-zßøłı]+", letters)))


def _listed(xml_text: str) -> frozenset[str] | None:
    """The names the Anlage lists, as keys; None where the file prints no such list."""
    start, end = xml_text.find("<anlagen>"), xml_text.rfind("</anlagen>")
    if start < 0 or _TITLE not in xml_text[start:end]:
        return None
    names: set[str] = set()
    for annex in ET.fromstring(xml_text[start:end] + "</anlagen>").iter("anlage"):
        if _TITLE not in " ".join("".join(annex.itertext()).split())[:400]:
            continue
        for row in annex.iter("tr"):
            cells = row.findall("td")
            # A row of one cell is a note under the table.
            if len(cells) > 1 and (name := _key("".join(cells[0].itertext()))):
                names.add(name)
    return frozenset(names) or None


def _points_at_a_member(away: Counter[str], listed: int, unlisted: int) -> bool:
    """Whether the two sums say something about one member. ``vote_members``
    names everyone who did not vote: whoever missed more votes than one sum
    holds must be in the other."""
    return any(count > min(listed, unlisted) for count in away.values())


def fill(conn: sqlite3.Connection, xml_of: Callable[[str], str | None]) -> None:
    """Fill ``excused_years`` from the votes in the store and the Protokolle
    (``xml_of``: number of the Sitzung -> XML, None without a file).

    A year has rows once a Sitzung of a later year is stored: while it grows, two
    releases would give away the days between them. Its sums are NULL where they
    would point at a member. Fraktionslose have no row."""
    newest = conn.execute("SELECT MAX(CAST(substr(date, 1, 4) AS INTEGER)) FROM protocols").fetchone()[0]
    votes: dict[tuple[int, int, str], set[str]] = defaultdict(set)
    without_list: dict[tuple[int, int, str], set[str]] = defaultdict(set)
    sums: dict[tuple[int, int, str], Counter[tuple[bool, bool]]] = defaultdict(Counter)
    away: dict[tuple[int, int, str], Counter[str]] = defaultdict(Counter)
    lists: dict[str, frozenset[str] | None] = {}
    for sitting, year, vote, party, member, name, stimme in conn.execute(
        "SELECT p.document_number, CAST(substr(p.date, 1, 4) AS INTEGER), vm.vote_id, vm.party_id, vm.mp_id, COALESCE(vm.listed_name, m.display_name), vm.vote"
        " FROM vote_members vm JOIN votes v ON v.id = vm.vote_id JOIN protocols p ON p.id = v.protocol_id"
        " JOIN mps m ON m.id = vm.mp_id JOIN parties pa ON pa.id = vm.party_id"
        " WHERE pa.name NOT IN ('fraktionslos', 'Unbekannt') AND CAST(substr(p.date, 1, 4) AS INTEGER) < ?", (newest,)
    ):
        cell = (int(sitting.partition("/")[0]), year, party)
        if sitting not in lists:
            text = xml_of(sitting)
            try:
                lists[sitting] = None if text is None else _listed(text)
            except ET.ParseError:
                # Without the cause: a traceback could print a line of the list.
                raise AnnexError(f"the Anlagen of the Protokoll {sitting} are not readable XML") from None
        listed = lists[sitting]
        if listed is None:
            without_list[cell].add(vote)
            continue
        votes[cell].add(vote)
        cast = stimme != "absent"
        sums[cell][cast, _key(name) in listed] += 1
        if not cast:
            away[cell][member] += 1
    conn.execute("DELETE FROM excused_years")
    for cell in sorted(votes.keys() | without_list.keys()):
        found = sums[cell]
        withheld = len(votes[cell]) < MINIMUM_VOTES or _points_at_a_member(away[cell], found[False, True], found[False, False])
        counts = (None,) * 4 if withheld else (found[True, False], found[True, True], found[False, True], found[False, False])
        conn.execute(
            "INSERT INTO excused_years(wahlperiode, jahr, party_id, votes, votes_without_list, cast_unlisted, cast_listed, absent_listed, absent_unlisted)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (*cell, len(votes[cell]), len(without_list[cell]), *counts))
