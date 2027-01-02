"""What an Antrag demands, quoted from its own text.

DIP writes no abstract for most opposition Anträge, so a vote on one has no
"Worum es geht". Its Drucksache says it in the Antrag's own words: the part that
opens "Der (Deutsche) Bundestag fordert die Bundesregierung auf" or, where none
does, a later section that opens "Der Deutsche Bundestag möge beschließen," before
a numbered list (``_RESOLUTION``). A Drucksache
is an amtliches Werk (§ 5 UrhG), so the vote panel quotes that part verbatim,
with its source, where the Vorgang has no abstract (plan
docs/plans/b4-extractive-antrag.md).

Inputs are two parts of a separate cache (``data/dip-drucksache-text-cache.json.gz``,
filled by the online build): ``nummern``, the DIP metadata of each Bundestag
Drucksache number a vote names, and ``texte``, the full DIP text of the Anträge
among them. In memory the cache rides in the Vorgang cache under ``CACHE_NAMESPACE``,
so it reaches persist and render wherever the Vorgang cache does. The passage is
derived at persist and render time and never written into a report, so a change
to ``extract_forderung`` reaches the store with ``--offline --repersist``.

This module does no network I/O. Its file access is ``load_cache`` and ``save_cache``.
"""

from __future__ import annotations

import functools
import gzip
import json
import re
import sys
import zlib
from pathlib import Path
from typing import Any, Iterable, Literal, Mapping, NamedTuple, get_args

import derive
import dip_text
import politikfelder

#: Bump when a change to ``extract_forderung`` or ``WITHHELD_QUOTES`` can change a
#: stored passage; a store persisted by another version is refused until it is
#: re-persisted.
EXTRACTOR_VERSION = 13
#: Where the Drucksache cache sits in the in-memory Vorgang cache.
CACHE_NAMESPACE = "drucksachen"
CACHE_FILENAME = "dip-drucksache-text-cache.json.gz"
#: The Drucksache types whose demands are quoted.
PASSAGE_TYPES: tuple[str, ...] = ("Antrag", "Entschließungsantrag")
#: Text characters read; longer texts are no Antrag worth quoting and would only
#: cost regex time. A long Antrag on the reference sample runs to about 60,000.
MAX_TEXT_CHARS = 400_000
#: A passage outside these bounds is a misread, not a quote.
MIN_PASSAGE_CHARS = 40
MAX_PASSAGE_CHARS = 20_000
#: Quotes a check against the official PDF found not to be verbatim, or that still
#: wait for that check, by Drucksache number, with the reason. The rule finds a
#: passage in their DIP text; it is stored and shown as ``no_passage``. Remove an entry
#: only after comparing the quote with the PDF.
WITHHELD_QUOTES: Mapping[str, str] = {
    "21/7020": "2026-12-25: the footnote at the foot of the page, a URL marked with an asterisk, stands inside demand 2",
    "21/9156": "2026-12-25: DIP's text is the advance copy; the edited PDF words and punctuates the demands differently",
    "20/10055": "2027-01-02: quoted since extractor 13 (\"möge beschließen,\"), not yet compared with the PDF",
    "21/354": "2026-12-31: quoted since extractor 12 (page foot of web addresses left out), not yet compared with the PDF",
    "21/2553": "2026-12-31: quoted since extractor 12 (page foot of web addresses left out), not yet compared with the PDF",
    "21/4750": "2026-12-31: quoted since extractor 12 (page foot of web addresses left out), not yet compared with the PDF",
}

#: The state of one document's passage (``documents.forderung_state``).
#: ``extracted``: text fetched, passage found; ``no_passage``: text fetched, no
#: passage found (or an empty text, or one of ``WITHHELD_QUOTES``);
#: ``not_fetched``: the text is not in the cache.
DocumentState = Literal["extracted", "no_passage", "not_fetched"]
DOCUMENT_STATES: tuple[str, ...] = get_args(DocumentState)
#: The state of a vote's passages (``votes.passage_state``): ``extracted``, at
#: least one is shown; ``no_passage``, every candidate was read and none has a
#: passage that may be shown; ``not_fetched``, a candidate's metadata or text is missing;
#: ``not_applicable``, every Vorgang the vote is about has an abstract, or none of
#: the vote's Drucksachen is an Antrag of such a Vorgang.
PassageState = Literal["extracted", "no_passage", "not_fetched", "not_applicable"]
PASSAGE_STATES: tuple[str, ...] = get_args(PassageState)


class Forderung(NamedTuple):
    """The quoted passage: its opening clause and its listed demands, each a
    verbatim paragraph with its own list marker ("1.", "a)", "–")."""

    opening: str
    demands: tuple[str, ...]

    def text(self) -> str:
        return "\n\n".join((self.opening, *self.demands))


class Passage(NamedTuple):
    """One Antrag a vote's context quotes from."""

    number: str
    drucksache_id: str
    vorgang_id: str
    drucksachetyp: str
    titel: str
    urheber: tuple[str, ...]
    pdf_url: str
    state: DocumentState
    forderung: Forderung | None


