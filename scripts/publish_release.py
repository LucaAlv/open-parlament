#!/usr/bin/env python3
"""Build an immutable, versioned data release from an existing Daten export.

Typical use (see scripts/publish_release.sh for the wrapper):

    scripts/publish_release.sh --next-version        # e.g. 2026.11.01
    python scripts/build_site.py ... --data-tag 2026.11.01   # builds the export
    scripts/publish_release.sh --exports-dir <site>/data/exports \
        --output-dir release --initial --gate-receipt <receipt>

The default is a dry run: it checks the export, writes the release directory
(``<output-dir>/data-<version>/``, all files in one folder, as GitHub serves
them) and ends with the step that publishes: this
script with the same arguments and ``--publish``. The ``gh release create`` command
``--publish`` runs is printed for information only, since run by hand it skips every
check below. A later run reuses an existing release directory only when its files
are exactly the ones it builds (``--publish`` after a dry run the same day, or
after a failed ``gh`` call); otherwise it refuses and never overwrites. ``--publish`` creates the release through ``gh`` and refuses unless
the export's licence string is the short string of its commit's LICENSE-DATA.md (ADR 0003), every exclusion on its record
is final, ``source_defect`` or ``not_narrowable`` (ADR 0005, "Coverage and the
bar"), every v1 sitting DIP lists with XML is in the export or on its
exclusion record (read from the catalog the build left next to the exports
directory, or ``--catalog``, and then from DIP itself, which needs ``DIP_API_KEY``:
the saved catalog is as old as the store), every contested vote link of the
export and every one on a printed Drucksache number alone is reviewed (``scripts/reviewed_vote_links.json`` as the export's commit holds it;
docs/plans/vote-pr-c.md, section 5), and the store gate passed for the export's store at
its commit (``--gate-receipt``, written by ``validate_store_gate.py``; docs/release-policy.md).
This script never pushes, tags or uploads by itself; the only command
that writes to a remote is the ``gh release create`` of ``--publish``.

The release is refused unless its export was built with a release tag, from a
clean commit that exists in this repository (the manifest's, not HEAD), from the
authored inputs that commit holds, with the MdB-Stammdaten loaded, every
file matches the manifest, and the manifest's lists of withheld units, erased
Beiträge and nested Reden match the exported withheld_units,
withheld_contributions and withheld_turns rows. The export's LICENSE-DATA.md is one of those files:
non-empty and equal to the one that commit holds. The staged copy is checked
against the verified manifest again before it becomes the release directory.
A follow-up release's ``--previous-manifest`` must be the latest release tag on
origin, and its bytes must be the ``datenstand.json`` that release published
(fetched with ``gh release download``; a mismatch is refused in a dry run too,
an asset that cannot be fetched only under ``--publish``).
``--publish`` refuses a tag that already exists on origin.
"""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import csv
import gzip
import hashlib
import json
import re
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import date
from pathlib import Path
from typing import Any, Callable

import build_revision
import data_export
import data_manifest
import publication_state
import release_changes
import release_version
import reviewed_vote_links
import vote_links

REPO_ROOT = Path(__file__).resolve().parents[1]
ADR = "docs/adr/0003-licences-and-impressum.md"

#: Seconds a gh call that asks GitHub (release list, release download) may take;
#: a stalled network then refuses instead of hanging the run (TODOS (ad)).
GH_TIMEOUT = 120
#: How many releases the first gh release list asks for; remote_versions doubles it while the answer is full.
RELEASE_LIST_LIMIT = 1000
#: Seconds gh release create may take: it uploads every file of the release. It
#: creates a draft, uploads, then publishes, so a timeout leaves at most a draft
#: release and maybe its tag; the next --publish refuses them, naming how to
#: delete them (TODOS (ah)).
GH_CREATE_TIMEOUT = 3600
#: Seconds a git ls-remote to origin may take; a stalled origin then refuses
#: instead of hanging a dry run or --publish (TODOS (ai)).
GIT_TIMEOUT = 120
#: What git ls-remote's stderr says when it was refused for lack of credentials (lower case); only such a failure
#: gets the hint about ssh-agent and a credential helper (TODOS (ay)). "Repository not found" is no marker: GitHub
#: says it to a signed-in user without access too, which no credential helper cures.
AUTH_FAILURE_MARKERS = ("permission denied", "authentication failed", "could not read username", "could not read password")


class ReleaseError(RuntimeError):
    """A release is refused; the message says why."""


def _site():
    # build_site is large; only a release build needs it.
    import build_site

    return build_site


def _read_json(path: Path, what: str) -> Any:
    return _read_json_bytes(path, what)[0]


def _read_json_bytes(path: Path, what: str) -> tuple[Any, bytes]:
    """The parsed file and the bytes it was parsed from (read once)."""
    try:
        raw = path.read_bytes()
        return json.loads(raw.decode("utf-8")), raw
    # ValueError covers JSONDecodeError, UnicodeDecodeError and an integer past
    # the 4300-digit limit; RecursionError a nesting deeper than the parser's stack.
    except (OSError, ValueError, RecursionError) as exc:
        raise ReleaseError(f"cannot read {what} {path}: {exc}") from exc


def previous_manifest_problem(previous: Any) -> str | None:
    """Why a --previous-manifest cannot head the changelog, or None. Not the
    site's validate_manifest: that refuses every export format but the current
    one, and the release after a format bump is the one whose changelog must
    report it. This checks the fields release_changes reads."""
    if not isinstance(previous, dict):
        return "is not a datenstand.json (a JSON object)"
    problems = [f"missing {field}" for field in release_changes.SCHEMA_FIELDS if field not in previous]
    for key, fields in (("protocols", ("count",)), ("votes", ("count", "members"))):
        if not isinstance(previous.get(key), dict) or not all(field in previous[key] for field in fields):
            problems.append(f"{key} needs {'/'.join(fields)}")
        elif not all(type(previous[key][field]) is int for field in fields):
            problems.append(f"{key} needs {'/'.join(fields)} as {'an integer' if len(fields) == 1 else 'integers'}")
    if type(previous.get("total_rows")) is not int:
        problems.append("total_rows is not an integer")
    if "export_format" in previous and type(previous["export_format"]) is not int:
        # It decides whether the previous withheld list may be absent (release_changes.WITHHELD_LIST_FORMAT).
        problems.append("export_format is not an integer")
    return f"is not a usable datenstand.json: {'; '.join(problems)}" if problems else None


def _csv_rows(path: Path) -> list[dict[str, str]]:
    # A withheld Rede's text is one field and may run past csv's default 128 KiB.
    csv.field_size_limit(2**31 - 1)
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _shown(numbers: list[str]) -> str:
    return ", ".join(numbers[:12]) + (", …" if len(numbers) > 12 else "")


def _sittings(count: int) -> str:
    return f"{count} sitting" if count == 1 else f"{count} sittings"


