"""sources.html: which sources the data come from, how they are read, and under
which terms they may be used."""
from __future__ import annotations

from typing import Any

import render_html as pulse_html
import sitting_coverage
from derive import V1_FIRST_WAHLPERIODE
from features import Selection, publication_selection

from ..common import ATTRIBUTION_NAME
from ..shell import Sitting


DIP_TERMS_URL = "https://dip.bundestag.de/documents/nutzungsbedingungen_dip.pdf"


def coverage_method_text(coverage: sitting_coverage.SittingCoverage) -> str:
    """The Methodik's rule on Sitzungen without a Dossier, with the figures of
    each Wahlperiode where the catalogue is known."""
    rule = (
        "Ein Dossier ist unsere Auswertung einer Sitzung auf Grundlage ihres Plenarprotokolls. Zahlen zu Reden, "
        f"Tagesordnungspunkten und Abstimmungen umfassen {sitting_coverage.ONLY_WITH_DOSSIER}. "
        "Eine Sitzung ohne Dossier zählt nicht als null, sie fehlt."
    )
    periods = coverage.per_wahlperiode(V1_FIRST_WAHLPERIODE)
    if not periods or any(share.total is None for _number, share in periods):
        return f"{rule} Wie viele Sitzungen fehlen, ist für diesen Build nicht bekannt."
    dated = f" vom {coverage.catalog_day}" if coverage.catalog_day else ""
    figures = ", ".join(f"{number}. Wahlperiode {share.ratio()}" for number, share in periods)
    return f"{rule} Laut DIP-Katalog{dated} gibt es ein Dossier für: {figures}."


