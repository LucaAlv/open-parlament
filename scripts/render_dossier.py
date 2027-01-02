#!/usr/bin/env python3
"""Render the Dossier of one validation JSON, outside a site build.

A Dossier is read from the build store, so this persists the report into
a temporary store first. What only a build has is missing: the Vorgang texts of
the DIP cache, and the links to the pages of the site."""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import contextlib
import copy
import dataclasses
import json
import tempfile
from pathlib import Path
from typing import Any

import build_site
import derive
import persist_store
import vote_links
from render import static
from render.pages import dossier


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Validation JSON produced by validate_dip_protocol.py")
    parser.add_argument("output", type=Path, help="Standalone HTML output path")
    return parser.parse_args()


def placed(report: dict[str, Any]) -> dict[str, Any]:
    """A copy of ``report`` whose votes stand where the vote-link rule puts them now,
    as persist requires. A fetched vote the report holds under no TOP and not among
    its ``sitting_votes`` is left out: ``--limit-tops`` cut its TOP off."""
    report = copy.deepcopy(report)
    held = {derive.vote_identity(vote) for _, vote in derive.iter_report_votes(report)}
    records = report.get("api_records") or {}
    for key in {"sitting_votes", "matched_roll_call_votes"} & records.keys():
        records[key] = [vote for vote in records[key] or [] if derive.vote_identity(vote) in held]
    return vote_links.attribute_votes(report, skip_unfit=True)


def render(report: dict[str, Any]) -> str:
    """The Dossier of ``report``, which names no newest Sitzung: its store holds this one
    alone. ValueError where its votes cannot be read."""
    derive.require_vote_shape(report)
    report = placed(report)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "store.sqlite"
        with contextlib.closing(persist_store.connect(path)) as conn:
            persist_store.persist_report(conn, report)
            persist_store.settle_listed_names(conn)
        [stored] = build_site.StoredDossiers(path).values()
    return dossier.page(dataclasses.replace(stored, newest=None), cached=report)


def main() -> int:
    args = parse_args()
    report = json.loads(args.input.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    page = render(report)
    static.write(args.output.parent)
    # A build's Dossier lies one folder below the assets, this one beside them.
    args.output.write_text(page.replace(f'"../{static.DIRECTORY}/', f'"{static.DIRECTORY}/'), encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
