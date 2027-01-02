"""The site's analyses over time: which figures of a recipe a page may draw, and how.

The figures themselves are the recipe's: ``politikfelder`` takes the rows of
r7-politikfelder-jahre as the export's manifest holds them and computes no share
of its own, ``debates`` those of r12-politikfelder-debatten and ``missing_reden``
those of r13-fehlende-reden, ``begriffe``, ``term_debates`` and ``term_words`` those
of r14, r15 and r16. ``beteiligung`` takes those of r17-beteiligung-sitzungen
and adds up their counts for whole Wahlperioden.
What it adds are the rules a chart needs (docs/plans/analysen-politikfelder.md):
which periods a line may join, which values stand in the table only, and how far
the Fraktionen lie from the whole plenary.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from politikfelder import UNTAGGED

#: A period with fewer Sitzungen shows single debates, not a year: around an
#: election a Wahlperiode has 5 to 9 in its first or last calendar year, and no
#: other year has fewer than 35 (reference store, 2026-12-28).
SHORT_PERIOD_SITTINGS = 20
#: Below this many Reden of a group in a period, one debate moves its share by points.
FEW_REDEN = 100

#: A quarter with fewer Sitzungen is one an election cuts (1 to 6) or one that has
#: only begun; every other quarter has at least 8 (baseline, 2026-12-30).
SHORT_QUARTER_SITTINGS = 8

BUNDESREGIERUNG = "Bundesregierung"
#: Groups of a Rede that stand in the table only: they speak rarely, or are no group.
TABLE_ONLY = ("fraktionslos", "Bundesrat", "weitere Sprechrolle", None)


@dataclass(frozen=True)
class MissingReden:
    """The Reden DIP names that cut protocol files lack. ``floor`` marks a count
    that may be higher: DIP has not indexed one of the Sitzungen yet, or names
    Reden that can be placed neither before nor after the cut."""

    count: int
    floor: bool


@dataclass(frozen=True)
class Period:
    """A calendar year within a Wahlperiode, as r7 counts it. ``year`` is None
    for Sitzungen without a date."""

    wahlperiode: int
    year: int | None
    sittings: int
    #: Something of the period is missing (r7's ``duenn``), and what.
    thin: bool
    withheld_percent: float
    cut_sittings: int
    excluded_sittings: int
    missing: MissingReden | None = None

    @property
    def short(self) -> bool:
        return self.year is None or self.sittings < SHORT_PERIOD_SITTINGS

    def follows(self, other: Period) -> bool:
        """The next calendar year of the same Wahlperiode."""
        return (
            self.year is not None and other.year is not None
            and self.wahlperiode == other.wahlperiode and self.year == other.year + 1
        )


@dataclass(frozen=True)
class Quarter:
    """A quarter within a Wahlperiode, as r14 counts it. ``name`` is 2024-Q2,
    None for Sitzungen without a date."""

    wahlperiode: int
    name: str | None
    sittings: int
    #: Something of the quarter is missing (r14's ``duenn``), and what.
    thin: bool
    #: None where the quarter's Reden hold no words at all.
    withheld_percent: float | None
    cut_sittings: int
    excluded_sittings: int

    @property
    def short(self) -> bool:
        return self.name is None or self.sittings < SHORT_QUARTER_SITTINGS

    def _number(self) -> int | None:
        return None if self.name is None else int(self.name[:4]) * 4 + int(self.name[-1])

    def follows(self, other: Quarter) -> bool:
        """The next quarter of the same Wahlperiode."""
        mine, others = self._number(), other._number()
        return mine is not None and others is not None and self.wahlperiode == other.wahlperiode and mine == others + 1


@dataclass(frozen=True)
class Rate:
    """Hits per 10,000 words: ``hits`` in the ``words`` of the group in the quarter."""

    rate: float
    hits: int
    words: int
    drawn: bool


@dataclass(frozen=True)
class Value:
    """One share in percent. ``reden`` lie under the Politikfeld, of all
    ``group_reden`` of the group in the period."""

    share: float
    reden: int
    group_reden: int
    drawn: bool


@dataclass(frozen=True)
class Series:
    """One ``Value`` or ``Rate`` per period, None where the group gave no Rede in it. The
    plenary's ``name`` is None."""

    name: str | None
    values: tuple[Any, ...]


