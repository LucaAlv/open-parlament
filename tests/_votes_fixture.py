"""Shared roll-call helpers for the vote panel and Abweichler tests."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

import _support  # noqa: F401
import derive
import dip_text
import politikfelder
from features.votes import VotePanelContext
from render.pages import _dossier_votes


def fractions_of(members: Iterable[Mapping[str, str]]) -> list[dict[str, object]]:
    """Fraction rows whose counts are exactly ``members``' votes, in first-seen order."""
    tallies: dict[str, dict[str, int]] = {}
    for member in members:
        counts = tallies.setdefault(member["faction"], {"yes": 0, "no": 0, "abstain": 0, "absent": 0})
        counts[member["vote"]] += 1
    return [{"name": name, "counts": counts, "total": sum(counts.values())} for name, counts in tallies.items()]


def from_store(vote: Mapping[str, Any]) -> dict[str, Any]:
    """A report's vote in the shape ``features.votes`` reads from the store."""
    members = [
        {**member, "faction": derive.member_group(member),
         "listed_faction": derive.zusammenschluss(member.get("faction")) or "Unbekannt" if member.get("refiled_to") else None}
        for member in vote.get("members") or []
    ]
    return {**vote, "application_result": derive.vote_outcome(vote), "fractions": derive.filed_fractions(vote), "members": members}


def stored_cache(cache: Mapping[str, Any]) -> dict[str, Any]:
    """The Vorgang cache with each abstract as the store holds it, plain text."""
    return {**cache, "vorgaenge": {key: {**record, "abstract": dip_text.abstract_text(record.get("abstract"))}
                                   for key, record in (cache.get("vorgaenge") or {}).items()}}


def panel_for(item: dict[str, object], **overrides: object) -> VotePanelContext:
    """The panel context a dossier page passes, for a report holding only ``item``
    unless ``report`` is given; ``vote_contexts`` is derived from the report and
    ``vorgang_cache`` as the page derives it."""
    report = overrides.pop("report", None) or {"agenda_items": [item]}
    cache = overrides.pop("vorgang_cache", None) or politikfelder.empty_cache()
    fields = {
        "report": report,
        "vote_contexts": politikfelder.report_vote_vorgaenge(report, cache),
        "vorgang_cache": stored_cache(cache),
        "mp_lookup": None,
        "mp_prefix": "../abgeordnete/",
        "site_prefix": "../",
    }
    fields.update(overrides)
    return VotePanelContext(**fields)


def vote_summary(item: dict[str, object], acquisition: str | None = "complete", **overrides: object) -> str:
    """The panels of ``item``; ``acquisition`` is how the fetch of its votes ended."""
    def stored(one: Mapping[str, Any]) -> dict[str, Any]:
        return {**one, "votes": [from_store(vote) for vote in one.get("votes") or []]}

    report = overrides.get("report") or {"agenda_items": [item]}
    items = report.get("agenda_items") or []
    # The panel tells a vote's first TOP by identity, so the item stays one of the report's.
    shown = [stored(one) for one in items]
    panel = panel_for(item, **{**overrides, "report": report})
    panel = replace(panel, report={**report, "agenda_items": shown})
    own = next((new for one, new in zip(items, shown) if one is item), None)
    return _dossier_votes.votes(own or stored(item), acquisition, panel)
