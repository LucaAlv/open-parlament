"""A roll-call vote: verdict, strip, totals, key, vote wall and the wall as text.

A vote is drawn as cards in the Bundestag's ballot colours. The colour is what
the member cast; on an inverted vote, where a Ja means "gegen den Antrag", the
colours stay and the words change.

What the source does not say stands in words and is never drawn
(docs/plans/vote-page-states.md): a count it does not give, a Stimme it does not
name, and a direction nobody established.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable, NamedTuple, Sequence

from render_html import format_int

from ..common import fraktion_slug
from ..markup import Html, Template, Url, attrs, join
from .lists import fraktion_name, official_title
from .provenance import Part, Reference, slip, source_line

#: Ballot -> (class of its mark, word for one, word for any other number). The
#: order of every row of cards and every list.
KINDS = {
    "yes": ("v-ja", "Ja", "Ja"),
    "no": ("v-nein", "Nein", "Nein"),
    "abstain": ("v-enth", "Enthaltung", "Enthaltungen"),
    "absent": ("v-abs", "nicht abgegeben", "nicht abgegeben"),
}

#: How a Ja reads. "direct": for the motion. "inverted": against it. "direct"
#: needs evidence, such as a vote on the Vorlage itself
#: (``derive.abstimmungsgegenstand``): ``votes.inverted`` is 0 for an established
#: recommendation to accept, and NULL also covers "not known". None is for a
#: direction not established: nothing is said of what a Ja meant.
DIRECTIONS = ("direct", "inverted")


_CAST = Template("state mark word meant", '<p {state} data-component="cast"><i {mark} aria-hidden="true"></i><span>{word}{meant}</span></p>')
_CAST_MEANT = Template("meant", ' <span class="meant">(hier: {meant})</span>')


#: What a Stimme meant for the Antrag on an inverted vote (``derive.fraction_position``).
_MEANT = {"yes": "gegen den Antrag", "no": "für den Antrag"}


def cast(kind: str, *, inverted: bool = False) -> Html:
    """What one person cast in one vote: the card's mark and its word. On an
    ``inverted`` vote the word says what it meant, because no key or sentence
    stands beside a single Stimme."""
    if kind not in KINDS:
        raise ValueError(f"{kind!r} is no Stimme")
    mark, word, _ = KINDS[kind]
    meant = _CAST_MEANT.render(meant=_MEANT[kind]) if inverted and kind in _MEANT else ""
    return _CAST.render(state=attrs({"class": f"cast {mark}"}), mark=attrs({"class": f"swatch {mark}"}), word=word, meant=meant)


class Counts(NamedTuple):
    yes: int | None
    no: int | None
    abstain: int | None
    absent: int | None


class Member(NamedTuple):
    """``vote`` is a key of ``KINDS``, or "unknown" where the source does not name
    the Stimme. ``target`` is the person's page."""

    name: str
    vote: str | None
    target: Url | None = None


class Group(NamedTuple):
    """One Fraktion's row. ``counts`` are the stored ones, after a Stimme was
    re-filed from the MdB-Stammdaten; ``printed`` are the counts on the roll-call
    page where they differ. A group the page printed and the re-filing left with
    nobody has zero ``counts`` and its ``printed`` ones."""

    name: str
    counts: Counts
    members: Sequence[Member]
    printed: Counts | None = None


def _checked(counts: Counts) -> Counts:
    """The counts, each a number or None where the source gives none."""
    for count in counts:
        if count is None:
            continue
        if not isinstance(count, int) or isinstance(count, bool):
            raise TypeError(f"a count is an int or None, not {count!r}")
        if count < 0:
            raise ValueError(f"a count is never negative: {count}")
    return counts


def _inverted(direction: str | None) -> bool:
    if direction is not None and direction not in DIRECTIONS:
        raise ValueError(f"direction is one of {DIRECTIONS} or None, not {direction!r}")
    return direction == "inverted"


def _word(kind: str, count: int) -> str:
    return KINDS[kind][1 if count == 1 else 2]