class VotePassages(NamedTuple):
    """``vote_passages``'s answer: the passages per context Vorgang, and its state.
    ``metadata_missing``: one of the vote's Drucksache numbers has no metadata in
    the cache, so any Vorgang block without a quote may still be missing one."""

    by_vorgang: dict[str, list[Passage]]
    state: PassageState
    metadata_missing: bool = False


# --- extraction -------------------------------------------------------------

# Running heads and page numbers of a Drucksache's PDF layer: "Deutscher Bundestag –
# 21. Wahlperiode – 3 – Drucksache 21/2234", "Drucksache 21/2234 – 2 – Deutscher …",
# a bare "Deutscher Bundestag – 21. Wahlperiode", a bare "– 3 –", and the advance
# copy's "Vorabfassung – wird durch die lektorierte Fassung ersetzt." banner. A bare
# "Drucksache 21/2234" is a running head only when it names the Drucksache's own
# number (``_layout_lines``): a line naming another one is content.
_HEAD = r"(?:Deutscher\s+Bundestag\s*[–-]\s*\d{1,2}\.\s*Wahlperiode|Drucksache\s+\d{1,2}/\d{1,6})"
_LAYOUT_LINE = re.compile(
    r"^\s*(?:"
    r"Deutscher\s+Bundestag\s*[–-]\s*\d{1,2}\.\s*Wahlperiode"
    r"|" + _HEAD + r"\s*[–-]\s*\d{1,4}\s*[–-]\s*" + _HEAD +
    r"|[–-]\s*\d{1,4}\s*[–-]"
    # DIP's text repeats the first-page head at a page break (21/5780):
    # "Deutscher Bundestag Drucksache 21/5780", then "21. Wahlperiode 05.05.2026".
    r"|Deutscher\s+Bundestag\s+Drucksache\s+\d{1,2}/\d{1,6}"
    r"|\d{1,2}\.\s*Wahlperiode(?:\s+\d{2}\.\d{2}\.\d{4})?"
    r"|Vorabfassung\s*[–-]\s*wird\s+durch\s+die\s+lektorierte\s+Fassung\s+ersetzt\.?"
    # The printer's imprint at a page foot, which DIP's text can set between two
    # demands (19/16794): "Gesamtherstellung: H. Heenemann GmbH & Co. KG, Buch- und
    # Offsetdruckerei, …" (or "Druck: …"), "Vertrieb: Bundesanzeiger Verlag …", "ISSN 0722-8333".
    r"|Gesamtherstellung:[ \t].*[Dd]ruck.*"
    r"|Druck:[ \t].*(?:GmbH|www\.).*"
    r"|Vertrieb:[ \t].*Verlag.*"
    r"|ISSN[ \t]+\d{4}-\d{3}[\dX]"
    r")\s*$"
)
_NUMBER = re.compile(r"Drucksache\s+(\d{1,2})/(\d{1,6})")
_BARE_NUMBER_LINE = re.compile(r"^\s*Drucksache\s+(\d{1,2})/(\d{1,6})\s*$")


def _layout_lines(text: str) -> list[str]:
    """The lines of ``text`` without its running heads and page numbers. The
    Drucksache's own number is the first one it names (its first-page header)."""
    own = _NUMBER.search(text)
    own_number = (int(own.group(1)), int(own.group(2))) if own else None
    kept = []
    for line in text.split("\n"):
        if _LAYOUT_LINE.match(line):
            continue
        bare = _BARE_NUMBER_LINE.match(line)
        if bare and (int(bare.group(1)), int(bare.group(2))) == own_number:
            continue
        kept.append(line)
    return kept


def _breakable(word: str) -> str:
    """A pattern for ``word`` that a line-end break hyphen may split anywhere."""
    return "(?:-[ \t]*\n[ \t]*)?".join(re.escape(char) for char in word)


def _words(*words: str) -> str:
    return r"[ \t\n]+".join(_breakable(word) for word in words)


