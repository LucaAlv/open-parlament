"""The Lobbyregistergesetz (Vorgang 266665) in Sitzung 19/218: three readings DIP
records and the report assigns to no Tagesordnungspunkt. The positions are DIP's own
records, without the fields nothing here reads."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from _site_store_fixture import persistable

LOBBYREGISTER = "266665"
_TITLE = ("Gesetz zur Einführung eines Lobbyregisters für die Interessenvertretung gegenüber dem Deutschen Bundestag "
          "und gegenüber der Bundesregierung (Lobbyregistergesetz - LobbyRG)")


def _reading(position_id: str, step: str, start: int, end: int, quadrants: str, *, nachtrag: bool = False,
             decision: bool = True, activities: int = 0) -> dict[str, Any]:
    position = {
        "id": position_id, "vorgang_id": LOBBYREGISTER, "vorgangsposition": step, "vorgangstyp": "Gesetzgebung",
        "titel": _TITLE, "dokumentart": "Plenarprotokoll", "datum": "2021-03-25", "aktivitaet_anzahl": activities,
        "nachtrag": nachtrag, "fortsetzung": False,
        "fundstelle": {"dokumentnummer": "19/218", "datum": "2021-03-25", "anfangsseite": start, "endseite": end,
                       "anfangsquadrant": quadrants[0], "endquadrant": quadrants[1],
                       "pdf_url": f"https://dserver.bundestag.de/btp/19/19218.pdf#P.{start}",
                       "xml_url": "https://dserver.bundestag.de/btp/19/19218.xml"},
    }
    if decision:
        position["beschlussfassung"] = [{"beschlusstenor": "Annahme in Ausschussfassung", "dokumentnummer": "19/22179, 19/27922", "seite": "27602B"}]
    return position


def lobbyregister_positions() -> list[dict[str, Any]]:
    return [_reading("589007", "2. Beratung", 27594, 27602, "AD", activities=9),
            _reading("589266", "2. Beratung", 27672, 27677, "DA", nachtrag=True, decision=False, activities=23),
            _reading("589008", "3. Beratung", 27602, 27602, "BB")]


def lobbyregister_entry() -> dict[str, Any]:
    """The sitting with one Tagesordnungspunkt, one Rede on it, and no position."""
    [entry] = persistable([{
        "report": {
            "protocol": {"id": "5401", "dokumentnummer": "19/218", "datum": "2021-03-25", "titel": "Protokoll der 218. Sitzung",
                         "xml_header": {"wahlperiode": "19", "sitzung_nr": "218"}},
            "agenda_items": [{
                "index": 7, "top_id": "Tagesordnungspunkt 10", "heading": "Zweite und dritte Beratung des Entwurfs eines Lobbyregistergesetzes",
                "xml_speech_count": 1,
                "xml_speakers": [{"rede_id": "ID1921806000", "sequence": 1, "char_count": 900, "text": "Rede", "paragraphs": ["Rede"], "paragraph_count": 1,
                                  "source_page": {"page": 27594, "quadrant": "A"},
                                  "speaker": {"display_name": "Ada Example", "first_name": "Ada", "last_name": "Example", "fraktion": "SPD", "xml_redner_id": "11000001"}}],
                "api": {"positions": [], "linked_drucksachen": []}, "votes": [],
            }],
            "api_records": {"vorgangspositionen": lobbyregister_positions()},
        },
        "page_path": Path("plenarprotokoll-19-218.html"),
    }])
    return entry
