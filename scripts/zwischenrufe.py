"""Reads what the Stenografischer Dienst noted in brackets, the ``<kommentar>``
elements of a Plenarprotokoll XML, into counts: how often the protocol notes
Beifall, Lachen, a Zuruf and the like, from which Zusammenschluss, and who had the
floor.

The unit is a Vermerk (note), never a person: "(Zurufe von der AfD)" is one note,
however many called. One comment can hold several, parted by dashes, and a note of
two reactions ("Heiterkeit und Beifall bei der SPD") is two. A note that names
several Zusammenschlüsse is one note, counted once for each of them.

What leaves this module is counts over the closed lists below. The names and the
wording of a Zwischenruf are read to find the Zusammenschluss and dropped here
(docs/plans/zwischenrufe.md). Nothing is guessed: a note the grammar does not read to
its end is counted as ``unlesbar``, with no Zusammenschluss.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, NamedTuple

import derive
import protocol_text
import rede_turns
import reviewed_units
import validate_dip_protocol as dip

#: Art of a note: what the protocol calls the reaction.
BEIFALL = "beifall"
HEITERKEIT = "heiterkeit"
LACHEN = "lachen"
ZURUF_MIT_WORTEN = "zuruf_mit_worten"
ZURUF_OHNE_WORTE = "zuruf_ohne_worte"
#: A Gegenruf (it answers another call), or a call printed with whom it was meant for
#: ("an die AfD gewandt"). Now and then that is the speaker after all; nothing here compares the two.
ZURUF_AN_ANDERE = "zuruf_an_andere"
WIDERSPRUCH = "widerspruch"
UNRUHE = "unruhe"
#: A reaction the protocol notes too rarely for an Art of its own (Klatschen, Pfiffe, Zustimmung).
SONSTIGE = "sonstige"
KINDS = (BEIFALL, HEITERKEIT, LACHEN, ZURUF_MIT_WORTEN, ZURUF_OHNE_WORTE, ZURUF_AN_ANDERE, WIDERSPRUCH, UNRUHE, SONSTIGE)

#: Notes without an Art. ``keine_reaktion`` opens with neither a reaction nor a caller
#: ("Glocke der Präsidentin", "Unterbrechung von …"): stage directions, and a few words
#: or scraps the print put in brackets. ``unlesbar`` does, and the rest does not read
#: ("Beifall bei der SDP", "Erika Muster [SPD]. Nein!").
NO_REACTION = "keine_reaktion"
UNREAD = "unlesbar"
LEFTOVER = (NO_REACTION, UNREAD)

#: The reading of the notes. A report counted under another one is read again from its XML
#: (``build_site.stale_causes``, cause "reactions"); raise it when a count can move.
VERSION = 1

ZUSAMMENSCHLUESSE = (
    "CDU/CSU", "SPD", "AfD", "BÜNDNIS 90/DIE GRÜNEN", "Die Linke", "FDP", derive.GRUPPE_DIE_LINKE, derive.GRUPPE_BSW,
)
FRAKTIONSLOS = "fraktionslos"
CHAIR = "Sitzungsleitung"
WHOLE_HOUSE = "ganzes Haus"
GALLERY = "Tribüne"
#: The protocol names no Zusammenschluss ("Beifall", "Zuruf: Ja!").
NOT_NAMED = "ohne Angabe"
#: Everyone a note can name as reacting.
REACTING = (*ZUSAMMENSCHLUESSE, FRAKTIONSLOS, *derive.SPRECHROLLE_LABELS.values(), CHAIR, WHOLE_HOUSE, GALLERY, NOT_NAMED)
#: Everyone who can have the floor when a note is made (``count_sitting``).
FLOORS = (*ZUSAMMENSCHLUESSE, FRAKTIONSLOS, *derive.SPRECHROLLE_LABELS.values(), CHAIR, NOT_NAMED)

#: Everyone else, in the store and the export: one person was the only fraktionslose
#: Abgeordnete, or the only speaker for a side, in many a Sitzung (docs/plans/zwischenrufe.md),
#: so these are never told apart there.
OUTSIDE = "ohne Fraktion oder Gruppe"
SIDES = (*ZUSAMMENSCHLUESSE, OUTSIDE)

#: Why notes are found but not counted: they stand in a withheld unit (ADR 0005), or in
#: an annex, where no one had the floor.
WITHHELD = "zurueckgehalten"
ANNEX = "anlage"
#: What every note of a file counts as, once.
NOTE_KINDS = (*KINDS, *LEFTOVER, WITHHELD, ANNEX)


class Note(NamedTuple):
    """One Vermerk: its Art (or a LEFTOVER) and who reacted, all from the lists above."""

    kind: str
    reacting: frozenset[str] = frozenset()


# --- Words of the grammar -----------------------------------------------------

#: Spellings of a Zusammenschluss in a note, misprints seen in the cached files
#: included. "BÜNDNIS 90" and "CDU/CSU" are told by their opening words alone; a bare
#: "CDU" names a Partei and is not read.
_GROUPS = (
    ("CDU/CSU", r"CDU\s*/\s*CSU"),
    ("SPD", r"SPD"),
    ("AfD", r"A[fF]D"),
    ("BÜNDNIS 90/DIE GRÜNEN",
     r"(?:B[ÜU]ND-?\s?NIS|Bündnis|Bündnisse)(?:S?E?S|ses|s)?\s*90(?:\s*/\s*(?:D[IE]{1,2}|Die)(?:\s*(?:GR[ÜU]NEN?|Grünen?))?)?"),
    ("Die Linke", r"(?:DIE\s?|[Dd]ie\s)?(?:LINKEN?|Linken?)"),
    ("FDP", r"FDP"),
    (derive.GRUPPE_BSW, r"BSW"),
    (FRAKTIONSLOS, r"fraktionslose?[nrs]?"),
)
_GROUP = "|".join(pattern for _, pattern in _GROUPS)
#: A name of a Zusammenschluss standing alone: neither "XYZ/SPD" nor "SPD-geführt".
_GROUP_WORD = rf"(?<![\w/-])(?:Gruppe\s+)?(?P<group>{_GROUP})(?:\s?-\s?Fraktion)?(?![\w/-])"
_GROUP_TAG = rf"[\[(]\s*(?:Gruppe\s+)?(?P<group>{_GROUP})(?:\s*\(Gruppe\))?(?![\w/-])\s*[\])]*"
_GROUP_NAMES = tuple((name, re.compile(pattern)) for name, pattern in _GROUPS)

#: Misprints seen in the cached files included ("Befall", "He iterkeit", "Wiederspruch").
_KIND_WORDS = (
    (BEIFALL, r"Bei?fall|Applaus"),
    (HEITERKEIT, r"He\s?iterkeit"),
    (LACHEN, r"Lachen|Gelächter"),
    (ZURUF_AN_ANDERE, r"Gegenrufe?"),
    (ZURUF_OHNE_WORTE, r"Zurufe?|Zwischenrufe?|Rufe?"),
    (WIDERSPRUCH, r"Wie?derspruch"),
    (UNRUHE, r"Unruhe"),
    (SONSTIGE, r"Zustimmung|Klatschen|Pfiffe|Pfeifen|Johlen|Tumulte?|Lärm|[A-ZÄÖÜ][a-zäöü]+(?:-R|r)ufe"),
)
_KIND = "|".join(pattern for _, pattern in _KIND_WORDS)
_KIND_NAMES = tuple((kind, re.compile(pattern)) for kind, pattern in _KIND_WORDS)
_HOW = (
    r"(?:(?:[Ll]ang(?:anhaltend)?|[Ll]ebhaft|[Aa]nhaltend|[Aa]llgemein|[Aa]llseits|[Dd]emonstrativ|[Ss]türmisch|[Gg]roß|[Ss]tark|[Ww]eiter|"
    r"[Ee]rneut|[Vv]ereinzelt|[Ii]ronisch|[Ll]eise?|[Ll]aut|[Kk]urz|[Ff]renetisch|[Ww]iederholt|[Zz]ahlreich|[Ff]ortgesetzt|"
    r"[Rr]hythmisch|[Aa]ndauernd|[Vv]iel)(?:e[rsmn]?)?,?\s+(?:und\s+)?)*"
)

_GOVERNMENT = (
    r"(?:Bundeskanzler(?:in|s)?|Bundesminister(?:in|innen|s|n)?|"
    r"(?:Parl\.|Parlamentarische[rn]?)\s+Staatssekretär(?:in|innen|s|e|en)?|"
    r"Staatsminister(?:in|innen|s|n)?|Staatssekretär(?:in|s)?|Beauftragte[rn]?\s+der\s+Bundesregierung)"
)
_LAND_OFFICE = r"(?:Ministerpräsident(?:in|en)?|Minister(?:in|s)?|Senator(?:in|s)?|Bürgermeister(?:in|s)?)"
_PRESIDIUM = r"(?:Alters|Vize)?[Pp]räsident(?:in|en)?"
#: Office pattern -> the side it reacts for; a Land in brackets makes any of them the Bundesrat's.
_OFFICES = (
    (derive.SPRECHROLLE_LABELS["bundesregierung"], _GOVERNMENT),
    (derive.SPRECHROLLE_LABELS["bundesrat"], _LAND_OFFICE),
    (derive.SPRECHROLLE_LABELS["weitere"], r"(?:Wehr|Polizei)beauftragte[rn]?"),
    (CHAIR, _PRESIDIUM),
)
_OFFICE = "|".join(pattern for _, pattern in _OFFICES)
_OFFICE_NAMES = tuple((side, re.compile(pattern)) for side, pattern in _OFFICES)

#: One word of a printed name, and a place beside it ("[Bad Beispiel]"), which
#: unlike a Zusammenschluss is not printed in capitals throughout.
_NAME_WORD = r"(?:[^\W\d_a-zß][\w.'’`´-]*|von|van|de|der|den|dem|dos|da|di|del|ter|in|zu|zum|zur|h\.|c\.|mult\.|e\.|al|el|la)"
_PLACE = r"[\[(](?=[^\[\]()]*[a-zäöüß])[^\[\]():]{2,40}[\])]"
_NAME = rf"{_NAME_WORD}(?:\s+{_NAME_WORD}|\s*{_PLACE}){{0,12}}"

_DASH = r"[–—-]"
#: Beside a call: "an die AfD gewandt", "in Richtung der Tribüne".
_ADDRESSED = r",?\s*(?:an|zu[rm]?)\s[^:]{1,160}?\b(?:gewandt|gerichtet)\b|,\s*in\s+Richtung\s[^:]{1,60}(?=:)"
#: Beside a call: "auf die AfD zeigend", "ein Schriftstück hochhaltend".
_GESTURE = r",\s*[^:]{1,120}?\w{2}end\b(?=\s*(?::|$))"
#: The same at the end of a reaction. Only the last words are a gesture: what stands before
#: a further comma is read, and a group or a reaction among the words is not skipped, unless
#: the gesture points at the group ("auf die AfD weisend").
_GESTURE_AFTER = (
    rf",\s*(?:auf\s[^:,]{{1,100}}\s(?:zeig|weis|deut|blick|schau)|(?:(?!(?<!\w)(?:{_GROUP}|{_KIND})(?!\w))[^:,]){{1,120}}?\w{{2}})"
    r"end\b(?=\s*(?::|$))")


# --- Reading one note ---------------------------------------------------------

_SPACE = re.compile(r"[\s,;]+|[!?.…]+$")
_KIND_AT = re.compile(rf"{_HOW}(?:{_KIND})(?![\w-])")
_GROUP_AT = re.compile(rf"{_GROUP_TAG}|{_GROUP_WORD.replace('?P<group>', '?P<word>')}")
_OFFICE_AT = re.compile(rf"(?P<office>{_OFFICE})(?![\w-])(?:\s+(?!und\b|sowie\b){_NAME})?(?:\s*\((?P<land>[^()]*)\))?(?:\s*{_GROUP_TAG})?")
_HOUSE_AT = re.compile(r"(?:(?:im|des)\s+)?(?:ganzen|gesamten)\s+Haus(?:e?s|e)?\b|(?:bei\s+)?alle[nr]\s+(?:Fraktionen|Seiten)(?:\s+des\s+Hauses)?")
_BENCH_AT = re.compile(r"(?P<seats>Regierungsbank|Bundesratsbank|(?:Besucher|Zuschauer)?[Tt]ribünen?)(?!\w)")
_BENCHES = {"Regierungsbank": derive.SPRECHROLLE_LABELS["bundesregierung"], "Bundesratsbank": derive.SPRECHROLLE_LABELS["bundesrat"]}
_PERSON_AT = re.compile(rf"\[?(?:(?:Abg\.|Abgeordneten?r?)\s+)?\[?{_NAME}\s*,?\s*{_GROUP_TAG}")
#: A person printed without a group. "Abgeordneten SPD" (an article lost) is no person.
_PERSON_UNNAMED_AT = re.compile(
    rf"(?:Abg\.|Abgeordneten?r?)\s+(?!der\b|des\b|aus\b|von\b|im\b)(?!(?:{_NAME_WORD}\s+)*(?:{_GROUP})(?![\w-]))"
    rf"{_NAME}(?=\s*(?:[,:]|$|und\b|sowie\b))")
_LINK_AT = re.compile(
    r"(?:bei|beim|von|vom|der|dem|den|des|die|aus|auf|in|und|sowie|so\s?-?\s?wie|auch|Abg\.|Abgeordnete[nr]?|Fraktion(?:en)?|"
    r"Reihen|Teilen|Mitglied(?:ern|er|s)?|einzelne[nrs]?|eine[mnrs]?|einige[nr]?|mehrere[nr]?|viele[nr]?|weitere[nr]?|"
    r"ganzen|gesamten|Saal|links|rechts|im)(?![\w-])|[\[\])]+"
)
_CALLER = re.compile(rf"\[?(?:Abg\.\s+)?\[?{_NAME}\s*:?\s*{_GROUP_TAG}(?P<beside>[^:]{{0,200}}):")
_FURTHER_CALLER = re.compile(rf"(?:,|und\b|sowie\b)\s*{_NAME}\s*{_GROUP_TAG}")
_OFFICE_CALLER = re.compile(rf"\[?{_NAME},\s+(?P<office>{_OFFICE})(?![\w-])(?P<beside>[^:]{{0,200}}):")
_OFFICE_FIRST_CALLER = re.compile(rf"(?P<office>{_OFFICE})\s+{_NAME}\s*:")
#: A name of two words or more: "Schluss: 15.01 Uhr" has no caller.
_CALLER_UNNAMED = re.compile(rf"\[?(?!(?:Unterbrechung|Liedvortrag)\b)(?:Abg\.\s+)?{_NAME_WORD}\s+{_NAME}\s*:")
#: A colon after a bracket or a Zusammenschluss: a call, whatever else it says.
_LIKE_A_CALL = re.compile(rf"[^:]*(?:[\])]|{_GROUP})[\s\])]*:")
#: "Name [Gruppe]" with no verb after it ("Erika Muster [SPD]. Nein!"): a call whose
#: colon the print lost. With "Abg." or a verb it is a stage direction.
_LOST_COLON = re.compile(rf"\[?(?![^\[(]*\bAbg\.){_NAME}\s*(?>{_GROUP_TAG})(?!\s*[a-zäöüß])")
_ADDRESSED_AT = re.compile(_ADDRESSED)
_GESTURE_AT = re.compile(_GESTURE)
_GESTURE_AFTER_AT = re.compile(_GESTURE_AFTER)


def _zusammenschluss(printed: str) -> str:
    return next(name for name, pattern in _GROUP_NAMES if pattern.fullmatch(printed))


def _office_side(office: str, land: str | None) -> str:
    if land and derive.side_of_role(f"Minister ({land.strip()})") == "bundesrat":
        return derive.SPRECHROLLE_LABELS["bundesrat"]
    return next(side for side, pattern in _OFFICE_NAMES if pattern.fullmatch(office))


def _kind(printed: str) -> str:
    return next(kind for kind, pattern in _KIND_NAMES if re.search(rf"(?<![\w-])(?:{pattern.pattern})$", printed))


def _read_call(text: str) -> Note | None:
    """"Name [Gruppe]: words" or "Name, Bundesminister: words"; None for anything else."""
    match = _CALLER.match(text)
    if match:
        reacting, beside = {_zusammenschluss(match["group"])}, match["beside"].strip(" ])")
        while further := _FURTHER_CALLER.match(beside):
            reacting.add(_zusammenschluss(further["group"]))
            beside = beside[further.end():].strip()
    elif match := _OFFICE_CALLER.match(text):
        # The rest of the office stands here too ("der Finanzen"); only whom the call was meant for counts.
        land, addressed = re.search(r"\(([^()]*)\)", match["beside"]), _ADDRESSED_AT.search(match["beside"] + ":")
        reacting, beside = {_office_side(match["office"], land and land[1])}, addressed[0] if addressed else ""
    elif match := _OFFICE_FIRST_CALLER.match(text):
        reacting, beside = {_office_side(match["office"], None)}, ""
    elif _CALLER_UNNAMED.match(text):
        reacting, beside = {NOT_NAMED}, ""
    else:
        return None
    if not beside or _GESTURE_AT.fullmatch(beside):
        return Note(ZURUF_MIT_WORTEN, frozenset(reacting))
    if _ADDRESSED_AT.fullmatch(beside) or _ADDRESSED_AT.match(beside + ":"):
        return Note(ZURUF_AN_ANDERE, frozenset(reacting))
    return Note(UNREAD)


def _read_reaction(text: str) -> list[Note]:
    """"Beifall bei der SPD sowie Lachen bei der AfD": every reaction with those named
    after it, up to the next one. One UNREAD note when a word is left over."""
    parts: list[tuple[list[str], set[str]]] = []
    position, addressed, words = 0, False, False
    while position < len(text):
        if text[position] == ":":
            words = bool(text[position + 1:].strip())
            break
        match = _ADDRESSED_AT.match(text, position)
        if match:
            addressed, position = True, match.end()
            continue
        match = _GESTURE_AFTER_AT.match(text, position) or _SPACE.match(text, position)
        if match:
            position = match.end()
            continue
        match = _KIND_AT.match(text, position)
        if match:
            if not parts or parts[-1][1]:
                parts.append(([], set()))
            if (kind := _kind(match[0])) not in parts[-1][0]:
                parts[-1][0].append(kind)
            position = match.end()
            continue
        if not parts:
            return [Note(UNREAD)]
        reacting = parts[-1][1]
        if match := _HOUSE_AT.match(text, position):
            reacting.add(WHOLE_HOUSE)
        elif match := _BENCH_AT.match(text, position):
            reacting.add(_BENCHES.get(match["seats"], GALLERY))
        elif match := _GROUP_AT.match(text, position):
            reacting.add(_zusammenschluss(match["group"] or match["word"]))
        elif match := _OFFICE_AT.match(text, position):
            reacting.add(_office_side(match["office"], match["land"]))
        elif match := _PERSON_AT.match(text, position):
            reacting.add(_zusammenschluss(match["group"]))
        elif match := _PERSON_UNNAMED_AT.match(text, position):
            reacting.add(NOT_NAMED)
        elif not (match := _LINK_AT.match(text, position)):
            return [Note(UNREAD)]
        position = match.end()
    last = parts[-1][0]
    if addressed and last[-1] == ZURUF_OHNE_WORTE:
        last[-1] = ZURUF_AN_ANDERE
    elif words and last[-1] == ZURUF_OHNE_WORTE:
        last[-1] = ZURUF_MIT_WORTEN
    elif words and last[-1] != ZURUF_AN_ANDERE:
        return [Note(UNREAD)]
    return [Note(kind, frozenset(reacting or {NOT_NAMED})) for kinds, reacting in parts for kind in kinds]


def _read_note(text: str) -> list[Note]:
    text = text.lstrip(" ,:–—-").rstrip(" ,–—-")
    if _KIND_AT.match(text.lstrip("[")):
        return _read_reaction(text.lstrip("["))
    call = _read_call(text)
    if call:
        return [call]
    return [Note(UNREAD if not text or _LIKE_A_CALL.match(text) or _LOST_COLON.match(text) else NO_REACTION)]


# --- Splitting a comment into notes -------------------------------------------

#: Where a note can end: at a dash, at a bracket closed and opened again, and where a
#: caller follows the end of a sentence (a dash the print lost).
_BREAK_AT = re.compile(
    rf"\s+{_DASH}\s*|\s*[–—]\s+|(?<=\))\s*\((?={_HOW}(?:{_KIND})\b)|(?<=[!?])\s+(?=\[?{_NAME}\s*{_GROUP_TAG}\s*:)")
#: What a caller's words can be followed by: another note, never more of the words.
#: "Lachen ist gesund" opens none, "Lachen bei" does.
_OPENS = re.compile(
    rf"\(?\[?(?:{_HOW}(?:{_KIND})(?:\s*(?:$|[:,\])]|{_DASH}\s)|\s+(?:bei|beim|von|vom|der|des|dem|im|auf|aus|und|sowie|eine[rs]|mehrerer)\b)"
    rf"|{_NAME}\s*(?:{_GROUP_TAG}|[\[(][^\[\]():]{{2,40}}[\])]+\s*:)|{_OFFICE_CALLER.pattern.replace('?P<beside>', '?P<beside_office>')}"
    # A name without a group is a caller only after the end of a sentence; inside one it can be part of the words.
    rf"|{_OFFICE_FIRST_CALLER.pattern.replace('?P<office>', '?P<office_first>')}|(?<=[.!?…]\s{_DASH}\s){_CALLER_UNNAMED.pattern}"
    r"|Glocke\b|(?:Die|Der|Das|Dem|Alle)\s+(?:Redner|Rednerin|Abgeordneten|Anwesenden|Mikrofon)\b|(?:Der\s+|Die\s+)?Abg\.\s[^:]*$|Abgeordnete\s[^:]*$"
    rf"|(?:{_PRESIDIUM})\s[^:]*$)"
)


def _split(text: str) -> list[str]:
    notes, start, scanned = [], 0, 0
    while match := _BREAK_AT.search(text, scanned):
        # A note without words ends at any dash; words end only where another note opens.
        if ":" not in text[start:match.start()] and _KIND_AT.match(text, start) or _OPENS.match(text, match.end()):
            notes.append(text[start:match.start()])
            start = match.end()
        scanned = match.end()
    return [*notes, text[start:]]


#: Soft hyphens go; the hyphens a browser does not break at read as any other.
_PRINT = {0xAD: None, 0x2010: "-", 0x2011: "-"}


def read_comment(text: str) -> list[Note]:
    """Every note in one ``<kommentar>``, at least one."""
    text = " ".join(text.translate(_PRINT).split())
    text = text[text.startswith("("):]
    text = text[:-1] if text.endswith(")") else text
    return [note for part in _split(text) for note in _read_note(part.strip(" ()"))]


# --- Counting a sitting -------------------------------------------------------


@dataclass(frozen=True)
class SittingCounts:
    """The notes of one Sitzung as counts. ``found`` is all of them: every note stands
    once in ``notes`` or in ``set_apart``. A value outside the closed lists is refused,
    so neither a name nor a wording can leave through a key."""

    #: ``<kommentar>`` elements in the file.
    comments: int
    #: (who had the floor, Art or LEFTOVER) -> notes, each once.
    notes: Counter[tuple[str, str]]
    #: (who had the floor, who reacted, Art) -> notes, once for everyone a note names.
    reactions: Counter[tuple[str, str, str]]
    #: WITHHELD or ANNEX -> notes.
    set_apart: Counter[str]
    #: (one of SIDES, Art) -> notes, once for every Zusammenschluss a note names and at
    #: most once for OUTSIDE. The only count by who reacted that the store holds.
    sides: Counter[tuple[str, str]] = field(default_factory=Counter)

    def __post_init__(self) -> None:
        allowed = ((self.notes, (FLOORS, (*KINDS, *LEFTOVER))), (self.reactions, (FLOORS, REACTING, KINDS)), (self.sides, (SIDES, KINDS)))
        for counts, lists in allowed:
            for key in counts:
                if len(key) != len(lists) or any(value not in closed for value, closed in zip(key, lists)):
                    raise ValueError("a count is keyed by a value outside the closed lists of scripts/zwischenrufe.py")
        if not set(self.set_apart) <= {WITHHELD, ANNEX}:
            raise ValueError("notes are set apart for a reason outside WITHHELD and ANNEX")

    @property
    def kinds(self) -> Counter[str]:
        """Art or LEFTOVER -> notes, each once, whoever had the floor."""
        kinds: Counter[str] = Counter()
        for (_floor_side, kind), count in self.notes.items():
            kinds[kind] += count
        return kinds

    def stored(self) -> dict[str, Any]:
        """What a report and the store keep: neither who had the floor nor who reacted
        outside a Zusammenschluss. Lists, as a cached report gives them back."""
        kinds = self.kinds + self.set_apart
        return {"version": VERSION, "sides": [[*key, count] for key, count in sorted(self.sides.items())],
                "kinds": [[kind, count] for kind, count in sorted(kinds.items())]}

    @property
    def found(self) -> int:
        return self.notes.total() + self.set_apart.total()


_LABEL_GROUP = re.compile(rf"{_GROUP_TAG}\s*$")


class CountError(ValueError):
    """The notes of a file cannot be counted. Its text holds nothing the file prints."""


def _offices(root: ET.Element) -> dict[int, str]:
    """By ``id()``, the markers without an office whose person has one at another marker of
    the same ``<rede>`` (20/165, 21/55, 21/58): the side of that office. The store reads
    such a Rede as one."""
    found: dict[int, str] = {}
    for rede in root.iterfind("sitzungsverlauf//rede"):
        plain: list[ET.Element] = []
        sides: dict[str, set[str]] = {}
        for redner in rede.iter("redner"):
            if (person := rede_turns.redner_key(redner)) is None:
                continue
            speaker = dip.parse_redner(redner)
            if not derive.role_text(speaker):
                plain.append(redner)
            elif not rede_turns.is_chair(redner) and (side := derive.sprechrolle(speaker, strict=False)):
                sides.setdefault(person, set()).add(derive.SPRECHROLLE_LABELS[side])
        for redner in plain:
            if len(side_of := sides.get(rede_turns.redner_key(redner) or "", set())) == 1 and not rede_turns.is_chair(redner):
                found[id(redner)] = next(iter(side_of))
    return found


def _floor(redner: ET.Element | None, protocol: dict[str, Any], offices: dict[int, str]) -> str:
    """Zählung nach Sprechrolle (CONTEXT.md) for one speaker marker: the side of the
    office, else the Zusammenschluss printed beside the name."""
    if redner is None:
        return NOT_NAMED
    if id(redner) in offices:
        return offices[id(redner)]
    speaker = dip.parse_redner(redner)
    role = derive.role_text(speaker)
    # The role can carry the name ("Präsident Dr. Max Muster", 19/9), and in 19/14 the name
    # carries the role and a colon ("Vizepräsident Max", "Muster:").
    name = dip.NAME_TAG_CHAIR_ROLE.sub("", speaker["display_name"]).strip(" :")
    if rede_turns.is_chair(redner) or derive.is_presidium_role(role, [name]):
        return CHAIR
    if role:
        side = derive.sprechrolle(speaker, strict=False)
        return derive.SPRECHROLLE_LABELS[side] if side else NOT_NAMED
    return derive.speech_zusammenschluss(speaker, protocol) or NOT_NAMED


def _label_floor(label: str, chairs: set[str], protocol: dict[str, Any], *, speaks: bool) -> str:
    """Who has the floor under a printed label: the chair, or the speaker WP 18 and 19
    print so ("Erika Muster (SPD)", "Max Muster, Bundesminister der Finanzen").
    ``speaks``: a reviewed entry says that this label is a speaker's."""
    if not speaks and dip.chair_tag(label, chairs):
        return CHAIR
    if group := _LABEL_GROUP.search(label):
        return _of_the_day(_zusammenschluss(group["group"]), protocol)
    side = derive.side_of_role(label.partition(",")[2].strip())
    return derive.SPRECHROLLE_LABELS[side] if side else NOT_NAMED