# The operative part. "II." may precede it; older Anträge open the whole motion with
# "Der Bundestag wolle beschließen:" and still say "fordert … auf" in section II.
# The adverb can stand before or after the object: "fordert daher die
# Bundesregierung auf" (18/12797), "fordert die Bundesregierung daher auf".
_ADVERB = r"(?:(?:daher|deshalb|darüber[ \t\n]+hinaus|insbesondere|ferner)[ \t\n]+)?"
# A clause may stand between the object and "auf", on the measured forms: "im Rahmen der
# verfügbaren Haushaltsmittel (daher) auf," (20/6712, 20/10050, 20/1336, …), "unter
# Einhaltung der haushälterischen Vorgaben auf," (20/10375), "zur Aufrechterhaltung …
# im Sinne von Artikel 72 AEUV auf," (20/13417), and "dazu auf," (20/6708). The clause
# has no punctuation of its own and ends at "auf" before a comma or colon, so it is part
# of the one sentence the opening quotes whole.
_MAX_CLAUSE_WORDS = 30
_INTERPOSED = (
    r"(?:im[ \t\n]+Rahmen|unter[ \t\n]+Einhaltung|zur|zum)"
    r"(?:[ \t\n]+[^\s.;:,!?]+){0," + str(_MAX_CLAUSE_WORDS) + r"}?[ \t\n]+auf(?=[ \t]*[,:])"
)
_ANCHOR = re.compile(
    r"(?:^|\n)[ \t]*(?:[IVX]{1,4}\.[ \t]*)?("
    + _words("Der") + r"[ \t\n]+(?:" + _words("Deutsche") + r"[ \t\n]+)?"
    + _words("Bundestag", "fordert") + r"[ \t\n]+" + _ADVERB
    + _words("die", "Bundesregierung")
    + r"[ \t\n]+(?:" + _ADVERB + r"(?:dazu[ \t\n]+)?auf\b|" + _ADVERB + _INTERPOSED + r"))"
)
# A later section that resolves instead of asking the Bundesregierung (20/10055): "II. Der Deutsche Bundestag möge
# beschließen," and a numbered list. Without the section number it is the formula that opens the whole Antrag. Item 1
# goes on with the sentence, so it opens in lower case; a capital may open a heading ("1. Einsetzung einer gemeinsamen
# Kommission", 19/7424) or a finding. Read only where ``_ANCHOR`` finds nothing and no section asks (``_ASKS``).
_RESOLUTION = re.compile(
    r"(?:^|\n)[ \t]*(?:II|III|IV|V)\.[ \t]+(" + _words("Der") + r"[ \t\n]+(?:" + _words("Deutsche") + r"[ \t\n]+)?"
    + _words("Bundestag", "möge", "beschließen") + r")[,:][ \t]*\n\s*1\.[ \t]+[a-zäöüß]"
)
# A section that asks in words ``_ANCHOR`` does not know ("fordert die Bundesregierung des Weiteren auf", 19/16151).
# A quote of the resolving section would leave those demands out without saying so.
_ASKS = re.compile(
    r"(?:^|\n)[ \t]*(?:[IVX]{1,4}\.[ \t]*)?(?:" + _words("Der") + r"[ \t\n]+(?:" + _words("Deutsche") + r"[ \t\n]+)?"
    + _words("Bundestag", "fordert") + r"|" + _words("Die", "Bundesregierung", "wird") + r"[ \t\n]+" + _ADVERB + _words("aufgefordert") + r")\b"
)
# Where the operative part may end: the date line, the Begründung, or the next
# section ("III. Der Bundestag …" or "III." on its own line). A candidate counts
# only after a finished clause (``_end_of``), so a wrapped line that happens to
# begin with "Begründung" or "V." does not cut a demand short.
_END = re.compile(
    r"\n[ \t]*(?:Berlin,[ \t]+den\b|Begründung\b|(?:II|III|IV|V|VI|VII|VIII|IX|X)\.(?=[ \t]|\n|$))"
)
# A list item at the start of a line: "1.", "12.", "a)", "aa)", "a.", "–", "-", "•".
_ITEM = re.compile(r"^(?:(\d{1,2})\.|([a-z]{1,2})[.)]|[–•-])[ \t]+\S")
# The endings that make the text's other forms of a word before a line-end hyphen
# ("jesidisch-" beside "jesidischen"): the word is then whole, so the hyphen may be its own.
_WORD_ENDINGS = ("", "e", "en", "er", "es", "em", "s")
# A shorter part ("an-zuheben", "um-zusetzen") is a verb prefix or a syllable, the seam of
# a break far more often than half of a compound, and a short word occurs everywhere.
_WHOLE_WORD_LENGTH = 5
# A word a line-end hyphen leaves standing ("Bundes- und Landesrecht").
_KEEPS_HYPHEN = frozenset({"und", "oder", "bzw.", "sowie", "bis", "als", "noch", "wie"})
# What may close a clause, and what may stand after its full stop.
_CLAUSE_ENDS = (".", ";", ":", "!", "?")
_CLOSERS = "\"'“”»«)]"


def _ends_clause(text: str, ends: tuple[str, ...] = _CLAUSE_ENDS) -> bool:
    return text.rstrip().rstrip(_CLOSERS).endswith(ends)


def _end_of(text: str, start: int) -> int:
    """Where the operative part that starts at ``start`` ends: the first end marker
    after a finished clause, else the end of the text."""
    for match in _END.finditer(text, start):
        if _ends_clause(text[max(start, match.start() - 200): match.start()]):
            return match.start()
    return len(text)


def _successor(label: str) -> str:
    """The list label after ``label``: "b" after "a", "bb" after "aa", "aa" after "z"."""
    if label == "z":
        return "aa"
    return chr(ord(label[0]) + 1) * len(label)


class _Uncertain(Exception):
    """A line-end hyphen that may be the word's own, or a page foot that cannot be told
    from the demands: the passage is not quoted."""


_WORD = re.compile(r"[\wÄÖÜäöüß-]+")


