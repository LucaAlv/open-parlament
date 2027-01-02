"""bills/index.html and bills/bill-*.html: the list of Gesetzesvorhaben and one page
each. ``bill_rows.collect_bill_pages`` gives the records. The pages are always
written, including an honest empty state."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Sequence

import publication_state as publication
import render_html as pulse_html
import sitting_coverage
from derive import V1_FIRST_WAHLPERIODE
from features import Selection, publication_selection
from features import votes as votes_feature
from stable_ids import parse_wahlperiode


# Overview enhancement: static rows -> metadata matches -> ordered page.
# No visitor fetch; failures restore the same complete readable rows.
def render_bill_script() -> str:
    return r"""
  <script>
    (() => {
      const root = document.querySelector('[data-bills-index]');
      if (!root) return;
      const rows = Array.from(root.querySelectorAll('[data-bill-row]'));
      if (!rows.length) return;
      const list = root.querySelector('[data-bill-list]');
      const search = root.querySelector('[data-bill-search]');
      const year = root.querySelector('[data-bill-year]');
      const sort = root.querySelector('[data-bill-sort]');
      const reset = root.querySelector('[data-bill-reset]');
      const prev = root.querySelector('[data-bill-prev]');
      const next = root.querySelector('[data-bill-next]');
      const pager = root.querySelector('[data-bill-pagination]');
      const summary = root.querySelector('[data-bill-summary]');
      const criteria = root.querySelector('[data-bill-criteria]');
      const noResults = root.querySelector('[data-bill-no-results]');
      const unavailable = root.querySelector('[data-bill-unavailable]');
      const announcement = root.querySelector('[data-bill-announcement]');
      const controls = [search, year, sort, reset, prev, next];
      let failed = false;
      const fallback = () => {
        failed = true;
        rows.forEach(row => { row.hidden = false; if (list) list.appendChild(row); });
        controls.forEach(control => { if (control) control.disabled = true; });
        delete root.dataset.billReady;
        if (summary) summary.textContent = rows.length + ' Gesetzesvorhaben';
        if (criteria) criteria.textContent = '';
        if (noResults) noResults.hidden = true;
        if (pager) pager.hidden = true;
        if (reset) reset.hidden = true;
        if (unavailable) unavailable.hidden = false;
        if (announcement) announcement.textContent = unavailable ? unavailable.textContent : '';
      };
      const guarded = fn => () => {
        if (failed) return;
        try { fn(); } catch (error) { console.error(error); fallback(); }
      };
      try {
        if (!list || !summary || !criteria || !noResults || !unavailable ||
            !announcement || !pager || controls.some(control => !control)) {
          throw new Error('Incomplete law overview');
        }
        const collator = new Intl.Collator('de', { sensitivity: 'base', numeric: true });
        const records = rows.map(row => ({
          row, id: row.dataset.id, rank: Number(row.dataset.rank), title: row.dataset.title || '',
          date: row.dataset.date || '', search: row.dataset.search || ''
        }));
        const years = new Set(Array.from(year.options, option => option.value));
        const sorts = new Set(['date-desc', 'date-asc', 'title']);
        const readUrl = () => {
          const params = new URL(location.href).searchParams;
          const requestedPage = params.get('page') || '1';
          const page = /^\d+$/.test(requestedPage) ? Number(requestedPage) : 1;
          return {
            q: (params.get('q') || '').trim(),
            year: years.has(params.get('year')) ? params.get('year') : '',
            sort: sorts.has(params.get('sort')) ? params.get('sort') : 'date-desc',
            page: Number.isSafeInteger(page) && page > 0 ? page : 1
          };
        };
        let state = readUrl();
        const syncControls = () => {
          search.value = state.q;
          year.value = state.year;
          sort.value = state.sort;
        };
        const writeUrl = mode => {
          if (!mode) return;
          const url = new URL(location.href);
          for (const [key, value] of Object.entries({
            q: state.q, year: state.year,
            sort: state.sort === 'date-desc' ? '' : state.sort,
            page: state.page === 1 ? '' : String(state.page)
          })) {
            if (value) url.searchParams.set(key, value);
            else url.searchParams.delete(key);
          }
          if (mode === 'push' && url.href === location.href) return;
          // URL sync is a convenience: a throttled history API (Safari) must not
          // switch the whole list to the fallback.
          try { history[mode === 'push' ? 'pushState' : 'replaceState'](null, '', url); } catch {}
        };
        const apply = (mode = 'replace', focusResults = false, announce = true) => {
          state.q = search.value.trim();
          state.year = year.value;
          state.sort = sort.value;
          // Fold accents and ß exactly as in the build-time search metadata.
          const terms = state.q.toLowerCase().replace(/ß/g, 'ss').normalize('NFD').replace(/\p{M}/gu, '').split(/\s+/).filter(Boolean);
          const matches = records.filter(record =>
            terms.every(term => record.search.includes(term)) &&
            (!state.year || record.date.startsWith(state.year + '-'))
          );
          const stableTitle = (a, b) => collator.compare(a.title, b.title) ||
            (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
          matches.sort((a, b) => {
            if (state.sort === 'title') return stableTitle(a, b);
            if (!a.date || !b.date) return a.date ? -1 : b.date ? 1 : state.sort === 'date-asc' ? stableTitle(a, b) : a.rank - b.rank;
            const cmp = a.date < b.date ? -1 : a.date > b.date ? 1 : 0;
            if (state.sort === 'date-asc') return cmp || stableTitle(a, b);
            return -cmp || a.rank - b.rank;
          });
          const pages = Math.max(1, Math.ceil(matches.length / 20));
          state.page = Math.max(1, Math.min(state.page, pages));
          const start = (state.page - 1) * 20;
          const visible = new Set(matches.slice(start, start + 20).map(record => record.row));
          rows.forEach(row => { row.hidden = !visible.has(row); });
          // Non-matches follow in published order, so print (which shows every row) stays sorted.
          const matched = new Set(matches);
          matches.forEach(record => list.appendChild(record.row));
          records.forEach(record => { if (!matched.has(record)) list.appendChild(record.row); });
          summary.textContent = matches.length
            ? (start + 1) + '–' + Math.min(start + 20, matches.length) + ' von ' + matches.length + ' Gesetzesvorhaben'
            : '0 passende Gesetzesvorhaben';
          criteria.textContent = [
            state.q ? 'Suche: „' + state.q + '“' : '',
            state.year ? 'Letzte erfasste Aktivität: ' + state.year : ''
          ].filter(Boolean).join(' · ');
          noResults.hidden = matches.length !== 0;
          reset.hidden = !state.q && !state.year;
          pager.hidden = matches.length <= 20;
          prev.disabled = state.page === 1;
          next.disabled = state.page === pages;
          writeUrl(mode);
          announcement.textContent = focusResults || !announce ? '' : summary.textContent;
          if (focusResults) {
            summary.focus({ preventScroll: true });
            summary.scrollIntoView({ block: 'start', behavior: 'instant' });
          }
        };
        const changed = mode => guarded(() => { state.page = 1; apply(mode); });
        search.addEventListener('input', changed('replace'));
        year.addEventListener('change', changed('push'));
        sort.addEventListener('change', changed('push'));
        reset.addEventListener('click', guarded(() => {
          search.value = '';
          year.value = '';
          state.page = 1;
          apply('push');
          search.focus();
        }));
        prev.addEventListener('click', guarded(() => { state.page -= 1; apply('push', true); }));
        next.addEventListener('click', guarded(() => { state.page += 1; apply('push', true); }));
        const restore = guarded(() => { state = readUrl(); syncControls(); apply(null, false, false); });
        addEventListener('popstate', restore);
        addEventListener('pageshow', event => { if (event.persisted) restore(); });
        syncControls();
        apply('replace', false, false);
        [search, year, sort, reset].forEach(control => { control.disabled = false; });
        root.dataset.billReady = 'true';
      } catch (error) { console.error(error); fallback(); }
    })();
  </script>
"""


def render_bill_help_script() -> str:
    """Hover/focus explanations leave their native glossary links usable."""
    return """
  <script>
    (() => {
      let active = null;
      let dismissed = null;
      let timer;
      const hide = () => {
        if (active) active.tip.hidden = true;
        active = null;
      };
      const position = () => {
        if (!active) return;
        const anchor = active.link.getBoundingClientRect();
        const box = active.tip.getBoundingClientRect();
        const left = Math.max(12, Math.min(anchor.left, innerWidth - box.width - 12));
        const below = anchor.bottom + 8;
        const top = below + box.height <= innerHeight - 12
          ? below : anchor.top - box.height - 8;
        active.tip.style.left = left + 'px';
        active.tip.style.top = Math.max(12, Math.min(top, innerHeight - box.height - 12)) + 'px';
      };
      const closeLater = () => {
        clearTimeout(timer);
        timer = setTimeout(() => {
          if (active && document.activeElement !== active.link &&
              !active.link.matches(':hover') && !active.tip.matches(':hover')) hide();
        }, 100);
      };
      document.querySelectorAll('[data-bill-help]').forEach(link => {
        const tip = document.getElementById(link.dataset.billHelp);
        if (!tip) return;
        const show = () => {
          clearTimeout(timer);
          if (dismissed === link) return;
          hide();
          tip.hidden = false;
          active = { link, tip };
          position();
        };
        link.addEventListener('mouseenter', show);
        link.addEventListener('focus', show);
        link.addEventListener('mouseleave', () => {
          if (document.activeElement !== link) dismissed = null;
          closeLater();
        });
        link.addEventListener('blur', () => {
          if (!link.matches(':hover')) dismissed = null;
          closeLater();
        });
        tip.addEventListener('mouseenter', () => clearTimeout(timer));
        tip.addEventListener('mouseleave', closeLater);
      });
      document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && active) { dismissed = active.link; hide(); }
      });
      addEventListener('resize', position);
      addEventListener('scroll', position, true);
    })();
  </script>
