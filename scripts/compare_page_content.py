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
  words, numbers and punctuation marks. An element boundary always ends a token.
  An empty table cell is one token of its own, so ``1|23`` is not ``12|3``.
* ``label``: hover texts and dates (``data-tip``, ``title``, ``aria-label``,
  ``alt``, ``placeholder``, ``datetime``), by order: which attribute holds a
  text does not matter.
* ``link``: ``href``, ``src``, ``action`` and a meta refresh target, by place.
* ``data``: ``data-*`` values (without ``data-component`` and ``data-tip``), by place.
* ``state``: ``aria-current``, ``hidden`` and the meaning of each class in
  ``MEANING_CLASSES``, by place. On an element without text the entry also
  carries its percentages and hover text, so "open" on the wrong one of two bars
  is a difference.
* ``id``: every id of the old page: lost, moved to other content or now there twice.
* ``style``: percentages in inline styles (bar widths), by order.

A place is the number of text tokens before an element (for a link also at its
end). Comparing the texts maps old places to new ones; an entry inside a changed
stretch matches any place in the stretch that replaced it. So one figure edited
inside a link is one difference, and a link that moves to another row is one too.

Skipped and counted per side: ``script``, ``style``, nodes with class
``dev-only``, ``data-component``, inline values that are no percentage, Fraktion
classes (``f-*``) only the new page has, SVG shapes (their coordinates are not
compared) and asset links (stylesheet, icon, preload). Inline colours are in the
inline values: DESIGN.md moves them into classes.

``--multiset`` is the fallback for a change of copy and structure together: it
compares the multisets of numeric tokens, link targets and ``data-*`` values and
says that wording, order, place, bar widths and states were not compared.

Byte-identical pages are counted and not parsed. Run on two separate builds of
the same data, the front page differs by its build clock; see "Build clock" in
``docs/plans``-adjacent notes of the PR that added this tool.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

from html.parser import HTMLParser
from typing import Iterator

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
        node = Node(tag, {name: "" if value is None else value for name, value in attrs})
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
        self.open[-1].children.append(data)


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
