"""database.html, "Daten": downloads, Datenstand, recipes and schema, all from
the manifest of a data release."""
from __future__ import annotations

import urllib.request
from typing import Any

import build_revision
import data_manifest
import data_recipes
import publication_state
import render_html as pulse_html
from derive import V1_FIRST_WAHLPERIODE
from features import Selection, publication_selection
from sitting_coverage import EXCLUSION_REASONS

from ..common import bill_slug, slugify_document_number


# Human-readable one-liners for every table in the SQLite store. Used only by the
# Daten page (database.html) to caption each schema row; a table that is missing
# here falls back to a generic sentence in render_daten_schema().
DATABASE_TABLE_DESCRIPTIONS = {
    "schema_migrations": "Interne Versionsmarke des SQLite-Schemas.",
    "parties": "Zusammenschlüsse (Fraktionen und Gruppen, etwa CDU/CSU oder Gruppe BSW) und fraktionslos für Abgeordnete ohne Zusammenschluss.",
    "mps": "Personen, die in Reden, DIP-Personendaten oder namentlichen Abstimmungen auftauchen.",
    "mdb_zugehoerigkeiten": "Zugehörigkeit jedes MdB je Wahlperiode und Zeitraum: welcher Zusammenschluss oder fraktionslos, aus den MdB-Stammdaten des Bundestages.",
    "mdb_angaben": "Geburtsjahr, Geschlecht und Beruf jedes MdB mit einem Mandat seit der 18. Wahlperiode, aus den MdB-Stammdaten des Bundestages.",
    "mdb_mandate": "Wie jedes MdB in jeder Wahlperiode gewählt wurde: direkt oder über die Landesliste, mit Wahlkreis und Land, aus den MdB-Stammdaten des Bundestages.",
    "mdb_stammdaten_stand": "Stand und sha256 der MdB-Stammdaten-Datei, aus der mdb_zugehoerigkeiten, party_seats, mdb_angaben und mdb_mandate gebildet und Stimmen in vote_members und vote_fractions umgebucht sind; leer ohne geladene Datei.",
    "party_seats": "Sitzzahl je Zusammenschluss (und fraktionslos), Wahlperiode und Zeitraum, gezählt aus mdb_zugehoerigkeiten.",
    "sittings": "Alle Plenarprotokolle, die DIP führt, mit und ohne Dossier, von der 1. Wahlperiode an: Nummer, Datum, Titel und PDF-Link. Leer, wenn der Build die Liste nicht ganz abgerufen hat.",
    "sitting_catalog_stand": "Zeitpunkt, zu dem die Liste in sittings bei DIP abgerufen wurde; ohne Zeile, wenn der Build die Liste nicht ganz abgerufen hat.",
    "protocol_acquisition": "Je Sitzung mit Dossier und Bestandteil (Abstimmungen, Reden, Sitzungszeiten, Profile): wie der Abruf endete und was noch fehlt.",
    "protocol_warnings": "Hinweise der Auswertung zu einer Sitzung, wie das Dossier sie zeigt: was sich nicht zuordnen ließ, was von DIP abweicht und wenn DIP mehr als eine Seite Aktivitäten lieferte.",
    "coverage_exclusions": "Sitzungen, die ganz ausgeschlossen sind, mit Grund.",
    "protocols": "Plenarprotokolle mit Dokumentnummer, Datum und offiziellen XML/PDF-Links.",
    "agenda_items": "Tagesordnungspunkte je Protokoll; ein unterbrochener und wieder aufgerufener hat eine Zeile je Abschnitt. Sie bilden die Themen-Grenze der aktuellen Pulse-Ansicht.",
    "agenda_item_heading_paragraphs": "Die Überschriftenabsätze der Tagesordnungspunkte, wie das Protokoll sie druckt, mit Unterpunkten, Drucksachenzeilen und Überweisungsvorschlägen.",
    "proceedings": "DIP-Vorgänge, die mit Tagesordnungspunkten oder namentlichen Abstimmungen verbunden werden, auch ohne Tagesordnungspunkt jede Gesetzgebung, jeder Antrag und jeder Entschließungsantrag, zu denen DIP in einer erfassten Sitzung eine Position führt, und jeder andere Vorgang, zu dem DIP dort einen Beschluss oder eine Überweisung verzeichnet; abstract ist die DIP-Zusammenfassung als Klartext (HTML entfernt, Leerraum normalisiert); status ist der Beratungsstand laut DIP am Tag status_as_of, leer heißt unbekannt.",
    "proceeding_promulgations": "Verkündungen eines Gesetzes, einer Rechtsverordnung oder einer Geschäftsordnung laut DIP, mit Ausfertigung, Verkündung und Fundstelle; auch spätere Bekanntmachungen und Berichtigungen.",
    "proceeding_documents": "Drucksachen eines Vorgangs, die eigene Vorlage und weitere: der Weg von einer Drucksachennummer zum Vorgang. Bei jungen Sitzungen können sie fehlen.",
    "proceeding_effective_dates": "Tage, an denen ein Gesetz oder Teile davon laut DIP in Kraft treten.",
    "proceeding_positions": "DIP-Vorgangspositionen mit Dokument- und Seitenangaben aus der offiziellen API. Unter welchen Tagesordnungspunkten eine Position beraten wurde, steht in agenda_item_positions; zu Gesetzesvorhaben (proceeding_type Gesetzgebung) stehen hier auch Positionen ohne zugeordneten Tagesordnungspunkt, ebenso zu Anträgen und Entschließungsanträgen und überall, wo DIP einen Beschluss oder eine Überweisung verzeichnet.",
    "position_decisions": "Was der Bundestag laut DIP zu einer Vorgangsposition beschloss, im Wortlaut von DIP, mit Drucksachen und Seite; nicht nur namentliche Abstimmungen. Wer wie stimmte, nennt DIP nicht; wie ein Vorgang ausging, sagt proceedings.status.",
    "position_referrals": "Ausschüsse, an die eine Vorgangsposition laut DIP überwiesen wurde, mit Federführung.",
    "agenda_item_positions": "Verknüpfung zwischen Tagesordnungspunkten und DIP-Vorgangspositionen, mit dem Rang der Position unter denen des Tagesordnungspunkts. DIP nennt den Tagesordnungspunkt nicht; dieses Projekt ordnet ihn über die Protokollseiten und den Titel oder eine Drucksache zu, bei der Beratung eines Gesetzes, Antrags, Entschließungsantrags oder Berichts auch über die Reden, die DIP dazu nennt, bei einer Haushaltsdebatte über den Einzelplan, den DIP zur Position vermerkt, und bei einer Beratung, die so keinen Punkt erhält, über die eigene Drucksache des Vorgangs, wenn nur ein Punkt sie druckt. Eine Position kann unter mehreren Tagesordnungspunkten stehen, etwa die des Haushaltsgesetzes unter mehreren Einzelplänen.",
    "documents": "Drucksachen und andere Dokumente, die aus XML, DIP oder Abstimmungen referenziert werden; forderung ist bei Anträgen, die eine namentliche Abstimmung ohne DIP-Zusammenfassung betreffen, der wörtliche Forderungsteil aus dem DIP-Volltext der Drucksache (nur Layout bereinigt), forderung_state sagt, ob er gefunden wurde (extracted), ob er fehlt oder zurückgehalten ist, weil er vom amtlichen PDF abweicht oder noch nicht mit ihm verglichen ist (no_passage), oder ob der Text nicht abgerufen ist (not_fetched), forderung_version ist die Version der Extraktionsregel.",
    "agenda_item_documents": "Verknüpfung zwischen Tagesordnungspunkten und Dokumenten, inklusive Quelle xml/api.",
    "speeches": "Extrahierte Reden mit Redner, Seite, Textumfang (nur die Worte des Redners), Snippet, optionalem Volltext und der Sprechrolle (bundesregierung, bundesrat, weitere). Nur Reden: Kurzinterventionen, Erwiderungen, mündliche Erklärungen sowie Fragen und Antworten stehen in contributions.",
    "speech_rule_inputs": "Tatsächlich persistierte Zählregel je Plenarprotokoll und Prüfsumme der angewendeten Einträge der geprüften Liste; fehlende oder alte Version oder eine geänderte Liste verlangt einen expliziten XML-Replay.",
    "withheld_units": "Zurückgehaltene Einheiten (ADR 0005), meist Reden, auch Beiträge: Einheiten, die der Parser wegen eines Beitrags eines anderen Redners nicht eindeutig lesen kann, oder Einheiten auf der geprüften Liste, je mit Grund, was die Einheit wäre (would_be: Rede, Beitrag, Rede zu Protokoll, Verfahren, ungeprüft oder Rest einer anderen Rede), Redner wie gedruckt, Seite, eigenen Worten und Wortzahl; eine auf Verlangen entfernte Einheit (Grund erased, ADR 0007), Rede oder Beitrag, ohne Wortlaut. Sie stehen in keiner Zählung; die Redner-ID oder, ist der Text entfernt, die DIP-Personenkennung bindet sie an Personen (ADR 0005).",
    "withheld_contributions": "Beiträge, deren Text auf ein Lösch- oder Widerspruchsverlangen nach DSGVO entfernt ist (ADR 0007), je mit Art, Parserschlüssel, Redner wie gedruckt, Seite und Zahlen, ohne Wortlaut. Sie stehen in keiner Zählung und nie in contributions.",
    "unprinted_contributions": "Was DIP im Teil einer Sitzung nennt, den ihre abgebrochene Protokolldatei nicht druckt (protocols.xml_cut = 1): Reden nach der letzten gedruckten Rede und zu Protokoll gegebene Reden, die keiner gespeicherten entsprechen, je mit Redner wie DIP ihn nennt, Seite und DIP-Kennungen. Ohne Wortlaut und in keiner Zählung: Sie sind keine Reden des Datensatzes.",
    "withheld_turns": "Reden und Beiträge anderer Redner innerhalb einer zurückgehaltenen Einheit (meist eine Rede, auch ein Beitrag), in Markerreihenfolge, mit Redner wie gedruckt, Wortzahl und Wortlaut (in einer auf Verlangen entfernten Einheit ohne Wortlaut); getrennt von den eigenen Worten des Redners in withheld_units.",
    "contributions": "Beiträge, die keine Rede sind: Zwischenfrage, schriftlicher Beitrag (zu_protokoll), Kurzintervention, Erwiderung, mündliche Erklärung (erklaerung), Frage und Antwort der Befragung der Bundesregierung und der Fragestunde, Ansprache (ansprache) des Präsidiums oder eines Gastes, je mit kind, Redner, Textumfang und Volltext. Ohne Seitenangabe bei Fragestunde-Beiträgen; Ein vorgelesener Fragesteller erhält mp_id nur bei eindeutiger Quellevidenz.",
    "votes": "Namentliche Abstimmungen mit Summen, Bundestag-Detailseite und optionalem debate_url zum zugeordneten Bundestagsbericht (aus der Debatte-Zuordnung auf bundestag.de ermittelt); context_state sagt, ob ihr DIP-Vorgang ermittelt wurde (resolved), keiner zu ermitteln ist (none) oder die Angaben nicht abgerufen wurden (not_fetched: ein ermittelter Vorgang oder eine dafür gebrauchte Drucksache fehlt im Cache; bekannte Zeilen stehen trotzdem in vote_proceedings); passage_state sagt, ob für einen Vorgang ohne DIP-Zusammenfassung der Forderungsteil eines Antrags zitiert wird (extracted, siehe vote_passages), der Antrag keinen hat oder sein Zitat zurückgehalten ist, weil es vom amtlichen PDF abweicht oder noch nicht mit ihm verglichen ist (no_passage), sein Text nicht abgerufen ist (not_fetched) oder kein Zitat infrage kommt (not_applicable).",
    "agenda_item_votes": "Zuordnung von namentlichen Abstimmungen zu Tagesordnungspunkten, mit dem Grund jeder Verknüpfung (basis).",
    "vote_link_reviews": "Geprüfte Verknüpfungen von Abstimmungen und Tagesordnungspunkten, die ein Einzelfalleintrag entfernt oder als unsicher markiert.",
    "vote_documents": "Drucksachen, die bei namentlichen Abstimmungen referenziert wurden.",
    "vote_passages": "Antrag- und Entschließungsantrag-Drucksachen, die für eine namentliche Abstimmung als Zitatquelle geprüft wurden, mit dem DIP-Vorgang ohne Zusammenfassung, für den sie stehen, und Rang; zitiert wird nur ein Dokument mit documents.forderung_state extracted.",
    "vote_proceedings": "DIP-Vorgänge, um die es bei einer namentlichen Abstimmung geht, mit Rang: der Vorgang, unter dem DIP zu einer Drucksache den Beschluss mit dem Ergebnis dieser Abstimmung führt; eine Abstimmung über einen Entschließungsantrag steht damit bei dessen eigenem Vorgang, nicht beim Gesetz. Nur wo sich kein solcher Beschluss zuordnen lässt, abgeleitet aus ihren Drucksachen, die genau einen Vorgang nennen, sonst aus denen, die zwei nennen, eingeschränkt auf die Vorgänge ihres Tagesordnungspunkts, wo sie sich überschneiden. Keine Zeile oder unvollständig: siehe votes.context_state (not_fetched: ein Vorgang oder eine dafür gebrauchte Drucksache fehlt im Cache; bekannte Zeilen stehen trotzdem hier).",
    "agenda_item_politikfelder": "Politikfelder (1 bis 3 von 13, sonst untagged) je Tagesordnungspunkt, abgeleitet aus dem DIP-Sachgebiet der Vorgänge des Tagesordnungspunkts (siehe proceedings.sachgebiet), bei Bedarf über seine Drucksachen oder seinen Haushalts-Einzelplan (bei einem Punkt, der mit einem Einzelplan beginnt, zuerst über diesen); Rang und Herkunft stehen in der Zeile.",
    "vote_politikfelder": "Politikfelder (1 bis 3 von 13, sonst untagged) je namentlicher Abstimmung, abgeleitet aus dem DIP-Sachgebiet des Vorgangs, unter dem DIP ihren Beschluss führt, sonst ihrer Drucksachen oder ihrer Tagesordnungspunkte; Rang und Herkunft stehen in der Zeile.",
    "vote_fractions": "Summen je Zusammenschluss und namentlicher Abstimmung; leading_vote ist das Mehrheitsvotum, leer bei Gleichstand oder wenn niemand abgestimmt hat.",
    "vote_members": "Einzelne Stimmen von Abgeordneten je namentlicher Abstimmung.",
    "persons": "Dauerhafte Personenkennungen und Reihenfolge ihrer Vergabe.",
    "person_aliases": "Historische Personenkennungen und die Kennung, auf die sie verweisen; ein Ziel kann selbst wieder zurückgezogen sein.",
    "person_records": "Quellenidentitäten mit dauerhafter Personenzuordnung und Abgleichbelegen.",
    "person_bindings": "Dauerhafte Zuordnung einzelner Reden, Beiträge, MdB-Einträge und Abstimmungsmitglieder.",
    "mp_canonical": "Bildet jede mps-Zeile auf die konsolidierte Person ab. Nur in der Verteilkopie.",
    "regierungsfraktionen": "Regierungsfraktionen je Wahlperiode und Zeitraum, von Hand gepflegt, mit Quelle. Nur in der Verteilkopie.",
    "sitting_coverage": "Gespeicherte und zurückgehaltene Wörter der Reden je Sitzung, dazu eine Zeile ohne Zahlen je ausgeschlossener Sitzung. Nur in der Verteilkopie.",
    "person_overview": "Eine Zeile je Person mit Rede, Beitrag, Stimme oder Mandat: Name, letzter Zusammenschluss, Wahlperioden mit Mandat und Zahlen. Der einfachste Einstieg; person_id verbindet sie mit den anderen Tabellen. Nur in der Verteilkopie.",
    "speech_overview": "Eine Zeile je Rede mit Tag, Sitzung, Tagesordnungspunkt, Name, Zusammenschluss und Umfang, ohne den Wortlaut; er steht unter derselben Kennung in speeches. Nur in der Verteilkopie.",
    "vote_member_overview": "Eine Zeile je Person und namentlicher Abstimmung mit Tag, Titel, Name, Zusammenschluss, Stimme und Abweichung. Nur in der Verteilkopie.",
    "proceeding_overview": "Eine Zeile je Antrag, Entschließungsantrag und Gesetzesvorhaben: Beratungsstand, wer es eingebracht hat, eigene Drucksachen, letzte Beschlüsse und namentliche Abstimmungen. Nur in der Verteilkopie.",
    "term_patterns": "Die Wörterlisten der Begriffe: je Thema die Muster, die zählen, und die Ausnahmen. Nur in der Verteilkopie.",
    "term_mentions": "Wie oft jede Rede ein Wort eines Themas enthält, eine Zeile je Rede, Thema und Wortform. Nur in der Verteilkopie.",
    "speech_words": "Die Zahl der Wörter jeder Rede, der Nenner für Anteile an term_mentions. Nur in der Verteilkopie.",
    "datenstand": "Herkunft dieser Verteilkopie: Tag, Exportformat, Lizenz, Schema- und Quell-Prüfsumme. Nur in der Verteilkopie.",
}


