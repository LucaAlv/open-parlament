"""Writes the three text pages tests/text_pages_browser_check.js runs against.

Usage: python3 tests/text_pages_browser_fixture.py <site-dir>   (writes bundestag.html, impressum.html, datenschutz.html and assets/)

Not a ``test_*.py`` module, so unittest discovery skips it. The operator is
invented; the address and the link are as long as a narrow phone has to bear.
"""
from __future__ import annotations

import sys
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: side-effect import that puts scripts/ on sys.path, as in the other fixtures
from render import static
from render.pages import bundestag, datenschutz, impressum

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


def main(directory: Path) -> None:
    static.write(directory)
    pages = {
        "bundestag.html": bundestag.page(),
        "impressum.html": impressum.page(OPERATOR),
        "datenschutz.html": datenschutz.page(OPERATOR, data_base_url="https://downloads.example.org/"),
    }
    for name, markup in pages.items():
        (directory / name).write_text(markup, encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
