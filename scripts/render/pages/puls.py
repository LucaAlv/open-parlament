"""puls.html: the week radar. One sitting week, its Tagesordnungspunkte by Reden with
a receipt on every row, then the comparison with the sitting week before. Design
record: docs/designs/puls-wochenradar.md. The rows come from render_html (week_stats,
week_topic_rows, topic_identity). Every clause that depends on the build clock
takes ``today``, so the page is reproducible. The votes card reads
the store; the rest still counts from the reports (A4 slice 6 moves that)."""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping

import derive
import politikfelder
import protocol_cut
import render_html as pulse_html
import sitting_coverage
import sitzungskalender
import weekly
from features import Selection, publication_selection
from features.votes import SittingVoteCount

from ..common import dossier_href, entry_protocol, resolve_today

# How many returning procedures the Wochenvergleich band lists before it stops.
RETURNING_LIMIT = 5


# The comparison uses sums, either for whole weeks or shared weekdays.
def week_figure(value: float) -> str:
    return pulse_html.format_int(int(round(value)))


def render_votes_card(sittings: list[tuple[str, str, SittingVoteCount]], newest_href: str) -> str:
    """The week's roll-call votes, counted by vote id across every sitting.
    ``sittings``: number, Dossier address and count of each one with a vote.

    Rendered in both band states and gated client-side through
    id="abstimmungen" stays an external deep-link target.
    """
    count = len(frozenset().union(*(votes.vote_ids for _, _, votes in sittings)))
    if count:
        sentence = (
            f"{pulse_html.format_count(count, 'namentliche Abstimmung', 'namentliche Abstimmungen')} in "
            f"{pulse_html.format_count(sum(votes.top_count for _, _, votes in sittings), 'Tagesordnungspunkt', 'Tagesordnungspunkten')}"
            " dieser Woche"
        )
        rows = []
        for label, dossier, votes in sittings:
            anchor = f"top-{votes.first_index}" if votes.first_index is not None else "sitting-votes"
            rows.append(
                f'<li class="vote-row"><a href="{pulse_html.esc(dossier)}#{anchor}">{pulse_html.esc(label)} · '
                f"{pulse_html.format_count(len(votes.vote_ids), 'Abstimmung', 'Abstimmungen')}</a></li>"
            )
        body = f'<p class="week-text">{pulse_html.esc(sentence)}</p><ul class="week-list">{"".join(rows)}</ul>'
    else:
        body = (
            '<p class="week-text">Keine namentlichen Abstimmungen in dieser Woche erfasst.</p>'
            f'<a class="feature-link" href="{newest_href}">Sitzungsbelege pr&uuml;fen</a>'
        )
    return f"""
        <article class="week-card votes-card" id="abstimmungen">
          <span class="eyebrow">Erfasst</span>
          <h3>Namentliche Abstimmungen</h3>
          {body}
        </article>"""


def _speakers_note(stats: dict[str, Any]) -> str:
    """" Zuordnung für N von M Reden erfasst." when a week's speaker lists are cut short."""
    if stats.get("speakers_complete", True):
        return ""
    recorded = sum(stats["party_counts"].values())
    return (
        f" Zuordnung f&uuml;r {pulse_html.format_int(recorded)} von "
        f"{pulse_html.format_count(stats['speech_count'], 'Rede', 'Reden')} erfasst."
    )


#: How many weeks the sparkline's coverage line names before "und N weitere".
COVERAGE_WEEKS_SHOWN = 5


def sparkline_coverage_note(
    points: list[dict[str, Any]],
    coverage: sitting_coverage.SittingCoverage,
    compared: tuple[tuple[int, int], tuple[int, int]],
) -> str:
    """The plotted range's weeks that miss a Dossier, newest first, those the
    chart skips for having none included. The two compared weeks are left out:
    the line under the heading names their gaps. "" without a gap or a catalogue."""
    if not points:
        return ""
    gaps = [
        f"{weekly.week_label(week)}: {share.ratio()}"
        for week, share in coverage.incomplete_weeks(points[0]["week"], points[-1]["week"])
        if week not in compared
    ]
    if not gaps:
        return ""
    more = f" und {len(gaps) - COVERAGE_WEEKS_SHOWN} weitere" if len(gaps) > COVERAGE_WEEKS_SHOWN else ""
    text = f"Nicht jede Sitzung hat ein Dossier: {'; '.join(gaps[:COVERAGE_WEEKS_SHOWN])}{more}."
    return f'\n          <p class="week-note">{pulse_html.esc(text)}</p>'