def resolve_entity_link(
    link_kind: str | None,
    value: Any,
    *,
    mp_lookup: dict[str, str],
    document_numbers: set[str],
    bill_slugs: set[str],
) -> str | None:
    """Resolve an entity key into an href, or None when the target page does not
    exist in this build (the caller still renders the row, just as plain text).

    Used by the recipe tables, which cite three entity kinds ("mp",
    "document", "proceeding").
    """
    if value is None or link_kind is None:
        return None
    if link_kind == "mp":
        cid = mp_lookup.get(str(value))
        return f"abgeordnete/{cid}.html" if cid is not None else None
    if link_kind == "document":
        document_number = str(value)
        if document_number in document_numbers:
            return f"protocols/plenarprotokoll-{slugify_document_number(document_number)}.html"
        return None
    if link_kind == "proceeding":
        slug = bill_slug(value)
        return f"bills/{slug}.html" if slug in bill_slugs else None
    return None


def _truncate(text: str, limit: int) -> tuple[str, str | None]:
    if len(text) <= limit:
        return text, None
    return text[: limit - 1].rstrip() + "…", text


# The manifest was written by export_distribution_data or passed
# validate_manifest: its files list the sqlite first, exactly one codebook and one licence file.
# Without data_base_url there is no release to download from, and the panel says so.
def render_daten_downloads(manifest: dict[str, Any], *, data_base_url: str | None) -> str:
    if data_base_url is None:
        licence = manifest.get("license")
        tables = sum(file["kind"] == "table_csv" for file in manifest["files"])
        return f"""
      <div class="download-panel">
        <span class="eyebrow">Rohdaten</span>
        <p>Die Dateien zum Herunterladen erscheinen mit der ersten Datenveröffentlichung: eine SQLite-Datei, {pulse_html.format_count(tables, "CSV-Tabelle", "CSV-Tabellen")} und das Datenwörterbuch.</p>
        <p class="licence-line">{f"{pulse_html.esc(licence)} &middot; " if licence else ""}<a href="sources.html#lizenz">Lizenzschichten</a></p>
      </div>
    """
    sqlite_file = manifest["files"][0]
    href = data_manifest.release_file_href(data_base_url, sqlite_file["name"])
    csv_files = [file for file in manifest["files"] if file["kind"] == "table_csv"]
    (codebook,) = [file for file in manifest["files"] if file["kind"] == "codebook"]
    (license_file,) = [file for file in manifest["files"] if file["kind"] == "license"]
    guide_links = " &middot; ".join(
        f'<a href="{pulse_html.esc(data_manifest.release_file_href(data_base_url, name))}">{label}</a>'
        for (name, _, _), label in zip(data_manifest.GUIDE_FILES, ("Erste Schritte (deutsch)", "First steps (English)"))
    )
    codebook_link = (
        f'<p>{guide_links}</p>'
        f'<p><a href="{pulse_html.esc(data_manifest.release_file_href(data_base_url, codebook["name"]))}">Datenwörterbuch (DATA.md)</a>'
        f' &middot; <a href="{pulse_html.esc(data_manifest.release_file_href(data_base_url, license_file["name"]))}">Datenlizenz ({pulse_html.esc(license_file["name"])})</a></p>'
    )
    csv_rows = "".join(
        f"""
        <li class="file">
          <a href="{pulse_html.esc(data_manifest.release_file_href(data_base_url, file['name']))}">{pulse_html.esc(file['name'])}</a>
          <span>{pulse_html.esc(data_manifest.format_size_de(file['bytes']))}</span>
        </li>
        """
        for file in csv_files
    )
    license_text = manifest.get("license") or ""
    # The string names the file ("Details in LICENSE-DATA.md"); that mention
    # becomes the link to the release's copy. A manifest without a licence
    # (an older remote one) keeps the pointer to the sources page alone.
    if license_text:
        name = pulse_html.esc(license_file["name"])
        link = f'<a href="{pulse_html.esc(data_manifest.release_file_href(data_base_url, license_file["name"]))}">{name}</a>'
        escaped = pulse_html.esc(license_text)
        license_line = (escaped.replace(name, link, 1) if name in escaped else f"{escaped} ({link})") + (
            ' &middot; <a href="sources.html#lizenz">Lizenzschichten</a>'
        )
    else:
        license_line = '<a href="sources.html#lizenz">Lizenzhinweis: siehe Quellen und Methode</a>'
    return f"""
      <div class="download-panel">
        <span class="eyebrow">Rohdaten &middot; Release {pulse_html.esc(manifest['tag'])}</span>
        <a class="button primary" href="{pulse_html.esc(href)}">SQLite herunterladen ({pulse_html.esc(data_manifest.format_size_de(sqlite_file['bytes']))})</a>
        <p class="file-meta">{pulse_html.esc(sqlite_file['name'])} &middot; {pulse_html.esc(data_manifest.format_size_de(sqlite_file['bytes']))} gepackt / {pulse_html.esc(data_manifest.format_size_de(sqlite_file['unpacked_bytes']))} entpackt</p>
        <p class="sha-label">sha256</p>
        <code class="sha">{pulse_html.esc(sqlite_file['sha256'])}</code>
        {codebook_link}
        <details>
          <summary>CSV-Tabellen ({len(csv_files)})</summary>
          <ul class="file-list">{csv_rows}</ul>
        </details>
        <p class="transformation-note">{pulse_html.esc(manifest.get('transformation') or '')}</p>
        <p class="licence-line">{license_line}</p>
      </div>
    """


