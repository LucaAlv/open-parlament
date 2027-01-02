"""bills/index.html and bills/bill-*.html: the list of Gesetzesvorhaben and one page
each. ``bill_rows.collect_bill_pages`` gives the records. The pages are always
written, including an honest empty state."""
from __future__ import annotations

import json
import re
from itertools import groupby
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import publication_state as publication
import sitting_coverage
from bill_rows import document_citation
from derive import V1_FIRST_WAHLPERIODE
from features import votes as votes_feature
from render_html import format_count, format_date, format_int, glossary_target, mp_page_href, source_url
from stable_ids import parse_wahlperiode

from .. import shell
from ..components.controls import search_field, select_field
from ..components.lists import Row, figures, folded_group, fraktion_name, official_title, period_heading, prose, result_count, rows
from ..components.provenance import Reference, gap, origin_line, reference_slip
from ..components.tables import Column, data_table
from ..markup import Html, Template, attrs, href, join, trusted

#: So many rows of a long table stand open, the rest is folded.
OPEN_ROWS = 12
#: A step with more parts than this, such as the Einzelpläne of a budget day, folds them.
OPEN_PARTS = 3
#: A Verlauf with more steps than this stands by month.
STEPS_IN_ONE_LIST = 50
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")

_NOTE = Template("text", '<p class="note">{text}</p>')
_LINK = Template("target text", '<a href="{target}">{text}</a>')
# The heading above says what the table holds; its caption is for screen readers.
_NAMED_ABOVE = Template("state table", "<div {state}>{table}</div>")
_SECTION = Template("state title body", "<section {state}><h2>{title}</h2>{body}</section>")
_SUBHEADING = Template("text", "<h3>{text}</h3>")


def _note(*parts: str | Html) -> Html:
    return _NOTE.render(text=join(parts, " "))


def _section(anchor: str, title: str, *body: Html) -> Html:
    return _SECTION.render(state=attrs({"id": anchor}), title=title, body=join(body))


# ---------------------------------------------------------------------------
# bills/index.html
# ---------------------------------------------------------------------------

_LIST = Template("lead filters count notes years no_results", "{lead}{filters}{count}{notes}<div data-bills>{years}{no_results}</div>")
_FILTERS = Template(
    "search year",
    """<div class="filters" role="search" aria-label="Gesetzesvorhaben finden">{search}{year}</div>
<noscript><p class="note">Suche und Jahresauswahl brauchen JavaScript. Ohne JavaScript stehen hier alle Gesetzesvorhaben nach Jahren. Die Suche des Browsers findet je nach Browser nur, was in einem geöffneten Jahr steht.</p></noscript>""",
)
_NO_RESULTS = Template("gap", "<div data-no-results hidden>{gap}</div>")

LEAD = "Die Seite eines Gesetzesvorhabens zeigt, wie es im Bundestag beraten wurde. Die Liste beginnt mit der neuesten erfassten Aktivität."
LIST_NOTE = (
    "Die Liste zeigt Vorhaben aus den Sitzungen mit Dossier, nicht alle Gesetzesvorhaben. "
    "Das Jahr ist das der letzten erfassten Aktivität, nicht das der Einbringung."
)
UNDATED = "ohne Datum"
UNNAMED_STEP = "Erfasster Vorgang"


def render_bills_index(bills: Sequence[Mapping[str, Any]], newest: shell.Sitting | None = None) -> Html:
    return shell.page(
        title="open-parlament · Gesetzesvorhaben",
        heading="Gesetzesvorhaben",
        body=_list(bills) if bills else gap(
            "Noch keine Gesetzesvorhaben verfügbar", "Hier erscheinen Vorhaben aus den Sitzungen mit Dossier.",
            way_back=("Sitzungen ansehen", href("../overview.html"))),
        depth=1,
        active="bills",
        stand=shell.stand_line(newest),
    )


