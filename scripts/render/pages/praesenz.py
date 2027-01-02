"""analysen/praesenz.html: the share of each Fraktion that casts a Stimme in a
Sitzung with a namentliche Abstimmung. Every share of a Sitzung and every
average is a row of recipe r17-beteiligung-sitzungen; ``analyses.beteiligung``
adds the shares of whole Wahlperioden from the same counts.

Nothing here comes from the list of excused members (Anlage "Entschuldigte
Abgeordnete"): with the published Stimmen, even a sum says something about
single members (docs/data-methods.md)."""
from __future__ import annotations

from typing import Collection, Sequence

from analyses import AVERAGE_SITTINGS, Beteiligung, GroupTurnout, Turnout, VoteSitting
from render_html import format_date

from .. import shell
from ..common import fraktion_slug, slugify_document_number
from ..components.charts import CURVE, DOTS, Axis, Curve, Panel, chart_key, panels, steps
from ..components.lists import Bullets, folded_group, lead, prose
from ..components.provenance import Reference, gap, reference_slip, source_line
from ..components.tables import Column, data_table
from ..markup import Html, Template, href, join
from .politikfelder import Source, stand

RECIPE = "r17-beteiligung-sitzungen"
FILE = "praesenz.html"
TITLE = "Beteiligung an namentlichen Abstimmungen"

_SECTION = Template("anchor heading body", '<section id="{anchor}"><h2>{heading}</h2>{body}</section>')
_NOTE = Template("text", '<p class="note">{text}</p>')
_LINK = Template("target text", '<a href="{target}">{text}</a>')

#: Not "not in the Bundestag": Die Linke sat there as a Fraktion, then as a Gruppe with a panel of its own.
_ABSENT = "keine unter diesem Namen"