def _speakers_labels(root: ET.Element, entries: list[dict[str, str]]) -> set[int]:
    """The ``id()`` of each label a ``name_*`` entry of ``scripts/reviewed_units.json`` reads
    as a speaker's, named as ``dip.mark_name_speakers`` names it: by the ``<rede>`` around it
    or its place among the labels."""
    listed = {(entry["rede_id"], entry["name"]) for entry in entries if entry["kind"] in reviewed_units.NAME_KINDS}
    hosts = {id(element): rede.get("id") for rede in root.iterfind("sitzungsverlauf//rede") for element in rede.iter()}
    return {id(label) for ordinal, label in enumerate(dip.name_tags(root), 1)
            if (hosts.get(id(label), f"N{ordinal}"), dip.name_tag(label)) in listed}


def _comments(root: ET.Element, protocol: dict[str, Any]) -> Iterator[tuple[ET.Element, str]]:
    """Every ``<kommentar>`` with who had the floor: the last speaker the file prints
    before it, as a speaker marker or a label. A member of the presidium who speaks for
    their Fraktion or themselves is told from one who chairs by the parser's rules and
    reviewed entries (ADR 0004). The labels are marked (``count_sitting``)."""
    entries = reviewed_units.for_sitting(protocol["dokumentnummer"])
    dip.mark_reviewed_units(root, [entry for entry in entries if entry["kind"] in reviewed_units.PRESIDIUM_KINDS])
    dip.mark_presidium_fraktionsreden(root)
    dip.mark_presidium_askers(root)
    dip.mark_presidium_markers_outside_reden(root)
    dip.mark_roleless_chairs(root)
    spoken = {id(element) for element in root.iterfind("sitzungsverlauf//")}
    labels = [element for element in root.iterfind("sitzungsverlauf//")
              if (element.tag == "name" and len(element) == 0) or dip.label_paragraph(element)]
    chairs = dip.sitting_chairs(labels)
    speaking = _speakers_labels(root, entries)
    floors = {id(label): _label_floor(dip.name_tag(label), chairs, protocol, speaks=id(label) in speaking) for label in labels}
    offices = _offices(root)
    floor = NOT_NAMED
    for element in root.iter():
        if element.tag == "kommentar":
            yield element, floor if id(element) in spoken else NOT_NAMED
        elif id(element) in floors:
            floor = floors[id(element)]
        elif element.tag == "p" and element.get("klasse") == protocol_text.KLASSE_REDNER and id(element) in spoken:
            floor = _floor(element.find("redner"), protocol, offices)


