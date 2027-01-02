"""One record per Gesetzesvorhaben, read from the store, for the bill pages and
``data/bills.json``. ``collect_bill_pages`` orders what the sittings hold by
legislative procedure (DIP "Vorgang"), so one Gesetz has its Drucksachen, its
Beratungen, who spoke on it and its roll-call votes in one place.
``render/pages/bills.py`` renders the records."""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import unicodedata
from collections import defaultdict
from typing import Any, Iterable, Iterator, Mapping, NamedTuple

import derive
import reden
import render_html as pulse_html
from features import votes as votes_feature
from render.common import bill_slug, dossier_path, first_value
from stable_ids import document_sort_key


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
# dated on the sitting day is filed before the debate it belongs to, a roll-call
# vote happens inside its Beratung, and the Gesetzesbeschluss follows the final
# Beratung. A kind not listed ranks by where the event came from (BILL_EVENT_ORIGIN_RANK), so an
# unfamiliar Vorgangsposition still outranks a Drucksache of the same day.
BILL_STEP_RANK = {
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
    # The Bundesrat's, on the papers of the same day.
    "Beschluss": 18,
}

#: DIP words a Geschäftsordnungsantrag by its aim ("… auf Absetzung von der TO");
#: every one is dealt with before the Beratung it is about.
GESCHAEFTSORDNUNG_RANK = 28

BILL_EVENT_ORIGIN_RANK = {"document": 10, "vote": 25, "position": 30}


def bill_slugs(conn: sqlite3.Connection) -> set[str]:
    """The slugs of ``collect_bill_pages``, without its records."""
    return {bill_slug(row["vorgang_id"])
            for row in _rows(conn, "SELECT DISTINCT proceeding_id AS vorgang_id, proceeding_type AS vorgangstyp FROM proceeding_positions WHERE proceeding_id IS NOT NULL")
            if derive.is_gesetzgebung(row)}


_POSITIONS = """
SELECT pp.id, pp.proceeding_id AS vorgang_id, pp.proceeding_type AS vorgangstyp, pp.position_type AS vorgangsposition, pp.title AS titel,
       pp.document_kind, pp.document_number, pp.page_start, pp.page_start_quadrant, pp.page_end, pp.page_end_quadrant, pp.pdf_url,
       pp.mitberaten_json, pp.abstract, pp.is_supplement, pp.is_continuation, pp.protocol_id
FROM proceeding_positions pp ORDER BY pp.id"""


def _rows(conn: sqlite3.Connection, query: str) -> list[dict[str, Any]]:
    cursor = conn.execute(query)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