def render_daten_datenstand(manifest: dict[str, Any]) -> str:
    display, iso = data_manifest.format_datenstand_timestamp(manifest["generated_at"])
    protocols = manifest["protocols"]
    range_text = "&ndash;"
    if protocols.get("first") and protocols.get("last"):
        range_text = (
            f"{pulse_html.esc(protocols['first'])} bis {pulse_html.esc(protocols['last'])} &middot; "
            f"{pulse_html.esc(protocols.get('from') or '?')} bis {pulse_html.esc(protocols.get('to') or '?')}"
        )
    votes = manifest["votes"]
    coverage = manifest["coverage"]
    coverage_line = (
        f"{pulse_html.format_int(coverage['dossier_count'])} von {pulse_html.format_int(coverage['catalog_count'])} "
        "Protokollen im Katalog als Dossier erfasst"
    ) if coverage["catalog_count"] is not None else (
        f"{pulse_html.format_int(coverage['dossier_count'])} als Dossier erfasst. "
        "Wie viele Protokolle DIP führt, ist für diesen Stand nicht bekannt"
    )
    excluded = coverage.get("excluded") or []
    if excluded:
        coverage_line += (
            f" &middot; {pulse_html.format_int(len(excluded))} nicht erfasst (ausgeschlossen): "
            + pulse_html.esc("; ".join(
                f"{row['document_number']} ({EXCLUSION_REASONS.get(row['reason'], row['reason'])}: {row['reason_detail']})"
                for row in excluded))
        )
    withheld_rows = (coverage.get("withheld") or {}).get("by_year") or []
    held = sum(row["reden_withheld"] for row in withheld_rows)
    if held:
        held_words = sum(row["words_withheld"] for row in withheld_rows)
        stored_words = sum(row["words_stored"] for row in withheld_rows)
        share = data_manifest.share_percent(held_words, stored_words) or 0
        coverage_line += (
            f" &middot; {pulse_html.format_int(held)} {'Rede' if held == 1 else 'Reden'} zurückgehalten ({pulse_html.format_int(held_words)} Wörter, "
            f"{share * 100:.2f} % der Redewörter; nicht mitgezählt, Text in withheld_units und withheld_turns, soweit nicht auf Verlangen entfernt)"
        )
    cut_sittings = (coverage.get("cut_protocols") or {}).get("by_sitting") or []
    if cut_sittings:
        # A sitting DIP has not indexed has no count (reden None): the sums leave
        # it out and become floors, as does a cut that leaves DIP Reden unplaced.
        indexed = [row for row in cut_sittings if row["unplaced_reden"] is not None]
        unindexed = len(cut_sittings) - len(indexed)
        head = pulse_html.format_count(len(cut_sittings), "Protokolldatei endet", "Protokolldateien enden")
        if not indexed:
            detail = "was fehlt, hat DIP noch nicht erfasst"
        else:
            reden = pulse_html.format_count(sum(row["reden"] for row in indexed), "Rede", "Reden")
            written = pulse_html.format_count(sum(row["zu_protokoll"] for row in indexed), "zu Protokoll gegebene Rede",
                                              "zu Protokoll gegebene Reden")
            reden_floor = "mindestens " if unindexed or any(row["unplaced_reden"] for row in indexed) else ""
            written_floor = "mindestens " if unindexed else ""
            detail = f"laut DIP {reden_floor}{reden} und {written_floor}{written} nicht gedruckt"
            if unindexed:
                detail += f", {pulse_html.format_count(unindexed, 'Sitzung', 'Sitzungen')} von DIP noch nicht erfasst"
        coverage_line += (
            f" &middot; {pulse_html.esc(head)} vorzeitig ({pulse_html.esc(detail)}; nicht mitgezählt, Liste in "
            "unprinted_contributions)"
        )
    scope_exceptions = ", bis auf die ausgeschlossenen Sitzungen (unten)" if excluded else ""
    bausteine_line = " &middot; ".join(
        f"{pulse_html.esc(data_manifest.BAUSTEINE_LABELS[key])}: {pulse_html.esc(value)}" for key, value in coverage["bausteine"].items()
    )
    provenance_bits = [f"Exportformat {manifest['export_format']}"]
    if manifest.get("commit"):
        provenance_bits.append(f"Commit {manifest['commit']}")
        if not build_revision.is_release_revision(manifest["commit"]):
            provenance_bits.append(data_manifest.REVISION_SUFFIX_NOTE.replace("`", ""))
    provenance_line = " &middot; ".join(pulse_html.esc(bit) for bit in provenance_bits)
    source = manifest.get("stammdaten")
    if source:
        stammdaten_line = (f"Sitzzahlen: MdB-Stammdaten des Bundestages, Stand {data_recipes.stammdaten_stand_day(source)} &middot; sha256 "
                           f"<code>{pulse_html.esc(source['sha256'])}</code> &middot; auch Grundlage der berichtigten Zuordnung namentlicher Abstimmungen")
    else:
        stammdaten_line = "Sitzzahlen: keine (MdB-Stammdaten nicht geladen); jede Stimme zählt, wo die Abstimmungsseite das Mitglied führt"
    return f"""
    <section class="summary-band">
      <div><span class="eyebrow">Datenstand</span><strong><time datetime="{pulse_html.esc(iso)}">{pulse_html.esc(display)}</time></strong></div>
      <div><span class="eyebrow">Plenarprotokolle</span><strong>{pulse_html.format_int(protocols['count'])}</strong><p class="tile-sub">{range_text}</p></div>
      <div><span class="eyebrow">Zeilen</span><strong>{pulse_html.format_int(manifest['total_rows'])}</strong><p class="tile-sub">{pulse_html.format_int(len(manifest['tables']))} Tabellen &middot; {pulse_html.format_int(manifest['relationships'])} Beziehungen</p></div>
      <div><span class="eyebrow">Namentliche Abstimmungen</span><strong>{pulse_html.format_int(votes['count'])}</strong><p class="tile-sub">{pulse_html.format_int(votes['members'])} Einzelstimmen</p></div>
    </section>
    <p class="scope-line">Umfang (v1): jede Sitzung ab der {V1_FIRST_WAHLPERIODE}. Wahlperiode, f&uuml;r die der DIP-Katalog ein XML-Protokoll f&uuml;hrt{scope_exceptions}. Fr&uuml;here Wahlperioden haben kein strukturiertes XML.</p>
    <p class="stammdaten-line">{stammdaten_line}</p>
    <p class="coverage-line">{coverage_line}</p>
    <p class="bausteine-line">{bausteine_line}</p>
    <p class="provenance-line">{provenance_line}</p>
    """


