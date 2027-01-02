#!/usr/bin/env python3
"""Compare the content of two builds' pages: what a restyle must not move.

    python3 scripts/compare_page_content.py OLD NEW [--multiset]

OLD and NEW are two build directories (every ``*.html`` below them, matched by
relative path) or two page files. A pure restyle prints no difference; any
figure, label, link target, ``data-*`` value, bar width or meaning-carrying class
that changed is printed per page with its kind. Pages on one side only, and
what was skipped, are named. Exit codes: 0 no difference, 1 a difference
(including a page on one side only), 2 an input that cannot be compared.

What a page yields (the plan is ``docs/plans/render-layer-and-order.md``, L5):

* ``text``: every text node, ``<title>`` and ``<details>`` included, cut into
  words, numbers and punctuation marks. An element boundary always ends a token;
  a comment does not (``1<!-- -->2`` reads ``12``, as a browser shows it).
  An empty table cell is one token of its own, so ``1|23`` is not ``12|3``.
* ``label``: hover texts and dates (``data-tip``, ``title``, ``aria-label``,
  ``alt``, ``placeholder``, ``datetime``), by place like a width: which attribute
  holds a text does not matter, but the element does. A title moved to the next
  cell, or from one bar to the other, is a difference; one moved between a track
  and its fill, or onto a wrapper of the same text, is not.
* ``link``: ``href``, ``src`` and ``action`` on an element that follows or loads
  them (``LINK_ATTRS``: ``<span href>`` links nowhere), an empty one included, and a meta refresh
  target, by place.
* ``data``: ``data-*`` values (without ``data-component`` and ``data-tip``), by place, whitespace inside
  them included: a page's script reads them as written. Also the ``value`` of a field or
  an option (an option without one stands for its text, as in a browser).
* ``state``: ``aria-current``, ``aria-pressed`` and ``aria-expanded`` (not "false"), ``disabled``, ``selected``,
  ``checked``, ``hidden`` (also inline ``display:none`` or ``visibility:hidden``), ``inert`` (still drawn, but out of
  reach), ``folded`` (what a closed ``<details>`` holds beside its summary; an open one reads like a plain section),
  ``aria-hidden`` on an element with text, both only where that text did not come or go as a whole, and the meaning of each class in
  ``MEANING_CLASSES``, by place. On an element without text the entry also
  carries its percentages and hover text, so "open" on the wrong one of two bars
  is a difference. An inline Fraktion colour on an element with text is one too.
  The Fraktion in effect on a bar or dot is a state as well (below), and so is a mark without text: the ballot
  colour (``v-ja``, ...) of a swatch, a strip segment or a card, and a stroke of a tally. A run of equal marks is one
  entry with its number.
* ``cell``: every table cell and row, by place, so a figure that moves into the next
  cell or row is a difference even where the words stay in order. The text of a list item, term, description
  or ``<div>`` group of a ``<dl>`` must still be the whole text of some element, of any tag, so a list may become cards.
* ``id``: every id of the old page: lost, moved to other content or now there twice.
* ``style``: percentages in inline styles (bar widths; ``--n`` of ``--of`` is one) and a ``--n`` alone (the count a
  segment of the vote strip draws), by place. A bar whose tag
  and enclosing class say which figure it draws (``BAR_METRICS``) is named by that figure.

A place is the text an element covers: the number of text tokens before it and
at its end. So ``hidden`` moved from a wrapper onto its first child, or a figure
moved between cells, is a difference, while a wrapper around the same text is
not. An element without text (a bar, an icon) covers none: it stands in its
owner, the nearest enclosing element with text, a table cell or the page, never
for the owner itself. Within one owner such elements keep their order and their
grouping: a cap moved from one week's bar to the previous week's is a
difference, a wrapper around a single bar is not. A new owner that shares text
with the old one will do, so a bar may stand before or after its count, or be
wrapped together with it, but not move to another row. Comparing the texts maps
old places to new ones; an entry inside a changed stretch matches any place in
the stretch that replaced it. So one figure edited inside a link is one
difference, and a link that moves to another row is one too.

The Fraktion in effect: a bar (a mark with a percentage) or a dot (an element without
text and without child elements) is coloured by its own ``background``, else by the
nearest ``f-*`` class on it or around it (``site.css`` inherits ``--c``). The old
page's ``PARTY_COLORS`` values and the new page's classes both read as one Fraktion
name (``FRAKTION_COLOURS``; fraktionslos and the roles are all "no Fraktion", as
DESIGN.md gives them one colour). A bar that had a Fraktion must have the same one
where its width went (``state``, "Fraktion spd -> Fraktion cdu"), and one known to
have none must still have none. Each old dot with an inline Fraktion colour needs a
dot of its own on the new page with the same Fraktion, within the text its old owner
went to: at its own place if a dot stands there, else elsewhere in that text. Where
the old owner holds several dots, their order and place must agree. So colour moved
onto the row, the track or the mark is the same content, and a colour on the wrong
mark, the wrong row or only on the name beside the bar is a difference.

Skipped and counted per side: ``script``, ``style``, nodes with class
``dev-only``, ``data-component``, inline values that are no percentage and no
Fraktion colour (``var(--teal)``), Fraktion classes (``f-*``) only the new page has
(they still colour what lies inside them, as above), ballot marks, tally strokes and
lone ``--n`` counts only the new page has (a ``--n`` counts as an inline value), SVG
shapes (their coordinates are not compared; ids, classes and ``data-*`` are) and asset
links (stylesheet, icon, preload).

Of an attribute that an element holds twice, the first counts, as in a browser.

Not seen: a swap between two roles that are both "no Fraktion"; a dot that vanishes
while another empty element stays in its coloured row; a wrong dot beside an empty
element at the same place in the right colour; a Fraktion on a bar or dot that had no
colour the tool knows (``var(--teal)``, or none), and new ``f-*`` classes on text, of a
page that had none (D7); a wrong ballot mark, stroke or ``--n`` on the page that first
draws them, for the same reason; a chart's dot at the wrong height (its ``data-readings``
are compared); a list item, term or description whose whole content stands in one element
of its own and moves into the next one; one item split into two; a mark without text that moves
past a name inside one paragraph; ``colspan``; hiding by a class of the stylesheet.

``--multiset`` is the fallback for a change of copy and structure together: it
compares the multisets of numeric tokens, link targets and ``data-*`` values (the
``value`` of an option or field included) and says what it did not compare.

Byte-identical pages are counted and not parsed, so the skipped counts cover the
parsed pages only. Two separate demo builds of the same data differ in one page,
``sources.html``, by its build clock ("Erzeugt: 17.12.2026, 22:45 MEZ",
once as text and once as ``datetime``): expect those two differences when you
compare two builds of one commit.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import re
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterator, Sequence, TextIO

import publication_state

#: Elements that take no children and have no end tag.
VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr",
})


class Node:
    """One element: its tag, its attributes and its children in document order.

    Children are ``Node`` or ``str`` (a text node). The root of a tree has the tag ``#root``.
    """

    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag: str, attrs: dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: list[Node | str] = []


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.open: list[Node] = [self.root]

    def _node(self, tag: str, attrs: list[tuple[str, str | None]]) -> Node:
        # Of an attribute that stands there twice a browser takes the first.
        node = Node(tag, {name: "" if value is None else value for name, value in reversed(attrs)})
        self.open[-1].children.append(node)
        return node

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = self._node(tag, attrs)
        if tag not in VOID_TAGS:
            self.open.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._node(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        # An end tag closes back to its match; one with no open match is ignored.
        for depth in range(len(self.open) - 1, 0, -1):
            if self.open[depth].tag == tag:
                del self.open[depth:]
                return

    def handle_data(self, data: str) -> None:
        # Text a comment splits, or that the parser hands over in pieces, is one run, as a browser shows it.
        children = self.open[-1].children
        if children and isinstance(children[-1], str):
            children[-1] += data
        else:
            children.append(data)


def read_tree(markup: str) -> Node:
    """The element tree of a page or a fragment of one."""
    builder = _TreeBuilder()
    builder.feed(markup)
    # HTMLParser holds trailing text back until close().
    builder.close()
    return builder.root


ENTER, EXIT, TEXT = "enter", "exit", "text"


def events(root: Node) -> Iterator[tuple[str, Node | str]]:
    """The tree as enter / text / exit events, without recursion (a page can nest deeply)."""
    yield ENTER, root
    stack = [(root, iter(root.children))]
    while stack:
        node, children = stack[-1]
        for child in children:
            if isinstance(child, str):
                yield TEXT, child
                continue
            yield ENTER, child
            stack.append((child, iter(child.children)))
            break
        else:
            stack.pop()
            yield EXIT, node


# ------------------------------------------------------------------- extraction

#: Shown in place of the token an empty table cell yields.
EMPTY_CELL = "(empty cell)"
#: Words, numbers (sign kept; ``1.234``, ``12,5``, ``21/84``, ``14.12.2026`` whole) and single marks.
WORD_OR_NUMBER = re.compile(r"(?:(?<!\w)[+\-\u2212\u00b1])?\d+(?:[.,/:\-]\d+)*|[^\W\d_]+|\S")
#: Inline CSS that hides an element, spaces and capitals dropped.
HIDING = frozenset({"display:none", "visibility:hidden"})
#: A CSS number with its exponent (``1e2%`` is 100%). A number is read from its first character only (the
#: lookbehind), so a long run without a ``%`` costs one pass.
PERCENT = re.compile(r"(?<![\w.])(-?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)%")
#: Where a refresh target begins; it runs to the end of the content, or to its closing quote.
META_REFRESH_URL = re.compile(r"url\s*=\s*", re.I)
#: The whitespace URL parsing trims from a target: ASCII only, so a no-break space stays part of it.
URL_WHITESPACE = " \t\n\r\f"
#: What a browser collapses in the text of an option (not a no-break space).
OPTION_WHITESPACE = re.compile(r"[ \t\n\r\f]+")
#: The value of a link whose target is empty: a link to the page itself.
EMPTY_TARGET = '""'
#: Attributes that are a state when they hold a value but "false".
SWITCHES = ("aria-current", "aria-pressed", "aria-expanded")
#: States that say only how a text is out of reach: in a closed ``<details>``, or for a screen reader.
FOLDED, ARIA_HIDDEN = "folded", "aria-hidden"
OUT_OF_REACH = frozenset({FOLDED, ARIA_HIDDEN})
#: Attributes that are a state by standing there.
FLAGS = ("inert", "disabled", "selected", "checked")
CELL_TAGS = frozenset({"td", "th"})
#: Elements that hold one item of a list, and what a report calls them.
ITEM_TAGS = {"li": "list item", "dt": "term", "dd": "description"}
SKIP_TAGS = frozenset({"script", "style"})
DEV_ONLY_CLASS = "dev-only"
#: SVG shapes: their coordinates are not compared.
SVG_SHAPES = frozenset({"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"})
LABEL_ATTRS = ("data-tip", "title", "aria-label", "alt", "placeholder", "datetime")
#: A target is a link only on an element that follows or loads it: ``<span href>`` links nowhere.
LINK_ATTRS = {
    "href": frozenset({"a", "area", "link", "base"}),
    "src": frozenset({"img", "iframe", "source", "video", "audio", "embed", "track", "input"}),
    "action": frozenset({"form"}),
}
#: A link of one of these relations loads the page's look, not its content.
ASSET_RELS = frozenset({
    "stylesheet", "icon", "shortcut", "preload", "modulepreload", "prefetch", "apple-touch-icon", "manifest",
})
#: The skipped things a report counts, in the order it prints them.
SKIP_ORDER = (
    "script", "style", DEV_ONLY_CLASS, "data-component", "inline value", "Fraktion class", "Stimme mark", "stroke", "SVG shape", "asset link",
)
#: Readings compared only once the old page has them (D7): the port that first draws them adds no content.
FRAKTION_CLASSES, STIMME_MARKS, STROKE = "Fraktion class", "Stimme mark", "stroke"
#: A ``--n`` without its ``--of``, as on a segment of the vote strip; unread, it is one more inline value.
LONE_COUNT = "inline value"
#: The element whose empty children are the strokes of a tally (``render.components.lists.tally``).
TALLY_CLASS = "ticks"

#: Class tokens whose meaning the data decides and the reader sees as colour or shape (D2). A restyle
#: that renames a class adds one line here and still diffs empty.
MEANING_CLASSES = {
    "vote-result-accepted": "result accepted",
    "vote-result-rejected": "result rejected",
    "vote-result-derived": "result derived",
    "vote-yes": "Stimme yes",
    "vote-no": "Stimme no",
    "vote-abstain": "Stimme abstain",
    "vote-absent": "Stimme absent",
    "vote-split": "Stimme split",
    "muted": "muted",
    "is-active": "active",
    "spark-gap": "spark gap",
}
#: Bars whose tag says which figure they draw: ``(class of an enclosing element, tag)``. A restyle that renames
#: either adds one line here and still diffs empty.
BAR_METRICS = {
    ("mini-bars", "i"): "Redeanteil",
    ("mini-bars", "b"): "Textumfang",
}
BAR_CLASSES = frozenset(bars_class for bars_class, _ in BAR_METRICS)
#: The Stimme on the person pages of builds before v0.50.0.0, next to ``vote-badge``. No page is written with it any
#: more and no stylesheet names it, but a build to compare with can hold it.
BADGE_STIMMEN = ("yes", "no", "abstain", "absent")
#: The Stimme on ``render.components.votes.cast``: its classes carry the meaning only next to ``cast``.
CAST_STIMMEN = {"v-ja": "yes", "v-nein": "no", "v-enth": "abstain", "v-abs": "absent"}
#: Classes that carry a meaning only next to ``week-delta``.
WEEK_DELTAS = ("up", "down", "flat")
#: What the mark of a chart says of its value (``render.components.charts``): read only next to ``mark``.
CHART_MARKS = ("full", "thin", "short")
#: ``status-`` plus each PresentationState value: the state of an optional source on ``sources.html`` before its restyle
#: of 2026-12-31. The page says it in words now and no stylesheet names the classes, but a build to compare with can hold them.
STATUS_CLASSES = tuple(f"status-{state.value}" for state in publication_state.PresentationState)
#: Fraktion classes (``f-spd``): compared once the old page has them (D7).
FRAKTION_CLASS = re.compile(r"^f-[a-z][a-z0-9-]*$")
#: The colours ``render_html.PARTY_COLORS`` and its fallback give a Fraktion, as written without whitespace and in
#: lower case, and the slug of the Fraktion they stand for (``render.common.fraktion_slug``). fraktionslos and the
#: roles (Bundesregierung, Bundesrat, ...) are all ``none``: DESIGN.md gives them one colour. The tool keeps its own
#: table, since the old map goes while old builds still hold its values; a test holds the two together.
FRAKTION_COLOURS = {
    "var(--party-cdu,#222222)": "cdu",
    "#d71920": "spd",
    "#2f6fb4": "afd",
    "#169b62": "gruene",
    "#b01873": "linke",
    "#d9539f": "linke",
    "#b38f00": "fdp",
    "#7b2c5b": "bsw",
    "#7a8699": "none",
    "#b06b00": "none",
    "#8c5a2b": "none",
    "#5b6b7a": "none",
    "#8b949e": "none",
    "#6b7280": "none",
}
#: Known to be no Fraktion (fraktionslos, a role), unlike "": no colour the tool knows.
NO_FRAKTION = "none"
BACKGROUND_PROPERTIES = frozenset({"background", "background-color"})
#: Elements that are no dot: they take no children, or their shape is not compared.
NOT_DOTS = VOID_TAGS | SVG_SHAPES | {"svg"}
#: The marks of puls.html before its restyle of 2027-01-02 (the filter's pressed chip, the sparkline, the chips of a
#: change), which no stylesheet names any more, but a build to compare with can hold them.
RETIRED_CLASSES = frozenset({"is-active", "spark-gap"})
#: Every selector the meaning classes above need a CSS rule for (the tests look each one up).
MEANING_SELECTORS = (
    tuple(name for name in MEANING_CLASSES if name not in RETIRED_CLASSES)
    + tuple(CAST_STIMMEN)
    + tuple(f"mark.{mark}" for mark in CHART_MARKS)
    + ("line.thin",)
)


def class_meanings(classes: list[str]) -> list[str]:
    """The meanings the class tokens of one element carry, in a fixed order."""
    found = [MEANING_CLASSES[name] for name in classes if name in MEANING_CLASSES]
    found += [f"Stimme {name}" for name in BADGE_STIMMEN if "vote-badge" in classes and name in classes]
    found += [f"Stimme {stimme}" for name, stimme in CAST_STIMMEN.items() if "cast" in classes and name in classes]
    found += [f"week-delta {name}" for name in WEEK_DELTAS if "week-delta" in classes and name in classes]
    if "spark-bar" in classes and "open" in classes:
        found.append("open")
    found += [f"mark {name}" for name in CHART_MARKS if "mark" in classes and name in classes]
    if "line" in classes and "thin" in classes:
        found.append("line thin")
    found += [f"status {name[len('status-'):]}" for name in STATUS_CLASSES if name in classes]
    return found


#: The slot of an entry on an element with text.
OWN: tuple[int, ...] = ()


@dataclass(frozen=True)
class Entry:
    """One thing a page holds at a place: ``start`` / ``end`` count the text tokens before it / its content."""

    value: str
    start: int
    end: int
    #: What a changed value is paired within: the attribute name of a ``data-*`` value.
    family: str = ""
    #: Where in its owner an element without text stands: its number among them and the bounds of the
    #: group it stands in (see ``extract``). ``OWN`` on an element with text, so an empty element inside it
    #: never stands in for it.
    slot: tuple[int, ...] = OWN
    #: The Fraktion in effect on a bar (a width): it plays no part in matching, only in comparing a matched pair.
    fraktion: str = ""


@dataclass(frozen=True)
class Dot:
    """An element without text, child elements or a percentage (a colour dot, an icon): its Fraktion in effect.

    One with a percentage is a bar, whose Fraktion is compared with its width."""

    fraktion: str
    #: Text tokens before it, its rank among the dots of its owner at that position and how many dots the owner
    #: holds, and its owner's text.
    position: int
    number: int
    count: int
    start: int
    end: int
    #: It has an inline colour the tool knows (``FRAKTION_COLOURS``): the new page must agree.
    inline: bool


@dataclass
class Content:
    """What one page yields, ready to be compared."""

    tokens: list[str] = field(default_factory=list)
    labels: list[Entry] = field(default_factory=list)
    percents: list[Entry] = field(default_factory=list)
    dots: list[Dot] = field(default_factory=list)
    links: list[Entry] = field(default_factory=list)
    data: list[Entry] = field(default_factory=list)
    states: list[Entry] = field(default_factory=list)
    cells: list[Entry] = field(default_factory=list)
    #: The text each list item, term, description and group of a ``dl`` covers, and the texts that any element covers.
    items: list[Entry] = field(default_factory=list)
    covered: set[tuple[int, int]] = field(default_factory=set)
    ids: list[Entry] = field(default_factory=list)
    skips: Counter = field(default_factory=Counter)
    #: Which of the readings compared only once the old page has them this page holds (``FRAKTION_CLASSES``, ...).
    holds: set[str] = field(default_factory=set)
    #: The ones to read; ``None`` for all. The others are counted as skipped.
    only: set[str] | None = None

    def reads(self, reading: str) -> bool:
        """Whether an occurrence of ``reading`` is compared; records it either way."""
        if self.only is not None and reading not in self.only:
            self.skips[reading] += 1
            return False
        self.holds.add(reading)
        return True


@dataclass
class _Frame:
    """What one open element collects until its end tag."""

    start: int
    classes: list[str] = field(default_factory=list)
    #: Where the elements without text inside this one begin in the list of those waiting for an owner.
    waiting_from: int = 0
    #: The same for the labels of elements without text.
    labels_from: int = 0
    dots_from: int = 0
    #: The Fraktion class on this element or the nearest one around it ("" without one), and the own background
    #: (``None`` without one; "" for a colour the tool does not know). Either may be ``NO_FRAKTION``.
    ambient: str = ""
    background: str | None = None
    in_svg: bool = False
    aria_hidden: bool = False
    tag: str = ""
    #: The text of an ``<option>`` as written, and where the ``<summary>`` of a ``<details>`` starts and ends.
    text: str = ""
    summary: tuple[int, int] | None = None
    #: The latest run of equal marks among the children: the mark, how many, and where it waits for its owner.
    run: tuple[str, int, int] = ("", 0, -1)
    has_element: bool = False
    links: list[str] = field(default_factory=list)
    data: list[tuple[str, str]] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    percents: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    fraktion: list[str] = field(default_factory=list)


def tokenize(text: str) -> list[str]:
    return WORD_OR_NUMBER.findall(text)


def refresh_target(content: str) -> str:
    """The target of a meta refresh ``content`` such as ``0; url=a.html``, or "" without ``url=``.

    A ``;`` belongs to the target; a quoted target ends at its closing quote.
    """
    found = META_REFRESH_URL.search(content)
    if found is None:
        return ""
    target = content[found.end():].strip(URL_WHITESPACE)
    if target[:1] in ("'", '"'):
        target = target[1:].split(target[0], 1)[0]
    return target.strip(URL_WHITESPACE)


def squash(text: str) -> str:
    """Whitespace, line breaks, ``&nbsp;`` and thin spaces collapse to one space."""
    return " ".join(text.split())


def visible_whitespace(value: str) -> str:
    """``value`` with every whitespace character but the plain space written as an escape, so a report line shows it.

    A backslash is escaped too, so a value that holds the text ``\\xa0`` stays apart from one that holds the character.
    """
    return re.sub(r"[^\S ]|\\", lambda match: match[0].encode("unicode_escape").decode("ascii"), value)


def _share(style: dict[str, str]) -> str:
    """The width ``site.css`` gives a bar of ``--n`` parts of ``--of``, rounded as the pages that wrote a width did
    (``render_html.percent``: the same order of operations, or a tie falls the other way)."""
    try:
        return f"{int(style['--n']) / int(style['--of']) * 100:.2f}"
    except (KeyError, ValueError, ZeroDivisionError, OverflowError):
        return ""


def _read_attributes(node: Node, frame: _Frame, content: Content, bars_open: Counter) -> None:
    attrs = node.attrs
    for attr in LABEL_ATTRS:
        label = squash(attrs.get(attr, ""))
        if label:
            frame.labels.append(label)
    for attr, tags in LINK_ATTRS.items():
        if attr in attrs and node.tag in tags:
            # An empty target still links, to the page itself.
            frame.links.append(attrs[attr].strip(URL_WHITESPACE) or EMPTY_TARGET)
    if node.tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":
        target = refresh_target(attrs.get("content", ""))
        if target:
            frame.links.append(target)
    for attr, value in attrs.items():
        if attr == "data-component":
            content.skips["data-component"] += 1
        elif attr.startswith("data-") and attr != "data-tip":
            # As the page's script reads it: whitespace inside a value is content (a search matches on it).
            frame.data.append((attr, visible_whitespace(value)))
    if "value" in attrs:
        frame.data.append(("value", visible_whitespace(attrs["value"])))
    if attrs.get("id", "").strip():
        frame.ids.append(attrs["id"].strip())
    # Through any wrapper: a plain span around a mini-bar keeps it the bar it was.
    metric = next((name for (bars_class, tag), name in BAR_METRICS.items()
                   if tag == node.tag and bars_open[bars_class]), "")
    hidden = "hidden" in attrs
    declarations = [declaration for declaration in attrs.get("style", "").split(";") if declaration.strip()]
    share = _share({name.strip(): value.strip() for name, _, value in (declaration.partition(":") for declaration in declarations)})
    for declaration in declarations:
        name, _, value = declaration.partition(":")
        if share and name.strip() == "--of":
            continue
        figures = [share] if share and name.strip() == "--n" else PERCENT.findall(declaration)
        if "".join(declaration.lower().split()).removesuffix("!important") in HIDING:
            hidden = True
            continue
        if name.strip() == "--n" and not share:
            if content.reads(LONE_COUNT):
                frame.percents.append(f"--n {squash(value)}")
            continue
        known = None
        if name.strip().lower() in BACKGROUND_PROPERTIES:
            known = FRAKTION_COLOURS.get("".join(value.lower().split()))
            frame.background = known or ""
        if not figures and known is None:
            content.skips["inline value"] += 1
        for figure in figures:
            frame.percents.append(f"{metric} {float(figure):g}%" if metric else f"{float(figure):g}%")
    if hidden:
        frame.states.append("hidden")
    frame.aria_hidden = attrs.get("aria-hidden", "").strip().lower() == "true"
    frame.states += [f"{name}={attrs[name]}" for name in SWITCHES if attrs.get(name, "false") not in ("", "false")]
    frame.states += [name for name in FLAGS if name in attrs]
    classes = frame.classes
    frame.states += class_meanings(classes)
    for name in classes:
        if FRAKTION_CLASS.match(name) and content.reads(FRAKTION_CLASSES):
            frame.fraktion.append(f"Fraktion {name}")


def _bundle(states: list[str], frame: _Frame) -> str:
    """The state of an element without text, with the figures that tell it from its neighbours."""
    figures = frame.percents + [f'"{label}"' for label in frame.labels]
    return " + ".join(states) + (f" ({', '.join(figures)})" if figures else "")


#: What one element without text holds: ``(kind, value, family)`` per entry.
_Held = list[tuple[str, str, str, str]]


#: A label of an element without text: its value and the bounds of the ``waiting`` entries inside that element.
_Label = tuple[str, int, int]


def _place(
    waiting: list[_Held], groups: list[tuple[int, int]], base: int, content: Content, start: int, end: int,
    labels: Sequence[_Label] = (), dots: Sequence[tuple[str, int, bool]] = (),
) -> None:
    """The elements without text from ``waiting[base]`` on take the place of their owner, ``start`` to ``end``.

    Each gets a slot: its number among them, and the bounds of the innermost group around it (an element
    without text that holds two or more of them; the owner itself is the outermost group).
    """
    count = len(waiting) - base
    # Groups nest and were recorded inner first, so the first group to claim an element is its innermost.
    # ``skip`` jumps over claimed elements, so a deep nest of groups costs one pass, not one per group.
    bounds = [(0, count)] * count
    skip = list(range(count + 1))

    def unclaimed(number: int) -> int:
        while skip[number] != number:
            skip[number] = skip[skip[number]]
            number = skip[number]
        return number

    for group_start, group_end in groups:
        if group_start < base:
            continue
        first, last = group_start - base, group_end - base
        number = unclaimed(first)
        while number < last:
            bounds[number] = (first, last)
            skip[number] = number + 1
            number = unclaimed(number + 1)
    for number in range(count):
        first, last = bounds[number]
        for kind, value, family, fraktion in waiting[base + number]:
            getattr(content, kind).append(Entry(value, start, end, family, (number, first, last), fraktion))
    # Labels do not wait among the bars (they would renumber them): each takes its number among the labels and
    # the bounds of the bars inside its element, so a title moved from a track to its fill keeps its slot.
    for number, (value, first, last) in enumerate(labels):
        content.labels.append(Entry(value, start, end, "", (number, first - base, last - base)))
    # A dot's number is its rank among the dots of its owner at the same text position, so wrapping each
    # dot with the name beside it (a new owner) keeps it.
    at_position: Counter = Counter()
    for fraktion, position, inline in dots:
        content.dots.append(Dot(fraktion, position, at_position[position], len(dots), start, end, inline))
        at_position[position] += 1


def extract(markup: str, *, only: set[str] | None = None) -> Content:
    """What the page holds. ``only`` names the readings the old page has, of those compared only then (D7).

    A state, ``data-*`` value or width on an element with text is placed by the text it covers, so one that
    moves from a wrapper to its first child is a difference. An element without text (a bar, an icon) has no
    text to cover: its entries wait for their owner, the nearest enclosing element with text, a table cell or
    the page, and take its place. So a bar may stand before or after its count, but not in another row.
    Within one owner the elements without text keep their order and their grouping (``slot``): a cap moved
    from one week's bar to the previous week's is a difference, a wrapper around a single bar is not.
    """
    content = Content(only=only)
    tokens = content.tokens
    skipping: Node | None = None
    frames: list[_Frame] = []
    waiting: list[_Held] = []
    waiting_labels: list[_Label] = []
    waiting_dots: list[tuple[str, int, bool]] = []
    groups: list[tuple[int, int]] = []
    #: How many open elements carry each class of ``BAR_METRICS``, so a bar finds its chart through any wrapper.
    bars_open: Counter = Counter()
    for kind, item in events(read_tree(markup)):
        if skipping is not None:
            if kind == EXIT and item is skipping:
                skipping = None
            continue
        if isinstance(item, str):
            tokens.extend(tokenize(item))
            if frames and frames[-1].tag == "option":
                frames[-1].text += item
            continue
        node = item
        if kind == ENTER:
            if node.tag in SKIP_TAGS:
                content.skips[node.tag] += 1
                skipping = node
                continue
            classes = node.attrs.get("class", "").split()
            if DEV_ONLY_CLASS in classes:
                content.skips[DEV_ONLY_CLASS] += 1
                skipping = node
                continue
            frame = _Frame(len(tokens), classes, len(waiting), len(waiting_labels), len(waiting_dots), tag=node.tag)
            parent = frames[-1] if frames else None
            own_class = next((name[2:] for name in classes if FRAKTION_CLASS.match(name)), None)
            frame.ambient = own_class if own_class is not None else parent.ambient if parent else ""
            frame.in_svg = node.tag == "svg" or bool(parent and parent.in_svg)
            if parent:
                parent.has_element = True
            frames.append(frame)
            if node.tag in SVG_SHAPES:
                # Its coordinates; what else it says is read like any element's.
                content.skips["SVG shape"] += 1
            if node.tag == "link" and ASSET_RELS & set(node.attrs.get("rel", "").lower().split()):
                content.skips["asset link"] += 1
            else:
                _read_attributes(node, frame, content, bars_open)
            bars_open.update(BAR_CLASSES.intersection(classes))
            continue
        frame = frames.pop()
        bars_open.subtract(BAR_CLASSES.intersection(frame.classes))
        textless = len(tokens) == frame.start
        content.links += [Entry(target, frame.start, len(tokens)) for target in frame.links]
        content.ids += [Entry(name, frame.start, frame.start) for name in frame.ids]
        states = frame.states + frame.fraktion
        parent = frames[-1] if frames else None
        mark = ""
        if textless and "cast" not in frame.classes:
            mark = next((f"Stimme {stimme}" for name, stimme in CAST_STIMMEN.items()
                         if name in frame.classes and content.reads(STIMME_MARKS)), "")
            if node.tag == "i" and parent and TALLY_CLASS in parent.classes and content.reads(STROKE):
                mark = STROKE
        if mark:
            states = [*states, mark]
        if not textless and frame.aria_hidden:
            states = [*states, ARIA_HIDDEN]
        effective = frame.ambient if frame.background is None else frame.background
        if node.tag == "option" and "value" not in node.attrs:
            # As in a browser: an option without a value stands for its text.
            frame.data.append(("value", visible_whitespace(OPTION_WHITESPACE.sub(" ", frame.text).strip(" "))))
        if node.tag == "summary" and parent and parent.tag == "details" and parent.summary is None:
            parent.summary = (frame.start, len(tokens))
        if node.tag == "details" and "open" not in node.attrs:
            # All but the summary, which stands on the page. A body of bars alone covers no text and has a place all the same.
            before, after = frame.summary or (frame.start, frame.start)
            if frame.start < before:
                content.states.append(Entry(FOLDED, frame.start, before))
            content.states.append(Entry(FOLDED, after, len(tokens)))
        own: _Held = [("data", f'{attr}="{value}"', attr, "") for attr, value in frame.data]
        if states and textless:
            own.append(("states", _bundle(states, frame), "", ""))
        else:
            own += [("states", state, "", "") for state in states]
        if frame.background not in (None, "", NO_FRAKTION) and not textless:
            own.append(("states", f"Fraktion {frame.background} (inline colour)", "", ""))
        own += [("percents", percent, "", effective) for percent in frame.percents]
        cell = node.tag in CELL_TAGS
        if cell and textless:
            tokens.append(EMPTY_CELL)
        if textless and own:
            alone = mark and parent and len(own) == 1 and states == [mark] and not (frame.percents or frame.labels)
            if alone and parent.run[0] == mark and parent.run[2] == len(waiting) - 1:
                # A card more or less is one difference, not one for each card after it.
                parent.run = (mark, parent.run[1] + 1, parent.run[2])
                waiting[-1] = [("states", f"{parent.run[1]} x {mark}", "", "")]
            else:
                waiting.append(own)
                if alone:
                    parent.run = (mark, 1, len(waiting) - 1)
        if textless:
            waiting_labels += [(label, frame.waiting_from, len(waiting)) for label in frame.labels]
        else:
            content.labels += [Entry(label, frame.start, len(tokens)) for label in frame.labels]
        if (textless and not cell and not frame.percents and not frame.has_element and not frame.in_svg
                and node.tag not in NOT_DOTS):
            waiting_dots.append((effective, len(tokens), bool(frame.background)))
        if textless and not cell and frames:
            if len(waiting) - frame.waiting_from >= 2:
                groups.append((frame.waiting_from, len(waiting)))
            continue
        if not textless:
            content.covered.add((frame.start, len(tokens)))
            item_name = "group" if node.tag == "div" and parent and parent.tag == "dl" else ITEM_TAGS.get(node.tag)
            if item_name:
                content.items.append(Entry(item_name, frame.start, len(tokens)))
            for kind_name, value, family, mark in own:
                getattr(content, kind_name).append(Entry(value, frame.start, len(tokens), family, fraktion=mark))
        _place(waiting, groups, frame.waiting_from, content, frame.start, len(tokens), waiting_labels[frame.labels_from:], waiting_dots[frame.dots_from:])
        del waiting[frame.waiting_from:]
        del waiting_labels[frame.labels_from:]
        del waiting_dots[frame.dots_from:]
        groups = [group for group in groups if group[0] < frame.waiting_from]
        if cell or node.tag == "tr":
            name = {"th": "header cell", "td": "cell", "tr": "row"}[node.tag]
            content.cells.append(Entry(name, frame.start, len(tokens)))
    return content


# --------------------------------------------------------------------- the walk

#: How far a walk first looks for the place both sides agree again, and how many equal tokens that takes.
RESYNC_WINDOW = 200
RESYNC_RUN = 3


@dataclass(frozen=True)
class Hunk:
    """``old[old_start:old_end]`` became ``new[new_start:new_end]``."""

    old_start: int
    old_end: int
    new_start: int
    new_end: int


def _resync(old: Sequence[str], new: Sequence[str], i: int, j: int, window: int) -> tuple[int, int] | None:
    """The nearest (i2, j2) at or after (i, j), at most ``window`` ahead on each side, from which a few tokens agree again.

    Runs are looked up whole, so one search costs ``window`` steps however often a token repeats.
    """
    by_run: dict[tuple[str, ...], int] = {}
    for position in range(j, min(len(new), j + window + 1)):
        by_run.setdefault(tuple(new[position:position + RESYNC_RUN]), position)
    best: tuple[int, int] | None = None
    best_distance = 0
    for ni in range(i, min(len(old), i + window + 1)):
        if best is not None and ni - i >= best_distance:
            break
        nj = by_run.get(tuple(old[ni:ni + RESYNC_RUN]))
        if nj is not None and (best is None or (ni - i) + (nj - j) < best_distance):
            best, best_distance = (ni, nj), (ni - i) + (nj - j)
    return best


def walk(old: Sequence[str], new: Sequence[str]) -> list[Hunk]:
    """The stretches in which two token lists differ, in order; empty exactly when they are equal.

    A linear walk, not a diff: at a mismatch it looks for the nearest place both sides agree again and
    reports what lies between. With none within ``RESYNC_WINDOW`` tokens it looks ten times as far, and so
    on, so a long inserted stretch does not leave the rest of the page unaligned. With none at all, the
    rest is one difference.
    """
    hunks: list[Hunk] = []
    i = j = 0
    while i < len(old) and j < len(new):
        if old[i] == new[j]:
            i += 1
            j += 1
            continue
        window = RESYNC_WINDOW
        again = _resync(old, new, i, j, window)
        while again is None and window < max(len(old) - i, len(new) - j):
            window *= 10
            again = _resync(old, new, i, j, window)
        if again is None:
            hunks.append(Hunk(i, len(old), j, len(new)))
            return hunks
        hunks.append(Hunk(i, again[0], j, again[1]))
        i, j = again
    if i < len(old) or j < len(new):
        hunks.append(Hunk(i, len(old), j, len(new)))
    return hunks


# ----------------------------------------------------------------------- report

#: Most differences of one kind a page prints.
KIND_LIMIT = 25
#: Most tokens of one side a difference line prints.
SHOWN_TOKENS = 12
CONTEXT_TOKENS = 4
KIND_ORDER = ("text", "label", "link", "data", "state", "cell", "id", "style", "number")


@dataclass(frozen=True)
class Difference:
    kind: str
    detail: str


def _shown(tokens: Sequence[str]) -> str:
    if not tokens:
        return "(nothing)"
    head = " ".join(tokens[:SHOWN_TOKENS])
    if len(tokens) <= SHOWN_TOKENS:
        return f'"{head}"'
    return f'"{head} ..." ({len(tokens)} words)'


def _after(tokens: Sequence[str], position: int) -> str:
    before = tokens[max(0, position - CONTEXT_TOKENS):position]
    return f" (after \"{' '.join(before)}\")" if before else " (at the start)"


def sequence_differences(kind: str, old: Sequence[str], new: Sequence[str]) -> list[Difference]:
    return [
        Difference(kind, f"{_shown(old[h.old_start:h.old_end])} -> {_shown(new[h.new_start:h.new_end])}{_after(old, h.old_start)}")
        for h in walk(old, new)
    ]


class PlaceMap:
    """Where the places of the old text lie in the new one, from the stretches in which the texts differ."""

    def __init__(self, hunks: Sequence[Hunk]) -> None:
        self.hunks = hunks
        self._starts = [hunk.old_start for hunk in hunks]

    def allowed(self, place: int) -> tuple[int, int]:
        """The places in the new text that an old place may have moved to.

        Inside a stretch that changed, any place of the stretch that replaced it; elsewhere the old place
        moved by the lengths the changes before it added or removed.
        """
        index = bisect_right(self._starts, place) - 1
        if index < 0:
            return place, place
        hunk = self.hunks[index]
        if place <= hunk.old_end:
            return hunk.new_start, hunk.new_end
        shifted = place + hunk.new_end - hunk.old_end
        return shifted, shifted


def _where(tokens: Sequence[str], place: int) -> str:
    before = tokens[max(0, place - CONTEXT_TOKENS):place]
    return f'after "{" ".join(before)}"' if before else "at the start"


def _slot_words(slot: tuple[int, ...]) -> str:
    """Where an element without text stands in its owner, for a report line."""
    number, first, last = slot
    where = f" (in elements {first + 1}-{last})" if last > first else ""
    return f"element {number + 1}{where}"


def _fraktion_words(fraktion: str) -> str:
    return "no Fraktion" if fraktion in ("", NO_FRAKTION) else f"Fraktion {fraktion}"


def _overlap(start: int, end: int, other_start: int, other_end: int) -> bool:
    """Two stretches of text share a token; an empty one need only lie within the other."""
    if start == end or other_start == other_end:
        return start <= other_end and other_start <= end
    return max(start, other_start) < min(end, other_end)


def placed_differences(
    kind: str, old: Sequence[Entry], new: Sequence[Entry], places: PlaceMap,
    old_tokens: Sequence[str], new_tokens: Sequence[str],
) -> list[Difference]:
    """Entries kept at a place: each old one must find an equal new one where its text went."""
    # By value, and for an element without text by its slot too, which must agree: a run of equal bars stays linear.
    by_value: dict[tuple[str, tuple[int, ...]], tuple[list[int], list[int]]] = {}
    for index, entry in sorted(enumerate(new), key=lambda pair: pair[1].start):
        starts, indexes = by_value.setdefault((entry.value, entry.slot), ([], []))
        starts.append(entry.start)
        indexes.append(index)
    taken: set[int] = set()
    unmatched: list[Entry] = []
    recoloured: list[tuple[int, Difference]] = []
    for entry in old:
        low, high = places.allowed(entry.start)
        end_low, end_high = places.allowed(entry.end)
        starts, indexes = by_value.get((entry.value, entry.slot), ([], []))
        found = None
        if entry.slot == OWN:
            for position in range(bisect_left(starts, low), len(starts)):
                if starts[position] > high:
                    break
                candidate = indexes[position]
                if candidate not in taken and end_low <= new[candidate].end <= end_high:
                    found = candidate
                    break
        else:
            # An element without text stands in its owner's text, and a restyle may wrap it with part of that
            # text (a bar with its count): any new owner that shares text with where the old one went will do.
            for position in range(bisect_right(starts, end_high) - 1, -1, -1):
                candidate = indexes[position]
                if candidate not in taken and _overlap(low, end_high, new[candidate].start, new[candidate].end):
                    found = candidate
                    break
        if found is None:
            unmatched.append(entry)
        else:
            taken.add(found)
            if entry.fraktion and (new[found].fraktion or NO_FRAKTION) != entry.fraktion:
                recoloured.append((entry.start, Difference(
                    "state", f"{entry.value}: {_fraktion_words(entry.fraktion)} -> {_fraktion_words(new[found].fraktion)} "
                             f"({_where(old_tokens, entry.start)})")))
    left = [(index, entry) for index, entry in enumerate(new) if index not in taken]
    found: list[tuple[int, Difference]] = recoloured
    # The same value somewhere else: it moved.
    still_old: list[Entry] = []
    for entry in unmatched:
        same = next((pair for pair in left if pair[1].value == entry.value), None)
        if same is None:
            still_old.append(entry)
            continue
        left.remove(same)
        before, after = _where(old_tokens, entry.start), _where(new_tokens, same[1].start)
        if before == after and entry.slot and same[1].slot and entry.slot != same[1].slot:
            # The same owner, another of its elements without text: say which.
            found.append((entry.start, Difference(kind, f"{entry.value} moved among the elements without text {before}: "
                                                        f"{_slot_words(entry.slot)} -> {_slot_words(same[1].slot)}")))
            continue
        if before == after:
            # Same start, other end: say what it covers now.
            covered = f"now covers {_shown(new_tokens[same[1].start:same[1].end])} (was {_shown(old_tokens[entry.start:entry.end])})"
            found.append((entry.start, Difference(kind, f"{entry.value} {covered}")))
            continue
        found.append((entry.start, Difference(kind, f"{entry.value} moved: {before} -> {after}")))
    # A different value at the same place: it changed.
    lost: list[Entry] = []
    for entry in still_old:
        low, high = places.allowed(entry.start)
        end_low, end_high = places.allowed(entry.end)
        # Paired for the wording only, so an empty element's slot need not agree: "open" on one bar became "open" on the next.
        same = next((pair for pair in left if pair[1].family == entry.family and bool(pair[1].slot) == bool(entry.slot)
                     and low <= pair[1].start <= high and end_low <= pair[1].end <= end_high), None)
        if same is None:
            lost.append(entry)
            continue
        left.remove(same)
        found.append((entry.start, Difference(
            kind, f"{entry.value} -> {same[1].value} ({_where(old_tokens, entry.start)})")))
    found += [(entry.start, Difference(kind, f"{entry.value} lost ({_where(old_tokens, entry.start)})")) for entry in lost]
    found += [(entry.start, Difference(kind, f"{entry.value} added ({_where(new_tokens, entry.start)})")) for _, entry in left]
    return [difference for _, difference in sorted(found, key=lambda pair: pair[0])]


def _dot_pool(
    dot: Dot, new: Sequence[Dot], taken: set[int], owner: tuple[int, int], place: tuple[int, int],
) -> list[int]:
    """The free new dots that may be ``dot``, whose owner went to the stretch ``owner`` and itself to ``place``.

    A wider element's empty children must not vouch for the dot of a row inside it, nor a mark beside the
    Fraktion's name for the dot before it. So the dots of owners inside the stretch come first, and of these the
    ones at the dot's own place; only where there is none may the dot have moved within the stretch. Among
    several dots of one owner the place and the number must agree.
    """
    low, high = owner
    pool = [
        index for index, candidate in enumerate(new)
        if low <= candidate.position <= high and index not in taken
        and _overlap(low, high, candidate.start, candidate.end)
        and (dot.count == 1 or candidate.number == dot.number)
    ]
    pool = [index for index in pool if low <= new[index].start and new[index].end <= high] or pool
    here = [index for index in pool if place[0] <= new[index].position <= place[1]]
    return here if here or dot.count > 1 else pool


def dot_differences(
    old: Sequence[Dot], new: Sequence[Dot], places: PlaceMap, old_tokens: Sequence[str], new_tokens: Sequence[str],
) -> list[Difference]:
    """Each old dot with an inline Fraktion colour needs a dot of its own on the new page, with the same Fraktion
    in effect, within the text its old owner went to (``_dot_pool``). The narrowest owners choose first; the order
    within one is kept. An old dot whose colour is no Fraktion's may go, but where the new page has a dot for it, that one may show none."""
    taken: set[int] = set()
    found: list[tuple[int, Difference]] = []
    wanted = sorted((dot for dot in old if dot.inline), key=lambda dot: (dot.end - dot.start, dot.start, dot.number))
    for dot in wanted:
        low, high = places.allowed(dot.start)[0], places.allowed(dot.end)[1]
        pool = _dot_pool(dot, new, taken, (low, high), places.allowed(dot.position))
        match = next((index for index in pool if (new[index].fraktion or NO_FRAKTION) == dot.fraktion), None)
        if match is None and dot.fraktion == NO_FRAKTION:
            if pool:
                found.append((dot.position, Difference(
                    "state", f"element without text: no Fraktion -> {_fraktion_words(new[pool[0]].fraktion)} "
                             f"({_where(old_tokens, dot.position)})")))
        elif match is None:
            found.append((dot.position, Difference(
                "state", f"Fraktion {dot.fraktion} on an element without text has no counterpart "
                         f"({_where(old_tokens, dot.position)})")))
        else:
            taken.add(match)
    return [difference for _, difference in sorted(found, key=lambda pair: pair[0])]