def _not_given(kind: str) -> str:
    return f"{KINDS[kind][2]}: nicht überliefert"


def _count_text(kind: str, count: int | None) -> str:
    return _not_given(kind) if count is None else f"{format_int(count)} {_word(kind, count)}"


def counts_text(counts: Counts) -> str:
    """"382 Ja, 214 Nein, 3 Enthaltungen, 35 nicht abgegeben", zeros included. A
    line breaks only between two counts, never between a number and its word."""
    return ", ".join(_count_text(kind, count).replace(" ", "\u00a0") for kind, count in zip(KINDS, _checked(counts), strict=True))


# ---------------------------------------------------------------------------
# Strip and totals
# ---------------------------------------------------------------------------

_STRIP = Template(
    "segments counts meaning",
    '<div class="vote-strip" data-component="strip">{segments}<p class="vrow-count">{counts}</p>{meaning}</div>',
)
_SEGMENTS = Template("segments", '<div class="strip" aria-hidden="true">{segments}</div>')
_SEGMENT = Template("mark count", '<i class="{mark}" style="--n:{count}"></i>')
_INVERTED = Template("", '<p class="inverted">Ja heißt hier: gegen den Antrag.</p>')
_TOTALS = Template("items", '<ul class="totals" data-component="totals">{items}</ul>')
_TOTAL_NOT_GIVEN = Template("mark text", '<li><i class="swatch {mark}" aria-hidden="true"></i><span>{text}</span></li>')
_TOTAL = Template("mark count word", '<li><i class="swatch {mark}" aria-hidden="true"></i><b>{count}</b> <span>{word}</span></li>')


def strip(counts: Counts, *, direction: str | None) -> Html:
    """The list form of a vote. A kind nobody chose draws nothing; any other is
    at least 3px wide, so one Enthaltung among 736 stays visible. Where a count is
    missing there are no proportions to draw, and the counts stand alone."""
    text, inverted = counts_text(counts), _inverted(direction)
    return _STRIP.render(
        segments="" if None in counts else _SEGMENTS.render(segments=join(
            _SEGMENT.render(mark=KINDS[kind][0], count=count) for kind, count in zip(KINDS, counts, strict=True) if count)),
        counts=text,
        meaning=_INVERTED.render() if inverted else "",
    )


def totals(counts: Counts) -> Html:
    """The result as the source prints it, for the top of a vote's slip."""
    return _TOTALS.render(items=join(
        _TOTAL_NOT_GIVEN.render(mark=KINDS[kind][0], text=_not_given(kind)) if count is None
        else _TOTAL.render(mark=KINDS[kind][0], count=format_int(count), word=_word(kind, count))
        for kind, count in zip(KINDS, _checked(counts), strict=True)
    ))


# ---------------------------------------------------------------------------
# Key
# ---------------------------------------------------------------------------

_KEY = Template("state items sentence", '<div {state} data-component="key"><ul>{items}</ul><p>{sentence}</p></div>')
_KEY_ITEM = Template("mark word", '<li><i class="swatch {mark}" aria-hidden="true"></i>{word}</li>')
_BALLOTS = "Blau, Rot und Weiß sind die Farben der Stimmkarten im Bundestag."


def _key(state: str, yes: str, sentence: str) -> Html:
    return _KEY.render(
        state=attrs({"class": state}),
        items=join(_KEY_ITEM.render(mark=mark, word=yes if kind == "yes" else word) for kind, (mark, word, _) in KINDS.items()),
        sentence=sentence,
    )


def key(direction: str | None, *, cards: bool = True) -> Html:
    """What the marks on a vote's slip stand for. ``cards`` is False where no
    member cards are drawn."""
    yes = "Ja (hier: gegen den Antrag)" if _inverted(direction) else "Ja"
    return _key("key", yes, f"Eine Karte steht für ein Mitglied. {_BALLOTS}" if cards else _BALLOTS)


def list_key() -> Html:
    """The key above a list of strips. It takes no direction: each strip of an
    inverted vote says so itself."""
    return _key("key open", "Ja", _BALLOTS)