def render_daten_recipes(
    manifest: dict[str, Any],
    *,
    mp_lookup: dict[str, str],
    document_numbers: set[str],
    bill_slugs: set[str],
    data_base_url: str | None = None,
) -> str:
    blocks = []
    for recipe_row in manifest["recipes"]:
        # validate_manifest (an override) or the export itself (this build's
        # manifest) guarantees every id is a local recipe with the same SQL.
        recipe = data_recipes.RECIPES_BY_ID[recipe_row["id"]]
        columns = recipe["columns"]
        visible_columns = [column for column in columns if not column.get("hidden")]
        rows = recipe_row["rows"]
        if not rows:
            body = f'<p class="recipe-empty">{pulse_html.esc(recipe_row.get("empty_reason") or "keine Daten in diesem Build")}</p>'
        else:
            header = "".join(f"<th scope=\"col\">{pulse_html.esc(column['name'])}</th>" for column in visible_columns)
            body_rows = []
            link_column = next((column for column in columns if column.get("link")), None)
            for row in rows[: recipe.get("excerpt")]:
                link_href = None
                if link_column:
                    hidden_column = next((c for c in columns if c.get("hidden")), None)
                    key_value = row.get(hidden_column["name"]) if hidden_column else None
                    link_href = resolve_entity_link(
                        link_column.get("link"),
                        key_value,
                        mp_lookup=mp_lookup,
                        document_numbers=document_numbers,
                        bill_slugs=bill_slugs,
                    )
                cells = []
                for column in visible_columns:
                    value = row.get(column["name"])
                    if value is None:
                        cells.append('<td><span class="null">—</span></td>' if column["align"] != "num" else '<td class="num"><span class="null">—</span></td>')
                        continue
                    if column["align"] == "num":
                        if isinstance(value, float):
                            text_value = pulse_html.esc(str(value).replace(".", ","))
                        elif isinstance(value, int):
                            text_value = pulse_html.format_int(value)
                        else:
                            text_value = pulse_html.esc(value)
                        cells.append(f'<td class="num">{text_value}</td>')
                        continue
                    text_value = str(value)
                    if column["name"] == "erste_drucksache":
                        # r5 selects protocols.document_number despite this export column's name.
                        text_value = f"BT-PlPr. {text_value}"
                    title_attr = ""
                    if column.get("truncate"):
                        truncated, full = _truncate(text_value, column["truncate"])
                        if full is not None:
                            title_attr = f' title="{pulse_html.esc(full)}"'
                        text_value = truncated
                    escaped = pulse_html.esc(text_value)
                    if column is link_column and link_href:
                        cells.append(f'<td><a href="{pulse_html.esc(link_href)}"{title_attr}>{escaped}</a></td>')
                    else:
                        cells.append(f"<td{title_attr}>{escaped}</td>")
                body_rows.append(f"<tr>{''.join(cells)}</tr>")
            body = f"""
              <div class="table-scroll" tabindex="0" role="region" aria-label="Ergebnis: {pulse_html.esc(recipe['title'])}">
                <table>
                  <caption class="visually-hidden">{pulse_html.esc(recipe['title'])}</caption>
                  <thead><tr>{header}</tr></thead>
                  <tbody>{''.join(body_rows)}</tbody>
                </table>
              </div>
            """
        caveat_text = data_recipes.recipe_caveat(recipe, manifest.get("stammdaten"), (manifest.get("coverage") or {}).get("cut_protocols"))
        caveat = f'<p class="caveat">{pulse_html.esc(caveat_text)}</p>' if caveat_text else ""
        excerpt = ""
        if recipe.get("excerpt") and rows:
            excerpt = (f'<p class="caveat">Auszug: {pulse_html.format_int(min(recipe["excerpt"], len(rows)))} von {pulse_html.format_int(len(rows))} Zeilen, '
                       f'{len(visible_columns)} von {len(columns)} Spalten.{" Die CSV enthält alle." if data_base_url is not None else ""}</p>')
        title_id = f"recipe-{pulse_html.esc(recipe_row['id'])}-title"
        csv_link = (
            f'<p><a href="{pulse_html.esc(data_manifest.release_file_href(data_base_url, recipe_row["file"]))}">Ergebnis als CSV</a></p>'
            if data_base_url is not None else ""
        )
        blocks.append(
            f"""
            <section class="recipe" aria-labelledby="{title_id}">
              <div class="recipe-sql">
                <h3 id="{title_id}">{pulse_html.esc(recipe['title'])}</h3>
                <pre><code>{pulse_html.esc(recipe['sql'])}</code></pre>
                <button type="button" class="recipe-copy" aria-live="polite" hidden>Kopieren</button>
              </div>
              <div class="recipe-result">
                {body}
                {excerpt}
                {csv_link}
                {caveat}
              </div>
            </section>
            """
        )
    return "".join(blocks)


