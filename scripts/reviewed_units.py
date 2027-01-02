"""The reviewed list of single units (``scripts/reviewed_units.json``).

One file holds every reviewed decision about a single unit of a sitting, each
entry with a ``kind``:

- ``withhold`` (coverage gate N7, ADR 0005): the parser withholds that unit
  with reason ``reviewed`` instead of emitting it. It names a unit as the
  parser emits it, after ``split_nested_reden``: a ``<rede>`` id, or a split
  part ``<id>:<marker>``. It may add ``reads_as``, what the unit is, where the
  parser's label is the very reading the entry was filed against (one of
  ``WITHHOLD_READINGS``); without it the label stands. ``own_words`` there is
  the rest of a Rede the file prints as another unit, which counts as nothing
  of its own. Unlike an ``own_words`` entry, which joins the ``<rede>`` to the
  Rede before it, a withheld unit read as ``own_words`` stays withheld. With
  ``reads_as`` it may add ``turns`` (owner decision 2026-12-14): an object from
  a marker number, as the parser counts markers in the unit, to what that turn
  is (one of ``TURN_READINGS``: ``WITHHOLD_READINGS`` but ``zu_protokoll``, which
  the cut check counts nowhere among nested turns). It reads every other speaker's turn the
  unit holds, and may name a later marker of the unit's own Redner where their
  own text holds a Beitrag (an Erwiderung after a Kurzintervention, 18/83
  Mayer); ``validate_dip_protocol.turn_readings`` checks it against the unit.
- ``ansprache``, ``sitzungsleitung``, ``procedural`` (ADR 0004): what a
  presidium, guest, oath or acceptance ``<rede>`` is. They name a whole source
  ``<rede>`` of the Sitzungsverlauf, read before any split.
- ``name_*`` (ADR 0004 amendment 2026-11-22): a speaker the source prints
  under a ``<name>`` element, the chair's element, although they are not the
  chair (``docs/plans/name-tag-speakers.md``). The entry adds ``name``, the
  printed tag without its colon. ``rede_id`` names the source ``<rede>`` that
  holds the tag, read before any split, or ``N<ordinal>`` for a tag outside any
  ``<rede>``: its 1-based position among the Sitzungsverlauf's ``<name>``
  elements and the ``<p klasse="N">`` labels that stand directly in a
  Tagesordnungspunkt, in document order (``validate_dip_protocol.name_tags``).
  An entry may name a presidium label, a chair tag, only where another person
  chairs (20/196 Özoğuz): the last chair label before it names someone else. ``redner_id`` may be
  ``dip:<n>``, a DIP Personenkennung, for a speaker the Bundestag gave no
  Redner-ID, and is empty for ``name_procedural``, ``name_ansprache`` and
  ``name_remark``.
- ``loose_*`` (ADR 0004, amendment "speaker markers outside any ``<rede>``",
  2026-11-22): a speaker marker that stands directly in a Tagesordnungspunkt
  that is not a Fragestunde, outside any ``<rede>``
  (``docs/plans/loose-speaker-markers.md``). ``rede_id`` is
  ``M<ordinal>``: the marker's 1-based position among all speaker markers
  standing directly in the sitting's TOPs, Fragestunde TOPs included, in the
  source XML (``validate_dip_protocol.loose_marker_keys``). ``redner_id``
  is the marker's printed Redner-ID. The entry adds ``attach``: ``wrap`` (into
  the Rede a ``loose_rede`` marker of the same run opens), ``prev`` or
  ``next`` (into the ``<rede>`` just before or after the run), or ``none``.
  A marker in ``<sitzungsbeginn>``, before the first Tagesordnungspunkt
  (amendment of 2026-12-17), is ``B<ordinal>``, its 1-based position among the
  markers there, and goes to ``wrap`` or ``none``. Its ``loose_rede`` entry adds
  ``item``, the label of the item ``validate_dip_protocol.adopt_opening_debate``
  puts the Reden under, and ``page``, where the Inhaltsverzeichnis and DIP say
  the Rede begins (``28204B``); one sitting's entries name one ``item``.
- ``nested_rede`` (ADR 0002, amendment 2026-12-31): a turn of another person that the XML
  prints inside a ``<rede>``, for which the chair gave them the floor in words
  ``split_nested_reden`` does not read. It names the part the parser makes of it, ``<id>:<marker>``,
  and splits the ``<rede>`` there. What the part is, if no Rede, and its page are two more entries.
- ``rede``, ``kurzintervention``, ``erwiderung``, ``erklaerung``,
  ``zu_protokoll`` (ADR 0002, amendment 2026-11-23): what a whole unit is,
  where the wording rules of ``speech_kinds.classify_reden`` would read it as
  something else (``docs/plans/beitraege-as-reden.md``). Like ``withhold`` it
  names a unit as the parser emits it: a ``<rede>`` id, a split part
  ``<id>:<marker>``, or the ``N<ordinal>``, ``M<ordinal>`` or ``B<ordinal>`` a
  ``name_rede`` or ``loose_rede`` entry makes a Rede of. ``rede`` says that a unit DIP types as
  one of the others is a Rede after all.
- ``own_words`` (ADR 0004, amendment 2026-11-23 on split Reden): a ``<rede>`` that goes on with
  the Rede just before it in the same TOP. The XML ended that Rede at a remark of
  the chair and printed its rest as a ``<rede>`` of its own
  (``docs/plans/split-reden.md``). It names the second ``<rede>``. The entry adds
  ``page``, where the Rede begins as DIP prints it (``9337A``), where its first part
  is one ``split_nested_reden`` made: the Inhaltsverzeichnis then gives only the
  place of the rest. Elsewhere it is empty, and the first part's own page stands.

- ``annex_rede`` (``docs/source-errors.md`` E17, ``docs/plans/e17-wp18-texts.md``):
  a written Rede that a zu-Protokoll annex prints without a ``<rede>`` of its own,
  read by ``validate_dip_protocol.mark_annex_texts``. ``rede_id`` names where it
  stands: the annex ``<rede>`` that holds it, or ``A<n>`` for annex block ``n``
  (every ``anlagen-text`` of the sitting, 1-based) when it stands in no
  ``<rede>``. The entry adds ``label``, the words that name the writer where the
  text begins, as printed (a marker's label, the start of a paragraph up to its
  colon, or words of the block heading), and ``name``, the tag the unit's marker
  carries (``validate_dip_protocol.name_tag_marker``), which for a printed marker
  is its label. ``redner_id`` is the writer's. One place can hold several
  written Reden: entries of one ``rede_id`` differ by ``label``, and
  ``mark_annex_texts`` applies a sitting's entries in document order.
- ``annex_paragraphs`` (``docs/source-errors.md`` E17): paragraphs of a written
  Rede that a zu-Protokoll annex prints loose in its block, after the ``<rede>``
  they belong to (bullet points). ``rede_id`` names that annex ``<rede>``, the
  host, as the source gives it. The entry adds ``first``, the opening words of
  the first loose paragraph, ``last``, the closing words of the last loose
  paragraph of the run, and ``after``, the closing words of the host's paragraph
  the run is printed after (all as printed). The run is ``first`` through
  ``last``, text paragraphs only (``validate_dip_protocol.ANNEX_TEXT_CLASSES``);
  ``mark_annex_texts`` moves it, after the ``annex_rede`` entries, right after the
  one paragraph of the host or a part split from it that ends with ``after``. A
  text paragraph left behind ``last`` refuses the sitting; an element that is no
  text between ``first`` and ``last`` stops the run. ``redner_id`` is the owner's
  of that unit. One host can hold several runs: entries differ by ``first``.

- ``erase`` (ADR 0007, ``docs/plans/text-free-withholding.md``): an erasure request
  (Art. 17 or 21 DSGVO). The parser withholds the unit with reason ``erased`` and
  keeps no copy of its words: speaker, page and counts stay, text and paragraphs
  do not (``validate_dip_protocol.apply_erasures``). It names any unit by the
  parser's own key: a ``<rede>`` id, a split part ``<id>:<marker>``, a nested
  Beitrag ``nested:<rede>:<marker>``, an annex Rede by its id or
  ``annex:<block>:<place>``, a Fragestunde turn ``fragestunde:<TOP index>:<sequence>``,
  or a guest's Ansprache ``N<ordinal>``. A key the parser builds from positions
  (anything but a plain ``<rede>`` id) adds ``text_sha256``: the first 16 hex of
  the SHA-256 of the unit's own text as the parser emits it, so a shifted
  position stops the run. ``redner_id`` is the unit's own identity, a Redner-ID
  or ``dip:<n>``, and empty exactly when the unit has none. ``reason`` is the
  fixed formula ``ERASE_REASON_RE`` with a register number and nothing else: the
  file is public, and no name may slip into it. An entry whose key can name a Rede
  of a TOP (a ``<rede>`` id, a split part, an ``N<n>``, ``M<n>`` or ``B<n>`` Rede) may add
  the ``reads_as`` of the ``withhold`` entry it replaces, so the erased unit keeps
  that reading; on a Beitrag's key it refuses (``apply_erasures``).

- ``page`` (owner decision of 2026-12-23): where a Rede begins, for one whose place
  the Inhaltsverzeichnis of the XML does not give or misprints. It names a unit as
  the parser emits it, beside any other entry that unit has. The entry adds
  ``page``, page and quadrant (``11696A``); ``source``, where that was read: ``pdf``,
  the PDF of the Protokoll, or ``dip``; ``dip``, the place or places DIP gives such
  units of the person in the sitting (``11695D``, comma-separated), empty where it
  lists none; and ``printed``, the place the Inhaltsverzeichnis prints for the Rede and the
  PDF disproves (``364C``), empty where it prints none. The build reads no PDF: the entry
  is the record. If the Inhaltsverzeichnis gives another place than ``printed``, the
  entry is stale and stops the run (``validate_dip_protocol.apply_reviewed_pages``).
  It may add ``item``, the ``top-id`` of the Tagesordnungspunkt whose last Rede it is in
  the PDF, where the XML files the ``<rede>``, a whole one, under another (21/30):
  ``validate_dip_protocol.move_misfiled_reden`` puts it there. Such an entry may repeat
  the printed place in ``page``, where only the item is wrong (20/54). Items called together
  are one item under the first number, so ``item`` can name another number than the PDF (20/54).
- ``section`` (``docs/source-errors.md`` E25): where a debate begins that the XML files
  under the ``<tagesordnungspunkt>`` of another one. It names the first Rede of that debate
  as the parser emits it, beside any other entry that unit has. The entry adds ``item``, the
  ``top-id`` the debate gets, as the Inhaltsverzeichnis or the chair names it, and
  ``begins``, the opening words of the paragraph the debate begins with (the chair's call,
  or the first line of the printed heading), which stands after the Rede before it.
  ``validate_dip_protocol.split_sections`` puts everything from there on under an item of
  its own. An empty ``begins`` renames the section that Rede opens and splits nothing: the
  XML gave the section the ``top-id`` of another debate (18/30).

``redner_id`` is the first Redner-ID of that unit's owner marker; an entry whose
unit the sitting does not hold, or whose owner differs, stops the run
(``validate_dip_protocol``): the list, not the source, needs correcting.

The file is read once per process and checked whole. A malformed file, or an
entry the source does not match, raises ``ReviewedUnitsError``: not a
``ValueError``, so no caller can mistake it for a refused source XML, and the
run stops instead of skipping sittings.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().with_name("reviewed_units.json")
WITHHOLD = "withhold"
#: ADR 0004's kinds of a whole ``<rede>``: an Ansprache is stored as a Beitrag;
#: Sitzungsleitung and procedural ``<rede>``s are not stored.
PRESIDIUM_KINDS = frozenset({"ansprache", "sitzungsleitung", "procedural"})
#: A speaker printed as ``<name>`` (ADR 0004 amendment 2026-11-22). A ``rede``
#: entry becomes a Rede of that speaker; a Beitrag kind becomes a speaker marker
#: the existing rules classify, and the parse must give it that kind; own words
#: join the host's owner; ``procedural`` is an oath answer (a diagnostic, never
#: stored); ``ansprache`` an invited guest's address with no Redner-ID; a
#: ``remark`` is stored nowhere.
NAME_KINDS = frozenset({
    "name_rede", "name_zwischenfrage", "name_befragung_frage", "name_befragung_antwort",
    "name_fragestunde_frage", "name_own_words", "name_procedural", "name_ansprache", "name_remark",
})
#: A speaker marker outside any ``<rede>`` in a TOP that is not a Fragestunde
#: (ADR 0004, amendment of 2026-11-22 on markers outside any ``<rede>``). A
#: ``rede`` opens a Rede of its own; own words join a Rede of the same speaker;
#: a Beitrag kind joins a Rede as a speaker marker the existing rules must give
#: that kind; ``procedural`` is a diagnostic; ``sitzungsleitung`` and ``remark``
#: are stored nowhere.
LOOSE_KINDS = frozenset({
    "loose_rede", "loose_own_words", "loose_zwischenfrage", "loose_befragung_frage", "loose_befragung_antwort",
    "loose_procedural", "loose_sitzungsleitung", "loose_remark",
})
#: Where each loose kind's turn may go.
LOOSE_ATTACH = {
    "loose_rede": frozenset({"wrap"}),
    "loose_own_words": frozenset({"wrap", "prev", "next"}),
    "loose_zwischenfrage": frozenset({"wrap", "prev", "next"}),
    "loose_befragung_frage": frozenset({"wrap", "prev", "next"}),
    "loose_befragung_antwort": frozenset({"wrap", "prev", "next"}),
    "loose_procedural": frozenset({"none"}),
    "loose_sitzungsleitung": frozenset({"none"}),
    "loose_remark": frozenset({"none"}),
}
#: Name kinds that bind no speaker: their ``redner_id`` is empty.
NAME_KINDS_WITHOUT_SPEAKER = frozenset({"name_procedural", "name_ansprache", "name_remark"})
#: What a whole unit as emitted is (ADR 0002, amendment 2026-11-23); every one
#: but ``rede`` is a ``speech_kinds.CONTRIBUTION_KINDS`` value.
UNIT_KINDS = frozenset({"rede", "kurzintervention", "erwiderung", "erklaerung", "zu_protokoll"})
#: What a withheld unit is, where its ``withhold`` or ``erase`` entry states it (``reads_as``):
#: the unit kinds, plus a Zwischenfrage and the rest of a Rede the file prints as
#: another unit (``own_words``). Fragestunde and Befragung kinds wait for an entry
#: that needs one.
WITHHOLD_READINGS = UNIT_KINDS | {"zwischenfrage", "own_words"}
#: What a nested turn of a withheld unit may be read as (``turns``): every reading but
#: ``zu_protokoll``. ``protocol_cut`` counts printed written Reden from contributions and
#: withheld units only, so a nested turn read so would be reported as an unprinted Rede
#: zu Protokoll where DIP lists it. No entry reads one so; counting it would change the cut rule.
TURN_READINGS = WITHHOLD_READINGS - {"zu_protokoll"}
#: A ``<rede>`` that goes on with the Rede before it in its TOP, which the XML ended
#: at a remark of the chair (ADR 0004, amendment 2026-11-23 on split Reden): the two are one Rede.
OWN_WORDS = "own_words"
#: A written Rede a zu-Protokoll annex prints without a ``<rede>`` of its own
#: (docs/source-errors.md E17): it becomes one, by ``mark_annex_texts``.
ANNEX_REDE = "annex_rede"
#: Paragraphs of a written Rede a zu-Protokoll annex prints loose in its block,
#: after the ``<rede>`` they belong to: ``mark_annex_texts`` moves them into it.
ANNEX_PARAGRAPHS = "annex_paragraphs"
#: The kinds ``mark_annex_texts`` applies; every caller that parses an annex reads
#: them (``parse_protocol_xml``, ``check_withhold_one``).
ANNEX_KINDS = frozenset({ANNEX_REDE, ANNEX_PARAGRAPHS})
#: An erasure request (ADR 0007): withheld like ``withhold``, with no text kept.
ERASE = "erase"
#: Where a Rede begins whose place the Inhaltsverzeichnis does not give, or misprints.
PAGE = "page"
#: Where a ``page`` entry's place was read.
PAGE_SOURCES = frozenset({"pdf", "dip"})
#: Where a debate begins that the XML files under another one's Tagesordnungspunkt.
SECTION = "section"
#: Another person's turn inside a ``<rede>`` that becomes a unit of its own.
NESTED_REDE = "nested_rede"
KINDS = frozenset({WITHHOLD, OWN_WORDS, ERASE, PAGE, SECTION, NESTED_REDE}) | ANNEX_KINDS | PRESIDIUM_KINDS | NAME_KINDS | LOOSE_KINDS | UNIT_KINDS
ENTRY_KEYS = frozenset({"sitting", "rede_id", "redner_id", "kind", "reason"})
WITHHOLD_ENTRY_KEYS = ENTRY_KEYS | {"reads_as"}
#: What each turn of a withheld unit is, by marker (see the module docstring); it
#: stands only beside ``reads_as``, on a ``withhold`` or an ``erase`` entry.
TURNS = "turns"
#: ASCII digits only (``\d`` takes others, so ``"13"`` and ``"1٣"`` would be two keys that ``int()`` folds
#: into one), and at most 4 of them: ``int()`` raises past 4,300 digits, and the largest stored marker is 19.
TURN_MARKER_RE = re.compile(r"^[1-9][0-9]{0,3}$")
#: The sentence both places that refuse an erase and a withhold entry for one unit use
#: (``_check`` and ``validate_dip_protocol.parse_protocol_xml``), so they cannot drift apart.
ERASE_WITHHOLD_CONFLICT = ("an erasure withholds the unit already; keep the erase entry alone and move the "
                           "withhold entry's reads_as, and its turns where it has them, onto it")
NAME_ENTRY_KEYS = ENTRY_KEYS | {"name"}
LOOSE_ENTRY_KEYS = ENTRY_KEYS | {"attach"}
#: A Rede before the first Tagesordnungspunkt (``B<n>``) has no item and no
#: Inhaltsverzeichnis entry by id, so its entry names both.
OPENING_REDE_ENTRY_KEYS = LOOSE_ENTRY_KEYS | {"item", "page"}
OWN_WORDS_ENTRY_KEYS = ENTRY_KEYS | {"page"}
PAGE_ENTRY_KEYS = ENTRY_KEYS | {"page", "printed", "source", "dip"}
SECTION_ENTRY_KEYS = ENTRY_KEYS | {"item", "begins"}
ANNEX_ENTRY_KEYS = ENTRY_KEYS | {"name", "label"}
ANNEX_PARAGRAPHS_ENTRY_KEYS = ENTRY_KEYS | {"first", "last", "after"}
ERASE_POSITIONAL_ENTRY_KEYS = ENTRY_KEYS | {"text_sha256"}
SITTING_RE = re.compile(r"^\d{2}/\d{1,3}$")
REDE_ID_RE = re.compile(r"^[A-Za-z0-9]+(?::\d+)*$")
WHOLE_REDE_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
REDNER_ID_RE = re.compile(r"^\d+$")
NAME_REDNER_ID_RE = re.compile(r"^(?:\d+|dip:[1-9]\d*)$")
NAME_REDE_ID_RE = re.compile(r"^(?:[A-Za-z0-9]+|N[1-9]\d*)$")
LOOSE_REDE_ID_RE = re.compile(r"^[MB][1-9]\d*$")
ANNEX_REDE_ID_RE = re.compile(r"^(?:A[1-9]\d*|(?!A\d+$)[A-Za-z0-9]+)$")
ANNEX_HOST_ID_RE = re.compile(r"^(?!A\d+$)[A-Za-z0-9]+$")
PAGE_RE = re.compile(r"^([1-9]\d{0,5})([A-D])$")
DIP_PAGES_RE = re.compile(r"^(?:[1-9]\d{0,5}[A-D](?:, [1-9]\d{0,5}[A-D])*)?$")
#: The parser keys an erase entry can name (see the module docstring).
ERASE_REDE_ID_RE = re.compile(r"^(?:[A-Za-z0-9]+(?::\d+)*|nested:[A-Za-z0-9]+(?::\d+)*:\d+"
                              r"|annex:[1-9]\d*:[1-9]\d*|fragestunde:[1-9]\d*:[1-9]\d*)$")
#: The keys that can name a Rede of a TOP (a ``<rede>`` id, a split part, or the
#: ``N<n>``/``M<n>``/``B<n>`` a ``name_rede`` or ``loose_rede`` entry makes a Rede of): only
#: these may carry ``reads_as``, on a ``withhold`` entry (``_check``) and an ``erase``
#: entry (``_check_erase``) alike. An ``A<n>`` key, or a part ``A<n>:<m>`` of one,
#: names an annex block, never a Rede of a TOP.
READ_REDE_ID_RE = re.compile(r"^(?!(?:nested|annex|fragestunde):|A[1-9]\d*(?::\d+)*$)[A-Za-z0-9]+(?::\d+)*$")
#: A key taken from the XML as printed, a ``<rede>`` id: the speaker check alone
#: guards it. Every other key is built from positions and needs ``text_sha256``.
XML_REDE_ID_RE = re.compile(r"^(?![NMBA][1-9]\d*$)[A-Za-z0-9]+$")
ERASE_REDNER_ID_RE = re.compile(r"^(?:\d+|dip:[1-9]\d*)?$")
TEXT_SHA256_RE = re.compile(r"^[0-9a-f]{16}$")
#: The only reason an erase entry may give: the file is public in git and the
#: reason is exported, so it names the case by its register number alone.
ERASE_REASON_RE = re.compile(r"^Lösch- oder Widerspruchsverlangen nach DSGVO, Az\. [0-9]{4}-[0-9]{3}$")


def is_positional_key(rede_id: str) -> bool:
    """Whether the parser builds this key from positions, so an erase entry naming
    it carries ``text_sha256``."""
    return not XML_REDE_ID_RE.fullmatch(rede_id)


def text_sha256(text: str) -> str:
    """The fingerprint an erase entry gives for a position-built key: the first 16
    hex of the SHA-256 of the unit's own text as the parser emits it."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

