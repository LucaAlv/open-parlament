#!/usr/bin/env python3
"""Render the Dossier of one validation JSON, outside a site build."""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import json
from pathlib import Path

from persist_store import acquisition_rows
from render.pages import dossier
from site_store import Acquired


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Validation JSON produced by validate_dip_protocol.py")
    parser.add_argument("output", type=Path, help="Standalone HTML output path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = json.loads(args.input.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # No store holds a single report, so its states come from the report itself.
    states = {component: Acquired(state, gap, acquired_at, attempted_at).shown_state
              for component, state, gap, _pages, acquired_at, attempted_at in acquisition_rows(report)}
    args.output.write_text(dossier.page(report, acquisition=states), encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
