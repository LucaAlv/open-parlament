"""analysen/politikfelder*.html: how the Reden of the plenary spread over the
Politikfelder, year by year, and one page per Politikfeld with every Fraktion
beside the others. Every share is a row of recipe r7-politikfelder-jahre;
``analyses`` decides which may be drawn as a line."""
from __future__ import annotations

import re
from typing import Iterable, Mapping, NamedTuple, Sequence

import politikfelder
from analyses import FEW_REDEN, SHORT_PERIOD_SITTINGS, Analysis, Debate, Period, PeriodDebates, Series, Topic, Value
from render_html import format_count, format_date, format_int, listed_label_and_title, split_heading

from .. import shell
from ..common import fraktion_slug, slugify_document_number
from ..components.charts import FULL, SHORT, SHORT_THIN, THIN, Axis, Line, Panel, Point, chart_key, mark_icon, panels, steps
from ..components.lists import Bullets, Row, folded_group, lead, prose, rows as listed
from ..components.provenance import Reference, gap, reference_slip, source_line
from ..components.tables import Column, data_table
from ..markup import Html, Template, Url, href, join

RECIPE = "r7-politikfelder-jahre"
DEBATES_RECIPE = "r12-politikfelder-debatten"
MISSING_RECIPE = "r13-fehlende-reden"
OVERVIEW = "politikfelder.html"
#: Every topic with a page, those without a Rede included, so no link breaks.
TOPICS = (*sorted(politikfelder.POLITIKFELDER), politikfelder.UNTAGGED)

_SECTION = Template("anchor heading body", '<section id="{anchor}"><h2>{heading}</h2>{body}</section>')
_NOTE = Template("text", '<p class="note">{text}</p>')
_LINK = Template("target text", '<a href="{target}">{text}</a>')
_COLUMN = Template("mark year wahlperiode", '<span class="period-head">{mark}{year} <span class="period-wp">WP {wahlperiode}</span></span>')
# The star hangs beside the figure, so the commas of a column stay in line.
_FEW = Template("value", '{value}<span class="few">*</span>')
_TOPIC_LINKS = Template("items", '<ul class="topic-links">{items}</ul>')
_TOPIC_LINK = Template("target text", '<li><a href="{target}">{text}</a></li>')


class Source(NamedTuple):
    """The export the rows came from: its name, and its first and last Sitzung."""

    label: str
    first: str
    last: str
    last_day: str
    local: bool

    @property
    def newest(self) -> shell.Sitting:
        return shell.Sitting(self.last, self.last_day[:10])


def stand(source: Source | None) -> Html:
    return shell.stand_line(None) if source is None else shell.stand_line(source.newest, None if source.local else source.label)


def topic_label(name: str) -> str:
    return "Ohne Politikfeld" if name == politikfelder.UNTAGGED else name


def topic_file(name: str) -> str:
    text = topic_label(name).lower()
    for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(umlaut, plain)
    return f"politikfelder-{re.sub(r'[^a-z0-9]+', '-', text).strip('-')}.html"


# ---------------------------------------------------------------------------
# Words and marks for periods and values
# ---------------------------------------------------------------------------