"""


def bill_page_styles() -> str:
    """Bill-only refinements; the shared MP/vote base sheet stays independent."""
    return pulse_html.bill_styles() + """
    .bill-page main { min-width:0; }
    .bill-page .page-header { grid-template-columns:minmax(0,1fr); }
    .bill-page p { max-width:72ch; font-size:16px; line-height:1.5; }
    .bill-page h1, .bill-page h2, .bill-page h3, .bill-page a { overflow-wrap:anywhere; }
    .bill-page .eyebrow { font-size:14px; text-transform:none; letter-spacing:0; }
    .bill-page a { transition:color 140ms ease, border-color 140ms ease; }
    .bill-page :is(button,input,select,summary):focus-visible {
      outline:2px solid var(--blue); outline-offset:3px;
    }
    .bill-page .local-nav a, .bill-section-nav a { min-height:44px; background:var(--panel); font-size:16px; }
    .bill-controls {
      display:grid; grid-template-columns:minmax(0,2fr) minmax(0,1fr) minmax(0,1fr);
      gap:12px; padding:22px 0 18px;
    }
    .bill-control { display:grid; align-content:start; gap:6px; min-width:0; font-size:16px; color:var(--ink); }
    .bill-control label { line-height:1.4; }
    .bill-control :is(input,select), .bill-page .bill-button {
      min-height:44px; min-width:0; width:100%; border:1px solid var(--line);
      border-radius:6px; padding:10px 12px; background:var(--panel); color:var(--ink); font:inherit;
      transition:border-color 140ms ease, background-color 140ms ease;
    }
    .bill-control input:hover, .bill-control select:hover, .bill-page .bill-button:hover { border-color:var(--blue); }
    .bill-control small { font-size:14px; color:var(--muted); line-height:1.4; }
    .bill-page .bill-button { width:auto; cursor:pointer; color:var(--blue); }
    .bill-page .bill-button:disabled { opacity:.55; cursor:default; }
    .bill-results-header { display:flex; flex-wrap:wrap; align-items:start; justify-content:space-between; gap:12px; }
    .bill-page .bill-result-summary { font-size:18px; font-weight:650; color:var(--ink); margin:0; scroll-margin-top:18px; }
    .bill-page .bill-coverage, .bill-page .bill-criteria, .bill-page .bill-result-meta,
    .bill-page .bill-unavailable { font-size:14px; color:var(--muted); }
    .bill-page .bill-criteria:empty { display:none; }
    .bill-results { margin-top:20px; }
    .bill-result { border-top:1px solid var(--line); padding:20px 0; }
    .bill-result h2 { max-width:58ch; }
    .bill-page .bill-result-context { margin-top:8px; color:var(--ink); }
    .bill-result[hidden], .bill-page [hidden] { display:none; }
    .bill-pagination { display:flex; flex-wrap:wrap; gap:12px; padding:14px 0; border-top:1px solid var(--line); }
    .bill-empty { padding:24px 0; }
    .bill-empty strong { font-size:18px; }
    .bill-section-nav { display:flex; flex-wrap:wrap; gap:8px 16px; margin:16px 0; }
    .bill-section-nav a { display:inline-flex; align-items:center; padding:8px 12px; border:1px solid var(--line); border-radius:6px; }
    .bill-page .bill-context { margin-top:14px; }
    .bill-page .bill-caveat { font-size:14px; }
    .bill-detail-grid { display:grid; grid-template-columns:minmax(0,1fr) 360px; grid-template-rows:min-content 1fr; gap:12px; align-items:start; }
    .bill-reading-lead { grid-column:1; grid-row:1; min-width:0; }
    .bill-support { grid-column:2; grid-row:1 / span 2; display:grid; gap:12px; min-width:0; background:transparent !important; }
    .bill-reading-rest { grid-column:1; grid-row:2; display:grid; gap:12px; min-width:0; }
    .bill-page section { scroll-margin-top:18px; }
    .bill-page .panel { min-width:0; }
    .bill-page .panel h2 { margin-bottom:10px; }
    .bill-page .panel h3 { font-size:18px; margin-top:22px; }
    .bill-events, .bill-documents, .bill-debates, .bill-speakers, .bill-votes, .bill-related {
      list-style:none; padding:0; margin:14px 0 0; display:grid; gap:14px;
    }
    .bill-events li, .bill-documents li, .bill-speakers li, .bill-votes li,
    .bill-debates li, .bill-related li { min-width:0; border-bottom:1px solid var(--line); padding-bottom:14px; font-size:16px; line-height:1.5; overflow-wrap:anywhere; }
    .bill-events li:last-child, .bill-documents li:last-child, .bill-speakers li:last-child,
    .bill-votes li:last-child, .bill-debates li:last-child, .bill-related li:last-child { border-bottom:0; padding-bottom:0; }
    .bill-page .bill-event-date { font-size:16px; margin-top:20px; color:var(--muted); }
    .bill-votes .vote-result { font-weight:600; }
    .bill-speaker-name, .bill-speaker-role, .bill-speaker-count { display:block; }
    .bill-speaker-name { font-weight:650; }
    .bill-speaker-role { margin-top:3px; }
    .bill-speaker-count { margin-top:5px; font-size:14px; color:var(--muted); }
    .bill-page :is(.bill-document-meta,.bill-step-fact) { font-size:14px; }
    .bill-speaker-speeches { margin-top:5px; }
    .bill-speaker-speeches summary, .bill-speech-links a { min-height:44px; padding:10px 0; font-size:14px; line-height:1.5; }
    .bill-speaker-speeches summary { cursor:pointer; color:var(--blue); }
    .bill-speech-links a { display:block; }
    .bill-more-speakers { margin-top:16px; }
    .bill-more-speakers summary { min-height:44px; cursor:pointer; font-size:16px; line-height:1.5; padding:10px 0; color:var(--blue); }
    .bill-term-link { text-decoration-line:underline; text-decoration-style:dotted; text-underline-offset:4px; }
    .bill-tooltip {
      position:fixed; z-index:20; width:max-content; max-width:min(320px,calc(100vw - 24px));
      max-height:calc(100vh - 24px); overflow:auto;
      padding:12px; border:1px solid var(--line); border-radius:6px; background:var(--panel);
      color:var(--ink); font-size:14px; font-weight:400; line-height:1.5;
      animation:bill-help-appear 120ms ease-out;
    }
    .bill-sr-only { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
    @keyframes bill-help-appear { from { opacity:0; } to { opacity:1; } }
    @media (min-width:641px) and (max-width:1023px) {
      .bill-controls { grid-template-columns:repeat(2,minmax(0,1fr)); }
      .bill-control:first-child { grid-column:1 / -1; }
    }
    @media (min-width:1024px) { .bill-control label { min-height:2.8em; } }
    @media (max-width:900px) {
      .bill-detail-grid { grid-template-columns:minmax(0,1fr); grid-template-rows:none; }
      .bill-detail-grid > * { grid-column:auto; grid-row:auto; }
    }
    @media (max-width:640px) { .bill-controls { grid-template-columns:minmax(0,1fr); } }
    @media (prefers-reduced-motion:reduce) {
      .bill-page a, .bill-control :is(input,select), .bill-page .bill-button { transition:none; }
      .bill-tooltip { animation:none; }
    }
    @media print {
      .bill-page [data-bill-row][hidden] { display:block !important; }
      .bill-controls, .bill-pagination, .bill-tooltip, .bill-unavailable,
      .bill-criteria, .bill-result-summary, .bill-empty[data-bill-no-results],
      .bill-page [data-bill-reset] { display:none !important; }
      .bill-result, .bill-page .panel { break-inside:avoid; }
    }
"""


# PAGE: bills/index.html. All rows are readable before enhancement runs.
def render_bills_index(bills: list[dict[str, Any]], features: Selection | None = None) -> str:
    features = features or publication_selection()
    rows = []
    years = set()
    for index, bill in enumerate(bills):
        parsed_date = pulse_html._parse_datum(bill.get("latest_date"))
        date_iso = parsed_date.isoformat() if parsed_date else ""
        if parsed_date:
            years.add(parsed_date.year)
        title = str(bill.get("title") or "Unbenanntes Gesetzesvorhaben")
        search = " ".join([title, *(str(doc.get("dokumentnummer") or "") for doc in bill.get("documents") or [])]).lower().replace("ß", "ss")
        search = "".join(ch for ch in unicodedata.normalize("NFD", search) if not unicodedata.category(ch).startswith("M"))
        date_label = pulse_html.format_date(date_iso) or "Datum nicht erfasst"
        date_html = f'<time datetime="{date_iso}">{date_label}</time>' if date_iso else date_label
        event = pulse_html.render_parliamentary_term(str(bill.get("latest_step") or "Erfasster Vorgang"), tip_id=f"result-{index}-event")
        # The Protokolle among the papers are the Beratungen counted beside them.
        papers = sum(not _is_protokoll(doc) for doc in bill.get("documents") or [])
        counts = " · ".join((
            # A law always has a Drucksache: with none stored, the count is unknown, not 0.
            *((pulse_html.format_count(papers, "Drucksache", "Drucksachen"),) if papers else ()),
            pulse_html.format_count(len(bill.get("protocol_refs") or []), "Beratung im Plenum", "Beratungen im Plenum"),
            # No linked vote does not say that there was none.
            *((pulse_html.format_count(len(bill["votes"]), "namentliche Abstimmung", "namentliche Abstimmungen"),) if bill.get("votes") else ()),
            *((pulse_html.format_count(len(bill["entschliessung_votes"]), "Abstimmung über einen Entschließungsantrag dazu",
                                       "Abstimmungen über Entschließungsanträge dazu"),) if bill.get("entschliessung_votes") else ()),
            *(("kein Tagesordnungspunkt zugeordnet",) if bill.get("without_item") else ()),
        ))
        rows.append(f"""
        <article class="bill-result" data-bill-row data-rank="{index}" data-id="{pulse_html.esc(bill['vorgang_id'])}"
          data-title="{pulse_html.esc(title)}" data-date="{date_iso}" data-search="{pulse_html.esc(search)}">
          <h2><a href="{pulse_html.esc(bill['slug'])}.html">{pulse_html.esc(title)}</a></h2>
          <p class="bill-result-context">Zuletzt erfasst: {date_html} · {event}</p>
          <p class="bill-result-meta">{pulse_html.esc(counts)}</p>
        </article>""")
    controls = ""
    results = """<div class="bill-empty"><strong>Noch keine Gesetzesvorhaben verfügbar.</strong>
      <p>Hier erscheinen Vorhaben aus den erfassten Sitzungsauswertungen.</p>
      <p><a href="../overview.html">Sitzungen ansehen</a> · <a href="../sources.html">Quellen und Methode</a></p></div>"""
    if rows:
        year_options = "".join(f'<option value="{year}">{year}</option>' for year in sorted(years, reverse=True))
        controls = f"""
      <div class="bill-controls" role="search" aria-label="Gesetzesvorhaben finden">
        <div class="bill-control"><label for="bill-search">Gesetzesvorhaben suchen</label>
          <input id="bill-search" type="search" data-bill-search aria-describedby="bill-search-hint" disabled>
          <small id="bill-search-hint">Titel oder Drucksachennummer</small></div>
        <div class="bill-control"><label for="bill-year">Jahr der letzten erfassten Aktivität</label>
          <select id="bill-year" data-bill-year aria-describedby="bill-year-hint" disabled><option value="">Alle Jahre</option>{year_options}</select>
          <small id="bill-year-hint">Erfasste Aktivität, nicht das Jahr der Einbringung.</small></div>
        <div class="bill-control"><label for="bill-sort">Sortierung</label>
          <select id="bill-sort" data-bill-sort disabled><option value="date-desc">Zuletzt erfasst</option>
            <option value="date-asc">Älteste zuerst</option><option value="title">Titel A–Z</option></select></div>
      </div>"""
        results = f"""
      <div class="bill-results-header">
        <div><p class="bill-result-summary" data-bill-summary tabindex="-1">{len(bills)} Gesetzesvorhaben</p>
          <p class="bill-coverage">Die Liste zeigt Vorhaben aus den Sitzungen mit Dossier, nicht alle Gesetzesvorhaben.</p>
          <p class="bill-criteria" data-bill-criteria></p></div>
        <button type="button" class="bill-button" data-bill-reset disabled hidden>Suche und Filter zurücksetzen</button>
      </div>
      <p class="bill-unavailable" data-bill-unavailable hidden>Suche derzeit nicht verfügbar. Alle erfassten Gesetzesvorhaben werden angezeigt.</p>
      <noscript><p class="bill-unavailable">Die interaktive Suche benötigt JavaScript. Alle erfassten Gesetzesvorhaben werden angezeigt; nutze auch die Suche deines Browsers.</p></noscript>
      <div class="bill-empty" data-bill-no-results hidden><strong>Keine passenden Gesetzesvorhaben gefunden.</strong>
        <p>Versuche einen anderen Suchbegriff oder setze Suche und Filter zurück.</p></div>
      <div class="bill-results" data-bill-list>{''.join(rows)}</div>
      <nav class="bill-pagination" data-bill-pagination aria-label="Ergebnisseiten" hidden>
        <button class="bill-button" data-bill-prev type="button" disabled>Zurück</button>
        <button class="bill-button" data-bill-next type="button" disabled>Weiter</button>
      </nav>
      <span class="bill-sr-only" data-bill-announcement role="status" aria-live="polite" aria-atomic="true"></span>"""
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Gesetzesvorhaben</title>
  {pulse_html.page_head(features)}
  <style>{bill_page_styles()}</style>
</head>
<body class="bill-page">
  <div class="shell">
    {pulse_html.render_global_header(depth=1, active="bills")}
    <header class="page-header"><div><h1>Gesetzesvorhaben</h1>
      <p>Finde Gesetzesvorhaben und lies nach, wie sie im Bundestag beraten wurden.</p></div></header>
    <main data-bills-index>{controls}{results}</main>
    <footer><a href="../overview.html">Sitzungen ansehen</a> · <a href="../sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=1)}</footer>
  </div>
  {render_bill_script() if rows else ''}
  {render_bill_help_script() if rows else ''}
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


def _bill_event_href(value: Any) -> str:
    """Accept an allowlisted official source or our generated dossier page, with or without an anchor."""
    href = str(value or "")
    if href.startswith("https://"):
        return pulse_html.source_url(href, "bundestag-dip")
    if re.fullmatch(r"\.\./protocols/plenarprotokoll-[a-z0-9-]+\.html(?:#(?:top-[0-9]+|speech-[0-9]+-[A-Za-z0-9_-]+|vote-[A-Za-z0-9_-]+))?", href):
        return href
    raise publication.PublicationStateError("unsafe bill timeline URL")


def _is_protokoll(doc: dict[str, Any]) -> bool:
    return "plenarprotokoll" in str(doc.get("drucksachetyp") or doc.get("dokumentart") or "").lower()


def _step_detail(label: str, values: Sequence[str]) -> str:
    """One kind of what DIP records about a step; several values are a list under the label."""
    if len(values) > 1:
        return f'<div class="bill-step-fact">{pulse_html.esc(label)}:<ul>{"".join(f"<li>{pulse_html.esc(value)}</li>" for value in values)}</ul></div>'
    return f'<p class="bill-step-fact">{pulse_html.esc(": ".join((label, *values)))}</p>'


def _step_parts(parts: Sequence[Any]) -> str:
    """What DIP records about a step: as it is for one part, else one entry per part with its places."""
    texts = []
    for places, details in parts:
        where = ", ".join(f'<a href="{pulse_html.esc(_bill_event_href(target))}">{pulse_html.esc(label)}</a>' if target else pulse_html.esc(label) for label, target in places)
        texts.append((f"<p>{where}</p>" if where else "") + "".join(_step_detail(*detail) for detail in details))
    if len(parts) > 1:
        return f'<ul class="bill-step-parts">{"".join(f"<li>{text}</li>" for text in texts)}</ul>'
    return f'<div class="bill-step-parts">{texts[0]}</div>' if texts and parts[0][0] else "".join(texts)


def _is_bundesrat_document(doc: dict[str, Any]) -> bool:
    return pulse_html.document_chamber(doc) == "BR"


def render_law_votes(votes: list[dict[str, Any]]) -> str:
    """One vote list of a Gesetzesvorhaben page; "" for none. The description says
    what was voted on: an Änderungsantrag often carries the law's own title."""
    rows = []
    for vote in votes:
        label = pulse_html.esc(vote.get("title") or "Namentliche Abstimmung")
        if vote.get("href"):
            label = f'<a href="{pulse_html.esc(_bill_event_href(vote["href"]))}">{label}</a>'
        description = f'<p>{pulse_html.esc(vote["description"])}</p>' if vote.get("description") else ""
        facts_line = " · ".join((
            pulse_html.format_date(vote.get("date")) or "Datum nicht erfasst",
            f'BT-PlPr. {pulse_html.esc(vote.get("protocol_number") or "ohne Nummer")}',
            votes_feature.render_result_badge(vote),
        ))
        rows.append(f"<li><strong>{label}</strong>{description}<p>{facts_line}</p></li>")
    return f'<ul class="bill-votes">{"".join(rows)}</ul>' if rows else ""


def bill_coverage_sentence(bill: dict[str, Any], coverage: sitting_coverage.SittingCoverage) -> str:
    """What the Reden of one Gesetz leave out: the Sitzungen of its Wahlperiode
    without a Dossier. A Gesetz whose Beratungen name no Wahlperiode, or several,
    gets the sentence without figures as long as any Sitzung is missing."""
    periods = {parse_wahlperiode(ref.get("protocol_number")) for ref in bill.get("protocol_refs") or []}
    periods.discard(None)
    if len(periods) == 1:
        period = periods.pop()
        return coverage.wahlperiode(period).sentence(f"der {period}. Wahlperiode")
    return "" if coverage.since(V1_FIRST_WAHLPERIODE).complete else sitting_coverage.COUNTED_SENTENCE


# PAGE: bills/bill-<slug>.html. DOM order stays readable without scripts.
def render_bill_detail(
    bill: dict[str, Any],
    mp_lookup: dict[str, str] | None = None,
    features: Selection | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    features = features or publication_selection()
    term = pulse_html.render_parliamentary_term
    events_by_date: dict[str, list[dict[str, Any]]] = {}
    for event in bill.get("events") or []:
        parsed = pulse_html._parse_datum(event.get("date"))
        events_by_date.setdefault(parsed.isoformat() if parsed else "", []).append(event)
    timeline = []
    event_index = 0
    for date_iso in sorted(events_by_date, reverse=True):
        event_rows = []
        for event in events_by_date[date_iso]:
            kind = str(event.get("kind") or "Erfasster Vorgang")
            label = pulse_html.esc(event.get("source") or "Quelle öffnen")
            if event.get("url"):
                label = f'<a href="{pulse_html.esc(_bill_event_href(event["url"]))}">{label}</a>'
            elif not event.get("source"):
                label = "Quelle nicht verknüpft"
            distinct_title = str(event.get("title") or "")
            title_html = f'<p>{pulse_html.esc(distinct_title)}</p>' if distinct_title and distinct_title != bill.get("title") else ""
            details = _step_parts(event.get("parts") or ())
            event_rows.append(f'<li><strong>{term(kind, tip_id=f"event-{event_index}")}</strong>{title_html}{details}<p>{label}</p></li>')
            event_index += 1
        date_label = pulse_html.format_date(date_iso) or "Datum nicht erfasst"
        date_html = f'<time datetime="{date_iso}">{date_label}</time>' if date_iso else date_label
        timeline.append(f'<div><h3 class="bill-event-date">{date_html}</h3><ul class="bill-events">{"".join(event_rows)}</ul></div>')

    documents = []
    for index, doc in enumerate(bill.get("documents") or []):
        number = pulse_html.esc(doc.get("dokumentnummer") or "Dokument ohne Nummer")
        if doc.get("url"):
            number = f'<a href="{pulse_html.esc(pulse_html.source_url(doc["url"], "bundestag-dip"))}">{number}</a>'
        kind = str(doc.get("drucksachetyp") or doc.get("dokumentart") or "Dokumenttyp nicht erfasst")
        # Bundesrat papers ("557/25(B)", served under /brd/) are not Bundestag
        # Drucksachen; the glossary's Drucksache tooltip would misattribute them.
        if _is_bundesrat_document(doc):
            document_label_html = "Bundesrat-Plenarprotokoll" if "plenarprotokoll" in kind.lower() else "Bundesrat-Drucksache"
        else:
            document_label = "Plenarprotokoll" if "plenarprotokoll" in kind.lower() else (
                "Drucksache" if kind in {"Gesetzentwurf", "Beschlussempfehlung", "Beschlussempfehlung und Bericht", "Bericht", "Unterrichtung", "Stellungnahme"} else "Dokument"
            )
            document_label_html = term(document_label, tip_id=f"document-{index}-label")
        authors = pulse_html.esc(", ".join(doc.get("urheber") or []) or "Urheber nicht erfasst")
        documents.append(f'<li><strong>{document_label_html} {number}</strong><p>{term(kind, tip_id=f"document-{index}-kind")}</p><p class="bill-document-meta">{authors}</p></li>')

    related = []
    for row in bill.get("related") or []:
        numbers = ", ".join(row["documents"])
        related.append(f'<li><strong>{pulse_html.esc(row.get("title") or "Ohne Titel")}</strong><p>{pulse_html.esc(row.get("type") or "")}{" · " + pulse_html.esc(numbers) if numbers else ""}</p></li>')
    related_html = (
        '<h3>Weitere Vorgänge zu diesem Tagesordnungspunkt</h3>'
        '<p>Diese Vorgänge wurden am selben Tagesordnungspunkt beraten. Sie sind nicht automatisch Änderungen dieses Vorhabens.</p>'
        f'<ul class="bill-related">{"".join(related)}</ul>'
    ) if related else ""

    speakers = []
    for speaker in bill.get("speakers") or []:
        href = pulse_html.mp_page_href(
            {"person_id": speaker.get("person_id")}, mp_lookup, "../abgeordnete/",
        )
        name = pulse_html.esc(speaker.get("name") or "Name nicht erfasst")
        name_html = f'<a href="{pulse_html.esc(href)}">{name}</a>' if href else name
        counts = pulse_html.format_count(int(speaker.get("speech_count") or 0), "Rede", "Reden")
        chars = pulse_html.format_int(int(speaker.get("char_count") or 0))
        speech_links = []
        speech_refs = speaker.get("speeches") or []
        for index, ref in enumerate(speech_refs, start=1):
            date = pulse_html.format_date(ref.get("protocol_date")) or "Datum nicht erfasst"
            source = f'BT-PlPr. {ref.get("protocol_number") or "ohne Nummer"}'
            where = ref.get("source_page") or {}
            page = " ".join(str(part) for part in (where.get("page"), where.get("quadrant")) if part)
            action = 'Rede lesen' if len(speech_refs) == 1 else f'Rede {index}'
            label = f'{action} · {date} · {source}' + (f' · S. {page}' if page else '')
            speech_links.append(f'<a href="{pulse_html.esc(_bill_event_href(ref["href"]))}">{pulse_html.esc(label)}</a>')
        if len(speech_links) == 1:
            speech_html = f'<div class="bill-speech-links">{speech_links[0]}</div>'
        elif speech_links:
            speech_html = f'<details class="bill-speaker-speeches"><summary>{counts} ansehen</summary><div class="bill-speech-links">{"".join(speech_links)}</div></details>'
        else:
            speech_html = ""
        count_html = f'{chars} Zeichen' if speech_links else f'{counts} · {chars} Zeichen'
        speakers.append(f'<li><strong class="bill-speaker-name">{name_html}</strong><span class="bill-speaker-role">{pulse_html.esc(speaker.get("party") or "Zugehörigkeit nicht erfasst")}</span>{speech_html}<span class="bill-speaker-count">{count_html}</span></li>')
    speaker_list = f'<ul class="bill-speakers">{"".join(speakers[:12])}</ul>' if speakers else '<p>Keine Reden in den erfassten Daten zugeordnet.</p>'
    if len(speakers) > 12:
        speaker_list += f'<details class="bill-more-speakers"><summary>Weitere Rednerinnen und Redner ({len(speakers) - 12})</summary><ul class="bill-speakers">{"".join(speakers[12:])}</ul></details>'

    debates = []
    for index, ref in enumerate(bill.get("protocol_refs") or []):
        label = f'BT-PlPr. {ref.get("protocol_number") or "ohne Nummer"}'
        if ref.get("href"):
            label = f'<a href="{pulse_html.esc(_bill_event_href(ref["href"]))}">{pulse_html.esc(label)}</a>'
        else:
            label = pulse_html.esc(label)
        date_label = pulse_html.format_date(ref.get("protocol_date")) or "Datum nicht erfasst"
        if ref.get("without_item"):
            steps = ", ".join(ref.get("steps") or [])
            parts = (date_label, pulse_html.esc(steps), pulse_html.esc(ref.get("pages") or ""), "kein Tagesordnungspunkt zugeordnet")
            debates.append(f'<li><strong>{label}</strong><p>{" · ".join(part for part in parts if part)}</p></li>')
            continue
        # Only TOP ids get the Tagesordnungspunkt term; Zusatzpunkt or
        # Einzelplan ids keep their own label.
        top_id = " ".join(str(ref.get("top_id") or "").split())
        top_match = re.fullmatch(r"(?:TOP|Tagesordnungspunkt)(?: (.+))?", top_id)
        if top_match or not top_id:
            number = top_match.group(1) if top_match else None
            top = f'{term("Tagesordnungspunkt", tip_id=f"debate-{index}")} {pulse_html.esc(number or "nicht erfasst")}'
        else:
            top = pulse_html.esc(top_id)
        debates.append(f'<li><strong>{label}</strong><p>{date_label} · {top}</p></li>')

    top_term = term("Tagesordnungspunkt", tip_id="plenarstellen-top")
    open_debates = sum(bool(ref.get("without_item")) for ref in bill.get("protocol_refs") or [])
    pages_note = "die Seiten des Protokolls, die DIP für die Beratung angibt, und führt zur Seite der Sitzung."
    if open_debates == len(debates) and debates:
        debates_intro = f"Keiner dieser Beratungen ist ein {top_term} zugeordnet. Jeder Eintrag nennt {pages_note}"
    elif open_debates:
        debates_intro = (
            f"Ein Eintrag mit {top_term} führt zu der Stelle der Sitzung, an der dieses Vorhaben behandelt wurde – auch ohne erfasste Rede. "
            f"Ein gemeinsamer Tagesordnungspunkt kann mehrere Vorhaben betreffen. Ein Eintrag ohne Tagesordnungspunkt nennt {pages_note}"
        )
    else:
        debates_intro = (
            f"Jeder Eintrag verknüpft einen {top_term} einer Sitzung, an dem dieses Vorhaben behandelt wurde – auch ohne erfasste Rede. "
            "Ein gemeinsamer Tagesordnungspunkt kann mehrere Vorhaben betreffen."
        )

    vote_list = render_law_votes(bill.get("votes") or [])
    entschliessung_votes = render_law_votes(bill.get("entschliessung_votes") or [])
    entschliessung_votes_html = (
        "<h3>Abstimmungen über Entschließungsanträge zu diesem Gesetz</h3>"
        "<p>Hier ging es nicht um das Vorhaben selbst, sondern um einen Entschließungsantrag dazu. "
        f"Ein solcher Antrag ändert den Text des Gesetzes nicht.</p>{entschliessung_votes}"
    ) if entschliessung_votes else ""
    other_votes = render_law_votes(bill.get("other_votes") or [])
    other_votes_html = (
        "<h3>Weitere namentliche Abstimmungen am selben Tagesordnungspunkt</h3>"
        "<p>Diese Abstimmungen fanden an einem Tagesordnungspunkt statt, an dem auch dieses Vorhaben beraten wurde. "
        f"In den erfassten Daten sind sie diesem Vorhaben nicht zugeordnet.</p>{other_votes}"
    ) if other_votes else ""
    on_itself = " über dieses Vorhaben selbst" if entschliessung_votes or other_votes else ""

    latest_date = pulse_html.format_date(bill.get("latest_date")) or "Datum nicht erfasst"
    latest_step = term(str(bill.get("latest_step") or "Erfasster Vorgang"), tip_id="latest-event")
    latest = next((event for event in bill.get("events") or [] if event.get("date") == bill.get("latest_date") and event.get("kind") == bill.get("latest_step")), {})
    source_link = f' · <a href="{pulse_html.esc(_bill_event_href(latest["url"]))}">{pulse_html.esc(latest.get("source") or "Quelle öffnen")}</a>' if latest.get("url") else ""
    coverage_sentence = bill_coverage_sentence(bill, coverage)
    coverage_note = f"\n          <p>{pulse_html.esc(coverage_sentence)}</p>" if coverage_sentence else ""
    if not bill.get("without_item"):
        open_note = (
            f"\n          <p>Bei {pulse_html.format_count(open_debates, 'Beratung', 'Beratungen')} im Plenum ist kein Tagesordnungspunkt zugeordnet. "
            "Reden von dort können hier fehlen.</p>"
        ) if open_debates else ""
        speaker_html = f"""<p>Erfasste Personen: {len(speakers)}. Nach Zahl der erfassten Reden.</p>{coverage_note}{open_note}
          <p>Angegeben ist die {term('Fraktion', tip_id='speaker-fraktion')} oder {term('Sprechrolle', tip_id='speaker-role')} im Protokoll. Die Reden am gemeinsamen Tagesordnungspunkt können mehrere Vorhaben betreffen.</p>
          {speaker_list}"""
    else:
        where = " Die Seiten der Sitzungen sind unter „Beratungen im Plenum“ verlinkt." if debates else ""
        speaker_html = (
            "<p>Diesem Vorhaben ist in den erfassten Daten kein Tagesordnungspunkt zugeordnet. Reden sind deshalb hier nicht aufgeführt; "
            f"das heißt nicht, dass keine gehalten wurden.{where}</p>{coverage_note}"
        )
    sections = (("verlauf", "Verlauf"), ("plenarstellen", "Beratungen im Plenum"), ("redner", "Rednerinnen und Redner"),
                ("abstimmungen", "Abstimmungen"), ("dokumente", "Dokumente"), ("quellen", "Quellen und Daten"))
    anchors = "".join(f'<a href="#{id}">{label}</a>' for id, label in sections)
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{pulse_html.esc(bill.get('title'))} · open-parlament</title>
  {pulse_html.page_head(features)}
  <style>{bill_page_styles()}</style>
</head>
<body class="bill-page">
  <div class="shell">
    {pulse_html.render_global_header(depth=1, active="bills")}
    <header class="page-header"><div>
      <nav class="local-nav" aria-label="Gesetzesvorhaben-Navigation"><a href="index.html">Alle Gesetzesvorhaben</a></nav>
      <span class="eyebrow">Gesetzesvorhaben</span><h1>{pulse_html.esc(bill.get('title') or 'Unbenanntes Gesetzesvorhaben')}</h1>
      <p class="bill-context">Zuletzt erfasst: {latest_date} · {latest_step}{source_link}</p>
      <p class="bill-caveat">Der zuletzt erfasste Schritt beschreibt die vorliegenden Quellen, nicht zwingend den aktuellen Rechtsstand.</p>
    </div></header>
    <nav class="bill-section-nav" aria-label="Abschnitte dieses Gesetzesvorhabens">{anchors}</nav>
    <main class="bill-detail-grid">
      <div class="bill-reading-lead"><section class="panel" id="verlauf"><h2>Verlauf</h2>
        {''.join(timeline) if timeline else '<p>Keine Verlaufseinträge in den erfassten Daten.</p>'}
      </section></div>
      <aside class="bill-support" aria-label="Beratungen im Plenum und Beteiligte">
        <section class="panel" id="plenarstellen"><h2>Beratungen im Plenum</h2>
          {f'<p>{debates_intro}</p>' if debates else ''}
          {'<ul class="bill-debates">' + ''.join(debates) + '</ul>' if debates else '<p>Keine Beratungen im Plenum in den erfassten Daten verknüpft.</p>'}
        </section>
        <section class="panel" id="redner"><h2>Rednerinnen und Redner</h2>
          {speaker_html}
        </section>
        <section class="panel" id="abstimmungen"><h2>Abstimmungen</h2>
          <p>Hier sind nur verknüpfte {term('namentliche Abstimmungen', tip_id='vote-kind')} aufgeführt.</p>
          {vote_list or f'<p>Keine namentliche Abstimmung{on_itself} in den erfassten Daten verknüpft.</p>'}
          {entschliessung_votes_html}
          {other_votes_html}
        </section>
      </aside>
      <div class="bill-reading-rest">
        <section class="panel" id="dokumente"><h2>Dokumente</h2>
          {'<ul class="bill-documents">' + ''.join(documents) + '</ul>' if documents else '<p>Keine Dokumente in den erfassten Daten verknüpft.</p>'}
          {related_html}
        </section>
        <section class="panel" id="quellen"><h2>Quellen und Daten</h2>
          <p>DIP-Vorgang: {pulse_html.esc(bill.get('vorgang_id') or 'nicht erfasst')}. Die Übersicht zeigt nur die in den erfassten Daten verknüpften Quellen.</p>
          <p><a href="../sources.html">Quellen und Methode</a> · {term('Gesetzgebung', tip_id='law-definition')}</p>
        </section>
      </div>
    </main>
    <footer><a href="index.html">Alle Gesetzesvorhaben</a> · <a href="../overview.html">Sitzungen ansehen</a> · <a href="../sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=1)}</footer>
  </div>
  {render_bill_help_script()}
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


# Write the bills area: one detail page per bill, the index, and data/bills.json.
# Called through features/bills.py on every publication build. An empty data set
# produces a usable empty page rather than removing the area.
def write_bill_pages(
    output_dir: Path,
    bills: list[dict[str, Any]],
    mp_lookup: dict[str, str] | None = None,
    features: Selection | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> dict[str, Any]:
    features = features or publication_selection()
    bills_dir = output_dir / "bills"
    bills_dir.mkdir(parents=True, exist_ok=True)
    expected_pages = {f"{bill['slug']}.html" for bill in bills}
    for stale_page in bills_dir.glob("bill-*.html"):
        if stale_page.name not in expected_pages:
            stale_page.unlink()
    for bill in bills:
        (bills_dir / f"{bill['slug']}.html").write_text(render_bill_detail(bill, mp_lookup, features, coverage), encoding="utf-8")
    (bills_dir / "index.html").write_text(render_bills_index(bills, features), encoding="utf-8")
    data_path = output_dir / "data" / "bills.json"
    data_path.write_text(json.dumps(bills, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "count": len(bills),
        "index_path": bills_dir / "index.html",
        "data_path": data_path,
    }
