"""Read a rendered page in a test without depending on its markup.

    page = Page(markup)
    page.text()               # as a browser shows it
    page.links()              # the hrefs of its links, in order
    page.data("data-id")      # the values of one attribute, in order
    page.select("a.btn[data-x]")   # elements: tag, .class, [attr], [attr="value"] on one element

A selected element has ``attrs`` and the same four methods, so a descendant
selector is ``select()`` on a result. The parser is the one scripts/compare_page_content.py
reads pages with, so a test and the page comparison see the same page.
"""

from __future__ import annotations

import re
from typing import Iterator

import _support  # noqa: F401
from compare_page_content import ENTER, EXIT, TEXT, Node, events, read_tree

#: Elements a browser breaks the line around: their text never joins its neighbours'.
BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "body", "br", "caption", "dd", "details", "div", "dl", "dt",
    "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "head", "header",
    "hr", "html", "li", "main", "nav", "ol", "option", "p", "pre", "section", "summary", "table", "tbody", "td",
    "tfoot", "th", "thead", "title", "tr", "ul",
})
#: Elements whose content is code, not text.
CODE_TAGS = frozenset({"script", "style"})

_SELECTOR = re.compile(
    r"""^(?P<tag>[a-zA-Z][a-zA-Z0-9-]*)?
        (?P<rest>(?:\.[\w-]+|\[[\w:-]+(?:=(?:"[^"]*"|[^\]"\s]*))?\])*)$""",
    re.X,
)
_PART = re.compile(r"""\.(?P<cls>[\w-]+)|\[(?P<attr>[\w:-]+)(?:=(?:"(?P<quoted>[^"]*)"|(?P<bare>[^\]"\s]*)))?\]""")


class _Selector:
    def __init__(self, selector: str) -> None:
        match = _SELECTOR.match(selector)
        if match is None or not selector:
            raise ValueError(f"unsupported selector {selector!r}: tag, .class and [attr] or [attr=\"value\"] on one element")
        self.tag = match["tag"]
        self.classes: list[str] = []
        self.attributes: list[tuple[str, str | None]] = []
        for part in _PART.finditer(match["rest"]):
            if part["cls"] is not None:
                self.classes.append(part["cls"])
            else:
                value = part["quoted"] if part["quoted"] is not None else part["bare"]
                self.attributes.append((part["attr"], value))

    def matches(self, node: Node) -> bool:
        if self.tag is not None and node.tag != self.tag:
            return False
        if self.classes:
            present = node.attrs.get("class", "").split()
            if any(name not in present for name in self.classes):
                return False
        for name, value in self.attributes:
            if name not in node.attrs or (value is not None and node.attrs[name] != value):
                return False
        return True


def _elements(node: Node, *, own: bool) -> Iterator[Node]:
    """The elements below ``node`` in document order, and ``node`` itself first when ``own``."""
    entered = events(node)
    first = next(entered)[1]
    if own:
        yield first  # type: ignore[misc]
    for kind, item in entered:
        if kind == ENTER:
            yield item  # type: ignore[misc]


class Element:
    """A part of a page: its tag and attributes, and the same readers as the page."""

    def __init__(self, node: Node) -> None:
        self._node = node

    @property
    def tag(self) -> str:
        return self._node.tag

    @property
    def attrs(self) -> dict[str, str]:
        return self._node.attrs

    def text(self) -> str:
        """Visible text as a browser shows it: inline elements join, a block boundary is one space."""
        parts: list[str] = []
        hidden = 0
        for kind, item in events(self._node):
            if kind == TEXT:
                if not hidden:
                    parts.append(item)  # type: ignore[arg-type]
                continue
            tag = item.tag  # type: ignore[union-attr]
            if tag in CODE_TAGS:
                hidden += 1 if kind == ENTER else -1
            elif tag in BLOCK_TAGS:
                parts.append(" ")
        return " ".join("".join(parts).split())

    def links(self) -> list[str]:
        """The href of every link in the element, itself included, in document order."""
        return [
            node.attrs["href"] for node in _elements(self._node, own=True)
            if node.tag in ("a", "area") and "href" in node.attrs
        ]

    def data(self, attr: str) -> list[str]:
        """The value of attribute ``attr`` (its full name, e.g. ``data-id``) on every element that has it, itself included."""
        return [node.attrs[attr] for node in _elements(self._node, own=True) if attr in node.attrs]

    def select(self, selector: str) -> list[Element]:
        """The descendants matching one simple selector, in document order."""
        wanted = _Selector(selector)
        return [Element(node) for node in _elements(self._node, own=False) if wanted.matches(node)]


class Page(Element):
    """A rendered page, or a fragment of one."""

    def __init__(self, markup: str) -> None:
        super().__init__(read_tree(markup))
