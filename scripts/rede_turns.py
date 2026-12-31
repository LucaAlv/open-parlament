"""Who speaks in a ``<rede>``.

The XML prints a Rede as one flat run of elements: a label, then what its person says,
until the next label. ``read`` gives that run once, as turns, each with who speaks in
it. A label is a speaker marker (``<p klasse="redner">``) or the chair's ``<name>``.
WP 18 and 19 print the chair as a marker too, with a presidium role; ``is_chair`` is
the one place that says so.

A turn holds the source's elements and does not change; a rule that edits the tree
(a role removed, a chair found, a Rede split) reads the turns again after it.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import NamedTuple

import derive
import protocol_text

#: The speaker of a turn: the Sitzungsleitung, the person whose ``<rede>`` it is, somebody
#: else, or a marker that names no one. A ``<name>`` is the chair's ("Präsidentin Julia
#: Klöckner:"): the other speakers WP 18 and 19 print so are listed and rewritten into markers
#: before the turns are read (``mark_name_speakers``), and an unlisted one withholds its unit.
CHAIR = "chair"
OWNER = "owner"
OTHER = "other"
UNPLACED = "unplaced"


class Turn(NamedTuple):
    """One label and everything printed under it."""

    speaker: str
    #: The ``<name>`` or marker; None for what stands before the first label, which is the owner's.
    label: ET.Element | None
    #: The ordinal of the marker among the ``<rede>``'s, resumptions counted; 0 where the label is none.
    marker: int
    #: Everything after the label, page anchors and ``<kommentar>`` included.
    elements: tuple[ET.Element, ...]

    @property
    def redner(self) -> ET.Element | None:
        return self.label.find("redner") if self.label is not None and self.marker else None

    @property
    def key(self) -> str | None:
        return redner_key(self.redner)

    def printed(self) -> tuple[ET.Element, ...]:
        """The label and what stands under it, as the source prints them."""
        return self.elements if self.label is None else (self.label, *self.elements)

    def paragraphs(self) -> list[ET.Element]:
        return [element for element in self.elements if element.tag == "p"]

    def words(self) -> str:
        """What is said in the turn: the rest of the marker's own paragraph and the paragraphs under it."""
        said = [marker_words(self.label)] if self.marker and self.label is not None else []
        return " ".join(filter(None, said + [protocol_text.printed_text(p) for p in self.paragraphs()]))


def is_label(element: ET.Element) -> bool:
    return element.tag == "name" or is_marker(element)


def is_marker(element: ET.Element) -> bool:
    return element.tag == "p" and element.get("klasse") == protocol_text.KLASSE_REDNER


def read(rede: ET.Element) -> list[Turn]:
    """The turns of ``rede`` in printed order. Every child stands in exactly one."""
    own = redner_key(owner(rede))
    turns: list[Turn] = []
    marker = 0
    label: ET.Element | None = None
    elements: list[ET.Element] = []

    def close() -> None:
        if label is None:
            if elements:
                turns.append(Turn(OWNER, None, 0, tuple(elements)))
        elif label.tag == "name":
            turns.append(Turn(CHAIR, label, 0, tuple(elements)))
        else:
            turns.append(Turn(_marker_speaker(label.find("redner"), own), label, marker, tuple(elements)))

    for child in rede:
        if not is_label(child):
            elements.append(child)
            continue
        close()
        label, elements = child, []
        marker += is_marker(child)
    close()
    return turns


def _marker_speaker(redner: ET.Element | None, own: str | None) -> str:
    key = redner_key(redner)
    if key is None:
        return UNPLACED
    if key == own:
        return OWNER
    return CHAIR if is_chair(redner) else OTHER


def owner(rede: ET.Element) -> ET.Element | None:
    """The ``<redner>`` of the first marker, whose ``<rede>`` it is."""
    return rede.find(f"./p[@klasse='{protocol_text.KLASSE_REDNER}']/redner")


def redner_key(redner: ET.Element | None) -> str | None:
    """The person a ``<redner id="...">`` names, or None when it names nobody
    (a merged record's two ids name the first)."""
    return derive.first_redner_id(redner.attrib.get("id")) if redner is not None else None


def is_chair(redner: ET.Element | None) -> bool:
    """Whether a marker prints the Sitzungsleitung: by a presidium role (ADR 0004), or because a
    rule found the chair under a plain marker (``sitzungsleitung="1"``, 18/62)."""
    if redner is None:
        return False
    long, short = effective_role(redner)
    return redner.get("sitzungsleitung") == "1" or presidium_role(long or short, redner)


def presidium_owner(rede: ET.Element) -> bool:
    """Whether the owner marker of ``rede`` carries a presidium role."""
    return is_chair(owner(rede))


def presidium_role(role: str | None, redner: ET.Element | None = None) -> bool:
    """``derive.is_presidium_role`` with the printed name parts of ``redner``."""
    name = redner.find("name") if redner is not None else None
    parts = [protocol_text.printed_text(name.find(tag)) for tag in ("titel", "vorname", "namenszusatz", "nachname")] if name is not None else []
    return derive.is_presidium_role(role, parts)


def _role_text(elem: ET.Element | None) -> str | None:
    return protocol_text.printed_text(elem).replace("\xad", "") or None


def _same_role(structured: str, printed: str) -> bool:
    """The structured role is the bare title of the printed "(Land)" one (R2).
    A ministry abbreviation and its long form need no reconciling: a Sprechrolle
    rule maps both to the Bundesregierung."""
    return printed.startswith(f"{structured} (") and derive.side_of_role(printed) == "bundesrat"


def effective_role(redner: ET.Element | None) -> tuple[str | None, str | None]:
    """Occurrence-specific structured or printed role; never a person's job."""
    if redner is None:
        return None, None
    long = _role_text(redner.find("name/rolle/rolle_lang"))
    short = _role_text(redner.find("name/rolle/rolle_kurz"))
    printed = None
    # A role follows the printed name and a comma, before the label's colon.
    label = protocol_text.collapse_whitespace(redner.tail or "").replace("\xad", "").split(":", 1)[0]
    for match in re.finditer(",", label):
        suffix = label[match.end():].strip()
        if derive.side_of_role(suffix):
            printed = suffix
            break
    structured = long or short
    if structured and printed and derive.side_of_role(structured) != derive.side_of_role(printed):
        if not _same_role(structured, printed):
            raise ValueError(f"conflicting roles at redner {redner.get('id')}: {structured!r} / {printed!r}")
        # The printed spelling is the one a Sprechrolle rule maps.
        return printed, short
    return (long, short) if structured else (printed, None)


def marker_words(marker: ET.Element) -> str:
    """What a speaker-marker paragraph prints after its label's colon: the tail of
    its ``<redner>`` and everything after it, inline elements (``<sub>``, a link)
    included. The colon is the first one in text outside those elements (the
    ``<redner>`` tail, or the tail of an element that interrupts the label, as in
    ``Name (<i>SPD</i>):``); a colon inside an element is no label colon."""
    redner = marker.find("redner")
    if redner is None:
        return ""
    # (text, outside): `outside` marks text a label can hold.
    parts = [(redner.tail or "", True)]
    for element in list(marker)[list(marker).index(redner) + 1:]:
        parts.append(("" if protocol_text.is_page_anchor(element) else "".join(protocol_text.printed_parts(element)), False))
        parts.append((element.tail or "", True))
    for index, (text, outside) in enumerate(parts):
        if outside and ":" in text:
            return protocol_text.collapse_whitespace("".join([text.partition(":")[2], *(part for part, _ in parts[index + 1:])]))
    return ""