# Rendered without JS as hidden ("no dead button shows without JS") and
# revealed once this script has wired up a click handler for it. One script
# tag for all recipe buttons, next to the markup it controls rather than
# folded into page_scripts (shared by every page, most of which have none).
def recipe_copy_runtime_script() -> str:
    return """
  <script>
    (() => {
      const buttons = document.querySelectorAll(".recipe-copy");
      if (!buttons.length) return;
      const clipboardAvailable = !!(navigator.clipboard && window.isSecureContext);
      // Page-wide, bumped on every copy click: a clipboard write that fails
      // late (e.g. behind a permission prompt) must not select its SQL over
      // a newer click or a selection the reader made in the meantime.
      let latestCopy = 0;

      buttons.forEach((button) => {
        const sqlBlock = button.closest(".recipe-sql");
        const code = sqlBlock && sqlBlock.querySelector("pre code");
        if (!code) return;
        const defaultLabel = button.textContent;
        let resetTimer = null;

        const flash = (label) => {
          if (resetTimer) window.clearTimeout(resetTimer);
          button.textContent = label;
          resetTimer = window.setTimeout(() => {
            button.textContent = defaultLabel;
            resetTimer = null;
          }, 2000);
        };

        // Non-secure contexts (e.g. a page opened straight off disk, no
        // server) have no navigator.clipboard at all; select the SQL text
        // instead so Cmd/Ctrl+C still works, and never fall back to the
        // deprecated document.execCommand.
        const selectFallback = () => {
          const range = document.createRange();
          range.selectNodeContents(code);
          const selection = window.getSelection();
          if (selection) {
            selection.removeAllRanges();
            selection.addRange(range);
          }
          flash("Markiert – mit ⌘C/Strg+C kopieren");
        };

        button.addEventListener("click", () => {
          const copy = ++latestCopy;
          if (!clipboardAvailable) {
            selectFallback();
            return;
          }
          const selection = window.getSelection();
          const selectionAtClick = Array.from({ length: selection ? selection.rangeCount : 0 }, (_, i) => {
            const range = selection.getRangeAt(i);
            return [range.startContainer, range.startOffset, range.endContainer, range.endOffset];
          });
          navigator.clipboard.writeText(code.textContent).then(
            () => {
              if (copy === latestCopy) flash("Kopiert");
            },
            () => {
              if (copy !== latestCopy) return;
              const current = window.getSelection();
              const untouched = (current ? current.rangeCount : 0) === selectionAtClick.length &&
                selectionAtClick.every(([startContainer, startOffset, endContainer, endOffset], i) => {
                  const range = current.getRangeAt(i);
                  return range.startContainer === startContainer && range.startOffset === startOffset &&
                    range.endContainer === endContainer && range.endOffset === endOffset;
                });
              if (untouched) selectFallback();
              else flash("Nicht kopiert");
            },
          );
        });

        button.hidden = false;
      });
    })();
  </script>
"""