# The "Wochenvergleich" band under the radar.
#
# Five cards, all of them plain aggregates over the dossiers of two sitting
# weeks: the volume pulse with a 12-week sparkline, the shift in each fraction's
# share of speaking, the mix of business types, the procedures that came back
# from an earlier week, and the week's roll-call votes. Every row that names a
# sitting links to the agenda item it came from, so each number stays one click
# from its source. Without a comparison week the band still shows the current
# week's Wochenpuls, Redeanteil and votes, just without deltas or a sparkline.
def render_week_comparison_section(
    comparison: dict[str, Any] | None,
    weeks: dict[tuple[int, int], list[dict[str, Any]]],
    current_week: tuple[int, int] | None,
    *,
    current_stats: dict[str, Any] | None = None,
    features: Selection | None = None,
    returning: list[dict[str, Any]] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    vote_counts: Mapping[str, SittingVoteCount] | None = None,
) -> str:
    votes_card = ""
    if current_stats is not None and current_week is not None and features is not None and "votes" in features:
        counted = [(entry, (vote_counts or {}).get(str(entry_protocol(entry).get("id")))) for entry in weeks[current_week]]
        votes_card = render_votes_card(
            [(sitting_label(entry), dossier_href(entry), votes) for entry, votes in counted if votes],
            pulse_html.esc(dossier_href(weeks[current_week][-1])),
        )

    if not comparison:
        note = (
            "Für einen Wochenvergleich braucht es zwei Wochen mit Sitzung, die höchstens "
            f"{weekly.MAX_WEEK_GAP} Wochen auseinanderliegen. In den erzeugten Auswertungen "
            "ist bisher nur eine solche Woche vorhanden."
        )
        cards = ""
        if current_stats is not None:
            # No previous week means no deltas and no sparkline: week_comparison()
            # returns None and week_sparkline_points() is not gap-limited, so both
            # are built here straight from the current week's stats.
            metric_cells = []
            for key, label, _kind in pulse_html.WEEK_METRICS:
                if key == "total_chars" and not current_stats["chars_complete"]:
                    continue
                metric_cells.append(
                    f"""
              <div class="week-metric">
                <span>{pulse_html.esc(label)}</span>
                <strong>{week_figure(current_stats[key])}</strong>
              </div>"""
                )
            # The card's figures are the shown week's alone, so its note names that week.
            figures_where = f"in den Werten aus {weekly.week_label(current_week)}"
            coverage_note = "" if coverage.week(current_week).complete else f" {sitting_coverage.COUNTED_SENTENCE}"
            cards = f"""
      <div class="week-grid">
        <article class="week-card">
          <h3>Wochenpuls</h3>
          <div class="week-metrics">{"".join(metric_cells)}</div>
          {week_cut_note(weeks[current_week], figures_where, "dieser Woche", tops=True)}
          <p class="week-note">Diese Woche; ein Vergleichswert folgt mit der n&auml;chsten Woche mit Sitzung.{coverage_note}</p>
        </article>
        <article class="week-card">
          <h3>Redeanteil der Fraktionen und Gruppen</h3>
          {pulse_html.render_share_shift(current_stats["party_counts"], None, show_deltas=False)}
          <p class="week-note">Anteil an allen Reden der Woche.{_speakers_note(current_stats)}</p>
          {week_cut_note(weeks[current_week], f"in den Anteilen aus {weekly.week_label(current_week)}", "dieser Woche")}
        </article>{votes_card}
      </div>"""
        return f"""
    <section class="week-compare" id="wochenvergleich" aria-labelledby="wochenvergleich-h2">
      <div class="week-head">
        <div>
          <span class="eyebrow">Wochenvergleich</span>
          <h2 id="wochenvergleich-h2">Noch keine Vergleichswoche</h2>
        </div>
      </div>
      <p class="week-note">{pulse_html.esc(note)}</p>{cards}
    </section>
"""

    current = comparison["current"]
    previous = comparison["previous"]
    basis = comparison["basis"]
    compared_current = comparison["compared_current"]
    compared_previous = comparison["compared_previous"]

    # Volume metrics and deltas use the same comparison basis as the shares.
    metric_cells = []
    for metric in comparison["metrics"]:
        previous_figure = (
            f'<em>{pulse_html.esc(previous["label"])}: {week_figure(metric["previous"])}</em>'
            if metric["previous"] is not None else ""
        )
        metric_cells.append(
            f"""
              <div class="week-metric">
                <span>{pulse_html.esc(metric["label"])}</span>
                <strong>{week_figure(metric["current"])}</strong>
                <div class="week-metric-foot">
                  {pulse_html.render_delta(metric["delta_percent"], "%")}
                  {previous_figure}
                </div>
              </div>"""
        )

    points = pulse_html.week_sparkline_points(weeks, current_week) if current_week else []

    # Procedures carried over from an earlier sitting week. The list is capped for
    # display, but the note below counts every one of them.
    if returning is None:
        returning = pulse_html.returning_vorgaenge(weeks, current_week) if current_week else []
    shown = returning[:RETURNING_LIMIT]
    if shown:
        rows = []
        for row in shown:
            first = row["first"]
            latest = row["latest"]
            first_href = f"protocols/{pulse_html.esc(Path(first['page_path']).name)}#top-{pulse_html.esc(first['index'])}"
            latest_href = f"protocols/{pulse_html.esc(Path(latest['page_path']).name)}#top-{pulse_html.esc(latest['index'])}"
            rows.append(
                f"""
              <li class="week-row return-row">
                <span class="week-label">{pulse_html.esc(row["vorgangstyp"])}</span>
                <strong>{pulse_html.esc(pulse_html.short(row["titel"], 110))}</strong>
                <span class="week-trace">
                  <a href="{first_href}">{pulse_html.esc(first["label"])} · {pulse_html.esc(first["vorgangsposition"])}</a>
                  <em>&rarr;</em>
                  <a href="{latest_href}">{pulse_html.esc(latest["label"])} · {pulse_html.esc(latest["vorgangsposition"])}</a>
                </span>
              </li>"""
            )
        returning_html = f'<ul class="week-list">{"".join(rows)}</ul>'
        returning_note = (
            f"{len(returning)} von {len(current['vorgang_ids'])} Vorgängen dieser Woche "
            "standen schon in einer früheren Woche mit Sitzung auf der Tagesordnung."
        )
        if len(shown) < len(returning):
            returning_note += f" Angezeigt sind die {len(shown)} zuletzt fortgesetzten."
    else:
        returning_html = ""
        returning_note = (
            "Kein Vorgang dieser Woche stand zuvor schon einmal auf der Tagesordnung "
            "der erzeugten Auswertungen."
        )

    current_share = coverage.week(current["week"])
    previous_share = coverage.week(previous["week"])

    def side(share: sitting_coverage.Share, count: int) -> str:
        # The note after the sentence says what the figures cover, once for both weeks.
        return share.ratio() if share.incomplete else pulse_html.format_count(count, "Sitzung", "Sitzungen")

    sittings_note = (
        f"{side(current_share, current['sitting_count'])} "
        f"({pulse_html.esc(', '.join(d for d in current['documents'] if d))}) gegenüber "
        f"{side(previous_share, previous['sitting_count'])} in {pulse_html.esc(previous['label'])}."
    )
    if not (current_share.complete and previous_share.complete):
        sittings_note += f" {sitting_coverage.COUNTED_SENTENCE}"
    if basis == "weekdays":
        days = comparison["weekdays"]
        day_label = (
            f"{pulse_html.WEEKDAY_SHORT[days[0]]}–{pulse_html.WEEKDAY_SHORT[days[-1]]}"
            if len(days) > 1 and days == list(range(days[0], days[-1] + 1))
            else ", ".join(pulse_html.WEEKDAY_SHORT[day] for day in days)
        )
        sittings_note += f" Für Wochenpuls und Redeanteil verglichen: {pulse_html.esc(day_label)} beider Wochen."
        share_note = (
            "Anteil an allen Reden der verglichenen Sitzungstage, Ver&auml;nderung in Prozentpunkten "
            f"gegen&uuml;ber {pulse_html.esc(previous['label'])}."
        )
        spark_note = "Verlauf über alle Wochentage: Reden je Woche"
    elif basis is None:
        sittings_note += " Kein gemeinsamer Sitzungstag mit Dossier; kein Wochenpuls- oder Redeanteil-Vergleich."
        share_note = "Anteil an allen Reden dieser Woche; kein gemeinsamer Sitzungstag mit Dossier f&uuml;r einen Vergleich."
        spark_note = "Reden je Woche"
    else:
        share_note = (
            "Anteil an allen Reden der Woche, Ver&auml;nderung in Prozentpunkten "
            f"gegen&uuml;ber {pulse_html.esc(previous['label'])}."
        )
        spark_note = "Reden je Woche"
    share_note += _speakers_note(compared_current)

    # A cut file shifts every figure and delta of its week, so each side names the
    # sittings its compared figures hold: on a weekday basis, those on the shared
    # weekdays; otherwise (whole weeks, or no shared weekday) the whole week.
    before_entries = weeks[previous["week"]]
    now_entries = weeks[current["week"]]
    now_scope = "dieser Woche"
    if basis == "weekdays":
        before_entries = _on_weekdays(before_entries, comparison["weekdays"])
        now_entries = _on_weekdays(now_entries, comparison["weekdays"])
        now_scope = "der verglichenen Sitzungstage"
    # Each note names its own week, so the card's never reaches the compared
    # week's figures shown beside its values.
    now_where = f"in den Werten aus {current['label']}"
    now_cut_note = week_cut_note(now_entries, now_where, now_scope, tops=True)
    # The Redeanteil card's shares hold the same sittings as the Wochenpuls
    # figures; they count Reden only, so no Tagesordnungspunkte sentence.
    share_cut_note = week_cut_note(now_entries, f"in den Anteilen aus {current['label']}", now_scope)
    before_where = f"in den Vergleichswerten aus {previous['label']}"
    before_cut_note = week_cut_note(before_entries, before_where, "der Vergleichswoche", tops=True)
    # Every plotted week's cut sittings, taken from the points the sparkline draws
    # (one span rule), with a legend for the marks it draws on them.
    spark_cut_note = week_cut_note(
        [entry for point in points for entry in weeks[point["week"]]], "in diesem Verlauf", "der gezeigten Wochen",
        tail=pulse_html.sparkline_cut_legend(points))
    spark_coverage_note = sparkline_coverage_note(points, coverage, (current["week"], previous["week"]))
    # The Debattenprofil compares whole weeks, so both weeks' cut sittings are named.
    top_cut_note = week_cut_top_note(weeks[previous["week"]] + weeks[current["week"]], "beider Wochen")

    return f"""
    <section class="week-compare" id="wochenvergleich" aria-labelledby="wochenvergleich-h2">
      <div class="week-head">
        <div>
          <span class="eyebrow">Wochenvergleich</span>
          <h2 id="wochenvergleich-h2">{pulse_html.esc(current["label"])} gegen&uuml;ber {pulse_html.esc(previous["label"])}</h2>
          <p class="week-sub">{sittings_note}</p>
        </div>
        <span class="feature-state">Aus Plenarprotokollen</span>
      </div>
      {before_cut_note}
      <div class="week-grid">
        <article class="week-card">
          <h3>Wochenpuls</h3>
          <div class="week-metrics">{"".join(metric_cells)}</div>
          {now_cut_note}
          {pulse_html.render_sparkline(points)}
          <p class="week-note">{pulse_html.esc(spark_note)}, letzte {pulse_html.format_count(len(points), "Woche mit Dossier", "Wochen mit Dossier")} bis {pulse_html.esc(current["label"])}.</p>{spark_coverage_note}
          {spark_cut_note}
          {pulse_html.render_sparkline_table(points)}
        </article>
        <article class="week-card">
          <h3>Redeanteil der Fraktionen und Gruppen</h3>
          {pulse_html.render_share_shift(compared_current["party_counts"], compared_previous["party_counts"] if basis else None)}
          <p class="week-note">{share_note}</p>
          {share_cut_note}
        </article>
        <article class="week-card">
          <h3>Debattenprofil</h3>
          {pulse_html.render_type_mix(current["vorgangstyp_counts"], previous["vorgangstyp_counts"])}
          <p class="week-note">Je Kalenderwoche zählt jeder Tagesordnungspunkt einmal pro vorkommendem Vorgangstyp; Veränderung gegenüber {pulse_html.esc(previous["label"])}. <a href="sources.html#{pulse_html.VORGANGSTYP_GLOSSARY_ANCHOR}">Was die Typen bedeuten</a></p>
          {top_cut_note}
        </article>
        <article class="week-card">
          <h3>Wieder auf der Tagesordnung</h3>
          {returning_html}
          <p class="week-note">{pulse_html.esc(returning_note)}</p>
          {returning_cut_note(weeks, current["week"])}
        </article>{votes_card}
      </div>
    </section>
"""


def select_pulse_week(
    entries: list[dict[str, Any]],
    week: tuple[int, int] | None = None,
) -> tuple[tuple[int, int] | None, dict[tuple[int, int], list[dict[str, Any]]]]:
    """The sitting week puls.html shows: `week` if given, else the newest dated week.

    Raises ValueError, listing the available weeks, when `week` is not in the
    archive - callers check this before any output is written.
    """
    weeks = pulse_html.group_entries_by_week(entries)
    return weekly.select_week(weeks, week), weeks


