"""The members of the Bundestag and everyone else who spoke, read back from the
store as plain rows and pooled per person, for the Abgeordnete pages and the
export's ``person_overview``."""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from typing import Any, Mapping

import derive
import person_registry as registry
from stable_ids import key_prefix, protocol_wahlperiode


def _prefix_range(prefix: str) -> tuple[str, str]:
    """Bounds for ``id >= ? AND id < ?``: a prefix match the primary-key index can serve (LIKE cannot)."""
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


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


def has_abgeordnete_page(mp: dict[str, Any]) -> bool:
    """A current or former MdB and a person the registry gives a page (both in
    ``has_page``), or anyone who spoke or contributed in a sitting (so cross-links
    from protocol and bill speaker lists never dangle, even for ministers)."""
    return bool(
        mp.get("is_mdb")
        or mp.get("has_page")
        or (mp.get("speech_count") or 0) > 0
        or (mp.get("contribution_count") or 0) > 0
    )


def alias_superseded_dip_keys(lookup: dict[str, str]) -> None:
    """Let a speaker link that still carries a re-issued DIP id reach the
    successor's page: every key ``mp_keys`` gives the successor (``dip:<id>``,
    and ``dip:<id>:<partition>`` for a record in a reviewed partition) gets the
    same key under the old id (mp_keys reads the old id as the successor's)."""
    for superseded, successor in registry.dip_successors().items():
        plain, partitioned = f"dip:{successor}", f"dip:{successor}:"
        for key in [key for key in lookup if key == plain or key.startswith(partitioned)]:
            lookup[f"dip:{superseded}{key[len(plain):]}"] = lookup[key]


#: How many unmatched MdB ids or roll-call names the build log names. A full build
#: leaves 10 ids and 3 names; a build of a few sittings leaves most of the Bundestag's ids.
UNMATCHED_MANDATES_LISTED = 40


def named_persons(names: list[str]) -> str:
    """The first ``UNMATCHED_MANDATES_LISTED`` names, and how many more there are."""
    more = len(names) - UNMATCHED_MANDATES_LISTED
    return ", ".join(names[:UNMATCHED_MANDATES_LISTED]) + (f" and {more} more" if more > 0 else "")


def _collect_mandates(
    conn: sqlite3.Connection, rows: list[dict[str, Any]], person_of: Mapping[str, str],
) -> tuple[dict[str, list[dict[str, Any]]], str | None]:
    """Each person's Mandate from the MdB-Stammdaten (``mdb_zugehoerigkeiten``),
    newest first, and the Stand of the file; None without a loaded file. ``rows``
    are the current ``mps`` records (``registry.mandate_owners`` decides who an
    MdB id is).

    The store holds Zugehörigkeiten only. A Mandat is the unbroken run of them
    under one MdB id and Wahlperiode, oldest first. Ends are exclusive, as stored."""
    stand = conn.execute("SELECT stand FROM mdb_stammdaten_stand").fetchone()
    names: dict[str, list[str]] = {}
    mandates: dict[str, list[dict[str, Any]]] = {}
    for mdb_id, name, wahlperiode, party, valid_from, valid_until in conn.execute(
        "SELECT z.mdb_id, z.name, z.wahlperiode, p.name, z.valid_from, z.valid_until "
        "FROM mdb_zugehoerigkeiten z JOIN parties p ON p.id = z.party_id "
        "ORDER BY z.mdb_id, z.wahlperiode, z.valid_from"
    ):
        names.setdefault(mdb_id, []).append(name)
        held = mandates.setdefault(mdb_id, [])
        if not held or (held[-1]["wahlperiode"], held[-1]["valid_until"]) != (wahlperiode, valid_from):
            held.append({"mdb_id": mdb_id, "wahlperiode": wahlperiode, "valid_from": valid_from, "valid_until": None,
                         "zugehoerigkeiten": []})
        held[-1]["valid_until"] = valid_until
        held[-1]["zugehoerigkeiten"].append({"party": party, "valid_from": valid_from, "valid_until": valid_until})
    owners = registry.mandate_owners(rows, person_of, names)
    if names:
        unmatched = [f"{mdb_id} {spellings[-1]}" for mdb_id, spellings in names.items() if mdb_id not in owners]
        print(f"mandates: {len(owners)} of {len(names)} MdB ids matched to a person"
              + (f"; {len(unmatched)} unmatched: {named_persons(unmatched)}" if unmatched else ""), file=sys.stderr)
    by_person: dict[str, list[dict[str, Any]]] = {}
    for mdb_id, person_id in owners.items():
        by_person.setdefault(person_id, []).extend(mandates[mdb_id])
    for held in by_person.values():
        held.sort(key=lambda mandate: (mandate["wahlperiode"], mandate["valid_from"]), reverse=True)
    return by_person, stand[0] if stand else None


