"""Persons as the store holds them: what a page, the export and the facts ask
about a Person.

``person_registry`` settles who is who and owns the registry tables. This module
reads its answer and the rest of the store:

- ``person_of``: the map from each source record to its Person;
- ``memberships``: who sits or sat in the Bundestag, and what says so;
- ``with_page``: who has a Personenseite. The renderer, every link and the export's
  ``mp_canonical.has_page`` ask this one function.

It prints nothing and builds no page; ``member_rows`` pools a Person's Reden,
Beiträge and Stimmen for the page.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import derive
import person_registry as registry
import reden
from stable_ids import protocol_wahlperiode

#: The map from an ``mps`` record to the Person it belongs to. The export writes
#: it to the published table ``mp_canonical``, whose first two columns it names.
CANONICAL_SQL = "SELECT id AS mp_id, person_id AS canonical_id FROM mps"


def person_of(conn: sqlite3.Connection) -> dict[str, str]:
    """``mps.id`` -> the id of its Person, for every current record."""
    return dict(conn.execute(CANONICAL_SQL).fetchall())


def create_canonical_view(conn: sqlite3.Connection) -> None:
    """Let SQL written for the export run on the store: ``mp_canonical`` as a view
    of this connection, always the current map."""
    conn.execute(f"CREATE TEMP VIEW IF NOT EXISTS mp_canonical AS {CANONICAL_SQL}")


def parse_listish(value: Any) -> list[Any]:
    """Parse the list-shaped TEXT columns (function/wahlperiode/person_roles),
    which may be stored as JSON or as a Python list repr (e.g. "['MdB']")."""
    if not value:
        return []
    text = str(value).strip()
    for candidate in (text, text.replace("'", '"')):
        try:
            parsed = json.loads(candidate)
            return parsed if isinstance(parsed, list) else [parsed]
        except (json.JSONDecodeError, ValueError):
            continue
    return [text]


def record_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every current record (``mps``) with its party's name and what the registry
    holds of it (``registry.record_evidence``)."""
    evidence = registry.record_evidence(conn)
    return [{**dict(row), **evidence.get(row["id"], {})} for row in conn.execute(
        """
        SELECT m.id, m.display_name, m.title, m.function, m.wahlperiode,
               m.profile_url, m.aw_politician_id, m.aw_match, m.person_roles_json,
               m.is_mdb, m.dip_person_id, m.xml_redner_id, m.identity_key,
               p.name AS party
        FROM mps m
        LEFT JOIN parties p ON m.party_id = p.id
        """
    )]


# --- Who sits or sat in the Bundestag -------------------------------------------


@dataclass(frozen=True)
class Memberships:
    """What the store proves about Mandate, by person."""

    #: "current" or "former". Absent: no Mandat since WP 18 is proven, or it is
    #: unknown whether it lasts.
    of: Mapping[str, str]
    #: What says who sits today; None in a store that cannot say.
    basis: dict[str, Any] | None
    #: The Mandate of the MdB-Stammdaten, newest first, and the Stand of the file.
    mandates: Mapping[str, list[dict[str, Any]]]
    stand: str | None
    #: Year of birth, gender and profession, from the entry of the newest Mandat.
    angaben: Mapping[str, dict[str, Any]]
    #: The Wahlperioden DIP lists the person for as an MdB, and those of a proven Mandat.
    roster_wahlperioden: Mapping[str, list[int]]
    wahlperioden: Mapping[str, list[int]]
    #: Who gave a Rede or Beitrag that counts for a Zusammenschluss.
    spoke_as_mdb: frozenset[str]
    #: How many MdB ids the Stammdaten hold, and those no person was found for.
    mdb_ids: int
    unmatched_mdb_ids: list[str]


