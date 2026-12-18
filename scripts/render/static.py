"""The site's static files: one stylesheet, one script, the fonts.

The stylesheet and the script carry a hash of their bytes in their names, so a
browser may cache them for good and a page always links the version it was built
with. The fonts keep stable names, which site.css links.

Two steps, because pages link the files before a build is complete: ``write``
adds the current files before the first page, and ``prune`` deletes older ones
after the last. A build that stops in between leaves both versions in place.

Not called ``assets``, because the source files stand in ``assets/`` beside it.
"""
from __future__ import annotations

import functools
import hashlib
import os
import re
from pathlib import Path
from typing import NamedTuple

SOURCE = Path(__file__).resolve().parent / "assets"
DIRECTORY = "assets"

#: A hashed copy, or the temporary file an interrupted write of one left behind.
_HASHED = re.compile(r"site\.[0-9a-f]{12}\.(?:css|js)|\.site\.[0-9a-f]{12}\.(?:css|js)\.tmp")


class Names(NamedTuple):
    css: str
    js: str


@functools.cache
def _hashed(source: str) -> tuple[str, bytes]:
    data = (SOURCE / source).read_bytes()
    stem, suffix = source.split(".")
    return f"{stem}.{hashlib.sha256(data).hexdigest()[:12]}.{suffix}", data


def names() -> Names:
    """The names of the stylesheet and the script, under ``assets/``."""
    return Names(css=_hashed("site.css")[0], js=_hashed("site.js")[0])


def _files() -> dict[str, bytes]:
    """Path under ``assets/`` -> bytes, for everything a build writes."""
    fonts = {f"fonts/{path.name}": path.read_bytes() for path in sorted((SOURCE / "fonts").iterdir()) if not path.name.startswith(".")}
    return {**dict((_hashed("site.css"), _hashed("site.js"))), **fonts}


def write(output_dir: Path) -> None:
    """Write the current files. Call it before the first page that links them."""
    for relative, data in _files().items():
        path = output_dir / DIRECTORY / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        # A crash mid-write must not leave a cut file under a name pages link.
        temp = path.with_name(f".{path.name}.tmp")
        temp.write_bytes(data)
        os.replace(temp, path)


def prune(output_dir: Path) -> None:
    """Delete older hashed copies and fonts the site no longer has. Call it after
    the last page; other files under ``assets/`` are not this module's."""
    current = _files()
    root = output_dir / DIRECTORY
    stale = [path for path in root.glob("*") if _HASHED.fullmatch(path.name) and path.name not in current]
    stale += [path for path in (root / "fonts").glob("*") if f"fonts/{path.name}" not in current]
    for path in stale:
        path.unlink()
