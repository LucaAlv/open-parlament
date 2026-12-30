"""Parametric fixture store for the Fakt der Woche tests (plan D8).

seed_weeks(path, weeks=[...]) creates the live-store schema through
persist_store.initialize and one protocol per listed week spec.
Each spec is a dict:

  document_number  "21/91" (required; the Wahlperiode is derived from it)
  date             "2026-09-08" (required; decides the ISO week)
  longest          char_count of the longest attributed speech (default 1000);
                   a second attributed speech at half that length is always
                   seeded so the max is a choice, not the only row
  speaker          display name of the longest speech's MP (default
                   "Ada Lovelace"); party via ``party`` (default "SPD")
  items            optional list of {"top_id":..., "heading":..., "proceeding_title":...,
                   "proceeding_id":..., "proceeding_type":...}, one agenda
                   item each (default a single item with neither, so a card
                   carries no topic clause unless the spec asks for one);
                   top_id defaults to "T<n>", and items that share one are the
                   parts of a resumed item or of a budget week; a
                   speech or vote names its item by index. proceeding_id lets
                   two items (even in different protocols/months) name the
                   same Vorgang, default unique per item; proceeding_type
                   defaults to "Gesetzgebung"
  speeches         optional explicit list replacing the two default speeches.
                   An entry is (char_count, speaker_or_None, rede_id_or_None)
                   or a dict with those keys plus "item"; a None speaker seeds
                   a NULL mp_id row, a None rede_id a synthetic
                   "<protocol_id>:<agenda_item_id>:<sequence>" id
  closest          optional (yes, no) tuple: one roll-call vote that week
  votes            optional explicit list replacing it. An entry is
                   (yes, no, title) or a dict with those keys plus "item",
                   "leading" ({party: "yes"|"no"|"abstain"}) and "members"
                   ([(name, party, vote), ...]) for the deviation metric, and
                   optional "abstain"/"absent" totals (default 0). The member
                   lists stand for whole groups; votes.abweichler_count is
                   derive.vote_abweichler_count over the stored rows, so it is
                   NULL unless the totals equal the members' Stimmen
  unlinked_votes   optional list of (yes, no, title) votes without an agenda
                   link (they must never count for the week)
  sitzung          optional (start, end) as "09:00"/"14:08" strings, written
                   into protocols.xml_header_json
  withheld         optional list of withheld Reden (ADR 0005), one
                   withheld_units row each: {"redner_id":..., "rede_id":...,
                   "sequence":..., "item":...}. "sequence" shares the speeches'
                   numbering within the item (D3), so a test places the
                   withheld Rede before or after a stored one; "redner_id" may
                   be None. A sitting with one is incomplete for speeches
                   unless ``complete`` says otherwise, as acquisition.
                   report_gaps reads it. An entry may add "turns", the other
                   speakers' turns inside it (withheld_turns), each
                   {"redner_id":..., "marker":..., "would_be":...}
  complete         optional {"votes": bool, "speeches": bool, "times": bool} overrides

``people`` names MPs the specs refer to by alias, so a test can seed two mps
rows for one person (the live store's "aw:"/"xml:" split) or pin an
xml_redner_id: {alias: {"display_name":..., "party":..., "identity_key":...,
"xml_redner_id":...}}.

Returns the ids a test asserts against: protocol ids, agenda item ids, speech
ids and vote ids per document number, the mps ids per alias or name, the
completeness map keyed by document number and the matching authoritative
``catalog`` that facts.compute takes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import _support  # noqa: F401
import derive
import facts
import persist_store as pulse_store
from publication_state import Gap, GapReason
from stable_ids import AgendaKey, agenda_occurrence_id, stable_key, synthetic_rede_id


def sitting_state(*, votes: bool | Gap = True, speeches: bool | Gap = True, times: bool | Gap = True) -> dict[str, Gap | None]:
    """One entry of a completeness map: True for a complete component, False for
    one with a gap whose reason does not matter, or the gap itself."""
    return {
        name: value if isinstance(value, Gap) else None if value else Gap(GapReason.NOT_RECORDED)
        for name, value in (("votes", votes), ("speeches", speeches), ("times", times))}


def catalog_for(sittings: list[dict[str, str]], *, authoritative: bool = True) -> facts.SittingCatalog:
    """An (authoritative) DIP catalog listing exactly ``sittings``."""
    return facts.sitting_catalog(sittings, authoritative=authoritative)


DEFAULT_SPEAKER = "Ada Lovelace"
DEFAULT_PARTY = "SPD"


def _speech_spec(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict):
        return {
            "char_count": entry["char_count"],
            "speaker": entry.get("speaker"),
            "rede_id": entry.get("rede_id"),
            "item": int(entry.get("item", 0)),
        }
    char_count, speaker, rede_id = entry
    return {"char_count": char_count, "speaker": speaker, "rede_id": rede_id, "item": 0}


def _vote_spec(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict):
        return {
            "yes": entry["yes"],
            "no": entry["no"],
            "abstain": entry.get("abstain", 0),
            "absent": entry.get("absent", 0),
            "title": entry.get("title", "Abstimmung"),
            "item": int(entry.get("item", 0)),
            "leading": entry.get("leading") or {},
            "members": entry.get("members") or [],
        }
    yes, no, title = entry
    return {"yes": yes, "no": no, "abstain": 0, "absent": 0, "title": title, "item": 0, "leading": {}, "members": []}


def seed_weeks(
    path: Path, weeks: list[dict[str, Any]], *, people: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    people = people or {}
    conn = pulse_store.connect(path)
    try:
        pulse_store.initialize(conn)
        now = pulse_store.utc_now()
        result: dict[str, Any] = {
            "protocol_ids": {},
            "agenda_item_ids": {},
            "speech_ids": {},
            "vote_ids": {},
            "mp_ids": {},
            "completeness": {},
        }
        parties: dict[str, int] = {}
        mps: dict[str, int] = {}

        def party_id(name: str) -> int:
            if name not in parties:
                parties[name] = pulse_store.upsert_party(conn, name, now)
            return parties[name]

        def mp_id(name: str, party: str) -> int:
            if name in mps:
                return mps[name]
            person = people.get(name)
            if person is not None:
                mps[name] = pulse_store.upsert_mp(
                    conn,
                    now=now,
                    display_name=person.get("display_name", name),
                    party_id=party_id(person.get("party", party)),
                    identity_key=person["identity_key"],
                    occurrence_id="fixture:" + person["identity_key"],
                    xml_redner_id=person.get("xml_redner_id"),
                )
            else:
                mps[name] = pulse_store.upsert_mp(
                    conn,
                    now=now,
                    display_name=name,
                    party_id=party_id(party),
                    identity_key=pulse_store.mp_identity(xml_redner_id=f"x-{name}"),
                    occurrence_id="fixture:" + pulse_store.mp_identity(xml_redner_id=f"x-{name}"),
                    xml_redner_id=f"x-{name}",
                )
            result["mp_ids"][name] = mps[name]
            return mps[name]

        with conn:
            for index, spec in enumerate(weeks):
                document_number = spec["document_number"]
                protocol_id = f"p{index + 1}"
                header: dict[str, Any] = {"wahlperiode": document_number.partition("/")[0]}
                if spec.get("sitzung"):
                    header["sitzung_start"], header["sitzung_end"] = spec["sitzung"]
                conn.execute(
                    """
                    INSERT INTO protocols(id, document_number, date, title, pdf_url, xml_header_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        protocol_id,
                        document_number,
                        spec["date"],
                        f"Sitzung {document_number}",
                        f"https://example.test/{protocol_id}.pdf",
                        json.dumps(header, ensure_ascii=False, sort_keys=True),
                        now,
                        now,
                    ),
                )

                items = spec.get("items") or [{}]
                agenda_item_ids: list[int] = []
                labels = [item.get("top_id", f"T{number}") for number, item in enumerate(items, start=1)]
                for item_index, item in enumerate(items, start=1):
                    label = labels[item_index - 1]
                    key = AgendaKey(label, labels[:item_index].count(label))
                    cursor = conn.execute(
                        """
                        INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading,
                                                 page_start, page_start_quadrant, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, 'A', ?, ?)
                        """,
                        (
                            agenda_occurrence_id(protocol_id, key), protocol_id,
                            item_index,
                            label,
                            item.get("heading"),
                            2000 + item_index,
                            now,
                            now,
                        ),
                    )
                    agenda_item_id = agenda_occurrence_id(protocol_id, key)
                    agenda_item_ids.append(agenda_item_id)
                    if item.get("proceeding_title"):
                        # "proceeding_id" lets two items in different protocols
                        # (even different months) name the same Vorgang, the
                        # way meistdiskutierter-vorgang sums a proceeding's
                        # speeches across every protocol it recurs in that
                        # month; the default is unique per item, as before.
                        # "more_proceedings" adds further (id, title) positions to
                        # the item (a verbundene Beratung); "mitberaten" the twins
                        # DIP lists on the first position.
                        positions = [(
                            item.get("proceeding_id") or f"{protocol_id}-v{item_index}",
                            item["proceeding_title"],
                        ), *item.get("more_proceedings", ())]
                        proceeding_type = item.get("proceeding_type", "Gesetzgebung")
                        for offset, (proceeding_id, title) in enumerate(positions):
                            conn.execute(
                                "INSERT OR IGNORE INTO proceedings(id, title, proceeding_type, created_at, updated_at) "
                                "VALUES (?, ?, ?, ?, ?)",
                                (proceeding_id, title, proceeding_type, now, now),
                            )
                            conn.execute(
                                """
                                INSERT INTO proceeding_positions(id, proceeding_id,
                                                                 proceeding_type, title, mitberaten_json,
                                                                 created_at, updated_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    position_id := str(9000000 + index * 10000 + item_index * 10 + offset),
                                    proceeding_id,
                                    proceeding_type,
                                    title,
                                    json.dumps(item.get("mitberaten", []) if offset == 0 else []),
                                    now,
                                    now,
                                ),
                            )
                            conn.execute(
                                "INSERT INTO agenda_item_positions(agenda_item_id, proceeding_position_id, rank) VALUES (?, ?, ?)",
                                (agenda_item_id, position_id, offset + 1),
                            )

                speaker = spec.get("speaker", DEFAULT_SPEAKER)
                party = spec.get("party", DEFAULT_PARTY)
                longest = int(spec.get("longest", 1000))
                speeches = spec.get("speeches")
                if speeches is None:
                    speeches = [
                        (longest, speaker, f"ID{index + 1}00100"),
                        (longest // 2, "Karl Marx", f"ID{index + 1}00200"),
                    ]
                speech_ids = []
                sequence_by_item: dict[int, int] = {}
                for entry in speeches:
                    speech = _speech_spec(entry)
                    agenda_item_id = agenda_item_ids[speech["item"]]
                    sequence = sequence_by_item.get(agenda_item_id, 0) + 1
                    sequence_by_item[agenda_item_id] = sequence
                    resolved_rede_id = speech["rede_id"] or synthetic_rede_id(
                        protocol_id, agenda_item_id, sequence
                    )
                    cursor = conn.execute(
                        """
                        INSERT INTO speeches(
                          id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, page, page_quadrant,
                          paragraph_count, char_count, text, snippet, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                        """,
                        (
                            stable_key("speech", protocol_id, resolved_rede_id), protocol_id,
                            agenda_item_id,
                            resolved_rede_id,
                            sequence,
                            mp_id(speech["speaker"], party) if speech["speaker"] else None,
                            1000 + len(speech_ids) + 1,
                            "B",
                            int(speech["char_count"]),
                            f"Rede {sequence}",
                            f"Rede {sequence}",
                            now,
                            now,
                        ),
                    )
                    speech_ids.append(stable_key("speech", protocol_id, resolved_rede_id))

                votes = spec.get("votes")
                if votes is None and spec.get("closest") is not None:
                    yes, no = spec["closest"]
                    votes = [(yes, no, f"Abstimmung {document_number}")]
                vote_ids = []
                for offset, entry in enumerate(votes or []):
                    vote = _vote_spec(entry)
                    vote_id = f"v{index + 1}{offset}"
                    _insert_vote(conn, vote_id, spec["date"], vote["title"], vote["yes"], vote["no"], now,
                                 abstain=vote["abstain"], absent=vote["absent"])
                    conn.execute(
                        "INSERT INTO agenda_item_votes(agenda_item_id, vote_id, basis) VALUES (?, ?, 'drucksache_xml')",
                        (agenda_item_ids[vote["item"]], vote_id),
                    )
                    # The seeded member lists stand for whole groups, so each
                    # group's counts are its members' Stimmen, as the roll-call
                    # page prints them (a vote without members keeps 0 counts).
                    group_counts = {
                        fraction: {key: 0 for key in derive.VOTE_COUNT_KEYS} for fraction in (vote["leading"] or {})
                    }
                    for _name, member_party, cast in vote["members"]:
                        if member_party in group_counts and cast in group_counts[member_party]:
                            group_counts[member_party][cast] += 1
                    for rank, (fraction, leading) in enumerate((vote["leading"] or {}).items(), start=1):
                        counts = group_counts[fraction]
                        conn.execute(
                            "INSERT INTO vote_fractions(vote_id, party_id, yes_count, no_count, abstain_count, absent_count,"
                            " total_count, leading_vote, rank) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (vote_id, party_id(fraction), *(counts[key] for key in derive.VOTE_COUNT_KEYS),
                             sum(counts.values()), leading, rank),
                        )
                    # The Abweichung figures as persist writes them for groups
                    # whose member list is whole (derive.vote_member_abweichungen):
                    # the seeded lists stand for the whole group.
                    flags = []
                    for name, member_party, cast in vote["members"]:
                        leading = (vote["leading"] or {}).get(member_party, "missing")
                        flag = (None if leading == "missing" or member_party in derive.NO_ZUSAMMENSCHLUSS
                                else int(leading in {"yes", "no"} and cast in {"yes", "no"} and cast != leading))
                        flags.append(flag)
                        conn.execute(
                            "INSERT INTO vote_members(vote_id, mp_id, party_id, vote, abweichung) VALUES (?, ?, ?, ?, ?)",
                            (vote_id, mp_id(name, member_party), party_id(member_party), cast, flag),
                        )
                    if vote["members"]:
                        # As persist_vote writes it: derive's count, NULL where
                        # a group is partial or the groups do not cover the total.
                        stored = pulse_store.stored_vote_groups(conn, vote_id)
                        conn.execute("UPDATE votes SET abweichler_count = ? WHERE id = ?",
                                     (derive.vote_abweichler_count(stored), vote_id))
                    vote_ids.append(vote_id)
                for offset, (yes, no, title) in enumerate(spec.get("unlinked_votes") or []):
                    vote_id = f"u{index + 1}{offset}"
                    _insert_vote(conn, vote_id, spec["date"], title, yes, no, now)
                    vote_ids.append(vote_id)

                for offset, entry in enumerate(spec.get("withheld") or []):
                    rede_id = entry.get("rede_id") or f"W{index + 1}-{offset}"
                    conn.execute(
                        """
                        INSERT INTO withheld_units(id, protocol_id, agenda_item_id, rede_id, sequence, reason,
                                                   reason_detail, would_be, xml_redner_id, speaker_name, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 'reviewed', 'fixture', ?, ?, ?, ?, ?)
                        """,
                        (
                            stable_key("withheld", protocol_id, rede_id), protocol_id,
                            agenda_item_ids[int(entry.get("item", 0))], rede_id, int(entry["sequence"]),
                            # What the unit would be if accepted; a Rede unless the entry says otherwise.
                            entry.get("would_be", "speech"),
                            # As persist_withheld stores it, and as upsert_mp keeps the
                            # speaker's id ("x-Ada Lovelace" -> "x-Ada").
                            derive.first_redner_id(entry.get("redner_id")), entry.get("speaker_name"), now, now,
                        ),
                    )
                    for turn in entry.get("turns") or []:
                        conn.execute(
                            "INSERT INTO withheld_turns(id, withheld_unit_id, protocol_id, marker, xml_redner_id, would_be, "
                            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (stable_key("withheld-turn", protocol_id, rede_id, str(turn["marker"])),
                             stable_key("withheld", protocol_id, rede_id), protocol_id, int(turn["marker"]),
                             derive.first_redner_id(turn.get("redner_id")), turn.get("would_be"), now, now),
                        )

                # Complete by default, as the rest of the map; a test of the times
                # basis passes "complete" (acquisition.report_gaps reads the head).
                complete = {"votes": True, "speeches": not spec.get("withheld"), "times": True}
                complete.update(spec.get("complete") or {})
                result["protocol_ids"][document_number] = protocol_id
                result["agenda_item_ids"][document_number] = agenda_item_ids
                result["speech_ids"][document_number] = speech_ids
                result["vote_ids"][document_number] = vote_ids
                result["completeness"][document_number] = sitting_state(**complete)
        # E11: the sittings DIP would list for exactly these specs, so a test
        # that seeds a week judges it against a matching authoritative catalog
        # and keeps its intent. A test about a listed-but-missing sitting adds
        # to ``catalog_sittings`` (see ``catalog_for``).
        result["catalog_sittings"] = [
            {"document_number": spec["document_number"], "date": spec["date"]} for spec in weeks
        ]
        result["catalog"] = catalog_for(result["catalog_sittings"])
        conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols", (pulse_store.speech_kinds.VERSION, pulse_store.reviewed_units.digest([]), pulse_store.protocol_cut.CUT_RULE_VERSION))
        conn.commit()
        return result
    finally:
        conn.close()


def _insert_vote(
    conn: Any, vote_id: str, date: str, title: str, yes: int, no: int, now: str,
    *, abstain: int = 0, absent: int = 0,
) -> None:
    conn.execute(
        """
        INSERT INTO votes(id, date, topic, title, description, detail_url,
                           yes_count, no_count, abstain_count, absent_count, top_link_step, created_at, updated_at)
        VALUES (?, ?, ?, ?, '', ?, ?, ?, ?, ?, 'none', ?, ?)
        """,
        (
            vote_id,
            date,
            title,
            title,
            f"https://example.test/abstimmung/{vote_id}",
            int(yes),
            int(no),
            int(abstain),
            int(absent),
            now,
            now,
        ),
    )
