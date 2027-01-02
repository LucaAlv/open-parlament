"""Which TOPs of a sitting a namentliche Abstimmung is linked to (N10).

One rule, applied online (``validate_dip_protocol.enrich_with_api``), on every
replay (``build_site.reparse_cached_xml``), after cached votes are
carried forward into a fresh report, and to every report right before persist
(``build_site.rebuild_database_from_entries``), so a cached placement
never outlives the rule. Persist writes the links, their basis and the step that
decided them, and refuses a report whose placement disagrees with the rule.

**Inputs.** Drucksache numbers compare as Bundestag numbers without leading
zeros (``derive.canonical_document_number``). A TOP's numbers are those the
protocol XML links under it or prints in its heading lines (``xml_drucksachen``,
``validate_dip_protocol.top_drucksachen``) and the Bundestag Drucksachen
(``herausgeber`` BT) of every DIP Vorgang whose position was assigned to it,
``mitberaten`` Vorgänge included (``api.linked_drucksachen``), except the
Vorgänge a procedural motion (a position "Geschäftsordnungsantrag" or "Antrag
zur Geschäftsordnung") names only as ``mitberaten``: the TOP did not deal with
them. Nor do those of a Vorgang count that only the positions of a budget debate
name (``budget_debate``, ``validate_dip_protocol.budget_debate_positions``): each
debate of the day holds the papers of the whole bill, so they do not say on which
one a vote was taken. A TOP with no heading and no Rede also has the numbers the chair names in
it (``called_drucksachen``, read by the parser with ``chair_numbers``).

**Steps, per vote, in this order** (docs/plans/vote-pr-c.md, section 2):

1. **Match.** Every TOP sharing a vote number: ``drucksache_xml`` where a shared
   number is printed under the TOP, else ``drucksache_vorgang``. With none, the
   one TOP whose heading, or one of whose DIP position titles, ``title_matches``
   the vote's title (``title``); with no such TOP, or several, none.
2. **The section where the chair calls the vote.** If exactly one TOP without
   heading and Rede names one of the vote's numbers, the vote links to it alone
   (``drucksache_call``). Stop.
3. **The Einzelplan.** If the vote is not an Entschließungsantrag, its title and
   description name exactly one Einzelplan, it is not on the third reading, and
   exactly one TOP heading names that Einzelplan, the vote links to that TOP
   alone (``einzelplan``). Stop.
4. **Drop the umbrella.** Of two or more TOPs matched by number, drop every TOP
   whose shared numbers are a proper subset of another's.
5. **Drop the neighbour.** Of two or more left, drop a TOP whose shared numbers
   come only through DIP positions that touch it on a single page while the same
   position covers another TOP on more pages.
6. **The third reading.** Of two or more left, if exactly one heading begins
   with "Dritte Beratung" (after a list mark), or names a further TOP that does
   ("II Zweite und dritte Beratung … III Dritte Beratung …"), keep that one.

``top_links`` returns, per vote, the TOPs and the step that decided them:
``match`` when the TOPs are step 1's, else ``call``, ``einzelplan`` or
``narrowed``; ``none`` for no TOP. ``links`` then applies the one-off drop and
flag entries of ``scripts/reviewed_vote_links.json`` (owner decision 2): a
dropped TOP leaves the vote's set, and a vote left with none has step ``none``;
a flagged link stays. A vote linked to no TOP is a sitting vote
(``report["sitting_votes"]``). A link says the roll call was taken on a Vorlage
this TOP dealt with, not that the vote alone settled the TOP
(``docs/data-methods.md``, "Abstimmungen und Tagesordnungspunkte"; owner
decision 1 in docs/plans/vote-links-and-figures.md).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable, Mapping, NamedTuple

import derive
import reviewed_vote_links
import stable_ids

#: Every value ``agenda_item_votes.basis`` takes.
BASES = ("drucksache_xml", "drucksache_vorgang", "title", "einzelplan", "drucksache_call")

#: Every value ``votes.top_link_step`` takes: which step decided a vote's TOPs.
STEPS = ("none", "match", "call", "einzelplan", "narrowed")

#: What the rule reads from the parsed XML. A change of it (a new parse field,
#: another reading of one) bumps this, so every cached report is re-read from its
#: XML (``build_site.stale_causes``, cause "votes"). 1: ``called_drucksachen``.
#: 2: ``xml_drucksachen`` also holds the numbers a TOP prints as plain text
#: (``validate_dip_protocol.top_drucksachen``).
INPUTS_VERSION = 2


def predates_inputs(report: Mapping[str, Any]) -> bool:
    """Whether ``report`` was parsed before the rule read what it reads now
    (``INPUTS_VERSION``). Until its re-parse it can lack links a reviewed entry
    judges, so whoever reads it as cached passes ``skip_unfit``."""
    return (report.get("validation_summary") or {}).get("vote_inputs_version") != INPUTS_VERSION


class TopLink(NamedTuple):
    """A vote's TOPs: {position of the TOP in the report's items: basis}, and
    the step (``STEPS``) that decided them."""
    tops: dict[int, str]
    step: str


def norm_title(value: str | None) -> str:
    value = derive.clean_text(value).lower()
    value = re.sub(r"[^a-zäöüß0-9]+", " ", value)
    return derive.clean_text(value)


#: Who asked for an Aktuelle Stunde under which rule (18/123), printed between those words and its topic; DIP's title has neither.
_REQUESTED_UNDER_RE = re.compile(r"auf Verlangen der Fraktion(?:en)? .{1,80}? GO-BT\b")


def title_matches(heading: str | None, title: str | None) -> bool:
    """Whether a TOP heading or position title and a vote title name the same
    matter: one contains the other, or at least 65% of the vote title's words
    longer than four letters are in the heading."""
    heading_norm = norm_title(_REQUESTED_UNDER_RE.sub("", heading or ""))
    title_norm = norm_title(title)
    if not heading_norm or not title_norm:
        return False
    if title_norm in heading_norm or heading_norm in title_norm:
        return True
    title_tokens = {token for token in title_norm.split() if len(token) > 4}
    heading_tokens = {token for token in heading_norm.split() if len(token) > 4}
    if not title_tokens:
        return False
    return len(title_tokens & heading_tokens) / len(title_tokens) >= 0.65


#: "Einzelplan 1.7" (21/42) is the outline number I.7, not Einzelplan 01, as in ``politikfelder._EINZELPLAN_RE``.
_EINZELPLAN_RE = re.compile(r"\bEinzelplan\s+(\d{1,2})\b(?!\.\d)")
_THIRD_READING_RE = re.compile(r"(?:[IVX]+ |[a-z]\) ?)?[–-]? ?Dritte Beratung")
#: A section called for several TOPs prints their numbers inside its heading
#: ("II Zweite und dritte Beratung … III Dritte Beratung …", 21/113).
_JOINT_THIRD_READING_RE = re.compile(r"\s[IVX]{1,5} (?:[–-] ?)?Dritte Beratung")
#: DIP's note on the position of one Einzelplan ("Epl 03 - Bundesrat").
_EINZELPLAN_NOTE_RE = re.compile(r"Epl (\d\d)\b")
#: The heading of the item that votes on the budget bill itself ("hier: Haushaltsgesetz 2026").
_BUDGET_LAW_RE = re.compile(r"\bHaushaltsgesetz \d{4}\b")
_DECIDED_ON_RE = re.compile(r"(\d{1,6})\s*([A-D]?)")
#: Positions read against the Protokoll that no rule can place: DIP's position id -> the heading of the item it was
#: debated under, or None for one that stands before the first item is called. A sitting without that item keeps the
#: position where it is.
REVIEWED_PLACES: dict[str, str | None] = {
    "146006": "Befragung der Bundesregierung",  # 18/142: its topic is the Bundeswehr mandate debated in the item after it
    "507144": None,  # 19/5: the chair on the Befragung in general, "bevor ich die Befragung der Bundesregierung aufrufe"
    "507854": None,  # 19/8: a bill goes to another committee, "Jetzt rufe ich die Zusatzpunkte 4 bis 6 auf" comes after it
}
_LEADING_MARKS_RE = re.compile(r"\W+")
_CHAIR_CALL_RE = re.compile(r"\bDrucksachen? ((?:\d{2}/\d+\b(?: ?(?:,|und|sowie) ?)?)+)")
_CHAIR_NUMBER_RE = re.compile(r"\d{2}/\d+")


def chair_numbers(text: str | None) -> list[str]:
    """The Drucksache numbers a chair's paragraph names ("Drucksache 18/12639",
    "Drucksachen 19/1, 19/2 und 19/3"), in order, each once. A Bundesrat form
    ("Drucksache 447/26") yields nothing."""
    numbers: list[str] = []
    for match in _CHAIR_CALL_RE.finditer(derive.clean_text(text)):
        numbers += [number for number in _CHAIR_NUMBER_RE.findall(match.group(1)) if number not in numbers]
    return numbers


def _canonical(numbers: Iterable[Any]) -> set[str]:
    return {canonical for number in numbers if (canonical := derive.canonical_document_number(number))}


def _printed_numbers(item: Mapping[str, Any]) -> set[str]:
    return _canonical(doc.get("dokumentnummer") for doc in derive.xml_drucksachen(item))


def _dip_documents(item: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The TOP's DIP-linked Bundestag Drucksachen, without those of a Vorgang a
    procedural motion names only as ``mitberaten`` (step B), and without those of a
    Vorgang only the positions of a budget debate name (``budget_debate``). A debate
    on the agenda has none: its matter is decided elsewhere."""
    if derive.is_agenda_debate(item):
        return []
    api = item.get("api") or {}
    dealt = set()
    named = set()
    for position in derive.debated_positions(item):
        own = {str(position["vorgang_id"])} if position.get("vorgang_id") else set()
        others = {str(other.get("id")) for other in position.get("mitberaten") or [] if other.get("id")}
        if position.get("budget_debate"):
            named |= own | others
        else:
            dealt |= own | {str(other.get("id")) for other in derive.dealt_twins(position)}
            named |= others
    return [
        doc for doc in api.get("linked_drucksachen") or []
        if doc.get("dokumentnummer")
        and stable_ids.document_issuer(doc.get("herausgeber"), doc.get("url")) == "BT"
        and str(doc.get("vorgang_id")) not in named - dealt
    ]