def _mandates(
    conn: sqlite3.Connection, rows: list[dict[str, Any]], people: Mapping[str, str],
) -> tuple[dict[str, list[dict[str, Any]]], str | None, int, list[str]]:
    """Each person's Mandate from the MdB-Stammdaten (``mdb_zugehoerigkeiten``),
    newest first, and the Stand of the file; None without a loaded file. Then how
    many MdB ids the file holds, and those no person was found for, with the name.
    ``rows`` are the current records (``registry.mandate_owners`` decides who an
    MdB id is).

    A Mandat is the unbroken run of Zugehörigkeiten under one MdB id and
    Wahlperiode, oldest first. Ends are exclusive, as stored. ``mdb_mandate`` says
    how it was won."""
    stand = conn.execute("SELECT stand FROM mdb_stammdaten_stand").fetchone()
    names: dict[str, list[str]] = {}
    mandates: dict[str, list[dict[str, Any]]] = {}
    won = ("mandatsart", "wahlkreis_nummer", "wahlkreis_name", "wahlkreis_land", "landesliste")
    for mdb_id, name, wahlperiode, party, valid_from, valid_until, *election in conn.execute(
        f"SELECT z.mdb_id, z.name, z.wahlperiode, p.name, z.valid_from, z.valid_until, {', '.join(f'w.{field}' for field in won)} "
        "FROM mdb_zugehoerigkeiten z JOIN parties p ON p.id = z.party_id "
        "LEFT JOIN mdb_mandate w ON w.mdb_id = z.mdb_id AND w.wahlperiode = z.wahlperiode "
        "ORDER BY z.mdb_id, z.wahlperiode, z.valid_from"
    ):
        names.setdefault(mdb_id, []).append(name)
        held = mandates.setdefault(mdb_id, [])
        if not held or (held[-1]["wahlperiode"], held[-1]["valid_until"]) != (wahlperiode, valid_from):
            held.append({"mdb_id": mdb_id, "wahlperiode": wahlperiode, "valid_from": valid_from, "valid_until": None,
                         **dict(zip(won, election)), "zugehoerigkeiten": []})
        held[-1]["valid_until"] = valid_until
        held[-1]["zugehoerigkeiten"].append({"party": party, "valid_from": valid_from, "valid_until": valid_until})
    owners = registry.mandate_owners(rows, people, names)
    unmatched = [f"{mdb_id} {spellings[-1]}" for mdb_id, spellings in names.items() if mdb_id not in owners]
    by_person: dict[str, list[dict[str, Any]]] = {}
    for mdb_id, person_id in owners.items():
        by_person.setdefault(person_id, []).extend(mandates[mdb_id])
    for held in by_person.values():
        held.sort(key=lambda mandate: (mandate["wahlperiode"], mandate["valid_from"]), reverse=True)
    return by_person, stand[0] if stand else None, len(names), unmatched


def _roll_call_members(conn: sqlite3.Connection, wahlperiode: int, people: Mapping[str, str]) -> tuple[set[str], str | None]:
    """The persons on the newest namentliche Abstimmung of ``wahlperiode``, and its
    day; nobody and None before the first one. Its list names every MdB of that day,
    those who cast no vote too. A list that is shorter than the totals the page
    states is passed over: it would make the missing MdBs former ones."""
    for vote_id, day, number, stated in conn.execute(
        "SELECT v.id, v.date, p.document_number, v.yes_count + v.no_count + v.abstain_count + v.absent_count "
        "FROM votes v JOIN protocols p ON p.id = v.protocol_id "
        "WHERE v.date IS NOT NULL ORDER BY v.date DESC, LENGTH(v.id) DESC, v.id DESC"
    ):
        if protocol_wahlperiode(number) != str(wahlperiode):
            continue
        listed = [people[row[0]] for row in conn.execute("SELECT mp_id FROM vote_members WHERE vote_id = ?", (vote_id,))]
        if listed and len(listed) == stated:
            return set(listed), day
    return set(), None


def _current_members(
    conn: sqlite3.Connection, people: Mapping[str, str], mandates: Mapping[str, list[dict[str, Any]]],
    stand: str | None, roster: Mapping[str, set[int]],
) -> tuple[set[str], dict[str, Any] | None]:
    """Who sits in the Bundestag today, and what says so: the one definition of a
    current MdB. It is the list of the newest namentliche Abstimmung of the newest
    Wahlperiode. Before the first one: the open Mandate of the MdB-Stammdaten, and
    whom DIP lists as MdB without an entry there; without an open Mandat, whom DIP
    lists. ``mandates`` and ``roster`` (DIP's Wahlperioden as MdB) are by person."""
    periods = {int(period) for (number,) in conn.execute("SELECT document_number FROM protocols")
               if (period := protocol_wahlperiode(number)).isdigit()}
    periods.update(mandate["wahlperiode"] for held in mandates.values() for mandate in held)
    periods.update(number for numbers in roster.values() for number in numbers)
    if not periods:
        return set(), None
    newest = max(periods)
    voters, day = _roll_call_members(conn, newest, people)
    if voters:
        return voters, {"source": "roll_call", "wahlperiode": newest, "date": day}
    seated = {person for person, held in mandates.items()
              if any(mandate["wahlperiode"] == newest and mandate["valid_until"] is None for mandate in held)}
    listed = {person for person, numbers in roster.items() if newest in numbers}
    if seated and stand:
        return seated | (listed - mandates.keys()), {"source": "stammdaten", "wahlperiode": newest, "date": stand[:10]}
    return listed, {"source": "dip", "wahlperiode": newest, "date": None} if listed else None


