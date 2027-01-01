"""The members of the Bundestag and everyone else who spoke, read back from the
store as plain rows and pooled per person, for the Abgeordnete pages and the
export's ``person_overview``."""
from __future__ import annotations

import sqlite3
import sys
from collections import Counter
from typing import Any, Mapping

import derive
import person_registry as registry
import persons
import reden
from stable_ids import protocol_wahlperiode


#: How many unmatched MdB ids or roll-call names the build log names. A full build
#: leaves 10 ids and 3 names; a build of a few sittings leaves most of the Bundestag's ids.
UNMATCHED_MANDATES_LISTED = 40


def named_persons(names: list[str]) -> str:
    """The first ``UNMATCHED_MANDATES_LISTED`` names, and how many more there are."""
    more = len(names) - UNMATCHED_MANDATES_LISTED
    return ", ".join(names[:UNMATCHED_MANDATES_LISTED]) + (f" and {more} more" if more > 0 else "")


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
    rows = persons.record_rows(conn)
    mps_row_ids = {row["id"] for row in rows}
    spoken_reden, spoken_beitraege = reden.stored(conn), reden.beitraege(conn)
    members = persons.memberships(conn, rows, [*spoken_reden, *spoken_beitraege])
    page_ids = persons.with_page(conn, members)
    if members.mdb_ids:
        unmatched = members.unmatched_mdb_ids
        print(f"mandates: {members.mdb_ids - len(unmatched)} of {members.mdb_ids} MdB ids matched to a person"
              + (f"; {len(unmatched)} unmatched: {named_persons(unmatched)}" if unmatched else ""), file=sys.stderr)

    # All speeches with their protocol and agenda-item context, newest sitting
    # first. Feeds the "Reden im Bundestag" list on a profile page.
    speeches_by_mp: dict[str, list[dict[str, Any]]] = {}
    by_sequence = sorted(spoken_reden, key=lambda rede: rede.sequence)
    for rede in sorted(by_sequence, key=lambda rede: rede.date or "", reverse=True):
        if rede.mp_id is None:
            continue
        speeches_by_mp.setdefault(rede.mp_id, []).append(
            {
                "rede_id": rede.rede_id,
                "page": rede.page,
                "char_count": rede.char_count,
                "snippet": rede.snippet,
                "document_number": rede.document_number,
                "date": rede.date,
                "heading": rede.heading,
                "item_index": rede.item_index,
                "fraktion": rede.fraktion,
                "sprechrolle": rede.sprechrolle,
                # Only where nothing else titles the item: 60,000 labels would go unread.
                **({} if (rede.heading or "").strip() else {"top_id": rede.top_id}),
            }
        )

    # Beiträge that are no Rede (Kurzintervention, Frage, Antwort ...) per MP and
    # kind: shown beside the Reden on a profile page, never added to them.
    contributions_by_mp: dict[str, Counter[str]] = {}
    contribution_links_by_mp: dict[str, list[dict[str, Any]]] = {}
    beitraege = sorted(spoken_beitraege, key=lambda beitrag: (beitrag.sequence, beitrag.id))
    for beitrag in sorted(beitraege, key=lambda beitrag: beitrag.date or "", reverse=True):
        if beitrag.mp_id is None:
            continue
        contributions_by_mp.setdefault(beitrag.mp_id, Counter())[beitrag.kind] += 1
        contribution_links_by_mp.setdefault(beitrag.mp_id, []).append({
            "id": beitrag.id, "mp_id": beitrag.mp_id, "kind": beitrag.kind, "fraktion": beitrag.fraktion,
            "sprechrolle": beitrag.sprechrolle, "document_number": beitrag.document_number, "date": beitrag.date,
        })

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

    assignments = persons.person_of(conn)
    former = [row for row in registry.former_records(conn) if row["person_id"] in page_ids]
    assignments.update((row["id"], row["person_id"]) for row in former)
    rows.extend(former)
    components = {}
    for row in rows:
        components.setdefault(assignments[row["id"]], []).append(row)

    mps: list[dict[str, Any]] = []
    lookup: dict[str, str] = {}
    # Collapse each bucket into a single MP record: the roster row wins for the
    # biography fields, speeches and votes are pooled from every member row.
    for records in components.values():
        # Prefer roster, then speaker biography over roll-call attributes, then
        # the source key (mps.id is a hash); Daten recipes r1/r3 pick their row
        # in the same order (REPRESENTATIVE_SQL). The page key still comes from
        # the registry.
        records.sort(key=lambda r: (0 if r["is_mdb"] else 1 if r.get("xml_redner_id") else 2, r["identity_key"]))
        cid = assignments[records[0]["id"]]

        def first(field: str) -> Any:
            for r in records:
                if r.get(field) not in (None, ""):
                    return r[field]
            return None

        # Pool speeches from every row of this person, newest first.
        merged_speeches: list[dict[str, Any]] = []
        for r in records:
            merged_speeches.extend(speeches_by_mp.get(r["id"], []))
        merged_speeches.sort(key=lambda s: (s.get("date") or ""), reverse=True)

        contribution_counts: dict[str, int] = {}
        for r in records:
            for kind, n in contributions_by_mp.get(r["id"], {}).items():
                contribution_counts[kind] = contribution_counts.get(kind, 0) + n

        # Pool votes, de-duplicated by vote id (the same vote can be reachable
        # through more than one row), then tally the directions for the header.
        merged_votes: list[dict[str, Any]] = []
        seen_votes: set[Any] = set()
        for r in records:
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

        spoken = [
            unit
            for r in records
            for unit in (*speeches_by_mp.get(r["id"], []), *contribution_links_by_mp.get(r["id"], []))
        ]
        roster_wahlperioden = members.roster_wahlperioden.get(cid, [])
        # A profile page with unprinted rows also names the open cut sittings of
        # the Wahlperioden the person belongs to, and calls its count a floor.
        unprinted_rows = [unit for r in records for unit in unprinted_by_mp.get(r["id"], [])]
        unprinted = None
        if unprinted_rows:
            dated = {number: day for _kind, number, day in unprinted_rows}
            periods = {protocol_wahlperiode(number) for number in dated}
            periods.update(protocol_wahlperiode(unit["document_number"]) for unit in spoken)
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
        # The sides a Person spoke for, most first (a Bundesminister: Bundesregierung).
        sprechrollen = Counter(unit["sprechrolle"] for unit in spoken if unit.get("sprechrolle"))
        # The accents another printing adds to the heading, read like the
        # recipes' label: from mps rows, and from stale evidence only when the
        # person has no row.
        shown = first("display_name")
        if any(r["id"] in votes_by_mp and r["display_name"] == shown for r in records):
            shown = registry.given_name_first(shown)  # a roll call prints "surname, given name"
        printings = [name for r in ([r for r in records if r["id"] in mps_row_ids] or records)
                     for name in registry.printed_names(r)]
        is_mdb = any(r["is_mdb"] for r in records)
        # Whether the protocols record a Mandat: a Rede or Beitrag for a Zusammenschluss,
        # or a namentliche Abstimmung, which only MdBs cast.
        mandat_in_protocols = bool(merged_votes or cid in members.spoke_as_mdb)
        held = members.mandates.get(cid) or []
        mp = {
            "id": cid,
            "has_page": cid in page_ids,
            "sprechrollen": [derive.SPRECHROLLE_LABELS.get(side, side) for side, _ in sprechrollen.most_common()],
            "mandat_in_protocols": mandat_in_protocols,
            "name": registry.clean_mp_name(registry.accented_label(shown, printings) or shown),
            "party": _latest_zugehoerigkeit(
                held, members.stand, max((last_vote_by_mp[r["id"]] for r in records if r["id"] in last_vote_by_mp), default=None),
            ) or first("party"),
            "title": first("title"),
            "function": persons.parse_listish(first("function")),
            # DIP counts offices in this list too, so only an MdB's record gives it.
            "wahlperioden": next((listed for r in records if (r["is_mdb"] or r.get("ever_mdb"))
                                  and (listed := persons.parse_listish(r.get("wahlperiode")))), []),
            "person_roles": persons.parse_listish(first("person_roles_json")),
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
            "membership": members.of.get(cid),
            "membership_basis": members.basis,
            "mandate_wahlperioden": members.wahlperioden.get(cid, []),
            # null: a Mandat is known, but no MdB-Stammdaten entry is matched (or no
            # file is loaded); []: nothing here says the person ever held one.
            "mandates": held or (None if is_mdb or mandat_in_protocols else []),
            "mandates_stand": members.stand,
            "speech_count": len(merged_speeches),
            "total_chars": sum(s["char_count"] for s in merged_speeches),
            "speeches": merged_speeches,
            "contribution_counts": dict(sorted(contribution_counts.items())),
            "contribution_links": [c for r in records for c in contribution_links_by_mp.get(r["id"], [])],
            "contribution_count": sum(contribution_counts.values()),
            "unprinted": unprinted,
            "votes": merged_votes,
            "vote_tally": tally,
        }
        mps.append(mp)
        # Only persons that get a page contribute to the link lookup.
        if mp["has_page"]:
            for r in records:
                for key in registry.mp_keys(r):
                    lookup[key] = cid

    key_owners = {}
    for row in rows:
        for key in registry.mp_keys(row):
            key_owners.setdefault(key, set()).add(assignments[row["id"]])
    lookup = {key: owner for key, owner in lookup.items() if len(key_owners[key]) == 1}
    lookup.update((occurrence, binding.person_id) for occurrence, binding in registry.bindings(conn).items() if binding.person_id in page_ids)
    for person_id in page_ids:
        lookup[person_id] = person_id
    aliases = registry.moved_keys(conn)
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