def _share(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _period(sitting: VoteSitting) -> str:
    return format_date(sitting.date) or f"Sitzung {sitting.number}"


def _reading(value: Turnout | None) -> str:
    if value is None:
        return _ABSENT
    return f"{_share(value.share)} %" + ("" if value.average is None else f", Schnitt {_share(value.average)} %")


def _curve(sittings: Sequence[VoteSitting], group: GroupTurnout) -> Curve:
    """The averages, broken where a Wahlperiode ends or the group has none."""
    runs: list[tuple[int, list[float]]] = []
    previous = None
    for index, (sitting, value) in enumerate(zip(sittings, group.values)):
        average = None if value is None else value.average
        if average is None:
            previous = None
            continue
        if previous != sitting.wahlperiode:
            runs.append((index, []))
        runs[-1][1].append(average)
        previous = sitting.wahlperiode
    return Curve(runs)


def _panel(analysis: Beteiligung, group: GroupTurnout, curve: Curve, ghosts: Sequence[Curve]) -> Panel:
    newest = max(group.terms)
    averages = [value.average for value in group.values if value is not None]
    return Panel(
        title=group.name, line=curve, ghosts=ghosts,
        latest=(f"{_share(group.terms[newest].share)} %", f"WP {newest}"),
        beside="" if averages[-1] is None else f"letzte {AVERAGE_SITTINGS} Sitzungen: {_share(averages[-1])} %",
        readings=[_reading(value) for value in group.values],
        label=f"Diagramm: Anteil der Mitglieder mit mindestens einer Stimme, {group.name}, je Sitzung und im Schnitt von {AVERAGE_SITTINGS} Sitzungen. "
              "Alle Werte stehen in den Tabellen unter „Jede Sitzung“.",
        colour=f"f-{fraktion_slug(group.name)}",
        dots=[None if value is None else value.share for value in group.values])


def _chart(analysis: Beteiligung) -> Html:
    first: dict[int, int] = {}
    for index, sitting in enumerate(analysis.sittings):
        first.setdefault(sitting.wahlperiode, index)
    axis = Axis([_period(sitting) for sitting in analysis.sittings], [(index, f"WP {wahlperiode}") for wahlperiode, index in first.items()], steps(100))
    curves = [_curve(analysis.sittings, group) for group in analysis.groups]
    return panels(axis, (
        _panel(analysis, group, curves[index], [curve for other, curve in enumerate(curves) if other != index])
        for index, group in enumerate(analysis.groups)))


def _until(analysis: Beteiligung) -> str:
    """How far the newest Wahlperiode is counted: the rows do not say whether it has ended."""
    newest = analysis.sittings[-1]
    return f"WP {newest.wahlperiode} bis zur Sitzung {newest.number}"


def _terms(analysis: Beteiligung) -> Html:
    wahlperioden = sorted({sitting.wahlperiode for sitting in analysis.sittings}, reverse=True)
    return data_table(
        f"Anteil der Mitglieder mit Stimme in Prozent, über alle Sitzungen einer Wahlperiode mit namentlicher Abstimmung, {_until(analysis)}",
        [Column("Fraktion oder Gruppe"), *(Column(f"WP {wahlperiode}", numeric=True) for wahlperiode in wahlperioden)],
        [[group.name, *(_share(group.terms[wahlperiode].share) if wahlperiode in group.terms else "keine" for wahlperiode in wahlperioden)] for group in analysis.groups],
        wide=True)


def _sittings(analysis: Beteiligung, dossiers: Collection[str]) -> Html:
    """A table of the shares per Wahlperiode, the newest Sitzung first, and one of the averages once it has any."""
    parts = []
    for order, wahlperiode in enumerate(sorted({sitting.wahlperiode for sitting in analysis.sittings}, reverse=True)):
        groups = [group for group in analysis.groups if wahlperiode in group.terms]
        rows: list[list[str | int | Html]] = []
        averages: list[list[str | int | Html]] = []
        for index in reversed(range(len(analysis.sittings))):
            sitting = analysis.sittings[index]
            if sitting.wahlperiode != wahlperiode:
                continue
            number: str | Html = sitting.number
            if sitting.number in dossiers:
                number = _LINK.render(target=href(f"../protocols/plenarprotokoll-{slugify_document_number(sitting.number)}.html"), text=sitting.number)
            values = [group.values[index] for group in groups]
            date = format_date(sitting.date) or "ohne Datum"
            rows.append([number, date, sitting.votes, *("keine" if value is None else _share(value.share) for value in values)])
            if any(value is not None and value.average is not None for value in values):
                averages.append([number, date, *(
                    "keine" if value is None else "noch keiner" if value.average is None else _share(value.average) for value in values)])
        parts.append(folded_group(f"{wahlperiode}. Wahlperiode, {len(rows)} Sitzungen", data_table(
            f"Anteil der Mitglieder mit Stimme in Prozent, {wahlperiode}. Wahlperiode",
            [Column("Sitzung"), Column("Datum"), Column("Abstimmungen", numeric=True), *(Column(group.name, numeric=True) for group in groups)], rows, wide=True),
            is_open=order == 0))
        if averages:
            parts.append(folded_group(f"{wahlperiode}. Wahlperiode, Schnitt von {AVERAGE_SITTINGS} Sitzungen", data_table(
                f"Schnitt dieser und der {AVERAGE_SITTINGS - 1} Sitzungen davor in Prozent, {wahlperiode}. Wahlperiode",
                [Column("Sitzung"), Column("Datum"), *(Column(group.name, numeric=True) for group in groups)], averages, wide=True)))
    return join(parts)


def _smallest(analysis: Beteiligung) -> str:
    """What one person weighs in the smallest group."""
    members, name = min((value.members, group.name) for group in analysis.groups for value in group.values if value is not None)
    weight = _share(100 / members).removesuffix(",0")
    return f"Kleine Gruppen schwanken stärker: In der {name} mit {members} Mitgliedern macht eine Person {weight} Prozentpunkte aus."


def page(analysis: Beteiligung | None, source: Source | None, dossiers: Collection[str]) -> Html:
    """``dossiers`` are the numbers of the Sitzungen with a Dossier in this build."""
    opening = lead("Welcher Anteil jeder Fraktion und Gruppe gibt in einer Sitzung mit namentlicher Abstimmung mindestens eine Stimme ab?")
    if analysis is None or source is None:
        body = join((opening, gap(
            "Keine Zahlen in diesem Build",
            "Diese Analyse liest ihre Zahlen aus dem Datenexport. Dieser Build enthält keinen." if source is None
            else "Der Datenexport dieses Builds enthält keine Zahlen zur Beteiligung an namentlichen Abstimmungen.",
            way_back=("Zu den Daten", href("../database.html")))))
    else:
        counted = [
            "Jede Person zählt je Sitzung einmal, mit ihrer ersten wie mit ihrer zehnten Stimme. Als Stimme zählen Ja, Nein und Enthaltung.",
            "Geteilt wird durch alle Mitglieder, die eine namentliche Abstimmung der Sitzung aufführt. Fraktionslose Abgeordnete sind nicht dargestellt.",
            f"Der Schnitt teilt die Summe der Mitglieder mit Stimme durch die Summe der Mitglieder, über {AVERAGE_SITTINGS} Sitzungen mit namentlicher Abstimmung. "
            f"Er beginnt mit der zehnten solchen Sitzung einer Wahlperiode. Der Wert einer Wahlperiode ist ebenso gerechnet, {_until(analysis)}.",
            "Gezählt sind die gespeicherten Abstimmungen. Fehlt eine, weil sie nicht abgerufen werden konnte, kann der Anteil der Sitzung zu niedrig sein.",
            _smallest(analysis),
        ]
        if analysis.by_votes is not None and analysis.by_votes[1] > analysis.by_votes[0]:
            one, several = analysis.by_votes
            counted.append(
                f"Mehr Abstimmungen geben mehr Gelegenheit: In Sitzungen mit einer namentlichen Abstimmung gaben {_share(one)} % der Mitglieder eine Stimme ab, "
                f"in Sitzungen mit drei oder mehr {_share(several)} %.")
        counted.append(
            "Das Protokoll führt in einer Anlage auf, wer entschuldigt war. Diese Liste wertet die Seite nicht aus, auch nicht als Summe, "
            "weil sich aus Summen und den veröffentlichten Stimmen auf einzelne Abgeordnete schließen lässt.")
        body = join((
            opening,
            prose([
                "Eine Stimme ist keine Anwesenheit: Wer keine abgab, kann im Saal gewesen sein, und wer eine abgab, danach gegangen. "
                "Sitzungen ohne namentliche Abstimmung haben keinen Punkt, ebenso Sitzungen, deren Abstimmungen nicht abgerufen werden konnten.",
                "Warum jemand nicht abgestimmt hat, steht nicht in diesen Zahlen. Gründe können zum Beispiel Krankheit, Mutterschutz oder eine Dienstreise sein.",
            ]),
            _SECTION.render(anchor="anteile", heading="Sitzung für Sitzung", body=join((
                chart_key([(DOTS, "eine Sitzung"), (CURVE, f"Schnitt von {AVERAGE_SITTINGS} Sitzungen"), ("ghost", "Schnitt der anderen Fraktionen und Gruppen")]),
                _chart(analysis),
                _NOTE.render(text="Neben jedem Namen steht der Wert der Wahlperiode (WP), der letzten, in der es die Fraktion oder Gruppe gab. "
                                  "Die Skala zeigt Prozent der Mitglieder. Senkrechte Linien trennen die Wahlperioden. "
                                  f"Der Datenexport reicht bis zur Sitzung {source.last} vom {format_date(source.last_day)}."),
                source_line(reference_slip(Reference(
                    f"{source.label}, Sitzungen {source.first} bis {source.last}, Abfrage {RECIPE}", href(f"../database.html#recipe-{RECIPE}-title"), in_words=True)))))),
            _SECTION.render(anchor="wahlperioden", heading="Die Wahlperioden im Vergleich", body=join((
                _terms(analysis), _NOTE.render(text="„keine“: In dieser Wahlperiode gab es keine Fraktion oder Gruppe dieses Namens.")))),
            _SECTION.render(anchor="werte", heading="Jede Sitzung", body=join((
                _sittings(analysis, dossiers), _NOTE.render(text="„keine“: Am Tag der Sitzung gab es keine Fraktion oder Gruppe dieses Namens. "
                                                                 f"„noch keiner“: Sie hatte in der Wahlperiode noch keine {AVERAGE_SITTINGS} solchen Sitzungen.")))),
            _SECTION.render(anchor="zaehlung", heading="So ist gezählt", body=prose([Bullets(counted)])),
        ))
    return shell.page(title=f"open-parlament · {TITLE}", heading=TITLE, body=body, depth=1, active="analysen",
                      back=("Analysen", "analysen/index.html"), stand=stand(source))
