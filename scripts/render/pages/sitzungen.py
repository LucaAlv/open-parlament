"""overview.html: every Sitzung with a Dossier by Wahlperiode, and the sittings the
data leaves out. ``build_site.read_sitting_rows`` reads the rows."""
from __future__ import annotations

from typing import Any, Mapping, Sequence

import derive
import sitting_coverage
from derive import V1_FIRST_WAHLPERIODE
from render_html import HeadingParts, format_count, format_date, format_int, listed_label_and_title, safe_href, split_heading
from site_store import AgendaItem, Listed, StoredSitting
from sitting_coverage import EXCLUSION_REASONS
from stable_ids import protocol_wahlperiode

from .. import shell
from ..common import dossier_path
from ..components.controls import button, button_row, search_field
from ..components.lists import Row, folded_group, period_heading, prose, result_count, rows
from ..components.provenance import Reference, gap, origin_line
from ..markup import Html, Template, attrs, href, join

_BODY = Template(
    "lead filters count notes excluded groups no_results",
    "{lead}{filters}{count}{notes}{excluded}<div data-sittings>{groups}{no_results}</div>",
)
_FILTERS = Template(
    "search periods",
    """<div class="filters">{periods}{search}</div>
<noscript><p class="note">Filter und Suche brauchen JavaScript. Ohne JavaScript stehen hier alle Sitzungen, und die Suche des Browsers findet jede Nummer.</p></noscript>""",
)
_GROUP = Template("state heading rows", "<section {state}>{heading}{rows}</section>")
_NO_RESULTS = Template("gap", "<div data-no-results hidden>{gap}</div>")
_DETAILS = Template("topics facts source", '{topics}<div class="row-facts"><p class="note">{facts}</p>{source}</div>')
_TOPICS = Template("topics", '<ul class="topics" role="list" aria-label="Die meisten Reden">{topics}</ul>')
_TOPIC = Template("subject count context", '<li><span class="topic">{subject}</span> <span class="topic-count">{count}</span>{context}</li>')
_CONTEXT = Template("context", ' <span class="context">{context}</span>')
_COVERAGE = Template("text", '<p class="note">{text}</p>')
_EXCLUDED = Template("reason detail", '<p>{reason}</p><p class="note">{detail}</p>')

LEAD = (
    "Jede Sitzung mit einem Dossier, nach Wahlperiode, neueste zuerst. Ein Dossier zeigt Tagesordnung, Reden, "
    "Drucksachen und namentliche Abstimmungen einer Sitzung. Unter jeder Sitzung stehen hier bis zu drei "
    "Tagesordnungspunkte mit den meisten Reden."
)
DATA_NOTE = "Maßgeblich ist das Plenarprotokoll des Bundestages; Daten des DIP ergänzen jede Sitzung."


def page(
    sittings: Sequence[StoredSitting],
    listed: Listed | None,
    *,
    newest: shell.Sitting | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    exclusions: Sequence[Mapping[str, Any]] = (),
    warnings: Mapping[str, int] | None = None,
) -> Html:
    """``sittings`` newest first, ``exclusions`` in sitting order, as
    ``site_store`` gives them. ``listed`` is DIP's list, None for a build
    without the whole of it. ``warnings`` counts the parser's warnings per
    protocol id; the store does not hold them yet (A4 slice 3)."""
    lead = prose([LEAD])
    # What the count leaves out stands beside it (DESIGN.md Layout, First rows first).
    texts = coverage_notes(listed, coverage)
    notes = _COVERAGE.render(text=" ".join(texts)) if texts else join(())
    excluded = _excluded_sittings(exclusions) if exclusions else join(())
    return shell.page(
        title="open-parlament · Sitzungen",
        heading="Sitzungen",
        body=_body(sittings, warnings or {}, lead, notes, excluded) if sittings else join((
            lead, notes, excluded, gap("Keine Sitzungen", "In diesem Build gibt es noch keine Sitzung mit Dossier."))),
        data_note=DATA_NOTE,
        active="overview",
        stand=shell.stand_line(newest),
    )


def _body(sittings: Sequence[StoredSitting], warnings: Mapping[str, int], lead: Html, notes: Html, excluded: Html) -> Html:
    groups: dict[str, list[StoredSitting]] = {}
    for sitting in sittings:
        groups.setdefault(protocol_wahlperiode(sitting.number), []).append(sitting)
    periods = sorted(groups, key=period_sort_key)
    return _BODY.render(
        lead=lead,
        filters=_filters({period: len(groups[period]) for period in periods}) if len(sittings) > 1 else "",
        count=result_count(
            len(sittings), "Sitzung mit Dossier", "Sitzungen mit Dossier",
            data={"data-sitting-count": True}),
        notes=notes,
        excluded=excluded,
        groups=join(
            _GROUP.render(
                state=attrs({"data-wahlperiode": period}),
                heading=period_heading(f"{period}. Wahlperiode" if period.isdigit() else "Wahlperiode unbekannt"),
                rows=rows(_row(sitting, warnings.get(sitting.id, 0)) for sitting in groups[period]),
            )
            for period in periods
        ),
        no_results=_NO_RESULTS.render(gap=gap(
            "Keine Treffer", "Keine Sitzung mit Dossier passt zu dieser Auswahl.", way_back=("Auswahl aufheben", href("overview.html")))),
    )


def period_sort_key(period: str) -> tuple[int, int, str]:
    """Wahlperioden newest first, by number: as text, "9" stands above "21". The
    group of numbers that name none ("unbekannt") comes last."""
    if period.isdigit():
        return (0, -int(period), "")
    return (1, 0, period)