def time_html(datum: Any, text: str) -> str:
    """`<time datetime>` around `text` when `datum` is an ISO date, else the bare text."""
    iso = str(datum or "")[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
        return f'<time datetime="{iso}">{pulse_html.esc(text)}</time>'
    return pulse_html.esc(text)


def sitting_label(entry: dict[str, Any]) -> str:
    """"21/84", or the page stem when the DIP record has no dokumentnummer."""
    return pulse_html.sitting_number(entry)


def render_pulse_shell(features: Selection, message: str) -> str:
    """puls.html without a week to show: the shared chrome and one sentence."""
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament</title>
  {pulse_html.page_head(features)}
  <style>
    :root {{
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --blue:#174ea6;
      --blue-soft:#eef5ff;
    }}
    * {{ box-sizing:border-box; }}
    body {{
      margin:0;
      font-family:Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color:var(--ink);
      background:var(--paper);
    }}
    a {{ color:var(--blue); text-decoration:none; }}
    a:hover {{ text-decoration:underline; }}
    .shell {{ max-width:960px; margin:0 auto; padding:24px; }}
    {pulse_html.global_header_styles()}
    .page-header {{
      padding-bottom:18px;
      border-bottom:1px solid var(--line);
    }}
    h1 {{ margin:0; font-size:34px; line-height:1.1; }}
    p {{ color:var(--muted); line-height:1.5; }}
    footer {{ margin-top:28px; color:var(--muted); font-size:12px; }}
  </style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header()}
    <header class="page-header">
      <h1>open-parlament</h1>
      <p>{pulse_html.esc(message)}</p>
    </header>
    <footer>
      Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung {pulse_html.render_legal_links(depth=0)}
    </footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


#: Past this many ISO weeks the shown week is flagged beside the h1, not only in
#: the facts line: a gap of up to four weeks is an ordinary sitting break.
STALE_AFTER_WEEKS = 4


def week_header_facts(
    stats: dict[str, Any],
    week_entries: list[dict[str, Any]],
    week: tuple[int, int],
    today: date,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    *,
    is_newest: bool = True,
) -> dict[str, Any]:
    """Eyebrow, h1 and the facts sentence of the page header.

    Running iff Monday <= today <= Sunday of the sitting week: the data cannot
    tell whether a week is over (a stale cache rebuilt offline can hold one
    sitting of a finished week), so the build clock decides and the clock label
    is always "Auswertung vom". A past week within one ISO week of today reads
    "Stand: ..."; anything older leads with its age ("Letzte Woche mit
    Dossier: vor N Wochen"), and past STALE_AFTER_WEEKS the age moves to a
    "Nicht aktuell" flag after the h1 (`stale`, the age in weeks, else None).
    ``is_newest`` is False for a week chosen while a newer one has a Dossier: both
    phrases would be false for it, so its age reads "Ausgewählte Woche". Returns
    {"eyebrow", "h1", "facts", "running", "warning", "stale"}; `facts` is HTML
    with every date in a <time> element. Its count of Sitzungen names those
    ``coverage`` misses.
    """
    label = weekly.week_label(week)
    monday = date.fromisocalendar(week[0], week[1], 1)
    sunday = monday + timedelta(days=6)
    running = monday <= today <= sunday
    warning = None
    if today < monday:
        warning = "warning: [puls] Auswertung liegt vor der ausgewählten Woche"

    counts = (
        f"{pulse_html.format_count(stats['speech_count'], 'Rede', 'Reden')} in "
        f"{pulse_html.format_count(stats['top_count'], 'Tagesordnungspunkt', 'Tagesordnungspunkten')}"
    )
    share = coverage.week(week)
    sittings = share.sittings(stats["sitting_count"])
    clock = time_html(today.isoformat(), pulse_html.format_date(today.isoformat()))

    if running:
        return {
            "eyebrow": "Wochenübersicht",
            "h1": f"Was der Bundestag in {label} bisher verhandelt hat",
            "facts": f"{counts} · Stand {clock}: {sittings}{' erfasst' if share.complete else ''}, Woche l&auml;uft",
            "running": True,
            "warning": warning,
            "stale": None,
        }

    # Newest protocol of the week: "verteilt am" from DIP's distribution date,
    # else the sitting date, else the bare document number.
    newest = week_entries[-1]
    protocol = entry_protocol(newest)
    latest = f"letztes Protokoll {pulse_html.esc(sitting_label(newest))}"
    distributed = pulse_html.format_date(protocol.get("verteildatum"))
    dated = pulse_html.format_date(protocol.get("datum"))
    if distributed:
        latest += f" verteilt am {time_html(protocol.get('verteildatum'), distributed)}"
    elif dated:
        latest += f" vom {time_html(protocol.get('datum'), dated)}"
    clock = f"Auswertung vom {clock}"

    age = weekly.week_span(week, weekly.iso_week_key(today.isoformat())) if today > sunday else 0
    if age <= 1:
        return {
            "eyebrow": "Wochenübersicht",
            "h1": f"Was der Bundestag in {label} verhandelt hat",
            "facts": f"{counts} · Stand: {sittings}, {latest} · {clock}",
            "running": False,
            "warning": warning,
            "stale": None,
        }
    if age > STALE_AFTER_WEEKS and is_newest:
        # The flag beside the h1 carries the age; the facts line does not repeat it.
        return {
            "eyebrow": "Wochenübersicht",
            "h1": f"Was der Bundestag in {label} verhandelt hat",
            "facts": f"{counts} · {sittings}, {latest} · {clock}",
            "running": False,
            "warning": warning,
            "stale": age,
        }
    return {
        "eyebrow": "Wochenübersicht",
        "h1": f"Was der Bundestag in {label} verhandelt hat",
        "facts": f"{'Letzte Woche mit Dossier' if is_newest else 'Ausgewählte Woche'}: vor {age} Wochen · {counts} · {sittings}, {latest} · {clock}",
        "running": False,
        "warning": warning,
        "stale": None,
    }


def render_sitting_chips(week_entries: list[dict[str, Any]]) -> str:
    """One chip per sitting of the week, "Fr 12.06. · 21/84", linking its dossier."""
    chips = []
    for entry in week_entries:
        datum = entry_protocol(entry).get("datum")
        parts = [time_html(datum, pulse_html.format_sitting_date(datum)), pulse_html.esc(sitting_label(entry))]
        chips.append(f'<a href="{pulse_html.esc(dossier_href(entry))}">{" · ".join(p for p in parts if p)}</a>')
    return "".join(chips)


def _neutral_types(identity: dict[str, Any], label: str) -> str:
    """The procedure types behind a type-neutral "Vorlagen" label, for a title attribute."""
    if "Vorlage" not in label:
        return ""
    return ", ".join(f"{kind} ({n})" for kind, n in identity["type_counts"].most_common())


def _more_titles_link(rest: list[str], href: str) -> str:
    """"und N weitere" linking the dossier TOP, the hidden titles in its title attribute."""
    if not rest:
        return ""
    tooltip = ", ".join(rest[: pulse_html.RADAR_TOOLTIP_TITLES])
    if len(rest) > pulse_html.RADAR_TOOLTIP_TITLES:
        tooltip += " …"
    return f'<a href="{href}" title="{pulse_html.esc(tooltip)}">und {len(rest)} weitere</a>'