def withheld_export_problem(manifest: dict[str, Any], generation_dir: Path) -> str | None:
    """P2 (ADR 0005, ADR 0007): why the manifest's withheld_reden list does not
    match the exported withheld_units rows, its withheld_beitraege list the
    withheld_contributions rows, or its withheld_nested_reden list the
    withheld_turns rows that count as whole Reden, or None. The cap and the changelog read the
    lists, a reader downloads the rows; verify_export has already matched both
    files' hashes. The sqlite file of the generation comes from the same
    snapshot, so the CSV stands for it. Each withheld_reden entry must match its
    row's reason and would_be (an edited reads_as flips would_be alone), each
    withheld_beitraege entry its row's reason. An export before
    ERASED_LIST_FORMAT has neither the table nor the list. withheld_turns names
    its unit by id only, so its Rede-ID comes from the withheld_units row."""
    tables: dict[str, list[str]] = {}
    for entry in manifest.get("files") or []:
        if entry.get("kind") == "table_csv":
            tables.setdefault(str(entry["name"]).partition("-")[0], []).append(entry["name"])
    fmt = manifest.get("export_format")
    with_erased = not (type(fmt) is int and fmt < release_changes.ERASED_LIST_FORMAT)
    pairs = [("withheld_units", "withheld_reden")] + ([("withheld_contributions", "withheld_beitraege")] if with_erased else [])
    for table in ("protocols", *(table for table, _field in pairs), "withheld_turns"):
        if len(tables.get(table, [])) != 1:
            return f"the export lists {len(tables.get(table, []))} {table} tables, not one; export it again"
    reading = "protocols"
    try:
        numbers = {row["id"]: row["document_number"] for row in _csv_rows(generation_dir / tables["protocols"][0])}
        exported_by_table: dict[str, dict[str, dict[str, str]]] = {}
        units: dict[str, dict[str, Any]] = {}
        for table, field in pairs:
            reading = table
            compared = ("reason", release_changes.WOULD_BE) if field == "withheld_reden" else ("reason",)
            exported: dict[str, dict[str, str]] = {}
            for row in _csv_rows(generation_dir / tables[table][0]):
                unit = {"document_number": numbers.get(row["protocol_id"]), "rede_id": row["rede_id"]}
                exported[release_changes._withheld_key(unit)] = {name: row[name] for name in compared}
                if table == "withheld_units":
                    units[row["id"]] = unit
            exported_by_table[table] = exported
        reading = "withheld_turns"
        exported_nested = {
            release_changes._nested_key({**units[row["withheld_unit_id"]], "marker": int(row["marker"])})
            for row in _csv_rows(generation_dir / tables["withheld_turns"][0])
            if row[release_changes.WOULD_BE] in _site().dip.WOULD_BE_REDE
        }
    except (OSError, EOFError, KeyError, ValueError, csv.Error) as exc:
        return f"cannot read the exported {reading} table ({exc}); export it again"
    for table, field in pairs:
        exported = exported_by_table[table]
        listed = release_changes.withheld_list(manifest, "the manifest", field_name=field)
        problems = []
        if only := sorted(exported.keys() - listed.keys()):
            problems.append(f"only in the export: {', '.join(only)}")
        if only := sorted(listed.keys() - exported.keys()):
            problems.append(f"only in the manifest: {', '.join(only)}")
        problems.extend(
            f"{key}: {name} {listed[key][name]} in the manifest, {exported[key][name]} in the export"
            for key in sorted(listed.keys() & exported.keys())
            for name in exported[key]
            if listed[key][name] != exported[key][name]
        )
        if problems:
            return f"the manifest's {field} does not match the exported {table} rows ({'; '.join(problems)}); export it again"
    listed_nested = release_changes.nested_list(manifest, "the manifest").keys()
    problems = [
        f"only in the {where}: {', '.join(map(release_changes.nested_label, sorted(only)))}"
        for where, only in (("export", exported_nested - listed_nested), ("manifest", listed_nested - exported_nested)) if only
    ]
    if problems:
        return f"the manifest's withheld_nested_reden does not match the exported withheld_turns rows ({'; '.join(problems)}); export it again"
    return None


def awaiting_exclusions(manifest: dict[str, Any]) -> list[str]:
    """The sittings the export's exclusion record keeps out on their way back
    (ADR 0005, "Coverage and the bar"): every reason outside
    FINAL_EXCLUSION_REASONS. Raises ReleaseError when the record cannot be read."""
    excluded = (manifest.get("coverage") or {}).get("excluded") if isinstance(manifest.get("coverage"), dict) else None
    if not isinstance(excluded, list):
        raise ReleaseError("the manifest carries no coverage.excluded list (ADR 0005); export it again")
    waiting = []
    for index, entry in enumerate(excluded):
        if not isinstance(entry, dict) or not all(isinstance(entry.get(field), str) and entry[field].strip() for field in ("document_number", "reason")):
            raise ReleaseError(f"coverage.excluded[{index}] needs a document_number and a reason; export it again")
        if entry["reason"] not in _site().FINAL_EXCLUSION_REASONS:
            waiting.append(entry["document_number"])
    return waiting


def awaiting_text(waiting: list[str]) -> str:
    return f"{len(waiting)} exclusions still await acquisition or a rule (ADR 0005, \"Coverage and the bar\": {_shown(waiting)})"


def _sitting_order(number: str) -> tuple[int, int, str]:
    head, _, tail = number.partition("/")
    return (int(head), int(tail), "") if head.isdigit() and tail.isdigit() else (1 << 30, 0, number)


def saved_catalog(path: Path) -> dict[str, Any]:
    """The DIP catalog the build saved. Only one fetched in full
    (``"authoritative": true``, as the build writes it) can show what is missing."""
    try:
        payload = _read_json(path, "catalog")
    except ReleaseError as exc:
        raise ReleaseError(f"{exc}; an online build writes it next to the exports directory, or name another with --catalog") from exc
    if not isinstance(payload, dict) or payload.get("authoritative") is not True or not isinstance(payload.get("protocols"), list):
        raise ReleaseError(
            f"the catalog {path} is not a complete DIP catalog (an object with \"authoritative\": true and a protocols list); "
            "an online build writes it next to the exports directory, or name another with --catalog"
        )
    return payload


def v1_sittings(protocols: list[Any]) -> dict[str, bool]:
    """Every sitting of V1_FIRST_WAHLPERIODE on among DIP's ``protocols``, and
    whether DIP gives its XML."""
    site = _site()
    sittings: dict[str, bool] = {}
    for protocol in protocols:
        if not isinstance(protocol, dict):
            continue
        number = site.normalized_document_number(protocol.get("dokumentnummer"))
        wahlperiode = site.wahlperiode_of(protocol)
        if wahlperiode is None or wahlperiode < site.V1_FIRST_WAHLPERIODE:
            continue
        has_xml = isinstance(protocol.get("fundstelle") or {}, dict) and bool(site.protocol_xml_url(protocol))
        sittings[number] = sittings.get(number, False) or has_xml
    return sittings


def _system(*command: str) -> tuple[int, str]:
    result = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=build_revision.clean_env())
    return result.returncode, (result.stdout or result.stderr).strip()


def use_system_certificates(directory: Path, system: Callable[..., tuple[int, str]] | None = None) -> None:
    """uv's Python reads /etc/ssl/cert.pem, which lacks the root of
    bundestag.de's chain (docs/plans/coverage-gate-w1-w2.md), so on macOS it
    gets the system's own roots, in a file in ``directory``. Checks stay on."""
    if sys.platform != "darwin" or os.environ.get("SSL_CERT_FILE"):
        return
    code, roots = (system or _system)("security", "find-certificate", "-a", "-p", "/System/Library/Keychains/SystemRootCertificates.keychain")
    if code or "BEGIN CERTIFICATE" not in roots:
        raise ReleaseError(f"could not read the system's root certificates: {roots[:200]}")
    path = directory / "system-roots.pem"
    path.write_text(roots + "\n", encoding="utf-8")
    os.environ["SSL_CERT_FILE"] = str(path)


def dip_v1_protocols(newest_wahlperiode: int) -> list[dict[str, Any]]:
    """Every v1 sitting as DIP lists it now (about nine requests). It asks for one
    Wahlperiode past the newest one known, so the first sitting of a new one
    counts too; DIP answers a Wahlperiode without sittings with none. Raises
    ReleaseError when DIP gives no complete list."""
    site = _site()
    site.dip.load_local_env()
    api_key = os.environ.get("DIP_API_KEY")
    if not api_key:
        raise ReleaseError("--publish asks DIP which sittings it lists now and needs DIP_API_KEY, exported or in .env.local")
    wahlperioden = list(range(site.V1_FIRST_WAHLPERIODE, newest_wahlperiode + 2))
    given = os.environ.get("SSL_CERT_FILE")
    try:
        with tempfile.TemporaryDirectory() as directory:
            use_system_certificates(Path(directory))
            return site._catalog_list(site.dip.ApiClient(api_key=api_key), {"f.zuordnung": "BT", "f.wahlperiode": wahlperioden})
    except (site.dip.DipError, site.CatalogCountMismatch) as exc:
        raise ReleaseError(f"cannot read from DIP which sittings it lists now ({exc}); run --publish again once DIP answers") from exc
    finally:
        if given is None:
            os.environ.pop("SSL_CERT_FILE", None)
        else:
            os.environ["SSL_CERT_FILE"] = given


def unreleased_sittings_problem(manifest: dict[str, Any], generation_dir: Path, catalog: dict[str, bool], *, source: str, advice: str) -> str | None:
    """Owner decision 6 (docs/plans/t4-acquire.md): why the export leaves out a
    v1 sitting DIP lists with XML that is not on its exclusion record, or None.
    A sitting DIP lists without XML yet (incomplete_sitting_protocols' waiting)
    is not missing. A ``catalog`` (``v1_sittings``) that lacks a sitting the
    export holds cannot vouch for it: that refusal names its ``source`` and ends
    in ``advice``. Call after awaiting_exclusions and withheld_export_problem,
    which check the record and the protocols table."""
    site = _site()
    (table,) = [entry["name"] for entry in manifest["files"] if entry.get("kind") == "table_csv" and str(entry["name"]).partition("-")[0] == "protocols"]
    try:
        stored = {site.normalized_document_number(row["document_number"]) for row in _csv_rows(generation_dir / table)}
    except (OSError, EOFError, KeyError, ValueError, csv.Error) as exc:
        raise ReleaseError(f"cannot read the exported protocols table ({exc}); export it again") from exc
    excluded = {entry["document_number"].strip() for entry in manifest["coverage"]["excluded"]}
    v1_stored = {
        number for number in stored
        if (wahlperiode := site.wahlperiode_of({"dokumentnummer": number})) is not None and wahlperiode >= site.V1_FIRST_WAHLPERIODE
    }
    stale = sorted(v1_stored - catalog.keys(), key=_sitting_order)
    if stale:
        return f"{source} lacks {_sittings(len(stale))} the export holds ({_shown(stale)}){advice}"
    missing = sorted((number for number, has_xml in catalog.items() if has_xml and number not in stored | excluded), key=_sitting_order)
    if missing:
        verb = "is" if len(missing) == 1 else "are"
        return (f"{len(missing)} v1 {'sitting' if len(missing) == 1 else 'sittings'} DIP lists with XML {verb} neither in the export "
                f"nor on its exclusion record ({_shown(missing)}); acquire them, or record why they stay out, and export again")
    return None


