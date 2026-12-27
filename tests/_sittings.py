"""Rows as ``site_store`` reads them, for tests of a page that takes them. That
the store gives such rows is ``tests/test_sittings_store.py``."""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
from features import default_selection
from render.pages import home, sitzungen
from site_store import AgendaItem, Listed, StoredSitting, newest_first


def sitting(number: str, day: str | None = "2026-06-12", items: Iterable[tuple[str | None, str | None, int]] = (), **fields: Any) -> StoredSitting:
    """One Sitzung mit Dossier; an item is (label, heading, Reden)."""
    values = {"id": number, "title": f"Protokoll der Sitzung {number}", "distributed": None, "pdf_url": None, "xml_url": None,
              "document_count": 0, **fields}
    return StoredSitting(number=number, date=day, items=tuple(AgendaItem(*item) for item in items), **values)


def listed(sittings: Iterable[StoredSitting], extra: int = 0) -> Listed:
    """DIP's list: ``sittings`` (newest first) and ``extra`` older ones without a Dossier."""
    rows = list(sittings)
    return Listed(len(rows) + extra, rows[0].number if rows else None, rows[0].date if rows else None)


def landing(sittings: Iterable[StoredSitting], today: date = date(2026, 6, 20), **kwargs: Any) -> str:
    """index.html over ``sittings``, put in the order the store gives them."""
    return home.page(
        newest_first(sittings), **{"features": default_selection(), "recipe_count": "acht", **kwargs}, today=today)


def overview(sittings: Iterable[StoredSitting], **kwargs: Any) -> str:
    """overview.html over ``sittings``; DIP lists exactly these unless told otherwise."""
    rows = list(sittings)
    return sitzungen.page(rows, kwargs.pop("listed", listed(rows)), **kwargs)