def _lexicon(text: str) -> frozenset[str]:
    """The words ``text`` prints whole on one line, and the parts of its hyphenated
    compounds: the evidence for how a word a line end splits is spelled
    ("NATO-geführten", or "BAföG" from "BAföG-Reform")."""
    words = _WORD.findall(re.sub(r"\S*-[ \t]*\n", " ", text))
    return frozenset(words) | frozenset(part for word in words for part in word.split("-") if part)


def _join(previous: str, line: str, lexicon: frozenset[str] = frozenset()) -> str:
    """``line`` appended to the wrapped paragraph ``previous``.

    A line-end hyphen before a lower-case word is a break hyphen and goes, unless
    the word is one a truncated compound stands before ("Bundes- und"), or the text
    prints the hyphenated word whole elsewhere. The hyphen is as often the word's
    own as a break when the part before it is itself a word the text uses
    ("jesidisch-kurdischen", 18/2742, beside "jesidischen"), and after a capital
    ("NATO-geführten", or "BA-föG", 21/8385): the text's own spelling decides, and
    without one the passage is not quoted (``_Uncertain``). A part that is no word
    ("Leis-tung") or a short one ("an-zuheben") is a break. A number is never hyphenated, so after a digit, and before a
    capital or a digit, the hyphen is part of the word and the lines join without
    a space (E-Mobilität, CO2-neutral, 49-Euro-Ticket)."""
    # A leading elision hyphen can be stranded after a conjunction (21/224).
    if previous.endswith(" und -") and line[:1].islower():
        return previous + line
    if previous.endswith("-") and len(previous) > 1 and previous[-2].isalnum():
        word = line.split(None, 1)[0] if line.split() else ""
        if word[:1].islower():
            if word in _KEEPS_HYPHEN:
                return f"{previous} {line}"
            if previous[-2].isdigit():
                return previous + line
            left = _WORD.findall(previous)[-1].rstrip("-")
            right = _WORD.findall(word)[0] if _WORD.findall(word) else word
            head = right.split("-", 1)[0]
            if f"{left}-{right}" in lexicon or f"{left}-{head}" in lexicon:
                return previous + line
            if f"{left}{right}" not in lexicon and f"{left}{head}" not in lexicon and (
                previous[-2].isupper()
                or (len(left) >= _WHOLE_WORD_LENGTH and any(f"{left}{ending}" in lexicon for ending in _WORD_ENDINGS))
            ):
                raise _Uncertain(f"{left}-{right}")
            return previous[:-1] + line
        if word[:1].isupper() or word[:1].isdigit():
            return previous + line
    return f"{previous} {line}"


# A list marker alone on its line: the PDF's text layer put the item text in
# another block. Its text is the next line; a next line that is a marker or opens
# with one ("2." "3.", "2." "e. …") means the text layer lost the order of the
# list (21/5780, 19/7398), and nothing can be quoted from it.
_BARE_MARKER = re.compile(r"^(?:\d{1,2}\.|[a-z]{1,2}[.)]|[–•-])$")


def _lines(body: str) -> list[str] | None:
    """The non-empty lines of ``body``, a bare list marker joined to the line after
    it; None when a bare marker is followed by another or ends the body."""
    lines: list[str] = []
    pending: str | None = None
    for raw in body.split("\n"):
        line = " ".join(raw.split())
        if not line:
            continue
        # An item line that opens with a bare space after a finished clause is a
        # list item whose marker the text layer dropped (18/3154: nine bullets);
        # joined to its predecessor it would flatten the list, and a marker is
        # never reconstructed.
        if lines and raw[:1] in (" ", "\t") and not _ITEM.match(line) and not _BARE_MARKER.match(line) \
                and _ends_clause(lines[-1], (".", ";")):
            return None
        if _BARE_MARKER.match(line):
            if pending is not None:
                return None
            pending = line
            continue
        if pending is not None and _ITEM.match(line):
            return None
        lines.append(f"{pending} {line}" if pending is not None else line)
        pending = None
    return None if pending is not None else lines


def _paragraphs(body: str, lexicon: frozenset[str] = frozenset()) -> list[str] | None:
    """The wrapped lines of ``body`` joined into its opening and its list items. A
    numbered or lettered line starts an item only in sequence ("2." after "1.", "b)"
    after "a)"), and a dash or bullet only after a finished clause, so a wrapped
    "1. Januar" or "– soweit möglich" stays inside its demand. None when the text
    layer scrambled the list (``_lines``)."""
    lines = _lines(body)
    if lines is None:
        return None
    paragraphs: list[str] = []
    last_number: int | None = None
    last_letter: str | None = None
    for line in lines:
        item = _ITEM.match(line) if paragraphs else None
        starts = False
        if item and item.group(1):
            number = int(item.group(1))
            starts = number == (last_number + 1 if last_number is not None else 1)
            if starts:
                last_number, last_letter = number, None
        elif item and item.group(2):
            letter = item.group(2)
            starts = letter == (_successor(last_letter) if last_letter else "a" * len(letter))
            if starts:
                last_letter = letter
        elif item:
            starts = _ends_clause(paragraphs[-1], (*_CLAUSE_ENDS, ","))
        if not paragraphs or starts:
            paragraphs.append(line)
        else:
            paragraphs[-1] = _join(paragraphs[-1], line, lexicon)
    return paragraphs


