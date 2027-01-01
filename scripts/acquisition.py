"""How completely a Sitzung is acquired, component by component, judged from its
cached report. ``publication_state`` owns the vocabulary (``Gap``, ``GapReason``).

A component is complete only with evidence: absent is unknown, and unknown is a gap."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

import protocol_cut
from publication_state import VOTE_FAILURES, AcquisitionState, Gap, GapReason

#: What the facts judge a period by.
COMPONENTS = ("votes", "speeches", "times")

#: What the store records of a Sitzung (``protocol_acquisition``).
STORED_COMPONENTS = (*COMPONENTS, "profiles")
#: The gaps of a component. The others are a Sitzung's as a whole, which has no row.
STORED_GAPS = tuple(reason for reason in GapReason
                    if reason not in {GapReason.NOT_PERSISTED, GapReason.NO_REPORT, GapReason.DATE_CHANGED})

#: How a roll-call scan ends when its votes count as verified: it passed the sitting's date.
COMPLETE_SCAN_END = "date_passed"

#: A sitting time as ``sitting_clock`` reads it, "09:00" or "9:00".
_SITTING_TIME = re.compile(r"[0-9]{1,2}:[0-5][0-9]")


def sitting_clock(value: Any) -> str | None:
    """A sitting time of the XML head as "H:MM" or "HH:MM", the rule
    ``laengste-sitzung``'s SQL applies (``facts._clock``): "13.00", "2.09" and
    "13.00 Uhr" count, as 19 WP 19 heads print them. None for anything else."""
    if not isinstance(value, str):
        return None
    text = value.strip(" ").replace(" Uhr", "").replace(".", ":")
    return text if _SITTING_TIME.fullmatch(text) else None


def _count(value: Any) -> bool:
    """A report count the parser writes: a plain int of at least 0 (bool is an
    int subclass, and a malformed count is unknown, never a crash)."""
    return type(value) is int and value >= 0


def report_gaps(report: Mapping[str, Any]) -> dict[str, Gap | None]:
    """The gap of each of ``COMPONENTS`` in one cached report, None where it is
    complete."""
    summary = report.get("validation_summary") or {}
    return {
        "votes": _votes_gap((report.get("acquisition") or {}).get("votes"), summary),
        "speeches": _speeches_gap(report, summary),
        "times": _times_gap(report, summary),
    }


@dataclass(frozen=True)
class Acquisition:
    """One component of one Sitzung: how its fetch ended (None where the report
    does not say), what is still missing, and when it was fetched and tried."""

    state: AcquisitionState | None
    gap: Gap | None
    acquired_at: str | None = None
    attempted_at: str | None = None


def report_acquisition(report: Mapping[str, Any]) -> dict[str, Acquisition]:
    """The row of each of ``STORED_COMPONENTS`` for one cached report. Reden and
    times come with the XML, which carries no time of its fetch."""
    gaps = report_gaps(report)
    recorded = report.get("acquisition") or {}
    parsed = (report.get("validation_summary") or {}).get("xml_speech_count") is not None
    xml = AcquisitionState.COMPLETE if parsed else AcquisitionState.FAILED
    profiles = recorded.get("profiles") or {}
    state = _recorded_state(profiles)
    gap = (None if state is AcquisitionState.COMPLETE else Gap(GapReason.NOT_RECORDED) if state is None
           else Gap(GapReason.NOT_REQUESTED, state) if state is AcquisitionState.NOT_REQUESTED
           else Gap(GapReason.PARTIAL_FETCH, state))
    votes = recorded.get("votes") or {}
    return {
        "votes": Acquisition(_recorded_state(votes), gaps["votes"], votes.get("acquired_at"), votes.get("attempted_at")),
        "speeches": Acquisition(xml, gaps["speeches"]),
        "times": Acquisition(xml, gaps["times"]),
        "profiles": Acquisition(state, gap, profiles.get("acquired_at"), profiles.get("attempted_at")),
    }


def _recorded_state(facts: Mapping[str, Any]) -> AcquisitionState | None:
    try:
        return AcquisitionState(facts.get("acquisition_state"))
    except ValueError:
        return None


def _votes_gap(votes: Mapping[str, Any] | None, summary: Mapping[str, Any]) -> Gap | None:
    """Votes are complete when their acquisition says so *and* carries
    ``acquired_at``, every vote it found hangs on a TOP and the scan recorded how
    it ended."""
    state = _recorded_state(votes or {})
    if state is None:
        return Gap(GapReason.NOT_RECORDED)
    if state is AcquisitionState.NOT_REQUESTED:
        return Gap(GapReason.NOT_REQUESTED, state)
    if state is not AcquisitionState.COMPLETE:
        codes = {str(code) for code in votes.get("failure_reasons") or ()}
        reason = next((reason for code, reason in VOTE_FAILURES.items() if code in codes), GapReason.PARTIAL_FETCH)
        pages = summary.get("roll_call_scan_pages") if reason is GapReason.SCAN_BUDGET_EXHAUSTED else None
        return Gap(reason, state, pages if _count(pages) and pages else None)
    if not votes.get("acquired_at"):
        return Gap(GapReason.NO_ACQUIRED_AT, state)
    if summary.get("unmatched_roll_call_vote_count"):
        return Gap(GapReason.VOTES_WITHOUT_ITEM, state)
    if summary.get("roll_call_scan_end") != COMPLETE_SCAN_END:
        # A stamp from before scans recorded how they ended was also given to
        # scans that ran out of pages.
        return Gap(GapReason.NO_SCAN_END, state)
    return None


def _speeches_gap(report: Mapping[str, Any], summary: Mapping[str, Any]) -> Gap | None:
    """Reden are complete when the XML was parsed, stops nowhere (E16) and the
    sitting withheld no unit (ADR 0005 "Facts"), whatever the unit would be."""
    if summary.get("xml_speech_count") is None:
        return Gap(GapReason.NOT_PARSED)
    if "protocol_cut" not in summary or summary.get("cut_rule_version") != protocol_cut.CUT_RULE_VERSION:
        return Gap(GapReason.NO_CUT_CHECK)
    if summary["protocol_cut"]:
        # Outranks withheld units: what the file lacks is larger and unknown.
        return Gap(GapReason.CUT_PROTOCOL if protocol_cut.dip_indexed(report) else GapReason.CUT_PROTOCOL_UNINDEXED)
    withheld = summary.get("withheld_unit_count")
    if not _count(withheld):
        return Gap(GapReason.NO_WITHHELD_COUNT)
    return Gap(GapReason.WITHHELD_UNITS) if withheld else None


def _times_gap(report: Mapping[str, Any], summary: Mapping[str, Any]) -> Gap | None:
    if summary.get("xml_speech_count") is None:
        return Gap(GapReason.NOT_PARSED)
    header = (report.get("protocol") or {}).get("xml_header") or {}
    printed = all(sitting_clock(header.get(key)) for key in ("sitzung_start", "sitzung_end"))
    return None if printed else Gap(GapReason.NO_SITTING_TIMES)
