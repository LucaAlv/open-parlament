"""One Sitzung of the store in the shape a parsed report has (A4 slice 5).

The Dossier's cards and rows are laid out from a report: Tagesordnungspunkte with
their Reden, Beiträge and Drucksachen. ``sitting`` gives them that shape from the
store, with the fields a page reads and nothing else, so what the page shows is what
the release holds. Corrections, tags and which debate a Drucksache belongs to were
settled when the store was written and are not worked out again here.

The Reden and Beiträge come through ``reden``. The wording of a sitting is large,
so read one sitting at a time.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Mapping

import reden


def sitting(conn: sqlite3.Connection, protocol_id: str) -> dict[str, Any]:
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
    for row in _rows(conn, f"SELECT x.* FROM agenda_item_politikfelder x {of_item} ORDER BY x.agenda_item_id, x.rank", protocol_id):
        items[row["agenda_item_id"]]["politikfelder"].append(row["politikfeld"])
    for row in _rows(conn, "SELECT x.agenda_item_id, x.source, x.url, d.document_number, d.herausgeber FROM agenda_item_documents x "
                           f"JOIN documents d ON d.id = x.document_id {of_item} ORDER BY x.agenda_item_id, x.rank", protocol_id):
        item = items[row["agenda_item_id"]]
        listed = item["xml_drucksachen"] if row["source"] == "xml" else item["api"]["linked_drucksachen"]
        listed.append({"dokumentnummer": row["document_number"], "herausgeber": row["herausgeber"], "url": row["url"]})
    _add_spoken(conn, protocol_id, items, outside)
    _add_withheld(conn, protocol_id, items, outside)
    return {
        "protocol": {"id": head["id"], "dokumentnummer": head["document_number"], "datum": head["date"], "titel": head["title"],
                     "verteildatum": head["verteildatum"], "pdf_url": head["pdf_url"], "xml_url": head["xml_url"]},
        "validation_summary": {"protocol_cut": _cut(conn, head)},
        "warnings": [row["text"] for row in _rows(conn, "SELECT text FROM protocol_warnings WHERE protocol_id = ? ORDER BY rank", protocol_id)],
        "agenda_items": list(items.values()),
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
        "xml_drucksachen": [], "api": {"linked_drucksachen": []},
        "xml_speakers": [], "xml_contributions": [], "xml_withheld": [], "xml_withheld_contributions": [],
    }


def _add_spoken(conn: sqlite3.Connection, protocol_id: str, items: Mapping[str, dict[str, Any]], outside: dict[str, Any]) -> None:
    wording = reden.wording(conn, protocol_id)
    profiles = dict(conn.execute("SELECT id, profile_url FROM mps WHERE profile_url IS NOT NULL"))

    def speaker(row: reden.Rede | reden.Beitrag) -> dict[str, Any]:
        url = profiles.get(row.mp_id)
        return {"display_name": row.speaker_name, "role": row.speaker_role, "occurrence_id": row.id,
                "abgeordnetenwatch": {"url": url, "label": row.speaker_name} if url else {}}

    for rede in reden.stored(conn, protocol_id):
        items[rede.agenda_item_id]["xml_speakers"].append({
            "rede_id": rede.rede_id, "sequence": rede.sequence, "group": rede.group, "char_count": rede.char_count,
            "source_page": {"page": rede.page, "quadrant": rede.page_quadrant}, "paragraphs": _paragraphs(wording[rede.id]), "speaker": speaker(rede)})
    for beitrag in reden.beitraege(conn, protocol_id):
        holder = outside if beitrag.agenda_item_id is None else items[beitrag.agenda_item_id]
        holder["xml_contributions"].append({
            "kind": beitrag.kind, "rede_id": beitrag.rede_id, "parent_rede_id": beitrag.parent_rede_id, "sequence": beitrag.sequence,
            "source_page": {"page": beitrag.page}, "paragraphs": _paragraphs(wording[beitrag.id]), "speaker": speaker(beitrag)})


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
