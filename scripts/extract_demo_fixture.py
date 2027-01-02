#!/usr/bin/env python3
"""Extract the committed Plenarprotokoll 21/84 demo from official XML.

This helper is intentionally network-free. Download the XML separately from
https://dserver.bundestag.de/btp/21/21084.xml, then pass its local path here.

The fixture is one agenda item of the sitting (TOP 32 a/b), parsed by the
current parser and counted under the current speech rule
(``speech_kinds.VERSION``), which it records in ``validation_summary`` exactly
as a real report does. The demo build persists it into a store, and the store
refuses a report made under another rule, so a rule change makes the demo fail
until this script is re-run. The output depends only on the XML: the same file
gives the same fixture byte for byte.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import protocol_text
import reviewed_units
import validate_dip_protocol as dip
import zwischenrufe


DOCUMENT_NUMBER = "21/84"
DOCUMENT_ID = "official-demo-21-84"
PDF_URL = "https://dserver.bundestag.de/btp/21/21084.pdf"
XML_URL = "https://dserver.bundestag.de/btp/21/21084.xml"
#: Each Antrag's own title, as printed on its Drucksache (checked against the
#: dserver PDFs). DIP gives every Vorgang its own title; copying the joint
#: "a) … b) …" agenda heading into both made the demo radar show one bold
#: block instead of the two titles a real build lists.
TITLES = {
    "21/6354": "Deutschland in die KI-Zukunft bringen – Für einen nationalen Aufbruch an die digitale Weltspitze",
    "21/4833": (
        "Technologische Souveränität durch deutsches Fachwissen sichern – Staatliche Koordination "
        "für ein europäisches KI-Kooperationsprojekt nach Vorbild von Airbus starten"
    ),
}


def extract_report(xml_path: Path) -> dict[str, Any]:
    xml_text = xml_path.read_text(encoding="utf-8")
    parsed = dip.parse_protocol_xml(xml_text)
    header = parsed.get("xml_protocol") or {}
    if f"{header.get('wahlperiode')}/{header.get('sitzung_nr')}" != DOCUMENT_NUMBER:
        raise ValueError(f"{xml_path} is not the XML of Plenarprotokoll {DOCUMENT_NUMBER}")
    matches = [
        item
        for item in parsed.get("agenda_items") or []
        if "Deutschland in die KI-Zukunft bringen" in str(item.get("heading") or "")
    ]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one TOP 32 match, found {len(matches)}")

    source_item = matches[0]
    documents = source_item.get("drucksachen") or []
    if [document.get("dokumentnummer") for document in documents] != ["21/6354", "21/4833"]:
        raise ValueError("TOP 32 source documents changed; review the fixture before updating")
    heading = " ".join(str(source_item.get("heading") or "").split())
    for number, title in TITLES.items():
        if title not in heading:
            raise ValueError(f"title of {number} is not in the TOP 32 heading; review the fixture before updating")
    speeches = source_item.get("speeches") or []
    # A deliberate tripwire: a change to what counts as a Rede must be reviewed
    # against the demo before the fixture is regenerated. Since A1 the
    # Kurzintervention ID218403400 and its Erwiderung ID218403500 are Beiträge.
    if len(speeches) != 14:
        raise ValueError(f"expected 14 TOP 32 Reden, found {len(speeches)}")

    positions = []
    for index, document in enumerate(documents, 1):
        positions.append(
            {
                "id": f"fixture-position-{index}",
                "vorgang_id": f"fixture-procedure-{document['dokumentnummer'].replace('/', '-')}",
                "vorgangsposition": "Beratung und Ausschussüberweisung",
                "vorgangstyp": "Antrag",
                "titel": TITLES[document["dokumentnummer"]],
                "dokumentart": "Drucksache",
                "aktivitaet_anzahl": 0,
                "source": {
                    "dokumentnummer": document["dokumentnummer"],
                    "pdf_url": document["url"],
                },
                "mitberaten": [],
            }
        )

    # Every XML-derived key comes from the helper a real report is built with, so
    # the fixture cannot fall behind the parser's fields (Reden and Beiträge alike).
    item = {
        "index": 1,
        **dip.xml_top_fields(source_item),
        "top_id": "Tagesordnungspunkt 32 a/b",
        "api": {
            "positions": positions,
            "linked_drucksachen": [
                {
                    "dokumentnummer": document["dokumentnummer"],
                    "url": document["url"],
                    "drucksachetyp": "Antrag",
                    "datum": "2026-06-12",
                    "titel": TITLES[document["dokumentnummer"]],
                    "urheber": ["Fraktion der AfD"],
                    "vorgang_id": positions[index]["vorgang_id"],
                    "vorgangsposition_id": positions[index]["id"],
                }
                for index, document in enumerate(documents)
            ],
        },
        "votes": [],
    }
    report = {
        "fixture_provenance": {
            "source": XML_URL,
            "extracted_scope": "Plenarprotokoll 21/84, Tagesordnungspunkt 32 a/b",
            "note": "DIP position wrappers are fixture-derived from the two XML Drucksachen.",
            "regenerate": "python3 scripts/extract_demo_fixture.py --xml 21084.xml --output tests/fixtures/demo-report-21-84.json",
        },
        "protocol": {
            "id": DOCUMENT_ID,
            "dokumentnummer": DOCUMENT_NUMBER,
            "datum": "2026-06-12",
            "titel": "Plenarprotokoll 21/84",
            "pdf_url": PDF_URL,
            "xml_url": XML_URL,
            "xml_header": parsed.get("xml_protocol") or {},
            "xml_sha256": parsed["xml_sha256"],
            # The reviewed entries it was parsed under (R3): without it the
            # report reads as stale (build_site.stale_causes).
            "reviewed_digest": parsed["reviewed_digest"],
        },
        "sampled_people": [],
        "agenda_items": [item],
        # Sitting-level Beiträge (zu Protokoll gegebene Reden outside any TOP)
        # lie outside the extracted scope.
        "xml_contributions": [],
        "warnings": [],
        "validation_summary": {
            "xml_top_count": 1,
            # speech_kinds_version, the counts of Reden, Beiträge per Kind and
            # printed Drucksachen, over the extracted TOP alone, from the helper a real report uses.
            **dip.contribution_summary([source_item]),
            # 21/84 prints no notice of a first edition: the rule reads it whole (E16).
            **dip.protocol_cut.cut_summary(parsed, []),
            "unique_person_ids": len(
                {
                    (speech.get("speaker") or {}).get("xml_redner_id")
                    for speech in speeches
                    if (speech.get("speaker") or {}).get("xml_redner_id")
                }
            ),
            "extracted_text_char_count": sum(int(speech.get("char_count") or 0) for speech in speeches),
        },
    }
    # Of the whole sitting: a report counts no smaller unit (docs/plans/zwischenrufe-zahlen.md).
    zwischenrufe.count_report(report, protocol_text.read_protocol(xml_text), report["protocol"]["dokumentnummer"])
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, required=True, help="Local official Plenarprotokoll 21/84 XML file.")
    parser.add_argument("--output", type=Path, required=True, help="Fixture JSON path to write.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        reviewed_units.load()
    except reviewed_units.ReviewedUnitsError as exc:
        print(f"ERROR [reviewed-units]: {exc}", file=sys.stderr)
        return 1
    report = extract_report(args.xml)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