def render_daten_schema(manifest: dict[str, Any]) -> tuple[str, str, str]:
    chips = "".join(
        f'<a href="#table-{pulse_html.esc(table["name"])}">{pulse_html.esc(table["name"])} <span>{pulse_html.format_int(table["rows"])}</span></a>'
        for table in manifest["tables"]
    )
    table_rows = []
    for table in manifest["tables"]:
        column_rows = "".join(
            f"""
            <tr>
              <td><code>{pulse_html.esc(column['name'])}</code></td>
              <td>{pulse_html.esc(column['type'] or 'untypisiert')}</td>
              <td>{pulse_html.esc(_column_hint(column))}</td>
            </tr>
            """
            for column in table["columns"]
        )
        description = DATABASE_TABLE_DESCRIPTIONS.get(table["name"], "Persistierte Tabelle aus dem open-parlament-Graph.")
        table_rows.append(
            f"""
            <div class="table-row" id="table-{pulse_html.esc(table['name'])}">
              <div class="table-row-head">
                <div>
                  <span class="table-name">{pulse_html.esc(table['name'])}</span>
                  <p>{pulse_html.esc(description)}</p>
                </div>
                <strong>{pulse_html.format_int(table['rows'])} Zeilen</strong>
              </div>
              <details>
                <summary>Spalten ({len(table['columns'])})</summary>
                <div class="table-scroll" tabindex="0" role="region" aria-label="Spalten von {pulse_html.esc(table['name'])}">
                  <table>
                    <thead><tr><th scope="col">Name</th><th scope="col">Typ</th><th scope="col">Hinweis</th></tr></thead>
                    <tbody>{column_rows}</tbody>
                  </table>
                </div>
              </details>
              <details>
                <summary>CREATE TABLE {pulse_html.esc(table['name'])}</summary>
                <pre>{pulse_html.esc(table['sql'])}</pre>
              </details>
            </div>
            """
        )

    relationship_rows_all = [
        {**fk, "table": table["name"]} for table in manifest["tables"] for fk in table["foreign_keys"]
    ]
    def render_relationship_row(item: dict[str, Any]) -> str:
        return f"""
        <tr>
          <td><a href="#table-{pulse_html.esc(item['table'])}">{pulse_html.esc(item['table'])}</a></td>
          <td><code>{pulse_html.esc(item['from'])}</code></td>
          <td><a href="#table-{pulse_html.esc(item['to_table'])}">{pulse_html.esc(item['to_table'])}</a>.<code>{pulse_html.esc(item['to_column'])}</code></td>
          <td>{pulse_html.esc(item['on_delete'])}</td>
        </tr>
        """
    visible_relationships = "".join(render_relationship_row(item) for item in relationship_rows_all[:8])
    hidden_relationships = "".join(render_relationship_row(item) for item in relationship_rows_all[8:])
    head = '<thead><tr><th scope="col">Tabelle</th><th scope="col">Spalte</th><th scope="col">Ziel</th><th scope="col">Löschen</th></tr></thead>'
    relationships_block = f"""
      <div class="table-scroll" tabindex="0" role="region" aria-label="Fremdschlüssel">
        <table>
          <caption class="visually-hidden">Fremdschlüssel</caption>
          {head}
          <tbody>{visible_relationships}</tbody>
        </table>
      </div>
      {f'<details><summary>Weitere Beziehungen ({len(relationship_rows_all[8:])})</summary><div class="table-scroll" tabindex="0" role="region" aria-label="Weitere Beziehungen ({len(relationship_rows_all[8:])})"><table>{head}<tbody>{hidden_relationships}</tbody></table></div></details>' if hidden_relationships else ''}
    """
    return chips, "".join(table_rows), relationships_block


def _column_hint(column: dict[str, Any]) -> str:
    flags = []
    if column["pk"]:
        flags.append("Primärschlüssel")
    if column.get("fk"):
        flags.append(f"→ {column['fk']}")
    if column["notnull"]:
        flags.append("Pflichtfeld")
    if column.get("source") and column["source"] != "dip":
        flags.append(column["source"])
    return ", ".join(flags) or "optional"


