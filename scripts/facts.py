#!/usr/bin/env python3
"""Fakt der Woche: the facts rule over the live store.

The metric registry, the rule as pure functions, the persistence engine
(``compute_and_store``) the build calls before the Daten export, and a
read-only replay that writes sample SVG cards. This module renders no pages:
it writes the rows ``scripts/features/facts.py`` (T6) will read.

The rule (plan D5/D10/D12/D20/D21/D24,
~/.gstack/projects/LucaAlv-poliwatch/fakt-der-woche-plan.md):

* A period is an ISO sitting week (``period_kind`` "week", ``period_key``
  "2026-W37"); its Wahlperiode comes from the protocols' ``document_number``
  prefix ("21/94" -> 21). D24 reserves "month" for T11; only weeks are built.
* Each metric yields at most one observation per period -- the period's max or
  min over its candidate rows, or their count for a counting metric -- and only
  when the period is complete for the metric's coverage domain (votes: every
  sitting's vote acquisition is ``complete`` and stamped; speeches: every
  sitting's XML was parsed). Every sitting DIP lists for the period must be
  there: periods are judged against the DIP catalog, not against the store, so
  a sitting whose dossier failed or was never built makes its period
  incomplete. Incomplete periods yield no observation and never enter anyone's
  history.
* The percentile is the share of *prior* observations the value strictly beats
  in the metric's direction (max: greater, min: smaller). Prior means strictly
  before the period, so later periods never change an earlier row.
* The baseline is the same Wahlperiode when it holds at least
  ``min_history_weeks`` (8) prior observations, else all coverage; fewer than 8
  in all coverage makes the period ineligible ("noch nicht vergleichbar").
* A fact is **publishable** when it is eligible and its percentile reaches
  ``PUBLICATION_FLOOR`` (0,50): more unusual than half its comparison
  population (D20). Every publishable fact is posted, no cap (D21); ``rank``
  orders the period's publishable rows by percentile desc, then ``tie_rank``
  asc. A period with no publishable fact gets no card.

Replay: ``python3 scripts/facts.py --replay 30 --cards DIR [--store PATH]``.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import hashlib
import json
import math
import re
import sqlite3
import statistics
import sys
import textwrap
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, MutableMapping, NamedTuple, Sequence
from xml.sax.saxutils import escape

import derive
import protocol_cut
import speech_kinds
import sqlite_open
import validate_dip_protocol
from stable_ids import SYNTHETIC_REDE_ID_SEPARATOR, document_sort_key, parse_wahlperiode, protocol_key, stable_key
from persist_store import require_current_schema, require_current_speech_rules
from render_html import agenda_topic, format_int, speaker_party
from weekly import iso_week_key


class FactsError(RuntimeError):
    """A protocol or metric the rule cannot process (build-aborting)."""


MIN_HISTORY_WEEKS = 8
# D24A/T11: the two monthly metrics' history floor. Registry entries for a
# monthly metric hold this under the same "min_history_weeks" key a weekly
# metric does -- compute()/baseline() read the key generically off whichever
# metric they are given, so a second key would only rename the same number.
MIN_HISTORY_MONTHS = 6
# D20: a fact is posted only when it is more unusual than half its comparison
# population. Measured on the A0 replay (30 weeks): 50 keeps 20 weeks, 25 keeps
# 25, 75 keeps 12. The human rejected the two 0 % cards outright.
PUBLICATION_FLOOR = 0.50
DEFAULT_STORE = Path(".context/site") / sqlite_open.STORE_RELATIVE

# A metric may not be read without its caveat, so the registry carries it and
# validate_registry() refuses to run without one. D27 named the first two; the
# two vote metrics were added on 2026-09-22 after the replay measured an
# opportunity-count effect on both of them (see their caveat text).
REQUIRED_CAVEATS = (
    "knappste-abstimmung",
    "meiste-abweichler",
    "erste-reden",
)

# Why a period has no card for a metric, in the order the engine decides it.
# Stored in ``facts.withheld`` (NULL when the fact is posted) so the archive
# can say which of them applies instead of lumping everything into "kein Fakt".
WITHHELD_NO_OBSERVATION = "no_observation"
WITHHELD_NOT_COMPARABLE = "not_comparable"
WITHHELD_BELOW_MIN_VALUE = "below_min_value"
WITHHELD_NO_TOPIC = "no_topic"
WITHHELD_BELOW_FLOOR = "below_floor"

# The XML prints one block per part of an interrupted and resumed agenda item.
# item_parts names for each block (agenda_items.id) the first block of its item.
# This is derive.resumed_parts in SQL, because a metric's ``sql`` must run as it
# stands on the release; a test holds the two together. Goes behind WITH RECURSIVE.
ITEM_PARTS_CTE = (
    "blocks AS (\n"
    "  SELECT id, COALESCE(top_id, '') AS label,\n"
    "         COALESCE(heading, '') = '' OR heading GLOB '*(Fortsetzung der Aussprache)' AS continues,\n"
    "         LAG(id) OVER (PARTITION BY protocol_id, top_id ORDER BY item_index) AS previous_id,\n"
    "         FIRST_VALUE(id) OVER (PARTITION BY protocol_id, top_id, heading ORDER BY item_index) AS first_id\n"
    "  FROM agenda_items\n"
    "),\n"
    "earlier_parts AS MATERIALIZED (\n"
    "  SELECT id, CASE WHEN label = '' THEN NULL WHEN continues THEN previous_id ELSE NULLIF(first_id, id) END AS earlier_id\n"
    "  FROM blocks\n"
    "),\n"
    "item_parts AS (\n"
    "  SELECT id AS part_id, id AS item_id FROM earlier_parts WHERE earlier_id IS NULL\n"
    "  UNION ALL\n"
    "  SELECT ep.id, ip.item_id FROM item_parts ip JOIN earlier_parts ep ON ep.earlier_id = ip.part_id\n"
    ")"
)

# The lead proceeding of an agenda item: a Gesetzgebung position first, then the
# lowest proceeding_positions.id, among all positions stored under the item
# (agenda_item_positions). A simplified form of topic_identity's rule (it
# reads no ``mitberaten`` twins and has no equal_weight case; TODOS.md, "One
# rule for a Tagesordnungspunkt's Thema"), so the two can name different Themen. Shared
# verbatim by the two metrics that name a topic; each metric's ``sql`` stays a
# complete, runnable statement because it is what the week page shows.
_RANKED_POSITIONS_CTE = (
    "ranked_positions AS (\n"
    "  SELECT link.agenda_item_id AS agenda_item_id, pp.title AS title,\n"
    "         (CASE WHEN pp.proceeding_type = 'Gesetzgebung' THEN 0 ELSE 1 END) * 100000000000\n"
    "           + CAST(pp.id AS INTEGER) AS ord\n"
    "  FROM agenda_item_positions link JOIN proceeding_positions pp ON pp.id = link.proceeding_position_id\n"
    "  WHERE TRIM(COALESCE(pp.title, '')) <> ''\n"
    ")"
)
LEAD_POSITION_CTE = (
    "WITH " + _RANKED_POSITIONS_CTE + ",\n"
    "lead_position AS (\n"
    "  SELECT agenda_item_id, title, MIN(ord) AS ord FROM ranked_positions GROUP BY agenda_item_id\n"
    ")\n"
)

# The same over the positions of all parts of an item (item_id, its first part).
ITEM_LEAD_POSITION_CTE = (
    "WITH RECURSIVE " + ITEM_PARTS_CTE + ",\n" + _RANKED_POSITIONS_CTE + ",\n"
    "lead_position AS (\n"
    "  SELECT ip.item_id, rp.title, MIN(rp.ord) AS ord\n"
    "  FROM ranked_positions rp JOIN item_parts ip ON ip.part_id = rp.agenda_item_id GROUP BY ip.item_id\n"
    ")\n"
)

# The agenda items that debate exactly one Vorgang, and that Vorgang
# (proceedings.id) -- meistdiskutierter-vorgang credits a Rede only through
# these. A Rede addresses its Tagesordnungspunkt (CONTEXT.md, Vorgang): under a
# verbundene Beratung of several Vorgänge no single one of them was debated,
# so such an item counts for none. The Vorgang set is derive.agenda_procedures'
# set (each position's Vorgang plus its ``mitberaten`` twins, by id), where an
# Entschließungsantrag, an unselbständige Vorlage (§ 75 Abs. 2 GOBT), counts
# only when nothing else is there: derive.debated_vorgang is the same rule over a
# report's own list, which still holds the positions vote_links.item_positions drops
# and passes over those of paper_links.
# The parts of a resumed item are one item (item_id, its first part), with the
# Vorgänge of all of them.
SINGLE_VORGANG_CTE = (
    "WITH RECURSIVE " + ITEM_PARTS_CTE + ",\n"
    "item_vorgaenge AS (\n"
    "  SELECT ip.item_id, pp.proceeding_id AS vorgang_id,\n"
    "         pp.title AS title, pp.proceeding_type AS proceeding_type\n"
    "  FROM agenda_item_positions link JOIN proceeding_positions pp ON pp.id = link.proceeding_position_id\n"
    "       JOIN item_parts ip ON ip.part_id = link.agenda_item_id\n"
    "  WHERE pp.proceeding_id IS NOT NULL\n"
    "  UNION\n"
    "  SELECT ip.item_id, CAST(json_extract(twin.value, '$.id') AS TEXT),\n"
    "         json_extract(twin.value, '$.titel'), json_extract(twin.value, '$.vorgangstyp')\n"
    "  FROM agenda_item_positions link JOIN proceeding_positions pp ON pp.id = link.proceeding_position_id\n"
    "       JOIN item_parts ip ON ip.part_id = link.agenda_item_id,\n"
    "       json_each(pp.mitberaten_json) twin\n"
    "  WHERE TRIM(COALESCE(CAST(json_extract(twin.value, '$.id') AS TEXT), '')) <> ''\n"
    "),\n"
    "item_counts AS (\n"
    "  SELECT item_id,\n"
    f"         COUNT(DISTINCT CASE WHEN COALESCE(proceeding_type, '') <> '{derive.ENTSCHLIESSUNGSANTRAG}' THEN vorgang_id END) AS main_n,\n"
    f"         MIN(CASE WHEN COALESCE(proceeding_type, '') <> '{derive.ENTSCHLIESSUNGSANTRAG}' THEN vorgang_id END) AS main_id,\n"
    "         COUNT(DISTINCT vorgang_id) AS all_n, MIN(vorgang_id) AS any_id\n"
    "  FROM item_vorgaenge GROUP BY item_id\n"
    "),\n"
    "single_ids AS (\n"
    "  SELECT item_id, CASE WHEN main_n = 1 THEN main_id ELSE any_id END AS proceeding_id\n"
    "  FROM item_counts WHERE main_n = 1 OR (main_n = 0 AND all_n = 1)\n"
    "),\n"
    # Title and type come from the position or the twin itself: a twin has no
    # proceedings row (persist stores a position's own Vorgang only).
    "single_vorgang AS (\n"
    "  SELECT si.item_id, si.proceeding_id,\n"
    "         MIN(NULLIF(TRIM(iv.title), '')) AS title, MIN(iv.proceeding_type) AS proceeding_type\n"
    "  FROM single_ids si\n"
    "  JOIN item_vorgaenge iv ON iv.item_id = si.item_id AND iv.vorgang_id = si.proceeding_id\n"
    "  GROUP BY si.item_id, si.proceeding_id\n"
    ")\n"
)

# "09:00" and "9:00" both occur in xml_header_json; a sitting that runs past
# midnight ends before it starts (13 of 290 protocols on 2026-09-19), so the
# difference wraps through +1440 minutes.
def _minutes_of(expression: str) -> str:
    return (
        f"CAST(substr({expression}, 1, instr({expression}, ':') - 1) AS INTEGER) * 60\n"
        f"           + CAST(substr({expression}, instr({expression}, ':') + 1) AS INTEGER)"
    )


def _clock(expression: str) -> str:
    """A sitting time as "H:MM": 19 WP 19 heads print "13.00", "2.09" or
    "13.00 Uhr" (sitting_clock is the same rule in Python)."""
    return f"REPLACE(REPLACE(TRIM({expression}), ' Uhr', ''), '.', ':')"


def _is_clock(expression: str) -> str:
    return f"({expression} GLOB '[0-9]:[0-5][0-9]' OR {expression} GLOB '[0-9][0-9]:[0-5][0-9]')"


SITZUNG_START_SQL = _clock("json_extract(p.xml_header_json, '$.sitzung_start')")
#: The end the printed PDF gives where scripts/reviewed_end_times.json corrects
#: the XML head (D2), else the head's.
SITZUNG_END_SQL = _clock("COALESCE(p.sitting_end_corrected, json_extract(p.xml_header_json, '$.sitzung_end'))")
_SITZUNG_START = SITZUNG_START_SQL
_SITZUNG_END = SITZUNG_END_SQL
#: The ``withheld_units.would_be`` values ``erste-reden`` counts as an earlier
#: Rede of the unit's speaker (v5): a would-be Rede, and a unit not yet reviewed
#: (ADR 0004), which may be one. Every other ``validate_dip_protocol.WOULD_BE_VALUES``
#: member is no first Rede: a Beitrag, a Rede zu Protokoll, a procedural unit and
#: the rest of another Rede (``own_words``).
#: tests/test_facts.py::test_a_withheld_unit_counts_as_a_first_rede_only_as_a_rede_or_undecided
#: places each value on one side.
ERSTE_REDEN_WITHHELD: tuple[str, ...] = validate_dip_protocol.WOULD_BE_REDE
_ERSTE_REDEN_WITHHELD_SQL = ", ".join(f"'{value}'" for value in ERSTE_REDEN_WITHHELD)

#: 0 for a sitting number of the form WP/number, else 1 (sorted after them).
_MALFORMED_NUMBER = (
    "CASE WHEN p.document_number GLOB '[0-9]*/[0-9]*' AND p.document_number NOT GLOB '*[^0-9/]*' "
    "AND p.document_number NOT GLOB '*/*/*' THEN 0 ELSE 1 END"
)

# The registry mirrors RECIPES (build_site.py). ``sql`` lists every
# candidate row with the protocol it belongs to; ``compute`` groups the rows
# into periods and applies ``direction`` (or ``aggregation`` "count", which
# observes how many rows the period has). ``coverage`` names the completeness
# domain a period must be complete for; ``depends_on`` the build component that
# must exist for the metric to run at all; ``receipt`` the fact_sources shape.
#
# The metrics over speeches are at version 2 since A1 (2026-09-30): ``speeches``
# holds Reden only, so Kurzinterventionen, Erwiderungen and the Fragen and
# Antworten of a Befragung no longer count as Reden and their inputs changed.
# The three that read an item's DIP positions went up once more on 2026-12-23:
# a position listed under several items had been stored under the last one only.
REGISTRY: tuple[dict[str, Any], ...] = (
    {
        "id": "knappste-abstimmung",
        "version": 1,
        "title": "Die knappste Abstimmung der Woche",
        "unit": "Anteil der Stimmendifferenz an Ja+Nein",
        "direction": "min",
        "aggregation": "extreme",
        "sql": (
            "SELECT v.id, v.title, v.date, v.yes_count, v.no_count, v.detail_url,\n"
            "       ABS(v.yes_count - v.no_count) * 1.0 / (v.yes_count + v.no_count) AS value,\n"
            "       v.yes_count + v.no_count AS denominator,\n"
            "       p.id AS protocol_id,\n"
            "       p.document_number AS document_number,\n"
            "       p.date AS protocol_date\n"
            "FROM votes v\n"
            "LEFT JOIN protocols p ON p.id = COALESCE((SELECT id FROM protocols WHERE id=v.protocol_id), (\n"
            "  SELECT ai.protocol_id FROM agenda_item_votes aiv JOIN agenda_items ai ON ai.id=aiv.agenda_item_id\n"
            "  WHERE aiv.vote_id=v.id ORDER BY ai.protocol_id, ai.id LIMIT 1))\n"
            "WHERE v.yes_count + v.no_count > 0\n"
            "GROUP BY v.id"
        ),
        "min_history_weeks": MIN_HISTORY_WEEKS,
        "tie_rank": 1,
        "depends_on": "votes",
        "coverage": "votes",
        "receipt": "vote",
        "min_value": None,
        "requires_topic": False,
        "caveat": (
            "Verglichen werden nur die namentlichen Abstimmungen. Je mehr eine Woche davon "
            "hat, desto knapper fällt die knappste im Schnitt aus, ein hoher Prozentwert "
            "sagt also auch etwas über die Zahl der Abstimmungen."
        ),
    },
    {
        "id": "meiste-abweichler",
        "version": 2,
        "title": "Die meisten Abweichler der Woche",
        "unit": "Abgeordnete, die anders stimmten als die Mehrheit ihrer Fraktion oder Gruppe",
        "direction": "max",
        "aggregation": "extreme",
        # An Abweichung votes Ja where the Mehrheitsvotum of the MdB's
        # Zusammenschluss is Nein, or Nein where it is Ja (CONTEXT.md).
        # Enthaltung and Abwesenheit are not a counter-vote and do not count
        # (the Suizidhilfe vote reads 179 this way, 202 with Enthaltungen), and
        # neither does a Zusammenschluss without a Mehrheitsvotum (a tie, or
        # nobody voted). Fraktionslose MdBs belong to no Zusammenschluss and
        # cannot make an Abweichung (151 of their votes would otherwise count).
        # The value is the persisted votes.abweichler_count
        # (derive.vote_abweichler_count), the count the vote panel and the
        # archive show: NULL, and so no candidate, where a group's member list
        # does not add up to its counts. Version 2 since it replaced an SQL
        # count that also counted the members of such a group.
        "sql": (
            "SELECT v.id, v.title, v.date, v.detail_url,\n"
            "       v.abweichler_count AS value,\n"
            "       (SELECT COUNT(*) FROM vote_members vm3\n"
            "         WHERE vm3.vote_id = v.id AND vm3.vote IN ('yes', 'no')) AS denominator,\n"
            "       p.id AS protocol_id,\n"
            "       p.document_number AS document_number,\n"
            "       p.date AS protocol_date\n"
            "FROM votes v\n"
            "LEFT JOIN protocols p ON p.id = COALESCE((SELECT id FROM protocols WHERE id=v.protocol_id), (\n"
            "  SELECT ai.protocol_id FROM agenda_item_votes aiv JOIN agenda_items ai ON ai.id=aiv.agenda_item_id\n"
            "  WHERE aiv.vote_id=v.id ORDER BY ai.protocol_id, ai.id LIMIT 1))\n"
            "GROUP BY v.id"
        ),
        "min_history_weeks": MIN_HISTORY_WEEKS,
        "tie_rank": 2,
        "depends_on": "votes",
        "coverage": "votes",
        "receipt": "vote",
        # The metric is zero-inflated: 21 of the 66 observed weeks read 0, so a
        # single Abweichlerin already beats two thirds of them. Two of the 19
        # cards this metric would post read "1 Abgeordnete", which is an
        # anecdote, not a fact; a floor of three drops exactly those two and
        # keeps the other 17 (values 3 to 179).
        "min_value": 3,
        "requires_topic": False,
        "caveat": (
            "Bei Gewissensfragen stimmen Fraktionen oft frei ab. Gezählt wird, wer anders "
            "stimmt als die Mehrheit der eigenen Fraktion oder Gruppe; Enthaltungen und "
            "Abwesenheit zählen nicht, fraktionslose Abgeordnete bleiben außen vor. Je mehr "
            "namentliche Abstimmungen eine Woche hat, desto mehr Abweichungen sind zu "
            "erwarten."
        ),
    },
    {
        "id": "laengste-debatte",
        # Version 4 (2026-12-26): an interrupted and resumed Tagesordnungspunkt
        # is one debate with the Reden of all its parts; v3 took each part alone.
        "version": 4,
        "title": "Die längste Debatte der Woche",
        "unit": "Zeichen",
        "direction": "max",
        "aggregation": "extreme",
        "sql": (
            ITEM_LEAD_POSITION_CTE
            # MIN(item_index) makes SQLite take the receipt (id and page) from the first part with a Rede.
            + "SELECT ai.id, item.heading, MIN(ai.item_index) AS first_item_index, ai.page_start AS page,\n"
            "       ai.page_start_quadrant AS page_quadrant,\n"
            "       SUM(s.char_count) AS value, COUNT(*) AS denominator,\n"
            "       lp.title AS proceeding_title,\n"
            "       p.id AS protocol_id, p.document_number, p.pdf_url\n"
            "FROM item_parts ip\n"
            "JOIN agenda_items ai ON ai.id = ip.part_id\n"
            "JOIN agenda_items item ON item.id = ip.item_id\n"
            "JOIN speeches s ON s.agenda_item_id = ai.id\n"
            "JOIN protocols p ON p.id = ai.protocol_id\n"
            "LEFT JOIN lead_position lp ON lp.item_id = ip.item_id\n"
            "GROUP BY ip.item_id\n"
            "HAVING SUM(s.char_count) > 0"
        ),
        "min_history_weeks": MIN_HISTORY_WEEKS,
        "tie_rank": 3,
        "depends_on": None,
        "coverage": "speeches",
        "receipt": "agenda_item",
        "min_value": None,
        # The topic *is* this card's subject: without it the card says only
        # that some Tagesordnungspunkt was long, which is not a fact a reader
        # can do anything with. 6 of the 48 cards this metric would post have
        # no topic (2026-W37, 2025-W39, 2025-W28, 2024-W37, 2023-W36,
        # 2022-W36); they are withheld rather than published nameless.
        "requires_topic": True,
        "caveat": None,
    },
    {
        "id": "laengste-rede",
        "version": 3,
        "title": "Die längste Rede der Woche",
        "unit": "Zeichen",
        "direction": "max",
        "aggregation": "extreme",
        "sql": (
            LEAD_POSITION_CTE
            + "SELECT s.id, s.rede_id, s.page, s.page_quadrant, s.char_count AS value,\n"
            "       NULL AS denominator, m.display_name,\n"
            f"       {derive.ZUSAMMENSCHLUSS_SQL} AS fraktion, s.sprechrolle AS sprechrolle,\n"
            "       ai.heading, lp.title AS proceeding_title,\n"
            "       p.id AS protocol_id, p.document_number, p.pdf_url\n"
            "FROM speeches s\n"
            "JOIN mps m ON m.id = s.mp_id\n"
            "LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "JOIN protocols p ON p.id = s.protocol_id\n"
            "LEFT JOIN agenda_items ai ON ai.id = s.agenda_item_id\n"
            "LEFT JOIN lead_position lp ON lp.agenda_item_id = s.agenda_item_id\n"
            "WHERE s.mp_id IS NOT NULL"
        ),
        "min_history_weeks": MIN_HISTORY_WEEKS,
        "tie_rank": 4,
        "depends_on": None,
        "coverage": "speeches",
        "receipt": "speech",
        "min_value": None,
        "requires_topic": False,
        "caveat": None,
    },
    {
        "id": "laengste-sitzung",
        # v2 (docs/plans/cut-protocols.md D2): judged by the sitting times
        # (coverage "times"), not by the Reden: a cut Protokoll file or a
        # withheld Rede leaves both times in the XML head.
        "version": 2,
        "title": "Die längste Sitzung der Woche",
        "unit": "Minuten",
        "direction": "max",
        "aggregation": "extreme",
        "sql": (
            "SELECT p.id, p.document_number, p.date, p.pdf_url, p.id AS protocol_id,\n"
            f"       {_SITZUNG_START} AS sitzung_start,\n"
            f"       {_SITZUNG_END} AS sitzung_end,\n"
            f"       CASE WHEN {_is_clock(_SITZUNG_START)} AND {_is_clock(_SITZUNG_END)}\n"
            f"         THEN (({_minutes_of(_SITZUNG_END)})\n"
            f"               - ({_minutes_of(_SITZUNG_START)}) + 1440) % 1440\n"
            "       END AS value,\n"
            "       NULL AS denominator\n"
            "FROM protocols p"
        ),
        "min_history_weeks": MIN_HISTORY_WEEKS,
        "tie_rank": 5,
        "depends_on": None,
        "coverage": "times",
        "receipt": "protocol",
        "min_value": None,
        "requires_topic": False,
        "caveat": None,
    },
    {
        "id": "erste-reden",
        "version": 6,
        "title": "Die meisten ersten Reden der Woche",
        "unit": "Abgeordnete mit ihrer ersten Rede",
        "direction": "max",
        "aggregation": "count",
        # Grouped by the Person (mp_canonical, the Zusammenführung of the mps
        # rows), not by mps.id: the live store splits one person across an "aw:"
        # and an "xml:" mps row that share their xml_redner_id (314 display names
        # on the 2026-09-19 store), and grouping by mps.id turned 4 debutants in
        # 2026-W37 into 233. Not by xml_redner_id either: a Person with two
        # Redner-IDs (an MdB id and one for a government role) would debut twice.
        #
        # v3 (ADR 0005 "Facts"): a person's debut is their first Rede in our
        # coverage, stored or withheld. A withheld Rede is bound to every
        # Person with an mps row of its Redner-ID (a Redner-ID shared by several
        # people binds them all: it can drop a real debutant, never post a false
        # one), and when it ranks first the person has no debut row at all: the
        # week of the real debut is already incomplete for speeches, and every
        # later Rede is not a first one. withheld_units.sequence and
        # speeches.sequence are one numbering within a TOP (ADR 0005 D3).
        #
        # v4 (docs/plans/cut-protocols.md step 4): a Rede DIP lists in the part
        # of a sitting its cut Protokoll file does not print
        # (unprinted_contributions, kind "rede") counts as one too, as a
        # withheld Rede does. It has no TOP or position, so it ranks after every
        # printed Rede of its sitting (item index past any real one, then page),
        # and it binds by the mps row of its DIP person, not by a Redner-ID.
        #
        # Also v4 (ADR 0007 D8): an erased Rede of a speaker the Bundestag gave
        # no Redner-ID binds the mps row of its DIP person (dip_person_id, schema
        # 18); any other withheld Rede binds by Redner-ID alone, and the store
        # gate lists one without for the owner. No row before schema 18 carried
        # one, so no v4 figure moves and the version stays.
        #
        # v5 (schema 19): a withheld unit counts as an earlier Rede only where
        # it would be a Rede (would_be "speech") or is undecided ("unreviewed",
        # ADR 0004; ADR 0005 drops a debut rather than post a false one). A unit
        # read as a Beitrag, a Rede zu Protokoll, a procedural unit or the rest
        # of another Rede ("own_words") no longer suppresses a debut, on either
        # arm of the binding. On the replay of 2026-12-06 (806 sittings) two debut
        # rows return, each once suppressed by a withheld Beitrag: Friedrich
        # Straetmanns (19/12 ID191202900) in 19/14 ID191410700, 2018-W08, and
        # Volker Münz (19/14 ID191411900) in 19/26 ID192616100, 2018-W16. Both
        # weeks stay incomplete for speeches, since a withheld unit of any
        # would_be makes its sitting incomplete (ADR 0005), so no Fakt value
        # moved; see TODOS.md.
        #
        # v6 (schema 20): a whole Rede of another speaker nested in a withheld
        # unit counts as an earlier Rede of its speaker where the unit's entry
        # reads it as one (withheld_turns.would_be, the same set; owner decision
        # 2026-12-14), at its unit's TOP position. It binds by Redner-ID alone.
        # This drops Jan Korte's false debut in 2013-W51 (18/6 ID1800600100): his
        # Rede nested in 18/2 ID1800202300 (marker 3, 2013-11-18) comes first.
        "sql": (
            "WITH speaker AS (\n"
            "  SELECT s.id AS speech_id, NULL AS withheld_id, 0 AS withheld,\n"
            "         p.date AS day, p.document_number AS document_number,\n"
            f"         {_MALFORMED_NUMBER} AS malformed_number,\n"
            "         ai.item_index AS item_index, s.sequence AS sequence,\n"
            "         'p#' || mc.canonical_id AS person_key\n"
            "  FROM speeches s\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  JOIN mp_canonical mc ON mc.mp_id = m.id\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN agenda_items ai ON ai.id = s.agenda_item_id\n"
            "  WHERE s.mp_id IS NOT NULL\n"
            "  UNION ALL\n"
            "  SELECT DISTINCT NULL, w.id, 1,\n"
            "         p.date, p.document_number,\n"
            f"         {_MALFORMED_NUMBER},\n"
            "         ai.item_index, w.sequence,\n"
            "         'p#' || mc.canonical_id\n"
            "  FROM withheld_units w\n"
            "  JOIN mps m ON (w.xml_redner_id <> '' AND m.xml_redner_id = w.xml_redner_id)\n"
            "            OR (w.reason = 'erased' AND w.dip_person_id IS NOT NULL AND m.dip_person_id = w.dip_person_id)\n"
            "  JOIN mp_canonical mc ON mc.mp_id = m.id\n"
            "  JOIN protocols p ON p.id = w.protocol_id\n"
            "  JOIN agenda_items ai ON ai.id = w.agenda_item_id\n"
            f"  WHERE w.would_be IN ({_ERSTE_REDEN_WITHHELD_SQL})\n"
            "  UNION ALL\n"
            "  SELECT DISTINCT NULL, t.id, 1,\n"
            "         p.date, p.document_number,\n"
            f"         {_MALFORMED_NUMBER},\n"
            "         ai.item_index, w.sequence,\n"
            "         'p#' || mc.canonical_id\n"
            "  FROM withheld_turns t\n"
            "  JOIN withheld_units w ON w.id = t.withheld_unit_id\n"
            "  JOIN mps m ON t.xml_redner_id <> '' AND m.xml_redner_id = t.xml_redner_id\n"
            "  JOIN mp_canonical mc ON mc.mp_id = m.id\n"
            "  JOIN protocols p ON p.id = w.protocol_id\n"
            "  JOIN agenda_items ai ON ai.id = w.agenda_item_id\n"
            f"  WHERE t.would_be IN ({_ERSTE_REDEN_WITHHELD_SQL})\n"
            "  UNION ALL\n"
            "  SELECT NULL, u.id, 1,\n"
            "         p.date, p.document_number,\n"
            f"         {_MALFORMED_NUMBER},\n"
            "         2147483647, COALESCE(u.page, 2147483647),\n"
            "         'p#' || mc.canonical_id\n"
            "  FROM unprinted_contributions u\n"
            "  JOIN mp_canonical mc ON mc.mp_id = u.mp_id\n"
            "  JOIN protocols p ON p.id = u.protocol_id\n"
            "  WHERE u.kind = 'rede'\n"
            "),\n"
            "first_day AS (\n"
            "  SELECT person_key, MIN(day) AS day FROM speaker GROUP BY person_key\n"
            "),\n"
            # The debut Rede is the earliest one of the day: the earlier sitting by
            # its number read as Wahlperiode/number (21/9 before 21/10; a malformed
            # number after the well-formed ones, by its text), then agenda item,
            # then position in it. Not the smallest speech key: keys are content
            # hashes. stable_ids.document_sort_key is the same order in Python.
            # The ids close the order (a stored and a withheld Rede never share a
            # TOP position, D3), so it is total.
            "first_speech AS (\n"
            "  SELECT person_key, speech_id FROM (\n"
            "    SELECT sp.person_key AS person_key, sp.speech_id AS speech_id, sp.withheld AS withheld,\n"
            "           ROW_NUMBER() OVER (PARTITION BY sp.person_key\n"
            "                              ORDER BY sp.malformed_number,\n"
            "                                       CASE WHEN sp.malformed_number = 0 THEN CAST(substr(sp.document_number, 1, instr(sp.document_number, '/') - 1) AS INTEGER) END,\n"
            "                                       CASE WHEN sp.malformed_number = 0 THEN CAST(substr(sp.document_number, instr(sp.document_number, '/') + 1) AS INTEGER) END,\n"
            "                                       sp.document_number, sp.item_index, sp.sequence,\n"
            "                                       sp.speech_id, sp.withheld_id) AS rank\n"
            "    FROM speaker sp\n"
            "    JOIN first_day fd ON fd.person_key = sp.person_key AND fd.day = sp.day\n"
            "  ) WHERE rank = 1 AND withheld = 0\n"
            ")\n"
            "SELECT s.id, s.rede_id, s.page, s.page_quadrant, 1 AS value,\n"
            "       NULL AS denominator, m.display_name,\n"
            f"       {derive.ZUSAMMENSCHLUSS_SQL} AS fraktion, s.sprechrolle AS sprechrolle,\n"
            "       p.id AS protocol_id, p.document_number, p.pdf_url\n"
            "FROM first_speech fs\n"
            "JOIN speeches s ON s.id = fs.speech_id\n"
            "JOIN mps m ON m.id = s.mp_id\n"
            "LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "JOIN protocols p ON p.id = s.protocol_id"
        ),
        "min_history_weeks": MIN_HISTORY_WEEKS,
        "tie_rank": 6,
        "depends_on": None,
        "coverage": "speeches",
        "receipt": "speeches",
        # Every card this metric posts already reads 3 or more (3..60), so an
        # absolute floor would be a claim with nothing behind it.
        "min_value": None,
        "requires_topic": False,
        # COVERAGE_SLOT becomes " seit <start>" of the store's coverage when the
        # caveat is shown (card_caveat), so it never names a stale start.
        "caveat": (
            "Erste Rede in unserer Abdeckung{abdeckung}, nicht zwingend die erste "
            "Rede im Bundestag."
        ),
    },
)

# D24A/D25A/T11: the two monthly metrics. A separate tuple from REGISTRY, not
# appended to it, because REGISTRY is also what replay()/gate_numbers() and the
# CLI --replay walk as "the weekly report" -- _week_reports() keys periods by
# (iso_year, iso_week), which a monthly row carries as None/None, so mixing a
# monthly row into that machinery would collapse every month into one bucket.
# compute_and_store's production call site takes ALL_REGISTRY instead, so
# validate_registry's tie_rank/id uniqueness check still spans every metric.
MONTHLY_REGISTRY: tuple[dict[str, Any], ...] = (
    {
        "id": "aktivste-abgeordnete",
        "version": 2,
        "title": "Die aktivste Abgeordnete des Monats",
        "unit": "Reden",
        "direction": "max",
        "aggregation": "grouped_extreme",
        "period_kind": "month",
        # One row per speech, not per MP: aggregation "grouped_extreme" sums
        # "value" (1 per speech) per "group_id" across every protocol in the
        # month, so candidate_rows() stays a single, unmodified query keyed by
        # protocol_id. group_id is the Person (mp_canonical), not mps.id -- T10
        # found the live store splits one person across an "aw:" and an "xml:"
        # mps row sharing xml_redner_id (314 display names), the same fix
        # erste-reden needed. tie_value (char_count, summed the same way) breaks a speech
        # -count tie by who spoke longer, tie_id (mps.id) by the lowest of
        # those (D25A: "ties to most characters, then lowest mps.id").
        "sql": (
            "SELECT s.id, s.rede_id, s.page, s.page_quadrant,\n"
            "       'p#' || mc.canonical_id AS group_id,\n"
            "       m.id AS tie_id, 1 AS value, s.char_count AS tie_value,\n"
            "       NULL AS denominator, m.display_name,\n"
            f"       {derive.ZUSAMMENSCHLUSS_SQL} AS fraktion, s.sprechrolle AS sprechrolle,\n"
            "       p.id AS protocol_id, p.document_number, p.pdf_url\n"
            "FROM speeches s\n"
            "JOIN mps m ON m.id = s.mp_id\n"
            "JOIN mp_canonical mc ON mc.mp_id = m.id\n"
            "LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "JOIN protocols p ON p.id = s.protocol_id\n"
            "WHERE s.mp_id IS NOT NULL"
        ),
        "min_history_weeks": MIN_HISTORY_MONTHS,
        "tie_rank": 7,
        "depends_on": None,
        "coverage": "speeches",
        # Cite every counted speech, exactly like erste-reden.
        "receipt": "speeches",
        "min_value": None,
        "requires_topic": False,
        "caveat": None,
    },
    {
        "id": "meistdiskutierter-vorgang",
        # Version 3 (2026-10-30): only Tagesordnungspunkte about one Vorgang
        # count; v2 credited a bundled item's Reden to its lead Vorgang. Version 4
        # (2026-12-23): every item keeps all its positions, so an Einzelplan debated
        # with Haushaltsgesetz and Finanzplan is bundled wherever DIP lists both.
        # Version 5 (2026-12-26): the Reden of a resumed item's parts without a
        # DIP position count for its Vorgang too.
        "version": 5,
        "title": "Der meistdiskutierte Vorgang des Monats",
        "unit": "Reden",
        "direction": "max",
        "aggregation": "grouped_extreme",
        "period_kind": "month",
        # One row per (Vorgang, protocol) occurrence: COUNT(DISTINCT speech)
        # on that proceeding within that one protocol. "grouped_extreme" sums
        # those partial counts per proceeding_id across the whole month. No
        # tie_value/tie_id: D25A names no tie rule for this metric, so a tie
        # falls to the lowest proceedings.id, the same default every other
        # metric's row-level tie uses.
        "sql": (
            SINGLE_VORGANG_CTE
            # MIN(item_index) makes SQLite take the bare columns (the receipt's agenda
            # item and its page) from the Vorgang's first agenda item with a Rede in the protocol.
            + "SELECT sv.proceeding_id AS id, sv.proceeding_id AS group_id, ai.id AS source_entity_id,\n"
            "       MIN(ai.item_index) AS first_item_index,\n"
            "       COUNT(DISTINCT s.id) AS value,\n"
            "       sv.title, sv.proceeding_type,\n"
            "       ai.page_start AS page, ai.page_start_quadrant AS page_quadrant,\n"
            "       p.id AS protocol_id, p.document_number, p.pdf_url\n"
            "FROM single_vorgang sv\n"
            "JOIN item_parts ip ON ip.item_id = sv.item_id\n"
            "JOIN agenda_items ai ON ai.id = ip.part_id\n"
            "JOIN speeches s ON s.agenda_item_id = ai.id\n"
            "JOIN protocols p ON p.id = ai.protocol_id\n"
            "WHERE sv.title IS NOT NULL\n"
            "GROUP BY sv.proceeding_id, p.id"
        ),
        "min_history_weeks": MIN_HISTORY_MONTHS,
        "tie_rank": 8,
        "depends_on": None,
        "coverage": "speeches",
        # No existing receipt kind cites a Vorgang: "proceeding" mirrors the
        # "vote" shape (position 0 the lead occurrence, 1..n the proceeding's
        # other protocol occurrences that month as supporting receipts), using
        # entity_kind "agenda_item" so the page's generic protocol-link
        # rendering (not the Drucksache one) applies to every position.
        "receipt": "proceeding",
        "min_value": None,
        "requires_topic": False,
        "caveat": (
            "Reden einer verbundenen Beratung mehrerer Vorgänge zählen für keinen; ein "
            "Entschließungsantrag zählt dabei nicht als weiterer Vorgang."
        ),
    },
)

ALL_REGISTRY: tuple[dict[str, Any], ...] = REGISTRY + MONTHLY_REGISTRY
# Every lookup that resolves a *row* back to its metric definition (card
# rendering, withheld_reason, the page's citation resolvers) must see monthly
# metrics too, so this indexes ALL_REGISTRY -- REGISTRY itself stays the
# weekly six for replay()/gate_numbers().
REGISTRY_BY_ID = {metric["id"]: metric for metric in ALL_REGISTRY}

MONTHS_DE = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)


def month_display(period_key: str) -> str:
    """"2026-06" -> "Juni 2026" (D24A's monthly period_key, MONTHS_DE reused
    from baseline_label rather than a second month-name table)."""
    year, _, month = period_key.partition("-")
    return f"{MONTHS_DE[int(month) - 1]} {year}"


def sql_sha256(metric: Mapping[str, Any]) -> str:
    """The metric's SQL fingerprint (D14): a changed statement changes the
    fact_metrics row, which changes the snapshot, which rewrites all three
    tables."""
    return hashlib.sha256(str(metric["sql"]).encode("utf-8")).hexdigest()


def validate_registry(registry: Iterable[Mapping[str, Any]] = REGISTRY) -> None:
    """Refuse to run a registry the rule cannot honour (D27)."""
    seen_ids: set[str] = set()
    seen_ranks: set[int] = set()
    for metric in registry:
        metric_id = str(metric.get("id") or "")
        if not metric_id or metric_id in seen_ids:
            raise FactsError(f"facts: duplicate or missing metric id {metric_id!r}")
        seen_ids.add(metric_id)
        rank = int(metric["tie_rank"])
        if rank in seen_ranks:
            raise FactsError(f"facts: metric {metric_id} repeats tie_rank {rank}")
        seen_ranks.add(rank)
        if metric.get("direction") not in ("max", "min"):
            raise FactsError(f"facts: metric {metric_id} has no direction")
        if metric.get("aggregation") not in ("extreme", "count", "grouped_extreme"):
            raise FactsError(f"facts: metric {metric_id} has no aggregation")
        if metric.get("coverage") not in COVERAGE_DOMAINS:
            raise FactsError(f"facts: metric {metric_id} has no coverage domain")
        if metric.get("min_value") is not None and metric["direction"] != "max":
            raise FactsError(
                f"facts: metric {metric_id} sets min_value on a min-direction metric, "
                "where a floor on the value would cut off the interesting end"
            )
        if metric.get("requires_topic") and metric.get("receipt") not in ("agenda_item", "speech"):
            raise FactsError(
                f"facts: metric {metric_id} requires a topic but its receipt names no agenda item"
            )
        if metric_id in REQUIRED_CAVEATS and not str(metric.get("caveat") or "").strip():
            raise FactsError(f"facts: metric {metric_id} must carry a caveat (D27)")

# ---------------------------------------------------------------------------
# Sitting weeks and Wahlperiode
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Week:
    key: tuple[int, int]
    wahlperiode: int
    #: The sittings the store holds for this week.
    protocols: tuple[dict[str, Any], ...]
    #: The sittings DIP's catalog lists for this week (document number + date),
    #: persisted or not. Empty when no authoritative catalog was given.
    expected: tuple[dict[str, str], ...] = ()

    @property
    def label(self) -> str:
        return week_label(self.key)

    # D24: facts carry a period, not a bare (iso_year, iso_week) pair. A
    # sitting week is the only period kind A1 step 2 builds; T11 adds "month"
    # with the identical rule over prior months.
    period_kind = "week"

    @property
    def period_key(self) -> str:
        return week_label(self.key)

    @property
    def protocol_ids(self) -> tuple[str, ...]:
        return tuple(str(p["id"]) for p in self.protocols)

    @property
    def first_date(self) -> date:
        source = self.protocols or self.expected
        return date.fromisoformat(str(source[0]["date"])[:10])


def week_label(key: tuple[int, int]) -> str:
    return f"{key[0]}-W{key[1]:02d}"


def wahlperiode(document_number: Any) -> int:
    """"21/94" -> 21. Raises FactsError on anything else."""
    wp = parse_wahlperiode(document_number)
    if wp is None:
        raise FactsError(f"facts: malformed protocol document_number {str(document_number or '').strip()!r}")
    return wp


def protocol_number(document_number: Any) -> int:
    return int(str(document_number).partition("/")[2].strip())


def load_protocols(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in conn.execute(
            "SELECT id, document_number, date, pdf_url FROM protocols ORDER BY date, document_number"
        ).fetchall()
    ]


CATALOG_FILENAME = "plenarprotokoll-catalog.json"


@dataclass(frozen=True)
class SittingCatalog:
    """The sittings DIP lists: what a period is judged against.

    The store holds only sittings that got a dossier, so judging a period by
    the store alone cannot see a sitting whose dossier failed or was never
    built. ``authoritative`` says the list was fetched in full for this build
    (not cut by --limit or --document-number, and not an older narrowed
    cache); without it no period can be called complete. ``unusable`` counts
    catalog entries with no usable document number or date, which cannot be
    placed in a period.
    """

    sittings: tuple[dict[str, str], ...]
    authoritative: bool
    unusable: int = 0
    fetched_at: str | None = None
    #: (document number, date) of each unusable entry; the date may be empty.
    unusable_rows: tuple[tuple[str, str], ...] = ()
    #: The entries as given, for ``persist_store.persist_sitting_catalog``.
    records: tuple[Mapping[str, Any], ...] = field(default=(), repr=False, compare=False)


def sitting_catalog(
    protocols: Iterable[Mapping[str, Any]], *, authoritative: bool, fetched_at: str | None = None
) -> SittingCatalog:
    """Build a catalog from protocol dicts, DIP's (``dokumentnummer``/``datum``)
    or the store's (``document_number``/``date``)."""
    protocols = tuple(protocols)
    rows: dict[str, dict[str, str]] = {}
    unusable = 0
    unusable_rows: list[tuple[str, str]] = []
    for protocol in protocols:
        number = str(protocol.get("document_number") or protocol.get("dokumentnummer") or "").strip()
        day = str(protocol.get("date") or protocol.get("datum") or "")[:10]
        try:
            wahlperiode(number)
        except FactsError:
            unusable += 1
            unusable_rows.append((number, day))
            continue
        if iso_week_key(day) is None:
            unusable += 1
            unusable_rows.append((number, day))
            continue
        rows[number] = {"document_number": number, "date": day}
    ordered = tuple(sorted(rows.values(), key=lambda row: (row["date"], row["document_number"])))
    return SittingCatalog(ordered, authoritative, unusable, fetched_at, tuple(unusable_rows), protocols)