def _withheld_elements(root: ET.Element, number: str, withheld: Iterable[str]) -> set[int]:
    """The ``id()`` of every element that stands in a withheld unit. A unit inside a
    ``<rede>`` takes the whole ``<rede>``. One that a reviewed entry reads outside any
    (``N<n>``, a label; ``M<n>`` and ``B<n>``, a speaker marker) takes all that follows it
    up to the next ``<rede>``, at least as much as the parser gives the unit."""
    wanted = {dip.raw_rede_id(unit) for unit in withheld}
    held = [[rede] for rede in root.iter("rede") if rede.get("id") in wanted]
    missing = wanted - {rede[0].get("id") for rede in held}
    if missing:
        keys = {**{id(label): f"N{ordinal}" for ordinal, label in enumerate(dip.name_tags(root), 1)}, **dip.loose_marker_keys(root)}
        for parent in root.iterfind("sitzungsverlauf//"):
            children = list(parent)
            for start, child in enumerate(children):
                if (key := keys.get(id(child))) in missing:
                    missing.remove(key)
                    end = next((index for index in range(start, len(children)) if children[index].tag == "rede"), len(children))
                    held.append(children[start:end])
    if missing:
        raise CountError(f"{number}: the file has no <rede>, label or marker for the withheld units {', '.join(sorted(missing))}")
    return {id(element) for unit in held for part in unit for element in part.iter()}