def extract_forderung(text: Any) -> Forderung | None:
    """The operative part of an Antrag, or None when it cannot be found with
    confidence (no anchor, a passage outside the bounds or not ending in a full
    clause, a text too long).

    Only layout is undone: running heads and page numbers are dropped, wrapped
    lines joined, break hyphens removed. Every word stays as the Drucksache prints
    it, in its order. Memoised: persist, render and the replay guard ask for the
    same texts."""
    if not isinstance(text, str) or not text or len(text) > MAX_TEXT_CHARS:
        return None
    return _extract(text)


@functools.lru_cache(maxsize=4096)
def _spaced(phrase: str) -> str:
    """A pattern for ``phrase`` with any whitespace, line breaks included, allowed
    between its characters: a watermark's letters are set apart in the text layer."""
    return r"\s*".join(r"\s+" if char == " " else re.escape(char) for char in phrase)


# The advance copy's watermark. DIP's text sets it on every page, letter-spaced over
# three lines ("V" / "orabfassung – w" / "ird durch die lektorierte Fassung
# ersetzt."), anywhere, mid-sentence included (21/8314, 21/8551, 21/8568). It is
# never content, so it goes wherever it stands, with the spaces after it: a space left
# at a line start reads as a dropped bullet marker (``_lines``).
_WATERMARK = re.compile(_spaced("Vorabfassung") + r"\s*[–-]\s*" + _spaced("wird durch die lektorierte Fassung ersetzt") + r"\.?[ \t]*")
# A footnote at a page foot: its number, then its text, which cites ("3 Vgl.
# Bundestagsdrucksache 21/4996, S. 52 …", 21/8385). Inside the operative part it
# splits a demand, often a word, and its reference digits stick to the words they
# follow; but for web addresses (``_without_address_notes``) neither can be undone
# with confidence, so such a passage is not quoted.
_FOOTNOTE = re.compile(
    r"^[ \t]*\d{1,3}[ \t]+(?:Vgl\.|vgl\.|Siehe|siehe|Ebd|ebd|Quelle|https?://|www\.|BT-Drs|Bundestagsdrucksache|Drucksache|Dazu|dazu)",
    re.MULTILINE,
)


# One kind of page foot can be undone: numbered notes that are nothing but web addresses
# ("2 www.verfassungsschutz.de/…", 21/354). An address has no space, so a line shows
# whether it opens the next note or may be the wrapped rest of an address (one word,
# after a line-end hyphen or itself ending in a slash).
_ADDRESS = r"(?:www\.|https?://)\S+"
_ADDRESS_NOTE = re.compile(rf"^[ \t]*(\d{{1,3}})[ \t]+{_ADDRESS}(?:[ \t]+{_ADDRESS})*[ \t]*$")
# The rest of a word the page break split ("tung, um die Mobilitäts- und Heizkosten",
# 21/4750): plain words, with no digit, bracket or sign of an address or an access date.
_REST_OF_A_WORD = re.compile(r"[a-zäöüß]+[,;:]?(?: [^\s\d()/_=%#@]+)+")
# A page foot whose notes are no web addresses: a bare number after an empty line.
_NUMBER_AFTER_A_GAP = re.compile(r"\n[ \t]*\n[ \t]*\d{1,3}[ \t]+\S")
# The digits of a note's reference, stuck to the word, the percent sign or the year before
# them ("Lingen“1", "werden.4, 5").
_REFERENCE = re.compile(
    r"(?:[^\W\d_]|%|\b(?:19|20)\d\d(?=[.,;:]))[.,;:!?)\]“”\"»’‘]*(\d{1,3}(?:,[ \t]*\d{1,3})*)(?![\w-])")


def _is_address_rest(line: str, previous: str) -> bool:
    """Whether ``line`` can be the wrapped rest of the address on ``previous``."""
    if previous.rstrip().endswith("-") and re.fullmatch(rf"\s*\S+;[ \t]+{_ADDRESS}[ \t]*", line):
        return True  # with a second address after it (21/354)
    return len(line.split()) == 1 and not _ends_clause(line) and (
        previous.rstrip().endswith("-") or line.rstrip().endswith("/"))


def _demand_goes_on(before: str, after: str) -> bool:
    """Whether ``after``, the first line behind a page foot, is certainly the demands'
    own text and nothing of theirs can have gone with the foot: the next list item
    after a finished clause, or the rest of the word ``before`` breaks off in. Any
    other line may be the rest of an address, an access date or the date line."""
    if _ends_clause(before):
        item = _ITEM.match(after)
        return bool(item and (item.group(1) or item.group(2)))
    return before.endswith("-") and bool(_REST_OF_A_WORD.fullmatch(after))


