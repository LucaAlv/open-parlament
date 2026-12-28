"""How completely a Sitzung is acquired, component by component, judged from its
cached report. ``publication_state`` owns the vocabulary (``Gap``, ``GapReason``).

A component is complete only with evidence: absent is unknown, and unknown is a gap."""
from __future__ import annotations

import re
from typing import Any, Mapping

import protocol_cut
from publication_state import VOTE_FAILURES, AcquisitionState, Gap, GapReason

#: What the facts judge a period by.
COMPONENTS = ("votes", "speeches", "times")

#: How a roll-call scan may end for its votes to count as verified.
COMPLETE_SCAN_ENDS = ("date_passed", "list_end")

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


def _votes_gap(votes: Mapping[str, Any] | None, summary: Mapping[str, Any]) -> Gap | None:
    """Votes are complete when their acquisition says so *and* carries
    ``acquired_at``, every vote it found hangs on a TOP and the scan recorded how
    it ended."""
    if not votes:
        return Gap(GapReason.NOT_RECORDED)
    try:
        state = AcquisitionState(votes.get("acquisition_state"))
    except ValueError:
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
    if summary.get("roll_call_scan_end") not in COMPLETE_SCAN_ENDS:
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