def render_radar_row(
    row: dict[str, Any],
    position: int,
    *,
    peak: int,
    features: Selection,
    pdf_url: Any = None,
) -> str:
    """One ranked debate: what it was, how much of the week it took, who spoke."""
    esc = pulse_html.esc
    identity = row["identity"]
    href = f"{esc(row['dossier_href'])}#top-{esc(row['index'])}"
    heading = " ".join(str(row.get("heading") or "").split())
    label = pulse_html.type_label(identity)
    types = _neutral_types(identity, label)
    titles = identity["titles"]
    siblings_cap = pulse_html.RADAR_SIBLINGS

    if identity["equal_weight"]:
        # Antrag-only group with several titles (Final Gate D16): the label is the
        # link, every title at equal weight, so DIP order promotes no framing.
        link_title = f' title="{esc(heading)}"' if heading else ""
        span_title = f' title="{esc(types)}"' if types and not heading else ""
        label_html = f'<span class="eyebrow"{span_title}><a href="{href}"{link_title}>{esc(label)}</a></span>'
        items = "".join(f'<li class="radar-group-title">{esc(title)}</li>' for title in titles[:siblings_cap])
        more = _more_titles_link(titles[siblings_cap:], href)
        if more:
            items += f'<li class="radar-group-more">{more}</li>'
        title_html = f'<ul class="radar-titles">{items}</ul>'
    else:
        span_title = f' title="{esc(types)}"' if types else ""
        label_html = f'<span class="eyebrow"{span_title}>{esc(label)}</span>' if label else ""
        lead_title = identity["lead_title"] or ""
        link_title = f' title="{esc(heading)}"' if heading and heading != lead_title else ""
        title_html = f'<strong class="radar-title"><a href="{href}"{link_title}>{esc(lead_title)}</a></strong>'
        siblings = [title for title in titles if title != lead_title]
        if siblings:
            shown = " · ".join(esc(title) for title in siblings[:siblings_cap])
            more = _more_titles_link(siblings[siblings_cap:], href)
            if more:
                shown += f" · {more}"
            title_html += f'<p class="radar-siblings">mit: {shown}</p>'

    trace_html = ""
    if row["trace"]:
        first = row["trace"]["first"]
        earlier = f"{first['vorgangsposition']} in {first['label']}" if first.get("vorgangsposition") else first["label"]
        if first.get("after_cut"):
            # Called after an earlier sitting's cut (ADR 0006): DIP's record names it, and the dossier holds no
            # Tagesordnungspunkt for it, so the link stands on the cut and goes to its section.
            cut = f"nach dem Abbruch der Protokolldatei von Sitzung {first['sitting']}"
            if first.get("page_path"):
                cut = f'<a href="protocols/{esc(Path(first["page_path"]).name)}#cut-gap-title">{esc(cut)}</a>'
            else:
                cut = esc(cut)
            earlier = f"{esc(earlier)} (laut DIP, {cut})"
        elif first.get("page_path"):
            first_href = f"protocols/{esc(Path(first['page_path']).name)}#top-{esc(first['index'])}"
            earlier = f'<a href="{first_href}">{esc(earlier)}</a>'
        else:
            earlier = esc(earlier)
        current = row["trace"]["current_position"]
        now = f"{current} diese Woche" if current else "diese Woche"
        trace_html = f'<p class="radar-trace">Fortgesetzt: {earlier} &rarr; {esc(now)}</p>'

    summary_html = ""
    if row["summary"]:
        text = pulse_html.short(row["summary"].get("text"), pulse_html.RADAR_SUMMARY_CHARS)
        receipts = pulse_html.render_receipts(
            row["item"], row["stats"], row["summary"], dossier_href=row["dossier_href"], pdf_url=pdf_url
        )
        summary_html = (
            f'<div class="radar-summary"><p>{esc(text)}</p>'
            f'<p class="radar-receipts">{receipts}</p></div>'
        )

    badge_html = ""
    if row["has_votes"]:
        badge_html = '<a class="badge radar-badge" href="bundestag.html#abstimmen">namentlich abgestimmt</a>'

    foot_parts = [pulse_html.format_sitting_date(row["datum"]), derive.clean_text(row["top_id"]), "Debatte im Protokoll öffnen"]
    foot_html = f'<p class="radar-open"><a href="{href}">{" · ".join(esc(part) for part in foot_parts if part)}</a></p>'

    width = row["speech_count"] / peak * 100 if peak else 0.0
    share_html = (
        f'<div class="radar-share"><strong>{pulse_html.format_count(row["speech_count"], "Rede", "Reden")}</strong>'
        f"<small>{pulse_html.format_percent(row['share'])} der Woche</small>"
        f'<div class="radar-bar" aria-hidden="true"><span style="width:{width:.2f}%"></span></div></div>'
    )

    # Exact-width stack over the recorded speeches (item_stats falls back to the
    # five-entry xml_speakers_first, so the total is the legend's, not the count).
    party_counts = row["party_counts"]
    stack = pulse_html.render_party_stack(party_counts, row["party_total"], min_width=0.0, class_name="who-stack")
    if row["party_total"]:
        legend = " · ".join(f"{pulse_html.PARTY_SHORT.get(party, party)} {count}" for party, count in party_counts.most_common())
        if not row["speakers_complete"]:
            legend += f" · Fraktionen nur für die ersten {len(row['speakers'])} Reden bekannt"
    else:
        legend = "Fraktionen nicht erfasst"
    who_html = (
        f'<div class="radar-who"><span class="eyebrow">Wer sprach</span><div aria-hidden="true">{stack}</div>'
        f'<p class="radar-legend">{esc(legend)}</p></div>'
    )

    tags_html = pulse_html.render_politikfeld_tags(row.get("politikfelder"))
    tags_json = esc(json.dumps(row.get("politikfelder") or [], ensure_ascii=False))
    return f"""
        <li class="radar-row" id="thema-{position}" data-politikfelder='{tags_json}'>
          <div class="radar-main">{label_html}{title_html}{tags_html}{trace_html}{summary_html}{badge_html}{foot_html}</div>
          {share_html}
          {who_html}
        </li>"""


def render_radar_filter(rows: list[dict[str, Any]]) -> str:
    """The Politikfeld chips above the radar: only those some shown row carries."""
    present = {tag for row in rows for tag in row.get("politikfelder") or []}
    present.discard(politikfelder.UNTAGGED)
    chips = "".join(
        f'<button type="button" class="chip" aria-pressed="false" data-radar-chip="{pulse_html.esc(name)}">{pulse_html.esc(name)}</button>'
        for name in politikfelder.POLITIKFELDER
        if name in present
    )
    if not chips:
        return ""
    return (
        '<div class="radar-filter" role="group" aria-label="Nach Politikfeld filtern">'
        f'<span class="eyebrow">Nach Politikfeld</span><div class="chip-row">{chips}</div></div>'
    )


# Filters the radar rows by Politikfeld chip (multi-select, any match). Without
# script every row stays visible.
RADAR_FILTER_SCRIPT = """
      <script>
        (() => {
          const list = document.querySelector('.radar-list');
          if (!list) return;
          const rows = Array.from(list.querySelectorAll('.radar-row')).map((row) => {
            let felder = [];
            try { felder = JSON.parse(row.dataset.politikfelder || '[]'); } catch (err) { felder = []; }
            return { row, felder };
          });
          const chips = Array.from(document.querySelectorAll('[data-radar-chip]'));
          const empty = document.querySelector('[data-radar-empty]');
          const active = new Set();
          const apply = () => {
            let visible = 0;
            let last = null;
            rows.forEach(({ row, felder }) => {
              const show = active.size === 0 || felder.some((name) => active.has(name));
              row.hidden = !show;
              row.classList.remove('is-last');
              if (show) { visible += 1; last = row; }
            });
            if (last) last.classList.add('is-last');
            if (empty) empty.hidden = visible !== 0 || active.size === 0;
            chips.forEach((chip) => {
              const on = active.has(chip.dataset.radarChip);
              chip.classList.toggle('is-active', on);
              chip.setAttribute('aria-pressed', on ? 'true' : 'false');
            });
          };
          chips.forEach((chip) => chip.addEventListener('click', () => {
            const value = chip.dataset.radarChip;
            if (active.has(value)) active.delete(value); else active.add(value);
            apply();
          }));
        })();
      </script>
"""


def render_radar_also(radar: dict[str, Any]) -> str:
    """The "Außerdem" line: question formats, then the unranked debates per sitting."""
    esc = pulse_html.esc
    formats = []
    for item in radar["formats"]:
        label = re.sub(r"^Tagesordnungspunkt(?= )", "TOP", derive.clean_text(item["top_id"]))
        where = ", ".join(p for p in (pulse_html.format_sitting_date(item["datum"]), label) if p)
        counts = pulse_html.format_question_counts(item["speech_count"], item["contribution_counts"])
        share = f" · {pulse_html.format_percent(item['share'])}" if item["speech_count"] else ""
        formats.append(
            f'<a href="{esc(item["href"])}">{esc(item["heading"])}</a> · '
            f"{counts}{share} ({esc(where)})"
        )
    remaining = ""
    if radar["remaining"]:
        total = sum(n for _document, _page, n in radar["remaining"])
        sittings = " · ".join(
            f'<a href="protocols/{esc(Path(page_path).name)}">{esc(document)}</a> ({n})'
            for document, page_path, n in radar["remaining"]
        )
        count = f"Weitere {total} Tagesordnungspunkte" if total != 1 else "1 weiterer Tagesordnungspunkt"
        remaining = f"{count}: {sittings}"
    if formats and remaining:
        text = f"Außerdem, nicht als Thema gerankt: {' · '.join(formats)} · {remaining}"
    elif formats:
        text = f"Außerdem, nicht als Thema gerankt: {' · '.join(formats)}"
    elif remaining:
        text = remaining
    else:
        return ""
    return f'<p class="radar-also">{text}</p>'


