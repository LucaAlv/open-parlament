"""Which Vorgänge an online build asks DIP about to learn where they stand.

``beratungsstand`` ("Überwiesen", "Abgelehnt", "Verkündet") changes after the sitting
that dealt with a Vorgang, so the cached answer (``validate_dip_protocol._vorgang_stand``)
ages. ``politikfelder.fetch_targets`` asks for what the Politikfelder and a vote's
context lack; this module adds what the store's ``proceedings.status`` lacks.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta, timezone
from typing import Any

import derive
import politikfelder
import validate_dip_protocol as dip

#: How long the answer on an open Vorgang is used before a build asks again.
STATE_MAX_AGE = timedelta(days=7)

#: The states after which DIP records no further one, read from the records of every
#: Vorgang the store holds (2026-12-28). A state not listed counts as open and is asked
#: for again, so a new wording of DIP's costs a request and never leaves an old state.
FINAL_STATES = frozenset({
    "Abgelehnt",
    "Abgeschlossen",
    "Angenommen",
    "Beantwortet",
    "Erledigt durch Ablauf der Wahlperiode",
    "Für erledigt erklärt",
    "Verkündet",
    "Zurückgezogen",
    "Zusammengeführt mit... (siehe Vorgangsablauf)",
})


def stored_vorgang_ids(report: Mapping[str, Any], cache: Mapping[str, Any]) -> list[str]:
    """The Vorgänge the store holds because of ``report``, each once: those of its
    positions, on a Tagesordnungspunkt or not, of its linked Drucksachen and of its
    votes."""
    ids: dict[str, None] = {}
    for item in report.get("agenda_items") or []:
        api = item.get("api") or {}
        for record in [*(api.get("positions") or []), *(api.get("linked_drucksachen") or [])]:
            ids[derive.clean_text(record.get("vorgang_id"))] = None
    for position in dip.positions_without_item(report):
        ids[derive.clean_text(position.get("vorgang_id"))] = None
    for context in politikfelder.report_vote_vorgaenge(report, cache).values():
        ids.update(dict.fromkeys(context.vorgang_ids))
    ids.pop("", None)
    return list(ids)


def _is_final(stand: Mapping[str, Any]) -> bool:
    """A verkündetes Gesetz is final once DIP also says when it takes effect."""
    state = stand.get("beratungsstand")
    return state in FINAL_STATES and (state != "Verkündet" or bool(stand.get("inkrafttreten")))


def state_targets(reports: Iterable[Mapping[str, Any]], cache: Mapping[str, Any], *, today: date | None = None) -> list[str]:
    """The Vorgang ids of ``reports`` to ask DIP about, the highest first, so a fetch that
    ends early leaves the oldest open: those whose cached record has no ``stand``, those
    whose answer is no younger than a sitting that deals with them, and those still open
    whose answer is ``STATE_MAX_AGE`` old. DIP closes the open Vorgänge of a Wahlperiode
    when it ends, so one of the newest two is asked for again and an older one is left
    as it is."""
    today = today or datetime.now(timezone.utc).date()
    records = cache.get("vorgaenge") or {}
    last_dealt: dict[str, str] = {}
    newest = 0
    for report in reports:
        wahlperiode = derive.report_wahlperiode(report)
        newest = max(newest, int(wahlperiode) if str(wahlperiode or "").isdecimal() else 0)
        day = str((report.get("protocol") or {}).get("datum") or "")[:10]
        for vorgang_id in stored_vorgang_ids(report, cache):
            last_dealt[vorgang_id] = max(last_dealt.get(vorgang_id, ""), day)
    oldest_answer = (today - STATE_MAX_AGE).isoformat()

    def wanted(vorgang_id: str) -> bool:
        stand = (records.get(vorgang_id) or {}).get("stand")
        if not stand:
            return True
        asked = str(stand.get("abgerufen") or "")
        if asked == today.isoformat():
            return False
        if asked <= last_dealt[vorgang_id]:
            return True
        return asked <= oldest_answer and not _is_final(stand) and (stand.get("wahlperiode") or newest) >= newest - 1

    return sorted(filter(wanted, last_dealt), key=lambda vorgang_id: (len(vorgang_id), vorgang_id), reverse=True)


def merged(cached: Mapping[str, Any] | None, record: Mapping[str, Any]) -> dict[str, Any]:
    """The cache record after asking again: a field the new answer lacks (None) keeps the
    cached value, so a vote's "Worum es geht" keeps its titel and abstract, and an empty
    answer replaces the ``stand`` alone and no label."""
    if cached and not any(value for key, value in record.items() if key != "stand"):
        return {**cached, "stand": record.get("stand")}
    kept = dict(cached or {})
    kept.update({key: value for key, value in record.items() if value is not None or key not in kept})
    return kept
