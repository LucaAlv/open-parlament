#!/usr/bin/env python3
"""README.md, "Covered range (v1)": measure its figures on an export and write them.

    python3 scripts/readme_coverage.py --exports-dir .context/site/data/exports --check
    python3 scripts/readme_coverage.py --exports-dir .context/site/data/exports --write

The block stands between two HTML comments. The first holds the facts as JSON
and the text after it is ``render`` of them, so a test can hold the text to its
facts without a store, and ``--check`` can hold the facts to the export that is
about to be released (docs/release-policy.md). A later catalog with the same
figures fits too, because the text names the one it was counted against. The
facts come from the export's ``datenstand.json`` and from the list of sittings
DIP gave the last online build (``plenarprotokoll-catalog.json`` beside the
exports directory). An export that lacks a listed sitting is refused, as
``--publish`` refuses it: the block would count the sitting as missing and not
name it.

Exit codes: 0 the block fits (``--check``) or was written, 1 it does not fit,
2 an input is unusable.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import publish_release  # noqa: E402  diff-guard-ok: scripts/ is put on sys.path just above

BEGIN = "<!-- covered-range "
END = "<!-- /covered-range -->"
_BLOCK = re.compile(re.escape(BEGIN) + r"(?P<facts>[^\n]*) -->\n(?P<text>.*?)\n" + re.escape(END), re.S)

#: Why a sitting is out as a whole, in the README's language. The exclusion list
#: gives the reason in German; one that is not named here is pointed to there.
EXCLUDED_WHY = {"18/20": "holds the 21st Sitzung"}


class InputError(RuntimeError):
    """An input cannot be read or lacks what the block is written from."""


def _order(number: str) -> tuple[int, int]:
    wahlperiode, _, sitting = number.partition("/")
    return int(wahlperiode), int(sitting)


def measure(manifest: dict[str, Any], listed: dict[str, bool], fetched_at: str) -> dict[str, Any]:
    """The block's facts. ``listed``: every v1 sitting DIP lists and whether it
    gives the XML (``publish_release.v1_sittings``)."""
    coverage, protocols = manifest["coverage"], manifest["protocols"]
    held = {entry["wp"]: entry["sittings"] for entry in coverage["wahlperioden"]}
    with_xml: dict[str, int] = {}
    for number, has_xml in listed.items():
        if has_xml:
            wahlperiode = number.partition("/")[0]
            with_xml[wahlperiode] = with_xml.get(wahlperiode, 0) + 1
    cut = coverage["cut_protocols"]["by_wahlperiode"]
    return {
        "first": [protocols["first"], protocols["from"]],
        "last": [protocols["last"], protocols["to"]],
        "wahlperioden": [[wp, held.get(wp, 0), with_xml.get(wp, 0)] for wp in sorted(held.keys() | with_xml.keys(), key=int)],
        "catalog_fetched": fetched_at[:10],
        "without_xml": sorted((number for number, has_xml in listed.items() if not has_xml), key=_order),
        "excluded": sorted((entry["document_number"] for entry in coverage["excluded"]), key=_order),
        "withheld": {
            "units": coverage["withheld"]["unit_count"],
            "sittings": len({unit["document_number"] for unit in manifest["withheld_reden"]}),
            "reden": coverage["withheld"]["unit_rede_count"],
            "nested_reden": len(manifest["withheld_nested_reden"]),
        },
        "cut": {"sittings": sum(entry["sittings"] for entry in cut), "wahlperioden": sorted((entry["wp"] for entry in cut), key=int)},
    }


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _runs(numbers: list[str]) -> str:
    """Sittings in words, a run of neighbours as "21/117 to 21/119"."""
    runs: list[list[str]] = []
    for number in numbers:
        wahlperiode, sitting = _order(number)
        if runs and _order(runs[-1][-1]) == (wahlperiode, sitting - 1):
            runs[-1].append(number)
        else:
            runs.append([number])
    return _and([run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}" for run in runs])


def _held(wahlperiode: str, held: int, listed: int) -> str:
    share = f"all {listed}" if held == listed else f"{held or 'none'} of {listed}"
    return f"{share} in WP {wahlperiode}"


def _excluded_line(numbers: list[str]) -> str:
    known = [number for number in numbers if number in EXCLUDED_WHY]
    unknown = [number for number in numbers if number not in EXCLUDED_WHY]
    single = len(numbers) == 1
    why = [f"the Bundestag's file of {'that name' if single else 'the name ' + number} {EXCLUDED_WHY[number]}." for number in known]
    if unknown:
        why.append(f"`data/coverage-exclusions.json` gives the reason for {_and(unknown)}.")
    listed = ("It is the only entry" if single else "They are the entries") + " of the reviewed exclusion list (`data/coverage-exclusions.json`)."
    count = "One Sitzung" if single else f"{len(numbers)} Sitzungen"
    return f"- **{count}, {_and(numbers)}:** {' '.join(why)} {listed}"


def render(facts: dict[str, Any]) -> str:
    """The block's text, without its markers."""
    wahlperioden, withheld, cut = facts["wahlperioden"], facts["withheld"], facts["cut"]
    held, listed = sum(entry[1] for entry in wahlperioden), sum(entry[2] for entry in wahlperioden)
    waiting = f"; it then listed {_runs(facts['without_xml'])} without XML" if facts["without_xml"] else ""
    lines = [
        f"**Covered range (v1):** every Sitzung of Wahlperiode {wahlperioden[0][0]} to {wahlperioden[-1][0]} that the DIP catalog lists with "
        f"Plenarprotokoll XML, from {facts['first'][0]} ({facts['first'][1]}) on. In the reference store that is {held} of {listed} Sitzungen, "
        f"up to {facts['last'][0]} ({facts['last'][1]}): {_and([_held(*entry) for entry in wahlperioden])}. "
        f"These figures were counted against the DIP catalog of {facts['catalog_fetched']}{waiting}. What is missing:",
    ]
    if facts["excluded"]:
        lines.append(_excluded_line(facts["excluded"]))
    if withheld["units"]:
        lines.append(
            f"- **{withheld['units']} single units, in {withheld['sittings']} Sitzungen,** that the parser cannot read without guessing or that a "
            "review found wrong. They are withheld, and the rest of their Sitzung is kept (ADR 0005). "
            f"{withheld['reden']} of them would be a Rede, and {withheld['nested_reden']} more Reden stand inside withheld units; the others would be "
            "Beiträge or the rest of another Rede. The tables `withheld_units` and `withheld_turns` list them.")
    if cut["sittings"]:
        wps = cut["wahlperioden"]
        span = wps[0] if len(wps) == 1 else f"{wps[0]} to {wps[-1]}" if [int(wp) for wp in wps] == list(range(int(wps[0]), int(wps[-1]) + 1)) else _and(wps)
        count = "one Sitzung" if cut["sittings"] == 1 else f"{cut['sittings']} Sitzungen"
        lines.append(
            f"- **The end of {count}** of WP {span} whose file is a first edition that stops before the Sitzung ends (`docs/source-errors.md` E16). "
            "The table `unprinted_contributions` lists the Reden and Reden zu Protokoll that DIP names after that point.")
    return "\n".join(lines)