def render_radar_section(
    radar: dict[str, Any],
    stats: dict[str, Any],
    features: Selection,
    pdf_urls: dict[Any, Any] | None = None,
    cut_note: str = "",
) -> str:
    """"Themen der Woche": the ranked rows, the method note, the Außerdem line.
    ``cut_note`` (HTML, radar_cut_note) follows the method note where rows are shown."""
    esc = pulse_html.esc
    total = int(stats["speech_count"])
    head = (
        '<span class="eyebrow">Themen der Woche</span>'
        '<h2 id="radar-h2">Wor&uuml;ber am meisten gesprochen wurde</h2>'
    )
    if not total:
        # A week of Fragestunden only has no Reden but still has its questions and
        # answers: the Außerdem line lists them.
        note = "In dieser Woche wurden keine Reden extrahiert"
        note += ", nur Fragen und Antworten aus Frageformaten." if radar["formats"] else "."
        body = f'<p class="week-note">{note}</p>' + render_radar_also(radar)
    else:
        method = (
            "Die Tagesordnungspunkte mit den meisten Reden der Woche. "
            f"Anteil an allen {pulse_html.format_count(total, 'Rede', 'Reden')}"
        )
        if radar["formats"]:
            biggest = max(
                radar["formats"],
                key=lambda item: item["speech_count"] + sum(item["contribution_counts"].values()),
            )
            counts = pulse_html.format_question_counts(biggest["speech_count"], biggest["contribution_counts"])
            method += (
                f"; Frageformate wie die {biggest['heading']} ({counts}) werden nicht als Thema gerankt, "
                "und ihre Fragen und Antworten sind keine Reden."
            )
        else:
            method += "."
        rows = radar["rows"]
        peak = rows[0]["speech_count"] if rows else 0
        pdf_urls = pdf_urls or {}
        rows_html = "".join(
            render_radar_row(row, position, peak=peak, features=features, pdf_url=pdf_urls.get(row["page_path"]))
            for position, row in enumerate(rows, start=1)
        )
        body = f'<p class="week-note radar-method">{esc(method)}</p>'
        if rows_html:
            body += cut_note
            body += render_radar_filter(rows)
            body += f'<ul class="radar-list">{rows_html}\n      </ul>'
            body += '<p class="week-note" data-radar-empty hidden>Kein Thema der Woche in diesem Politikfeld.</p>'
            body += RADAR_FILTER_SCRIPT
        body += render_radar_also(radar)
    return f"""
    <section class="radar" aria-labelledby="radar-h2">
      <div class="radar-head">{head}</div>
      {body}
    </section>
"""


def week_cut_note(entries: list[dict[str, Any]], where: str, scope: str, tail: str = "", *, tops: bool = False) -> str:
    """The note of a week's sittings whose Protokoll file stops partway (E16):
    their Reden after the cut are missing ``where``. As in DATA.md and on the
    Daten page, the count is a floor where DIP lists Reden a cut cannot place
    or has not indexed one of the sittings. ``tops``: the figures count
    Tagesordnungspunkte too, so WEEK_TOP_TAIL follows. ``tail`` (plain text)
    follows in the same paragraph. Empty without a cut sitting."""
    cuts = [(sitting_label(entry), pulse_html.report_cut(entry.get("report") or {})) for entry in entries]
    cuts = [(number, cut) for number, cut in cuts if cut]
    if not cuts:
        return ""
    numbers = [number for number, _cut in cuts]
    unindexed = [number for number, cut in cuts if not cut["indexed"]]
    sentence = pulse_html.cut_gap_sentence(
        numbers, sum(cut["reden"] for _number, cut in cuts), None, where, scope=scope,
        unindexed=unindexed, floor=bool(unindexed) or any(cut["unplaced_reden"] for _number, cut in cuts))
    if tops:
        # The branch cut_gap_sentence takes: where DIP has indexed no cut sitting (distinct sittings, as it
        # compares them), the first sentence names no place, so this one does.
        every_unindexed = set(unindexed) == set(numbers)
        sentence += " " + WEEK_TOP_TAIL.format(missing=f"fehlen {where}" if every_unindexed else "sind nicht mitgezählt")
    tail = f" {pulse_html.esc(tail)}" if tail else ""
    return f'<p class="week-note week-cut">{pulse_html.esc(sentence)}{tail}</p>'


#: The sentence after a week's cut note for the Tagesordnungspunkte its figures
#: count, which also stop at the cut (ADR 0006); no count, for the reason
#: week_cut_top_note gives. ``missing`` is "sind nicht mitgezählt" after a
#: sentence that names the note's place, and "fehlen {where}" after one that
#: names none. Every stored Tagesordnungspunkt is counted (``top_count``), so
#: "nicht mitgezählt" holds even where no Rede is missing.
WEEK_TOP_TAIL = "Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, {missing}."


def _on_weekdays(entries: list[dict[str, Any]], weekdays: list[int]) -> list[dict[str, Any]]:
    """The sittings among ``entries`` held on one of ``weekdays`` (Monday 0)."""
    return [entry for entry in entries
            if date.fromisoformat(str(entry_protocol(entry).get("datum"))[:10]).weekday() in weekdays]


def week_cut_top_note(entries: list[dict[str, Any]], scope: str, where: str = "im Debattenprofil",
                      head: str | None = None) -> str:
    """The note of the cut sittings among ``entries`` for a figure built from
    their Tagesordnungspunkte (the Debattenprofil card by default): the store
    holds a cut sitting's Tagesordnungspunkte only as far as its file prints
    them (ADR 0006), so those called after the cut are missing ``where``. No
    count: DIP's Vorgangspositionen after a cut are not Tagesordnungspunkte.
    ``head`` replaces cut_sittings_head's. Empty without a cut sitting."""
    numbers = [sitting_label(entry) for entry in entries if pulse_html.report_cut(entry.get("report") or {})]
    if not numbers:
        return ""
    sentence = (f"{head or pulse_html.cut_sittings_head(numbers, scope)} endet die Protokolldatei vorzeitig; "
                f"Tagesordnungspunkte, die erst danach aufgerufen wurden, fehlen {where}.")
    return f'<p class="week-note week-cut">{pulse_html.esc(sentence)}</p>'


def returning_cut_note(weeks: dict[tuple[int, int], list[dict[str, Any]]], current_week: tuple[int, int]) -> str:
    """The „Wieder auf der Tagesordnung“ card's note of the cut sittings it
    reads: those of ``current_week`` and every earlier week, the weeks
    returning_vorgaenge reads, never a later one. Sittings are distinct by
    number, so two reports of one count once. The shown week's are named;
    earlier ones can run back years (owner 2026-12-13), so they are counted,
    and named with their week where they all lie in one. Empty without a cut
    sitting."""
    def cut(week: tuple[int, int]) -> list[dict[str, Any]]:
        return [entry for entry in weeks.get(week, []) if pulse_html.report_cut(entry.get("report") or {})]
    read = [entry for week in sorted(weeks) if week <= current_week for entry in cut(week)]
    now = list(dict.fromkeys(sitting_label(entry) for entry in cut(current_week)))
    earlier: dict[str, tuple[int, int]] = {}
    for week in sorted(weeks):
        if week < current_week:
            for entry in cut(week):
                earlier.setdefault(sitting_label(entry), week)
    parts = []
    if len(now) == 1:
        parts.append(f"Sitzung {now[0]} dieser Woche")
    elif now:
        parts.append(pulse_html.cut_sittings_head(now, "dieser Woche").removeprefix("In "))
    earlier_weeks = set(earlier.values())
    if len(earlier) == 1:
        (number, week), = earlier.items()
        parts.append(f"Sitzung {number} ({weekly.week_label(week)})")
    elif len(earlier_weeks) == 1:
        week_text = weekly.week_label(next(iter(earlier_weeks)))
        parts.append(pulse_html.cut_sittings_head(list(earlier), f"aus {week_text}").removeprefix("In "))
    elif earlier:
        parts.append(f"{len(earlier)} Sitzungen früherer Wochen")
    head = "In " + " und in ".join(parts) if parts else None
    return week_cut_top_note(read, "", "in diesen Angaben", head)


def radar_cut_note(weeks: dict[tuple[int, int], list[dict[str, Any]]], current_week: tuple[int, int]) -> str:
    """The radar's note of the cut sittings of weeks before ``current_week``
    whose part after the cut DIP has not recorded: the report holds no
    Aktivitäten or no Vorgangspositionen, so a first call there can be missing
    from the „Fortgesetzt“ lines, which read DIP's Vorgangspositionen after a
    cut (render_html.positions_after_cut). A single sitting is named with its
    week, several of one week with that week. Empty when there is none."""
    missing: dict[str, tuple[int, int]] = {}
    for week in sorted(weeks):
        if week >= current_week:
            continue
        for entry in weeks[week]:
            report = entry.get("report") or {}
            if not pulse_html.report_cut(report):
                continue
            positions = (report.get("api_records") or {}).get("vorgangspositionen") or []
            if not protocol_cut.dip_indexed(report) or not any(isinstance(p, dict) for p in positions):
                missing.setdefault(sitting_label(entry), week)
    if not missing:
        return ""
    found_in = set(missing.values())
    if len(missing) == 1:
        (number, week), = missing.items()
        head = f"In Sitzung {number} ({weekly.week_label(week)})"
    elif len(found_in) == 1:
        head = pulse_html.cut_sittings_head(list(missing), f"aus {weekly.week_label(next(iter(found_in)))}")
    else:
        head = pulse_html.cut_sittings_head(list(missing), "früherer Wochen")
    sentence = (f"{head} endet die Protokolldatei vorzeitig; was danach aufgerufen wurde, ist bei DIP noch nicht "
                "vollständig erfasst und kann in den Angaben „Fortgesetzt“ fehlen.")
    return f'<p class="week-note week-cut">{pulse_html.esc(sentence)}</p>'


