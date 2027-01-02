"""One Sitzung of the store in the shape a parsed report has (A4 slice 5).

The Dossier's cards and rows are laid out from a report: Tagesordnungspunkte with
their Reden, Beiträge and Drucksachen. ``sitting`` gives them that shape from the
store, with the fields a page reads and nothing else, so what the page shows is what
the release holds. Corrections, tags and which debate a Drucksache belongs to were
settled when the store was written and are not worked out again here.

The Reden and Beiträge come through ``reden``. The wording of a sitting is large, so
a page that prints it reads one sitting at a time; ``sittings`` gives all of them
without it, for the figures of the weeks.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Mapping

import reden
import speech_kinds

#: What makes an item without a heading a question format: the kind of a Beitrag in it (20/209).
_FORMAT_OF_KIND = {
    speech_kinds.BEFRAGUNG_FRAGE: speech_kinds.BEFRAGUNG, speech_kinds.BEFRAGUNG_ANTWORT: speech_kinds.BEFRAGUNG,
    speech_kinds.FRAGESTUNDE_FRAGE: speech_kinds.FRAGESTUNDE, speech_kinds.FRAGESTUNDE_ANTWORT: speech_kinds.FRAGESTUNDE,
}


def sittings(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every Sitzung of the store, by date, its Reden and Beiträge without ``paragraphs``."""
    return [sitting(conn, protocol_id, wording=False) for (protocol_id,) in conn.execute("SELECT id FROM protocols ORDER BY date, id")]


def sitting(conn: sqlite3.Connection, protocol_id: str, *, wording: bool = True) -> dict[str, Any]:
    """The Sitzung ``protocol_id``. LookupError where the store does not hold it."""
    protocol = _rows(conn, "SELECT * FROM protocols WHERE id = ?", protocol_id)
    if not protocol:
        raise LookupError(f"the store holds no sitting {protocol_id}")
    [head] = protocol
    items = {row["id"]: _item(row) for row in _rows(conn, "SELECT * FROM agenda_items WHERE protocol_id = ? ORDER BY item_index", protocol_id)}
    outside: dict[str, Any] = {"xml_contributions": [], "xml_withheld_contributions": []}
    of_item = "JOIN agenda_items ai ON ai.id = x.agenda_item_id WHERE ai.protocol_id = ?"
    for row in _rows(conn, f"SELECT x.* FROM agenda_item_heading_paragraphs x {of_item} ORDER BY x.agenda_item_id, x.rank", protocol_id):
        items[row["agenda_item_id"]]["heading_paragraphs"].append({"klasse": row["print_class"], "text": row["text"]})
    for row in _rows(conn, f"SELECT x.* FROM agenda_item_politikfelder x {of_item} AND x.source <> 'not_fetched' ORDER BY x.agenda_item_id, x.rank", protocol_id):
        items[row["agenda_item_id"]]["politikfelder"].append(row["politikfeld"])
    for row in _rows(conn, "SELECT x.agenda_item_id, x.source, x.url, d.document_number, d.herausgeber FROM agenda_item_documents x "
                           f"JOIN documents d ON d.id = x.document_id {of_item} ORDER BY x.agenda_item_id, x.rank", protocol_id):
        item = items[row["agenda_item_id"]]
        listed = item["xml_drucksachen"] if row["source"] == "xml" else item["api"]["linked_drucksachen"]
        listed.append({"dokumentnummer": row["document_number"], "herausgeber": row["herausgeber"], "url": row["url"]})
    for row in _rows(conn, "SELECT x.agenda_item_id, x.placed_by_paper, p.* FROM agenda_item_positions x "
                           f"JOIN proceeding_positions p ON p.id = x.proceeding_position_id {of_item} ORDER BY x.agenda_item_id, x.rank", protocol_id):
        items[row["agenda_item_id"]]["api"]["positions"].append({**_position(row), "by_paper": bool(row["placed_by_paper"])})
    for row in _rows(conn, f"SELECT x.agenda_item_id, x.vote_id FROM agenda_item_votes x {of_item}", protocol_id):
        items[row["agenda_item_id"]]["votes"].append({"id": row["vote_id"]})
    _add_spoken(conn, protocol_id, items, outside, wording=wording)
    _add_withheld(conn, protocol_id, items, outside)
    return {
        "protocol": {"id": head["id"], "dokumentnummer": head["document_number"], "datum": head["date"], "titel": head["title"],
                     "verteildatum": head["verteildatum"], "pdf_url": head["pdf_url"], "xml_url": head["xml_url"]},
        "validation_summary": {"protocol_cut": _cut(conn, head)},
        "warnings": [row["text"] for row in _rows(conn, "SELECT text FROM protocol_warnings WHERE protocol_id = ? ORDER BY rank", protocol_id)],
        "agenda_items": [{**item, "question_formats": _formats(item)} for item in items.values()],
        "api_records": {"vorgangspositionen": _positions(conn, protocol_id)},
        **outside,
    }


