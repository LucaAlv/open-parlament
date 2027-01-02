"""How many Sitzungen of a range have a Dossier, and how the pages say it.

Every published count covers Sitzungen mit Dossier only (CONTEXT.md). The pages
that count over a range with a gap say so in the wording kept here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, Iterable, NamedTuple

import render_html as pulse_html
import weekly
from weekly import Week

ONLY_WITH_DOSSIER = "nur Sitzungen mit Dossier"
COUNTED_SENTENCE = f"Gezählt sind {ONLY_WITH_DOSSIER}."


class Sitting(NamedTuple):
    number: str
    wahlperiode: int | None
    day: date | None


@dataclass(frozen=True)
class Share:
    """The Sitzungen of one range: those with a Dossier, and all of them.
    ``total`` is None when nothing says how many there are."""

    dossiers: int
    total: int | None

    @property
    def incomplete(self) -> bool:
        return self.total is not None and self.dossiers < self.total

    @property
    def complete(self) -> bool:
        return self.total is not None and not self.incomplete

    def ratio(self) -> str:
        """"2 von 3 Sitzungen". Only for a known total."""
        assert self.total is not None
        return f"{pulse_html.format_int(self.dossiers)} von {pulse_html.format_count(self.total, 'Sitzung', 'Sitzungen')}"

    def sittings(self, count: int) -> str:
        """The page's own ``count`` of Sitzungen mit Dossier, with what is missing."""
        if self.incomplete:
            return f"{self.ratio()} ({ONLY_WITH_DOSSIER})"
        plain = pulse_html.format_count(count, "Sitzung", "Sitzungen")
        return plain if self.complete else f"{plain} ({ONLY_WITH_DOSSIER})"

    def sentence(self, where: str) -> str:
        """The sentence below a range's figures; "" when no Sitzung is missing."""
        if self.complete:
            return ""
        if self.total is None:
            return COUNTED_SENTENCE
        verb = "ist" if self.dossiers == 1 else "sind"
        return f"Ausgewertet {verb} {self.ratio()} {where} ({ONLY_WITH_DOSSIER})."


@dataclass(frozen=True)
class SittingCoverage:
    """The Sitzungen with a Dossier and, where a catalogue is known, those that
    took place and have none. A total is always the sum of both, so it cannot
    fall below the Dossiers when DIP moves or drops a Sitzung."""

    dossiers: tuple[Sitting, ...] = ()
    missing: tuple[Sitting, ...] | None = None
    #: The day the catalogue was fetched, in Berlin; None if not known.
    catalog_date: date | None = None

    @classmethod
    def build(
        cls,
        dossiers: Iterable[tuple[str, int | None, date | None]],
        listed: Iterable[tuple[str, int | None, date | None]] | None,
        today: date,
        *,
        catalog_date: date | None = None,
    ) -> SittingCoverage:
        """``listed`` is the DIP catalogue, None without one. DIP lists Sitzungen
        days ahead, so only one dated before ``today`` can be missing. Rows
        without a Wahlperiode belong to no range and are left out."""
        have = tuple(sitting for sitting in (Sitting(*row) for row in dossiers) if sitting.wahlperiode is not None)
        if listed is None:
            return cls(have)
        numbers = {sitting.number for sitting in have}
        missing = tuple(
            sitting
            for sitting in (Sitting(*row) for row in listed)
            if sitting.wahlperiode is not None
            and sitting.number not in numbers
            and sitting.day is not None
            and sitting.day < today
        )
        return cls(have, missing, catalog_date)

    def _share(self, belongs: Callable[[Sitting], bool]) -> Share:
        dossiers = sum(map(belongs, self.dossiers))
        total = dossiers + sum(map(belongs, self.missing)) if self.missing is not None else None
        # A range in which no Sitzung is known at all proves nothing.
        return Share(dossiers, total if total else None)

    def since(self, wahlperiode: int) -> Share:
        return self._share(lambda s: s.wahlperiode is not None and s.wahlperiode >= wahlperiode)

    def wahlperiode(self, number: int) -> Share:
        return self._share(lambda s: s.wahlperiode == number)

    def per_wahlperiode(self, first: int) -> list[tuple[int, Share]]:
        """Every Wahlperiode from ``first`` on with a known Sitzung, oldest first."""
        numbers = {s.wahlperiode for s in (*self.dossiers, *(self.missing or ())) if s.wahlperiode is not None}
        return [(number, self.wahlperiode(number)) for number in sorted(numbers) if number >= first]

    def week(self, key: Week) -> Share:
        return self._share(lambda s: weekly.iso_week_key(s.day) == key)

    def incomplete_weeks(self, first: Week, last: Week) -> list[tuple[Week, Share]]:
        """The weeks from ``first`` to ``last`` that miss a Dossier, newest first,
        those without any Dossier included."""
        weeks = {key for s in self.missing or () if (key := weekly.iso_week_key(s.day)) and first <= key <= last}
        return [(key, self.week(key)) for key in sorted(weeks, reverse=True)]


#: A build without a catalogue, and the default wherever a page takes a coverage:
#: a caller that forgets to pass one prints the short note, never "complete".
UNKNOWN = SittingCoverage()

COVERAGE_EXCLUSIONS_FILENAME = "coverage-exclusions.json"

#: Why a sitting stays out whole (gate step 4, ADR 0005), with the German text
#: DATA.md and the Daten page give. Under the bar only a source defect or a
#: defect that cannot be narrowed to single Reden keeps a sitting out for good;
#: the two awaiting codes name sittings on their way back.
EXCLUSION_REASONS: dict[str, str] = {
    "source_defect": "Fehler der Quelle, der die ganze Sitzung betrifft",
    "not_narrowable": "Ein Fehler, der sich nicht auf einzelne Reden eingrenzen lässt",
    "awaiting_rule": "Wartet auf eine vom Eigentümer bestätigte Parserregel",
    "awaiting_acquisition": "Wartet auf den Abruf ihrer DIP-Daten (Abstimmungen, Tagesordnungspunkte, Verknüpfungen)",
}