def _without_address_notes(body: str, before: str) -> str:
    """``body`` without the page feet that hold only numbered web addresses;
    ``before`` is the text that precedes it.

    Such a block opens after an empty line and its numbers follow each other. Where
    none is found, ``body`` comes back as it is and ``_FOOTNOTE`` decides. Once one is
    removed nothing else would refuse the passage, so it is refused here
    (``_Uncertain``) unless the demands certainly go on behind the block
    (``_demand_goes_on``), every note removed is referred to before the operative
    part, and neither a reference digit nor another note is left in it."""
    lines = body.split("\n")
    kept: list[str] = []
    notes: list[int] = []
    at = 0
    while at < len(lines):
        match = _ADDRESS_NOTE.match(lines[at])
        if not match or not kept or kept[-1].strip():
            kept.append(lines[at])
            at += 1
            continue
        notes.append(int(match.group(1)))
        at += 1
        while at < len(lines):
            match = _ADDRESS_NOTE.match(lines[at])
            if match and int(match.group(1)) == notes[-1] + 1:
                notes.append(int(match.group(1)))
            elif match or not _is_address_rest(lines[at], lines[at - 1]):
                break
            at += 1
        above = next((line for line in reversed(kept) if line.strip()), "")
        below = next((line for line in lines[at:] if line.strip()), None)
        if below is not None and not _demand_goes_on(above.rstrip(), " ".join(below.split())):
            raise _Uncertain("the page foot may go on")
    if not notes:
        return body
    text = "\n".join(kept)
    if _REFERENCE.search(text) or _NUMBER_AFTER_A_GAP.search(text):
        raise _Uncertain("a reference digit or a note is left")
    prose = re.sub(_ADDRESS, "", before)
    referred = {int(number) for match in _REFERENCE.finditer(prose) for number in re.findall(r"\d+", match.group(1))}
    if not referred.issuperset(notes):
        raise _Uncertain("a note whose reference may stand in the demands")
    return text


# DIP's text can drop the hyphen of a truncated compound at a line end and glue the
# conjunction to it: the PDF's "Über-" + "oder Unterforderung" reads "Überoder
# Unterforderung" (20/2345). A capital-led token of that shape is treated as that defect
# and the passage is not quoted. It also refuses the real words Decoder and Encoder, a
# safe loss. A lowercase truncated part ("kurzoder") is not caught. ("und" cannot be told
# apart this way: Bund, Grund, Hintergrund.)
_GLUED_ODER = re.compile(r"\b[A-ZÄÖÜ][a-zäöüß]{2,}oder\b")


def _extract(text: str) -> Forderung | None:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = _WATERMARK.sub("\n", text)
    text = "\n".join(_layout_lines(text))
    # A soft hyphen marks where a word may break: at a line end the word goes on.
    text = re.sub("\u00ad[ \t]*\n[ \t]*", "", text).replace("\u00ad", "")
    anchor = _ANCHOR.search(text)
    if anchor is None and not _ASKS.search(text):
        anchor = _RESOLUTION.search(text)
    if anchor is None:
        return None
    body = text[anchor.start(1): _end_of(text, anchor.end(1))]
    try:
        body = _without_address_notes(body, text[: anchor.start(1)])
        if _FOOTNOTE.search(body) or _GLUED_ODER.search(body):
            return None
        paragraphs = _paragraphs(body, _lexicon(text))
    except _Uncertain:
        return None
    if not paragraphs:
        return None
    forderung = Forderung(paragraphs[0], tuple(paragraphs[1:]))
    size = len(forderung.text())
    if not MIN_PASSAGE_CHARS <= size <= MAX_PASSAGE_CHARS:
        return None
    # A passage that stops mid-sentence was cut by a misread end, not quoted whole.
    if not _ends_clause(paragraphs[-1], (".", ";")):
        return None
    return forderung


def forderung_teaser(forderung: Forderung, budget: int = dip_text.CONTEXT_TEASER) -> tuple[list[str], list[str]]:
    """The paragraphs shown inline and those folded away. Inline: the opening and
    as many whole demands as fit ``budget`` characters, at least the first; a
    demand is never cut."""
    shown = [forderung.opening]
    size = len(forderung.opening)
    rest = list(forderung.demands)
    while rest and (len(shown) == 1 or size + len(rest[0]) <= budget):
        size += len(rest[0])
        shown.append(rest.pop(0))
    return shown, rest


# --- which Drucksachen ------------------------------------------------------


def empty_cache() -> dict[str, Any]:
    return {"version": 1, "nummern": {}, "texte": {}}


