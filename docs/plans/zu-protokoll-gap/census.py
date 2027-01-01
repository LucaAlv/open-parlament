#!/usr/bin/env python3
"""Census: Reden zu Protokoll DIP lists and the store lacks, per sitting, and
the sittings whose Protokoll XML stops before the sitting ends.

Read-only. Usage, from a data directory of a replay:

    uv run --no-project --python 3.13 python -I census.py DATA_DIR > per-sitting.tsv

DATA_DIR holds `open-parlament.sqlite`, `plenarprotokoll-*.json` and
`xml/plenarprotokoll-*.xml`. A row is printed for each sitting whose DIP and
stored count of Reden zu Protokoll differ or whose XML prints the notice of a
first edition ("Der gesamte und damit endgültige Stenografische Bericht der N.
Sitzung wird am … veröffentlicht."). Totals and the sittings where DIP lists a
Rede past the XML's last `<rede>` without the notice go to stderr, and after
them two counts over every sitting's zu-Protokoll annexes (`<anlagen-text>`
blocks `validate_dip_protocol.zu_protokoll_annex_type` names): the speaker
markers (`<p klasse="redner">`) of their `<rede>`s, and how many name no
Redner-ID (`redner_key` is None); and the page anchors anywhere in the annexes'
`<anlagen-text>` blocks, and how many have no `id`. docs/source-errors.md E17
and TODOS.md ("Loose annex paragraphs") quote both.

The cut is the page and quadrant of the last `<rede>` outside the annexes, as the
XML's own Inhaltsverzeichnis gives it (20/210: as DIP gives it). DIP positions after it are in the part the
XML does not print. A turn that starts in the cut's own quadrant is not counted
after it. The chair's farewells and greetings, which DIP types as "Rede" ("… ,
Bundestagsvizepräs."; the store holds none of the 624 in 806 sittings as a Rede), are
not counted as Reden after it either. The Fragen and Antworten of a Fragestunde stand outside any
`<rede>` and can fall after the last one in a complete file too; they are in
`dip_letzter_beitrag_gesprochen` and in no count after the cut.

The TSV columns, one row per sitting. A value the census cannot know is empty, never 0: where the
Inhaltsverzeichnis gives no page for any `<rede>` of the Sitzungsverlauf, there is no cut to count from, and the
totals on stderr add nothing after it for that sitting.

    sitzung                  Wahlperiode/number
    datum                    the sitting's date, as DIP gives it
    teilausgabe              ja where the XML prints the notice of a first edition, else nein
    endgueltig_am            the date the notice announces the final edition for; empty without one
    dip_zu_protokoll         DIP's Aktivitäten "Rede (zu Protokoll gegeben)"
    gespeichert_zu_protokoll stored Beiträge of kind zu_protokoll
    fehlend_zu_protokoll     dip_zu_protokoll minus gespeichert_zu_protokoll; negative where the store holds
                             more than DIP lists
    dip_reden                DIP's Aktivitäten "Rede", the chair's included
    gespeichert_reden        stored Reden
    xml_letzte_rede          the cut: page and quadrant of the last <rede>; empty without a page
    dip_letzter_beitrag_gesprochen
                             page and quadrant of DIP's last spoken Aktivität; empty where none gives a page
    dip_reden_danach         DIP Reden after the cut, the chair's left out; empty without a cut
    dip_zwischenfragen_kurzinterventionen_erwiderungen_danach
                             DIP's Zwischenfragen, Kurzinterventionen and Erwiderungen after it; empty without a cut
    dip_schriftl_par31       DIP's written Erklärungen under § 31
    dip_vorgangspositionen_danach
                             DIP Vorgangspositionen that start after the cut; empty without a cut
    abstimmungen             stored roll-call votes
    abstimmungen_ohne_top    of those, the ones under no Tagesordnungspunkt
    xml_sitzungsende         the XML head's sitting end; empty without one
"""

from __future__ import annotations

import collections
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import protocol_text  # noqa: E402
import rede_turns  # noqa: E402
import validate_dip_protocol as dip  # noqa: E402