def _roll_call_members(conn: sqlite3.Connection, wahlperiode: int, person_of: Mapping[str, str]) -> tuple[set[str], str | None]:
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
        listed = [person_of[row[0]] for row in conn.execute("SELECT mp_id FROM vote_members WHERE vote_id = ?", (vote_id,))]
        if listed and len(listed) == stated:
            return set(listed), day
    return set(), None


def _current_members(
    conn: sqlite3.Connection, person_of: Mapping[str, str], mandates: Mapping[str, list[dict[str, Any]]],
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
    voters, day = _roll_call_members(conn, newest, person_of)
    if voters:
        return voters, {"source": "roll_call", "wahlperiode": newest, "date": day}
    seated = {person for person, held in mandates.items()
              if any(mandate["wahlperiode"] == newest and mandate["valid_until"] is None for mandate in held)}
    listed = {person for person, numbers in roster.items() if newest in numbers}
    if seated and stand:
        return seated | (listed - mandates.keys()), {"source": "stammdaten", "wahlperiode": newest, "date": stand[:10]}
    return listed, {"source": "dip", "wahlperiode": newest, "date": None} if listed else None


def _latest_zugehoerigkeit(
    mandates: list[dict[str, Any]], stand: str | None, last_vote: tuple[str, str, str] | None,
) -> str | None:
    """The Fraktion or Gruppe a person belonged to last, or "fraktionslos": that of
    the last day the MdB-Stammdaten prove (the end of the last Mandat, the Stand
    while it is open), or of ``last_vote`` (day, vote id, party) when that is later.
    None without either."""
    if mandates and stand:
        last = mandates[0]["zugehoerigkeiten"][-1]
        # An end is the first day the file no longer covers.
        if not last_vote or (last_vote[0] < last["valid_until"] if last["valid_until"] else last_vote[0] <= stand[:10]):
            return last["party"]
    return last_vote[2] if last_vote else None


def collect_abgeordnete(conn: sqlite3.Connection) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Read MPs with party, speeches, and roll-call votes for the Abgeordnete
    pages. The store already settled who is the same Person (``mps.person_id``,
    written by ``registry.reconcile``): the DIP roster row carries the bio, the
    protocol-speaker rows the speeches, and this pools every record of a person
    into one entry. Returns the pooled MPs and a lookup from every occurrence
    binding (speech, roster, roll-call vote member), person key and unambiguous external id to the page id, so
    speaker lists can link without dangling. One grouped query each avoids N+1.

    Matching does not run here; see ``person_registry.reconcile`` for the join
    rules and which of them are durable."""
    # One query per relation, then grouped in Python - flat queries beat
    # a per-MP query (N+1) by a wide margin at roster size.
    base = conn.execute(
        f"""
        SELECT m.id, m.display_name, m.title, m.function, m.wahlperiode,
               m.profile_url, m.birth_year, m.gender, m.profession,
               m.wahlkreis, m.bundesland, m.aw_politician_id,
               m.aw_match, m.person_roles_json,
               m.is_mdb, m.dip_person_id, m.xml_redner_id, m.identity_key, pr.partition, pr.evidence_json,
               p.name AS party
        FROM mps m
        LEFT JOIN parties p ON m.party_id = p.id
        LEFT JOIN person_records pr ON pr.id = m.id
        """
    ).fetchall()
    rows = [dict(r) for r in base]
    mps_row_ids = {row["id"] for row in rows}

    # All speeches with their protocol and agenda-item context, newest sitting
    # first. Feeds the "Reden im Bundestag" list on a profile page.
    speeches_by_mp: dict[str, list[dict[str, Any]]] = {}
    for row in conn.execute(
        """
        SELECT s.mp_id, s.rede_id, s.page, s.char_count, s.snippet, s.sequence,
               s.fraktion, s.sprechrolle,
               p.document_number, p.date AS protocol_date,
               ai.heading, ai.item_index, ai.top_id
        FROM speeches s
        JOIN protocols p ON s.protocol_id = p.id
        LEFT JOIN agenda_items ai ON s.agenda_item_id = ai.id
        WHERE s.mp_id IS NOT NULL
        ORDER BY p.date DESC, s.sequence ASC
        """
    ).fetchall():
        speeches_by_mp.setdefault(row["mp_id"], []).append(
            {
                "rede_id": row["rede_id"],
                "page": row["page"],
                "char_count": row["char_count"] or 0,
                "snippet": row["snippet"],
                "document_number": row["document_number"],
                "date": row["protocol_date"],
                "heading": row["heading"],
                "item_index": row["item_index"],
                "fraktion": row["fraktion"],
                "sprechrolle": row["sprechrolle"],
                # Only where nothing else titles the item: 60,000 labels would go unread.
                **({} if (row["heading"] or "").strip() else {"top_id": row["top_id"]}),
            }
        )

    # Beiträge that are no Rede (Kurzintervention, Frage, Antwort ...) per MP and
    # kind: shown beside the Reden on a profile page, never added to them.
    contributions_by_mp: dict[str, dict[str, int]] = {}
    for row in conn.execute(
        "SELECT mp_id, kind, COUNT(*) AS n FROM contributions WHERE mp_id IS NOT NULL GROUP BY mp_id, kind"
    ).fetchall():
        contributions_by_mp.setdefault(row["mp_id"], {})[row["kind"]] = row["n"]

    # What DIP lists in the part a cut Protokoll file does not print (E16), per
    # MP and kind: named on a profile page, never added to its counts.
    unprinted_by_mp: dict[str, list[tuple[str, str, str]]] = {}
    for row in conn.execute(
        "SELECT u.mp_id, u.kind, p.document_number, p.date FROM unprinted_contributions u "
        "JOIN protocols p ON p.id = u.protocol_id WHERE u.mp_id IS NOT NULL ORDER BY p.date, p.document_number, u.id"
    ):
        unprinted_by_mp.setdefault(row["mp_id"], []).append((row["kind"], row["document_number"], row["date"] or ""))
    # Cut sittings that may hold more of anyone's: DIP has not indexed them
    # (NULL, "unindexed") or lists Reden at the cut that it cannot place.
    open_cuts = [
        (row["document_number"], row["date"] or "", row["xml_cut_unplaced_reden"] is None)
        for row in conn.execute(
            "SELECT document_number, date, xml_cut_unplaced_reden FROM protocols "
            "WHERE xml_cut = 1 AND (xml_cut_unplaced_reden IS NULL OR xml_cut_unplaced_reden > 0)"
        )
    ]

    contribution_links_by_mp: dict[str, list[dict[str, Any]]] = {}
    for row in conn.execute(
        "SELECT c.id, c.mp_id, c.kind, c.fraktion, c.sprechrolle, p.document_number, p.date "
        "FROM contributions c JOIN protocols p ON p.id=c.protocol_id "
        "WHERE c.mp_id IS NOT NULL ORDER BY p.date DESC, c.sequence, c.id"
    ):
        contribution_links_by_mp.setdefault(row["mp_id"], []).append(dict(row))

    # All roll-call votes cast by an MP, newest first. Feeds the "Namentliche
    # Abstimmungen" list and the participation tally.
    # The newest one that gives a Fraktion is a sign of the latest Zugehörigkeit.
    votes_by_mp: dict[str, list[dict[str, Any]]] = {}
    last_vote_by_mp: dict[str, tuple[str, str, str]] = {}
    for row in conn.execute(
        """
        SELECT vm.mp_id, vm.vote, v.id AS vote_id, v.date, v.title, v.topic, v.detail_url, v.inverted,
               p.document_number, pa.name AS party
        FROM vote_members vm
        JOIN votes v ON vm.vote_id = v.id
        LEFT JOIN parties pa ON pa.id = vm.party_id
        LEFT JOIN protocols p ON p.id = v.protocol_id
        WHERE vm.mp_id IS NOT NULL
        ORDER BY v.date DESC
        """
    ).fetchall():
        votes_by_mp.setdefault(row["mp_id"], []).append(
            {
                "vote_id": row["vote_id"],
                "vote": row["vote"],
                "date": row["date"],
                "title": row["title"],
                "topic": row["topic"],
                "detail_url": row["detail_url"],
                "document_number": row["document_number"],
                # A Ja stands against the Antrag. Absent also where it is not known.
                **({"inverted": True} if row["inverted"] else {}),
            }
        )
        if row["date"] and row["party"] not in (None, "Unbekannt"):
            vote = (row["date"], row["vote_id"], row["party"])
            last_vote_by_mp[row["mp_id"]] = max(vote, last_vote_by_mp.get(row["mp_id"], vote))

    assignments = {row["id"]: row["person_id"] for row in conn.execute("SELECT id, person_id FROM mps")}
    mandates_by_person, mandates_stand = _collect_mandates(conn, rows, assignments)
    # The DIP roster's periods of each person as an MdB.
    roster_by_person: dict[str, set[int]] = {}
    for row in rows:
        if row["is_mdb"]:
            roster_by_person.setdefault(assignments[row["id"]], set()).update(
                int(number) for number in parse_listish(row["wahlperiode"]) if str(number).isdigit())
    members_today, membership_basis = _current_members(conn, assignments, mandates_by_person, mandates_stand, roster_by_person)
    current_person_ids = set(assignments.values())
    page_eligible = set()
    for namespace in ("speech", "contribution"):
        page_eligible.update(row[0] for row in conn.execute(
            "SELECT DISTINCT person_id FROM person_bindings WHERE id >= ? AND id < ?", _prefix_range(key_prefix(namespace))))
    historical = []
    emptied = registry.emptied_records(conn)
    for record in conn.execute("SELECT * FROM person_records ORDER BY id"):
        evidence = json.loads(record["evidence_json"])
        person_id = registry.resolve(conn, record["person_id"])
        if registry.roster_member(evidence):
            page_eligible.add(person_id)
        # A record with no mps row is stale evidence. It keeps a page only for a
        # person this build has no current record of, or as the biography a
        # stale roster partner pools into its live person; a stale record of a
        # person with current records stays off the page (the source no longer
        # supports its name, party or link key; docs/stable-ids.md). The emptied
        # record of a shared Redner-ID keeps none: each of its people has a person
        # of their own, and its address redirects where it held one only.
        if (record["id"] not in assignments and record["id"] not in emptied and not registry.on_shared_id(record)
                and (person_id not in current_person_ids or registry.is_stale_roster_partner(evidence))):
            evidence.update(id=record["id"], identity_key=record["identity_key"], is_mdb=False, partition=record["partition"])
            historical.append(evidence)
            assignments[record["id"]] = person_id
    rows.extend(row for row in historical if assignments[row["id"]] in page_eligible)
    components = {}
    for row in rows:
        components.setdefault(assignments[row["id"]], []).append(row)

    mps: list[dict[str, Any]] = []
    lookup: dict[str, str] = {}
    # Collapse each bucket into a single MP record: the roster row wins for the
    # biography fields, speeches and votes are pooled from every member row.
    for members in components.values():
        # Prefer roster, then speaker biography over roll-call attributes, then
        # the source key (mps.id is a hash); Daten recipes r1/r3 pick their row
        # in the same order (REPRESENTATIVE_SQL). The page key still comes from
        # the registry.
        members.sort(key=lambda r: (0 if r["is_mdb"] else 1 if r.get("xml_redner_id") else 2, r["identity_key"]))
        cid = assignments[members[0]["id"]]

        def first(field: str) -> Any:
            for r in members:
                if r.get(field) not in (None, ""):
                    return r[field]
            return None

        # Pool speeches from every row of this person, newest first.
        merged_speeches: list[dict[str, Any]] = []
        for r in members:
            merged_speeches.extend(speeches_by_mp.get(r["id"], []))
        merged_speeches.sort(key=lambda s: (s.get("date") or ""), reverse=True)

        contribution_counts: dict[str, int] = {}
        for r in members:
            for kind, n in contributions_by_mp.get(r["id"], {}).items():
                contribution_counts[kind] = contribution_counts.get(kind, 0) + n

        # Pool votes, de-duplicated by vote id (the same vote can be reachable
        # through more than one row), then tally the directions for the header.
        merged_votes: list[dict[str, Any]] = []
        seen_votes: set[Any] = set()
        for r in members:
            for vote in votes_by_mp.get(r["id"], []):
                if vote["vote_id"] in seen_votes:
                    continue
                seen_votes.add(vote["vote_id"])
                merged_votes.append(vote)
        tally = {"yes": 0, "no": 0, "abstain": 0, "absent": 0}
        for vote in merged_votes:
            key = (vote["vote"] or "").lower()
            if key in tally:
                tally[key] += 1

        # The sides a Person spoke for in Reden and Beiträge, most first (a
        # Bundesminister: Bundesregierung), and whether the protocols record a
        # Mandat: a Rede or Beitrag that counts for a Zusammenschluss (ADR 0001,
        # derive.ZUSAMMENSCHLUSS_SQL: no Sprechrolle, the Fraktion, else the
        # party of the record) or a namentliche Abstimmung, which only MdBs cast.
        spoken = [
            (unit, r)
            for r in members
            for unit in (*speeches_by_mp.get(r["id"], []), *contribution_links_by_mp.get(r["id"], []))
        ]
        roster_wahlperioden = sorted(roster_by_person.get(cid, ()))
        # A profile page with unprinted rows also names the open cut sittings of
        # the Wahlperioden the person belongs to, and calls its count a floor.
        unprinted_rows = [unit for r in members for unit in unprinted_by_mp.get(r["id"], [])]
        unprinted = None
        if unprinted_rows:
            dated = {number: day for _kind, number, day in unprinted_rows}
            periods = {protocol_wahlperiode(number) for number in dated}
            periods.update(protocol_wahlperiode(unit["document_number"]) for unit, _ in spoken)
            periods.update(protocol_wahlperiode(vote["document_number"]) for vote in merged_votes if vote["document_number"])
            periods.update(map(str, roster_wahlperioden))
            open_here = [cut for cut in open_cuts if protocol_wahlperiode(cut[0]) in periods]
            dated.update((number, day) for number, day, _unindexed in open_here)
            unprinted = {
                "rede": sum(1 for kind, _n, _d in unprinted_rows if kind == "rede"),
                "zu_protokoll": sum(1 for kind, _n, _d in unprinted_rows if kind == "zu_protokoll"),
                "sittings": sorted(dated, key=lambda number: (dated[number], number)),
                "floor": bool(open_here),
                "unindexed": sorted(number for number, _day, unindexed in open_here if unindexed),
            }
        sprechrollen = Counter(unit["sprechrolle"] for unit, _ in spoken if unit.get("sprechrolle"))
        spoken_as_mdb = [
            unit for unit, r in spoken
            if not unit.get("sprechrolle") and (unit.get("fraktion") or r.get("party")) not in (None, "Unbekannt")
        ]
        # The accents another printing adds to the heading, read like the
        # recipes' label: from mps rows, and from stale evidence only when the
        # person has no row.
        shown = first("display_name")
        if any(r["id"] in votes_by_mp and r["display_name"] == shown for r in members):
            shown = registry.given_name_first(shown)  # a roll call prints "surname, given name"
        printings = [name for r in ([r for r in members if r["id"] in mps_row_ids] or members)
                     for name in registry.printed_names(r)]
        is_mdb = any(r["is_mdb"] for r in members)
        mandat_in_protocols = bool(merged_votes or spoken_as_mdb)
        # The Wahlperioden of a proven Mandat. The MdB-Stammdaten name every MdB, so
        # DIP's list, which counts some offices too, stands in only without them.
        held = mandates_by_person.get(cid) or []
        mandate_wahlperioden = {mandate["wahlperiode"] for mandate in held}
        mandate_wahlperioden.update(
            int(period) for vote in merged_votes if (period := protocol_wahlperiode(vote["document_number"])).isdigit())
        if mandates_stand is None:
            mandate_wahlperioden.update(roster_wahlperioden)
        membership = None
        if cid in members_today:
            membership = "current"
        elif membership_basis and mandate_wahlperioden:
            # Whoever may sit in the Bundestag by now is no former MdB: someone with a
            # sign of a Mandat after the day of the basis, and where DIP alone is the
            # basis, someone it does not list (it leaves out MdBs in some offices).
            since = membership_basis["date"]
            days = [mandate["valid_from"] for mandate in held] + [unit["date"] or "" for unit in spoken_as_mdb]
            if (bool(roster_wahlperioden) if since is None else all(day <= since for day in days)):
                membership = "former"
        mp = {
            "id": cid,
            "has_page": cid in page_eligible or membership is not None,  # a row of the list links to a page
            "sprechrollen": [derive.SPRECHROLLE_LABELS.get(side, side) for side, _ in sprechrollen.most_common()],
            "mandat_in_protocols": mandat_in_protocols,
            "name": registry.clean_mp_name(registry.accented_label(shown, printings) or shown),
            "party": _latest_zugehoerigkeit(
                held, mandates_stand, max((last_vote_by_mp[r["id"]] for r in members if r["id"] in last_vote_by_mp), default=None),
            ) or first("party"),
            "title": first("title"),
            "function": parse_listish(first("function")),
            # DIP counts offices in this list too, so only an MdB's record gives it.
            "wahlperioden": next((listed for r in members if (r["is_mdb"] or r.get("ever_mdb"))
                                  and (listed := parse_listish(r.get("wahlperiode")))), []),
            "person_roles": parse_listish(first("person_roles_json")),
            "profile_url": first("profile_url"),
            "birth_year": first("birth_year"),
            "gender": first("gender"),
            "profession": first("profession"),
            "wahlkreis": first("wahlkreis"),
            "bundesland": first("bundesland"),
            "aw_politician_id": first("aw_politician_id"),
            "is_mdb": is_mdb,
            "roster_wahlperioden": roster_wahlperioden,
            # "current", "former", or null: no Mandat since WP 18 is proven, or it is
            # unknown whether it lasts. The basis is what says who sits today.
            "membership": membership,
            "membership_basis": membership_basis,
            "mandate_wahlperioden": sorted(mandate_wahlperioden),
            # null: a Mandat is known, but no MdB-Stammdaten entry is matched (or no
            # file is loaded); []: nothing here says the person ever held one.
            "mandates": held or (None if is_mdb or mandat_in_protocols else []),
            "mandates_stand": mandates_stand,
            "speech_count": len(merged_speeches),
            "total_chars": sum(s["char_count"] for s in merged_speeches),
            "speeches": merged_speeches,
            "contribution_counts": dict(sorted(contribution_counts.items())),
            "contribution_links": [c for r in members for c in contribution_links_by_mp.get(r["id"], [])],
            "contribution_count": sum(contribution_counts.values()),
            "unprinted": unprinted,
            "votes": merged_votes,
            "vote_tally": tally,
        }
        mps.append(mp)
        # Only persons that get a page contribute to the link lookup.
        if has_abgeordnete_page(mp):
            for r in members:
                for key in registry.mp_keys(r):
                    lookup[key] = cid

    key_owners = {}
    for row in rows:
        for key in registry.mp_keys(row):
            key_owners.setdefault(key, set()).add(assignments[row["id"]])
    lookup = {key: owner for key, owner in lookup.items() if len(key_owners[key]) == 1}
    alias_superseded_dip_keys(lookup)
    page_ids = {mp["id"] for mp in mps if has_abgeordnete_page(mp)}
    for binding in conn.execute("SELECT id, person_id FROM person_bindings"):
        if binding["person_id"] in page_ids:
            lookup[binding["id"]] = binding["person_id"]
    for person_id in page_ids:
        lookup[person_id] = person_id
    # Every retired or moved key resolves to the person its records are on now:
    # first through the durable alias chain, then through the guess that may have
    # moved that survivor's records, or to the reviewed owner an emptied record's
    # occurrences went to.
    current = {registry.resolve(conn, row["home_person_id"]): emptied.get(row["id"], row["person_id"])
               for row in conn.execute("SELECT id, home_person_id, person_id FROM person_records ORDER BY id")}
    aliases = {}
    for row in conn.execute("SELECT id FROM person_aliases"):
        survivor = registry.resolve(conn, row["id"])
        aliases[row["id"]] = current.get(survivor, survivor)
    for home, person in current.items():
        if home != person:
            aliases.setdefault(home, person)
    # Person keys become file names under abgeordnete/; a store edited or damaged
    # since its last validation must not write outside it or over the index.
    aliases = {key: target for key, target in aliases.items() if key not in page_ids}  # a live page is never overwritten by a redirect
    folded: dict[str, str] = {}
    for key in (*page_ids, *aliases):
        if not registry.valid_person_key(key):
            raise registry.RegistryError(f"Invalid person key {key!r} in the build store; restore the build-store backup")
        if folded.setdefault(key.casefold(), key) != key:
            raise registry.RegistryError(f"Person keys {folded[key.casefold()]!r} and {key!r} differ only by case; restore the build-store backup")
    aliases_of: dict[str, list[str]] = {}
    for alias, target in aliases.items():
        aliases_of.setdefault(target, []).append(alias)
    for mp in mps:
        mp["aliases"] = sorted(aliases_of.get(mp["id"], ()))
    # Stable, useful order: most speeches first, then alphabetical.
    mps.sort(key=lambda mp: (-(mp["speech_count"] or 0), str(mp["name"]).lower()))
    return mps, lookup