def item_differences(old: Content, new: Content, places: PlaceMap) -> list[Difference]:
    """Each list item, term, description and group of a ``dl`` of the old page needs an element, of any tag, that covers the same text
    on the new one: a restyle may turn a list into cards or a table, but not move a figure into the next item."""
    covered = sorted(new.covered)
    found: list[Difference] = []
    for item in sorted(old.items, key=lambda item: item.start):
        low, high = places.allowed(item.start)
        end_low, end_high = places.allowed(item.end)
        kept = (low, end_low) in new.covered
        position = bisect_left(covered, (low, end_low))
        while not kept and position < len(covered) and covered[position][0] <= high:
            kept = end_low <= covered[position][1] <= end_high
            position += 1
        if not kept:
            found.append(Difference("cell", f"{item.value} {_shown(old.tokens[item.start:item.end])} no longer stands in an "
                                            f"element of its own ({_where(old.tokens, item.start)})"))
    return found


def id_differences(
    old: Sequence[Entry], new: Sequence[Entry], places: PlaceMap, old_tokens: Sequence[str], new_tokens: Sequence[str],
) -> list[Difference]:
    """Every id of the old page: lost, moved to other content, or now there more often. Added ids are fine."""
    new_places: dict[str, list[int]] = {}
    for entry in new:
        new_places.setdefault(entry.value, []).append(entry.start)
    old_count = Counter(entry.value for entry in old)
    found: list[Difference] = []
    repeated: set[str] = set()
    for entry in old:
        there = new_places.get(entry.value, [])
        if not there:
            found.append(Difference("id", f'"{entry.value}" lost ({_where(old_tokens, entry.start)})'))
            continue
        if len(there) > old_count[entry.value] and entry.value not in repeated:
            repeated.add(entry.value)
            found.append(Difference("id", f'"{entry.value}" now stands {len(there)} times (was {old_count[entry.value]})'))
        low, high = places.allowed(entry.start)
        if not any(low <= place <= high for place in there):
            found.append(Difference(
                "id", f'"{entry.value}" moved: {_where(old_tokens, entry.start)} -> {_where(new_tokens, there[0])}'))
    return found


