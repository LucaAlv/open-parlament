"""Places a reading on the Tagesordnungspunkt that prints its Drucksache.

DIP names no Tagesordnungspunkt for a Vorgangsposition. ``validate_dip_protocol`` finds it
by shared pages and by the Reden DIP links to it (``spoken_readings``), which leaves
mostly two kinds of reading on none: the third reading, which DIP books on the page after the last
Rede, and a reading nobody spoke to, whose item has no pages. Both items print the paper the
reading is about. Where the pages do decide, the only item that prints a motion's own paper
is that item for 6,133 of 6,138 positions, and the other five are budget debates (813
sittings, 2026-12-28).

The links are marked ``by_paper``. Votes and Politikfelder pass over them: they read the
printed numbers themselves.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import derive
import dip_cache
import validate_dip_protocol as dip

#: Vorgangstyp -> the drucksachetyp of the paper that is the motion or the bill itself.
OWN_PAPER = {"Antrag": "Antrag", derive.ENTSCHLIESSUNGSANTRAG: "Entschließungsantrag", "Gesetzgebung": "Gesetzentwurf"}

#: How many pages after the item's last Rede a reading may begin. Two hold the votes at the
#: end of a debate. Further on stand the papers of a collective item: 19/236 prints 265
#: under an item with one Rede.
PAGES_AFTER_REDEN = 2


def _is_reading(position: Mapping[str, Any]) -> bool:
    """A Beratung of a motion or bill, or the referral that stands in for its first one; not a
    motion on the agenda, nor a referral changed later, whose item prints another paper, nor
    the decision on an Einzelplan: DIP's note names it, the paper only the whole budget."""
    step = str(position.get("vorgangsposition") or "")
    return position.get("vorgangstyp") in OWN_PAPER and (
        step == "Ausschussüberweisung" or "Beratung" in step and not step.startswith("Geschäftsordnungsantrag")
    ) and not dip.noted_budget_debates(position)


def _readings(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [position for position in (report.get("api_records") or {}).get("vorgangspositionen") or []
            if isinstance(position, dict) and position.get("id") and position.get("vorgang_id") and _is_reading(position)]


def own_papers(reports: Iterable[Mapping[str, Any]], bulk_dir: Path | None, vorgang_cache: Mapping[str, Any] | None) -> dict[str, set[str]]:
    """The numbers of the own paper of every Vorgang with a reading in ``reports``: from
    the DIP lists staged in ``bulk_dir``, and for a Vorgang they do not name, every
    number the Vorgang cache resolved to it."""
    kinds = {str(position["vorgang_id"]): OWN_PAPER[position["vorgangstyp"]] for report in reports for position in _readings(report)}
    listed = dip_cache.bulk_vorgang_drucksachen(bulk_dir, kinds) if bulk_dir is not None else {}
    papers: dict[str, set[str]] = {}
    for vorgang_id, drucksachen in listed.items():
        for drucksache in drucksachen:
            if drucksache.get("herausgeber") == "BT" and drucksache.get("drucksachetyp") == kinds[vorgang_id]:
                papers.setdefault(vorgang_id, set()).add(derive.canonical_document_number(drucksache.get("dokumentnummer")))
    for number, vorgang_ids in ((vorgang_cache or {}).get("dokumentnummern") or {}).items():
        for vorgang_id in map(str, vorgang_ids or ()):
            if vorgang_id in kinds and vorgang_id not in listed:
                papers.setdefault(vorgang_id, set()).add(number)
    return papers


def _follows(item: Mapping[str, Any], position: dict[str, Any]) -> bool:
    """Whether the reading can be the item's without counting a Rede for a Vorgang it was not
    about: the item has none, or the reading touches their pages or begins right after them."""
    if not item.get("xml_speech_count"):
        return True
    reden, pages = dip.page_span(item.get("page_range")), dip.position_pages(position)
    return reden is not None and pages is not None and reden[0] <= pages[1] and pages[0] <= reden[1] + PAGES_AFTER_REDEN


def _debated_vorgaenge(item: dict[str, Any], activities: Iterable[Mapping[str, Any]]) -> set[str] | None:
    """The Vorgänge DIP names for the Reden of the item; None where it names none, or cut a
    Rede's list (after four), so that another Vorgang may have been debated too."""
    reden, vorgaenge = dip.stored_reden(item), set()
    for activity in activities:
        if dip.rede_place(activity) in reden:
            steps = activity.get("vorgangsbezug") or []
            if activity.get("vorgangsbezug_anzahl") not in (None, len(steps)):
                return None
            vorgaenge |= {str(step.get("id")) for step in steps}
    return vorgaenge or None


def place(report: Mapping[str, Any], papers: Mapping[str, set[str]]) -> int:
    """Put every reading of ``report`` that is on no item under the only one that prints its
    own paper (``papers``, from ``own_papers``), where ``_follows`` allows it, unless the
    speakers DIP names for it spoke at another item and none of them here, or DIP names the
    item's Reden for other Vorgänge only. Drops what an earlier run placed first, so the result
    depends on the records alone. Returns the count."""
    items = report.get("agenda_items") or []
    for item in items:
        api = item.get("api") or {}
        if any(position.get("by_paper") for position in api.get("positions") or []):
            api["positions"] = [position for position in api["positions"] if not position.get("by_paper")]
    # A debate on the agenda does not take a reading from the item it belongs to (21/109).
    held = {str(position.get("id")) for item in items for position in derive.positions_on_the_matter(item)}
    printed = [{derive.canonical_document_number(doc.get("dokumentnummer")) for doc in derive.xml_drucksachen(item)} for item in items]
    readings = _readings(report)
    activities = (report.get("api_records") or {}).get("aktivitaeten") or []
    named = dip.named_steps(activities)
    spoken = [{position["id"] for position in dip.spoken_positions(item, readings, named)} for item in items]
    about = [_debated_vorgaenge(item, activities) for item in items]
    count = 0
    for position in readings:
        own = papers.get(str(position["vorgang_id"])) or set()
        prints = [index for index, numbers in enumerate(printed) if own & numbers]
        if str(position["id"]) in held or len(prints) != 1 or not _follows(items[prints[0]], position):
            continue
        # The Reden DIP names for it outweigh the paper: 18/89 prints the one on the Institut für Menschenrechte
        # under the debate before.
        debated = {index for index, ids in enumerate(spoken) if position["id"] in ids}
        if debated and prints[0] not in debated:
            continue
        # 20/188 prints a Passgesetz on an item whose Reden were on a supervisory board and a petition.
        others = about[prints[0]]
        if not debated and others is not None and str(position["vorgang_id"]) not in others:
            continue
        items[prints[0]].setdefault("api", dip.no_api_fields())["positions"].append({**dip.compact_position(position), "by_paper": True})
        count += 1
    return count
