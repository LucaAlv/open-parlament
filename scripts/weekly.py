"""Sitting weeks: which week a Sitzung falls in, which week a page shows, and
which earlier one it may be compared with (docs/plans/render-layer-and-order.md,
L4). The landing page takes its rows from the store; puls.html and the feed bring the
Sitzungen of the store as entries and use the same rules on their weeks."""
from __future__ import annotations

from datetime import date
from typing import Any, Collection, Iterable, Protocol, TypeVar

Week = tuple[int, int]

# Two sitting weeks further apart than this are not a "Wochenvergleich" any more.
# Every real gap between consecutive sitting weeks in the archive is at most 10
# weeks (the summer recess), so this never rejects a legitimate comparison - it
# only stops a lone historical dossier from being compared against the present.
MAX_WEEK_GAP = 12


def iso_week_key(datum: Any) -> tuple[int, int] | None:
    """"2026-06-12" -> (2026, 24). None when the date is missing or malformed."""
    if not datum:
        return None
    try:
        parsed = date.fromisoformat(str(datum)[:10])
    except ValueError:
        return None
    year, week, _ = parsed.isocalendar()
    return (int(year), int(week))


def week_span(earlier: tuple[int, int], later: tuple[int, int]) -> int:
    """Whole ISO weeks between two week keys."""
    start = date.fromisocalendar(earlier[0], earlier[1], 1)
    end = date.fromisocalendar(later[0], later[1], 1)
    return abs((end - start).days) // 7


def week_label(week: tuple[int, int]) -> str:
    return f"KW {week[1]}/{week[0]}"


class Dated(Protocol):
    @property
    def date(self) -> str | None: ...


Row = TypeVar("Row", bound=Dated)


def by_week(rows: Iterable[Row]) -> dict[Week, list[Row]]:
    """The rows of each ISO week, in the order given. One without a usable date
    belongs to no week and is left out."""
    weeks: dict[Week, list[Row]] = {}
    for row in rows:
        key = iso_week_key(row.date)
        if key is not None:
            weeks.setdefault(key, []).append(row)
    return weeks


def select_week(known: Collection[Week], week: Week | None = None) -> Week | None:
    """The week a page shows: ``week`` if given, else the newest known one, None
    without any. Raises ValueError, listing the known weeks, for one that is not
    among them."""
    if week is None:
        return max(known, default=None)
    if week not in known:
        available = ", ".join(f"{y}-{w:02d}" for y, w in sorted(known)) or "keine"
        raise ValueError(f"--week {week[0]}-{week[1]:02d} ist nicht im Archiv; vorhanden: {available}")
    return week


def comparison_week(known: Iterable[Week], week: Week) -> Week | None:
    """The closest earlier week, None when it is more than MAX_WEEK_GAP away."""
    previous = max((key for key in known if key < week), default=None)
    return previous if previous and week_span(previous, week) <= MAX_WEEK_GAP else None