NOTICE = re.compile(r"gesamte und damit endgültige Stenografische Bericht")
NOTICE_DATE = re.compile(r"Sitzung wird am (\d+\.\s*\w+ \d{4})")
XREF = re.compile(r'<xref[^>]*\bref-type="rede"[^>]*>', re.S)
SPOKEN = {
    "Rede", "Kurzintervention", "Erwiderung", "Zwischenfrage", "Frage", "Antwort", "Zusatzfrage",
    "Zur Geschäftsordnung BT", "Einleitende Ausführungen und Beantwortung", "Berichterstattung",
    "Berichterstattung und Beantwortung", "Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT",
    "Mündliche Erklärung gem. § 31 Geschäftsordnung BT", "Persönliche Erklärung gem. § 32 Geschäftsordnung BT",
    "Erklärung zum Vermittlungsverfahren (§ 90 GO-BT, § 10 GO-VermA)", "Wortbeitrag",
}
ZP = "Rede (zu Protokoll gegeben)"
CHAIR = re.compile(r",\s*(Bundestags(vize)?präs|Alterspräs)")
TURNS = {"Zwischenfrage", "Kurzintervention", "Erwiderung"}
#: 20/210 prints its Inhaltsverzeichnis without page numbers. The place is DIP's for
#: its last `<rede>` (ID2021013400, Christiane Schenderlein).
CUT_FROM_DIP = {"20/210": (27367, "B")}


def place(text: str | None) -> tuple[int, str]:
    match = re.match(r"(\d+)\s*([A-D]?)", text or "")
    return (int(match[1]), match[2]) if match else (0, "")


def page_number(value: object) -> int:
    """A Vorgangsposition's ``anfangsseite``, a number or its digits as text; 0 for anything else."""
    text = str(value or "").strip()
    return int(text) if re.fullmatch(r"\d{1,9}", text) else 0


def xml_cut(xml: str) -> tuple[int, str]:
    body = xml[xml.find("<sitzungsverlauf") : xml.find("</sitzungsverlauf>")]
    ids = set(re.findall(r'<rede id="([^"]+)"', body))
    toc = xml[: xml.find("<sitzungsverlauf")]
    places = []
    for tag in XREF.findall(toc):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        if attrs.get("rid") in ids and attrs.get("pnr", "").isdigit():
            places.append((int(attrs["pnr"]), attrs.get("div", "")))
    return max(places, default=(0, ""))


def annex_counts(root: ET.Element) -> collections.Counter:
    """The speaker markers of the zu-Protokoll annexes' <rede>s and those without
    a Redner-ID; the page anchors of every annex block and those without an id.

    The count is over the raw XML, as the source prints it, at any depth of
    each block. It is not the count of the loose-text guard in
    ``validate_dip_protocol.mark_annex_texts``, which reads the direct ``<rede>``
    children of the same blocks after the reviewed rewrites: that holds 4,052
    markers on the 806 held files. Of the 8 more, seven are markers ``annex_rede``
    entries create (18/23, 18/34, 18/47, 18/63 two, 18/76, 18/155), and one is
    the source marker the 18/46 entry wraps into a ``<rede>``, which stands
    directly in the block and so outside this count. On the raw XML the direct children and any depth give the same 4,044."""
    counts: collections.Counter = collections.Counter()
    for block in root.findall("./anlagen/anlage/anlagen-text"):
        if dip.zu_protokoll_annex_type(block) is not None:
            for rede in block.iter("rede"):
                for marker in rede.findall("p[@klasse='redner']"):
                    counts["markers"] += 1
                    counts["markers_without_id"] += rede_turns.redner_key(marker.find("redner")) is None
        for anchor in block.iter("a"):
            if protocol_text.is_page_anchor(anchor):
                counts["anchors"] += 1
                counts["anchors_without_id"] += anchor.get("id") is None
    return counts


