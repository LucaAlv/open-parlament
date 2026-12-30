#!/usr/bin/env python3
"""Withhold one Rede per TOP and check that nothing else moves (D6, ADR 0005).

For every Plenarprotokoll XML given, this parses the sitting once as it is, then
again with one Rede per agenda item forced onto the reviewed list, for each of
three pick sets:

- ``middle``: the Rede in the middle of each TOP's stored Reden;
- ``exchange``: a Kurzintervention, and separately the Erwiderung that answers
  one, where a TOP has such a pair;
- ``resumed``: the Rede a resumed Rede gave its words back to, and separately
  the resumed Rede itself, where a TOP has one;
- ``joined-target``: a Rede joined from two printed ``<rede>`` (an ``own_words``
  entry, ADR 0004), withheld whole; ``joined-target-2`` and on take a TOP's
  second and later joins.

Both parses read every entry the reviewed list holds for the sitting, as the
build does: listed unit kinds, own words, presidium, name, loose, annex and
withhold entries.

One parse withholds one Rede in every TOP at once: withholding writes no state
another TOP reads. Every other unit must come out unchanged: speeches and
Rede-based Beiträge by id, sequence, speaker, kind and text; nested and
Zu-Protokoll Beiträge by id, speaker, kind and text (their sequence may shift,
D3); Fragestunde turns whole; and the TOP's diagnostics except the withheld
Rede's own same-asker merges. The withheld Rede must be the one picked.

With ``--kind erase`` (ADR 0007) it erases instead of withholding, in three pick
sets: ``erase-rede``, the middle Rede of each TOP, ``erase-beitrag``, one
Beitrag of each TOP (rotating over its Beiträge by the TOP's index: a nested
Zwischenfrage, a Kurzintervention, a Fragestunde turn, a written Rede) and the
sitting's first Beitrag outside any TOP, and ``erase-reviewed``, the first unit
of each TOP that a ``withhold`` entry withholds. That entry is replaced by an
erase entry that carries its ``reads_as`` and ``turns``, as the reviewed list
requires, and the erased unit must keep its ``would_be``, ``kind``, own turns
and each nested turn's reading. Each set is parsed once; a parse that
refuses is re-run TOP by TOP, so a named refusal (text a rule moved into
another unit, D7, or a Beitrag ``<rede>`` whose inner turn no rule reads) is
counted and listed while every other TOP is still checked. Every other unit
must come out byte-identical; the diagnostics naming an erased unit lose their
text and evidence, and an erased Rede's own same-asker merges go, as withholding
drops them.

Usage:
  python3 scripts/check_withhold_one.py XML_DIR [--kind erase] [--wahlperiode 18 --wahlperiode 19] [--output result.json]

Exit code 0 when every check passes, 1 otherwise. Run before shipping a change
to the parser; it takes minutes, not seconds, so it is not in the unit suite.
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

import derive
import reviewed_units
import speech_kinds
import validate_dip_protocol as dip

PICK_SETS = ("middle", "exchange-kurzintervention", "exchange-erwiderung", "resumed-target", "resumed", "joined-target")


def _speaker_key(speaker: dict[str, Any] | None) -> tuple[Any, ...]:
    speaker = speaker or {}
    return (speaker.get("xml_redner_id"), speaker.get("display_name"), speaker.get("fraktion"), speaker.get("role"))


def _rede_units(top: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The TOP's units that stand for a whole <rede>: speeches and Rede-based Beiträge."""
    units = {s["rede_id"]: s for s in top["speeches"]}
    for c in top["contributions"]:
        if c.get("rede_id") and not str(c["rede_id"]).startswith("nested:") and c["kind"] != speech_kinds.ZU_PROTOKOLL:
            units[c["rede_id"]] = c
    return units