#: The exported tables the vote-link review gate reads, with the columns it needs.
_VOTE_LINK_TABLES = {
    "protocols": ("id", "document_number"),
    "agenda_items": ("id", "protocol_id", "item_index", "top_id", "heading", "page_start"),
    "votes": ("id", "protocol_id", "top_link_step"),
    "agenda_item_votes": ("agenda_item_id", "vote_id", "review_note"),
    "vote_link_reviews": ("vote_id", "protocol", "top_id", "top_occurrence", "action", "note", "reviewed_on"),
    "agenda_item_documents": ("agenda_item_id", "document_id", "source", "url"),
    "vote_documents": ("vote_id", "document_id"),
}


def vote_link_review(manifest: dict[str, Any], generation_dir: Path, repo_root: Path, full_commit: str) -> dict[str, Any]:
    """Owner decision 6, amended 2026-11-21 (docs/plans/vote-pr-c.md, section 5):
    every link of a contested vote (two or more TOPs, or decided by a step after
    the plain match) and every link on a printed Drucksache number alone needs a
    reviewed entry with verdict right or a flag, and no
    entry of an exported sitting may have stopped holding (a drop's link absent
    with its record, a flag's link present with its note). The entries are those of
    ``scripts/reviewed_vote_links.json`` at the export's commit, a codebook
    input verify_export has matched; the links are the exported CSV rows.
    Returns ``reviewed_vote_links.gate``'s result (``refusals``, ``contested``,
    ``reviewed``, ``skipped``) and ``entries_file``: False when the commit holds
    no such file (one refusal, zero counts)."""
    relative = "scripts/reviewed_vote_links.json"
    text = build_revision.blob_text(repo_root, full_commit, relative)
    if text is None:
        return {"refusals": [f"the export's commit {full_commit[:12]} holds no {relative}; export from a commit that has it"],
                "contested": 0, "reviewed": 0, "skipped": 0, "entries_file": False}
    try:
        entries = reviewed_vote_links.parse(text, f"{relative} at commit {full_commit[:12]}")
    except reviewed_vote_links.ReviewedVoteLinksError as exc:
        raise ReleaseError(str(exc)) from exc
    names: dict[str, list[str]] = {}
    for entry in manifest.get("files") or []:
        if entry.get("kind") == "table_csv":
            names.setdefault(str(entry["name"]).partition("-")[0], []).append(entry["name"])
    rows: dict[str, list[tuple]] = {}
    for table, columns in _VOTE_LINK_TABLES.items():
        if len(names.get(table, [])) != 1:
            raise ReleaseError(f"the export lists {len(names.get(table, []))} {table} tables, not one; export it again")
        try:
            rows[table] = [tuple(row[column] for column in columns) for row in _csv_rows(generation_dir / names[table][0])]
        except (OSError, EOFError, KeyError, ValueError, csv.Error) as exc:
            raise ReleaseError(f"cannot read the exported {table} table ({exc}); export it again") from exc
    for vote_id, _protocol_id, step in rows["votes"]:
        if step not in vote_links.STEPS:
            raise ReleaseError(f"the exported vote {vote_id} has top_link_step {step!r}, not one of {', '.join(vote_links.STEPS)}; export it again")
    try:
        sittings = reviewed_vote_links.sittings_of_rows(rows["protocols"], rows["agenda_items"], rows["votes"],
                                                        rows["agenda_item_votes"], rows["vote_link_reviews"],
                                                        rows["agenda_item_documents"], rows["vote_documents"])
    except (KeyError, ValueError) as exc:
        raise ReleaseError(f"the exported vote links do not fit their agenda items ({exc}); export it again") from exc
    return {**reviewed_vote_links.gate(entries, sittings), "entries_file": True}


def vote_link_review_text(refusals: list[str]) -> str:
    return (f"{len(refusals)} vote link(s) need a review before release (docs/plans/vote-pr-c.md, section 5: "
            "every link of a contested vote or on a printed Drucksache number alone has a right entry in scripts/reviewed_vote_links.json, and no entry stops holding)")


# Every check scripts/validate_store_gate.py writes into a receipt, in its order, without the verdict all_passed.
GATE_CHECKS = (
    "replay_exit_0",
    "sqlite_integrity_ok",
    "no_foreign_key_violations",
    "no_withheld_rede_counted",
    "every_withheld_rede_has_a_redner_id",
    "no_erased_text",
    "no_erased_beitrag_counted",
    "abweichler_count_matches_members",
    "reviewed_vote_links_hold",
    "no_unlisted_dip_typed_rede",
    "cut_protocols_hold",
    "corrected_end_times_hold",
    "withheld_would_be_matches_reports",
    "replay_keeps_input_grouping_and_pages",
    "half_then_full_groups_like_fresh",
    "fresh_build_lists_the_input_roster",
    "replay_groups_like_fresh",
    "unchanged_replay_exit_0",
    "unchanged_replay_keeps_store",
    "no_broken_local_links",
    "export_matches_store",
    "publication_valid",
    "store_unchanged_since_last_replay",
    "code_unchanged_during_run",
)


def gate_receipt_problem(path: Path | None, manifest: dict[str, Any], full_commit: str) -> str | None:
    """Why the store gate has not passed for this very export, or None. The
    receipt is the one ``validate_store_gate.py --receipt`` wrote: every check
    of ``GATE_CHECKS`` there and true, for the store the export was made from (``source_sha256``), run by the
    code of the commit the release cites. The export checks only the speech rule
    version and the reviewed lists, so a store from before another fix would
    otherwise go out citing a commit that holds the fix."""
    if path is None:
        return ("no store gate receipt is given; run scripts/validate_store_gate.py on a copy of the store, make the export "
                "from that copy at the same commit, and name the receipt with --gate-receipt")
    try:
        receipt = _read_json(path, "store gate receipt")
    except ReleaseError as exc:
        return str(exc)
    checks = receipt.get("checks") if isinstance(receipt, dict) else None
    if not isinstance(checks, dict) or "all_passed" not in checks:
        return f"{path} is not a store gate receipt (scripts/validate_store_gate.py --receipt writes one)"
    problems = []
    absent = [name for name in GATE_CHECKS if name not in checks]
    failed = [name for name, passed in checks.items() if passed is not True]
    if failed:
        problems.append(f"the store gate failed: {', '.join([name for name in failed if name != 'all_passed'] or failed)}")
    elif absent:  # a gate that failed early writes no later checks: the failure above says enough
        problems.append(f"the receipt does not hold every check of the store gate (missing: {', '.join(absent)})")
    store, exported = (value if isinstance(value, str) and value else None for value in (receipt.get("store_sha256"), manifest.get("source_sha256")))
    if store is None or store != exported:
        problems.append(f"the store gate checked the store {store[:12] if store else 'none'}, the export was made from "
                        f"{exported[:12] if exported else 'none'}; make the export from the copy the gate checked")
    commit = str(receipt.get("commit"))
    if commit != full_commit:
        shown = commit[:12] if re.fullmatch(r"[0-9a-f]{40}", commit) else commit
        problems.append(f"the store gate ran at commit {shown}, the export cites {full_commit[:12]}; run both from one clean commit")
    return f"{'; '.join(problems)} ({path})" if problems else None