def _daten_page_styles() -> str:
    return """
    :root {
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --blue:#174ea6;
      --teal:#0f766e;
      --surface-2:#f4f6f9;
      --surface-3:#e9edf2;
      --on-blue:#ffffff;
    }
    * { box-sizing:border-box; }
    body {
      margin:0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color:var(--ink);
      background:var(--paper);
      font-size:16px;
      line-height:1.55;
    }
    a { color:var(--blue); text-decoration:none; }
    a:hover { text-decoration:underline; }
    summary:focus-visible, .button:focus-visible {
      outline:2px solid var(--blue);
      outline-offset:2px;
    }
    code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:13px; }
    .shell { max-width:1360px; margin:0 auto; padding:28px 22px; }
    .visually-hidden {
      position:absolute; width:1px; height:1px; padding:0; margin:-1px;
      overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0;
    }
    .page-header {
      display:grid;
      grid-template-columns:minmax(0,1fr) 340px;
      gap:24px;
      align-items:start;
      padding-bottom:22px;
      border-bottom:1px solid var(--line);
    }
    .eyebrow {
      display:block;
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.08em;
      font-weight:700;
    }
    h1 { margin:6px 0 0; font-size:30px; line-height:1.1; }
    h2 { margin:0; font-size:20px; line-height:1.2; }
    h3 { margin:0 0 8px; font-size:16px; font-weight:650; }
    p { margin:8px 0 0; color:var(--muted); }
    .lede { max-width:68ch; }
    .button {
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:44px;
      padding:8px 16px;
      border:1px solid var(--blue);
      border-radius:8px;
      background:var(--blue);
      color:var(--on-blue);
      font-weight:700;
    }
    .download-panel { display:grid; gap:8px; padding:16px; border:1px solid var(--line); border-radius:10px; background:var(--panel); }
    .file-meta, .sha-label { font-size:14px; margin-top:10px; }
    .sha-label { margin-bottom:0; color:var(--muted); }
    code.sha { display:block; overflow-wrap:anywhere; font-size:13px; background:var(--surface-2); padding:8px; border-radius:6px; }
    .file-list { list-style:none; margin:0; padding:0; display:grid; gap:0; }
    .file { display:flex; justify-content:space-between; gap:10px; padding:6px 0; border-bottom:1px dotted var(--line); font-size:14px; background:var(--surface-2); }
    .file:last-child { border-bottom:none; }
    .transformation-note, .licence-line { font-size:14px; }
    main { display:block; }
    .rule-section { border-top:1px solid var(--line); padding-top:20px; margin-top:28px; }
    .summary-band {
      display:grid;
      grid-template-columns:repeat(4, minmax(0,1fr));
      gap:12px;
    }
    .summary-band div { border:1px solid var(--line); border-radius:8px; background:var(--panel); padding:13px 14px; }
    .summary-band strong { display:block; margin-top:4px; font-size:26px; font-variant-numeric:tabular-nums; }
    .tile-sub { font-size:12px; margin-top:2px; }
    .scope-line, .stammdaten-line, .coverage-line, .bausteine-line, .provenance-line { font-size:14px; }
    /* The 64-hex sha256 stays inline in the sentence but may break anywhere at 375px. */
    .stammdaten-line code { overflow-wrap:anywhere; }
    .table-nav { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    .table-nav a {
      display:inline-flex;
      min-height:32px;
      align-items:center;
      gap:7px;
      padding:4px 9px;
      border:1px solid var(--line);
      border-radius:999px;
      background:var(--panel);
      font-size:12px;
      font-weight:700;
    }
    .table-nav span { color:var(--muted); font-weight:650; }
    .recipes { display:grid; gap:24px; margin-top:18px; }
    .recipe {
      display:grid;
      grid-template-columns:minmax(0,2fr) minmax(0,3fr);
      gap:20px;
      padding-top:18px;
      border-top:1px solid var(--line);
    }
    .recipe:first-child { border-top:none; padding-top:0; }
    .recipe pre { margin:8px 0 0; padding:12px; background:var(--surface-2); border-radius:8px; overflow:auto; font-size:13px; line-height:1.5; white-space:pre-wrap; overflow-wrap:anywhere; }
    .recipe-copy {
      appearance:none;
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:36px;
      margin-top:8px;
      padding:6px 12px;
      border:1px solid var(--line);
      border-radius:6px;
      background:var(--panel);
      color:var(--blue);
      font:inherit;
      font-size:13px;
      font-weight:650;
      cursor:pointer;
    }
    .recipe-copy[hidden] { display:none; }
    .recipe-copy:hover { border-color:var(--blue); }
    .recipe-copy:focus-visible { outline:2px solid var(--blue); outline-offset:2px; }
    .recipe-empty { font-size:14px; }
    table { width:100%; border-collapse:collapse; font-size:14px; }
    th, td { padding:8px; border-bottom:1px solid var(--surface-3); text-align:left; vertical-align:top; }
    th { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight:600; font-size:13px; color:var(--muted); white-space:nowrap; }
    td.num, th.num { text-align:right; font-variant-numeric:tabular-nums; }
    .table-scroll { max-width:100%; overflow-x:auto; }
    .table-scroll:focus-visible, .loslegen pre:focus-visible { outline:2px solid var(--blue); outline-offset:2px; }
    .table-scroll:focus-visible { border-radius:2px; }
    .table-scroll table { min-width:28rem; }
    .caveat { font-size:14px; margin-top:8px; }
    .null { color:var(--muted); }
    .loslegen pre { margin:8px 0 0; padding:12px; background:var(--surface-2); border-radius:8px; overflow:auto; font-size:13px; line-height:1.5; }
    .table-row { border-bottom:1px solid var(--line); padding:16px 0; }
    .table-row-head { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:16px; align-items:start; }
    .table-name { font-size:16px; font-weight:650; }
    details { margin-top:10px; }
    summary { cursor:pointer; color:var(--blue); font-weight:650; min-height:40px; display:flex; align-items:center; }
    details pre { margin:8px 0 0; padding:12px; background:var(--surface-2); border-radius:8px; overflow:auto; white-space:pre-wrap; overflow-wrap:anywhere; font-size:13px; line-height:1.45; }
    footer { padding-top:24px; margin-top:24px; border-top:1px solid var(--line); color:var(--muted); font-size:14px; }
    @media print {
      .site-header, .download-panel, .recipe-copy { display:none; }
      /* On screen these blocks scroll; paper would cut them off. */
      .loslegen pre { white-space:pre-wrap; overflow-wrap:anywhere; }
    }
    @media screen and (max-width: 1024px) {
      .recipe { grid-template-columns:minmax(0,1fr); }
    }
    @media screen and (max-width: 900px) {
      .page-header { grid-template-columns:minmax(0,1fr); }
      .summary-band { grid-template-columns:repeat(2, minmax(0,1fr)); }
    }
    @media screen and (max-width: 480px) {
      .summary-band { grid-template-columns:minmax(0,1fr); }
      .table-nav a { flex:1 1 auto; }
      .file { flex-wrap:wrap; }
    }
    """


