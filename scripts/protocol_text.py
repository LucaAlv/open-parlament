"""How the parser reads text out of the Plenarprotokoll XML: the soft hyphens,
lost spaces and divided compounds of the files (``read_protocol``), the one whitespace rule, the
paragraph join, the walk that collects ``<p>`` texts into printed paragraphs, the ``klasse`` values those readers compare, and the reader that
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

import re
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


#: The character that marks where a word may break and prints nothing unless a line
#: ends there. The files of WP 18 (from 18/119) and WP 19 (to 19/109) hold some 7,800.
SOFT_HYPHEN = "\u00ad"
#: Names written as one word: here a soft hyphen before a capital is no hyphen.
_ONE_WORD = ("DeutschlandTrend", "GeoForschungsZentrum", "LuxLeaks", "PowerPoint", "ProgRess", "StreetScooter",
             # In addresses.
             "NewsEvents", "PerPage", "StellungnahmeAsyl", "VisaEinreise")
_ONE_WORD_BREAK = re.compile("|".join(
    f"(?<={name[:at]}){SOFT_HYPHEN}(?={name[at:]})"
    for name in _ONE_WORD for at in range(1, len(name)) if name[at].isupper() and name[at - 1].islower()))
_LETTER = r"[^\W\d_]"
_SMALL = "[a-zäöüß]"
#: In order; each takes the soft hyphens it reads, the last one takes the rest.
_SOFT_HYPHEN_RULES = (
    (_ONE_WORD_BREAK, ""),
    (re.compile(f"(?<=BAföG){SOFT_HYPHEN}(?=ÄndG)"), ""),  # 19/108, one word in the other files
    # A name or compound divided after the hyphen it has: "Strack-| Zimmermann", "Walter- |Borjans".
    (re.compile(rf"(?<=\w[-‑])(?:{SOFT_HYPHEN}+\s+|\s+{SOFT_HYPHEN}+\s*)(?=\w)"), ""),
    (re.compile(f"(?<=Gem) einde{SOFT_HYPHEN} (?=verkehrs)"), "einde"),  # 18/228, divided twice
    # The hyphen of a compound, set as a soft one: "NATO|Kräfte", "Steuer| und Sozialrecht".
    (re.compile(f"(?<={_LETTER}){SOFT_HYPHEN}(?=[A-ZÄÖÜ])"), "-"),
    (re.compile(f"(?<={_LETTER}){SOFT_HYPHEN}(?= und )"), "-"),
    (re.compile(f"(?<=NATO){SOFT_HYPHEN}(?=geführt)"), "-"),  # 19/4, so printed
    # A word the file divides with a space: "Be| schäftigte", "Grenz | übergängen", and
    # three with the space before the mark. "Mantra| der" is the one pair of two words.
    (re.compile(f"(?<={_SMALL})(?<!Mantra) ?{SOFT_HYPHEN} (?={_SMALL})"), ""),
    (re.compile(f"(?<=Adres) {SOFT_HYPHEN}(?=sat)|(?<=Hon) {SOFT_HYPHEN}(?=our)|(?<=Verkehrs) {SOFT_HYPHEN}(?=infra)"), ""),
    (re.compile(SOFT_HYPHEN), ""),
)

#: What the rule below would divide and must not, read place by place in the files of
#: WP 18 and 19 (2026-12-28) and of WP 20 and 21 (2026-12-30): names, abbreviations,
#: a comma set as an opening quote ("zum,Supergrundrecht’"), the label of a TOP's
#: referrals, which the print sets on a line of its own, and the rest of two addresses
#: the file divides with spaces.
_NO_LOST_SPACE = ("Belltower.News", "Beta.Bund", "Blickpunkt:Film", "Content.Outlook", "Covid.Ex", "DTEC.Bw", "Deutscher.Soldat",
                  "Ext.Orga", "Fam.Asyl", "Frei.Wild", "Kontext:Wochenzeitung", "Land.Digital", "Logbuch:Netzpolitik",
                  "PharmNet.Bund",
                  "Pro!Afrika", "VorOrt.Vernetzt.Verbunden", "Wein.Schöner.Land", "zum,Supergrundrecht",
                  "Überweisungsvorschlag:", "brandgefaehrlich,waermedaemmung", "iga.Report", "nennen;art1459")
#: From WP 20 on, a dot between two words with a capital belongs to a name ("Table.Media",
#: "Smarte.Land.Regionen"), as at each of the 18 such places in the files of WP 20 and 21;
#: "Abg.Sebastian" and "II.Zu" are none. In WP 18 and 19 most such places lost a space
#: ("GmbH.Diese"). A lost space left as it is does less harm than a name cut in two.
_DOTTED_NAME = re.compile(r"(?<![\w.])(?!Abg\.|[IVX]+\.)[A-ZÄÖÜ][\w-]*\.[A-ZÄÖÜ]")
_LOST_SPACES_IN_DOTTED_RUNS = frozenset({"18", "19"})
#: Whitespace-free runs that are an address and no wording. The number of a Drucksache
#: ("18/3183") and the slash of "CDU/CSU" are none.
_ADDRESS = re.compile(r"www\.|https?:|(?<!\d)(?<!CDU)/|(?<!CDU)/(?!\d)|/(?!\d|CSU)|[@_=\\]|\.(?:html?|pdf|de|com|org|net|eu)\b", re.IGNORECASE)
_WORD_END = rf"(?:(?<=[^\W_]{{2}})|(?<=[^\W_]{{2}}-)|(?<=[)\]]))"
_LOST_SPACE = re.compile(
    f"{_WORD_END}([.!?:;,][“«)]?)(?=[A-ZÄÖÜ]{_SMALL})"  # "ist.Dort", "beenden“.Ich", "GmbH.Diese", "[SPD]:Man"
    f"|(?<={_SMALL}{_SMALL})([“«)][.!?:])(?=[A-ZÄÖÜ]{_SMALL})"
    rf"|(?<![^\s(„])(\d\.)(?=[A-ZÄÖÜ]{_SMALL})"  # "1.Der Bundesrat"
    f"|{_WORD_END}([,;])(?={_LETTER}{_SMALL})"  # "sicherzustellen,dass", "FDP,der"
    f"|(?<={_SMALL}{_SMALL}):(?=[A-ZÄÖÜ]{{3}})"  # "steht:UNMISS"
    f"|(?<={_LETTER}{_LETTER}):(?!innen|publica|connect)(?={_SMALL}{{5}})"  # "läuft so:erste"
    f"|(?<={_LETTER}{_LETTER})[,:](?=„{_LETTER})|(?<={_SMALL}“),(?=„{_LETTER})"  # "fordern,„die"
    rf"|(?<={_SMALL}{_SMALL})[.?!](?=–(?:\s|$))"  # "nicht.– Jetzt"
    f"|(?<=–)([,;:.])(?={_LETTER}|„)")  # "–,dass"


def _with_lost_spaces(run: str, dotted_names: bool) -> str:
    if _ADDRESS.search(run) or any(name in run for name in _NO_LOST_SPACE) or (dotted_names and _DOTTED_NAME.search(run)):
        return run
    return _LOST_SPACE.sub(lambda mark: f"{mark[0]} ", run)


#: A compound or name the file divides after its hyphen: "SPD- Fraktion", "Winkelmeier- Becker",
#: some 3,200 places, nearly all in WP 18, read by their forms 2026-12-30. Not one: a hyphen that
#: ends the first of two joined words ("Bundes- und", in 18/33 "Lese- Und"), a word the speaker
#: breaks off (20/122, 20/48), "§ 356 -neu- KAGB" (18/143), "Abg- Gereon" for "Abg." (21/39) and two lines of a table head (19/208).
_DIVIDED_COMPOUND = re.compile(
    r"(?<=\w)([-‑])(?!\s+Und\b|(?<=\bGen-)\s+Ich\b|(?<=Kommerz-)\s+Kommerz|(?<=-neu-)|(?<=\bAbg-)|(?<=Entscheidungen-)\s+Gesamt)"
    r"\s+(?=[A-ZÄÖÜ])")
_DIVIDED_BUENDNIS = re.compile(r"(?<=BÜND)-\s+(?=NIS)")
#: The dash between two notes of a <kommentar>, set as a hyphen (12 places, 19/120 to 21/67):
#: "(Beifall bei der SPD- Ulli Nissen [SPD]: Super!)". What follows opens a note.
_NOTE_DASH = re.compile(
    r"\b(SPD|FDP|AfD|BSW|CDU/CSU|GRÜNEN?|LINKEN?|Linken?)-\s+(?=(?:Weiterer? |Weitere )?(?:Zuruf|Gegenruf|Beifall|Heiterkeit|Lachen|Widerspruch)"
    r"|(?!Fraktion|Bundestagsfraktion|Abgeordnet)[A-ZÄÖÜ][^\[\]:–]{3,60}(?:\s\[[^\]]+\])?\s"
    r"\[(?:SPD|FDP|AfD|BSW|CDU/CSU|BÜNDNIS\s90/DIE\sGRÜNEN|DIE\sLINKE|Die\sLinke|fraktionslos)\])")


def _with_whole_compounds(text: str, note: bool) -> str:
    if note:
        text = _NOTE_DASH.sub(r"\1 – ", text)
    return _DIVIDED_COMPOUND.sub(r"\1", _DIVIDED_BUENDNIS.sub("", text))


def read_protocol(xml_text: str | bytes) -> ET.Element:
    """The root of a Plenarprotokoll XML, its text as the protocol prints it: soft
    hyphens read (``_SOFT_HYPHEN_RULES``), the spaces the file lost after a mark put
    back, and the compounds it divides after their hyphen whole. The parser, the count
    of Zwischenrufe and the store gate start here, so a word is the same in a Rede, a
    Zwischenruf and a heading. Attributes and the file stay as they are, so its
    checksum does."""
    root = ET.fromstring(xml_text)
    dotted_names = root.get("wahlperiode") not in _LOST_SPACES_IN_DOTTED_RUNS

    def printed(text: str, note: bool) -> str:
        if SOFT_HYPHEN in text:
            for rule, replacement in _SOFT_HYPHEN_RULES:
                text = rule.sub(replacement, text)
        if _LOST_SPACE.search(text):
            text = re.sub(r"\S+", lambda run: _with_lost_spaces(run[0], dotted_names), text)
        if _DIVIDED_COMPOUND.search(text):
            text = _with_whole_compounds(text, note)
        return text

    for element in root.iter():
        if element.text:
            element.text = printed(element.text, element.tag == "kommentar")
        if element.tail:
            element.tail = printed(element.tail, False)
    return root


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
