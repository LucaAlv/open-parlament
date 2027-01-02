"""analysen/begriffe*.html: how often the Reden say the words of a topic, quarter
by quarter, and one page per topic with every Fraktion beside the others. Every
figure is a row of the recipes r14 to r16; ``analyses`` decides which may be
drawn as a line.

No page links these until the owner has decided that they may be read, and
each says that it is a draft (``DRAFT``)."""
from __future__ import annotations

from typing import Iterable, Mapping, NamedTuple, Sequence

import reden
import terms
from analyses import SHORT_QUARTER_SITTINGS, Analysis, Debate, Quarter, QuarterDebates, Rate, Series
from data_recipes import TERM_MINIMUM_WORDS, wahlperiode_sql
from render_html import format_count, format_date, format_int, listed_label_and_title, split_heading, subject_heading

from .. import shell
from ..common import fraktion_slug, slugify_document_number
from ..components.charts import FULL, SHORT, SHORT_THIN, THIN, Axis, Line, Panel, Point, chart_key, panels, steps
from ..components.lists import Bullets, folded_group, lead, prose
from ..components.provenance import Reference, gap, reference_slip, source_line
from ..components.tables import Column, data_table
from ..markup import Html, Template, Url, href, join
from .politikfelder import Source, stand

RECIPE, DEBATES_RECIPE, WORDS_RECIPE = "r14-begriffe-quartal", "r15-begriffe-debatten", "r16-begriffe-woerter"
MISSING_RECIPE = "r13-fehlende-reden"
OVERVIEW = "begriffe.html"

_SECTION = Template("anchor heading body", '<section id="{anchor}"><h2>{heading}</h2>{body}</section>')
_NOTE = Template("text", '<p class="note">{text}</p>')
_LINK = Template("target text", '<a href="{target}">{text}</a>')
_FEW = Template("value", '{value}<span class="few">*</span>')
_SQL = Template("sql", '<pre tabindex="0" role="region" aria-label="SQL-Abfrage"><code>{sql}</code></pre>')

DRAFT = "Entwurf: Diese Seiten sind noch nicht freigegeben. Außer diesen Entwürfen verweist keine Seite hierher."
_WORDS_NOT_VIEWS = "Gezählt sind Wörter, keine Haltungen: Wer ein Wort ablehnt, sagt es auch."
_UNIT = "Treffer je 10.000 Wörter"

def single_reden_sql(label: str) -> str:
    """Every Rede behind one point of a chart, for the downloaded database: also
    those without a hit, whose words are in the rate. The topic goes by the label
    r14 prints, since an export counted by other lists can have other ids."""
    return f"""SELECT p.document_number AS sitzung, p.date AS datum, m.display_name AS name,
       COALESCE(SUM(t.hits), 0) AS treffer, w.words AS woerter,
       GROUP_CONCAT(t.word || ' (' || t.hits || ')', ', ') AS gezaehlt, s.id AS rede
FROM {reden.REDEN_SQL}
JOIN protocols p ON p.id = s.protocol_id
JOIN mps m ON m.id = s.mp_id
LEFT JOIN parties pa ON pa.id = m.party_id
JOIN speech_words w ON w.speech_id = s.id
LEFT JOIN term_mentions t ON t.speech_id = s.id
  AND t.topic = (SELECT topic FROM term_patterns WHERE label = '{label.replace("'", "''")}')
WHERE {wahlperiode_sql("p")} = 20
  AND substr(p.date, 1, 10) BETWEEN '2024-10-01' AND '2024-12-31'
  AND {reden.GROUP_SQL} = 'SPD'
GROUP BY s.id
ORDER BY p.date, s.sequence;"""


class Figures(NamedTuple):
    """What the pages show: the analysis of r14, the debates and words per topic
    label, and whether ``lists`` are the ones the export counted by."""

    analysis: Analysis | None
    debates: Mapping[str, Sequence[QuarterDebates]]
    words: Mapping[str, Sequence[tuple[int, Sequence[tuple[str | None, Sequence[tuple[str, int]]]]]]]
    lists: terms.TermLists
    lists_counted: bool