def _position_titles(item: Mapping[str, Any]) -> list[str]:
    """The titles of the DIP positions assigned to the TOP and of the Vorgänge
    beraten with them, as the online run read them; not those of a budget debate."""
    positions = [position for position in derive.debated_positions(item) if not position.get("budget_debate")]
    titles = [position.get("titel") for position in positions]
    titles += [linked.get("titel") for position in positions for linked in position.get("mitberaten") or []]
    return [str(title) for title in titles if title]


def _called_numbers(item: Mapping[str, Any]) -> set[str]:
    """The numbers the chair names in a TOP section with no heading and no Rede."""
    if derive.clean_text(item.get("heading")) or item.get("xml_speech_count"):
        return set()
    return _canonical(item.get("called_drucksachen") or [])


def einzelplan_numbers(text: str | None) -> set[int]:
    """The Einzelpläne a text names, as numbers ("Einzelplan 4" is "Einzelplan 04")."""
    return {int(number) for number in _EINZELPLAN_RE.findall(derive.clean_text(text))}


def _page(value: Any) -> int | None:
    text = str(value or "").strip().split()
    try:
        return int(text[0]) if text else None
    except ValueError:
        return None


def _pages(item: Mapping[str, Any], position: Mapping[str, Any]) -> tuple[int, int, int, int] | None:
    """First and last page of a TOP, then of a DIP position; None where one is unknown."""
    pages = item.get("page_range") or {}
    top_start, top_end = _page((pages.get("start") or {}).get("page")), _page((pages.get("end") or {}).get("page"))
    source = position.get("source") or {}
    start = _page(source.get("anfangsseite") or source.get("seite"))
    end = _page(source.get("endseite") or source.get("seite")) or start
    if top_start is None or top_end is None or start is None or end is None:
        return None
    return top_start, top_end, start, end


