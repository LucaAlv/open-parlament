"""Writes the Sitzungen page tests/sittings_browser_check.js runs against.

Usage: python3 tests/sittings_browser_fixture.py <out-dir>   (writes <out-dir>/index.html)

Not a ``test_*.py`` module, so unittest discovery skips it. The page opens on its
own in a browser; only its links lead nowhere. Six Dossiers in two Wahlperioden
and one under a number that names none (``DOSSIERS``), one sitting only the DIP
catalogue knows, and two excluded sittings (``EXCLUDED``), one without a date and
with text that has no place to break.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: puts scripts/ on sys.path, as every tests/_*_fixture.py does
import build_site as build

#: WP 21: 3, WP 20: 2, unknown: 1. The check repeats these counts as literals.
DOSSIERS = ("21/12", "21/11", "21/10", "20/9", "20/8", "ohne Nummer")

EXCLUDED: list[dict[str, Any]] = [
    {"document_number": "18/20", "date": "2014-03-13", "reason": "source_defect",
     "reason_detail": "Die Datei der 20. Sitzung enthält die 21. Sitzung."},
    {"document_number": "19/7", "reason": "awaiting_acquisition",
     "reason_detail": "https://example.org/" + "ohneumbruch" * 20},
]


def _protocol(number: str, index: int) -> dict[str, Any]:
    return {"id": str(index), "dokumentnummer": number, "datum": "2026-06-12", "titel": f"Protokoll der Sitzung {number}"}


def _entry(number: str, index: int) -> dict[str, Any]:
    items = [
        {"index": top, "top_id": f"TOP {top}", "heading": f"Beratung des Antrags {top}", "xml_speech_count": 10 - top}
        for top in range(1, 4)
    ]
    slug = f"plenarprotokoll-{index}"
    return {
        "report": {
            "protocol": _protocol(number, index),
            "agenda_items": items,
            "validation_summary": {"xml_top_count": 3, "xml_speech_count": 1234, "unique_person_ids": 98},
        },
        "page_path": Path(f"{slug}.html"),
        "report_path": Path(f"{slug}.json"),
        "slug": slug,
    }


def write_sittings_fixture(output: Path) -> None:
    entries = [_entry(number, index) for index, number in enumerate(DOSSIERS)]
    catalogue = [entry["report"]["protocol"] for entry in entries] + [_protocol("17/1", 99)]
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(build.render_overview(catalogue, entries, excluded_sittings=EXCLUDED), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <out-dir>")
    write_sittings_fixture(Path(sys.argv[1]))