def _on_kept_text(old: Sequence[Entry], new: Sequence[Entry], hunks: Sequence[Hunk]) -> tuple[list[Entry], list[Entry]]:
    """The states of both pages without those that only say how a text was out of reach (``OUT_OF_REACH``) where that
    text went or came as a whole: the text difference names it already. A text that was replaced and is newly out of
    reach keeps its state."""
    old_starts, new_starts = [hunk.old_start for hunk in hunks], [hunk.new_start for hunk in hunks]

    def around(entry: Entry, starts: list[int], end: str) -> Hunk | None:
        index = bisect_right(starts, entry.start) - 1
        inside = entry.value in OUT_OF_REACH and index >= 0 and entry.end <= getattr(hunks[index], end)
        return hunks[index] if inside else None

    new_kept: list[Entry] = []
    #: The changed stretches that still hold such a state on the new page.
    still: set[tuple[Hunk, str]] = set()
    for entry in new:
        hunk = around(entry, new_starts, "new_end")
        if hunk is None or hunk.old_start < hunk.old_end:
            new_kept.append(entry)
            if hunk:
                still.add((hunk, entry.value))
    old_kept = [entry for entry in old if (hunk := around(entry, old_starts, "old_end")) is None or (hunk, entry.value) in still]
    return old_kept, new_kept