def main(data: Path) -> None:
    con = sqlite3.connect(f"file:{data}/open-parlament.sqlite?mode=ro", uri=True)
    stored_kinds: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for number, kind, count in con.execute(
        "SELECT p.document_number, c.kind, COUNT(*) FROM contributions c JOIN protocols p ON p.id = c.protocol_id GROUP BY 1, 2"
    ):
        stored_kinds[number][kind] = count
    stored_rows: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for table in ("speeches", "agenda_items", "withheld_units"):
        for number, count in con.execute(
            f"SELECT p.document_number, COUNT(*) FROM {table} t JOIN protocols p ON p.id = t.protocol_id GROUP BY 1"
        ):
            stored_rows[number][table] = count
    votes = dict(con.execute("SELECT p.document_number, COUNT(*) FROM votes v JOIN protocols p ON p.id = v.protocol_id GROUP BY 1"))
    unlinked = dict(con.execute(
        "SELECT p.document_number, COUNT(*) FROM votes v JOIN protocols p ON p.id = v.protocol_id"
        " WHERE NOT EXISTS (SELECT 1 FROM agenda_item_votes a WHERE a.vote_id = v.id) GROUP BY 1"
    ))
    columns = (
        "sitzung datum teilausgabe endgueltig_am dip_zu_protokoll gespeichert_zu_protokoll fehlend_zu_protokoll "
        "dip_reden gespeichert_reden xml_letzte_rede dip_letzter_beitrag_gesprochen dip_reden_danach "
        "dip_zwischenfragen_kurzinterventionen_erwiderungen_danach dip_schriftl_par31 dip_vorgangspositionen_danach "
        "abstimmungen abstimmungen_ohne_top xml_sitzungsende"
    ).split()
    print("\t".join(columns))
    totals: dict[tuple[str, str], collections.Counter] = collections.defaultdict(collections.Counter)
    annexes: collections.Counter = collections.Counter()
    reports = [json.loads(path.read_text()) for path in data.glob("plenarprotokoll-*-*.json")]
    reports.sort(key=lambda r: [int(x) for x in r["protocol"]["dokumentnummer"].split("/")])
    for report in reports:
        number = report["protocol"]["dokumentnummer"]
        xml = (data / "xml" / f"plenarprotokoll-{number.replace('/', '-')}.xml").read_text()
        flat = xml.replace("\u00ad", "")
        annexes += annex_counts(ET.fromstring(xml))
        notice = bool(NOTICE.search(flat))
        acts = report["api_records"]["aktivitaeten"]
        kinds = collections.Counter(a["aktivitaetsart"] for a in acts)
        cut = CUT_FROM_DIP.get(number) or xml_cut(xml)
        spoken = [
            (place(a["fundstelle"].get("seite")), "chair" if a["aktivitaetsart"] == "Rede" and CHAIR.search(a["titel"]) else a["aktivitaetsart"])
            for a in acts if a["aktivitaetsart"] in SPOKEN
        ]
        after = [kind for where, kind in spoken if cut[0] and where > cut]
        reden_after = after.count("Rede")
        last = max((where for where, _ in spoken), default=(0, ""))
        zp_missing = kinds[ZP] - stored_kinds[number]["zu_protokoll"]
        positions = {
            (p["id"])
            for p in report["api_records"]["vorgangspositionen"]
            if cut[0] and (page_number(p["fundstelle"].get("anfangsseite")), p["fundstelle"].get("anfangsquadrant") or "") > cut
        }
        wp = number.split("/")[0]
        group = "first edition" if notice and (reden_after or zp_missing > 0) else "notice only" if notice else "other"
        total = totals[(group, wp)]
        total["sittings"] += 1
        total["dip_zp"] += kinds[ZP]
        total["stored_zp"] += stored_kinds[number]["zu_protokoll"]
        total["dip_reden"] += kinds["Rede"]
        total["stored_reden"] += stored_rows[number]["speeches"]
        total["reden_after"] += reden_after
        total["chair_after"] += after.count("chair")
        total["turns_after"] += sum(kind in TURNS for kind in after)
        total["votes"] += votes.get(number, 0)
        total["unlinked"] += unlinked.get(number, 0)
        if not notice and reden_after:
            print(f"no notice, DIP Rede after the cut: {number} cut {cut} Reden {reden_after}", file=sys.stderr)
        if not cut[0]:
            print(f"no page in the Inhaltsverzeichnis: {number}", file=sys.stderr)
        if not (notice or zp_missing):
            continue
        end = re.findall(r'sitzung-ende-uhrzeit="([^"]*)"', xml)
        date = NOTICE_DATE.search(flat)
        # Without a cut there is nothing to count after it: empty, never 0.
        after_cut = lambda value: value if cut[0] else ""  # noqa: E731
        print("\t".join(str(x) for x in (
            number, report["protocol"]["datum"], "ja" if notice else "nein",
            re.sub(r"\.(?=\S)", ". ", date[1]) if date else "", kinds[ZP], stored_kinds[number]["zu_protokoll"], zp_missing,
            kinds["Rede"], stored_rows[number]["speeches"], after_cut(f"{cut[0]}{cut[1]}"),
            f"{last[0]}{last[1]}" if last[0] else "", after_cut(reden_after),
            after_cut(sum(kind in TURNS for kind in after)), kinds["Schriftliche Erklärung gem. § 31 Geschäftsordnung BT"],
            after_cut(len(positions)), votes.get(number, 0), unlinked.get(number, 0), end[0] if end else "",
        )))
    for key in sorted(totals):
        print(key, dict(totals[key]), file=sys.stderr)
    print(f"speaker markers in the <rede>s of zu-Protokoll blocks: {annexes['markers']}, "
          f"without a Redner-ID: {annexes['markers_without_id']}", file=sys.stderr)
    print(f"page anchors in annex blocks: {annexes['anchors']}, without an id: {annexes['anchors_without_id']}",
          file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
