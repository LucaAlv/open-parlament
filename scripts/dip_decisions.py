"""The decisions DIP records with a tally, and the namentliche Abstimmung each speaks of.

DIP keeps, per Vorgangsposition of a sitting, what was decided (``beschlussfassung``):
the Beschlusstenor, the Drucksachen and often the tally. This module holds the one
match between such a decision and a vote. ``validate_dip_protocol`` reads the outcome
from it, ``politikfelder`` the Vorgang, so both speak of the same decision.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

import derive

# DIP's note on a decision gives the tally, at its start or after the part voted on
# ("Artikel 125c GG (483:66:54)"). Four figures in a row are an election's and no
# ballot's tally. Bounded digits: int() refuses a run of more than 4,300. ASCII
# digits only: int() also reads "٥٧٤", which \d matches.
_TALLY_RE = re.compile(
    r"(?<![0-9/])(?<![0-9]:)(?<![0-9]: )(?<![0-9] :)([0-9]{1,4})\s*:\s*([0-9]{1,4})\s*:\s*([0-9]{1,4})\b(?!\s*:\s*[0-9])"
)


class DipDecision(NamedTuple):
    """One decision DIP records with a tally in a Vorgang position."""
    tally: tuple[int, int, int]  # (yes, no, abstain)
    numbers: frozenset[str]  # its Drucksachen
    note: str  # abstimm_ergebnis_bemerkung, clamped
    tenor: str  # beschlusstenor: what became of the Vorlage
    majority: str  # mehrheit, where DIP names a special one, else ""
    vorgang: str  # titel and vorgangstyp of the Vorgang it stands under, else ""


def vote_decisions(
    agenda_items: list[dict[str, Any]], sitting_positions: list[dict[str, Any]] | None = None
) -> list[DipDecision]:
    """Every decision DIP records with a tally, in the sitting's Vorgang positions:
    ``abstimm_ergebnis_bemerkung`` reads "546:79:0 (Annahme der Beschlussempfehlung
    auf Ablehnung)". Read from the positions of every TOP and from
    ``sitting_positions``, the sitting's whole list: a Protokoll file that stops
    early (docs/source-errors.md E16) has no TOP for its last votes. The same
    decision read several times counts once. A malformed record (a position that is no object, a beschlussfassung that is no list, a
    decision without a tally) adds nothing, and neither does a note with several
    tallies, whose one Beschlusstenor could speak of any of them."""
    def text(value: Any) -> str:
        return value.strip() if isinstance(value, str) else ""

    decisions = {}
    position_lists = [((item.get("api") or {}).get("raw") or {}).get("positions") for item in agenda_items]
    for positions in [*position_lists, sitting_positions]:
        for position in positions or []:
            recorded = position.get("beschlussfassung") if isinstance(position, dict) else None
            for decision in recorded if isinstance(recorded, list) else []:
                note = decision.get("abstimm_ergebnis_bemerkung") if isinstance(decision, dict) else None
                tallies = _TALLY_RE.findall(note) if isinstance(note, str) else []
                if len(tallies) == 1:
                    numbers = derive.VOTE_DOCUMENT_NUMBER_RE.findall(str(decision.get("dokumentnummer") or ""))
                    title = text(position.get("titel"))
                    entry = DipDecision(
                        tuple(map(int, tallies[0])), frozenset(numbers), derive.clamp_text(note, 300), text(decision.get("beschlusstenor")),
                        text(decision.get("mehrheit")), f"{title} {text(position.get('vorgangstyp'))}".strip() if title else "",
                    )
                    decisions[entry] = None
    return list(decisions)


def decisions_on_vote(
    vote: dict[str, Any],
    decisions: list[DipDecision],
    sitting_votes: list[dict[str, Any]],
) -> tuple[list[DipDecision], bool]:
    """The decisions DIP records on this ballot, and whether they may say what it was
    on. Its exact tally and a shared Drucksache prove which vote a decision speaks of.
    Without a shared one the tally alone must do, so it must occur once among the
    sitting's decisions and once among its votes. That is enough for a vote with no
    document numbers (638, 863). Where the vote names other Drucksachen than the
    decision (469 lists the bill, DIP the Änderungsantrag), it gives the outcome but
    not the subject, and nothing where the decision's Drucksache is another vote's (300).
    A count the vote does not give is unknown: it equals no decision's count, and a
    rival vote missing a count may still be the one the decision speaks of."""
    def tally_of(candidate: dict[str, Any]) -> tuple[int | None, ...]:
        counts = candidate.get("total") or {}
        return tuple(None if counts.get(key) in (None, "") else int(counts[key]) for key in ("yes", "no", "abstain"))

    def could_be(other: tuple[int | None, ...]) -> bool:
        return all(count is None or count == mine for count, mine in zip(other, tally))

    tally = tally_of(vote)
    numbers = set(vote.get("document_numbers") or [])
    fitting = [decision for decision in decisions if decision.tally == tally and any(tally)]
    shared = [decision for decision in fitting if decision.numbers & numbers]
    if shared:
        return shared, True
    if len(fitting) != 1 or sum(could_be(tally_of(other)) for other in sitting_votes) > 1:
        return [], False
    if numbers and any(fitting[0].numbers & set(other.get("document_numbers") or []) for other in sitting_votes):
        return [], False
    return fitting, not numbers


def vote_copies(
    agenda_items: list[dict[str, Any]], sitting_votes: list[dict[str, Any]]
) -> list[tuple[list[dict[str, Any]], dict[str, Any]]]:
    """Every vote of a sitting once: its copies, and one record of what they hold
    together. A vote can appear several times (under several TOPs, among the matched
    votes), as separate dictionaries after a JSON reload."""
    occurrences: dict[str, list[dict[str, Any]]] = {}
    for vote in [*(vote for item in agenda_items for vote in item.get("votes") or []), *sitting_votes]:
        if vote.get("id") is not None:
            occurrences.setdefault(str(vote["id"]), []).append(vote)
    found = []
    for copies in occurrences.values():
        first = next((copy for copy in copies if derive.abstimmungsgegenstand(copy) is not None), copies[0])
        representative = dict(first)
        representative["document_numbers"] = list(dict.fromkeys(
            number for copy in copies for number in copy.get("document_numbers") or []
        ))
        for field in ("title", "description", "vote_heading"):
            representative[field] = "\n".join(dict.fromkeys(str(copy.get(field) or "") for copy in [first, *copies])).strip()
        representative["total"] = next((copy["total"] for copy in copies if copy.get("total")), {})
        found.append((copies, representative))
    return found