def count_sitting(xml_text: str, *, withheld: Iterable[str]) -> SittingCounts:
    """Counts every note in one Plenarprotokoll XML. ``withheld`` are the ``rede_id``s of
    the Sitzung's withheld units (``withheld_units``); the notes of a source ``<rede>``
    that holds one are set apart whole, also where only a part of it is withheld
    (``_withheld_elements``)."""
    return count_tree(protocol_text.read_protocol(xml_text), withheld=withheld)


def count_tree(root: ET.Element, *, withheld: Iterable[str], number: str | None = None) -> SittingCounts:
    """``count_sitting`` for a tree as ``protocol_text.read_protocol`` gives it. Marks the
    tree: hand it one that no one else reads. ``number``: the Sitzung, where the caller knows
    it; else what the root prints."""
    number = number or f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    if not re.fullmatch(r"\d+/\d+", number):
        raise CountError("a Plenarprotokoll XML without a number")
    try:
        return _count(root, number, withheld)
    except CountError:
        raise
    except (ValueError, derive.SprechrolleError) as error:
        # The rules this module shares with the parser quote what the file prints.
        raise CountError(f"{number}: its notes cannot be counted ({type(error).__name__}); the parser names the place") from None


def _count(root: ET.Element, number: str, withheld: Iterable[str]) -> SittingCounts:
    protocol = {"dokumentnummer": number, "datum": dip.iso_date(root.get("sitzung-datum"))}
    # Both in the parser's order and before anything counts the labels: N<n> is a place among them.
    dip.mark_stage_direction_names(root)
    dip.mark_chair_paragraphs(root)
    apart = {id(element): ANNEX for annex in root.iter("anlagen") for element in annex.iter()}
    apart |= dict.fromkeys(_withheld_elements(root, number, withheld), WITHHELD)

    comments = 0
    notes: Counter[tuple[str, str]] = Counter()
    reactions: Counter[tuple[str, str, str]] = Counter()
    sides: Counter[tuple[str, str]] = Counter()
    set_apart: Counter[str] = Counter()
    for comment, floor in _comments(root, protocol):
        comments += 1
        read = read_comment(dip.elem_text(comment))
        if id(comment) in apart:
            set_apart[apart[id(comment)]] += len(read)
            continue
        for note in read:
            notes[floor, note.kind] += 1
            reacting = [_of_the_day(side, protocol) for side in note.reacting]
            reactions.update((floor, side, note.kind) for side in reacting)
            sides.update((side, note.kind) for side in {side if side in ZUSAMMENSCHLUESSE else OUTSIDE for side in reacting})
    return SittingCounts(comments, notes, reactions, set_apart, sides)


def count_report(report: dict[str, Any], tree: ET.Element, number: str | None) -> None:
    """Puts the counts of a sitting into its report, as ``persist_store.persist_reactions``
    stores them. ``tree`` is its XML as ``protocol_text.read_protocol`` gives it, not yet
    marked by the parser; ``number`` the sitting it was fetched for. The report says which units are withheld."""
    withheld = [unit["rede_id"] for item in report.get("agenda_items") or [] for unit in item.get("xml_withheld") or []]
    report["xml_reactions"] = count_tree(tree, withheld=withheld, number=number).stored()


def _of_the_day(side: str, protocol: dict[str, Any]) -> str:
    """The notes print one name for the Fraktion and the later Gruppe Die Linke of WP 20."""
    return derive.speech_zusammenschluss({"fraktion": side}, protocol) if side in ZUSAMMENSCHLUESSE else side
