"""Rows, names and the small text parts of a page."""
from __future__ import annotations

from datetime import date
from typing import Iterable, Mapping, NamedTuple

from render_html import format_date, format_int

from ..common import fraktion_slug
from ..markup import Html, Template, Url, attrs, join
from .provenance import Reference, legal_basis
from .unsettled import UnsettledVoteState

#: An official title longer than this is set at reading size, not as a heading.
LONG_TITLE = 140


# ---------------------------------------------------------------------------
# Titles and rows
# ---------------------------------------------------------------------------

_TITLE = Template("state text", '<span {state} data-component="title">{text}</span>')
# Safari drops a list whose bullets are hidden, unless its role is named.
_ROWS = Template("items", '<ul class="rows" role="list" data-component="rows">{items}</ul>')
_ROW = Template("state day title details mark", '<li {state}>{day}<div class="vrow-body">{title}{details}</div>{mark}</li>')
_MARK = Template("mark", '<div class="mark">{mark}</div>')
_DAY = Template("iso day", '<time datetime="{iso}">{day}</time>')
_NO_DAY = Template("", "<span>ohne Datum</span>")
_DETAILS = Template("details", "<div>{details}</div>")
#: Heading level of a row's title -> its template.
_ROW_TITLES = {
    3: Template("title", '<h3 class="vrow-title">{title}</h3>'),
    4: Template("title", '<h4 class="vrow-title">{title}</h4>'),
}
_ROW_LINK = Template("target title", '<a href="{target}">{title}</a>')
_PERIOD = Template("state text", '<h2 {state} data-component="period">{text}</h2>')


def official_title(text: str, *, clamp: bool) -> Html:
    """A title as the source words it. ``clamp`` cuts it to four lines, for lists
    and tables; its own page always shows all of it."""
    classes = ["official", *(["long"] if len(text) > LONG_TITLE else []), *(["clamp"] if clamp else [])]
    return _TITLE.render(state=attrs({"class": " ".join(classes)}), text=text)


class Row(NamedTuple):
    """``date`` is ISO, or None where the source gives none. ``details`` stands
    below the title, such as a strip. ``mark`` is the one short fact of a row
    that has no more to say, such as a member's Stimme: it stands between the date
    and the title, so that the marks of a list form a column. ``data`` holds the
    ``data-*`` attributes a script selects or reads the row by."""

    date: str | None
    title: str
    target: Url | None = None
    details: Html | None = None
    data: Mapping[str, object] | None = None
    mark: Html | None = None


def day(value: str) -> Html:
    """An ISO date as the site writes it."""
    iso = date.fromisoformat(value).isoformat()
    return _DAY.render(iso=iso, day=format_date(iso))


def _row(row: Row, level: int) -> Html:
    title = official_title(row.title, clamp=True)
    return _ROW.render(
        state=attrs({"class": "vrow" if row.mark is None else "vrow marked", **(row.data or {})}),
        day=_NO_DAY.render() if row.date is None else day(row.date),
        title=_ROW_TITLES[level].render(title=title if row.target is None else _ROW_LINK.render(target=row.target, title=title)),
        details="" if row.details is None else _DETAILS.render(details=row.details),
        # After the title: whoever moves from heading to heading hears a row's mark behind its own title.
        mark="" if row.mark is None else _MARK.render(mark=row.mark),
    )


def rows(items: Iterable[Row], *, level: int = 3) -> Html:
    """A list in the order given, newest first by convention, date first. Over
    about 50 rows, call it once per period under a ``period_heading``. Each title
    is a heading of ``level``, one below the heading the list stands under."""
    return _ROWS.render(items=join(_row(item, level) for item in items))


def period_heading(text: str, *, data: Mapping[str, object] | None = None) -> Html:
    return _PERIOD.render(state=attrs({"class": "period", **(data or {})}), text=text)


_FOLDED = Template("state title body", '<details {state} data-component="folded-group"><summary>{title}</summary>{body}</details>')
_FOLDED_TITLES = {2: Template("title", "<h2>{title}</h2>"), 3: Template("title", "<h3>{title}</h3>")}


def folded_group(
    title: str, body: Html, *, level: int = 3, is_open: bool = False, quiet: bool = False, data: Mapping[str, object] | None = None,
) -> Html:
    """One group of a long list, such as a Wahlperiode, that the reader opens.
    ``title`` says what it holds and how much, since that is all a closed one
    shows. A ``quiet`` one is a remark on the list below it, not a part of it."""
    return _FOLDED.render(
        state=attrs({"class": "fold quiet" if quiet else "fold", "open": is_open, **(data or {})}), title=_FOLDED_TITLES[level].render(title=title), body=body)


# ---------------------------------------------------------------------------
# Fraktionen: name, tally, share
# ---------------------------------------------------------------------------

