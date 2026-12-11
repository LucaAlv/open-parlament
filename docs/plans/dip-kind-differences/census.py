#!/usr/bin/env python3
"""Census of the per-sitting Kurzintervention and Erwiderung count differences
against DIP (``<site>/data/a1-classification-diagnostics.json``), unit by unit.

Read-only. Each row of the diagnostics file is a count difference
(``speech_kinds.dip_mismatches`` over ``validate_dip_protocol.printed_kind_counts``),
not a unit. For each row this re-parses the cached XML with the shipped reviewed
list, collects the printed units of the row's kind the way ``printed_kind_counts``
does (and fails unless their number is the row's ``xml``), matches them to DIP's
Aktivitäten of that kind by person, page and quadrant, and writes one TSV row per
unit left over on either side, with what the other side holds for that person at
that place and a cause. The signed unit rows (+1 DIP only, -1 stored only) must sum
to ``dip - xml``.

The store serves only DIP person ids. The readers' packet (``--packet``) holds
every ``unread`` unit, the hidden controls and the dependent replies, with the
chair's words before and after; it shows neither the stored Kind nor DIP's type.

Usage:
  census.py <site dir> > docs/plans/dip-kind-differences/census.tsv
  census.py <site dir> --packet docs/plans/dip-kind-differences/packet.md > ...
  census.py <site dir> --preview     (with the new entries: which rows close)
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "docs" / "plans" / "beitraege-as-reden"))
import protocol_cut  # noqa: E402
import reviewed_units  # noqa: E402
import sqlite_open  # noqa: E402
import validate_dip_protocol as dip  # noqa: E402
from census import clean, full_name, page_of  # noqa: E402  (beitraege-as-reden/census.py)

DIP_ART = {"Kurzintervention": "kurzintervention", "Erwiderung": "erwiderung"}
ART_OF = {kind: art for art, kind in DIP_ART.items()}
#: How a reviewed entry's reason names an Aktivität of DIP ("DIP lists <label>").
REASON_LABEL = {
    "Kurzintervention": "Kurzintervention", "Erwiderung": "Erwiderung", "Rede": "Rede",
    "Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT": "Erklärung zur Aussprache",
}
COLUMNS = ["sitting", "kind", "xml", "dip", "side", "rede_id", "redner_id", "speaker", "stored_kind", "page",
           "dip_aktivitaet", "identity", "identity_note", "cause", "entry", "verdict"]
#: Unit rows read by hand in the XML where the census cannot pair the two sides (step 1.5 of
#: the plan), keyed by sitting and DIP Aktivität id (DIP only) or unit key (stored only): the
#: emitted unit that holds the turn, if any, and the note.
HAND: dict[tuple[str, str], tuple[str | None, str]] = {
    ("18/10", "354432"): ("ID1801002600:2", "Liebich's turn (marker 4) inside Bartz's withheld Rede (refused_nested_contribution); "
                                            "chair: 'erhält der Kollege Liebich das Wort zu einer Kurzintervention'"),
    ("18/10", "354433"): ("ID1801002600:2", "Bartz's last turn inside her withheld Rede; chair: 'erhält das Wort zur Erwiderung'"),
    ("18/21", "359272"): ("ID1802102900", "Schmidt's turn (marker 2) inside Birkwald's withheld Kurzintervention "
                                          "(refused_nested_contribution)"),
    ("18/83", "389131"): ("ID1808302100:2:2:2", "Tempel's turns (markers 6, 8) inside Mayer's withheld Rede (withhold entry: "
                                                "'chair-granted Kurzintervention is merged into his Zwischenbemerkung')"),
    ("18/83", "389132"): ("ID1808302100:2:2:2", "Mayer's answer inside his own withheld Rede, after Tempel's turns"),
    ("18/184", "439390"): ("ID1818402200", "van Aken's turn (marker 3) inside Lämmel's withheld Rede (refused_nested_contribution)"),
    ("19/32", "1196895"): ("ID193207500", "Nolte's turn (marker 3) inside Körber's withheld Rede (refused_nested_contribution); "
                                          "chair: 'Zu einer Kurzintervention hat Herr Nolte das Wort'"),
    ("19/32", "1196896"): ("ID193207500", "Körber's last turn inside his withheld Rede; chair: 'Sie haben das Wort zu einer Erwiderung'"),
    ("19/188", "ID1918809900"): (None, "DIP lists nothing for this turn; Dehm's Kurzintervention before it is listed (1478705, p. 23722D)"),
    ("20/41", "ID204106100"): (None, "DIP lists nothing for this turn; Vogler's Kurzintervention before it is listed (1600532, p. 4085A)"),
    ("20/140", "ID2014016300"): (None, "DIP lists nothing for this turn: Rede 1663110 (p. 17753D) is his Rede ID2014016100; "
                                       "Ziegler's Kurzintervention before it is listed (1663111, p. 17754B)"),
    ("20/210", "ID2021003900"): (None, "the XML prints no page here, so the census finds no Aktivität by place; DIP lists "
                                       "Erklärung zur Aussprache (§ 30) 1708898 for him, p. 27259B (TODOS item 14(a))"),
}
#: The causes decided outside the readings (plan step 1.4).
OWNER_UNITS = {("20/210", "ID2021003900"): "TODOS item 14(a) leaves it to the owner"}


def sitting_key(sitting: str) -> tuple[int, int]:
    return tuple(map(int, sitting.split("/")))  # type: ignore[return-value]


def place(page: dict | None) -> tuple[int | None, str]:
    page = page or {}
    return page.get("page"), page.get("quadrant") or ""


def emitted_units(parsed: dict) -> list[dict]:
    """Every unit the parse emits, in order, and whether ``printed_kind_counts``
    counts it (``counted``)."""
    units = []

    def add(unit: dict, kind: str | None, status: str, counted: bool, top: int | None) -> None:
        units.append({"key": unit.get("rede_id") or "", "kind": kind or "", "status": status, "counted": counted,
                      "page": place(unit.get("source_page")), "speaker": unit.get("speaker") or {},
                      "text": unit.get("text") or "", "paragraphs": unit.get("paragraphs") or [],
                      "parent": unit.get("parent_rede_id") or "", "top": top, "sequence": unit.get("sequence")})

    for index, top in enumerate(parsed["agenda_items"]):
        for speech in top["speeches"]:
            add(speech, "rede", "stored", False, index)
        for contribution in top["contributions"]:
            add(contribution, contribution["kind"], "stored", True, index)
        for contribution in top.get("withheld_contributions") or []:
            add(contribution, contribution["kind"], "withheld", True, index)
        for withheld in top.get("withheld") or []:
            beitrag = withheld["would_be"] == "beitrag"
            add(withheld, withheld.get("kind") if beitrag else "rede", "withheld", beitrag, index)
    for contribution in parsed.get("sitting_contributions") or []:
        add(contribution, contribution["kind"], "stored", True, None)
    for contribution in parsed.get("sitting_withheld_contributions") or []:
        add(contribution, contribution["kind"], "withheld", True, None)
    return units


def dip_ids_by_redner(store: Path) -> dict[str, set[str]]:
    """Per XML redner id: every DIP person id of the same person."""
    db = sqlite_open.open_readonly(store)
    by_person: dict[str, set[str]] = collections.defaultdict(set)
    redner: dict[str, set[str]] = collections.defaultdict(set)
    for person, dip_id, redner_id in db.execute("select person_id, dip_person_id, xml_redner_id from mps"):
        if dip_id:
            by_person[person].add(str(dip_id))
        if redner_id:
            redner[str(redner_id)].add(person)
    return {rid: set().union(*(by_person[p] for p in persons)) for rid, persons in redner.items()}


def unit_names(unit: dict) -> set[tuple[str, frozenset[str]]]:
    speaker = unit["speaker"]
    return {full_name(speaker.get("display_name")),
            full_name(" ".join(speaker.get(part) or "" for part in ("first_name", "last_name")))}


def same_person(unit: dict, act: dict) -> bool:
    last, given = act["name"]
    return act["person_id"] in unit["dip_ids"] or any(last and last == n and given & g for n, g in unit["names"])


def near(a: tuple[int | None, str], b: tuple[int | None, str], wide: bool) -> bool:
    if a[0] is None or b[0] is None:
        return False
    if wide:
        return abs(a[0] - b[0]) <= 1
    return a[0] == b[0] and (not a[1] or not b[1] or a[1] == b[1])


def act_label(act: dict) -> str:
    return f"{act['art']} {act['id']} p. {act['page'][0]}{act['page'][1]}"


#: The entries this reading wrote: they record its verdicts, so the census does not
#: count them as an earlier record (a rerun then decides as the first run did).
THIS_READING = "readers agree, 2026-12-11"


def entry_names_act(entry: dict, act: dict) -> bool:
    """An entry whose reason names this Aktivität: DIP's type, and its id or page."""
    reason = entry["reason"]
    if THIS_READING in reason:
        return False
    label = REASON_LABEL.get(act["art"], act["art"])
    where = f"p. {act['page'][0]}{act['page'][1]}"
    return f"DIP lists {label}" in reason and (f"Aktivität {act['id']}" in reason or where in reason)