def topic_file(topic: terms.Topic) -> str:
    return f"begriffe-{topic.id}.html"


def _number(value: float) -> str:
    # The recipe's own two decimals: rounding them again can name another tenth.
    return f"{value:.2f}".replace(".", ",")


def _quarter(quarter: Quarter | QuarterDebates) -> str:
    return f"{quarter.name or 'ohne Datum'} (WP {quarter.wahlperiode})"


def _group(name: str | None) -> str:
    return name or "ohne Angabe"


def _mark(quarter: Quarter) -> str:
    if quarter.short:
        return SHORT_THIN if quarter.thin else SHORT
    return THIN if quarter.thin else FULL


def _reading(quarter: Quarter, value: Rate | None) -> str:
    """A value as the tooltip says it, with what limits it."""
    if value is None:
        return "keine Rede"
    if not value.drawn:
        return f"nur {format_count(value.words, 'Wort', 'Wörter')}, Wert in der Tabelle"
    limits = [f"nur {format_count(quarter.sittings, 'Sitzung', 'Sitzungen')}"] if quarter.short else []
    if quarter.thin:
        limits.append("unvollständig")
    return f"{_number(value.rate)} je 10.000" + (f" ({', '.join(limits)})" if limits else "")


def _line(analysis: Analysis, series: Series) -> Line:
    return Line([None if value is None or not value.drawn else Point(value.rate, _mark(quarter))
                 for quarter, value in zip(analysis.periods, series.values)], analysis.joins(series))


def _axis(analysis: Analysis, lines: Iterable[Line]) -> Axis:
    first: dict[int, int] = {}
    for index, quarter in enumerate(analysis.periods):
        first.setdefault(quarter.wahlperiode, index)
    highest = max((point.value for line in lines for point in line.points if point is not None), default=1.0)
    return Axis([_quarter(quarter) for quarter in analysis.periods],
                [(index, (analysis.periods[index].name or "")[:4]) for index in first.values()], steps(highest), unit="")


def _panel(analysis: Analysis, series: Series, *, title: str | Html, what: str, table: str, colour: str, ghosts: Sequence[Line] = ()) -> Panel:
    index = analysis.latest(series)
    return Panel(
        title=title, line=_line(analysis, series), ghosts=ghosts,
        latest=None if index is None else (_number(series.values[index].rate), analysis.periods[index].name or ""),
        readings=[_reading(quarter, value) for quarter, value in zip(analysis.periods, series.values)],
        label=f"Liniendiagramm: {what}. Alle Werte stehen in der Tabelle „{table}“.", colour=colour)


def _key(analysis: Analysis, *, ghosts: bool) -> Html:
    marks = {_mark(quarter) for quarter in analysis.periods}
    shown = [(mark, text) for mark, text in (
        (FULL, "Quartal"), (THIN, "Quartal, von dem Teile fehlen"),
        (SHORT, f"unter {SHORT_QUARTER_SITTINGS} Sitzungen: nicht verbunden"),
        (SHORT_THIN, f"unter {SHORT_QUARTER_SITTINGS} Sitzungen, von denen Teile fehlen: nicht verbunden")) if mark in marks]
    return chart_key([*shown, ("ghost", "die übrigen Linien dieser Seite zum Vergleich")] if ghosts else shown)


def _recipe_href(recipe: str) -> Url:
    return href(f"../database.html#recipe-{recipe}-title")


def _source(source: Source, recipe: str) -> Html:
    return source_line(reference_slip(Reference(
        f"{source.label}, Sitzungen {source.first} bis {source.last}, Abfrage {recipe}",
        _recipe_href(recipe), in_words=True)))


def _page(*, title: str, body: Html, source: Source | None, back: tuple[str, str]) -> Html:
    return shell.page(title=f"open-parlament · {title}", heading=title, body=join((_NOTE.render(text=DRAFT), body)), depth=1,
                      active="analysen", back=back, stand=stand(source))


def _no_rows(source: Source | None) -> Html:
    return gap(
        "Keine Zahlen in diesem Build",
        "Diese Analyse liest ihre Zahlen aus dem Datenexport. Dieser Build enthält keinen." if source is None
        else "Der Datenexport dieses Builds enthält keine Reden, die sich einem Zeitraum zuordnen lassen.",
        way_back=("Zu den Daten", href("../database.html")))