def _rows(conn: sqlite3.Connection, sql: str, *values: Any) -> list[sqlite3.Row]:
    cursor = conn.cursor()
    cursor.row_factory = sqlite3.Row
    return cursor.execute(sql, values).fetchall()


def _item(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "index": row["item_index"], "top_id": row["top_id"], "heading": row["heading"], "heading_paragraphs": [],
        "page_range": {"start": _place(row["page_start"], row["page_start_quadrant"]), "end": _place(row["page_end"], row["page_end_quadrant"])},
        "has_procedural_rede": bool(row["has_procedural_rede"]), "politikfelder": [],
        "xml_drucksachen": [], "api": {"linked_drucksachen": [], "positions": []}, "votes": [],
        "xml_speakers": [], "xml_contributions": [], "xml_withheld": [], "xml_withheld_contributions": [],
    }


def _formats(item: Mapping[str, Any]) -> list[str]:
    """The question formats of an item, by its heading or by what was asked and answered in it."""
    return sorted(set(speech_kinds.heading_formats(item["heading"]))
                  | {_FORMAT_OF_KIND[beitrag["kind"]] for beitrag in item["xml_contributions"] if beitrag["kind"] in _FORMAT_OF_KIND})


def _position(row: Mapping[str, Any]) -> dict[str, Any]:
    return {"id": row["id"], "vorgang_id": row["proceeding_id"], "vorgangsposition": row["position_type"], "vorgangstyp": row["proceeding_type"],
            "titel": row["title"], "mitberaten": json.loads(row["mitberaten_json"] or "[]")}


def _positions(conn: sqlite3.Connection, protocol_id: str) -> list[dict[str, Any]]:
    """The positions DIP lists for the sitting, as far as the store keeps them, with their place (page and quarter) and decisions."""
    decided: dict[str, list[dict[str, Any]]] = {}
    for row in _rows(conn, "SELECT d.proceeding_position_id, d.document_numbers FROM position_decisions d "
                           "JOIN proceeding_positions p ON p.id = d.proceeding_position_id WHERE p.protocol_id = ? ORDER BY d.rank", protocol_id):
        decided.setdefault(row["proceeding_position_id"], []).append({"dokumentnummer": row["document_numbers"]})
    return [{**_position(row), "beschlussfassung": decided.get(row["id"], []),
             "fundstelle": {"seite": row["page"], "anfangsseite": row["page_start"], "anfangsquadrant": row["page_start_quadrant"]}}
            for row in _rows(conn, "SELECT * FROM proceeding_positions WHERE protocol_id = ? ORDER BY id", protocol_id)]