def census(site: Path, preview: bool) -> tuple[list[dict], dict]:
    data = site / "data"
    rows = json.loads((data / "a1-classification-diagnostics.json").read_text(encoding="utf-8"))["mismatches"]
    by_sitting = collections.defaultdict(list)
    for row in rows:
        by_sitting[row["document_number"]].append(row)
    redner_dips = dip_ids_by_redner(data / "open-parlament.sqlite")
    out, sittings = [], {}
    for sitting in sorted(by_sitting, key=sitting_key):
        slug = sitting.replace("/", "-")
        report = json.loads((data / f"plenarprotokoll-{slug}.json").read_text(encoding="utf-8"))
        xml_text = (data / "xml" / f"plenarprotokoll-{slug}.xml").read_text(encoding="utf-8")
        entries = reviewed_units.for_sitting(sitting)
        parsed = dip.parse_protocol_xml(xml_text, entries)
        counts = dip.printed_kind_counts(parsed)
        aktivitaeten = (report.get("api_records") or {}).get("aktivitaeten") or []
        units = emitted_units(parsed)
        for unit in units:
            unit["dip_ids"] = redner_dips.get(str(unit["speaker"].get("xml_redner_id") or ""), set())
            unit["names"] = unit_names(unit)
        acts = [{"art": a.get("aktivitaetsart") or "", "id": str(a.get("id") or ""),
                 "person_id": str(a.get("person_id") or ""), "name": full_name(a.get("titel")),
                 "titel": a.get("titel") or "", "page": page_of((a.get("fundstelle") or {}).get("seite")),
                 "place": protocol_cut._place(a)} for a in aktivitaeten]
        cut = (report.get("validation_summary") or {}).get("protocol_cut")
        cut_at = (cut["page"], cut.get("quadrant") or "") if cut and cut.get("page") else None
        sittings[sitting] = {"parsed": parsed, "units": units, "acts": acts, "xml": xml_text, "entries": entries,
                             "counts": counts}
        if preview:
            continue
        for row in by_sitting[sitting]:
            kind = row["kind"]
            if counts.get(kind, 0) != row["xml"]:
                raise SystemExit(f"{sitting} {kind}: the parse counts {counts.get(kind, 0)}, the diagnostics {row['xml']}")
            side_units = [u for u in units if u["counted"] and u["kind"] == kind]
            side_acts = [a for a in acts if DIP_ART.get(a["art"]) == kind]
            if len(side_acts) != row["dip"]:
                raise SystemExit(f"{sitting} {kind}: DIP lists {len(side_acts)}, the diagnostics {row['dip']}")
            matched: dict[int, dict] = {}
            used: set[int] = set()
            # Pinned: an entry's reason names the Aktivität id of its unit.
            for unit in side_units:
                for entry in entries:
                    if entry["rede_id"] != unit["key"]:
                        continue
                    for act in side_acts:
                        if id(act) not in used and f"Aktivität {act['id']}" in entry["reason"]:
                            matched[id(unit)], unit["identity"] = act, "pinned"
                            used.add(id(act))
            for wide in (False, True):
                for unit in side_units:
                    if id(unit) in matched:
                        continue
                    hits = [a for a in side_acts if id(a) not in used and same_person(unit, a) and near(a["page"], unit["page"], wide)]
                    if hits:
                        matched[id(unit)] = hits[0]
                        used.add(id(hits[0]))
            dip_only = [a for a in side_acts if id(a) not in used]
            store_only = [u for u in side_units if id(u) not in matched]
            signed = len(dip_only) - len(store_only)
            if signed != row["dip"] - row["xml"]:
                raise SystemExit(f"{sitting} {kind}: unit rows sum to {signed}, the row to {row['dip'] - row['xml']}")
            paired = {(id(a), id(u)) for a in dip_only for u in store_only if same_person(u, a)}
            for act in dip_only:
                hosts = [u for u in units if same_person(u, act)]
                exact = [u for u in hosts if near(u["page"], act["page"], False)]
                wide = [u for u in hosts if near(u["page"], act["page"], True)]
                host = (exact or wide or [None])[0]
                identity = "exact" if exact else "near" if wide else "unresolved"
                note = ""
                entry = next((e for e in entries if entry_names_act(e, act)), None)
                if entry:
                    # The entry names this Aktivität: its unit holds the turn (an own_words
                    # <rede> is emitted as part of the Rede before it).
                    identity = "pinned"
                    host = next((u for u in units if u["key"] == entry["rede_id"]), host)
                if (sitting, act["id"]) in HAND:
                    key, note = HAND[(sitting, act["id"])]
                    host, identity = next(u for u in units if u["key"] == key), "read"
                if any(pa == id(act) for pa, _ in paired):
                    identity = "paired"
                cause = "unread"
                if cut_at and protocol_cut.after_cut(act["place"], cut_at):
                    cause, identity, note = "cut", "read", "after the cut: the file prints no text there (E16)"
                elif host and (sitting, host["key"]) in OWNER_UNITS:
                    cause = "owner"
                elif host and host["status"] == "withheld":
                    cause = "owner"
                elif entry:
                    cause = "recorded"
                out.append(unit_row(row, "dip_only", host, act_label(act), identity, cause, entry, note, act=act))
            for unit in store_only:
                listed = [a for a in acts if same_person(unit, a)]
                exact = [a for a in listed if near(a["page"], unit["page"], False)]
                wide = [a for a in listed if near(a["page"], unit["page"], True)]
                there = exact or wide
                identity = "exact" if exact else "near" if wide else "unresolved"
                note = ""
                if (sitting, unit["key"]) in HAND:
                    note, identity, there = HAND[(sitting, unit["key"])][1], "read", []
                if any(pu == id(unit) for _, pu in paired):
                    identity = "paired"
                own = [e for e in entries if e["rede_id"] == unit["key"]]
                entry = next((e for e in own for a in there if entry_names_act(e, a)), None)
                if entry is None and not there:
                    entry = next((e for e in own if "DIP lists nothing" in e["reason"] and THIS_READING not in e["reason"]),
                                 None)
                cause = "owner" if (sitting, unit["key"]) in OWNER_UNITS else "recorded" if entry else "unread"
                label = "; ".join(act_label(a) for a in there) or "nothing"
                out.append(unit_row(row, "store_only", unit, label, identity, cause, entry, note))
    unresolved = [f"{r['sitting']} {r['kind']} {r['rede_id']} {r['dip_aktivitaet']}" for r in out if r["identity"] == "unresolved"]
    if unresolved:
        raise SystemExit("read these by hand and add them to HAND: " + "; ".join(unresolved))
    return out, sittings


