"""overview.html: every Sitzung with a Dossier by Wahlperiode, and the sittings the
data leaves out. ``build_site.read_sitting_rows`` reads the rows."""
from __future__ import annotations

from typing import Any, Mapping, Sequence

import derive
import render_html as pulse_html
from features import Selection
from site_store import Listed, StoredSitting
from sitting_coverage import EXCLUSION_REASONS

from ..common import day_html, dossier_path, protocol_wahlperiode


# Order Wahlperiode buckets numerically, newest first. The bucket keys are
# strings, so a plain sort puts "9" above "21". The non-numeric fallback bucket
# ("unbekannt", used when a document number names no Wahlperiode) sorts after
# every real period.
def period_sort_key(period: str) -> tuple[int, int, str]:
    if period.isdigit():
        return (0, -int(period), "")
    return (1, 0, period)


def _excluded_sittings_list(exclusions: Sequence[Mapping[str, Any]]) -> str:
    """The excluded sittings (``site_store.coverage_exclusions``, in sitting
    order) with number, date and reason, newest first (DESIGN.md, Lists); ""
    without one, since an empty record does not mean that no sitting is missing."""
    if not exclusions:
        return ""
    rows = "".join(
        f"""
        <li data-excluded-sitting="{pulse_html.esc(entry["document_number"])}">
          <div class="excluded-head">{day_html(entry["date"]) if entry["date"] else "Datum nicht angegeben"} <span>Sitzung {pulse_html.esc(entry["document_number"])}</span></div>
          <div>{pulse_html.esc(EXCLUSION_REASONS[entry["reason"]])}</div>
          <div class="muted">{pulse_html.esc(entry["reason_detail"])}</div>
        </li>"""
        for entry in reversed(exclusions)
    )
    summary = pulse_html.format_count(len(exclusions), "ausgeschlossene Sitzung", "ausgeschlossene Sitzungen")
    absent = "Diese Sitzung steht" if len(exclusions) == 1 else "Diese Sitzungen stehen"
    return f"""<details class="excluded-sittings">
      <summary>{summary} (alle Wahlperioden): Nummer, Datum und Grund</summary>
      <p class="muted">{absent} nicht im Datenbestand. Andere Sitzungen ohne Dossier, etwa aus früheren Wahlperioden oder noch nicht abgerufene, sind hier nicht aufgeführt.</p>
      <ul class="excluded-list">{rows}
      </ul>
    </details>"""


def render_overview_script() -> str:
    """The Wahlperiode filter of overview.html. It stands right after the count
    line, before any card is parsed, so a page opened with ``?wahlperiode=18``
    never shows the other Wahlperioden first."""
    return """<script>
    (() => {
      const root = document.documentElement;
      const buttons = [...document.querySelectorAll('[data-wahlperiode-button]')];
      const count = document.querySelector('[data-session-count]');
      const total = buttons[0].dataset.count;  // "Alle", whose value is ''
      let active = '';
      const show = (value) => {
        active = value;
        let shown = total;
        buttons.forEach((button) => {
          const on = button.dataset.wahlperiodeButton === value;
          button.setAttribute('aria-pressed', on ? 'true' : 'false');
          if (on) shown = button.dataset.count;
        });
        if (value) root.dataset.wahlperiodeFilter = value;
        else delete root.dataset.wahlperiodeFilter;
        const number = document.createElement('strong');
        number.textContent = shown;
        count.replaceChildren(number, value ? ` von ${total} Sitzungen mit Dossier` : ' Sitzungen mit Dossier');
        try {
          const url = new URL(window.location.href);
          if (value) url.searchParams.set('wahlperiode', value);
          else url.searchParams.delete('wahlperiode');
          window.history.replaceState(window.history.state, '', url);
        } catch (err) {
          // A page opened from disk may refuse the new URL; the filter works without it.
        }
      };
      buttons.forEach((button) => button.addEventListener('click', () => {
        const value = button.dataset.wahlperiodeButton;
        show(value === active ? '' : value);
      }));
      // Only the first value counts. One that no button carries shows every card and is taken out of the URL.
      const wanted = new URLSearchParams(window.location.search).get('wahlperiode');
      if (wanted !== null) show(buttons.some((button) => button.dataset.wahlperiodeButton === wanted) ? wanted : '');
    })();
  </script>"""