_cache: dict[Path, dict[str, list[dict[str, str]]]] = {}
#: Entries ``use`` installed in place of the shipped file (tests), or None.
_in_use: dict[str, list[dict[str, str]]] | None = None


class ReviewedUnitsError(Exception):
    """The reviewed list is malformed, or an entry does not match its sitting.
    Names the entry and ``scripts/reviewed_units.json``; stops the run."""


def check_turns(turns: Any, label: str) -> None:
    """The shape of an entry's ``turns``: a nonempty object from marker numbers
    (at most 4 digits) to readings (``TURN_READINGS``). Whether it fits its unit
    is the parser's check (``validate_dip_protocol.turn_readings``)."""
    if not isinstance(turns, dict) or not turns:
        raise ReviewedUnitsError(f"{label}: turns must be an object from marker numbers to readings, and not empty")
    for marker, reading in turns.items():
        if not TURN_MARKER_RE.fullmatch(marker):
            shown = marker if len(marker) <= 20 else marker[:20] + "..."
            raise ReviewedUnitsError(f"{label}: turns: marker {shown!r} is not a marker number (1, 2, ..., at most 4 digits)")
        if reading == "zu_protokoll":
            raise ReviewedUnitsError(f"{label}: turns: zu_protokoll is no reading for a nested turn; the cut check counts no "
                                     "printed written Rede among nested turns")
        if not isinstance(reading, str) or reading not in TURN_READINGS:
            raise ReviewedUnitsError(f"{label}: turns: {reading!r} is not one of {', '.join(sorted(TURN_READINGS))}")