def withheld_cap_problem(changes: dict[str, Any], confirmed: list[str]) -> str | None:
    """D9 (ADR 0005), D10 (ADR 0007): why a release over ``WITHHELD_CAP``
    withheld units may not go out, or None. Counted, once per Sitzung and key,
    are the units ``release_changes.capped_units`` names (owner, 2026-11-29). A
    pile-up is parser drift until the owner has checked each one and names it
    (``WP/NR:REDE_ID``); the initial release has no previous one to drift from.
    The refusal names three groups, each key once, by what the owner checks:
    a withheld or erased unit (read a withheld Rede's text; an erased one has
    none, so its case in the register); a key no longer listed as erased but
    now withheld as a Rede for another reason, whose text ships in
    withheld_units (check that the erase entry was withdrawn on purpose, then
    read it); and a key no longer listed as erased under this key, which was
    renumbered (the unit stays erased under its new key), whose sitting left
    the export (nothing of it ships), or whose erase entry was withdrawn (its
    text ships again). A key that moved to the other list as erased is listed
    as erased (``release_changes.listed_as_erased``)."""
    capped = release_changes.capped_units(changes)
    if changes["initial_release"] or len(capped) <= release_changes.WITHHELD_CAP:
        return None
    erased = release_changes.ERASED
    unlisted = {release_changes._withheld_key(unit) for unit in
                [*(unit for unit in changes.get("withheld_reden_released") or [] if unit["reason"] == erased),
                 *(changes.get("withheld_beitraege_released") or []),
                 *(unit for unit in changes.get("withheld_reason_changed") or [] if unit["previous_reason"] == erased)]}
    unlisted -= release_changes.listed_as_erased(changes)
    now_withheld = {release_changes._withheld_key(unit) for unit in
                    [*changes["withheld_reden_added"], *(changes.get("withheld_reason_changed") or [])]
                    if unit["reason"] != erased}
    named = {value.replace(":", " ", 1).strip() for value in confirmed}
    missing = capped.keys() - named
    if not missing:
        return None
    groups = [
        f"{heading}: " + ", ".join(sorted(f"{capped[key]['document_number']}:{capped[key]['rede_id']}" for key in keys))
        for heading, keys in (
            ("Withheld or erased (read a withheld Rede's text in withheld_units; an erased unit has no text, "
             "so check its case in the register)", missing - unlisted),
            ("No longer listed as erased, now withheld for another reason (check that its erase entry was withdrawn "
             "on purpose, then read its text in withheld_units, where it ships)", missing & unlisted & now_withheld),
            ("No longer listed as erased under this key (if scripts/reviewed_units.json now names the unit under a "
             "new key, the key was renumbered and the unit stays erased under the new one; if the entry is still "
             "there under this key, its sitting left the export and nothing of it ships; in both cases confirm it. "
             "If the entry is gone, check that it was withdrawn on purpose: its text ships again)",
             (missing & unlisted) - now_withheld))
        if keys]
    return (f"this release adds, changes or releases {len(capped)} withheld units, more than {release_changes.WITHHELD_CAP} "
            "(ADR 0005, ADR 0007): check each, then confirm each with --confirm-withheld. " + ". ".join(groups))


def local_versions(repo_root: Path, run: Callable[..., Any]) -> set[str]:
    """Versions of the data-* tags this clone knows (a clone that has not fetched misses remote ones: ``origin_versions``)."""
    result = run(["git", "tag", "--list", f"{release_version.TAG_PREFIX}*"], cwd=repo_root, env=build_revision.clean_env(), capture_output=True, text=True)
    if result.returncode != 0:
        raise ReleaseError(f"git tag --list failed: {result.stderr.strip()}")
    return {version for tag in result.stdout.split() if (version := release_version.version_of(tag))}


def github_repository(url: str) -> str | None:
    """owner/name of a https://github.com/<owner>/<name> URL (a trailing .git
    dropped), or None for any other URL."""
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?", url)
    if match is None or {match[1], match[2]} & {".", ".."}:
        return None
    return f"{match[1]}/{match[2]}"


# The remote URL forms that name a github.com repository, matched literally: no
# percent-encoding, query or fragment, so no URL that git resolves to another host
# can match. https may carry plain credentials (user or user:token).
_GITHUB_REMOTE = re.compile(
    r"(?:https://(?:[A-Za-z0-9._~-]+(?::[A-Za-z0-9._~-]+)?@)?github\.com/"
    r"|git@github\.com:"
    r"|ssh://git@github\.com/)"
    r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?",
    re.IGNORECASE | re.ASCII,  # ASCII case folding only: gıthub.com is another host
)


def remote_github_repository(url: str) -> str | None:
    """owner/name of a git remote URL on github.com (https with plain credentials,
    git@github.com:… or ssh://git@github.com/…, a trailing .git dropped), or None."""
    match = _GITHUB_REMOTE.fullmatch(url.strip())
    # One .git is dropped, by the pattern; owner/name go out as matched.
    if match is None or {match[1], match[2]} & {".", ".."}:
        return None
    return f"{match[1]}/{match[2]}"


def _url_host(url: str) -> str:
    """The host of a remote URL for a message, without its credentials or path."""
    try:
        host = urllib.parse.urlsplit(url).hostname if "://" in url else None
    except ValueError:
        host = None
    return host or "a URL that names no GitHub repository"


def origin_problem(repo_root: Path, run: Callable[..., Any], repository: str) -> str | None:
    """Why origin is not the repository the release goes to, or None. The tag
    checks ask origin, so origin must be that repository (owner/name)."""
    result = run(["git", "remote", "get-url", "origin"], cwd=repo_root, env=build_revision.clean_env(), capture_output=True, text=True)
    if result.returncode != 0:
        return f"cannot read origin's URL (git remote get-url origin failed: {result.stderr.strip() or 'no message'})"
    url = result.stdout.strip()
    named = remote_github_repository(url)
    if named is None or named.lower() != repository.lower():
        # Never echo the URL: an https origin may carry a token (user:token@host).
        shown = f"github.com/{named}" if named else _url_host(url)
        return (f"origin ({shown}) is not {repository}, the repository CITATION.cff names and the release goes to; "
                "the tag checks ask origin, so run from a clone whose origin is that repository")
    return None


def release_repository(repo_root: Path, full_commit: str) -> str:
    """The repository a release DATA.md cites (CITATION.cff's repository-code at
    the export's commit), as owner/name: the release goes there (gh --repo
    github.com/<owner>/<name>), not to whatever GH_REPO, GH_HOST or gh's default names."""
    relative = data_manifest.CODEBOOK_INPUT_FILES["citation"]
    try:
        url = data_export.citation_repository_url(build_revision.blob_text(repo_root, full_commit, relative) or "")
    except RuntimeError as exc:
        raise ReleaseError(str(exc)) from exc
    repository = github_repository(url)
    if repository is None:
        raise ReleaseError(f"the repository-code {url} of {relative} at commit {full_commit[:12]} is not a GitHub repository (https://github.com/<owner>/<name>); gh cannot publish the release there")
    return repository


def _run_tool(
    run: Callable[..., Any], repo_root: Path, argv: list[str], *, label: str, timeout: int, env: dict[str, str] | None = None,
    start_new_session: bool = False,
) -> tuple[Any, str | None]:
    """Run ``argv`` and return (its result, or None if it did not finish; why
    it failed, or None). Every failure reads ``<label> failed: <stderr>``,
    ``could not run: <message>`` or ``did not answer within N s``; each caller
    wraps it in its own refusal. Output that is not UTF-8 is read with
    replacement characters, so the tool's message survives instead of a
    traceback (TODOS (ad), (ai))."""
    extra: dict[str, Any] = {} if env is None else {"env": env}
    if start_new_session:
        extra["start_new_session"] = True
    try:
        result = run(argv, cwd=repo_root, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, **extra)
    except subprocess.TimeoutExpired:
        return None, f"{label} did not answer within {timeout} s"
    except OSError as exc:
        return None, f"{label} could not run: {str(exc) or 'no message'}"
    if result.returncode != 0:
        return result, f"{label} failed: {(result.stderr or '').strip() or 'no message'}"
    return result, None


def _gh(run: Callable[..., Any], repo_root: Path, args: list[str], *, timeout: int) -> tuple[Any, str | None]:
    """``_run_tool`` for ``gh *args``, labelled ``gh <sub> <command>``."""
    return _run_tool(run, repo_root, ["gh", *args], label=shlex.join(["gh", *args[:2]]), timeout=timeout)


def _git_ls_remote(run: Callable[..., Any], repo_root: Path, args: list[str]) -> tuple[Any, str | None]:
    """``_run_tool`` for ``git ls-remote *args`` against origin, with GIT_TIMEOUT.
    It runs without the caller's GIT_* variables, with GIT_TERMINAL_PROMPT=0 and
    in a session of its own (no controlling terminal), so neither git nor ssh
    can wait at a credential prompt until the timeout (TODOS (ao))."""
    result, failure = _run_tool(run, repo_root, ["git", "ls-remote", *args], label="git ls-remote", timeout=GIT_TIMEOUT,
                                env={**build_revision.clean_env(), "GIT_TERMINAL_PROMPT": "0"}, start_new_session=True)
    if failure and result is not None and any(marker in (result.stderr or "").lower() for marker in AUTH_FAILURE_MARKERS):
        failure += (" (if that is an authentication failure: git ls-remote runs without a terminal, so an ssh key needs "
                    "ssh-agent and https a credential helper)")
    return result, failure


