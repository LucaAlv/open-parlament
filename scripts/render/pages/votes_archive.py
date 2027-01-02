"""votes/index.html: every roll-call vote of the store, newest first."""
from __future__ import annotations

import json
from itertools import groupby
from typing import Any, Mapping, Sequence

import dip_text
import politikfelder
from features import votes as votes_feature
from render_html import format_count, format_date, format_int

from .. import shell
from ..components.controls import button, button_row
from ..components.lists import Row, period_heading, result_count, rows, tag_list
from ..components.provenance import gap
from ..markup import Html, Template, href, join, trusted

_BODY = Template(
    "source filters count months no_results",
    """<p>Jede namentliche Abstimmung der erfassten Sitzungen, neueste zuerst.</p>
{source}{filters}{count}<div data-archive>{months}{no_results}</div>""",
)
# Beside the list, not beside the buttons: the rows name Politikfelder without JavaScript and on paper too.
_SOURCE = Template("", '<p class="note">Das Politikfeld folgt dem DIP-Sachgebiet des Vorgangs, zu dem die Abstimmung gehört.</p>')
_FILTERS = Template(
    "filters",
    """<div class="filters">{filters}</div>
<noscript><p class="note">Die Filter brauchen JavaScript. Ohne JavaScript stehen hier alle Abstimmungen.</p></noscript>""",
)
_FILTER = Template("buttons note", '<div class="filter">{buttons}{note}</div>')
_NOTE = Template("text", '<p class="note">{text}</p>')
_NO_RESULTS = Template("gap", "<div data-no-results hidden>{gap}</div>")
_DETAILS = Template("result facts tags", '<p>{result}</p><p class="note">{facts}</p>{tags}')
_ABWEICHLER = Template("count", "<b>{count} anders als die Mehrheit der eigenen Fraktion oder Gruppe</b>")

DATA_NOTE = (
    "Die Liste umfasst die namentlichen Abstimmungen der Sitzungen in der Datenbank dieses Builds, "
    "also nur Sitzungen mit Dossier; sie enthält nicht jede Sitzung des DIP."
)


#: As many Sitzungen the note on missing votes names before it counts the rest.
NAMED_SITTINGS = 5
_LINK = Template("target label", '<a href="{target}">{label}</a>')


def page(votes: Sequence[Mapping[str, Any]], newest: shell.Sitting | None, *,
         unfinished: Sequence[str] = (), exclusions: Sequence[Mapping[str, Any]] = ()) -> Html:
    """``votes`` are the rows of ``build_site.votes_archive_rows``, in order.
    ``newest`` is the store's newest Sitzung. ``unfinished`` are the Sitzungen whose
    votes are not fully fetched, newest first, ``exclusions`` those the store leaves
    out whole."""
    return shell.page(
        title="open-parlament · Abstimmungen",
        heading="Abstimmungen",
        body=_body(votes, _missing(unfinished, exclusions)) if votes else gap(
            "Keine namentlichen Abstimmungen",
            "In den erfassten Sitzungen wurden noch keine namentlichen Abstimmungen erkannt.",
        ) + _missing(unfinished, exclusions),
        data_note=DATA_NOTE,
        depth=1,
        active="votes",
        stand=shell.stand_line(newest),
    )


def _missing(unfinished: Sequence[str], exclusions: Sequence[Mapping[str, Any]]) -> Html:
    """What the list lacks, beside the count it qualifies, or nothing."""
    notes = []
    if unfinished:
        named, rest = unfinished[:NAMED_SITTINGS], len(unfinished) - NAMED_SITTINGS
        which = (f"der Sitzung {named[0]} sind noch nicht vollständig abgerufen" if len(unfinished) == 1 else
                 f"von {format_int(len(unfinished))} Sitzungen sind noch nicht vollständig abgerufen: {', '.join(named)}"
                 + (f" und {format_int(rest)} weiteren" if rest > 0 else ""))
        notes.append(gap("Liste unvollständig", f"Die namentlichen Abstimmungen {which}."))
    if exclusions:
        numbers = dip_text.join_with_und([entry["document_number"] for entry in reversed(exclusions)])
        said = (f"Sitzung {numbers} steht nicht im Datenbestand. Hatte sie namentliche Abstimmungen, fehlen sie hier." if len(exclusions) == 1 else
                f"Die Sitzungen {numbers} stehen nicht im Datenbestand. Hatten sie namentliche Abstimmungen, fehlen sie hier.")
        notes.append(_NOTE.render(text=join([said, _LINK.render(target=href("../overview.html"), label="Warum, steht bei den Sitzungen")], " ") + "."))
    return join(notes)