def page(
    *,
    newest: Sitting | None = None,
    database_href: str | None = None,
    database_page_href: str | None = None,
    features: Selection | None = None,
    publication_manifest: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    """``newest`` is the newest Sitzung in the store, ``coverage`` its
    ``build_sitting_coverage``; ``publication_manifest`` is ``data/features.json``."""
    features = features or publication_selection()
    status_manifest = publication_manifest or {}
    status_domains = status_manifest.get("domains") or {}
    status_labels = {
        "ready": "Verfügbar",
        "domain_empty": "Keine passenden Daten",
        "partial": "Teilweise verfügbar",
        "unavailable": "Nicht verfügbar",
        "omitted": "Nicht veröffentlicht",
    }
    source_details = {
        "votes": ("Abstimmungen", "Bundestag", "https://www.bundestag.de/parlament/plenum/abstimmung"),
        "profiles": ("Profilverknüpfungen", "abgeordnetenwatch.de", "https://www.abgeordnetenwatch.de/api"),
        "roster": ("Abgeordnetenkader", "Bundestag DIP", "https://dip.bundestag.de"),
        "summaries": ("KI-Zusammenfassungen", "Bundestag-Protokolle mit KI", "#ki-zusammenfassungen"),
    }
    status_rows = []
    for domain_id in ("votes", "profiles", "roster", "summaries"):
        domain = status_domains.get(domain_id) or {}
        title, source_label, source_url = source_details[domain_id]
        state = str(domain.get("presentation_state") or "unavailable")
        timing = []
        if domain.get("acquired_at"):
            timing.append(f'Daten abgerufen: <time datetime="{pulse_html.esc(domain["acquired_at"])}">{pulse_html.esc(domain["acquired_at"])}</time>')
        if state in {"partial", "unavailable"} and domain.get("attempted_at"):
            timing.append(f'Letzter Versuch: <time datetime="{pulse_html.esc(domain["attempted_at"])}">{pulse_html.esc(domain["attempted_at"])}</time>')
        if domain.get("source_updated_at"):
            timing.append(f'Quellstand: <time datetime="{pulse_html.esc(domain["source_updated_at"])}">{pulse_html.esc(domain["source_updated_at"])}</time>')
        else:
            timing.append("Kein Quellstand von der Quelle angegeben")
        status_rows.append(
            '<li class="status-row status-{}"><div><strong>{}</strong><span>{}</span></div>'
            '<div><b>{}</b><small>{}</small></div></li>'.format(
                pulse_html.esc(state),
                pulse_html.esc(title),
                f'<a href="{pulse_html.esc(source_url)}">{pulse_html.esc(source_label)}</a>',
                pulse_html.esc(status_labels.get(state, "Nicht verfügbar")),
                " · ".join(timing),
            )
        )
    generated_at = status_manifest.get("generated_at") or ""
    database_page_link = (
        f'<a href="{pulse_html.esc(database_page_href)}">Daten</a>' if database_page_href else ""
    )
    # The SQLite bullet in the method list only appears when this build actually
    # produced a database to link to.
    database_method_item = ""
    if database_page_href or database_href:
        database_links = []
        if database_page_href:
            database_links.append(f'<a href="{pulse_html.esc(database_page_href)}">Daten</a>')
        if database_href:
            database_links.append(f'<a href="{pulse_html.esc(database_href)}">SQLite herunterladen</a>')
        database_method_item = (
            "<li><strong>SQLite-Graph</strong><span>"
            f"Die normalisierten Entitäten {'werden als SQLite-Datei veröffentlicht' if database_href else 'erscheinen als SQLite-Datei mit der ersten Datenveröffentlichung'}; "
            f"{' · '.join(database_links)}."
            "</span></li>"
        )
    # Summarise LICENSE-DATA.md by source here (ADR 0003 D1).
    licence_layers = (
        ("DIP und Plenarprotokolle: Sitzungen, Tagesordnungspunkte, Reden und Beiträge, Vorgänge und Drucksachen",
         f'<a href="{DIP_TERMS_URL}">Nutzungsbedingungen des DIP</a>. Quellenangabe „Deutscher Bundestag/Bundesrat – DIP“; '
         "zitierte Plenarprotokolle als „BT-PlPr.“ mit Nummer, etwa „BT-PlPr. 21/84“."),
        ("Namentliche Abstimmungen: Ergebnisse und Einzelstimmen",
         "Quelle „Deutscher Bundestag“ (Ergebnisse und Namenslisten auf bundestag.de). "
         "Der Ausgang stammt von bundestag.de, sonst aus der in DIP verzeichneten Beschlussfassung, sonst aus unserer Rechnung Ja gegen Nein. "
         "Das Plenarprotokoll nennt Ja, Nein und Enthaltungen. Die Weiterverbreitung der Listen ist ungeklärt."),
        ("MdB-Stammdaten: Mitgliedschaften und Stand der Datei",
         'Quelle „Deutscher Bundestag – <a href="https://www.bundestag.de/services/opendata">MdB-Stammdaten</a>“. '
         "Der Bundestag nennt die maschinelle Weiterverarbeitung, aber keine Lizenz zur Weiterverbreitung. "
         "Wir berechnen daraus Sitzverteilungen und korrigieren auch Fraktionszuordnungen bei Abstimmungen. "
         "Auf den Personenseiten zeigen wir daraus Mandate und Zugehörigkeiten. Beginnt am letzten Tag eines Mandats in "
         "derselben Wahlperiode ein anderes desselben Zusammenschlusses, steht dort der Vortag als Ende."),
        ("abgeordnetenwatch.de: Wahlkreis, Bundesland, Geburtsjahr, Beruf, Geschlecht, Profil-ID und Profil-Link",
         '<a href="https://creativecommons.org/publicdomain/zero/1.0/deed.de">CC0 1.0</a>; die Quelle wird ohne Pflicht genannt.'),
        ("Eigene Auswertungen: Zählungen, Zuordnungen, Politikfelder und Personenregister",
         f'<a href="https://creativecommons.org/licenses/by/4.0/deed.de">CC BY 4.0</a>, Namensnennung „{ATTRIBUTION_NAME}, Adrian Luca Veh“. '
         "Die Bedingungen der verwendeten Quelldaten gelten weiter."),
    )
    licence_rows = "".join(f"<tr><th scope=\"row\">{pulse_html.esc(data)}</th><td>{terms}</td></tr>" for data, terms in licence_layers)
    licence_method_item = (
        '<li id="lizenz"><strong>Lizenz und Weiterverwendung</strong><div class="licence-layers">'
        "<p>Die Daten dieser Website und jedes Downloads verbinden Quellen mit unterschiedlichen Bedingungen; jede Schicht behält ihre eigenen:</p>"
        f'<table><thead><tr><th scope="col">Daten</th><th scope="col">Bedingungen</th></tr></thead><tbody>{licence_rows}</tbody></table>'
        "<p>Die Daten sind aufbereitet und verändert: Protokolle und DIP-Datensätze sind in Tabellen zerlegt und Leerraum ist "
        "vereinheitlicht. Nach Nr. 5 der DIP-Nutzungsbedingungen dürfen DIP-Daten "
        "nicht in einem entstellenden Zusammenhang verwendet werden und nicht so, dass Mitglieder des Bundestages, des "
        "Bundesrates, der Bundesregierung oder andere herabgesetzt werden können; diese Bedingung der Quelle gilt für jede "
        "Weiterverwendung.</p>"
        f"""<p>Details: <code>LICENSE-DATA.md</code> liegt jedem Export bei{' und ist auf der Seite <a href="database.html">Daten</a> verlinkt' if database_href else ''}.</p>"""
        "</div></li>"
    )
    # Glossary of the DIP vorgangstyp labels shown in the Debattenprofil card on
    # puls.html; each label there links to its entry here by anchor.
    vorgangstyp_items = "".join(
        f'<li id="{pulse_html.vorgangstyp_anchor(kind)}">'
        f"<strong>{pulse_html.esc(kind)}</strong>"
        f"<span>{pulse_html.esc(entry['lang'])}</span></li>"
        for kind, entry in pulse_html.VORGANGSTYP_GLOSSARY.items()
    )
    parliamentary_items = "".join(
        f'<li id="parlament-{pulse_html.esc(entry["slug"])}">'
        f'<strong>{pulse_html.esc(term)}</strong><span>{pulse_html.esc(entry["lang"])} '
        f'<a href="{pulse_html.esc(pulse_html.source_url(entry["source_url"], "bundestag-dip"))}">'
        f'{pulse_html.esc(entry.get("source_label", "Erläuterung beim Deutschen Bundestag"))}</a></span></li>'
        for term, entry in pulse_html.PARLIAMENTARY_GLOSSARY.items()
    )
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Quellen</title>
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
    .shell {{ max-width:1120px; margin:0 auto; padding:28px 22px; }}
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
    h2 {{ margin:0 0 10px; font-size:21px; line-height:1.25; }}
    h3 {{ margin:0 0 8px; font-size:15px; }}
    p {{ margin:6px 0 0; color:var(--muted); line-height:1.55; }}
    .subtitle {{ max-width:760px; }}
    .latest {{
      display:grid;
      gap:4px;
      min-width:220px;
      padding:12px 14px;
      border:1px solid var(--line);
      border-radius:8px;
      background:white;
      font-size:13px;
    }}
    .latest span, .eyebrow {{
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .latest strong {{ font-size:18px; }}
    main {{ display:grid; gap:16px; margin-top:18px; }}
    .panel {{
      background:var(--panel);
      border:1px solid var(--line);
      border-radius:8px;
      padding:18px;
    }}
    .source-grid {{
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:14px;
    }}
    .source-card {{
      border:1px solid #e2e7ef;
      border-radius:8px;
      padding:14px;
      background:#fbfcfd;
    }}
    @media screen {{
    :root[data-theme="dark"] .source-card {{ background:var(--surface-2); border-color:var(--line); }}
    }}
    .source-card p {{ font-size:14px; }}
    .source-card a {{
      display:inline-flex;
      margin-top:10px;
      font-size:13px;
      font-weight:650;
    }}
    .method-list {{
      display:grid;
      gap:10px;
      margin:0;
      padding:0;
      list-style:none;
    }}
    .method-list li {{
      display:grid;
      grid-template-columns:190px minmax(0,1fr);
      gap:12px;
      padding-bottom:10px;
      border-bottom:1px solid #eef1f5;
      line-height:1.45;
    }}
    .method-list li:last-child {{ border-bottom:0; padding-bottom:0; }}
    /* The labels are long compound nouns, so their column is wide and they may
       hyphenate instead of running into the text beside them. */
    .method-list strong {{ color:#273142; hyphens:auto; overflow-wrap:anywhere; }}
    .method-list span, .method-list .licence-layers {{ color:var(--muted); }}
    .licence-layers p {{ margin:0 0 10px; }}
    .licence-layers table {{ width:100%; margin:0 0 10px; border-collapse:collapse; font-size:14px; }}
    .licence-layers th, .licence-layers td {{ padding:6px 8px 6px 0; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; overflow-wrap:anywhere; }}
    .licence-layers tbody th {{ font-weight:600; color:var(--ink); }}
    /* Glossary entries are link targets from the Debattenprofil on puls.html. */
    .method-list li {{ scroll-margin-top:16px; }}
    .method-list.glossary {{ margin-top:14px; }}
    .method-list li:target {{
      background:#eef4ff;
      border-radius:6px;
      padding:8px 8px 10px;
      margin:-8px -8px 0;
    }}
    .method-list li:target:last-child {{ padding-bottom:8px; }}
    table {{
      width:100%;
      border-collapse:collapse;
      font-size:14px;
    }}
    th, td {{
      padding:10px 8px;
      border-bottom:1px solid #eef1f5;
      text-align:left;
      vertical-align:top;
    }}
    th {{
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .source-actions {{
      display:flex;
      flex-wrap:wrap;
      gap:7px;
    }}
    .source-actions a {{
      display:inline-flex;
      min-height:25px;
      align-items:center;
      padding:3px 8px;
      border:1px solid var(--line);
      border-radius:6px;
      background:#fff;
      font-size:13px;
      font-weight:650;
    }}
    .note {{
      border-left:4px solid var(--teal);
      padding-left:12px;
    }}
    .muted {{ color:var(--muted); }}
    .status-list {{ list-style:none; margin:14px 0 0; padding:0; }}
    .status-row {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(260px,1fr); gap:18px; padding:13px 0; border-bottom:1px solid var(--line); }}
    .status-row:last-child {{ border-bottom:0; }}
    .status-row div {{ display:grid; gap:4px; }}
    .status-row span, .status-row small {{ color:var(--muted); line-height:1.45; }}
    .status-row b {{ width:max-content; padding:3px 7px; border-radius:4px; font-size:13px; }}
    .status-ready b, .status-domain_empty b {{ background:#e7f6f3; color:#0f5f59; }}
    .status-partial b {{ background:#fbf1d3; color:#765410; }}
    .status-unavailable b {{ background:#fbe8e8; color:#8a2424; }}
    .status-omitted b {{ background:#eef1f5; color:#4f5b6b; }}
    footer {{ padding-top:8px; color:var(--muted); font-size:12px; }}
    @media (max-width: 760px) {{
      .shell {{ padding:18px 14px; }}
      .page-header, .source-grid {{ grid-template-columns:1fr; }}
      h1 {{ font-size:29px; }}
      .method-list li {{ grid-template-columns:1fr; gap:3px; }}
      .status-row {{ grid-template-columns:1fr; }}
      table, thead, tbody, tr, th, td {{ display:block; }}
      thead {{ display:none; }}
      td {{ padding:8px 0; }}
      tr {{ display:grid; gap:2px; padding:10px 0; border-bottom:1px solid #eef1f5; }}
      tr td {{ border-bottom:0; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(active="sources")}
    <header class="page-header">
      <div>
        <h1>Quellen</h1>
        <p class="subtitle">open-parlament basiert auf offiziellen Parlamentsunterlagen. Diese Seite dokumentiert, welche Quellen genutzt werden, wie sie verarbeitet werden und was bewusst ausgeschlossen bleibt.</p>
      </div>
      <div class="latest">
        <span>Zuletzt erzeugt</span>
        <strong>{pulse_html.esc(newest.number if newest else '')}</strong>
        <em>{pulse_html.esc(newest.date if newest else '')}</em>
      </div>
    </header>
    <main>
      <section class="panel" id="datenstand">
        <h2>Datenstand dieser Veröffentlichung</h2>
        <p>Veröffentlicht: <time datetime="{pulse_html.esc(generated_at)}">{pulse_html.esc(generated_at)}</time>. Optionale Quellen werden getrennt ausgewiesen, damit fehlende Daten nicht mit einem echten Null-Ergebnis verwechselt werden.</p>
        <ul class="status-list">{''.join(status_rows)}</ul>
      </section>
      <section class="panel">
        <h2>Primärquellen</h2>
        <div class="source-grid">
          <article class="source-card">
            <span class="eyebrow">Maßgebliches Protokoll</span>
            <h3>Bundestag Plenarprotokoll XML</h3>
            <p>Tagesordnungspunkte, Redetext, Redner, Seitenangaben und die Drucksachen, die unter einem Tagesordnungspunkt verlinkt oder in seinen Überschriftszeilen gedruckt sind, werden aus dem offiziellen XML-Protokoll gelesen. Bei sieben der 13 Reden der 18. Wahlperiode, die das XML in zwei Teilen druckt, stammt die Seite aus DIP. Bei 859 Reden, für die das XML keine oder eine falsche Seite druckt, stammt sie aus der amtlichen PDF des Protokolls.</p>
            <a href="https://search.dip.bundestag.de/api/v1/plenarprotokoll">DIP Plenarprotokoll API</a>
          </article>
          <article class="source-card">
            <span class="eyebrow">Metadaten-Anreicherung</span>
            <h3>DIP-API-Datensätze</h3>
            <p>Vorgangspositionen, parlamentarische Aktivitäten, Dokumentmetadaten und verknüpfte Drucksachen kommen aus der Bundestag-DIP-API und werden dem passenden Tagesordnungspunkt zugeordnet.</p>
            <a href="https://search.dip.bundestag.de/api/v1">DIP-API-Basis</a>
          </article>
          <article class="source-card">
            <span class="eyebrow">Originaldokumente</span>
            <h3>Drucksachen und PDFs</h3>
            <p>Dokumentnummern werden aus den Links und den Überschriftszeilen des Protokolls gelesen und mit DIP-Positionen abgeglichen. PDF-Links erscheinen, wenn der offizielle Datensatz sie enthält.</p>
            <a href="https://dip.bundestag.de">DIP-Dokumentensuche</a>
          </article>
          <article class="source-card">
            <span class="eyebrow">Namentliche Abstimmungen</span>
            <h3>Namentliche Abstimmungen</h3>
            <p>Abstimmungssummen, Fraktionssummen und einzelne Stimmen kommen von den Bundestag-Seiten zu namentlichen Abstimmungen und werden der Sitzung über das Datum zugeordnet. Wie eine Abstimmung ihren Tagesordnungspunkt findet, steht unten unter „Abstimmungspanels“. Führt eine Seite ein Mitglied unter einem Zusammenschluss, dem es laut den geladenen MdB-Stammdaten an diesem Tag nicht angehörte, zählt seine Stimme für den Zusammenschluss aus den Stammdaten; das Dossier nennt jede solche Abstimmung.</p>
            <a href="https://www.bundestag.de/parlament/plenum/abstimmung">Bundestag namentliche Abstimmungen</a>
          </article>
          <article class="source-card">
            <span class="eyebrow">Abgeordnetenprofile</span>
            <h3>abgeordnetenwatch.de</h3>
            <p>Rednerinnen und Redner werden mit ihrem Profil auf abgeordnetenwatch.de verknüpft — primär über die Bundestags-Redner-ID (ext_id_bundestagsverwaltung), ersatzweise über Name und Fraktion. Die offenen Daten stehen unter CC0.</p>
            <a href="https://www.abgeordnetenwatch.de/api">abgeordnetenwatch.de API</a>
          </article>
        </div>
      </section>
      <section class="panel">
        <h2>Wie die Seite sie nutzt</h2>
        <ul class="method-list">
          <li><strong>Tagesordnungspunkte</strong><span>Aus der Tagesordnungspunkt-Struktur des Plenarprotokoll-XML gelesen. Wo die XML eine Debatte unter einem anderen Tagesordnungspunkt führt, gelten der Aufruf der Sitzungsleitung und das Inhaltsverzeichnis des Protokolls; jede dieser Stellen ist einzeln geprüft. Die parlamentarische Gliederung bildet die Themen-Grenze.</span></li>
          <li><strong>Nur Sitzungen mit Dossier</strong><span>{pulse_html.esc(coverage_method_text(coverage))}</span></li>
          <li><strong>Was als Rede zählt</strong><span>Eine Rede ist ein Redebeitrag zu einem Tagesordnungspunkt. Kurzinterventionen, Erwiderungen, mündliche Erklärungen nach §§ 30 bis 32 der Geschäftsordnung sowie die Fragen und Antworten der Befragung der Bundesregierung und der Fragestunde zählen nicht als Reden, sondern als eigene Beiträge (Tabelle „contributions“ der Daten); die Eingangsberichte einer Befragung sind Reden. Ansprachen des Präsidiums oder von Gästen, etwa bei Gedenkstunden oder zur Eröffnung einer Wahlperiode, sind keine Reden und zählen für keine Fraktion. Sitzungsleitung zählt nie, auch wenn das Protokoll sie als eigene Rede druckt; ebenso wenig der Wahlvorschlag einer Fraktion, die Annahme einer Wahl, die Antwort auf einen Eid und eine Wortmeldung, die nur einen Antrag zur Geschäftsordnung stellt. Für Zeichenzahlen zählt nur der Text der Rede.</span></li>
          <li><strong>Meiste Reden</strong><span>Tagesordnungspunkte nach Anzahl der extrahierten Reden sortiert. Die Balken zeigen Redeanteil und Textanteil an der gesamten Sitzung. Beiträge, die keine Reden sind, gehen nicht ein.</span></li>
          <li><strong>Redner und Fraktionen</strong><span>Aus den Redner-Knoten im XML-Protokoll gelesen. Regierungsrollen werden angezeigt, wenn das XML eine Rolle statt einer Fraktion liefert.</span></li>
          <li><strong>Abgeordnetenprofile</strong><span>Jeder Name verlinkt das passende Profil auf abgeordnetenwatch.de. Zugeordnet wird über die Bundestags-Redner-ID, ersatzweise über Name und Fraktion; nur eindeutige Treffer werden verlinkt, mehrdeutige bleiben ohne Link.</span></li>
          <li><strong>Verknüpfte Dokumente</strong><span>Kombiniert Drucksachen, die im Protokoll unter einem Tagesordnungspunkt verlinkt oder in seinen Überschriftszeilen gedruckt sind, mit zugehörigen DIP-Vorgangspositionen der Sitzung.</span></li>
          <li><strong>Abstimmungspanels</strong><span>Werden angezeigt, wenn eine namentliche Abstimmung derselben Sitzung dem Tagesordnungspunkt zugeordnet ist: meist über eine gemeinsame Drucksachennummer, sonst über den Einzelplan, den sie nennt, über ihren Titel oder den Aufruf der Sitzungsleitung.</span></li>
          <li id="ki-zusammenfassungen"><strong>KI-Zusammenfassungen</strong><span>Sie sind als „KI-generiert · nicht redaktionell geprüft“ markiert und verlinken drei bis fünf technisch geprüfte Belegstellen. Diese Linkprüfung beweist weder sachliche Richtigkeit noch Ausgewogenheit oder Vollständigkeit.</span></li>
          {database_method_item}
          {licence_method_item}
        </ul>
      </section>
      <section class="panel" id="{pulse_html.VORGANGSTYP_GLOSSARY_ANCHOR}">
        <h2>Vorgangstypen im Debattenprofil</h2>
        <p>Jede Vorgangsposition einer Sitzung gehört zu einem Vorgang im DIP, und jeder Vorgang hat dort einen Typ. Das Debattenprofil auf der Puls-Seite zählt je Kalenderwoche jeden Tagesordnungspunkt einmal pro vorkommendem Vorgangstyp: Wiederholte Vorgangspositionen desselben Typs zählen einmal, mehrere verschiedene Typen desselben Tagesordnungspunkts jeweils einmal. Die Bezeichnungen folgen der DIP-Klassifikation; die Erläuterungen fassen zusammen, was jeweils dahintersteht.</p>
        <ul class="method-list glossary">
          {vorgangstyp_items}
        </ul>
        <p>Wer welche Vorlagen einbringen kann und wie sie beraten werden: <a href="bundestag.html#vorlagen">So arbeitet der Bundestag</a>.</p>
      </section>
      <section class="panel" id="parlamentarische-begriffe">
        <h2>Parlamentarische Begriffe</h2>
        <p>Kurze Erläuterungen zu Dokumenten, Beratungen und Beteiligten. Die Links führen zu den offiziellen Quellen des Deutschen Bundestages.</p>
        <ul class="method-list glossary">{parliamentary_items}</ul>
        <p>Wie der Bundestag Vorlagen berät und abstimmt, mit den Artikeln des Grundgesetzes und den Paragrafen der Geschäftsordnung: <a href="bundestag.html">So arbeitet der Bundestag</a>.</p>
      </section>
      <section class="panel note">
        <h2>Was nicht genutzt wird</h2>
        <p>Für den aktuellen Prototyp werden keine Nachrichtenartikel, Umfrage-Aggregatoren, Wahlkampfmaterialien, Social-Media-Posts oder redaktionellen Kommentare als Quellen genutzt. Die aktuellen Seiten zeigen extrahierte Datensätze und mechanische Kennzahlen; sie treffen keine unbelegten Haltungs-Aussagen.</p>
      </section>
    </main>
    <footer>
      Quellenlinks verweisen auf öffentliche Bundestags- und DIP-Datensätze. Verfügbarkeit und genaue Inhalte werden von diesen offiziellen Diensten bestimmt. <a href="overview.html">Sitzungen</a> · <a href="bills/index.html">Gesetzesvorhaben</a> · <a href="abgeordnete/index.html">Abgeordnete</a> {pulse_html.render_legal_links(depth=0)}
    </footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
    """