def _list(bills: Sequence[Mapping[str, Any]]) -> Html:
    """All laws in the order given, newest first, one folded group per year."""
    years = [(year, list(group)) for year, group in groupby(bills, key=lambda bill: _period(bill["latest_date"])[0])]
    return _LIST.render(
        lead=prose([LEAD]),
        filters=_FILTERS.render(
            search=search_field("Nach Titel oder Drucksachennummer suchen", "q", data={"data-bill-search": True}),
            year=select_field("Jahr der letzten erfassten Aktivität", "year", [("", "Alle Jahre"), *((year, year) for year, _ in years)]) if len(years) > 1 else "",
        ) if len(bills) > 1 else "",
        count=result_count(len(bills), "Gesetzesvorhaben", "Gesetzesvorhaben", data={"data-bill-count": True}),
        notes=_note(LIST_NOTE),
        years=join(
            folded_group(
                f"{year} · {format_count(len(laws), 'Gesetzesvorhaben', 'Gesetzesvorhaben')}",
                join(
                    period_heading(month, level=3, data={"data-month": True}) + rows((_law_row(law) for law in group), level=4)
                    for month, group in groupby(laws, key=lambda law: _period(law["latest_date"])[1])
                ),
                level=2, is_open=index == 0, data={"id": "jahr-" + (year if year != UNDATED else "ohne-datum"), "data-year": year},
            )
            for index, (year, laws) in enumerate(years)
        ),
        no_results=_NO_RESULTS.render(gap=gap(
            "Keine Treffer", "Kein Gesetzesvorhaben passt zu dieser Auswahl.", way_back=("Auswahl aufheben", href("index.html")))),
    )


def _period(value: str | None) -> tuple[str, str]:
    """Year and month of a date, as a list heads them."""
    day = _day(value)
    return (day[:4], f"{MONTHS[int(day[5:7]) - 1]} {day[:4]}") if day else (UNDATED, "Ohne Datum")


def _day(value: str | None) -> str | None:
    """An ISO date the store gives, or None where there is none to print."""
    return value[:10] if value and format_date(value) else None


def _law_row(bill: Mapping[str, Any]) -> Row:
    papers = _drucksachen(bill)
    facts = [
        bill["latest_step"] or UNNAMED_STEP,
        # A law always has a Drucksache: with none stored, the count is unknown, not 0.
        *([format_count(len(papers), "Drucksache", "Drucksachen")] if papers else []),
        format_count(len(bill["protocol_refs"]), "Beratung im Plenum", "Beratungen im Plenum"),
        # No linked vote does not say that there was none.
        *([format_count(len(bill["votes"]), "namentliche Abstimmung", "namentliche Abstimmungen")] if bill["votes"] else []),
        *([format_count(len(bill["entschliessung_votes"]), "Abstimmung über einen Entschließungsantrag dazu",
                        "Abstimmungen über Entschließungsanträge dazu")] if bill["entschliessung_votes"] else []),
        *(["kein Tagesordnungspunkt zugeordnet"] if bill["without_item"] else []),
    ]
    return Row(
        date=_day(bill["latest_date"]),
        title=bill["title"],
        target=href(f"{bill['slug']}.html"),
        details=_note(" · ".join(facts)),
        # What the search reads beside the title: also the Protokolle, which the row does not count.
        data={"data-bill": " ".join(dict.fromkeys(doc["dokumentnummer"] for doc in (*papers, *bill["documents"]) if doc["dokumentnummer"]))},
    )


def _is_protokoll(doc: Mapping[str, Any]) -> bool:
    return "plenarprotokoll" in (doc["drucksachetyp"] or "").lower()