# ---------------------------------------------------------------------------
# Wall
# ---------------------------------------------------------------------------

_WALL = Template("rows", '<div class="wall" data-component="wall">{rows}</div>')
_ROW = Template(
    "fraktion name counts refiled cards",
    '<div class="wall-row {fraktion}"><div class="wall-head">{name}<p class="vrow-count">{counts}</p>{refiled}</div>{cards}</div>',
)
_REFILED = Template("printed", '<p class="refiled">Nach den MdB-Stammdaten gezählt. Auf der Bundestag-Seite stehen {printed}.</p>')
_CARDS = Template("cards", '<div class="cards" aria-hidden="true">{cards}</div>')
_CARD = Template("mark", '<i class="{mark}"></i>')
_AS_TEXT = Template("items", '<div class="text-lists" data-component="wall-text">{items}</div>')
_GROUP_TEXT = Template("summary lists", '<details class="plain"><summary>{summary}</summary><dl class="names">{lists}</dl></details>')
_KIND_TEXT = Template("word count names", "<div><dt>{word}: {count}</dt>{names}</div>")
_NAME = Template("name", "<dd>{name}</dd>")
_NAME_LINK = Template("target name", '<dd><a href="{target}">{name}</a></dd>')
_MISSING_CARDS = Template("text", '<p class="missing-cards">{text}</p>')

#: The Stimmen the source does not name, in the text list.
NOT_NAMED = "Stimme nicht überliefert"


def _ballots(group: Group) -> Counter[str | None]:
    """The group's members per kind, those without a known Stimme under None."""
    for member in group.members:
        if member.vote not in (*KINDS, "unknown", None, ""):
            raise ValueError(f"the vote of a member of {group.name} is {member.vote!r}")
    return Counter(member.vote if member.vote in KINDS else None for member in group.members)


def _whole(group: Group) -> bool:
    """Whether the member rows account for every Stimme the group's counts hold: each
    has a card, or is one of those the source does not name."""
    if None in _checked(group.counts):
        return False
    ballots = _ballots(group)
    short = [count - ballots[kind] for kind, count in zip(KINDS, group.counts, strict=True)]
    return min(short) >= 0 and sum(short) in (0, ballots[None])


def _row(group: Group, *, cards: bool) -> Html:
    printed = counts_text(group.printed) if group.printed is not None else ""
    ballots = _ballots(group)
    return _ROW.render(
        fraktion=f"f-{fraktion_slug(group.name)}",
        name=fraktion_name(group.name, large=True),
        counts=counts_text(group.counts),
        refiled=_REFILED.render(printed=printed) if printed and group.printed != group.counts else "",
        cards=_CARDS.render(cards=join(
            _CARD.render(mark=mark) for kind, (mark, _, _) in KINDS.items() for _ in range(ballots[kind])
        )) if cards and group.members else "",
    )


def _name(member: Member) -> Html:
    return _NAME.render(name=member.name) if member.target is None else _NAME_LINK.render(target=member.target, name=member.name)


def kind_word(kind: str, *, inverted: bool = False) -> str:
    """The word of a Stimme, and on an ``inverted`` vote what it meant."""
    word = KINDS[kind][1]
    return f"{word} (hier: {_MEANT[kind]})" if inverted and kind in _MEANT else word


def wall_text(groups: Iterable[Group], *, inverted: bool = False) -> Html:
    """Every member by name under their vote, one ``<details>`` per Fraktion.
    Browser search finds a name in it, so on an ``inverted`` vote every word says
    what it meant."""
    items = []
    for group in groups:
        if not _whole(group):
            raise ValueError(f"the member rows of {group.name} do not add up to its counts")
        total = len(group.members)
        if not total:
            continue
        ballots = _ballots(group)
        items.append(_GROUP_TEXT.render(
            summary=f"{group.name}: 1 Stimme als Text" if total == 1 else f"{group.name}: alle {format_int(total)} Stimmen als Text",
            lists=join(
                _KIND_TEXT.render(
                    word=word, count=format_int(ballots[kind]),
                    names=join(_name(member) for member in group.members if (member.vote if member.vote in KINDS else None) == kind),
                )
                for kind, word in (*((kind, kind_word(kind, inverted=inverted)) for kind in KINDS), (None, NOT_NAMED)) if ballots[kind]
            ),
        ))
    return _AS_TEXT.render(items=join(items))


