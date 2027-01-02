"""What a returning visitor meets first, on Home and on Aktuell: the next planned Sitzungswoche and the
newest roll-call vote (DESIGN.md "Return mode rules")."""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any, Mapping, Sequence

from features import votes as votes_feature
from sitzungskalender import INDEX_URL, gap_sentence, next_sitting_state, planned_end, range_text
from weekly import Week, week_label

from .components.provenance import gap
from .components.vote_lead import vote_lead
from .components.votes import Counts
from .markup import Html, Template, attrs, href, join

_LINE = Template(
    "state lead range week calendar gap",
    '<p {state}><span data-next-sitting-lead>{lead}</span> <b data-next-sitting-range>{range}</b> '
    '<span data-next-sitting-kw>{week}</span>, laut <a href="{calendar}">Sitzungskalender</a><span data-next-sitting-gap>{gap}</span></p>',
)
_TIME = Template("iso text", '<time datetime="{iso}">{text}</time>')
_PLANNED = Template("end newest", "Geplant ist die Sitzungswoche bis {end}, die neueste ausgewertete Sitzung ist vom {newest}.")
_NOTE = Template("text", '<p class="note">{text}</p>')
_NO_VOTE = Template("anchor gap note", '<section id="{anchor}" class="stack">{gap}{note}</section>')


def next_sitting_line(weeks: Sequence[dict[str, Any]], *, shown_week: Week, today: date) -> Html:
    """The next planned Sitzungswoche; nothing when no planned week ends on or after the shown one.

    With at least one planned week the line and its data always stand on the page, and site.js picks the
    week for the reader's own date: a page is read long after its build. The text here is what a reader
    without JavaScript gets, for the build date (``sitzungskalender.next_sitting_state``)."""
    if not weeks:
        return join(())
    monday = date.fromisocalendar(*shown_week, 1)
    state = next_sitting_state(list(weeks), shown_week=shown_week, today=today)
    week, label = state["week"], f"KW {shown_week[1]}"
    return _LINE.render(
        state=attrs({
            "class": "next-sitting", "hidden": state["hidden"],
            "data-sitzungswochen": json.dumps(list(weeks), ensure_ascii=False, separators=(",", ":")),
            "data-shown-week": monday.isoformat(), "data-shown-end": (monday + timedelta(days=6)).isoformat(), "data-shown-kw": label,
        }),
        lead=state["lead"],
        range=join((
            _TIME.render(iso=week["mon"], text=week["start"]) if week["start"] else "", week["sep"],
            _TIME.render(iso=week["fri"], text=week["end"]))) if week else "",
        week=f"({week['kw']})" if week else "",
        calendar=href(INDEX_URL),
        gap=gap_sentence(label, state["gap"]),
    )


def week_heading(week: Week, *, is_newest: bool) -> str:
    """The period the page shows. ``is_newest`` is False for a week chosen with --week while a newer
    one has a Dossier; "Letzte Sitzungswoche" would be false for it."""
    return f"{'Letzte' if is_newest else 'Ausgewählte'} Sitzungswoche: {week_label(week)}"


def planned_note(cache: dict[str, Any] | None, week: Week, newest: date) -> Html | None:
    """For a week planned to go on after its ``newest`` stored Sitzung, what is planned and what is
    stored; None for any other week. It stays true however late it is read, and names the newest
    Sitzung only, because an earlier one of the week can be missing."""
    end = planned_end(cache, week)
    if end is None or end <= newest:
        return None
    return _PLANNED.render(
        end=_TIME.render(iso=end.isoformat(), text=range_text(end, end)),
        newest=_TIME.render(iso=newest.isoformat(), text=f"{newest:%d.%m.%Y}"))


def newest_vote_lead(row: Mapping[str, Any] | None, *, anchor: str, note: str = "", level: int = 2) -> Html:
    """``row``: the newest vote of the votes archive (``features.votes.newest_vote``), None for a store
    without one. ``note``: what the page adds on the votes of its week."""
    if row is None:
        return _NO_VOTE.render(
            anchor=anchor, note=_NOTE.render(text=note) if note else "",
            gap=gap("Keine namentliche Abstimmung", "In diesem Build gibt es noch keine namentliche Abstimmung."))
    vote = row["vote"]
    total = vote.get("total") or {}
    target = str(row.get("href") or "").removeprefix("../")
    return vote_lead(
        date=votes_feature.vote_day(vote),
        verdict=votes_feature.verdict(vote),
        title=vote.get("title") or vote.get("topic") or "Ohne Titel",
        target=href(target) if target else None,
        counts=Counts(*(total.get(kind) for kind in ("yes", "no", "abstain", "absent"))),
        inverted=vote.get("inverted") is True,
        notes=(*votes_feature.verdict_notes(vote), *([note] if note else [])),
        anchor=anchor,
        level=level,
    )