def _overlap(item: Mapping[str, Any], position: Mapping[str, Any]) -> int | None:
    """How many pages a DIP position shares with a TOP; None where a page is unknown."""
    pages = _pages(item, position)
    if pages is None:
        return None
    top_start, top_end, start, end = pages
    return min(end, top_end) - max(start, top_start) + 1


def _adjoins(item: Mapping[str, Any], position: Mapping[str, Any]) -> bool:
    """Whether a TOP begins on the last page of a DIP position of several pages and
    runs on past it, or ended on its first page: the debate before or after. A TOP
    that lies inside the position does not adjoin it (18/4: the Vereidigung on
    pp. 230-231 and the TOP "Eidesleistung" on p. 231)."""
    pages = _pages(item, position)
    if pages is None:
        return False
    top_start, top_end, start, end = pages
    return start < end and (top_start == end < top_end or top_start < start == top_end)


def _raw_position(item: Mapping[str, Any], position: Mapping[str, Any]) -> Mapping[str, Any]:
    """DIP's own record of a TOP's position, with the quarter pages, the note and the
    decisions that the compact list leaves out; empty where the report holds none."""
    raw = ((item.get("api") or {}).get("raw") or {}).get("positions") or []
    return next((record for record in raw if position.get("id") and record.get("id") == position["id"]), {})


def _quarter(page: Any, quadrant: Any, default: str) -> tuple[int, str] | None:
    """A place in the Protokoll that sorts: the page and its quarter ("A" to "D"),
    ``default`` where the source names none."""
    number = _page(page)
    return None if number is None else (number, quadrant if quadrant in {"A", "B", "C", "D"} else default)