def stored_sitting_catalog(conn: sqlite3.Connection) -> SittingCatalog | None:
    """DIP's list as the build store or a release holds it, or None when that
    build had no whole list."""
    stand = conn.execute("SELECT fetched_at FROM sitting_catalog_stand").fetchone()
    if stand is None:
        return None
    rows = conn.execute("SELECT document_number, date FROM sittings").fetchall()
    return sitting_catalog(
        [{"document_number": number, "date": day} for number, day in rows], authoritative=True, fetched_at=stand[0])


def load_sitting_catalog(path: Path) -> SittingCatalog | None:
    """The authoritative catalog a build cached, or None.

    Only a file that says ``"authoritative": true`` counts. A missing,
    unreadable or older list-shaped file, or one cut by --limit, is not
    evidence of what DIP lists, so the caller must fail closed.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        return None
    if not isinstance(payload, dict) or payload.get("authoritative") is not True:
        return None
    protocols = payload.get("protocols")
    if not isinstance(protocols, list):
        return None
    return sitting_catalog(
        (item for item in protocols if isinstance(item, dict)),
        authoritative=True,
        fetched_at=payload.get("fetched_at"),
    )


def expected_sittings(
    protocols: Sequence[Mapping[str, Any]], catalog: SittingCatalog | None, *, lower_bound: str | None = None
) -> list[dict[str, str]]:
    """The catalog sittings a store is judged against.

    The DIP catalog reaches back to 1949; judging all of it would add
    thousands of empty, incomplete periods for sittings nobody asked for. The
    judged range runs from the start of the week or month of the store's
    earliest sitting to the catalog's newest, so a gap inside the range or a sitting after it counts, and the
    history before the first dossier does not.

    ``lower_bound`` (an ISO date) moves the start earlier, never later, and
    applies with an empty store too. Only the backfill selection passes it (the
    v1 coverage floor, D3); the facts periods keep the earliest-stored rule.
    """
    if catalog is None or not catalog.authoritative:
        return []
    days = [str(p.get("date") or "")[:10] for p in protocols if p.get("date")]
    if not days and not lower_bound:
        return []
    bounds = [lower_bound] if lower_bound else []
    if days:
        # From the start of the first stored sitting's week or month, whichever is
        # earlier: an earlier listed sitting of that period is missing, not out of
        # range, and judging the period on the sittings we happen to hold would
        # call it complete.
        first = date.fromisoformat(min(days))
        bounds.append(min(first - timedelta(days=first.weekday()), first.replace(day=1)).isoformat())
    lower = min(bounds)
    return [dict(sitting) for sitting in catalog.sittings if sitting["date"] >= lower]


def build_periods(
    protocols: Sequence[Mapping[str, Any]], catalog: SittingCatalog | None
) -> tuple[list[Week], list[Month]]:
    expected = expected_sittings(protocols, catalog)
    if catalog is not None and catalog.authoritative:
        # A sitting DIP now dates differently than the store holds it sits in
        # two periods at once; tag it so the store's period is not complete
        # until a backfill has refreshed the date.
        listed = {s["document_number"]: s["date"] for s in catalog.sittings}
        tagged = []
        for protocol in protocols:
            day = listed.get(str(protocol["document_number"]))
            if day and day != str(protocol.get("date") or "")[:10]:
                protocol = {**protocol, "date_conflict": day}
            tagged.append(protocol)
        protocols = tagged
    return sitting_weeks(protocols, expected), sitting_months(protocols, expected)


def sitting_weeks(
    protocols: Iterable[Mapping[str, Any]], expected: Iterable[Mapping[str, str]] = ()
) -> list[Week]:
    """Group protocols into ISO sitting weeks, oldest first.

    ``expected`` are catalog sittings; a week only the catalog knows (no
    persisted sitting) is still a week, and is never complete.
    """
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
    expected_by_key: dict[tuple[int, int], list[dict[str, str]]] = {}
    for protocol in protocols:
        number = protocol.get("document_number")
        wp = wahlperiode(number)
        key = iso_week_key(protocol.get("date"))
        if key is None:
            raise FactsError(f"facts: protocol {number} has no usable date ({protocol.get('date')!r})")
        entry = dict(protocol)
        entry["wahlperiode"] = wp
        grouped.setdefault(key, []).append(entry)
    for sitting in expected:
        key = iso_week_key(sitting["date"])
        if key is not None:
            expected_by_key.setdefault(key, []).append(dict(sitting))
    weeks: list[Week] = []
    for key in sorted(set(grouped) | set(expected_by_key)):
        rows = sorted(grouped.get(key, []), key=lambda p: (str(p["date"]), protocol_number(p["document_number"])))
        listed = tuple(sorted(expected_by_key.get(key, []), key=lambda s: (s["date"], s["document_number"])))
        if rows:
            wps = {p["wahlperiode"] for p in rows}
            if len(wps) != 1:
                raise FactsError(f"facts: sitting week {week_label(key)} spans Wahlperioden {sorted(wps)}")
            wp = wps.pop()
        else:
            # Only the catalog knows this week: a bad catalog date must not
            # abort the build, so the newest Wahlperiode listed wins.
            wp = max(wahlperiode(s["document_number"]) for s in listed)
        weeks.append(Week(key=key, wahlperiode=wp, protocols=tuple(rows), expected=listed))
    return weeks


@dataclass(frozen=True)
class Month:
    key: tuple[int, int]  # (year, month)
    wahlperiode: int
    protocols: tuple[dict[str, Any], ...]
    expected: tuple[dict[str, str], ...] = ()

    period_kind = "month"

    @property
    def period_key(self) -> str:
        return f"{self.key[0]:04d}-{self.key[1]:02d}"

    @property
    def label(self) -> str:
        return self.period_key

    @property
    def protocol_ids(self) -> tuple[str, ...]:
        return tuple(str(p["id"]) for p in self.protocols)

    @property
    def first_date(self) -> date:
        source = self.protocols or self.expected
        return date.fromisoformat(str(source[0]["date"])[:10])


def sitting_months(
    protocols: Iterable[Mapping[str, Any]], expected: Iterable[Mapping[str, str]] = ()
) -> list[Month]:
    """Group protocols into calendar months, oldest first.

    A month is built straight from each protocol's own date, never from
    sitting_weeks(): a real sitting week can span a month boundary (four of
    the 2026-09-19 store's 97 do, e.g. 2022-W22 covers both 2022-05 and
    2022-06), so grouping months by week would either split a week or merge
    two months. Grouping directly by protocol keeps every protocol in exactly
    one month regardless of which week it falls in.

    Unlike a sitting week, a month *can* span two Wahlperioden (2025-03 does
    on the same store: 20/213, 20/214, then 21/1, the new Bundestag's
    constituting sitting) -- an election falls mid-month but never, on this
    store, mid-week. Rather than raise (which would make every March 2025
    build fail), the month takes the Wahlperiode most of its protocols belong
    to, tie-broken by the latest protocol's Wahlperiode.
    """
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
    expected_by_key: dict[tuple[int, int], list[dict[str, str]]] = {}
    for protocol in protocols:
        number = protocol.get("document_number")
        wp = wahlperiode(number)
        date_text = str(protocol.get("date") or "")
        if len(date_text) < 7 or date_text[4] != "-":
            raise FactsError(f"facts: protocol {number} has no usable date ({protocol.get('date')!r})")
        key = (int(date_text[:4]), int(date_text[5:7]))
        entry = dict(protocol)
        entry["wahlperiode"] = wp
        grouped.setdefault(key, []).append(entry)
    for sitting in expected:
        date_text = str(sitting["date"])
        expected_by_key.setdefault((int(date_text[:4]), int(date_text[5:7])), []).append(dict(sitting))
    months: list[Month] = []
    for key in sorted(set(grouped) | set(expected_by_key)):
        rows = sorted(grouped.get(key, []), key=lambda p: (str(p["date"]), protocol_number(p["document_number"])))
        listed = tuple(sorted(expected_by_key.get(key, []), key=lambda s: (s["date"], s["document_number"])))
        if rows:
            counts = Counter(p["wahlperiode"] for p in rows)
            top_count = max(counts.values())
            tied = {wp for wp, count in counts.items() if count == top_count}
            wp = tied.pop() if len(tied) == 1 else max(rows, key=lambda p: str(p["date"]))["wahlperiode"]
        else:
            wp = max(wahlperiode(s["document_number"]) for s in listed)
        months.append(Month(key=key, wahlperiode=wp, protocols=tuple(rows), expected=listed))
    return months


# ---------------------------------------------------------------------------
# Completeness (D10). A0 derives it from the cached report JSON; A1 will pass
# the same map built from the in-memory entries.
# ---------------------------------------------------------------------------


#: How a roll-call scan may end for its votes to count as verified.
COMPLETE_SCAN_ENDS = ("date_passed", "list_end")

#: The speeches reason code of a sitting that withheld Reden (ADR 0005). A
#: code, not text: the gap note words it and the backfill recognizes it.
WITHHELD_REDEN = "withheld_reden"

#: The speeches reason code of a sitting whose Protokoll XML is a first edition
#: that stops partway through (docs/source-errors.md E16, protocol_cut): its
#: Reden after the cut are in no table. Like withheld Reden, no re-fetch of the
#: same file releases it.
CUT_PROTOCOL = "cut_protocol"

#: The same for a cut sitting whose report holds no DIP Aktivitäten (DIP had not
#: indexed it when it was fetched): a re-fetch reads them, so it is acquirable,
#: and they may show the sitting whole (as 19/107).
CUT_PROTOCOL_UNINDEXED = "cut_protocol_unindexed"

#: The times reason code of a parsed XML that prints no start or no end time
#: (18/23): ``laengste-sitzung`` cannot be judged for that sitting.
NO_SITTING_TIMES = "no_sitting_times"

#: A sitting time as ``sitting_clock`` reads it, "09:00" or "9:00".
_SITTING_TIME = re.compile(r"[0-9]{1,2}:[0-5][0-9]")


def sitting_clock(value: Any) -> str | None:
    """A sitting time of the XML head as "H:MM" or "HH:MM", the rule
    ``laengste-sitzung``'s SQL applies (``_clock``): "13.00", "2.09" and
    "13.00 Uhr" count, as 19 WP 19 heads print them. None for anything else."""
    if not isinstance(value, str):
        return None
    text = value.strip(" ").replace(" Uhr", "").replace(".", ":")
    return text if _SITTING_TIME.fullmatch(text) else None


def completeness_from_reports(reports: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """document_number -> {"votes": bool, "speeches": bool, "reasons": {...}}.

    Speeches are complete when the XML was parsed (``xml_speech_count`` is
    present) and the sitting withheld no unit (ADR 0005 "Facts"), whatever the
    unit would be. A sitting that withheld some carries the reason code
    ``WITHHELD_REDEN``, its units under ``"withheld_units"`` and, where the
    report has a valid ``withheld_rede_count``, the withheld Reden among them
    under ``"withheld_reden"`` (``validate_dip_protocol.WOULD_BE_REDE``), which
    the gap note shows. One whose report has no valid ``withheld_unit_count``
    is unknown, and unknown is incomplete, as for votes. Votes are complete only with evidence: the report's vote
    acquisition state is ``complete`` *and* carries ``acquired_at``. A report
    without an ``acquisition`` block (every report cached before the state was
    recorded) and votes reused from cache without ``acquired_at`` are unknown,
    and unknown is incomplete: nothing says the roll-call list was ever read
    for that sitting. ``reasons`` names, per domain that is not complete, why,
    for the build's list of what to re-acquire.
    """
    result: dict[str, dict[str, Any]] = {}
    for report in reports:
        protocol = report.get("protocol") or {}
        number = protocol.get("dokumentnummer")
        if not number:
            continue
        summary = report.get("validation_summary") or {}
        speeches = summary.get("xml_speech_count") is not None
        speeches_reason: str | None = None if speeches else "XML speeches not parsed"
        withheld = summary.get("withheld_unit_count")
        withheld_count: int | None = None
        rede_count: int | None = None
        if speeches:
            if not _count(withheld):
                speeches, speeches_reason = False, "no withheld count (report predates it)"
            elif withheld > 0:
                speeches, speeches_reason, withheld_count = False, WITHHELD_REDEN, withheld
                reden = summary.get("withheld_rede_count")
                # Not bounded by the units: a Rede nested in a withheld unit counts
                # on top of it (18/2: one unit, three Reden; owner decision 2026-12-14).
                rede_count = reden if _count(reden) else None
        if summary.get("xml_speech_count") is not None:
            if "protocol_cut" not in summary or summary.get("cut_rule_version") != protocol_cut.CUT_RULE_VERSION:
                speeches, speeches_reason = False, "no cut check (report predates it)"
            elif summary["protocol_cut"]:
                # Outranks withheld Reden: what the file lacks is larger and unknown.
                speeches, speeches_reason = False, (CUT_PROTOCOL if protocol_cut.dip_indexed(report) else CUT_PROTOCOL_UNINDEXED)
        header = protocol.get("xml_header") or {}
        parsed = summary.get("xml_speech_count") is not None
        times = parsed and all(sitting_clock(header.get(key)) for key in ("sitzung_start", "sitzung_end"))
        times_reason: str | None = None if times else ("XML not parsed" if not parsed else NO_SITTING_TIMES)
        acquisition = (report.get("acquisition") or {}).get("votes")
        votes_reason: str | None = None
        if not acquisition:
            votes = False
            votes_reason = "no vote acquisition metadata (report predates it)"
        else:
            state = str(acquisition.get("acquisition_state"))
            if state != "complete":
                votes = False
                reasons = ", ".join(str(r) for r in acquisition.get("failure_reasons") or ())
                if "scan_budget_exhausted" in reasons and summary.get("roll_call_scan_pages"):
                    # Names the budget that was not enough, so a backfill at the
                    # same budget is known to reproduce the result.
                    reasons = reasons.replace(
                        "scan_budget_exhausted", f"scan_budget_exhausted after {summary['roll_call_scan_pages']} pages"
                    )
                votes_reason = f"votes {state}" + (f" ({reasons})" if reasons else "")
            elif not acquisition.get("acquired_at"):
                votes = False
                votes_reason = "cached votes without acquired_at"
            elif int(summary.get("unmatched_roll_call_vote_count") or 0) > 0:
                # Stamped complete before an unmatched candidate made an
                # acquisition partial: the report itself records the shortfall.
                votes = False
                votes_reason = "roll-call votes matched no TOP"
            elif summary.get("roll_call_scan_end") not in COMPLETE_SCAN_ENDS:
                # A stamp from before scans recorded how they ended proves
                # nothing: it was also given to scans that ran out of pages.
                votes = False
                votes_reason = "no scan-end evidence (report predates it)"
            else:
                votes = True
        result[str(number)] = {
            "votes": votes,
            "speeches": speeches,
            "times": times,
            "reasons": {"votes": votes_reason, "speeches": speeches_reason, "times": times_reason},
        }
        if withheld_count is not None:
            result[str(number)]["withheld_units"] = withheld_count
        if rede_count is not None:
            result[str(number)]["withheld_reden"] = rede_count
    return result


def _count(value: Any) -> bool:
    """A report count the parser writes: a plain int of at least 0 (bool is an
    int subclass, and a malformed count is unknown, never a crash)."""
    return type(value) is int and value >= 0


def built_sources(conn: sqlite3.Connection) -> set[str]:
    """The optional sources this store holds (the ``built`` set of ``compute``):
    ``votes`` once any roll call was persisted, so votes metrics are computed."""
    return {"votes"} if conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] else set()


def completeness_from_entries(entries: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The build's completeness map, from the in-memory dossier entries (D10).

    The build and the replay must agree on which weeks have a fact, so both
    derive the map with ``completeness_from_reports``: the build hands it the
    reports it is holding, the replay the same reports read back from
    ``data/plenarprotokoll-*.json``.
    """
    return completeness_from_reports(entry.get("report") or {} for entry in entries)