def block(facts: dict[str, Any]) -> str:
    return f"{BEGIN}{json.dumps(facts, ensure_ascii=False)} -->\n{render(facts)}\n{END}"


def read_block(readme: str) -> tuple[dict[str, Any], str]:
    """The facts and the text of the one block in ``readme``."""
    found = list(_BLOCK.finditer(readme))
    if len(found) != 1:
        raise InputError(f"the README holds {len(found)} covered-range blocks ({BEGIN.strip()} … {END}), not one")
    try:
        facts = json.loads(found[0]["facts"])
    except ValueError as exc:
        raise InputError(f"the facts in the README's covered-range marker are not JSON: {exc}") from exc
    return facts, found[0]["text"]


def measured(exports_dir: Path) -> dict[str, Any]:
    import facts as fact_engine

    try:
        manifest = publish_release._read_json(exports_dir / "datenstand.json", "manifest")
        catalog_path = exports_dir.parent / fact_engine.CATALOG_FILENAME
        catalog = publish_release.saved_catalog(catalog_path)
        listed = publish_release.v1_sittings(catalog["protocols"])
        unreleased = publish_release.unreleased_sittings_problem(
            manifest, exports_dir / manifest["generation"], listed,
            source=f"the catalog {catalog_path}", advice="; refresh it with an online build")
        if unreleased:
            raise InputError(unreleased)
        return measure(manifest, listed, str(catalog["fetched_at"]))
    except publish_release.ReleaseError as exc:
        raise InputError(str(exc)) from exc
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InputError(f"{exports_dir} holds no manifest or catalog the block can be written from ({type(exc).__name__}: {exc})") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--exports-dir", required=True, type=Path, help="the export: the directory holding datenstand.json")
    parser.add_argument("--readme", type=Path, default=SCRIPTS.parent / "README.md", help="default: this checkout's README.md")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="say whether the block fits the export")
    mode.add_argument("--write", action="store_true", help="replace the block with one measured on the export")
    args = parser.parse_args(argv)
    try:
        readme = args.readme.read_text(encoding="utf-8")
        old, text = read_block(readme)
        new = measured(args.exports_dir)
        if args.write:
            args.readme.write_text(_BLOCK.sub(lambda _: block(new), readme), encoding="utf-8")
            print(f"{args.readme}: covered range " + ("rewritten" if (old, text) != (new, render(new)) else "unchanged"))
            return 0
    except (InputError, OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    counted = old.get("catalog_fetched")
    fitting = {**new, "catalog_fetched": counted} if isinstance(counted, str) and counted < new["catalog_fetched"] else new
    changed = [f"  {name}: README {json.dumps(old.get(name))}, export {json.dumps(new.get(name))}"
               for name in sorted(old.keys() | new.keys()) if old.get(name) != fitting.get(name)]
    if changed or text != render(fitting):
        print("\n".join([f"{args.readme}: the covered range does not fit this export; run --write", *changed]))
        return 1
    print(f"{args.readme}: the covered range fits this export")
    return 0


if __name__ == "__main__":
    sys.exit(main())