def render_database_page(
    manifest: dict[str, Any],
    *,
    data_base_url: str | None = None,
    mp_lookup: dict[str, str] | None = None,
    document_numbers: set[str] | None = None,
    bill_slugs: set[str] | None = None,
    features: Selection | None = None,
) -> str:
    features = features or publication_selection()
    mp_lookup = mp_lookup or {}
    document_numbers = document_numbers or set()
    bill_slugs = bill_slugs or set()

    chips, table_rows_html, relationships_block = render_daten_schema(manifest)
    downloads_html = render_daten_downloads(manifest, data_base_url=data_base_url)
    datenstand_html = render_daten_datenstand(manifest)
    recipes_html = render_daten_recipes(
        manifest, mp_lookup=mp_lookup, document_numbers=document_numbers, bill_slugs=bill_slugs,
        data_base_url=data_base_url,
    )
    # What needs the files: how to open them, and that the recipes can be run on them.
    lede = "Abdeckung, Schema und geprüfte Abfragen zu den Personen, Reden, Vorgängen und namentlichen Abstimmungen, aus denen diese Website aufgebaut ist."
    run_it_yourself = loslegen_html = ""
    if data_base_url is not None:
        lede = "Alle Personen, Reden, Vorgänge und namentlichen Abstimmungen, aus denen diese Website aufgebaut ist, als SQLite-Datei und als CSV."
        run_it_yourself = ' Wer die Datei herunterlädt und die SQL <a href="#loslegen">lokal aus</a>führt, bekommt dieselben Zeilen.'
        loslegen_html = f"""
      <section class="rule-section loslegen" id="loslegen">
        <span class="eyebrow">So geht's los</span>
        <h2>Drei Wege zu den Daten</h2>
        <p>Shell (sqlite3):</p>
        <pre tabindex="0" role="region" aria-label="Codebeispiel: Shell (sqlite3)"><code>curl -LO {pulse_html.esc(data_manifest.release_file_href(data_base_url, manifest['files'][0]['name']))}
gunzip {pulse_html.esc(manifest['files'][0]['name'])}
sqlite3 -header -column {pulse_html.esc(manifest['files'][0]['name'].removesuffix('.gz'))}</code></pre>
        <p>Python (stdlib):</p>
        <pre tabindex="0" role="region" aria-label="Codebeispiel: Python (stdlib)"><code>import gzip, shutil, sqlite3, urllib.request
url = "{pulse_html.esc(data_manifest.release_file_href(data_base_url, manifest['files'][0]['name']))}"
urllib.request.urlretrieve(url, "open-parlament.sqlite.gz")
with gzip.open("open-parlament.sqlite.gz", "rb") as src, open("open-parlament.sqlite", "wb") as dst:
    shutil.copyfileobj(src, dst)
conn = sqlite3.connect("open-parlament.sqlite")
print(conn.execute("SELECT COUNT(*) FROM protocols").fetchone())</code></pre>
        <p>Pandas:</p>
        <pre tabindex="0" role="region" aria-label="Codebeispiel: Pandas"><code>import pandas as pd, sqlite3
conn = sqlite3.connect("open-parlament.sqlite")
speeches = pd.read_sql("SELECT * FROM speeches", conn)
# CSV alternative: pd.read_csv("speeches-{pulse_html.esc(manifest['tag'])}.csv.gz", keep_default_na=False, dtype={{"mp_id": "string"}})</code></pre>
        <p>SQLite ist die maßgebliche Quelle; die CSV-Dateien sind ein verbatim Export ohne Formel-Escaping &mdash; beim Import in Tabellenkalkulationen als Text behandeln.</p>
      </section>
"""

    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Daten</title>
  {pulse_html.page_head(features)}
  <style>
    {_daten_page_styles()}
    {pulse_html.global_header_styles()}
  </style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(active="database")}
    <main>
      <header class="page-header">
        <div>
          <span class="eyebrow">Rohdaten</span>
          <h1>Daten</h1>
          <p class="lede">{lede}</p>
        </div>
        {downloads_html}
      </header>
      <section class="rule-section">
        <span class="eyebrow">Datenstand</span>
        {datenstand_html}
      </section>
      <section class="rule-section">
        <span class="eyebrow">{data_recipes.recipe_count_word().capitalize()} Abfragen</span>
        <h2>Rezepte</h2>
        <p class="lede">Diese {data_recipes.recipe_count_word()} SQL-Abfragen laufen bei jedem Build gegen die Verteilkopie; ihre Ergebniszeilen, bei langen Ergebnissen ein Auszug, stehen rechts daneben.{run_it_yourself}</p>
        <div class="recipes">{recipes_html}</div>
      </section>
      {loslegen_html}
      <section class="rule-section">
        <span class="eyebrow">Schema</span>
        <h2>{len(manifest['tables'])} Tabellen</h2>
        <div class="table-nav">{chips}</div>
        {table_rows_html}
        <h2>Beziehungen</h2>
        {relationships_block}
      </section>
      <footer>
        Diese Seite ist statisch aus der Verteilkopie der SQLite-Datenbank erzeugt. Sie führt keine SQL-Abfragen im Browser aus. <a href="sources.html">Quellen und Methode</a> · <a href="index.html">Start</a>{f' · <a href="{pulse_html.esc(data_manifest.safe_issues_url(manifest.get("issues_url")))}">{issues_link_label(data_manifest.safe_issues_url(manifest.get("issues_url")) or "")}</a>' if data_manifest.safe_issues_url(manifest.get("issues_url")) else ''} {pulse_html.render_legal_links(depth=0)}
      </footer>
    </main>
  </div>
  {pulse_html.page_scripts(features)}
  {recipe_copy_runtime_script()}
</body>
</html>
"""


# Fallback for database.html when there is no manifest to render from. In a
# build (main) that means the export failed; only a direct render_site call
# with no store and no export reaches the default.
def render_database_unavailable_page(features: Selection, *, export_failed: bool = False) -> str:
    """The Daten page of a build without an export: none was made, or it failed.
    A failed one leaves a mark by which the publication check refuses the site;
    its reason, which may hold paths and SQL, is in the build log alone."""
    body = (
        "Der Datenexport dieses Builds ist fehlgeschlagen. Downloads, Datenstand und Rezepte stehen "
        "deshalb nicht zur Verfügung; ein älterer Export wird hier nicht ersatzweise angeboten."
    ) if export_failed else (
        "Dieser Build hat keine SQLite-Datei exportiert. Downloads, Datenstand und Rezepte "
        "stehen deshalb nicht zur Verfügung."
    )
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>open-parlament · Daten</title>
  {pulse_html.page_head(features)}
  <style>
    :root {{ --ink:#171a1f; --muted:#606a78; --line:#d9dee6; --paper:#f7f8fa; --panel:#ffffff; --blue:#174ea6; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:Inter, ui-sans-serif, system-ui, sans-serif; color:var(--ink); background:var(--paper); }}
    a {{ color:var(--blue); }}
    .shell {{ max-width:980px; margin:0 auto; padding:24px; }}
    {pulse_html.global_header_styles()}
    .panel {{ margin-top:32px; padding:24px; border:1px solid var(--line); border-radius:10px; background:var(--panel); }}
    .panel h1 {{ margin-top:0; }}
    .panel p {{ color:var(--muted); line-height:1.55; }}
    footer {{ margin-top:24px; padding-top:18px; border-top:1px solid var(--line); color:var(--muted); font-size:12px; }}
  </style>
</head>
<body>
  <div class="shell">
    {pulse_html.render_global_header(active="database")}
    <main class="panel"{f" {publication_state.FAILED_EXPORT_MARK}" if export_failed else ""}>
      <span class="eyebrow">Primärquellen</span>
      <h1>Daten nicht erzeugt</h1>
      <p>{body}</p>
    </main>
    <footer><a href="sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=0)}</footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


def issues_link_label(url: str) -> str:
    """The footer link text: "(GitHub)" only for an https://github.com URL, as
    --data-issues-url also takes a mailto: address or a site-relative path."""
    try:
        parts = urllib.parse.urlsplit(url)
        github = parts.scheme == "https" and parts.hostname == "github.com"
    except ValueError:
        github = False
    return "Datenfehler melden (GitHub)" if github else "Datenfehler melden"
