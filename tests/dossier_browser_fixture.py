"""Writes the Dossier tests/dossier_browser_check.js runs against.

Usage: python3 tests/dossier_browser_fixture.py <site-dir>   (writes protocols/sitting.html and assets/)

Not a ``test_*.py`` module, so unittest discovery skips it. The Sitzung is the one of
``_dossier_fixture`` and a Tagesordnungspunkt whose subject has more than 300 characters.
"""
from __future__ import annotations

import sys
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: side-effect import that puts scripts/ on sys.path, as in the other fixtures
import _dossier_fixture as fixture
import _site_store_fixture as store_fixture
from render import static

LONG_SUBJECT = "Beratung des Antrags der Fraktion der SPD " + "Für eine Waldbewirtschaftungsbeschleunigungsverordnung und gegen das Trockenlegen der Moore " * 4


def main(directory: Path) -> None:
    sitting = fixture.sitting()
    sitting["agenda_items"].append(fixture.item(5, "Zusatzpunkt 2", LONG_SUBJECT.strip(), xml_speakers=[fixture.rede(51, 1, "Dr. Annegret Wiesengrund-Waldhausen", "W" * 400, page=118)]))
    static.write(directory)
    page = directory / "protocols" / "sitting.html"
    page.parent.mkdir(parents=True)
    page.write_text(store_fixture.dossier(sitting), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