class Repeat(NamedTuple):
    """An earlier cached report that a report repeats: ``by`` is "number" when
    both hold one Dokumentnummer, "id" when both carry one DIP protocol id;
    ``key`` is that value, ``number`` the earlier report's Dokumentnummer."""

    earlier: Path
    number: str
    by: str
    key: str


class CachedReportIdentities:
    """The Dokumentnummer and DIP protocol id of each cached report read so far.

    Two reports of one sitting, or of two sittings under one protocol id, cannot
    both be kept: the build looks entries up by protocol id first, so one would
    silently replace the other. The first report under a key stays its holder.
    Each caller decides what to do with a repeat and raises its own error.
    """

    def __init__(self) -> None:
        self.by_number: dict[str, tuple[Path, str]] = {}
        self.by_id: dict[str, tuple[Path, str]] = {}

    def repeats(self, path: Path, number: Any, protocol_id: Any) -> list[Repeat]:
        """Every earlier report this one repeats, in file order; then record this
        one under each of its keys not yet taken. An empty number or id matches
        nothing."""
        number, protocol_id = str(number or "").strip(), str(protocol_id or "").strip()
        found: list[Repeat] = []
        if number and number in self.by_number:
            earlier, earlier_number = self.by_number[number]
            found.append(Repeat(earlier, earlier_number, "number", number))
        if protocol_id and protocol_id in self.by_id:
            earlier, earlier_number = self.by_id[protocol_id]
            if all(earlier != repeat.earlier for repeat in found):
                found.append(Repeat(earlier, earlier_number, "id", protocol_id))
        if number:
            self.by_number.setdefault(number, (path, number))
        if protocol_id:
            self.by_id.setdefault(protocol_id, (path, number))
        return sorted(found, key=lambda repeat: repeat.earlier)