@dataclass(frozen=True)
class Topic:
    name: str
    plenary: Series
    groups: tuple[Series, ...]

    @property
    def panels(self) -> tuple[Series, ...]:
        """The groups with a panel: Fraktionen, Gruppen and the Bundesregierung
        with a value to draw. The others stand in the table."""
        return tuple(
            series for series in self.groups
            if series.name not in TABLE_ONLY and any(value is not None and value.drawn for value in series.values)
        )


@dataclass(frozen=True)
class Distance:
    """How far a Fraktion's or Gruppe's share lies from the whole plenary's, in
    percentage points, over ``count`` pairs: the median, and the smallest
    distance that at least nine in ten do not exceed."""

    count: int
    median: float
    nine_in_ten: float


@dataclass(frozen=True)
class Analysis:
    #: ``Period`` or ``Quarter``, oldest first.
    periods: tuple[Any, ...]
    topics: tuple[Topic, ...]
    #: None when no Fraktion or Gruppe has a value to compare.
    distance: Distance | None

    def topic(self, name: str) -> Topic | None:
        return next((topic for topic in self.topics if topic.name == name), None)

    def _joinable(self, series: Series, index: int) -> bool:
        value = series.values[index]
        return value is not None and value.drawn and not self.periods[index].short

    def joins(self, series: Series) -> tuple[tuple[int, int], ...]:
        """The neighbouring periods a line may join: two consecutive years of one
        Wahlperiode, neither of them short, both with a value to draw."""
        return tuple(
            (index - 1, index) for index in range(1, len(self.periods))
            if self.periods[index].follows(self.periods[index - 1])
            and self._joinable(series, index - 1) and self._joinable(series, index)
        )

    def latest(self, series: Series) -> int | None:
        """The newest period a panel may name as the group's latest value."""
        return next((index for index in reversed(range(len(self.periods))) if self._joinable(series, index)), None)


def missing_reden(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[int, int | None], MissingReden]:
    """(Wahlperiode, year) -> what the cut protocol files of the period lack, from
    the rows of r13-fehlende-reden. Where DIP has indexed none of the cut
    Sitzungen, ``reden_fehlend`` is None and the period has no number."""
    return {
        (row["wahlperiode"], row["jahr"]): MissingReden(row["reden_fehlend"], bool(row["mindestens"]))
        for row in rows if row["reden_fehlend"] is not None
    }


@dataclass(frozen=True)
class Debate:
    """A Tagesordnungspunkt among the largest of a Politikfeld and period, as
    r12 counts it. ``key`` is the ``agenda_items.id`` of its first section with a
    Rede counted here, ``date`` YYYY-MM-DD."""

    key: str
    sitting: str
    date: str | None
    label: str | None
    heading: str | None
    reden: int
    #: Its part of what the plenary's Reden say under the Politikfeld in the period.
    percent: float


@dataclass(frozen=True)
class PeriodDebates:
    """The largest debates of a period, largest first, of ``total`` in all."""

    wahlperiode: int
    year: int | None
    total: int
    debates: tuple[Debate, ...]


def debates(rows: Iterable[Mapping[str, Any]], politikfeld: str) -> tuple[PeriodDebates, ...]:
    """The periods of a Politikfeld from the rows of r12-politikfelder-debatten,
    newest first."""
    periods: dict[tuple[int, int | None], list[Mapping[str, Any]]] = {}
    for row in rows:
        if row["politikfeld"] == politikfeld:
            periods.setdefault((row["wahlperiode"], row["jahr"]), []).append(row)
    return tuple(
        PeriodDebates(key[0], key[1], found[0]["tops_im_zeitraum"], tuple(
            Debate(row["agenda_item_id"], row["sitzung"], (row["datum"] or "")[:10] or None, row["bezeichnung"], row["ueberschrift"], row["reden"], row["anteil_am_politikfeld_prozent"])
            for row in sorted(found, key=lambda row: row["rang"])))
        for key, found in sorted(periods.items(), key=lambda item: _period_order(item[0]), reverse=True)
    )


