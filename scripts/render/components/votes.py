"""A roll-call vote: strip, totals, key, vote wall and the wall as text.

A vote is drawn as cards in the Bundestag's ballot colours. The colour is what
the member cast; on an inverted vote, where a Ja means "gegen den Antrag", the
colours stay and the words change.

States DESIGN.md has no form for raise ``UnsettledVoteState`` instead of being
drawn, because each could print something false.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable, NamedTuple, Sequence

from render_html import format_int

from ..common import fraktion_slug
from ..markup import Html, Template, attrs, join
from .lists import fraktion_name
from .provenance import Part, Reference, slip
from .unsettled import UnsettledVoteState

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
#: recommendation to accept, and NULL also covers "not known".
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
    name: str
    vote: str


class Group(NamedTuple):
    """One Fraktion's row. ``counts`` are the stored ones, after a Stimme was
    re-filed from the MdB-Stammdaten; ``printed`` are the counts on the roll-call
    page where they differ. A group the page printed and the re-filing left with
    nobody has zero ``counts`` and its ``printed`` ones."""

    name: str
    counts: Counts
    members: Sequence[Member]
    printed: Counts | None = None


def _settled(counts: Counts) -> Counts:
    for kind, count in zip(KINDS, counts, strict=True):
        if count is None:
            raise UnsettledVoteState("c", f"the source gave no count for {KINDS[kind][1]}")
        if not isinstance(count, int) or isinstance(count, bool):
            raise TypeError(f"a count is an int, not {count!r}")
        if count < 0:
            raise ValueError(f"a count is never negative: {count}")
    return counts


def _inverted(direction: str | None) -> bool:
    if direction is None:
        raise UnsettledVoteState("a", "it is not established what a Ja meant")
    if direction not in DIRECTIONS:
        raise ValueError(f"direction is one of {DIRECTIONS}, not {direction!r}")
    return direction == "inverted"


def _word(kind: str, count: int) -> str:
    return KINDS[kind][1 if count == 1 else 2]


def counts_text(counts: Counts) -> str:
    """"382 Ja, 214 Nein, 3 Enthaltungen, 35 nicht abgegeben", zeros included. A
    line breaks only between two counts, never between a number and its word."""
    return ", ".join(f"{format_int(count)} {_word(kind, count)}".replace(" ", "\u00a0") for kind, count in zip(KINDS, _settled(counts), strict=True))


# ---------------------------------------------------------------------------
# Strip and totals
# ---------------------------------------------------------------------------

_STRIP = Template(
    "segments counts meaning",
    '<div class="vote-strip" data-component="strip"><div class="strip" aria-hidden="true">{segments}</div>'
    '<p class="vrow-count">{counts}</p>{meaning}</div>',
)
_SEGMENT = Template("mark count", '<i class="{mark}" style="--n:{count}"></i>')
_INVERTED = Template("", '<p class="inverted">Ja heißt hier: gegen den Antrag.</p>')
_TOTALS = Template("items", '<ul class="totals" data-component="totals">{items}</ul>')
_TOTAL = Template("mark count word", '<li><i class="swatch {mark}" aria-hidden="true"></i><b>{count}</b> <span>{word}</span></li>')


def strip(counts: Counts, *, direction: str | None) -> Html:
    """The list form of a vote. A kind nobody chose draws nothing; any other is
    at least 3px wide, so one Enthaltung among 736 stays visible."""
    text, inverted = counts_text(counts), _inverted(direction)
    return _STRIP.render(
        segments=join(_SEGMENT.render(mark=KINDS[kind][0], count=count) for kind, count in zip(KINDS, counts, strict=True) if count),
        counts=text,
        meaning=_INVERTED.render() if inverted else "",
    )


def totals(counts: Counts) -> Html:
    """The result as the source prints it, for the top of a vote's slip."""
    return _TOTALS.render(items=join(
        _TOTAL.render(mark=KINDS[kind][0], count=format_int(count), word=_word(kind, count))
        for kind, count in zip(KINDS, _settled(counts), strict=True)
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


def _ballots(group: Group) -> Counter[str]:
    for member in group.members:
        if member.vote not in KINDS:
            raise UnsettledVoteState("c", f"the vote of a member of {group.name} is {member.vote!r}")
    return Counter(member.vote for member in group.members)


def _complete(group: Group) -> bool:
    ballots = _ballots(group)
    return all(ballots[kind] == count for kind, count in zip(KINDS, _settled(group.counts), strict=True))


def _row(group: Group, *, cards: bool) -> Html:
    printed = counts_text(group.printed) if group.printed is not None else ""
    return _ROW.render(
        fraktion=f"f-{fraktion_slug(group.name)}",
        name=fraktion_name(group.name, large=True),
        counts=counts_text(group.counts),
        refiled=_REFILED.render(printed=printed) if printed and group.printed != group.counts else "",
        cards=_CARDS.render(cards=join(
            _CARD.render(mark=KINDS[kind][0]) for kind, count in zip(KINDS, group.counts, strict=True) for _ in range(count)
        )) if cards and any(group.counts) else "",
    )


def wall_text(groups: Iterable[Group]) -> Html:
    """Every member by name under their vote, one ``<details>`` per Fraktion.
    Browser search finds a name in it."""
    items = []
    for group in groups:
        if not _complete(group):
            raise ValueError(f"the member rows of {group.name} do not add up to its counts")
        total = sum(_settled(group.counts))
        if not total:
            continue
        items.append(_GROUP_TEXT.render(
            summary=f"{group.name}: 1 Stimme als Text" if total == 1 else f"{group.name}: alle {format_int(total)} Stimmen als Text",
            lists=join(
                _KIND_TEXT.render(
                    word=KINDS[kind][1], count=format_int(count),
                    names=join(_NAME.render(name=member.name) for member in group.members if member.vote == kind),
                )
                for kind, count in zip(KINDS, group.counts, strict=True) if count
            ),
        ))
    return _AS_TEXT.render(items=join(items))


def wall(*, origin: Reference, total: Counts, groups: Sequence[Group], direction: str | None, if_incomplete: Html) -> Html:
    """The slip of a vote's own page: origin, totals, one card per member in rows
    by Fraktion, the key, and every name as text. ``groups`` come in the page's
    Fraktion order.

    Where the member rows do not add up to the counts of every group, or the
    groups not to the total, no card is drawn for any of them: a partial wall
    would look whole. The slip then keeps the counts, and ``if_incomplete``, a
    ``gap``, follows it on the ground."""
    complete = all([_complete(group) for group in groups])
    sums = tuple(sum(column) for column in zip(*(group.counts for group in groups)))
    complete = complete and sums == tuple(_settled(total))
    sheet = slip(Part(origin, join((
        totals(total),
        _WALL.render(rows=join(_row(group, cards=complete) for group in groups)),
        key(direction, cards=complete),
        wall_text(groups) if complete else "",
    ))))
    return sheet if complete else sheet + if_incomplete