def page(
    entries: list[dict[str, Any]],
    database_href: str | None = None,
    features: Selection | None = None,
    *,
    today: date | datetime | None = None,
    week: tuple[int, int] | None = None,
    vorgang_cache: dict[str, Any] | None = None,
    sitzungskalender_cache: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    vote_counts: Mapping[str, SittingVoteCount] | None = None,
) -> str:
    """``vote_counts``: ``features.votes.sitting_vote_counts`` of the store."""
    features = features or publication_selection()
    today = resolve_today(today)
    selected_week, weeks = select_pulse_week(entries, week)
    if not entries:
        return render_pulse_shell(features, "Es wurden noch keine Sitzungen erzeugt.")

    # Sittings without a usable date cannot be placed in a week. They are left
    # out with a warning; the page only exists when at least one dated sitting
    # remains, and the header says how many were skipped.
    undated = [entry for entry in entries if weekly.iso_week_key(entry_protocol(entry).get("datum")) is None]
    if selected_week is None:
        print("warning: [puls] kein Wochenradar möglich: keine datierte Sitzung", file=sys.stderr)
        return render_pulse_shell(
            features, "Die erzeugten Sitzungen tragen kein Datum, ein Wochenradar ist nicht möglich."
        )
    if undated:
        skipped = ", ".join(sitting_label(entry) for entry in undated)
        print(f"warning: [puls] {len(undated)} Sitzungen ohne Datum ausgeschlossen ({skipped})", file=sys.stderr)

    # The week's data: one denominator (week_stats' speech count) for the header
    # sentence, the method note and every row share. The row traces read DIP's
    # Vorgangspositionen after earlier cuts too (ADR 0006); the returning card
    # counts stored Tagesordnungspunkte only, so its count does not move.
    week_entries = weeks[selected_week]
    stats = pulse_html.week_stats(selected_week, week_entries)
    returning = pulse_html.returning_vorgaenge(weeks, selected_week, pulse_html.vorgang_occurrences(weeks, selected_week))
    radar = pulse_html.week_topic_rows(
        week_entries, pulse_html.vorgang_occurrences(weeks, selected_week, after_cut=True),
        total=stats["speech_count"], dossier_href_for=dossier_href,
        vorgang_cache=vorgang_cache,
    )
    pdf_urls = {entry.get("page_path"): entry_protocol(entry).get("pdf_url") for entry in week_entries}

    # The previous week is the closest earlier week within MAX_WEEK_GAP; anything
    # further apart is a different era, not a Wochenvergleich.
    earlier = weekly.comparison_week(weeks, selected_week)
    comparison = None
    if earlier:
        comparison = pulse_html.week_comparison(stats, pulse_html.week_stats(earlier, weeks[earlier]))

    header = week_header_facts(stats, week_entries, selected_week, today, coverage, is_newest=selected_week == max(weeks))
    if header["warning"]:
        print(header["warning"], file=sys.stderr)
    if not stats["speech_count"]:
        print(
            f"warning: [puls] {weekly.week_label(selected_week)}: keine Reden extrahiert "
            "(leere Eingabe oder Extraktion), Abruf prüfen",
            file=sys.stderr,
        )
    formats = len(radar["formats"])
    remaining = sum(n for _document, _page, n in radar["remaining"])
    log = (
        f"[puls] {weekly.week_label(selected_week)}: "
        f"{pulse_html.format_count(stats['sitting_count'], 'Sitzung', 'Sitzungen')}, "
        f"{pulse_html.format_count(len(radar['rows']), 'Thema', 'Themen')}, "
        f"{pulse_html.format_count(formats, 'Frageformat', 'Frageformate')}, "
        f"{remaining} weitere, today={today.isoformat()}"
    )
    if undated:
        log += f", {len(undated)} Sitzungen ohne gültiges Datum"
    print(log, file=sys.stderr)

    newest_href = pulse_html.esc(dossier_href(week_entries[-1]))
    stale_flag = (
        f'<p class="stale-flag">Nicht aktuell: letzte Woche mit Dossier vor {header["stale"]} Wochen</p>'
        if header["stale"]
        else ""
    )
    undated_note = ""
    if undated:
        undated_note = (
            f'<p class="week-note">{pulse_html.format_count(len(undated), "neuere Sitzung", "neuere Sitzungen")} '
            "ohne Datum nicht ber&uuml;cksichtigt</p>"
        )
    # The page head's note: the facts line counts the whole week's Reden and
    # Tagesordnungspunkte, and so does the radar's Rangfolge where it ranks a row.
    # The Redeanteil card names its own sittings.
    head_where = "in den Zahlen und in der Rangfolge dieser Woche" if radar["rows"] else "in den Zahlen dieser Woche"
    undated_note += week_cut_note(week_entries, head_where, "dieser Woche", tops=True)
    # The planned Sitzungswochen (data/sitzungskalender.json). Without a cache, or with
    # no planned week from the shown week on, the line, its style and its script are
    # all empty strings and the page is byte-identical to one built without them.
    next_sitting_html = sitzungskalender.render_next_sitting(
        sitzungskalender.page_weeks(sitzungskalender_cache, selected_week), shown_week=selected_week, today=today
    )
    next_sitting_css = sitzungskalender.NEXT_SITTING_STYLE if next_sitting_html else ""
    next_sitting_script = sitzungskalender.NEXT_SITTING_SCRIPT if next_sitting_html else ""
    radar_html = render_radar_section(radar, stats, features, pdf_urls, radar_cut_note(weeks, selected_week))
    week_compare_html = render_week_comparison_section(
        comparison, weeks, selected_week, current_stats=stats, features=features, returning=returning,
        coverage=coverage, vote_counts=vote_counts,
    )
    store_note = (
        " Die SQLite-Datei enthält MPs, Parteien, Vorgänge, Reden und Abstimmungen als verknüpfte Datensätze."
        if database_href
        else ""
    )

    # Page anatomy, top to bottom:
    #   global header -> page header: the week's identity (eyebrow, h1, one chip
    #                    per sitting, the facts sentence, actions)
    #   radar         -> "Themen der Woche": ranked debate rows with type label,
    #                    Vorgang title(s), trace, summary + receipts, share bar,
    #                    who-spoke stack; the Außerdem line for formats and the rest
    #   week-compare  -> the Wochenvergleich band (four cards + the votes card)
    #   footer
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Wochenübersicht</title>
  {pulse_html.page_head(features)}
  <style>
    :root {{
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --blue:#174ea6;
      --teal:#0f766e;
      --amber:#9a5a00;
      --green-soft:#eff8f6;
      --blue-soft:#eef5ff;
      --amber-soft:#fff7e6;
    }}
    * {{ box-sizing:border-box; }}
    body {{
      margin:0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color:var(--ink);
      background:var(--paper);
      letter-spacing:0;
    }}
    a {{ color:var(--blue); text-decoration:none; }}
    a:hover {{ text-decoration:underline; }}
    .shell {{ max-width:1280px; margin:0 auto; padding:26px 22px; }}
    {pulse_html.global_header_styles()}
    .page-header {{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:20px;
      align-items:start;
      padding-bottom:20px;
      border-bottom:1px solid var(--line);
    }}
    h1 {{ margin:0; font-size:37px; line-height:1.08; font-weight:780; overflow-wrap:anywhere; text-wrap:balance; }}
    h2 {{ margin:0; font-size:18px; line-height:1.25; text-wrap:balance; }}
    p {{ margin:7px 0 0; color:var(--muted); }}
    .page-actions, .week-chips {{ display:flex; flex-wrap:wrap; gap:9px; justify-content:flex-start; }}
    .week-chips {{ margin-top:12px; }}
    .page-actions a, .week-chips a, .session-links a {{
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:34px;
      padding:5px 11px;
      border:1px solid var(--line);
      border-radius:6px;
      background:var(--panel);
      font-weight:700;
      font-size:13px;
    }}
    .page-actions a {{ border-color:#bdd0ea; background:var(--blue-soft); color:var(--blue); }}
    .week-chips a {{ color:var(--ink); gap:.3em; }}
    .stale-flag {{ display:inline-block; margin:10px 0 0; padding:3px 9px; border:1px solid var(--amber); border-radius:6px; background:var(--amber-soft); color:var(--amber); font-size:14px; font-weight:650; }}
    .week-facts {{ margin-top:12px; max-width:860px; font-size:15px; line-height:1.5; }}
    .eyebrow {{
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .eyebrow a {{ color:inherit; }}
    .radar, .week-compare {{
      margin-top:18px;
      border:1px solid var(--line);
      border-radius:12px;
      background:var(--panel);
      padding:18px;
    }}
    .radar-head h2 {{ margin:5px 0 0; font-size:25px; line-height:1.15; }}
    .radar-method {{ margin-top:8px; max-width:860px; font-size:13px; }}
    .radar-list {{ margin:8px 0 0; padding:0; list-style:none; }}
    .radar-row {{
      display:grid;
      grid-template-columns:minmax(0,1fr) 220px 200px;
      gap:10px 22px;
      align-items:start;
      padding:14px 0;
      border-bottom:1px solid var(--line);
      break-inside:avoid;
    }}
    .radar-row:last-child, .radar-row.is-last {{ border-bottom:0; }}
    .radar-main {{ display:grid; gap:6px; align-content:start; }}
    .radar-main > .eyebrow {{ display:block; }}
    .radar-title {{ display:block; font-size:16px; font-weight:750; line-height:1.3; overflow-wrap:anywhere; }}
    .radar-title a {{ color:var(--ink); }}
    .radar-titles {{ display:grid; gap:3px; margin:0; padding:0; list-style:none; }}
    .radar-group-title {{ font-size:15px; font-weight:650; line-height:1.3; color:var(--ink); overflow-wrap:anywhere; }}
    .radar-group-more {{ font-size:13px; }}
    .radar-siblings {{ margin:0; font-size:13px; line-height:1.4; color:var(--muted); overflow-wrap:anywhere; }}
    .radar-trace {{ margin:0; font-size:12px; line-height:1.4; color:var(--muted); }}
    .radar-summary {{
      margin:4px 0 0;
      padding:0 0 0 8px;
      border-left:2px solid var(--line);
    }}
    .radar-summary p {{ margin:0; font-size:13px; line-height:1.5; color:var(--ink); }}
    .radar-summary .radar-receipts {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }}
    .radar-receipts a, .radar-receipts span {{
      display:inline-flex;
      align-items:center;
      min-height:22px;
      padding:2px 7px;
      border:1px solid var(--line);
      border-radius:999px;
      background:var(--paper);
      font-size:12px;
      color:var(--ink);
    }}
    .radar-badge {{ justify-self:start; color:var(--amber); border-color:var(--amber); }}
    .radar-badge:visited {{ color:var(--amber); }}
    .radar-open {{ margin:2px 0 0; font-size:13px; }}
    .radar-share {{ display:grid; gap:3px; align-content:start; padding-top:2px; }}
    .radar-share strong {{ font-size:18px; font-weight:750; font-variant-numeric:tabular-nums; line-height:1.2; }}
    .radar-share small {{ font-size:12px; color:var(--muted); }}
    .radar-bar {{ height:8px; margin-top:4px; border-radius:999px; background:var(--line); overflow:hidden; }}
    .radar-bar span {{ display:block; height:100%; border-radius:999px; background:var(--teal); }}
    .radar-who {{ display:grid; gap:6px; align-content:start; padding-top:2px; }}
    .who-stack {{ display:flex; overflow:hidden; height:10px; border-radius:999px; background:var(--line); }}
    .who-stack.empty {{ outline:1px solid var(--line); }}
    .radar-legend {{ margin:0; font-size:12px; line-height:1.4; color:var(--muted); }}
    .radar-row a {{ text-decoration-line:underline; text-decoration-color:transparent; text-underline-offset:2px; }}
    .radar-row a:hover {{ text-decoration-color:currentColor; }}
    .radar-row a:visited {{ text-decoration-color:var(--muted); }}
    .radar-row a:focus-visible {{ outline:2px solid var(--blue); outline-offset:2px; border-radius:2px; }}
    .radar-row[hidden] {{ display:none; }}
    .radar-filter {{ margin-top:12px; }}
    .radar-filter .chip-row {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:6px; }}
    .radar-filter .chip {{
      min-height:30px; padding:4px 11px; border:1px solid var(--line); border-radius:999px;
      background:var(--panel); color:var(--ink); font:inherit; font-size:13px; font-weight:650; cursor:pointer;
    }}
    .radar-filter .chip.is-active {{ border-color:var(--blue); background:var(--blue-soft); color:var(--blue); }}
    .radar-filter .chip:focus-visible {{ outline:2px solid var(--blue); outline-offset:2px; }}
    {pulse_html.POLITIKFELD_CHIP_CSS}
    .radar-also {{ margin:14px 0 0; font-size:13px; line-height:1.5; color:var(--ink); }}
    .radar-also a {{ text-decoration:underline; text-underline-offset:2px; }}
    .week-head {{
      display:flex;
      justify-content:space-between;
      gap:14px;
      align-items:start;
      padding-bottom:14px;
      border-bottom:1px solid var(--line);
    }}
    .week-head h2 {{ margin:5px 0 0; font-size:25px; line-height:1.15; }}
    .week-sub {{ margin:6px 0 0; max-width:760px; font-size:13px; line-height:1.45; }}
    .feature-state {{
      display:inline-flex;
      align-items:center;
      min-height:26px;
      padding:3px 9px;
      border:1px solid rgba(23,26,31,.14);
      border-radius:999px;
      background:rgba(255,255,255,.72);
      color:#3f4a59;
      font-size:12px;
      font-weight:750;
      white-space:nowrap;
    }}
    .feature-link {{
      display:inline-flex;
      justify-self:start;
      align-items:center;
      min-height:34px;
      padding:5px 11px;
      border:1px solid rgba(23,26,31,.14);
      border-radius:6px;
      background:#fff;
      font-size:13px;
      font-weight:750;
    }}
    .week-grid {{
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:16px;
      margin-top:16px;
    }}
    .week-card {{
      display:grid;
      min-width:0;
      gap:10px;
      align-content:start;
      border:1px solid var(--line);
      border-radius:10px;
      background:#fbfcfd;
      padding:14px;
    }}
    .week-card h3 {{
      margin:0;
      font-size:13px;
      font-weight:750;
      text-transform:uppercase;
      letter-spacing:.05em;
      color:var(--muted);
    }}
    .votes-card {{ grid-column:1 / -1; }}
    .votes-card .eyebrow {{ margin-bottom:-6px; }}
    .week-text {{ margin:0; font-size:15px; line-height:1.45; color:var(--ink); }}
    .vote-row {{ font-size:13px; }}
    .week-metrics {{
      display:grid;
      grid-template-columns:repeat(3, minmax(0,1fr));
      gap:8px;
    }}
    .week-metric {{
      border:1px solid var(--line);
      border-radius:8px;
      background:var(--panel);
      padding:9px 10px;
    }}
    .week-metric span {{
      display:block;
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .week-metric strong {{ display:block; margin-top:3px; font-size:21px; }}
    .week-metric-foot {{
      display:flex;
      flex-wrap:wrap;
      align-items:baseline;
      gap:6px;
      margin-top:5px;
    }}
    .week-metric-foot em {{ color:var(--muted); font-size:12px; font-style:normal; }}
    .week-delta {{ font-size:12px; font-weight:750; white-space:nowrap; }}
    .week-delta.up {{ color:var(--teal); }}
    .week-delta.down {{ color:var(--amber); }}
    .week-delta.flat {{ color:var(--muted); }}
    .week-spark {{
      display:flex;
      align-items:flex-end;
      gap:3px;
      height:56px;
      padding:6px;
      border-radius:8px;
      background:#edf0f4;
    }}
    .week-spark > .spark-week {{
      display:flex;
      flex:1;
      flex-direction:column;
      justify-content:flex-end;
      min-width:4px;
      height:100%;
    }}
    .spark-week > span {{ flex:none; }}
    .spark-week > .spark-bar {{
      border-radius:3px 3px 0 0;
      background:var(--teal);
    }}
    .week-spark > .spark-week:last-child > .spark-bar {{ background:var(--blue); }}
    /* A cut week (ADR 0006): the dashed cap is the Reden DIP lists after the cut,
       the dashed ring a count that is open. Interim var(--muted), as the dossier's
       .cut-gap; both move to --edge (DESIGN.md slip-edge) with the DESIGN.md palette. */
    .spark-week > .spark-gap {{
      box-sizing:border-box;
      border:1px dashed var(--muted);
      border-bottom:0;
      border-radius:3px 3px 0 0;
      background:transparent;
    }}
    .spark-week > .spark-bar.open {{ outline:1px dashed var(--muted); outline-offset:1px; }}
    .week-spark.empty {{ background:#edf0f4; }}
    /* The sparkline's values as text (DESIGN.md, Accessibility: a chart's table).
       Table rules from DESIGN.md (hairlines, scope="row", numbers right-aligned in
       mono); colours stay on the interim :root variables of this page. */
    /* A grid item grows to its min-content: the card (min-width:0 above) and its
       details both need min-width:0, or the table widens the page. */
    .spark-table {{ min-width:0; }}
    .spark-table summary {{
      display:list-item;
      list-style-position:inside;
      min-height:44px;
      line-height:44px;
      color:var(--muted);
      font-size:12px;
      cursor:pointer;
    }}
    .spark-table summary:hover {{ color:var(--ink); }}
    .spark-table summary:focus-visible {{ outline:2px solid var(--blue); outline-offset:2px; border-radius:2px; }}
    .spark-table table {{ width:100%; border-collapse:collapse; font-size:12px; }}
    .spark-table :is(th, td) {{
      padding:4px 6px;
      border-top:1px solid var(--line);
      text-align:left;
      vertical-align:top;
    }}
    .spark-table thead th {{ color:var(--muted); font-weight:600; }}
    .spark-table th[scope="row"] {{ font-weight:600; white-space:nowrap; }}
    .spark-table .num {{
      text-align:right;
      font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-variant-numeric:tabular-nums;
    }}
    .spark-table thead .num {{ font-family:inherit; }}
    .spark-table td:last-child {{ overflow-wrap:anywhere; }}
    /* The Puls copy of Daten's .table-scroll (each page carries its own style):
       a table wider than its card scrolls here, never the page. */
    .spark-table-scroll {{ max-width:100%; overflow-x:auto; }}
    .spark-table-scroll:focus-visible {{ outline:2px solid var(--blue); outline-offset:2px; border-radius:2px; }}
    /* The global dark theme gives every details a panel and mutes every th; the
       table sits on its card, and its week labels head their rows. .week-card
       outweighs the (0,3,1) of that rule's :is() list. */
    :root[data-theme="dark"] .week-card .spark-table {{ background:transparent !important; }}
    :root[data-theme="dark"] .spark-table th[scope="row"] {{ color:var(--ink) !important; }}
    .week-list {{ display:grid; gap:8px; margin:0; padding:0; list-style:none; }}
    .week-row {{
      display:grid;
      grid-template-columns:minmax(96px,1.1fr) minmax(0,2fr) auto auto;
      align-items:center;
      gap:9px;
    }}
    .week-list-current-only .week-row {{
      grid-template-columns:minmax(96px,1.1fr) minmax(0,2fr) auto;
    }}
    /* Redeanteil: the rows outside the Zusammenschlüsse start below a rule. */
    .week-row-split {{ border-top:1px solid var(--line); padding-top:8px; }}
    .week-label {{
      color:var(--muted);
      font-size:12px;
      overflow-wrap:anywhere;
    }}
    /* Vorgangstyp labels link to the glossary on sources.html and carry the
       one-line explanation as data-tip, shown as a CSS-only bubble on hover and
       keyboard focus. Touch devices get no bubble; tapping follows the link. */
    a.week-label {{
      position:relative;
      color:inherit;
      text-decoration:underline dotted;
      text-decoration-thickness:1px;
      text-underline-offset:2px;
    }}
    a.week-label:hover,
    a.week-label:focus-visible {{ color:var(--ink); }}
    a.week-label:focus-visible {{ outline:2px solid var(--blue); outline-offset:2px; border-radius:2px; }}
    a.week-label[data-tip]::after {{
      content:attr(data-tip);
      position:absolute;
      left:0;
      bottom:calc(100% + 6px);
      z-index:5;
      width:max-content;
      max-width:min(260px, 70vw);
      padding:7px 9px;
      border-radius:6px;
      background:#273142;
      color:#fff;
      font-size:12px;
      font-weight:400;
      line-height:1.4;
      white-space:normal;
      text-align:left;
      box-shadow:0 4px 14px rgba(20,30,45,.18);
      opacity:0;
      visibility:hidden;
      transform:translateY(2px);
      pointer-events:none;
      transition:opacity .12s ease, transform .12s ease, visibility 0s linear .12s;
    }}
    a.week-label[data-tip]:hover::after,
    a.week-label[data-tip]:focus-visible::after {{
      opacity:1;
      visibility:visible;
      transform:none;
      transition-delay:0s;
    }}
    @media (hover: none) {{
      a.week-label[data-tip]::after {{ display:none; }}
    }}
    @media (pointer:coarse) {{
      .page-actions a, .week-chips a, .session-links a, .feature-link {{ min-height:44px; }}
      .radar-filter .chip {{ min-height:44px; }}
      .radar-open a {{ display:inline-block; min-height:44px; padding:12px 0; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      a.week-label[data-tip]::after {{ transition:none; transform:none; }}
    }}
    .week-note a {{ color:inherit; text-decoration:underline; text-underline-offset:2px; }}
    .week-note a:hover,
    .week-note a:focus-visible {{ color:var(--ink); }}
    .week-bar {{
      display:block;
      height:9px;
      border-radius:999px;
      background:#edf0f4;
      overflow:hidden;
    }}
    .week-bar span {{ display:block; height:100%; border-radius:999px; }}
    .week-row strong {{ font-size:13px; }}
    .week-row.return-row {{
      grid-template-columns:minmax(0,1fr);
      gap:3px;
      padding-bottom:8px;
      border-bottom:1px solid var(--line);
    }}
    .week-row.return-row:last-child {{ border-bottom:0; padding-bottom:0; }}
    .week-row.return-row strong {{ font-size:14px; line-height:1.35; }}
    .week-trace {{
      display:flex;
      flex-wrap:wrap;
      align-items:center;
      gap:7px;
      font-size:12px;
    }}
    .week-trace em {{ color:var(--muted); font-style:normal; }}
    .week-note {{
      margin:0;
      color:var(--muted);
      font-size:12px;
      line-height:1.45;
    }}
    .badge {{
      display:inline-flex;
      align-items:center;
      min-height:23px;
      padding:3px 8px;
      border:1px solid var(--line);
      border-radius:999px;
      background:#fbfcfd;
      color:#333a45;
      font-size:12px;
      white-space:nowrap;
    }}
    .session-links {{ display:flex; flex-wrap:wrap; gap:9px; margin-top:16px; }}
    footer {{ padding:24px 0 4px; color:var(--muted); font-size:12px; }}
    @media (max-width: 980px) {{
      .page-header, .week-grid {{ grid-template-columns:1fr; }}
      .page-actions {{ justify-content:flex-start; }}
      .radar-row {{ grid-template-columns:minmax(0,1fr) 200px; }}
      .radar-who {{ grid-column:1 / -1; }}
    }}
    @media (max-width: 700px) {{
      .shell {{ padding:16px 14px; }}
      h1 {{ font-size:29px; }}
      .radar-row {{ grid-template-columns:1fr; gap:10px; }}
      .radar-share {{ max-width:320px; }}
      .week-head {{ display:grid; }}
      .feature-state {{ justify-self:start; white-space:normal; }}
      .week-metrics {{ grid-template-columns:1fr 1fr; }}
      .week-row {{ grid-template-columns:minmax(80px,1fr) minmax(0,1.6fr) auto auto; }}
      .week-list-current-only .week-row {{ grid-template-columns:minmax(80px,1fr) minmax(0,1.6fr) auto; }}
    }}
    @media (max-width: 460px) {{
      .week-metrics {{ grid-template-columns:1fr; }}
      .week-row {{ grid-template-columns:minmax(0,1fr) auto auto; }}
      .week-list-current-only .week-row {{ grid-template-columns:minmax(0,1fr) auto; }}
      .week-row .week-bar {{ grid-column:1 / -1; order:3; }}
    }}
    @media print {{
      .page-actions {{ display:none; }}
      /* An opt-in print rule for a details: the sparkline's table prints open, as the
         chart's values. The Sitzungen page's excluded list and the dossier's cut list
         have their own. A rule for every details was rejected, since it would print
         every speech text, the nav menu and the vote-wall lists. Browsers without
         ::details-content print the table closed (progressive enhancement). */
      .spark-table::details-content {{ content-visibility:visible; display:block; }}
      .spark-table-scroll {{ overflow:visible; }}
      .spark-table summary {{ list-style:none; min-height:0; line-height:inherit; color:var(--ink); cursor:auto; }}
      .spark-table tr {{ break-inside:avoid; }}
    }}{next_sitting_css}
  </style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(active="pulse")}
    <header class="page-header">
      <div>
        <span class="eyebrow">{header["eyebrow"]}</span>
        <h1>{header["h1"]}</h1>{stale_flag}
        <nav class="week-chips" aria-label="Sitzungen dieser Woche">{render_sitting_chips(week_entries)}</nav>
        <p class="week-facts">{header["facts"]}</p>{undated_note}{next_sitting_html}
      </div>
      <nav class="page-actions" aria-label="Seitenaktionen">
        <a href="#wochenvergleich">Wochenvergleich</a>
        <a href="{newest_href}">Neuestes Protokoll</a>
      </nav>
    </header>
{radar_html}{week_compare_html}
    <footer>
      Statischer Prototyp. Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung.{store_note}
      <span class="session-links"><a href="overview.html">Sitzungen</a><a href="bills/index.html">Gesetzesvorhaben</a><a href="abgeordnete/index.html">Abgeordnete</a><a href="sources.html">Quellen</a></span> {pulse_html.render_legal_links(depth=0)}
    </footer>
  </div>
  {pulse_html.page_scripts(features)}{next_sitting_script}
</body>
</html>
    """