def _period_order(key: tuple[int, int | None]) -> tuple[int, bool, int]:
    return key[0], key[1] is not None, 0 if key[1] is None else key[1]


def politikfelder(
    rows: Iterable[Mapping[str, Any]], seat_order: Sequence[str], missing: Mapping[tuple[int, int | None], MissingReden] | None = None,
) -> Analysis | None:
    """The analysis of r7's ``rows``, None without any. ``seat_order`` names the
    Zusammenschlüsse from the most seats to the fewest (``site_store.seat_order``),
    ``missing`` the Reden each period lacks (``missing_reden``)."""
    cells: dict[tuple[str, str | None], dict[tuple[int, int | None], Mapping[str, Any]]] = {}
    found: dict[tuple[int, int | None], Period] = {}
    for row in rows:
        key = (row["wahlperiode"], row["jahr"])
        cells.setdefault((row["politikfeld"], row["fraktion"]), {})[key] = row
        found.setdefault(key, Period(
            wahlperiode=row["wahlperiode"], year=row["jahr"], sittings=row["sitzungen"], thin=bool(row["duenn"]),
            withheld_percent=row["zurueckgehalten_prozent"], cut_sittings=row["sitzungen_abgebrochen"],
            excluded_sittings=row["sitzungen_ausgeschlossen"], missing=(missing or {}).get(key),
        ))
    if not found:
        return None
    periods = sorted(found, key=_period_order)
    groups = sorted({group for _, group in cells}, key=lambda group: _group_order(group, seat_order))
    topics = tuple(
        Topic(name, _plenary(name, groups, periods, cells), tuple(
            Series(group, tuple(_value(cells.get((name, group), {}).get(key)) for key in periods)) for group in groups))
        for name in sorted({name for name, _ in cells}, key=lambda name: (name == UNTAGGED, name))
    )
    kept = tuple(found[key] for key in periods)
    return Analysis(kept, topics, _distance(kept, topics))


def _group_order(group: str | None, seat_order: Sequence[str]) -> tuple[int, int, str]:
    if group in TABLE_ONLY:
        return 2, TABLE_ONLY.index(group), ""
    if group == BUNDESREGIERUNG:
        return 1, 0, ""
    # A Zusammenschluss the seat table does not name follows by name.
    return 0, seat_order.index(group) if group in seat_order else len(seat_order), group or ""


def _value(row: Mapping[str, Any] | None) -> Value | None:
    if row is None:
        return None
    return Value(row["anteil_zeichen_geteilt_prozent"], row["reden"], row["reden_gruppe"], row["reden_gruppe"] >= FEW_REDEN)


def _plenary(name: str, groups: Sequence[str | None], periods: Sequence[Any], cells: Mapping[Any, Any]) -> Series:
    values = []
    for key in periods:
        rows = [row for group in groups if (row := cells.get((name, group), {}).get(key)) is not None]
        values.append(Value(
            rows[0]["plenum_zeichen_geteilt_prozent"], sum(row["reden"] for row in rows), sum(row["reden_gruppe"] for row in rows), True,
        ) if rows else None)
    return Series(None, tuple(values))


def _distance(periods: Sequence[Period], topics: Sequence[Topic]) -> Distance | None:
    # In whole tenths of a point, as r7 rounds: the difference of two floats is not exact.
    tenths = sorted(
        abs(round(value.share * 10) - round(whole.share * 10))
        for topic in topics if topic.name != UNTAGGED
        for series in topic.groups if series.name not in TABLE_ONLY and series.name != BUNDESREGIERUNG
        for period, value, whole in zip(periods, series.values, topic.plenary.values)
        if value is not None and value.drawn and whole is not None and not period.short
    )
    if not tenths:
        return None
    return Distance(len(tenths), statistics.median(tenths) / 10, tenths[math.ceil(0.9 * len(tenths)) - 1] / 10)


# ---------------------------------------------------------------------------
# The term series: r14, r15 and r16
# ---------------------------------------------------------------------------