_FRAKTION = Template("state name", '<span {state} data-component="fraktion"><i class="fbar" aria-hidden="true"></i>{name}</span>')
_TALLY = Template(
    "fraktion name ticks count scale",
    '<div class="who {fraktion}" data-component="tally">{name}{ticks}<p class="who-count">{count}</p>{scale}</div>',
)
_TICKS = Template("ticks", '<div class="ticks" aria-hidden="true">{ticks}</div>')
_TICK = Template("", "<i></i>")
_SCALE = Template("scale noun", '<p class="who-scale">ein Strich je angefangene {scale} {noun}</p>')
_SHARE = Template(
    "state name text value of",
    '<div {state} data-component="share">{name}<p class="share-text">{text}</p>'
    '<div class="share-line" aria-hidden="true"><i style="--n:{value};--of:{of}"></i></div></div>',
)
_WHO_SPOKE = Template("items", '<ul class="who-spoke" role="list" aria-label="Wer sprach" data-component="fraktion-counts">{items}</ul>')
_SPOKE = Template("name count", "<li>{name} <b>{count}</b></li>")
_SHARE_NAME = Template("name", '<p class="share-name">{name}</p>')


def fraktion_name(name: str, *, large: bool = False) -> Html:
    """A Fraktion's colour as a bar, always beside its name."""
    return _FRAKTION.render(state=attrs({"class": f"frak {'frak-large ' if large else ''}f-{fraktion_slug(name)}"}), name=name)


def fraktion_counts(counts: Iterable[tuple[str, int]]) -> Html:
    """Who spoke how often in one debate, in one line that wraps: bar, name, count."""
    return _WHO_SPOKE.render(items=join(_SPOKE.render(name=fraktion_name(name), count=format_int(count)) for name, count in counts))