def _orphan_tag_advice(tag: str, repository: str) -> str:
    """How to remove a data-* tag that origin holds without a published release,
    or a draft release (a failed gh release create can leave either). gh says
    "release not found" for a release deleted on purpose without --cleanup-tag
    too, so the owner checks first what the tag belongs to (TODOS (ah), (am))."""
    repo = f"--repo github.com/{repository}"
    return (f"check first with gh release view {tag} {repo} what the tag belongs to: a release deleted on purpose "
            "without --cleanup-tag leaves its tag too, and that tag still marks it. If a failed run left it, delete it "
            f"(gh release delete {tag} --cleanup-tag {repo} removes a draft release with its tag; with no release, "
            f"git push origin :refs/tags/{tag}; and git tag -d {tag} if a fetch brought it here) and run again")


def _origin_tag_refusal(tag: str, repository: str, full_commit: str) -> str:
    """The refusal for a tag origin holds without a published release, where
    gh release create would attach to it."""
    advice = _orphan_tag_advice(tag, repository)
    return (f"tag {tag} already exists on origin but has no published release: gh release create attaches to it and ignores "
            f"--target {full_commit}. {advice[:1].upper() + advice[1:]}; otherwise build a new version (--next-version)")


def _draft_advice(tag: str, repository: str) -> str:
    """How to clear a draft data-* release. Never publish it by hand: a draft a
    timed-out create left may lack assets, a hand-made one passed none of this
    script's checks, and a published release is immutable (TODOS (au), (av))."""
    repo = f"--repo github.com/{repository}"
    return (f"check it with gh release view {tag} {repo}: a gh release create that timed out leaves a draft that may lack "
            "assets, and this script makes no other draft, so one made by hand has passed none of its checks. Delete it "
            f"(gh release delete {tag} --cleanup-tag {repo} removes the draft, and its tag if one was pushed; if gh then "
            f"says the tag does not exist, the draft is still gone; and git tag -d {tag} if a fetch brought that tag here) "
            "and run this script again")


def remote_versions(repo_root: Path, run: Callable[..., Any], repository: str) -> set[str]:
    """The versions of the data-* releases gh lists as published. A draft data-*
    release refuses: a gh release create that timed out leaves one, and read
    as published it would be the latest release (TODOS (ah))."""
    limit = RELEASE_LIST_LIMIT
    while True:
        result, failure = _gh(run, repo_root, ["release", "list", "--json", "tagName,isDraft", "--limit", str(limit), "--repo", f"github.com/{repository}"],
                              timeout=GH_TIMEOUT)
        if failure:
            raise ReleaseError(f"cannot ask gh for existing releases ({failure}); not publishing blind")
        try:
            entries = [(entry["tagName"], entry["isDraft"]) for entry in json.loads(result.stdout)]
            if any(not isinstance(draft, bool) for _, draft in entries):
                raise TypeError("isDraft is not true or false")
            if any(not isinstance(tag, str) for tag, _ in entries):
                raise TypeError("tagName is not a string")
        except (ValueError, KeyError, TypeError) as exc:
            raise ReleaseError(f"gh release list returned something unreadable: {exc}") from exc
        # gh stops at --limit, newest first, and code releases count too: a full answer may have cut off the
        # oldest data release, so ask again for more until the answer is shorter than the limit (TODOS (ax)).
        if len(entries) < limit:
            break
        limit *= 2
    for tag, draft in entries:
        if draft and release_version.version_of(tag):
            raise ReleaseError(
                f"release {tag} on github.com/{repository} is a draft, not a published release; {_draft_advice(tag, repository)}"
            )
    return {version for tag, _ in entries if (version := release_version.version_of(tag))}


def origin_versions(repo_root: Path, run: Callable[..., Any]) -> set[str]:
    """Versions of the data-* tags origin holds (owner decision 2026-11-17: the
    latest release a --previous-manifest must be is origin's, not this clone's)."""
    prefix = "refs/tags/"
    result, failure = _git_ls_remote(run, repo_root, ["--tags", "origin", f"{prefix}{release_version.TAG_PREFIX}*"])
    if failure:
        raise ReleaseError(f"cannot ask origin for its release tags ({failure}); they say which versions are taken and which release is the latest")
    refs = (line.rpartition("\t")[2].removesuffix("^{}") for line in result.stdout.splitlines())
    return {version for ref in refs if ref.startswith(prefix) and (version := release_version.version_of(ref[len(prefix):]))}


def published_manifest_problem(repo_root: Path, run: Callable[..., Any], repository: str, version: str, raw: bytes, shown: Path) -> str | None:
    """Why the --previous-manifest bytes ``raw`` cannot be compared with the
    datenstand.json release ``version`` published, or None once they match.
    Raises ReleaseError when they differ, in a dry run too: the changelog, the
    withheld cap and the release directory would be built from the wrong file
    (a local copy with the right tag that leaves out a withheld or erased unit
    lowers the cap's count). Compared byte for byte (sha256) with the release
    asset; a download that fails is never read as a match."""
    tag = release_version.tag_for(version)
    with tempfile.TemporaryDirectory() as tmp:
        # --dir, not --output -: gh filters escape sequences on stdout, and
        # json.dumps(ensure_ascii=False) leaves C1 controls such as U+009B raw.
        result, failure = _gh(
            run, repo_root, ["release", "download", tag, "--pattern", "datenstand.json", "--dir", tmp, "--repo", f"github.com/{repository}"],
            timeout=GH_TIMEOUT,
        )
        asset = Path(tmp) / "datenstand.json"
        if failure is None and not asset.is_file():
            failure = "gh release download exited 0 but wrote no datenstand.json"
        if failure is not None:
            # gh's wording, not an API: the match only chooses the advice, and
            # every failure refuses alike (TODOS (ac)). The tag is origin's
            # latest; a failed gh release create can push one without a release.
            orphan = (f"; tag {tag} is on origin but has no release on github.com/{repository}; {_orphan_tag_advice(tag, repository)}"
                      if result is not None and "release not found" in (result.stderr or "") else "")
            return (
                f"cannot fetch the datenstand.json published with release {tag} from github.com/{repository} "
                f"({failure}); the changelog and the withheld cap count against it, "
                f"so the --previous-manifest cannot be checked{orphan}"
            )
        published = data_manifest.hash_file(asset)
    local = hashlib.sha256(raw).hexdigest()
    if local == published:
        return None
    # --output with a name of its own and --clobber: a datenstand.json often
    # lies where the operator runs this, and gh refuses to overwrite a file.
    fetch = shlex.join([
        "gh", "release", "download", tag, "--pattern", "datenstand.json", "--output", f"{tag}-datenstand.json", "--clobber",
        "--repo", f"github.com/{repository}",
    ])
    raise ReleaseError(
        f"the previous manifest {shown} (sha256 {local[:12]}) is not the datenstand.json published with release {tag} "
        f"(sha256 {published[:12]}); download it ({fetch}) and give that file as --previous-manifest"
    )


def remote_tag_exists(repo_root: Path, run: Callable[..., Any], tag: str) -> bool:
    """Whether origin holds refs/tags/<tag>. gh release create attaches to an
    existing tag and ignores --target, so a tag a failed run left must not be reused."""
    ref = f"refs/tags/{tag}"
    result, failure = _git_ls_remote(run, repo_root, ["--tags", "origin", ref])
    if failure:
        raise ReleaseError(f"cannot ask origin for tag {tag} ({failure}); not publishing blind")
    return any(line.rpartition("\t")[2] in (ref, ref + "^{}") for line in result.stdout.splitlines())


def verify_export(exports_dir: Path, repo_root: Path) -> tuple[dict[str, Any], str, str, str]:
    """The manifest, the release version, the full commit of an export that may
    be released, and the sha256 of the datenstand.json bytes that were checked."""
    site = _site()
    export = data_manifest.open_export(exports_dir)
    manifest = export.manifest
    version = manifest.get("tag")
    if not release_version.is_version(version):
        raise ReleaseError(
            f"the export's tag {version!r} is not a release version; build the export with --data-tag <version> "
            "(scripts/publish_release.sh --next-version prints it)"
        )
    commit = manifest.get("commit")
    if not build_revision.is_release_revision(commit):
        raise ReleaseError(f"release {version} needs a clean, known build revision (the export cites {commit or 'none'}); rebuild from a clean commit")
    full = build_revision.full_commit(repo_root, commit)
    if full is None:
        raise ReleaseError(f"the export's commit {commit} is not a commit of this repository")
    if not manifest.get("stammdaten"):
        raise ReleaseError(f"release {version} needs the MdB-Stammdaten (the manifest's stammdaten is null): rebuild the store with them, then export again")
    inputs = manifest.get("codebook_inputs")
    if not isinstance(inputs, dict) or set(inputs) != set(data_manifest.CODEBOOK_INPUT_FILES.values()):
        raise ReleaseError("the manifest does not name the authored codebook inputs")
    for relative, digest in sorted(inputs.items()):
        if build_revision.blob_sha256(repo_root, full, relative) != digest:
            raise ReleaseError(f"the authored input {relative} of the export differs from commit {commit}; rebuild from that commit")
    # validate_manifest admits exactly one licence file; it must be the bytes
    # the commit holds (hashed as a codebook input), and the manifest's licence
    # string must be that blob's short string.
    (licence,) = [entry for entry in manifest["files"] if entry["kind"] == "license"]
    license_file = data_manifest.CODEBOOK_INPUT_FILES["license"]
    if licence["sha256"] != inputs.get(license_file):
        raise ReleaseError(f"the export's {licence['name']} is not the {license_file} of commit {commit}; rebuild the export")
    try:
        short = site.license_short_string(build_revision.blob_text(repo_root, full, license_file) or "", f"{license_file} at commit {commit}")
    except RuntimeError as exc:
        raise ReleaseError(str(exc)) from exc
    if manifest.get("license") != short:
        raise ReleaseError(
            f"the export's licence string {manifest.get('license')!r} is not the short string of {license_file} at commit {commit}; "
            "rebuild the export without --data-license and without $OPEN_PARLAMENT_DATA_LICENSE"
        )
    problems = export.file_problems()
    if problems:
        raise ReleaseError(f"{export.folder} does not match the manifest: {', '.join(map(str, problems))}")
    return manifest, version, full, export.manifest_sha256