def _side(item: Mapping[str, Any], position: Mapping[str, Any]) -> str:
    """"before" or "after" where a DIP position ends before a TOP begins or begins
    after it ended, by page and quarter page; else "" (also where a page is unknown).
    A missing quarter counts as the whole page."""
    pages, place = item.get("page_range") or {}, _raw_position(item, position).get("fundstelle") or {}
    top_start, top_end = pages.get("start") or {}, pages.get("end") or {}
    begins = _quarter(top_start.get("page"), top_start.get("quadrant"), "A")
    ended = _quarter(top_end.get("page"), top_end.get("quadrant"), "D")
    start = _quarter(place.get("anfangsseite") or place.get("seite"), place.get("anfangsquadrant"), "A")
    end = _quarter(place.get("endseite") or place.get("seite") or place.get("anfangsseite"), place.get("endquadrant"), "D")
    if begins is None or ended is None or start is None or end is None:
        return ""
    return "before" if end < begins else "after" if start > ended else ""


def _decided_ahead(item: Mapping[str, Any], raw: Mapping[str, Any]) -> bool:
    """Whether the Bundestag took every decision DIP records on a position before the
    TOP begins, by page and quarter page. DIP's page span can reach into the next
    debate all the same (20/42: the second reading of the Haushalt 2022, decided on
    4196 C, spans 4196 A to 4222 A). False where a page is unknown."""
    start = (item.get("page_range") or {}).get("start") or {}
    begins = _quarter(start.get("page"), start.get("quadrant"), "A")
    decided = [_DECIDED_ON_RE.fullmatch(derive.clean_text(decision.get("seite"))) for decision in raw.get("beschlussfassung") or []]
    if begins is None or not decided or None in decided:
        return False
    return all((int(place[1]), place[2] or "D") < begins for place in decided if place)


def _einzelplaene(item: Mapping[str, Any]) -> set[int]:
    return einzelplan_numbers(f"{item.get('top_id') or ''} {item.get('heading') or ''}")


def _decided_before(items: list[Mapping[str, Any]], index: int, position: Mapping[str, Any]) -> int | None:
    """The TOP without Reden, so without pages, that a position ending or decided
    before TOP ``index`` belongs to: the nearest one before it that names the position's
    Einzelplan (DIP's note "Epl 03 - Bundesrat"), that is the "Haushaltsgesetz 2017"
    for the second reading of the bill under its third, or that prints a paper the
    Bundestag decided on there. None where TOP ``index`` has the same mark itself."""
    item, raw = items[index], _raw_position(items[index], position)
    if _side(item, position) != "before" and not _decided_ahead(item, raw):
        return None
    noted = _EINZELPLAN_NOTE_RE.match(derive.clean_text(raw.get("abstract")))
    decided = _canonical(
        number for decision in raw.get("beschlussfassung") or []
        if "Änderungsantrag" not in str(decision.get("beschlusstenor") or "")
        for number in _CHAIR_NUMBER_RE.findall(str(decision.get("dokumentnummer") or "")))

    heading_here = derive.clean_text(item.get("heading"))
    # DIP names the second reading of a whole budget either way; 20/152 has both.
    second_reading = (raw.get("vorgangsposition") in {"2. Beratung (Gesetzentwurf)", "2. Beratung"}
                      and "Dritte Beratung" in heading_here and bool(_BUDGET_LAW_RE.search(heading_here)))

    def marked(top: Mapping[str, Any]) -> bool:
        if noted:
            return int(noted.group(1)) in _einzelplaene(top)
        if second_reading:
            heading = derive.clean_text(top.get("heading"))
            return bool(_BUDGET_LAW_RE.search(heading)) and "Dritte Beratung" not in heading
        return bool(decided & _printed_numbers(top))

    if marked(item):
        return None
    return next((other for other in range(index - 1, -1, -1)
                 if not (items[other].get("page_range") or {}).get("start") and marked(items[other])), None)


def _own_section(items: list[Mapping[str, Any]], index: int, position: Mapping[str, Any]) -> int | None:
    """The one other section of TOP ``index``, under the same ``top_id`` and without a heading of its own, that a
    position reaches while it ends before or begins after this one: where a debate is held in parts, only the first
    section prints its heading (20/11: "Bildung und Forschung", from 581D, under the section that ends on 581C). None
    where the position reaches TOP ``index`` itself, or no such section, or several."""
    item, name = items[index], items[index].get("top_id")
    if not name or not _side(item, position):
        return None
    reached = [other for other, section in enumerate(items) if other != index and section.get("top_id") == name
               and not derive.clean_text(section.get("heading")) and (section.get("page_range") or {}).get("start")
               and not _side({**section, "api": item["api"]}, position)]
    return reached[0] if len(reached) == 1 else None