def unit_row(row: dict, side: str, unit: dict | None, label: str, identity: str, cause: str, entry: dict | None,
             note: str, act: dict | None = None) -> dict:
    speaker = (unit or {}).get("speaker") or {}
    stored = "" if unit is None else unit["kind"] + (" (withheld)" if unit["status"] == "withheld" else "")
    return {"sitting": row["document_number"], "kind": row["kind"], "xml": row["xml"], "dip": row["dip"], "side": side,
            "rede_id": (unit or {}).get("key") or (f"{entry['rede_id']} (merged into the Rede before)" if entry else "none"), "redner_id": speaker.get("xml_redner_id") or "",
            "speaker": speaker.get("display_name") or (act or {}).get("titel", ""), "stored_kind": stored or "none",
            "page": "" if unit is None else f"{unit['page'][0]}{unit['page'][1]}",
            "dip_aktivitaet": label, "identity": identity, "identity_note": note, "cause": cause,
            "entry": f"{entry['kind']}: {entry['reason'][:120]}" if entry else "", "verdict": "",
            "_unit": unit, "_act": act}


#: Hidden controls: units decided by two readings that agreed (reviewed_units.json), outside the 32 sittings.
CONTROLS = [("18/197", "ID1819702000", "kurzintervention"), ("19/26", "ID192611700", "kurzintervention"),
            ("19/107", "ID1910711700", "erwiderung"), ("20/17", "ID201708100", "erwiderung"),
            ("19/61", "ID196105100", "rede"), ("20/32", "ID203201500", "erklaerung")]
