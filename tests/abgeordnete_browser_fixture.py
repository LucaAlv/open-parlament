"""Writes the Abgeordnete list page tests/abgeordnete_browser_check.js runs against.

Usage: python3 tests/abgeordnete_browser_fixture.py <out-dir>   (writes <out-dir>/index.html)

Not a ``test_*.py`` module, so unittest discovery skips it. The page is
``render_abgeordnete_index`` over hand-made persons: the names the search must find
through accents and ß, and the longest names, Wahlkreise and roles a phone must fit.
The browser check addresses rows by these names; keep both in step.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: side-effect import that puts scripts/ on sys.path, as in the other fixtures
import build_site as build


def person(person_id: str, name: str, party: str | None, speeches: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": person_id,
        "name": name,
        "party": party,
        "wahlkreis": None,
        "bundesland": None,
        "speech_count": speeches,
        "contribution_count": 0,
        "is_mdb": True,
        "current_mdb": True,
        "roster_wahlperioden": [],
        "sprechrollen": [],
        **extra,
    }


PERSONS: list[dict[str, Any]] = [
    # Current MdBs.
    person("p-001", "Sevim Dağdelen", "BSW", 12),
    person("p-002", "Falko Droßmann", "SPD", 7),
    person(
        "p-003",
        "Dr. Cornell-Anette Babendererde",
        "CDU/CSU",
        1234,
        wahlkreis="Mecklenburgische Seenplatte I – Vorpommern-Greifswald II",
        bundesland="Mecklenburg-Vorpommern",
    ),
    person("p-004", "Charlotte Schneidewind-Hartnagel", "BÜNDNIS 90/DIE GRÜNEN", 3),
    person("p-005", "Lena Ohnefraktion", None, 0),
    # Former MdBs (earlier Wahlperioden only).
    person("p-006", "Michael Kießling", "CDU/CSU", 41, current_mdb=False, roster_wahlperioden=[18, 19, 20]),
    person(
        "p-007",
        "Dr. h. c. (Univ Kyiv) Hans Michelbach",
        "BÜNDNIS 90/DIE GRÜNEN",
        9,
        current_mdb=False,
        roster_wahlperioden=[18, 19, 20],
    ),
    # Redner outside the roster, with the longest role text the page prints.
    person(
        "p-008",
        "Anke Schwarzelühr-Sutter",
        None,
        5,
        is_mdb=False,
        current_mdb=False,
        sprechrollen=["Bundesregierung", "Bundesrat"],
        mandat_in_protocols=True,
    ),
]


def write_abgeordnete_fixture(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(build.render_abgeordnete_index(PERSONS), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <out-dir>")
    write_abgeordnete_fixture(Path(sys.argv[1]))