def drucksache_record(document: Mapping[str, Any]) -> dict[str, Any] | None:
    """What the cache keeps of a DIP ``/drucksache`` record, or None for one
    without an id or number."""
    drucksache_id = document.get("id")
    number = derive.canonical_document_number(document.get("dokumentnummer"))
    if type(drucksache_id) not in (str, int) or not str(drucksache_id).strip() or not number:
        return None
    urheber = []
    for entry in document.get("urheber") or ():
        if isinstance(entry, Mapping):
            name = entry.get("titel") or entry.get("bezeichnung")
            if isinstance(name, str) and name.strip():
                urheber.append(" ".join(name.split()))
    vorgang_ids = [
        str(ref.get("id")) for ref in document.get("vorgangsbezug") or ()
        if isinstance(ref, Mapping) and type(ref.get("id")) in (str, int)
    ]
    fundstelle = document.get("fundstelle") if isinstance(document.get("fundstelle"), Mapping) else {}
    return {
        "id": str(drucksache_id).strip(),
        "dokumentnummer": number,
        "herausgeber": document.get("herausgeber"),
        "drucksachetyp": document.get("drucksachetyp"),
        "titel": document.get("titel"),
        "datum": document.get("datum"),
        "urheber": urheber,
        "vorgang_ids": vorgang_ids,
        "pdf_url": fundstelle.get("pdf_url"),
        "aktualisiert": document.get("aktualisiert"),
    }


def _drucksachen(vorgang_cache: Mapping[str, Any]) -> Mapping[str, Any]:
    return vorgang_cache.get(CACHE_NAMESPACE) or empty_cache()


def _abstractless_vorgaenge(context: politikfelder.VoteContext, vorgang_cache: Mapping[str, Any]) -> list[str]:
    """The context Vorgänge whose cached record has no abstract to show. A Vorgang
    not in the cache is left out: its block already says it was not fetched."""
    records = vorgang_cache.get("vorgaenge") or {}
    return [
        vorgang_id for vorgang_id in context.vorgang_ids
        if vorgang_id in records and not dip_text.abstract_text(records[vorgang_id].get("abstract"))
    ]


def _number_record(records: Any) -> Mapping[str, Any] | None:
    """The Bundestag record of a number: a reprint carries the same number, so the
    latest by date, then by id, stands for it."""
    usable = [r for r in records or () if isinstance(r, Mapping) and r.get("herausgeber") in (None, "BT")]
    if not usable:
        return None
    return max(usable, key=lambda r: (str(r.get("datum") or ""), str(r.get("id"))))


def cached_drucksache(vorgang_cache: Mapping[str, Any], number: str) -> Mapping[str, Any] | None:
    """What DIP's own record of the Bundestag Drucksache ``number`` says, if cached."""
    return _number_record((_drucksachen(vorgang_cache).get("nummern") or {}).get(number))


def vote_passages(
    vote: Mapping[str, Any],
    context: politikfelder.VoteContext,
    vorgang_cache: Mapping[str, Any],
    *,
    wahlperiode: str = "",
) -> VotePassages:
    """The Anträge a vote's "Worum es geht" quotes, per context Vorgang.

    Only Vorgänge without an abstract are quoted for, and only from the vote's own
    Drucksache numbers: a number counts when DIP types it as an Antrag or
    Entschließungsantrag and links it to one of those Vorgänge, so a bundled
    Beschlussempfehlung cannot quote a neighbouring Antrag."""
    targets = _abstractless_vorgaenge(context, vorgang_cache)
    if not targets:
        return VotePassages({}, "not_applicable")
    cache = _drucksachen(vorgang_cache)
    nummern = cache.get("nummern") or {}
    texte = cache.get("texte") or {}
    missing = False
    by_vorgang: dict[str, list[Passage]] = {}
    for number in politikfelder.vote_document_numbers(vote, wahlperiode):
        if number not in nummern:
            missing = True
            continue
        record = _number_record(nummern[number])
        if record is None or record.get("drucksachetyp") not in PASSAGE_TYPES:
            continue
        vorgang_id = next((v for v in targets if v in (record.get("vorgang_ids") or ())), None)
        if vorgang_id is None:
            continue
        entry = texte.get(str(record["id"]))
        if entry is None:
            state, forderung = "not_fetched", None
        else:
            forderung = None if number in WITHHELD_QUOTES else extract_forderung(entry.get("text"))
            state = "extracted" if forderung else "no_passage"
        by_vorgang.setdefault(vorgang_id, []).append(Passage(
            number=number,
            drucksache_id=str(record["id"]),
            vorgang_id=vorgang_id,
            drucksachetyp=str(record.get("drucksachetyp")),
            titel=" ".join(str(record.get("titel") or "").split()),
            urheber=tuple(record.get("urheber") or ()),
            pdf_url=str(record.get("pdf_url") or ""),
            state=state,
            forderung=forderung,
        ))
    passages = [p for group in by_vorgang.values() for p in group]
    if any(p.state == "extracted" for p in passages):
        state: PassageState = "extracted"
    elif missing or any(p.state == "not_fetched" for p in passages):
        state = "not_fetched"
    elif passages:
        state = "no_passage"
    else:
        state = "not_applicable"
    return VotePassages(by_vorgang, state, missing)


def report_vote_passages(
    report: Mapping[str, Any],
    vorgang_cache: Mapping[str, Any],
    contexts: Mapping[str, politikfelder.VoteContext] | None = None,
) -> dict[str, VotePassages]:
    """``vote_passages`` of every vote of one sitting report, keyed by
    ``politikfelder.vote_key``. Persist stores the answer, and the panels
    read the stored one."""
    if contexts is None:
        contexts = politikfelder.report_vote_vorgaenge(report, vorgang_cache)
    wahlperiode = derive.report_wahlperiode(report)
    return {
        politikfelder.vote_key(vote): vote_passages(
            vote, contexts[politikfelder.vote_key(vote)], vorgang_cache, wahlperiode=wahlperiode
        )
        for _item, vote in derive.iter_report_votes(report)
    }


