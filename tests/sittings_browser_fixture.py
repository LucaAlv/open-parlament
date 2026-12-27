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
from _sittings import listed, overview, sitting
from render import static

#: WP 21: 3, WP 20: 2, unknown: 1. The check repeats these counts as literals.
DOSSIERS = {"21/12": "2026-06-12", "21/11": "2026-06-11", "21/10": "2026-06-02", "20/9": "2024-01-31", "20/8": "2024-01-30",
            "ohne Nummer": None}

#: In sitting order, as the store gives them.
EXCLUDED: list[dict[str, Any]] = [
    {"document_number": "18/20", "date": "2014-03-13", "reason": "source_defect",
     "reason_detail": "Die Datei der 20. Sitzung enthält die 21. Sitzung."},
    {"document_number": "19/7", "date": None, "reason": "awaiting_acquisition",
     "reason_detail": "https://example.org/" + "ohneumbruch" * 20},
]


def write_sittings_fixture(output: Path) -> None:
    # The first heading chains more titles than a row shows.
    items = [("TOP 1", "Beratung des Antrags der Fraktion der AfD " + "Windkraft im Wald und auf dem freien Feld neu ordnen " * 8, 9),
             ("TOP 2", "Beratung des Antrags 2", 8), ("TOP 3", "Beratung des Antrags 3", 7)]
    links = {f"{kind}_url": f"https://dserver.bundestag.de/btp/21/21012.{kind}" for kind in ("pdf", "xml")}
    sittings = [sitting(number, day, items=items, **links) for number, day in DOSSIERS.items()]
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(
        overview(sittings, listed=listed(sittings, extra=1), exclusions=EXCLUDED), encoding="utf-8")
    static.write(output)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <out-dir>")
    write_sittings_fixture(Path(sys.argv[1]))
