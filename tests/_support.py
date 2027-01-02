from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


import contextlib  # noqa: E402

import build_revision  # noqa: E402
import reviewed_units  # noqa: E402

# Synthetic test XML reuses real sitting numbers (18/1, 20/1, 21/1, ...), which
# scripts/reviewed_units.json lists with real <rede> ids: an entry whose <rede> a
# sitting lacks refuses it. So tests parse with no entry but those of the demo
# sitting, whose fixture records their digest, and a test of a real listed
# sitting installs the shipped list (shipped_reviewed_units).
DEMO_ENTRIES = reviewed_units.load()["21/84"]
reviewed_units.use(DEMO_ENTRIES)

import reviewed_vote_links  # noqa: E402
import validate_dip_protocol as dip  # noqa: E402  diff-guard-ok: scripts/ is on sys.path only after the lines above
import zwischenrufe  # noqa: E402

# Likewise for the vote-link review: a drop or flag entry of a real sitting would
# act on (or refuse) a synthetic report with that sitting's number. A test of
# the shipped entries passes them explicitly or installs them with
# reviewed_vote_links.using.
reviewed_vote_links.use([])

import reviewed_end_times  # noqa: E402

# And for the corrected end times (scripts/reviewed_end_times.json): an entry of
# a real sitting refuses a synthetic report whose head prints another end.
reviewed_end_times.use([])


@contextlib.contextmanager
def shipped_reviewed_units():
    reviewed_units.use(None)
    try:
        yield reviewed_units.load()
    finally:
        reviewed_units.use(DEMO_ENTRIES)


def stage_drucksache(output_dir: Path, number: str, typ: str) -> None:
    """Stage one DIP list in ``data/dip-bulk`` that names this Drucksache and its type."""
    folder = output_dir / "data" / "dip-bulk" / f"wp{number.partition('/')[0]}"
    folder.mkdir(parents=True, exist_ok=True)
    position = {"id": number, "datum": "2024-05-02", "compact": {
        "dokumentnummer": number, "herausgeber": "BT", "drucksachetyp": typ, "datum": "2024-05-02", "titel": "Antrag A"}}
    (folder / "drucksachen-2024-05-01_open.json").write_text(json.dumps({"positions": [position]}), encoding="utf-8")


#: The counts of a sitting whose file prints no note, as its report holds them.
NO_REACTIONS = {"version": zwischenrufe.VERSION, "sides": [], "kinds": []}


def stamp_reviewed(report: dict) -> dict:
    """Give a hand-built report the reviewed digest a parse under the active list
    would record for its sitting, the vote-link inputs version, the heading paragraphs version and the cut rule
    (with its count of printed Reden) every parse records, unless it has them. Without them the report reads as
    stale (build_site.stale_causes, P3b, "votes", "cut", "heading" and "reactions")."""
    import protocol_cut
    import validate_dip_protocol as dip
    import vote_links

    report.setdefault("xml_reactions", NO_REACTIONS)
    protocol = report.setdefault("protocol", {})
    number = str(protocol.get("dokumentnummer") or "").strip()
    protocol.setdefault("reviewed_digest", reviewed_units.sitting_digest(number))
    summary = report.setdefault("validation_summary", {})
    summary.setdefault("vote_inputs_version", vote_links.INPUTS_VERSION)
    summary.setdefault("heading_paragraphs_version", dip.HEADING_PARAGRAPHS_VERSION)
    summary.setdefault("vote_outcome_version", dip.VOTE_OUTCOME_VERSION)
    summary.setdefault("dip_match_version", dip.DIP_MATCH_VERSION)
    # Read under the current rule for cut Protokoll files, and whole (E16).
    summary.setdefault("cut_rule_version", protocol_cut.CUT_RULE_VERSION)
    summary.setdefault("protocol_cut", None)
    # The rule's count of printed Reden, which gate rule 3 reads: a hand-built
    # report withholds nothing, so it is the stored Reden.
    summary.setdefault("printed_reden", summary.get("xml_speech_count", 0))
    return report


def shipped_digest(number: str) -> str:
    """The reviewed digest of ``number`` under scripts/reviewed_units.json, what a
    CLI run in a subprocess compares a cached report against."""
    with shipped_reviewed_units():
        return reviewed_units.sitting_digest(number)