def coverage_notes(listed: Listed | None, coverage: sitting_coverage.SittingCoverage) -> list[str]:
    """What the page leaves out, and how many Sitzungen DIP lists."""
    notes = [coverage.since(V1_FIRST_WAHLPERIODE).sentence(f"seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode")]
    if listed is not None and listed.number:
        newest = f"{listed.number} vom {format_date(listed.date)}" if listed.date else listed.number
        notes.append(f"Der DIP-Katalog führt {format_count(listed.count, 'Sitzung', 'Sitzungen')}, die neueste ist {newest}.")
    return [note for note in notes if note]


def _filters(counts: Mapping[str, int]) -> Html:
    """site.js narrows the list by both. One Wahlperiode leaves nothing to choose.
    From seven options on, DESIGN.md (Controls, Filters) asks for a select."""
    options = [("", f"Alle ({format_int(sum(counts.values()))})")]
    options += [
        # The row's own label says "Nach Wahlperiode": the number is enough, and five buttons fit two lines of a phone.
        (period, f"{f'{period}.' if period.isdigit() else 'Unbekannt'} ({format_int(count)})")
        for period, count in counts.items()
    ]
    return _FILTERS.render(
        periods=button_row("Nach Wahlperiode", (
            button(label, pressed=not period, data={"data-wahlperiode-button": period}) for period, label in options
        )) if len(counts) > 1 else "",
        search=search_field("Nach Nummer oder Datum suchen, etwa 21/84 oder 12.06.2026", "sitzung", data={"data-sitting-search": True}),
    )


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------


def _row(sitting: StoredSitting, warnings: int) -> Row:
    return Row(
        date=sitting.date,
        title=_title(sitting),
        target=href(dossier_path(sitting.number)),
        details=_DETAILS.render(facts=sitting_facts(sitting, warnings), topics=_topics(sitting), source=_source(sitting)),
        data={"data-sitting": _search_text(sitting)},
    )


def _title(sitting: StoredSitting) -> str:
    return f"Sitzung {sitting.number}"


def _search_text(sitting: StoredSitting) -> str:
    """What the search reads: the title and the date, as the row prints them."""
    return f"{_title(sitting)} {format_date(sitting.date)}" if sitting.date else _title(sitting)


def sitting_facts(sitting: StoredSitting, warnings: int) -> str:
    facts = [
        format_count(sitting.item_count, "Tagesordnungspunkt", "Tagesordnungspunkte"),
        format_count(sitting.speech_count, "Rede", "Reden"),
        format_count(sitting.document_count, "Drucksache", "Drucksachen"),
    ]
    if sitting.distributed:
        facts.append(f"Protokoll verteilt am {format_date(sitting.distributed)}")
    if warnings:
        facts.append(format_count(warnings, "Warnung", "Warnungen") + " bei der Auswertung")
    return " · ".join(facts)


def busiest_items(sitting: StoredSitting) -> list[AgendaItem]:
    """The three items with the most Reden, without those that had none."""
    return [item for item in derive.busiest_items(sitting.items, limit=3) if item.speech_count]


def _topics(sitting: StoredSitting) -> Html:
    items = busiest_items(sitting)
    if not items:
        return join(())
    topics = [(item, _topic(item)) for item in items]
    return _TOPICS.render(topics=join(
        _TOPIC.render(
            subject=topic.subject, count=format_count(item.speech_count, "Rede", "Reden"),
            context=_CONTEXT.render(context=topic.context) if topic.context else "")
        for item, topic in topics
    ))


def _topic(item: AgendaItem) -> HeadingParts:
    """What the item is about and what it was on for. The Dossier gives its
    heading in full. "Berichtigung" is a note the XML prints after the sitting,
    not a subject."""
    heading = None if (item.heading or "").strip() == "Berichtigung" else item.heading
    _, title = listed_label_and_title({"top_id": item.top_id, "heading": heading})
    return split_heading(title)


def _source(sitting: StoredSitting) -> Html:
    """The Plenarprotokoll itself; nothing where no address passes the allowlist."""
    links = [Reference(label, href(url)) for label, url in (("PDF", safe_href(sitting.pdf_url)), ("XML", safe_href(sitting.xml_url))) if url]
    return origin_line(*links, label=f"BT-PlPr. {sitting.number}") if links else join(())


# ---------------------------------------------------------------------------
# Excluded sittings
# ---------------------------------------------------------------------------


def _excluded_sittings(exclusions: Sequence[Mapping[str, Any]]) -> Html:
    """The record (``site_store.coverage_exclusions``, in sitting order) newest
    first (DESIGN.md, Lists). Without an entry the page prints nothing, since an
    empty record does not mean that no sitting is missing."""
    absent = "Diese Sitzung steht" if len(exclusions) == 1 else "Diese Sitzungen stehen"
    return folded_group(
        format_count(len(exclusions), "ausgeschlossene Sitzung", "ausgeschlossene Sitzungen") + " (alle Wahlperioden)",
        prose([
            f"{absent} nicht im Datenbestand. Andere Sitzungen ohne Dossier, etwa aus früheren Wahlperioden oder "
            "noch nicht abgerufene, sind hier nicht aufgeführt."
        ]) + rows(
            Row(
                date=entry["date"] or None,
                title=f"Sitzung {entry['document_number']}",
                details=_EXCLUDED.render(reason=EXCLUSION_REASONS[entry["reason"]], detail=entry["reason_detail"]),
                data={"data-excluded-sitting": entry["document_number"]},
            )
            for entry in reversed(exclusions)
        ),
        level=2,
        quiet=True,
        data={"data-excluded-sittings": True},
    )
