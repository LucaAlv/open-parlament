"""Reads markup of scripts/render/ as a tree, with the standard library only.
tests/_page.py (docs/plans/render-layer-and-order.md L5) replaces this once it
is on main."""
from __future__ import annotations

from html.parser import HTMLParser
from typing import Iterator

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Element:
    def __init__(self, tag: str, attributes: dict[str, str]) -> None:
        self.tag = tag
        self.attributes = attributes
        self.children: list[Element | str] = []

    def __getitem__(self, name: str) -> str:
        return self.attributes[name]

    def get(self, name: str) -> str | None:
        return self.attributes.get(name)

    @property
    def classes(self) -> set[str]:
        return set((self.get("class") or "").split())

    def walk(self) -> Iterator[Element]:
        """Every element below this one, in document order."""
        for child in self.children:
            if isinstance(child, Element):
                yield child
                yield from child.walk()

    def all(self, tag: str | None = None, **wanted: str) -> list[Element]:
        """Elements by tag, by ``class_`` and by attribute (``data_x="y"``)."""
        name = wanted.pop("class_", None)
        pairs = {key.replace("_", "-"): value for key, value in wanted.items()}
        return [
            element for element in self.walk()
            if (tag is None or element.tag == tag)
            and (name is None or name in element.classes)
            and all(element.get(key) == value for key, value in pairs.items())
        ]

    def one(self, tag: str | None = None, **wanted: str) -> Element:
        found = self.all(tag, **wanted)
        if len(found) != 1:
            raise AssertionError(f"expected one {tag or 'element'} {wanted}, found {len(found)}")
        return found[0]

    def text(self, *, hidden: bool = True) -> str:
        """The text below, with single spaces. ``hidden=False`` leaves out what
        assistive technology does not get (``aria-hidden``), scripts and styles."""
        parts: list[str] = []

        def collect(element: Element) -> None:
            for child in element.children:
                if isinstance(child, str):
                    parts.append(child)
                elif hidden or (child.get("aria-hidden") != "true" and child.tag not in {"script", "style"}):
                    space = "" if child.tag in {"a", "b", "span", "strong", "time", "i"} else " "
                    parts.append(space)
                    collect(child)
                    parts.append(space)

        collect(self)
        return " ".join("".join(parts).split())


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        names = [name for name, _ in attributes]
        if len(names) != len(set(names)):
            raise AssertionError(f"<{tag}> repeats an attribute: {names}")
        element = Element(tag, {name: value or "" for name, value in attributes})
        self.stack[-1].children.append(element)
        if tag not in VOID:
            self.stack.append(element)

    def handle_endtag(self, tag: str) -> None:
        if self.stack[-1].tag != tag:
            raise AssertionError(f"</{tag}> closes <{self.stack[-1].tag}>")
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse(markup: str) -> Element:
    """The tree of ``markup``. Raises for an unclosed or wrongly nested tag and a
    repeated attribute, which a browser would repair silently."""
    builder = _Builder()
    builder.feed(markup)
    builder.close()
    if len(builder.stack) != 1:
        raise AssertionError(f"<{builder.stack[-1].tag}> is never closed")
    return builder.root