def item_positions(items: list[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
    """The DIP positions debated under each TOP. A report lists a position under
    every TOP that shares a page and a title or Drucksache with it, so also under
    the next debate on the same subject when that begins on the page where the
    position ends (19/2: UNAMID on pp. 67-75, UNMISS from p. 75). Such a TOP loses
    the position while another TOP that lists it does not merely adjoin it, and so
    does one whose quarter pages the position does not reach (18/4: the Vereidigung
    from 230D and the TOP "Wahl" on 230C). A position left under one TOP that begins
    after it goes to the TOP without Reden it belongs to (``_decided_before``), and one
    beside it to the section of the same TOP it reaches (``_own_section``). What
    ``REVIEWED_PLACES`` says of a position comes before all of this."""
    listed = [list((item.get("api") or {}).get("positions") or []) for item in items]

    def beside(item: Mapping[str, Any], position: Mapping[str, Any]) -> bool:
        return _adjoins(item, position) or bool(_side(item, position))

    held = {
        position["id"] for item, positions in zip(items, listed)
        for position in positions if position.get("id") and not beside(item, position)
    }
    kept = [
        [position for position in positions if position.get("id") not in held or not beside(item, position)]
        for item, positions in zip(items, listed)
    ]
    places = Counter(position.get("id") for positions in kept for position in positions)
    result: list[list[Mapping[str, Any]]] = [[] for _ in items]
    for index, positions in enumerate(kept):
        for position in positions:
            if position.get("id") in REVIEWED_PLACES:
                place = REVIEWED_PLACES[position["id"]]
                if place is None:
                    continue
                read = [other for other, item in enumerate(items) if derive.clean_text(item.get("heading")).startswith(place)]
                if len(read) == 1:
                    result[read[0]].append(position)
                    continue
            target = None
            if places[position.get("id")] == 1:
                target = _decided_before(items, index, position)
                if target is None:
                    target = _own_section(items, index, position)
            result[index if target is None else target].append(position)
    return result


def _named_vorgaenge(positions: Iterable[Mapping[str, Any]]) -> set[str]:
    """The Vorgänge DIP positions name, those beraten with them included."""
    return {str(vorgang) for position in positions
            for vorgang in (position.get("vorgang_id"), *(other.get("id") for other in position.get("mitberaten") or [])) if vorgang}


def _dealt_vorgaenge(positions: Iterable[Mapping[str, Any]]) -> set[str]:
    """The Vorgänge an item with these DIP positions deals with: ``_named_vorgaenge`` but for those
    a motion on the agenda names beside its own (``derive.dealt_twins``)."""
    return {str(vorgang) for position in positions
            for vorgang in (position.get("vorgang_id"), *(other.get("id") for other in derive.dealt_twins(position))) if vorgang}


def debated_items(items: list[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """A report's items with the DIP records of their own debate: the positions
    ``item_positions`` gives each, and of the Drucksachen those of a Vorgang these
    positions deal with, so none of a matter that only a motion on the agenda names
    (19/105: the papers of eleven other matters under Zusatzpunkt 12), and none for a debate on the agenda. A position that moved brings its papers from the item that
    listed it, except those of an Entschließungsantrag whose own position stayed
    there; ``api.motions_elsewhere`` names these, so ``derive.agenda_procedures``
    leaves them out too, while the position keeps what DIP says of it. For whatever
    says what an item is about: the store, the Politikfelder and the pages. The
    vote links read the report itself, whose wider lists they weigh by page
    (``top_links``, step 5). An item nothing changes for comes back itself; the
    others are copies, and the report stays as it was."""
    sitting = [doc for item in items for doc in (item.get("api") or {}).get("linked_drucksachen") or []]
    records = {record["id"]: record for item in items
               for record in ((item.get("api") or {}).get("raw") or {}).get("positions") or [] if record.get("id")}
    result: list[Mapping[str, Any]] = []
    placed = item_positions(items)
    own = {str(position.get("vorgang_id")) for positions in placed for position in positions}
    for item, positions in zip(items, placed):
        api = item.get("api") or {}
        listed = api.get("positions") or []
        had, has = _named_vorgaenge(listed), set() if derive.is_agenda_debate(item) else _dealt_vorgaenge(positions)
        linked = api.get("linked_drucksachen") or []
        documents = [doc for doc in linked if str(doc.get("vorgang_id")) not in had - has]
        if positions == listed:
            result.append(item if documents == linked else {**item, "api": {**api, "linked_drucksachen": documents}})
            continue
        # An Entschließungsantrag is decided after the third reading: it stays with its own position (20/42).
        here = {str(position.get("vorgang_id")) for position in positions}
        motions = {str(other.get("id")) for position in positions for other in position.get("mitberaten") or []
                   if str(other.get("vorgangstyp") or "").startswith("Entschließungsantrag")}
        elsewhere = motions & own - here
        brought = has - had - elsewhere
        for doc in sitting:
            if str(doc.get("vorgang_id")) in brought and doc not in documents:
                documents.append(doc)
        raw = [records[position["id"]] for position in positions if position.get("id") in records]
        result.append({**item, "api": {**api, "positions": positions, "linked_drucksachen": documents,
                                       "motions_elsewhere": sorted(elsewhere),
                                       "raw": {**(api.get("raw") or {}), "positions": raw}}})
    return result


def debated_report(report: Mapping[str, Any]) -> Mapping[str, Any]:
    """``report`` with its ``debated_items``, for reading only: a copy that must not be cached."""
    return {**report, "agenda_items": debated_items(report["agenda_items"])} if report.get("agenda_items") else report


def _boundary_vorgaenge(items: list[Mapping[str, Any]]) -> list[set[str]]:
    """Per TOP, the Vorgänge whose every position reaches it only on one page
    while the same position covers another TOP on more pages (step 5)."""
    result = []
    for index, item in enumerate(items):
        seen: set[str] = set()
        strong: set[str] = set()
        for position in derive.debated_positions(item):
            vorgang = str(position.get("vorgang_id"))
            seen.add(vorgang)
            here = _overlap(item, position)
            elsewhere = [_overlap(other, position) for other_index, other in enumerate(items) if other_index != index]
            if here is not None and here <= 1 and any(pages is not None and pages > here for pages in elsewhere):
                continue
            strong.add(vorgang)
            strong |= {str(other.get("id")) for other in position.get("mitberaten") or []}
        result.append(seen - strong)
    return result


def _third_reading(heading: str | None) -> bool:
    """Whether a heading, or a further TOP numbered inside it, begins, after a
    list mark, with "Dritte Beratung"."""
    text = derive.clean_text(heading)
    marks = _LEADING_MARKS_RE.match(text)
    return bool(_THIRD_READING_RE.match(text[marks.end():] if marks else text) or _JOINT_THIRD_READING_RE.search(text))


def top_links(items: list[Mapping[str, Any]], votes: Iterable[Mapping[str, Any]]) -> dict[str, TopLink]:
    """vote id (``derive.vote_identity``) -> ``TopLink`` for every vote. ``items``
    are a report's agenda items; ``votes`` need ``id``, ``title``,
    ``description`` and ``document_numbers`` (a list page candidate or a fetched
    vote). A vote id given twice is decided by its last entry. The result
    depends on the votes and the TOPs alone, not on their order or on where a
    report placed a vote."""
    printed = [_printed_numbers(item) for item in items]
    documents = [_dip_documents(item) for item in items]
    linked = [_canonical(doc["dokumentnummer"] for doc in docs) for docs in documents]
    titles = [[item.get("heading"), *_position_titles(item)] for item in items]
    called = [_called_numbers(item) for item in items]
    einzelplaene = [einzelplan_numbers(item.get("heading")) for item in items]
    boundary: list[set[str]] | None = None
    result: dict[str, TopLink] = {}
    for vote in votes:
        numbers = _canonical(vote.get("document_numbers") or [])
        matched: dict[int, str] = {}
        shared: dict[int, set[str]] = {}
        for position, (xml_numbers, dip_numbers) in enumerate(zip(printed, linked)):
            if numbers & xml_numbers:
                matched[position] = "drucksache_xml"
            elif numbers & dip_numbers:
                matched[position] = "drucksache_vorgang"
            if position in matched:
                shared[position] = numbers & (xml_numbers | dip_numbers)
        if not matched:
            titled = [
                position for position, candidates in enumerate(titles)
                if any(title_matches(title, vote.get("title")) for title in candidates)
            ]
            if len(titled) == 1:
                matched[titled[0]] = "title"
        first = set(matched)
        step = None
        # Step 2: the section where the chair calls the vote.
        calls = [position for position, chair in enumerate(called) if numbers & chair]
        if len(calls) == 1:
            matched, step = {calls[0]: "drucksache_call"}, "call"
        # Step 3: the Einzelplan.
        if step is None:
            text = f"{derive.clean_text(vote.get('title'))} {derive.clean_text(vote.get('description'))}"
            plans = einzelplan_numbers(text)
            second = "zweiten Beratung" in text or "dritten Beratung" not in text
            motion = derive.clean_text(vote.get("description")).startswith("Entschließungsantrag")
            if len(plans) == 1 and second and not motion:
                plan = next(iter(plans))
                sections = [position for position, named in enumerate(einzelplaene) if plan in named]
                if len(sections) == 1:
                    matched, step = {sections[0]: "einzelplan"}, "einzelplan"
        # Step 4: drop the umbrella.
        if step is None and len(matched) > 1 and all(position in shared for position in matched):
            matched = {
                position: basis for position, basis in matched.items()
                if not any(shared[position] < shared[other] for other in matched if other != position)
            }
        # Step 5: drop the neighbour.
        if step is None and len(matched) > 1:
            if boundary is None:
                boundary = _boundary_vorgaenge(items)

            def holds(position: int) -> bool:
                if matched[position] != "drucksache_vorgang":
                    return True
                return any(
                    str(doc.get("vorgang_id")) not in boundary[position]
                    for doc in documents[position] if derive.canonical_document_number(doc["dokumentnummer"]) in numbers
                )

            kept = {position: basis for position, basis in matched.items() if holds(position)}
            if kept:
                matched = kept
        # Step 6: the third reading.
        if step is None and len(matched) > 1:
            third = [position for position in matched if _third_reading(items[position].get("heading"))]
            if len(third) == 1:
                matched = {third[0]: matched[third[0]]}
        if not matched:
            step = "none"
        elif set(matched) == first:
            step = "match"
        elif step is None:
            step = "narrowed"
        result[derive.vote_identity(vote)] = TopLink(matched, step)
    return result


def report_votes(report: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Every fetched vote of a sitting, one copy per vote id, in order of first
    appearance: under the TOPs, then among the sitting votes, then among the
    matched votes the online run recorded. Keyed by ``derive.vote_identity``."""
    records = report.get("api_records") or {}
    votes: dict[str, dict[str, Any]] = {}
    for vote in [
        *(vote for item in report.get("agenda_items") or [] for vote in derive.item_votes(item)),
        *(report.get("sitting_votes") or []),
        *(records.get("sitting_votes") or []),
        *(records.get("matched_roll_call_votes") or []),
    ]:
        votes.setdefault(derive.vote_identity(vote), vote)
    return votes


def apply_reviews(protocol: Any, items: list[Mapping[str, Any]], placed: Mapping[str, TopLink],
                  entries: Iterable[Any] | None = None, *, listed_only: bool = False,
                  skip_unfit: bool = False) -> tuple[dict[str, TopLink], list[Any]]:
    """The drop and flag entries of sitting ``protocol`` applied to ``placed``,
    the rule's links over ``items`` (``reviewed_vote_links.apply``): the links
    and the ``Review`` of every entry applied. ``entries`` default to the ones
    in force. An entry that no longer fits stops the run, or is passed over
    with ``skip_unfit`` (a report that waits for its re-parse).

    ``listed_only`` applies only the entries whose vote ``placed`` holds: the
    online fetch places the votes it listed this run, before cached ones are
    carried forward, so a skipped or failed scan must not read as a stale
    entry. The placement of the whole report afterwards (``attribute_votes``)
    checks every entry, or again only these while the report's votes are
    incomplete (``reviewed_links``)."""
    if listed_only:
        entries = [entry for entry in (reviewed_vote_links.in_force() if entries is None else entries)
                   if entry.vote_id in placed]
    return reviewed_vote_links.apply(derive.clean_text(protocol), items, placed, entries, skip_unfit=skip_unfit)


def reviewed_links(report: Mapping[str, Any], entries: Iterable[Any] | None = None, *,
                   skip_unfit: bool = False) -> tuple[dict[str, TopLink], list[Any]]:
    """``top_links`` for every vote of ``report`` (``report_votes``) with the
    drops and flags of its sitting applied (``apply_reviews``). While the
    votes were not all fetched (``acquisition.votes`` says ``not_requested``,
    ``partial`` or ``failed``), an entry whose vote is missing is passed over: it is
    the vote that is missing, not the entry that is stale. The store gate and the
    release still refuse such a sitting (``reviewed_vote_links.problems``)."""
    items = report.get("agenda_items") or []
    votes_state = ((report.get("acquisition") or {}).get("votes") or {}).get("acquisition_state")
    return apply_reviews((report.get("protocol") or {}).get("dokumentnummer"), items,
                         top_links(items, report_votes(report).values()), entries,
                         listed_only=(votes_state or "complete") != "complete", skip_unfit=skip_unfit)


def links(report: Mapping[str, Any], entries: Iterable[Any] | None = None) -> dict[str, TopLink]:
    """The links of ``reviewed_links``: the rule's, after the drops."""
    return reviewed_links(report, entries)[0]


def vote_order(report: Mapping[str, Any], votes: Iterable[str]) -> list[str]:
    """The vote ids ``votes`` in the order of the bundestag.de list (the order the online
    run attached them in), then the votes the list does not name, as the report
    first holds them (a report carried forward without a scan has no list)."""
    listed = [
        derive.vote_identity(candidate)
        for candidate in (report.get("api_records") or {}).get("roll_call_vote_candidates") or []
        if derive.clean_text(candidate.get("id"))
    ]
    ordered = list(dict.fromkeys(vote_id for vote_id in listed if vote_id in votes))
    named = set(ordered)
    return ordered + [vote_id for vote_id in votes if vote_id not in named]


def attribute_votes(report: dict[str, Any], placed: Mapping[str, TopLink] | None = None, *,
                    skip_unfit: bool = False) -> dict[str, Any]:
    """Place every vote of ``report`` under the TOPs ``links`` gives it and the
    rest in ``report["sitting_votes"]``, each list in ``vote_order``. A copy
    already in the right place stays as it is, so a replay that keeps a link
    changes nothing; a new place gets the vote's first copy itself (``report_votes``),
    as the online run puts one fetched vote under every TOP it links to.
    ``placed`` is ``links(report)`` when the caller has run the rule already
    (the online run, over the list candidates); it must cover every vote.
    ``skip_unfit`` is ``apply_reviews``' option.
    Returns ``report``."""
    votes = report_votes(report)
    if placed is None:
        placed = reviewed_links(report, skip_unfit=skip_unfit)[0]
    placed = {vote_id: link.tops for vote_id, link in placed.items()}
    order = vote_order(report, votes)
    # A list is written only where it holds a vote or the report has the key, so a
    # report already placed by the rule leaves this unchanged (persist runs it on
    # every report and must not rewrite the cached evidence).
    for position, item in enumerate(report.get("agenda_items") or []):
        existing = {derive.vote_identity(vote): vote for vote in derive.item_votes(item)}
        held = [existing.get(vote_id) or votes[vote_id] for vote_id in order if position in placed[vote_id]]
        if held or "votes" in item:
            item["votes"] = held
    existing = {derive.vote_identity(vote): vote for vote in report.get("sitting_votes") or []}
    sitting = [existing.get(vote_id) or votes[vote_id] for vote_id in order if not placed[vote_id]]
    if sitting or "sitting_votes" in report:
        report["sitting_votes"] = sitting
    return report


def placement_errors(report: Mapping[str, Any]) -> list[str]:
    """Where ``report`` places a vote other than ``links`` does: a vote under a
    TOP the rule does not link it to, or missing under one it does; a vote the
    rule links to no TOP that ``report["sitting_votes"]`` lacks, which persist
    would drop; and a vote the rule links to a TOP that also sits in
    ``report["sitting_votes"]``, which a reader would show twice. Empty for a
    report ``attribute_votes`` placed. Persist refuses a report with any."""
    placed = {vote_id: link.tops for vote_id, link in links(report).items()}
    errors = []
    sitting = {derive.vote_identity(vote) for vote in report.get("sitting_votes") or []}
    under_a_top = {derive.vote_identity(vote) for item in report.get("agenda_items") or [] for vote in derive.item_votes(item)}
    # A vote held under a TOP is named below, once, for each TOP it should not sit under.
    errors += [f"vote {vote_id} is linked to no TOP and missing from sitting_votes"
               for vote_id, tops in sorted(placed.items()) if not tops and vote_id not in sitting | under_a_top]
    errors += [f"vote {vote_id} is linked to a TOP and also sits in sitting_votes"
               for vote_id in sorted(sitting & {vote_id for vote_id, tops in placed.items() if tops})]
    for position, item in enumerate(report.get("agenda_items") or []):
        held = {derive.vote_identity(vote) for vote in derive.item_votes(item)}
        should = {vote_id for vote_id, tops in placed.items() if position in tops}
        label = item.get("top_id") or f"item {item.get('index')}"
        errors += [f"vote {vote_id} sits under {label}, which the rule does not link it to" for vote_id in sorted(held - should)]
        errors += [f"vote {vote_id} is missing under {label}, which the rule links it to" for vote_id in sorted(should - held)]
    return errors