#: Dependent replies (D7): the next unit answers an item that may become a Kurzintervention.
DEPENDENTS = [("20/22", "ID202201200")]
SEED = 20261211


def stream(xml_text: str) -> list[dict]:
    """The sitting's turns in document order: who the file prints (``<name>`` or a
    speaker marker), the ``<rede>`` it stands in, and its paragraphs and comments."""
    root = ET.fromstring(xml_text)
    body = root.find("sitzungsverlauf")
    rede_of = {}
    for rede in body.iter("rede"):
        for elem in rede.iter():
            rede_of[elem] = rede.get("id", "")
    turns: list[dict] = [{"who": "(before any speaker)", "rede": "", "paras": []}]
    for elem in body.iter():
        if elem.tag == "name" and elem.find("vorname") is None:
            turns.append({"who": clean("".join(elem.itertext())).rstrip(": "), "rede": rede_of.get(elem, ""), "paras": []})
        elif elem.tag == "p" and elem.get("klasse") == "redner":
            marker = elem.find("redner")
            label = clean(marker.tail if marker is not None else "".join(elem.itertext()))
            turns.append({"who": label.rstrip(": "), "rede": rede_of.get(elem, ""), "paras": []})
        elif elem.tag == "p":
            turns[-1]["paras"].append(clean("".join(elem.itertext())))
        elif elem.tag == "kommentar":
            turns[-1]["paras"].append(clean("".join(elem.itertext())))
    return turns