def tally(fraktion: str, count: int, singular: str, plural: str, *, scale: int = 1) -> Html:
    """One tick per ``scale`` started, gathered in fives, then the count in words.
    A scale other than 1 is printed in the row."""
    number = f"{format_int(count)} {singular if count == 1 else plural}"
    if isinstance(count, bool) or count < 0 or scale < 1:
        raise ValueError(f"a tally counts from 0 up, not {count!r} at a scale of {scale!r}")
    ticks = -(-count // scale)
    return _TALLY.render(
        fraktion=f"f-{fraktion_slug(fraktion)}",
        name=fraktion_name(fraktion),
        ticks=_TICKS.render(ticks=join(_TICK.render() for _ in range(ticks))) if ticks else "",
        count=number,
        scale="" if scale == 1 else _SCALE.render(scale=scale, noun=plural),
    )


def share_line(name: str, value: int, of: int, text: str, *, fraktion: bool = False) -> Html:
    """A line as long as ``value`` is of ``of``, with the share in words beside
    it. ``fraktion`` draws it in that Fraktion's colour; any other is neutral."""
    if not 0 <= value <= of or of == 0:
        raise ValueError(f"{value} is no share of {of}")
    return _SHARE.render(
        state=attrs({"class": f"share f-{fraktion_slug(name)}" if fraktion else "share neutral"}),
        name=fraktion_name(name) if fraktion else _SHARE_NAME.render(name=name),
        text=text,
        value=value,
        of=of,
    )


# ---------------------------------------------------------------------------
# Text parts
# ---------------------------------------------------------------------------

_OUTCOME = Template("words", '<b class="outcome" data-component="outcome">{words}</b>')
_TAGS = Template("label tags", '<p class="tags" data-component="tags">{label}: {tags}</p>')
_RESULTS = Template("state text", '<p {state} data-component="result-count" aria-live="polite">{text}</p>')
_COUNTS = Template("state groups", '<p {state} data-component="group-counts" aria-live="polite" aria-atomic="true">{groups}</p>')
_COUNT = Template("label state count", '{label}: <b {state}>{count}</b>')
_COUNT_LINK = Template("target count", '<a href="{target}">{count}</a>')
_FACTS = Template("items", '<dl class="facts" data-component="facts">{items}</dl>')
_FACT = Template("term value", "<div><dt>{term}</dt><dd>{value}</dd></div>")
_FIGURES = Template("items", '<dl class="figures" data-component="figures">{items}</dl>')
_FIGURE = Template("label value", "<div><dt>{label}</dt> <dd>{value}</dd></div>")
_FIGURE_LINK = Template("target label", '<a href="{target}">{label}</a>')
_PROSE = Template("paragraphs", '<div class="prose" data-component="prose">{paragraphs}</div>')
_PARAGRAPH = Template("text", "<p>{text}</p>")
_BULLETS = Template("items", "<ul>{items}</ul>")
_BULLET = Template("text", "<li>{text}</li>")
_LEAD = Template("text", '<p class="lead" data-component="lead">{text}</p>')
_SECTION = Template("state title body basis", '<section {state} data-component="section"><h2>{title}</h2>{body}{basis}</section>')
_SUBSECTION = Template("state title body", '<section {state} data-component="subsection"><h3>{title}</h3>{body}</section>')
_LINK_LINE = Template("target label", '<p class="onward"><a href="{target}">{label}</a></p>')
# Safari drops a list whose bullets are hidden, unless its role is named.
_CONTENTS = Template("items", '<ul class="contents" role="list" data-component="contents">{items}</ul>')
_CONTENTS_ITEM = Template("target title", '<li><a href="{target}">{title}</a></li>')


class Bullets(NamedTuple):
    """A list among the paragraphs of ``prose``."""

    items: Iterable[str | Html]


def outcome_word(words: str | None) -> Html:
    """A vote's outcome, worded by the caller: ``derive.vote_outcome`` returns a
    code, and on an inverted vote the words must name the Antrag."""
    if words is None:
        raise UnsettledVoteState("e", "the vote has no established outcome")
    return _OUTCOME.render(words=words)


def tag_list(label: str, tags: Iterable[str]) -> Html:
    return _TAGS.render(label=label, tags=join(tags, ", "))


def result_count(count: int, singular: str, plural: str, *, data: Mapping[str, object] | None = None) -> Html:
    """How many entries a filter leaves. Announced when the script changes it."""
    return _RESULTS.render(state=attrs({"class": "result-count", **(data or {})}), text=f"{format_int(count)} {singular if count == 1 else plural}")


class GroupCount(NamedTuple):
    """How many entries one list of a page shows. ``data`` marks the number for
    the script, ``target`` is the list where it does not come first."""

    label: str
    count: int
    target: Url | None = None
    data: Mapping[str, object] | None = None


def group_counts(groups: Iterable[GroupCount], *, data: Mapping[str, object] | None = None) -> Html:
    """How many entries a filter leaves in each list of a page that holds
    several, in page order. A list that is left empty says 0, so that the line
    keeps its form. Announced when the script changes it."""
    def counted(group: GroupCount) -> Html:
        text = _COUNT.render(label=group.label, state=attrs(group.data or {}), count=format_int(group.count))
        return text if group.target is None else _COUNT_LINK.render(target=group.target, count=text)

    return _COUNTS.render(state=attrs({"class": "result-count", **(data or {})}), groups=join((counted(group) for group in groups), " · "))


def fact_list(facts: Iterable[tuple[str, str | int | Html]]) -> Html:
    return _FACTS.render(items=join(_FACT.render(term=term, value=value) for term, value in facts))


def figures(items: Iterable[tuple[str, int, Url | None]]) -> Html:
    """The few counts that open a page, worked out by this site: (what is
    counted, count, the section that lists it)."""
    return _FIGURES.render(items=join(
        _FIGURE.render(label=label if target is None else _FIGURE_LINK.render(target=target, label=label), value=format_int(value))
        for label, value, target in items
    ))


def _paragraphs(paragraphs: Iterable[str | Html | Bullets]) -> Html:
    return join(
        _BULLETS.render(items=join(_BULLET.render(text=item) for item in paragraph.items)) if isinstance(paragraph, Bullets)
        else _PARAGRAPH.render(text=paragraph)
        for paragraph in paragraphs
    )


def prose(paragraphs: Iterable[str | Html | Bullets]) -> Html:
    return _PROSE.render(paragraphs=_paragraphs(paragraphs))


def lead(text: str | Html) -> Html:
    """What a text page is about, as its first paragraph."""
    return _LEAD.render(text=text)


def section(
    title: str, paragraphs: Iterable[str | Html | Bullets], *, blocks: Iterable[Html] = (), basis: Iterable[Reference] = (),
    anchor: str | None = None,
) -> Html:
    """A section of a text page in this site's own words. ``blocks`` stand after
    the paragraphs, such as subsections or a fact list. ``basis`` names the law it
    rests on, ``anchor`` is the id other pages link."""
    text = _paragraphs(paragraphs)
    basis = tuple(basis)
    return _SECTION.render(
        state=attrs({"class": "text", **({} if anchor is None else {"id": anchor})}),
        title=title,
        body=join((*([_PROSE.render(paragraphs=text)] if text else []), *blocks)),
        basis=legal_basis(basis) if basis else "",
    )


def subsection(
    title: str, paragraphs: Iterable[str | Html | Bullets], *, anchor: str | None = None, link: tuple[str, Url] | None = None,
) -> Html:
    """One of many short texts in a ``section``, such as a source, a rule or a
    term. ``link`` leads to its source (label, target), last and on its own line."""
    source = join(()) if link is None else _LINK_LINE.render(label=link[0], target=link[1])
    return _SUBSECTION.render(
        state=attrs({"class": "subtext", **({} if anchor is None else {"id": anchor})}),
        title=title,
        body=_PROSE.render(paragraphs=_paragraphs(paragraphs) + source),
    )


def contents(entries: Iterable[tuple[str, Url]]) -> Html:
    """The sections of a long page as links (title, target), in page order."""
    return _CONTENTS.render(items=join(_CONTENTS_ITEM.render(target=target, title=title) for title, target in entries))