def _check(data: Any, path: Path) -> dict[str, list[dict[str, str]]]:
    where = f"{path.name}"
    if not isinstance(data, dict) or set(data) != {"entries"} or not isinstance(data["entries"], list):
        raise ReviewedUnitsError(f"{where} must be an object with exactly one key, \"entries\", an array")
    by_sitting: dict[str, list[dict[str, str]]] = {}
    seen: set[tuple[str, ...]] = set()
    erased: set[tuple[str, str]] = set()
    withheld: set[tuple[str, str]] = set()
    for position, entry in enumerate(data["entries"], 1):
        label = f"{where} entry {position}"
        name_kind = isinstance(entry, dict) and entry.get("kind") in NAME_KINDS
        loose_kind = isinstance(entry, dict) and entry.get("kind") in LOOSE_KINDS
        opening = loose_kind and str(entry.get("rede_id")).startswith("B")
        own_words = isinstance(entry, dict) and entry.get("kind") == OWN_WORDS
        page_kind = isinstance(entry, dict) and entry.get("kind") == PAGE
        section_kind = isinstance(entry, dict) and entry.get("kind") == SECTION
        annex_kind = isinstance(entry, dict) and entry.get("kind") == ANNEX_REDE
        paragraphs_kind = isinstance(entry, dict) and entry.get("kind") == ANNEX_PARAGRAPHS
        erase_kind = isinstance(entry, dict) and entry.get("kind") == ERASE
        if erase_kind:
            _check_erase(entry, label)
            key = (entry["sitting"], entry["rede_id"], ERASE)
            if key in seen:
                raise ReviewedUnitsError(f"{label}: {' '.join(key)} is listed twice")
            seen.add(key)
            erased.add((entry["sitting"], entry["rede_id"]))
            by_sitting.setdefault(entry["sitting"], []).append(dict(entry))
            continue
        read_withhold = isinstance(entry, dict) and entry.get("kind") == WITHHOLD and "reads_as" in entry
        turned = read_withhold and TURNS in entry
        keys = (NAME_ENTRY_KEYS if name_kind
                else OPENING_REDE_ENTRY_KEYS if opening and entry["kind"] == "loose_rede"
                else LOOSE_ENTRY_KEYS if loose_kind
                else OWN_WORDS_ENTRY_KEYS if own_words else PAGE_ENTRY_KEYS | ({"item"} & set(entry)) if page_kind else ANNEX_ENTRY_KEYS if annex_kind
                else SECTION_ENTRY_KEYS if section_kind
                else ANNEX_PARAGRAPHS_ENTRY_KEYS if paragraphs_kind
                else WITHHOLD_ENTRY_KEYS | ({TURNS} if turned else set()) if read_withhold else ENTRY_KEYS)
        if not isinstance(entry, dict) or set(entry) != keys:
            raise ReviewedUnitsError(f"{label} must have exactly the keys {', '.join(sorted(keys))}")
        if turned:
            check_turns(entry[TURNS], label)
        for key in keys - {TURNS}:
            if not isinstance(entry[key], str):
                raise ReviewedUnitsError(f"{label}: {key} must be a string")
            if not entry[key].strip() and key not in ("page", "printed", "dip", "begins") and not (key == "redner_id" and entry["kind"] in NAME_KINDS_WITHOUT_SPEAKER):
                raise ReviewedUnitsError(f"{label}: {key} must be a nonempty string")
        if not SITTING_RE.fullmatch(entry["sitting"]):
            raise ReviewedUnitsError(f"{label}: sitting {entry['sitting']!r} is not WP/NR, e.g. 18/2")
        if entry["kind"] == WITHHOLD:
            withheld.add((entry["sitting"], entry["rede_id"]))
        if read_withhold and entry["reads_as"] not in WITHHOLD_READINGS:
            raise ReviewedUnitsError(f"{label}: reads_as {entry['reads_as']!r} is not one of {', '.join(sorted(WITHHOLD_READINGS))}")
        if loose_kind:
            if not LOOSE_REDE_ID_RE.fullmatch(entry["rede_id"]):
                raise ReviewedUnitsError(f"{label}: a {entry['kind']} entry names a marker as M<ordinal> or B<ordinal>, not {entry['rede_id']!r}")
            if entry["attach"] not in LOOSE_ATTACH[entry["kind"]]:
                raise ReviewedUnitsError(f"{label}: {entry['attach']!r} is no place for a {entry['kind']} entry; "
                                         f"its attach must be one of {', '.join(sorted(LOOSE_ATTACH[entry['kind']]))}")
            if opening and entry["attach"] not in ("wrap", "none"):
                raise ReviewedUnitsError(f"{label}: a marker before the first Tagesordnungspunkt has no <rede> beside it; "
                                         f"its attach is wrap or none, not {entry['attach']!r}")
            if "item" in keys and entry["item"] != entry["item"].strip(" :"):
                raise ReviewedUnitsError(f"{label}: item {entry['item']!r} is a label without a colon or outer spaces")
            if "page" in keys and not PAGE_RE.fullmatch(entry["page"]):
                raise ReviewedUnitsError(f"{label}: page {entry['page']!r} is not a page and quadrant, e.g. 28204B")
        elif annex_kind:
            if not ANNEX_REDE_ID_RE.fullmatch(entry["rede_id"]):
                raise ReviewedUnitsError(f"{label}: an annex_rede entry names an annex <rede> or A<block>, not {entry['rede_id']!r}")
            for key in ("name", "label"):
                if entry[key] != entry[key].strip(" :"):
                    raise ReviewedUnitsError(f"{label}: {key} {entry[key]!r} is printed words without a colon or outer spaces")
        elif paragraphs_kind:
            if not ANNEX_HOST_ID_RE.fullmatch(entry["rede_id"]):
                raise ReviewedUnitsError(f"{label}: an annex_paragraphs entry names a source annex <rede>, not {entry['rede_id']!r}")
            for key in ("first", "last", "after"):
                if entry[key] != entry[key].strip():
                    raise ReviewedUnitsError(f"{label}: {key} {entry[key]!r} is printed words without outer spaces")
        elif not REDE_ID_RE.fullmatch(entry["rede_id"]) and not (name_kind and NAME_REDE_ID_RE.fullmatch(entry["rede_id"])):
            raise ReviewedUnitsError(f"{label}: rede_id {entry['rede_id']!r} is not a <rede> id or a split part <id>:<n>")
        if read_withhold and not READ_REDE_ID_RE.fullmatch(entry["rede_id"]):
            raise ReviewedUnitsError(f"{label}: reads_as says what a withheld Rede of a TOP is; {entry['rede_id']!r} names an "
                                     "annex block or a nested, annex or Fragestunde turn, which no reading reaches")
        if entry["kind"] not in KINDS:
            raise ReviewedUnitsError(f"{label}: kind {entry['kind']!r} is not one of {', '.join(sorted(KINDS))}")
        if entry["kind"] in NAME_KINDS_WITHOUT_SPEAKER:
            if entry["redner_id"]:
                raise ReviewedUnitsError(f"{label}: a {entry['kind']} entry binds no speaker; its redner_id must be empty")
        elif not (NAME_REDNER_ID_RE if name_kind or page_kind or section_kind else REDNER_ID_RE).fullmatch(entry["redner_id"]):
            raise ReviewedUnitsError(f"{label}: redner_id {entry['redner_id']!r} is not a Redner-ID, digits only"
                                     + (", or dip:<n>" if name_kind or page_kind or section_kind else ""))
        if own_words and entry["page"] and not PAGE_RE.fullmatch(entry["page"]):
            raise ReviewedUnitsError(f"{label}: page {entry['page']!r} is not a page and quadrant, e.g. 9337A, nor empty")
        if section_kind:
            if entry["item"] != entry["item"].strip(" :"):
                raise ReviewedUnitsError(f"{label}: item {entry['item']!r} is a label without a colon or outer spaces")
            if entry["begins"] != entry["begins"].strip():
                raise ReviewedUnitsError(f"{label}: begins {entry['begins']!r} is printed words without outer spaces")
        if page_kind:
            if not PAGE_RE.fullmatch(entry["page"]) or (entry["page"] == entry["printed"] and "item" not in entry):
                raise ReviewedUnitsError(f"{label}: page {entry['page']!r} is not a page and quadrant other than the printed one, e.g. 11696A "
                                         "(only an entry with an item, which moves the Rede, may repeat the printed one)")
            if entry["source"] not in PAGE_SOURCES:
                raise ReviewedUnitsError(f"{label}: source {entry['source']!r} is not one of {', '.join(sorted(PAGE_SOURCES))}")
            if not DIP_PAGES_RE.fullmatch(entry["dip"]) or (entry["source"] == "dip" and entry["page"] not in entry["dip"].split(", ")):
                raise ReviewedUnitsError(f"{label}: dip {entry['dip']!r} is not DIP's places, e.g. 11695D or 11648B, 11699B, "
                                         "the entry's page among them where DIP is its source")
            if "item" in entry and not WHOLE_REDE_ID_RE.fullmatch(entry["rede_id"]):
                raise ReviewedUnitsError(f"{label}: an entry with an item moves a whole source <rede>, not the split part {entry['rede_id']!r}")
        if entry["kind"] in PRESIDIUM_KINDS and not WHOLE_REDE_ID_RE.fullmatch(entry["rede_id"]):
            raise ReviewedUnitsError(f"{label}: a {entry['kind']} entry names a whole source <rede>, not the split part {entry['rede_id']!r}")
        if name_kind and not NAME_REDE_ID_RE.fullmatch(entry["rede_id"]):
            raise ReviewedUnitsError(f"{label}: a {entry['kind']} entry names a whole source <rede> or N<ordinal>, not {entry['rede_id']!r}")
        if name_kind and entry["name"] != entry["name"].strip(" :"):
            raise ReviewedUnitsError(f"{label}: name {entry['name']!r} is the printed tag without its colon or outer spaces")
        nested_kind = entry["kind"] == NESTED_REDE
        if nested_kind and ":" not in entry["rede_id"]:
            raise ReviewedUnitsError(f"{label}: a {entry['kind']} entry names a part <id>:<marker>, not {entry['rede_id']!r}")
        # One source <rede> can hold several speakers printed as <name>, and
        # carry a reviewed kind or a withhold entry of its own besides. A loose
        # marker's entry says where it goes; what the Rede it opens is, or that
        # it is withheld, is a second entry under the same key.
        # A zu-Protokoll place can hold several written Reden, one per label.
        key = ((entry["sitting"], entry["rede_id"], entry["name"]) if name_kind
               else (entry["sitting"], entry["rede_id"], "loose marker") if loose_kind
               else (entry["sitting"], entry["rede_id"], entry["kind"]) if page_kind or section_kind or nested_kind
               else (entry["sitting"], entry["rede_id"], "annex", entry["label"]) if annex_kind
               else (entry["sitting"], entry["rede_id"], entry["kind"], entry["first"]) if paragraphs_kind
               else (entry["sitting"], entry["rede_id"]))
        if key in seen:
            raise ReviewedUnitsError(f"{label}: {' '.join(key)} is listed twice")
        seen.add(key)
        by_sitting.setdefault(entry["sitting"], []).append(dict(entry))
    both = sorted(erased & withheld)
    if both:
        raise ReviewedUnitsError(f"{where}: {' '.join(both[0])} has both erase and withhold entries; "
                                 + ERASE_WITHHOLD_CONFLICT)
    return by_sitting