def compare_content(old: Content, new: Content) -> list[Difference]:
    hunks = walk(old.tokens, new.tokens)
    places = PlaceMap(hunks)
    old_states, new_states = _on_kept_text(old.states, new.states, hunks)
    found = sequence_differences("text", old.tokens, new.tokens)
    for kind, before, after in (
        ("label", old.labels, new.labels),
        ("link", old.links, new.links), ("data", old.data, new.data), ("state", old_states, new_states),
        ("cell", old.cells, new.cells), ("style", old.percents, new.percents),
    ):
        found += placed_differences(kind, before, after, places, old.tokens, new.tokens)
    found += item_differences(old, new, places)
    found += dot_differences(old.dots, new.dots, places, old.tokens, new.tokens)
    found += id_differences(old.ids, new.ids, places, old.tokens, new.tokens)
    return found


STARTS_WITH_NUMBER = re.compile(r"^[+\-\u2212\u00b1]?\d")
MULTISET_KINDS = ("number", "link", "data")
MULTISET_NOTE = (
    "Compared as multisets: numeric tokens (text and labels), link targets and data-* values, those of options and fields included. "
    "Not compared: wording, order, place, table cells, labels that are no number, ids, bar widths, states and Fraktion classes."
)


def multiset_differences(old: Content, new: Content) -> list[Difference]:
    """The fallback for copy and structure that change together: what is there, not where or in what words."""

    def counts(content: Content) -> dict[str, Counter]:
        numbers: Counter = Counter(token for token in content.tokens if STARTS_WITH_NUMBER.match(token))
        for entry in content.labels:
            numbers.update(token for token in tokenize(entry.value) if STARTS_WITH_NUMBER.match(token))
        return {
            "number": numbers,
            "link": Counter(entry.value for entry in content.links),
            "data": Counter(entry.value for entry in content.data),
        }

    before, after = counts(old), counts(new)
    return [
        Difference(kind, f"{value} (old {before[kind][value]}, new {after[kind][value]})")
        for kind in MULTISET_KINDS
        for value in sorted(set(before[kind]) | set(after[kind]))
        if before[kind][value] != after[kind][value]
    ]