def _body(votes: Sequence[Mapping[str, Any]], missing: Html) -> Html:
    return _BODY.render(
        source=_SOURCE.render() if any(tag != politikfelder.UNTAGGED for vote in votes for tag in vote["politikfelder"]) else "",
        filters=_filters(votes),
        count=result_count(len(votes), "Abstimmung", "Abstimmungen", data={"data-archive-count": True, "data-total": len(votes)}) + missing,
        months=join(
            period_heading(month, data={"data-month": month}) + rows(_row(vote) for vote in group)
            for month, group in groupby(votes, key=lambda vote: vote["month"])
        ),
        no_results=_NO_RESULTS.render(gap=gap(
            "Keine Treffer", "Keine Abstimmungen für die gewählte Auswahl.", way_back=("Auswahl aufheben", href("index.html")))),
    )


# ---------------------------------------------------------------------------
# Filters: site.js combines the buttons, "or" within a group, "and" across both
# ---------------------------------------------------------------------------


def _filters(votes: Sequence[Mapping[str, Any]]) -> Html:
    present = {tag for vote in votes for tag in vote["politikfelder"]}
    felder = [(name, name) for name in politikfelder.POLITIKFELDER if name in present]
    if felder and politikfelder.UNTAGGED in present:
        felder.append((politikfelder.UNTAGGED, "Ohne Politikfeld"))
    fraktionen = sorted(
        {name for vote in votes for name in vote["fraction_positions"]},
        key=lambda name: (name == "fraktionslos", name),
    )
    groups = []
    if felder:
        groups.append(_filter("Nach Politikfeld", "data-politikfeld-chip", felder))
    if fraktionen:
        groups.append(_filter(
            "Nach Fraktion (Ja-Mehrheit)", "data-fraktion-chip", [(name, name) for name in fraktionen],
            "Zeigt Abstimmungen mit einer Ja-Mehrheit der gewählten Fraktion. Bei Ablehnungsempfehlungen "
            "zählt stattdessen die Nein-Mehrheit als Unterstützung des Antrags.",
        ))
    return _FILTERS.render(filters=join(groups)) if groups else join(())


def _filter(label: str, hook: str, options: Sequence[tuple[str, str]], note: str = "") -> Html:
    return _FILTER.render(
        buttons=button_row(label, (button(text, pressed=False, data={hook: value}) for value, text in options)),
        note=_NOTE.render(text=note) if note else "",
    )


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------


def _row(row: Mapping[str, Any]) -> Row:
    vote = row["vote"]
    data = {
        "data-row": True,
        "data-month": row["month"],
        "data-fraktion-positions": json.dumps(row["fraction_positions"], ensure_ascii=False),
        "data-politikfelder": json.dumps(row["politikfelder"], ensure_ascii=False),
    }
    # Counted only where every group's Einzelstimmen are complete, so a row
    # without the attribute never stands for zero.
    if row["abweichler"] is not None:
        data["data-abweichler"] = row["abweichler"]
    return Row(
        date=vote["date"][:10] if format_date(vote.get("date")) else None,  # format_date reads the day alone
        title=vote.get("title") or vote.get("topic") or "Ohne Titel",
        target=href(row["href"]),
        details=_details(row),
        data=data,
    )


def _details(row: Mapping[str, Any]) -> Html:
    vote = row["vote"]
    documents = votes_feature.render_document_links(
        vote.get("document_numbers") or [], row["document_links"], row["document_chambers"])
    facts: list[str] = [row["procedure_type"]]
    if documents:
        facts.append("Drucksachen " + trusted(documents, "features.votes escapes each number and checks each link"))
    if row["abweichler"]:
        facts.append(_ABWEICHLER.render(count=format_count(row["abweichler"], "stimmt", "stimmen")))
    felder = [tag for tag in row["politikfelder"] if tag != politikfelder.UNTAGGED]
    return _DETAILS.render(
        result=trusted(votes_feature.render_result_badge(vote), "features.votes escapes the outcome and its note"),
        facts=join(facts, " · "),
        tags=tag_list("Politikfelder", felder) if felder else "",
    )
