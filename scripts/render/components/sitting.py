"""The parts of a page about one Sitzung: the ranking of its Tagesordnungspunkte, one of them, its Drucksachen."""
from __future__ import annotations

from typing import Iterable, NamedTuple

from ..markup import Html, Template, Url, attrs, join
from .lists import official_title


class Ranked(NamedTuple):
    """A Tagesordnungspunkt in the ranking. ``title`` is what it is about and ``context`` what it was
    on for: an Antrag's title is the wording of whoever tabled it, so it never stands alone."""

    label: str
    title: str
    context: str
    target: Url
    count: int
    text: str


_RANKING = Template("rows", '<ol class="ranking" role="list" data-component="ranking">{rows}</ol>')
_RANKED = Template(
    "target label title context text count of",
    '<li class="share neutral"><a href="{target}">{label}{title}</a>{context}<p class="share-text">{text}</p>'
    '<div class="share-line" aria-hidden="true"><i style="--n:{count};--of:{of}"></i></div></li>',
)
_LABEL = Template("label", '<span class="lab">{label}</span> ')
_CONTEXT = Template("context", '<p class="note">{context}</p>')


def ranking(rows: Iterable[Ranked], *, of: int) -> Html:
    """The rows in the order given, each with its share ``of`` all Reden as a line and in words."""
    rows = list(rows)
    if any(not 0 <= row.count <= of for row in rows) or not of:
        raise ValueError(f"a count is no share of {of}")
    return _RANKING.render(rows=join(
        _RANKED.render(
            target=row.target, label=_LABEL.render(label=row.label) if row.label else "", title=official_title(row.title, clamp=True),
            context=_CONTEXT.render(context=row.context) if row.context else "", text=row.text, count=row.count, of=of)
        for row in rows))


_ITEM = Template("state title parts", '<section {state} data-component="item"><h2>{title}</h2>{parts}</section>')


def item(title: str | Html, *parts: Html, anchor: str | None = None) -> Html:
    """One Tagesordnungspunkt on the ground. ``anchor`` is the id other pages link."""
    return _ITEM.render(state=attrs({"class": "item", **({} if anchor is None else {"id": anchor})}), title=title, parts=join(parts))


_PAPERS = Template("items", '<ul class="papers" role="list" data-component="papers">{items}</ul>')
_PAPER = Template("state body", "<li {state}>{body}</li>")
_PAPER_LINK = Template("target label", '<a href="{target}">{label}</a>')
_PAPER_NAME = Template("label", "<span>{label}</span>")

#: A label this long ("BR-Drs. 256/1/26") does not fit a column for "21/12345".
WIDE_LABEL = 9


def papers(items: Iterable[tuple[str, Url | None]]) -> Html:
    """Drucksachen as a grid of numbers, all visible. One without an address is no target, and its row
    is lower (the Protokolle of Wahlperioden 18 and 19 print most without)."""
    return _PAPERS.render(items=join(
        _PAPER.render(state=attrs({"class": "wide"} if len(label) > WIDE_LABEL else {}),
                      body=_PAPER_NAME.render(label=label) if target is None else _PAPER_LINK.render(target=target, label=label))
        for label, target in items))
