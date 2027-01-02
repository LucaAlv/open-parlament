"""index.html, the door to both angles: the newest vote, one question of an analysis, and below them
the latest Sitzungswoche and Sitzung (DESIGN.md "Home"). ``build_site.read_sitting_rows`` reads the rows."""
from __future__ import annotations

from datetime import date
from typing import Any, Mapping, Sequence

import politikfelder as politikfeld_rules
import sitting_coverage
import sitzungskalender
import weekly
from analyses import SHORT_PERIOD_SITTINGS, Analysis, Topic
from render_html import format_count, format_date
from site_store import StoredSitting

from .. import arrival, shell
from ..common import dossier_path
from ..components.doors import Spark, door, doors, sparks
from ..components.lists import Row, rows
from ..components.provenance import gap
from ..markup import Html, Template, href, join
from . import politikfelder

DATA_NOTE = "Das XML-Protokoll gilt als maßgeblich."
_CUT = "Die Protokolldatei endet vorzeitig; was danach kam, ist nicht mitgezählt."

_SECTION = Template("body", '<section id="zuletzt" class="stack"><h2>Zuletzt</h2>{body}</section>')
_NOTE = Template("text", '<p class="note">{text}</p>')
_NOTES = Template("notes", "<div>{notes}</div>")
_QUESTION = Template("target text", '<h3 class="door-lead"><a href="{target}">{text}</a></h3>')
_DATASET = Template("target holds", '<p><a href="{target}">Zum Datensatz: {holds} und SQL-Abfragen</a></p>')


def _analysis_lead(analysis: Analysis | None, source: politikfelder.Source | None) -> Html:
    """The question with a line for every Fraktion. The Politikfeld is the one with the largest share of
    all Reden in the newest year of at least 20 Sitzungen, so that no choice of ours stands on the start page."""
    if analysis is None:
        return gap("Keine Zahlen in diesem Build", "Diese Analyse liest ihre Zahlen aus dem Datenexport. Dieser Build enthält keine.")
    topics = [topic for topic in analysis.topics if topic.name != politikfeld_rules.UNTAGGED]
    last = max((index for topic in topics if (index := analysis.latest(topic.plenary)) is not None), default=None)
    if last is None:
        return gap(
            "Noch kein Vergleich der Fraktionen",
            f"Er braucht ein Jahr mit mindestens {SHORT_PERIOD_SITTINGS} Sitzungen, deren Reden einem Politikfeld zugeordnet sind.",
            way_back=("Politikfelder im Plenum", href(f"analysen/{politikfelder.OVERVIEW}")))
    newest = last

    def share(topic: Topic) -> float:
        value = topic.plenary.values[newest]
        return 0.0 if value is None else value.share

    topic = max(topics, key=share)
    # A group that is no longer in the Bundestag has no value of the same year to stand beside the others.
    shown = [series for series in topic.panels if series.name != "Bundesregierung" and analysis.latest(series) == newest]
    newest_year = analysis.periods[newest].year
    # Only neighbouring years are joined, so an earlier year without a line is not part of the drawing.
    first_year = min((analysis.periods[left].year for series in shown for left, _ in analysis.joins(series)), default=newest_year)
    lines = []
    for series in shown:
        latest = politikfelder.latest_value(analysis, series)
        assert latest is not None and series.name is not None
        lines.append(Spark(series.name, politikfelder.series_line(analysis, series), *latest))
    sentences = [
        f"Anteil an der Textlänge der eigenen Reden, {newest_year if first_year == newest_year else f'{first_year} bis {newest_year}'}.",
        f"Gezeigt ist das Politikfeld, das {newest_year} im ganzen Plenum den größten Anteil hatte.",
    ]
    if source is not None:
        # The newest year can still be running, and the figures can come from a release older than the store.
        if newest == len(analysis.periods) - 1 and source.last_day[:4] == str(newest_year):
            sentences.append(f"Die Zahlen reichen bis zur Sitzung {source.last} vom {format_date(source.last_day)}{'' if source.local else f' ({source.label})'}.")
        else:
            sentences.append(f"Neuere Sitzungen sind noch nicht gezeigt: Ein Jahr zählt ab {SHORT_PERIOD_SITTINGS} Sitzungen einer Wahlperiode.")
            if not source.local:
                sentences.append(f"Stand der Zahlen: {source.label}.")
    if any(period.thin for period in analysis.periods):
        sentences.append("Von einigen Jahren fehlen Teile; die Analyse nennt sie.")
    return join((
        _QUESTION.render(target=href(f"analysen/{politikfelder.topic_file(topic.name)}"), text=f"Wie groß ist der Anteil von {topic.name} an den Reden jeder Fraktion?"),
        sparks(lines),
        _NOTE.render(text=" ".join(sentences)),
    ))