def _quarter_order(key: tuple[int, str | None]) -> tuple[int, str]:
    return key[0], key[1] or ""


def begriffe(rows: Iterable[Mapping[str, Any]], seat_order: Sequence[str]) -> Analysis | None:
    """The analysis of r14's ``rows``, None without any. A group's quarter with
    little text (r14's ``wenig_text``) is listed and not drawn."""
    cells: dict[tuple[str, str | None], dict[tuple[int, str | None], Mapping[str, Any]]] = {}
    found: dict[tuple[int, str | None], Quarter] = {}
    for row in rows:
        key = (row["wahlperiode"], row["quartal"])
        cells.setdefault((row["thema"], row["fraktion"]), {})[key] = row
        found.setdefault(key, Quarter(
            wahlperiode=row["wahlperiode"], name=row["quartal"], sittings=row["sitzungen"], thin=bool(row["duenn"]),
            withheld_percent=row["zurueckgehalten_prozent"], cut_sittings=row["sitzungen_abgebrochen"],
            excluded_sittings=row["sitzungen_ausgeschlossen"],
        ))
    if not found:
        return None
    quarters = sorted(found, key=_quarter_order)
    groups = sorted({group for _, group in cells}, key=lambda group: _group_order(group, seat_order))
    topics = []
    for name in sorted({name for name, _ in cells}):
        of_topic = {group: cells.get((name, group), {}) for group in groups}
        plenary = []
        for key in quarters:
            here = [row for of_group in of_topic.values() if (row := of_group.get(key)) is not None and row["plenum_je_10000_woerter"] is not None]
            plenary.append(Rate(here[0]["plenum_je_10000_woerter"], sum(row["treffer"] for row in here),
                                sum(row["woerter_gruppe"] for row in here), True) if here else None)
        topics.append(Topic(name, Series(None, tuple(plenary)), tuple(
            Series(group, tuple(_rate(of_topic[group].get(key)) for key in quarters)) for group in groups)))
    return Analysis(tuple(found[key] for key in quarters), tuple(topics), None)


def _rate(row: Mapping[str, Any] | None) -> Rate | None:
    # A group whose Reden hold no stored text has no rate.
    if row is None or row["je_10000_woerter"] is None:
        return None
    return Rate(row["je_10000_woerter"], row["treffer"], row["woerter_gruppe"], not row["wenig_text"])


@dataclass(frozen=True)
class QuarterDebates:
    """Per group, in the pages' order, the debates in which it says the words of
    a topic most (``Debate.reden`` holds the hits)."""

    wahlperiode: int
    name: str | None
    groups: tuple[tuple[str | None, tuple[Debate, ...]], ...]


def term_debates(rows: Iterable[Mapping[str, Any]], thema: str, seat_order: Sequence[str]) -> tuple[QuarterDebates, ...]:
    """The quarters of a topic from the rows of r15-begriffe-debatten, newest first."""
    quarters: dict[tuple[int, str | None], dict[str | None, list[Mapping[str, Any]]]] = {}
    for row in rows:
        if row["thema"] == thema:
            quarters.setdefault((row["wahlperiode"], row["quartal"]), {}).setdefault(row["fraktion"], []).append(row)
    return tuple(
        QuarterDebates(key[0], key[1], tuple(
            (group, tuple(
                Debate(row["agenda_item_id"], row["sitzung"], (row["datum"] or "")[:10] or None, row["bezeichnung"], row["ueberschrift"],
                       row["treffer"], row["anteil_an_treffern_prozent"])
                for row in sorted(found[group], key=lambda row: row["rang"])))
            for group in sorted(found, key=lambda group: _group_order(group, seat_order))))
        for key, found in sorted(quarters.items(), key=lambda item: _quarter_order(item[0]), reverse=True)
    )