def _wants_metadata(nummern: Mapping[str, Any], number: str) -> bool:
    """Whether a number's metadata is still to be asked for: it is not cached, DIP
    returned no Bundestag record for it, or its Antrag is not yet linked to a
    Vorgang. Like an unresolved number of the Vorgang cache, the last two are
    asked again by every online build, since DIP may fill them in later."""
    if number not in nummern:
        return True
    record = _number_record(nummern[number])
    return record is None or (record.get("drucksachetyp") in PASSAGE_TYPES and not record.get("vorgang_ids"))


def fetch_targets(reports: Iterable[Mapping[str, Any]], vorgang_cache: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """What an online build still has to fetch: (Drucksache numbers whose metadata
    is missing or may since have changed, ``_wants_metadata``; Drucksache ids
    without text). Only votes with a Vorgang to quote for ask; numbers come first,
    since only their metadata says which ids are Anträge, so the build calls this
    again after fetching them."""
    cache = _drucksachen(vorgang_cache)
    nummern = cache.get("nummern") or {}
    texte = cache.get("texte") or {}
    numbers: dict[str, None] = {}
    ids: dict[str, None] = {}
    for report in reports:
        wahlperiode = derive.report_wahlperiode(report)
        contexts = politikfelder.report_vote_vorgaenge(report, vorgang_cache)
        for _item, vote in derive.iter_report_votes(report):
            context = contexts[politikfelder.vote_key(vote)]
            if not _abstractless_vorgaenge(context, vorgang_cache):
                continue
            for number in politikfelder.vote_document_numbers(vote, wahlperiode):
                if _wants_metadata(nummern, number):
                    numbers.setdefault(number)
            passages = vote_passages(vote, context, vorgang_cache, wahlperiode=wahlperiode)
            for group in passages.by_vorgang.values():
                for passage in group:
                    if passage.drucksache_id not in texte:
                        ids.setdefault(passage.drucksache_id)
    return list(numbers), list(ids)


# --- the cache file ---------------------------------------------------------


def cache_path(output_dir: Path | str) -> Path:
    return Path(output_dir) / "data" / CACHE_FILENAME


def load_cache(output_dir: Path | str) -> dict[str, Any]:
    """The Drucksache cache; empty when there is none yet. As with the Vorgang
    cache (``politikfelder.load_cache``), an unsupported version or a read error
    raises ``politikfelder.CacheLoadError`` with the file untouched, so no online
    build overwrites it; corrupt content (bad gzip, JSON or shape) is moved aside
    and read as empty, so passages fall back to ``not_fetched`` (and the replay
    guard refuses to lose known ones) until an online build refills it."""
    path = cache_path(output_dir)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return empty_cache()
    except OSError as exc:
        raise politikfelder.CacheLoadError(
            f"Cannot read Drucksache text cache {path}: {exc}. "
            "Fix: restore read access or restore the cache; the file is untouched"
        ) from exc
    try:
        data = json.loads(gzip.decompress(raw).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("cache must be an object")
        version = data.get("version")
        if type(version) is not int or version != 1:
            raise politikfelder.CacheLoadError(
                f"Unsupported Drucksache text cache version {version!r} at {path}. "
                "Fix: use compatible code or restore a version 1 cache; the file is untouched"
            )
        nummern, texte = data.get("nummern"), data.get("texte")
        if not isinstance(nummern, dict) or not isinstance(texte, dict):
            raise ValueError("nummern and texte must be objects")
    except (ValueError, EOFError, OSError, zlib.error, RecursionError) as exc:  # OSError: gzip.BadGzipFile
        note = politikfelder.preserve_corrupt(path)
        print(f"warning: unreadable {path}: {exc} ({note}); Antrag passages fall back to not_fetched.", file=sys.stderr)
        return empty_cache()
    return {
        "version": 1,
        "nummern": {
            str(number): [r for r in records if isinstance(r, dict)]
            for number, records in nummern.items() if isinstance(records, list)
        },
        "texte": {
            str(key): {"text": entry.get("text") if isinstance(entry.get("text"), str) else ""}
            for key, entry in texte.items() if isinstance(entry, dict)
        },
    }


def save_cache(output_dir: Path | str, cache: Mapping[str, Any]) -> None:
    """Write the cache atomically, byte-identical for identical content: sorted
    keys and a gzip header without time or name, so an unchanged replay leaves the
    file as it was."""
    payload = {"version": 1, "nummern": cache.get("nummern") or {}, "texte": cache.get("texte") or {}}
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=0) + "\n"
    data = gzip.compress(text.encode("utf-8"), compresslevel=6, mtime=0)
    politikfelder.write_atomic(cache_path(output_dir), data)