def _latest_rows(sittings: Sequence[StoredSitting], week: weekly.Week | None, coverage: sitting_coverage.SittingCoverage,
                 calendar: dict[str, Any] | None) -> tuple[list[Row], list[str]]:
    """The Sitzungswoche and the Sitzung, each with its date first, and what the rows leave out."""
    weeks = weekly.by_week(sittings)
    selected = weekly.select_week(weeks, week)
    found: list[Row] = []
    if selected is not None:
        days = sorted(date.fromisoformat(str(row.date)[:10]) for row in weeks[selected])
        planned = arrival.planned_note(calendar, selected, days[-1])
        facts = f"{coverage.week(selected).sittings(len(days))} · {sitzungskalender.range_text(days[0], days[-1])}"
        found.append(Row(
            days[-1].isoformat(), arrival.week_heading(selected, is_newest=selected == max(weeks)), href("puls.html"),
            _NOTES.render(notes=join(_NOTE.render(text=text) for text in (facts, planned) if text))))
    if sittings:
        latest = sittings[0]
        found.append(Row(
            latest.date if weekly.iso_week_key(latest.date) else None, f"Letzte Sitzung: {latest.number}", href(dossier_path(latest.number)),
            _NOTES.render(notes=join(_NOTE.render(text=text) for text in (" · ".join((
                format_count(latest.item_count, "Tagesordnungspunkt", "Tagesordnungspunkte"), format_count(latest.speech_count, "Rede", "Reden"))),
                _CUT if latest.cut else None) if text))))
    undated = len(sittings) - sum(len(bucket) for bucket in weeks.values())
    notes = [f"{format_count(undated, 'Sitzung', 'Sitzungen')} ohne Datum {'zählt' if undated == 1 else 'zählen'} zu keiner Sitzungswoche."] if undated else []
    return found, notes


def page(
    sittings: Sequence[StoredSitting],
    *,
    today: date,
    week: weekly.Week | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    sitzungskalender_cache: dict[str, Any] | None = None,
    newest_vote: Mapping[str, Any] | None = None,
    analysis: Analysis | None = None,
    analysis_source: politikfelder.Source | None = None,
    newest: shell.Sitting | None = None,
    database_page_href: str | None = None,
    downloads: bool = False,
) -> Html:
    """``sittings`` newest first, as ``site_store.sittings`` gives them; ``week`` is the one --week names;
    ``newest_vote`` a row of the votes archive; ``analysis`` the one the Analysen pages show, read from ``analysis_source``;
    ``downloads`` whether a data release is online, so that the page offers no file that is not."""
    weeks = weekly.by_week(sittings)
    selected = weekly.select_week(weeks, week)
    found, notes = _latest_rows(sittings, week, coverage, sitzungskalender_cache)
    planned = arrival.next_sitting_line(
        sitzungskalender.page_weeks(sitzungskalender_cache, selected, weeks), shown_week=selected, today=today) if selected else join(())
    body = rows(found) if found else gap(
        "Noch keine Sitzung", "In diesem Build gibt es noch keine Sitzung mit Dossier.", way_back=("Alle Sitzungen", href("overview.html")))
    return shell.page(
        title="open-parlament · Reden und Abstimmungen im Bundestag",
        heading="Reden und Abstimmungen im Bundestag",
        active=None,
        stand=shell.stand_line(newest),
        data_note=DATA_NOTE,
        body=join((
            doors((
                door("Aktuell", href("puls.html"), "Was zuletzt beraten und abgestimmt wurde.",
                     arrival.newest_vote_lead(newest_vote, anchor="abstimmungen", level=3)),
                door("Analysen", href("analysen/index.html"), "Themen der Reden im Lauf der Jahre.", _analysis_lead(analysis, analysis_source)),
            )),
            _SECTION.render(body=join((
                body, *(_NOTE.render(text=text) for text in notes), planned,
                _DATASET.render(target=href(database_page_href), holds="Downloads" if downloads else "Tabellen") if database_page_href else ""))),
        )),
    )