def _cell(value: Rate | None) -> str | Html:
    if value is None:
        return "keine"
    return _number(value.rate) if value.drawn else _FEW.render(value=_number(value.rate))


def _values(caption: str, analysis: Analysis, columns: Sequence[tuple[str | Html, Series]]) -> Html:
    """One row per quarter, newest first."""
    return data_table(
        caption, [Column("Quartal"), *(Column(name, numeric=True) for name, _ in columns)],
        [[_quarter(analysis.periods[index]), *(_cell(series.values[index]) for _, series in columns)] for index in reversed(range(len(analysis.periods)))],
        wide=True)


def overview(figures: Figures, source: Source | None) -> Html:
    """analysen/begriffe.html"""
    title, back = "Begriffe im Plenum", ("Analysen", "analysen/index.html")
    opening = lead("Wie oft in den Reden des Bundestages Wörter zu einem Thema fallen, Quartal für Quartal.")
    pages = {topic.label: _LINK.render(target=href(topic_file(topic)), text=topic.label) for topic in figures.lists.topics}
    analysis = figures.analysis
    if analysis is None or source is None:
        return _page(title=title, source=source, back=back, body=join((opening, _no_rows(source), prose([Bullets(pages.values())]))))
    table = f"{_UNIT}, alle Reden im Plenum"
    lines = [_line(analysis, topic.plenary) for topic in analysis.topics]
    chart = panels(_axis(analysis, lines), (
        _panel(analysis, topic.plenary, title=pages.get(topic.name, topic.name), what=f"{_UNIT} zu {topic.name}, ganzes Plenum, je Quartal", table=table, colour="f-none")
        for topic in analysis.topics))
    return _page(title=title, source=source, back=back, body=join((
        opening,
        prose([
            f"{_WORDS_NOT_VIEWS} Jedes Thema ist eine kurze Liste von Wörtern, die auf seiner Seite steht. "
            "Die Themen lassen sich nicht der Größe nach vergleichen, denn die Listen sind verschieden lang und ihre Wörter verschieden häufig.",
        ]),
        _SECTION.render(anchor="anteile", heading="Alle Themen", body=join((
            _key(analysis, ghosts=False), chart,
            _NOTE.render(text=f"Die Skala zählt {_UNIT}. Senkrechte Linien trennen die Wahlperioden. Der Titel eines Feldes führt zum Vergleich der Fraktionen. "
                              f"Der Datenexport reicht bis zur Sitzung {source.last} vom {format_date(source.last_day)}."),
            _source(source, RECIPE)))),
        _SECTION.render(anchor="werte", heading="Alle Werte", body=_values(table, analysis, [(pages.get(topic.name, topic.name), topic.plenary) for topic in analysis.topics])),
        _SECTION.render(anchor="zeitraeume", heading="Zeiträume und Lücken", body=join((
            _NOTE.render(text=join(("Wie viele Reden in vorzeitig abbrechenden Protokolldateien fehlen, zählt je Jahr die Abfrage ",
                                    _LINK.render(target=_recipe_href(MISSING_RECIPE), text=MISSING_RECIPE), "."))),
            data_table(
            "Zeiträume: ein Quartal innerhalb einer Wahlperiode", [Column("Quartal"), Column("Sitzungen", numeric=True), Column("Was fehlt")],
            [[_quarter(quarter), quarter.sittings, prose([_missing(quarter)])] for quarter in reversed(analysis.periods)])))),
        _SECTION.render(anchor="zaehlung", heading="So ist gezählt", body=prose([Bullets((
            "Ein Wort ist eine Folge von Buchstaben und Ziffern. Ein Bindestrich trennt: „EU-Klimaziel“ enthält „Klimaziel“. Groß- und Kleinschreibung zählt nicht. „CO 2“ zählt als „CO2“.",
            "Ein Muster ist ein ganzes Wort oder, mit Stern, ein Wortanfang. Im Inneren eines Worts trifft es nie: „Geschäftsklimaindex“ zählt nicht zum Klima.",
            "Der Vergleichswert sind alle Wörter der Reden im selben Quartal, durch Leerzeichen getrennt gezählt; „EU-Klimaziel“ ist dort ein Wort.",
            "Fragen und Antworten in Fragestunden und Befragungen, Zwischenfragen, Kurzinterventionen und Zwischenrufe sind nicht gezählt. "
            "Die einleitenden Worte in einer Befragung der Bundesregierung zählen als Rede der Bundesregierung.",
            "Eine Rede über ein Thema ohne eines der Wörter zählt nicht. Die Listen erfassen nur, was in ihnen steht.",
        ))])),
    )))