def _copy(source: Path, target: Path) -> None:
    """A file of its own, readable for others: a hard link would let a later
    write into the export change a release, and ``copyfile`` follows a link."""
    shutil.copyfile(source, target)
    target.chmod(0o644)


#: The files a release holds beside those of the export's manifest.
RELEASE_FILES = ("datenstand.json", "changes.json", "CHANGES.md", "SHA256SUMS")


def shared_name_problem(manifest: dict[str, Any]) -> str | None:
    """Why the files of a release cannot lie in one folder, or None. GitHub
    serves them without folders, and a reader's file system may not tell
    ``CHANGES.md`` from ``changes.md``."""
    seen: dict[str, str] = {}
    for name in (*RELEASE_FILES, *(entry["name"] for entry in manifest["files"])):
        if other := seen.get(name.casefold()):
            return f"two files of this release have the name {name}" + (f" ({other})" if other != name else "") + "; a release holds its files in one folder"
        seen[name.casefold()] = name
    return None


def _write_checksums(directory: Path) -> None:
    """One line per file, by the name GitHub serves it under, so that
    ``shasum -a 256 -c SHA256SUMS`` holds where a reader downloaded them."""
    lines = [f"{data_manifest.hash_file(path)}  {path.name}" for path in sorted(directory.iterdir(), key=lambda path: path.name)]
    (directory / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


def staging_problem(staging: Path, manifest: dict[str, Any], manifest_sha256: str) -> str | None:
    """Why the staged copy is not the export verify_export checked, or None.
    The export may be replaced between the check and the copy (release item 5)."""
    changed = []
    if data_manifest.hash_file(staging / "datenstand.json") != manifest_sha256:
        changed.append("datenstand.json")
    changed += [problem.name for problem in data_manifest.file_problems(staging, manifest["files"]) if problem.name != "datenstand.json"]
    if not changed:
        return None
    return f"the export's {', '.join(changed)} changed after it was verified; let a running export finish, then export it again"


def denied_text_problem(directory: Path, manifest: dict[str, Any]) -> str | None:
    """Why a text of the release in ``directory`` may not be published, or None:
    the rules the site's pages pass (``publication_state.DENYLIST``), on every
    file a person reads. The tables and the database are data, not text."""
    names = ["CHANGES.md", "changes.json", "datenstand.json"]
    names += [entry["name"] for entry in manifest["files"] if entry["kind"] in ("codebook", "guide", "license")]
    # Never the line itself: the message may land in a public log.
    findings = [f"{name}:{line}: {rule}" for name in names if (directory / name).is_file()
                for line, rule in publication_state.denied_lines((directory / name).read_text(encoding="utf-8"))]
    if not findings:
        return None
    return f"the texts of this release hold what may not be published ({', '.join(findings)}); correct the source and build again"


def _file_digests(directory: Path) -> dict[str, str]:
    """Every entry below ``directory``, folders too: gh is handed all of them."""
    return {
        path.relative_to(directory).as_posix(): (data_manifest.hash_file(path) if path.is_file() and not path.is_symlink() else "not a regular file")
        for path in directory.rglob("*")
    }


def directory_difference(existing: Path, built: Path) -> str | None:
    """How an existing release directory differs from the one just built, or None."""
    have, want = _file_digests(existing), _file_digests(built)
    problems = [f"extra {name}" for name in sorted(have.keys() - want.keys())]
    problems += [f"missing {name}" for name in sorted(want.keys() - have.keys())]
    problems += [f"different {name}" for name in sorted(have.keys() & want.keys()) if have[name] != want[name]]
    if not problems:
        return None
    return ", ".join(problems[:6]) + (f", and {len(problems) - 6} more" if len(problems) > 6 else "")


def build_release_directory(
    *, exports_dir: Path, manifest: dict[str, Any], manifest_sha256: str, version: str, changes: dict[str, Any], guide: list[str], output_dir: Path
) -> tuple[Path, bool]:
    """The release directory, all files side by side as GitHub serves them, and
    whether it already existed. An existing one is
    reused only when its files are exactly the ones this run builds (a dry run
    of the same release on the same day, or a publish whose gh call failed)."""
    problem = shared_name_problem(manifest)
    if problem:
        raise ReleaseError(problem)
    release_dir = output_dir / release_version.tag_for(version)
    output_dir.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=output_dir, prefix=".building-"))
    try:
        _copy(exports_dir / "datenstand.json", staging / "datenstand.json")
        for entry in manifest["files"]:
            _copy(exports_dir / manifest["generation"] / entry["name"], staging / entry["name"])
        # The withheld lists again, on the copy: the export may have held other rows when run_release compared them.
        problem = staging_problem(staging, manifest, manifest_sha256) or withheld_export_problem(manifest, staging)
        if problem:
            raise ReleaseError(problem)
        (staging / "changes.json").write_text(json.dumps(changes, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        (staging / "CHANGES.md").write_text(release_changes.render_markdown(changes, guide), encoding="utf-8")
        problem = denied_text_problem(staging, manifest)
        if problem:
            raise ReleaseError(problem)
        _write_checksums(staging)
        staging.chmod(0o755)  # mkdtemp makes it 0700, which nobody else could read
        if release_dir.exists() or release_dir.is_symlink():
            difference = directory_difference(release_dir, staging) if release_dir.is_dir() and not release_dir.is_symlink() else "not a directory"
            if difference:
                raise ReleaseError(
                    f"{release_dir} already exists and differs from this release ({difference}); a release directory "
                    "is never overwritten: remove it or use a fresh --output-dir"
                )
            shutil.rmtree(staging)
            return release_dir, True
        staging.rename(release_dir)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return release_dir, False


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build an immutable, versioned data release from an existing export (dry run by default).")
    parser.add_argument("--next-version", action="store_true", help="Print the version for a release made today, after the tags of this clone and of origin, and exit; build the export with --data-tag <version>.")
    parser.add_argument("--exports-dir", type=Path, help="The export to release: the directory holding datenstand.json and the g-<hash> generation.")
    parser.add_argument("--output-dir", type=Path, help="Where the release directory data-<version>/ is written (never overwritten).")
    parser.add_argument("--initial", action="store_true", help="This is the first data release.")
    parser.add_argument("--previous-manifest", type=Path, help="datenstand.json of the previous release (for the changelog).")
    parser.add_argument("--changes", type=Path, help="Authored changes file (docs/data-changelog.md); required for every release but the first.")
    parser.add_argument(
        "--confirm-withheld", action="append", default=[], metavar="WP/NR:REDE_ID",
        help=f"Confirm one capped unit (repeatable, e.g. 18/1:ID1800100100) after checking it: a newly withheld unit, a "
             f"change to or from erased, or an erased unit added or released. A release with more than "
             f"{release_changes.WITHHELD_CAP} is refused unless every one of them is confirmed (ADR 0005, ADR 0007).",
    )
    parser.add_argument(
        "--catalog", type=Path,
        help="The DIP catalog the build wrote (default: plenarprotokoll-catalog.json next to --exports-dir); --publish refuses "
             "while a v1 sitting it lists with XML is neither in the export nor on its exclusion record, and asks DIP again for "
             "sittings added since (needs DIP_API_KEY).",
    )
    parser.add_argument(
        "--gate-receipt", type=Path,
        help="The receipt scripts/validate_store_gate.py wrote for the store this export was made from. --publish refuses without one, "
             "or when a check failed or it names another store or another commit than the export.",
    )
    parser.add_argument("--publish", action="store_true", help="Create the release through gh. Refuses an export without a licence string (ADR 0003).")
    return parser.parse_args(argv)


def _would_refuse(
    out: Callable[[str], None], waiting: list[str], unreleased: str | None, unreviewed: dict[str, Any], ungated: str | None, unasked: str | None, fetched_at: Any,
) -> None:
    """The dry run's notes of what --publish would refuse on, and from when
    (``fetched_at``) the sitting list is that it judged by."""
    out(f"sitting list: as DIP gave it to the last online build (fetched {fetched_at or 'at an unknown time'}); --publish asks DIP again "
        "(needs DIP_API_KEY) and refuses a sitting added since.")
    if unasked:
        out(f"--publish would refuse: {unasked}.")
    if waiting:
        out(f"--publish would refuse: {awaiting_text(waiting)}.")
    if unreleased:
        out(f"--publish would refuse: {unreleased}.")
    if unreviewed["entries_file"]:
        out(f"vote links: {unreviewed['reviewed']} reviewed entries checked, {unreviewed['skipped']} skipped (their sitting is not in the export)")
    if unreviewed["refusals"]:
        out(f"--publish would refuse: {vote_link_review_text(unreviewed['refusals'])}:")
        for refusal in unreviewed["refusals"]:
            out(f"  {refusal}")
    if ungated:
        out(f"--publish would refuse: {ungated}.")


def _step_to_publish(out: Callable[[str], None], typed: list[str], *, pending: bool, keeps_directory: bool) -> None:
    """The dry run's last lines: this script with the arguments ``typed`` and
    --publish, the one way to publish that runs every check. It names the Python
    of this run, since the wrapper's own default (python3) may be one the script
    refuses. A kept release directory holds today's date and this export, so
    --publish on a later day, or after a settled refusal rebuilt the export,
    would refuse to reuse it."""
    settle = 'settle every "--publish would refuse" line above, then ' if pending else ""
    later = " (today, with the export unchanged; otherwise remove the release directory first or use a fresh --output-dir)" if keeps_directory else ""
    wrapper = Path(__file__).resolve().parent / "publish_release.sh"
    out(f"to publish, {settle}run this{later}:")
    out(f"PYTHON={shlex.quote(sys.executable)} {shlex.join([str(wrapper), *typed, '--publish'])}")


def run_release(
    args: argparse.Namespace, *, typed: list[str], repo_root: Path, run: Callable[..., Any], out: Callable[[str], None], today: date,
    ask_dip: Callable[[int], list[Any]],
) -> None:
    if not (args.exports_dir and args.output_dir):
        raise ReleaseError("--exports-dir and --output-dir are required")
    if args.initial == bool(args.previous_manifest):
        raise ReleaseError("say which release this is: --initial (the first) or --previous-manifest <datenstand.json> (not both)")
    # gh runs with cwd=repo_root and reads "path#label" as an asset label, so
    # every path it is given must be absolute and free of "#".
    args.exports_dir, args.output_dir = args.exports_dir.resolve(), args.output_dir.resolve()
    if "#" in str(args.output_dir):
        raise ReleaseError(f"--output-dir {args.output_dir} contains '#', which gh reads as an asset label separator; choose another directory")
    manifest, version, full_commit, manifest_sha256 = verify_export(args.exports_dir, repo_root)
    problem = withheld_export_problem(manifest, args.exports_dir / manifest["generation"])
    if problem:
        raise ReleaseError(problem)
    # D6 (owner, 2026-11-14): the bar holds for every published release, the
    # first one included; a dry run still builds the directory to rehearse it.
    waiting = awaiting_exclusions(manifest)
    if args.publish and waiting:
        raise ReleaseError(f"--publish refused: {awaiting_text(waiting)}. Acquire or reclassify them first.")
    # Owner decision 6 (docs/plans/t4-acquire.md): the bar also counts a v1
    # sitting that is neither stored nor excluded, which a run DIP stopped
    # partway leaves behind; a dry run still rehearses.
    catalog_path = (args.catalog or args.exports_dir.parent / _site().facts.CATALOG_FILENAME).resolve()
    catalog = saved_catalog(catalog_path)
    listed = v1_sittings(catalog["protocols"])
    unreleased = unreleased_sittings_problem(
        manifest, args.exports_dir / manifest["generation"], listed,
        source=f"the catalog {catalog_path}",
        advice=", so it is older than the export and cannot show which sittings are missing; refresh it with an online build")
    if args.publish and unreleased:
        raise ReleaseError(f"--publish refused: {unreleased}")
    unreviewed = vote_link_review(manifest, args.exports_dir / manifest["generation"], repo_root, full_commit)
    if args.publish and unreviewed["refusals"]:
        refusals = unreviewed["refusals"]
        shown = "; ".join(refusals[:12]) + ("; …" if len(refusals) > 12 else "")
        raise ReleaseError(f"--publish refused: {vote_link_review_text(refusals)}: {shown}")
    ungated = gate_receipt_problem(args.gate_receipt, manifest, full_commit)
    if args.publish and ungated:
        raise ReleaseError(f"--publish refused: {ungated}")
    if args.publish:
        # The saved catalog is as old as the store, so it cannot show a sitting
        # DIP added since: only DIP can. Last of the local checks, as it costs requests.
        newest = max((int(number.partition("/")[0]) for number in listed), default=_site().V1_FIRST_WAHLPERIODE)
        unreleased = unreleased_sittings_problem(
            manifest, args.exports_dir / manifest["generation"], v1_sittings(ask_dip(newest)),
            source="DIP's current list", advice="; check them on dip.bundestag.de before releasing them")
        if unreleased:
            raise ReleaseError(f"--publish refused: {unreleased}")
    tag = release_version.tag_for(version)
    repository = release_repository(repo_root, full_commit)
    problem = origin_problem(repo_root, run, repository)
    unasked = None  # why the dry run of a first release could not ask origin; every other run refuses
    if args.publish or args.previous_manifest:
        if problem:
            raise ReleaseError(problem)
    else:
        try:
            earlier = set() if problem else origin_versions(repo_root, run)
        except ReleaseError as exc:
            problem, earlier = str(exc), set()
        unasked = problem
        if earlier:
            held = ", ".join(release_version.tag_for(version) for version in sorted(earlier, key=release_version.version_key))
            raise ReleaseError(f"--initial, but origin holds the data tags {held}: if one is a published release, give --previous-manifest instead; "
                               f"a failed run can leave a tag without a release (gh release view <tag> --repo github.com/{repository} tells)")
    released = remote_versions(repo_root, run, repository) if args.publish else set()
    local = local_versions(repo_root, run)
    known = local | released
    if args.publish and version in local and version not in released:
        # Still refused (a release never takes a tag name this clone uses), but
        # with the advice for what the tag is: a fetched orphan or a local-only
        # tag, not a published release (TODOS (an)).
        if remote_tag_exists(repo_root, run, tag):
            raise ReleaseError(_origin_tag_refusal(tag, repository, full_commit))
        raise ReleaseError(
            f"tag {tag} is in this clone but not on origin, and github.com/{repository} has no published release for it; "
            "a release never takes a tag name this clone already uses. If you deleted the tag on origin "
            f"(git push origin :refs/tags/{tag}) but not here, or nothing else should mark it, delete it (git tag -d {tag}; "
            f"check first with git show {tag}) and run again; otherwise build a new version (--next-version)"
        )
    if version in known and version not in released:
        raise ReleaseError(
            f"release {tag} already exists as a tag in this clone; a dry run does not ask gh for its releases, so it cannot "
            "tell a published release from a tag a failed run or a fetch left: --publish asks origin and gh and names the "
            "fix; if the release is published, build a new version (--next-version)"
        )
    if version in known:
        raise ReleaseError(f"release {tag} already exists; releases are immutable, build a new version (--next-version)")
    # Origin's tags count for "older than the latest" and the previous manifest,
    # not for "already exists": a tag without a release gets remote_tag_exists'
    # message, which names how to delete it.
    on_origin = origin_versions(repo_root, run) if args.previous_manifest else set()
    newest = max(known | on_origin, key=release_version.version_key) if known | on_origin else None
    # The latest release a --previous-manifest must be: origin's tags, and under
    # --publish also gh's releases (gh publishes to CITATION.cff's repository,
    # which may differ from origin); never a local tag (owner decision 2026-11-17).
    published = on_origin | released
    searched = "origin's tags and gh's releases" if args.publish else "origin's tags"
    if newest and release_version.version_key(version) < release_version.version_key(newest):
        # A stale export would go out after a newer release, its changelog
        # computed backwards from that newer release's manifest.
        raise ReleaseError(f"release {version} is older than the latest known release {newest}; export again with a newer --data-tag (--next-version)")
    if args.initial and known:
        raise ReleaseError(f"--initial, but data releases already exist ({', '.join(sorted(known, key=release_version.version_key))}); give --previous-manifest instead")
    if args.publish and remote_tag_exists(repo_root, run, tag):
        raise ReleaseError(_origin_tag_refusal(tag, repository, full_commit))
    previous = None
    published_problem = None
    if args.previous_manifest:
        # JSON null too: read as None it would label this release the first one.
        # Read once: the bytes compared with the release asset are the ones parsed.
        previous, previous_raw = _read_json_bytes(args.previous_manifest, "previous manifest")
        problem = previous_manifest_problem(previous)
        if problem:
            raise ReleaseError(f"the previous manifest {args.previous_manifest} {problem}")
        # An older release's manifest gives false deltas and can hide a schema
        # change from the authored schema_changes guard (release item 4). A clone
        # that has not fetched, or holds a tag it never pushed, must not decide it.
        if not published:
            raise ReleaseError(f"--previous-manifest, but no data release is published ({searched}, git ls-remote --tags origin); give --initial for the first release")
        latest = max(published, key=release_version.version_key)
        if previous.get("tag") != latest:
            raise ReleaseError(
                f"the previous manifest {args.previous_manifest} is release {previous.get('tag')}, but the latest release ({searched}) is {latest}; "
                f"give the datenstand.json of {latest}"
            )
        published_problem = published_manifest_problem(repo_root, run, repository, latest, previous_raw, args.previous_manifest)
        if published_problem and args.publish:
            raise ReleaseError(published_problem)
        if published_problem:
            # Now, not with the other dry-run notes: a later refusal (the
            # withheld cap reads this unchecked file) must not hide it.
            out(f"--publish would refuse: {published_problem}.")
    authored = release_changes.load_authored(args.changes) if args.changes else None
    changes = release_changes.assemble(version=version, released=today, manifest=manifest, previous_manifest=previous, authored=authored)
    problem = withheld_cap_problem(changes, args.confirm_withheld)
    if problem:
        raise ReleaseError(problem)
    guide = release_changes.file_guide(manifest["files"], f"{data_manifest.citation(manifest)}, https://github.com/{repository}/releases/tag/{tag}")
    header = [
        f"version: {version}",
        f"tag: {tag}",
        f"export format: {manifest['export_format']}" + (" (schema change, see CHANGES.md)" if changes["schema_changed"] else ""),
        f"commit: {full_commit}",
    ]
    if not ungated:
        header.append(f"store gate: passed for this export's store ({manifest['source_sha256'][:12]}) and commit ({args.gate_receipt})")
    if published_problem:
        # Only a dry run gets here (--publish refused above). A directory built
        # from the unchecked file would block the corrected --publish in the
        # same --output-dir (its reuse check), so none is kept (TODOS (z)). It
        # is still built in a throwaway directory under --output-dir, so the staging check, CHANGES.md and the
        # checksums are rehearsed as --publish runs them (TODOS (al)).
        args.output_dir.mkdir(parents=True, exist_ok=True)
        rehearsal = Path(tempfile.mkdtemp(dir=args.output_dir, prefix=".rehearsal-"))
        existing = args.output_dir / tag
        refused: ReleaseError | OSError | None = None
        difference: str | None = None
        unreadable: OSError | None = None
        try:
            try:
                built, _ = build_release_directory(
                    exports_dir=args.exports_dir, manifest=manifest, manifest_sha256=manifest_sha256, version=version, changes=changes,
                    guide=guide, output_dir=rehearsal,
                )
            except (ReleaseError, OSError) as exc:
                # Raised again below, once the notes are out: --publish refuses
                # the same way, and the other refusals still show (TODOS (aw)).
                refused = exc
            else:
                # A note, not a refusal: the unchecked file may be why they differ.
                if existing.exists() or existing.is_symlink():
                    if existing.is_dir() and not existing.is_symlink():
                        try:
                            difference = directory_difference(existing, built)
                        except OSError as exc:  # TODOS (ar)
                            unreadable = exc
                    else:
                        difference = "not a directory"
        finally:
            shutil.rmtree(rehearsal, ignore_errors=True)
        left = rehearsal.exists() or rehearsal.is_symlink()  # TODOS (ap)
        for line in header:
            out(line)
        if refused:
            out("release directory: the rehearsal under --output-dir refused (see the error: line); --publish refuses the same way"
                + (f"; {rehearsal} could not be removed: remove it" if left else ""))
        elif left:
            out(f"release directory: rehearsed in {rehearsal}, which could not be removed (remove it): the --previous-manifest "
                "is unchecked (see above); a dry run that can fetch the published datenstand.json builds it")
        else:
            out("release directory: rehearsed in a temporary directory under --output-dir and removed: the --previous-manifest "
                "is unchecked (see above); a dry run that can fetch the published datenstand.json builds it")
        if difference:
            out(f"note: {existing} already exists and differs from this rehearsal ({difference}); --publish refuses it unless "
                "the published datenstand.json builds the same files: remove it or use a fresh --output-dir")
        if unreadable:
            out(f"note: {existing} already exists but could not be read to compare it with this rehearsal ({unreadable}); "
                "--publish reads it again and refuses it if it differs or stays unreadable: remove it or use a fresh --output-dir")
        out("dry run: nothing was published.")
        _would_refuse(out, waiting, unreleased, unreviewed, ungated, unasked, catalog.get("fetched_at"))
        if refused:
            raise refused
        _step_to_publish(out, typed, pending=True, keeps_directory=False)
        return
    release_dir, reused = build_release_directory(
        exports_dir=args.exports_dir, manifest=manifest, manifest_sha256=manifest_sha256, version=version, changes=changes, guide=guide,
        output_dir=args.output_dir,
    )
    files = sorted(release_dir.iterdir(), key=lambda path: path.name)
    command = [
        "gh", "release", "create", tag, *map(str, files),
        "--title", f"Daten {version}", "--notes-file", str(release_dir / "CHANGES.md"), "--target", full_commit,
        "--repo", f"github.com/{repository}",
    ]
    for line in header:
        out(line)
    out(f"release directory: {release_dir}" + (" (reusing the existing one: its files match this release)" if reused else ""))
    # The site the export came from (<site>/data/exports), or the manifest would meet another store.
    site = ["--output-dir", str(args.exports_dir.parents[1])] if args.exports_dir.parts[-2:] == ("data", "exports") else []
    listed = Path(".context") / "published-releases"
    out("once published, fetch what the Daten page lists with: " + shlex.join([
        "gh", "release", "download", tag, "--repo", f"github.com/{repository}", "--pattern", "changes.json", "--pattern", "datenstand.json", "--dir", str(listed / tag)]))
    out("then build the site with: " + shlex.join([
        sys.executable, "scripts/build_site.py", "--offline", *site, "--data-manifest", str(release_dir / "datenstand.json"),
        "--data-base-url", f"https://github.com/{repository}/releases/download/{tag}/", "--data-releases", str(listed)]))
    if not args.publish:
        out("dry run: nothing was published.")
        out("for information only, the gh command --publish runs once its checks pass (run by hand, it skips them):")
        out(shlex.join(command))
        out("immutability checks: this clone's tags and origin's; --publish also asks gh for existing releases. "
            "A --previous-manifest is checked against origin's release tags and against the datenstand.json that release published.")
        _would_refuse(out, waiting, unreleased, unreviewed, ungated, unasked, catalog.get("fetched_at"))
        _step_to_publish(out, typed, pending=bool(waiting or unreleased or unreviewed["refusals"] or ungated or unasked), keeps_directory=True)
        return
    result, failure = _gh(run, repo_root, command[1:], timeout=GH_CREATE_TIMEOUT)
    if failure:
        raise ReleaseError(
            f"{failure}. The release directory {release_dir} is kept; "
            f"the same command publishes it once the cause is fixed. gh may have left a tag or a release behind: check with "
            f"git ls-remote --tags origin refs/tags/{tag} and gh release view {tag} --repo github.com/{repository}, and delete what this run left "
            f"(gh release delete {tag} --cleanup-tag --repo github.com/{repository}, or git push origin :refs/tags/{tag}; and git tag -d {tag} if a fetch "
            f"brought that tag into this clone) before running it again"
        )
    out(f"published: {result.stdout.strip()}")


def main(
    argv: list[str] | None = None, *, repo_root: Path = REPO_ROOT, run: Callable[..., Any] = subprocess.run, today: date | None = None,
    ask_dip: Callable[[int], list[Any]] = dip_v1_protocols,
) -> int:
    typed = sys.argv[1:] if argv is None else list(argv)
    args = parse_args(typed)
    today = today or date.today()
    try:
        if args.next_version:
            print(release_version.next_version(today, local_versions(repo_root, run) | origin_versions(repo_root, run)))
            return 0
        run_release(args, typed=typed, repo_root=repo_root, run=run, out=print, today=today, ask_dip=ask_dip)
    except (ReleaseError, release_changes.ChangesError, RuntimeError, OSError, ValueError) as exc:
        # OSError: git or gh not installed, a full disk. ValueError: text that
        # is no UTF-8. A directory build_release_directory could not finish is
        # gone; a finished one stays, and the next run compares against it.
        message = str(exc)
        print(message if message.startswith("error: ") else f"error: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