def _share(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _year(period: Period) -> str:
    """Never through ``format_int``, which would print 2.026."""
    return "ohne Datum" if period.year is None else str(period.year)


def _period_name(period: Period) -> str:
    return f"{_year(period)} (WP {period.wahlperiode})"


def _mark(period: Period) -> str:
    if period.short:
        return SHORT_THIN if period.thin else SHORT
    return THIN if period.thin else FULL


def missing(period: Period) -> str:
    """What a period lacks, in words."""
    parts = []
    if period.cut_sittings:
        verb = "bricht" if period.cut_sittings == 1 else "brechen"
        lacks = period.missing
        lost = "dort fehlt das Ende des Tages" if lacks is None or not lacks.count else (
            f"dort {'fehlt' if lacks.count == 1 else 'fehlen'} {'mindestens ' if lacks.floor else ''}"
            f"{format_count(lacks.count, 'Rede', 'Reden')} vom Ende des Tages")
        parts.append(f"{format_count(period.cut_sittings, 'Protokolldatei', 'Protokolldateien')} {verb} vorzeitig ab, {lost}")
    if period.excluded_sittings:
        verb = "ist" if period.excluded_sittings == 1 else "sind"
        parts.append(f"{format_count(period.excluded_sittings, 'Sitzung', 'Sitzungen')} {verb} ausgeschlossen")
    if period.withheld_percent:
        # r7's own two decimals: rounding them again can name another tenth.
        parts.append(f"{period.withheld_percent:.2f}".replace(".", ",") + " % der Wörter sind zurückgehalten")
    if period.short:
        parts.append(f"nur {format_count(period.sittings, 'Sitzung', 'Sitzungen')}, einzelne Debatten bestimmen die Anteile")
    return "; ".join(parts) or "nichts bekannt"


def _reading(period: Period, value: Value | None) -> str:
    """A value as the tooltip says it, with what limits it."""
    if value is None:
        return "keine Rede"
    if not value.drawn:
        return f"nur {format_count(value.group_reden, 'Rede', 'Reden')}, Wert in der Tabelle"
    limits = []
    if period.short:
        limits.append(f"nur {format_count(period.sittings, 'Sitzung', 'Sitzungen')}")
    if period.thin:
        limits.append("unvollständig")
    return f"{_share(value.share)} %" + (f" ({', '.join(limits)})" if limits else "")


# ---------------------------------------------------------------------------
# The chart
# ---------------------------------------------------------------------------


def _line(analysis: Analysis, series: Series) -> Line:
    return Line(
        [None if value is None or not value.drawn else Point(value.share, _mark(period))
         for period, value in zip(analysis.periods, series.values)],
        analysis.joins(series),
    )


def _latest(analysis: Analysis, series: Series) -> tuple[str, str] | None:
    index = analysis.latest(series)
    value = None if index is None else series.values[index]
    if index is None or value is None:
        return None
    return f"{_share(value.share)} %", _year(analysis.periods[index])


def _axis(analysis: Analysis, lines: Iterable[Line]) -> Axis:
    first: dict[int, int] = {}
    for index, period in enumerate(analysis.periods):
        first.setdefault(period.wahlperiode, index)
    highest = max((point.value for line in lines for point in line.points if point is not None), default=1.0)
    return Axis(
        [_period_name(period) for period in analysis.periods],
        [(index, str(analysis.periods[index].year or "")) for index in first.values()],
        steps(highest),
    )


def _beside(analysis: Analysis, series: Series, plenary: Series) -> str:
    """The plenary's share in the group's latest year, where that is not the
    newest one: two years beside each other are no comparison."""
    index, newest = analysis.latest(series), analysis.latest(plenary)
    value = None if index is None else plenary.values[index]
    return "" if value is None or index == newest else f"Plenum {_share(value.share)} %"


def _panel(analysis: Analysis, series: Series, *, title: str | Html, what: str, table: str, colour: str, ghosts: Sequence[Line] = (),
           beside: str = "") -> Panel:
    return Panel(
        title=title,
        line=_line(analysis, series),
        ghosts=ghosts,
        latest=_latest(analysis, series),
        readings=[_reading(period, value) for period, value in zip(analysis.periods, series.values)],
        label=f"Liniendiagramm: {what}. Alle Werte stehen in der Tabelle „{table}“.",
        colour=colour,
        beside=beside,
    )


def _key(analysis: Analysis, *, ghosts: bool) -> Html:
    marks = {_mark(period) for period in analysis.periods}
    items = [(FULL, "Jahr"), (THIN, "Jahr, von dem Teile fehlen"),
             (SHORT, f"unter {SHORT_PERIOD_SITTINGS} Sitzungen: nicht verbunden, weil einzelne Debatten den Anteil bestimmen"),
             (SHORT_THIN, f"unter {SHORT_PERIOD_SITTINGS} Sitzungen, von denen Teile fehlen: nicht verbunden")]
    shown = [(mark, text) for mark, text in items if mark in marks]
    return chart_key([*shown, ("ghost", "die übrigen Linien dieser Seite zum Vergleich")] if ghosts else shown)


# ---------------------------------------------------------------------------
# Tables, newest period first
# ---------------------------------------------------------------------------


def _columns(name: str, analysis: Analysis) -> list[Column]:
    return [Column(name)] + [
        Column(_COLUMN.render(
            mark=mark_icon(_mark(period)) if _mark(period) != FULL else "", year=_year(period), wahlperiode=period.wahlperiode), numeric=True)
        for period in reversed(analysis.periods)
    ]


def _share_cells(series: Series) -> list[str | Html]:
    return ["keine" if value is None else _share(value.share) if value.drawn else _FEW.render(value=_share(value.share))
            for value in reversed(series.values)]


def _count_cells(series: Series) -> list[str]:
    return ["keine" if value is None else f"{format_int(value.reden)} von {format_int(value.group_reden)}" for value in reversed(series.values)]


def _sachgebiete(name: str) -> list[str]:
    return [label for label, field in politikfelder.SACHGEBIET_TO_POLITIKFELD.items() if field == name]


def _group_name(series: Series) -> str:
    return series.name or "ohne Angabe"


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

_COUNTING = (
    "Gezählt ist die Länge der Reden in Zeichen, nicht die Redezeit. Eine Rede zählt zum Politikfeld ihres Tagesordnungspunkts; "
    "hat er mehrere, wird sie zu gleichen Teilen aufgeteilt. Alle Politikfelder zusammen ergeben mit den Reden ohne Politikfeld 100 %."
)
_WHO_SET_IT = "Wer ein Thema auf die Tagesordnung gesetzt hat, zeigen die Zahlen nicht."
_OPENING_DEBATE = "Die Aussprache zum Regierungsprogramm am Anfang einer Wahlperiode behandelt alle Themen und steht unter „Ohne Politikfeld“."
_FEWER_REDEN = "Bundesregierung und Gruppen halten viel weniger Reden; bei ihnen verschieben schon einzelne Debatten den Anteil."
_BEFRAGUNG = (
    "Die einleitenden Worte in einer Befragung der Bundesregierung zählen als Rede der Bundesregierung und haben kein Politikfeld. "
    "Das hebt ihren Anteil auf dieser Seite. Gruppen halten wenige Reden; bei ihnen verschieben schon einzelne Debatten den Anteil."
)
_COUNTED_REDEN = (
    "Gezählt sind hier Reden, nicht Zeichen, und eine Rede zählt in jedem Politikfeld ihres Tagesordnungspunkts ganz. "
    "Aus diesen Zahlen ergeben sich deshalb andere Anteile als oben, meist höhere."
)
_COUNTED_UNTAGGED = "Gezählt sind hier Reden, nicht Zeichen. Aus diesen Zahlen ergeben sich deshalb andere Anteile als oben."
_AGENDA = "Die Linien zeigen, was auf der Tagesordnung stand. Was jemand dazu gesagt oder gewollt hat, zeigen sie nicht."


def _page(*, title: str, heading: str, body: Html, source: Source | None, back: tuple[str, str]) -> Html:
    return shell.page(
        title=f"open-parlament · {title}", heading=heading, body=body, depth=1, active="analysen", back=back,
        stand=stand(source),
    )


def _no_rows(source: Source | None) -> Html:
    return gap(
        "Keine Zahlen in diesem Build",
        "Diese Analyse liest ihre Zahlen aus dem Datenexport. Dieser Build enthält keinen." if source is None
        else "Der Datenexport dieses Builds enthält keine Reden, die sich einem Zeitraum zuordnen lassen.",
        way_back=("Zu den Daten", href("../database.html")),
    )


def _recipe_href(recipe: str) -> Url:
    return href(f"../database.html#recipe-{recipe}-title")


def _source(source: Source, recipe: str = RECIPE) -> Html:
    return source_line(reference_slip(Reference(
        f"{source.label}, Sitzungen {source.first} bis {source.last}, Abfrage {recipe}", _recipe_href(recipe), in_words=True)))


def _newest_note(analysis: Analysis, source: Source) -> Html:
    """The newest year is still running or lacks parts, and it is the one a reader looks at first."""
    period = analysis.periods[-1]
    end = f"bis zur Sitzung {source.last} vom {format_date(source.last_day)}."
    # Sitzungen without a Rede have no period of their own.
    if (str(period.wahlperiode), _year(period)) == (source.last.partition("/")[0], source.last_day[:4]):
        text = f"{_period_name(period)} reicht {end}"
    else:
        text = f"Der neueste Zeitraum mit Reden ist {_period_name(period)}, der Datenexport reicht {end}"
    if period.thin or period.short:
        counted = next(value.group_reden for topic in analysis.topics for value in topic.plenary.values[-1:] if value is not None)
        text += f" {missing(period)}. Gezählt sind {format_count(counted, 'Rede', 'Reden')}."
    return _NOTE.render(text=text)


def _periods_table(analysis: Analysis, *, missing_known: bool) -> Html:
    note = join(("Wie viele Reden in vorzeitig abbrechenden Protokolldateien fehlen, zählt die Abfrage ",
                 _LINK.render(target=_recipe_href(MISSING_RECIPE), text=MISSING_RECIPE), ".")) if missing_known else (
        "Wie viele Reden in vorzeitig abbrechenden Protokolldateien fehlen, steht in diesem Datenexport nicht als Abfrage.")
    return join((_NOTE.render(text=note), data_table(
        "Zeiträume: ein Kalenderjahr innerhalb einer Wahlperiode",
        [Column("Zeitraum"), Column("Sitzungen", numeric=True), Column("Was fehlt")],
        [[_period_name(period), period.sittings, missing(period)] for period in reversed(analysis.periods)],
    )))


# ---------------------------------------------------------------------------
# The debates behind a value
# ---------------------------------------------------------------------------


def _debate_row(debate: Debate, positions: Mapping[str, int]) -> Row:
    """``positions`` says how many Tagesordnungspunkte each Dossier of this build
    has: the rows can come from a release with others."""
    heading = split_heading(debate.heading)
    label, title = listed_label_and_title({"top_id": debate.label, "heading": debate.heading})
    dossier = f"../protocols/plenarprotokoll-{slugify_document_number(debate.sitting)}.html#top-{debate.position}"
    return Row(
        date=debate.date,
        title=heading.subject or title,
        target=href(dossier) if 1 <= debate.position <= positions.get(debate.sitting, 0) else None,
        details=_NOTE.render(text=" · ".join(part for part in (
            f"{_share(debate.percent)} %", format_count(debate.reden, "Rede", "Reden"), f"Sitzung {debate.sitting}", label, heading.context) if part)),
    )


def _debates_title(period: PeriodDebates) -> str:
    name = f"{'ohne Datum' if period.year is None else period.year} (WP {period.wahlperiode})"
    shown = len(period.debates)
    if shown == period.total:
        return f"{name}: {format_count(shown, 'Tagesordnungspunkt', 'Tagesordnungspunkte')}"
    return f"{name}: {'der größte' if shown == 1 else f'die {shown} größten'} von {format_int(period.total)} Tagesordnungspunkten"


def _debates(label: str, periods: Sequence[PeriodDebates] | None, positions: Mapping[str, int], source: Source) -> Html:
    """``periods`` is None where the export has no such query."""
    if periods is None:
        body = _NOTE.render(text="Dieser Datenexport enthält die Liste der Debatten nicht.")
    else:
        body = join((
            _NOTE.render(text=(
                f"Die Tagesordnungspunkte mit dem meisten Text zu {label}, für jeden Zeitraum. Der Prozentwert ist ihr Anteil am Text aller Reden, "
                "die in diesem Zeitraum zu diesem Politikfeld zählen, von allen Fraktionen, Gruppen und der Bundesregierung zusammen. "
                "Der Titel führt an die Stelle im Dossier der Sitzung.")),
            *(folded_group(_debates_title(period), listed((_debate_row(debate, positions) for debate in period.debates), level=4), is_open=index == 0)
              for index, period in enumerate(periods)),
            _source(source, DEBATES_RECIPE)))
    return _SECTION.render(anchor="debatten", heading="Die größten Debatten", body=body)


def overview(analysis: Analysis | None, source: Source | None, *, missing_known: bool = False) -> Html:
    """analysen/politikfelder.html"""
    opening = lead("Welcher Anteil der Reden im Bundestag auf welches Politikfeld entfällt, für jedes Jahr in den Daten.")
    if analysis is None or source is None:
        links = _TOPIC_LINKS.render(items=join(_TOPIC_LINK.render(target=href(topic_file(name)), text=topic_label(name)) for name in TOPICS))
        return _page(title="Politikfelder im Plenum", heading="Politikfelder im Plenum", source=source, back=("Analysen", "analysen/index.html"),
                     body=join((opening, _no_rows(source), links)))
    table = "Anteil je Politikfeld in Prozent"
    lines = [_line(analysis, topic.plenary) for topic in analysis.topics]
    chart = panels(_axis(analysis, lines), (
        _panel(analysis, topic.plenary, title=_LINK.render(target=href(topic_file(topic.name)), text=topic_label(topic.name)),
               what=f"Anteil von {topic_label(topic.name)} an allen Reden je Jahr", table=table, colour="f-none")
        for topic in analysis.topics))
    values = data_table(
        table, _columns("Politikfeld", analysis),
        [[_LINK.render(target=href(topic_file(topic.name)), text=topic_label(topic.name)), *_share_cells(topic.plenary)] for topic in analysis.topics], wide=True)
    return _page(
        title="Politikfelder im Plenum", heading="Politikfelder im Plenum", source=source, back=("Analysen", "analysen/index.html"),
        body=join((
            opening,
            prose([_COUNTING, _AGENDA]),
            _SECTION.render(anchor="anteile", heading="Anteil je Politikfeld", body=join((
                _newest_note(analysis, source),
                _NOTE.render(text=f"{_OPENING_DEBATE} In diesen Jahren sind die Anteile der Politikfelder zu niedrig."),
                _key(analysis, ghosts=False), chart,
                _NOTE.render(text="Senkrechte Linien trennen die Wahlperioden. Der Titel eines Feldes führt zum Vergleich der Fraktionen."),
                _source(source)))),
            _SECTION.render(anchor="fraktionen", heading="Fraktionen und Gruppen im Vergleich", body=_comparison(analysis)),
            _SECTION.render(anchor="werte", heading="Alle Werte", body=values),
            _SECTION.render(anchor="zeitraeume", heading="Zeiträume und Lücken", body=_periods_table(analysis, missing_known=missing_known)),
            _method(analysis),
        )),
    )


def _comparison(analysis: Analysis) -> Html:
    paragraphs = [
        "Eigene Schwerpunkte einer Fraktion lassen sich aus diesen Anteilen kaum ablesen, denn alle sprechen zur selben Tagesordnung. "
        + _WHO_SET_IT,
    ]
    if analysis.distance is not None:
        paragraphs.append(
            "Zwischen dem Anteil einer Fraktion oder Gruppe und dem des ganzen Plenums liegen im Median "
            f"{_share(analysis.distance.median)} Prozentpunkte, in neun von zehn Fällen höchstens {_share(analysis.distance.nine_in_ten)}. "
            f"Verglichen sind {format_int(analysis.distance.count)} Anteile: jedes Politikfeld in jedem Jahr mit mindestens {SHORT_PERIOD_SITTINGS} "
            f"Sitzungen, für jede Fraktion und Gruppe mit mindestens {FEW_REDEN} Reden in diesem Jahr. "
            "Die Bundesregierung ist nicht dabei.")
    paragraphs.append("Die Seite eines Politikfelds zeigt alle nebeneinander.")
    return prose(paragraphs)


def _twice(analysis: Analysis) -> list[str]:
    """The years with two periods, one in each of two Wahlperioden."""
    years = [period.year for period in analysis.periods if period.year is not None]
    return [str(year) for year in sorted(set(years)) if years.count(year) > 1]


def _method(analysis: Analysis) -> Html:
    twice = _twice(analysis)
    split = () if not twice else (
        f"{' und '.join((', '.join(twice[:-1]), twice[-1])) if len(twice) > 1 else twice[0]} {'liegen' if len(twice) > 1 else 'liegt'} "
        f"in zwei Wahlperioden und {'stehen' if len(twice) > 1 else 'steht'} deshalb zweimal da.",)
    return _SECTION.render(anchor="zaehlung", heading="So ist gezählt", body=join((prose([Bullets((
        "Das Politikfeld ordnet diese Website jedem Tagesordnungspunkt nach festen Regeln zu: meist aus dem Sachgebiet, das die "
        "Parlamentsdokumentation (DIP) für seine Vorgänge nennt, bei Haushaltsdebatten aus dem Einzelplan. "
        "Der Haushalt des Wirtschaftsministeriums zählt zum Beispiel zu Wirtschaft & Finanzen und zu Energie & Klima.",
        f"„Ohne Politikfeld“ heißt, dass die Regeln keines fanden. {_OPENING_DEBATE} Steigt dieser Anteil, fehlen die Reden bei den anderen Feldern.",
        "Ein kleiner Anteil heißt nicht, dass ein Thema im Bundestag unwichtig war: Ausschüsse, schriftliche Anfragen, Fragen und Antworten in "
        "Fragestunde und Regierungsbefragung, Zwischenfragen, Kurzinterventionen und Reden, die nur zu Protokoll gegeben wurden, sind nicht gezählt.",
        *split,
    ))]), data_table(
        "Was zu welchem Politikfeld zählt", [Column("Politikfeld"), Column("Sachgebiete des DIP")],
        [[name, "; ".join(_sachgebiete(name))] for name in TOPICS if name != politikfelder.UNTAGGED]),
    )))


def _contents(name: str) -> str:
    """What counts for a Politikfeld, in the DIP's own words."""
    if name == politikfelder.UNTAGGED:
        return ("Das ist vor allem die Aussprache zum Regierungsprogramm am Anfang einer Wahlperiode, die alle Themen behandelt, "
                "dazu Befragungen der Bundesregierung und einzelne Debatten.")
    labels = [f"„{label}“" for label in _sachgebiete(name)]
    if len(labels) == 1:
        return f"Dazu zählt das DIP-Sachgebiet {labels[0]}."
    return f"Dazu zählen die DIP-Sachgebiete {', '.join(labels[:-1])} und {labels[-1]}."


def topic_page(name: str, analysis: Analysis | None, source: Source | None, *, debates: Sequence[PeriodDebates] | None = None,
               positions: Mapping[str, int] | None = None) -> Html:
    """analysen/politikfelder-<slug>.html. ``debates`` is None where the export
    has no such query; ``positions`` as ``_debate_row`` reads them."""
    label = topic_label(name)
    topic = None if analysis is None else analysis.topic(name)
    back = ("Politikfelder im Plenum", f"analysen/{OVERVIEW}")
    if analysis is None or source is None:
        return _page(title=label, heading=label, source=source, back=back, body=_no_rows(source))
    if topic is None:
        return _page(title=label, heading=label, source=source, back=back, body=gap(
            "Keine Reden zu diesem Politikfeld", "Kein Tagesordnungspunkt in diesem Datenexport hat dieses Politikfeld.",
            way_back=("Zu den anderen Politikfeldern", href(OVERVIEW))))
    return _page(title=label, heading=label, source=source, back=back, body=_topic_body(topic, label, analysis, source, _debates(label, debates, positions or {}, source)))


def _topic_body(topic: Topic, label: str, analysis: Analysis, source: Source, debates: Html) -> Html:
    table = f"Anteil von {label} an den Reden jeder Gruppe in Prozent"
    shown = (topic.plenary, *topic.panels)
    lines = [_line(analysis, series) for series in shown]
    axis = _axis(analysis, lines)
    chart = panels(axis, (
        _panel(analysis, series, title=series.name or "Ganzes Plenum", table=table,
               what=f"Anteil von {label} an den Reden, {series.name or 'ganzes Plenum'}, je Jahr",
               colour=f"f-{fraktion_slug(series.name or '')}", ghosts=[line for other, line in enumerate(lines) if other != index],
               beside=_beside(analysis, series, topic.plenary))
        for index, series in enumerate(shown)))

    def rows(cells: Mapping[str, object] | object) -> list[list[str | Html]]:
        return [["Ganzes Plenum", *cells(topic.plenary)], *([_group_name(series), *cells(series)] for series in topic.groups)]

    return join((
        lead(f"Welcher Anteil der Reden jeder Fraktion und Gruppe auf {label} entfällt." if topic.name != politikfelder.UNTAGGED
             else "Welcher Anteil der Reden jeder Fraktion und Gruppe zu Tagesordnungspunkten gehört, für die kein Politikfeld gefunden wurde."),
        prose([
            _contents(topic.name),
            f"Alle sprechen zur selben Tagesordnung, darum liegen die Linien der Fraktionen dicht beieinander. {_WHO_SET_IT} Ein höherer Anteil "
            "heißt, dass mehr vom Text der eigenen Reden auf diese Tagesordnungspunkte entfiel, nicht, dass eine Fraktion das Thema wichtiger nimmt.",
            _FEWER_REDEN if topic.name != politikfelder.UNTAGGED else _BEFRAGUNG,
        ]),
        _SECTION.render(anchor="anteile", heading="Anteil an den eigenen Reden", body=join((
            _newest_note(analysis, source), _key(analysis, ghosts=True), chart, _NOTE.render(text=_COUNTING),
            _NOTE.render(text=(
                f"Die Skala reicht auf dieser Seite bis {axis.steps[-1]} %, auf den Seiten anderer Politikfelder kann sie anders sein. "
                "Senkrechte Linien trennen die Wahlperioden. Wer für die Bundesregierung spricht, auch als Staatssekretärin oder Staatssekretär, zählt dort und nicht bei der eigenen Fraktion. "
                f"Jahre, in denen eine Gruppe unter {FEW_REDEN} Reden hielt, stehen nur in der Tabelle.")),
            _source(source)))),
        debates,
        _SECTION.render(anchor="werte", heading="Alle Werte", body=join((
            data_table(table, _columns("Gruppe", analysis), rows(_share_cells), wide=True),
            _NOTE.render(text=f"* unter {FEW_REDEN} Reden der Gruppe in diesem Zeitraum; eine einzelne Debatte verschiebt den Anteil um Punkte. "
                              "„keine“: Die Gruppe hielt in diesem Zeitraum keine Rede."),
            _NOTE.render(text=_COUNTED_REDEN if topic.name != politikfelder.UNTAGGED else _COUNTED_UNTAGGED),
            data_table(f"Reden zu {label}, von allen Reden der Gruppe", _columns("Gruppe", analysis), rows(_count_cells), wide=True),
            _NOTE.render(text=join(("Was den Zeiträumen fehlt, steht unter ", _LINK.render(target=href(f"{OVERVIEW}#zeitraeume"), text="Zeiträume und Lücken"), "."))),
        ))),
    ))