def _missing(quarter: Quarter) -> str:
    """What a quarter lacks, in words."""
    parts = []
    if quarter.cut_sittings:
        parts.append(f"{format_count(quarter.cut_sittings, 'Protokolldatei', 'Protokolldateien')} {'bricht' if quarter.cut_sittings == 1 else 'brechen'} vorzeitig ab")
    if quarter.excluded_sittings:
        parts.append(f"{format_count(quarter.excluded_sittings, 'Sitzung', 'Sitzungen')} {'ist' if quarter.excluded_sittings == 1 else 'sind'} ausgeschlossen")
    if quarter.withheld_percent:
        parts.append(f"{_number(quarter.withheld_percent)} % der Wörter sind zurückgehalten")
    if quarter.short:
        parts.append(f"nur {format_count(quarter.sittings, 'Sitzung', 'Sitzungen')}, einzelne Debatten bestimmen die Werte")
    return "; ".join(parts) or "nichts bekannt"


def _debate(debate: Debate, places: Mapping[str, tuple[str, int]]) -> Html:
    subject = subject_heading(debate.heading)
    label, title = listed_label_and_title({"top_id": debate.label, "heading": subject})
    heading = split_heading(subject)
    text = heading.subject or title or label or "ohne Titel"
    place = places.get(debate.key)
    name = text if place is None else _LINK.render(
        target=href(f"../protocols/plenarprotokoll-{slugify_document_number(place[0])}.html#top-{place[1]}"), text=text)
    # A title is the wording of whoever tabled the Antrag, so the procedure says who.
    return join((name, f" ({format_int(debate.reden)})", f" · {heading.context}" if heading.context else ""))


def _debates(quarters: Sequence[QuarterDebates], places: Mapping[str, tuple[str, int]], source: Source) -> Html:
    return _SECTION.render(anchor="debatten", heading="Die Debatten dahinter", body=join((
        _NOTE.render(text="Für jedes Quartal und jede Gruppe die Tagesordnungspunkte, in denen sie die Wörter am häufigsten sagt, höchstens drei. "
                          "In Klammern stehen die Treffer. Ein Titel mit Link führt an die Stelle im Dossier der Sitzung."),
        *(folded_group(_quarter(quarter), data_table(
            f"Debatten mit den meisten Treffern, {_quarter(quarter)}", [Column("Gruppe"), Column("Tagesordnungspunkte")],
            [[_group(group), prose([Bullets(_debate(debate, places) for debate in found)])] for group, found in quarter.groups]), is_open=index == 0)
          for index, quarter in enumerate(quarters)),
        _source(source, DEBATES_RECIPE))))


def _list(topic: terms.Topic, counted: bool) -> Html:
    if not counted:
        return prose(["Diese Zahlen kommen aus einem Datenexport mit einer anderen Fassung der Wörterlisten. Seine Liste steht im Download in der Tabelle term_patterns."])
    paragraphs = [f"Es zählen: {', '.join(topic.include)}."]
    if topic.without:
        paragraphs.append(f"Ausgenommen sind: {', '.join(topic.without)}.")
    return prose([*paragraphs, "Ein Stern steht für jede Fortsetzung des Worts."])