def repeated_report_numbers(number: str, repeats: Sequence[Repeat]) -> list[str]:
    """The sittings a repeat involves, in file order: the earlier reports', then this one's."""
    return list(dict.fromkeys([*(repeat.number for repeat in repeats), number]))


def repeats_a_protocol_id(number: str, repeats: Sequence[Repeat]) -> bool:
    """Whether a repeat is two sittings under one protocol id, not a copy of one."""
    return any(repeat.by == "id" and repeat.number != number for repeat in repeats)


def repeated_report_message(path: Path, number: str, repeats: Sequence[Repeat]) -> str:
    """One clause per earlier report, naming both files."""
    return "; ".join(
        f"{path} and {repeat.earlier} both carry DIP protocol id {repeat.key} (as {number} and {repeat.number})"
        if repeat.by == "id" and repeat.number != number
        else f"{path} and {repeat.earlier} both hold the report of {number}"
        for repeat in repeats
    )


def load_completeness(data_dir: Path) -> dict[str, dict[str, Any]]:
    """Completeness from the reports in ``data_dir``. A second report of one
    sitting, or of two sittings under one protocol id, is refused: this CLI has
    no reader for the exclusion record, so no sitting's repeat is let through.
    A file that cannot be read, a ``protocol`` that is no object and a report
    with no Dokumentnummer raise a ``FactsError`` naming the file; the cached
    catalog (``plenarprotokoll-catalog.json``) is no report, and a payload with
    no ``protocol`` at all is skipped."""
    reports = []
    identities = CachedReportIdentities()
    for path in sorted(data_dir.glob("plenarprotokoll-*.json")):
        if path.name == "plenarprotokoll-catalog.json":
            continue
        try:
            with path.open(encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as exc:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
            raise FactsError(f"facts: {path} cannot be read as a cached report: {exc}. "
                             f"Fix: repair or move that file out of {data_dir}; then re-run.") from exc
        if isinstance(payload, dict) and payload.get("protocol"):
            protocol = payload["protocol"]
            if not isinstance(protocol, dict):
                raise FactsError(f"facts: {path}: the cached report's protocol is not a JSON object. "
                                 f"Fix: repair or move that file out of {data_dir}; then re-run.")
            number = str(protocol.get("dokumentnummer") or "").strip()
            if not number:
                raise FactsError(f"facts: {path}: the cached report has no Dokumentnummer, so no sitting can be told from it. "
                                 f"Fix: restore its protocol.dokumentnummer, or move the file out of {data_dir}; then re-run.")
            repeats = identities.repeats(path, number, protocol.get("id"))
            if repeats:
                message = repeated_report_message(path, number, repeats)
                if repeats_a_protocol_id(number, repeats):
                    flags = " ".join(f"--document-number {n}" for n in repeated_report_numbers(number, repeats))
                    fix = f"move those reports out of {data_dir}, then re-fetch their sittings with an online update and {flags}"
                else:
                    fix = (f"keep the one report of that sitting in {data_dir}, under plenarprotokoll-<WP>-<Nr>.json, "
                           "and move the other out")
                raise FactsError(f"facts: {message}. Fix: {fix}; then re-run.")
            reports.append(payload)
    return completeness_from_reports(reports)


def period_gaps(
    period: Week | Month, completeness: Mapping[str, Mapping[str, Any]], domain: str
) -> list[dict[str, str]]:
    """Every sitting that keeps ``period`` from being complete for ``domain``.

    A sitting is a gap when the catalog lists it but the store holds no
    protocol for it (``not_persisted``), when it is in the store with no
    report to judge (``no_report``), or when its report says the domain is not
    complete (the report's own reason). A period with no gap and at least one
    sitting is complete.
    """
    persisted = {str(p["document_number"]): p for p in period.protocols}
    listed = {sitting["document_number"]: sitting for sitting in period.expected}
    gaps: list[dict[str, str]] = []
    for number in sorted({*persisted, *listed}, key=lambda n: (str((persisted.get(n) or listed[n])["date"]), n)):
        day = str((persisted.get(number) or listed[number])["date"])[:10]
        if number in persisted and persisted[number].get("date_conflict"):
            gaps.append({"document_number": number, "date": day, "reason": "date_changed"})
            continue
        if number not in persisted:
            gaps.append({"document_number": number, "date": day, "reason": "not_persisted"})
            continue
        state = completeness.get(number)
        if not state:
            gaps.append({"document_number": number, "date": day, "reason": "no_report"})
        elif not state.get(domain):
            reason = (state.get("reasons") or {}).get(domain) or f"{domain} incomplete"
            gap = {"document_number": number, "date": day, "reason": str(reason)}
            if reason == WITHHELD_REDEN:
                gap.update({key: str(state[key]) for key in ("withheld_units", "withheld_reden") if state.get(key) is not None})
            gaps.append(gap)
    return gaps


def week_is_complete(week: Week | Month, completeness: Mapping[str, Mapping[str, Any]], domain: str) -> bool:
    """Every sitting of the period is there and complete for ``domain``;
    unknown sittings are not."""
    return bool(week.protocols or week.expected) and not period_gaps(week, completeness, domain)


COVERAGE_DOMAINS = ("votes", "speeches", "times")


def sitting_gaps(
    protocols: Sequence[Mapping[str, Any]],
    completeness: Mapping[str, Mapping[str, Any]],
    catalog: SittingCatalog | None,
    *,
    lower_bound: str | None = None,
) -> dict[str, dict[str, Any]]:
    """document_number -> {"date", "reasons": {domain: reason}} for every judged
    sitting that is missing or not fully acquired.

    ``domain`` is "dossier" for a sitting with no protocol in the store
    (``not_persisted``) or none to judge (``no_report``), else "votes" or
    "speeches" with the report's own reason. This is the list a backfill
    works through. Empty without an authoritative catalog: nothing can be
    judged then, and the caller says so. ``lower_bound``: see expected_sittings.
    """
    if catalog is None or not catalog.authoritative:
        return {}
    persisted = {str(p["document_number"]): p for p in protocols}
    listed = {s["document_number"]: s for s in expected_sittings(protocols, catalog, lower_bound=lower_bound)}
    # Dates are compared against the whole catalog, not the judged range: DIP
    # may have moved a stored sitting to before the range starts.
    dated = {s["document_number"]: s["date"] for s in catalog.sittings}
    gaps: dict[str, dict[str, Any]] = {}
    for number in {*persisted, *listed}:
        reasons: dict[str, str] = {}
        if number in persisted and number in dated and dated[number] != str(persisted[number]["date"])[:10]:
            reasons["dossier"] = "date_changed"
        elif number not in persisted:
            reasons["dossier"] = "not_persisted"
        elif not completeness.get(number):
            reasons["dossier"] = "no_report"
        else:
            state = completeness[number]
            for domain in COVERAGE_DOMAINS:
                if not state.get(domain):
                    reasons[domain] = str((state.get("reasons") or {}).get(domain) or f"{domain} incomplete")
        if reasons:
            source = persisted.get(number) or listed[number]
            gaps[number] = {"date": str(source["date"])[:10], "reasons": reasons}
    return dict(sorted(gaps.items(), key=lambda item: (item[1]["date"], item[0])))


def incomplete_periods(
    protocols: Sequence[Mapping[str, Any]],
    completeness: Mapping[str, Mapping[str, Any]],
    catalog: SittingCatalog | None,
) -> list[dict[str, Any]]:
    """Every week and month with a gap in some coverage domain, oldest first,
    each with the sittings that keep it from being complete."""
    if catalog is None or not catalog.authoritative:
        return []
    weeks, months = build_periods(protocols, catalog)
    result: list[dict[str, Any]] = []
    for period in (*weeks, *months):
        sittings: dict[str, dict[str, Any]] = {}
        for domain in COVERAGE_DOMAINS:
            for gap in period_gaps(period, completeness, domain):
                entry = sittings.setdefault(
                    gap["document_number"],
                    {"document_number": gap["document_number"], "date": gap["date"], "reasons": {}},
                )
                # A sitting with no dossier is missing for every domain at
                # once; say it once, under "dossier", as sitting_gaps does.
                if gap["reason"] in ("not_persisted", "no_report", "date_changed"):
                    entry["reasons"]["dossier"] = gap["reason"]
                else:
                    entry["reasons"][domain] = gap["reason"]
        if sittings:
            result.append(
                {
                    "period_kind": period.period_kind,
                    "period_key": period.period_key,
                    "sittings": sorted(sittings.values(), key=lambda s: (s["date"], s["document_number"])),
                }
            )
    return result


_GAP_DOMAIN_TEXT = {
    "votes": "Abstimmungen nicht vollständig erfasst",
    "speeches": "Reden nicht erfasst",
    "times": "Sitzungszeiten nicht erfasst",
}


def gap_note(gaps: Sequence[Mapping[str, str]], domain: str, *, shown: int = 2) -> str:
    """The German clause a withheld cell shows: which sitting is missing."""
    parts: list[str] = []
    for gap in gaps[:shown]:
        number, reason = gap["document_number"], gap["reason"]
        if reason == "not_persisted":
            parts.append(f"Sitzung {number} ({gap['date']}) fehlt")
        elif reason == "no_report":
            parts.append(f"Sitzung {number}: kein Bericht")
        elif reason == "date_changed":
            parts.append(f"Sitzung {number}: Datum laut DIP geändert")
        elif reason == WITHHELD_REDEN:
            # The withheld Reden where there are some (owner decision 2026-12-14);
            # where every withheld unit would be something else, how many units.
            # A count not recorded is not guessed at.
            units, reden = gap.get("withheld_units") or None, gap.get("withheld_reden") or None
            if reden is not None and reden != "0":
                parts.append(f"Sitzung {number}: {reden} {'Rede' if reden == '1' else 'Reden'} zurückgehalten")
            elif units is not None:
                noun = "Einheit" if units == "1" else "Einheiten"
                parts.append(f"Sitzung {number}: {units} {noun} zurückgehalten" + (", keine Rede" if reden == "0" else ""))
            else:
                parts.append(f"Sitzung {number}: Einheiten zurückgehalten")
        elif reason in (CUT_PROTOCOL, CUT_PROTOCOL_UNINDEXED):
            parts.append(f"Sitzung {number}: Protokolldatei abgebrochen")
        elif reason == NO_SITTING_TIMES:
            parts.append(f"Sitzung {number}: Beginn oder Ende nicht im Protokoll")
        else:
            parts.append(f"Sitzung {number}: {_GAP_DOMAIN_TEXT[domain]}")
    if len(gaps) > shown:
        parts.append(f"und {len(gaps) - shown} weitere")
    return ", ".join(parts)


def gap_notes(
    protocols: Sequence[Mapping[str, Any]],
    completeness: Mapping[str, Mapping[str, Any]],
    catalog: SittingCatalog | None,
) -> dict[tuple[str, str, str], str]:
    """(period_kind, period_key, coverage domain) -> the note for that period.

    Without an authoritative catalog every period is incomplete and the note
    says why, so a cell never reads as merely "unvollständig".
    """
    weeks, months = build_periods(protocols, catalog)
    notes: dict[tuple[str, str, str], str] = {}
    authoritative = catalog is not None and catalog.authoritative
    for period in (*weeks, *months):
        for domain in COVERAGE_DOMAINS:
            if not authoritative:
                notes[(period.period_kind, period.period_key, domain)] = (
                    "kein vollständiger DIP-Katalog zwischengespeichert (Online-Update nötig)"
                )
                continue
            gaps = period_gaps(period, completeness, domain)
            if gaps:
                notes[(period.period_kind, period.period_key, domain)] = gap_note(gaps, domain)
    return notes


# ---------------------------------------------------------------------------
# Observation, percentile, baseline, selection, receipts (pure)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Observation:
    value: float
    denominator: int | None
    row: dict[str, Any]
    week_n: int
    #: Every row the observation rests on, lowest id first. An extreme metric
    #: cites one row; a counting metric (erste-reden) cites all of them.
    rows: tuple[dict[str, Any], ...] = ()


def _id_sort_key(value: Any) -> tuple[int, Any]:
    text = str(value)
    return (0, int(text)) if text.isdigit() else (1, text)


def ensure_canonical(conn: sqlite3.Connection) -> None:
    """Materialize the persisted source-record -> person map for metric SQL."""
    require_current_schema(conn)
    assignments = dict(conn.execute("SELECT id, person_id FROM mps"))
    if conn.execute("SELECT 1 FROM sqlite_temp_master WHERE type='table' AND name='mp_canonical'").fetchone():
        if dict(conn.execute("SELECT mp_id, canonical_id FROM temp.mp_canonical")) == assignments:
            return
    conn.execute("DROP TABLE IF EXISTS temp.mp_canonical")
    conn.execute("CREATE TEMP TABLE mp_canonical (mp_id TEXT PRIMARY KEY NOT NULL, canonical_id TEXT NOT NULL)")
    conn.executemany("INSERT INTO mp_canonical VALUES (?, ?)", sorted(assignments.items()))


def candidate_rows(conn: sqlite3.Connection, metric: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Run the metric's SQL once; rows keyed by protocol id."""
    ensure_canonical(conn)
    try:
        rows = conn.execute(metric["sql"]).fetchall()
    except sqlite3.Error as exc:
        raise FactsError(f"facts: metric {metric['id']} failed: {exc}") from exc
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        entry = dict(row)
        grouped.setdefault(str(entry["protocol_id"]), []).append(entry)
    return grouped


def observe(metric: Mapping[str, Any], rows: Iterable[Mapping[str, Any]]) -> Observation | None:
    """The period's observation, or None when it has no candidate row.

    ``aggregation`` "extreme" takes the max or min row and a row-level tie
    cites the lowest id; "count" takes how many rows the period has and cites
    every one of them; "grouped_extreme" (T11) sums each row's ``value`` by
    its ``group_id`` across the whole period first, then takes the max/min
    *group* -- see ``_observe_grouped_extreme``.
    """
    candidates = [dict(row) for row in rows if row.get("value") is not None]
    aggregation = metric.get("aggregation")
    if not candidates:
        # A "count" metric's zero is a real observation (this period was
        # fully queried and genuinely had none), not "unmeasured" - the
        # caller's completeness check already gates whether the period's
        # data was actually acquired. Every other aggregation has no
        # meaningful zero (there is no candidate to be the extreme/group),
        # so None ("unmeasured") is still correct there.
        if aggregation != "count":
            return None
        return Observation(value=0.0, denominator=None, row={}, week_n=0, rows=())
    ordered = sorted(candidates, key=lambda row: _id_sort_key(row["id"]))
    if aggregation == "count":
        return Observation(
            value=float(len(ordered)),
            denominator=None,
            row=ordered[0],
            week_n=len(ordered),
            rows=tuple(ordered),
        )
    if aggregation == "grouped_extreme":
        return _observe_grouped_extreme(metric, ordered)
    sign = -1 if metric["direction"] == "max" else 1
    best = min(ordered, key=lambda row: (sign * float(row["value"]), _id_sort_key(row["id"])))
    denominator = best.get("denominator")
    return Observation(
        value=float(best["value"]),
        denominator=int(denominator) if denominator is not None else None,
        row=best,
        week_n=len(candidates),
        rows=(best,),
    )


def _observe_grouped_extreme(metric: Mapping[str, Any], ordered: list[dict[str, Any]]) -> Observation:
    """D25A's two monthly metrics group the period's candidate rows by an
    identity (an MP, a proceeding) and sum ``value`` across every row that
    shares it before comparing groups -- unlike "extreme", which compares
    single rows directly. Verified against the real store (D25A/T11): June
    2026 sums to Alexander Dobrindt at 40 Reden and the
    GKV-Beitragssatzstabilisierungsgesetz at 19.

    A tie between groups' summed ``value`` goes to the higher summed
    ``tie_value`` (present only on a metric that declares one; every group
    ties at 0 and falls through when it doesn't), then to the lowest
    ``tie_id`` any of its rows names (a row's own ``group_id`` when it names
    no ``tie_id``), reusing ``_id_sort_key`` exactly as a row-level "extreme"
    tie does.
    """
    sums: dict[str, float] = {}
    tie_sums: dict[str, float] = {}
    members: dict[str, list[dict[str, Any]]] = {}
    for row in ordered:
        gid = str(row["group_id"])
        sums[gid] = sums.get(gid, 0.0) + float(row["value"])
        tie_sums[gid] = tie_sums.get(gid, 0.0) + float(row.get("tie_value") or 0.0)
        members.setdefault(gid, []).append(row)
    sign = -1 if metric["direction"] == "max" else 1

    def group_key(gid: str) -> tuple[Any, ...]:
        tie_id = min((row.get("tie_id", gid) for row in members[gid]), key=_id_sort_key)
        return (sign * sums[gid], sign * tie_sums[gid], _id_sort_key(tie_id))

    best_gid = min(sums, key=group_key)
    # Within the winning group, the row with the largest individual value
    # leads -- position 0 for receipts() (a vote's Drucksachen pattern). A
    # counting metric's rows (aktivste-abgeordnete: value 1 each) all tie, so
    # this keeps their natural ascending-id order.
    group_rows = sorted(
        members[best_gid], key=lambda row: (-float(row["value"]), _id_sort_key(row["id"]))
    )
    return Observation(
        value=sums[best_gid],
        denominator=None,
        row=group_rows[0],
        week_n=len(sums),
        rows=tuple(group_rows),
    )


def percentile(value: float, prior: Iterable[float], direction: str) -> float | None:
    """Share of prior values strictly beaten in ``direction``; None without prior."""
    values = list(prior)
    if not values:
        return None
    if direction == "max":
        beaten = sum(1 for other in values if value > other)
    else:
        beaten = sum(1 for other in values if value < other)
    return beaten / len(values)


def format_percentile(value: float) -> str:
    """Floor to whole percent so a value short of the record never reads 100."""
    return str(int(math.floor(value * 100 + 1e-9)))


@dataclass(frozen=True)
class Baseline:
    kind: str
    entries: tuple[tuple[Week, float], ...]

    @property
    def values(self) -> list[float]:
        return [value for _, value in self.entries]

    @property
    def count(self) -> int:
        return len(self.entries)

    @property
    def from_week(self) -> Week | None:
        return self.entries[0][0] if self.entries else None

    @property
    def to_week(self) -> Week | None:
        return self.entries[-1][0] if self.entries else None


def baseline(
    history: Iterable[tuple[Week, float]],
    week: Week,
    min_history: int = MIN_HISTORY_WEEKS,
    *,
    force_all: bool = False,
) -> Baseline:
    """Prior observations of the same Wahlperiode, else all coverage (D5).

    ``history`` must already hold only periods strictly before ``week`` --
    the one caller (``compute``'s per-period loop) appends chronologically
    and calls this before appending the current period, so that invariant
    always holds by construction.
    """
    prior = list(history)
    same = [(w, value) for w, value in prior if w.wahlperiode == week.wahlperiode]
    if not force_all and len(same) >= min_history:
        return Baseline(kind="wp", entries=tuple(same))
    return Baseline(kind="all", entries=tuple(prior))


def coverage_starts(weeks: Iterable[Week]) -> dict[int, tuple[int, date]]:
    """Wahlperiode -> (lowest protocol number covered, first sitting date)."""
    starts: dict[int, tuple[int, date]] = {}
    for week in weeks:
        for protocol in week.protocols:
            number = protocol_number(protocol["document_number"])
            day = date.fromisoformat(str(protocol["date"])[:10])
            current = starts.get(week.wahlperiode)
            if current is None or (number, day) < current:
                starts[week.wahlperiode] = (number, day)
    return starts


def baseline_label(base: Baseline, week: Week, starts: Mapping[int, tuple[int, date]]) -> str:
    """"seit Beginn der 21. Wahlperiode" when the population's Wahlperiode is
    covered from its protocol 1, else "seit <Monat Jahr>" of the coverage
    start (WP20 starts at 20/14: "seit Januar 2022"). A ``wp`` baseline
    names the week's Wahlperiode, an ``all`` baseline the earliest covered
    one (D12)."""
    if not starts:
        return ""
    wp = week.wahlperiode if base.kind == "wp" else min(starts)
    number, day = starts[wp]
    if number == 1:
        return f"seit Beginn der {wp}. Wahlperiode"
    return f"seit {MONTHS_DE[day.month - 1]} {day.year}"


def withheld_reason(
    row: Mapping[str, Any],
    metric: Mapping[str, Any] | None = None,
    floor: float = PUBLICATION_FLOOR,
) -> str | None:
    """Why this fact is not posted, or None when it is.

    The relative floor (D20) is only the last gate. A metric may also set an
    absolute one: ``min_value``, below which the observation is an anecdote
    rather than a fact, and ``requires_topic``, for a card whose subject *is*
    the topic. Both were added on 2026-09-22 from the replay; both are registry
    data, so changing either is a one-line edit, not a rule change.
    """
    if row.get("value") is None:
        return WITHHELD_NO_OBSERVATION
    if not row.get("eligible") or row.get("percentile") is None:
        return WITHHELD_NOT_COMPARABLE
    if metric is None:
        metric = REGISTRY_BY_ID.get(str(row.get("metric_id")))
    if metric is not None:
        minimum = metric.get("min_value")
        if minimum is not None and float(row["value"]) < float(minimum):
            return WITHHELD_BELOW_MIN_VALUE
        if metric.get("requires_topic") and not (row.get("citation") or {}).get("topic"):
            return WITHHELD_NO_TOPIC
    if float(row["percentile"]) < floor:
        return WITHHELD_BELOW_FLOOR
    return None


def is_publishable(row: Mapping[str, Any], floor: float = PUBLICATION_FLOOR) -> bool:
    return withheld_reason(row, floor=floor) is None


def rank_period(
    rows: Iterable[MutableMapping[str, Any]],
    floor: float = PUBLICATION_FLOOR,
    metrics: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[MutableMapping[str, Any]]:
    """Set ``withheld``, ``publishable`` and ``rank`` on one period's rows in
    place (D21).

    Every publishable fact is posted; ``rank`` runs 1..n over them by
    percentile desc, then ``tie_rank`` asc. A withheld row keeps ``rank`` None
    and carries the reason, so the archive can say which gate applied instead
    of lumping every empty week into one "kein Fakt".
    """
    period_rows = list(rows)
    lookup = REGISTRY_BY_ID if metrics is None else metrics
    publishable: list[MutableMapping[str, Any]] = []
    for row in period_rows:
        reason = withheld_reason(row, lookup.get(str(row.get("metric_id"))), floor)
        row["withheld"] = reason
        row["publishable"] = int(reason is None)
        row["rank"] = None
        if row["publishable"]:
            publishable.append(row)
    publishable.sort(key=lambda row: (-float(row["percentile"]), int(row["tie_rank"])))
    for position, row in enumerate(publishable, start=1):
        row["rank"] = position
    return publishable


def is_synthetic_rede_id(rede_id: Any, protocol_id: Any) -> bool:
    """stable_ids.speech_rede_id() fills the rede_id when the XML carries no
    rede id; recognized here by its shared prefix format, which carries the
    protocol id as stable_ids.protocol_key normalises it."""
    return not rede_id or str(rede_id).startswith(f"{protocol_key(protocol_id)}{SYNTHETIC_REDE_ID_SEPARATOR}")


def _receipt(
    entity_kind: str,
    row: Mapping[str, Any],
    *,
    position: int,
    rede_id: Any = None,
    page: Any = None,
    page_quadrant: Any = None,
    official_url: Any = None,
) -> dict[str, Any]:
    return {
        "entity_kind": entity_kind,
        "source_entity_id": row.get("source_entity_id", row.get("id")),
        "document_number": row["document_number"],
        "rede_id": rede_id,
        "page": page,
        "page_quadrant": page_quadrant,
        "official_url": official_url,
        "position": position,
    }


def _speech_receipt(row: Mapping[str, Any], position: int) -> dict[str, Any]:
    """(document_number, rede_id), or the page anchor
    (document_number, page, page_quadrant) for a synthetic id (D14)."""
    synthetic = is_synthetic_rede_id(row.get("rede_id"), row.get("protocol_id"))
    return _receipt(
        "speech",
        row,
        position=position,
        rede_id=None if synthetic else row["rede_id"],
        page=row.get("page") if synthetic else None,
        page_quadrant=row.get("page_quadrant") if synthetic else None,
        official_url=row.get("pdf_url"),
    )


def receipts(
    metric: Mapping[str, Any],
    observation: Observation,
    documents: Iterable[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The fact's fact_sources rows, in ``position`` order.

    Every receipt cites a stable key, never a store row id, so a rebuilt store
    keeps pointing at the same primary source (D14). ``position`` 0 is the
    subject; anything after it is supporting material (a vote's Drucksachen,
    ordered by the lowest ``documents.id`` first).
    """
    kind = metric["receipt"]
    row = observation.row
    if kind == "speech":
        return [_speech_receipt(row, 0)]
    if kind == "speeches":
        return [_speech_receipt(entry, position) for position, entry in enumerate(observation.rows)]
    if kind == "agenda_item":
        return [
            _receipt(
                "agenda_item",
                row,
                position=0,
                page=row.get("page"),
                page_quadrant=row.get("page_quadrant"),
                official_url=row.get("pdf_url"),
            )
        ]
    if kind == "protocol":
        return [_receipt("protocol", row, position=0, official_url=row.get("pdf_url"))]
    if kind == "proceeding":
        # observation.rows is already lead-first (_observe_grouped_extreme
        # sorts each group by value desc): position 0 is the protocol
        # occurrence with the most speeches on this Vorgang, 1..n its other
        # occurrences that month -- a vote's Drucksachen pattern, entity_kind
        # "agenda_item" throughout so the page's generic protocol-link
        # rendering applies to every position.
        return [
            _receipt(
                "agenda_item",
                occurrence,
                position=position,
                page=occurrence.get("page"),
                page_quadrant=occurrence.get("page_quadrant"),
                official_url=occurrence.get("pdf_url"),
            )
            for position, occurrence in enumerate(observation.rows)
        ]
    if kind != "vote":
        raise FactsError(f"facts: metric {metric['id']} has unknown receipt kind {kind!r}")
    result = [_receipt("vote", row, position=0, official_url=row.get("detail_url"))]
    # Presentation order by the number, as a reader scans them; the receipt's
    # identity (fact_sources.id) does not depend on it.
    ordered = sorted(documents, key=lambda doc: (document_sort_key(doc["document_number"]), str(doc["id"])))
    for position, doc in enumerate(ordered, start=1):
        result.append(
            {
                "entity_kind": "document",
                "source_entity_id": doc["id"],
                "document_number": doc["document_number"],
                "rede_id": None,
                "page": None,
                "page_quadrant": None,
                "official_url": doc.get("url") or None,
                "position": position,
            }
        )
    return result


def vote_documents(conn: sqlite3.Connection, vote_id: Any) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in conn.execute(
            "SELECT d.id, d.document_number, d.url FROM vote_documents vd "
            "JOIN documents d ON d.id = vd.document_id WHERE vd.vote_id = ? ORDER BY d.document_number, d.id",
            (str(vote_id),),
        ).fetchall()
    ]


# ---------------------------------------------------------------------------
# The engine core: one row per metric per sitting week
# ---------------------------------------------------------------------------


def _citation(metric: Mapping[str, Any], observation: Observation) -> dict[str, Any]:
    """What the fact is *about*, for the replay and the sample cards.

    In-memory only: the store keeps the stable receipt keys (D2A/D14) and T6
    resolves the name, the Fraktion and the link at render time, so a rebuilt
    store never carries a stale display name.
    """
    row = observation.row
    citation: dict[str, Any] = {
        "id": row.get("id"),
        "document_number": row.get("document_number"),
    }
    kind = metric["receipt"]
    if kind in ("speech", "speeches"):
        citation.update(
            {
                "rede_id": row.get("rede_id"),
                "display_name": row.get("display_name"),
                "fraktion": speaker_party({"fraktion": row.get("fraktion"), "sprechrolle": row.get("sprechrolle")}),
                "topic": agenda_topic(row.get("proceeding_title"), row.get("heading")),
            }
        )
        if kind == "speeches":
            citation["speakers"] = [
                str(entry.get("display_name") or "Unbekannt") for entry in observation.rows
            ]
    elif kind == "agenda_item":
        citation.update(
            {
                "topic": agenda_topic(row.get("proceeding_title"), row.get("heading")),
                "heading": row.get("heading"),
                "speech_count": int(row.get("denominator") or 0),
            }
        )
    elif kind == "protocol":
        citation.update(
            {
                "date": row.get("date"),
                "sitzung_start": row.get("sitzung_start"),
                "sitzung_end": row.get("sitzung_end"),
            }
        )
    elif kind == "proceeding":
        citation.update(
            {
                "title": row.get("title"),
                "proceeding_type": row.get("proceeding_type"),
                "occurrences": len(observation.rows),
            }
        )
    else:
        citation.update(
            {
                "title": row.get("title"),
                "date": row.get("date"),
                "yes_count": int(row.get("yes_count") or 0),
                "no_count": int(row.get("no_count") or 0),
                "denominator": int(row["denominator"]) if row.get("denominator") is not None else None,
            }
        )
    return citation


def compute(
    conn: sqlite3.Connection,
    registry: Iterable[Mapping[str, Any]],
    completeness: Mapping[str, Mapping[str, Any]],
    *,
    catalog: SittingCatalog | None,
    built: Iterable[str] = ("votes",),
    force_all: bool = False,
    floor: float = PUBLICATION_FLOOR,
    today: date | None = None,
) -> list[dict[str, Any]]:
    """All fact rows, oldest period first, metrics in tie_rank order.

    Each metric iterates the period list matching its own ``period_kind``
    (weeks for the six weekly metrics, months for T11's two, default "week"
    when a metric names none): the loop below reads "week"/"period"
    interchangeably, since Week and Month share every attribute it touches.

    ``force_all`` replays the rule with the all-coverage baseline everywhere
    (the A0 wp-vs-all comparison) and ``floor`` moves the publication floor;
    neither applies in a real build. ``today`` (defaults to the real date)
    gates month completeness: the still-running calendar month never counts
    as complete no matter how complete its sittings-so-far are, since a
    sitting later in the same month can still change its winner.

    ``catalog`` is what DIP lists. Periods are enumerated from it as well as
    from the store, so a week or month with no persisted sitting is still a
    (never complete) period, and a listed sitting the store lacks makes its
    period incomplete. Without an authoritative catalog no period can be
    judged and every one is incomplete (fail closed); pass
    ``SittingCatalog((), False)`` to say so explicitly.
    """
    try:
        require_current_speech_rules(conn)
    except RuntimeError as exc:
        raise FactsError(str(exc)) from exc
    registry = tuple(registry)
    validate_registry(registry)
    built_set = set(built)
    today = today or date.today()
    protocols = load_protocols(conn)
    weeks, months = build_periods(protocols, catalog)
    catalog_known = catalog is not None and catalog.authoritative
    starts = coverage_starts(weeks)
    periods_by_kind: dict[str, list[Any]] = {"week": weeks, "month": months}

    rows: list[dict[str, Any]] = []
    for metric in sorted(registry, key=lambda m: int(m["tie_rank"])):
        if metric.get("depends_on") and metric["depends_on"] not in built_set:
            continue
        periods = periods_by_kind[metric.get("period_kind", "week")]
        candidates = candidate_rows(conn, metric)
        history: list[tuple[Any, float]] = []
        for period in periods:
            complete = catalog_known and week_is_complete(period, completeness, metric["coverage"])
            if period.period_kind == "month" and period.key >= (today.year, today.month):
                complete = False
            row: dict[str, Any] = {
                "metric_id": metric["id"],
                "metric_version": metric["version"],
                "tie_rank": metric["tie_rank"],
                "direction": metric["direction"],
                "period_kind": period.period_kind,
                "period_key": period.period_key,
                "iso_year": period.key[0] if period.period_kind == "week" else None,
                "iso_week": period.key[1] if period.period_kind == "week" else None,
                "week": period.label,
                "wahlperiode": period.wahlperiode,
                "complete": int(complete),
                "week_n": None,
                "value": None,
                "denominator": None,
                "baseline_kind": None,
                "baseline_count": None,
                "baseline_from": None,
                "baseline_to": None,
                "baseline_label": None,
                "percentile": None,
                "eligible": 0,
                "withheld": WITHHELD_NO_OBSERVATION,
                "publishable": 0,
                "rank": None,
                "citation": None,
                "receipts": [],
            }
            if complete:
                period_rows_raw = [r for pid in period.protocol_ids for r in candidates.get(pid, [])]
                observation = observe(metric, period_rows_raw)
                # D12: how many observations the period's value was chosen
                # from. A candidate row whose value is NULL (a vote with no
                # member rows, a protocol whose XML names no sitting times)
                # is not an observation and does not count.
                row["week_n"] = observation.week_n if observation is not None else 0
                if observation is not None:
                    base = baseline(history, period, int(metric["min_history_weeks"]), force_all=force_all)
                    pct = percentile(observation.value, base.values, metric["direction"])
                    row.update(
                        {
                            "value": observation.value,
                            "denominator": observation.denominator,
                            "baseline_kind": base.kind,
                            "baseline_count": base.count,
                            "baseline_from": base.from_week.label if base.from_week else None,
                            "baseline_to": base.to_week.label if base.to_week else None,
                            "baseline_label": baseline_label(base, period, starts),
                            "percentile": pct,
                            "eligible": int(base.count >= int(metric["min_history_weeks"])),
                            "citation": _citation(metric, observation),
                        }
                    )
                    documents = (
                        vote_documents(conn, observation.row["id"])
                        if metric["receipt"] == "vote"
                        else ()
                    )
                    row["receipts"] = receipts(metric, observation, documents)
                    history.append((period, observation.value))
            rows.append(row)

    by_period: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        by_period.setdefault((row["period_kind"], row["period_key"]), []).append(row)
    metrics_by_id = {str(metric["id"]): metric for metric in registry}
    for period_rows in by_period.values():
        rank_period(period_rows, floor, metrics_by_id)
    # period_key sorts chronologically within a period_kind for both weeks
    # ("2026-W37") and months ("2026-06"); iso_year/iso_week are None for a
    # month row, which tuple comparison would choke on if it ever had to
    # order two unequal None-bearing rows against each other.
    rows.sort(key=lambda r: (r["period_kind"], r["period_key"], r["tie_rank"]))
    return rows


# ---------------------------------------------------------------------------
# Persistence (T5): the three tables, the snapshot diff, the single-transaction
# replace and the changed-winners report.
#
# D1A/D14: the engine computes every row in memory on every build and writes
# only when the three-table snapshot differs. That no-write guarantee is what
# keeps an --offline rebuild from re-hashing a 291 MB store and re-exporting
# the CSVs for nothing. The three tables change as one unit: any difference
# replaces all three inside one transaction, so a crash mid-write leaves the
# previous rows intact.
# ---------------------------------------------------------------------------


FACTS_TABLES = ("fact_metrics", "facts", "fact_sources")

# D3A: the engine owns this schema. Nothing else creates these tables, and
# nothing has been persisted yet, so there is no migration path - only
# CREATE TABLE IF NOT EXISTS. "rank" is quoted because it doubles as a window
# function name.
FACTS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS fact_metrics (
      id TEXT PRIMARY KEY NOT NULL,
      version INTEGER NOT NULL,
      title TEXT NOT NULL,
      unit TEXT NOT NULL,
      direction TEXT NOT NULL,
      aggregation TEXT NOT NULL,
      sql TEXT NOT NULL,
      sql_sha256 TEXT NOT NULL,
      min_history_weeks INTEGER NOT NULL,
      tie_rank INTEGER NOT NULL,
      depends_on TEXT,
      caveat TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS facts (
      id TEXT PRIMARY KEY NOT NULL,
      metric_id TEXT NOT NULL REFERENCES fact_metrics(id) ON DELETE CASCADE,
      metric_version INTEGER NOT NULL,
      period_kind TEXT NOT NULL,
      period_key TEXT NOT NULL,
      iso_year INTEGER,
      iso_week INTEGER,
      wahlperiode INTEGER NOT NULL,
      complete INTEGER NOT NULL,
      week_n INTEGER,
      value REAL,
      denominator INTEGER,
      baseline_kind TEXT,
      baseline_count INTEGER,
      baseline_from TEXT,
      baseline_to TEXT,
      baseline_label TEXT,
      percentile REAL,
      eligible INTEGER NOT NULL,
      withheld TEXT,
      publishable INTEGER NOT NULL,
      "rank" INTEGER,
      UNIQUE(metric_id, period_kind, period_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact_sources (
      id TEXT PRIMARY KEY NOT NULL,
      source_entity_id TEXT NOT NULL,
      fact_id TEXT NOT NULL REFERENCES facts(id) ON DELETE CASCADE,
      entity_kind TEXT NOT NULL,
      document_number TEXT,
      rede_id TEXT,
      page INTEGER,
      page_quadrant TEXT,
      official_url TEXT,
      position INTEGER NOT NULL,
      UNIQUE (fact_id, source_entity_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_facts_period ON facts(period_kind, period_key)",
    "CREATE INDEX IF NOT EXISTS idx_facts_publishable ON facts(publishable, period_key)",
)

_METRIC_COLUMNS = (
    "id", "version", "title", "unit", "direction", "aggregation", "sql",
    "sql_sha256", "min_history_weeks", "tie_rank", "depends_on", "caveat",
)
_FACT_COLUMNS = (
    "metric_id", "metric_version", "period_kind", "period_key", "iso_year", "iso_week",
    "wahlperiode", "complete", "week_n", "value", "denominator", "baseline_kind",
    "baseline_count", "baseline_from", "baseline_to", "baseline_label", "percentile",
    "eligible", "withheld", "publishable", "rank",
)
_SOURCE_COLUMNS = (
    "entity_kind", "document_number", "rede_id", "page", "page_quadrant",
    "official_url", "source_entity_id", "position",
)


def _quoted(columns: Sequence[str]) -> str:
    """Column list for a statement; "rank" needs the quotes."""
    return ", ".join(f'"{column}"' for column in columns)


#: The columns each table must have for the engine to read or write it.
_EXPECTED_COLUMNS = {
    "fact_metrics": _METRIC_COLUMNS,
    "facts": ("id",) + _FACT_COLUMNS,
    "fact_sources": ("id", "fact_id") + _SOURCE_COLUMNS,
}


def _columns_of(conn: sqlite3.Connection, table: str) -> set[str] | None:
    """The table's column names, or None when it does not exist."""
    if not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone():
        return None
    return {str(list(row)[1]) for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_tables(conn: sqlite3.Connection) -> None:
    """Create the three tables, dropping any left over from an older schema.

    The engine is the only writer and rewrites all three as one unit, so a
    table whose columns no longer match is worth nothing: dropping it is
    cheaper and safer than a migration, and the next write refills it. This is
    what keeps a store built by an earlier revision of the registry from
    failing the build with "no such column".
    """
    for table, expected in _EXPECTED_COLUMNS.items():
        columns = _columns_of(conn, table)
        if columns is not None and columns != set(expected):
            conn.execute(f"DROP TABLE {table}")
    for statement in FACTS_SCHEMA:
        conn.execute(statement)


def tables_exist(conn: sqlite3.Connection) -> bool:
    """True when all three tables exist *with the current schema*. A store
    written by an older registry reads as empty, so the engine rewrites it
    instead of reading columns that are no longer there."""
    return all(
        _columns_of(conn, table) == set(expected)
        for table, expected in _EXPECTED_COLUMNS.items()
    )


def metric_row(metric: Mapping[str, Any], coverage: str | None = None) -> list[Any]:
    """One fact_metrics row. ``coverage`` (coverage_label of the store) fills the
    caveat's coverage slot, so the stored and exported caveat reads as the cards do."""
    return [
        str(metric["id"]),
        int(metric["version"]),
        str(metric["title"]),
        str(metric["unit"]),
        str(metric["direction"]),
        str(metric["aggregation"]),
        str(metric["sql"]),
        sql_sha256(metric),
        int(metric["min_history_weeks"]),
        int(metric["tie_rank"]),
        metric.get("depends_on"),
        fill_caveat(metric.get("caveat"), coverage),
    ]


def _fact_values(row: Mapping[str, Any]) -> list[Any]:
    values: list[Any] = []
    for column in _FACT_COLUMNS:
        value = row.get(column)
        if column in ("value", "percentile"):
            values.append(None if value is None else float(value))
        elif column in ("metric_version", "iso_year", "iso_week", "wahlperiode", "complete",
                        "week_n", "denominator", "baseline_count", "eligible", "publishable", "rank"):
            values.append(None if value is None else int(value))
        else:
            values.append(None if value is None else str(value))
    return values


def _source_values(receipt: Mapping[str, Any]) -> list[Any]:
    return [
        str(receipt["entity_kind"]),
        None if receipt.get("document_number") is None else str(receipt["document_number"]),
        None if receipt.get("rede_id") is None else str(receipt["rede_id"]),
        None if receipt.get("page") is None else int(receipt["page"]),
        None if receipt.get("page_quadrant") is None else str(receipt["page_quadrant"]),
        None if receipt.get("official_url") is None else str(receipt["official_url"]),
        receipt.get("source_entity_id") or stable_key("source-reference", receipt["entity_kind"], receipt.get("document_number"), receipt.get("rede_id"), receipt.get("page"), receipt.get("page_quadrant"), receipt.get("official_url")),
        int(receipt["position"]),
    ]


def snapshot_from_rows(
    registry: Iterable[Mapping[str, Any]], rows: Iterable[Mapping[str, Any]], *, coverage: str | None = None
) -> dict[str, list[list[Any]]]:
    """The three tables as one comparable value.

    ``fact_sources`` is keyed by the fact's natural key rather than by the
    surrogate ``fact_id``, so a snapshot read back from the store compares
    equal to one built in memory even though the row ids differ.
    """
    facts_rows: list[list[Any]] = []
    source_rows: list[list[Any]] = []
    # One fixed order on both sides of the diff: an in-memory snapshot and one
    # read back from the store have to compare equal row for row.
    for row in sorted(rows, key=lambda r: (r["period_kind"], r["period_key"], str(r["metric_id"]))):
        key = [str(row["period_kind"]), str(row["period_key"]), str(row["metric_id"])]
        facts_rows.append(_fact_values(row))
        for receipt in sorted(row.get("receipts") or [], key=lambda r: int(r["position"])):
            source_rows.append(key + _source_values(receipt))
    return {
        "fact_metrics": [metric_row(metric, coverage) for metric in sorted(registry, key=lambda m: str(m["id"]))],
        "facts": facts_rows,
        "fact_sources": source_rows,
    }


def read_snapshot(conn: sqlite3.Connection) -> dict[str, list[list[Any]]] | None:
    """The stored snapshot in the same shape, or None when the tables are
    missing (a fresh store, or one rebuilt by an online build)."""
    # A superset is fine here (extra columns never hide a row); a missing column means another layout, which is not carried over.
    expected_columns = {"fact_metrics": _METRIC_COLUMNS, "facts": ("id",) + _FACT_COLUMNS, "fact_sources": ("fact_id",) + _SOURCE_COLUMNS}
    if not all(set(expected) <= (_columns_of(conn, table) or set()) for table, expected in expected_columns.items()):
        return None
    metrics = [
        list(row)
        for row in conn.execute(
            f"SELECT {_quoted(_METRIC_COLUMNS)} FROM fact_metrics ORDER BY id"
        ).fetchall()
    ]
    metric_id_at = _FACT_COLUMNS.index("metric_id")
    kind_at = _FACT_COLUMNS.index("period_kind")
    key_at = _FACT_COLUMNS.index("period_key")
    facts_rows: list[list[Any]] = []
    keys: dict[Any, list[Any]] = {}
    for row in conn.execute(f"SELECT id, {_quoted(_FACT_COLUMNS)} FROM facts").fetchall():
        values = list(row)[1:]
        facts_rows.append(values)
        keys[list(row)[0]] = [
            str(values[kind_at]), str(values[key_at]), str(values[metric_id_at])
        ]
    source_rows = []
    for row in conn.execute(f"SELECT fact_id, {_quoted(_SOURCE_COLUMNS)} FROM fact_sources"):
        if row[0] in keys:
            source_rows.append(keys[row[0]] + list(row)[1:])
    facts_rows.sort(key=lambda values: (values[kind_at], values[key_at], str(values[metric_id_at])))
    source_rows.sort(key=lambda values: (values[0], values[1], values[2], int(values[-1])))
    return {"fact_metrics": metrics, "facts": facts_rows, "fact_sources": source_rows}


def _comparable(snapshot: Mapping[str, list[list[Any]]] | None) -> str | None:
    if snapshot is None:
        return None
    return json.dumps(snapshot, ensure_ascii=False, sort_keys=True, default=str)


def write_snapshot(conn: sqlite3.Connection, snapshot: Mapping[str, list[list[Any]]]) -> None:
    """Replace all three tables in one transaction (D14).

    The tables are created first, outside the transaction, because SQLite's
    Python driver does not enrol DDL in the implicit one; every row the site
    reads is written inside it, so a crash leaves the previous rows intact --
    except in the one case ensure_tables() itself already documents: a
    registry schema change makes it DROP and recreate a table (its own
    autocommitting DDL, ahead of this transaction), and a crash in that
    narrow window leaves that table empty rather than reverted. The next
    build's read_snapshot() sees the now-matching-but-empty tables, diffs
    them against a full recompute, and rewrites everything -- self-healing,
    at the cost of one build's archive rendering empty.
    """
    ensure_tables(conn)
    metric_sql = (
        f"INSERT INTO fact_metrics({_quoted(_METRIC_COLUMNS)}) "
        f"VALUES ({', '.join('?' * len(_METRIC_COLUMNS))})"
    )
    fact_sql = (
        f"INSERT INTO facts(id, {_quoted(_FACT_COLUMNS)}) "
        f"VALUES ({', '.join('?' * (len(_FACT_COLUMNS) + 1))})"
    )
    source_sql = (
        f"INSERT INTO fact_sources(id, fact_id, {_quoted(_SOURCE_COLUMNS)}) "
        f"VALUES ({', '.join('?' * (len(_SOURCE_COLUMNS) + 2))})"
    )
    metric_id_at = _FACT_COLUMNS.index("metric_id")
    kind_at = _FACT_COLUMNS.index("period_kind")
    key_at = _FACT_COLUMNS.index("period_key")
    entity_at = _SOURCE_COLUMNS.index("source_entity_id")
    sources_by_key: dict[tuple[str, str, str], list[list[Any]]] = {}
    for values in snapshot["fact_sources"]:
        sources_by_key.setdefault(
            (str(values[0]), str(values[1]), str(values[2])), []
        ).append(values[3:])
    with conn:
        conn.execute("DELETE FROM fact_sources")
        conn.execute("DELETE FROM facts")
        conn.execute("DELETE FROM fact_metrics")
        conn.executemany(metric_sql, snapshot["fact_metrics"])
        for values in snapshot["facts"]:
            fact_id = stable_key("fact", values[metric_id_at], values[kind_at], values[key_at])
            conn.execute(fact_sql, [fact_id] + list(values))
            key = (str(values[kind_at]), str(values[key_at]), str(values[metric_id_at]))
            for source in sources_by_key.get(key, []):
                source_key = source[entity_at]
                conn.execute(source_sql, [stable_key("fact-source", fact_id, source_key), fact_id] + source)


def load_facts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every stored fact with its receipts, oldest period first.

    Returns [] when the tables do not exist, so a render of a store that has
    never seen the engine shows an empty archive instead of crashing (D3A).
    """
    if not tables_exist(conn):
        return []
    rows = [
        dict(row)
        for row in conn.execute(
            f"SELECT id, {_quoted(_FACT_COLUMNS)} FROM facts "
            'ORDER BY period_kind, iso_year, iso_week, period_key, "rank" IS NULL, "rank", metric_id'
        ).fetchall()
    ]
    by_id = {row["id"]: row for row in rows}
    for row in rows:
        row["receipts"] = []
    for source in conn.execute(
        f"SELECT fact_id, {_quoted(_SOURCE_COLUMNS)} FROM fact_sources ORDER BY fact_id, position"
    ).fetchall():
        parent = by_id.get(source["fact_id"])
        if parent is not None:
            parent["receipts"].append({key: source[key] for key in _SOURCE_COLUMNS})
    return rows


def load_metrics(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    if not tables_exist(conn):
        return []
    return [
        dict(row)
        for row in conn.execute(
            f"SELECT {_quoted(_METRIC_COLUMNS)} FROM fact_metrics ORDER BY tie_rank"
        ).fetchall()
    ]


#: Columns identifying a fact_sources row: the fact's natural key (period_kind,
#: period_key, metric_id) followed by the receipt columns proper.
_SOURCE_KEY_COLUMNS = ("period_kind", "period_key", "metric_id") + _SOURCE_COLUMNS


def _leads(snapshot: Mapping[str, list[list[Any]]]) -> dict[tuple[str, str, str], tuple[Any, ...]]:
    """(period_kind, period_key, metric_id) -> the position-0 receipt's stable
    identity. A data correction can reattribute a published fact to a
    different speech or vote without changing its rank or value (a fixed
    mp_id, a corrected citation join); comparing this alongside them is what
    makes that class of correction show up as a changed winner. A vote has no
    rede_id or page, so its ``official_url`` is what tells two votes of one
    sitting apart."""
    index = {column: position for position, column in enumerate(_SOURCE_KEY_COLUMNS)}
    leads: dict[tuple[str, str, str], tuple[Any, ...]] = {}
    for values in snapshot["fact_sources"]:
        if int(values[index["position"]]) != 0:
            continue
        key = (
            str(values[index["period_kind"]]),
            str(values[index["period_key"]]),
            str(values[index["metric_id"]]),
        )
        leads[key] = tuple(
            values[index[column]]
            for column in (
                "entity_kind", "document_number", "rede_id", "page", "page_quadrant", "official_url"
            )
        )
    return leads


def _posted(snapshot: Mapping[str, list[list[Any]]]) -> dict[tuple[str, str], list[tuple[Any, ...]]]:
    """period -> its posted facts as (rank, metric_id, value, lead receipt
    identity), rank order."""
    index = {column: position for position, column in enumerate(_FACT_COLUMNS)}
    leads = _leads(snapshot)
    posted: dict[tuple[str, str], list[tuple[Any, ...]]] = {}
    for values in snapshot["facts"]:
        if not values[index["publishable"]]:
            continue
        period_kind = str(values[index["period_kind"]])
        period_key = str(values[index["period_key"]])
        metric_id = str(values[index["metric_id"]])
        posted.setdefault((period_kind, period_key), []).append(
            (
                values[index["rank"]],
                metric_id,
                values[index["value"]],
                leads.get((period_kind, period_key, metric_id), ()),
            )
        )
    for entries in posted.values():
        entries.sort(key=lambda entry: (entry[0], entry[1]))
    return posted


def changed_winners(
    previous: Mapping[str, list[list[Any]]] | None,
    current: Mapping[str, list[list[Any]]],
) -> list[str]:
    """Periods whose posted facts differ from the stored ones (D11).

    "Spätere Wochen ändern frühere Karten nicht; Datenkorrekturen können es" is
    the guarantee the Methodik page states, and this is the line in the build
    log that proves it when a correction does.
    """
    if previous is None:
        return []
    before = _posted(previous)
    after = _posted(current)
    lines: list[str] = []
    for key in sorted(set(before) | set(after)):
        was, now = before.get(key, []), after.get(key, [])
        if was == now:
            continue
        lines.append(
            f"{key[1]}: {_posted_text(was)} -> {_posted_text(now)}"
        )
    return lines


def _lead_text(lead: Sequence[Any]) -> str:
    """The lead receipt's identity as a reader can look it up: the vote's
    official page, or the sitting plus Rede id and page."""
    if not lead:
        return ""
    kind, document_number, rede_id, page, _quadrant, official_url = lead
    parts = [str(kind), str(document_number)] if document_number else [str(kind)]
    if rede_id:
        parts.append(str(rede_id))
    if page:
        parts.append(f"S. {page}")
    if official_url:
        parts.append(str(official_url))
    return " ".join(parts)


def _posted_text(entries: Sequence[tuple[Any, ...]]) -> str:
    if not entries:
        return "kein Fakt"
    return ", ".join(
        f"{metric_id} ({value:g})" + (f" [{_lead_text(lead)}]" if lead else "")
        for _, metric_id, value, lead in entries
    )


def compute_and_store(
    conn: sqlite3.Connection,
    registry: Iterable[Mapping[str, Any]] = REGISTRY,
    completeness: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    catalog: SittingCatalog | None,
    built: Iterable[str] = ("votes",),
    out=sys.stderr,
    today: date | None = None,
    write: Callable[[Mapping[str, list[list[Any]]]], None] | None = None,
) -> dict[str, Any]:
    """Compute every fact and write the three tables when they changed.

    Writes nothing when the snapshot is unchanged (the store's mtime stays put
    and the Daten export's skip rule holds). ``write`` replaces the in-place ``write_snapshot(conn, ...)``,
    so a caller holding a read-only connection to a published store can write
    the snapshot into a staged copy instead. A metric whose SQL raises aborts
    the build naming the metric, via FactsError.
    """
    registry = tuple(registry)
    ensure_canonical(conn)
    if catalog is None or not catalog.authoritative:
        print(
            "warning: [facts] no authoritative sitting catalog is cached, so no period can be judged complete "
            "and no Fakt can be posted. Fix: run an online update (it fetches the whole DIP catalog). "
            "Docs: README.md#backfill-incomplete-sittings",
            file=out,
        )
    stored = load_protocols(conn)
    if catalog is not None and catalog.authoritative and stored:
        # A catalog entry that cannot be placed in a period is never judged.
        # Old Sonderdrucke ("SDr 1989/06") are expected; one dated inside the
        # judged range is a listed sitting nobody can see.
        first_day = min((str(p.get("date") or "")[:10] for p in stored if p.get("date")), default="")
        hidden = (
            [f"{number} ({day})" for number, day in catalog.unusable_rows if day and day >= first_day]
            if first_day
            else []
        )
        if hidden:
            print(
                f"warning: [facts] {len(hidden)} catalog entries inside the judged range have no usable document "
                f"number and are not judged: {', '.join(hidden[:5])}",
                file=out,
            )
    rows = compute(
        conn, registry, completeness if completeness is not None else {}, catalog=catalog, built=built, today=today
    )
    snapshot = snapshot_from_rows(registry, rows, coverage=coverage_label(conn))
    posted = sum(1 for row in rows if row["publishable"])
    periods = {(row["period_kind"], row["period_key"]) for row in rows}
    report: dict[str, Any] = {
        "rows": rows,
        "periods": len(periods),
        "posted": posted,
        "periods_with_a_fact": len({(r["period_kind"], r["period_key"]) for r in rows if r["publishable"]}),
        "written": False,
        "changed_winners": [],
        # What keeps a period from being complete: the sittings a backfill has
        # to acquire, and the weeks/months they hold back.
        "sitting_gaps": sitting_gaps(load_protocols(conn), completeness or {}, catalog),
        "incomplete_periods": incomplete_periods(load_protocols(conn), completeness or {}, catalog),
    }
    previous = read_snapshot(conn)
    if _comparable(previous) == _comparable(snapshot):
        print(f"facts: unchanged ({posted} Fakten in {len(periods)} Perioden), store untouched", file=out)
        return report
    report["changed_winners"] = changed_winners(previous, snapshot)
    if write is None:
        write_snapshot(conn, snapshot)
    else:
        write(snapshot)
    report["written"] = True
    print(
        f"facts: wrote {len(snapshot['facts'])} rows, {posted} Fakten in "
        f"{report['periods_with_a_fact']} von {len(periods)} Perioden",
        file=out,
    )
    for line in report["changed_winners"]:
        print(f"facts: changed winner {line}", file=out)
    return report

# ---------------------------------------------------------------------------
# Card copy (D12) and the SVG card (D7)
#
# The sample cards the replay writes; T6 owns the site's own copy. Each metric
# contributes a headline number, the subject line and the phrase that names its
# comparison population - "wöchentlich knappsten Abstimmungen" is not the same
# population as "wöchentlichen Spitzenreden", and saying so is D12.
# ---------------------------------------------------------------------------


#: metric_id -> the plural noun the percentile is measured against (D12).
POPULATION_PHRASES = {
    "knappste-abstimmung": ("knapper als", "der wöchentlich knappsten Abstimmungen"),
    "meiste-abweichler": ("mehr als bei", "der wöchentlich abweichungsreichsten Abstimmungen"),
    "laengste-debatte": ("länger als", "der wöchentlichen Spitzendebatten"),
    "laengste-rede": ("länger als", "der wöchentlichen Spitzenreden"),
    "laengste-sitzung": ("länger als", "der wöchentlich längsten Sitzungen"),
    "erste-reden": ("mehr als in", "der Wochen mit Sitzung"),
    "aktivste-abgeordnete": ("mehr als", "der monatlich aktivsten Abgeordneten"),
    "meistdiskutierter-vorgang": ("mehr als bei", "der monatlich meistdiskutierten Vorgänge"),
}


def _topic_clause(citation: Mapping[str, Any]) -> str:
    """" zum Thema X", or "" when the agenda item names no topic (D22)."""
    topic = citation.get("topic")
    return f" zum Thema „{topic}“" if topic else ""


def headline(row: Mapping[str, Any]) -> str:
    citation = row["citation"] or {}
    metric_id = row["metric_id"]
    if metric_id == "knappste-abstimmung":
        return f"{format_int(citation['yes_count'])} : {format_int(citation['no_count'])}"
    if metric_id == "meiste-abweichler":
        return f"{format_int(int(row['value']))} Abweichler"
    if metric_id == "laengste-sitzung":
        minutes = int(row["value"])
        return f"{minutes // 60} h {minutes % 60:02d} min"
    if metric_id == "erste-reden":
        return f"{format_int(int(row['value']))} erste Reden"
    if metric_id in ("aktivste-abgeordnete", "meistdiskutierter-vorgang"):
        return f"{format_int(int(row['value']))} Reden"
    if metric_id in ("laengste-debatte", "laengste-rede"):
        return f"{format_int(int(row['value']))} Zeichen"
    raise FactsError(f"facts: headline() has no rule for metric {metric_id!r}")


def card_title(row: Mapping[str, Any]) -> str:
    citation = row["citation"] or {}
    metric_id = row["metric_id"]
    if metric_id in ("knappste-abstimmung", "meiste-abweichler"):
        return f"„{citation.get('title') or 'ohne Titel'}“"
    if metric_id == "laengste-debatte":
        return citation.get("topic") or f"Tagesordnungspunkt in {citation.get('document_number')}"
    if metric_id == "laengste-sitzung":
        return f"Plenarprotokoll {citation.get('document_number')}"
    if metric_id == "erste-reden":
        speakers = citation.get("speakers") or []
        head = ", ".join(speakers[:3])
        return f"{head} und weitere" if len(speakers) > 3 else (head or "Unbekannt")
    if metric_id == "meistdiskutierter-vorgang":
        return citation.get("title") or f"Vorgang in {citation.get('document_number')}"
    if metric_id in ("laengste-rede", "aktivste-abgeordnete"):
        # Both cite a speaker.
        return f"{citation.get('display_name') or 'Unbekannt'} ({citation.get('fraktion') or 'Unbekannt'})"
    raise FactsError(f"facts: card_title() has no rule for metric {metric_id!r}")


#: The archive's reason line per withheld reason. T6 owns the page copy; this
#: is the one sentence the replay's sample cards and the week page share.
WITHHELD_CLAUSES = {
    WITHHELD_NO_OBSERVATION: "{period} nicht messbar",
    WITHHELD_NOT_COMPARABLE: "noch nicht vergleichbar",
    WITHHELD_BELOW_MIN_VALUE: "zu wenige, um daraus einen Fakt zu machen",
    WITHHELD_NO_TOPIC: "Thema der Debatte nicht bestimmbar",
    WITHHELD_BELOW_FLOOR: "nicht ungewöhnlich genug",
}


def comparison_clause(row: Mapping[str, Any]) -> str:
    reason = row["withheld"] if "withheld" in row else withheld_reason(row)
    if reason is not None:
        return WITHHELD_CLAUSES[reason].format(
            period="diesen Monat" if row.get("period_kind") == "month" else "diese Woche"
        )
    pct = format_percentile(float(row["percentile"]))
    comparative, population = POPULATION_PHRASES[row["metric_id"]]
    label = row.get("baseline_label") or ""
    return f"{comparative} {pct} % {population} {label}".rstrip()


def card_lead(row: Mapping[str, Any]) -> str:
    """The sentence up to the comparison clause."""
    citation = row["citation"] or {}
    metric_id = row["metric_id"]
    title = REGISTRY_BY_ID[metric_id]["title"]
    if metric_id == "knappste-abstimmung":
        return (
            f"{title}: {format_int(citation['yes_count'])} zu "
            f"{format_int(citation['no_count'])} zu {card_title(row)}"
        )
    if metric_id == "meiste-abweichler":
        return (
            f"{title}: {format_int(int(row['value']))} Abgeordnete stimmten anders als die "
            f"Mehrheit ihrer Fraktion oder Gruppe, bei {card_title(row)}"
        )
    if metric_id == "laengste-debatte":
        return (
            f"{title}: {format_int(int(row['value']))} Zeichen in "
            f"{format_int(int(citation.get('speech_count') or 0))} Reden über {card_title(row)}"
        )
    if metric_id == "laengste-sitzung":
        return f"{title}: {headline(row)} im {card_title(row)}"
    if metric_id == "erste-reden":
        return (
            f"{title}: {format_int(int(row['value']))} Abgeordnete hielten ihre erste Rede "
            f"({card_title(row)})"
        )
    if metric_id == "aktivste-abgeordnete":
        return f"{title}: {format_int(int(row['value']))} Reden von {card_title(row)}"
    if metric_id == "meistdiskutierter-vorgang":
        kind_clause = f" ({citation.get('proceeding_type')})" if citation.get("proceeding_type") else ""
        return f"{title}: {format_int(int(row['value']))} Reden zu {card_title(row)}{kind_clause}"
    if metric_id == "laengste-rede":
        return (
            f"{title}: {format_int(int(row['value']))} Zeichen von {card_title(row)}"
            f"{_topic_clause(citation)}"
        )
    raise FactsError(f"facts: card_lead() has no rule for metric {metric_id!r}")


def card_sentence(row: Mapping[str, Any]) -> str:
    return f"{card_lead(row)}, {comparison_clause(row)}."


COVERAGE_SLOT = "{abdeckung}"


def coverage_label(conn: sqlite3.Connection) -> str | None:
    """Where the store's coverage starts, worded like a baseline: "seit Beginn
    der 18. Wahlperiode" when its earliest sitting is protocol 1 of its
    Wahlperiode, else "seit <Monat Jahr>"; None for an empty store."""
    row = conn.execute(
        "SELECT document_number, date FROM protocols WHERE date IS NOT NULL ORDER BY date, document_number LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    number, day = str(row[0] or ""), date.fromisoformat(str(row[1])[:10])
    wahlperiode, _, sitting = number.partition("/")
    if sitting == "1" and wahlperiode.isdigit():
        return f"seit Beginn der {int(wahlperiode)}. Wahlperiode"
    return f"seit {MONTHS_DE[day.month - 1]} {day.year}"


def fill_caveat(text: str | None, coverage: str | None) -> str | None:
    """A registry caveat with its coverage slot filled (or dropped when the
    coverage start is unknown)."""
    if text is None:
        return None
    return text.replace(COVERAGE_SLOT, f" {coverage}" if coverage else "")


def card_caveat(row: Mapping[str, Any]) -> str | None:
    """The metric's caveat, registry data since D27; rendered on every card and
    week page that shows the metric. A row's ``coverage_label`` (set by the
    renderer from coverage_label) fills its coverage slot."""
    return fill_caveat(REGISTRY_BY_ID[row["metric_id"]].get("caveat"), row.get("coverage_label"))


def wrap_lines(text: str, width: int, max_lines: int) -> list[str]:
    """textwrap into at most ``max_lines`` lines; the cut ends on a word
    boundary followed by an ellipsis that still fits the width."""
    lines = textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    words = kept[-1].split()
    while words and len(" ".join(words)) + 1 > width:
        words.pop()
    kept[-1] = (" ".join(words) + "…") if words else "…"
    return kept


CARD_SIZE = 1080
CARD_MARGIN = 80
CARD_FONT = "Helvetica Neue, Arial, sans-serif"
CARD_INK = "#171a1f"
CARD_MUTED = "#606a78"
CARD_PAPER = "#f7f8fa"
CARD_BLUE = "#174ea6"
# Each block's first baseline (_Y) and font size, top to bottom.
CARD_EYEBROW_Y = 150
CARD_EYEBROW_SIZE = 30
CARD_LABEL_Y = 215
CARD_LABEL_SIZE = 40
CARD_HEADLINE_Y = 380
CARD_HEADLINE_SIZE = 110
CARD_TITLE_Y = 470
CARD_TITLE_SIZE = 46
CARD_TITLE_LINE_HEIGHT = 58
CARD_TOPIC_Y = 650
CARD_TOPIC_SIZE = 28
CARD_COMPARISON_Y = 700
CARD_COMPARISON_SIZE = 40
CARD_COMPARISON_LINE_HEIGHT = 52
# The caveat is shown whole (D27): up to four lines of 83 characters at 22px,
# the line width the card had at 76 characters of 24px. It ends at a fixed
# baseline above the footer and grows upwards; the comparison block above it,
# and the topic line above that, move up only as far as a long caveat needs.
CARD_CAVEAT_LINES = 4
CARD_CAVEAT_WIDTH = 83
CARD_CAVEAT_SIZE = 22
CARD_CAVEAT_LINE_HEIGHT = 28
CARD_CAVEAT_LAST_Y = 920
# Baseline of the comparison's last line to the caveat's first.
CARD_COMPARISON_CAVEAT_GAP = 60
CARD_FOOTER_Y = 960
CARD_FOOTER_SIZE = 26
CARD_SITE_Y = 1000
CARD_SITE_SIZE = 30


class CardLowerLayout(NamedTuple):
    """First baselines of the blocks between the title and the footer."""

    topic_y: int
    comparison_y: int
    caveat_y: int


def card_lower_layout(*, comparison_lines: int, caveat_lines: int) -> CardLowerLayout:
    """Where the topic, comparison and caveat blocks start for these line counts."""
    caveat_y = CARD_CAVEAT_LAST_Y - max(caveat_lines - 1, 0) * CARD_CAVEAT_LINE_HEIGHT
    comparison_y = CARD_COMPARISON_Y
    if caveat_lines:
        room = caveat_y - CARD_COMPARISON_CAVEAT_GAP - max(comparison_lines - 1, 0) * CARD_COMPARISON_LINE_HEIGHT
        comparison_y = min(comparison_y, room)
    topic_y = comparison_y - (CARD_COMPARISON_Y - CARD_TOPIC_Y)
    return CardLowerLayout(topic_y=topic_y, comparison_y=comparison_y, caveat_y=caveat_y)


def _text_block(
    lines: list[str], *, x: int, y: int, size: int, line_height: int, fill: str, css_class: str, weight: str = "normal"
) -> str:
    spans = "".join(
        f'<tspan x="{x}" dy="{0 if index == 0 else line_height}">{escape(line)}</tspan>'
        for index, line in enumerate(lines)
    )
    return (
        f'<text class="{css_class}" x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}">{spans}</text>'
    )


def baseline_comparison_line(row: Mapping[str, Any]) -> str:
    """"Vergleich: N <Wochen mit Sitzung|Monate> (from bis to)" - shared by the
    SVG card's footer and the page's baseline paragraph, so the two never
    drift (D12)."""
    count = row.get("baseline_count") or 0
    period_noun = "Monate" if row.get("period_kind") == "month" else "Wochen mit Sitzung"
    text = f"Vergleich: {format_int(count)} {period_noun}"
    if row.get("baseline_from") and row.get("baseline_to"):
        text += f" ({row['baseline_from']} bis {row['baseline_to']})"
    return text


def render_card(row: Mapping[str, Any]) -> str:
    """1080x1080 SVG: eyebrow, metric label, headline number in its own
    element, title (<=3 lines), topic (laengste-rede only, 1 line),
    comparison clause (<=3 lines), footer. Plain fills, no filters or
    gradients; deterministic for byte-identical reruns (no timestamps)."""
    metric = REGISTRY_BY_ID[row["metric_id"]]
    x = CARD_MARGIN
    if row["period_kind"] == "month":
        eyebrow = f"FAKT DES MONATS · {month_display(row['period_key'])}"
    else:
        eyebrow = f"FAKT DER WOCHE · KW {row['iso_week']}/{row['iso_year']}"
    title_lines = wrap_lines(card_title(row), width=36, max_lines=3)
    # A0 feedback: "the [longest speech] feels a little random" without its
    # topic. card_title() for laengste-rede names the speaker, not the
    # debate, so the card needs its own line - the other metrics whose
    # title already IS the topic (laengste-debatte) don't need one.
    topic = (row.get("citation") or {}).get("topic") if row["metric_id"] == "laengste-rede" else None
    topic_lines = wrap_lines(f"Thema: {topic}", width=58, max_lines=1) if topic else []
    comparison_lines = wrap_lines(comparison_clause(row), width=44, max_lines=3)
    footer = baseline_comparison_line(row)
    caveat_lines = wrap_lines(card_caveat(row) or "", width=CARD_CAVEAT_WIDTH, max_lines=CARD_CAVEAT_LINES)
    layout = card_lower_layout(comparison_lines=len(comparison_lines), caveat_lines=len(caveat_lines))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_SIZE}" height="{CARD_SIZE}" '
        f'viewBox="0 0 {CARD_SIZE} {CARD_SIZE}" font-family="{CARD_FONT}">',
        f'<rect width="{CARD_SIZE}" height="{CARD_SIZE}" fill="{CARD_PAPER}"/>',
        f'<rect x="{x}" y="{x}" width="{CARD_SIZE - 2 * x}" height="8" fill="{CARD_BLUE}"/>',
        _text_block(
            [eyebrow], x=x, y=CARD_EYEBROW_Y, size=CARD_EYEBROW_SIZE, line_height=0, fill=CARD_MUTED,
            css_class="eyebrow", weight="bold",
        ),
        _text_block([metric["title"]], x=x, y=CARD_LABEL_Y, size=CARD_LABEL_SIZE, line_height=0, fill=CARD_INK, css_class="label"),
        _text_block(
            [headline(row)], x=x, y=CARD_HEADLINE_Y, size=CARD_HEADLINE_SIZE, line_height=0, fill=CARD_BLUE,
            css_class="headline", weight="bold",
        ),
        _text_block(
            title_lines, x=x, y=CARD_TITLE_Y, size=CARD_TITLE_SIZE, line_height=CARD_TITLE_LINE_HEIGHT, fill=CARD_INK,
            css_class="title",
        ),
        _text_block(topic_lines, x=x, y=layout.topic_y, size=CARD_TOPIC_SIZE, line_height=0, fill=CARD_MUTED, css_class="topic"),
        _text_block(
            comparison_lines, x=x, y=layout.comparison_y, size=CARD_COMPARISON_SIZE, line_height=CARD_COMPARISON_LINE_HEIGHT,
            fill=CARD_INK, css_class="comparison",
        ),
        _text_block(
            caveat_lines, x=x, y=layout.caveat_y, size=CARD_CAVEAT_SIZE, line_height=CARD_CAVEAT_LINE_HEIGHT,
            fill=CARD_MUTED, css_class="caveat",
        ),
        _text_block([footer], x=x, y=CARD_FOOTER_Y, size=CARD_FOOTER_SIZE, line_height=0, fill=CARD_MUTED, css_class="footer"),
        f'<text class="site" x="{CARD_SIZE - x}" y="{CARD_SITE_Y}" font-size="{CARD_SITE_SIZE}" font-weight="bold" '
        f'fill="{CARD_BLUE}" text-anchor="end">open-parlament</text>',
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


def card_filename(row: Mapping[str, Any]) -> str:
    """D21: one card per posted fact, not one per week."""
    return f"{row['period_key']}-{row['metric_id']}.svg"


def write_cards(rows: Iterable[Mapping[str, Any]], cards_dir: Path) -> list[Path]:
    """One SVG per publishable row (D21); returns the written paths (sorted)."""
    cards_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for row in rows:
        if not row.get("publishable"):
            continue
        path = cards_dir / card_filename(row)
        path.write_bytes(render_card(row).encode("utf-8"))
        written.append(path)
    return sorted(written)


# ---------------------------------------------------------------------------
# Read-only replay (A0) and the 15A gate numbers
# ---------------------------------------------------------------------------


def open_readonly(store: Path) -> sqlite3.Connection:
    conn = sqlite_open.open_readonly(store)
    conn.row_factory = sqlite3.Row
    return conn


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    if var_x == 0 or var_y == 0:
        return None
    return cov / math.sqrt(var_x * var_y)


def gate_numbers(
    week_reports: list[dict[str, Any]],
    all_week_reports: list[dict[str, Any]],
    recent: int = 10,
    floors: Sequence[float] = (0.25, 0.50, 0.75),
) -> dict[str, Any]:
    """The 15A criteria plus the D20 floor numbers over the replayed weeks.

    Criterion 1 is reported, not enforced: D28 waived it. ``posted_per_metric``
    and ``floor_table`` are what the human reads to decide whether T6 starts.
    """
    posted = [row for week in week_reports for row in week["posted"]]
    speakers = Counter(
        (row["citation"] or {}).get("display_name")
        for row in posted
        if row["metric_id"] == "laengste-rede"
    )
    wins = Counter(row["metric_id"] for row in posted)
    wins["kein Fakt"] = sum(1 for week in week_reports if not week["posted"])

    changed = 0
    compared = 0
    for rule_week, all_week in zip(week_reports, all_week_reports):
        rule_ids = [row["metric_id"] for row in rule_week["posted"]]
        all_ids = [row["metric_id"] for row in all_week["posted"]]
        if not rule_ids and not all_ids:
            continue
        compared += 1
        if rule_ids != all_ids:
            changed += 1

    # How the publication floor trades weeks for cards (D20): at each floor,
    # how many of the replayed weeks still post something and how many cards
    # they post in total.
    floor_table: list[dict[str, Any]] = []
    for floor in floors:
        eligible_rows = [
            row
            for week in week_reports
            for row in week["metrics"].values()
            if row["eligible"] and row["percentile"] is not None
        ]
        kept = [row for row in eligible_rows if withheld_reason(row, floor=floor) is None]
        weeks_with = {(row["period_kind"], row["period_key"]) for row in kept}
        floor_table.append(
            {
                "floor": floor,
                "weeks": len(weeks_with),
                "cards": len(kept),
                "per_metric": dict(Counter(row["metric_id"] for row in kept).most_common()),
            }
        )

    vs_week_n: dict[str, Any] = {}
    for metric in REGISTRY:
        observed = [
            week["metrics"][metric["id"]]
            for week in week_reports
            if metric["id"] in week["metrics"] and week["metrics"][metric["id"]]["value"] is not None
        ]
        eligible = [row for row in observed if row["eligible"]]
        xs = [float(row["week_n"]) for row in eligible]
        ys = [float(row["percentile"]) for row in eligible]
        # Criterion 4 asks whether a period scores high merely because it had
        # more chances to. For a counting metric the value *is* week_n, so the
        # correlation is 1 by construction and says nothing; reporting a number
        # there would read as a red flag where there is no finding.
        counts_its_chances = metric.get("aggregation") == "count"
        entry: dict[str, Any] = {
            "weeks_observed": len(observed),
            "weeks_eligible": len(eligible),
            "weeks_posted": sum(1 for row in eligible if row["publishable"]),
            "pearson_week_n_vs_percentile": None if counts_its_chances else _pearson(xs, ys),
            "value_is_week_n": counts_its_chances,
        }
        if eligible:
            median = statistics.median(xs)
            above = [row for row in eligible if row["week_n"] > median]
            below = [row for row in eligible if row["week_n"] <= median]
            entry["median_week_n"] = median
            entry["won_above_median"] = (sum(1 for r in above if r["publishable"]), len(above))
            entry["won_at_or_below_median"] = (sum(1 for r in below if r["publishable"]), len(below))
        vs_week_n[metric["id"]] = entry

    recent_cards = [
        card_sentence(row)
        for week in reversed(week_reports)
        for row in week["posted"]
    ][:recent]
    return {
        "max_cards_per_speaker": max(speakers.values()) if speakers else 0,
        "cards_per_speaker": dict(speakers.most_common()),
        "posted_per_metric": dict(wins),
        "weeks_with_a_fact": sum(1 for week in week_reports if week["posted"]),
        "cards_total": len(posted),
        "floor_table": floor_table,
        "changed_wp_vs_all": (changed, compared),
        "winners_vs_week_n": vs_week_n,
        "recent_cards": recent_cards,
    }


def _week_reports(rows: list[dict[str, Any]], weeks: int) -> list[dict[str, Any]]:
    by_week: dict[tuple[int, int], dict[str, Any]] = {}
    for row in rows:
        key = (row["iso_year"], row["iso_week"])
        entry = by_week.setdefault(
            key,
            {
                "key": key,
                "label": row["period_key"],
                "period_kind": row["period_kind"],
                "wahlperiode": row["wahlperiode"],
                "metrics": {},
                "posted": [],
            },
        )
        entry["metrics"][row["metric_id"]] = row
    for entry in by_week.values():
        entry["posted"] = sorted(
            (row for row in entry["metrics"].values() if row["publishable"]),
            key=lambda row: int(row["rank"]),
        )
    ordered = [by_week[key] for key in sorted(by_week)]
    return ordered[-weeks:] if weeks else ordered


def replay(
    store: Path,
    *,
    weeks: int,
    cards_dir: Path | None,
    completeness: Mapping[str, Mapping[str, Any]] | None = None,
    data_dir: Path | None = None,
    catalog: SittingCatalog | None = None,
) -> dict[str, Any]:
    """Compute every week read-only, write the last ``weeks``' posted facts as
    SVGs and return the replay table plus the gate numbers.

    ``catalog`` defaults to the authoritative catalog cached next to the
    dossiers; without one every week replays as incomplete.
    """
    if completeness is None:
        completeness = load_completeness(data_dir or store.parent)
    if catalog is None:
        catalog = load_sitting_catalog((data_dir or store.parent) / CATALOG_FILENAME)
    conn = open_readonly(store)
    try:
        built = built_sources(conn)
        rows = compute(conn, REGISTRY, completeness, catalog=catalog, built=built)
        rows_all = compute(conn, REGISTRY, completeness, catalog=catalog, built=built, force_all=True)
        unlinked = conn.execute(
            "SELECT COUNT(*) FROM votes v WHERE NOT EXISTS "
            "(SELECT 1 FROM agenda_item_votes aiv WHERE aiv.vote_id = v.id)"
        ).fetchone()[0]
    finally:
        conn.close()
    week_reports = _week_reports(rows, weeks)
    all_week_reports = _week_reports(rows_all, weeks)
    written: list[Path] = []
    if cards_dir is not None:
        written = write_cards(
            [row for week in week_reports for row in week["posted"]], cards_dir
        )
    return {
        "store": str(store),
        "weeks": week_reports,
        "weeks_total": len({(r["iso_year"], r["iso_week"]) for r in rows}),
        "unlinked_votes": int(unlinked),
        "built": sorted(built),
        "gate": gate_numbers(week_reports, all_week_reports),
        "cards": [str(path) for path in written],
        "rows": rows,
    }


def _fmt_value(row: Mapping[str, Any]) -> str:
    if row["value"] is None:
        return "-"
    if row["metric_id"] == "knappste-abstimmung":
        citation = row["citation"] or {}
        return f"{citation.get('yes_count')}:{citation.get('no_count')} ({row['value']:.3f})"
    return format_int(int(row["value"]))


def _fmt_cited(row: Mapping[str, Any]) -> str:
    citation = row.get("citation") or {}
    document = citation.get("document_number")
    kind = REGISTRY_BY_ID[row["metric_id"]]["receipt"]
    if kind == "vote":
        title = str(citation.get("title") or "")
        return f"{document} Abstimmung {citation.get('id')} {title[:50]}"
    if kind == "agenda_item":
        return f"{document} TOP {citation.get('id')} {str(citation.get('topic') or '')[:50]}"
    if kind == "protocol":
        return f"{document} {citation.get('sitzung_start')}-{citation.get('sitzung_end')}"
    if kind == "speeches":
        return f"{document} {', '.join((citation.get('speakers') or [])[:3])}"
    return f"{document} {citation.get('rede_id')} {citation.get('display_name')} ({citation.get('fraktion')})"


#: One character per withheld reason for the replay table's pct column.
_WITHHELD_MARK = {
    WITHHELD_NOT_COMPARABLE: "*",
    WITHHELD_BELOW_FLOOR: "-",
    WITHHELD_BELOW_MIN_VALUE: "!",
    WITHHELD_NO_TOPIC: "?",
}


#: Column tags for the replay table, short enough to stay readable at six metrics.
_SHORT_METRIC = {
    "knappste-abstimmung": "knapp",
    "meiste-abweichler": "abw",
    "laengste-debatte": "deb",
    "laengste-rede": "rede",
    "laengste-sitzung": "sitz",
    "erste-reden": "erst",
}


def print_report(report: dict[str, Any], out=sys.stdout) -> None:
    metrics = [m["id"] for m in sorted(REGISTRY, key=lambda m: int(m["tie_rank"]))]
    header = ["week", "WP", "compl(v/s)"]
    for metric_id in metrics:
        header += [f"{_SHORT_METRIC[metric_id]}_value", f"{_SHORT_METRIC[metric_id]}_pct"]
    header += ["posted", "cited (rank 1)"]
    lines = [" | ".join(header)]
    for week in report["weeks"]:
        votes_flag = week["metrics"].get("knappste-abstimmung", {}).get("complete", "-")
        speech_flag = week["metrics"].get("laengste-rede", {}).get("complete", "-")
        cells = [week["label"], str(week["wahlperiode"]), f"{votes_flag}/{speech_flag}"]
        for metric_id in metrics:
            row = week["metrics"].get(metric_id)
            if row is None:
                cells += ["-", "-"]
                continue
            if row["percentile"] is None:
                pct = "-"
            else:
                pct = format_percentile(row["percentile"]) + _WITHHELD_MARK.get(row["withheld"], "")
            cells += [_fmt_value(row), pct]
        posted = week["posted"]
        cells += [
            ",".join(_SHORT_METRIC[row["metric_id"]] for row in posted) or "-",
            _fmt_cited(posted[0]) if posted else "-",
        ]
        lines.append(" | ".join(cells))
    print("\n".join(lines), file=out)
    print(file=out)
    print(
        f"store: {report['store']}  (read-only; {report['weeks_total']} sitting weeks; "
        f"built: {', '.join(report['built']) or 'none'})",
        file=out,
    )
    print(f"unlinked votes (no agenda link, excluded): {report['unlinked_votes']}", file=out)
    print(
        "pct suffix: * noch nicht vergleichbar, - unter 50 %, ! zu wenige, ? kein Thema",
        file=out,
    )
    print(file=out)
    gate = report["gate"]
    weeks_total = len(report["weeks"])
    print(f"Gate (15A) and floor (D20) over {weeks_total} weeks:", file=out)
    print(
        f"  0. floor {PUBLICATION_FLOOR:.2f}: {gate['weeks_with_a_fact']} of {weeks_total} weeks "
        f"post a fact, {gate['cards_total']} cards in total",
        file=out,
    )
    for entry in gate["floor_table"]:
        print(
            f"     floor {entry['floor']:.2f}: {entry['weeks']} weeks, {entry['cards']} cards "
            f"{entry['per_metric']}",
            file=out,
        )
    print(f"  1. max cards per speaker: {gate['max_cards_per_speaker']}  {gate['cards_per_speaker']}  (waived, D28)", file=out)
    print(f"  2. cards per metric: {gate['posted_per_metric']}", file=out)
    changed, compared = gate["changed_wp_vs_all"]
    share = f"{changed / compared:.2f}" if compared else "n/a"
    print(f"  3. posted facts changed wp -> all: {changed} of {compared} ({share})", file=out)
    print("  4. posted vs week_n:", file=out)
    for metric_id, entry in gate["winners_vs_week_n"].items():
        r = entry.get("pearson_week_n_vs_percentile")
        if entry.get("value_is_week_n"):
            r_text = "n/a (value is week_n)"
        else:
            r_text = "n/a" if r is None else f"{r:+.2f}"
        contingency = ""
        if "median_week_n" in entry:
            above = entry["won_above_median"]
            below = entry["won_at_or_below_median"]
            contingency = (
                f"; median week_n {entry['median_week_n']:g}: posted {above[0]}/{above[1]} above, "
                f"{below[0]}/{below[1]} at or below"
            )
        print(
            f"     {metric_id}: {entry['weeks_observed']} observed, {entry['weeks_eligible']} eligible, "
            f"{entry['weeks_posted']} posted, pearson(week_n, percentile) = {r_text}{contingency}",
            file=out,
        )
    print("  5. the 10 most recent cards (newest first):", file=out)
    for index, sentence in enumerate(gate["recent_cards"], start=1):
        print(f"     {index:2d}. {sentence}", file=out)
    if report["cards"]:
        print(file=out)
        print(f"cards: {len(report['cards'])} SVGs in {Path(report['cards'][0]).parent}", file=out)

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fakt der Woche: read-only replay.")
    parser.add_argument("--replay", type=int, metavar="N", required=True, help="print the last N sitting weeks")
    parser.add_argument("--cards", type=Path, metavar="DIR", help="write the replayed weeks' posted facts as SVG cards here")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE, help=f"live store (default {DEFAULT_STORE})")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="directory with the cached plenarprotokoll-*.json (default: next to the store)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.store.exists():
        print(f"facts: store not found: {args.store}", file=sys.stderr)
        return 2
    try:
        report = replay(args.store, weeks=args.replay, cards_dir=args.cards, data_dir=args.data_dir)
    except FactsError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
