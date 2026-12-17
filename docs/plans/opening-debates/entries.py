"""Build the reviewed entries for the speaker markers in <sitzungsbeginn> from a
store (python -I entries.py STORE > opening-debates.tsv; --json prints the entries).

Read-only. The kind of each turn is the review (NOT_A_REDE, SCHAEUBLE); the rest is
read: a turn of the speaker who spoke last is their own words, and a Rede's page must
be the same in the Inhaltsverzeichnis and in DIP."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

GO = "Zur Geschäftsordnung"
NOT_A_REDE = {
    "18/2": ("loose_remark", "Gysi wishes Präsident Lammert a happy birthday"),
    "19/177": ("loose_remark", "Brinkhaus wishes Präsident Schäuble a happy birthday"),
    "19/184": ("loose_procedural", "Haßelmann objects that no minister is present and waives a formal motion; kept as procedural until the owner decides (TODOS.md)"),
    "20/48": ("loose_procedural", "Fechner moves to extend the agenda, with no debate on it; a bare Geschäftsordnung motion"),
}
SCHAEUBLE = "50. Jahrestag der Mitgliedschaft von Herrn Dr. Wolfgang Schäuble im Deutschen Bundestag"


def text(element):
    return " ".join("".join(element.itertext()).split())


def sitting_rows(path):
    root = ET.parse(path).getroot()
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    beginn = root.find("./sitzungsverlauf/sitzungsbeginn")
    children = list(beginn) if beginn is not None else []
    markers = [i for i, c in enumerate(children) if c.tag == "p" and c.get("klasse") == "redner"]
    if not markers:
        return
    report = json.loads((path.parent.parent / f"plenarprotokoll-{sitting.replace('/', '-')}.json").read_text(encoding="utf-8"))
    toc = {}
    for entry in root.findall("./vorspann/inhaltsverzeichnis//ivz-eintrag"):
        redner, xref = entry.find(".//redner"), entry.find("xref")
        page = ((xref.get("pnr") or "") + (xref.get("div") or "") if xref is not None else "") or "".join(
            (entry.findtext(f".//{tag}") or "").strip() for tag in ("seite", "seitenbereich"))
        if page:  # 19/133 prints the entries as plain text, with no <redner>
            toc.setdefault(redner.get("id") if redner is not None else text(entry.find("ivz-eintrag-inhalt")), page)
    last = None
    for ordinal, start in enumerate(markers, 1):
        redner = children[start].find("redner")
        words = []
        for child in children[start + 1:]:
            if child.tag in ("name", "rede") or child.get("klasse") == "redner":
                break
            if child.tag == "p":
                words += text(child).split()
        name = redner.find("name")
        surname = " ".join(name.findtext("nachname").split())
        row = {"sitting": sitting, "rede_id": f"B{ordinal}", "redner_id": redner.get("id")}
        if sitting in NOT_A_REDE:
            kind, why = NOT_A_REDE[sitting]
            row.update(kind=kind, reason=f"said before the first Tagesordnungspunkt: {why} (opening-debates.tsv)", attach="none")
        elif redner.get("id") == last:
            row.update(kind="loose_own_words", reason="goes on with their Rede before the first Tagesordnungspunkt after a "
                       "remark of the chair (opening-debates.tsv)", attach="wrap")
        else:
            item = SCHAEUBLE if sitting == "20/76" else GO
            about = "on his 50 years in the Bundestag" if sitting == "20/76" else "zur Geschäftsordnung, on the day's agenda"
            first_name = name.findtext("vorname").split()[0]
            label = " ".join((redner.tail or "").split()).strip(" :")
            page = toc.get(redner.get("id")) or toc.get(label)
            dip = {(a["fundstelle"]["seite"], a["aktivitaetsart"]) for a in report["api_records"]["aktivitaeten"]
                   if surname in a["titel"] and first_name in a["titel"] and a["aktivitaetsart"] in ("Zur Geschäftsordnung BT", "Rede")}
            if not any(p == page for p, _ in dip):
                raise SystemExit(f"{sitting} {surname}: Inhaltsverzeichnis {page}, DIP {sorted(dip)}")
            row.update(kind="loose_rede", reason=f"a whole Rede before the first Tagesordnungspunkt, {about} "
                       "(opening-debates.tsv)", attach="wrap", item=item, page=page)
        last = redner.get("id")
        yield row, text(name.find("nachname")), len(words)


def main():
    store = Path(sys.argv[1])
    paths = sorted((store / "data" / "xml").glob("plenarprotokoll-*.xml"),
                   key=lambda p: tuple(map(int, re.findall(r"\d+", p.name))))
    rows = [row for path in paths for row in sitting_rows(path)]
    if "--json" in sys.argv:
        print(json.dumps([entry for entry, _, _ in rows], ensure_ascii=False, indent=2))
        return
    print("sitting\tmarker\tredner_id\tname\twords\tkind\titem\tpage")
    for entry, name, words in rows:
        print(entry["sitting"], entry["rede_id"], entry["redner_id"], name, words, entry["kind"], entry.get("item", ""),
              entry.get("page", ""), sep="\t")


if __name__ == "__main__":
    main()
