"""How the parser reads text out of the Plenarprotokoll XML: the one whitespace
rule, the paragraph join, the walk that collects ``<p>`` texts into printed
paragraphs, the ``klasse`` values those readers compare, and the reader that
skips page anchors.

A change here that changes the shape of a stored text must bump
``speech_kinds.VERSION`` (checked in ``persist_store`` and ``build_site``); no
digest covers this file. ``collapse_whitespace`` also feeds every stored key
and id (``stable_ids.key_text``, ``persist_store.clean``,
``derive.clean_text``), so changing it is an identity change as well as a text
change: replay a store and compare (README "Validate a data correction").

Imports only the standard library, so every layer may import it.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Iterable, Iterator

#: The speaker marker ``<p klasse="redner">``: a ``<redner>`` and its printed label.
KLASSE_REDNER = "redner"
#: A label printed as a paragraph of its own (``<p klasse="N">``).
KLASSE_NAME = "N"
#: "Ohne Einzug": set flush, it continues the paragraph a ``<kommentar>`` interrupted.
KLASSE_OHNE_EINZUG = "O"
#: A block quote.
KLASSE_ZITAT = "Z"
#: A Fragestunde question the Sitzungsleitung reads out.
KLASSEN_VORGELESEN = frozenset({"p", "P"})


def collapse_whitespace(value: str) -> str:
    """``value`` with every run of whitespace read as one space and both ends
    stripped. NBSP and every other character ``str.isspace`` accepts count as
    whitespace. Str only: each caller keeps its own rule for None, blank and
    non-str input."""
    return " ".join(value.split())


def without_brackets(name: str) -> str:
    """``name`` with each outermost matched pair of brackets and what it holds put to a
    space, so a bracket inside a bracket goes with its outer one ("Beck (Köln (Nord))"
    is "Beck "). An unmatched "(" or ")" stays as text ("(ohne Klammerende"). One pass
    with a stack of open brackets, so a long unclosed run or deep nesting stays linear
    (a regex scan to the next ")" backtracked over an unclosed run)."""
    if "(" not in name:
        return name
    opened: list[int] = []
    spans: list[tuple[int, int]] = []
    for index, char in enumerate(name):
        if char == "(":
            opened.append(index)
        elif char == ")" and opened:
            start = opened.pop()
            # Pairs close inner first: this one holds every span that starts after it.
            while spans and spans[-1][0] > start:
                spans.pop()
            spans.append((start, index))
    if not spans:
        return name
    parts, end = [], 0
    for start, stop in spans:
        parts.append(name[end:start])
        end = stop + 1
    parts.append(name[end:])
    return " ".join(parts)


#: Between two paragraphs of a stored wording. One character, as the space it
#: replaces, so no character count depends on how often the print breaks; inside a
#: paragraph whitespace is collapsed, so a line feed is always a paragraph break.
PARAGRAPH_BREAK = "\n"


def join_paragraphs(paragraphs: list[str]) -> str:
    """A unit's wording as stored: its paragraphs, whitespace collapsed inside each
    and one ``PARAGRAPH_BREAK`` between them."""
    return PARAGRAPH_BREAK.join(text for text in (collapse_whitespace(p) for p in paragraphs) if text)


class ParagraphFlow:
    """Collects one walk's ``<p>`` texts into the printed paragraphs.

    Where a Zwischenruf or Beifall stands inside a paragraph, the XML ends the
    ``<p>``, prints the ``<kommentar>`` and goes on in a ``<p klasse="O">`` ("ohne
    Einzug": set flush in the print, where a new paragraph, klasse ``J``, is
    indented). That ``<p>`` continues the paragraph before it. Every other ``<p>``
    opens one, as does an ``O`` after anything but a ``<kommentar>``, and an ``O``
    after a block quote (klasse ``Z``), whose own words it does not continue.
    Iterate ``flow.walk(...)`` and call ``add`` for each text kept: every element
    it yields is seen, also one the caller skips.
    """

    def __init__(self) -> None:
        self._open: tuple[list[str], ...] = ()
        self._interrupted = False

    def walk(self, elements: Iterable[ET.Element]) -> Iterator[ET.Element]:
        for element in elements:
            self._see(element)
            yield element

    def _see(self, element: ET.Element) -> None:
        if element.tag == "kommentar":
            self._interrupted = True
        elif (element.tag != "p" and element.tag != "a") or element.get("klasse") == KLASSE_REDNER:
            self._open, self._interrupted = (), False

    def add(self, element: ET.Element, text: str, *targets: list[str]) -> None:
        continues = self._interrupted and element.get("klasse") == KLASSE_OHNE_EINZUG
        for target in targets:
            if continues and any(target is paragraphs for paragraphs in self._open):
                target[-1] = f"{target[-1]} {text}"
            else:
                target.append(text)
        self._open, self._interrupted = () if element.get("klasse") == KLASSE_ZITAT else targets, False


def is_page_anchor(elem: ET.Element) -> bool:
    return elem.tag == "a" and elem.get("typ") == "druckseitennummer"


def printed_parts(elem: ET.Element) -> Iterator[str]:
    """``itertext()`` without what a page anchor holds: its ``<seite>`` and
    ``<seitenbereich>`` name the page that begins there and are no words. The
    anchor's tail stays. Walks with an explicit stack, so deep nesting raises no
    ``RecursionError`` (``itertext()`` raised none either)."""
    # Pending work, last first: an element to read, or a tail string to yield.
    stack: list[ET.Element | str] = [elem]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
            continue
        yield item.text or ""
        for child in reversed(item):
            stack.append(child.tail or "")
            if not is_page_anchor(child):
                stack.append(child)


def printed_text(elem: ET.Element | None) -> str:
    """An element's printed words on one line: ``printed_parts`` joined, whitespace
    collapsed; ``""`` for None."""
    if elem is None:
        return ""
    return collapse_whitespace("".join(printed_parts(elem)))
