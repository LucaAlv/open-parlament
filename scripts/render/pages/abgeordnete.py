"""abgeordnete/index.html and abgeordnete/<id>.html: the list of members of the
Bundestag and of everyone else who spoke, and one Personenseite each.
``build_site.collect_abgeordnete`` reads the rows and
``build_site.write_abgeordnete_pages`` writes the files."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Any, Callable
from urllib.parse import urlparse

import derive
import render_html as pulse_html
import sitting_coverage
import speech_kinds
from derive import V1_FIRST_WAHLPERIODE
from features import Selection, publication_selection
from render_html import bill_styles

from ..common import protocol_wahlperiode, slugify_document_number


# The MP pages reuse the bill stylesheet and add the roster table, the party
# filter chips and the vote/speech row layouts on top of it.
def abgeordnete_styles() -> str:
    return bill_styles() + """
    .coverage-note { margin:12px 0 0; color:var(--muted); font-size:14px; }
    .filter-bar {
      display:flex;
      flex-wrap:wrap;
      gap:10px;
      align-items:center;
      margin-top:18px;
    }
    .filter-bar input[type="search"] {
      flex:1 1 260px;
      min-height:38px;
      padding:8px 12px;
      border:1px solid var(--line);
      border-radius:8px;
      background:#fff;
      color:var(--ink);
      font:inherit;
    }
    .party-filters { display:flex; flex-wrap:wrap; gap:6px; }
    .party-chip {
      min-height:30px;
      padding:4px 11px;
      border:1px solid var(--line);
      border-radius:999px;
      background:#fff;
      color:#333a45;
      font:inherit;
      font-size:13px;
      font-weight:650;
      cursor:pointer;
    }
    .party-chip.is-active { border-color:var(--blue); background:#eef5ff; color:var(--blue); }
    @media screen {
    :root[data-theme="dark"] :is(.filter-bar input[type="search"], .party-chip) { background:var(--surface-2); color:var(--ink); }
    :root[data-theme="dark"] .party-chip.is-active { background:var(--blue-soft); color:var(--blue); }
    /* bill_styles paints these white; the bill pages and the votes archive keep that. */
    :root[data-theme="dark"] :is(.field, .local-nav a, .source-link) { background:var(--surface-2); }
    }
    .mp-table { width:100%; border-collapse:collapse; margin-top:16px; font-size:14px; }
    .redner-group { margin-top:32px; }
    .redner-group h2 { margin:0 0 6px; font-size:20px; }
    .redner-group p { margin:0; color:var(--muted); }
    /* What DIP lists in cut Protokoll files (E16): a gap said in words, above the list. */
    .cut-note { margin:0 0 12px; font-size:14px; line-height:1.5; max-width:72ch; }
    .mp-table th, .mp-table td {
      text-align:left;
      padding:9px 10px;
      border-bottom:1px solid #eef1f5;
      vertical-align:top;
    }
    .mp-table th { font-size:12px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); }
    .mp-table :is(th, td).num { text-align:right; }
    .mp-table td.num { font-variant-numeric:tabular-nums; }
    .mp-party { display:none; }
    /* Below 760px (DESIGN.md: a table moves a column it can spare under the row's
       name) the Fraktion leaves its column and stands under the name, so the
       Reden count stays on screen. Middle data cells may break inside a word,
       with a hyphen where the browser knows one; names and headers never do:
       overflow-wrap:anywhere would also let a long Wahlkreis squeeze a name
       down to a single character. The A4 print of the list is about 680px wide
       and takes the same layout, which loses nothing. */
    @media (max-width: 760px) {
      .mp-party-col { display:none; }
      .mp-party { display:block; margin-top:2px; color:var(--muted); font-size:13px; }
      .mp-table th, .mp-table td { padding:9px 6px; }
      .mp-table td:not(:first-child):not(.num) { hyphens:auto; overflow-wrap:anywhere; }
    }
    .mp-table tr[hidden] { display:none; }
    .mp-empty { margin-top:16px; }
    .mp-notice {
      margin:16px 0 0;
      padding:11px 13px;
      border-left:3px solid #c49024;
      background:#fbf6e7;
      color:#654b13;
      line-height:1.5;
    }
    /* Date and verdict on one line, the title across the full width below: in the
       360px aside of a Personenseite a title beside the date got a column about
       60px wide and broke inside words. */
    .vote-row { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:4px 10px; align-items:center; padding-bottom:10px; border-bottom:1px solid #eef1f5; font-size:13px; }
    .vote-row:last-child { border-bottom:0; padding-bottom:0; }
    /* A one-word Gesetz title ("Asylverfahrensbeschleunigungsgesetz") would
       otherwise push the vote column past the viewport. No hyphens:auto here:
       it split words that fit their line ("An-trag"). */
    .vote-row > span:not(.badge) { grid-column:1 / -1; grid-row:2; overflow-wrap:anywhere; }
    .vote-row time { color:var(--muted); }
    .vote-badge.yes { border-color:#89c5ba; background:#e7f6f3; color:#0f5f59; }
    .vote-badge.no { border-color:#e0a3a3; background:#fbecec; color:#8a2b2b; }
    .vote-badge.abstain { border-color:#d9c48a; background:#fbf6e7; color:#7a5a10; }
    .vote-badge.absent { color:var(--muted); }
    .speech-row { display:grid; grid-template-columns:130px minmax(0,1fr); gap:10px; padding-bottom:10px; border-bottom:1px solid #eef1f5; font-size:13px; }
    .speech-row:last-child { border-bottom:0; padding-bottom:0; }
    .speech-row .meta { color:var(--muted); }
    @media (max-width: 640px) {
      .speech-row { grid-template-columns:1fr; gap:4px; }
    }
    .content-grid > main { display:grid; grid-template-columns:minmax(0,1fr); gap:12px; }
    /* Reden and votes of a Personenseite, one group per Wahlperiode. */
    .wp-group { border-top:1px solid var(--line); }
    :not(.wp-group) + .wp-group { margin-top:10px; border-top:0; }
    /* The marker stands inside with a hanging indent: outside, it leaves the panel. */
    .wp-group > summary { min-height:44px; padding:11px 0 11px 18px; list-style-position:inside; text-indent:-18px; color:var(--ink); cursor:pointer; }
    .wp-group > summary::marker { color:var(--muted); }
    .wp-group > summary:focus-visible { outline:2px solid var(--blue); outline-offset:2px; }
    .wp-group h3 { display:inline; font-size:15px; line-height:22px; }
    .wp-group > .doc-list { margin:4px 0 18px; padding-left:18px; }
    /* Mandate and Zugehörigkeiten. Not .mp-table: that one breaks data cells inside a
       word below 760px, where this table moves the Mandat under the Wahlperiode. */
    .mandate-table { width:100%; border-collapse:collapse; margin-top:14px; font-size:14px; line-height:1.5; }
    .mandate-table :is(th, td) { padding:9px 14px 9px 0; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; }
    .mandate-table thead th { border-bottom-color:var(--muted); color:var(--muted); font-weight:600; }
    .mandate-table tbody tr:last-child > * { border-bottom:0; }
    /* The shared dark rules mute every th. */
    @media screen {
    :root[data-theme="dark"] .mandate-table tbody th { color:var(--ink) !important; }
    }
    .mandate-table time { white-space:nowrap; }
    .mandate-table td > div { padding-left:12px; text-indent:-12px; }
    .mandate-narrow { display:none; }
    /* A gap in DESIGN.md's sense: a dashed box with a short title and the reason. */
    .mandate-gap { padding:16px; border:1px dashed var(--muted); border-radius:8px; }
    @media (max-width: 760px) {
      .mandate-wide { display:none; }
      .mandate-narrow { display:block; color:var(--muted); font-size:13px; font-weight:400; }
    }
    /* A printed page holds every row, as the page did before it had groups. Browsers
       without ::details-content print a closed group closed. */
    @media print {
      .wp-group::details-content { content-visibility:visible; display:block; }
    }
"""


# Inline script for abgeordnete/index.html: free-text search over name /
# constituency / state plus a party chip filter, applied by toggling row
# visibility. Purely client-side over the rows already in the HTML.
def render_abgeordnete_script() -> str:
    return """
  <script>
    (() => {
      const search = document.querySelector("[data-mp-search]");
      const rows = Array.from(document.querySelectorAll("[data-mp-row]"));
      const formerRows = Array.from(document.querySelectorAll("[data-former-mp-row]"));
      const formerSection = document.querySelector("[data-former-mps]");
      const rednerRows = Array.from(document.querySelectorAll("[data-redner-row]"));
      const rednerEmpty = document.querySelector("[data-redner-empty]");
      const partyButtons = Array.from(document.querySelectorAll("[data-party-filter]"));
      const counter = document.querySelector("[data-mp-count]");
      let activeParty = "";
      let visible = 0;
      let formerVisible = 0;
      let rednerVisible = 0;
      // Set while the former-MdB section is open only because a filter found
      // matches in it, so clearing the filter closes it again.
      let formerAutoOpened = false;
      // Accents and ß are not needed to find a name ("Dagdelen" finds "Dağdelen",
      // "Muller" "Müller", "Drossmann" "Droßmann"). The steps and their order are
      // those of the bill search (lower case, ß to ss, decompose, drop the marks);
      // unlike it, this search keeps the query as one piece and does not split it
      // into words. Both the query and the row's text go through it.
      const fold = (text) => text.toLowerCase().replace(/ß/g, "ss").normalize("NFD").replace(/\\p{M}/gu, "");
      const filterRows = (list, q, byParty) => {
        let shown = 0;
        list.forEach((row) => {
          const matchesText = !q || fold(row.dataset.search).includes(q);
          const matchesParty = !byParty || !activeParty || row.dataset.party === activeParty;
          const show = matchesText && matchesParty;
          row.hidden = !show;
          if (show) shown += 1;
        });
        return shown;
      };
      // The count is of the rows on screen: rows of the former-MdB section count
      // only while it is open.
      const updateCount = () => {
        const formerShown = formerSection && formerSection.open ? formerVisible : 0;
        const shown = visible + formerShown + rednerVisible;
        if (counter) counter.textContent = `${shown.toLocaleString("de-DE")} ${shown === 1 ? "Person" : "Personen"} angezeigt`;
      };
      const apply = () => {
        // Trim after folding: a pasted combining mark in front of a space is
        // gone only once folded, and a mark alone must read as an empty query.
        const q = fold(search ? search.value : "").trim();
        // The Fraktion filter narrows the Abgeordnete lists (current and former)
        // only: Redner outside them are listed without one, so the search alone
        // filters them.
        visible = filterRows(rows, q, true);
        formerVisible = filterRows(formerRows, q, true);
        rednerVisible = filterRows(rednerRows, q, false);
        if (formerSection) {
          const filtering = Boolean(q || activeParty);
          if (filtering && formerVisible > 0) {
            if (!formerSection.open) {
              formerSection.open = true;
              formerAutoOpened = true;
            }
          } else if (formerAutoOpened) {
            formerSection.open = false;
            formerAutoOpened = false;
          }
        }
        if (rednerEmpty && rednerRows.length) rednerEmpty.hidden = rednerVisible > 0;
        updateCount();
      };
      if (formerSection) {
        formerSection.addEventListener("toggle", () => {
          // A section the reader closed or opened by hand is theirs to keep.
          if (!formerSection.open) formerAutoOpened = false;
          updateCount();
        });
      }
      if (search) search.addEventListener("input", apply);
      partyButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
          activeParty = activeParty === btn.dataset.partyFilter ? "" : btn.dataset.partyFilter;
          partyButtons.forEach((b) => b.classList.toggle("is-active", b.dataset.partyFilter === activeParty));
          apply();
        });
      });
      apply();
    })();
  </script>
"""


# Lower-cased search text of a roster row (current or former MdB): name,
# Fraktion, Wahlkreis and Bundesland, as the search box placeholder promises.
def _mp_search_key(mp: dict[str, Any]) -> str:
    return " ".join(
        str(value).lower()
        for value in (mp.get("name"), mp.get("party"), mp.get("wahlkreis"), mp.get("bundesland"))
        if value
    )


# The Fraktion under the name in a roster row: shown only on a phone, where the
# Fraktion column is hidden (abgeordnete_styles), in the words of the Personenseite.
def _mp_party_line(mp: dict[str, Any]) -> str:
    return f'<span class="mp-party">{pulse_html.esc(mp.get("party") or "Fraktion unbekannt")}</span>'


# "Wahlkreis · Bundesland" for the roster table, or an em dash when unknown.
def _location_label(mp: dict[str, Any]) -> str:
    parts = [mp.get("wahlkreis"), mp.get("bundesland")]
    return " · ".join(p for p in parts if p) or "—"


# PAGE: abgeordnete/index.html - the filterable MP roster.
def _mp_domain_notice(domain: str, state: str) -> str:
    copy = {
        ("roster", "not_requested"): "Hinweis: Der vollständige Abgeordnetenkader wurde nicht abgerufen.",
        ("roster", "partial"): "Teilweise verfügbar: Der Abgeordnetenkader ist unvollständig.",
        ("roster", "failed"): "Nicht verfügbar: Der Abgeordnetenkader konnte nicht abgerufen werden.",
        ("profiles", "not_requested"): "Hinweis: Profilverknüpfungen wurden nicht abgerufen.",
        ("profiles", "partial"): "Teilweise verfügbar: Einige Profilverknüpfungen fehlen.",
        ("profiles", "failed"): "Nicht verfügbar: Profilverknüpfungen konnten nicht abgerufen werden.",
    }.get((domain, state))
    return f'<p class="mp-notice">{pulse_html.esc(copy)}</p>' if copy else ""


def _membership_sentence(basis: dict[str, Any] | None) -> str:
    """Who the list of current MdBs holds, by what says so (``_current_members``)
    and from which day."""
    if basis is None:
        return ""
    day, wahlperiode = pulse_html.format_date(basis["date"]), f'{basis["wahlperiode"]}. Wahlperiode'
    return {
        "roll_call": f"Die Mitglieder des Bundestages, die auf der Liste der namentlichen Abstimmung vom {day} stehen. "
                     "Spätere Ein- und Austritte sind noch nicht berücksichtigt.",
        "stammdaten": f"Die Mitglieder des Bundestages laut den MdB-Stammdaten (Stand {day}) und, wo diese keinen Eintrag haben, laut DIP. "
                      f"Für die {wahlperiode} liegt noch keine namentliche Abstimmung mit vollständiger Liste vor.",
        "dip": f"Die Mitglieder des Bundestages der {wahlperiode} laut DIP, einschließlich ausgeschiedener. "
               "Mitglieder mit einem Regierungsamt können fehlen, weil DIP bei ihnen nur das Amt nennt.",
    }[basis["source"]] + " "


def render_abgeordnete_index(
    mps: list[dict[str, Any]],
    features: Selection | None = None,
    publication_domains: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    features = features or publication_selection()
    # Three groups: who sits today, former MdBs since WP 18, and everyone else who
    # spoke (``membership``, collect_abgeordnete).
    basis = next((mp["membership_basis"] for mp in mps if mp.get("membership_basis")), None)
    listed = [mp for mp in mps if mp.get("membership") == "current"]
    former = sorted(
        (mp for mp in mps if mp.get("membership") == "former"),
        key=lambda mp: (str(mp.get("name") or "").casefold(), mp["id"]),
    )
    former_rows = "".join(
        f"""
            <tr data-former-mp-row data-party="{pulse_html.esc(mp.get('party') or '')}" data-search="{pulse_html.esc(_mp_search_key(mp))}">
              <td><a href="{mp['id']}.html">{pulse_html.esc(mp.get('name'))}</a>{_mp_party_line(mp)}</td>
              <td class="mp-party-col">{pulse_html.esc(mp.get('party') or '—')}</td>
              <td>{pulse_html.esc(', '.join(str(number) for number in mp.get('mandate_wahlperioden') or []))}</td>
              <td class="num">{pulse_html.format_int(mp.get('speech_count') or 0)}</td>
            </tr>
            """
        for mp in former
    )
    former_section = (
        f'<details class="former-mps" id="fruehere-abgeordnete" data-former-mps><summary>Frühere Abgeordnete seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode '
        f"({pulse_html.format_int(len(former))})</summary>"
        '<table class="mp-table"><thead><tr><th>Name</th><th class="mp-party-col">Fraktion</th><th>Wahl&shy;perioden</th>'
        f'<th class="num">Reden</th></tr></thead><tbody>{former_rows}</tbody></table></details>'
        if former
        else ""
    )
    former_pointer = (
        f"Personen, denen ein Mandat seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode zugeordnet ist und die nicht mehr im Bundestag sitzen, stehen unter "
        '<a href="#fruehere-abgeordnete">Frühere Abgeordnete</a>. '
        "Wer in den erfassten Sitzungen weder gesprochen noch namentlich abgestimmt hat, kann dort fehlen. "
        if former
        else ""
    )
    # By size, as every list of Fraktionen (DESIGN.md Layout); fraktionslos is none.
    sizes = Counter(mp["party"] for mp in listed if mp.get("party"))
    parties = sorted(sizes, key=lambda party: (party in derive.NO_ZUSAMMENSCHLUSS, -sizes[party], party))
    fraktionen = [party for party in parties
                  if party not in derive.NO_ZUSAMMENSCHLUSS and party not in (derive.GRUPPE_DIE_LINKE, derive.GRUPPE_BSW)]
    party_chips = "".join(
        f'<button class="party-chip" type="button" data-party-filter="{pulse_html.esc(party)}">{pulse_html.esc(party)}</button>'
        for party in parties
    )
    locations = any(mp.get("wahlkreis") or mp.get("bundesland") for mp in listed)
    rows = []
    for mp in listed:
        rows.append(
            f"""
            <tr data-mp-row data-party="{pulse_html.esc(mp.get('party') or '')}" data-search="{pulse_html.esc(_mp_search_key(mp))}">
              <td><a href="{mp['id']}.html">{pulse_html.esc(mp.get('name'))}</a>{_mp_party_line(mp)}</td>
              <td class="mp-party-col">{pulse_html.esc(mp.get('party') or '—')}</td>
              {f"<td>{pulse_html.esc(_location_label(mp))}</td>" if locations else ""}
              <td class="num">{pulse_html.format_int(mp.get('speech_count') or 0)}</td>
            </tr>
            """
        )

    # Everyone else who spoke: for the Bundesregierung or the Bundesrat, an MdB of whom
    # nothing says whether the Mandat lasts, or an MdB's second Personenseite. Listed apart so their pages
    # are reachable without calling them Abgeordnete. A page kept only by registry
    # evidence (no Rede, no Beitrag) is not listed.
    redner = sorted(
        (mp for mp in mps if not mp.get("membership") and has_spoken(mp)),
        key=lambda mp: (-(mp.get("speech_count") or 0), str(mp.get("name") or "").casefold()),
    )
    redner_rows = []
    for mp in redner:
        label = " · ".join(redner_details(mp)) or "—"
        search_key = " ".join(str(value).lower() for value in (mp.get("name"), label) if value)
        redner_rows.append(
            f"""
            <tr data-redner-row data-party="" data-search="{pulse_html.esc(search_key)}">
              <td><a href="{mp['id']}.html">{pulse_html.esc(mp.get('name'))}</a></td>
              <td>{pulse_html.esc(label)}</td>
              <td class="num">{pulse_html.format_int(mp.get('speech_count') or 0)}</td>
            </tr>
            """
        )
    redner_section = (
        '<section class="redner-group" id="weitere-redner">'
        "<h2>Weitere Rednerinnen und Redner</h2>"
        "<p>Hier stehen die übrigen Seiten von Personen, die im Plenum gesprochen haben, etwa von Vertreterinnen und Vertretern der "
        "Bundesregierung oder des Bundesrates. Auch ein Mitglied des Bundestages kann hier stehen, wenn offen ist, ob sein Mandat besteht, "
        "zum Beispiel weil es nach der letzten namentlichen Abstimmung begann. Das Plenarprotokoll führt einige "
        "Personen unter mehreren Redner-IDs. Dann kann hier eine weitere Seite zu jemandem stehen, der auch oben in einer der Listen steht.</p>"
        '<table class="mp-table"><thead><tr><th>Name</th><th>Sprechrolle</th><th class="num">Reden</th></tr></thead><tbody>'
        + "".join(redner_rows)
        + "</tbody></table>"
        + f'<p class="mp-empty" data-redner-empty{"" if not redner_rows else " hidden"}>'
        + ("Keine Treffer." if redner_rows else "In den erfassten Plenarprotokollen sprach niemand außerhalb der Liste.")
        + "</p></section>"
    )

    with_speeches = sum(1 for mp in listed if (mp.get("speech_count") or 0) > 0)
    total_speeches = sum(mp.get("speech_count") or 0 for mp in listed)
    domains = publication_domains or {}
    # A list read from a roll call is complete without the roster.
    by_roll_call = basis is not None and basis["source"] == "roll_call"
    notices = "".join(
        (
            "" if by_roll_call else _mp_domain_notice("roster", str((domains.get("roster") or {}).get("acquisition_state") or "complete")),
            _mp_domain_notice("profiles", str((domains.get("profiles") or {}).get("acquisition_state") or "complete")),
        )
    )
    membership_sources = " und ".join(
        source for source, used in (
            ("den namentlichen Abstimmungen auf bundestag.de", any(mp.get("votes") for mp in mps)),
            ("den MdB-Stammdaten des Deutschen Bundestages", any(mp.get("mandates") for mp in mps)),
        ) if used
    )
    origins = [
        text for text, used in (
            ("Personenstammdaten aus der DIP-API", any(mp.get("wahlperioden") for mp in mps)),
            (f"Mitgliedschaft und Fraktion aus {membership_sources}", membership_sources),
            ("Wahlkreis und Bundesland von abgeordnetenwatch.de (CC0)", locations),
            ("Reden aus den Plenarprotokollen des Bundestages", any(mp.get("speech_count") for mp in mps)),
        ) if used
    ]
    origin_note = "Quellen: " + "; ".join(origins) + ". " if origins else ""
    search_label = "Nach Name, Wahlkreis oder Bundesland suchen" if locations else "Nach Name suchen"
    coverage_sentence = coverage.since(V1_FIRST_WAHLPERIODE).sentence(f"seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode")
    coverage_note = f'<p class="coverage-note">{pulse_html.esc(coverage_sentence)}</p>\n    ' if coverage_sentence else ""
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Abgeordnete</title>
  {pulse_html.page_head(features)}
  <style>{abgeordnete_styles()}</style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(depth=1, active="abgeordnete")}
    <header class="page-header">
      <div>
        <h1>Abgeordnete</h1>
        <p>{_membership_sentence(basis)}Als Fraktion steht die letzte bekannte Zugehörigkeit oder „fraktionslos“. Filtern nach Name oder Fraktion. {former_pointer}Wer im Plenum sprach und in keiner dieser Listen steht, folgt unter <a href="#weitere-redner">Weitere Rednerinnen und Redner</a>.</p>
      </div>
      <div class="follow-summary">
        <strong data-mp-count>{pulse_html.format_count(len(listed) + len(redner), "Person", "Personen")} angezeigt</strong>
      </div>
    </header>
    <section class="summary-grid">
      <div class="metric"><span>Abgeordnete</span><strong>{pulse_html.esc(len(listed))}</strong></div>
      <div class="metric"><span>Fraktionen</span><strong>{pulse_html.esc(len(fraktionen))}</strong></div>
      <div class="metric"><span>Abgeordnete mit Reden</span><strong>{pulse_html.format_int(with_speeches)}</strong></div>
      <div class="metric"><span>Reden dieser Abgeordneten</span><strong>{pulse_html.format_int(total_speeches)}</strong></div>
    </section>
    {coverage_note}{notices}
    <div class="filter-bar">
      <input type="search" data-mp-search aria-label="{search_label}">
      <div class="party-filters" role="group" aria-label="Nach Fraktion filtern">{party_chips}</div>
    </div>
    {'<table class="mp-table"><thead><tr><th>Name</th><th class="mp-party-col">Fraktion</th>' + ('<th>Wahlkreis und Bundes&shy;land</th>' if locations else '') + '<th class="num">Reden</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table>' if rows else '<p class="mp-empty">Noch keine Abgeordnetendaten veröffentlicht. Bei einem kontrollierten Update kann der vollständige DIP-Kader mit <code>--enrich mp-roster</code> ergänzt werden.</p>'}
    {former_section}
    {redner_section}
    <footer>{pulse_html.esc(origin_note)}<a href="../sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=1)}</footer>
  </div>
  {render_abgeordnete_script()}
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


def has_spoken(mp: dict[str, Any]) -> bool:
    """A Redner (CONTEXT.md): at least one Rede or Beitrag."""
    return bool((mp.get("speech_count") or 0) or (mp.get("contribution_count") or 0))


def redner_details(mp: dict[str, Any]) -> list[str]:
    """What the protocols say about a Person who is no proven current or former
    MdB (``membership``): the Sprechrollen they spoke in, and "Mitglied des
    Bundestages laut Plenarprotokoll" when a Rede, Beitrag or namentliche
    Abstimmung records a Mandat. Not "früheres": the Mandat can still last. The
    registry's ever_mdb evidence is not used: it was set for Bundesrat members
    before the exact MdB rule."""
    details = list(mp.get("sprechrollen") or [])
    if mp.get("mandat_in_protocols"):
        details.append("Mitglied des Bundestages laut Plenarprotokoll")
    return details


def redner_label(mp: dict[str, Any]) -> str:
    """What the page calls a Person outside both lists of MdBs. A page kept only by
    registry evidence (no Rede, no Beitrag) does not call its Person a Redner."""
    parts = (["Redner"] if has_spoken(mp) else []) + redner_details(mp)
    return " · ".join(parts) or "Keine Reden erfasst"


def person_line(mp: dict[str, Any]) -> list[tuple[str, str | None]]:
    """What the page says the person is, in parts of (words, Fraktion). An MdB is
    shown as one and a former MdB as a former one (CONTEXT.md, Personenseite);
    everyone else is a Redner with the Sprechrolle they spoke in."""
    membership, party = mp.get("membership"), mp.get("party")
    if membership == "current":
        parts = [("", party) if party else ("Fraktion unbekannt", None)]
    elif membership:
        parts = [("Früheres Mitglied des Bundestages", None), *([("zuletzt", party)] if party else [])]
    else:
        # The Fraktion the protocols record, where nothing says who sits today.
        parts = [(redner_label(mp), None), *([("Fraktion", party)] if mp.get("mandat_in_protocols") and party else [])]
    if membership and mp.get("sprechrollen"):  # redner_label names it for the others
        parts.append((f"Sprechrolle {', '.join(mp['sprechrollen'])}", None))
    return parts


# PAGE: abgeordnete/<id>.html - one MP profile.
#
# The <id> in the file name is the issued person key from the registry,
# which is also what mp_lookup maps source occurrences and external ids to,
# so speaker links from dossier and bill pages resolve here.
def render_contributions_panel(mp: dict[str, Any]) -> str:
    """Beiträge that are no Rede, by kind. Never part of "Reden"."""
    counts = mp.get("contribution_counts") or {}
    if not counts:
        return ""
    for kind in counts:
        speech_kinds.validate_kind(kind)
    fields = "".join(
        f'<div class="field"><span>{pulse_html.esc(speech_kinds.label_start(speech_kinds.KIND_LABELS[kind][1]))}</span>'
        f"<strong>{pulse_html.format_int(counts[kind])}</strong></div>"
        for kind in speech_kinds.CONTRIBUTION_KINDS
        if counts.get(kind)
    )
    groups = _wahlperiode_groups([
        (unit,
         f'<li>{_row_date(unit.get("date"))} '
         f'<a href="../protocols/plenarprotokoll-{slugify_document_number(unit["document_number"])}.html#{pulse_html.esc(unit["id"])}">'
         f'{pulse_html.esc(speech_kinds.label_start(speech_kinds.KIND_LABELS[unit["kind"]][0]))}</a> '
         f'BT-PlPr. {pulse_html.esc(unit["document_number"])}</li>')
        for unit in mp.get("contribution_links") or []
    ], lambda units: pulse_html.format_count(len(units), "Beitrag", "Beiträge"))
    return (
        '<section class="panel">'
        "<h2>Weitere Beiträge (keine Reden)</h2>"
        "<p>Zwischenfragen, schriftliche Beiträge, Kurzinterventionen, Erwiderungen, mündliche Erklärungen, Ansprachen sowie Fragen und Antworten zählen gesondert.</p>"
        f'<div class="field-grid">{fields}</div>'
        f'{"<p>Quelle: Plenarprotokolle des Bundestages, bei jedem Beitrag genannt</p>" if groups else ""}{groups}'
        "</section>"
    )


def person_facts(mp: dict[str, Any]) -> list[tuple[str, list[tuple[str, str]]]]:
    """(source, its fields) for each source that supplied one. DIP gives the
    Funktionen and Wahlperioden, the abgeordnetenwatch.de profile the rest
    (``build_site.collect_abgeordnete``)."""
    # Functions only when DIP carries roles beyond plain "MdB".
    roles = [str(role) for role in mp.get("person_roles") or [] if str(role).strip().lower() != "mdb"]
    sources = (
        ("Personendaten des DIP", (
            ("Wahlperioden", ", ".join(str(number) for number in mp.get("wahlperioden") or [])),
            ("Funktionen", ", ".join(roles)),
        )),
        ("abgeordnetenwatch.de", (
            ("Geburtsjahr", mp.get("birth_year")),
            ("Beruf", mp.get("profession")),
            ("Wahlkreis", mp.get("wahlkreis")),
            ("Bundesland", mp.get("bundesland")),
        )),
    )
    return [(source, [(label, str(value)) for label, value in fields if value])
            for source, fields in sources if any(value for _, value in fields)]


def _mandate_span(valid_from: str | None, valid_until: str | None, *, open_from: str) -> str:
    """The days of a Mandat or Zugehörigkeit in words. ``valid_until`` is the
    first day after it, as stored; the page names the last day."""
    def day(value: date) -> str:
        return f'<time datetime="{value.isoformat()}">{pulse_html.format_date(value)}</time>'

    start = day(date.fromisoformat(valid_from)) if valid_from else ""
    if valid_until is None:
        return f"{open_from} {start}"
    return f"{start} bis {day(date.fromisoformat(valid_until) - timedelta(days=1))}".strip()


def _zugehoerigkeit_lines(stretches: list[dict[str, Any]]) -> str:
    """One line per Zugehörigkeit of a Mandat. The Mandat column gives the first
    and the last day, so a line names only the days of a change."""
    lines = []
    for index, stretch in enumerate(stretches):
        valid_from = stretch["valid_from"] if index else None
        valid_until = stretch["valid_until"] if index < len(stretches) - 1 else None
        days = f" {_mandate_span(valid_from, valid_until, open_from='ab')}" if valid_from or valid_until else ""
        lines.append(f'<div>{pulse_html.esc(stretch["party"])}{days}</div>')
    return "".join(lines)


def render_mandates_section(mp: dict[str, Any]) -> str:
    """Mandate and Zugehörigkeiten from the MdB-Stammdaten, newest first; a gap
    where a Mandat is known but this page has no entry; "" where nothing says the
    person held one. The gap speaks of the page, not the person: a person can
    have their entry on a second page of theirs."""
    heading = "<h2>Mandate und Zugehörigkeit</h2>"
    stand = pulse_html.esc(pulse_html.format_date(mp.get("mandates_stand")))
    mandates = mp.get("mandates")
    if not mandates:
        if mandates is not None or not (mp.get("is_mdb") or mp.get("mandat_in_protocols")):
            return ""
        reason = (
            f"<strong>Nicht zugeordnet.</strong> Dieser Seite ist kein Eintrag der MdB-Stammdaten (Stand {stand}) zugeordnet."
            if stand else "<strong>Nicht verfügbar.</strong> Dieser Datenstand enthält keine MdB-Stammdaten."
        )
        return f'<section class="mandate-gap">{heading}<p>{reason}</p></section>'
    rows = []
    for mandate in mandates:
        span = _mandate_span(mandate["valid_from"], mandate["valid_until"], open_from="seit")
        rows.append(
            f'<tr><th scope="row">{pulse_html.esc(mandate["wahlperiode"])}.<span class="mandate-narrow">{span}</span></th>'
            f'<td class="mandate-wide">{span}</td><td>{_zugehoerigkeit_lines(mandate["zugehoerigkeiten"])}</td></tr>'
        )
    notes = [
        f"Quelle: MdB-Stammdaten des Deutschen Bundestages, Stand {stand}",
        f"Mandate sind ab der {V1_FIRST_WAHLPERIODE}. Wahlperiode erfasst; Änderungen nach diesem Stand fehlen.",
    ]
    if any(len(mandate["zugehoerigkeiten"]) > 1 for mandate in mandates):
        notes.append("Am Tag eines Wechsels zählt die neue Zugehörigkeit.")
    held = {str(mandate["wahlperiode"]) for mandate in mandates}
    voted = {protocol_wahlperiode(vote["document_number"]) for vote in mp.get("votes") or [] if vote.get("document_number")}
    notes += [
        f"Für die {wahlperiode}. Wahlperiode nennen die MdB-Stammdaten dieses Stands kein Mandat; diese Seite führt aber "
        "Stimmen aus namentlichen Abstimmungen dieser Wahlperiode."
        for wahlperiode in sorted(voted - held - {"unbekannt"}, key=int, reverse=True)
    ]
    return (
        f'<section class="panel">{heading}{"".join(f"<p>{note}</p>" for note in notes)}'
        '<table class="mandate-table"><thead><tr><th scope="col">Wahlperiode<span class="mandate-narrow">Mandat</span></th><th scope="col" class="mandate-wide">Mandat</th>'
        f'<th scope="col">Zugehörigkeit</th></tr></thead><tbody>{"".join(rows)}</tbody></table></section>'
    )


def _wahlperiode_groups(
    entries: list[tuple[dict[str, Any], str]], count: Callable[[list[dict[str, Any]]], str],
) -> str:
    """``entries`` (a Rede or Stimme and its ``<li>``) as one ``<details>`` per
    Wahlperiode, newest first and that one open, "unbekannt" last; the order
    within a group is the given one. The Wahlperiode is the sitting's
    (``protocol_wahlperiode``), never read off the date: a constituent day lies
    in two. ``count`` words a group's size for its summary."""
    groups: dict[str, list[tuple[dict[str, Any], str]]] = {}
    for entry, row in entries:
        groups.setdefault(protocol_wahlperiode(entry.get("document_number")), []).append((entry, row))
    newest_first = sorted(groups, key=lambda wp: int(wp) if wp.isdigit() else -1, reverse=True)
    return "".join(
        f'<details class="wp-group"{" open" if index == 0 else ""}><summary><h3>'
        f'{f"{wp}. Wahlperiode" if wp.isdigit() else f"Wahlperiode {wp}"} · {count([entry for entry, _ in groups[wp]])}</h3></summary>'
        f'<ul class="doc-list">{"".join(row for _, row in groups[wp])}</ul></details>'
        for index, wp in enumerate(newest_first)
    )


def _vote_group_count(votes: list[dict[str, Any]]) -> str:
    """"182 Stimmen abgegeben, 12 nicht abgegeben"; the first figure counts what
    the page head's "Namentliche Abstimmungen" counts."""
    directions = Counter((vote.get("vote") or "").lower() for vote in votes)
    cast = pulse_html.format_count(sum(directions[side] for side in ("yes", "no", "abstain")), "Stimme", "Stimmen")
    absent = f", {pulse_html.format_int(directions['absent'])} nicht abgegeben" if directions["absent"] else ""
    return f"{cast} abgegeben{absent}"


#: The length of a stored excerpt (``validate_dip_protocol.snippet_of``).
EXCERPT_LENGTH = 240


def excerpt(speech: dict[str, Any]) -> str:
    """The first words of a Rede, with an ellipsis where they were cut."""
    text = speech.get("snippet") or ""
    return text.strip() + (" …" if len(text) >= EXCERPT_LENGTH else "")


def speech_reference(speech: dict[str, Any]) -> str:
    """Where the Rede is printed: "BT-PlPr. 21/84, S. 10276"."""
    return ", ".join(
        part for part in (
            f'BT-PlPr. {speech["document_number"]}' if speech.get("document_number") else "",
            f'S. {speech["page"]}' if speech.get("page") else "",
        ) if part)


def _row_date(value: str | None) -> str:
    day = pulse_html.format_date(value)
    return f'<time datetime="{pulse_html.esc(value)}">{day}</time>' if day else "ohne Datum"


def person_coverage_text(mp: dict[str, Any], coverage: sitting_coverage.SittingCoverage) -> str:
    """What a Personenseite's counts leave out: one sentence per Wahlperiode of
    the person with a Sitzung without a Dossier, newest first. Their Wahlperioden
    are those the page shows: of a Rede, Beitrag, Stimme or Mandat, and the ones
    the Überblick lists. A page with none speaks of the whole covered range."""
    units = [unit for key in ("speeches", "contribution_links", "votes") for unit in mp.get(key) or []]
    periods = {protocol_wahlperiode(unit.get("document_number")) for unit in units}
    periods.update(str(number) for number in mp.get("wahlperioden") or [])
    periods.update(str(mandate["wahlperiode"]) for mandate in mp.get("mandates") or [])
    sentences = [
        share.sentence(f"der {number}. Wahlperiode")
        for number, share in reversed(coverage.per_wahlperiode(V1_FIRST_WAHLPERIODE))
        if str(number) in periods
    ] or [coverage.since(V1_FIRST_WAHLPERIODE).sentence(f"seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode")]
    # Without a catalogue every Wahlperiode gives the same short sentence.
    return " ".join(dict.fromkeys(filter(None, sentences)))


def render_abgeordnete_detail(
    mp: dict[str, Any],
    features: Selection | None = None,
    publication_domains: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    features = features or publication_selection()
    # Joined roll-call records may supply a Bundestag profile when no
    # abgeordnetenwatch profile exists. Keep the link's source label accurate.
    profile_link = ""
    if mp.get("profile_url"):
        profile_href = pulse_html.source_url(mp["profile_url"], "public-profile")
        profile_source = "abgeordnetenwatch.de" if (urlparse(profile_href).hostname or "").endswith("abgeordnetenwatch.de") else "bundestag.de"
        profile_link = (
            f'<a class="source-link" href="{pulse_html.esc(profile_href)}" target="_blank" rel="noopener">'
            f"Profil auf {profile_source}</a>"
        )

    # Only fields that exist in the data are shown, under the source they came
    # from; the page never invents a placeholder biography.
    overview = "".join(
        f'<p>Quelle: {source}</p><div class="field-grid">'
        + "".join(f'<div class="field"><span>{label}</span><strong>{pulse_html.esc(value)}</strong></div>' for label, value in fields)
        + "</div>"
        for source, fields in person_facts(mp)
    )
    if not overview and not mp.get("mandates"):
        overview = "<p>Keine weiteren Stammdaten verfügbar.</p>"
    # Without a field the panel says there is nothing more, which the Mandate below would contradict.
    overview = f'<section class="panel"><h2>Überblick</h2>{overview}</section>' if overview else ""

    speeches = []
    for speech in mp.get("speeches") or []:
        slug = slugify_document_number(speech.get("document_number") or "")
        speeches.append((speech,
            '<li class="speech-row">'
            f'<span class="meta">{_row_date(speech.get("date"))}</span>'
            f'<span><strong><a href="../protocols/plenarprotokoll-{pulse_html.esc(slug)}.html">{pulse_html.esc(speech.get("heading") or "Tagesordnungspunkt")}</a></strong>'
            f'<br>{pulse_html.esc(speech_reference(speech))}'
            f'{"<br>" + pulse_html.esc(excerpt(speech)) if excerpt(speech) else ""}</span>'
            "</li>"
        ))

    votes = []
    for vote in mp.get("votes") or []:
        direction = (vote.get("vote") or "").lower()
        label = {"yes": "Ja", "no": "Nein", "abstain": "Enthaltung", "absent": "nicht abgegeben"}.get(direction, vote.get("vote") or "—")
        title = pulse_html.esc(vote.get("title") or vote.get("topic") or "Namentliche Abstimmung")
        if vote.get("detail_url"):
            title = (
                f'<a href="{pulse_html.esc(pulse_html.source_url(vote.get("detail_url"), "bundestag-roll-call"))}">{title}</a>'
            )
        votes.append((vote,
            '<li class="vote-row">'
            f'{_row_date(vote.get("date"))}'
            f'<span>{title}</span>'
            f'<span class="badge vote-badge {pulse_html.esc(direction)}">{pulse_html.esc(label)}</span>'
            "</li>"
        ))
    speech_groups = _wahlperiode_groups(speeches, lambda reden: pulse_html.format_count(len(reden), "Rede", "Reden"))
    vote_groups = _wahlperiode_groups(votes, _vote_group_count)

    tally = mp.get("vote_tally") or {}
    participation = tally.get("yes", 0) + tally.get("no", 0) + tally.get("abstain", 0)
    membership = mp.get("membership")
    index_link = '<a href="index.html">Alle Abgeordnete</a>'
    if membership == "former":
        back_links = f'<a href="index.html#fruehere-abgeordnete">Frühere Abgeordnete</a>{index_link}'
    elif not membership and has_spoken(mp):
        back_links = f'<a href="index.html#weitere-redner">Weitere Rednerinnen und Redner</a>{index_link}'
    else:
        back_links = index_link
    line = " · ".join(f"{words} {fraktion or ''}".strip() for words, fraktion in person_line(mp))
    unprinted = mp.get("unprinted")
    unprinted_note = (
        '<p class="cut-note">' + pulse_html.esc(pulse_html.cut_gap_sentence(
            unprinted["sittings"], unprinted["rede"], unprinted["zu_protokoll"], "auf dieser Seite",
            floor=unprinted["floor"], unindexed=unprinted["unindexed"])) + "</p>"
        if unprinted else ""
    )
    coverage_text = person_coverage_text(mp, coverage)
    coverage_note = f'<p class="coverage-note">{pulse_html.esc(coverage_text)}</p>\n    ' if coverage_text else ""
    domains = publication_domains or {}
    notices = "".join(
        (
            _mp_domain_notice("roster", str((domains.get("roster") or {}).get("acquisition_state") or "complete")),
            _mp_domain_notice("profiles", str((domains.get("profiles") or {}).get("acquisition_state") or "complete")),
        )
    )
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{pulse_html.esc(mp.get('name'))} · open-parlament</title>
  {pulse_html.page_head(features)}
  <style>{abgeordnete_styles()}</style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(depth=1, active="abgeordnete")}
    <header class="page-header">
      <div>
        <nav class="local-nav" aria-label="Abgeordneten-Navigation">
          {back_links}
        </nav>
        <h1>{pulse_html.esc(mp.get('name'))}</h1>
        <p class="person-line">{pulse_html.esc(line)}</p>
      </div>
      <div class="actions">{profile_link}</div>
    </header>
    <section class="summary-grid">
      <div class="metric"><span>Reden</span><strong>{pulse_html.format_int(mp.get('speech_count') or 0)}</strong></div>
      <div class="metric"><span>Stimmen in namentlichen Abstimmungen</span><strong>{pulse_html.format_int(participation)}</strong></div>
    </section>
    {coverage_note}{notices}
    <div class="content-grid">
      <main>
        {overview}
        {render_mandates_section(mp)}
        <section class="panel">
          <h2>Reden im Bundestag</h2>
          {"<p>Quelle: Plenarprotokolle des Bundestages, bei jeder Rede genannt</p>" if speeches else ""}
          {unprinted_note}
          {speech_groups or '<ul class="doc-list"><li>In den erfassten Plenarprotokollen wurden keine Reden erkannt.</li></ul>'}
        </section>
        {render_contributions_panel(mp)}
      </main>
      <aside>
        <section class="panel">
          <h2>Namentliche Abstimmungen</h2>
          {"<p>Quelle: bundestag.de, bei jeder Abstimmung verlinkt</p>" if votes else ""}
          {vote_groups or '<ul class="doc-list"><li>Keine namentlichen Abstimmungen erfasst.</li></ul>'}
        </section>
      </aside>
    </div>
    <footer>Diese Seite zeigt nur Angaben aus den Quellen, die sie bei jedem Abschnitt nennt. <a href="index.html">Alle Abgeordnete</a> · <a href="../sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=1)}</footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
"""