def _check_erase(entry: dict[str, Any], label: str) -> None:
    """The per-kind rules of an ``erase`` entry: ``redner_id`` may be empty,
    ``text_sha256`` stands exactly on a position-built key, and ``reason`` is the
    fixed formula."""
    rede_id = entry.get("rede_id")
    positional = isinstance(rede_id, str) and is_positional_key(rede_id)
    keys = ERASE_POSITIONAL_ENTRY_KEYS if positional else ENTRY_KEYS
    read = "reads_as" in entry
    if read:
        keys = keys | {"reads_as"} | ({TURNS} if TURNS in entry else set())
    if set(entry) != keys:
        extra = (" (a position-built key carries text_sha256, a <rede> id does not)"
                 if set(entry) ^ keys == {"text_sha256"} else "")
        raise ReviewedUnitsError(f"{label} must have exactly the keys {', '.join(sorted(keys))}{extra}")
    if TURNS in keys:
        check_turns(entry[TURNS], label)
    for key in keys - {TURNS}:
        if not isinstance(entry[key], str):
            raise ReviewedUnitsError(f"{label}: {key} must be a string")
    if not SITTING_RE.fullmatch(entry["sitting"]):
        raise ReviewedUnitsError(f"{label}: sitting {entry['sitting']!r} is not WP/NR, e.g. 18/2")
    if not ERASE_REDE_ID_RE.fullmatch(rede_id):
        raise ReviewedUnitsError(f"{label}: rede_id {rede_id!r} is no parser key: a <rede> id, <id>:<n>, "
                                 "nested:<rede>:<marker>, annex:<block>:<place>, fragestunde:<TOP index>:<sequence> or N<n>")
    if not ERASE_REDNER_ID_RE.fullmatch(entry["redner_id"]):
        raise ReviewedUnitsError(f"{label}: redner_id {entry['redner_id']!r} is not a Redner-ID, dip:<n>, "
                                 "or empty for a unit without identity")
    if read and entry["reads_as"] not in WITHHOLD_READINGS:
        raise ReviewedUnitsError(f"{label}: reads_as {entry['reads_as']!r} is not one of {', '.join(sorted(WITHHOLD_READINGS))}")
    if read and not READ_REDE_ID_RE.fullmatch(rede_id):
        raise ReviewedUnitsError(f"{label}: reads_as says what a withheld Rede of a TOP is, as a withhold entry's does; "
                                 f"{rede_id!r} names a nested, annex or Fragestunde turn, which no reading reaches")
    if positional and not TEXT_SHA256_RE.fullmatch(entry["text_sha256"]):
        raise ReviewedUnitsError(f"{label}: text_sha256 {entry['text_sha256']!r} is not 16 lower-case hex digits")
    if not ERASE_REASON_RE.fullmatch(entry["reason"]):
        raise ReviewedUnitsError(f"{label}: an erase entry's reason must read exactly "
                                 "\"Lösch- oder Widerspruchsverlangen nach DSGVO, Az. <JJJJ>-<NNN>\" and name no one")