def _last_spoken_as_mdb(
    spoken: Iterable[reden.Rede | reden.Beitrag], rows: list[dict[str, Any]], people: Mapping[str, str],
) -> dict[str, str]:
    """The last day each person gave a Rede or Beitrag that counts for a
    Zusammenschluss (ADR 0001, derive.ZUSAMMENSCHLUSS_SQL: no Sprechrolle, the
    Fraktion, else the party of the record); "" where the Sitzung has no date."""
    party = {row["id"]: row["party"] for row in rows}
    last: dict[str, str] = {}
    for unit in spoken:
        if unit.mp_id is None or unit.sprechrolle or (unit.fraktion or party[unit.mp_id]) in (None, "Unbekannt"):
            continue
        person = people[unit.mp_id]
        last[person] = max(unit.date or "", last.get(person, ""))
    return last


def memberships(
    conn: sqlite3.Connection, rows: list[dict[str, Any]] | None = None,
    spoken: Iterable[reden.Rede | reden.Beitrag] | None = None,
) -> Memberships:
    """Who is a current and who a former MdB. ``rows`` are ``record_rows`` and
    ``spoken`` the Reden and Beiträge of the store, where the caller has them already."""
    rows = record_rows(conn) if rows is None else rows
    spoken = [*reden.stored(conn), *reden.beitraege(conn)] if spoken is None else spoken
    people = person_of(conn)
    mandates, stand, mdb_ids, unmatched = _mandates(conn, rows, people)
    background = {mdb_id: {"birth_year": birth_year, "gender": gender, "profession": profession} for mdb_id, birth_year, gender, profession
                  in conn.execute("SELECT mdb_id, birth_year, gender, profession FROM mdb_angaben")}
    roster: dict[str, set[int]] = {}
    for row in rows:
        if row["is_mdb"]:
            roster.setdefault(people[row["id"]], set()).update(
                int(number) for number in parse_listish(row["wahlperiode"]) if str(number).isdigit())
    # The Wahlperioden of a proven Mandat. The MdB-Stammdaten name every MdB, so
    # DIP's list, which counts some offices too, stands in only without them.
    proven = {person: {mandate["wahlperiode"] for mandate in held} for person, held in mandates.items()}
    period_of = {vote_id: int(period) for vote_id, number in conn.execute(
        "SELECT v.id, p.document_number FROM votes v JOIN protocols p ON p.id = v.protocol_id")
        if (period := protocol_wahlperiode(number)).isdigit()}
    for vote_id, mp_id in conn.execute("SELECT vote_id, mp_id FROM vote_members"):
        if vote_id in period_of:
            proven.setdefault(people[mp_id], set()).add(period_of[vote_id])
    if stand is None:
        for person, numbers in roster.items():
            proven.setdefault(person, set()).update(numbers)
    last_spoken = _last_spoken_as_mdb(spoken, rows, people)
    today, basis = _current_members(conn, people, mandates, stand, roster)
    of = dict.fromkeys(today, "current")
    for person, periods in proven.items():
        if person in of or not basis or not periods:
            continue
        # Whoever may sit in the Bundestag by now is no former MdB: someone with a
        # sign of a Mandat after the day of the basis, and where DIP alone is the
        # basis, someone it does not list (it leaves out MdBs in some offices).
        since = basis["date"]
        days = [mandate["valid_from"] for mandate in mandates.get(person, ())] + [last_spoken.get(person, "")]
        if bool(roster.get(person)) if since is None else all(day <= since for day in days):
            of[person] = "former"
    return Memberships(
        of=of, basis=basis, mandates=mandates, stand=stand,
        angaben={person: background.get(held[0]["mdb_id"], {}) for person, held in mandates.items()},
        roster_wahlperioden={person: sorted(numbers) for person, numbers in roster.items()},
        wahlperioden={person: sorted(periods) for person, periods in proven.items()},
        spoke_as_mdb=frozenset(last_spoken), mdb_ids=mdb_ids, unmatched_mdb_ids=unmatched)


# --- Who has a Personenseite ----------------------------------------------------


def with_page(conn: sqlite3.Connection, members: Memberships | None = None) -> frozenset[str]:
    """The Persons with a Personenseite: everyone a Rede or Beitrag is bound to, so a
    name in a Dossier or on a Gesetz never links to nothing, even a minister's; every
    MdB DIP lists or listed; and every current or former MdB (``memberships``), also
    one who has only voted. A page earned by one of the first two stays: an occurrence
    or a roster record of an earlier build counts too, as long as the registry has a
    record that speaks for the person (``registry.former_records``).

    Read only from the store and the reviewed corrections. ``members`` is
    ``memberships(conn)``, where the caller has it already."""
    members = memberships(conn) if members is None else members
    spoke = {binding.person_id for namespace in ("speech", "contribution") for binding in registry.bindings(conn, namespace).values()}
    listed = {registry.resolve(conn, person) for person in registry.roster_records(conn).values()}
    shown = {*person_of(conn).values(), *(row["person_id"] for row in registry.former_records(conn))}
    return frozenset((spoke | listed | members.of.keys()) & shown)
