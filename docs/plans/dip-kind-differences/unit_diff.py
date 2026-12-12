#!/usr/bin/env python3
"""Per-unit Kind diff of two stores (plan step 5.3b, D9). Read-only.

``compare_store_values`` sums contribution kinds across sittings, so it cannot
show which unit moved. This lists every (sitting, unit key) whose Kind differs
between two site directories: ``rede`` (speeches), a contribution kind, or a
withheld unit or contribution (``withheld:<kind>``).

Usage: unit_diff.py <baseline site dir> <after site dir>
"""

from __future__ import annotations

import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import sqlite_open  # noqa: E402

QUERY = """
select p.document_number, s.rede_id, 'rede' from speeches s join protocols p on p.id = s.protocol_id
union all select p.document_number, c.rede_id, c.kind from contributions c join protocols p on p.id = c.protocol_id
union all select p.document_number, w.rede_id, 'withheld:rede' from withheld_units w join protocols p on p.id = w.protocol_id
union all select p.document_number, w.rede_id, 'withheld:' || w.kind from withheld_contributions w
  join protocols p on p.id = w.protocol_id
"""


def kinds(site: Path) -> dict[tuple[str, str], list[str]]:
    db = sqlite_open.open_readonly(site / "data" / "open-parlament.sqlite")
    units: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for sitting, rede_id, kind in db.execute(QUERY):
        units[(sitting, rede_id or "")].append(kind)
    return {key: sorted(value) for key, value in units.items()}


def main(baseline: Path, after: Path) -> None:
    before, now = kinds(baseline), kinds(after)
    moved = [key for key in sorted(set(before) | set(now)) if before.get(key) != now.get(key)]
    for sitting, rede_id in moved:
        old = ",".join(before.get((sitting, rede_id), [])) or "-"
        new = ",".join(now.get((sitting, rede_id), [])) or "-"
        print(f"{sitting}\t{rede_id}\t{old}\t{new}")
    print(f"{len(moved)} units moved", file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