def _missing_cards(groups: Sequence[Group]) -> Html:
    missing = sum(_ballots(group)[None] for group in groups)
    if not missing:
        return join(())
    return _MISSING_CARDS.render(text="1 Karte fehlt, weil die Quelle diese Stimme nicht nennt." if missing == 1
                                 else f"{format_int(missing)} Karten fehlen, weil die Quelle diese Stimmen nicht nennt.")


def wall(
    *, origin: Reference, total: Counts, groups: Sequence[Group], direction: str | None, if_incomplete: Html,
    before: Part | None = None, before_label: str = "Quelle",
) -> Html:
    """The slip of a vote's own page: origin, totals, one card per member in rows
    by Fraktion, the key, and every name as text. ``groups`` come in the page's
    Fraktion order. ``before`` opens the sheet: the sentence the direction rests
    on, from its own source, which ``before_label`` introduces.

    Where the member rows do not add up to the counts of every group, or the
    groups not to the total, no card is drawn for any of them: a partial wall
    would look whole. The slip then keeps the counts, and ``if_incomplete``, a
    ``gap``, follows it on the ground. A Stimme the source does not name has no
    card, and a line above the wall counts those."""
    complete = bool(groups) and all([_whole(group) for group in groups]) and all(
        count is None or count == sum(column)
        for count, column in zip(_checked(total), zip(*(group.counts for group in groups)), strict=True))
    sheet = slip(*([before] if before else []), Part(origin, join((
        totals(total),
        _missing_cards(groups) if complete else "",
        _WALL.render(rows=join(_row(group, cards=complete) for group in groups)),
        key(direction, cards=complete),
        wall_text(groups, inverted=_inverted(direction)) if complete else "",
    ))), first_label=before_label if before else "Quelle")
    return sheet if complete else sheet + if_incomplete


_NAMES = Template("lists", '<dl class="names" data-component="names">{lists}</dl>')


def names_by_vote(members: Sequence[Member], *, inverted: bool = False) -> Html:
    """Some members of one group under the Stimme they cast. On an ``inverted``
    vote the word says what it meant."""
    return _NAMES.render(lists=join(
        _KIND_TEXT.render(word=kind_word(kind, inverted=inverted), count=format_int(len(own)),
                          names=join(_name(member) for member in own))
        for kind in KINDS if (own := [member for member in members if member.vote == kind])))


# ---------------------------------------------------------------------------
# Verdict
# ---------------------------------------------------------------------------

_VERDICT = Template(
    "words title when meaning sheet",
    '<div class="verdict-block" data-component="verdict"><p class="verdict">{words}</p>{title}'
    '<p class="when">{when}</p><div class="meaning">{meaning}</div></div>{sheet}',
)
_WHAT = Template("title", '<p class="what">{title}</p>')
_MEANING = Template("text", "<p>{text}</p>")


def verdict(words: str, *, title: str | None = None, when: str | Html, meaning: Iterable[str | Html], sheet: Html) -> Html:
    """What a vote decided, on the ground because this site words it, and the line
    that leads from it to the ``sheet`` with its sources. ``title`` is the official
    one, directly under the words: it says what the outcome is said of, such as an
    Änderungsantrag to the law the page's heading names. None where the heading is
    that title. ``meaning``: what was voted on, what a Ja meant, and where the
    outcome comes from."""
    return _VERDICT.render(words=words, title=_WHAT.render(title=official_title(title, clamp=False)) if title else "", when=when, meaning=join(_MEANING.render(text=text) for text in meaning), sheet=source_line(sheet))