def _add_spoken(conn: sqlite3.Connection, protocol_id: str, items: Mapping[str, dict[str, Any]], outside: dict[str, Any], *, wording: bool) -> None:
    texts = reden.wording(conn, protocol_id) if wording else {}

    def printed(row_id: str) -> dict[str, Any]:
        return {"paragraphs": _paragraphs(texts[row_id])} if wording else {}

    profiles = dict(conn.execute("SELECT id, profile_url FROM mps WHERE profile_url IS NOT NULL"))

    def speaker(row: reden.Rede | reden.Beitrag) -> dict[str, Any]:
        url = profiles.get(row.mp_id)
        return {"display_name": row.speaker_name, "role": row.speaker_role, "occurrence_id": row.id,
                "abgeordnetenwatch": {"url": url, "label": row.speaker_name} if url else {}}

    for rede in reden.stored(conn, protocol_id):
        items[rede.agenda_item_id]["xml_speakers"].append({
            "rede_id": rede.rede_id, "sequence": rede.sequence, "group": rede.group, "char_count": rede.char_count,
            "source_page": _place(rede.page, rede.page_quadrant), **printed(rede.id), "speaker": speaker(rede)})
    for beitrag in reden.beitraege(conn, protocol_id):
        holder = outside if beitrag.agenda_item_id is None else items[beitrag.agenda_item_id]
        holder["xml_contributions"].append({
            "kind": beitrag.kind, "rede_id": beitrag.rede_id, "parent_rede_id": beitrag.parent_rede_id, "sequence": beitrag.sequence,
            "source_page": {"page": beitrag.page}, **printed(beitrag.id), "speaker": speaker(beitrag)})


def _add_withheld(conn: sqlite3.Connection, protocol_id: str, items: Mapping[str, dict[str, Any]], outside: dict[str, Any]) -> None:
    def speaker(row: Mapping[str, Any]) -> dict[str, Any]:
        return {"display_name": row["speaker_name"], "fraktion": row["fraktion"]}

    units: dict[str, dict[str, Any]] = {}
    for row in _rows(conn, "SELECT * FROM withheld_units WHERE protocol_id = ? ORDER BY sequence", protocol_id):
        units[row["id"]] = {"rede_id": row["rede_id"], "reason": row["reason"], "would_be": row["would_be"], "speaker": speaker(row), "nested_turns": []}
        if row["agenda_item_id"] is not None:
            items[row["agenda_item_id"]]["xml_withheld"].append(units[row["id"]])
    for row in _rows(conn, "SELECT * FROM withheld_turns WHERE protocol_id = ? ORDER BY withheld_unit_id, marker", protocol_id):
        units[row["withheld_unit_id"]]["nested_turns"].append({"would_be": row["would_be"], "speaker": speaker(row)})
    for row in _rows(conn, "SELECT * FROM withheld_contributions WHERE protocol_id = ? ORDER BY sequence", protocol_id):
        holder = outside if row["agenda_item_id"] is None else items[row["agenda_item_id"]]
        holder["xml_withheld_contributions"].append(
            {"kind": row["kind"], "rede_id": row["rede_id"], "sequence": row["sequence"], "speaker": speaker(row)})


def _cut(conn: sqlite3.Connection, head: Mapping[str, Any]) -> dict[str, Any] | None:
    """The mark of a cut Protokoll file (``protocol_cut.protocol_cut``), its entries in the order of that rule."""
    if not head["xml_cut"]:
        return None
    entries = _rows(conn, "SELECT kind, speaker, page, page_quadrant AS quadrant FROM unprinted_contributions WHERE protocol_id = ? "
                          "ORDER BY kind = 'zu_protokoll', COALESCE(page, 0), COALESCE(page_quadrant, ''), dip_activity_id", head["id"])
    return {"announced": head["xml_final_announced"], "last_rede_id": head["xml_last_rede_id"], "page": head["xml_cut_page"],
            "quadrant": head["xml_cut_page_quadrant"], "place_from": head["xml_cut_place_from"],
            "unplaced_reden": head["xml_cut_unplaced_reden"], "entries": [dict(entry) for entry in entries]}


def _place(page: int | None, quadrant: str | None) -> dict[str, Any] | None:
    return None if page is None else {"page": page, "quadrant": quadrant}


def _paragraphs(text: str | None) -> list[str]:
    return text.split("\n") if text else []