def topic_page(topic: terms.Topic, figures: Figures, source: Source | None, places: Mapping[str, tuple[str, int]]) -> Html:
    """analysen/begriffe-<id>.html. ``places`` holds the Tagesordnungspunkte with a Dossier in this build."""
    back = ("Begriffe im Plenum", f"analysen/{OVERVIEW}")
    analysis = figures.analysis
    found = None if analysis is None else analysis.topic(topic.label)
    if analysis is None or source is None or found is None:
        return _page(title=topic.label, source=source, back=back, body=_no_rows(source))
    table = f"{_UNIT} zu {topic.label}"
    shown = (found.plenary, *found.panels)
    lines = [_line(analysis, series) for series in shown]
    chart = panels(_axis(analysis, lines), (
        _panel(analysis, series, title=series.name or "Ganzes Plenum", what=f"{_UNIT} zu {topic.label}, {series.name or 'ganzes Plenum'}, je Quartal", table=table,
               colour=f"f-{fraktion_slug(series.name or '')}", ghosts=[line for other, line in enumerate(lines) if other != index])
        for index, series in enumerate(shown)))
    words = join(folded_group(f"{wahlperiode}. Wahlperiode", data_table(
        f"Die häufigsten Wörter jeder Gruppe, {wahlperiode}. Wahlperiode", [Column("Gruppe"), Column("Wörter und Treffer")],
        [[_group(group), prose([", ".join(f"{word} ({format_int(hits)})" for word, hits in used)])] for group, used in groups]), is_open=index == 0)
        for index, (wahlperiode, groups) in enumerate(figures.words.get(topic.label, ())))
    return _page(title=topic.label, source=source, back=back, body=join((
        lead(f"Wie oft die Reden jeder Fraktion und Gruppe Wörter zu {topic.label} enthalten."),
        prose([f"{_WORDS_NOT_VIEWS} Ein hoher Wert heißt, dass eine Gruppe diese Wörter oft sagt, nicht, was sie will."]),
        _SECTION.render(anchor="woerter", heading="Wer welches Wort sagt", body=join((
            _NOTE.render(text="Dieselbe Sache heißt nicht bei allen gleich. Die Liste soll die Wörter aller Seiten enthalten; hier stehen die häufigsten jeder Gruppe, höchstens zehn."),
            words, _source(source, WORDS_RECIPE)))),
        _SECTION.render(anchor="anteile", heading="Quartal für Quartal", body=join((
            _key(analysis, ghosts=True), chart,
            _NOTE.render(text=f"Die Skala zählt {_UNIT} der Gruppe; auf den Seiten anderer Themen kann sie anders reichen. Senkrechte Linien trennen die Wahlperioden. "
                              "Wer für die Bundesregierung spricht, zählt dort und nicht bei der eigenen Fraktion. "
                              f"Quartale, in denen eine Gruppe unter {format_int(TERM_MINIMUM_WORDS)} Wörter sprach, stehen nur in der Tabelle."),
            _source(source, RECIPE)))),
        _debates(figures.debates.get(topic.label, ()), places, source),
        _SECTION.render(anchor="werte", heading="Alle Werte", body=join((
            _values(table, analysis, [("Ganzes Plenum", found.plenary), *((_group(series.name), series) for series in found.groups)]),
            _NOTE.render(text=join((f"* unter {format_int(TERM_MINIMUM_WORDS)} Wörter der Gruppe im Quartal; wenige Reden bestimmen den Wert. „keine“: Die Gruppe hielt keine Rede. "
                                    "Was den Quartalen fehlt, steht unter ", _LINK.render(target=href(f"{OVERVIEW}#zeitraeume"), text="Zeiträume und Lücken"), ".")))))),
        _SECTION.render(anchor="liste", heading="Die Wörterliste", body=_list(topic, figures.lists_counted)),
        _SECTION.render(anchor="abfrage", heading="Jede einzelne Rede", body=join((
            prose([join(("Die ", _LINK.render(target=href("../database.html"), text="SQLite-Datei"),
                         " enthält jeden Treffer mit seiner Rede. Diese Abfrage listet alle Reden hinter einem Wert, auch die ohne Treffer: Die Summe der Treffer, geteilt durch die Summe der Wörter, mal 10.000 ergibt den Wert. Wahlperiode, Zeitraum und Fraktion lassen sich ändern."))]),
            _SQL.render(sql=single_reden_sql(topic.label))))),
    )))
