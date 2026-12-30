"""One record per Gesetzesvorhaben, for the bill pages and ``data/bills.json``.

Nothing is fetched here. ``collect_bill_pages`` walks the reports of the build and
orders them by legislative procedure (DIP "Vorgang") instead of by sitting, so one
Gesetz has its documents, its Beratungen, who spoke on it and its roll-call votes in
one place. ``render/pages/bills.py`` renders the records."""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Mapping

import derive
import dip_cache
import person_registry as registry
import render_html as pulse_html
import validate_dip_protocol as dip
import vote_links
from features import votes as votes_feature
from render.common import slugify_document_number
from stable_ids import source_index, speech_occurrence_id, speech_rede_id


# Return the first of the given values that is non-empty after stripping.
def first_value(*values: Any) -> str:
    for value in values:
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


# De-duplicate strings while preserving order.
def unique_values(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip() if value is not None else ""
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


# De-duplicate dicts by a tuple of key fields while preserving order. Used to
# collapse the same document / position / vote seen across several sittings.
def unique_records(records: list[dict[str, Any]], keys: tuple[str, ...]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    result: list[dict[str, Any]] = []
    for record in records:
        key = tuple(record.get(k) for k in keys)
        if key not in seen:
            seen.add(key)
            result.append(record)
    return result


# Same-day order of a bill's timeline events, latest step highest. A Drucksache
# dated on the sitting day is filed before the debate it belongs to, the sitting's
# Plenarprotokoll only records the day, a roll-call vote happens inside its
# Beratung, and the Gesetzesbeschluss follows the final Beratung. A kind not
# listed ranks by where the event came from (BILL_EVENT_ORIGIN_RANK), so an
# unfamiliar Vorgangsposition still outranks a Drucksache of the same day.
BILL_STEP_RANK = {
    "Plenarprotokoll": 0,
    "Gesetzentwurf": 10,
    "Antrag": 10,
    "Unterrichtung": 10,
    "Stellungnahme": 12,
    "Entschließungsantrag": 14,
    "Änderungsantrag": 14,
    "Beschlussempfehlung": 16,
    "Beschlussempfehlung und Bericht": 16,
    "Bericht": 16,
    "Namentliche Abstimmung": 25,
    "Feststellung der Tagesordnung": 28,
    "Protokollerklärung/Begleiterklärung zum Vermittlungsverfahren": 29,
    "Beratung": 30,
    "Beratung und Ausschussüberweisung": 30,
    "Plenarberatung": 30,
    "1. Beratung": 30,
    "2. Beratung": 32,
    "3. Beratung": 34,
    "Zurückverweisung an die Ausschüsse": 36,
    "Zurückverweisung an die Ausschüsse in 2./3. Beratung": 36,
    "Gesetzesbeschluss": 40,
}

#: DIP words a Geschäftsordnungsantrag by its aim ("… auf Absetzung von der TO");
#: every one is dealt with before the Beratung it is about.
GESCHAEFTSORDNUNG_RANK = 28

BILL_EVENT_ORIGIN_RANK = {"document": 10, "vote": 25, "position": 30}


# File name for a bill's detail page, e.g. "bill-315678.html".
def bill_slug(bill: dict[str, Any]) -> str:
    identity = first_value(bill.get("vorgang_id"), bill.get("primary_document"), bill.get("title"), "bill")
    return "bill-" + slugify_document_number(identity)


# The Vorgänge on an agenda item that are not Gesetzgebungen, one row each with
# the Drucksachen DIP links to it. Sharing an agenda item is all they have in
# common with a Gesetzgebung there: nothing here says one accompanies another.
def _related_vorgaenge(positions: list[dict[str, Any]], linked_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for position in positions:
        vorgang_id = str(position.get("vorgang_id") or "")
        if not vorgang_id or derive.is_gesetzgebung(position):
            continue
        row = rows.setdefault(
            vorgang_id,
            {
                "vorgang_id": vorgang_id,
                "type": first_value(position.get("vorgangstyp"), "Vorgang"),
                "title": first_value(position.get("titel")),
                "documents": [],
            },
        )
        row["documents"].extend(
            {"dokumentnummer": doc.get("dokumentnummer"), "drucksachetyp": doc.get("drucksachetyp"), "url": doc.get("url")}
            for doc in linked_docs
            if str(doc.get("vorgang_id") or "") == vorgang_id
        )
    for row in rows.values():
        row["documents"] = unique_records(row["documents"], ("dokumentnummer", "url"))
    return list(rows.values())


# Re-index the built dossiers by legislative procedure.
#
# Every Gesetzgebung DIP records in one of the sittings gets a record, whether or
# not a Tagesordnungspunkt lists it.
#
# Input: the dossier entries of this build, the stored votes (read_law_votes) and
# the folder of the staged DIP lists; a caller that needs no vote lists or no
# Drucksachen leaves them out. Output: one normalised bill record per procedure,
# sorted newest activity first, ready for render_bills_index and
# render_bill_detail.
def collect_bill_pages(
    detail_entries: list[dict[str, Any]],
    mp_lookup: dict[str, str] | None = None,
    votes: votes_feature.LinkedVotes = votes_feature.LinkedVotes(),
    dip_bulk_dir: Path | None = None,
) -> list[dict[str, Any]]:
    bills: dict[str, dict[str, Any]] = {}
    speaker_counts: dict[str, dict[str, dict[str, Any]]] = {}
    seen_speeches: dict[str, set[str]] = {}
    item_votes: dict[str, set[str]] = {}
    # Vorgang id of a law -> the votes on an Entschließungsantrag to it.
    entschliessung_votes: dict[str, set[str]] = {}
    # id(event) -> where it came from, for BILL_EVENT_ORIGIN_RANK; kept out of
    # the event itself because bills.json publishes the whole record.
    event_origin: dict[int, str] = {}

    def add_event(bill: dict[str, Any], origin: str, event: dict[str, Any]) -> None:
        bill["events"].append(event)
        event_origin[id(event)] = origin

    def step_rank(event: dict[str, Any]) -> int:
        kind = str(event.get("kind") or "")
        if kind.startswith("Geschäftsordnungsantrag"):
            return GESCHAEFTSORDNUNG_RANK
        rank = BILL_STEP_RANK.get(kind)
        return rank if rank is not None else BILL_EVENT_ORIGIN_RANK[event_origin[id(event)]]

    def bill_record(key: str, vorgang_id: str, title: str, vorgangstyp: str) -> dict[str, Any]:
        return bills.setdefault(
            key,
            {
                "id": key,
                "vorgang_id": vorgang_id,
                "title": title,
                "type": vorgangstyp,
                "primary_document": "",
                "introduced_by": [],
                "latest_date": "",
                "latest_step": "",
                "protocol_refs": [],
                "documents": [],
                "positions": [],
                "related": [],
                "events": [],
                "votes": [],
                "entschliessung_votes": [],
                "other_votes": [],
            },
        )

    def is_drucksache(doc: Mapping[str, Any]) -> bool:
        """Whether a document of a Gesetz is a paper, not the page of the Protokoll a reading stands on."""
        return doc.get("drucksachetyp") != "Plenarprotokoll"

    def add_documents(bill: dict[str, Any], docs: list[dict[str, Any]], fallback_date: str | None, fallback_title: str | None) -> None:
        bill["documents"].extend(docs)
        bill["introduced_by"].extend(origin for doc in docs for origin in (doc.get("urheber") or []))
        if not bill.get("primary_document"):
            bill["primary_document"] = first_value(*(doc.get("dokumentnummer") for doc in docs if is_drucksache(doc)))
        for doc in docs:
            add_event(
                bill,
                "document",
                {
                    "date": first_value(doc.get("datum"), fallback_date),
                    "kind": first_value(doc.get("drucksachetyp"), "Drucksache"),
                    "title": first_value(doc.get("titel"), fallback_title),
                    "source": _document_citation(doc) if doc.get("dokumentnummer") else "",
                    "url": doc.get("url"),
                },
            )

    # Walk every dossier, every agenda item, every DIP position within it.
    for entry in detail_entries:
        report = vote_links.debated_report(entry["report"])
        protocol = report.get("protocol") or {}
        protocol_href = f"../protocols/{entry['page_path'].name}"
        # key -> name and pages of its positions on this sitting's Tagesordnungspunkte.
        item_steps: dict[str, list[tuple[str, tuple[int, int] | None]]] = {}
        dip_positions = {
            str(position.get("id")): position
            for position in (report.get("api_records") or {}).get("vorgangspositionen") or []
            if isinstance(position, dict)
        }
        for position in dip_positions.values():
            if position.get("vorgangstyp") == derive.ENTSCHLIESSUNGSANTRAG:
                for law in derive.entschliessungsantrag_laws(position):
                    entschliessung_votes.setdefault(law, set()).update(votes.of_vorgang.get(str(position.get("vorgang_id")), []))
        items = report.get("agenda_items") or []
        # An interrupted item is one Beratung im Plenum: its later parts add their Reden to the first.
        first_part = {part: parts[0] for parts in derive.resumed_parts((item.get("top_id"), item.get("heading")) for item in items) for part in parts}
        debates: dict[tuple[str, int], dict[str, Any]] = {}
        counted: set[tuple[str, int]] = set()
        # The store's rule for which item a position was debated at (agenda_item_positions).
        for number, (item, positions) in enumerate(zip(items, vote_links.item_positions(items))):
            linked_docs = (item.get("api") or {}).get("linked_drucksachen") or []
            # What else is on this agenda item next to its Gesetzgebungen:
            # Entschließungsanträge, Anträge and the like. DIP has no field for the
            # Gesetzgebung one of them belongs to when an item bundles several
            # procedures (only the title of an Entschließungsantrag names it), so
            # each Gesetzgebung page lists them as the other Vorgänge of the same
            # item, not as its own companions.
            related = _related_vorgaenge(positions, linked_docs)
            # A position is one step of a procedure (first reading, committee
            # report, ...). Collect the documents that belong to this procedure,
            # adding the position's own source document when DIP did not link it.
            for position in positions:
                vorgang_id = str(position.get("vorgang_id") or "")
                position_docs = [doc for doc in linked_docs if str(doc.get("vorgang_id") or "") == vorgang_id]
                source = position.get("source") or {}
                if source.get("dokumentnummer") and not any(
                    doc.get("dokumentnummer") == source.get("dokumentnummer") for doc in position_docs
                ):
                    position_docs.append(
                        {
                            "vorgang_id": vorgang_id,
                            "vorgangsposition_id": position.get("id"),
                            "vorgangsposition": position.get("vorgangsposition"),
                            "titel": position.get("titel"),
                            "dokumentnummer": source.get("dokumentnummer"),
                            "drucksachetyp": position.get("dokumentart") or position.get("vorgangsposition"),
                            "datum": protocol.get("datum"),
                            "url": source.get("pdf_url"),
                            "urheber": [],
                        }
                    )
                # Skip anything that is not a Gesetzgebung.
                if not derive.is_gesetzgebung(position):
                    continue

                # Identity for the bill: the DIP Vorgang id when present, else a
                # document number, else the title. Records for the same key
                # collected across several sittings are merged into one bill.
                fallback_key = first_value(
                    vorgang_id,
                    *(doc.get("dokumentnummer") for doc in position_docs),
                    position.get("titel"),
                )
                key = f"vorgang:{fallback_key}"
                bill = bill_record(
                    key,
                    vorgang_id,
                    first_value(position.get("titel"), item.get("heading"), "Unbenannter Vorgang"),
                    first_value(position.get("vorgangstyp"), "Gesetzgebung"),
                )
                bill["related"].extend(row for row in related if row["vorgang_id"] != vorgang_id)
                bill["title"] = first_value(bill.get("title"), position.get("titel"), item.get("heading"))
                bill["type"] = first_value(position.get("vorgangstyp"), bill.get("type"))
                bill["positions"].append(position)
                raw_position = dip_positions.get(str(position.get("id")), {})
                item_steps.setdefault(key, []).append((str(position.get("vorgangsposition") or ""), _page_span(raw_position)))

                # A "Plenarstelle": where in which sitting this bill was debated.
                # href points at the agenda-item anchor inside the dossier page.
                ref = debates.get((key, first_part[number]))
                if ref is None:
                    ref = debates[key, first_part[number]] = {
                        "protocol_number": protocol.get("dokumentnummer"),
                        "protocol_date": protocol.get("datum"),
                        "protocol_title": protocol.get("titel"),
                        "top_id": item.get("top_id"),
                        "heading": item.get("heading"),
                        "href": f"{protocol_href}#top-{source_index(item.get('index'))}",
                        "speech_count": 0,
                    }
                    bill["protocol_refs"].append(ref)
                if (key, number) not in counted:
                    counted.add((key, number))
                    ref["speech_count"] += item.get("xml_speech_count") or 0
                # Timeline entries ("Verlauf" on the detail page): one per linked
                # document, plus one for the plenary debate itself.
                add_documents(bill, position_docs, protocol.get("datum"), position.get("titel"))
                add_event(
                    bill,
                    "position",
                    {
                        "date": protocol.get("datum"),
                        "kind": first_value(position.get("vorgangsposition"), "Plenarberatung"),
                        "title": first_value(position.get("titel"), item.get("heading")),
                        "source": f"BT-PlPr. {protocol.get('dokumentnummer')} · {' '.join(str(ref['top_id']).split())}",
                        "url": ref["href"],
                        "details": position_details(raw_position),
                    }
                )

                # The item's roll-call votes; which of them are on this bill is
                # decided below, from the store's vote_proceedings.
                item_votes.setdefault(key, set()).update(
                    votes.of_item.get((str(protocol.get("id")), source_index(item.get("index"))), [])
                )

                # Tally who spoke about this bill and how much, keyed by the
                # person the store bound the speech to, else by name+party (two
                # namesakes of one party would otherwise share one row and one
                # link). External ids are kept so the detail page can link
                # the speaker to their Abgeordnete profile.
                speaker_bucket = speaker_counts.setdefault(key, {})
                for sequence, speech in enumerate(item.get("xml_speakers") or [], start=1):
                    # The carried source position (rule 8); a hand-built report may lack it.
                    # The reviewed speaker, as on the protocol page: a shared
                    # Redner-ID's occurrences are tallied under their own person.
                    rede_id = speech_rede_id(protocol.get("id"), source_index(item.get("index")), speech.get("sequence") or sequence, speech.get("rede_id"))
                    speech_href = f"{protocol_href}#{pulse_html.speech_anchor(item, speech, sequence - 1)}"
                    # Several DIP positions can repeat the same bill's agenda item.
                    seen = seen_speeches.setdefault(key, set())
                    if speech_href in seen:
                        continue
                    seen.add(speech_href)
                    speaker = registry.corrected_speaker(speech.get("speaker") or {}, protocol.get("id"), rede_id)
                    name = derive.speaker_display_name(speaker)
                    party = pulse_html.speaker_party(speaker, protocol)
                    occurrence_id = speech_occurrence_id(protocol.get("id"), rede_id)
                    person_id = (mp_lookup or {}).get(occurrence_id)
                    speaker_key = f"person:{person_id}" if person_id else f"{name}|{party}"
                    entry_count = speaker_bucket.setdefault(
                        speaker_key,
                        {"name": name, "party": party, "speech_count": 0, "char_count": 0, "speeches": []},
                    )
                    entry_count["occurrence_id"] = occurrence_id
                    entry_count["speech_count"] += 1
                    entry_count["speeches"].append({
                        "href": speech_href,
                        "protocol_number": protocol.get("dokumentnummer"),
                        "protocol_date": protocol.get("datum"),
                        "source_page": speech.get("source_page"),
                    })
                    entry_count["char_count"] += int(speech.get("char_count") or 0)
                    # Keep the speaker's external ids so the bill page can link to
                    # their Abgeordnete profile.
                    profile = speaker.get("abgeordnetenwatch") or {}
                    if profile.get("id") and not entry_count.get("aw_id"):
                        entry_count["aw_id"] = profile.get("id")
                        entry_count["aw_match"] = profile.get("match")
                    if speaker.get("xml_redner_id") and not entry_count.get("xml_redner_id"):
                        entry_count["xml_redner_id"] = speaker.get("xml_redner_id")

        # The readings DIP records in this sitting that no Tagesordnungspunkt lists.
        # ``dip.spoken_readings`` finds no stored Rede for one, so none is counted. A Nachtrag
        # carries the name of the step it adds to and follows it.
        unassigned: dict[str, list[dict[str, Any]]] = {}
        for position in dip.law_positions_without_item(report):
            unassigned.setdefault(f"vorgang:{position['vorgang_id']}", []).append(position)
        for key, positions in unassigned.items():
            positions.sort(key=lambda position: bool(position.get("nachtrag")))
            bill = bill_record(key, str(positions[0]["vorgang_id"]), first_value(positions[0].get("titel"), "Unbenannter Vorgang"), "Gesetzgebung")
            for position in positions:
                bill["positions"].append(dip.compact_position(position))
                pages = _printed_pages([position])
                add_event(
                    bill,
                    "position",
                    {
                        "date": protocol.get("datum"),
                        "kind": first_value(position.get("vorgangsposition"), "Plenarberatung"),
                        "title": first_value(position.get("titel")),
                        "source": f"BT-PlPr. {protocol.get('dokumentnummer')}{f', {pages}' if pages else ''}",
                        "url": (position.get("fundstelle") or {}).get("pdf_url"),
                        "details": position_details(position),
                    },
                )
            readings = [position for position in positions if _is_separate_reading(position, item_steps.get(key, []))]
            if readings:
                bill["protocol_refs"].append({
                    "protocol_number": protocol.get("dokumentnummer"),
                    "protocol_date": protocol.get("datum"),
                    "protocol_title": protocol.get("titel"),
                    "top_id": None,
                    "heading": None,
                    "href": protocol_href,
                    "speech_count": None,
                    "without_item": True,
                    "steps": unique_values([position.get("vorgangsposition") for position in readings]),
                    "pages": _printed_pages(readings),
                })

    # A law on no Tagesordnungspunkt, or on one only by its paper (``paper_links``), has
    # no linked Drucksachen; the staged DIP lists hold them by Vorgang.
    undocumented = {bill["vorgang_id"]: bill for bill in bills.values() if bill["vorgang_id"] and not any(map(is_drucksache, bill["documents"]))}
    if undocumented and dip_bulk_dir is not None:
        for vorgang_id, docs in dip_cache.bulk_vorgang_drucksachen(dip_bulk_dir, undocumented).items():
            add_documents(undocumented[vorgang_id], docs, None, undocumented[vorgang_id]["title"])
        unnamed = sum(not any(map(is_drucksache, bill["documents"])) for bill in undocumented.values())
        if unnamed:
            print(f"warning: [bills] {unnamed} Gesetzesvorhaben have no Drucksachen, because the lists in {dip_bulk_dir} do not name them. "
                  "Fix: run scripts/prefetch_dip_bulk.py --drucksachen for their Wahlperiode, or accept the empty lists", file=sys.stderr)

    # Second pass: de-duplicate the accumulated lists, sort the timeline, and
    # derive the "latest step / latest date" shown on the index cards.
    for key, bill in bills.items():
        bill["documents"] = unique_records(bill["documents"], ("vorgang_id", "dokumentnummer", "url"))
        bill["positions"] = unique_records(bill["positions"], ("id", "vorgang_id", "vorgangsposition"))
        bill["related"] = unique_records(bill["related"], ("vorgang_id",))
        bill["protocol_refs"] = unique_records(bill["protocol_refs"], ("protocol_number", "top_id", "heading"))
        # No Tagesordnungspunkt of a stored sitting lists it: that does not say that nobody spoke on it.
        bill["without_item"] = all(ref.get("without_item") for ref in bill["protocol_refs"])
        # A vote is on this bill when the store links it to its Vorgang, wherever
        # it was called; the votes on an Entschließungsantrag to it and the other
        # votes of its agenda items are listed apart.
        own = set(votes.of_vorgang.get(bill["vorgang_id"], []))
        beside = entschliessung_votes.get(bill["vorgang_id"], set()) - own
        bill["votes"] = law_vote_rows(votes, own)
        bill["entschliessung_votes"] = law_vote_rows(votes, beside)
        bill["other_votes"] = law_vote_rows(votes, item_votes.get(key, set()) - own - beside)
        for vote in bill["votes"]:
            add_event(
                bill,
                "vote",
                {
                    "date": vote["date"],
                    "kind": "Namentliche Abstimmung",
                    "title": vote["title"],
                    "source": f"BT-PlPr. {vote['protocol_number']}" if vote["protocol_number"] else "",
                    "url": vote["href"],
                    "vote_id": vote["id"],
                },
            )
        bill["introduced_by"] = unique_values(bill["introduced_by"])
        bill["slug"] = bill_slug(bill)
        bill["speakers"] = sorted(
            speaker_counts.get(key, {}).values(),
            key=lambda speaker: (int(speaker.get("speech_count") or 0), int(speaker.get("char_count") or 0)),
            reverse=True,
        )
        for speaker in bill["speakers"]:
            speaker["speeches"].sort(key=lambda ref: str(ref.get("protocol_date") or ""), reverse=True)
        # Two votes of one day can share a title (an Änderungsantrag, the law), and
        # the Einzelpläne of a Haushaltsgesetz are steps of one name on one TOP.
        bill["events"] = unique_records(bill["events"], ("date", "kind", "title", "source", "vote_id", "details"))
        # On a date tie the procedurally later step leads (BILL_STEP_RANK); the
        # stable sort keeps insertion order among equal ranks.
        bill["events"].sort(key=lambda event: (str(event.get("date") or ""), step_rank(event)), reverse=True)
        latest = bill["events"][0] if bill["events"] else {}
        bill["latest_date"] = first_value(latest.get("date"), *(ref.get("protocol_date") for ref in bill["protocol_refs"]))
        bill["latest_step"] = first_value(latest.get("kind"), "Erfasst")

    # Published order: newest first, then title A-Z, then id. The overview
    # script's default sort breaks date ties by this rank (data-rank), so the
    # list does not reshuffle when the script runs.
    by_title = sorted(bills.values(), key=lambda bill: (_title_sort_key(bill.get("title")), str(bill.get("id") or "")))
    return sorted(by_title, key=lambda bill: str(bill.get("latest_date") or ""), reverse=True)


def _page_span(position: Mapping[str, Any]) -> tuple[int, int] | None:
    """First and last page of a raw Vorgangsposition, None when DIP gives none."""
    source = position.get("fundstelle") or {}
    try:
        return int(source["anfangsseite"]), int(source["endseite"])
    except (KeyError, TypeError, ValueError):
        return None


def _printed_pages(positions: list[dict[str, Any]]) -> str:
    """"S. 27594A–27602D" for raw positions of one sitting, overlapping page ranges
    joined, the others listed; "" when DIP gives no page."""
    ranges: list[list[tuple[int, str]]] = []
    for position in sorted((p for p in positions if _page_span(p)), key=lambda p: (_page_span(p), str(p["fundstelle"].get("anfangsquadrant") or ""))):
        source = position["fundstelle"]
        start, end = _page_span(position)
        first, last = (start, str(source.get("anfangsquadrant") or "")), (end, str(source.get("endquadrant") or ""))
        if ranges and first[0] <= ranges[-1][1][0]:
            ranges[-1][1] = max(ranges[-1][1], last)
        else:
            ranges.append([first, last])
    labels = [f"{first[0]}{first[1]}" + (f"–{last[0]}{last[1]}" if last != first else "") for first, last in ranges]
    return f"S. {', '.join(labels)}" if labels else ""


def _is_separate_reading(position: Mapping[str, Any], item_steps: list[tuple[str, tuple[int, int] | None]]) -> bool:
    """Whether a raw position no Tagesordnungspunkt lists is a Beratung of its own:
    not a referral, a Geschäftsordnungsantrag or a Nachtrag, and not a step printed
    where this law already stands on a Tagesordnungspunkt of the sitting
    (``item_steps``: name and pages of its positions there). A 3. Beratung follows
    the 2. under the same item: DIP puts it on that item's last page, or pages later
    where a roll call was counted first. Only a Haushaltsgesetz, whose 2. Beratung
    goes by Einzelplan, has an item of its own for the 3."""
    step = str(position.get("vorgangsposition") or "")
    if position.get("nachtrag") or not re.match(r"\d\.|Beratung", step):
        return False
    names = [name for name, _span in item_steps]
    if step.startswith("3.") and any(name.startswith("2.") for name in names) and not any("Einzelpl" in name for name in names):
        return False
    pages = _page_span(position)
    return pages is None or not any(span and span[0] <= pages[0] <= span[1] for _name, span in item_steps)


def _is_record(value: Any) -> bool:
    return isinstance(value, dict)


def position_details(position: Mapping[str, Any]) -> tuple[str, ...]:
    """What DIP records about one step of a Vorgang besides its name and page, one
    line each: every decision, the committees of an Überweisung, and DIP's note.
    ``position`` is the raw Vorgangsposition; the store keeps none of the three."""
    lines = [f"In DIP als {label} geführt" for field, label in (("nachtrag", "Nachtrag"), ("fortsetzung", "Fortsetzung")) if position.get(field)]
    for decision in filter(_is_record, position.get("beschlussfassung") or []):
        # DIP puts some notes in brackets of its own: "(zu Artikel 125c GG)".
        note = str(decision.get("abstimm_ergebnis_bemerkung") or "").strip()
        note = re.sub(r"^\(([^()]*)\)$", r"\1", note)
        text = ", ".join(str(part) for part in (decision.get("beschlusstenor"), decision.get("abstimmungsart"), decision.get("mehrheit"), note) if part)
        if decision.get("dokumentnummer"):
            text += f" ({decision['dokumentnummer']})"
        if decision.get("seite"):
            text += f", S. {decision['seite']}"
        lines.append(f"Beschluss laut DIP: {text}")
    committees = []
    for referral in filter(_is_record, position.get("ueberweisung") or []):
        marks = ", ".join(part for part in ("federführend" if referral.get("federfuehrung") else "", str(referral.get("ueberweisungsart") or "")) if part)
        committees.append(f"{referral.get('ausschuss') or 'Ausschuss nicht erfasst'}{f' ({marks})' if marks else ''}")
    if committees:
        lines.append(f"Ausschüsse laut DIP: {'; '.join(committees)}")
    note = " ".join(str(position.get("abstract") or "").split())
    if note:
        lines.append(f"Vermerk in DIP: {note}")
    return tuple(lines)


def law_vote_rows(votes: votes_feature.LinkedVotes, vote_ids: Iterable[str]) -> list[dict[str, Any]]:
    """The stored votes ``vote_ids`` with the link to their panel, newest first."""
    rows = [{**votes.votes[vote_id], "href": votes_feature.vote_panel_href(votes.votes[vote_id], votes.votes[vote_id]["protocol_number"])}
            for vote_id in vote_ids]
    return sorted(rows, key=lambda vote: (vote["date"] or "", votes_feature.vote_id_sort_key(vote["id"])), reverse=True)


def _title_sort_key(title: Any) -> list[Any]:
    """Approximates Intl.Collator('de', {sensitivity: 'base', numeric: true})."""
    text = "".join(ch for ch in unicodedata.normalize("NFD", str(title or "")) if not unicodedata.combining(ch)).casefold()
    # Digit runs compare by length then digits: numeric order without int(), which
    # refuses very long runs.
    return [(0, len(part.lstrip("0")), part.lstrip("0")) if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", text) if part]


def _document_citation(doc: dict[str, Any]) -> str:
    number = str(doc.get("dokumentnummer") or "").strip()
    kind = str(doc.get("drucksachetyp") or doc.get("dokumentart") or "")
    protocol = "plenarprotokoll" in kind.lower() or bool(re.match(r"PlPr\.?\s", number, re.I))
    if protocol:
        number = re.sub(r"^PlPr\.?\s+", "", number, flags=re.I)
    chamber = pulse_html.document_chamber(doc)
    if chamber:
        return f"{chamber}-{'PlPr.' if protocol else 'Drs.'} {number}"
    return f"{'Plenarprotokoll' if protocol else 'Drucksache'} {number} (Kammer nicht erfasst)"