def load(path: Path = PATH) -> dict[str, list[dict[str, str]]]:
    """Every entry, by sitting. Read and checked once per process; callers that
    must stop before any sitting is touched call this at startup."""
    path = Path(path)
    if path not in _cache:
        def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            # The last of two equal keys would silently win (a marker written twice in turns).
            seen: set[str] = set()
            for key, _value in pairs:
                if key in seen:
                    raise ReviewedUnitsError(f"{path.name}: the key {key!r} appears twice in one object")
                seen.add(key)
            return dict(pairs)

        try:
            data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)
        except FileNotFoundError as exc:
            # The file is checked in. Read as empty, a deleted or renamed list
            # would release every reviewed Rede on the next repersist (P3c).
            raise ReviewedUnitsError(
                f"{path} is missing; it is checked in, restore it (git checkout -- scripts/reviewed_units.json)"
            ) from exc
        except (OSError, ValueError, RecursionError) as exc:
            raise ReviewedUnitsError(f"{path} cannot be read ({exc})") from exc
        _cache[path] = _check(data, path)
    return _cache[path]


def use(entries: list[dict[str, str]] | None) -> None:
    """Make ``entries`` the list ``for_sitting`` reads by default, checked like
    the file; ``None`` goes back to the shipped file. For tests: synthetic XML
    reuses real sitting numbers the shipped list names."""
    global _in_use
    _in_use = None if entries is None else _check({"entries": entries}, Path("reviewed units in use"))


def for_sitting(sitting: str, path: Path = PATH) -> list[dict[str, str]]:
    """The entries of one sitting (``WP/NR``), in file order."""
    entries = _in_use if _in_use is not None and Path(path) == PATH else load(path)
    return [dict(entry) for entry in entries.get(sitting, [])]


def digest(entries: list[dict[str, str]]) -> str:
    """The SHA-256 of a sitting's entries as canonical JSON, order-independent;
    an empty list has a digest too. The store keeps it per protocol so an edit
    of the list forces a replay of exactly the sittings it touches."""
    def dump(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    # The whole entry breaks ties (two entries of one host), so file order never
    # matters; the leading keys keep the digests of entries that never tie.
    canonical = sorted((dict(sorted(entry.items())) for entry in entries),
                       key=lambda e: (e["rede_id"], e["kind"], e.get("name", ""), dump(e)))
    return hashlib.sha256(dump(canonical).encode("utf-8")).hexdigest()


def sitting_digest(sitting: str, path: Path = PATH) -> str:
    return digest(for_sitting(sitting, path))