def norm(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


def locate(turns: list[dict], unit: dict) -> tuple[int, int]:
    """The first and last turn of a unit, found by the start and the end of its text."""
    base = re.sub(r"^nested:", "", unit["key"]).split(":")[0]
    text = norm(" ".join(unit["paragraphs"]) or unit["text"])
    head, tail = text[:25], text[-25:]
    starts = [i for i, t in enumerate(turns) if head in norm(" ".join(t["paras"]))]
    if not starts:
        raise SystemExit(f"cannot place {unit['key']} in the XML")
    start = next((i for i in starts if turns[i]["rede"] == base), starts[0])
    end = next((i for i in range(start, len(turns)) if tail in norm(" ".join(turns[i]["paras"]))), start)
    return start, end


def render(turns: list[dict], indices: range, budget: int, from_end: bool) -> str:
    lines = [f"**{turns[i]['who']}:** " + " ".join(turns[i]["paras"]) for i in indices]
    text = "\n\n".join(lines)
    if len(text) <= budget:
        return text
    return "…" + text[-budget:] if from_end else text[:budget] + "…"


CHAIR = re.compile(r"^(?:Vize|Alters)?[Pp]räsident")


def before(turns: list[dict], start: int) -> str:
    """The turns before an item back to the second speaker who is not the chair:
    the chair's words to about 400 characters each, a speaker's last 300."""
    picked, speakers = [], 0
    for i in range(start - 1, 0, -1):
        chair = bool(CHAIR.match(turns[i]["who"]))
        text = " ".join(turns[i]["paras"])
        limit = 400 if chair else 300
        picked.append(f"**{turns[i]['who']}:** " + (text if len(text) <= limit else "…" + text[-limit:]))
        speakers += not chair
        if speakers == 2 or len(picked) == 5:
            break
    return "\n\n".join(reversed(picked))


def packet(rows: list[dict], sittings: dict, path: Path) -> list[dict]:
    """The readers' packet; returns its key (item, sitting, key, what it is)."""
    items = []
    for row in rows:
        if row["cause"] == "unread" and row["_unit"] is not None:
            items.append((row["sitting"], row["_unit"], "unread"))
    for sitting, key, *_ in [*CONTROLS, *DEPENDENTS]:
        if sitting not in sittings:
            sittings[sitting] = load_sitting(SITE, sitting)
        unit = next(u for u in sittings[sitting]["units"] if u["key"] == key)
        items.append((sitting, unit, "control" if (sitting, key) in {c[:2] for c in CONTROLS} else "dependent"))
    random.Random(SEED).shuffle(items)
    out, key_rows = [], []
    out.append("# Reading packet: turns of a Plenarprotokoll\n\nFor each item: what is the turn? One of `rede`, "
               "`kurzintervention`, `erwiderung`, `erklaerung`, `zwischenfrage`, `own_words`, `other`. The chair's "
               "words decide where they name a kind (ADR 0002). The XML of each sitting is in the folder you were given.\n")
    for number, (sitting, unit, what) in enumerate(items, 1):
        turns = turns_of(sittings[sitting])
        start, end = locate(turns, unit)
        previous = next((turns[i]["who"] for i in range(start - 1, 0, -1) if not CHAIR.match(turns[i]["who"])), "")
        shown = re.sub(r"^nested:", "", unit["key"])
        label = shown.split(":")[0] if unit["key"].startswith("nested:") else shown
        turn = render(turns, range(start, end + 1), 10**9, False)
        if len(turn) > 3000:
            turn = turn[:1500] + "\n\n[…]\n\n" + turn[-500:]
        out.append(f"\n## Item {number}: {sitting}, in `<rede id=\"{label}\">`, the turn of {unit['speaker'].get('display_name')}"
                   f" (p. {unit['page'][0]}{unit['page'][1]})\n\nPrevious speaker: {previous}\n\n"
                   f"### Before\n\n{before(turns, start)}\n\n"
                   f"### The turn\n\n{turn}\n\n### After\n\n{render(turns, range(end + 1, min(len(turns), end + 3)), 350, False)}\n")
        key_rows.append({"item": number, "sitting": sitting, "rede_id": unit["key"], "role": what,
                         "expected": next((c[2] for c in CONTROLS if c[:2] == (sitting, unit["key"])), "")})
    path.write_text("".join(out), encoding="utf-8")
    return key_rows


SITE = Path()
UNIT_KINDS = reviewed_units.UNIT_KINDS


def dip_type(row: dict) -> str:
    """DIP's type for the unit row, as a Kind ("" where DIP lists nothing there)."""
    if row["side"] == "dip_only":
        return row["kind"]
    label = row["dip_aktivitaet"]
    if label == "nothing" or row["identity_note"].startswith("DIP lists nothing"):
        return ""
    art = label.split(" ")[0]
    return {"Kurzintervention": "kurzintervention", "Erwiderung": "erwiderung", "Rede": "rede",
            "Zwischenfrage": "zwischenfrage", "Erklärung": "erklaerung"}.get(art, art)


def decide(rows: list[dict], folder: Path) -> None:
    """Join the two readings into ``verdict`` and give each unread unit its cause
    (plan step 3); stop on a missed control."""
    key = {r["item"]: r for r in csv.DictReader((folder / "packet-key.tsv").open(encoding="utf-8"), delimiter="\t")}
    readings = [{r["item"]: r for r in csv.DictReader((folder / f"reading-{n}.tsv").open(encoding="utf-8"), delimiter="\t")}
                for n in (1, 2)]
    for item, k in key.items():
        if k["role"] == "control":
            for n, reading in enumerate(readings, 1):
                if reading[item]["verdict"] != k["expected"]:
                    raise SystemExit(f"reader {n} misses control {item} ({k['sitting']} {k['rede_id']}): "
                                     f"{reading[item]['verdict']}, decided {k['expected']}")
    by_unit = {(k["sitting"], k["rede_id"]): item for item, k in key.items()}
    for row in rows:
        item = by_unit.get((row["sitting"], row["rede_id"]))
        if item is None or row["cause"] != "unread":
            continue
        first, second = readings[0][item], readings[1][item]
        row["verdict"] = f"{first['verdict']}/{first['confidence']}, {second['verdict']}/{second['confidence']}"
        stored = row["stored_kind"]
        agreed = first["verdict"] == second["verdict"] and first["confidence"] == second["confidence"] == "high"
        verdict, dip_kind = first["verdict"], dip_type(row)
        if not agreed or verdict in ("own_words", "other") or "withheld" in stored:
            row["cause"] = "owner"
        elif verdict == stored and verdict != dip_kind:
            row["cause"] = "dip_error"
        elif verdict in UNIT_KINDS and verdict != stored:
            row["cause"] = "listed"
        else:
            row["cause"] = "no_entry_kind"


def load_sitting(site: Path, sitting: str) -> dict:
    data = site / "data"
    slug = sitting.replace("/", "-")
    xml_text = (data / "xml" / f"plenarprotokoll-{slug}.xml").read_text(encoding="utf-8")
    parsed = dip.parse_protocol_xml(xml_text, reviewed_units.for_sitting(sitting))
    return {"parsed": parsed, "units": emitted_units(parsed), "xml": xml_text}


def turns_of(sitting: dict) -> list[dict]:
    if "turns" not in sitting:
        sitting["turns"] = stream(sitting["xml"])
    return sitting["turns"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("site", type=Path)
    parser.add_argument("--packet", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    global SITE
    SITE = args.site
    rows, sittings = census(args.site, args.preview)
    if args.preview:
        preview(args.site, sittings)
        return
    readings = Path(__file__).with_name("reading-1.tsv")
    if not args.packet and readings.exists():
        decide(rows, readings.parent)
    writer = csv.DictWriter(sys.stdout, COLUMNS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    if args.packet:
        keys = packet(rows, sittings, args.packet)
        with args.packet.with_name("packet-key.tsv").open("w", encoding="utf-8") as handle:
            key_writer = csv.DictWriter(handle, ["item", "sitting", "rede_id", "role", "expected"], delimiter="\t",
                                        lineterminator="\n")
            key_writer.writeheader()
            key_writer.writerows(keys)
    tally = collections.Counter(r["cause"] for r in rows)
    by_row = collections.defaultdict(set)
    for r in rows:
        by_row[(r["sitting"], r["kind"])].add(r["cause"])
    print(f"{len(by_row)} rows, {len(rows)} units", file=sys.stderr)
    for cause, count in tally.most_common():
        print(f"  {count:3} units {cause}", file=sys.stderr)
    for causes, count in collections.Counter("+".join(sorted(c)) for c in by_row.values()).most_common():
        print(f"  {count:3} rows {causes}", file=sys.stderr)


def preview(site: Path, sittings: dict) -> None:
    """With the reviewed list as it stands: each of the sittings' rows, before and after."""
    data = site / "data"
    rows = json.loads((data / "a1-classification-diagnostics.json").read_text(encoding="utf-8"))["mismatches"]
    before = {(r["document_number"], r["kind"]): (r["xml"], r["dip"]) for r in rows}
    import speech_kinds
    after = {}
    for sitting, s in sittings.items():
        report = json.loads((data / f"plenarprotokoll-{sitting.replace('/', '-')}.json").read_text(encoding="utf-8"))
        for m in speech_kinds.dip_mismatches(s["counts"], (report.get("api_records") or {}).get("aktivitaeten") or []):
            after[(sitting, m["kind"])] = (m["xml"], m["dip"])
    for key in sorted(set(before) | set(after), key=lambda k: (sitting_key(k[0]), k[1])):
        state = "closes" if key not in after else "NEW" if key not in before else "stays"
        print(f"{key[0]}\t{key[1]}\t{before.get(key)}\t{after.get(key)}\t{state}")
    print(f"{len(before)} rows before, {len(after)} after", file=sys.stderr)


if __name__ == "__main__":
    main()
