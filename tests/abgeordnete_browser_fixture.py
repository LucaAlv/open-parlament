"""Writes the Abgeordnete list page tests/abgeordnete_browser_check.js runs against.

Usage: python3 tests/abgeordnete_browser_fixture.py <site-dir>   (writes <site-dir>/abgeordnete/index.html, person.html and the assets)

Not a ``test_*.py`` module, so unittest discovery skips it. The page is
``abgeordnete.index_page`` over hand-made persons: the names the search must find
through accents and ß, and the longest names, Wahlkreise and roles a phone must fit.
The browser check addresses rows by these names; keep both in step.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: side-effect import that puts scripts/ on sys.path, as in the other fixtures
import build_site as build
from render import static
from render.pages import abgeordnete


#: The basis the build gives every person (``persons.memberships``).
BASIS = {"source": "roll_call", "wahlperiode": 21, "date": "2026-12-11"}


def person(person_id: str, name: str, party: str | None, reden: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": person_id,
        "name": name,
        "party": party,
        "mandates": None,
        "mandates_stand": "2026-04-29T08:03:03+00:00",
        "speech_count": reden,
        "contribution_count": 0,
        "membership": "current",
        "membership_basis": BASIS,
        "mandate_wahlperioden": [],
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
        mandates=[{"wahlperiode": 21, "mandatsart": "Landesliste", "wahlkreis_nummer": 16, "landesliste": "MV", "wahlkreis_land": "MV",
                   "wahlkreis_name": "Mecklenburgische Seenplatte I – Vorpommern-Greifswald II"}],
    ),
    person("p-004", "Charlotte Schneidewind-Hartnagel", "BÜNDNIS 90/DIE GRÜNEN", 3),
    person("p-005", "Lena Ohnefraktion", None, 0),
    # Former MdBs.
    person("p-006", "Michael Kießling", "CDU/CSU", 41, membership="former", mandate_wahlperioden=[18, 19, 20]),
    person(
        "p-007",
        "Dr. h. c. (Univ Kyiv) Hans Michelbach",
        "BÜNDNIS 90/DIE GRÜNEN",
        9,
        membership="former",
        mandate_wahlperioden=[18, 19, 20],
    ),
    # Redner outside both lists, with the longest role text the page prints.
    person(
        "p-008",
        "Anke Schwarzelühr-Sutter",
        None,
        5,
        membership=None,
        sprechrollen=["Bundesregierung", "Bundesrat"],
        mandat_in_protocols=True,
    ),
]


#: One Personenseite with every section, for tests/person_page_browser_check.js: a change of Zugehörigkeit, a title of
#: more than four lines, each Stimme, two Wahlperioden, a Beitrag and the longest name.
TITLE = "Beratung des Antrags der Fraktion der FDP " + "Wahlprüfung, Immunität und Geschäftsordnung des Deutschen Bundestages neu regeln " * 8
DETAIL = person(
    "p-007", "Dr. h. c. (Univ Kyiv) Hans Michelbach-Schneidewind-Hartnagel", "BÜNDNIS 90/DIE GRÜNEN", 2,
    membership="former", mandate_wahlperioden=[20], sprechrollen=["Bundesregierung"], wahlperioden=[20, 21], is_mdb=True,
    profile_url="https://www.bundestag.de/abgeordnete/biografien/M/michelbach-000000", mandates_stand="2026-04-29",
    mandates=[{"mdb_id": "11000001", "wahlperiode": 20, "valid_from": "2021-10-26", "valid_until": "2025-03-26", "zugehoerigkeiten": [
        {"party": "BÜNDNIS 90/DIE GRÜNEN", "valid_from": "2021-10-26", "valid_until": "2024-02-02"},
        {"party": "fraktionslos", "valid_from": "2024-02-02", "valid_until": "2025-03-26"}]}],
    speeches=[{"rede_id": "ID1", "item_index": 0, "document_number": number, "heading": heading, "date": day, "page": "14405", "char_count": 3466,
                # One word as long as the longest in the store, which a phone has to break.
                "snippet": "Meine Damen und Herren! Das „Gesundheitsversorgungsstärkungsgesetz“, " + "liebe Gäste, " * 12}
              for number, heading, day in (("21/84", TITLE, "2026-06-12"), ("20/9", "Aktuelle Stunde", "2022-01-13"))],
    contribution_counts={"zwischenfrage": 1},
    contribution_links=[{"document_number": "21/84", "id": "contribution-v1-c1", "kind": "zwischenfrage", "date": "2026-06-12"}],
    votes=[{"vote_id": kind, "vote": kind, "date": day, "title": f"Abstimmung {kind}", "document_number": number, "inverted": kind == "no",
            "detail_url": "https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=900"}
           for kind, number, day in (("yes", "21/84", "2026-06-12"), ("no", "21/84", "2026-06-12"),
                                     ("abstain", "20/9", "2022-01-13"), ("absent", "20/9", "2022-01-13"))],
    vote_tally={"yes": 1, "no": 1, "abstain": 1, "absent": 1},
)


def write_abgeordnete_fixture(site: Path) -> None:
    static.write(site)
    output = site / "abgeordnete"
    output.mkdir(parents=True, exist_ok=True)
    newest = build.render_shell.Sitting("21/116", "2026-12-11")
    (output / "index.html").write_text(abgeordnete.index_page(PERSONS, newest=newest), encoding="utf-8")
    (output / "person.html").write_text(abgeordnete.person_page(DETAIL, newest=newest), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <site-dir>")
    write_abgeordnete_fixture(Path(sys.argv[1]))