def _drucksachen(bill: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Its papers without the Protokolle, which are the Beratungen."""
    return [doc for doc in bill["documents"] if not _is_protokoll(doc)]


# ---------------------------------------------------------------------------
# bills/bill-<id>.html
# ---------------------------------------------------------------------------

_LATEST = Template("day step source", "Zuletzt erfasst: {day} · {step}{source}")
_TERMS = Template("terms", "Was die Begriffe bedeuten: {terms}.")

CAVEAT = "Der zuletzt erfasste Schritt beschreibt die vorliegenden Quellen, nicht zwingend den aktuellen Rechtsstand."


def render_bill_detail(
    bill: Mapping[str, Any],
    mp_lookup: Mapping[str, str] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    newest: shell.Sitting | None = None,
) -> Html:
    return shell.page(
        title=f"{bill['title']} · open-parlament",
        heading=official_title(bill["title"], clamp=False),
        body=join((
            prose([_latest(bill), CAVEAT]),
            _figures(bill),
            _section("verlauf", "Verlauf", *_course(bill)),
            _section("plenarstellen", "Beratungen im Plenum", *_debates(bill)),
            _section("redner", "Rednerinnen und Redner", *_speakers(bill, mp_lookup, coverage)),
            _section("abstimmungen", "Abstimmungen", *_votes(bill)),
            _section("dokumente", "Dokumente", *_documents(bill), *_related(bill)),
            _section("quellen", "Quellen und Daten", _note("Die Seite zeigt nur die in den erfassten Daten verknüpften Quellen."), _vorgang(bill["vorgang_id"])),
        )),
        depth=1,
        active="bills",
        back=("Alle Gesetzesvorhaben", "bills/index.html"),
        stand=shell.stand_line(newest),
    )


def _latest(bill: Mapping[str, Any]) -> Html:
    step = next((event for event in bill["events"] if event["date"] == bill["latest_date"] and event["kind"] == bill["latest_step"]), None)
    target = None if step is None else _target(step["url"])
    return _LATEST.render(
        day=format_date(bill["latest_date"]) or "Datum nicht erfasst",
        step=bill["latest_step"] or UNNAMED_STEP,
        source="" if target is None else " · " + _LINK.render(target=target, text=step["source"] or "Quelle öffnen"),
    )


def _figures(bill: Mapping[str, Any]) -> Html:
    """The counts the store knows. A count of none is left out: no linked vote, no
    assigned Rede and no stored paper do not say that there was none."""
    counts = (
        ("Beratungen im Plenum", len(bill["protocol_refs"]), "#plenarstellen"),
        ("Reden", sum(speaker["speech_count"] for speaker in bill["speakers"]), "#redner"),
        ("namentliche Abstimmungen", len(bill["votes"]), "#abstimmungen"),
        ("Drucksachen", len(_drucksachen(bill)), "#dokumente"),
    )
    known = [(label, count, href(target)) for label, count, target in counts if count]
    return figures(known) if known else join(())


def _target(value: str | None):
    """A link to an allowlisted official source or to one of our Dossiers, with or
    without an anchor; None for no address."""
    if not value:
        return None
    if value.startswith("https://"):
        return href(source_url(value, "bundestag-dip"))
    if re.fullmatch(r"\.\./protocols/plenarprotokoll-[a-z0-9-]+\.html(?:#(?:top-[0-9]+|speech-[0-9]+-[A-Za-z0-9_-]+|vote-[A-Za-z0-9_-]+))?", value):
        return href(value)
    raise publication.PublicationStateError("unsafe bill timeline URL")


def _linked(text: str, target) -> str | Html:
    return text if target is None else _LINK.render(target=target, text=text)


# --- Verlauf ---------------------------------------------------------------

_PART = Template("where details", "<li>{where}{details}</li>")
_PARTS = Template("parts", '<ul class="steps" role="list">{parts}</ul>')
_FOLDED_PARTS = Template("summary parts", '<details class="plain"><summary>{summary}</summary>{parts}</details>')
_WHERE = Template("places", '<p class="where">{places}</p>')
_DECISIONS = Template("label items", '<div class="note">{label}:<ul class="decisions">{items}</ul></div>')
_DECISION = Template("text", "<li>{text}</li>")


def _course(bill: Mapping[str, Any]) -> Iterable[Html]:
    if not bill["events"]:
        yield gap("Kein Verlauf", "Keine Verlaufseinträge in den erfassten Daten.", thin=True)
        return
    if len(bill["events"]) <= STEPS_IN_ONE_LIST:
        yield rows(_step_row(event, bill["title"]) for event in bill["events"])
    else:
        for month, events in groupby(bill["events"], key=lambda event: _period(event["date"])[1]):
            yield period_heading(month, level=3)
            yield rows((_step_row(event, bill["title"]) for event in events), level=4)
    terms = _terms(bill)
    if terms:
        yield _note(_TERMS.render(terms=join(terms, ", ")))


def _step_row(event: Mapping[str, Any], title: str) -> Row:
    return Row(
        date=_day(event["date"]),
        title=event["kind"] or UNNAMED_STEP,
        details=join((
            _note(event["title"]) if event["title"] and event["title"] != title else "",
            _step_parts(event.get("parts") or ()),
            origin_line(Reference(event["source"] or "Quelle öffnen", _target(event["url"]))) if event["source"] or event["url"] else _note("Quelle nicht verknüpft"),
        )),
    )


def _step_parts(parts: Sequence[Any]) -> Html:
    """What DIP records about a step. Several parts are a list, each with its places."""
    texts = [
        (_WHERE.render(places=join((_linked(label, _target(target)) for label, target in places), " · ")) if places else "", join(_detail(*detail) for detail in details))
        for places, details in parts
    ]
    if len(texts) < 2:
        return join(part for text in texts for part in text)
    listed = _PARTS.render(parts=join(_PART.render(where=where, details=details) for where, details in texts))
    return listed if len(texts) <= OPEN_PARTS else _FOLDED_PARTS.render(summary=f"{len(texts)} Teile dieses Schritts", parts=listed)


def _detail(label: str, values: Sequence[str]) -> Html:
    """One kind of what DIP records about a step; several values are a list under the label."""
    if len(values) > 1:
        return _DECISIONS.render(label=label, items=join(_DECISION.render(text=value) for value in values))
    return _note(": ".join((label, *values)))


def _terms(bill: Mapping[str, Any]) -> list[Html]:
    """The words of this page that Quellen und Methode explains, in page order. Its
    gaps use them too: "Keine namentliche Abstimmung" stands where none is linked."""
    words = [
        *(event["kind"] for event in bill["events"]),
        "Tagesordnungspunkt",
        *(["Fraktion", "Sprechrolle"] if bill["speakers"] else []),
        "Namentliche Abstimmung",
        *(["Drucksache"] if _drucksachen(bill) else []),
        *(["Plenarprotokoll"] if any(map(_is_protokoll, bill["documents"])) else []),
        *(doc["drucksachetyp"] or "" for doc in _drucksachen(bill)),
        "Gesetzgebung",
    ]
    targets = {}
    for word in words:
        target = glossary_target(word)
        if target:
            targets.setdefault(target, word)
    return [_LINK.render(target=href(f"../sources.html#{target}"), text=word) for target, word in targets.items()]


# --- Beratungen im Plenum --------------------------------------------------


def _debates(bill: Mapping[str, Any]) -> Iterable[Html]:
    debates = bill["protocol_refs"]
    if not debates:
        yield gap("Keine Beratungen", "Keine Beratungen im Plenum in den erfassten Daten verknüpft.", thin=True)
        return
    open_debates = sum(bool(ref.get("without_item")) for ref in debates)
    pages_note = "die Seiten des Protokolls, die DIP für die Beratung angibt, und führt zur Seite der Sitzung."
    if open_debates == len(debates):
        yield _note(f"Keiner dieser Beratungen ist ein Tagesordnungspunkt zugeordnet. Jeder Eintrag nennt {pages_note}")
    elif open_debates:
        yield _note(
            "Ein Eintrag mit Tagesordnungspunkt führt zu der Stelle der Sitzung, an der dieses Vorhaben behandelt wurde – auch ohne erfasste Rede. "
            f"Ein gemeinsamer Tagesordnungspunkt kann mehrere Vorhaben betreffen. Ein Eintrag ohne Tagesordnungspunkt nennt {pages_note}")
    else:
        yield _note(
            "Jeder Eintrag verknüpft einen Tagesordnungspunkt einer Sitzung, an dem dieses Vorhaben behandelt wurde – auch ohne erfasste Rede. "
            "Ein gemeinsamer Tagesordnungspunkt kann mehrere Vorhaben betreffen.")
    yield rows(_debate_row(ref) for ref in debates)


def _debate_row(ref: Mapping[str, Any]) -> Row:
    sitting = f"BT-PlPr. {ref['protocol_number'] or 'ohne Nummer'}"
    if ref.get("without_item"):
        facts = (", ".join(ref["steps"]), ref["pages"], "kein Tagesordnungspunkt zugeordnet")
        return Row(date=_day(ref["protocol_date"]), title=sitting, target=_target(ref["href"]), details=_note(" · ".join(fact for fact in facts if fact)))
    item = " ".join((ref["top_id"] or "").split())
    top = re.fullmatch(r"(?:TOP|Tagesordnungspunkt)(?: (.+))?", item)
    if top or not item:
        item = f"Tagesordnungspunkt {(top and top[1]) or 'nicht erfasst'}"
    return Row(
        date=_day(ref["protocol_date"]),
        title=f"{sitting} · {item}",
        target=_target(ref["href"]),
        details=_note(format_count(ref["speech_count"], "Rede", "Reden")) if ref["speech_count"] else None,
    )


# --- Rednerinnen und Redner ------------------------------------------------

_SPEAKER = Template("name group", "{name} {group}")
_GROUP = Template("name", '<span class="beside">{name}</span>')
_SPEECH = Template("day link", "<li>{day} {link}</li>")
_SPEECHES = Template("speeches", '<ul class="places" role="list">{speeches}</ul>')
_FOLDED_SPEECHES = Template("summary speeches", '<details class="plain"><summary>{summary}</summary>{speeches}</details>')


def _speakers(bill: Mapping[str, Any], mp_lookup: Mapping[str, str] | None, coverage: sitting_coverage.SittingCoverage) -> Iterable[Html]:
    missing = bill_coverage_sentence(bill, coverage)
    notes = [missing] if missing else []
    if bill["without_item"]:
        where = " Die Seiten der Sitzungen sind unter „Beratungen im Plenum“ verlinkt." if bill["protocol_refs"] else ""
        yield gap(
            "Keine Reden zugeordnet",
            "Diesem Vorhaben ist in den erfassten Daten kein Tagesordnungspunkt zugeordnet. Reden sind deshalb hier nicht aufgeführt; "
            f"das heißt nicht, dass keine gehalten wurden.{where}")
        if notes:
            yield _note(*notes)
        return
    open_debates = sum(bool(ref.get("without_item")) for ref in bill["protocol_refs"])
    if open_debates:
        notes.append(
            f"Bei {format_count(open_debates, 'Beratung', 'Beratungen')} im Plenum ist kein Tagesordnungspunkt zugeordnet. "
            "Reden von dort können hier fehlen.")
    speakers = bill["speakers"]
    if not speakers:
        yield gap("Keine Reden", "Keine Reden in den erfassten Daten zugeordnet.", thin=True)
        if notes:
            yield _note(*notes)
        return
    yield _note(
        f"Erfasste Personen: {format_int(len(speakers))}. Nach Zahl der erfassten Reden.", *notes,
        "Angegeben ist die Fraktion oder Sprechrolle im Protokoll. Die Reden am gemeinsamen Tagesordnungspunkt können mehrere Vorhaben betreffen.")
    rest = speakers[OPEN_ROWS:]
    yield _speaker_table("Rednerinnen und Redner", speakers[:OPEN_ROWS], mp_lookup)
    if rest:
        title = f"Weitere Rednerinnen und Redner ({format_int(len(rest))})"
        yield folded_group(title, _speaker_table("Weitere Rednerinnen und Redner", rest, mp_lookup))


def _speaker_table(caption: str, speakers: Sequence[Mapping[str, Any]], mp_lookup: Mapping[str, str] | None) -> Html:
    return _NAMED_ABOVE.render(state=attrs({"class": "named-above law-speakers"}), table=data_table(
        caption, [Column("Person"), Column("Reden"), Column("Zeichen", numeric=True, spare=True)],
        ((_speaker(speaker, mp_lookup), _speeches(speaker["speeches"]), _characters(speaker)) for speaker in speakers)))


_CHARACTERS = Template("count unit", "{count}{unit}")
_UNIT = Template("", '<span class="unit"> Zeichen</span>')


def _characters(speaker: Mapping[str, Any]) -> Html:
    """The unit is printed where the count stands under the name, without its column's head."""
    return _CHARACTERS.render(count=format_int(speaker["char_count"]), unit=_UNIT.render())


def _speaker(speaker: Mapping[str, Any], mp_lookup: Mapping[str, str] | None) -> Html:
    page = mp_page_href({"person_id": speaker["person_id"]}, mp_lookup, "../abgeordnete/")
    return _SPEAKER.render(
        name=_linked(speaker["name"], href(page) if page else None),
        group=_GROUP.render(name=fraktion_name(speaker["party"]) if speaker["party"] else "Zugehörigkeit nicht erfasst"))


def _speeches(speeches: Sequence[Mapping[str, Any]]) -> Html:
    listed = _SPEECHES.render(speeches=join(_speech(ref) for ref in speeches))
    return listed if len(speeches) == 1 else _FOLDED_SPEECHES.render(summary=format_count(len(speeches), "Rede", "Reden"), speeches=listed)


def _speech(ref: Mapping[str, Any]) -> Html:
    where = ref["source_page"]
    page = "\u00a0".join(str(part) for part in ("S.", where["page"], where["quadrant"]) if part) if where else ""
    source = f"BT-PlPr. {ref['protocol_number'] or 'ohne Nummer'}" + (f", {page}" if page else "")
    return _SPEECH.render(day=format_date(ref["protocol_date"]) or "Datum nicht erfasst", link=_linked(source, _target(ref["href"])))


def bill_coverage_sentence(bill: Mapping[str, Any], coverage: sitting_coverage.SittingCoverage) -> str:
    """What the Reden of one Gesetz leave out: the Sitzungen of its Wahlperiode
    without a Dossier. A Gesetz whose Beratungen name no Wahlperiode, or several,
    gets the sentence without figures as long as any Sitzung is missing."""
    periods = {parse_wahlperiode(ref["protocol_number"]) for ref in bill["protocol_refs"]}
    periods.discard(None)
    if len(periods) == 1:
        period = periods.pop()
        return coverage.wahlperiode(period).sentence(f"der {period}. Wahlperiode")
    return "" if coverage.since(V1_FIRST_WAHLPERIODE).complete else sitting_coverage.COUNTED_SENTENCE


# --- Abstimmungen ----------------------------------------------------------


def _votes(bill: Mapping[str, Any]) -> Iterable[Html]:
    beside, others = bill["entschliessung_votes"], bill["other_votes"]
    yield _note("Hier sind nur verknüpfte namentliche Abstimmungen aufgeführt.")
    if bill["votes"]:
        yield _vote_rows(bill["votes"], 3)
    else:
        on_itself = " über dieses Vorhaben selbst" if beside or others else ""
        yield gap("Keine Abstimmung verknüpft", f"Keine namentliche Abstimmung{on_itself} in den erfassten Daten verknüpft.", thin=True)
    if beside:
        yield _SUBHEADING.render(text="Abstimmungen über Entschließungsanträge zu diesem Gesetz")
        yield _note(
            "Hier ging es nicht um das Vorhaben selbst, sondern um einen Entschließungsantrag dazu. "
            "Ein solcher Antrag ändert den Text des Gesetzes nicht.")
        yield _vote_rows(beside, 4)
    if others:
        yield _SUBHEADING.render(text="Weitere namentliche Abstimmungen am selben Tagesordnungspunkt")
        yield _note(
            "Diese Abstimmungen fanden an einem Tagesordnungspunkt statt, an dem auch dieses Vorhaben beraten wurde. "
            "In den erfassten Daten sind sie diesem Vorhaben nicht zugeordnet.")
        yield _vote_rows(others, 4)


def _vote_rows(votes: Iterable[Mapping[str, Any]], level: int) -> Html:
    """The description says what was voted on: an Änderungsantrag often carries the law's own title."""
    return rows((
        Row(
            date=_day(vote["date"]),
            title=vote["title"] or "Namentliche Abstimmung",
            target=_target(vote["href"]),
            details=join((
                _note(vote["description"]) if vote["description"] else "",
                _note(
                    f"BT-PlPr. {vote['protocol_number'] or 'ohne Nummer'} ·",
                    trusted(votes_feature.render_result_badge(vote), "features.votes escapes the outcome and its note")),
            )),
        )
        for vote in votes
    ), level=level)


# --- Dokumente -------------------------------------------------------------

_REF_LINK = Template("target text", '<a class="ref" href="{target}">{text}</a>')
_REF = Template("text", '<span class="ref">{text}</span>')
_PAGE_LINKS = Template("links", '<div class="pages">{links}</div>')


def _reference(text: str, url: str | None) -> Html:
    return _REF.render(text=text) if not url else _REF_LINK.render(target=href(source_url(url, "bundestag-dip")), text=text)


def _documents(bill: Mapping[str, Any]) -> Iterable[Html]:
    papers = _drucksachen(bill)
    if papers:
        yield data_table("Drucksachen", [Column("Nummer"), Column("Art"), Column("Datum", spare=True), Column("Urheber", spare=True)], (
            (_reference(document_citation(doc), doc["url"]), doc["drucksachetyp"] or "Dokumenttyp nicht erfasst",
             format_date(doc["datum"]) or "nicht erfasst", ", ".join(doc["urheber"]) or "Urheber nicht erfasst")
            for doc in papers
        ))
    protocols: dict[str, list[Mapping[str, Any]]] = {}
    for doc in bill["documents"]:
        if _is_protokoll(doc):
            protocols.setdefault(document_citation(doc), []).append(doc)
    if protocols:
        yield data_table("Plenarprotokolle", [Column("Protokoll"), Column("Datum"), Column("Stellen im PDF")], (
            (citation, format_date(docs[0]["datum"]) or "nicht erfasst", _PAGE_LINKS.render(links=join((_reference(_pdf_page(doc["url"]), doc["url"]) for doc in docs), " ")))
            for citation, docs in protocols.items()
        ))
    if not papers and not protocols:
        yield gap("Keine Dokumente", "Keine Dokumente in den erfassten Daten verknüpft.", thin=True)


def _pdf_page(url: str | None) -> str:
    """The page DIP's link opens, such as "S. 7915"."""
    page = re.search(r"#P\.(\d+)$", url or "")
    return f"S. {page[1]}" if page else "PDF" if url else "nicht verlinkt"


def _related(bill: Mapping[str, Any]) -> Iterable[Html]:
    related = bill["related"]
    if not related:
        return
    yield _SUBHEADING.render(text="Weitere Vorgänge zu diesem Tagesordnungspunkt")
    yield _note("Diese Vorgänge wurden am selben Tagesordnungspunkt beraten. Sie sind nicht automatisch Änderungen dieses Vorhabens.")
    yield _related_table("Weitere Vorgänge", related[:OPEN_ROWS])
    if related[OPEN_ROWS:]:
        yield folded_group(f"Noch {format_count(len(related) - OPEN_ROWS, 'Vorgang', 'Vorgänge')}", _related_table("Weitere Vorgänge, Fortsetzung", related[OPEN_ROWS:]))


def _related_table(caption: str, related: Sequence[Mapping[str, Any]]) -> Html:
    return _NAMED_ABOVE.render(state=attrs({"class": "named-above"}), table=data_table(caption, [Column("Vorgang"), Column("Art"), Column("Drucksachen", spare=True)], (
        (official_title(row["title"] or "Ohne Titel", clamp=True), row["type"] or "nicht erfasst", ", ".join(row["documents"]) or "nicht erfasst") for row in related)))


def _vorgang(vorgang_id: str) -> Html:
    text = f"DIP, Vorgang {vorgang_id}"
    try:
        address = votes_feature.dip_vorgang_url(vorgang_id)
    except ValueError:  # no page of DIP belongs to an id that is not a number
        return reference_slip(Reference(text))
    return reference_slip(Reference(text, href(source_url(address, "bundestag-dip"))))


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def write_bill_pages(
    output_dir: Path,
    bills: list[dict[str, Any]],
    mp_lookup: dict[str, str] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    newest: shell.Sitting | None = None,
) -> dict[str, Any]:
    """One page per law, the list, and data/bills.json; pages of laws that are gone
    are deleted. An empty data set gives a usable empty list."""
    bills_dir = output_dir / "bills"
    bills_dir.mkdir(parents=True, exist_ok=True)
    expected_pages = {f"{bill['slug']}.html" for bill in bills}
    for stale_page in bills_dir.glob("bill-*.html"):
        if stale_page.name not in expected_pages:
            stale_page.unlink()
    for bill in bills:
        (bills_dir / f"{bill['slug']}.html").write_text(render_bill_detail(bill, mp_lookup, coverage, newest), encoding="utf-8")
    (bills_dir / "index.html").write_text(render_bills_index(bills, newest), encoding="utf-8")
    data_path = output_dir / "data" / "bills.json"
    data_path.write_text(json.dumps(bills, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "count": len(bills),
        "index_path": bills_dir / "index.html",
        "data_path": data_path,
    }