def page(
    sittings: Sequence[StoredSitting],
    listed: Listed,
    *,
    features: Selection,
    bill_count: int = 0,
    database_page_href: str | None = None,
    exclusions: Sequence[Mapping[str, Any]] = (),
    warnings: Mapping[str, int] | None = None,
) -> str:
    """``sittings`` newest first, ``exclusions`` in sitting order, as
    ``site_store`` gives them. ``warnings`` counts the parser's warnings per
    protocol id; the store does not hold them yet (A4 slice 3)."""
    # One card per Sitzung, grouped by Wahlperiode: title linking to the Dossier,
    # its three figures, a preview of the four busiest agenda items, and the
    # source links (XML/PDF) plus a warning count when extraction flagged something.
    cards_by_period: dict[str, list[str]] = {}
    database_page_link = (
        f'<a href="{pulse_html.esc(database_page_href)}">Daten</a>' if database_page_href else ""
    )
    database_footer_link = f" · {database_page_link}" if database_page_link else ""
    for sitting in sittings:
        top_preview = []
        for item in derive.busiest_items(sitting.items):
            label, title = pulse_html.listed_label_and_title({"top_id": item.top_id, "heading": item.heading})
            top_preview.append(
                "<li>"
                f"<span>{pulse_html.esc(label)}</span>"
                f"<strong>{pulse_html.esc(pulse_html.short(title, 110))}</strong>"
                f"<em>{item.speech_count} Reden</em>"
                "</li>"
            )
        warning_count = (warnings or {}).get(sitting.id)
        warning_html = ""
        if warning_count:
            warning_label = "Warnung" if warning_count == 1 else "Warnungen"
            warning_html = f'<span class="warn">{warning_count} {warning_label}</span>'
        source_links = []
        for label, url in (("XML", sitting.xml_url), ("PDF", sitting.pdf_url)):
            safe_url = pulse_html.safe_href(url)
            if safe_url:
                source_links.append(f'<a href="{pulse_html.esc(safe_url)}">{label}</a>')

        href = pulse_html.esc(dossier_path(sitting.number))
        cards_by_period.setdefault(protocol_wahlperiode(sitting.number), []).append(
            f"""
            <article class="session-card">
              <div class="session-main">
                <div>
                  <span class="eyebrow">BT-PlPr. {pulse_html.esc(sitting.number)}</span>
                  <h4><a href="{href}">{pulse_html.esc(sitting.title)}</a></h4>
                  <p>{pulse_html.esc(sitting.date)}{pulse_html.distributed_phrase({"verteildatum": sitting.distributed})}</p>
                </div>
                <a class="open-button" href="{href}">Öffnen</a>
              </div>
              <div class="metrics">
                <div><span>TOPs</span><strong>{sitting.item_count}</strong></div>
                <div><span>Reden</span><strong>{sitting.speech_count}</strong></div>
                <div><span>Drucksachen</span><strong>{sitting.document_count}</strong></div>
              </div>
              <ul class="top-preview">{''.join(top_preview)}</ul>
              <div class="session-links">
                {''.join(source_links)}
                {warning_html}
              </div>
            </article>
            """
        )

    periods = sorted(cards_by_period, key=period_sort_key)
    period_counts = {period: len(cards_by_period[period]) for period in periods}
    group_parts = []
    for period in periods:
        title = f"{period}. Wahlperiode" if period.isdigit() else "Wahlperiode unbekannt"
        group_parts.append(f"""
    <div class="session-period" data-wahlperiode="{pulse_html.esc(period)}">
      <h3>{pulse_html.esc(title)} <span>{pulse_html.format_count(period_counts[period], "Sitzung mit Dossier", "Sitzungen mit Dossier")}</span></h3>
      <div class="sessions">{"".join(cards_by_period[period])}</div>
    </div>""")
    session_groups = "".join(group_parts) or (
        '<section class="sessions"><p class="muted">In diesem Build wurden keine Detaildossiers erzeugt.</p></section>'
    )

    # The numbers on the buttons are the cards each one leaves, so they count the
    # dossiers, not the DIP catalogue.
    total = pulse_html.format_int(len(sittings))
    count_line = ""
    if periods:
        noun = "Sitzung" if len(sittings) == 1 else "Sitzungen"
        count_line = (
            f'<p class="session-count" data-session-count aria-live="polite"><strong>{total}</strong> {noun} mit Dossier</p>'
        )
    # One Wahlperiode leaves nothing to filter: no buttons, no script, no hiding rules.
    period_filter = filter_script = filter_css = filter_noscript = ""
    if len(periods) > 1:
        buttons = [f'<button type="button" data-wahlperiode-button="" aria-pressed="true" data-count="{total}">Alle ({total})</button>']
        for period in periods:
            count = pulse_html.format_int(period_counts[period])
            label = f"WP {period}" if period.isdigit() else "Unbekannt"
            buttons.append(
                f'<button type="button" data-wahlperiode-button="{pulse_html.esc(period)}" aria-pressed="false" '
                f'data-count="{count}">{pulse_html.esc(label)} ({count})</button>'
            )
        # DESIGN.md (Controls, Filters) asks for a native <select> from seven
        # options on; today there are five.
        period_filter = f"""<section class="period-filter" role="group" aria-labelledby="period-filter-label">
      <span class="period-filter-label" id="period-filter-label">Nach Wahlperiode</span>
      {"".join(buttons)}
    </section>"""
        filter_script = render_overview_script()
        # The script only names the chosen Wahlperiode on the root element; these
        # rules hide the other groups, also those the parser has yet to reach.
        filter_css = "".join(
            f"""
    :root[data-wahlperiode-filter="{period}"] .session-period:not([data-wahlperiode="{period}"]) {{ display:none; }}"""
            for period in periods
        )
        filter_noscript = "<noscript><style>.period-filter { display:none; }</style></noscript>"
    newest_number, newest_date = (sittings[0].number, sittings[0].date) if sittings else (None, None)
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Sitzungen</title>
  {pulse_html.page_head(features)}
  <style>
    :root {{
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --blue:#174ea6;
      --amber:#9a5a00;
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
    .shell {{ max-width:1360px; margin:0 auto; padding:28px 22px; }}
    {pulse_html.global_header_styles()}
    .page-header {{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:24px;
      align-items:end;
      padding-bottom:22px;
      border-bottom:1px solid var(--line);
    }}
    h1 {{ margin:0; font-size:36px; line-height:1.1; }}
    .subtitle {{ margin:8px 0 0; color:var(--muted); }}
    .latest {{
      display:grid;
      gap:4px;
      min-width:220px;
      margin-top:9px;
      padding:12px 14px;
      border:1px solid var(--line);
      border-radius:8px;
      background:white;
      font-size:13px;
    }}
    .latest span, .eyebrow, .metrics span {{
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .latest strong {{ font-size:18px; }}
    .summary-band {{
      display:grid;
      grid-template-columns:repeat(4, minmax(0,1fr));
      gap:12px;
      margin-top:18px;
    }}
    .summary-band div {{
      border:1px solid var(--line);
      border-radius:8px;
      background:white;
      padding:13px 14px;
    }}
    .summary-band span {{
      display:block;
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .summary-band strong {{
      display:block;
      margin-top:4px;
      font-size:25px;
    }}
    .summary-band + p {{ margin-top:12px; }}
    .period-filter {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin-top:22px; }}
    .period-filter-label {{ flex-basis:100%; font-size:14px; font-weight:700; }}
    .period-filter button {{
      min-height:44px;
      padding:8px 14px;
      border:1px solid #85878C;
      border-radius:2px;
      background:transparent;
      color:var(--ink);
      font:inherit;
      font-size:14px;
      cursor:pointer;
    }}
    .period-filter button:hover {{ border-color:var(--ink); }}
    .period-filter button[aria-pressed="true"] {{ background:var(--ink); color:var(--paper); }}
    .period-filter button:focus-visible {{ outline:2px solid var(--ink); outline-offset:2px; }}
    .session-count {{ margin-top:14px; color:var(--ink); font-size:14px; }}
    .excluded-sittings {{
      margin-top:18px;
      padding:0 14px;
      border:1px solid var(--line);
      border-radius:8px;
      background:var(--panel);
      font-size:14px;
      line-height:1.45;
      overflow-wrap:anywhere;
    }}
    .excluded-sittings summary {{ min-height:44px; padding:12px 0; cursor:pointer; }}
    .excluded-sittings summary:focus-visible {{ outline:2px solid var(--ink); outline-offset:2px; }}
    .excluded-sittings p {{ margin:0 0 12px; }}
    .excluded-sittings p, .excluded-list div {{ max-width:780px; }}
    .excluded-list {{ list-style:none; margin:0; padding:0; }}
    .excluded-list li {{ padding:12px 0; border-top:1px solid var(--line); }}
    .excluded-head {{ font-weight:700; }}
    .excluded-head span {{ margin-left:8px; }}
    .sessions {{ display:grid; gap:14px; margin-top:18px; }}
    .session-period {{ margin-top:32px; padding-top:16px; border-top:1px solid var(--line); }}
    .session-period h3 {{ margin:0 0 12px; font-size:24px; line-height:1.2; }}
    .session-period h3 span {{ margin-left:6px; color:var(--muted); font-size:14px; font-weight:400; }}
    .session-period .sessions {{ margin-top:0; }}
    .session-card {{
      background:var(--panel);
      border:1px solid var(--line);
      border-radius:8px;
      padding:18px;
    }}
    .session-main {{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:18px;
      align-items:start;
    }}
    .session-card h4 {{ margin:5px 0 0; font-size:22px; line-height:1.25; }}
    p {{ margin:6px 0 0; color:var(--muted); }}
    .open-button {{
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-width:76px;
      min-height:34px;
      padding:5px 12px;
      border:1px solid #bdd0ea;
      border-radius:6px;
      background:#eef5ff;
      font-weight:700;
    }}
    .metrics {{
      display:grid;
      grid-template-columns:repeat(3, minmax(90px,1fr));
      gap:10px;
      margin-top:16px;
    }}
    .metrics div {{
      border:1px solid #e2e7ef;
      border-radius:8px;
      padding:9px 10px;
      background:#fbfcfd;
    }}
    @media screen {{
    :root[data-theme="dark"] .metrics div {{ background:var(--surface-2); border-color:var(--line); }}
    }}
    .metrics strong {{ display:block; margin-top:3px; font-size:21px; }}
    .top-preview {{
      list-style:none;
      display:grid;
      gap:8px;
      margin:16px 0 0;
      padding:0;
    }}
    .top-preview li {{
      display:grid;
      grid-template-columns:128px minmax(0,1fr) 82px;
      gap:12px;
      align-items:start;
      padding-bottom:8px;
      border-bottom:1px solid #eef1f5;
      font-size:13px;
    }}
    .top-preview li:last-child {{ border-bottom:0; padding-bottom:0; }}
    .top-preview span, .top-preview em {{ color:var(--muted); font-style:normal; }}
    .top-preview strong {{ overflow-wrap:anywhere; }}
    .session-links {{
      display:flex;
      flex-wrap:wrap;
      gap:10px;
      align-items:center;
      margin-top:14px;
      font-size:13px;
    }}
    .session-links a {{
      display:inline-flex;
      min-height:26px;
      align-items:center;
      padding:3px 8px;
      border:1px solid var(--line);
      border-radius:6px;
      background:#fff;
      font-weight:650;
    }}
    .warn {{ color:#8a4a00; }}
    @media screen {{
      :root[data-theme="dark"] .open-button {{ background:var(--panel); border-color:var(--line); }}
      :root[data-theme="dark"] .warn {{ color:var(--amber); }}
    }}
    .section-head {{
      margin-top:26px;
      padding-top:20px;
      border-top:1px solid var(--line);
    }}
    .section-head h2 {{
      margin:0;
      font-size:24px;
      line-height:1.2;
    }}
    .section-head p {{
      max-width:780px;
      line-height:1.45;
    }}
    .muted {{ color:var(--muted); }}
    footer {{ padding-top:24px; color:var(--muted); font-size:12px; }}
    @media (max-width: 940px) {{
      .summary-band {{ grid-template-columns:1fr; }}
    }}
    @media (max-width: 740px) {{
      .shell {{ padding:18px 14px; }}
      .page-header, .session-main {{ grid-template-columns:1fr; }}
      .page-header {{ grid-template-columns:1fr; }}
      h1 {{ font-size:29px; }}
      .session-period h3 {{ font-size:21px; }}
      .session-card h4 {{ font-size:19px; }}
      .metrics {{ grid-template-columns:1fr 1fr; }}
      .top-preview li {{ grid-template-columns:1fr; gap:3px; }}
    }}
    @media print {{
      .period-filter {{ display:none; }}
      .excluded-sittings::details-content {{ content-visibility:visible; display:block; }}
    }}{filter_css}
  </style>
  {filter_noscript}
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(active="overview")}
    <header class="page-header">
      <div>
        <h1>open-parlament</h1>
        <p class="subtitle">Dossiers zu den Plenarsitzungen dieses Builds, aus dem XML-Protokoll und der DIP-API.</p>
      </div>
      <div>
        <div class="latest">
          <span>Neueste API-Sitzung</span>
          <strong>{pulse_html.esc(listed.number)}</strong>
          <em>{pulse_html.esc(listed.date)}</em>
        </div>
      </div>
    </header>
    <section class="summary-band">
      <div><span>API-Sitzungen</span><strong>{listed.count}</strong></div>
      <div><span>Erzeugte Dossiers</span><strong>{len(sittings)}</strong></div>
      <div><span>Verfolgte Gesetzesvorhaben</span><strong>{pulse_html.esc(bill_count)}</strong></div>
      <div><span>Zuletzt erzeugt</span>
        <strong>{pulse_html.esc(newest_number)}</strong>
        <em>{pulse_html.esc(newest_date)}</em>
      </div>
    </section>
    <p class="muted">„Neueste API-Sitzung“ und die Kachel „API-Sitzungen“ zählen alle Sitzungen, die der DIP-Katalog dieses Builds führt, nicht nur die Sitzungen mit Dossier.</p>
    <div class="section-head">
      <h2>Erzeugte Dossiers</h2>
      <p>Diese Seiten enthalten die XML-Protokollauswertung, die Aufmerksamkeit je Tagesordnungspunkt, Rednerinnen und Redner, Reden, zugeordnete DIP-Positionen und -Aktivitäten, verknüpfte Drucksachen, namentliche Abstimmungen, Personendatensätze und die Roh-API-Nutzdaten.</p>
    </div>
    {period_filter}
    {count_line}
    {filter_script}
    {_excluded_sittings_list(exclusions)}
    {session_groups}
    <footer>
      Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung. <a href="puls.html">Wochenübersicht</a> · <a href="bills/index.html">Gesetzesvorhaben</a> · <a href="abgeordnete/index.html">Abgeordnete</a>{database_footer_link} · <a href="sources.html">Quellen</a> {pulse_html.render_legal_links(depth=0)}
    </footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
    """