#: The reviewed-list entries the excerpt ``fixtures/withholding/18-10-top3.xml``
#: needs. Neu's Rede is printed as <name> outside any <rede> (ADR 0004 amendment
#: 2026-11-22); its ordinal counts the excerpt's <name> elements, not the whole
#: sitting's, so the shipped entry (N39) does not apply to the excerpt. Annen's
#: and Beyer's Reden are printed as speaker markers outside any <rede> (second
#: amendment of 2026-11-22); no
#: earlier TOP of 18/10 has a speaker marker outside a <rede>, so the shipped
#: M<ordinal> entries apply to the excerpt unchanged.
NAME_ENTRIES_18_10_TOP3 = [{
    "sitting": "18/10", "rede_id": "N4", "redner_id": "11004361", "kind": "name_rede",
    "reason": "a whole Rede the chair gave the floor to, printed under <name> (name-tag-speakers.tsv entry 123)",
    "name": "Dr. Alexander S. Neu (DIE LINKE)",
}] + [entry for entry in reviewed_units.load()["18/10"] if entry["kind"] in reviewed_units.LOOSE_KINDS]


def speaker_entries(sitting: str, xml_text: str) -> list[dict[str, str]]:
    """The shipped entries on speakers printed as ``<name>`` and on units of a kind of their own, for the
    Reden an excerpt of the sitting still holds: a speaker under ``<name>`` without an entry refuses it."""
    root = dip.ET.fromstring(xml_text)
    printed = {rede.get("id"): {dip.elem_text(tag).rstrip(" :") for tag in rede.findall("name")} for rede in root.iter("rede")}
    loose = {dip.elem_text(tag).rstrip(" :") for top in root.iter("tagesordnungspunkt") for tag in top.findall("name")}
    return [dict(entry) for entry in reviewed_units.load().get(sitting, [])
            if entry["kind"] in reviewed_units.NAME_KINDS | reviewed_units.UNIT_KINDS
            and entry.get("name", "") in {"", *(printed.get(entry["rede_id"], ()) if entry["rede_id"] in printed else loose)}
            and (entry["rede_id"] in printed or entry.get("name"))]


def split_media_screen(css: str) -> tuple[str, list[str]]:
    """Return `css` without its `@media screen {...}` blocks, and those blocks' bodies.

    Braces are matched, so a nested rule or text after a block is handled.
    """
    rest: list[str] = []
    blocks: list[str] = []
    pos = 0
    marker = "@media screen {"
    while True:
        start = css.find(marker, pos)
        if start < 0:
            rest.append(css[pos:])
            return "".join(rest), blocks
        rest.append(css[pos:start])
        depth = 0
        end = start + len(marker) - 1
        for end in range(start + len(marker) - 1, len(css)):
            if css[end] == "{":
                depth += 1
            elif css[end] == "}":
                depth -= 1
                if depth == 0:
                    break
        else:
            raise AssertionError("unbalanced @media screen block")
        blocks.append(css[start + len(marker):end])
        pos = end + 1

#: Pages (paths below scripts/render/) that have moved but still print the old
#: styling inline (docs/plans/render-layer-and-order.md L2, step "move"). A move
#: changes no byte of the output, so the colour and the wording rule wait for the
#: restyle, which removes the page from this set.
NOT_RESTYLED: frozenset[str] = frozenset({"pages/home.py", "pages/dossier.py", "pages/daten.py", "pages/puls.py"})


REFERENCE_STORE_VARIABLE = "OPEN_PARLAMENT_REFERENCE_STORE"

#: The main checkout's store counts as the reference store from this many sittings. The reference store holds 813; the
#: first update of the README fetches a handful into the same directory, without the sittings these checks open.
REFERENCE_STORE_SITTINGS = 700


def reference_store(root: Path, environ: Mapping[str, str]) -> Path | None:
    """The output directory of the reference store, or None on a machine without one.

    It is the main checkout's ``.context/site``, which every linked worktree of ``root`` finds, unless the variable
    names another. The main checkout's store counts only when it is full (REFERENCE_STORE_SITTINGS). A named directory
    without protocol XML raises: a skip would leave the run green."""
    named = environ.get(REFERENCE_STORE_VARIABLE)
    if named:
        store = Path(named).expanduser()
        if not (store / "data" / "xml").is_dir():
            raise RuntimeError(f"{REFERENCE_STORE_VARIABLE} names {named}, which has no data/xml")
        return store
    try:
        found = subprocess.run(["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                               capture_output=True, text=True, check=False, env=build_revision.clean_env())
    except OSError:
        return None
    if found.returncode:
        return None
    store = Path(found.stdout.strip()).parent / ".context" / "site"
    sittings = sum(1 for _ in (store / "data" / "xml").glob("plenarprotokoll-*.xml"))
    return store if sittings >= REFERENCE_STORE_SITTINGS else None


REFERENCE_STORE = reference_store(ROOT, os.environ)
needs_reference_store = unittest.skipUnless(
    REFERENCE_STORE, f"no full reference store in the main checkout's .context/site, and {REFERENCE_STORE_VARIABLE} names none")


def store_xml(number: str) -> str:
    """The reference store's XML of one sitting (``"20/196"``)."""
    wp, nr = number.split("/")
    return (REFERENCE_STORE / "data" / "xml" / f"plenarprotokoll-{wp}-{nr}.xml").read_text(encoding="utf-8")