def term_words(rows: Iterable[Mapping[str, Any]], thema: str, seat_order: Sequence[str],
               ) -> tuple[tuple[int, tuple[tuple[str | None, tuple[tuple[str, int], ...]], ...]], ...]:
    """(Wahlperiode, ((group, ((word form, hits), ...)), ...)) of a topic from the
    rows of r16-begriffe-woerter: the newest Wahlperiode and the most frequent word first."""
    periods: dict[int, dict[str | None, list[Mapping[str, Any]]]] = {}
    for row in rows:
        if row["thema"] == thema:
            periods.setdefault(row["wahlperiode"], {}).setdefault(row["fraktion"], []).append(row)
    return tuple(
        (wahlperiode, tuple(
            (group, tuple((row["wort"], row["treffer"]) for row in sorted(groups[group], key=lambda row: row["rang"])))
            for group in sorted(groups, key=lambda group: _group_order(group, seat_order))))
        for wahlperiode, groups in sorted(periods.items(), reverse=True))


# ---------------------------------------------------------------------------
# Who casts a Stimme in a namentliche Abstimmung: r17
# ---------------------------------------------------------------------------

#: The Sitzungen r17's average runs over. Before the tenth of a Wahlperiode it
#: holds fewer, down to a single one, and is not drawn.
AVERAGE_SITTINGS = 10


@dataclass(frozen=True)
class VoteSitting:
    """A Sitzung with a namentliche Abstimmung. ``date`` is YYYY-MM-DD."""

    wahlperiode: int
    number: str
    date: str | None
    votes: int


@dataclass(frozen=True)
class Turnout:
    """The share of a group's ``members`` that cast a Stimme in a Sitzung, in
    percent, and its average, None before the tenth Sitzung."""

    share: float
    members: int
    average: float | None


@dataclass(frozen=True)
class TermShare:
    """A group's share over the ``sittings`` of a Wahlperiode: members with a
    Stimme by members, summed over the Sitzungen as r17's average sums them."""

    share: float
    sittings: int


@dataclass(frozen=True)
class GroupTurnout:
    name: str
    #: One per Sitzung, None where the group did not exist.
    values: tuple[Turnout | None, ...]
    #: Wahlperiode -> the whole of it, oldest first.
    terms: Mapping[int, TermShare]


@dataclass(frozen=True)
class Beteiligung:
    #: Oldest first.
    sittings: tuple[VoteSitting, ...]
    groups: tuple[GroupTurnout, ...]
    #: The share over all groups in Sitzungen with one vote and in those with
    #: three or more, None unless both occur.
    by_votes: tuple[float, float] | None


def _percent(rows: Sequence[Mapping[str, Any]]) -> float:
    """To a tenth, halves up, as SQLite rounds r17's own shares."""
    cast, members = sum(row["mit_stimme"] for row in rows), sum(row["mitglieder"] for row in rows)
    return (2000 * cast + members) // (2 * members) / 10


def beteiligung(rows: Iterable[Mapping[str, Any]], seat_order: Sequence[str]) -> Beteiligung | None:
    """The participation in namentliche Abstimmungen from r17's ``rows``, None without any."""
    kept = sorted(rows, key=lambda row: (row["wahlperiode"], int(row["sitzung"].rpartition("/")[2])))
    if not kept:
        return None
    sittings = {row["sitzung"]: VoteSitting(row["wahlperiode"], row["sitzung"], (row["datum"] or "")[:10] or None, row["abstimmungen"]) for row in kept}
    groups = []
    for name in sorted({row["fraktion"] for row in kept}, key=lambda name: _group_order(name, seat_order)):
        terms: dict[int, list[Mapping[str, Any]]] = {}
        values: dict[str, Turnout] = {}
        for row in kept:
            if row["fraktion"] == name:
                term = terms.setdefault(row["wahlperiode"], [])
                term.append(row)
                values[row["sitzung"]] = Turnout(row["anteil_prozent"], row["mitglieder"], row["schnitt_10_sitzungen_prozent"] if len(term) >= AVERAGE_SITTINGS else None)
        groups.append(GroupTurnout(name, tuple(values.get(number) for number in sittings), {
            wahlperiode: TermShare(_percent(term), len(term)) for wahlperiode, term in terms.items()}))
    one, several = [row for row in kept if row["abstimmungen"] == 1], [row for row in kept if row["abstimmungen"] >= 3]
    return Beteiligung(tuple(sittings.values()), tuple(groups), (_percent(one), _percent(several)) if one and several else None)
