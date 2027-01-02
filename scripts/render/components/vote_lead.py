"""The newest roll-call vote where a visitor arrives, on Home and Aktuell."""
from __future__ import annotations

from typing import Iterable

from ..markup import Html, Template, Url, attrs, join
from .lists import day, official_title
from .votes import Counts, strip

_LEAD = Template(
    "state label verdict title strip notes",
    '<section {state} data-component="vote-lead">{label}{verdict}{title}{strip}{notes}</section>',
)
#: Heading level -> the line that names the vote's date.
_LABELS = {
    2: Template("day", '<h2 class="vote-lead-label">Letzte namentliche Abstimmung: {day}</h2>'),
    3: Template("day", '<h3 class="vote-lead-label">Letzte namentliche Abstimmung: {day}</h3>'),
}
_VERDICT = Template("words", '<p class="vote-lead-verdict">{words}</p>')
_TITLE = Template("target title", '<p class="vote-lead-title"><a href="{target}">{title}</a></p>')
_PLAIN_TITLE = Template("title", '<p class="vote-lead-title">{title}</p>')
_NOTE = Template("text", '<p class="note">{text}</p>')


def vote_lead(
    *, date: str, verdict: str | None, title: str, target: Url | None, counts: Counts, inverted: bool,
    notes: Iterable[str | Html] = (), level: int = 2, anchor: str | None = None,
) -> Html:
    """``verdict`` names its subject ("Antrag abgelehnt"), None where no source gives a result: a note
    then says why. ``inverted`` is False for a vote whose direction is not established too: the strip
    shows what was cast, and the note says that its meaning is not known. A count the source did not
    give leaves the strip out, with a sentence in its place."""
    known = None not in counts
    return _LEAD.render(
        state=attrs({"class": "vote-lead", **({} if anchor is None else {"id": anchor})}),
        label=_LABELS[level].render(day=day(date)),
        verdict="" if verdict is None else _VERDICT.render(words=verdict),
        title=(_PLAIN_TITLE.render(title=official_title(title, clamp=True)) if target is None
               else _TITLE.render(target=target, title=official_title(title, clamp=True))),
        strip=strip(counts, direction="inverted" if inverted else "direct") if known else "",
        notes=join(_NOTE.render(text=text) for text in (*([] if known else ["Die Stimmenzahlen sind nicht vollständig überliefert."]), *notes)),
    )