def _grouped(rows: Iterable[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return groups


def collect_bill_pages(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """One record per Gesetzgebung DIP records in a stored sitting, whether or not a
    Tagesordnungspunkt lists it, newest activity first."""
    votes = votes_feature.linked_votes(conn)
    protocols = {row["id"]: row for row in _rows(conn, "SELECT id, document_number, date, title FROM protocols")}
    items = {row["id"]: row for row in _rows(conn, "SELECT id, protocol_id, item_index, top_id, heading FROM agenda_items ORDER BY protocol_id, item_index")}
    # An interrupted item is one Beratung im Plenum: its later parts add their Reden to the first.
    first_part: dict[str, str] = {}
    for blocks in _grouped(items.values(), "protocol_id").values():
        for parts in derive.resumed_parts((block["top_id"], block["heading"]) for block in blocks):
            first_part.update((blocks[part]["id"], blocks[parts[0]]["id"]) for part in parts)
    positions = {row["id"]: row for row in _rows(conn, _POSITIONS)}
    decisions = _grouped(_rows(conn, "SELECT * FROM position_decisions ORDER BY proceeding_position_id, rank"), "proceeding_position_id")
    referrals = _grouped(_rows(conn, "SELECT * FROM position_referrals ORDER BY proceeding_position_id, rank"), "proceeding_position_id")
    links = _rows(conn, "SELECT agenda_item_id, proceeding_position_id, rank FROM agenda_item_positions ORDER BY agenda_item_id, rank")
    on_item = _grouped(links, "agenda_item_id")
    items_of = _grouped(links, "proceeding_position_id")
    speeches: dict[str, list[reden.Rede]] = defaultdict(list)
    for speech in reden.stored(conn):
        speeches[speech.agenda_item_id].append(speech)
    documents = {row["id"]: row for row in _rows(conn, "SELECT id, herausgeber, document_number, document_type, date, url, origin_json FROM documents")}
    papers = _grouped(_rows(conn, "SELECT proceeding_id, document_id FROM proceeding_documents"), "proceeding_id")
    printed: dict[str, set[str]] = defaultdict(set)
    for item_id, document_id in conn.execute("SELECT agenda_item_id, document_id FROM agenda_item_documents WHERE source = 'api'"):
        printed[item_id].add(document_id)
    entschliessung_votes: dict[str, set[str]] = defaultdict(set)
    for position in positions.values():
        if position["vorgangstyp"] == derive.ENTSCHLIESSUNGSANTRAG and position["vorgang_id"] in votes.of_vorgang:
            for law in derive.entschliessungsantrag_laws({**position, "mitberaten": json.loads(position["mitberaten_json"])}):
                entschliessung_votes[law].update(votes.of_vorgang[position["vorgang_id"]])

    def related(item_id: str, vorgang_id: str) -> Iterator[dict[str, Any]]:
        """What else is on an item: sharing it is all these Vorgänge have in common with the
        Gesetz, for DIP has no field that says one accompanies another."""
        for link in on_item[item_id]:
            other = positions[link["proceeding_position_id"]]
            if other["vorgang_id"] and other["vorgang_id"] != vorgang_id and not derive.is_gesetzgebung(other):
                numbers = [documents[row["document_id"]]["document_number"] for row in papers.get(other["vorgang_id"], ()) if row["document_id"] in printed[item_id]]
                yield {"vorgang_id": other["vorgang_id"], "type": other["vorgangstyp"] or "Vorgang", "title": other["titel"] or "",
                       "documents": sorted(numbers, key=document_sort_key)}

    def sitting_order(position: Mapping[str, Any]) -> tuple[Any, ...]:
        protocol = protocols[position["protocol_id"]]
        return protocol["date"] or "", document_sort_key(protocol["document_number"])

    # A position DIP sends without its Vorgang has no id to make a page of.
    laws = _grouped((position for position in positions.values() if position["vorgang_id"] and derive.is_gesetzgebung(position)), "vorgang_id")
    titles = dict(conn.execute("SELECT id, title FROM proceedings"))
    bills = []
    for vorgang_id, steps in laws.items():
        # Newest sitting first; within one in the order of its items and of DIP's list for each,
        # then the steps no item lists, in the order of the printed pages.
        steps.sort(key=lambda step: min(((items[link["agenda_item_id"]]["item_index"], link["rank"]) for link in items_of.get(step["id"], ())),
                                        default=(sys.maxsize, (_page_span(step) or (sys.maxsize,))[0])))
        steps.sort(key=sitting_order, reverse=True)
        bill = _bill(vorgang_id, titles[vorgang_id] or "Unbenannter Vorgang")
        events: list[tuple[int, dict[str, Any]]] = []

        def add_event(origin: str, **event: Any) -> None:
            events.append((_step_rank(event["kind"], origin), event))

        for paper in sorted((documents[row["document_id"]] for row in papers.get(vorgang_id, ())),
                            key=lambda paper: (paper["date"] or "", document_sort_key(paper["document_number"]))):
            document = {"dokumentnummer": paper["document_number"], "herausgeber": paper["herausgeber"], "drucksachetyp": paper["document_type"],
                        "datum": paper["date"], "url": paper["url"] or None, "urheber": json.loads(paper["origin_json"])}
            bill["documents"].append(document)
            # Without the title: a paper on several Vorgänge has the title of one of them.
            add_event("document", date=paper["date"], kind=paper["document_type"] or "Drucksache", title="", source=_document_citation(document), url=document["url"])

        debates: dict[str, dict[str, Any]] = {}
        seen_items: list[str] = []
        by_sitting = _grouped(steps, "protocol_id")
        for protocol_id, sitting_steps in by_sitting.items():
            protocol = protocols[protocol_id]
            page = f"../{dossier_path(protocol['document_number'])}"
            citation = f"BT-PlPr. {protocol['document_number']}"
            printed_steps: list[tuple[str, tuple[int, int] | None]] = []
            # Step and title -> what DIP gives under them on this day, in order.
            held: dict[tuple[str, str], list[StepPart]] = defaultdict(list)
            unassigned = []
            for step in sitting_steps:
                kind = step["vorgangsposition"] or "Plenarberatung"
                details = position_details(step, decisions.get(step["id"], ()), referrals.get(step["id"], ()))
                its_items = sorted((link["agenda_item_id"] for link in items_of.get(step["id"], ())), key=lambda item_id: items[item_id]["item_index"])
                if not its_items:
                    unassigned.append((step, kind, details))
                    continue
                printed_steps.append((step["vorgangsposition"] or "", _page_span(step)))
                # The step's own document is the Protokoll it is printed in.
                printed_in = step["document_kind"] or "Plenarprotokoll"
                bill["documents"].append({"dokumentnummer": step["document_number"], "drucksachetyp": printed_in, "datum": protocol["date"],
                                          "url": step["pdf_url"], "urheber": []})
                places: dict[str, Place] = {}
                for item_id in its_items:
                    item, first = items[item_id], items[first_part[item_id]]
                    if first["id"] not in debates:
                        debates[first["id"]] = {
                            "protocol_number": protocol["document_number"], "protocol_date": protocol["date"], "protocol_title": protocol["title"],
                            "top_id": first["top_id"], "heading": first["heading"], "href": f"{page}#top-{first['item_index']}", "speech_count": 0}
                        bill["protocol_refs"].append(debates[first["id"]])
                    if item_id not in seen_items:
                        seen_items.append(item_id)
                        debates[first["id"]]["speech_count"] += len(speeches.get(item_id, ()))
                        bill["related"].extend(related(item_id, vorgang_id))
                    places[first["id"]] = Place(" ".join(str(first["top_id"]).split()), debates[first["id"]]["href"])
                held[kind, step["titel"] or ""].append(StepPart(tuple(places.values()), details))
            # A Nachtrag carries the name of the step it adds to and follows it.
            unassigned.sort(key=lambda row: bool(row[0]["is_supplement"]))
            for step, kind, details in unassigned:
                pages = _printed_pages([step])
                held[kind, step["titel"] or ""].append(StepPart((Place(pages, step["pdf_url"]),) if pages else (), details))
            for (kind, title), parts in held.items():
                add_event("position", date=protocol["date"], kind=kind, title=title, **_step_source(citation, page, parts))
            readings = [step for step, _kind, _details in unassigned if _is_separate_reading(step, printed_steps)]
            if readings:
                bill["protocol_refs"].append({
                    "protocol_number": protocol["document_number"], "protocol_date": protocol["date"], "protocol_title": protocol["title"],
                    "top_id": None, "heading": None, "href": page, "speech_count": None, "without_item": True,
                    "steps": unique_values([step["vorgangsposition"] for step in readings]), "pages": _printed_pages(readings)})

        # No Tagesordnungspunkt of a stored sitting lists it: that does not say that nobody spoke on it.
        bill["without_item"] = not seen_items
        bill["primary_document"] = first_value(*(doc["dokumentnummer"] for doc in bill["documents"] if doc["drucksachetyp"] != "Plenarprotokoll"))
        bill["documents"] = unique_records(bill["documents"], ("dokumentnummer", "url"))
        bill["related"] = unique_records(bill["related"], ("vorgang_id",))
        bill["speakers"] = _speakers(seen_items, items, protocols, speeches)
        # A vote is on this Gesetz when the store links it to its Vorgang, wherever it was called; the votes
        # on an Entschließungsantrag to it and the other votes of its agenda items are listed apart.
        own = set(votes.of_vorgang.get(vorgang_id, ()))
        beside = entschliessung_votes.get(vorgang_id, set()) - own
        near = {vote for item_id in seen_items for vote in votes.of_item.get((items[item_id]["protocol_id"], items[item_id]["item_index"]), ())}
        bill["votes"], bill["entschliessung_votes"], bill["other_votes"] = (law_vote_rows(votes, ids) for ids in (own, beside, near - own - beside))
        for vote in bill["votes"]:
            add_event("vote", date=vote["date"], kind="Namentliche Abstimmung", title=vote["title"],
                      source=f"BT-PlPr. {vote['protocol_number']}" if vote["protocol_number"] else "", url=vote["href"], vote_id=vote["id"])
        # On one day the procedurally later step leads (BILL_STEP_RANK).
        events.sort(key=lambda row: (row[1]["date"] or "", row[0]), reverse=True)
        bill["events"] = unique_records([event for _rank, event in events], ("date", "kind", "title", "source", "url", "vote_id", "parts"))
        latest = bill["events"][0]
        bill["latest_date"] = first_value(latest["date"], *(ref["protocol_date"] for ref in bill["protocol_refs"]))
        bill["latest_step"] = latest["kind"]
        bills.append(bill)

    # Newest first, then title A-Z, then id: the overview script breaks date ties by this rank.
    bills.sort(key=lambda bill: (_title_sort_key(bill["title"]), bill["vorgang_id"]))
    return sorted(bills, key=lambda bill: bill["latest_date"], reverse=True)


def _bill(vorgang_id: str, title: str) -> dict[str, Any]:
    return {"vorgang_id": vorgang_id, "slug": bill_slug(vorgang_id), "title": title, "primary_document": "",
            "latest_date": "", "latest_step": "", "protocol_refs": [], "documents": [], "related": [], "events": [],
            "votes": [], "entschliessung_votes": [], "other_votes": [], "speakers": []}


def _step_rank(kind: str, origin: str) -> int:
    if kind.startswith("Geschäftsordnungsantrag"):
        return GESCHAEFTSORDNUNG_RANK
    return BILL_STEP_RANK.get(kind, BILL_EVENT_ORIGIN_RANK[origin])


def _speakers(item_ids: Iterable[str], items: Mapping[str, Mapping[str, Any]], protocols: Mapping[str, Mapping[str, Any]],
              speeches: Mapping[str, list[reden.Rede]]) -> list[dict[str, Any]]:
    """Who spoke on these items, most Reden first, one row per person, under the name
    the Protokoll prints at the first Rede. A Rede the store binds to nobody goes by
    its own id."""
    tally: dict[str, dict[str, Any]] = {}
    for item_id in item_ids:
        item = items[item_id]
        protocol = protocols[item["protocol_id"]]
        for speech in speeches.get(item_id, ()):
            row = tally.setdefault(speech.person_id or speech.id, {
                "name": speech.speaker_name or "Unbekannt", "party": speech.group, "person_id": speech.person_id, "speech_count": 0, "char_count": 0, "speeches": []})
            row["speech_count"] += 1
            row["char_count"] += speech.char_count
            anchor = pulse_html.speech_anchor({"index": item["item_index"]}, {"rede_id": speech.rede_id}, speech.sequence - 1)
            row["speeches"].append({
                "href": f"../{dossier_path(protocol['document_number'])}#{anchor}", "protocol_number": protocol["document_number"], "protocol_date": protocol["date"],
                "source_page": None if speech.page is None else {"page": speech.page, "quadrant": speech.page_quadrant}})
    for row in tally.values():
        row["speeches"].sort(key=lambda ref: ref["protocol_date"] or "", reverse=True)
    return sorted(tally.values(), key=lambda row: (row["speech_count"], row["char_count"]), reverse=True)


def _page_span(step: Mapping[str, Any]) -> tuple[int, int] | None:
    """First and last page of a position, None when DIP gives none."""
    try:
        return int(step["page_start"]), int(step["page_end"])
    except (TypeError, ValueError):
        return None


class Place(NamedTuple):
    """Where a step stands: a Tagesordnungspunkt in its Dossier, or the pages of the
    Protokoll where no Tagesordnungspunkt lists it."""

    label: str
    href: str | None


class Detail(NamedTuple):
    """What DIP records about a step under one ``label``, such as its decisions.
    A mark without more to say, such as "In DIP als Nachtrag geführt", has no values."""

    label: str
    values: tuple[str, ...]


class StepPart(NamedTuple):
    """One position of DIP under a step of a day. A budget has one per Einzelplan."""

    places: tuple[Place, ...]
    details: tuple[Detail, ...]


def _step_source(citation: str, page: str, parts: list[StepPart]) -> dict[str, Any]:
    """What a step of one day names as its source: the one place all its parts share,
    else the Dossier of the day, and each part keeps its own places."""
    places = {part.places for part in parts}
    if len(places) > 1 or len(parts[0].places) != 1:
        return {"source": citation, "url": page, "parts": tuple(parts)}
    [place] = parts[0].places
    return {"source": f"{citation}{', ' if place.label.startswith('S. ') else ' · '}{place.label}", "url": place.href,
            "parts": tuple(part._replace(places=()) for part in parts)}


def position_details(position: Mapping[str, Any], decisions: Iterable[Mapping[str, Any]], referrals: Iterable[Mapping[str, Any]]) -> tuple[Detail, ...]:
    """What DIP records about one step of a Vorgang besides its name and page: every
    decision, the committees of an Überweisung, and DIP's note."""
    found = [Detail(f"In DIP als {label} geführt", ()) for field, label in (("is_supplement", "Nachtrag"), ("is_continuation", "Fortsetzung")) if position[field]]
    taken = []
    for decision in decisions:
        # DIP puts some notes in brackets of its own: "(zu Artikel 125c GG)".
        note = re.sub(r"^\(([^()]*)\)$", r"\1", decision["note"] or "")
        text = ", ".join(part for part in (decision["tenor"], decision["vote_method"], decision["majority"], note) if part)
        if decision["document_numbers"]:
            text += f" ({decision['document_numbers']})"
        if decision["page"]:
            text += f", S. {_page_label(decision['page'])}"
        taken.append(text)
    if taken:
        found.append(Detail("Beschluss laut DIP" if len(taken) == 1 else "Beschlüsse laut DIP", tuple(taken)))
    committees = []
    for referral in referrals:
        marks = ", ".join(part for part in ("federführend" if referral["is_lead"] else "", referral["referral_type"] or "") if part)
        committees.append(f"{referral['committee'] or 'Ausschuss nicht erfasst'}{f' ({marks})' if marks else ''}")
    if committees:
        found.append(Detail("Ausschüsse laut DIP", ("; ".join(committees),)))
    if position["abstract"]:
        found.append(Detail("Vermerk in DIP", (position["abstract"],)))
    return tuple(found)


def _page_label(page: Any, quadrant: str | None = None) -> str:
    """"24003 B", as the site writes a page of a Protokoll; DIP writes "24003B"."""
    return re.sub(r"(?<=\d)(?=[A-D]\b)", " ", f"{page}{quadrant or ''}")


def _printed_pages(positions: list[dict[str, Any]]) -> str:
    """"S. 27594 A bis 27602 D" for positions of one sitting, overlapping page ranges
    joined, the others listed; "" when DIP gives no page."""
    ranges: list[list[tuple[int, str]]] = []
    for position in sorted((p for p in positions if _page_span(p)), key=lambda p: (_page_span(p), p["page_start_quadrant"] or "")):
        start, end = _page_span(position)
        first, last = (start, position["page_start_quadrant"] or ""), (end, position["page_end_quadrant"] or "")
        if ranges and first[0] <= ranges[-1][1][0]:
            ranges[-1][1] = max(ranges[-1][1], last)
        else:
            ranges.append([first, last])
    labels = [_page_label(*first) + (f" bis {_page_label(*last)}" if last != first else "") for first, last in ranges]
    return f"S. {', '.join(labels)}" if labels else ""


def _is_separate_reading(position: Mapping[str, Any], item_steps: list[tuple[str, tuple[int, int] | None]]) -> bool:
    """Whether a position no Tagesordnungspunkt lists is a Beratung of its own:
    not a referral, a Geschäftsordnungsantrag or a Nachtrag, and not a step printed
    where this law already stands on a Tagesordnungspunkt of the sitting
    (``item_steps``: name and pages of its positions there). A 3. Beratung follows
    the 2. under the same item: DIP puts it on that item's last page, or pages later
    where a roll call was counted first. Only a Haushaltsgesetz, whose 2. Beratung
    goes by Einzelplan, has an item of its own for the 3."""
    step = str(position.get("vorgangsposition") or "")
    if position["is_supplement"] or not re.match(r"\d\.|Beratung", step):
        return False
    names = [name for name, _span in item_steps]
    if step.startswith("3.") and any(name.startswith("2.") for name in names) and not any("Einzelpl" in name for name in names):
        return False
    pages = _page_span(position)
    return pages is None or not any(span and span[0] <= pages[0] <= span[1] for _name, span in item_steps)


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