def picks(top: dict[str, Any], pick_set: str) -> str | None:
    """The rede id to withhold in this TOP for one pick set, or None."""
    speeches = sorted(top["speeches"], key=lambda s: s["sequence"])
    contributions = [c for c in top["contributions"] if c.get("rede_id") and not str(c["rede_id"]).startswith("nested:")]
    if pick_set == "middle":
        return speeches[len(speeches) // 2]["rede_id"] if speeches else None
    if pick_set == "exchange-kurzintervention":
        return next((c["rede_id"] for c in contributions if c["kind"] == speech_kinds.KURZINTERVENTION), None)
    if pick_set == "exchange-erwiderung":
        return next((c["rede_id"] for c in contributions if c["kind"] == speech_kinds.ERWIDERUNG), None)
    if pick_set.startswith("joined-target"):
        joined = [d["target_rede_id"] for d in top["xml_turn_diagnostics"] if d["treatment"] == "joined_rede"]
        round_ = int(pick_set.rsplit("-", 1)[1]) - 1 if pick_set[-1].isdigit() else 0
        return joined[round_] if round_ < len(joined) else None
    resumed = [d for d in top["xml_turn_diagnostics"] if d["treatment"] == "merged_rede"]
    if pick_set == "resumed-target":
        return resumed[0]["target_rede_id"] if resumed else None
    if pick_set == "resumed":
        return resumed[0]["source_rede_id"] if resumed else None
    raise ValueError(pick_set)


def _owner(xml_root, base_top: dict[str, Any], rid: str) -> str | None:
    """The first Redner-ID of the picked Rede's owner: from its stored unit, or
    for a Rede stored as no unit (a resumed one) from the source <rede>."""
    unit = _rede_units(base_top).get(rid)
    if unit is not None:
        return derive.first_redner_id((unit.get("speaker") or {}).get("xml_redner_id"))
    rede = next((r for r in xml_root.iter("rede") if r.get("id") == rid), None)
    redner = rede.find("./p[@klasse='redner']/redner") if rede is not None else None
    return derive.first_redner_id(redner.get("id")) if redner is not None else None


def compare(base: dict[str, Any], forced: dict[str, Any], withheld: dict[int, str]) -> list[str]:
    """Every difference between the two parses that withholding ``withheld``
    (TOP index -> rede id) does not explain. Empty when the check passes."""
    problems = []
    forced_tops = {top["index"]: top for top in forced["agenda_items"]}
    if len(forced_tops) != len(base["agenda_items"]):
        return [f"TOP count {len(base['agenda_items'])} -> {len(forced_tops)}"]
    for top in base["agenda_items"]:
        index, label = top["index"], top["top_id"]
        other = forced_tops[index]
        rid = withheld.get(index)
        # The forced parse withholds what the plain parse already withheld (a
        # located refusal) plus the pick, and nothing else.
        got = sorted(w["rede_id"] for w in other["withheld"])
        already = [w["rede_id"] for w in top["withheld"]]
        if got != sorted(already + ([rid] if rid else [])):
            problems.append(f"{label}: withheld {got}, picked {rid}, withheld before {already}")
        before, after = _rede_units(top), _rede_units(other)
        expected = {key: unit for key, unit in before.items() if key != rid}
        for key in sorted(set(expected) | set(after)):
            a, b = expected.get(key), after.get(key)
            if a is None or b is None:
                problems.append(f"{label} {key}: {'appeared' if a is None else 'vanished'}")
                continue
            for field in ("sequence", "kind", "text", "parent_rede_id"):
                if a.get(field) != b.get(field):
                    problems.append(f"{label} {key}: {field} changed")
            if _speaker_key(a.get("speaker")) != _speaker_key(b.get("speaker")):
                problems.append(f"{label} {key}: speaker changed")
        nested_before = {c["rede_id"]: c for c in top["contributions"]
                         if str(c.get("rede_id") or "").startswith("nested:") or c["kind"] == speech_kinds.ZU_PROTOKOLL}
        nested_after = {c["rede_id"]: c for c in other["contributions"]
                        if str(c.get("rede_id") or "").startswith("nested:") or c["kind"] == speech_kinds.ZU_PROTOKOLL}
        nested_expected = {key: unit for key, unit in nested_before.items() if not (rid and unit.get("parent_rede_id") == rid
                                                                                  and str(key).startswith("nested:"))}
        if set(nested_expected) != set(nested_after):
            problems.append(f"{label}: nested/Zu-Protokoll ids {sorted(set(nested_expected) ^ set(nested_after))[:5]} differ")
        for key in set(nested_expected) & set(nested_after):
            a, b = nested_expected[key], nested_after[key]
            if (a["kind"], a["text"], _speaker_key(a.get("speaker"))) != (b["kind"], b["text"], _speaker_key(b.get("speaker"))):
                problems.append(f"{label} {key}: nested unit changed")
        turns_before = [c for c in top["contributions"] if c.get("rede_id") is None]
        turns_after = [c for c in other["contributions"] if c.get("rede_id") is None]
        if turns_before != turns_after:
            problems.append(f"{label}: Fragestunde turns changed")
        diagnostics_expected = [d for d in top["xml_turn_diagnostics"]
                                if not (d["source_rede_id"] == rid and d["treatment"] == "merged_zwischenfrage")]
        if diagnostics_expected != other["xml_turn_diagnostics"]:
            problems.append(f"{label}: diagnostics changed")
    if base.get("sitting_contributions") != forced.get("sitting_contributions"):
        problems.append("sitting-level Zu-Protokoll Beiträge changed")
    return problems


def _pick_sets(base: dict[str, Any]) -> list[str]:
    """``PICK_SETS``, with one more ``joined-target-<n>`` round for each further join
    one TOP holds."""
    most = max((sum(d["treatment"] == "joined_rede" for d in top["xml_turn_diagnostics"]) for top in base["agenda_items"]),
               default=0)
    return [*PICK_SETS, *(f"joined-target-{n}" for n in range(2, most + 1))]


def check_sitting(xml_text: str, entries: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """All pick sets for one sitting: {pick set: {"withheld": n, "problems": [...]}}.
    ``entries``: the reviewed entries both parses apply; by default every entry
    ``scripts/reviewed_units.json`` holds for the sitting, as the build reads it."""
    root = dip.protocol_text.read_protocol(xml_text)
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    names = reviewed_units.for_sitting(sitting) if entries is None else entries
    base = dip.parse_protocol_xml(xml_text, reviewed=list(names))
    result = {}
    for pick_set in _pick_sets(base):
        chosen = {top["index"]: picks(top, pick_set) for top in base["agenda_items"]}
        chosen = {index: rid for index, rid in chosen.items() if rid}
        if not chosen:
            continue
        tops = {top["index"]: top for top in base["agenda_items"]}
        entries = [{"sitting": sitting, "rede_id": rid, "redner_id": _owner(root, tops[index], rid), "kind": "withhold",
                    "reason": f"check_withhold_one {pick_set}"} for index, rid in chosen.items()]
        try:
            forced = dip.parse_protocol_xml(xml_text, reviewed=list(names) + entries)
        except Exception as exc:  # a crash is a failed check, reported with the sitting
            result[pick_set] = {"withheld": len(chosen), "problems": [f"parse failed: {type(exc).__name__}: {exc}"]}
            continue
        result[pick_set] = {"withheld": len(chosen), "problems": compare(base, forced, chosen)}
    return result


ERASE_PICK_SETS = ("erase-rede", "erase-beitrag", "erase-reviewed")
#: A register number no real case has: the corpus check's entries only exist in memory.
ERASE_REASON = "Lösch- oder Widerspruchsverlangen nach DSGVO, Az. 0000-000"
#: How the parser names a refusal the plan expects (ADR 0007): moved text (D7),
#: or a Beitrag <rede> that holds other speakers' turns.
NAMED_REFUSALS = ("(ADR 0007, D7)", "needs a decision of its own (ADR 0007)")


def erase_picks(base: dict[str, Any], pick_set: str) -> dict[int | None, str]:
    """TOP index (None: outside any TOP) -> the key to erase, for one pick set."""
    chosen: dict[int | None, str] = {}
    for top in base["agenda_items"]:
        if pick_set == "erase-rede":
            rid = picks(top, "middle")
        elif pick_set == "erase-reviewed":
            rid = next((w["rede_id"] for w in top["withheld"] if w["reason"] == "reviewed"), None)
        else:
            units = top["contributions"]
            rid = dip.erase_key(top["index"], units[top["index"] % len(units)]) if units else None
        if rid:
            chosen[top["index"]] = rid
    if pick_set == "erase-beitrag" and base.get("sitting_contributions"):
        chosen[None] = base["sitting_contributions"][0]["rede_id"]
    return chosen


def _picked_unit(base: dict[str, Any], index: int | None, key: str) -> dict[str, Any] | None:
    """The emitted unit a key names, or None for a <rede> emitted as none (a resumed Rede)."""
    if index is None:
        return next(c for c in base["sitting_contributions"] if c["rede_id"] == key)
    top = next(t for t in base["agenda_items"] if t["index"] == index)
    for unit in [*top["speeches"], *top["withheld"]]:
        if unit["rede_id"] == key:
            return unit
    return next((c for c in top["contributions"] if dip.erase_key(index, c) == key), None)


def _erase_entry(xml_root, sitting: str, base: dict[str, Any], index: int | None, key: str,
                 replaces: dict[str, Any] | None = None) -> dict[str, Any]:
    """The erase entry for ``key``. ``replaces`` is the ``withhold`` entry for the
    same unit, which the erase entry stands in for: it takes its ``reads_as`` and
    ``turns``, where it has them."""
    unit = _picked_unit(base, index, key)
    if unit is not None:
        identity = dip.unit_identity(unit.get("speaker"))
    else:  # a <rede> stored as no unit: its owner from the source, its own text empty
        identity = _owner(xml_root, next(t for t in base["agenda_items"] if t["index"] == index), key) or ""
    entry = {"sitting": sitting, "rede_id": key, "redner_id": identity, "kind": reviewed_units.ERASE, "reason": ERASE_REASON}
    if reviewed_units.is_positional_key(key):
        entry["text_sha256"] = reviewed_units.text_sha256((unit or {}).get("text") or "")
    for field in ("reads_as", reviewed_units.TURNS):
        if replaces is not None and field in replaces:
            entry[field] = replaces[field]
    return entry


def _scrubbed(diagnostic: dict[str, Any], erased: set[str]) -> dict[str, Any]:
    if diagnostic.get("source_rede_id") in erased or diagnostic.get("target_rede_id") in erased:
        return {**diagnostic, "text": None, "evidence": None}
    return diagnostic


def _placed(unit: dict[str, Any]) -> dict[str, Any]:
    """A Beitrag as the check compares it: a nested or Zu-Protokoll Beitrag
    without its sequence, which shifts when an erased Rede's nested Beiträge
    leave (ADR 0005 D3, as for withholding)."""
    if str(unit.get("rede_id") or "").startswith("nested:") or unit["kind"] == speech_kinds.ZU_PROTOKOLL:
        return {k: v for k, v in unit.items() if k != "sequence"}
    return unit


def _unit_diff(label: str, expected: dict[str, Any], got: dict[str, Any]) -> list[str]:
    problems = []
    for key in sorted(set(expected) | set(got)):
        if key not in got:
            problems.append(f"{label} {key}: vanished")
        elif key not in expected:
            problems.append(f"{label} {key}: appeared")
        elif expected[key] != got[key]:
            problems.append(f"{label} {key}: changed")
    return problems


def _readings(unit: dict[str, Any]) -> tuple[Any, ...]:
    """What a withheld unit would be if accepted, as the cut rule and the debut ranking read it:
    its own ``would_be`` and ``kind``, the Beiträge its entry names in its own text, and each
    nested turn's marker, ``would_be`` and ``kind``."""
    return (unit["would_be"], unit["kind"], unit["own_turns"],
            [(turn["marker"], turn["would_be"], turn["kind"]) for turn in unit["nested_turns"]])


def compare_erased(base: dict[str, Any], forced: dict[str, Any], erased: dict[int | None, str],
                   unread: frozenset[str] = frozenset()) -> list[str]:
    """Every difference between the two parses that erasing ``erased`` (TOP index,
    None outside any TOP, -> key) does not explain. Empty when the check passes.
    ``unread`` holds the keys whose ``withhold`` entry has no ``reads_as``: such a
    unit, where it would be a Beitrag, is erased into ``withheld_contributions``
    (ADR 0007, D6); one with ``reads_as`` stays a withheld unit."""
    problems = []
    forced_tops = {top["index"]: top for top in forced["agenda_items"]}
    if len(forced_tops) != len(base["agenda_items"]):
        return [f"TOP count {len(base['agenda_items'])} -> {len(forced_tops)}"]
    keys = set(erased.values())
    for top in base["agenda_items"]:
        index, label = top["index"], top["top_id"]
        other = forced_tops[index]
        key = erased.get(index)
        before = next((w for w in top["withheld"] if w["rede_id"] == key), None)
        beitrag = before is not None and key in unread and before["would_be"] == "beitrag"
        rede = not beitrag and key is not None and any(u["rede_id"] == key for u in [*top["speeches"], *top["withheld"]])
        problems += _unit_diff(label, {s["rede_id"]: s for s in top["speeches"] if s["rede_id"] != key},
                               {s["rede_id"]: s for s in other["speeches"]})
        inside = {c["rede_id"] for c in top["contributions"]
                  if rede and c.get("parent_rede_id") == key and str(c.get("rede_id") or "").startswith("nested:")}
        # Another speaker's turn withheld with an erased Beitrag is stored as its own Beitrag again (D6).
        released = {f"nested:{key}:{turn['marker']}" for turn in before["nested_turns"]} if beitrag else set()
        problems += _unit_diff(label, {dip.erase_key(index, c): _placed(c) for c in top["contributions"]
                                       if dip.erase_key(index, c) != key and c["rede_id"] not in inside},
                               {dip.erase_key(index, c): _placed(c) for c in other["contributions"] if c["rede_id"] not in released})
        expected_withheld = {w["rede_id"]: w for w in top["withheld"] if w["rede_id"] != key}
        got_withheld = {w["rede_id"]: w for w in other["withheld"]}
        if rede:
            record = got_withheld.pop(key, None)
            if record is None or record["reason"] != speech_kinds.ERASED or record["text"] is not None \
                    or any(turn["text"] is not None for turn in record["nested_turns"]):
                problems.append(f"{label} {key}: not erased, or erased with text")
            if record is not None and before is not None and _readings(before) != _readings(record):
                problems.append(f"{label} {key}: readings changed")
        problems += _unit_diff(f"{label} withheld", expected_withheld, got_withheld)
        erased_beitraege = [c["rede_id"] for c in other.get("withheld_contributions") or []]
        if erased_beitraege != ([key] if key is not None and not rede else []):
            problems.append(f"{label}: erased Beiträge {erased_beitraege}, picked {key}")
        if beitrag:
            problems += [f"{label} {key}: erased as {c['kind']}, withheld as {before['kind']}"
                         for c in other.get("withheld_contributions") or []
                         if c["rede_id"] == key and c["kind"] != before["kind"]]
        if any(c["text"] is not None for c in other.get("withheld_contributions") or []):
            problems.append(f"{label}: an erased Beitrag holds text")
        expected_diagnostics = [_scrubbed(d, keys) for d in top["xml_turn_diagnostics"]
                                if not (rede and d["source_rede_id"] == key and d["treatment"] == "merged_zwischenfrage")]
        if expected_diagnostics != other["xml_turn_diagnostics"]:
            problems.append(f"{label}: diagnostics changed")
    sitting_key = erased.get(None)
    problems += _unit_diff("outside any TOP", {c["rede_id"]: c for c in base.get("sitting_contributions") or []
                                               if c["rede_id"] != sitting_key},
                           {c["rede_id"]: c for c in forced.get("sitting_contributions") or []})
    outside = [(c["rede_id"], c["text"]) for c in forced.get("sitting_withheld_contributions") or []]
    if outside != ([(sitting_key, None)] if sitting_key else []):
        problems.append(f"outside any TOP: erased Beiträge {outside}, picked {sitting_key}")
    return problems


def check_erase_picks(xml_text: str, sitting: str, names: list[dict[str, str]], base: dict[str, Any],
                      chosen: dict[int | None, str]) -> dict[str, Any]:
    """Erase ``chosen`` in one parse; on a refusal, re-run each pick alone so a
    named refusal is listed and the other TOPs are still checked."""
    root = dip.protocol_text.read_protocol(xml_text)
    # An erase entry stands in for the withhold entry of its unit, whose readings it carries.
    replaced = {entry["rede_id"]: entry for entry in names
                if entry["kind"] == reviewed_units.WITHHOLD and entry["rede_id"] in chosen.values()}
    entries = [_erase_entry(root, sitting, base, index, key, replaced.get(key)) for index, key in chosen.items()]
    unread = frozenset(key for key, entry in replaced.items() if "reads_as" not in entry)
    kept = [entry for entry in names if not (entry["kind"] == reviewed_units.WITHHOLD and entry["rede_id"] in replaced)]
    try:
        forced = dip.parse_protocol_xml(xml_text, reviewed=kept + entries)
    except Exception as exc:  # a refusal or a crash: isolate it to its TOP
        if len(chosen) > 1:
            total: dict[str, Any] = {"erased": 0, "problems": [], "refusals": []}
            for index, key in chosen.items():
                row = check_erase_picks(xml_text, sitting, names, base, {index: key})
                total["erased"] += row["erased"]
                total["problems"] += row["problems"]
                total["refusals"] += row["refusals"]
            return total
        [key] = chosen.values()
        if isinstance(exc, reviewed_units.ReviewedUnitsError) and any(marker in str(exc) for marker in NAMED_REFUSALS):
            return {"erased": 0, "problems": [], "refusals": [f"{key}: {exc}"]}
        return {"erased": 0, "problems": [f"{key}: parse failed: {type(exc).__name__}: {exc}"], "refusals": []}
    return {"erased": len(chosen), "problems": compare_erased(base, forced, chosen, unread), "refusals": []}


def check_sitting_erase(xml_text: str, entries: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """The three erase pick sets for one sitting: {pick set: {"erased": n, "problems": [...], "refusals": [...]}}."""
    root = dip.protocol_text.read_protocol(xml_text)
    sitting = f"{root.get('wahlperiode')}/{root.get('sitzung-nr')}"
    names = reviewed_units.for_sitting(sitting) if entries is None else entries
    base = dip.parse_protocol_xml(xml_text, reviewed=list(names))
    result = {}
    for pick_set in ERASE_PICK_SETS:
        chosen = erase_picks(base, pick_set)
        if chosen:
            result[pick_set] = check_erase_picks(xml_text, sitting, names, base, chosen)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("xml_dir", type=Path)
    parser.add_argument("--wahlperiode", action="append", default=[], help="only these Wahlperioden (repeatable)")
    parser.add_argument("--output", type=Path, help="write the full result as JSON")
    parser.add_argument("--kind", choices=("withhold", "erase"), default="withhold",
                        help="withhold one Rede per TOP (default), or erase one Rede, one Beitrag and one reviewed unit per TOP (ADR 0007)")
    args = parser.parse_args(argv)
    paths = sorted(args.xml_dir.glob("plenarprotokoll-*.xml"))
    if args.wahlperiode:
        paths = [p for p in paths if p.stem.split("-")[1] in set(args.wahlperiode)]
    erase = args.kind == "erase"
    count = "erased" if erase else "withheld"
    results, failed, totals = {}, 0, {name: 0 for name in (ERASE_PICK_SETS if erase else PICK_SETS)}
    refusals: dict[str, int] = {}
    for path in paths:
        try:
            outcome = (check_sitting_erase if erase else check_sitting)(path.read_text(encoding="utf-8"))
        except Exception as exc:
            outcome = {"base": {count: 0, "problems": [f"base parse failed: {type(exc).__name__}: {exc}"], "refusals": []}}
        results[path.name] = outcome
        for name, row in outcome.items():
            totals[name] = totals.get(name, 0) + row[count]
            for refusal in row.get("refusals") or []:
                kind = "d7_moved_text" if NAMED_REFUSALS[0] in refusal else "beitrag_with_unread_turn"
                refusals[kind] = refusals.get(kind, 0) + 1
            if row["problems"]:
                failed += 1
                print(f"{path.name} {name}: {row['problems'][:3]}", file=sys.stderr)
    summary = {"sittings": len(paths), f"{count}_per_pick_set": totals, "failed_checks": failed}
    if erase:
        # Premise P8 of the plan: how often an erasure needs a second decision.
        summary["named_refusals"] = refusals
    print(json.dumps(summary, ensure_ascii=False))
    if args.output:
        args.output.write_text(json.dumps({"summary": summary, "sittings": results}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
