"""index.html: the newest Sitzung, the newest week, and the way to the other areas.
``build_site.read_sitting_rows`` reads the rows."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Sequence

import render_html as pulse_html
import sitting_coverage
import sitzungskalender
import weekly
from features import Selection
from site_store import StoredSitting

from ..common import day_html, dossier_path


def page(
    sittings: Sequence[StoredSitting],
    *,
    features: Selection,
    recipe_count: str,
    database_page_href: str | None = None,
    data_stand: str | None = None,
    downloads: bool = False,
    week: weekly.Week | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    sitzungskalender_cache: dict[str, Any] | None = None,
) -> str:
    """``sittings`` newest first, as ``site_store.sittings`` gives them; ``week``
    is the one --week names; ``recipe_count`` the number of the Daten page's SQL
    queries in words."""
    weeks = weekly.by_week(sittings)
    selected_week = weekly.select_week(weeks, week)
    esc = pulse_html.esc
    recovery = '<a class="home-action" href="overview.html">Sitzungen ansehen &rarr;</a>'
    if sittings:
        latest = sittings[0]
        sitting = f"""
          <p class="home-meta">Zuletzt verfügbar · Protokoll {esc(latest.number)}</p>
          <p>{day_html(latest.date) if weekly.iso_week_key(latest.date) else 'Sitzungsdatum nicht verfügbar'}</p>
          <p>Tagesordnung, Reden und vorliegende Abstimmungen der zuletzt verfügbaren Sitzung.</p>
          <a class="home-action" href="{esc(dossier_path(latest.number))}">Sitzungsprotokoll öffnen &rarr;</a>"""
    else:
        sitting = f'<p>Noch kein Sitzungsprotokoll verfügbar</p>{recovery}'

    # As on puls.html: the newest week is the last one even where --week names it.
    chosen = selected_week is not None and selected_week != max(weeks)
    week_heading = "Ausgewählte Sitzungswoche" if chosen else "Letzte Sitzungswoche"
    if selected_week is None:
        week_html = f'<p>Noch keine Woche auswertbar</p>{recovery}'
    else:
        monday = date.fromisocalendar(*selected_week, 1)
        sunday = monday + timedelta(days=6)
        period = " – ".join(day_html(d.isoformat()) for d in (monday, sunday))
        share = coverage.week(selected_week)
        count = share.sittings(len(weeks[selected_week]))
        comparison = weekly.comparison_week(weeks, selected_week) is not None
        description = "Themen und Redeanteile der ausgewählten Woche" if chosen else "Themen und Redeanteile der zuletzt erfassten Woche"
        if comparison:
            description += ", mit Vergleich zur vorherigen erfassten Woche"
        action = "Themen und Wochenvergleich öffnen" if comparison else "Themen der Woche öffnen"
        undated = len(sittings) - sum(len(bucket) for bucket in weeks.values())
        missing = f'<p class="home-meta">{pulse_html.format_count(undated, "Sitzung", "Sitzungen")} ohne Datum nicht berücksichtigt</p>' if undated else ""
        newest = max(date.fromisoformat(str(row.date)[:10]) for row in weeks[selected_week])
        planned = sitzungskalender.planned_note(sitzungskalender_cache, selected_week, newest)
        planned_html = f'<p class="home-meta">{planned}</p>' if planned else ""
        week_html = f"""
          <p class="home-meta">{esc(weekly.week_label(selected_week))} · {esc(count)}</p>
          <p>{period}</p>
          <p>{esc(description)}.</p>
          {planned_html}{missing}
          <a class="home-action" href="puls.html">{action} &rarr;</a>"""

    areas = [
        ("Sitzungen", "overview.html", "Sitzungsprotokolle und verfügbare Auswertungen im Archiv."),
        ("Abstimmungen", "votes/index.html", "Namentliche Abstimmungen, Ergebnisse und einzelne Stimmen."),
        ("Gesetzesvorhaben", "bills/index.html", "Beratungen im Plenum, Drucksachen und Verfahrensschritte zu einem Vorhaben."),
        ("Abgeordnete", "abgeordnete/index.html", "Reden und erfasste Abstimmungen einzelner Abgeordneter."),
    ]
    rows = "".join(
        f'<li><h3><a href="{esc(href)}">{esc(title)} &rarr;</a></h3><p>{esc(description)}</p></li>'
        for title, href, description in areas
    )
    data = ""
    if database_page_href:
        meta = f'<p class="home-meta">{esc(data_stand)}</p>' if data_stand else ""
        data = f'<li><h3><a href="{esc(database_page_href)}">Daten</a></h3><p>{"Downloads, " if downloads else ""}Datenstand{"" if downloads else ", Schema"} und {recipe_count} geprüfte SQL-Abfragen zu Personen, Reden, Vorgängen, Abstimmungen und Ausschüssen.</p>{meta}</li>'

    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Debatten und Entscheidungen im Bundestag</title>
  {pulse_html.page_head(features)}
  <style>
    :root {{
      --ink:#171a1f; --muted:#606a78; --line:#d9dee6; --paper:#f7f8fa;
      --panel:#ffffff; --blue:#174ea6; --teal:#0f766e; --blue-soft:#eef5ff;
    }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color:var(--ink); background:var(--paper); }}
    a {{ color:var(--blue); text-decoration:none; }}
    a:hover {{ text-decoration:underline; }}
    .shell {{ max-width:1180px; margin:0 auto; padding:22px 22px 48px; }}
    {pulse_html.global_header_styles()}
    .home-intro {{ padding:24px 0; }}
    .home-intro h1 {{ margin:0; max-width:900px; font-size:46px; line-height:1.05; font-weight:820; letter-spacing:-.02em; }}
    main p {{ margin:12px 0; font-size:16px; line-height:1.55; color:var(--muted); }}
    .home-periods {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:30px; }}
    .home-periods section, .home-section {{ padding:24px 0; border-top:1px solid var(--line); }}
    main h2 {{ margin:0 0 16px; font-size:26px; font-weight:780; letter-spacing:-.01em; }}
    .home-action, .home-rows a {{ display:inline-flex; align-items:center; min-height:44px; font-weight:750; }}
    main .home-meta {{ font-size:12px; }}
    .home-rows {{ list-style:none; padding:0; margin:0; }}
    .home-rows li {{ padding:16px 0; border-bottom:1px solid var(--line); }}
    .home-rows h3 {{ margin:0; font-size:20px; }}
    .home-rows p {{ margin:0; }}
    footer {{ margin-top:24px; padding-top:20px; border-top:1px solid var(--line); color:var(--muted); font-size:12px; line-height:1.6; }}
    @media (max-width:1023px) {{ .home-periods {{ grid-template-columns:1fr; gap:0; }} }}
    @media (max-width:600px) {{
      .shell {{ padding:16px 14px 40px; }}
      .home-intro h1 {{ font-size:34px; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header()}
    <main>
      <header class="home-intro">
        <h1>Debatten und Entscheidungen im Bundestag</h1>
        <p>Sitzungsprotokolle, Themen der Woche und Abstimmungen aus offiziellen Quellen.</p>
      </header>
      <div class="home-periods">
        <section aria-labelledby="latest-sitting"><h2 id="latest-sitting">Letzte Sitzung</h2>{sitting}</section>
        <section aria-labelledby="selected-week"><h2 id="selected-week">{week_heading}</h2>{week_html}</section>
      </div>
      <section class="home-section" aria-labelledby="other-areas">
        <h2 id="other-areas">Weitere Bereiche</h2><ul class="home-rows">{rows}</ul>
      </section>
      <section class="home-section" aria-labelledby="sources-data">
        <h2 id="sources-data">Quellen und Daten</h2>
        <ul class="home-rows"><li><h3><a href="sources.html">Quellen und Methode &rarr;</a></h3>
        <p>Offizielle Quellen, Verarbeitung und Grenzen der Auswertungen.</p></li>{data}</ul>
      </section>
    </main>
    <footer>Das XML-Protokoll gilt als maßgeblich. Datenquellen und Methode sind unter <a href="sources.html">Quellen</a> dokumentiert {pulse_html.render_legal_links(depth=0)}</footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
"""
