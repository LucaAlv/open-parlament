"""Writes the four text pages tests/text_pages_browser_check.js runs against.

Usage: python3 tests/text_pages_browser_fixture.py <site-dir>   (writes bundestag.html, impressum.html,
datenschutz.html, sources.html and assets/)

Not a ``test_*.py`` module, so unittest discovery skips it. The operator is
invented; the address and the link are as long as a narrow phone has to bear. The Datenstand
shows four different states.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: side-effect import that puts scripts/ on sys.path, as in the other fixtures
from render import static
from render.pages import bundestag, datenschutz, impressum, quellen
from render.shell import Sitting
from sitting_coverage import SittingCoverage

OPERATOR = {
    "name": "Erika Muster",
    "street": "Musterstraße 1",
    "postal_code": "12345",
    "city": "Musterstadt",
    "email": "eine-lange-adresse-fuer-das-impressum@beispielhochschule.example.org",
    "hosting.provider": "Beispiel Hosting GmbH",
    "hosting.address": "Hostweg 2, 54321 Hoststadt",
    "hosting.privacy_url": "https://hosting.example.org/unternehmen/rechtliches/datenschutzbestimmungen",
    "hosting.log_retention": "7 Tage",
    "supervisory_authority.name": "Landesbeauftragte für Datenschutz Musterland",
    "supervisory_authority.url": "https://datenschutz.example.org/",
}

MANIFEST = {
    "generated_at": "2026-12-30T20:32:52Z",
    "domains": {
        "votes": {"presentation_state": "ready", "acquired_at": "2026-12-17T21:45:42Z"},
        "profiles": {"presentation_state": "partial", "acquired_at": "2026-07-01T10:00:00Z", "attempted_at": "2026-12-18T08:00:00Z"},
        "roster": {"presentation_state": "unavailable", "attempted_at": "2026-12-18T08:00:00Z", "source_updated_at": "2026-12-01T08:00:00Z"},
        "summaries": {"presentation_state": "omitted"},
    },
}
DOSSIERS = [("18/19", 18, date(2014, 3, 12)), ("21/116", 21, date(2026, 12, 11))]
COVERAGE = SittingCoverage.build(DOSSIERS, [*DOSSIERS, ("18/20", 18, date(2014, 3, 13))], date(2026, 12, 22), catalog_date=date(2026, 12, 17))


def main(directory: Path) -> None:
    static.write(directory)
    pages = {
        "bundestag.html": bundestag.page(),
        "impressum.html": impressum.page(OPERATOR),
        "datenschutz.html": datenschutz.page(OPERATOR, data_base_url="https://downloads.example.org/"),
        "sources.html": quellen.page(
            newest=Sitting("21/116", "2026-12-11"), database_href="https://downloads.example.org/open-parlament.sqlite",
            database_page_href="database.html", publication_manifest=MANIFEST, coverage=COVERAGE,
        ),
    }
    for name, markup in pages.items():
        (directory / name).write_text(markup, encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