@dataclass
class PageResult:
    path: str
    differences: list[Difference]


def print_page(result: PageResult, out: TextIO) -> None:
    print(result.path, file=out)
    for kind in KIND_ORDER:
        shown = [d for d in result.differences if d.kind == kind]
        for difference in shown[:KIND_LIMIT]:
            print(f"  {kind}: {difference.detail}", file=out)
        if len(shown) > KIND_LIMIT:
            print(f"  ... {len(shown) - KIND_LIMIT} more {kind} differences not shown", file=out)


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


# -------------------------------------------------------------------------- cli


class CompareError(Exception):
    """An input that cannot be compared (exit code 2)."""


def decode(path: Path, raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CompareError(f"{path}: not UTF-8 ({error})") from error


def find_pages(root: Path) -> dict[str, Path]:
    pages = {path.relative_to(root).as_posix(): path for path in sorted(root.rglob("*.html")) if path.is_file()}
    if not pages:
        raise CompareError(f"{root}: no pages (*.html) below it")
    return pages


@dataclass
class Totals:
    compared: int = 0
    identical: int = 0
    differing: int = 0
    differences: int = 0
    only_old: list[str] = field(default_factory=list)
    only_new: list[str] = field(default_factory=list)
    skips_old: Counter = field(default_factory=Counter)
    skips_new: Counter = field(default_factory=Counter)

    @property
    def parsed(self) -> int:
        return self.compared - self.identical

    @property
    def clean(self) -> bool:
        return not (self.differences or self.only_old or self.only_new)


def compare_pair(old_text: str, new_text: str, *, multiset: bool) -> tuple[list[Difference], Counter, Counter]:
    old = extract(old_text)
    new = extract(new_text, only=old.holds)
    found = multiset_differences(old, new) if multiset else compare_content(old, new)
    return found, old.skips, new.skips


def compare_inputs(old: Path, new: Path, *, multiset: bool, out: TextIO) -> Totals:
    """Compare two page files or two build directories, printing each differing page as it is found."""
    for path in (old, new):
        if not path.exists():
            raise CompareError(f"{path}: no such file or directory")
    if old.is_file() != new.is_file():
        raise CompareError(f"{old} and {new}: one is a page, the other a directory")
    if old.is_file():
        pairs = [(new.name, old, new)]
        only_old: list[str] = []
        only_new: list[str] = []
    else:
        old_pages, new_pages = find_pages(old), find_pages(new)
        pairs = [(name, old_pages[name], new_pages[name]) for name in sorted(old_pages.keys() & new_pages.keys())]
        only_old, only_new = sorted(old_pages.keys() - new_pages.keys()), sorted(new_pages.keys() - old_pages.keys())
    totals = Totals(only_old=only_old, only_new=only_new)
    if multiset:
        print(MULTISET_NOTE, file=out)
    for name, old_path, new_path in pairs:
        totals.compared += 1
        old_raw, new_raw = old_path.read_bytes(), new_path.read_bytes()
        if old_raw == new_raw:
            totals.identical += 1
            continue
        found, old_skips, new_skips = compare_pair(decode(old_path, old_raw), decode(new_path, new_raw), multiset=multiset)
        totals.skips_old.update(old_skips)
        totals.skips_new.update(new_skips)
        if found:
            totals.differing += 1
            totals.differences += len(found)
            print_page(PageResult(name, found), out)
    return totals


def print_summary(totals: Totals, out: TextIO) -> None:
    for label, names in (("old", totals.only_old), ("new", totals.only_new)):
        for name in names[:KIND_LIMIT]:
            print(f"Only in {label}: {name}", file=out)
        if len(names) > KIND_LIMIT:
            print(f"Only in {label}: ... {len(names) - KIND_LIMIT} more not shown", file=out)
    if not totals.parsed:
        print("Skipped: no page was parsed", file=out)
    else:
        counted = [
            f"{name} {totals.skips_old[name]} / {totals.skips_new[name]}"
            for name in SKIP_ORDER if totals.skips_old[name] or totals.skips_new[name]
        ]
        print(f"Skipped (old / new): {', '.join(counted)}" if counted else "Skipped: nothing", file=out)
    pages = _plural(totals.compared, "page")
    identical = f" ({totals.identical} byte-identical, not parsed)" if totals.identical else ""
    if totals.clean:
        print(f"No difference in {pages}{identical}.", file=out)
        return
    one_sided = f", {len(totals.only_old)} only in old, {len(totals.only_new)} only in new" if totals.only_old or totals.only_new else ""
    print(
        f"{pages} compared{identical}, {totals.differing} with differences, "
        f"{_plural(totals.differences, 'difference')}{one_sided}",
        file=out,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="compare_page_content.py",
        description=(
            "Report the content differences between two builds' pages (figures, labels, links, data-* values, "
            "bar widths, meaning-carrying classes), and none for a pure restyle. Read-only. "
            "Exit codes: 0 no difference, 1 a difference (a page on one side only counts), "
            "2 an input that cannot be compared."
        ),
    )
    # Strings, not Path: Path("") is the current directory, and an empty argument must be refused.
    parser.add_argument("old", help="baseline build directory or page")
    parser.add_argument("new", help="build directory or page after the change")
    parser.add_argument(
        "--multiset",
        action="store_true",
        help=(
            "for copy and structure that change together: compare only the multisets of numeric tokens, "
            "link targets and data-* values, ignoring words, order, place, table cells, labels that are no number, ids, bar widths, states and Fraktion classes"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if not (args.old.strip() and args.new.strip()):
            raise CompareError("an empty path: name a build directory or page on each side")
        totals = compare_inputs(Path(args.old), Path(args.new), multiset=args.multiset, out=sys.stdout)
    except (OSError, ValueError, CompareError) as error:
        print(f"ERROR [compare]: {error}", file=sys.stderr)
        return 2
    print_summary(totals, sys.stdout)
    return 0 if totals.clean else 1


if __name__ == "__main__":
    sys.exit(main())
