"""Reden and Beiträge: which ones count, for which side, and how many.

The parser sorts what a Protokoll prints into Reden and Beiträge (CONTEXT.md,
ADR 0001, ADR 0002): ``xml_speakers`` and ``xml_contributions`` of a report, the
tables ``speeches`` and ``contributions`` of the store. A page, a Kennzahl and a
published recipe read the Reden here, so they cannot count
by different rules. A report's own ``xml_speech_count`` is a copy of the length
of its list and is never a figure.

``stored`` and ``beitraege`` read the store, ``in_report`` one agenda item of a
report, or of a stored Sitzung in that shape (``stored_report``); ``tally`` counts
either. A query starts from
``REDEN_SQL`` or ``BEITRAEGE_SQL`` and groups by ``GROUP_SQL``. What still
counts beside this module stands in TODOS.md, "One module that counts Reden and
Beiträge".
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Protocol

import derive
import person_registry as registry
from stable_ids import source_index, speech_occurrence_id, speech_rede_id

#: The Reden that count, as ``s``: what every query over them reads from.
REDEN_SQL = "speeches s"

#: The Beiträge that count, as ``c``.
BEITRAEGE_SQL = "contributions c"

#: The side a Rede counts for (``group``), given ``REDEN_SQL`` and the party of
#: the speaker's record as ``pa``: its Sprechrolle, else the Zusammenschluss the
#: Protokoll names, else that party. NULL where there is none.
GROUP_SQL = (
    "CASE s.sprechrolle WHEN 'bundesregierung' THEN 'Bundesregierung' WHEN 'bundesrat' THEN 'Bundesrat'\n"
    "                            WHEN 'weitere' THEN 'weitere Sprechrolle'\n"
    "                            ELSE COALESCE(NULLIF(s.fraktion, ''), pa.name) END"
)

#: What a Rede counts for when neither the Protokoll nor the record names a side.
NO_GROUP = "Unbekannt"


def group(speaker: Mapping[str, Any] | None, protocol: Mapping[str, Any] | None = None) -> str:
    """The side a Rede of ``speaker`` counts for, from the raw fields and the
    Sitzung, as persisting derives it. A Rede in a Sprechrolle counts for its
    side, never for a Fraktion; a string that names no Zusammenschluss (a merged
    record) is ``NO_GROUP``."""
    side = derive.sprechrolle(speaker, strict=False)
    if side:
        return derive.SPRECHROLLE_LABELS[side]
    return derive.speech_zusammenschluss(speaker, protocol) or NO_GROUP


# --- Counting ------------------------------------------------------------------


class Counted(Protocol):
    @property
    def group(self) -> str: ...
    @property
    def char_count(self) -> int: ...


@dataclass(frozen=True)
class Tally:
    """How many Reden, how many Zeichen, and the Reden of each side in the order
    the sides first speak."""

    count: int
    chars: int
    groups: Counter[str]


def tally(reden: Iterable[Counted]) -> Tally:
    rows = list(reden)
    return Tally(len(rows), sum(row.char_count for row in rows), Counter(row.group for row in rows))


# --- The store -------------------------------------------------------------------


@dataclass(frozen=True)
class Rede:
    """One Rede of the store. ``speaker_name`` and ``speaker_role`` (the office) are
    those the parser reads for this Rede; ``name`` is that of the speaker's record, which
    can differ."""

    id: str
    protocol_id: str
    document_number: str
    date: str | None
    agenda_item_id: str
    item_index: int
    top_id: str | None
    heading: str | None
    rede_id: str
    #: Its place among the ``<rede>`` elements of the item, a withheld one counted.
    sequence: int
    mp_id: str | None
    person_id: str | None
    name: str | None
    speaker_name: str | None
    speaker_role: str | None
    group: str
    fraktion: str | None
    sprechrolle: str | None
    page: int | None
    page_quadrant: str | None
    char_count: int
    snippet: str | None


@dataclass(frozen=True)
class Beitrag:
    """One Beitrag of the store. ``agenda_item_id`` and ``item_index`` are None for
    one outside every Tagesordnungspunkt, ``mp_id`` for a name the Protokoll gives
    without a person."""

    id: str
    protocol_id: str
    document_number: str
    date: str | None
    agenda_item_id: str | None
    item_index: int | None
    kind: str
    rede_id: str | None
    #: The Rede or Beitrag it was made in or answers.
    parent_rede_id: str | None
    sequence: int
    mp_id: str | None
    speaker_name: str | None
    speaker_role: str | None
    fraktion: str | None
    sprechrolle: str | None
    page: int | None
    char_count: int


def stored(conn: sqlite3.Connection, protocol_id: str | None = None) -> list[Rede]:
    """Every Rede of the store, or of one Sitzung, sitting by sitting in the order of the sitting."""
    return [Rede(*row) for row in conn.execute(
        "SELECT s.id, s.protocol_id, p.document_number, p.date, s.agenda_item_id, ai.item_index, ai.top_id, ai.heading, s.rede_id, s.sequence, "
        f"s.mp_id, m.person_id, m.display_name, s.speaker_name, s.speaker_role, COALESCE({GROUP_SQL}, '{NO_GROUP}'), s.fraktion, s.sprechrolle, "
        f"s.page, s.page_quadrant, s.char_count, s.snippet FROM {REDEN_SQL} "
        "JOIN protocols p ON p.id = s.protocol_id JOIN agenda_items ai ON ai.id = s.agenda_item_id "
        "LEFT JOIN mps m ON m.id = s.mp_id LEFT JOIN parties pa ON pa.id = m.party_id "
        f"{_of_sitting('s', protocol_id)}ORDER BY s.protocol_id, ai.item_index, s.sequence", _bound(protocol_id))]


def beitraege(conn: sqlite3.Connection, protocol_id: str | None = None) -> list[Beitrag]:
    """Every Beitrag of the store, or of one Sitzung, sitting by sitting in the order of the sitting,
    those outside every Tagesordnungspunkt first."""
    return [Beitrag(*row) for row in conn.execute(
        "SELECT c.id, c.protocol_id, p.document_number, p.date, c.agenda_item_id, ai.item_index, c.kind, c.rede_id, c.parent_rede_id, c.sequence, "
        f"c.mp_id, c.speaker_name, c.speaker_role, c.fraktion, c.sprechrolle, c.page, c.char_count FROM {BEITRAEGE_SQL} "
        "JOIN protocols p ON p.id = c.protocol_id LEFT JOIN agenda_items ai ON ai.id = c.agenda_item_id "
        f"{_of_sitting('c', protocol_id)}ORDER BY c.protocol_id, ai.item_index, c.sequence, c.id", _bound(protocol_id))]


def wording(conn: sqlite3.Connection, protocol_id: str) -> dict[str, str | None]:
    """Id -> text of every Rede and Beitrag of one Sitzung, a line per printed paragraph."""
    return dict(conn.execute(
        f"SELECT s.id, s.text FROM {REDEN_SQL} WHERE s.protocol_id = ? "
        f"UNION ALL SELECT c.id, c.text FROM {BEITRAEGE_SQL} WHERE c.protocol_id = ?",
        (protocol_id, protocol_id)))


def _of_sitting(alias: str, protocol_id: str | None) -> str:
    return "" if protocol_id is None else f"WHERE {alias}.protocol_id = ? "


def _bound(protocol_id: str | None) -> tuple[str, ...]:
    return () if protocol_id is None else (protocol_id,)


# --- A report -------------------------------------------------------------------


@dataclass(frozen=True)
class ReportRede:
    """One Rede of a parsed report, under the ids and the speaker it is stored with."""

    #: The parser's record.
    record: Mapping[str, Any]
    protocol: Mapping[str, Any]
    item_index: Any
    position: int

    @property
    def sequence(self) -> int:
        """Its place among the ``<rede>`` elements of the item (D3, ADR 0005), which
        a withheld or procedural neighbour leaves in place. Every report of speech
        rule 8 carries it; a hand-built one may lack it."""
        return int(self.record.get("sequence") or self.position)

    @property
    def rede_id(self) -> str:
        return speech_rede_id(self.protocol.get("id"), source_index(self.item_index), self.sequence, self.record.get("rede_id"))

    @property
    def id(self) -> str:
        return speech_occurrence_id(self.protocol.get("id"), self.rede_id)

    @property
    def speaker(self) -> dict[str, Any]:
        """The speaker as reviewed: an occurrence of a Redner-ID two persons share
        names the one who spoke. A copy; the record keeps what the source prints."""
        return registry.corrected_speaker(self.record.get("speaker") or {}, self.protocol.get("id"), self.rede_id)

    @property
    def group(self) -> str:
        """As the store counts it where the record comes from there (``stored_report``)."""
        return self.record.get("group") or group(self.record.get("speaker"), self.protocol)

    @property
    def char_count(self) -> int:
        return int(self.record.get("char_count", 0))


def in_report(item: Mapping[str, Any], protocol: Mapping[str, Any] | None) -> list[ReportRede]:
    """The Reden of one agenda item of a report, in the order printed."""
    return [ReportRede(record, protocol or {}, item.get("index"), position)
            for position, record in enumerate(item.get("xml_speakers") or [], start=1)]
