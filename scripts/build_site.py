#!/usr/bin/env python3
"""Build the static open-parlament site for multiple sittings."""

# NOTE: the docstring above is short on purpose - parse_args() passes it to
# argparse as the --help description. The map of the build lives here instead.
#
# This is the top-level build script for the whole site. It fetches parliamentary
# data, persists it into SQLite, and writes every HTML file of the site into
# ``--output-dir`` (default ``.context/site``). The site is fully static:
# the only code that runs in a visitor's browser are the small inline ``<script>``
# blocks that this file emits.
#
# Build pipeline -- see ``main()`` at the bottom of the file for the real sequence:
#
#   1. Resolve optional update-time enrichments. The published HTML always
#      contains the fixed public component set.
#   2. Fetch the plenary-protocol catalog from the DIP API -> ``fetch_protocols``.
#   3. For a subset of those sittings, build a full "dossier" (agenda items,
#      speeches, documents, roll-call votes, optional LLM summaries) by delegating
#      the heavy extraction work to ``validate_dip_protocol.build_report``
#      -> ``write_report_and_page``. Every dossier is written twice: as JSON under
#      ``data/`` and as an HTML page under ``protocols/``.
#   4. Rebuild the SQLite graph store from those dossiers
#      -> ``rebuild_database_from_entries``: staged under the writer lock, with the
#      optional roster ingest, ``person_registry.reconcile``, the facts engine and
#      the integrity checks (schema and writes live in ``persist_store``).
#   5. Read the store back to assemble the MP ("Abgeordnete") data
#      -> ``collect_abgeordnete``.
#   6. Export a distribution copy of the store, its CSVs and the executed SQL
#      recipes for the Daten page -> ``export_distribution_data``, writing
#      ``data/exports/datenstand.json`` and ``data/exports/g-<hash>/``.
#   7. Render every remaining page of the site -> ``render_site``.
#
# Which code writes which part of the website:
#
#   index.html           ``render_landing_page``     explanatory home page
#   puls.html            ``render_front_page``       "Wochenübersicht": week radar + Wochenvergleich
#   overview.html        ``render_overview``         dossier cards
#   sources.html         ``render_sources_page``     sources and method transparency
#   bundestag.html       ``render/pages/bundestag.py``     how the Bundestag works (GG, GOBT)
#   impressum.html       ``render/pages/impressum.py``     who runs the site (ADR 0003 D4)
#   datenschutz.html     ``render/pages/datenschutz.py``   what is processed on a visit
#   database.html        ``render_database_page``    Daten: downloads, Datenstand, Rezepte, Schema
#   protocols/*.html     ``render_html``   per-sitting dossier (own module)
#   bills/index.html     ``render_bills_index``      Gesetzesvorhaben list with search
#   bills/bill-*.html    ``render_bill_detail``      one legislative procedure
#   abgeordnete/index.html   ``render_abgeordnete_index``   MP roster with filters
#   abgeordnete/<id>.html    ``render_abgeordnete_detail``  one MP profile
#   data/*.json          raw reports, catalog, bills.json, abgeordnete.json,
#                        features.json
#   data/exports/        distribution SQLite + CSVs + datenstand.json manifest
#
# Every page is emitted as one big f-string containing its own ``<style>`` block,
# so a ``render_*`` function is self-contained: its Python code computes the
# numbers, and the f-string right below it is the literal page markup. Shared
# chrome (header, theme switch, AI disclosure runtime) comes from
# ``render_html`` and is imported as ``pulse_html``.
#
# The site copy is German because the audience is German; code and comments are
# English.

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import contextlib
import copy
import csv
import gzip
import hashlib
import io
import json
import os
import shlex
import re
import shutil
import sqlite3
import stat as stat_module
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Callable, Collection, Iterable, Iterator, Mapping, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Sibling scripts, imported as plain modules (scripts/ is on sys.path when this
# file is run directly):
#   pulse_html  - shared HTML helpers + the per-sitting dossier page renderer
#   pulse_store - SQLite schema, upserts and report persistence
#   dip         - DIP API client and the protocol -> report extraction pipeline
#   aw          - abgeordnetenwatch.de profile lookup and caching
#   facts       - the Fakt der Woche metric registry, rule and storage engine
import render_html as pulse_html
import persist_store as pulse_store
import validate_dip_protocol as dip
import vote_links
import protocol_cut
import reviewed_end_times
import reviewed_vote_links
import dip_cache
import abgeordnetenwatch as aw
import derive
import reviewed_units
import speech_kinds
import sqlite_open
import stammdaten
import publication_state as publication
import facts
import politikfelder
import antrag_text
import person_registry as registry
import build_revision
import confidential_requests
import release_changes
import release_version
import sitting_coverage
import sitzungskalender
import week_radar_feed
from stable_ids import (
    KEY_VERSION, agenda_keys, agenda_occurrence_id, canonical_dip_person_id, document_sort_key, key_prefix,
    roster_occurrence_id, source_index, speech_occurrence_id, speech_rede_id,
)
# Public components are fixed product structure. EnrichmentSelection is the
# separate operator-controlled set of optional network acquisition jobs.
from features import (
    ENRICHMENT_REGISTRY,
    EnrichmentSelection,
    FeatureError,
    Selection,
    publication_selection,
)
from features import loader as feature_loader
from features import votes as votes_feature
from render import shell as render_shell
from render import specimen as render_specimen
from render import static as render_static
from render.markup import href as render_href
from render.pages import bundestag, datenschutz, impressum, votes_archive


# Human-readable one-liners for every table in the SQLite store. Used only by the
# Daten page (database.html) to caption each schema row; a table that is missing
# here falls back to a generic sentence in render_daten_schema().
DATABASE_TABLE_DESCRIPTIONS = {
    "schema_migrations": "Interne Versionsmarke des SQLite-Schemas.",
    "parties": "Zusammenschlüsse (Fraktionen und Gruppen, etwa CDU/CSU oder Gruppe BSW) und fraktionslos für Abgeordnete ohne Zusammenschluss.",
    "mps": "Personen, die in Reden, DIP-Personendaten oder namentlichen Abstimmungen auftauchen.",
    "mdb_zugehoerigkeiten": "Zugehörigkeit jedes MdB je Wahlperiode und Zeitraum: welcher Zusammenschluss oder fraktionslos, aus den MdB-Stammdaten des Bundestages.",
    "mdb_stammdaten_stand": "Stand und sha256 der MdB-Stammdaten-Datei, aus der mdb_zugehoerigkeiten und party_seats gebildet und Stimmen in vote_members und vote_fractions umgebucht sind; leer ohne geladene Datei.",
    "party_seats": "Sitzzahl je Zusammenschluss (und fraktionslos), Wahlperiode und Zeitraum, gezählt aus mdb_zugehoerigkeiten.",
    "protocols": "Plenarprotokolle mit Dokumentnummer, Datum und offiziellen XML/PDF-Links.",
    "agenda_items": "Tagesordnungspunkte je Protokoll. Sie bilden die Themen-Grenze der aktuellen Pulse-Ansicht.",
    "proceedings": "DIP-Vorgänge, die mit Tagesordnungspunkten oder namentlichen Abstimmungen verbunden werden, und jede Gesetzgebung, zu der DIP in einer erfassten Sitzung eine Position führt; abstract ist die DIP-Zusammenfassung als Klartext (HTML entfernt, Leerraum normalisiert).",
    "proceeding_positions": "DIP-Vorgangspositionen mit Dokument- und Seitenangaben aus der offiziellen API. Unter welchen Tagesordnungspunkten eine Position beraten wurde, steht in agenda_item_positions; zu Gesetzesvorhaben (proceeding_type Gesetzgebung) stehen hier auch Positionen ohne zugeordneten Tagesordnungspunkt.",
    "agenda_item_positions": "Verknüpfung zwischen Tagesordnungspunkten und DIP-Vorgangspositionen, mit dem Rang der Position unter denen des Tagesordnungspunkts. DIP nennt den Tagesordnungspunkt nicht; dieses Projekt ordnet ihn über die Protokollseiten und den Titel oder eine Drucksache zu, bei einer Haushaltsdebatte über den Einzelplan, den DIP zur Position vermerkt. Eine Position kann unter mehreren Tagesordnungspunkten stehen, etwa die des Haushaltsgesetzes unter mehreren Einzelplänen.",
    "documents": "Drucksachen und andere Dokumente, die aus XML, DIP oder Abstimmungen referenziert werden; forderung ist bei Anträgen, die eine namentliche Abstimmung ohne DIP-Zusammenfassung betreffen, der wörtliche Forderungsteil aus dem DIP-Volltext der Drucksache (nur Layout bereinigt), forderung_state sagt, ob er gefunden wurde (extracted), ob er fehlt oder zurückgehalten ist, weil er vom amtlichen PDF abweicht (no_passage), oder ob der Text nicht abgerufen ist (not_fetched), forderung_version ist die Version der Extraktionsregel.",
    "agenda_item_documents": "Verknüpfung zwischen Tagesordnungspunkten und Dokumenten, inklusive Quelle xml/api.",
    "speeches": "Extrahierte Reden mit Redner, Seite, Textumfang (nur die Worte des Redners), Snippet, optionalem Volltext und der Sprechrolle (bundesregierung, bundesrat, weitere). Nur Reden: Kurzinterventionen, Erwiderungen, mündliche Erklärungen sowie Fragen und Antworten stehen in contributions.",
    "speech_rule_inputs": "Tatsächlich persistierte Zählregel je Plenarprotokoll und Prüfsumme der angewendeten Einträge der geprüften Liste; fehlende oder alte Version oder eine geänderte Liste verlangt einen expliziten XML-Replay.",
    "withheld_units": "Zurückgehaltene Einheiten (ADR 0005), meist Reden, auch Beiträge: Einheiten, die der Parser wegen eines Beitrags eines anderen Redners nicht eindeutig lesen kann, oder Einheiten auf der geprüften Liste, je mit Grund, was die Einheit wäre (would_be: Rede, Beitrag, Rede zu Protokoll, Verfahren, ungeprüft oder Rest einer anderen Rede), Redner wie gedruckt, Seite, eigenen Worten und Wortzahl; eine auf Verlangen entfernte Einheit (Grund erased, ADR 0007), Rede oder Beitrag, ohne Wortlaut. Sie stehen in keiner Zählung; die Redner-ID oder, ist der Text entfernt, die DIP-Personenkennung bindet sie an Personen (ADR 0005).",
    "withheld_contributions": "Beiträge, deren Text auf ein Lösch- oder Widerspruchsverlangen nach DSGVO entfernt ist (ADR 0007), je mit Art, Parserschlüssel, Redner wie gedruckt, Seite und Zahlen, ohne Wortlaut. Sie stehen in keiner Zählung und nie in contributions.",
    "unprinted_contributions": "Was DIP im Teil einer Sitzung nennt, den ihre abgebrochene Protokolldatei nicht druckt (protocols.xml_cut = 1): Reden nach der letzten gedruckten Rede und zu Protokoll gegebene Reden, die keiner gespeicherten entsprechen, je mit Redner wie DIP ihn nennt, Seite und DIP-Kennungen. Ohne Wortlaut und in keiner Zählung: Sie sind keine Reden des Datensatzes.",
    "withheld_turns": "Reden und Beiträge anderer Redner innerhalb einer zurückgehaltenen Einheit (meist eine Rede, auch ein Beitrag), in Markerreihenfolge, mit Redner wie gedruckt, Wortzahl und Wortlaut (in einer auf Verlangen entfernten Einheit ohne Wortlaut); getrennt von den eigenen Worten des Redners in withheld_units.",
    "contributions": "Beiträge, die keine Rede sind: Zwischenfrage, schriftlicher Beitrag (zu_protokoll), Kurzintervention, Erwiderung, mündliche Erklärung (erklaerung), Frage und Antwort der Befragung der Bundesregierung und der Fragestunde, Ansprache (ansprache) des Präsidiums oder eines Gastes, je mit kind, Redner, Textumfang und Volltext. Ohne Seitenangabe bei Fragestunde-Beiträgen; Ein vorgelesener Fragesteller erhält mp_id nur bei eindeutiger Quellevidenz.",
    "votes": "Namentliche Abstimmungen mit Summen, Bundestag-Detailseite und optionalem debate_url zum zugeordneten Bundestagsbericht (aus der Debatte-Zuordnung auf bundestag.de ermittelt); context_state sagt, ob ihr DIP-Vorgang ermittelt wurde (resolved), keiner zu ermitteln ist (none) oder die Angaben nicht abgerufen wurden (not_fetched: ein ermittelter Vorgang oder eine dafür gebrauchte Drucksache fehlt im Cache; bekannte Zeilen stehen trotzdem in vote_proceedings); passage_state sagt, ob für einen Vorgang ohne DIP-Zusammenfassung der Forderungsteil eines Antrags zitiert wird (extracted, siehe vote_passages), der Antrag keinen hat oder sein Zitat zurückgehalten ist, weil es vom amtlichen PDF abweicht (no_passage), sein Text nicht abgerufen ist (not_fetched) oder kein Zitat infrage kommt (not_applicable).",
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
    "sitting_coverage": "Gespeicherte und zurückgehaltene Wörter der Reden je Sitzung, dazu eine Zeile ohne Zahlen je ausgeschlossener Sitzung. Nur in der Verteilkopie.",
    "person_overview": "Eine Zeile je Person mit Rede, Beitrag, Stimme oder Mandat: Name, letzter Zusammenschluss, Wahlperioden mit Mandat und Zahlen. Der einfachste Einstieg; person_id verbindet sie mit den anderen Tabellen. Nur in der Verteilkopie.",
    "speech_overview": "Eine Zeile je Rede mit Tag, Sitzung, Tagesordnungspunkt, Name, Zusammenschluss und Umfang, ohne den Wortlaut; er steht unter derselben Kennung in speeches. Nur in der Verteilkopie.",
    "vote_member_overview": "Eine Zeile je Person und namentlicher Abstimmung mit Tag, Titel, Name, Zusammenschluss, Stimme und Abweichung. Nur in der Verteilkopie.",
    "datenstand": "Herkunft dieser Verteilkopie: Tag, Exportformat, Lizenz, Schema- und Quell-Prüfsumme. Nur in der Verteilkopie.",
}

# ---------------------------------------------------------------------------
# Document numbers, slugs and sort keys
#
# A Bundestag document number looks like "21/84" (Wahlperiode/running number).
# It is the primary human identifier for a sitting and gets turned into the
# file names used under data/ and protocols/.
# ---------------------------------------------------------------------------


# Turn "21/84" into "21-84" so it can be used inside a file name.
def slugify_document_number(document_number: str) -> str:
    value = document_number.strip().replace("/", "-")
    value = re.sub(r"[^a-zA-Z0-9_.-]+", "-", value)
    return value.strip("-").lower()


# Defensive string coercion: DIP sometimes yields None or padded values, and
# document numbers are used as dict keys all over this file.
def normalized_document_number(document_number: Any) -> str:
    return str(document_number or "").strip()


# Sort protocols newest-first (used with reverse=True everywhere). Sitting date
# is the primary key; the protocol id only breaks ties for same-day sittings.
def protocol_sort_key(protocol: dict[str, Any]) -> tuple[str, str]:
    return (str(protocol.get("datum") or ""), str(protocol.get("id") or ""))


# Same ordering, but for a built dossier entry (the dict returned by
# write_report_files) rather than a bare protocol record.
def entry_sort_key(entry: dict[str, Any]) -> tuple[str, str]:
    return protocol_sort_key((entry.get("report") or {}).get("protocol") or {})


# Order Wahlperiode buckets numerically, newest first. The bucket keys are
# strings, so a plain sort puts "9" above "21". The non-numeric fallback bucket
# ("unbekannt", used when a document number names no Wahlperiode) sorts after
# every real period.
def period_sort_key(period: str) -> tuple[int, int, str]:
    if period.isdigit():
        return (0, -int(period), "")
    return (1, 0, period)


# The official XML protocol URL. Its presence decides whether a sitting can get
# a dossier at all - the XML is the authoritative source for agenda items,
# speeches and speakers.
def protocol_xml_url(protocol: dict[str, Any]) -> str:
    fundstelle = protocol.get("fundstelle") or {}
    return str(fundstelle.get("xml_url") or "").strip()


# Human-readable label for log lines and warnings, e.g. "21/84 (ID 6122)".
def protocol_label(protocol: dict[str, Any]) -> str:
    document_number = normalized_document_number(protocol.get("dokumentnummer"))
    protocol_id = str(protocol.get("id") or "").strip()
    if document_number and protocol_id:
        return f"{document_number} (ID {protocol_id})"
    return document_number or protocol_id or "unbekanntes Protokoll"


# ---------------------------------------------------------------------------
# Fetching protocols and building dossiers
# ---------------------------------------------------------------------------


def build_dossiers_with_progress(
    protocols: list[dict[str, Any]],
    load_existing: Callable[[dict[str, Any]], dict[str, Any] | None],
    build_dossier: Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build dossiers sequentially while emitting human-readable progress to stderr.

    A refused source stops the build (D4) unless the site already holds a report
    of the sitting: then the sitting is left out like one the source did not
    deliver, and that report stays. The sittings of ``--exclude-document-number``
    (D2) never reach this loop."""
    # Dossier building is the slow part of a build (XML download, DIP lookups,
    # roll-call scraping, optionally LLM calls), so each sitting gets a
    # numbered start/finish line on stderr. Failures print the elapsed time
    # before re-raising, which makes a hung or slow sitting easy to spot.
    total = len(protocols)
    if total == 0:
        print("[dossiers] No dossiers selected for processing.", file=sys.stderr, flush=True)
        return []

    overall_started = time.monotonic()
    print(f"[dossiers] Processing {total} dossier(s).", file=sys.stderr, flush=True)
    entries: list[dict[str, Any]] = []
    for index, protocol in enumerate(protocols, start=1):
        existing_report = load_existing(protocol)
        action = "Refreshing cached dossier" if existing_report is not None else "Downloading new dossier"
        label = f"BT-PlPr. {protocol_label(protocol)}"
        protocol_date = str(protocol.get("datum") or "").strip()
        if protocol_date:
            label = f"{label} from {protocol_date}"

        started = time.monotonic()
        protocol.pop("dossier_failure_reasons", None)
        print(f"[dossiers] [{index}/{total}] {action}: {label}.", file=sys.stderr, flush=True)
        try:
            entry = build_dossier(protocol, existing_report)
        # main has checked the reviewed lists themselves, so an error of one here is
        # about this sitting's file, and so is an unmapped role.
        except (dip.DipError, derive.SprechrolleError, reviewed_units.ReviewedUnitsError,
                reviewed_end_times.ReviewedEndTimesError) as exc:
            elapsed = time.monotonic() - started
            refused = not isinstance(exc, dip.DipError) or exc.source_rejected
            if refused and existing_report is None:
                raise  # D4: a refused new sitting stops the build; nothing stands in for it.
            protocol["dossier_failure_reasons"] = ["source_refused" if refused else "source_unavailable"]
            print(
                f"[dossiers] [{index}/{total}] {'Refused' if refused else 'Skipped unavailable'} {label} after {elapsed:.1f}s: {exc}",
                file=sys.stderr,
                flush=True,
            )
            continue
        except Exception:
            elapsed = time.monotonic() - started
            print(
                f"[dossiers] [{index}/{total}] Failed {label} after {elapsed:.1f}s.",
                file=sys.stderr,
                flush=True,
            )
            raise
        entries.append(entry)
        elapsed = time.monotonic() - started
        print(
            f"[dossiers] [{index}/{total}] Finished {label} in {elapsed:.1f}s.",
            file=sys.stderr,
            flush=True,
        )

    elapsed = time.monotonic() - overall_started
    print(
        f"[dossiers] Completed {len(entries)}/{total} dossier(s) in {elapsed:.1f}s.",
        file=sys.stderr,
        flush=True,
    )
    return entries


# Look up exactly one sitting by its document number, e.g. "21/84".
def fetch_protocol_by_document_number(client: dip.ApiClient, document_number: str) -> dict[str, Any]:
    documents = client.list_all(
        "/plenarprotokoll",
        {"f.zuordnung": "BT", "f.dokumentnummer": document_number},
    )
    if not documents:
        raise dip.DipError(f"No BT Plenarprotokoll found for {document_number}")
    return documents[0]


# Fetch the protocol catalog that the whole site is built from.
#
# Two modes:
#   * explicit --document-number values -> fetch just those sittings
#   * otherwise -> page through /plenarprotokoll until `limit` records are
#     collected (limit <= 0 means "every available BT protocol")
#
# The DIP API returns documents sorted by `datum` descending, so the first page
# already holds the newest sittings and a small --limit yields recent ones.
def fetch_protocols(
    client: dip.ApiClient,
    limit: int,
    document_numbers: list[str],
    wahlperiode: int | None = None,
) -> list[dict[str, Any]]:
    if document_numbers:
        # Explicit selection: fetch each requested number, then order newest first.
        protocols: list[dict[str, Any]] = []
        for document_number in document_numbers:
            protocols.append(fetch_protocol_by_document_number(client, document_number))
        return sorted(protocols, key=protocol_sort_key, reverse=True)

    # Catalog mode. Narrowing by Wahlperiode only makes sense for a limited
    # fetch; an unlimited fetch deliberately walks every period.
    protocols: list[dict[str, Any]] = []
    params: dict[str, Any] = {"f.zuordnung": "BT"}
    if limit > 0 and wahlperiode:
        params["f.wahlperiode"] = wahlperiode
    # Cursor pagination: DIP keeps returning the same cursor once the result set
    # is exhausted, which is the only reliable end-of-data signal.
    previous_cursor = None
    fetch_all = limit <= 0
    num_found: int | None = None
    while fetch_all or len(protocols) < limit:
        page = client.get_json("/plenarprotokoll", params)
        protocols.extend(page.get("documents") or [])
        num_found = dip.page_count(page) if dip.page_count(page) is not None else num_found
        cursor = page.get("cursor")
        if not cursor or cursor == previous_cursor or (fetch_all and dip.holds_all(protocols, num_found)):
            break
        previous_cursor = cursor
        params["cursor"] = cursor
    unique_protocols = len({str(p.get("id") or p.get("dokumentnummer")) for p in protocols})
    if fetch_all and num_found is not None and unique_protocols < num_found:
        # The whole catalog is what completeness is judged against and what the
        # store keeps dossiers for: a short fetch must stop the build, not
        # become an "authoritative" catalog.
        raise dip.DipError(
            f"DIP returned {unique_protocols} of {num_found} protocols; the catalog is incomplete. "
            "Fix: run the update again."
        )
    return protocols if fetch_all else protocols[:limit]


#: Days after the last full catalog fetch until a run fetches the whole catalog
#: again; in between, closed Wahlperioden come from the cached catalog (owner
#: decision 2026-10-23: DIP answers only about a hundred requests in a window).
CATALOG_FULL_FETCH_DAYS = 7


class CatalogCountMismatch(Exception):
    """A filtered catalog list that does not add up to DIP's own count."""


def _catalog_list(client: dip.ApiClient, params: dict[str, Any]) -> list[dict[str, Any]]:
    """Every protocol of one filtered catalog list, checked against DIP's count."""
    params = dict(params)
    protocols: list[dict[str, Any]] = []
    previous_cursor = None
    num_found: int | None = None
    while True:
        page = client.get_json("/plenarprotokoll", params)
        protocols.extend(page.get("documents") or [])
        num_found = dip.page_count(page) if dip.page_count(page) is not None else num_found
        cursor = page.get("cursor")
        if not cursor or cursor == previous_cursor or dip.holds_all(protocols, num_found):
            break
        previous_cursor = cursor
        params["cursor"] = cursor
    if num_found is None or len({str(p.get("id")) for p in protocols}) != num_found:
        raise CatalogCountMismatch(f"DIP listed {len(protocols)} protocols for {params}, not {num_found}")
    return protocols


def catalog_payload(protocols: list[dict[str, Any]], *, full_fetched_at: str | None) -> dict[str, Any]:
    """The cached catalog file. ``full_fetched_at`` is the last time the whole
    catalog was fetched; a run that merged cached Wahlperioden keeps it."""
    now = dip.utc_now()
    return {"authoritative": True, "fetched_at": now, "full_fetched_at": full_fetched_at or now, "protocols": protocols}


def fetch_catalog(
    client: dip.ApiClient, output_dir: Path, *, now: datetime | None = None
) -> tuple[list[dict[str, Any]], str]:
    """The whole DIP catalog and when it was last fetched in full.

    A cached catalog fully fetched in the last CATALOG_FULL_FETCH_DAYS supplies
    every Wahlperiode before the newest (a closed Wahlperiode does not change),
    and the entries without one (the Sonderdrucke, "SDr 1981"). Fetched fresh
    are the newest Wahlperiode and a closed one in which some sittings still lack
    the XML URL the others have; Wahlperioden 1-17 list none at all. The
    merge is used only when it adds up to DIP's total count, so a new
    Wahlperiode or a gap in the cache falls back to the full fetch, as does a
    missing, unreadable or old cache. A file from before ``full_fetched_at``
    counts from ``fetched_at``: every write then followed a full fetch. A DIP
    failure is raised, not answered with the 48 requests of a full fetch. The
    merge comes back in DIP's order, newest first, like a full fetch."""
    now = now or datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    full = lambda: (fetch_protocols(client, 0, [], None), stamp)  # noqa: E731
    try:
        payload = json.loads((output_dir / "data" / facts.CATALOG_FILENAME).read_text(encoding="utf-8"))
        cached = [p for p in payload["protocols"] if isinstance(p, dict)] if payload.get("authoritative") is True else []
        full_fetched_at = str(payload.get("full_fetched_at") or payload.get("fetched_at") or "")
        fetched = datetime.strptime(full_fetched_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return full()
    if not cached or now - fetched > timedelta(days=CATALOG_FULL_FETCH_DAYS):
        return full()
    by_wp: dict[int, list[dict[str, Any]]] = {}
    without_wp: list[dict[str, Any]] = []
    for protocol in cached:
        wahlperiode = wahlperiode_of(protocol)
        (by_wp.setdefault(wahlperiode, []) if wahlperiode is not None else without_wp).append(protocol)
    if not by_wp:
        return full()
    newest = max(by_wp)
    frozen = {
        wp for wp, protocols in by_wp.items()
        if wp < newest and len({bool(protocol_xml_url(p)) for p in protocols}) == 1
    }
    total = dip.page_count(client.get_json("/plenarprotokoll", {"f.zuordnung": "BT"}))
    merged = [*without_wp, *(p for wp in sorted(frozen) for p in by_wp[wp])]
    try:
        for wahlperiode in sorted(set(by_wp) - frozen):
            merged.extend(_catalog_list(client, {"f.zuordnung": "BT", "f.wahlperiode": wahlperiode}))
    except CatalogCountMismatch as exc:
        print(f"[catalog] {exc}; fetching the whole catalog.", file=sys.stderr)
        return full()
    if total is None or len({str(p.get("id")) for p in merged}) != total:
        print(f"[catalog] cached and fresh lists hold {len(merged)} protocols, DIP {total}; fetching the whole catalog.",
              file=sys.stderr)
        return full()
    print(f"[catalog] {len(merged)} protocols: Wahlperiode {', '.join(map(str, sorted(frozen)))} from the cache "
          f"(full fetch {full_fetched_at}), the rest fresh.", file=sys.stderr)
    return sorted(merged, key=protocol_sort_key, reverse=True), full_fetched_at


# Which sittings of the catalog this run acquires. --document-number and
# --limit narrow the acquisition only: the catalog stays whole, because
# completeness is judged against everything DIP lists and the store keeps every
# cached dossier whatever this run refreshes.
def select_acquisition_protocols(
    catalog: list[dict[str, Any]],
    document_numbers: list[str],
    limit: int,
    wahlperiode: int | None,
) -> list[dict[str, Any]]:
    ordered = sorted(catalog, key=protocol_sort_key, reverse=True)
    if document_numbers:
        by_number = {normalized_document_number(protocol.get("dokumentnummer")): protocol for protocol in ordered}
        wanted = [normalized_document_number(number) for number in document_numbers]
        missing = [number for number in wanted if number not in by_number]
        if missing:
            raise dip.DipError(f"No BT Plenarprotokoll found for {', '.join(missing)}")
        return [protocol for protocol in ordered if normalized_document_number(protocol.get("dokumentnummer")) in wanted]
    if limit > 0:
        if wahlperiode:
            prefix = f"{wahlperiode}/"
            ordered = [
                protocol
                for protocol in ordered
                if normalized_document_number(protocol.get("dokumentnummer")).startswith(prefix)
            ]
        return ordered[:limit]
    return ordered


# A backfill sends DIP thousands of requests in one run; on 2026-10-04 about
# four a second drew a bot challenge that made sittings source_unavailable, and
# in the A3 pilot DIP stopped answering /person after about 250 requests at
# 0.5 s (docs/plans/a3-pilot.md). Decision 9 of the WP 18/19 round 2 sets 2 s;
# the dserver XML of the same run is paced by dip.XmlPacer.
BACKFILL_SLEEP_SECONDS = 2.0


# A backfill's roll-call scan budget, in list pages of ten votes. It is a cap,
# not a cost: each sitting's scan stops at the first entry older than its date
# (or at the list end), and the pages are shared build-wide, so the deepest
# target sitting decides how many are read. On 2026-10-19 the list reached 2013
# at offset 720 (page 72), the start of WP 18; 200 leaves room for years of
# new votes. A smaller budget never marks a sitting structural for good:
# _structural_gap retries it once the budget is larger than the one used.
BACKFILL_VOTE_SCAN_PAGES = 200


# v1 coverage starts with the first Wahlperiode that has structured
# Plenarprotokoll XML (PRODUCT.md, "v1 coverage"). Only the backfill selection
# judges from it (D3): the facts periods keep judging from the earliest stored
# sitting, so a build's completeness does not depend on how it was invoked.
V1_FIRST_WAHLPERIODE = 18


def wahlperiode_of(protocol: dict[str, Any]) -> int | None:
    number = normalized_document_number(protocol.get("dokumentnummer"))
    head = number.split("/", 1)[0] if "/" in number else ""
    return int(head) if head.isdigit() else None


def roster_periods(args: argparse.Namespace, catalog: list[dict[str, Any]]) -> list[int]:
    """--roster-wahlperiode as given, else every period from
    V1_FIRST_WAHLPERIODE to the newest one the catalog lists."""
    given = getattr(args, "roster_wahlperiode", None)
    if given:
        return sorted(set(given))
    newest = max((number for number in map(wahlperiode_of, catalog) if number is not None), default=V1_FIRST_WAHLPERIODE)
    return list(range(V1_FIRST_WAHLPERIODE, max(newest, V1_FIRST_WAHLPERIODE) + 1))


def v1_coverage_floor(catalog: list[dict[str, Any]]) -> str | None:
    """The date of the catalog's first sitting of V1_FIRST_WAHLPERIODE, or None
    when the catalog lists none."""
    days = [
        str(protocol.get("datum") or "")[:10]
        for protocol in catalog
        if wahlperiode_of(protocol) == V1_FIRST_WAHLPERIODE and protocol.get("datum")
    ]
    return min(days) if days else None


# --backfill-incomplete: the sittings a facts period is waiting for. A sitting
# counts when the catalog lists it and the cached dossiers do not cover it
# (missing), or when its report says votes or speeches are not fully acquired.
# Sittings DIP has published no XML for cannot be acquired yet and are
# returned separately so the caller can say so instead of failing on them.
_BUDGET_PAGES_RE = re.compile(r"scan_budget_exhausted after (\d+) pages")


#: Gaps that a re-fetch of the same files reproduces (ADR 0005, E16): withheld
#: Reden (a parser rule or the reviewed list releases them), a cut Protokoll
#: file (only a replaced file does, see ``replaced_cut_files``) and an XML head
#: without a sitting time. A cut file whose report holds no DIP Aktivitäten
#: (``facts.CUT_PROTOCOL_UNINDEXED``) is not among them: a re-fetch reads them.
_UNACQUIRABLE = {("speeches", facts.WITHHELD_REDEN), ("speeches", facts.CUT_PROTOCOL), ("times", facts.NO_SITTING_TIMES)}


def _acquirable_reasons(gap: dict[str, Any]) -> dict[str, str]:
    """The gap's reasons without those a re-fetch never closes
    (``_UNACQUIRABLE``)."""
    return {domain: reason for domain, reason in gap["reasons"].items() if (domain, reason) not in _UNACQUIRABLE}


def _structural_gap(gap: dict[str, Any], scan_pages: int | None = None) -> bool:
    """A gap a re-acquisition at the current settings reproduces exactly:
    withheld Reden and nothing else, votes the list shows that no agenda item
    claims (only a better match rule closes it), or a scan that ran out of pages
    at a budget no larger than the one asked for now. ``scan_pages`` is the
    budget the next acquisition would use."""
    reasons = _acquirable_reasons(gap)
    if not reasons:
        return True
    if set(reasons) != {"votes"}:
        return False
    text = reasons["votes"]
    if text == "roll-call votes matched no TOP":
        return True
    listed = text[text.index("(") + 1 : text.rindex(")")].split(", ") if "(" in text and text.endswith(")") else []
    tokens = {token.split(" after ")[0] for token in listed}
    # Reproduced by a rescan whatever else is going on: the list shows votes no
    # TOP claims.
    if "unmatched_candidate" in tokens:
        return True
    if text == "votes partial (source_stale)":
        # Only while the list may still be catching up; after that a rescan can
        # settle it, so the backfill takes it again.
        day = str(gap.get("date") or "")[:10]
        try:
            age = (datetime.now(timezone.utc).date() - date.fromisoformat(day)).days
        except ValueError:
            return False
        return age <= dip.ROLL_CALL_LIST_LAG_DAYS
    used = _BUDGET_PAGES_RE.search(text)
    return bool(used) and bool(scan_pages) and scan_pages <= int(used.group(1))


def incomplete_sitting_protocols(
    entries: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    *,
    votes: bool = True,
    scan_pages: int | None = None,
    wahlperiode: int | None = None,
    replaced: Collection[str] = (),
) -> tuple[
    list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]
]:
    """(acquirable, waiting, vote_only, structural, withheld): the sittings to
    acquire, those DIP has no XML for yet, those held back only by votes while
    votes are off, those a rescan at these settings reproduces, and those held
    back only by what no acquisition releases (``_UNACQUIRABLE``: withheld
    Reden, a cut Protokoll file, a head without times). ``replaced``
    (``replaced_cut_files``) names cut sittings whose file DIP lists with
    another hash now: they are acquired again whatever else holds them."""
    stored = []
    for entry in entries:
        protocol = (entry.get("report") or {}).get("protocol") or {}
        stored.append(
            {
                "document_number": normalized_document_number(protocol.get("dokumentnummer")),
                "date": str(protocol.get("datum") or "")[:10],
            }
        )
    gaps = facts.sitting_gaps(
        stored, facts.completeness_from_entries(entries), facts.sitting_catalog(catalog, authoritative=True),
        lower_bound=v1_coverage_floor(catalog),
    )
    acquirable: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []
    vote_only: list[dict[str, Any]] = []
    structural: list[dict[str, Any]] = []
    withheld: list[dict[str, Any]] = []
    for protocol in sorted(catalog, key=protocol_sort_key, reverse=True):
        gap = gaps.get(normalized_document_number(protocol.get("dokumentnummer")))
        if gap is None or (wahlperiode and wahlperiode_of(protocol) != wahlperiode):
            continue
        if normalized_document_number(protocol.get("dokumentnummer")) in replaced:
            (acquirable if protocol_xml_url(protocol) else waiting).append(protocol)
        elif not _acquirable_reasons(gap):
            withheld.append(protocol)
        elif _structural_gap(gap, scan_pages):
            structural.append(protocol)
        elif not votes and set(_acquirable_reasons(gap)) == {"votes"}:
            # Votes are off, so re-acquiring this sitting would download it
            # again and leave it exactly as incomplete as it is.
            vote_only.append(protocol)
        else:
            (acquirable if protocol_xml_url(protocol) else waiting).append(protocol)
    return acquirable, waiting, vote_only, structural, withheld


#: A cut sitting whose last fetch gave a file unlike DIP's ``xml_hash`` is left
#: alone this long while DIP lists that same hash, then fetched again: DIP may
#: list a replaced file before dserver serves it.
CUT_REFETCH_DAYS = 7


def _fetched_lately_under(protocol: dict[str, Any], listed: str, now: datetime) -> bool:
    """Whether a report's last fetch (``xml_listed_hash``, ``xml_fetched_at``)
    was made less than ``CUT_REFETCH_DAYS`` before ``now``, while DIP listed
    ``listed``. False without that record, and for a time ahead of ``now``."""
    if str(protocol.get("xml_listed_hash") or "").strip().lower() != listed:
        return False
    try:
        fetched = datetime.strptime(str(protocol.get("xml_fetched_at")), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return timedelta(0) <= now - fetched.replace(tzinfo=timezone.utc) < timedelta(days=CUT_REFETCH_DAYS)


def replaced_cut_files(
    output_dir: Path, entries: list[dict[str, Any]], catalog: list[dict[str, Any]], *, now: datetime | None = None
) -> tuple[set[str], set[str]]:
    """(replaced, deferred) among the cut sittings (E16). Replaced: the cached
    XML is not the file DIP's catalog lists now, as its ``xml_hash`` (an md5)
    differs from the md5 of the cached file, so the Bundestag may have replaced
    the first edition; or the report was read from another file than the cached
    one. Deferred: the hash differs, but the last fetch was made under that same
    hash less than ``CUT_REFETCH_DAYS`` ago, and the cached file is what it
    gave. Nothing is known without a hash or a cached file; a cached file that
    is not UTF-8 raises ``CachedReportError``. The catalog of a closed
    Wahlperiode can be up to ``CATALOG_FULL_FETCH_DAYS`` old."""
    now = now or datetime.now(timezone.utc)
    hashes = {
        normalized_document_number(protocol.get("dokumentnummer")): str(protocol.get("xml_hash") or "").strip().lower()
        for protocol in catalog
    }
    replaced: set[str] = set()
    deferred: set[str] = set()
    for entry in entries:
        report = entry.get("report") or {}
        if not (report.get("validation_summary") or {}).get("protocol_cut"):
            continue
        protocol = report.get("protocol") or {}
        number = normalized_document_number(protocol.get("dokumentnummer"))
        listed = hashes.get(number)
        path = xml_cache_path(output_dir, number) if number else None
        if not listed or path is None or not path.is_file():
            continue
        data = path.read_bytes()
        # Strictly, as the fetch decodes it: only a damaged file fails here, and
        # hashing it with replacement characters would fetch it on every run.
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CachedReportError(
                f"{path}, the cached XML of {number}, is not valid UTF-8 ({exc})", [number],
                fix=f"Fix: delete {path}, run --fetch-xml, then run the backfill again") from exc
        read = protocol.get("xml_sha256")
        # A run stopped between writing the new XML and its report leaves a
        # report read from another file than the one cached.
        if read and read != dip.xml_source_sha256(text):
            replaced.add(number)
        elif hashlib.md5(data).hexdigest() != listed:
            (deferred if _fetched_lately_under(protocol, listed, now) else replaced).add(number)
    return replaced, deferred


def unacquirable_lines(
    held: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    replaced: Collection[str],
    acquiring: list[dict[str, Any]],
    deferred: Collection[str] = (),
    also_left: list[dict[str, Any]] = (),
) -> list[str]:
    """What a backfill says of the sittings it leaves because no acquisition
    closes their gap, one line per cause, read from each cached report: a cut
    Protokoll file (E16), withheld units (ADR 0005), or an XML head without a
    sitting time. Of the cut files it adds the ``replaced`` ones among the
    sittings the run is ``acquiring``, and the ``deferred`` ones among those it
    leaves (``replaced_cut_files``): the ``held`` sittings and the ``also_left``
    ones, which a vote gap holds back and which the other lines do not sort."""
    summaries = {
        normalized_document_number(((entry.get("report") or {}).get("protocol") or {}).get("dokumentnummer")):
            (entry.get("report") or {}).get("validation_summary") or {}
        for entry in entries
    }
    groups: dict[str, list[str]] = {"cut": [], "withheld": [], "times": []}
    for protocol in held:
        number = normalized_document_number(protocol.get("dokumentnummer"))
        summary = summaries.get(number) or {}
        # Every withheld unit holds its sitting back (ADR 0005), whatever it would be.
        cause = "cut" if summary.get("protocol_cut") else "withheld" if summary.get("withheld_unit_count") else "times"
        groups[cause].append(number)
    lines = []
    if groups["cut"]:
        lines.append(f"[backfill] leaving {len(groups['cut'])} sitting(s) whose Protokoll file stops partway (E16): "
                     f"only a file the Bundestag replaces closes them ({_first_numbers(groups['cut'], 12)}).")
    if groups["withheld"]:
        lines.append(f"[backfill] leaving {len(groups['withheld'])} sitting(s) held back only by withheld units (ADR 0005): "
                     "a parser rule or the reviewed list releases them (--offline --repersist), not a backfill.")
    if groups["times"]:
        lines.append(f"[backfill] leaving {len(groups['times'])} sitting(s) whose XML prints no start or end time: "
                     f"laengste-sitzung cannot judge them ({_first_numbers(groups['times'], 12)}).")
    left_for_votes = [normalized_document_number(protocol.get("dokumentnummer")) for protocol in also_left]
    waiting = {number for number in [*groups["cut"], *left_for_votes] if number in deferred}
    waits = sorted(waiting, key=lambda number: _document_number_order(number))
    if waits:
        lines.append(f"[backfill] not fetching {len(waits)} cut sitting(s) again yet: their last fetch, made while DIP "
                     "listed the same hash, gave a file with another one; the first backfill "
                     f"{CUT_REFETCH_DAYS} days after that fetch tries again ({_first_numbers(waits, 12)}).")
    acquired = {normalized_document_number(p.get("dokumentnummer")) for p in acquiring}
    again = sorted(set(replaced) & acquired, key=_document_number_order)
    if again:
        lines.append(f"[backfill] acquiring {len(again)} cut sitting(s) again: DIP lists their XML with another hash "
                     "now, so the file may have been replaced, or the report was read from another file than the cached "
                     f"one ({_first_numbers(again, 12)}).")
    return lines


def backfill_scope_lines(
    catalog: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    selected: list[dict[str, Any]],
    wahlperiode: int | None,
) -> list[str]:
    """What a backfill judges before it acquires anything: the range (from the v1
    floor or the earliest stored sitting, whichever is earlier) and the selected
    sittings per Wahlperiode."""
    stored = [str(((entry.get("report") or {}).get("protocol") or {}).get("datum") or "")[:10] for entry in entries]
    starts = [day for day in [v1_coverage_floor(catalog), *stored] if day]
    newest = max((str(p.get("datum") or "")[:10] for p in catalog if p.get("datum")), default="")
    per_wp: dict[int, int] = {}
    for protocol in selected:
        number = wahlperiode_of(protocol)
        if number is not None:
            per_wp[number] = per_wp.get(number, 0) + 1
    counts = ", ".join(f"WP {number}: {count}" for number, count in sorted(per_wp.items())) or "none"
    scope = f"WP {wahlperiode} only" if wahlperiode else "every Wahlperiode"
    return [
        f"[backfill] judged from {min(starts) if starts else '?'} to {newest or '?'} "
        f"(v1 coverage from WP {V1_FIRST_WAHLPERIODE}); scope: {scope}",
        f"[backfill] selected per Wahlperiode: {counts}",
    ]


COVERAGE_EXCLUSIONS_FILENAME = "coverage-exclusions.json"

#: Why a sitting stays out whole (gate step 4, ADR 0005), with the German text
#: DATA.md and the Daten page give. Under the bar only a source defect or a
#: defect that cannot be narrowed to single Reden keeps a sitting out for good;
#: the two awaiting codes name sittings on their way back.
EXCLUSION_REASONS: dict[str, str] = {
    "source_defect": "Fehler der Quelle, der die ganze Sitzung betrifft",
    "not_narrowable": "Ein Fehler, der sich nicht auf einzelne Reden eingrenzen lässt",
    "awaiting_rule": "Wartet auf eine vom Eigentümer bestätigte Parserregel",
    "awaiting_acquisition": "Wartet auf den Abruf ihrer DIP-Daten (Abstimmungen, Tagesordnungspunkte, Verknüpfungen)",
}


#: The codes that may keep a sitting out of a published release (ADR 0005,
#: "Coverage and the bar"). An allow-list, so a code added later is refused by
#: the release until someone adds it here on purpose.
FINAL_EXCLUSION_REASONS = ("source_defect", "not_narrowable")


class CoverageExclusionsError(Exception):
    """The exclusion record (D2) cannot be read. ``main`` reads it before any
    work and prints this instead of a traceback; the record is hand-editable."""


def coverage_exclusions_readable(output_dir: Path) -> bool:
    """False, after printing the error line, when ``main`` must stop because the
    exclusion record cannot be read; checked once before a path that reads it."""
    try:
        load_coverage_exclusions(output_dir)
    except CoverageExclusionsError as exc:
        print(f"error: {exc}. Fix: repair the file, then re-run.", file=sys.stderr)
        return False
    return True


def load_coverage_exclusions(output_dir: Path) -> list[dict[str, Any]]:
    """The reviewed sittings of ``--exclude-document-number`` kept out of the
    store (D2), oldest first; empty when the record does not exist. Raises
    CoverageExclusionsError for a record that is not ``{"exclusions": [...]}``
    with a ``document_number``, a ``reason`` from ``EXCLUSION_REASONS`` and a
    nonblank ``reason_detail`` on every entry (gate step 4: a bare "excluded"
    says nothing about why a sitting is missing)."""
    path = output_dir / "data" / COVERAGE_EXCLUSIONS_FILENAME
    shape = ('it must read {"exclusions": [{"document_number": "21/7", "reason": "<code>", "reason_detail": "<why>", ...}, ...]} '
             f"with reason one of {', '.join(EXCLUSION_REASONS)} (docs/adr/0005-withhold-refused-reden.md)")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    # ValueError covers JSONDecodeError, UnicodeDecodeError and an integer past the digit limit.
    except (OSError, ValueError, RecursionError) as exc:
        raise CoverageExclusionsError(f"{path} cannot be read ({exc}); {shape}") from exc
    entries = payload.get("exclusions") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        raise CoverageExclusionsError(f"{path} has no exclusions list; {shape}")
    for position, entry in enumerate(entries, 1):
        number = entry.get("document_number") if isinstance(entry, dict) else None
        if not isinstance(number, str) or not number.strip():
            raise CoverageExclusionsError(f"{path}: exclusion {position} has no document_number; {shape}")
        reason = entry.get("reason")
        if not isinstance(reason, str) or reason not in EXCLUSION_REASONS:
            raise CoverageExclusionsError(f"{path}: exclusion {number} has reason {entry.get('reason')!r}; {shape}")
        detail = entry.get("reason_detail")
        if not isinstance(detail, str) or not detail.strip():
            raise CoverageExclusionsError(f"{path}: exclusion {number} has no reason_detail; {shape}")
    return entries


def recorded_exclusions(output_dir: Path) -> set[str]:
    """The document numbers the exclusion record lists (D2), normalized."""
    return {normalized_document_number(entry.get("document_number")) for entry in load_coverage_exclusions(output_dir)}


def without_recorded_exclusions(output_dir: Path, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cached entries minus the sittings the exclusion record lists (D2). An
    offline run passes no list, and a report cached before its sitting was
    listed is still on disk; the record keeps it out of the store."""
    recorded = recorded_exclusions(output_dir)
    return [
        entry for entry in entries
        if normalized_document_number((entry["report"].get("protocol") or {}).get("dokumentnummer")) not in recorded
    ]


# R2 (A4): until every page reads the store, a build renders from the store and
# the cached reports side by side, so both must hold the same sittings. An online
# run writes report JSON before its staged rebuild, so a failed rebuild leaves a
# report with no store row; require_current_speech_rules only sees sittings the
# store already holds. Matched on the protocol id, the key persist and the
# rebuild's missing-evidence check use.
# What the offline render adds to a coverage refusal (A4 slice 0 review, d): an
# online update into the same directory writes its reports before its staged
# rebuild swaps the store, and its exclusion record right after, so a render in
# between sees a gap the update is about to close. The writer lock covers each write,
# not the fetches between them, so a lock probe would miss most of that window.
CONCURRENT_UPDATE_NOTE = (
    "If an online update into this directory is still running, wait for it to finish, then re-run: "
    "it writes its reports before it replaces the store and its exclusions right after."
)


def store_coverage_gap(
    store: sqlite3.Connection, entries: list[dict[str, Any]], *, excluded: Collection[str] = (), limit: int = 5
) -> str | None:
    """None when ``entries`` (the cached reports minus the ``excluded`` document
    numbers, the recorded exclusions) and the store's ``protocols`` name the same
    sittings; otherwise the refusal, naming up to ``limit`` sittings per case and
    the repair. A stored sitting that is excluded is its own case: the record was
    edited by hand (an online run writes it only after its rebuild), and a
    repersist drops the sitting."""
    reported: dict[str, str] = {}
    for entry in entries:
        protocol = entry["report"].get("protocol") or {}
        protocol_id = pulse_store.clean(protocol.get("id")) or ""
        reported[protocol_id] = normalized_document_number(protocol.get("dokumentnummer")) or protocol_id
    stored = {protocol_id: document_number for protocol_id, document_number in store.execute("SELECT id, document_number FROM protocols")}

    def named(labels: list[str]) -> str:
        shown = ", ".join(sorted(labels)[:limit])
        return shown + (f" and {len(labels) - limit} more" if len(labels) > limit else "")

    excluded_numbers = {normalized_document_number(number) for number in excluded}
    not_stored = [reported[key] for key in reported.keys() - stored.keys()]
    extra = [stored[key] for key in stored.keys() - reported.keys()]
    still_stored = [number for number in extra if normalized_document_number(number) in excluded_numbers]
    not_reported = [number for number in extra if normalized_document_number(number) not in excluded_numbers]
    if not not_stored and not extra:
        return None
    parts = []
    if not_stored:
        parts.append(
            f"{len(not_stored)} cached report(s) are not in the store ({named(not_stored)}). "
            "Fix: run --offline --repersist to rebuild the store from the cached reports. If that refuses a report, "
            "follow the Fix it prints. A cached report the store does not hold can instead be moved out of data/, "
            "and any sitting can be kept out with --exclude-document-number in an online run."
        )
    if not_reported:
        parts.append(
            f"{len(not_reported)} stored sitting(s) have no cached report ({named(not_reported)}). "
            "Fix: restore their reports in OUTPUT_DIR/data (or exclude the sittings with --exclude-document-number "
            "in an online run), then run --offline --repersist."
        )
    if still_stored:
        parts.append(
            f"{len(still_stored)} sitting(s) recorded as excluded are still in the store ({named(still_stored)}). "
            "Fix: run --offline --repersist, which drops them from the store."
        )
    return "the store and the cached reports cover different sittings. " + " ".join(parts)


def update_coverage_exclusions(
    output_dir: Path, excluded: list[dict[str, Any]], stored: list[dict[str, Any]], *, included: set[str] = frozenset(),
    reason: str | None = None, reason_detail: str | None = None,
) -> None:
    """Record each sitting this run excluded (D2) and drop a sitting the run
    took back with --include-document-number or the store now holds. Untouched
    when none of that happened, so a build without exclusions writes no file."""
    entries = {entry["document_number"]: entry for entry in load_coverage_exclusions(output_dir)}
    before = dict(entries)
    for number in included:
        entries.pop(number, None)
    for entry in stored:
        protocol = (entry.get("report") or {}).get("protocol") or {}
        entries.pop(normalized_document_number(protocol.get("dokumentnummer")), None)
    for protocol in excluded:
        number = normalized_document_number(protocol.get("dokumentnummer"))
        if number not in entries:
            if reason not in EXCLUSION_REASONS or not (reason_detail or "").strip():
                raise CoverageExclusionsError(
                    f"exclusion {number} needs --exclusion-reason (one of {', '.join(EXCLUSION_REASONS)}) and --exclusion-detail")
            entries[number] = {
                "document_number": number,
                "date": str(protocol.get("datum") or "")[:10],
                "reason": reason,
                "reason_detail": reason_detail.strip(),
                "recorded_at": dip.utc_now(),
            }
    if entries == before:
        return
    path = output_dir / "data" / COVERAGE_EXCLUSIONS_FILENAME
    # A hand-written entry may lack its date.
    ordered = sorted(entries.values(), key=lambda entry: (str(entry.get("date") or ""), entry["document_number"]))
    dip.write_text_atomic(path, json.dumps({"exclusions": ordered}, ensure_ascii=False, indent=2) + "\n")


def acquisition_summary_lines(
    protocols: list[dict[str, Any]], *, dip_stopped: str | None = None
) -> tuple[list[str], bool]:
    """The end-of-run summary of the sittings this run tried and did not acquire,
    by reason, and whether any of them should fail the run: every skip does
    except a sitting on the reviewed exclusion list."""
    by_reason: dict[str, list[str]] = {}
    for protocol in protocols:
        for reason in protocol.get("dossier_failure_reasons") or []:
            by_reason.setdefault(reason, []).append(normalized_document_number(protocol.get("dokumentnummer")))
    if not by_reason:
        return [], False
    skipped = sorted({number for numbers in by_reason.values() for number in numbers})
    lines = [f"[summary] {len(skipped)} of {len(protocols)} sitting(s) not acquired:"]
    for reason, numbers in sorted(by_reason.items()):
        lines.append(f"  {reason}: {', '.join(numbers)}")
    failing = by_reason.keys() - {"excluded"}
    if dip_stopped:
        lines.append(
            f"  DIP stopped answering ({dip_stopped}); the run asked it nothing more, so the sittings after "
            "the stop were not tried. DIP's block lasts hours: wait before re-running."
        )
    if "source_refused" in failing:
        lines.append(
            "  Fix: source_refused keeps the cached report; the \"Refused\" line of the sitting above says what the build "
            "does not accept. Re-running helps only once the parser, a reviewed list or the published file has changed."
        )
    if failing - {"source_refused"}:
        lines.append("  Fix: re-run the same command once DIP answers; acquired sittings are kept.")
    return lines, bool(failing)


def _first_numbers(numbers: list[str], limit: int = 3) -> str:
    shown = ", ".join(numbers[:limit])
    return f"{shown}, …" if len(numbers) > limit else shown


# What keeps facts periods from being complete, printed on every build that
# ran the engine: the periods, the sittings behind them, and the exact command
# that acquires them.
def format_incomplete_report(
    report: dict[str, Any],
    *,
    output_dir: Path,
    catalog_protocols: list[dict[str, Any]],
    vote_scan_pages: int,
    shown_periods: int = 6,
) -> list[str]:
    periods = report.get("incomplete_periods") or []
    gaps = report.get("sitting_gaps") or {}
    if not periods and not gaps:
        return []
    has_xml = {
        normalized_document_number(protocol.get("dokumentnummer")): bool(protocol_xml_url(protocol))
        for protocol in catalog_protocols
    }
    weeks = [period for period in periods if period["period_kind"] == "week"]
    months = [period for period in periods if period["period_kind"] == "month"]
    missing = [number for number, gap in gaps.items() if gap["reasons"].get("dossier") == "not_persisted"]
    waiting = [number for number in missing if not has_xml.get(number, True)]
    partial = {number: gap for number, gap in gaps.items() if "dossier" not in gap["reasons"]}
    redated = [number for number, gap in gaps.items() if gap["reasons"].get("dossier") == "date_changed"]
    # A scan that ran out of pages is only fixed by a wider scan, so the fix
    # below raises the budget and judges what it would reach at that budget.
    exhausted = any("scan_budget_exhausted" in reason for gap in partial.values() for reason in gap["reasons"].values())
    raised_pages = max(2 * vote_scan_pages, vote_scan_pages + 30) if exhausted and vote_scan_pages else vote_scan_pages
    structural = [number for number, gap in gaps.items() if _structural_gap(gap, raised_pages)]
    withheld = [number for number, gap in gaps.items() if gap["reasons"].get("speeches") == facts.WITHHELD_REDEN]
    cut = [number for number, gap in gaps.items() if gap["reasons"].get("speeches") == facts.CUT_PROTOCOL]
    # The votes reasons of the structural line; a sitting that is structural
    # only for its withheld Reden gets the withheld line instead.
    vote_structural = [number for number in structural if _acquirable_reasons(gaps[number])]
    no_xml = [number for number in gaps if not has_xml.get(number, True)]
    acquirable = [number for number in gaps if number not in no_xml and number not in structural]
    lines = [
        f"warning: [facts] {len(weeks)} weeks and {len(months)} months are incomplete: "
        "a period counts as complete only with every sitting DIP lists, fully acquired."
    ]
    if missing:
        lines.append(f"  {len(missing)} listed sittings are not in the store: {_first_numbers(missing, 12)}")
    if waiting:
        lines.append(f"  not acquirable yet (DIP has no XML for them): {', '.join(waiting)}")
    if vote_structural:
        lines.append(
            f"  {len(vote_structural)} sittings a backfill cannot fix now: roll-call votes no agenda item claims (they need "
            f"a better match rule), a scan budget already used, or a list "
            f"that may not have caught up yet ({_first_numbers(vote_structural, 12)})"
        )
    if withheld:
        lines.append(
            f"  {len(withheld)} sittings hold withheld units (ADR 0005): a parser rule or the reviewed list "
            f"releases them, not a backfill ({_first_numbers(withheld, 12)})"
        )
    if cut:
        lines.append(
            f"  {len(cut)} sittings hold a Protokoll file that stops partway (E16): only a replaced file closes them, "
            f"not a backfill ({_first_numbers(cut, 12)})"
        )
    if redated:
        lines.append(f"  DIP dates {len(redated)} stored sittings differently now: {_first_numbers(redated, 12)}")
    if partial:
        counts = Counter(
            f"{domain}: {reason}" for gap in partial.values() for domain, reason in sorted(gap["reasons"].items())
        )
        lines.append(f"  {len(partial)} sittings are in the store but not fully acquired:")
        lines.extend(f"    {label} ({count}×)" for label, count in counts.most_common())
    for label, group in (("weeks", weeks), ("months", months)):
        if not group:
            continue
        newest = sorted(group, key=lambda period: period["period_key"], reverse=True)[:shown_periods]
        rendered = []
        for period in newest:
            lost = [s["document_number"] for s in period["sittings"] if "dossier" in s["reasons"]]
            weak = [s["document_number"] for s in period["sittings"] if "dossier" not in s["reasons"]]
            detail = "; ".join(
                part
                for part in (
                    f"missing {_first_numbers(lost)}" if lost else "",
                    f"incomplete {_first_numbers(weak)}" if weak else "",
                )
                if part
            )
            rendered.append(f"{period['period_key']} ({detail})")
        more = f" (newest {len(newest)} of {len(group)})" if len(group) > len(newest) else ""
        lines.append(f"  incomplete {label}{more}: {'; '.join(rendered)}")
    if acquirable:
        command = f"python3 scripts/build_site.py --output-dir {shlex.quote(str(output_dir))} --backfill-incomplete"
        vote_gaps = any("votes" in gap["reasons"] for gap in gaps.values())
        if vote_scan_pages == 0 and vote_gaps:
            # Votes are switched off in this build's configuration; an
            # explicit --enrich lifts a config veto (not --no-votes).
            command += " --enrich votes"
        elif exhausted:
            command += f" --vote-scan-pages {raised_pages}"
        lines.append(f"  Fix: {command}   (acquires {len(acquirable)} sittings; every other cached dossier is kept)")
    else:
        lines.append("  Fix: none available now; run an online update once DIP publishes the missing protocols")
    lines.append("  Docs: README.md#backfill-incomplete-sittings")
    return lines


# Decide which of the fetched protocols get a full dossier page.
#
#   detail_limit  < 0  -> none (catalog-only build)
#   detail_limit == 0  -> every protocol that has an XML URL
#   detail_limit  > 0  -> the first N protocols that have an XML URL
#   detail_limit is None -> no cap (used for explicitly requested dossiers)
#
# Protocols without fundstelle.xml_url are skipped with a warning because the
# extraction pipeline has nothing to read for them.
def protocols_for_detail_pages(protocols: list[dict[str, Any]], detail_limit: int | None) -> list[dict[str, Any]]:
    if detail_limit is not None and detail_limit < 0:
        return []
    selected: list[dict[str, Any]] = []
    for protocol in protocols:
        if protocol_xml_url(protocol):
            selected.append(protocol)
            if detail_limit is not None and detail_limit > 0 and len(selected) >= detail_limit:
                break
            continue
        print(
            f"warning: Skipping dossier for {protocol_label(protocol)} because fundstelle.xml_url is missing.",
            file=sys.stderr,
        )
    return selected


# ---------------------------------------------------------------------------
# Linking people to abgeordnetenwatch.de profiles
#
# Roll-call vote data from bundestag.de only carries a display name, so the
# surname has to be recovered heuristically before it can be matched against a
# profile. These two sets drive that heuristic.
# ---------------------------------------------------------------------------


# Lowercase nobiliary particles and connectors that belong to the surname
# ("von der Leyen", "van Aken") and must not be mistaken for a first name.
_VOTE_MEMBER_NAME_PARTICLES = {
    "auf",
    "da",
    "das",
    "de",
    "del",
    "den",
    "der",
    "di",
    "dos",
    "du",
    "la",
    "le",
    "ten",
    "ter",
    "und",
    "van",
    "vom",
    "von",
    "zu",
    "zum",
    "zur",
}

# Academic titles that are stripped from the front of a name before splitting.
_VOTE_MEMBER_TITLES = {"dr", "prof", "professor"}


def _vote_member_name_parts(name: Any) -> tuple[str | None, str | None]:
    """Conservative first/last split for Bundestag roll-call member names."""
    # Normalise whitespace (including NBSP) and drop a trailing ", MdB ..." tail.
    text = " ".join(str(name or "").replace("\xa0", " ").split()).strip()
    text = re.sub(r",\s*MdB\b.*$", "", text, flags=re.I).strip()
    if not text:
        return None, None
    # "Nachname, Vorname" is unambiguous - take it as given.
    if "," in text:
        last, first = (part.strip() for part in text.split(",", 1))
        return first or None, last or None

    # Otherwise: strip leading titles and a trailing MdB marker, then walk
    # backwards over particles to find where the surname starts. Only the
    # surname is returned; guessing the first name from free text is not safe.
    tokens = text.split()
    while tokens and tokens[0].strip(".").casefold() in _VOTE_MEMBER_TITLES:
        tokens.pop(0)
    while tokens and tokens[-1].strip(",.").casefold() == "mdb":
        tokens.pop()
    if not tokens:
        return None, None

    start = len(tokens) - 1
    while start > 0 and tokens[start - 1].strip(".").casefold() in _VOTE_MEMBER_NAME_PARTICLES:
        start -= 1
    return None, " ".join(tokens[start:])


# Every list of an agenda item that holds speakers: Reden and Beiträge.
SPEAKER_LISTS = ("xml_speakers", "xml_speakers_first", "xml_contributions")


def speaker_identity(speaker: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(speaker.get("xml_redner_id") or ""),
        str(speaker.get("first_name") or ""),
        str(speaker.get("last_name") or ""),
    )


def speaker_profiles(item: dict[str, Any]) -> dict[tuple[str, str, str], Any]:
    """The abgeordnetenwatch profiles an agenda item's speakers carry, by identity."""
    profiles: dict[tuple[str, str, str], Any] = {}
    for key in SPEAKER_LISTS:
        for speech in item.get(key) or []:
            speaker = speech.get("speaker")
            if isinstance(speaker, dict) and "abgeordnetenwatch" in speaker:
                profiles[speaker_identity(speaker)] = speaker["abgeordnetenwatch"]
    return profiles


def profile_rede_id(protocol_id: Any, item: dict[str, Any], key: str, speech: dict[str, Any], position: int) -> str | None:
    """The rede id persist keys this occurrence's reviewed speaker by, so the
    profile check reads the review persist and the protocol page read: a Rede's
    whitespace-collapsed id or its synthetic one, a Beitrag's collapsed id or none.
    An ``xml_speakers_first`` entry carries no sequence: it is the ``xml_speakers``
    entry at the same position (the parser takes the first five Reden), whose
    sequence persist reads, so a withheld Rede before it cannot shift the id."""
    if key == "xml_contributions":
        return " ".join(str(speech.get("rede_id") or "").replace("\xa0", " ").split()) or None
    sequence = speech.get("sequence")
    if key == "xml_speakers_first":
        full = item.get("xml_speakers") or []
        if position <= len(full) and full[position - 1].get("rede_id") == speech.get("rede_id"):
            sequence = full[position - 1].get("sequence")
    return speech_rede_id(protocol_id, source_index(item.get("index")), int(sequence or position), speech.get("rede_id"))


def attach_speaker_profiles(
    item: dict[str, Any],
    profiles: dict[tuple[str, str, str], Any],
    by_redner_id: dict[str, Any] | None = None,
    protocol_id: Any = None,
) -> None:
    """Give the speakers of an agenda item the profile a cached one of the same
    identity carried, where they have none yet; else the profile any cached report
    resolved for the same Redner-ID (``by_redner_id``), where that profile is this
    occurrence's (``registry.redner_id_profile_reaches``: under a shared id, only
    the reviewed profile owner's occurrences)."""
    for key in SPEAKER_LISTS:
        for position, speech in enumerate(item.get(key) or [], start=1):
            speaker = speech.get("speaker")
            if not isinstance(speaker, dict) or "abgeordnetenwatch" in speaker:
                continue
            identity = speaker_identity(speaker)
            redner_id = derive.first_redner_id(speaker.get("xml_redner_id"))
            if identity in profiles:
                speaker["abgeordnetenwatch"] = copy.deepcopy(profiles[identity])
            elif (by_redner_id and redner_id in by_redner_id
                  and registry.redner_id_profile_reaches(speaker, protocol_id, profile_rede_id(protocol_id, item, key, speech, position))):
                speaker["abgeordnetenwatch"] = copy.deepcopy(by_redner_id[redner_id])


def budget_drucksachen(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The Drucksachen the cached reports hold of the budget laws and what DIP says was beraten with them, each
    Vorgang's from the newest sitting that has any, in the shape of ``dip_cache.stored_vorgaenge``. That cache holds no
    Vorgang of the newest Wahlperiode, so for its budgets a replay reads here what an online run was told."""
    found: dict[str, dict[str, Any]] = {}
    for entry in sorted(entries, key=entry_sort_key):
        report = entry["report"]
        positions = (report.get("api_records") or {}).get("vorgangspositionen") or []
        laws = {str(position.get("vorgang_id")) for position in positions if dip.noted_budget_debates(position)}
        if not laws:
            continue
        wanted = dip.position_vorgang_ids([position for position in positions if str(position.get("vorgang_id")) in laws])
        held: dict[str, list[dict[str, Any]]] = {}
        for item in report.get("agenda_items") or []:
            for doc in (item.get("api") or {}).get("linked_drucksachen") or []:
                if str(doc.get("vorgang_id")) in wanted:
                    held.setdefault(str(doc["vorgang_id"]), []).append(doc)
        for vorgang_id, docs in held.items():
            found[vorgang_id] = {"drucksachen": dip.unique_by(docs, ("vorgang_id", "dokumentnummer", "url"))}
    return found


def redner_id_profiles(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Redner-ID -> the abgeordnetenwatch profile the cached reports resolved for
    it, taken only from an occurrence whose profile may follow its Redner-ID
    (``registry.redner_id_profile_reaches``). Within an item the last occurrence
    of a speaker identity counts, across items and reports the first."""
    by_redner_id: dict[str, Any] = {}
    for entry in entries:
        report = entry["report"]
        protocol_id = (report.get("protocol") or {}).get("id")
        for item in [report, *(report.get("agenda_items") or [])]:
            found: dict[tuple[str, str, str], Any] = {}
            for key in SPEAKER_LISTS:
                for position, speech in enumerate(item.get(key) or [], start=1):
                    speaker = speech.get("speaker")
                    if (isinstance(speaker, dict) and "abgeordnetenwatch" in speaker
                            and registry.redner_id_profile_reaches(speaker, protocol_id, profile_rede_id(protocol_id, item, key, speech, position))):
                        found[speaker_identity(speaker)] = speaker["abgeordnetenwatch"]
            for identity, profile in found.items():
                redner_id = derive.first_redner_id(identity[0])
                if redner_id and isinstance(profile, dict) and profile.get("id") is not None:
                    by_redner_id.setdefault(redner_id, profile)
    return by_redner_id


def enrich_report_with_profiles(report: dict[str, Any], resolver: Any | None) -> None:
    """Attach abgeordnetenwatch profile links to speakers and vote members.

    Each speaker dict gains an ``abgeordnetenwatch`` key holding the resolved
    profile (or ``None`` when no confident match exists). xml_speakers and
    xml_speakers_first share speaker objects for the first speeches, so the
    presence check keeps each speaker resolved at most once. The speakers of
    xml_contributions (Beiträge) are resolved the same way, so one Person's
    Reden and Beiträge carry the same profile and so one identity. Roll-call vote
    members use the same name+party resolver path with a conservative surname
    heuristic because Bundestag vote data only exposes a display name.
    """
    if resolver is None:
        return
    for item in [report, *(report.get("agenda_items") or [])]:
        for key in SPEAKER_LISTS:
            for speech in item.get(key) or []:
                speaker = speech.get("speaker")
                if not isinstance(speaker, dict) or "abgeordnetenwatch" in speaker:
                    continue
                if key == "xml_contributions" and not speaker.get("xml_redner_id"):
                    continue  # a question whose asker never speaks: a name only
                # A merged record's <redner id> holds two ids ("11005217
                # 999990074", docs/source-errors.md C2); the first is the person,
                # as in the reparse carry-over and the store.
                speaker["abgeordnetenwatch"] = resolver.resolve(
                    ext_id=derive.first_redner_id(speaker.get("xml_redner_id")),
                    first_name=speaker.get("first_name"),
                    last_name=speaker.get("last_name"),
                    fraktion=speaker.get("fraktion"),
                )
    for _, vote in derive.iter_report_votes(report):
        for member in vote.get("members") or []:
            if not isinstance(member, dict) or "abgeordnetenwatch" in member:
                continue
            first_name, last_name = _vote_member_name_parts(member.get("name"))
            member["abgeordnetenwatch"] = (
                resolver.resolve(
                    first_name=first_name,
                    last_name=last_name,
                    fraktion=member.get("faction"),
                )
                if last_name
                else None
            )


# Handle --dossier-document-number: force these sittings to get a dossier even
# when the catalog fetch or --detail-limit would not have selected them, without
# narrowing the catalog itself.
def add_explicit_dossier_protocols(
    client: dip.ApiClient,
    protocols: list[dict[str, Any]],
    detail_protocols: list[dict[str, Any]],
    document_numbers: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not document_numbers:
        return protocols, detail_protocols

    # Index what we already have so an explicitly requested sitting is only
    # fetched from the API when it is genuinely missing.
    protocols_by_number = {
        normalized_document_number(protocol.get("dokumentnummer")): protocol for protocol in protocols
    }
    detail_by_number = {
        normalized_document_number(protocol.get("dokumentnummer")): protocol for protocol in detail_protocols
    }

    for document_number in document_numbers:
        document_number = normalized_document_number(document_number)
        if not document_number:
            continue
        protocol = protocols_by_number.get(document_number)
        if protocol is None:
            protocol = fetch_protocol_by_document_number(client, document_number)
            protocols.append(protocol)
            protocols_by_number[document_number] = protocol
        if document_number not in detail_by_number:
            detail_protocols.append(protocol)
            detail_by_number[document_number] = protocol

    return sorted(protocols, key=protocol_sort_key, reverse=True), detail_protocols


# ---------------------------------------------------------------------------
# Reading and writing dossier files
#
# Every dossier exists as two files that share one slug:
#   data/plenarprotokoll-<slug>.json   the intermediate report (source of truth
#                                      for rebuilds and for the SQLite store)
#   protocols/plenarprotokoll-<slug>.html   the rendered dossier page
# ---------------------------------------------------------------------------


# The sitting's Plenarprotokoll XML as fetched, kept so a rule change in the
# parser needs --offline --repersist and no re-fetch.
def xml_cache_path(output_dir: Path, document_number: str) -> Path:
    return output_dir / "data" / "xml" / f"plenarprotokoll-{slugify_document_number(document_number)}.xml"


def report_paths(output_dir: Path, document_number: str) -> tuple[Path, Path, str]:
    slug = slugify_document_number(document_number)
    return (
        output_dir / "data" / f"plenarprotokoll-{slug}.json",
        output_dir / "protocols" / f"plenarprotokoll-{slug}.html",
        slug,
    )


# Persist one dossier: the JSON report plus its HTML page. The page itself is
# rendered by the sibling module render_html; mp_lookup lets speaker
# names in it link to the Abgeordnete profile pages.
def write_report_files(
    report: dict[str, Any],
    output_dir: Path,
    mp_lookup: dict[str, str] | None = None,
    features: Selection | None = None,
    *,
    include_dev_view: bool = False,
    database_page_href: str | None = None,
    vorgang_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    features = publication_selection()
    protocol = report.get("protocol") or {}
    document_number = normalized_document_number(protocol.get("dokumentnummer"))
    report_path, page_path, slug = report_paths(output_dir, document_number)
    rendered = pulse_html.render_html(
        report, features=features, mp_lookup=mp_lookup,
        include_dev_view=include_dev_view, database_page_href=database_page_href,
        vorgang_cache=vorgang_cache,
    )
    dip.write_text_atomic(report_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    dip.write_text_atomic(page_path, rendered)
    return {
        "report": report,
        "report_path": report_path,
        "page_path": page_path,
        "slug": slug,
    }


# Load a previously built report for this sitting, if one is on disk. Used both
# to reuse LLM summaries and to report "Refreshing" vs "Downloading" in the
# progress log.
def load_existing_report(output_dir: Path, protocol: dict[str, Any]) -> dict[str, Any] | None:
    document_number = normalized_document_number(protocol.get("dokumentnummer"))
    if not document_number:
        return None
    report_path, _, _ = report_paths(output_dir, document_number)
    if not report_path.exists():
        return None
    try:
        return json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        print(f"warning: Could not reuse existing dossier report {report_path}: {exc}", file=sys.stderr)
        return None


class CachedReportError(Exception):
    """A cached dossier report that a strict load could not read. ``numbers``
    names the sittings to re-fetch where they are known, so the printed fix can
    name the command; ``fix`` replaces that fix where a re-fetch is not the
    remedy (``cached_report_fix``)."""

    def __init__(self, message: str, numbers: list[str] | tuple[str, ...] = (), *, fix: str | None = None) -> None:
        super().__init__(message)
        self.numbers = [number for number in numbers if number]
        self.fix = fix


# What a build prints when a cached report stops it before any dossier is
# fetched, so the online update that would re-fetch the sitting cannot run
# either. A plain update re-fetches only the newest sittings, hence the flag.
CACHED_REPORT_FIX = (
    "Fix: move that report out of data/, then re-fetch its sitting with an online update "
    "and --document-number <its number>"
)


def cached_report_fix(exc: CachedReportError) -> str:
    """The error's own fix, else CACHED_REPORT_FIX with the refused reports'
    own numbers filled in."""
    if exc.fix:
        return exc.fix
    if not exc.numbers:
        return CACHED_REPORT_FIX
    flags = " ".join(f"--document-number {number}" for number in exc.numbers)
    if len(exc.numbers) == 1:
        return f"Fix: move that report out of data/, then re-fetch its sitting with an online update and {flags}"
    return f"Fix: move those reports out of data/, then re-fetch their sittings with an online update and {flags}"


def fix_sentence(fix: str) -> str:
    """A fix as one sentence: a typed fix of ``reparse_cached_xml`` already ends
    in a period, the default ones do not."""
    return fix if fix.endswith(".") else f"{fix}."


# A --backfill-incomplete run stopped by a cached report: parse_args refuses
# --document-number beside --backfill-incomplete, so a fix that names it says it
# is a run of its own. A re-run of the backfill acquires a sitting whose report
# was moved out only where incomplete_sitting_protocols selects it.
BACKFILL_DOCUMENT_NUMBER_NOTE = (
    "run --document-number as its own online update: it cannot be combined with --backfill-incomplete. "
    "A re-run of --backfill-incomplete acquires the sitting again only if it is from Wahlperiode 18 on, "
    "inside --protocol-wahlperiode, not excluded, and DIP lists its XML"
)


def backfill_report_fix(exc: CachedReportError) -> str:
    """``cached_report_fix`` for a --backfill-incomplete run: the same fix, plus
    BACKFILL_DOCUMENT_NUMBER_NOTE where it names --document-number."""
    fix = cached_report_fix(exc)
    return f"{fix} ({BACKFILL_DOCUMENT_NUMBER_NOTE})" if "--document-number" in fix else fix


# Collect cached dossiers from data/ for the given protocols (every online build
# keeps them all, and the offline render reads them). Reports whose sitting is
# not part of this build's catalog are ignored, and unreadable files are skipped
# with a warning instead of failing the build.
#
# ``strict`` is for a re-persist, which must not swap in a database built from
# fewer reports than the cache holds: an unreadable file raises instead.
def load_existing_detail_entries(
    output_dir: Path, protocols: list[dict[str, Any]], *, strict: bool = False,
    excluded: Collection[str] | None = None,
) -> list[dict[str, Any]]:
    """The cached dossier reports of the catalog's sittings. ``excluded`` is the
    exclusion list the caller drops (D2); an online run passes its own (the record
    plus --exclude-document-number, minus --include-document-number). Left out,
    it is the record on disk, read only when a duplicate or a shape error needs it."""
    excluded_numbers: set[str] | None = (
        None if excluded is None else {normalized_document_number(n) for n in excluded})

    def is_excluded(number: str) -> bool:
        nonlocal excluded_numbers
        if excluded_numbers is None:
            excluded_numbers = recorded_exclusions(output_dir)
        return number in excluded_numbers

    protocol_numbers = {normalized_document_number(protocol.get("dokumentnummer")) for protocol in protocols}
    entries: list[dict[str, Any]] = []
    identities = facts.CachedReportIdentities()
    data_dir = output_dir / "data"
    if not data_dir.exists():
        return entries

    for report_path in sorted(data_dir.glob("plenarprotokoll-*.json")):
        if report_path.name == "plenarprotokoll-catalog.json":
            continue
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if not isinstance(report, dict):
                raise ValueError("the top-level JSON value is not an object")
            if not isinstance(report.get("protocol") or {}, dict):
                raise ValueError("protocol must be an object")
            items = report.get("agenda_items", [])
            if not isinstance(items, list) or any(not isinstance(item, dict) or item.get("index") is None for item in items):
                raise ValueError("agenda_items must contain objects with integer source indices")
            # An index given as 3 or "3" is one item (stable_ids.source_index);
            # the file keeps the form it was written in.
            indexes = [source_index(item.get("index")) for item in items]
            if len(set(indexes)) != len(indexes):
                raise ValueError("agenda_items repeat a source index")
            for item in [report, *items]:
                for key in SPEAKER_LISTS:
                    units = item.get(key) or []
                    if not isinstance(units, list) or any(not isinstance(unit, dict) for unit in units):
                        raise ValueError(f"{key} must be a list of source units")
        except (OSError, ValueError) as exc:  # json.JSONDecodeError is a ValueError
            if strict:
                raise CachedReportError(f"{report_path} is unreadable: {exc}") from exc
            print(f"warning: Skipping unreadable dossier report {report_path}: {exc}", file=sys.stderr)
            continue
        protocol = report.get("protocol") or {}
        document_number = normalized_document_number(protocol.get("dokumentnummer"))
        if strict and not document_number:
            raise CachedReportError(f"{report_path} has no document number; restore source identity before replay")
        if not document_number or document_number not in protocol_numbers:
            continue
        # A second report of one sitting (a stray copy beside the canonical file),
        # or two sittings' reports under one DIP protocol id: nothing says which a
        # person meant, and merge_detail_entries, keyed by protocol id first, would
        # keep whichever sorts last. Raised on a lenient load too. A sitting on the
        # exclusion list is dropped by every caller, so a repeat is let through
        # only when every sitting it involves is excluded: a kept report carrying
        # an excluded sitting's id would still take that sitting's place.
        repeats = identities.repeats(report_path, document_number, protocol.get("id"))
        involved = facts.repeated_report_numbers(document_number, repeats)
        if repeats and not all(is_excluded(number) for number in involved):
            message = facts.repeated_report_message(report_path, document_number, repeats)
            if facts.repeats_a_protocol_id(document_number, repeats):
                excluded = [number for number in involved if is_excluded(number)]
                if excluded:
                    # An online update does not fetch an excluded sitting, so a re-fetch of both
                    # would not replace its report: it has to leave data/.
                    kept = [number for number in involved if number not in excluded]
                    flags = " ".join(f"--document-number {number}" for number in kept)
                    raise CachedReportError(
                        message, involved,
                        fix=f"Fix: move the report of the excluded {'sitting' if len(excluded) == 1 else 'sittings'} "
                            f"{', '.join(excluded)} out of data/ (an online update does not fetch an excluded sitting; "
                            "--include-document-number takes it back); move the "
                            f"{'report' if len(kept) == 1 else 'reports'} of the kept {'sitting' if len(kept) == 1 else 'sittings'} "
                            f"out too, then re-fetch only {'it' if len(kept) == 1 else 'them'} with an online update and {flags}")
                # Which report holds the wrong id or number cannot be told: re-fetch all.
                raise CachedReportError(message, involved)
            raise CachedReportError(
                message, [document_number],
                fix="Fix: keep the one report of that sitting in data/, under plenarprotokoll-<WP>-<Nr>.json, "
                    "and move the other out; then re-run")
        # Raised even on a lenient load, which would otherwise drop the whole
        # sitting with a warning; a report outside the catalog is never read.
        try:
            derive.require_vote_shape(report)
        except ValueError as exc:
            # A sitting on the exclusion list keeps its cached report and no caller
            # reads its shape; the record is read only when needed, so a malformed
            # record changes nothing for a load that has no duplicate or shape error.
            if not is_excluded(document_number):
                raise CachedReportError(f"{report_path}: {exc}", [document_number]) from exc
        else:
            # The rule's placement, never the one the file kept from an older rule:
            # a dossier rendered without a persist shows what the store holds.
            place_cached_votes(report)
        expected_report_path, page_path, slug = report_paths(output_dir, document_number)
        entries.append(
            {
                "report": report,
                "report_path": expected_report_path if expected_report_path.exists() else report_path,
                "page_path": page_path,
                "slug": slug,
            }
        )
    return entries


def load_cached_protocols(output_dir: Path) -> list[dict[str, Any]]:
    """Load the protocol catalog from disk, augmenting it with cached dossier
    reports so offline renders work even when the catalog was never written."""
    catalog_path = output_dir / "data" / facts.CATALOG_FILENAME
    protocols: list[dict[str, Any]] = []
    if catalog_path.exists():
        try:
            cached = json.loads(catalog_path.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and isinstance(cached.get("protocols"), list):
                protocols.extend(item for item in cached["protocols"] if isinstance(item, dict))
            else:
                print(
                    f"warning: Ignoring cached protocol catalog {catalog_path}: it predates the catalog format "
                    "completeness is judged against. Fix: run an online update.",
                    file=sys.stderr,
                )
        except (OSError, ValueError) as exc:  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
            print(f"warning: Could not read cached protocol catalog {catalog_path}: {exc}", file=sys.stderr)

    protocols_by_number = {
        normalized_document_number(protocol.get("dokumentnummer")): protocol
        for protocol in protocols
        if normalized_document_number(protocol.get("dokumentnummer"))
    }
    protocols_by_id = {str(protocol.get("id") or ""): protocol for protocol in protocols if protocol.get("id")}

    data_dir = output_dir / "data"
    for report_path in sorted(data_dir.glob("plenarprotokoll-*.json")) if data_dir.exists() else []:
        if report_path.name == "plenarprotokoll-catalog.json":
            continue
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
            print(f"warning: Skipping unreadable cached dossier {report_path}: {exc}", file=sys.stderr)
            continue
        protocol = report.get("protocol") if isinstance(report, dict) else None
        if not isinstance(protocol, dict):
            continue
        protocol_id = str(protocol.get("id") or "")
        document_number = normalized_document_number(protocol.get("dokumentnummer"))
        # A sitting is listed once, by its number (by its id when it has none). A
        # report with a new number under an id already listed is listed too, so
        # load_existing_detail_entries sees both and refuses them.
        listed = document_number in protocols_by_number if document_number else protocol_id in protocols_by_id
        if listed:
            continue
        protocols.append(protocol)
        if protocol_id:
            protocols_by_id.setdefault(protocol_id, protocol)
        if document_number:
            protocols_by_number[document_number] = protocol

    return sorted(protocols, key=protocol_sort_key, reverse=True)


def rebuild_cached_detail_pages(
    output_dir: Path,
    protocols: list[dict[str, Any]],
    mp_lookup: dict[str, str] | None = None,
    features: Selection | None = None,
    cached_entries: list[dict[str, Any]] | None = None,
    *,
    include_dev_view: bool = False,
    database_page_href: str | None = None,
    vorgang_cache: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Regenerate dossier HTML from cached JSON reports without API calls.

    Pass `cached_entries` when the caller already loaded them; the reports are
    large enough that a second parse of every file is noticeable.
    """
    if cached_entries is None:
        cached_entries = load_existing_detail_entries(output_dir, protocols)
    entries = []
    for entry in cached_entries:
        entries.append(
            write_report_files(
                entry["report"],
                output_dir,
                mp_lookup,
                features,
                include_dev_view=include_dev_view,
                database_page_href=database_page_href,
                vorgang_cache=vorgang_cache,
            )
        )
    return entries


# Combine cached and freshly generated dossiers into one list ordered like the
# catalog. Generated entries come last in the input, so they overwrite cached
# ones for the same sitting; the `seen` set keeps a sitting from appearing twice
# when it matches both by id and by document number.
def merge_detail_entries(
    protocols: list[dict[str, Any]],
    existing_entries: list[dict[str, Any]],
    generated_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    entries_by_id: dict[str, dict[str, Any]] = {}
    entries_by_number: dict[str, dict[str, Any]] = {}
    for entry in [*existing_entries, *generated_entries]:
        protocol = entry["report"].get("protocol") or {}
        protocol_id = str(protocol.get("id") or "")
        document_number = normalized_document_number(protocol.get("dokumentnummer"))
        if protocol_id:
            entries_by_id[protocol_id] = entry
        if document_number:
            entries_by_number[document_number] = entry

    merged: list[dict[str, Any]] = []
    seen: set[int] = set()
    for protocol in protocols:
        entry = entries_by_id.get(str(protocol.get("id") or "")) or entries_by_number.get(
            normalized_document_number(protocol.get("dokumentnummer"))
        )
        if entry and id(entry) not in seen:
            merged.append(entry)
            seen.add(id(entry))
    return merged


@dataclass(frozen=True)
class Rebuilt:
    """A staged rebuild that succeeded: whether the store file was replaced, and
    the facts engine's report for the store it built (computed on every rebuild,
    so the data pipeline never computes the facts a second time)."""
    replaced: bool
    facts_report: dict[str, Any]


class DatabaseRebuildError(Exception):
    """The staged rebuild failed (an unpersistable report, a registry, facts or SQLite
    error, missing cached evidence, a failed roster fetch or integrity check); the
    previous store stays."""


class StoreReplacedError(RuntimeError):
    """Another process replaced the store, or the output directory, after this
    build began to read; what the build read is older than what is there now."""


class StoreStamp:
    """Which store and output directory a build reads beside.

    A build reads caches and reports for minutes before it writes, and cannot hold
    the writer lock that long. So it takes a stamp before its first read and
    compares it in the same hold of the lock as each write. Every writer replaces
    the store by a rename (``_replace_store``) or exchanges the whole directory
    (``update_store.exchange``), so the file's device, inode, size and mtime, and
    the directory's inode, tell the old from the new. An online build that has saved
    reports but not yet rebuilt the store changes neither, so it goes unnoticed (TODOS).

    With ``--database-path`` outside the output directory an update of that
    directory holds another lock; there only the comparison protects, not the lock."""

    def __init__(self, database_path: Path, output_dir: Path) -> None:
        self._database_path, self._output_dir = Path(database_path).resolve(), Path(output_dir).resolve()
        self._store, self._directory = self._store_now(), self._directory_now()

    def _store_now(self) -> tuple[int, ...] | None:
        try:
            info = self._database_path.stat()
        except (FileNotFoundError, NotADirectoryError):
            return None
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    def _directory_now(self) -> tuple[int, int] | None:
        try:
            info = self._output_dir.stat()
        except (FileNotFoundError, NotADirectoryError):
            return None
        return info.st_dev, info.st_ino

    def require_unchanged(self) -> None:
        for path, then, now in ((self._database_path, self._store, self._store_now()),
                                (self._output_dir, self._directory, self._directory_now())):
            if then != now:
                raise StoreReplacedError(
                    f"{path} was replaced by another process while this build was running, so what the build had read "
                    "is older. The build stopped and left the new one as it is. Fix: run the same command again.")

    def renew(self) -> None:
        """After this build's own replacement of the store, still under the lock.
        The build never replaces the directory, so its stamp stays the first one."""
        self._store = self._store_now()

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        """The writer lock over an unchanged store. Neither blocking nor reentrant:
        no rebuild, facts engine or second ``locked`` inside. A lock directory that
        cannot be used is a RegistryError too, which main prints as one line."""
        with contextlib.ExitStack() as held:
            try:
                held.enter_context(registry.writer_lock(self._database_path))
            except OSError as exc:
                raise registry.RegistryError(str(exc)) from exc
            self.require_unchanged()
            yield


# What a failed data pipeline (export, facts, staged store write) raises: main
# reports each as one error: line and exit 1, offline and online alike.
PIPELINE_ERRORS = (RuntimeError, OSError, ValueError, json.JSONDecodeError, DatabaseRebuildError, sqlite3.Error)


# Columns holding when a row was written, not what it says. A re-persist that
# changes nothing but these has changed nothing (E9).
_TIMESTAMP_COLUMNS = frozenset({"created_at", "updated_at", "applied_at"})


def _read_roster_rows(database_path: Path) -> list[dict[str, Any]]:
    """Preserved roster biographies, read without migrating the existing store."""
    if not database_path.exists():
        return []
    previous = facts.open_readonly(database_path)
    try:
        columns = {row[1] for row in previous.execute("PRAGMA table_info(mps)")}
        if "is_mdb" not in columns:
            return []
        roster_records = set()
        if previous.execute("SELECT 1 FROM sqlite_master WHERE name='person_records'").fetchone():
            for record in previous.execute("SELECT id, evidence_json FROM person_records"):
                if registry.roster_member(json.loads(record["evidence_json"])):
                    roster_records.add(record["id"])
        return [
            dict(row)
            for row in previous.execute(
                """
                SELECT m.*, p.name AS party_name
                FROM mps m
                LEFT JOIN parties p ON p.id = m.party_id
                """
            )
            # Retain biographies after a known non-MdB role clears its old flag,
            # and a re-issued DIP record, which the roster lists beside its
            # successor (upsert_mp stores it with is_mdb 0): only a roster row,
            # whose DIP funktion is "MdB", not one a report merely sampled.
            if row["is_mdb"] or row["id"] in roster_records
            or (registry.superseded_dip_person(dict(row)) and derive.is_mdb_funktion(_parse_listish(row["function"])))
        ]
    finally:
        previous.close()


def _content_digests(database_path: Path) -> dict[str, str] | None:
    """table -> digest of its column names, row count and rows, timestamps left
    out, plus one "sqlite_schema" entry digesting the CREATE text of every table,
    index, trigger and view, so a changed CHECK or a new index alone counts as a change
    (a user table cannot take that name); None when the file cannot be read that
    way (then it counts as changed).

    Each row's sha256 is summed modulo 2**256 in whatever order SQLite returns
    the rows, so no table is sorted by its text primary key (that sort was most
    of the cost); a changed, deleted or duplicated row still changes the digest."""
    try:
        conn = sqlite_open.open_readonly(database_path)
    except sqlite3.Error:
        return None
    try:
        digests: dict[str, str] = {}
        schema = sorted(
            str(sql)
            for (sql,) in conn.execute(
                "SELECT sql FROM sqlite_master WHERE type IN ('table', 'index', 'trigger', 'view')"
                " AND substr(name, 1, 7) != 'sqlite_' AND sql IS NOT NULL"
            )
        )
        digests["sqlite_schema"] = hashlib.sha256("\n".join(schema).encode("utf-8")).hexdigest()
        tables = [
            name
            for (name,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND substr(name, 1, 7) != 'sqlite_' ORDER BY name"
            )
        ]
        for table in tables:
            columns = [row[1] for row in conn.execute(f"PRAGMA table_info({sqlite_identifier(table)})")
                       if row[1] not in _TIMESTAMP_COLUMNS]
            selected = ", ".join(sqlite_identifier(column) for column in columns)
            total = count = 0
            for row in conn.execute(f"SELECT {selected} FROM {sqlite_identifier(table)}"):
                total += int.from_bytes(hashlib.sha256(repr(row).encode("utf-8")).digest(), "big")
                count += 1
            digests[table] = hashlib.sha256(repr((columns, count, total % 2**256)).encode("utf-8")).hexdigest()
        return digests
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def _same_content(current: Path, rebuilt: Path) -> bool:
    before = _content_digests(current)
    return before is not None and before == _content_digests(rebuilt)


def _entry_label(entry: dict[str, Any]) -> str:
    protocol = entry["report"].get("protocol") or {}
    number = normalized_document_number(protocol.get("dokumentnummer")) or "an unnumbered protocol"
    return f"{number} ({entry.get('report_path')})"


# Rebuild the SQLite store from scratch out of the dossier reports.
#
# Written to a temporary file in the store's private directory (never in the
# published tree) and moved into place only on
# success, so a failed build never leaves a half-written database behind - the
# database explorer page and the download link both read this file. The store
# being replaced is only ever read, and through a read-only connection: a
# rebuild that fails part-way must leave it byte for byte as it was, even when
# it was written by an older schema.
def rebuild_database_from_entries(database_path, entries, *, preserve_roster=True, keep_if_unchanged=False, catalog=None, roster_ingest=None,
                                  today=None, upgrade=False, vorgang_cache=None, excluded_document_numbers=(),
                                  without_stammdaten=False, dip_bulk_dir: Path | None = None,
                                  stamp: StoreStamp | None = None) -> Rebuilt:
    """Stage a fresh build store from ``entries`` and swap it over ``database_path``.

    Holds the writer lock; carries the person registry and previous facts forward;
    persists every report; re-applies the preserved roster (``preserve_roster``) or
    runs ``roster_ingest(staged_connection)``; reconciles persons; recomputes facts
    against ``catalog``; validates the registry and integrity; replaces the store
    only when all of that succeeded (and, with ``keep_if_unchanged``, only when its
    content changed). ``today`` is the build date the facts are computed for. Only ``upgrade`` (``--offline --repersist``)
    accepts a store of an older schema; every other caller is refused, so the
    registry is re-minted only on that explicit step. Returns a ``Rebuilt``. Any registry, SQLite,
    OS or facts failure, and missing cached evidence for a stored protocol, raise
    DatabaseRebuildError with the previous store untouched. A stored protocol
    whose document number is in ``excluded_document_numbers`` (the reviewed
    exclusions, D2) is not missing evidence: it leaves the store.

    The cached MdB-Stammdaten are read once, for the refiling, the seat counts
    and the Stand alike. With no file cached, a store built with one is not
    replaced unless ``without_stammdaten`` (``--without-stammdaten``) says to
    drop its correction (TODOS E4 deferred item 1); the flag never hides a
    cached file.

    ``dip_bulk_dir`` holds the staged DIP lists that fill the empty type, date and
    title of a Drucksache; where they do not name it, the previous store's values
    stay (``persist_store.fill_missing_metadata``).

    ``stamp`` is the store ``entries`` were read beside: another one in its place
    raises StoreReplacedError before anything is staged."""
    # One spelling for the lock, the staging directory and the swap: a rebuild
    # through a symlink to the store replaces the store, not the link.
    database_path = Path(database_path).resolve()
    try:
        with registry.writer_lock(database_path):
            if stamp is not None:
                stamp.require_unchanged()
            rebuilt = _rebuild_database_from_entries(database_path, entries,
                preserve_roster=preserve_roster, keep_if_unchanged=keep_if_unchanged,
                catalog=catalog, roster_ingest=roster_ingest, today=today, upgrade=upgrade,
                vorgang_cache=vorgang_cache, excluded_document_numbers=excluded_document_numbers,
                without_stammdaten=without_stammdaten, dip_bulk_dir=dip_bulk_dir)
            if stamp is not None:
                stamp.renew()
            return rebuilt
    except (registry.RegistryError, sqlite3.Error, OSError, facts.FactsError) as exc:
        raise DatabaseRebuildError(str(exc)) from exc


def read_cached_stammdaten(database_path: Path) -> stammdaten.Stammdaten | None:
    """The MdB-Stammdaten cached for the store at ``database_path`` (in its
    private directory, ``stammdaten.cache_path``), or None when no file is
    cached. Raises StammdatenError for a cached file that cannot be read."""
    path = stammdaten.cache_path(database_path)
    return stammdaten.read_zip(path) if path.is_file() else None


def stammdaten_store_mismatch(database_path: Path, cached: stammdaten.Stammdaten | None) -> str | None:
    """Why the offline render must not file the vote panels from ``cached`` (the
    file on disk) for the store at ``database_path``, or None when the store was
    built from that very file (same sha256 in ``mdb_stammdaten_stand``), or
    without one and none is cached, or there is no store yet. A refresh swaps
    the cache before the rebuild, so a rebuild that then failed leaves a new file
    beside a store whose ``vote_members`` and ``vote_fractions`` carry the old
    file's moves."""
    if not database_path.exists():
        return None
    try:
        conn = facts.open_readonly(database_path)
        try:
            row = conn.execute("SELECT stand, sha256 FROM mdb_stammdaten_stand").fetchone()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return (f"the store {database_path} cannot be read ({exc}); it is left as it is. "
                "Fix: run --offline --repersist to rebuild the store from the cached reports")
    rebuild = "Fix: run --offline --repersist to rebuild the store from the cached reports"
    if row is None and cached is None:
        return None
    if row is not None and cached is not None and row[1] == cached.sha256:
        return None
    if row is None:
        return (f"a MdB-Stammdaten file is cached (Stand {cached.stand}, sha256 {cached.sha256[:12]}…), but the store was "
                "built without one, so the vote panels would re-file Stimmen the store keeps under the page's groups. "
                f"{rebuild} and that file.")
    if cached is None:
        return (f"no MdB-Stammdaten file is cached, but the store was built with one (Stand {row[0]}, sha256 {row[1][:12]}…), "
                "so the vote panels would put back the Stimmen the store re-filed. "
                "Fix: run --offline --repersist --without-stammdaten to rebuild the store from the cached reports without "
                f"it, or restore that file to {stammdaten.cache_path(database_path)} and re-run.")
    return (f"the cached MdB-Stammdaten file (Stand {cached.stand}, sha256 {cached.sha256[:12]}…) is not the file the store "
            f"was built with (Stand {row[0]}, sha256 {row[1][:12]}…), so the vote panels would file Stimmen differently "
            f"from the store. {rebuild} and the cached file.")


def refile_entries_from(entries: list[dict[str, Any]], cached: stammdaten.Stammdaten | None) -> None:
    """Mark in ``entries`` the roll-call members the MdB-Stammdaten ``cached``
    place in another group than the page does (``derive.refile_vote_members``).
    Runs before a report is persisted or rendered; None (no file is cached)
    clears the marks a cached report holds. Raises DatabaseRebuildError for
    records the derivation refuses."""
    try:
        source = (derive.stammdaten_refiling_source(cached.records, cached.stand, since_wahlperiode=V1_FIRST_WAHLPERIODE)
                  if cached else None)
    except derive.StammdatenError as exc:
        raise DatabaseRebuildError(f"The cached MdB-Stammdaten cannot be read: {exc}") from exc
    refused: list[str] = []
    moved: set[tuple[str, str]] = set()
    for entry in entries:
        refused += derive.refile_report_votes(entry["report"], source)
        moved |= {(derive.vote_identity(vote), str(member.get("name")))
                  for _, vote in derive.iter_report_votes(entry["report"])
                  for member in vote.get("members") or [] if member.get("refiled_to")}
    if moved:
        print(f"refile: {len(moved)} Stimmen in {len({vote for vote, _ in moved})} Abstimmungen from the MdB-Stammdaten", file=sys.stderr)
    if refused:
        print(f"warning: [refile] the fraction rows of {len(set(refused))} votes cannot absorb the moves; the page's groups stay: "
              f"{', '.join(sorted(set(refused)))}", file=sys.stderr)


def rebuild_seat_counts(store: sqlite3.Connection, cached: stammdaten.Stammdaten | None) -> None:
    """Derive ``mdb_zugehoerigkeiten`` and ``party_seats`` from the MdB-Stammdaten
    ``cached`` (read once per rebuild) into the staged store (C1). With no file
    the tables stay empty and a warning says so; a file that breaks an interval
    or size rule raises DatabaseRebuildError, so nothing is swapped in."""
    if cached is None:
        print("warning: [stammdaten] keine Sitzzahlen (MdB-Stammdaten nicht geladen): "
              "mdb_zugehoerigkeiten and party_seats stay empty and every Stimme counts for the group its roll-call page lists; "
              "fetch them with --enrich mdb-stammdaten", file=sys.stderr)
        return
    try:
        zugehoerigkeiten, seats = stammdaten.seat_rows(cached.records, since_wahlperiode=V1_FIRST_WAHLPERIODE)
    except derive.StammdatenError as exc:
        raise DatabaseRebuildError(f"The MdB-Stammdaten break a seat rule: {exc}") from exc
    with store:
        pulse_store.persist_seat_counts(store, zugehoerigkeiten, seats, stand=cached.stand, sha256=cached.sha256,
                                        now=pulse_store.utc_now())


#: A staged copy is mkstemp's ``<store>.<random>.tmp`` (the random part never
#: holds a dot), plus SQLite's sidecars of a crashed run.
def _is_staged_copy(store_name: str, candidate: str) -> bool:
    return re.fullmatch(re.escape(store_name) + r"\.[^.]+\.tmp(?:-journal|-wal|-shm)?", candidate) is not None


def _keep_store_group(temp_path: Path, database_path: Path) -> None:
    """Give the staged copy the group of the store it will replace: a store
    chgrp'ed to the web server's group stays readable to it. A first store keeps
    the group it was created with."""
    if not database_path.exists():
        return
    gid = database_path.stat().st_gid
    if temp_path.stat().st_gid != gid:
        try:
            os.chown(temp_path, -1, gid)
        except PermissionError as exc:
            raise DatabaseRebuildError(
                f"{database_path} belongs to group {gid}, which this user cannot give the rebuilt store; "
                "add the builder to that group or chgrp the store, then rerun"
            ) from exc


def _staged_store_path(database_path: Path) -> Path:
    """A fresh staged file for a store, under the writer lock: in the store's
    private directory, never in the published tree (registry.private_dir), and on
    the store's file system so the final rename is atomic. It already has the
    store's group, so a group that cannot be kept stops the write before any
    persisting."""
    staging = registry.ensure_private_dir(registry.private_dir(database_path))
    if staging.stat().st_dev != database_path.parent.stat().st_dev:
        raise DatabaseRebuildError(
            f"{staging} is on another file system than {database_path}; the staged store could not replace it atomically "
            "(OUTPUT's parent must be on the store's file system; an OUTPUT that is a mount point is not supported yet, "
            "docs/stable-ids.md)"
        )
    # Only the lock holder is here, so a staged copy that is still lying around
    # is from a crashed run; it holds full speech text, so it must not pile up.
    # Only this store's own names go: the private directory is shared by every
    # store in OUTPUT/data/, and a prefix-named sibling's copy or lock is not ours.
    name = database_path.resolve().name
    for stale in staging.iterdir():
        if _is_staged_copy(name, stale.name):
            stale.unlink(missing_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f"{name}.", suffix=".tmp", dir=staging)
    os.close(fd)
    try:
        _keep_store_group(Path(temporary), database_path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return Path(temporary)


def _replace_store(database_path: Path, temp_path: Path) -> None:
    """Swap a staged store in; the store keeps the file mode and group it had
    (mkstemp makes the staged copy private). A failed swap removes the staged
    copy."""
    try:
        _keep_store_group(temp_path, database_path)
        os.chmod(temp_path, stat_module.S_IMODE(database_path.stat().st_mode) if database_path.exists() else 0o644)
        temp_path.replace(database_path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def _rebuild_database_from_entries(
    database_path: Path,
    entries: list[dict[str, Any]],
    *,
    preserve_roster: bool = True,
    keep_if_unchanged: bool = False,
    catalog: facts.SittingCatalog | None = None,
    roster_ingest: Any = None,
    today: date | None = None,
    upgrade: bool = False,
    vorgang_cache: dict[str, Any] | None = None,
    excluded_document_numbers: Collection[str] = (),
    without_stammdaten: bool = False,
    dip_bulk_dir: Path | None = None,
) -> Rebuilt:
    """Body of rebuild_database_from_entries (see its docstring); the caller holds the writer lock."""
    excluded = {normalized_document_number(number) for number in excluded_document_numbers}
    built_with = None
    if database_path.exists():
        try:
            probe = facts.open_readonly(database_path)
            try:
                probe.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
                # A downloaded release given as --database-path is refused here,
                # before anything is staged; the swap below would replace it.
                pulse_store.require_build_store(probe, database_path)
                # The file the store was built with, if any. A store whose schema
                # predates the table (the --repersist upgrade) was built without one.
                if probe.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'mdb_stammdaten_stand'").fetchone():
                    built_with = probe.execute("SELECT stand, sha256 FROM mdb_stammdaten_stand").fetchone()
            except RuntimeError as exc:
                raise DatabaseRebuildError(str(exc)) from exc
            finally:
                probe.close()
        except sqlite3.Error as exc:
            raise DatabaseRebuildError(f"The store {database_path} cannot be read ({exc})") from exc
    if not upgrade and database_path.exists():
        current = facts.open_readonly(database_path)
        try:
            pulse_store.require_current_schema(current)
        except RuntimeError as exc:  # the old-schema refusal; RegistryError reaches the caller as it is
            raise DatabaseRebuildError(str(exc)) from exc
        finally:
            current.close()
    # Every cached role is checked first, so one error lists all of them and
    # nothing is built or replaced (DX-E1).
    derive.check_sprechrollen(entry["report"] for entry in entries)

    # The facts the previous store held, carried into the fresh one. The engine
    # recomputes them right after this and overwrites them if anything moved -
    # but without the carry-over an online build would have nothing to diff
    # against, and the changed-winners report (D11) would never fire on the one
    # build that actually runs in production. Read-only, so nothing is migrated
    # in a store that is about to be replaced anyway.
    facts_snapshot: dict[str, list[list[Any]]] | None = None
    if database_path.exists():
        try:
            previous_facts = facts.open_readonly(database_path)
            try:
                facts_snapshot = facts.read_snapshot(previous_facts)
            finally:
                previous_facts.close()
        except sqlite3.Error as exc:
            # A store too damaged to read is about to be replaced anyway; the
            # engine recomputes every fact right after this. Losing the
            # carry-over costs one changed-winners report, not the build.
            print(f"warning: previous facts unreadable, not carried over ({exc})", file=sys.stderr)

    # Read once: the refiling, the seat counts and the Stand must come from one
    # file even if a refresh replaces it during the rebuild (E4 item 3).
    try:
        cached = read_cached_stammdaten(database_path)
    except derive.StammdatenError as exc:
        raise DatabaseRebuildError(f"The cached MdB-Stammdaten cannot be read: {exc}") from exc
    if cached is None and built_with is not None and not without_stammdaten:
        raise DatabaseRebuildError(
            f"no MdB-Stammdaten file is cached, but the store {database_path} was built with one (Stand {built_with[0]}, "
            f"sha256 {built_with[1][:12]}…); a rebuild without it would put every re-filed Stimme back under the page's "
            "group and leave the seat counts empty. Fix: restore that file to "
            f"{stammdaten.cache_path(database_path)} and re-run, or re-run with --without-stammdaten to rebuild without it")
    refile_entries_from(entries, cached)
    temp_path = _staged_store_path(database_path)
    # From here to _replace_store every exit, a Ctrl-C included, removes the
    # staged copy, which holds the full speech text (TODOS (aq)).
    try:
        store = pulse_store.connect(temp_path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    try:
        pulse_store.initialize(store)
        registry.begin_build(store)
        known_documents: list[tuple[Any, ...]] = []
        if database_path.exists():
            previous = facts.open_readonly(database_path)
            try:
                available = {str(entry["report"]["protocol"]["id"]) for entry in entries}
                # A reviewed exclusion (D2) of a stored sitting drops it from the
                # store; any other stored sitting without its report stops the build.
                missing = {
                    protocol_id
                    for protocol_id, document_number in previous.execute("SELECT id, document_number FROM protocols")
                    if protocol_id not in available and normalized_document_number(document_number) not in excluded
                }
                if missing:
                    raise DatabaseRebuildError(f"Missing cached evidence for protocols {sorted(missing)}; restore their reports before --offline --repersist")
                registry.copy_previous(previous, store)
                # An early store has no such table, so nothing to keep.
                if {"document_type", "date", "title"} <= {row[1] for row in previous.execute("PRAGMA table_info(documents)")}:
                    known_documents = [tuple(row) for row in previous.execute("SELECT id, document_type, date, title FROM documents")]
            finally:
                previous.close()
        roster_rows = _read_roster_rows(database_path) if preserve_roster else []
        for entry in sorted(entries, key=entry_sort_key, reverse=True):
            try:
                # Every report passes here: online, offline, backfill and kept
                # ones. A rule change reaches the store without a re-read, and a
                # kept report never meets persist's placement check stale.
                vote_links.attribute_votes(entry["report"])
                pulse_store.persist_report(store, entry["report"], vorgang_cache)
            except Exception as exc:
                raise DatabaseRebuildError(f"{_entry_label(entry)} did not persist: {exc}") from exc
        if roster_rows:
            # The preserved rows stand in for the roster ingest that wrote them, so
            # they are live matching evidence, as in that online build: a replay
            # then groups like it (docs/plans/registry-split-koestering-krampe.md).
            now = pulse_store.utc_now()
            with store:
                skipped = [row for row in roster_rows if not canonical_dip_person_id(row.get("dip_person_id"))]
                if skipped:
                    # No roster identity: ingest_mdb_roster skips such rows too.
                    print(f"warning: [roster] {len(skipped)} preserved roster rows have no DIP id and were skipped", file=sys.stderr)
                for row in roster_rows:
                    if not canonical_dip_person_id(row.get("dip_person_id")):
                        continue
                    party_id = pulse_store.upsert_party(store, row.get("party_name"), now)
                    roles = _parse_listish(row.get("function"))
                    pulse_store.upsert_mp(
                        store,
                        now=now,
                        display_name=row.get("display_name"),
                        party_id=party_id,
                        # Keyed by today's rule, not the stored key: a roster row
                        # written when a name-found abgeordnetenwatch id still named
                        # identity would otherwise fold into a speaker row sharing it.
                        identity_key=pulse_store.mp_identity(
                            aw_politician_id=row.get("aw_politician_id"),
                            aw_match=row.get("aw_match"),
                            dip_person_id=row.get("dip_person_id"),
                            # The roster never supplies a Redner-ID. A stored
                            # one came from an old speaker merge and may name a
                            # namesake; only the cached reports can restore it.
                            xml_redner_id=None,
                            profile_url=row.get("profile_url"),
                            display_name=row.get("display_name"),
                            party_name=row.get("party_name"),
                        ),
                        dip_person_id=row.get("dip_person_id"),
                        occurrence_id=roster_occurrence_id(row.get("dip_person_id")),
                        xml_redner_id=None,
                        title=row.get("title"),
                        function=row.get("function"),
                        wahlperiode=row.get("wahlperiode"),
                        profile_url=row.get("profile_url"),
                        birth_year=row.get("birth_year"),
                        gender=row.get("gender"),
                        profession=row.get("profession"),
                        wahlkreis=row.get("wahlkreis"),
                        bundesland=row.get("bundesland"),
                        aw_politician_id=row.get("aw_politician_id"),
                        aw_match=row.get("aw_match"),
                        person_roles_json=row.get("person_roles_json"),
                        is_mdb=not roles or derive.is_mdb_funktion(roles),
                    )
        if roster_ingest is not None:
            try:
                roster_ingest(store)
            except RuntimeError as exc:  # the roster API failed (dip.DipError): nothing may be swapped in
                raise DatabaseRebuildError(f"The Abgeordnetenkader could not be fetched: {exc}") from exc
        rebuild_seat_counts(store, cached)
        try:
            pulse_store.require_current_speech_rules(store)
        except RuntimeError as exc:
            raise DatabaseRebuildError(str(exc)) from exc
        totals = registry.reconcile(store)
        log_unmatched_voters(totals)
        log_contradicted_dip_persons(totals)
        # After every report and the roster: an entry's person never depends on sitting order (E16).
        pulse_store.resolve_unprinted_people(store)
        pulse_store.fill_missing_metadata(store, vorgang_cache, dip_bulk_dir, known_documents)
        store.commit()
        if facts_snapshot is not None:
            facts.write_snapshot(store, facts_snapshot)
        report = facts.compute_and_store(store, facts.ALL_REGISTRY, facts.completeness_from_entries(entries),
                                         built=facts.built_sources(store), catalog=catalog, today=today)
        registry.validate(store)
        if store.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise DatabaseRebuildError("Rebuilt database failed integrity_check")
        if store.execute("PRAGMA foreign_key_check").fetchone():
            raise DatabaseRebuildError("Rebuilt database failed foreign_key_check")
        store.commit()
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    finally:
        store.close()
    try:
        unchanged = keep_if_unchanged and database_path.exists() and _same_content(database_path, temp_path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    if unchanged:
        temp_path.unlink()
        return Rebuilt(replaced=False, facts_report=report)
    # The summary fails only on rows the build wrote wrong, or on a closed
    # stderr: the new store is not installed and its staged copy, which holds
    # the full speech text, goes (TODOS (aj)).
    try:
        for line in newly_withheld_lines(database_path, temp_path):
            print(line, file=sys.stderr)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    _replace_store(database_path, temp_path)
    return Rebuilt(replaced=True, facts_report=report)


def _speaker_label(name: str | None, fraktion: str | None) -> str:
    return str(name or "?") + (f" ({fraktion})" if fraktion else "")


def _nested_reden(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The turns of other speakers inside withheld units that count as withheld
    Reden of their own (``withheld_turns.would_be`` in ``dip.WOULD_BE_REDE``), by
    sitting, Rede-ID of the unit and marker, as the manifest lists them
    (``withheld_nested_reden``), plus the turn's speaker."""
    rows = [
        {"document_number": str(number), "rede_id": str(rede_id), "marker": int(marker), "speaker": _speaker_label(speaker, fraktion)}
        for number, rede_id, marker, speaker, fraktion, would_be in conn.execute(
            "SELECT p.document_number, w.rede_id, t.marker, t.speaker_name, t.fraktion, t.would_be FROM withheld_turns t "
            "JOIN withheld_units w ON w.id = t.withheld_unit_id JOIN protocols p ON p.id = w.protocol_id")
        if would_be in dip.WOULD_BE_REDE
    ]
    return sorted(rows, key=lambda row: (*_unit_order(row), row["marker"]))


def _withheld_rows(path: Path) -> dict[str, list[dict[str, Any]] | None]:
    """The withheld Reden (``withheld_reden``, from withheld_units) and erased
    Beiträge (``withheld_beitraege``, from withheld_contributions) a store holds,
    shaped as a manifest lists them (document_number, rede_id, reason, and for a
    withheld Rede its would_be) plus the speaker and the reason's detail; empty
    lists for a missing store or table. A store before schema 19 has no
    withheld_units.would_be: its Reden carry None, which the comparison skips.
    The nested Reden (``withheld_nested_reden``, with the turn's own speaker) are
    None, not empty, for a store that does not record them: one before schema 20
    has no withheld_turns.would_be."""
    rows: dict[str, list[dict[str, Any]] | None] = {"withheld_reden": [], "withheld_beitraege": [], "withheld_nested_reden": []}
    if not path.exists():
        return rows
    conn = facts.open_readonly(path)
    try:
        tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for field, table in (("withheld_reden", "withheld_units"), ("withheld_beitraege", "withheld_contributions")):
            if table not in tables:
                continue
            with_would_be = field == "withheld_reden" and "would_be" in {
                row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            rows[field] = [
                {"document_number": str(number), "rede_id": str(rede_id), "reason": str(reason), "detail": str(detail),
                 "speaker": _speaker_label(speaker, fraktion),
                 **({"would_be": would_be} if field == "withheld_reden" else {})}
                for number, rede_id, speaker, fraktion, reason, detail, would_be in conn.execute(
                    "SELECT p.document_number, w.rede_id, w.speaker_name, w.fraktion, w.reason, w.reason_detail, "
                    f"{'w.would_be' if with_would_be else 'NULL'} FROM {table} w JOIN protocols p ON p.id = w.protocol_id")
            ]
        # No rows, so no column, where the table is missing too.
        turn_columns = {row[1] for row in conn.execute("PRAGMA table_info(withheld_turns)")}
        rows["withheld_nested_reden"] = _nested_reden(conn) if "would_be" in turn_columns else None
        return rows
    finally:
        conn.close()


def _unit_order(unit: dict[str, str]) -> tuple[Any, str]:
    return (_document_number_order(unit["document_number"]), unit["rede_id"])


def _erased_beitraege(count: int, newly: str = "") -> str:
    return f"{count} {newly}erased Beitr{'ag' if count == 1 else 'äge'}"


def newly_withheld_lines(previous_path: Path, staged_path: Path) -> list[str]:
    """The run summary of D5 (ADR 0005) and D10 (ADR 0007): the withheld Reden
    the new store adds (with their reason) and releases (with the reason they
    had), the keys whose reason turned to or from ``erased``, the keys whose
    ``would_be`` changed (not capped; none against a store before schema 19),
    the nested Reden that newly or no longer count as withheld Reden (not capped;
    not known against a store before schema 20), and the erased Beiträge it adds and releases: the sets CHANGES.md lists, read with
    ``release_changes.withheld_fields`` from the two stores. A key that moved
    between the two lists says where it is now. One closing line counts the
    units the withheld cap would count against the store this build replaces,
    when there was one (a first build has nothing to count against, and an
    initial release no cap); a release counts against the last published
    release instead. Nothing when the two stores agree."""
    had_previous = previous_path.exists()
    before, after = _withheld_rows(previous_path), _withheld_rows(staged_path)
    fields = release_changes.withheld_fields(after, before)
    added, released, changed, changed_would_be, beitraege_added, beitraege_released = (
        sorted(fields[name], key=_unit_order) for name in (
            "withheld_reden_added", "withheld_reden_released", "withheld_reason_changed", "withheld_would_be_changed",
            "withheld_beitraege_added", "withheld_beitraege_released"))
    key = release_changes._withheld_key
    now_beitrag = {key(unit) for unit in beitraege_added}
    now_rede = {key(unit): unit["reason"] for unit in added}

    def where_now_rede(unit: dict[str, str]) -> str:
        reason = now_rede.get(key(unit))
        if reason is None:
            return ""
        return ", now an erased unit" if reason == release_changes.ERASED else f", now a withheld unit ({reason})"

    def line(unit: dict[str, str], reason: str) -> str:
        return f"  {unit['document_number']} {unit['rede_id']}, {unit['speaker']}: {reason}: {unit['detail']}"

    lines = []
    if added:
        lines.append(f"[summary] {len(added)} newly withheld unit(s), outside every count (ADR 0005):")
        lines += [line(unit, unit["reason"]) for unit in added]
    if released:
        lines.append(f"[summary] {len(released)} unit(s) no longer in withheld_units:")
        lines += [line(unit, f"was {unit['reason']}") + (", now an erased Beitrag" if key(unit) in now_beitrag else "")
                  for unit in released]
    if changed:
        lines.append(f"[summary] {len(changed)} withheld unit(s) whose reason turned to or from erased:")
        lines += [line(unit, f"was {unit['previous_reason']}, now {unit['reason']}") for unit in changed]
    if changed_would_be:
        lines.append(f"[summary] {len(changed_would_be)} withheld unit(s) whose would_be changed:")
        lines += [line(unit, f"{unit['reason']}, would_be was {unit['previous_would_be']}, now {unit['would_be']}")
                  for unit in changed_would_be]
    if fields["withheld_nested_reden_added"] is None:
        lines.append("[summary] not known which nested turns newly count as withheld Reden: the store this build replaced does "
                     "not record it (no withheld_turns.would_be)")
    for name, what in (("withheld_nested_reden_added", "inside withheld units newly counted as withheld Reden"),
                       ("withheld_nested_reden_removed", "no longer counted as withheld Reden under this key")):
        if turns := sorted(fields[name] or [], key=lambda turn: (*_unit_order(turn), turn["marker"])):
            lines.append(f"[summary] {len(turns)} nested turn(s) {what} (withheld_turns):")
            lines += [f"  {turn['document_number']} {turn['rede_id']} marker {turn['marker']}, {turn['speaker']}" for turn in turns]
    if beitraege_added:
        lines.append(f"[summary] {_erased_beitraege(len(beitraege_added), 'newly ')}, outside every count (ADR 0007):")
        lines += [line(unit, unit["reason"]) for unit in beitraege_added]
    if beitraege_released:
        lines.append(f"[summary] {_erased_beitraege(len(beitraege_released))} no longer in withheld_contributions:")
        lines += [line(unit, f"was {unit['reason']}") + where_now_rede(unit) for unit in beitraege_released]
    capped = len(release_changes.capped_units(fields))
    if capped and had_previous:
        lines.append(
            f"[summary] {capped} of these {'counts' if capped == 1 else 'count'} toward the withheld cap against the store "
            "this build replaced; a release counts against the last published release instead and, above "
            f"{release_changes.WITHHELD_CAP}, needs each confirmed with --confirm-withheld (ADR 0005, ADR 0007); "
            "publish_release.py without --publish names them")
    return lines


def stale_causes(report: dict[str, Any]) -> tuple[str, ...]:
    """Why a cached report must be re-read from its XML: "rule" when its
    speech_kinds_version is missing or older, "reviewed" when it was parsed under
    other entries of scripts/reviewed_units.json than the file holds now for its
    sitting (R3), or has no reviewed_digest at all (P3b: every parse since rule 8
    records one, so its absence proves nothing about the list), "votes" when it
    was parsed before the vote-link rule read what it reads now from the XML
    (``vote_links.INPUTS_VERSION``), "numbers" when it holds a vote's Drucksache
    number as misread (``dip.correct_listed_numbers``, E24), "cut" when it was read before the rule
    that marks a first edition cut short (``protocol_cut.CUT_RULE_VERSION``, E16),
    "heading" when its ``heading_paragraphs`` are missing or read another way
    (``dip.HEADING_PARAGRAPHS_VERSION``), "budget" when a budget debate lacks the position DIP notes its
    Einzelplan on (``dip.lacks_budget_positions``).
    Empty when current."""
    causes = []
    summary = report.get("validation_summary") or {}
    if summary.get("speech_kinds_version") != speech_kinds.VERSION:
        causes.append("rule")
    protocol = report.get("protocol") or {}
    number = normalized_document_number(protocol.get("dokumentnummer")) or ""
    if protocol.get("reviewed_digest") != reviewed_units.sitting_digest(number):
        causes.append("reviewed")
    if vote_links.predates_inputs(report):
        causes.append("votes")
    if dip.holds_misread_numbers(report):
        causes.append("numbers")
    if summary.get("cut_rule_version") != protocol_cut.CUT_RULE_VERSION:
        causes.append("cut")
    if summary.get("heading_paragraphs_version") != dip.HEADING_PARAGRAPHS_VERSION:
        causes.append("heading")
    if dip.lacks_budget_positions(report):
        causes.append("budget")
    return tuple(causes)


def place_cached_votes(report: dict[str, Any]) -> None:
    """``vote_links.attribute_votes`` for a report as cached, before any re-parse.
    One stale for "votes" lacks links the current parse makes, so a reviewed drop
    or flag that does not fit it yet is passed over; the placement after the
    re-parse (``reparse_cached_xml``) applies and checks every entry, and no stale
    report reaches the store (``require_parsed_reports``)."""
    vote_links.attribute_votes(report, skip_unfit=vote_links.predates_inputs(report))


def unparsed_reports(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cached reports that must be re-read from their XML (``stale_causes``)."""
    return [entry for entry in entries if stale_causes(entry["report"])]


def _report_number(entry: dict[str, Any]) -> str:
    return normalized_document_number((entry["report"].get("protocol") or {}).get("dokumentnummer")) or "?"


def stale_clauses(stale: list[dict[str, Any]]) -> list[str]:
    """One clause per cause that occurs among ``stale``, each naming its sittings;
    a report stale for both causes is named in both."""
    clauses = []
    for cause, text in (
        ("rule", f"predate the current speech-counting rule ({speech_kinds.VERSION})"),
        ("reviewed", "were parsed under other entries of scripts/reviewed_units.json than it holds now"),
        ("votes", f"predate the current inputs of the vote-link rule ({vote_links.INPUTS_VERSION})"),
        ("numbers", "hold a vote's Drucksache number misread (docs/source-errors.md, E24)"),
        ("cut", f"predate the current rule for cut Protokoll files ({protocol_cut.CUT_RULE_VERSION})"),
        ("heading", f"predate the current heading paragraphs ({dip.HEADING_PARAGRAPHS_VERSION})"),
        ("budget", "lack the DIP position of a budget debate (docs/plans/budget-debates.md)"),
    ):
        numbers = sorted(_report_number(entry) for entry in stale if cause in stale_causes(entry["report"]))
        if numbers:
            clauses.append(f"{len(numbers)} {text} ({', '.join(numbers)})")
    return clauses


def require_parsed_reports(entries: list[dict[str, Any]]) -> None:
    """Refuse stale rule inputs before mixing them into the store's counts."""
    stale = unparsed_reports(entries)
    if stale:
        # Most of them only lack the XML, which --fetch-xml downloads. Only a
        # report with no xml_url has to go: the plain online update re-fetches
        # just the newest sittings, so the fix names those by number.
        unfetchable = sorted(
            _report_number(entry) for entry in stale if not (entry["report"].get("protocol") or {}).get("xml_url")
        )
        fix = "Fix: run --fetch-xml, then --offline --repersist"
        if unfetchable:
            flags = " ".join(f"--document-number {n}" for n in unfetchable if n != "?") or "--document-number <its number>"
            fix += (
                f"; {len(unfetchable)} of them have no xml_url: move them out of data/, then re-fetch their sittings "
                f"with an online update and {flags}"
            )
        raise CachedReportError(
            f"{len(stale)} cached reports have no cached XML in data/xml/ to re-read them from: "
            + "; ".join(stale_clauses(stale)),
            fix=fix,
        )


def warn_unparsed_reports(entries: list[dict[str, Any]], *, keeping: str = "keep") -> int:
    """Warn about missing or older rule inputs and return their count."""
    stale = unparsed_reports(entries)
    if stale:
        print(
            f"warning: {len(stale)} of {len(entries)} cached reports are stale and {keeping} their older classifications "
            f"({'; '.join(stale_clauses(stale))}), so Reden counts and Redeanteil may mix rule versions. "
            "Fix: run --fetch-xml if XML is missing, then --offline --repersist.",
            file=sys.stderr,
        )
    return len(stale)


def reparse_cached_xml(
    output_dir: Path, entries: list[dict[str, Any]], profiles_from: list[dict[str, Any]] | None = None
) -> int:
    """Re-read Reden and Beiträge of every cached report from its cached XML,
    where the XML exists, keeping the abgeordnetenwatch profiles its speakers
    carry or that ``profiles_from`` (default: ``entries``) holds for them, give the
    budget debates their DIP positions (``dip.match_budget_debates``) with the
    Drucksachen the DIP cache or ``profiles_from`` holds of the bill, correct
    the numbers of votes cached misread (``dip.correct_listed_numbers``), place
    the report's votes under their TOPs again (``vote_links.attribute_votes``,
    after the re-parse, which can add or renumber TOPs), say again which of them
    hang on none (``dip.restate_unmatched_votes``), and interpret them again
    (what each was about and its outcome), with the chair's announcements from
    that XML where it exists.
    Returns how many reports it re-parsed."""
    # The XML knows nothing of abgeordnetenwatch: the profiles resolved online must
    # survive the re-parse, also for a Person who only asks a Frage in a sitting.
    known = entries if profiles_from is None else profiles_from
    by_redner_id = redner_id_profiles(known)
    vorgaenge = {**budget_drucksachen(known), **dip_cache.stored_vorgaenge(output_dir)}
    reparsed = 0
    for entry in entries:
        report = entry["report"]
        dip.correct_listed_numbers(report)  # before the votes are placed by their numbers
        document_number = normalized_document_number((report.get("protocol") or {}).get("dokumentnummer"))
        path = xml_cache_path(output_dir, document_number)
        if not document_number or not path.exists():
            # No XML to read the chair's announcements from: the votes are still
            # re-read from what the report holds, keeping what the XML once gave.
            place_cached_votes(report)
            dip.restate_unmatched_votes(report)
            dip.interpret_report_votes(report, None)
            continue
        # By object: a re-parse that adds a TOP renumbers the items around it.
        profiles = {id(item): speaker_profiles(item) for item in [report, *(report.get("agenda_items") or [])]}
        try:
            parsed = dip.parse_protocol_xml(path.read_text(encoding="utf-8"))
            dip.reparse_report_xml(report, parsed, vorgaenge)
        except protocol_cut.ProtocolCutError as exc:
            # The file or the cached DIP Aktivitäten say something the cut rule cannot place: a re-fetch cannot help.
            raise CachedReportError(f"{path} of {document_number}: {exc}", [document_number],
                                    fix=f"Fix: {protocol_cut.REFUSAL_FIX}") from exc
        except derive.UnknownFraktionError as exc:
            # Not a corrupt file either: a valid XML prints a <fraktion> the spelling list lacks.
            # A re-fetch returns the same XML, so the default re-fetch fix must not print.
            raise CachedReportError(f"{path} of {document_number}: {exc}", [document_number],
                                    fix=f"Fix: {derive.UNKNOWN_FRAKTION_FIX}") from exc
        except dip.UnlistedNameSpeakerError as exc:
            # Not a corrupt file: the reviewed list lacks an entry, so a re-fetch cannot help.
            raise CachedReportError(f"{path} of {document_number}: {exc}", [document_number],
                                    fix=f"Fix: {dip.UNLISTED_NAME_SPEAKER_FIX}.") from exc
        except dip.UnlistedLooseMarkerError as exc:
            # The same: a speaker marker outside any <rede> that the reviewed list does not name.
            raise CachedReportError(f"{path} of {document_number}: {exc}", [document_number],
                                    fix=f"Fix: {dip.UNLISTED_LOOSE_MARKER_FIX}.") from exc
        except dip.UnlistedAnnexTextError as exc:
            # The same: a written Rede an annex prints without a <rede> of its own, unlisted (E17).
            raise CachedReportError(f"{path} of {document_number}: {exc}", [document_number],
                                    fix=f"Fix: {dip.UNLISTED_ANNEX_TEXT_FIX}.") from exc
        except dip.QuoteShapeError as exc:
            # Not a corrupt file: valid XML with a <zitat> the parser cannot unwrap.
            raise CachedReportError(f"{path} of {document_number}: {exc}", [document_number],
                                    fix=f"Fix: {dip.QUOTE_SHAPE_FIX.format(number=document_number)}.") from exc
        except dip.ReconciliationError as exc:
            # Not a corrupt file: the <rede> elements of a valid XML do not reconcile with the parse.
            raise CachedReportError(
                f"rede reconciliation failed for {document_number}: {exc}. The <rede> elements of {path} do not reconcile with what the parser read; see docs/data-methods.md",
                [document_number],
            ) from exc
        except (dip.ET.ParseError, OSError, UnicodeDecodeError, ValueError, derive.SprechrolleError) as exc:
            raise CachedReportError(
                f"{path} is not the Plenarprotokoll XML of {document_number}: {exc}. Check the source identity and TOP evidence; reacquire the report on ambiguous association, or delete corrupt XML and run --fetch-xml again",
                [document_number],
            ) from exc
        for item in [report, *(report.get("agenda_items") or [])]:
            attach_speaker_profiles(item, profiles.get(id(item), {}), by_redner_id, (report.get("protocol") or {}).get("id"))
        vote_links.attribute_votes(report)
        dip.restate_unmatched_votes(report)
        dip.interpret_report_votes(report, parsed["vote_recommendations"])
        reparsed += 1
    return reparsed


def fetch_missing_xml(output_dir: Path, entries: list[dict[str, Any]], *, pause: float = 0.25,
                      pacer: Any = None) -> tuple[int, int]:
    """Download the Plenarprotokoll XML of every cached report that has none in
    ``data/xml/`` (a public bundestag.de file, no API key). Returns (fetched,
    failed). Older builds did not keep the XML."""
    fetched = failed = 0
    for entry in entries:
        protocol = entry["report"].get("protocol") or {}
        document_number = normalized_document_number(protocol.get("dokumentnummer"))
        path = xml_cache_path(output_dir, document_number)
        if not document_number:
            print("warning: cached report has no document number; XML acquisition failed.", file=sys.stderr)
            failed += 1
            continue
        if path.exists():
            continue
        if not protocol.get("xml_url"):
            print(f"warning: {document_number} has no xml_url; its XML cannot be fetched.", file=sys.stderr)
            failed += 1
            continue
        try:
            publication.validate_external_url(protocol["xml_url"], "bundestag-xml")
            text = pacer.fetch(protocol["xml_url"]) if pacer is not None else dip.fetch_text(protocol["xml_url"])
            # An error or maintenance page served with HTTP 200 must not become the cache.
            root = dip.ET.fromstring(text)
            if root.tag != "dbtplenarprotokoll":
                raise ValueError(f"it is not the Plenarprotokoll XML of {document_number}")
            header = {"wahlperiode": root.attrib.get("wahlperiode"), "sitzung_nr": root.attrib.get("sitzung-nr")}
            mismatch = dip.xml_sitting_mismatch(document_number, {"xml_protocol": header})
            if mismatch:
                raise ValueError(mismatch)
            if not root.findall("./sitzungsverlauf/tagesordnungspunkt"):
                raise ValueError("it holds no agenda items (not a Plenarprotokoll?)")
        except (dip.DipError, dip.ET.ParseError, ValueError, publication.PublicationStateError) as exc:
            print(f"warning: {document_number}: {exc}", file=sys.stderr)
            failed += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        dip.write_text_atomic(path, text)
        fetched += 1
        if pause and pacer is None:
            time.sleep(pause)
    return fetched, failed


def validate_cached_kinds(entries: list[dict[str, Any]]) -> None:
    for entry in entries:
        report = entry["report"]
        kinds = [c.get("kind") for item in [report, *(report.get("agenda_items") or [])]
                 for c in item.get("xml_contributions") or []]
        kinds += [m.get("kind") for m in (report.get("validation_summary") or {}).get("contribution_dip_mismatches") or []]
        # The Dossier prints every erased Beitrag under „Auf Verlangen entfernt“
        # (render_html.render_withheld_contributions), sorted by sequence and
        # anchored by rede_id: refuse a row it would fail on, or that was not erased.
        for item in [report, *(report.get("agenda_items") or [])]:
            for row in item.get("xml_withheld_contributions") or []:
                for key in ("sequence", "kind", "rede_id"):
                    if row.get(key) is None:
                        raise CachedReportError(f"{_entry_label(entry)}: an erased Beitrag has no {key}; "
                                                "reparse cached XML with --offline --repersist")
                if row.get("reason") != speech_kinds.ERASED:
                    raise CachedReportError(f"{_entry_label(entry)}: erased Beitrag {row['rede_id']} has reason "
                                            f"{row.get('reason')!r}, not {speech_kinds.ERASED!r}; "
                                            "reparse cached XML with --offline --repersist")
                kinds.append(row["kind"])
        try:
            for kind in kinds:
                speech_kinds.validate_kind(kind)
        except ValueError as exc:
            raise CachedReportError(f"{_entry_label(entry)}: {exc}") from exc


def unlisted_dip_typed_reden(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every stored unit whose Kind DIP contradicts and no entry of
    scripts/reviewed_units.json lists, and every sitting DIP has not indexed
    (``speech_kinds.dip_typed_reden``). Reads the entries one at a time."""
    rows = []
    for entry in entries:
        report = entry["report"]
        number = normalized_document_number((report.get("protocol") or {}).get("dokumentnummer")) or ""
        listed = {unit["rede_id"] for unit in reviewed_units.for_sitting(number) if unit["kind"] in reviewed_units.UNIT_KINDS}
        rows += [{"document_number": number, **row} for row in speech_kinds.dip_typed_reden(report, listed)]
    return sorted(rows, key=lambda row: (_document_number_order(row["document_number"]), row["rede_id"] or ""))


def dip_typed_row_label(row: dict[str, Any]) -> str:
    """One named row as a refusal or warning prints it, with what an entry can say: a
    stage-2 row each Kind with the place DIP prints it at."""
    if row.get("dip_at"):
        kinds = "DIP lists it as " + ", ".join(f"{place['kind']} at p. {place['page']}" for place in row["dip_at"])
    else:
        kinds = ", ".join(row["dip"])
    what = f"{row['rede_id']} ({kinds})" if row["rede_id"] else "unchecked"
    return f"{row['document_number']} {what}: {row['remedy']}"


def refuse_release_with_unlisted_dip_typed_reden(tag: str, entries: list[dict[str, Any]]) -> None:
    rows = unlisted_dip_typed_reden(entries) if tag != "local" else []
    if rows:
        shown = "; ".join(dip_typed_row_label(row) for row in rows[:20])
        raise RuntimeError(
            f"export: release {tag} holds {len(rows)} units whose Kind DIP contradicts, or sittings DIP has not indexed: {shown}"
            f"{' ...' if len(rows) > 20 else ''}. Fix: read each and add the entry to scripts/reviewed_units.json, "
            "then run --offline --repersist"
        )


def write_classification_diagnostics(output_dir: Path, entries: list[dict[str, Any]]) -> dict[str, Any]:
    details = []
    for entry in entries:
        report = entry["report"]
        for mismatch in (report.get("validation_summary") or {}).get("contribution_dip_mismatches") or []:
            speech_kinds.validate_kind(mismatch["kind"])
            details.append({"document_number": (report.get("protocol") or {}).get("dokumentnummer"), **mismatch})
    details.sort(key=lambda row: (row["document_number"] or "", row["kind"]))
    typed = unlisted_dip_typed_reden(entries)
    audit = {"speech_kinds_version": speech_kinds.VERSION, "mismatches": details, "reden_dip_types_otherwise": typed}
    path = output_dir / "data" / "a1-classification-diagnostics.json"
    dip.write_text_atomic(path, json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
    if details:
        sittings = len({row["document_number"] for row in details})
        print(f"warning: [classification] {len(details)} sitting/kind differences against DIP across {sittings} sittings. "
              f"Inspect source turns in {path}; disagreement alone does not reject a parse.", file=sys.stderr)
    if typed:
        print(f"warning: [classification] {len(typed)} stored units have another Kind in DIP, or sittings DIP has not indexed. "
              f"Read each ({path}, reden_dip_types_otherwise, with what an entry can say) and list it in scripts/reviewed_units.json; "
              "a release export refuses them.",
              file=sys.stderr)
    return audit


#: Failed DIP calls in a row after which the Vorgang fetch stops for this build.
VORGANG_FETCH_MAX_FAILURES = 5
#: Seconds before every DIP request of the Vorgang fetch. A lookup is one list_all,
#: which takes two requests (the second confirms the cursor ended), and the pause
#: goes before each, so the fetch stays near 1.5 requests a second. At about 4 a
#: second DIP's edge answered 400 with a bot challenge to the whole API for over
#: an hour (2026-10-04). Even at this rate DIP stops answering for an hour or more
#: after a few hundred requests (2026-12-23), so a first fill (about 9,300 numbers)
#: takes several builds; each saves what it fetched and the next goes on from there.
NUMBER_LOOKUP_PAUSE = 0.5
#: Drucksache-number lookups between two saves of the Vorgang cache.
CACHE_SAVE_EVERY = 100


def refresh_vorgang_cache(
    client: Any, entries: list[dict[str, Any]], cache: dict[str, Any], output_dir: Path, *, stamp: StoreStamp | None = None
) -> dict[str, int]:
    """Fetch the Vorgänge and Drucksache numbers the Politikfelder still need, into
    ``cache`` (updated in place) and ``data/dip-vorgang-cache.json``.

    Fetches only what is missing, plus cached Vorgänge that still have no
    Sachgebiet (DIP may have filled it since). Ids go first: when they show the
    API is down, the number lookups are not tried. A failed
    call leaves a cache miss, which the Politikfelder store as ``not_fetched``; the
    build warns and goes on. Each save checks ``stamp``: an older cache in a newer
    site would make its next replay refuse. Returns the fetch counts.
    """
    reports = [entry["report"] for entry in entries]
    stats = {"vorgaenge": 0, "vorgaenge_failed": 0, "nummern": 0, "nummern_failed": 0, "shape_errors": 0,
             "drucksachen": 0, "drucksachen_failed": 0, "texte": 0, "texte_failed": 0}

    def shape_error(exc: dip.DipShapeError) -> None:
        stats["shape_errors"] += 1

    def warn_shape(exc: dip.DipShapeError) -> None:
        shape_error(exc)
        print(f"warning: Vorgang validation: {exc}", file=sys.stderr)

    def save() -> None:
        try:
            with stamp.locked() if stamp is not None else contextlib.nullcontext():
                politikfelder.save_cache(output_dir, cache)
        except OSError as exc:  # a full disk must not end the build or hide its own error
            print(f"warning: could not save the Vorgang cache: {exc}", file=sys.stderr)

    def fetch_ids(ids: list[str]) -> bool:
        """Fetch ``ids`` in batches into the cache; True when the API looks down
        (VORGANG_FETCH_MAX_FAILURES batches failed in a row), so the caller stops."""
        failures = 0
        for start in range(0, len(ids), dip.VORGANG_BATCH):
            batch = ids[start : start + dip.VORGANG_BATCH]
            time.sleep(NUMBER_LOOKUP_PAUSE)
            try:
                records = dip.fetch_vorgaenge(
                    client, batch, page_pause=NUMBER_LOOKUP_PAUSE, on_shape_error=shape_error
                )
                for record_id, record in records.items():
                    # A refetch (a cached Vorgang still without Sachgebiet) merges into
                    # the cached record: a field the answer lacks (None) keeps the
                    # cached value, so a vote's "Worum es geht" keeps its titel and abstract.
                    merged = dict(cache["vorgaenge"].get(record_id) or {})
                    merged.update({key: value for key, value in record.items() if value is not None or key not in merged})
                    cache["vorgaenge"][record_id] = merged
                stats["vorgaenge"] += len(records)
                stats["vorgaenge_failed"] += len(set(batch) - records.keys())
                failures = 0
            except dip.DipError as exc:
                stats["vorgaenge_failed"] += len(batch)
                failures += 1
                print(f"warning: Vorgang fetch failed for {len(batch)} ids: {exc}", file=sys.stderr)
                if failures >= VORGANG_FETCH_MAX_FAILURES:
                    stats["vorgaenge_failed"] += len(ids) - start - len(batch)
                    return True
        return False

    def resolve_numbers(numbers: list[str]) -> bool:
        """Resolve numbers one call each, saving the cache every CACHE_SAVE_EVERY
        lookups so an interrupted first fill keeps its progress; stops after
        VORGANG_FETCH_MAX_FAILURES failures in a row and then returns True (the API
        looks down)."""
        failures = 0
        try:
            for position, number in enumerate(numbers):
                time.sleep(NUMBER_LOOKUP_PAUSE)
                complete = True
                try:
                    documents = dip.resolve_dokumentnummer(client, number, page_pause=NUMBER_LOOKUP_PAUSE)
                except dip.DipShapeError as exc:
                    warn_shape(exc)
                    documents = exc.documents
                    complete = False
                except dip.DipError as exc:
                    stats["nummern_failed"] += 1
                    failures += 1
                    print(f"warning: could not resolve Drucksache {number}: {exc}", file=sys.stderr)
                    if failures >= VORGANG_FETCH_MAX_FAILURES:
                        stats["nummern_failed"] += len(numbers) - position - 1
                        return True
                    continue
                failures = 0
                ids: list[str] = []
                for document in documents:
                    try:
                        record_id = dip.vorgang_id(document)
                    except dip.DipShapeError as exc:
                        warn_shape(exc)
                        complete = False
                        continue
                    if record_id not in ids:
                        ids.append(record_id)
                    try:
                        cache["vorgaenge"][record_id] = dip.vorgang_cache_record(document)
                    except dip.DipShapeError as exc:
                        warn_shape(exc)
                if complete:
                    stats["nummern"] += 1
                    cache["dokumentnummern"][number] = ids
                else:
                    stats["nummern_failed"] += 1
                if (position + 1) % CACHE_SAVE_EVERY == 0:
                    save()
        finally:
            save()
        return False

    ids, numbers = politikfelder.fetch_targets(reports, cache)
    try:
        down = fetch_ids(ids)
    finally:
        save()

    # A lookup returns its Vorgang records inline, so no further id pass is needed.
    # Either pass showing the API down skips the later ones.
    if not down and not resolve_numbers(numbers):
        refresh_drucksache_texts(client, reports, cache, output_dir, stats, stamp=stamp)
    print(
        f"politikfelder: fetched {stats['vorgaenge']} Vorgänge and {stats['nummern']} Drucksache numbers "
        f"({stats['vorgaenge_failed']} Vorgänge and {stats['nummern_failed']} numbers failed, left retryable; "
        f"{stats['shape_errors']} validation errors)",
        file=sys.stderr,
    )
    print(
        f"antrag_text: fetched metadata of {stats['drucksachen']} Drucksache numbers and {stats['texte']} Antrag texts "
        f"({stats['drucksachen_failed']} numbers and {stats['texte_failed']} texts failed, left retryable)",
        file=sys.stderr,
    )
    return stats


def refresh_drucksache_texts(
    client: Any, reports: list[dict[str, Any]], cache: dict[str, Any], output_dir: Path, stats: dict[str, int],
    *, stamp: StoreStamp | None = None,
) -> None:
    """Stage 3 of ``refresh_vorgang_cache``: the Antrag texts a vote without a DIP
    abstract quotes (``antrag_text``). First the DIP metadata of the votes'
    Drucksache numbers, which says which are Anträge of the vote's Vorgang, then
    the texts of only those. Only cache misses are fetched; a failed batch is left
    a miss and the stage stops after VORGANG_FETCH_MAX_FAILURES in a row. The
    cache file is written only when something was fetched."""
    # Read from disk if the caller's cache came without it, so a save never drops entries.
    if antrag_text.CACHE_NAMESPACE not in cache:
        cache[antrag_text.CACHE_NAMESPACE] = antrag_text.load_cache(output_dir)
    texts_cache = cache[antrag_text.CACHE_NAMESPACE]
    changed = False

    def save() -> None:
        try:
            with stamp.locked() if stamp is not None else contextlib.nullcontext():
                antrag_text.save_cache(output_dir, texts_cache)
        except OSError as exc:
            print(f"warning: could not save the Drucksache text cache: {exc}", file=sys.stderr)

    def run(items: list[str], batch: int, fetch: Callable[[list[str]], int], failed: str) -> bool:
        failures = 0
        for start in range(0, len(items), batch):
            time.sleep(NUMBER_LOOKUP_PAUSE)
            part = items[start : start + batch]
            try:
                fetch(part)
                failures = 0
            except dip.DipError as exc:
                stats[failed] = stats.get(failed, 0) + len(part)
                failures += 1
                print(f"warning: Drucksache fetch failed for {len(part)} entries: {exc}", file=sys.stderr)
                if failures >= VORGANG_FETCH_MAX_FAILURES:
                    stats[failed] += len(items) - start - len(part)  # never tried
                    return True
        return False

    def fetch_numbers(part: list[str]) -> int:
        nonlocal changed
        found = dip.fetch_drucksache_metadata(client, part, page_pause=NUMBER_LOOKUP_PAUSE)
        for number, documents in found.items():
            records = [record for record in map(antrag_text.drucksache_record, documents) if record is not None]
            # An answer asked again (antrag_text._wants_metadata) is often the same.
            changed = changed or texts_cache["nummern"].get(number) != records
            texts_cache["nummern"][number] = records
        stats["drucksachen"] += len(found)
        stats["drucksachen_failed"] = stats.get("drucksachen_failed", 0) + len(part) - len(found)
        return len(found)

    def fetch_texts(part: list[str]) -> int:
        nonlocal changed
        found = dip.fetch_drucksache_texts(client, part, page_pause=NUMBER_LOOKUP_PAUSE)
        for drucksache_id, text in found.items():
            texts_cache["texte"][drucksache_id] = {"text": text}
        stats["texte"] += len(found)
        stats["texte_failed"] += len(part) - len(found)
        changed = changed or bool(found)  # only misses are asked, so anything found is new
        return len(found)

    try:
        numbers, _ids = antrag_text.fetch_targets(reports, cache)
        if run(numbers, dip.DRUCKSACHE_BATCH, fetch_numbers, "drucksachen_failed"):
            return
        _numbers, ids = antrag_text.fetch_targets(reports, cache)
        run(ids, dip.DRUCKSACHE_TEXT_BATCH, fetch_texts, "texte_failed")
    finally:
        if changed:
            save()


#: How the summary line names each cross-check cause (stammdaten.CAUSES).
_CROSSCHECK_CAUSE_LABELS = {
    "near_stand": "near the Stand",
    "refiled": "re-filed",
    "change_on_vote_day": "change on the vote's day",
    "shift_between_groups": "shift between groups",
    "roll_call_short": "roll-call short",
    "unexplained": "unexplained",
}


def _roll_calls(count: int) -> str:
    return f"{count} roll-call" + ("" if count == 1 else "s")


def write_crosscheck_report(path: Path, text: str | None) -> bool:
    """Write ``text`` as the cross-check report at ``path``, or remove the
    report for None, in the private directory ``registry.ensure_private_dir``
    accepts. An OSError (a symlinked or foreign directory, a full disk) is one
    note on stderr, not a failure: False then, True when done."""
    try:
        registry.ensure_private_dir(path.parent)
        if text is None:
            path.unlink(missing_ok=True)
        else:
            dip.write_text_atomic(path, text)
    except OSError as exc:
        print(f"note: [stammdaten] the cross-check report could not be {'removed' if text is None else 'written'}: {exc}",
              file=sys.stderr)
        return False
    return True


def log_seat_crosscheck(database_path: Path) -> None:
    """C1 step 5: the store's seat counts against its roll-call totals. Writes
    every disagreement to ``stammdaten.crosscheck_path`` (private, D9), prints
    one summary line (with the Stimmen E4 re-filed, listed in the report), and
    warns for disagreements near the Stand (D6, E4 item 2),
    in no known shape, or not comparable. Never fails the build: a new
    misattribution on a roll-call page must not stop a routine update."""
    path = stammdaten.crosscheck_path(database_path)
    try:
        conn = sqlite_open.open_readonly(database_path)
        try:
            result = stammdaten.crosscheck(conn)
        finally:
            conn.close()
    except sqlite3.Error as exc:
        print(f"note: [stammdaten] no cross-check, the store could not be read: {exc}", file=sys.stderr)
        return
    if result is None:
        # A report left from an earlier build would describe seat counts the store no longer holds.
        write_crosscheck_report(path, None)
        print("stammdaten: no cross-check, MdB-Stammdaten nicht geladen", file=sys.stderr)
        return
    by_cause: dict[str, list[str]] = {cause: [] for cause in stammdaten.CAUSES}
    for row in result.disagreements:
        if row["vote_id"] not in by_cause[row["cause"]]:
            by_cause[row["cause"]].append(row["vote_id"])
    disagreeing = sum(len(ids) for ids in by_cause.values())
    not_compared = {"without_seat_count": result.without_seat_count, "without_totals": result.without_totals,
                    "with_unbekannt": result.with_unbekannt, "moves_inconsistent": result.moves_inconsistent}
    report = {
        "stand": result.stand, "sha256": result.sha256,
        "compared": result.compared, "agree": result.compared - disagreeing,
        "roll_calls_by_cause": by_cause, "not_compared": not_compared,
        "disagreements": result.disagreements,
        "refiled": result.refiled,
    }
    written = write_crosscheck_report(path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    causes =", ".join(f"{len(ids)} {_CROSSCHECK_CAUSE_LABELS[cause]}" for cause, ids in by_cause.items() if ids)
    skipped = sum(map(len, not_compared.values()))
    moved_in = len({move["vote_id"] for move in result.refiled})
    print(f"stammdaten: cross-check of {_roll_calls(result.compared)} against the seat counts: "
          f"{report['agree']} agree, {disagreeing} disagree" + (f" ({causes})" if causes else "")
          + (f"; {len(result.refiled)} Stimmen re-filed in {_roll_calls(moved_in)}" if result.refiled else "")
          + (f"; {skipped} not compared" if skipped else "") + (f"; report: {path}" if written else ""), file=sys.stderr)
    stand_day = datetime.fromisoformat(result.stand).astimezone(timezone.utc).strftime("%d.%m.%Y")
    proved_until = date.fromisoformat(derive.last_proved_day(result.stand)).strftime("%d.%m.%Y")
    for ids, message in (
        (by_cause["unexplained"], "disagreement with the seat counts in no known shape"),
        (by_cause["near_stand"], f"disagreement after {proved_until}, {derive.STAMMDATEN_LAG_DAYS} days before the Stand "
                                 f"({stand_day}): the file may not record a change yet"),
        (result.with_unbekannt, "not compared, a group named Unbekannt"),
        (result.moves_inconsistent, "not compared, the re-filed Stimmen and the group totals disagree"),
        (result.without_seat_count, "not compared, no seat count on the date"),
        (result.without_totals, "not compared, no group totals"),
    ):
        if ids:
            print(f"warning: [stammdaten] {message}, {_roll_calls(len(ids))}: {', '.join(ids)}", file=sys.stderr)


def log_politikfelder_summary(database_path: Path, cache: dict[str, Any]) -> None:
    """One line per build, on every path: how many TOPs and votes the store tags by
    source, how many of them are ``not_fetched`` (a cache miss: run an online update),
    and any Sachgebiet label DIP now uses that the mapping does not know."""
    unknown = politikfelder.unknown_sachgebiete(cache)
    if unknown:
        print(
            f"warning: [politikfelder] Sachgebiet labels the mapping does not know, skipped: {sorted(unknown)}. "
            "Fix: map them in SACHGEBIET_TO_POLITIKFELD.",
            file=sys.stderr,
        )
    try:
        conn = sqlite_open.open_readonly(database_path)
        try:
            counts = {
                kind: dict(conn.execute(f"SELECT source, COUNT(DISTINCT {key}) FROM {table} GROUP BY source"))
                for kind, table, key in (
                    ("TOPs", "agenda_item_politikfelder", "agenda_item_id"),
                    ("Abstimmungen", "vote_politikfelder", "vote_id"),
                )
            }
        finally:
            conn.close()
    except sqlite3.Error as exc:
        print(f"note: [politikfelder] no summary, the store could not be read: {exc}", file=sys.stderr)
        return
    for kind, by_source in counts.items():
        listed = ", ".join(f"{n} {source}" for source, n in sorted(by_source.items(), key=lambda item: -item[1]))
        print(f"politikfelder: {kind}: {listed or 'none'}", file=sys.stderr)
    missing = sum(by_source.get("not_fetched", 0) for by_source in counts.values())
    if missing:
        print(
            f"warning: [politikfelder] {missing} TOPs or votes are not_fetched (not in the Vorgang cache). "
            "Fix: run an online update.",
            file=sys.stderr,
        )


def require_vorgang_cache_for_tags(
    database_path: Path, vorgang_cache: dict[str, Any] | None, output_dir: Path, entries: list[dict[str, Any]]
) -> None:
    """Refuse replay when a previously known TOP or vote becomes not_fetched, or a
    vote whose context (``votes.context_state``) was known, resolved or none, would
    become not_fetched, or a vote whose Antrag passage (``votes.passage_state``) was
    known, extracted or no_passage, would (a lost Drucksache text cache).
    Only an absent store or both absent legacy tag tables bypass this check."""
    if not database_path.exists():
        return
    try:
        conn = sqlite_open.open_readonly(database_path)
        try:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE name IN ('agenda_item_politikfelder', 'vote_politikfelder')"
            )}
            if not tables:
                version = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
                if type(version) is int and 0 < version < 5:
                    return
            if len(tables) != 2:
                raise DatabaseRebuildError(
                    f"Cannot check Politikfelder in {database_path}: incomplete store, tag tables are missing. "
                    "Fix: restore a complete store before replay"
                )
            tagged_tops, known_votes = (
                {row[0] for row in conn.execute(f"SELECT DISTINCT {key} FROM {table} WHERE source != 'not_fetched'")}
                for table, key in (("agenda_item_politikfelder", "agenda_item_id"), ("vote_politikfelder", "vote_id"))
            )
            # Named by today's rule: a store from before schema 21 keyed a TOP by
            # its position, and none of those ids is one the replay would write.
            stored_tops: dict[str, list[dict[str, Any]]] = {}
            for top, protocol_id, item_index, top_id in conn.execute("SELECT id, protocol_id, item_index, top_id FROM agenda_items"):
                stored_tops.setdefault(protocol_id, []).append({"id": top, "index": item_index, "top_id": top_id})
            known_tops = {
                agenda_occurrence_id(protocol_id, key)
                for protocol_id, tops in stored_tops.items() for top, key in zip(tops, agenda_keys(tops)) if top["id"] in tagged_tops
            }
            # A schema-5 store has no context yet, so there is nothing to lose.
            vote_columns = {row[1] for row in conn.execute("PRAGMA table_info(votes)")}
            known_contexts = (
                dict(conn.execute("SELECT id, context_state FROM votes WHERE context_state IN ('resolved', 'none')"))
                if "context_state" in vote_columns else {}
            )
            # Per vote and Drucksache: a vote quoting two Anträge can lose one text
            # while the other keeps the vote's state at extracted.
            known_passages = (
                {tuple(row) for row in conn.execute(
                    "SELECT vp.vote_id, d.document_number FROM vote_passages vp JOIN documents d ON d.id = vp.document_id "
                    "WHERE d.forderung_state IN ('extracted', 'no_passage')"
                )}
                if "passage_state" in vote_columns else set()
            )
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise DatabaseRebuildError(
            f"The store {database_path.resolve()} cannot be read for the Politikfelder check: {exc}. "
            "Fix: restore read access, release any database lock, or restore a healthy store before replay"
        ) from exc
    cache = vorgang_cache or politikfelder.empty_cache()
    missing_tops: set[str] = set()
    vote_sources: dict[str, str] = {}
    context_states: dict[str, str] = {}
    passage_answers: dict[str, antrag_text.VotePassages] = {}
    for entry in sorted(entries, key=entry_sort_key, reverse=True):
        report = entry["report"]
        item_tags, vote_tags = politikfelder.report_politikfelder(report, cache)
        contexts = politikfelder.report_vote_vorgaenge(report, cache)
        passages = antrag_text.report_vote_passages(report, cache, contexts)
        protocol_id = pulse_store.clean((report.get("protocol") or {}).get("id"))
        for key, (_tags, source) in zip(agenda_keys(report.get("agenda_items") or []), item_tags):
            if source == "not_fetched":
                missing_tops.add(agenda_occurrence_id(protocol_id, key))
        for _item, vote in derive.iter_report_votes(report):
            vote_id = pulse_store.clean(vote.get("id"))
            if vote_id:
                # Match persistence's final overwrite for normalized duplicate IDs.
                vote_sources[vote_id] = vote_tags[politikfelder.vote_key(vote)][1]
                context_states[vote_id] = contexts[politikfelder.vote_key(vote)].state
                passage_answers[vote_id] = passages[politikfelder.vote_key(vote)]
    regressed_tops = missing_tops & known_tops
    regressed_votes = {key for key, source in vote_sources.items() if source == "not_fetched"} & known_votes
    regressed_contexts = {key for key, state in context_states.items() if state == "not_fetched"} & known_contexts.keys()
    regressed_none = sum(1 for key in regressed_contexts if known_contexts[key] == "none")
    if regressed_tops or regressed_votes or regressed_contexts:
        raise DatabaseRebuildError(
            f"with the Vorgang cache {politikfelder.cache_path(output_dir)} as it is, a re-persist would leave "
            f"{len(regressed_tops)} previously known TOPs and {len(regressed_votes)} previously known votes "
            f"not_fetched and {len(regressed_contexts)} previously known vote contexts not_fetched "
            f"({len(regressed_contexts) - regressed_none} resolved, {regressed_none} none) "
            f"(TOP examples: {sorted(regressed_tops)[:3]}; vote examples: {sorted(regressed_votes)[:3]}; "
            f"context examples: {sorted(regressed_contexts)[:3]}). "
            "Fix: run an online update (it refills the cache) or restore the cache file, then re-run"
        )
    # A known passage is lost when its text left the cache, or when it is gone
    # because the cache lost its number's metadata. A vote that now has an abstract
    # (not_applicable) is DIP writing one later, not a loss.
    regressed_passages = set()
    for vote_id, number in known_passages:
        answer = passage_answers.get(vote_id)
        if answer is None or answer.state == "not_applicable":
            continue
        states = {p.number: p.state for group in answer.by_vorgang.values() for p in group}
        if states.get(number) == "not_fetched" or (number not in states and answer.metadata_missing):
            regressed_passages.add((vote_id, number))
    if regressed_passages:
        raise DatabaseRebuildError(
            f"with the Drucksache text cache {antrag_text.cache_path(output_dir)} as it is, a re-persist would leave "
            f"{len(regressed_passages)} known Antrag passages of votes not_fetched "
            f"(examples: {sorted(regressed_passages)[:3]}). "
            "Fix: run an online update (it refills the cache) or restore the cache file, then re-run"
        )


def repersist_cached_reports(
    output_dir: Path, database_path: Path, protocols: list[dict[str, Any]], *, preserve_roster: bool = True,
    today: date | None = None,
    vorgang_cache: dict[str, Any] | None = None,
    roster_ingest: Callable[[sqlite3.Connection], None] | None = None,
    without_stammdaten: bool = False,
    stamp: StoreStamp | None = None,
) -> tuple[list[dict[str, Any]], Rebuilt]:
    """``--offline --repersist``: every cached report into a fresh store, in the
    order an online build persists them, swapped in only if all of them
    persisted. Reden and Beiträge are first re-read from each report's cached
    XML; a report from before A1 without one stops the run. Returns the loaded entries (the render reuses them) and the
    ``Rebuilt`` result. Raises CachedReportError or DatabaseRebuildError
    with the previous store untouched, and StoreReplacedError when another
    process replaced it since ``stamp``. A caller that has read something for this
    replay already (``protocols``, ``vorgang_cache``) passes the stamp it took before."""
    stamp = stamp or StoreStamp(database_path, output_dir)
    recorded = recorded_exclusions(output_dir)
    cached = without_recorded_exclusions(output_dir, load_existing_detail_entries(output_dir, protocols, strict=True))
    reparse_cached_xml(output_dir, cached)
    require_parsed_reports(cached)
    entries = merge_detail_entries(protocols, cached, [])
    require_vorgang_cache_for_tags(database_path, vorgang_cache, output_dir, entries)
    rebuilt = rebuild_database_from_entries(
        database_path, entries, preserve_roster=preserve_roster, keep_if_unchanged=True,
        catalog=facts.load_sitting_catalog(output_dir / "data" / facts.CATALOG_FILENAME),
        today=today, upgrade=True, vorgang_cache=vorgang_cache, excluded_document_numbers=recorded,
        roster_ingest=roster_ingest, without_stammdaten=without_stammdaten,
        dip_bulk_dir=output_dir / "data" / dip_cache.BULK_DIRNAME, stamp=stamp,
    )
    with stamp.locked():
        write_classification_diagnostics(output_dir, cached)
    return cached, rebuilt


# ---------------------------------------------------------------------------
# LLM summary reuse
#
# Summaries cost money, so the default --summary-mode is "reuse": no LLM call is
# made, and summaries from the previous report are carried over into the new one.
# ---------------------------------------------------------------------------


# A summary is only worth keeping when it has text *and* the source chunks that
# back it up - the site never shows an unsourced summary.
def usable_llm_summary(summary: Any) -> bool:
    return (
        isinstance(summary, dict)
        and bool(summary.get("text"))
        and bool(summary.get("source_chunks"))
    )


# Keys under which an agenda item's summary can be matched across two builds:
# its TOP id first, its position in the sitting as a fallback.
def agenda_item_reuse_keys(item: dict[str, Any]) -> list[str]:
    keys = []
    top_id = str(item.get("top_id") or "").strip()
    if top_id:
        keys.append(f"top:{top_id}")
    if item.get("index") is not None:
        # A previous report is read without the cached-report load's checks; a
        # malformed index there matches nothing rather than failing the build.
        with contextlib.suppress(ValueError):
            keys.append(f"index:{source_index(item['index'])}")
    return keys


# Copy only source-compatible, fully cited summaries from the previous report.
def _reuse_valid_cached_summaries(
    report: dict[str, Any], existing_report: dict[str, Any] | None
) -> tuple[int, int]:
    existing_by_key: dict[str, dict[str, Any]] = {}
    for item in (existing_report or {}).get("agenda_items") or []:
        summary = item.get("llm_summary")
        if not usable_llm_summary(summary):
            continue
        for key in agenda_item_reuse_keys(item):
            existing_by_key[key] = summary

    reused = 0
    invalid = 0
    pdf_url = (report.get("protocol") or {}).get("pdf_url")
    for item in report.get("agenda_items") or []:
        top = {
            "top_id": item.get("top_id"),
            "heading": item.get("heading"),
            "speeches": item.get("xml_speakers") or [],
        }
        current_valid, _ = dip.validate_usable_summary(item.get("llm_summary"), top, pdf_url=pdf_url)
        if current_valid:
            continue
        for key in agenda_item_reuse_keys(item):
            summary = existing_by_key.get(key)
            if summary:
                valid, reason = dip.validate_usable_summary(summary, top, pdf_url=pdf_url)
                if valid:
                    item["llm_summary"] = copy.deepcopy(summary)
                    reused += 1
                else:
                    invalid += 1
                    print(
                        f"warning: cached summary for {item.get('top_id') or item.get('index')} "
                        f"was not reused ({reason or 'invalid_citations'}).",
                        file=sys.stderr,
                    )
                break

    return reused, invalid


def reuse_existing_llm_summaries(report: dict[str, Any], existing_report: dict[str, Any] | None) -> None:
    reused, invalid = _reuse_valid_cached_summaries(report, existing_report)
    report["summary_generation"] = {
        "enabled": False,
        "mode": "reuse",
        "reason": "refresh not requested",
        "reused_top_count": reused,
        "invalid_cache_count": invalid,
        "generated_top_count": 0,
        "available_top_count": sum(
            1 for item in report.get("agenda_items") or [] if usable_llm_summary(item.get("llm_summary"))
        ),
    }


def reconcile_generated_and_cached_summaries(
    report: dict[str, Any],
    existing_report: dict[str, Any] | None,
) -> None:
    """Fill generation gaps from validated cache and keep provenance counters exact."""
    fallback_count, invalid_cache_count = _reuse_valid_cached_summaries(report, existing_report)
    generation = report.setdefault("summary_generation", {})
    generation["reused_top_count"] = fallback_count
    generation["invalid_cache_count"] = invalid_cache_count

    raw = (report.setdefault("acquisition", {}).get("summaries") or {})
    eligible = int(raw.get("eligible") or 0)
    generated = int(raw.get("generated") or 0)
    pdf_url = (report.get("protocol") or {}).get("pdf_url")
    valid_top_ids: set[str] = set()
    valid_count = 0
    for item in report.get("agenda_items") or []:
        top = {
            "top_id": item.get("top_id"),
            "heading": item.get("heading"),
            "speeches": item.get("xml_speakers") or [],
        }
        if len(dip.summary_source_chunks(top)) < dip.SUMMARY_CHUNK_MIN:
            continue
        valid, _ = dip.validate_usable_summary(item.get("llm_summary"), top, pdf_url=pdf_url)
        if valid:
            valid_count += 1
            valid_top_ids.add(str(item.get("top_id") or item.get("index") or "unknown"))

    failures = [
        failure
        for failure in generation.get("failures") or []
        if str(failure.get("top_id") or "unknown") not in valid_top_ids
    ]
    generation["failures"] = failures
    generation["available_top_count"] = valid_count
    reused = max(0, valid_count - generated)
    raw_failed = int(raw.get("failed") or 0)
    failed = max(len(failures), raw_failed - fallback_count)
    omitted = max(0, eligible - generated - reused - failed)
    failure_reasons = tuple(
        dict.fromkeys(
            str(reason)
            for reason in (
                [failure["reason"] for failure in failures]
                or (raw.get("failure_reasons") or [])
            )
        )
    ) if failed else ()
    if failed:
        state = publication.AcquisitionState.PARTIAL if valid_count else publication.AcquisitionState.FAILED
    elif omitted:
        state = publication.AcquisitionState.PARTIAL
    else:
        state = publication.AcquisitionState.COMPLETE
    acquired_at = raw.get("acquired_at")
    if reused and not acquired_at:
        acquired_at = _prior_acquired_at(existing_report, "summaries")
    report["acquisition"]["summaries"] = publication.DomainFacts(
        domain="summaries",
        acquisition_state=state,
        source="llm-with-bundestag-citations",
        records=valid_count,
        reused=reused,
        rejected=failed,
        failure_reasons=failure_reasons,
        acquired_at=acquired_at,
        attempted_at=raw.get("attempted_at"),
        attempted=bool(raw.get("attempted")),
        counters={
            "eligible": eligible,
            "generated": generated,
            "omitted": omitted,
            "failed": failed,
            "fallbacks": fallback_count,
        },
    ).as_dict()


def carry_forward_vote_provenance(report: dict[str, Any], existing_report: dict[str, Any] | None) -> None:
    """Keep a vote's XLSX link when a rescan found no link this time.

    The SQLite store is rebuilt from these reports every run, so the report is
    the only place a previously found link survives. A vote ages out of the
    Namenslisten page's 200-row window: without this the next build reverts
    it to no link.

    The official result is deliberately NOT carried forward: every vote this
    function sees was just fetched fresh by fetch_roll_call_vote_detail, which
    always sets result_raw/result_source, so "not official this time" is never
    missing data - it is this run's own scrape (with today's parser) disagreeing
    with a cached run. Carrying the old value forward would silently revert any
    parser fix - a rescan that now correctly refuses a match (e.g. a "nicht
    angenommen" negation the old parser missed) must not have that refusal
    overwritten by the stale cached "official" result.
    """
    previous_votes: dict[str, dict[str, Any]] = {}
    for _, vote in derive.iter_report_votes(existing_report or {}):
        previous_votes.setdefault(pulse_html.vote_key(vote), vote)
    if not previous_votes:
        return
    for _, vote in derive.iter_report_votes(report):
        previous = previous_votes.get(pulse_html.vote_key(vote))
        if not previous:
            continue
        # The link was matched by (date, title); if either changed, the
        # old match no longer vouches for this vote.
        if (
            not vote.get("xlsx_url")
            and not vote.get("xlsx_ambiguous")
            and previous.get("xlsx_url")
            and vote.get("date") == previous.get("date")
            and dip.title_match_key(vote.get("title")) == dip.title_match_key(previous.get("title"))
        ):
            vote["xlsx_url"] = previous["xlsx_url"]


def reuse_existing_dossier_enrichments(
    report: dict[str, Any],
    existing_report: dict[str, Any] | None,
    *,
    votes: bool,
    profiles: bool,
    recommendations: list[dict[str, Any]] | None = None,
) -> None:
    """Carry cached optional data forward when this update does not refresh it.
    Carried votes then go where ``vote_links`` puts them under this run's TOPs,
    never where the cached report had them (review checklist class 2), and are
    interpreted again from this run's DIP records and ``recommendations``, the
    chair's announcements in its XML (None: no XML at hand), as a replay does."""
    carry_forward_vote_provenance(report, existing_report)
    # A run that fetched no vote carries every cached one, from all cached TOPs
    # (a repeated top_id included) and the sitting votes alike; vote_links then
    # places each under this run's TOPs.
    carry_all = votes and not vote_links.report_votes(report)
    if carry_all:
        report["sitting_votes"] = copy.deepcopy(list(vote_links.report_votes(existing_report or {}).values()))
    elif votes and not report.get("sitting_votes") and (existing_report or {}).get("sitting_votes"):
        report["sitting_votes"] = copy.deepcopy(existing_report["sitting_votes"])
    existing_by_key: dict[str, dict[str, Any]] = {}
    for item in (existing_report or {}).get("agenda_items") or []:
        for key in agenda_item_reuse_keys(item):
            existing_by_key[key] = item

    for item in report.get("agenda_items") or []:
        previous = next(
            (existing_by_key[key] for key in agenda_item_reuse_keys(item) if key in existing_by_key),
            None,
        )
        if not previous:
            continue
        # Cached votes are kept whole and only for an item the cache identifies
        # unambiguously (equal top_id when both have one): an index match alone
        # can be another TOP. Nothing is merged into a TOP that has votes.
        top_ids = {str(item.get("top_id") or ""), str(previous.get("top_id") or "")} - {""}
        if votes and not carry_all and not derive.item_votes(item) and derive.item_votes(previous) and len(top_ids) <= 1:
            item["votes"] = copy.deepcopy(previous["votes"])
        if not profiles:
            continue

        attach_speaker_profiles(item, speaker_profiles(previous))

    if votes:
        vote_links.attribute_votes(report)
        dip.interpret_report_votes(report, recommendations)
    if not profiles:
        return

    previous_members = {
        (str(member.get("name") or ""), str(member.get("faction") or "")): member
        for _, vote in derive.iter_report_votes(existing_report or {})
        for member in (vote.get("members") or [])
    }
    for _, vote in derive.iter_report_votes(report):
        for member in vote.get("members") or []:
            cached = previous_members.get(
                (str(member.get("name") or ""), str(member.get("faction") or ""))
            )
            if "abgeordnetenwatch" not in member and cached and "abgeordnetenwatch" in cached:
                member["abgeordnetenwatch"] = copy.deepcopy(cached["abgeordnetenwatch"])


def _report_profile_counts(report: dict[str, Any]) -> tuple[int, int]:
    targets = 0
    records = 0
    for item in report.get("agenda_items") or []:
        for speech in item.get("xml_speakers") or []:
            speaker = speech.get("speaker") or {}
            targets += 1
            if (speaker.get("abgeordnetenwatch") or {}).get("url"):
                records += 1
    for _, vote in derive.iter_report_votes(report):
        for member in vote.get("members") or []:
            targets += 1
            if (member.get("abgeordnetenwatch") or {}).get("url"):
                records += 1
    return records, targets


def _prior_acquired_at(existing_report: dict[str, Any] | None, domain: str) -> str | None:
    return (
        (((existing_report or {}).get("acquisition") or {}).get(domain) or {}).get("acquired_at")
    )


def _keep_prior_scan_end(report: dict[str, Any], existing_report: dict[str, Any] | None) -> None:
    """Votes reused from the cache keep the evidence their scan recorded.

    validation_summary.roll_call_scan_end says how the roll-call scan ended
    (date_passed / list_end). A build that does not scan writes "not_scanned"
    for itself, which must not erase what the reused votes were verified by.
    A report cached before the field existed has none, and stays unverified.
    """
    prior_summary = (existing_report or {}).get("validation_summary") or {}
    prior = prior_summary.get("roll_call_scan_end")
    if prior:
        summary = report.setdefault("validation_summary", {})
        summary["roll_call_scan_end"] = prior
        # The shortfall the scan recorded travels with the votes: a build that
        # does not scan writes 0 for itself, which must not un-hold a sitting.
        for counter in (
            "unmatched_roll_call_vote_count",
            "roll_call_vote_candidate_count",
            "matched_roll_call_vote_count",
            "roll_call_scan_pages",
        ):
            if counter in prior_summary:
                summary[counter] = prior_summary[counter]
        # The carried votes stand where this run's TOPs put them, so which of them
        # hang on no TOP is said again, from the votes that scan listed. Without
        # that list the prior count stays: it may hold votes the report does not.
        candidates = ((existing_report or {}).get("api_records") or {}).get("roll_call_vote_candidates")
        if candidates:
            report.setdefault("api_records", {})["roll_call_vote_candidates"] = copy.deepcopy(candidates)
            dip.restate_unmatched_votes(report)


def annotate_report_acquisition(
    report: dict[str, Any],
    existing_report: dict[str, Any] | None,
    *,
    vote_scan_pages: int,
    profile_resolver: Any | None,
    summary_mode: str,
) -> None:
    """Finalize report-level optional-domain provenance after reuse/enrichment."""
    acquisition = report.setdefault("acquisition", {})

    vote_records = len(list(derive.iter_report_votes(report)))
    prior_votes = ((existing_report or {}).get("acquisition") or {}).get("votes")
    if vote_scan_pages == 0:
        # No scan this run: the votes on the report are the cached ones, so
        # they keep the state their acquisition recorded (partial and failed
        # included). Only a report that never recorded one has nothing to keep;
        # its votes are unknown provenance (no acquired_at), not "complete".
        if prior_votes:
            # The prior evidence vouches for the votes it verified. If a re-parse
            # (different top_ids) left some of them without an item to sit on,
            # it no longer does: the sitting reads as unverified and a backfill
            # acquires it again.
            unique_now = len({pulse_html.vote_key(v) for _, v in derive.iter_report_votes(report)})
            if unique_now >= int(prior_votes.get("records") or 0):
                _keep_prior_scan_end(report, existing_report)
            acquisition["votes"] = publication.DomainFacts(
                domain="votes",
                acquisition_state=prior_votes.get("acquisition_state") or "not_requested",
                source="bundestag-roll-call",
                records=vote_records,
                reused=vote_records,
                rejected=int(prior_votes.get("rejected") or 0),
                failure_reasons=tuple(prior_votes.get("failure_reasons") or ()),
                acquired_at=prior_votes.get("acquired_at"),
                attempted_at=prior_votes.get("attempted_at"),
                attempted=bool(prior_votes.get("attempted")),
            ).as_dict()
        else:
            acquisition["votes"] = publication.DomainFacts(
                domain="votes",
                acquisition_state=(
                    publication.AcquisitionState.COMPLETE
                    if vote_records
                    else publication.AcquisitionState.NOT_REQUESTED
                ),
                source="bundestag-roll-call",
                records=vote_records,
                reused=vote_records,
            ).as_dict()
    # With a scan the result of that scan stands as it is (enrich_with_api wrote
    # its state): nothing is merged from the cache and no earlier verification
    # is restored. A scan that failed for a transient reason never gets here
    # when the cache holds votes (write_report_and_page keeps the cached dossier).

    profile_records, _profile_targets = _report_profile_counts(report)
    if profile_resolver is None:
        profile_state = (
            publication.AcquisitionState.COMPLETE
            if profile_records
            else publication.AcquisitionState.NOT_REQUESTED
        )
        acquisition["profiles"] = publication.DomainFacts(
            domain="profiles",
            acquisition_state=profile_state,
            source="abgeordnetenwatch",
            records=profile_records,
            reused=profile_records,
            acquired_at=_prior_acquired_at(existing_report, "profiles") if profile_records else None,
        ).as_dict()
    else:
        now = dip.utc_now()
        acquisition["profiles"] = publication.DomainFacts(
            domain="profiles",
            acquisition_state=publication.AcquisitionState.COMPLETE,
            source="abgeordnetenwatch",
            records=profile_records,
            acquired_at=now if profile_records else None,
            attempted_at=now,
            attempted=True,
        ).as_dict()

    if summary_mode == "reuse":
        eligible = sum(
            1
            for item in report.get("agenda_items") or []
            if len(
                dip.summary_source_chunks(
                    {
                        "top_id": item.get("top_id"),
                        "heading": item.get("heading"),
                        "speeches": item.get("xml_speakers") or [],
                    }
                )
            )
            >= dip.SUMMARY_CHUNK_MIN
        )
        reused = sum(
            1
            for item in report.get("agenda_items") or []
            if usable_llm_summary(item.get("llm_summary"))
        )
        invalid = min(
            max(0, eligible - reused),
            int((report.get("summary_generation") or {}).get("invalid_cache_count") or 0),
        )
        omitted = max(0, eligible - reused - invalid)
        if invalid:
            summary_state = (
                publication.AcquisitionState.PARTIAL
                if reused
                else publication.AcquisitionState.FAILED
            )
            reasons = ("invalid_citations",)
        elif reused:
            summary_state = publication.AcquisitionState.COMPLETE
            reasons = ()
        else:
            summary_state = publication.AcquisitionState.NOT_REQUESTED
            reasons = ()
        acquisition["summaries"] = publication.DomainFacts(
            domain="summaries",
            acquisition_state=summary_state,
            source="llm-with-bundestag-citations",
            records=reused,
            reused=reused,
            rejected=invalid,
            failure_reasons=reasons,
            acquired_at=_prior_acquired_at(existing_report, "summaries") if reused else None,
            counters={
                "eligible": eligible,
                "generated": 0,
                "omitted": omitted,
                "failed": invalid,
                "fallbacks": 0,
            },
        ).as_dict()


def keep_cached_dossier_when_votes_failed(
    report: dict[str, Any], existing_report: dict[str, Any] | None, vote_scan_pages: int
) -> None:
    """A vote scan that failed for a transient reason must not replace a cached
    dossier that holds votes.

    The dossier is skipped like any dossier whose refresh failed (the build
    keeps the cached one whole), so a network blip cannot turn verified votes
    into a partial sitting. Without cached votes the failed scan stands.
    """
    if vote_scan_pages == 0 or existing_report is None:
        return
    fresh = (report.get("acquisition") or {}).get("votes") or {}
    cached_votes = any(True for _ in derive.iter_report_votes(existing_report))
    if not cached_votes:
        return
    transient = {"source_unavailable", "source_changed"} & set(fresh.get("failure_reasons") or ())
    if fresh.get("acquisition_state") in {"partial", "failed"} and transient:
        raise dip.DipError(
            f"Roll-call scan failed ({', '.join(sorted(transient))}); keeping the cached dossier with its votes."
        )
    # A scan that reads as complete but attaches no vote at all to a sitting whose
    # cache holds some is more likely a shortened or stale list page than a
    # sitting that lost its votes: keep the cached dossier and say so.
    if fresh.get("acquisition_state") == "complete" and not int(fresh.get("records") or 0):
        raise dip.DipError(
            "Roll-call scan attached no vote although the cached dossier holds some; keeping the cached dossier."
        )


# Build one complete dossier for a single sitting and write both of its files.
#
# The heavy lifting (XML download, agenda/speech extraction, DIP lookups,
# roll-call scraping, LLM summaries) happens in validate_dip_protocol.build_report.
# This function only assembles the argparse.Namespace that function expects, then
# lets the enabled feature components enrich the resulting report.
def write_report_and_page(
    protocol: dict[str, Any],
    output_dir: Path,
    api_key: str,
    sleep: float,
    person_limit: int,
    vote_scan_pages: int,
    roll_call_list_id: str | None,
    summary_mode: str,
    summary_provider: str,
    anthropic_api_key: str | None,
    gemini_api_key: str | None,
    summary_model: str | None,
    existing_report: dict[str, Any] | None,
    profile_resolver: Any | None = None,
    mp_lookup: dict[str, str] | None = None,
    features: Selection | None = None,
    include_dev_view: bool = False,
    summary_max_calls: int = 25,
    summary_timeout: float = 60,
    database_page_href: str | None = None,
    roll_call_page_cache: dict[str, str] | None = None,
    vorgang_cache: dict[str, Any] | None = None,
    person_cache: dict[str, dict[str, Any]] | None = None,
    xml_pacer: dip.XmlPacer | None = None,
    vorgang_drucksachen_cache: dict[str, dict[str, Any]] | None = None,
    save_dip_caches: Callable[[], None] | None = None,
    dip_breaker: dip.DipBreaker | None = None,
    stamp: StoreStamp | None = None,
) -> dict[str, Any]:
    if stamp is not None:
        stamp.require_unchanged()  # before the requests this sitting would cost
    features = publication_selection()
    # "reuse" is a mode of *this* script, not of the report builder: tell the
    # builder not to call an LLM, then fill summaries in below from the cached
    # report via the summaries component.
    effective_summary_mode = "off" if summary_mode == "reuse" else (
        "auto" if summary_mode == "required" else summary_mode
    )
    # The downloaded XML, kept only with an accepted report, and the chair's announcements in it.
    xml_sink: dict[str, Any] = {}
    args = argparse.Namespace(
        api_key=api_key,
        protocol_id=str(protocol["id"]),
        document_number=None,
        limit_tops=None,
        person_limit=person_limit,
        vote_scan_pages=vote_scan_pages,
        roll_call_list_id=roll_call_list_id,
        summary_mode=effective_summary_mode,
        summary_provider=summary_provider,
        anthropic_api_key=anthropic_api_key,
        gemini_api_key=gemini_api_key,
        summary_model=summary_model,
        summary_max_calls=summary_max_calls,
        summary_timeout=summary_timeout,
        # A cache may satisfy some or all required summaries. Without a cache,
        # fail before making any provider calls when the budget cannot suffice.
        summary_required_preflight=summary_mode == "required" and existing_report is None,
        sleep=sleep,
        roll_call_page_cache=roll_call_page_cache,
        person_cache=person_cache,
        vorgang_drucksachen_cache=vorgang_drucksachen_cache,
        dip_breaker=dip_breaker,
        xml_sink=xml_sink,
        xml_pacer=xml_pacer,
    )
    try:
        report = dip.build_report(args, protocol=protocol)
    finally:
        # What this sitting fetched stays fetched, even when it failed part-way.
        if save_dip_caches is not None:
            save_dip_caches()
    keep_cached_dossier_when_votes_failed(report, existing_report, vote_scan_pages)
    if summary_mode in {"auto", "required"}:
        reconcile_generated_and_cached_summaries(report, existing_report)
    # Cached votes carry forward when this run did not scan.
    reuse_existing_dossier_enrichments(
        report,
        existing_report,
        votes=vote_scan_pages == 0,
        profiles=profile_resolver is None,
        recommendations=xml_sink.get("vote_recommendations"),
    )
    # Post-processing steps supplied by enrichment components. In reuse mode the
    # summaries component carries cached summaries over; aw-profiles attaches
    # abgeordnetenwatch profiles to speakers and vote members.
    components = {
        component.feature.id: component
        for component in feature_loader.load(features, include_dev_view=include_dev_view)
    }
    enrich_context = {
        "summary_mode": summary_mode,
        "existing_report": existing_report,
        "profile_resolver": profile_resolver,
        "reuse_existing_llm_summaries": reuse_existing_llm_summaries,
        "enrich_report_with_profiles": enrich_report_with_profiles,
    }
    for feature_id in ("summaries", "aw-profiles"):
        component = components.get(feature_id)
        if component:
            component.enrich_report(report, enrich_context)
    annotate_report_acquisition(
        report,
        existing_report,
        vote_scan_pages=vote_scan_pages,
        profile_resolver=profile_resolver,
        summary_mode=summary_mode,
    )
    if summary_mode == "required":
        missing = []
        for item in report.get("agenda_items") or []:
            top = {
                "top_id": item.get("top_id"),
                "heading": item.get("heading"),
                "speeches": item.get("xml_speakers") or [],
            }
            if len(dip.summary_source_chunks(top)) < dip.SUMMARY_CHUNK_MIN:
                continue
            valid, _ = dip.validate_usable_summary(
                item.get("llm_summary"),
                top,
                pdf_url=(report.get("protocol") or {}).get("pdf_url"),
            )
            if not valid:
                missing.append(str(item.get("top_id") or item.get("index")))
        if missing:
            raise dip.DipError(
                "Required summaries are incomplete for "
                + ", ".join(missing)
                + ". Fix: increase --summary-max-calls, provide provider credentials, or use --summary-mode auto."
            )
    # Before anything is written: the rebuild refuses an unmapped role and a corrected
    # end time that no longer fits too, but by then this report would have taken the
    # place of the one that is cached.
    derive.check_sprechrollen([report])
    pulse_store.corrected_end(report.get("protocol") or {})
    with stamp.locked() if stamp is not None else contextlib.nullcontext():
        if "text" in xml_sink:
            xml_path = xml_cache_path(output_dir, normalized_document_number(protocol.get("dokumentnummer")))
            xml_path.parent.mkdir(parents=True, exist_ok=True)
            dip.write_text_atomic(xml_path, xml_sink["text"])
        return write_report_files(
            report,
            output_dir,
            mp_lookup,
            features,
            include_dev_view=include_dev_view,
            database_page_href=database_page_href,
            vorgang_cache=vorgang_cache,
        )


# ---------------------------------------------------------------------------
# PAGE: database.html - "Daten"
#
# database.html used to be a browser-side explorer of 12 sample rows per
# table. It is now a download page: a distribution copy of the SQLite store
# (without the Fakt der Woche tables, and with speeches.paragraphs_json dropped,
# a duplicate of speeches.text), its CSV.gz files, and the SQL "recipes"
# executed at build time so a visitor can copy the SQL, run it against the
# file they just downloaded, and get the same
# rows. Everything the page shows - sizes, checksums, the Datenstand band, the
# recipe rows, the schema cards - is read from one manifest (datenstand.json)
# built by export_distribution_data(). The page itself never opens the build
# store.
# ---------------------------------------------------------------------------


def _prefix_range(prefix: str) -> tuple[str, str]:
    """Bounds for ``id >= ? AND id < ?``: a prefix match the primary-key index can serve (LIKE cannot)."""
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


def sqlite_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


# "47,2 MB" - German decimal comma, used everywhere the manifest reports a size.
def format_size_de(num_bytes: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}".replace(".", ",")
        value /= 1024
    return f"{num_bytes} B"


# One sqlite_master walk shared by the export step (CSV + manifest columns) and
# anything else that needs to describe every table read-only. Never used on a
# writable connection to the live build store.
def iter_tables(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    table_rows = conn.execute(
        """
        SELECT name, sql
        FROM sqlite_master
        WHERE type = 'table' AND substr(name, 1, 7) != 'sqlite_'
        ORDER BY name
        """
    ).fetchall()
    for table_row in table_rows:
        table = str(table_row["name"])
        columns = [
            {
                "cid": row["cid"],
                "name": row["name"],
                "type": row["type"] or "",
                "notnull": bool(row["notnull"]),
                "default": row["dflt_value"],
                "pk": bool(row["pk"]),
            }
            for row in conn.execute(f"PRAGMA table_info({sqlite_identifier(table)})")
        ]
        foreign_keys = [
            {
                "from": row["from"],
                "to_table": row["table"],
                "to_column": row["to"],
                "on_delete": row["on_delete"],
            }
            for row in conn.execute(f"PRAGMA foreign_key_list({sqlite_identifier(table)})")
        ]
        row_count = int(conn.execute(f"SELECT COUNT(*) AS n FROM {sqlite_identifier(table)}").fetchone()["n"])
        tables.append(
            {
                "name": table,
                "sql": table_row["sql"] or "",
                "columns": columns,
                "foreign_keys": foreign_keys,
                "row_count": row_count,
            }
        )
    return tables


# Column provenance for the manifest's data dictionary (F3.3/X2): almost every
# column comes from the DIP XML/API extraction. A short list of overrides marks
# the columns that come from elsewhere, so "primary sources only" is checkable
# per column instead of asserted for the whole page.
_COLUMN_SOURCE_ABGEORDNETENWATCH = {
    ("mps", "aw_politician_id"),
    ("mps", "profile_url"),
    ("mps", "birth_year"),
    ("mps", "gender"),
    ("mps", "profession"),
    ("mps", "wahlkreis"),
    ("mps", "bundesland"),
}
_TABLE_SOURCE_BUNDESTAG = {"votes", "vote_fractions", "vote_members", "vote_documents", "agenda_item_votes", "mdb_zugehoerigkeiten",
                           "mdb_stammdaten_stand"}
# Ready-made tables for reading without a join, created on the distribution copy.
# Their rows are stored in reading order, which their CSV keeps: sorted by their
# hashed key, a table opened in a spreadsheet would look shuffled.
OVERVIEW_TABLES = frozenset({"person_overview", "speech_overview", "vote_member_overview"})
# The Politikfeld tables are derived by scripts/politikfelder.py from DIP's
# Sachgebiet labels (proceedings.sachgebiet, which is raw DIP data and so stays
# "dip"); no model writes them. vote_proceedings is the same module's choice of
# the Vorgänge a vote is about; proceedings.abstract is DIP's text with the HTML
# stripped, so it stays "dip".
_TABLE_SOURCE_DERIVED = (
    set(registry.REGISTRY_TABLES)
    | {
        "mp_canonical", "sitting_coverage", *OVERVIEW_TABLES, "datenstand", "speech_rule_inputs", "agenda_item_politikfelder", "vote_politikfelder",
        "vote_proceedings", "vote_passages",
        # The project's own review of vote links (scripts/reviewed_vote_links.json).
        "vote_link_reviews",
        # Counted from mdb_zugehoerigkeiten (derive.party_seats), not read.
        "party_seats",
        # The local store's own schema version counter, not source data.
        "schema_migrations",
    }
)


# The outcome is chosen here from three sources (vote_result), and DIP's word on
# the Vorlage is turned into the ballot's, so the column is derived.
_COLUMN_SOURCE_DERIVED = {
    ("votes", "result_raw"),
    ("votes", "result_source"),
    # What result_raw refers to, read from the outcome wording or set by rule.
    ("votes", "result_scope"),
    # special_majority_procedure's regex over the title and Vorgang context.
    ("votes", "procedure_type"),
    # Inferred rejection-recommendation semantics and their supporting evidence.
    ("votes", "inverted"),
    ("votes", "inversion_source"),
    ("votes", "inversion_excerpt"),
    # Whether vote_proceedings found the vote's Vorgang (politikfelder.CONTEXT_STATES).
    ("votes", "context_state"),
    # The Antrag passage and its state (antrag_text), extracted from the DIP text.
    ("votes", "passage_state"),
    ("documents", "forderung"),
    ("documents", "forderung_state"),
    ("documents", "forderung_version"),
    # Computed from the counts / the speaker's role when persisting, not read.
    ("vote_fractions", "leading_vote"),
    # derive.vote_outcome and the Abweichler rules, written at persist.
    ("votes", "application_result"),
    ("votes", "abweichler_count"),
    ("vote_members", "abweichung"),
    # What a vote's TOP link rests on (vote_links.top_links).
    ("agenda_item_votes", "basis"),
    ("agenda_item_votes", "review_note"),
    # Which step of vote_links.top_links decided the vote's TOPs.
    ("votes", "top_link_step"),
    ("speeches", "sprechrolle"),
    ("speeches", "unattributed_char_count"),
    # The kind is decided by the parser from the sitting's wording and structure.
    ("contributions", "kind"),
    # The person register's own key and its abgeordnetenwatch matching outcome.
    ("mps", "person_id"),
    ("mps", "aw_match"),
    ("contributions", "parent_rede_id"),
    ("contributions", "sprechrolle"),
    # The Zugehörigkeit stretches are cut from the Stammdaten dates by the
    # interval rules (handover day, Mandat clipping, S5), not copied.
    ("mdb_zugehoerigkeiten", "valid_from"),
    ("mdb_zugehoerigkeiten", "valid_until"),
    # Whether a Protokoll file is cut short, and what an unprinted entry is, are
    # protocol_cut's verdict over the XML's notice and DIP's Aktivitäten (E16).
    ("protocols", "xml_cut"),
    ("protocols", "xml_cut_unplaced_reden"),
    ("unprinted_contributions", "kind"),
    # What a withheld unit would be: the parser's label or its withhold entry's
    # reads_as (validate_dip_protocol.would_be), not a DIP field.
    ("withheld_units", "would_be"),
    # What a nested turn of a withheld unit would be: its entry's turns reading.
    ("withheld_turns", "would_be"),
    # Why a unit is withheld, and the detail, are the project's codes and
    # messages (speech_kinds.WITHHELD_REASONS), not DIP fields.
    ("withheld_units", "reason"),
    ("withheld_units", "reason_detail"),
    ("withheld_contributions", "reason"),
    ("withheld_contributions", "reason_detail"),
    # An erased Beitrag's Kind is the parser's, as contributions.kind is.
    ("withheld_contributions", "kind"),
}


def column_source(table: str, column: str) -> str:
    if table in _TABLE_SOURCE_DERIVED or (table, column) in _COLUMN_SOURCE_DERIVED:
        return "derived"
    if (table, column) in _COLUMN_SOURCE_ABGEORDNETENWATCH:
        return "abgeordnetenwatch"
    if table in _TABLE_SOURCE_BUNDESTAG:
        return "bundestag.de"
    return "dip"


# The manifest source tags each licence layer of scripts/data_dictionary.json
# may carry. The layer is the column's licence (DATA.md); the tag is the coarser
# origin class. Our own ids and timestamps sit on source tables, so the
# metadata layers accept those tables' tags.
LICENSE_LAYER_SOURCES = {
    "dip": {"dip"},
    "dip-quellenangabe": {"dip"},
    "bundestag-abstimmungen": {"bundestag.de"},
    "bundestag-stammdaten": {"bundestag.de"},
    # Only mps.display_name/party_id use it, and the mps table is tagged dip.
    "dip-oder-bundestag-abstimmungen": {"dip"},
    "abgeordnetenwatch": {"abgeordnetenwatch"},
    "abgeordnetenwatch-mit-bundestag-fallback": {"abgeordnetenwatch"},
    "eigene-auswertung": {"derived"},
    "eigene-auswertung-uebernommene-quelldaten": {"derived", "dip"},
    "eigene-metadaten": {"dip", "bundestag.de"},
    "eigene-metadaten-zuordnung": {"derived", "dip"},
}


EXPORT_FORMAT = 44
REPO_ROOT = Path(__file__).resolve().parents[1]
EXPORTER_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
# The authored codebook inputs, by CodebookInputs field, as paths below REPO_ROOT.
CODEBOOK_INPUT_FILES = {
    "dictionary": "scripts/data_dictionary.json",
    "methods": "docs/data-methods.md",
    "license": "LICENSE-DATA.md",
    # The reviewed vote links: DATA.md states the review's figures from it, and
    # the release gate reads it as the export's commit holds it.
    "vote_links": "scripts/reviewed_vote_links.json",
    # The repository a release's DATA.md names as the place its release is published.
    "citation": "CITATION.cff",
}
# The data licence file: a codebook input, and a file of every generation.
LICENSE_FILE_NAME = Path(CODEBOOK_INPUT_FILES["license"]).name
DIP_TERMS_URL = "https://dip.bundestag.de/documents/nutzungsbedingungen_dip.pdf"
# The attribution name LICENSE-DATA.md uses; PRODUCT.md has not settled the product name.
ATTRIBUTION_NAME = "open-parlament"
# Per-Wahlperiode counts in DATA.md, in table order.
COVERAGE_COUNT_TABLES = ("agenda_items", "speeches", "contributions", "votes", "vote_members")
# Each counted table's rows joined to their protocol (LEFT: a row without one counts as unbekannt).
_COVERAGE_SOURCES = {
    "agenda_items": "agenda_items s LEFT JOIN protocols p ON p.id = s.protocol_id",
    "speeches": "speeches s LEFT JOIN protocols p ON p.id = s.protocol_id",
    "contributions": "contributions s LEFT JOIN protocols p ON p.id = s.protocol_id",
    "votes": "votes s LEFT JOIN protocols p ON p.id = s.protocol_id",
    "vote_members": "vote_members s JOIN votes v ON v.id = s.vote_id LEFT JOIN protocols p ON p.id = v.protocol_id",
}
assert set(_COVERAGE_SOURCES) == set(COVERAGE_COUNT_TABLES)
# speech_overview.heading stops here; agenda_items.heading runs to 48,000 characters,
# and a spreadsheet cell holds 32,767.
OVERVIEW_HEADING_CHARS = 300
# Exported in the SQLite file but not as a CSV extract: an internal version mark.
TABLES_WITHOUT_CSV = frozenset({"schema_migrations"})
BAUSTEINE_LABELS = {"votes": "Namentliche Abstimmungen", "aw-profiles": "abgeordnetenwatch-Profile", "mp-roster": "MdB-Kader"}
DATA_TABLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# A file name in a generation: no path, query or hidden-file syntax.
EXPORT_FILE_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
SYNTHETIC_REDE_ID_RE = re.compile(r"^[0-9]+:[0-9]+:[0-9]+$")

# All exported primary keys identify stable source rows or issued registry keys.
# The manifest derives their declared order directly from the table schema.

# The row whose name r1 and r3 show for a person, chosen once per person: a
# roster row first, then a speaker row, then by identity_key, a source key
# (mps.id is a hash). collect_abgeordnete orders a person's rows the same way,
# so the name is the one the Personenseite takes its heading from. Where
# another printing of the person only adds accents to that row's name, both show
# it: the export writes it to mp_canonical.accented_name (_write_accented_names).
REPRESENTATIVE_SQL = (
    "WITH representative AS (\n"
    "  SELECT person_id, COALESCE(accented_name, display_name) AS display_name, display_name AS sort_name FROM (\n"
    "    SELECT m.person_id, m.display_name, c.accented_name,\n"
    "           ROW_NUMBER() OVER (PARTITION BY m.person_id\n"
    "                              ORDER BY m.is_mdb DESC, m.xml_redner_id IS NULL, m.identity_key) AS rank\n"
    "    FROM mps m JOIN mp_canonical c ON c.mp_id = m.id\n"
    "  ) WHERE rank = 1\n"
    ")\n"
)


def _write_accented_names(conn: sqlite3.Connection) -> None:
    """Fill mp_canonical.accented_name, on every row of a person whose
    representative name another of their rows prints with more accents
    (registry.accented_label). Call it while the column is still empty."""
    names: dict[str, list[str]] = {}
    for row in conn.execute(
        "SELECT m.person_id, m.display_name, pr.evidence_json FROM mps m LEFT JOIN person_records pr ON pr.id = m.id"
    ):
        names.setdefault(row["person_id"], []).extend(registry.printed_names(dict(row)))
    shown = conn.execute(REPRESENTATIVE_SQL + "SELECT person_id, display_name FROM representative").fetchall()
    accented = [(label, person_id) for person_id, name in shown
                if (label := registry.accented_label(name, names[person_id])) is not None]
    conn.executemany("UPDATE mp_canonical SET accented_name = ? WHERE canonical_id = ?", accented)

# Output definitions shared verbatim by r1 and r3, which select the same columns.
_MP_ID_MEANING = "Konsolidierte Personenkennung (persons.id), im HTML nur Linkschlüssel."
_DISPLAY_NAME_MEANING = (
    "Anzeigename der repräsentativen Quellaufzeichnung: MdB-Kader vor XML-Redner, dann identity_key. Druckt eine "
    "Aufzeichnung der Person denselben Namen mit zusätzlichen Akzenten, auch als „Nachname, Vorname“, steht er in "
    "dieser Schreibweise (mp_canonical.accented_name). Ein Zusatz wie „, MdB, SPD“ gehört zu diesem Namen und muss "
    "nicht die Fraktion der Zeile sein."
)

# Parties are keyed by name across Wahlperioden (per-WP Fraktion identity is its
# own issue), so every recipe carries the Wahlperiode of its sitting and groups
# by it: no figure pools the SPD of WP 18 with the SPD of WP 21. The protocols
# table has no Wahlperiode column; it is the document number's prefix.
def _wahlperiode_sql(alias: str) -> str:
    return f"CAST(substr({alias}.document_number, 1, instr({alias}.document_number, '/') - 1) AS INTEGER)"


# The sitting's number within its Wahlperiode: the part after the slash as a
# number, so "21/99" comes before "21/100" (as text it comes after).
def _sitting_number_sql(alias: str) -> str:
    return f"CAST(substr({alias}.document_number, instr({alias}.document_number, '/') + 1) AS INTEGER)"


# The sitting of a vote: its own protocol, else the first sitting whose agenda
# item claims it, by Wahlperiode, then sitting number.
_VOTE_PROTOCOL_SQL = (
    "COALESCE((SELECT ai.protocol_id FROM agenda_item_votes aiv JOIN agenda_items ai ON ai.id = aiv.agenda_item_id\n"
    "                  JOIN protocols p0 ON p0.id = ai.protocol_id\n"
    "                  WHERE aiv.vote_id = v.id\n"
    "                  ORDER BY " + _wahlperiode_sql("p0") + ", " + _sitting_number_sql("p0") + ", p0.document_number LIMIT 1), v.protocol_id)"
)

# Output definitions of the wahlperiode column, by what the row counts.
_WP_SPEECH_MEANING = "Wahlperiode der Sitzung der Rede: Präfix der Protokollnummer (protocols.document_number) als Zahl."
_WP_VOTE_MEANING = (
    "Wahlperiode der Sitzung der Abstimmung: Präfix der Protokollnummer der ersten Sitzung (nach Wahlperiode, dann "
    "Sitzungsnummer als Zahl), deren TOP sie zugeordnet ist, ersatzweise von votes.protocol_id, als Zahl."
)
# The group r1, r2 and r7 count a Rede for: its Sprechrolle, else the Fraktion at
# the time of the Rede, else the party of the speaker's record.
_SPEECH_GROUP_SQL = (
    "CASE s.sprechrolle WHEN 'bundesregierung' THEN 'Bundesregierung' WHEN 'bundesrat' THEN 'Bundesrat'\n"
    "                            WHEN 'weitere' THEN 'weitere Sprechrolle'\n"
    "                            ELSE COALESCE(NULLIF(s.fraktion, ''), pa.name) END"
)
_SPEECH_GROUP_MEANING = "Gruppe der Rede: Bundesregierung, Bundesrat oder weitere Sprechrolle nach speeches.sprechrolle, sonst speeches.fraktion, ersatzweise die Partei der Redneraufzeichnung."

# The smallest share of a period's Reden words, in percent, that must be stored
# for an analysis over time to show the period as complete (N9, owner 2026-11-21).
COVERAGE_MINIMUM_PERCENT = 98
_WITHHELD_MAXIMUM_PERCENT = 100 - COVERAGE_MINIMUM_PERCENT
# r7 splits a Rede among the 1 to 3 Politikfelder of its TOP in whole sixths of
# a Zeichen, so its sums are integers and no digit depends on the row order.
assert all(6 % tags == 0 for tags in range(1, politikfelder.MAX_TAGS + 1)), "r7 splits Zeichen in sixths"


def _year_sql(column: str) -> str:
    return f"CAST(substr(NULLIF({column}, ''), 1, 4) AS INTEGER)"


# What LIMIT 5 does to a recipe ordered by Wahlperiode first.
_WP_LIMIT_METHOD = (
    "Die Ausgabe ist auf fünf Zeilen begrenzt; da zuerst nach Wahlperiode absteigend sortiert wird, zeigt sie die "
    "obersten Zeilen der jüngsten Wahlperiode und ältere Wahlperioden nur, wenn die jüngste weniger als fünf Zeilen hat."
)

# The rows of vote_fractions that are no Zusammenschluss (derive.NO_ZUSAMMENSCHLUSS).
_NO_ZUSAMMENSCHLUSS_SQL = "(" + ", ".join(f"'{name}'" for name in sorted(derive.NO_ZUSAMMENSCHLUSS)) + ")"

# r8 to r10 mark a share over fewer namentliche Abstimmungen than this: below it
# one Abstimmung moves the share by more than 3.3 percentage points.
FEW_VOTES = 30

# The Fraktionen whose parties hold ministries in a Bundesregierung formed in the
# Wahlperiode (CONTEXT.md, Regierungsfraktion), from the day the ministers were
# appointed (von, inclusive) to the day that changed (bis, exclusive; None: to the
# end of the Wahlperiode). The store does not hold this, and the MdB-Stammdaten
# list ministries for WP 21 only and only for ministers who are MdBs, so a
# change is entered by hand with its source, here and in the table of
# docs/data-methods.md, and the Stand below moves. A day of a Wahlperiode no row
# covers has none: a government still in office from the Wahlperiode before was
# not formed by this Bundestag.
REGIERUNGSFRAKTIONEN = (
    # https://www.bundestag.de/webarchiv/textarchiv/2013/48311241_kw51_kanzlerwahl_nachher-214202
    (18, "2013-12-17", None, ("CDU/CSU", "SPD")),
    # https://www.bundestag.de/webarchiv/textarchiv/2018/kw11-de-kanzlerwahl-regierung-vereidigung-546772
    (19, "2018-03-14", None, ("CDU/CSU", "SPD")),
    # https://www.bundestag.de/dokumente/textarchiv/2021/kw49-de-kanzlerwahl-bundesregierung-vereidigung-870148
    (20, "2021-12-08", "2024-11-07", ("BÜNDNIS 90/DIE GRÜNEN", "FDP", "SPD")),
    # The three FDP ministers were dismissed on 2024-11-07; Volker Wissing stayed after leaving the FDP.
    # https://www.bundestag.de/dokumente/textarchiv/2025/kw13-geschaeftsfuehrende-bundesregierung-1056536
    (20, "2024-11-07", None, ("BÜNDNIS 90/DIE GRÜNEN", "SPD")),
    # https://www.bundestag.de/dokumente/textarchiv/2025/kw19-de-kanzlerwahl-bundesregierung-vereidigung-1063998
    (21, "2025-05-06", None, ("CDU/CSU", "SPD")),
)
# The day somebody last checked that the open row still holds.
REGIERUNGSFRAKTIONEN_STAND = "23.12.2026"
_REGIERUNG_VALUES_SQL = ",\n".join(
    f"    ({wahlperiode}, '{von}', {repr(bis) if bis else 'NULL'}, '{fraktion}')"
    for wahlperiode, von, bis, fraktionen in REGIERUNGSFRAKTIONEN for fraktion in fraktionen
)

_FRAKTION_MEANING = "Fraktion oder Gruppe laut Stimmensummen (vote_fractions.party_id)"
_SELECTION_CAVEAT = (
    "Gezählt sind nur namentliche Abstimmungen, eine Auswahl, die nicht für alle Abstimmungen im Bundestag steht; wie "
    "Fraktionen und Gruppen sonst abstimmten, etwa per Handzeichen, speichert der Datensatz nicht."
)

# The recipes executed at build time against the distribution copy and
# rendered next to their SQL (design doc appendix, amended per the eng
# addendum: R1/R3 join mp_canonical). R1 groups by the canonical id and
# Wahlperiode, so its counts equal the pooled counts on the MP profile pages
# within one Wahlperiode, and its label names every group those Reden count for;
# R3 groups by the canonical id, Wahlperiode and Fraktion, so a member who
# switched Fraktion has one row per Fraktion.
#
# A "hidden" column is selected but never rendered as its own cell: a link key,
# or a figure only the CSV carries (r7 to r10). The "link" on a visible column says
# which kind of link to try resolving for that row (see resolve_entity_link).
# "truncate" caps a cell's visible text, keeping the full value in the HTML
# title attribute. "excerpt" is how many rows the page shows of a result
# without LIMIT, with a line that names the whole. "method"
# (counting rule and row order) and each column's "meaning" are written to
# DATA.md and the manifest only.
RECIPES: tuple[dict[str, Any], ...] = (
    {
        "id": "r1-meiste-reden",
        "title": "Wer hielt die meisten Reden?",
        # The window orders the names inside the label; a plain group_concat
        # joins them in any order.
        "sql": (
            REPRESENTATIVE_SQL.rstrip() + ",\n"
            "gruppe AS (\n"
            "  SELECT mc.canonical_id AS mp_id, " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + _SPEECH_GROUP_SQL + " AS fraktion,\n"
            "         COUNT(*) AS reden, SUM(s.char_count) AS zeichen\n"
            "  FROM speeches s\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  JOIN mp_canonical mc ON mc.mp_id = s.mp_id\n"
            "  GROUP BY 1, 2, 3\n"
            "),\n"
            "zeile AS (\n"
            "  SELECT mp_id, wahlperiode, reden, zeichen,\n"
            "         group_concat(fraktion, ', ') OVER (PARTITION BY mp_id, wahlperiode ORDER BY reden DESC, zeichen DESC, fraktion\n"
            "                                            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS fraktion\n"
            "  FROM gruppe\n"
            ")\n"
            "SELECT z.mp_id, z.wahlperiode, r.display_name, z.fraktion,\n"
            "       SUM(z.reden) AS reden, SUM(z.zeichen) AS zeichen\n"
            "FROM zeile z\n"
            "JOIN representative r ON r.person_id = z.mp_id\n"
            "GROUP BY z.mp_id, z.wahlperiode, r.display_name, z.fraktion\n"
            "ORDER BY z.wahlperiode DESC, SUM(z.reden) DESC, SUM(z.zeichen) DESC, z.mp_id\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "mp_id", "meaning": _MP_ID_MEANING, "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "display_name", "meaning": _DISPLAY_NAME_MEANING, "align": "text", "link": "mp"},
            {"name": "fraktion", "meaning": (
                "Alle Gruppen, für die diese Reden zählen, durch Komma und Leerzeichen getrennt: die mit den meisten Reden "
                "zuerst, dann nach Zeichen absteigend, dann nach Name. " + _SPEECH_GROUP_MEANING + " Leer, wenn keine der "
                "Reden eine Gruppe hat; hat nur ein Teil keine, zählt er mit und fehlt im Label."
            ), "align": "text"},
            {"name": "reden", "meaning": "Anzahl erfasster Reden dieser Person in dieser Wahlperiode über alle ihre Quellaufzeichnungen und alle genannten Gruppen.", "align": "num"},
            {"name": "zeichen", "meaning": "Summe von speeches.char_count der erfassten Reden dieser Person in dieser Wahlperiode; Zeichen, keine Zeit.", "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Je Wahlperiode gezählt, die jüngste zuerst. Die Spalte fraktion nennt, wofür die Reden zählen: Bundesregierung, "
            "Bundesrat oder weitere Sprechrolle, wenn die Person in dieser Rolle sprach, sonst die Fraktion oder Gruppe der "
            "Rede oder „fraktionslos“. Trifft in einer Wahlperiode mehreres zu, etwa nach einem Fraktionswechsel oder dem "
            "Eintritt in die Bundesregierung, nennt die Zeile alles, das mit den meisten Reden zuerst, und zählt alle Reden "
            "zusammen."
        ),
        "method": (
            "Gezählt wird je konsolidierter Person (mp_canonical) und Wahlperiode der Sitzung; Reden, deren "
            "Redneraufzeichnung keiner Person zugeordnet ist, fehlen. Je Person und Wahlperiode steht eine Zeile, auch "
            "wenn ihre Reden für mehrere Gruppen zählen. Die Gruppe wird für jede Rede einzeln bestimmt, nach derselben "
            "Regel wie in r2-textanteil-fraktion, nicht aus der repräsentativen Aufzeichnung der Person: Eine Rede in "
            "einer Sprechrolle zählt für die Rolle, auch wenn das Protokoll eine Fraktion nennt. Bei mehreren Gruppen "
            "zeigt die Zeile nicht, wie viele Reden auf jede entfallen. "
            "Reihenfolge: Wahlperiode absteigend, dann Reden, dann Zeichen absteigend, dann Kennung. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r2-textanteil-fraktion",
        "title": "Textanteil je Fraktion oder Gruppe",
        "sql": (
            "WITH sitting AS (\n"
            "  SELECT DISTINCT " + _wahlperiode_sql("p") + " AS wahlperiode, p.date FROM protocols p\n"
            "),\n"
            "daily AS (\n"
            "  SELECT si.wahlperiode, si.date, pa.name AS fraktion, ps.seats\n"
            "  FROM sitting si\n"
            "  JOIN party_seats ps ON ps.wahlperiode = si.wahlperiode AND ps.valid_from <= si.date\n"
            "                     AND (ps.valid_until IS NULL OR si.date < ps.valid_until)\n"
            "  JOIN parties pa ON pa.id = ps.party_id\n"
            "),\n"
            "complete AS (\n"
            "  SELECT d.wahlperiode, SUM(d.seats) AS seat_days FROM daily d GROUP BY d.wahlperiode\n"
            "  HAVING COUNT(DISTINCT d.date) = (SELECT COUNT(*) FROM sitting si WHERE si.wahlperiode = d.wahlperiode)\n"
            "),\n"
            "seat_share AS (\n"
            "  SELECT d.wahlperiode AS seat_wahlperiode, d.fraktion AS seat_fraktion, 100.0 * SUM(d.seats) / c.seat_days AS sitzanteil\n"
            "  FROM daily d JOIN complete c ON c.wahlperiode = d.wahlperiode\n"
            "  GROUP BY d.wahlperiode, d.fraktion, c.seat_days\n"
            "),\n"
            "speech_share AS (\n"
            "  SELECT " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + _SPEECH_GROUP_SQL + " AS fraktion,\n"
            "         COUNT(*) AS reden, SUM(s.char_count) AS zeichen,\n"
            "         ROUND(100.0 * SUM(s.char_count) / SUM(SUM(s.char_count)) OVER (PARTITION BY "
            + _wahlperiode_sql("p") + "), 1) AS anteil_prozent\n"
            "  FROM speeches s\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  GROUP BY 1, 2\n"
            ")\n"
            "SELECT r.wahlperiode, r.fraktion, r.reden, r.anteil_prozent,\n"
            "       CASE WHEN r.fraktion NOT IN ('Bundesregierung', 'Bundesrat', 'weitere Sprechrolle')\n"
            "            THEN ROUND(ss.sitzanteil, 1) END AS sitzanteil_prozent\n"
            "FROM speech_share r\n"
            "LEFT JOIN seat_share ss ON ss.seat_wahlperiode = r.wahlperiode AND ss.seat_fraktion = r.fraktion\n"
            "ORDER BY r.wahlperiode DESC, r.zeichen DESC, r.fraktion\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "reden", "meaning": "Anzahl erfasster Reden dieser Gruppe in dieser Wahlperiode mit Redneraufzeichnung.", "align": "num"},
            {"name": "anteil_prozent", "meaning": "Textanteil: Anteil der Gruppe an den Zeichen der Reden mit Redneraufzeichnung derselben Wahlperiode, Prozent mit einer Nachkommastelle; Zeichen sind keine Redezeit.", "align": "num"},
            {"name": "sitzanteil_prozent", "meaning": (
                "Mittlerer Sitzanteil des Zusammenschlusses (oder der Fraktionslosen) über die Sitzungstage der "
                "Wahlperiode im Store: Summe seiner Sitze an diesen Tagen (party_seats) geteilt durch die Summe aller "
                "Sitze an denselben Tagen, Prozent mit einer Nachkommastelle. An Tagen ohne Sitz zählt er 0. Leer "
                "für Sprechrollen, für Gruppen ohne Sitzzahl und für eine Wahlperiode, in der an einem Sitzungstag "
                "keine Sitzzahl vorliegt."
            ), "align": "num"},
        ),
        "seat_caveat": True,
        "depends_on": None,
        "caveat": (
            "Anteile je Wahlperiode, die jüngste zuerst: Fraktionen gleichen Namens aus verschiedenen Wahlperioden "
            "werden nicht zusammengezählt. Bundesregierung, Bundesrat und weitere Sprechrollen stehen als eigene Zeilen "
            "und zählen im Nenner mit. Nur die fünf obersten Zeilen erscheinen, sie ergeben daher zusammen nicht "
            "unbedingt 100 %."
        ),
        "method": (
            "Der Nenner ist je Wahlperiode SUM(char_count) über dieselben Reden, die gezählt werden: Reden mit "
            "Redneraufzeichnung in mps (innerer Join). Der Sitzanteil mittelt über alle Sitzungstage der Wahlperiode "
            "im Store (verschiedene protocols.date), dieselben Sitzungen mit Dossier, aus denen die Reden stammen; "
            "die Sitze eines Tages sind die party_seats-Zeilen derselben Wahlperiode, die ihn abdecken. Der Nenner "
            "enthält alle Zusammenschlüsse mit Sitzen und die Fraktionslosen, auch ohne Rede, sodass die gezeigten "
            "Sitzanteile zusammen weniger als 100 % ergeben können. Ein Zusammenschluss, den es nur einen Teil der "
            "Wahlperiode gab, zählt an den übrigen Tagen 0: Sein Wert ist der Mittelwert über die ganze Wahlperiode, "
            "nicht sein Anteil, solange er bestand. Die Gruppe wird über den Namen zugeordnet (parties.name). "
            "Reihenfolge: Wahlperiode absteigend, dann Zeichen (SUM(char_count)) absteigend, dann Gruppenname; die Zahl der "
            "Reden bestimmt die Reihenfolge nicht. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r3-abweichler",
        "title": "Wer stimmt am häufigsten anders als die Mehrheit der eigenen Fraktion oder Gruppe?",
        "sql": (
            REPRESENTATIVE_SQL
            + "SELECT mc.canonical_id AS mp_id, " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "       m.display_name, pa.name AS fraktion,\n"
            "       COUNT(DISTINCT vm.vote_id) AS abweichungen\n"
            "FROM vote_members vm\n"
            "JOIN votes v ON v.id = vm.vote_id\n"
            "JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "JOIN mp_canonical mc ON mc.mp_id = vm.mp_id\n"
            "JOIN representative m ON m.person_id = mc.canonical_id\n"
            "JOIN parties pa ON pa.id = vm.party_id\n"
            "WHERE vm.abweichung = 1\n"
            "GROUP BY mc.canonical_id, wahlperiode, pa.name\n"
            "ORDER BY wahlperiode DESC, abweichungen DESC, m.sort_name, mc.canonical_id, fraktion\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "mp_id", "meaning": _MP_ID_MEANING, "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "display_name", "meaning": _DISPLAY_NAME_MEANING, "align": "text", "link": "mp"},
            {"name": "fraktion", "meaning": "Fraktion oder Gruppe laut Stimme (vote_members.party_id); Stimmen fraktionsloser Mitglieder und solcher ohne erkennbaren Zusammenschluss sind ausgeschlossen.", "align": "text"},
            {"name": "abweichungen", "meaning": "Anzahl unterschiedlicher Abstimmungen mit eigenem Ja/Nein entgegen dem Ja/Nein-Mehrheitsvotum der eigenen Fraktion oder Gruppe, je Person, Wahlperiode und Fraktion oder Gruppe.", "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": "Je Wahlperiode gezählt, die jüngste zuerst.",
        "method": (
            "Gezählt werden unterschiedliche Abstimmungen je konsolidierter Person, Wahlperiode und Fraktion oder Gruppe, "
            "nicht einzelne Stimmen; wer die Fraktion gewechselt hat, erscheint mit einer Zeile je Fraktion. Gezählt wird "
            "vote_members.abweichung = 1: Die Stimmen der Namensliste müssen die Gruppensumme (vote_fractions) genau "
            "ergeben; fehlt einer Gruppe ein Mitglied oder hat sie keine Summe, zählt in ihr niemand (abweichung NULL). "
            "Enthaltungen, nicht abgegebene Stimmen, Abstimmungen ohne Ja/Nein-Mehrheitsvotum, fraktionslose Mitglieder "
            "und Mitglieder ohne erkennbaren Zusammenschluss zählen nicht. Reihenfolge: Wahlperiode absteigend, "
            "dann Abweichungen absteigend, dann Anzeigename ohne die ergänzten Akzente (mps.display_name der "
            "repräsentativen Aufzeichnung), Personenkennung und Fraktion. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r4-knappste-abstimmungen",
        "title": "Die knappsten namentlichen Abstimmungen",
        "sql": (
            "SELECT p.document_number, " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "       v.date, v.title, v.yes_count AS ja, v.no_count AS nein,\n"
            "       ABS(v.yes_count - v.no_count) AS differenz\n"
            "FROM votes v\n"
            "JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "WHERE v.yes_count IS NOT NULL AND v.no_count IS NOT NULL\n"
            "ORDER BY differenz ASC, v.date DESC, v.id\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "document_number", "meaning": "Protokollnummer der ersten Sitzung (nach Wahlperiode, dann Sitzungsnummer als Zahl), deren TOP die Abstimmung zugeordnet ist, ersatzweise Nummer von votes.protocol_id; im HTML nur Linkschlüssel.", "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "date", "meaning": "Datum der Abstimmung als ISO-Kalendertag YYYY-MM-DD, ohne Uhrzeit/Zeitzone.", "align": "text"},
            {"name": "title", "meaning": "Titel der Abstimmung laut Quelle (votes.title).", "align": "text", "link": "document", "truncate": 90},
            {"name": "ja", "meaning": "Zahl der Ja-Stimmen laut Abstimmungssumme.", "align": "num"},
            {"name": "nein", "meaning": "Zahl der Nein-Stimmen laut Abstimmungssumme.", "align": "num"},
            {"name": "differenz", "meaning": "Absoluter Abstand zwischen Ja- und Nein-Stimmen; keine Aussage zum erforderlichen Quorum.", "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": None,
        "method": (
            "Enthält auch Abstimmungen ohne zugeordneten Tagesordnungspunkt; deren Protokoll kommt aus votes.protocol_id. "
            "Gehört eine Abstimmung zu TOPs mehrerer Sitzungen, zählt die erste nach Wahlperiode, dann Sitzungsnummer als "
            "Zahl (21/99 vor 21/100). Eine Abstimmung ganz ohne Protokoll fehlt, ebenso eine, für die die Quelle keine "
            "Ja- oder Nein-Gesamtzahl nennt (votes.yes_count oder no_count NULL). Über alle Wahlperioden gereiht, nicht je Wahlperiode. "
            "Reihenfolge: Differenz aufsteigend, dann Datum absteigend, dann Kennung."
        ),
    },
    {
        "id": "r5-vorgaenge-meiste-reden",
        "title": "Vorgänge mit den meisten Reden",
        "sql": (
            "SELECT pr.id AS proceeding_id, " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "       pr.title, pr.proceeding_type AS typ,\n"
            "       COUNT(DISTINCT s.id) AS reden, COUNT(DISTINCT ai.protocol_id) AS sitzungen,\n"
            "       substr(MIN(printf('%09d', " + _sitting_number_sql("p") + ") || p.document_number), 10) AS erste_drucksache\n"
            "FROM proceedings pr\n"
            "JOIN proceeding_positions pp ON pp.proceeding_id = pr.id\n"
            "JOIN agenda_item_positions link ON link.proceeding_position_id = pp.id\n"
            "JOIN agenda_items ai ON ai.id = link.agenda_item_id\n"
            "JOIN speeches s ON s.agenda_item_id = ai.id\n"
            "JOIN protocols p ON p.id = ai.protocol_id\n"
            "GROUP BY pr.id, wahlperiode\n"
            "ORDER BY wahlperiode DESC, reden DESC, sitzungen DESC, pr.id\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "proceeding_id", "meaning": "DIP-Kennung des Vorgangs; im HTML nur Linkschlüssel.", "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": "Wahlperiode der Sitzungen mit verknüpftem TOP: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            {"name": "title", "meaning": "Titel des Vorgangs laut DIP (proceedings.title).", "align": "text", "link": "proceeding", "truncate": 90},
            {"name": "typ", "meaning": "Vorgangstyp gemäß DIP.", "align": "text"},
            {"name": "erste_drucksache", "meaning": "Trotz des Namens: Plenarprotokollnummer der ersten der verknüpften Sitzungen dieser Wahlperiode (kleinste Sitzungsnummer als Zahl), keine Drucksache.", "align": "text"},
            {"name": "reden", "meaning": "Anzahl unterschiedlicher Reden (speeches.id) zu Tagesordnungspunkten dieses Vorgangs in dieser Wahlperiode.", "align": "num"},
            {"name": "sitzungen", "meaning": "Anzahl unterschiedlicher Sitzungen dieser Wahlperiode mit verknüpftem TOP und mindestens einer Rede zu diesem Vorgang.", "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Je Wahlperiode gezählt, die jüngste zuerst. Eine Rede zählt für jeden Vorgang ihres "
            "Tagesordnungspunkts: Einem Finanzplan, den der Bundestag zusammen mit den Einzelplänen des Haushalts "
            "berät, werden die Reden zu allen Einzelplänen zugerechnet, die mit ihm verknüpft sind. Haushaltsgesetze "
            "und Finanzpläne stehen deshalb weit oben."
        ),
        "method": (
            "Nur Verknüpfungen über proceeding_positions, agenda_item_positions und agenda_items zählen; ein Vorgang mit Sitzungen in zwei "
            "Wahlperioden erscheint mit einer Zeile je Wahlperiode. Die erste Sitzung ist die mit der kleinsten "
            "Sitzungsnummer als Zahl (21/99 vor 21/100). Reihenfolge: Wahlperiode absteigend, dann Reden, dann "
            "Sitzungen absteigend, dann Kennung. " + _WP_LIMIT_METHOD + " Die CSV folgt der SQL-Projektion; das HTML "
            "zeigt erste_drucksache vor reden und sitzungen."
        ),
    },
    {
        # The same Beschlussempfehlung urheber the vote panels cite
        # (derive.vote_committees), joined by the vote's Drucksache numbers.
        "id": "r6-ausschuss",
        "title": "Aus welchen Ausschüssen kommen die Beschlussempfehlungen namentlicher Abstimmungen?",
        "sql": (
            "SELECT " + _wahlperiode_sql("p") + " AS wahlperiode, u.value AS beschlussempfehlung_urheber,\n"
            "       COUNT(DISTINCT vd.vote_id) AS abstimmungen\n"
            "FROM vote_documents vd\n"
            "JOIN votes v ON v.id = vd.vote_id\n"
            "JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "JOIN documents d ON d.id = vd.document_id\n"
            "JOIN json_each(d.origin_json) u\n"
            "WHERE d.document_type LIKE 'Beschlussempfehlung%'\n"
            "  AND d.herausgeber = 'BT'\n"
            "GROUP BY wahlperiode, u.value\n"
            "ORDER BY wahlperiode DESC, abstimmungen DESC, beschlussempfehlung_urheber\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "beschlussempfehlung_urheber", "meaning": "Urheber aus DIP origin_json einer Bundestagsdrucksache vom Typ Beschlussempfehlung; kein Beleg für Federführung.", "align": "text"},
            {"name": "abstimmungen", "meaning": "Anzahl unterschiedlicher Abstimmungen dieser Wahlperiode mit mindestens einer solchen Beschlussempfehlung dieses Urhebers.", "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": (
            "Zählt die Abstimmungen, unter deren Drucksachen eine Beschlussempfehlung dieses Ausschusses ist "
            "(Urheber laut DIP). Das zitiert das Dokument und sagt nicht, dass der Ausschuss federführend war: "
            "Eine Abstimmung über einen Entschließungsantrag nennt oft die Beschlussempfehlung zum Gesetz. "
            "Je Wahlperiode gezählt, die jüngste zuerst."
        ),
        "method": (
            "Nur Bundestagsdrucksachen (herausgeber BT), deren Dokumenttyp mit „Beschlussempfehlung“ beginnt. "
            "Reihenfolge: Wahlperiode absteigend, dann Abstimmungen absteigend, dann Urheber. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r7-politikfelder-jahre",
        "title": "Auf welche Politikfelder entfallen die Reden, je Zusammenschluss und Jahr?",
        "excerpt": 5,
        "sql": (
            "WITH rede AS (\n"
            "  SELECT " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + _year_sql("p.date") + " AS jahr,\n"
            "         " + _SPEECH_GROUP_SQL + " AS fraktion,\n"
            "         s.agenda_item_id, s.char_count AS zeichen\n"
            "  FROM speeches s\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "),\n"
            "gruppe AS (\n"
            "  SELECT wahlperiode, jahr, fraktion, COUNT(*) AS reden, SUM(zeichen) AS zeichen FROM rede GROUP BY 1, 2, 3\n"
            "),\n"
            "plenum AS (\n"
            "  SELECT wahlperiode, jahr, SUM(zeichen) AS zeichen FROM rede GROUP BY 1, 2\n"
            "),\n"
            "feld AS (\n"
            "  SELECT politikfeld FROM agenda_item_politikfelder UNION SELECT 'untagged'\n"
            "),\n"
            "zuordnung AS (\n"
            "  SELECT agenda_item_id, politikfeld, COUNT(*) OVER (PARTITION BY agenda_item_id) AS felder\n"
            "  FROM agenda_item_politikfelder\n"
            "),\n"
            "zelle AS (\n"
            "  SELECT r.wahlperiode, r.jahr, r.fraktion, COALESCE(z.politikfeld, 'untagged') AS politikfeld,\n"
            "         COUNT(*) AS reden, SUM(r.zeichen) AS zeichen,\n"
            "         SUM(r.zeichen * 6 / COALESCE(z.felder, 1)) AS sechstel\n"
            "  FROM rede r\n"
            "  LEFT JOIN zuordnung z ON z.agenda_item_id = r.agenda_item_id\n"
            "  GROUP BY 1, 2, 3, 4\n"
            "),\n"
            "plenum_zelle AS (\n"
            "  SELECT wahlperiode, jahr, politikfeld, SUM(zeichen) AS zeichen, SUM(sechstel) AS sechstel\n"
            "  FROM zelle GROUP BY 1, 2, 3\n"
            "),\n"
            "sitzung AS (\n"
            "  SELECT " + _wahlperiode_sql("c") + " AS wahlperiode,\n"
            "         " + _year_sql("c.date") + " AS jahr,\n"
            "         c.excluded, p.xml_cut, c.words_stored, c.words_withheld\n"
            "  FROM sitting_coverage c\n"
            "  LEFT JOIN protocols p ON p.id = c.protocol_id\n"
            "),\n"
            "periode AS (\n"
            "  SELECT pl.wahlperiode, pl.jahr, SUM(si.excluded = 0) AS sitzungen, SUM(si.xml_cut) AS abgebrochen,\n"
            "         SUM(si.excluded) AS ausgeschlossen, SUM(si.words_withheld) AS zurueckgehalten,\n"
            "         SUM(si.words_stored) + SUM(si.words_withheld) AS woerter\n"
            "  FROM plenum pl\n"
            "  JOIN sitzung si ON si.wahlperiode = pl.wahlperiode\n"
            "                 AND (si.jahr IS pl.jahr OR (si.excluded = 1 AND si.jahr IS NULL))\n"
            "  GROUP BY 1, 2\n"
            ")\n"
            "SELECT g.wahlperiode, g.jahr, g.fraktion, f.politikfeld,\n"
            "       COALESCE(z.reden, 0) AS reden, COALESCE(z.zeichen, 0) AS zeichen,\n"
            "       ROUND(100.0 * COALESCE(z.zeichen, 0) / g.zeichen, 1) AS anteil_zeichen_prozent,\n"
            "       ROUND(100.0 * COALESCE(z.sechstel, 0) / (6 * g.zeichen), 1) AS anteil_zeichen_geteilt_prozent,\n"
            "       ROUND(100.0 * COALESCE(z.reden, 0) / g.reden, 1) AS anteil_reden_prozent,\n"
            "       ROUND(100.0 * COALESCE(pz.zeichen, 0) / pl.zeichen, 1) AS plenum_zeichen_prozent,\n"
            "       ROUND(100.0 * COALESCE(pz.sechstel, 0) / (6 * pl.zeichen), 1) AS plenum_zeichen_geteilt_prozent,\n"
            "       g.reden AS reden_gruppe,\n"
            "       (100 * pe.zurueckgehalten > " + str(_WITHHELD_MAXIMUM_PERCENT) + " * pe.woerter OR pe.abgebrochen > 0 OR pe.ausgeschlossen > 0) AS duenn,\n"
            "       ROUND(100.0 * pe.zurueckgehalten / pe.woerter, 2) AS zurueckgehalten_prozent,\n"
            "       pe.abgebrochen AS sitzungen_abgebrochen, pe.ausgeschlossen AS sitzungen_ausgeschlossen, pe.sitzungen\n"
            "FROM gruppe g\n"
            "CROSS JOIN feld f\n"
            "JOIN plenum pl ON pl.wahlperiode = g.wahlperiode AND pl.jahr IS g.jahr\n"
            "JOIN periode pe ON pe.wahlperiode = g.wahlperiode AND pe.jahr IS g.jahr\n"
            "LEFT JOIN zelle z ON z.wahlperiode = g.wahlperiode AND z.jahr IS g.jahr AND z.fraktion IS g.fraktion\n"
            "                 AND z.politikfeld = f.politikfeld\n"
            "LEFT JOIN plenum_zelle pz ON pz.wahlperiode = g.wahlperiode AND pz.jahr IS g.jahr AND pz.politikfeld = f.politikfeld\n"
            "ORDER BY g.wahlperiode DESC, g.jahr DESC, COALESCE(pz.zeichen, 0) DESC, f.politikfeld, COALESCE(z.zeichen, 0) DESC, g.fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            # Text, so the page prints the year without a thousands separator.
            {"name": "jahr", "meaning": "Kalenderjahr der Sitzung der Rede (protocols.date); mit der Wahlperiode bildet es den Zeitraum der Zeile. Leer für Sitzungen ohne Datum.", "align": "text"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "politikfeld", "meaning": "Politikfeld des Tagesordnungspunkts der Rede (agenda_item_politikfelder); untagged für Reden unter TOPs ohne Politikfeld.", "align": "text"},
            {"name": "reden", "meaning": "Anzahl der Reden der Gruppe im Zeitraum unter TOPs dieses Politikfelds; 0, wenn sie dort keine hielt.", "align": "num", "hidden": True},
            {"name": "zeichen", "meaning": "Summe von speeches.char_count dieser Reden; Zeichen, keine Zeit.", "align": "num", "hidden": True},
            {"name": "anteil_zeichen_prozent", "meaning": "Anteil dieses Politikfelds an den Zeichen aller Reden der Gruppe im Zeitraum, Prozent mit einer Nachkommastelle. Ein TOP mit mehreren Politikfeldern zählt in jedem voll.", "align": "num"},
            {"name": "anteil_zeichen_geteilt_prozent", "meaning": "Wie anteil_zeichen_prozent, aber die Zeichen unter einem TOP mit mehreren Politikfeldern sind zu gleichen Teilen auf sie verteilt; je Gruppe und Zeitraum zusammen 100 % (bis auf Rundung).", "align": "num", "hidden": True},
            {"name": "anteil_reden_prozent", "meaning": "Anteil dieses Politikfelds an der Anzahl aller Reden der Gruppe im Zeitraum, Prozent mit einer Nachkommastelle; mehrere Politikfelder zählen voll.", "align": "num", "hidden": True},
            {"name": "plenum_zeichen_prozent", "meaning": "Zum Vergleich: Anteil dieses Politikfelds an den Zeichen der Reden aller Gruppen im Zeitraum, gezählt wie anteil_zeichen_prozent.", "align": "num"},
            {"name": "plenum_zeichen_geteilt_prozent", "meaning": "Anteil dieses Politikfelds an den Zeichen der Reden aller Gruppen im Zeitraum, verteilt wie anteil_zeichen_geteilt_prozent.", "align": "num", "hidden": True},
            {"name": "reden_gruppe", "meaning": "Anzahl aller Reden der Gruppe im Zeitraum, über alle Politikfelder und untagged; jede zählt einmal.", "align": "num", "hidden": True},
            {"name": "duenn", "meaning": (
                f"1, wenn der Zeitraum dünn belegt ist: mehr als {_WITHHELD_MAXIMUM_PERCENT} % der Wörter seiner Reden sind zurückgehalten "
                "(ungerundet verglichen), eine seiner Protokolldateien bricht vorzeitig ab oder eine seiner Sitzungen ist ausgeschlossen. Sonst 0."
            ), "align": "num"},
            {"name": "zurueckgehalten_prozent", "meaning": "Anteil der zurückgehaltenen an allen eigenen Wörtern der Reden des Zeitraums, gespeichert oder zurückgehalten (sitting_coverage), Prozent mit zwei Nachkommastellen.", "align": "num", "hidden": True},
            {"name": "sitzungen_abgebrochen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums, deren Protokolldatei vorzeitig abbricht (protocols.xml_cut = 1).", "align": "num", "hidden": True},
            {"name": "sitzungen_ausgeschlossen", "meaning": "Anzahl der ausgeschlossenen Sitzungen des Zeitraums (sitting_coverage.excluded = 1); eine ohne gültiges Datum zählt in jedem Jahr ihrer Wahlperiode.", "align": "num", "hidden": True},
            {"name": "sitzungen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums, ohne die ausgeschlossenen.", "align": "num", "hidden": True},
        ),
        "depends_on": None,
        "caveat": (
            "Ein Tagesordnungspunkt mit mehreren Politikfeldern zählt in jedem voll, die Anteile einer Gruppe können "
            "zusammen daher mehr als 100 % ergeben. Wie viele Politikfelder ein TOP trägt, schwankt von Jahr zu Jahr: Für "
            "Vergleiche über Jahre sind die geteilten Anteile da (anteil_zeichen_geteilt_prozent, "
            "plenum_zeichen_geteilt_prozent). Das Politikfeld beschreibt den TOP, nicht das Gesagte: Weil alle zur selben "
            "Tagesordnung sprechen, zeigen die Anteile eher diese als die Schwerpunkte einer Gruppe. untagged sind Reden "
            "unter TOPs ohne Politikfeld; dieser nicht zugeordnete Anteil schwankt von Jahr zu Jahr und geht nicht in duenn "
            f"ein. duenn = 1 heißt, dass vom Zeitraum etwas fehlt: mehr als {_WITHHELD_MAXIMUM_PERCENT} % der Redewörter sind "
            "zurückgehalten, eine Protokolldatei bricht vorzeitig ab oder eine Sitzung ist ausgeschlossen."
        ),
        "method": (
            "Ein Zeitraum ist ein Kalenderjahr innerhalb einer Wahlperiode; ein Jahr mit Sitzungen zweier Wahlperioden ergibt "
            "zwei Zeiträume. Gezählt werden Reden mit Redneraufzeichnung in mps (innerer Join). Der Nenner von "
            "anteil_zeichen_prozent ist SUM(char_count) über alle diese Reden der Gruppe im Zeitraum, der von "
            "plenum_zeichen_prozent dieselbe Summe über alle Gruppen; beide enthalten die Reden unter TOPs ohne Politikfeld, "
            "und jede Rede steht im Nenner einmal. Für jede Gruppe mit einer Rede im Zeitraum steht je Politikfeld eine Zeile, "
            "auch mit 0. untagged umfasst alle TOPs, für die die feste Regel kein Politikfeld fand; das heißt nicht, dass DIP "
            "zum Thema kein Sachgebiet führt: Die Regel kann die Verknüpfung zum Vorgang verfehlen, oder dessen DIP-Daten waren "
            "nicht geladen (agenda_item_politikfelder.source). Bundesregierung, Bundesrat und weitere Sprechrollen sind eigene Zeilen und "
            "zählen im Plenum mit: Reden von Ministerinnen und Ministern in dieser Rolle stehen nicht in der Zeile ihrer "
            "Fraktion. Eine Fraktion und eine Gruppe derselben Partei (Die Linke) sind getrennte Zeilen. duenn gilt für den "
            "Zeitraum, nicht für die einzelne Gruppe, und misst Wörter, während die Anteile Zeichen zählen. Einer "
            "abgebrochenen Protokolldatei fehlen die letzten Debatten eines langen Sitzungstags. Auch ein Zeitraum ohne duenn "
            "kann kurz sein (sitzungen) oder für eine Gruppe wenige Reden enthalten (reden_gruppe), und Haushaltswochen "
            "liegen nur in manchen Zeiträumen. Reihenfolge: Wahlperiode absteigend, dann Jahr absteigend, dann Zeichen "
            "des Politikfelds im Plenum absteigend, dann Politikfeld, dann Zeichen der Gruppe in diesem Politikfeld "
            "absteigend, dann Gruppenname."
        ),
    },
    {
        "id": "r8-gleiches-mehrheitsvotum",
        "title": "Wie oft hatten zwei Fraktionen oder Gruppen dasselbe Mehrheitsvotum?",
        "excerpt": 10,
        "sql": (
            "WITH abstimmung AS (\n"
            "  SELECT v.id, v.date, " + _wahlperiode_sql("p") + " AS wahlperiode\n"
            "  FROM votes v\n"
            "  JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "),\n"
            "votum AS (\n"
            "  SELECT a.id, a.date, a.wahlperiode, pa.name AS fraktion, f.leading_vote AS votum\n"
            "  FROM abstimmung a\n"
            "  JOIN vote_fractions f ON f.vote_id = a.id\n"
            "  JOIN parties pa ON pa.id = f.party_id\n"
            "  WHERE pa.name NOT IN " + _NO_ZUSAMMENSCHLUSS_SQL + "\n"
            "),\n"
            "paar AS (\n"
            "  SELECT x.wahlperiode, x.date, x.fraktion AS fraktion_a, y.fraktion AS fraktion_b,\n"
            "         x.votum = y.votum AS gleich,\n"
            "         x.votum <> y.votum AND 'abstain' NOT IN (x.votum, y.votum) AS gegensatz\n"
            "  FROM votum x\n"
            "  JOIN votum y ON y.id = x.id AND y.fraktion > x.fraktion\n"
            ")\n"
            "SELECT wahlperiode, fraktion_a, fraktion_b,\n"
            "       COUNT(gleich) AS abstimmungen,\n"
            "       ROUND(100.0 * SUM(gleich) / COUNT(gleich), 1) AS gleich_prozent,\n"
            "       ROUND(100.0 * SUM(gegensatz) / COUNT(gleich), 1) AS ja_gegen_nein_prozent,\n"
            "       SUM(gleich) AS gleich, SUM(gegensatz) AS ja_gegen_nein,\n"
            "       COUNT(gleich) - SUM(gleich) - SUM(gegensatz) AS eine_enthaltung,\n"
            "       COUNT(*) - COUNT(gleich) AS ohne_mehrheitsvotum,\n"
            "       COUNT(gleich) < " + str(FEW_VOTES) + " AS wenige_abstimmungen,\n"
            "       COUNT(DISTINCT date) AS tage, MIN(date) AS erste_abstimmung, MAX(date) AS letzte_abstimmung\n"
            "FROM paar\n"
            "GROUP BY wahlperiode, fraktion_a, fraktion_b\n"
            "ORDER BY wahlperiode DESC, fraktion_a, fraktion_b;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "fraktion_a", "meaning": _FRAKTION_MEANING + "; jedes Paar steht einmal, die im Alphabet frühere zuerst.", "align": "text"},
            {"name": "fraktion_b", "meaning": _FRAKTION_MEANING + ".", "align": "text"},
            {"name": "abstimmungen", "meaning": "Nenner: Anzahl der namentlichen Abstimmungen der Wahlperiode, in denen beide ein Mehrheitsvotum (Ja, Nein oder Enthaltung) hatten.", "align": "num"},
            {"name": "gleich_prozent", "meaning": "Anteil der Abstimmungen mit demselben Mehrheitsvotum beider, auch Enthaltung, Prozent mit einer Nachkommastelle; leer ohne eine solche Abstimmung.", "align": "num"},
            {"name": "ja_gegen_nein_prozent", "meaning": "Anteil der Abstimmungen, in denen die eine das Mehrheitsvotum Ja und die andere das Mehrheitsvotum Nein hatte, Prozent mit einer Nachkommastelle. Was beide Anteile zu 100 % offenlassen, sind Abstimmungen, in denen genau eine der beiden das Mehrheitsvotum Enthaltung hatte.", "align": "num"},
            {"name": "gleich", "meaning": "Anzahl der Abstimmungen mit demselben Mehrheitsvotum.", "align": "num", "hidden": True},
            {"name": "ja_gegen_nein", "meaning": "Anzahl der Abstimmungen mit Ja gegen Nein.", "align": "num", "hidden": True},
            {"name": "eine_enthaltung", "meaning": "Anzahl der Abstimmungen, in denen genau eine der beiden das Mehrheitsvotum Enthaltung hatte.", "align": "num", "hidden": True},
            {"name": "ohne_mehrheitsvotum", "meaning": "Anzahl der Abstimmungen, in denen beide als Fraktion oder Gruppe vorkommen, aber mindestens eine kein Mehrheitsvotum hatte (Gleichstand oder niemand gab eine Stimme ab); nicht im Nenner.", "align": "num", "hidden": True},
            {"name": "wenige_abstimmungen", "meaning": f"1, wenn der Nenner kleiner als {FEW_VOTES} ist. Sonst 0.", "align": "num", "hidden": True},
            {"name": "tage", "meaning": "Anzahl der Tage, an denen beide gemeinsam in einer Abstimmung vorkommen; Abstimmungen eines Tages können zum selben Vorhaben gehören.", "align": "num", "hidden": True},
            {"name": "erste_abstimmung", "meaning": "Tag der ersten gemeinsamen Abstimmung, JJJJ-MM-TT.", "align": "text", "hidden": True},
            {"name": "letzte_abstimmung", "meaning": "Tag der letzten gemeinsamen Abstimmung, JJJJ-MM-TT.", "align": "text", "hidden": True},
        ),
        "depends_on": "votes",
        "caveat": (
            "Das Mehrheitsvotum ist die häufigste der abgegebenen Stimmen einer Fraktion oder Gruppe (Ja, Nein oder Enthaltung), "
            "auch ohne absolute Mehrheit. Dasselbe Mehrheitsvotum heißt nicht dieselbe Begründung und keine Absprache: Zwei "
            "Fraktionen können denselben Antrag aus entgegengesetzten Gründen ablehnen. " + _SELECTION_CAVEAT + " In der 20. Wahlperiode "
            "bestanden nicht alle Fraktionen und Gruppen gleich lang; Anteile mit verschiedenem Nenner beruhen auf verschiedenen Abstimmungen."
        ),
        "method": (
            "Verglichen wird vote_fractions.leading_vote, das Mehrheitsvotum: die häufigste Stimme unter Ja, "
            "Nein und Enthaltung. Bei Gleichstand oder ohne abgegebene Stimme gibt es keines, und die Abstimmung zählt "
            "für das Paar nicht. Eine Mindestgröße gibt es nicht. Fraktionslose Mitglieder und solche ohne erkennbaren "
            "Zusammenschluss bilden keine Gruppe und fehlen. Eine Fraktion und eine Gruppe derselben Partei (Die Linke, "
            "20. Wahlperiode) sind getrennte Zeilen; vom Ende der Fraktion Die Linke bis zur Anerkennung der Gruppen Die Linke "
            "und BSW zählen ihre Mitglieder als fraktionslos. Gleichnamige Fraktionen verschiedener Wahlperioden werden nie "
            "zusammengezählt. Ob ein Ja für oder gegen einen Antrag stand (votes.inverted), spielt keine Rolle: Alle stimmten "
            "über denselben Gegenstand ab, eine Umkehrung träfe beide. Paare ohne gemeinsame Abstimmung haben keine Zeile. "
            "Reihenfolge: Wahlperiode absteigend, dann die Namen; keine Rangliste."
        ),
    },
    {
        "id": "r9-einheitliche-stimmen",
        "title": "Wie oft gaben alle Abstimmenden einer Fraktion oder Gruppe dieselbe Stimme ab?",
        "excerpt": 5,
        "sql": (
            "WITH abstimmung AS (\n"
            "  SELECT v.id, " + _wahlperiode_sql("p") + " AS wahlperiode\n"
            "  FROM votes v\n"
            "  JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "),\n"
            "summe AS (\n"
            "  SELECT a.wahlperiode, pa.name AS fraktion, f.leading_vote, f.total_count AS mitglieder,\n"
            "         f.yes_count > 0 AND f.no_count > 0 AS ja_und_nein,\n"
            "         MAX(f.yes_count, f.no_count, f.abstain_count) AS haeufigste,\n"
            "         f.yes_count + f.no_count + f.abstain_count AS stimmen\n"
            "  FROM abstimmung a\n"
            "  JOIN vote_fractions f ON f.vote_id = a.id\n"
            "  JOIN parties pa ON pa.id = f.party_id\n"
            "  WHERE pa.name NOT IN " + _NO_ZUSAMMENSCHLUSS_SQL + "\n"
            ")\n"
            "SELECT wahlperiode, fraktion,\n"
            "       SUM(stimmen > 0) AS abstimmungen,\n"
            "       ROUND(100.0 * SUM(stimmen > 0 AND haeufigste = stimmen) / NULLIF(SUM(stimmen > 0), 0), 1) AS einheitlich_prozent,\n"
            "       ROUND(100.0 * SUM(ja_und_nein) / NULLIF(SUM(stimmen > 0), 0), 1) AS ja_und_nein_prozent,\n"
            "       ROUND(100.0 * SUM(CASE WHEN leading_vote IS NOT NULL THEN haeufigste END)\n"
            "             / SUM(CASE WHEN leading_vote IS NOT NULL THEN stimmen END), 1) AS wie_mehrheit_prozent,\n"
            "       ROUND(1.0 * SUM(stimmen) / NULLIF(SUM(stimmen > 0), 0), 1) AS stimmen_je_abstimmung,\n"
            "       SUM(stimmen > 0 AND haeufigste = stimmen) AS einheitlich, SUM(ja_und_nein) AS ja_und_nein,\n"
            "       SUM(stimmen > 0 AND leading_vote IS NULL) AS gleichstand, SUM(stimmen = 0) AS ohne_stimme,\n"
            "       MIN(mitglieder) AS mitglieder_min, MAX(mitglieder) AS mitglieder_max,\n"
            "       SUM(stimmen > 0) < " + str(FEW_VOTES) + " AS wenige_abstimmungen\n"
            "FROM summe\n"
            "GROUP BY wahlperiode, fraktion\n"
            "ORDER BY wahlperiode DESC, fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "fraktion", "meaning": _FRAKTION_MEANING + ".", "align": "text"},
            {"name": "abstimmungen", "meaning": "Nenner: Anzahl der namentlichen Abstimmungen der Wahlperiode, in denen mindestens ein Mitglied Ja, Nein oder Enthaltung abgab.", "align": "num"},
            {"name": "einheitlich_prozent", "meaning": "Anteil der Abstimmungen, in denen alle abgegebenen Stimmen gleich waren (nur Ja, nur Nein oder nur Enthaltung), Prozent mit einer Nachkommastelle. Eine einzige andere Stimme genügt, damit eine Abstimmung nicht als einheitlich zählt.", "align": "num"},
            {"name": "ja_und_nein_prozent", "meaning": "Anteil der Abstimmungen, in denen Mitglieder sowohl mit Ja als auch mit Nein stimmten, Prozent mit einer Nachkommastelle. Was beide Anteile zu 100 % offenlassen, sind Abstimmungen, in denen neben Enthaltungen nur Ja- oder nur Nein-Stimmen vorkamen.", "align": "num", "hidden": True},
            {"name": "wie_mehrheit_prozent", "meaning": "Anteil der einzelnen Stimmen, die dem Mehrheitsvotum entsprachen, an allen abgegebenen Stimmen der Abstimmungen mit Mehrheitsvotum, Prozent mit einer Nachkommastelle; hängt weniger von der Größe ab als einheitlich_prozent.", "align": "num"},
            {"name": "stimmen_je_abstimmung", "meaning": "Mittlere Anzahl abgegebener Stimmen (Ja, Nein, Enthaltung) je gezählter Abstimmung, eine Nachkommastelle.", "align": "num", "hidden": True},
            {"name": "einheitlich", "meaning": "Anzahl der Abstimmungen mit nur einer Art von Stimme.", "align": "num", "hidden": True},
            {"name": "ja_und_nein", "meaning": "Anzahl der Abstimmungen mit Ja- und Nein-Stimmen.", "align": "num", "hidden": True},
            {"name": "gleichstand", "meaning": "Anzahl der gezählten Abstimmungen ohne Mehrheitsvotum, weil keine Stimme allein am häufigsten war.", "align": "num", "hidden": True},
            {"name": "ohne_stimme", "meaning": "Anzahl der Abstimmungen, in denen kein Mitglied eine Stimme abgab; nicht im Nenner.", "align": "num", "hidden": True},
            {"name": "mitglieder_min", "meaning": "Kleinste Mitgliederzahl in einer Abstimmung der Wahlperiode (vote_fractions.total_count: Zuordnung der Abstimmungsseite nach der Berichtigung aus den MdB-Stammdaten).", "align": "num", "hidden": True},
            {"name": "mitglieder_max", "meaning": "Größte Mitgliederzahl in einer Abstimmung der Wahlperiode, ebenso nach der Berichtigung aus den MdB-Stammdaten.", "align": "num", "hidden": True},
            {"name": "wenige_abstimmungen", "meaning": f"1, wenn der Nenner kleiner als {FEW_VOTES} ist. Sonst 0.", "align": "num", "hidden": True},
        ),
        "depends_on": "votes",
        "caveat": (
            "Je mehr Mitglieder abstimmen, desto eher stimmt eines anders: einheitlich_prozent lässt sich zwischen einer "
            "großen Fraktion und einer kleinen Gruppe nicht direkt vergleichen; wie_mehrheit_prozent, der Anteil der einzelnen "
            "Stimmen, die dem Mehrheitsvotum entsprachen, hängt weniger davon ab. Warum ein Mitglied anders als die übrigen "
            "stimmte oder keine Stimme abgab, zeigen diese Zahlen nicht. "
            + _SELECTION_CAVEAT
        ),
        "method": (
            "Gezählt wird aus den Summen je Fraktion und Gruppe (vote_fractions), ohne nicht abgegebene Stimmen: Sie sagen nichts "
            "über Anwesenheit oder Meinung. Eine Enthaltung neben Ja-Stimmen macht eine Abstimmung uneinheitlich, ist aber keine "
            "Abweichung im Sinn von r3-abweichler; ja_und_nein ist deshalb die engere Zählung. Auch sie zählt keine "
            "Abweichungen: Wo das Mehrheitsvotum Enthaltung ist oder fehlt, ist weder Ja noch Nein eine. Es zählen auch "
            "Abstimmungen ohne Mehrheitsvotum (gleichstand), nur nicht in wie_mehrheit_prozent. Fraktionslose Mitglieder und solche "
            "ohne erkennbaren Zusammenschluss bilden keine Gruppe und fehlen. Eine Fraktion und eine Gruppe derselben Partei sind "
            "getrennte Zeilen, gleichnamige Fraktionen verschiedener Wahlperioden ebenso. Reihenfolge: Wahlperiode absteigend, "
            "dann der Name; keine Rangliste."
        ),
    },
    {
        "id": "r10-mehrheitsvotum-und-ergebnis",
        "title": "Bei welchen Fraktionen und Gruppen entsprach das Mehrheitsvotum dem Ergebnis?",
        "excerpt": 5,
        "sql": (
            "WITH regierung(wahlperiode, von, bis, fraktion) AS (\n"
            "  VALUES\n" + _REGIERUNG_VALUES_SQL + "\n"
            "),\n"
            "abstimmung AS (\n"
            "  SELECT v.id, v.date, " + _wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         CASE WHEN v.result_raw IS NULL OR v.abweichler_count IS NULL THEN NULL\n"
            "              WHEN (v.result_raw = 'accepted') <> (v.inverted IS 1 AND v.result_scope IS 'application') THEN 'yes'\n"
            "              ELSE 'no' END AS ergebnis\n"
            "  FROM votes v\n"
            "  JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "),\n"
            "stimme AS (\n"
            "  SELECT a.id, a.wahlperiode, a.date, a.ergebnis, pa.name AS fraktion, r.von,\n"
            "         f.leading_vote IS NOT NULL AND f.leading_vote = a.ergebnis AS wie_ergebnis\n"
            "  FROM abstimmung a\n"
            "  JOIN vote_fractions f ON f.vote_id = a.id\n"
            "  JOIN parties pa ON pa.id = f.party_id\n"
            "  LEFT JOIN regierung r ON r.wahlperiode = a.wahlperiode AND r.fraktion = pa.name\n"
            "                       AND a.date >= r.von AND (r.bis IS NULL OR a.date < r.bis)\n"
            "  WHERE pa.name NOT IN " + _NO_ZUSAMMENSCHLUSS_SQL + "\n"
            "),\n"
            "muster AS (\n"
            "  SELECT DISTINCT id, wahlperiode, date, ergebnis,\n"
            "         MAX(von) OVER je AS von,\n"
            "         group_concat(CASE WHEN von IS NOT NULL THEN fraktion END, ', ') OVER je AS regierungsfraktionen,\n"
            "         group_concat(CASE WHEN wie_ergebnis THEN fraktion END, ', ') OVER je AS fraktionen_wie_ergebnis,\n"
            "         COUNT(von) OVER je AS regierend, COUNT(CASE WHEN wie_ergebnis THEN von END) OVER je AS regierend_wie_ergebnis\n"
            "  FROM stimme\n"
            "  WINDOW je AS (PARTITION BY id ORDER BY fraktion ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)\n"
            "),\n"
            "abschnitt AS (\n"
            "  SELECT wahlperiode, von, COUNT(ergebnis) AS abstimmungen, COUNT(*) - COUNT(ergebnis) AS ohne_ergebnis,\n"
            "         MIN(date) AS erste_abstimmung, MAX(date) AS letzte_abstimmung\n"
            "  FROM muster\n"
            "  GROUP BY wahlperiode, von\n"
            ")\n"
            "SELECT m.wahlperiode, m.von AS regierung_seit, m.regierungsfraktionen, m.fraktionen_wie_ergebnis,\n"
            "       CASE WHEN m.regierend = 0 THEN NULL WHEN m.regierend_wie_ergebnis = m.regierend THEN 'alle'\n"
            "            WHEN m.regierend_wie_ergebnis = 0 THEN 'keine' ELSE 'einige' END AS regierungsfraktionen_wie_ergebnis,\n"
            "       COUNT(*) AS abstimmungen, ROUND(100.0 * COUNT(*) / a.abstimmungen, 1) AS anteil_prozent,\n"
            "       a.abstimmungen AS abstimmungen_abschnitt, a.ohne_ergebnis, a.erste_abstimmung, a.letzte_abstimmung,\n"
            "       a.abstimmungen < " + str(FEW_VOTES) + " AS wenige_abstimmungen\n"
            "FROM muster m\n"
            "JOIN abschnitt a ON a.wahlperiode = m.wahlperiode AND a.von IS m.von\n"
            "WHERE m.ergebnis IS NOT NULL\n"
            "GROUP BY m.wahlperiode, m.von, m.regierungsfraktionen, m.fraktionen_wie_ergebnis\n"
            "ORDER BY m.wahlperiode DESC, m.von DESC, COUNT(*) DESC, m.fraktionen_wie_ergebnis;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "regierung_seit", "meaning": "Beginn des Abschnitts: Tag, seit dem die genannten Regierungsfraktionen gelten, JJJJ-MM-TT; leer für Abstimmungen, bevor in dieser Wahlperiode eine Bundesregierung ernannt war.", "align": "text", "hidden": True},
            {"name": "regierungsfraktionen", "meaning": "Fraktionen, deren Parteien am Tag der Abstimmung Ministerien der in dieser Wahlperiode gebildeten Bundesregierung führten, nach der im SQL eingetragenen Liste; leer, solange nur eine Regierung aus der vorigen Wahlperiode im Amt war.", "align": "text"},
            {"name": "fraktionen_wie_ergebnis", "meaning": "Fraktionen und Gruppen, deren Mehrheitsvotum dem Ergebnis der Abstimmung entsprach: Ja, wo der abgestimmte Gegenstand angenommen, Nein, wo er abgelehnt wurde. Wer nicht genannt ist, hatte ein anderes Mehrheitsvotum, auch Enthaltung, oder keines.", "align": "text"},
            {"name": "regierungsfraktionen_wie_ergebnis", "meaning": "alle, einige oder keine der Regierungsfraktionen stehen in fraktionen_wie_ergebnis; leer ohne Regierungsfraktionen.", "align": "text", "hidden": True},
            {"name": "abstimmungen", "meaning": "Anzahl der namentlichen Abstimmungen des Abschnitts mit genau diesen Fraktionen und Gruppen auf der Seite des Ergebnisses.", "align": "num"},
            {"name": "anteil_prozent", "meaning": "Anteil an abstimmungen_abschnitt, Prozent mit einer Nachkommastelle.", "align": "num"},
            {"name": "abstimmungen_abschnitt", "meaning": "Nenner: Anzahl der Abstimmungen des Abschnitts mit bekanntem Ergebnis, deren Gruppensummen zur Namensliste und zur Gesamtzahl passen.", "align": "num", "hidden": True},
            {"name": "ohne_ergebnis", "meaning": "Anzahl der Abstimmungen des Abschnitts ohne bekanntes Ergebnis (votes.result_raw NULL) oder mit Gruppensummen, die nicht zur Namensliste oder nicht zur Gesamtzahl passen (votes.abweichler_count NULL); nicht im Nenner.", "align": "num", "hidden": True},
            {"name": "erste_abstimmung", "meaning": "Tag der ersten Abstimmung des Abschnitts, JJJJ-MM-TT.", "align": "text", "hidden": True},
            {"name": "letzte_abstimmung", "meaning": "Tag der letzten Abstimmung des Abschnitts, JJJJ-MM-TT.", "align": "text", "hidden": True},
            {"name": "wenige_abstimmungen", "meaning": f"1, wenn der Nenner kleiner als {FEW_VOTES} ist. Sonst 0.", "align": "num", "hidden": True},
        ),
        "depends_on": "votes",
        "caveat": (
            "Das Muster zeigt, wessen Mehrheitsvotum dem Ergebnis entsprach, nicht, wer es herbeigeführt oder abgesprochen hat: "
            "Auch wer einen Antrag aus anderen Gründen ablehnt, steht bei einer Ablehnung auf der Seite des Ergebnisses. "
            "Welche Fraktionen regierten, steht in keiner Tabelle: Die Liste im SQL ist von Hand gepflegt (Stand "
            + REGIERUNGSFRAKTIONEN_STAND + ", Quellen in DATA.md). "
            + _SELECTION_CAVEAT
        ),
        "method": (
            "Ein Abschnitt ist die Zeit mit denselben Regierungsfraktionen innerhalb einer Wahlperiode. Sie stehen als Liste im "
            "SQL, von dem Tag, an dem die Ministerinnen und Minister ernannt oder die einer Fraktion entlassen wurden, bis zum Tag vor "
            "der nächsten Änderung oder bis zum Ende der Wahlperiode; die Zeiträume mit ihren Quellen nennt der Abschnitt "
            "„Abstimmungsmuster“. Für Abstimmungen vor der ersten Ernennung in einer Wahlperiode gibt es keine "
            "Regierungsfraktionen: Im Amt war noch die Regierung aus der vorigen Wahlperiode. "
            "Das Ergebnis ist das des abgestimmten Gegenstands (votes.result_raw): Ja zu einer Beschlussempfehlung, die einen Antrag "
            "ablehnt, steht auf der Seite des Ergebnisses, wenn die Empfehlung angenommen wurde. Nennt die Quelle stattdessen das "
            "Ergebnis des Antrags (result_scope = application) und ist die Umkehrung belegt (inverted = 1), wird es zurückgedreht. "
            "Es stammt von bundestag.de, sonst aus der in DIP verzeichneten Beschlussfassung (votes.result_source). Lässt sich der "
            "Abstimmung aus keiner der beiden Quellen ein Ergebnis zuordnen, ist es aus Ja und Nein berechnet, außer in einem "
            "Verfahren mit besonderer Mehrheit (votes.procedure_type) oder wo DIP eine solche Mehrheit verzeichnet: Diese "
            "Abstimmungen zählen dann in ohne_ergebnis. Abschnitte mit wenige_abstimmungen = 1 "
            "beschreiben einzelne Abstimmungen, keine Regelmäßigkeit. Mehrheitsvotum, Fraktionslose und "
            "die Trennung von Fraktion und Gruppe wie in r8-gleiches-mehrheitsvotum. Reihenfolge: Wahlperiode absteigend, dann "
            "Abschnitt absteigend, dann Abstimmungen absteigend, dann die Namen."
        ),
    },
)
RECIPES_BY_ID = {recipe["id"]: recipe for recipe in RECIPES}


def stammdaten_stand_day(source: Mapping[str, Any]) -> str:
    """The Stand of the manifest's ``stammdaten`` as TT.MM.JJJJ (UTC)."""
    return f"{datetime.fromisoformat(source['stand']).astimezone(timezone.utc):%d.%m.%Y}"


def recipe_caveat(recipe: Mapping[str, Any], source: Mapping[str, Any] | None) -> str | None:
    """The caveat a recipe is published with. A recipe with seat figures adds
    the MdB-Stammdaten's Stand and that later sittings carry the composition at
    the Stand forward (C1 D6 (a)), or that it has no seats without the file.
    The export writes it to the manifest and DATA.md, and the Daten page builds
    it here from the manifest's ``stammdaten``, so the two never disagree."""
    caveat = recipe.get("caveat")
    if not recipe.get("seat_caveat"):
        return caveat
    if source:
        seats = (f"Sitzanteile aus den MdB-Stammdaten, Stand {stammdaten_stand_day(source)}: Spätere Wechsel "
                 "fehlen dort, daher gilt für spätere Sitzungstage die Zusammensetzung am Stand.")
    else:
        seats = "sitzanteil_prozent ist leer: keine MdB-Stammdaten geladen."
    return " ".join(part for part in (caveat, seats) if part)


_NUMBER_WORDS = ("null", "eine", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf")


def _recipe_count_word() -> str:
    """``len(RECIPES)`` as the German word the Daten page and landing text use."""
    count = len(RECIPES)
    return _NUMBER_WORDS[count] if count < len(_NUMBER_WORDS) else str(count)


class DataExportUnavailable(RuntimeError):
    """The store exists but cannot be exported (e.g. SQLite below 3.35)."""


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# Only what the export writes (manifest, CSVs, DATA.md) is hashed: the HTML-only
# keys (excerpt, and a column's align, hidden, link, truncate) are rendered from RECIPES at site
# build time, so changing them must not discard a reusable generation.
def _recipes_hash(recipes: tuple[dict[str, Any], ...]) -> str:
    payload = [
        {
            "id": recipe["id"],
            "title": recipe["title"],
            "sql": recipe["sql"],
            "caveat": recipe.get("caveat"),
            "seat_caveat": bool(recipe.get("seat_caveat")),
            "method": recipe.get("method"),
            "depends_on": recipe.get("depends_on"),
            "columns": [{"name": column["name"], "meaning": column["meaning"]} for column in recipe["columns"]],
        }
        for recipe in recipes
    ]
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


# Everything the page renders from the manifest is part of the skip rule, so a
# changed flag or a grown catalog re-exports instead of serving stale values
# until --force-export. Coverage is a dict of the three Baustein states.
def _inputs_hash(
    *,
    source_sha256: str,
    recipes_hash: str,
    export_format: int,
    tag: str,
    license_text: str,
    issues_url: str | None = None,
    catalog_count: int = 0,
    dossier_count: int = 0,
    readiness: dict[str, str] | None = None,
    excluded_sittings: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    commit: str | None = None,
    codebook_sha256: dict[str, str] | None = None,
) -> str:
    payload = {
        "source_sha256": source_sha256,
        "recipes_hash": recipes_hash,
        "export_format": export_format,
        "store_schema": pulse_store.SCHEMA_VERSION,
        "key_version": KEY_VERSION,
        "stable_key_policy": "declared-primary-keys",
        "tag": tag,
        "license": license_text,
        "commit": commit,
        # The code that writes DATA.md and the CSVs, so an edit re-exports even
        # where no git revision is available.
        "exporter_sha256": EXPORTER_SHA256,
        "codebook_sha256": codebook_sha256,
        "issues_url": issues_url,
        "catalog_count": catalog_count,
        "dossier_count": dossier_count,
        "excluded": _excluded_coverage(excluded_sittings),
        "readiness": {
            feature_id: (readiness or {}).get(feature_id, "unavailable") for feature_id in ("votes", "aw-profiles", "mp-roster")
        },
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


# Rehash the build store only when its (mtime, size) changed since the last
# export (E4.1) - a 291 MB store would otherwise cost a multi-second hash on
# every offline UI rebuild, defeating the whole point of the skip rule.
def _source_sha256(database_path: Path, stat: os.stat_result, previous: dict[str, Any] | None) -> str:
    if (
        previous
        and previous.get("source_mtime_ns") == stat.st_mtime_ns
        and previous.get("source_bytes") == stat.st_size
        and previous.get("source_sha256")
    ):
        return str(previous["source_sha256"])
    return _hash_file(database_path)


def _read_previous_manifest(exports_dir: Path) -> dict[str, Any] | None:
    manifest_path = exports_dir / "datenstand.json"
    if not manifest_path.exists():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    # Valid JSON that is not an object cannot be reused either: re-export.
    return manifest if isinstance(manifest, dict) else None


# The small text files (DATA.md, LICENSE-DATA.md, recipe CSVs) are also hashed:
# DATA.md tells readers to check every file's SHA-256, and these cost nothing to verify.
_REUSE_HASHED_KINDS = ("codebook", "license", "recipe_csv")


# F1.1: a manifest is only reusable when it parses, matches the current
# export format and inputs, passes validate_manifest, and every file it names
# still exists at the recorded size (and hash, for _REUSE_HASHED_KINDS).
# Anything else re-exports rather than trusting stale bytes.
def _manifest_reusable(
    manifest: dict[str, Any] | None,
    exports_dir: Path,
    *,
    inputs_hash: str,
    export_format: int,
    recipes: tuple[dict[str, Any], ...] = RECIPES,
) -> bool:
    if not manifest:
        return False
    if manifest.get("export_format") != export_format:
        return False
    if manifest.get("inputs_hash") != inputs_hash:
        return False
    try:
        validate_manifest(manifest, "cached datenstand.json", recipes=recipes)
    except RuntimeError:
        return False
    generation = manifest.get("generation")
    if not generation:
        return False
    gen_dir = exports_dir / str(generation)
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return False
    for file_info in files:
        try:
            file_path = gen_dir / str(file_info["name"])
            if file_path.stat().st_size != file_info["bytes"]:
                return False
            if file_info.get("kind") in _REUSE_HASHED_KINDS and _hash_file(file_path) != file_info["sha256"]:
                return False
        except (KeyError, OSError, TypeError):
            return False
    return True


def _lock_holder_alive(pid_text: str) -> bool:
    """True unless the pid recorded in the lock is provably dead. An
    unparseable pid or a permission error counts as alive: the conservative
    answer keeps a live build's lock intact."""
    try:
        pid = int(pid_text)
    except ValueError:
        return True
    if pid <= 0:
        return True
    # Signal 0 is a liveness probe only on POSIX; on Windows os.kill() would
    # terminate the process, so there the lock is always treated as held.
    if os.name != "posix":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def export_work_dir(exports_dir: Path) -> Path:
    """Where an export holds its lock and builds its files: the private
    directory beside the published tree (``person_registry.private_dir``), so
    nothing half-written or a full store copy is ever inside ``exports_dir``."""
    return registry.private_dir(exports_dir) / "exports"


@contextlib.contextmanager
def _export_lock(work_dir: Path):
    registry.ensure_private_dir(work_dir.parent)
    registry.ensure_private_dir(work_dir)
    lock_path = work_dir / ".lock"
    fd = None
    for attempt in range(2):
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            pid_text = ""
            try:
                pid_text = lock_path.read_text(encoding="utf-8").strip()
            except OSError:
                pass
            # A lock whose recorded process no longer exists was left by a
            # crashed build; clear it once and retry instead of blocking
            # every later build until someone deletes the file by hand.
            if attempt == 0 and not _lock_holder_alive(pid_text):
                print(f"export: clearing stale {lock_path} (pid {pid_text or '?'} is gone)", file=sys.stderr)
                lock_path.unlink(missing_ok=True)
                continue
            raise RuntimeError(f"error: another build holds {lock_path} (pid {pid_text or '?'})") from None
    assert fd is not None
    try:
        os.write(fd, str(os.getpid()).encode("utf-8"))
        os.close(fd)
        yield
    finally:
        lock_path.unlink(missing_ok=True)


# F2.1/F4.1: every export builds in its own scratch directory under the work
# directory, removed in `finally`; whatever a crashed run left there is swept
# before a new export starts.
def _sweep_stale_work(work_dir: Path) -> None:
    for path in work_dir.iterdir():
        if path.name == ".lock":
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)


# A lone surrogate (e.g. from surrogateescape-decoded bytes upstream) cannot
# be encoded as UTF-8; errors="replace" writes "?" in its place in the CSV,
# and this counts how many characters that will happen to (F2.2).
def _surrogate_count(text: str) -> int:
    return sum(1 for ch in text if 0xD800 <= ord(ch) <= 0xDFFF)


# One CSV cell as text. A BLOB has no faithful text form, so it refuses
# instead of writing Python's b'...' repr; no stored column or recipe holds one.
def _csv_cell_text(value: Any) -> str:
    if isinstance(value, (bytes, bytearray, memoryview)):
        raise RuntimeError("export: a BLOB value has no CSV form; cast it to text in the recipe SQL")
    return str(value)


# Python 3.11 and 3.12 quote a field only for the delimiter, the quote
# character and the characters of lineterminator, so with lineterminator "\n"
# a bare "\r" stays unquoted (3.13 quotes it). A lone "\r" would read back as a
# row break, so a row holding one is written here with the quoting rule 3.13
# applies; every other row goes through csv.writer unchanged.
# The hand quoting exists because csv.writer has no per-field way to force
# quoting of one character; a QUOTE_ALL writer would change every cell of the row.
def _write_csv_row(writer: Any, handle: Any, cells: list[str]) -> None:
    if not any("\r" in cell for cell in cells):
        writer.writerow(cells)
        return
    quoted = [
        '"' + cell.replace('"', '""') + '"' if any(c in cell for c in ',"\r\n') else cell
        for cell in cells
    ]
    handle.write(",".join(quoted) + "\n")


# Stream one table into a gzip CSV: header row, NULL as empty string, ordered
# by primary key (rowid when none), errors="replace" with a count of any lone
# surrogates the source text contained (F2.2). Never fetchall()s (F7.1).
def _write_csv(conn: sqlite3.Connection, table: str, columns: list[dict[str, Any]], path: Path) -> tuple[int, int]:
    names = [column["name"] for column in columns]
    pk_columns = [column["name"] for column in columns if column["pk"]]
    order_clause = (
        f" ORDER BY {', '.join(sqlite_identifier(name) for name in pk_columns)}"
        if pk_columns and table not in OVERVIEW_TABLES else " ORDER BY rowid"
    )
    select_sql = f"SELECT {', '.join(sqlite_identifier(name) for name in names)} FROM {sqlite_identifier(table)}{order_clause}"

    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    tmp_path = Path(tmp_name)
    row_count = 0
    replacements = 0
    try:
        with os.fdopen(fd, "wb") as raw:
            os.fchmod(fd, 0o644)  # published files are world-readable; mkstemp makes them 0600
            gz = gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=6, mtime=0)
            try:
                text = io.TextIOWrapper(gz, encoding="utf-8", errors="replace", newline="")
                writer = csv.writer(text, lineterminator="\n")
                writer.writerow(names)
                for row in conn.execute(select_sql):
                    cells = []
                    for value in row:
                        if value is None:
                            cells.append("")
                            continue
                        text_value = _csv_cell_text(value)
                        replacements += _surrogate_count(text_value)
                        cells.append(text_value)
                    _write_csv_row(writer, text, cells)
                    row_count += 1
                text.flush()
            finally:
                gz.close()
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return row_count, replacements


@dataclass(frozen=True)
class CodebookInputs:
    """The authored codebook texts as read once per export attempt: the bytes
    hashed for cache identity are the ones rendered into DATA.md."""

    dictionary: str
    methods: str
    license: str
    vote_links: str
    citation: str
    sha256: dict[str, str]  # path below REPO_ROOT -> SHA-256 of the bytes read


def _read_codebook_inputs() -> CodebookInputs:
    texts, hashes = {}, {}
    for field, relative in CODEBOOK_INPUT_FILES.items():
        path = REPO_ROOT / relative
        try:
            # LF, as the commit holds it: a core.autocrlf=true checkout has CRLF
            # here, and the release script hashes the committed blob.
            content = path.read_bytes().replace(b"\r\n", b"\n")
            texts[field] = content.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RuntimeError(f"export: codebook input {path}: {exc}") from exc
        # An emptied document would drop its whole DATA.md section silently.
        if not texts[field].strip():
            raise RuntimeError(f"export: codebook input {path} is empty")
        hashes[relative] = build_revision.text_sha256(content)
    return CodebookInputs(**texts, sha256=hashes)


# Authored prose must say something: a marker left in while writing, or a
# fragment too short to be a definition, is refused rather than published.
_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b|\?\?")


def _authored_text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError(f"export: data dictionary missing {where}")
    if len(value.strip()) < 8 or _PLACEHOLDER_RE.search(value):
        raise RuntimeError(f"export: data dictionary placeholder text at {where}: {value!r}")
    return value


# Parse the authored dictionary and check it against the snapshot's actual
# tables: every table and column described, nothing described that the export
# can never contain, no placeholder or copied meaning. Returns it with each column's
# licence-layer key replaced by that layer's text from the "licenses" map.
def _load_data_dictionary(text: str, tables: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise RuntimeError(f"export: data dictionary is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("licenses"), dict) or not isinstance(payload.get("tables"), dict):
        raise RuntimeError('export: data dictionary needs "licenses" and "tables" objects')
    licenses, dictionary = payload["licenses"], payload["tables"]
    for layer, notice in licenses.items():
        _authored_text(notice, f"licenses.{layer}")
    unmapped = sorted(licenses.keys() - LICENSE_LAYER_SOURCES.keys())
    if unmapped:
        raise RuntimeError(f"export: data dictionary licence layers without allowed source tags: {', '.join(unmapped)}")
    stale = sorted(dictionary.keys() - {table["name"] for table in tables})
    if stale:
        raise RuntimeError(f"export: data dictionary describes tables no export has: {', '.join(stale)}")
    resolved = {}
    for table in tables:
        name = table["name"]
        entry = dictionary.get(name)
        if not isinstance(entry, dict):
            raise RuntimeError(f"export: data dictionary missing {name}")
        meaning = _authored_text(entry.get("meaning"), f"{name}.meaning")
        authored = entry.get("columns") if isinstance(entry.get("columns"), dict) else {}
        stale = sorted(authored.keys() - {column["name"] for column in table["columns"]})
        if stale:
            raise RuntimeError(f"export: data dictionary describes {name} columns the export lacks: {', '.join(stale)}")
        columns = {}
        for column in table["columns"]:
            where = f"{name}.{column['name']}"
            meta = authored.get(column["name"])
            if not isinstance(meta, dict):
                raise RuntimeError(f"export: data dictionary missing {where}")
            prose = {field: _authored_text(meta.get(field), f"{where}.{field}") for field in ("meaning", "unit", "source")}
            layer = meta.get("license")
            if layer is None:
                raise RuntimeError(f"export: data dictionary missing {where}.license")
            if not isinstance(layer, str) or layer not in licenses:
                raise RuntimeError(f"export: data dictionary unknown licence layer {layer!r} for {where}")
            columns[column["name"]] = {**prose, "license": licenses[layer], "layer": layer}
        repeated = [text for text, count in Counter(meta["meaning"] for meta in columns.values()).items() if count > 1]
        if repeated:
            raise RuntimeError(f"export: data dictionary gives several {name} columns the same meaning: {repeated[0]!r}")
        resolved[name] = {"meaning": meaning, "columns": columns}
    return resolved


# Small, already-computed results; staging protects publication on failure.
# Same cell conventions and surrogate count as _write_csv.
def _write_recipe_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> int:
    # Rows are dicts keyed by output name, so a repeated name would carry one
    # value twice; refuse it rather than write a column that is not the query's.
    if len(set(columns)) != len(columns):
        repeated = sorted({name for name in columns if columns.count(name) > 1})
        raise RuntimeError(f"export: recipe output repeats the column name {repeated[0]!r}; alias it in the recipe SQL")
    cells = [["" if row[name] is None else _csv_cell_text(row[name]) for name in columns] for row in rows]
    with path.open("w", encoding="utf-8", errors="replace", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for row_cells in cells:
            _write_csv_row(writer, handle, row_cells)
    return sum(_surrogate_count(cell) for row in cells for cell in row)


# Wahlperiode from the protocol number, the rule facts.wahlperiode applies.
def _protocol_wahlperiode(document_number: Any) -> str:
    try:
        return str(facts.wahlperiode(document_number))
    except facts.FactsError:
        return "unbekannt"


# Per Wahlperiode: sittings, date range and the COVERAGE_COUNT_TABLES counts,
# numbered periods first and unbekannt last.
def _snapshot_coverage(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    # Grouped by protocol in SQL, so the Wahlperiode rule runs once per protocol.
    coverage: dict[str, dict[str, Any]] = {}
    for document_number, sittings, date_from, date_to in conn.execute(
        "SELECT document_number, COUNT(*), MIN(NULLIF(date, '')), MAX(NULLIF(date, '')) FROM protocols GROUP BY document_number"
    ):
        wp = _protocol_wahlperiode(document_number)
        row = coverage.setdefault(wp, {"wp": wp, "sittings": 0, "date_from": None, "date_to": None})
        row["sittings"] += sittings
        if date_from is not None and (row["date_from"] is None or date_from < row["date_from"]):
            row["date_from"] = date_from
        if date_to is not None and (row["date_to"] is None or date_to > row["date_to"]):
            row["date_to"] = date_to
    for name in COVERAGE_COUNT_TABLES:
        for document_number, n in conn.execute(f"SELECT p.document_number, COUNT(*) FROM {_COVERAGE_SOURCES[name]} GROUP BY 1"):
            wp = _protocol_wahlperiode(document_number)
            row = coverage.setdefault(wp, {"wp": wp, "sittings": 0, "date_from": None, "date_to": None})
            row[name] = row.get(name, 0) + n
    return [
        {**row, **{name: row.get(name, 0) for name in COVERAGE_COUNT_TABLES}}
        for _, row in sorted(coverage.items(), key=lambda item: (not item[0].isdigit(), int(item[0]) if item[0].isdigit() else 0))
    ]


def _document_number_order(number: str) -> list[int]:
    return [int(part) for part in str(number).split("/") if part.isdigit()]


def _exclusion_day(value: Any) -> str | None:
    """The date of an exclusion entry as YYYY-MM-DD, None where it is no real
    day: the record is hand-editable and its loader does not check the date."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _excluded_coverage(entries: Collection[dict[str, Any]]) -> list[dict[str, Any]]:
    """The exclusion record as the manifest carries it: number, date (None
    without a usable one), reason code and detail, in sitting order."""
    rows = [
        {"document_number": normalized_document_number(entry.get("document_number")) or str(entry.get("document_number")),
         "date": _exclusion_day(entry.get("date")),
         "reason": str(entry.get("reason") or ""), "reason_detail": str(entry.get("reason_detail") or "")}
        for entry in entries
    ]
    return sorted(rows, key=lambda row: _document_number_order(row["document_number"]))


def _write_sitting_coverage(conn: sqlite3.Connection, sittings: list[dict[str, Any]], excluded: list[dict[str, Any]]) -> None:
    """Create ``sitting_coverage`` on the distribution copy: one row per stored
    sitting (``_withheld_coverage``'s ``sittings``) and one per excluded sitting
    (``_excluded_coverage``), whose word counts are unknown and so NULL."""
    stored = {row["document_number"] for row in sittings}
    listed: set[str] = set()
    for number in (row["document_number"] for row in excluded):
        if number in stored:
            raise RuntimeError(f"export: {COVERAGE_EXCLUSIONS_FILENAME} lists sitting {number}, which the store holds")
        if number in listed:
            raise RuntimeError(f"export: {COVERAGE_EXCLUSIONS_FILENAME} lists sitting {number} twice")
        listed.add(number)
    conn.execute(
        "CREATE TABLE sitting_coverage (document_number TEXT PRIMARY KEY NOT NULL, protocol_id TEXT REFERENCES protocols(id), date TEXT, "
        "words_stored INTEGER, words_withheld INTEGER, excluded INTEGER NOT NULL CHECK (excluded IN (0, 1)))"
    )
    conn.executemany(
        "INSERT INTO sitting_coverage(document_number, protocol_id, date, words_stored, words_withheld, excluded) VALUES (?, ?, ?, ?, ?, ?)",
        [(row["document_number"], row["protocol_id"], row["date"], row["words_stored"], row["words_withheld"], 0) for row in sittings]
        + [(row["document_number"], None, row["date"], None, None, 1) for row in excluded],
    )


def _write_person_overview(conn: sqlite3.Connection) -> None:
    """Create ``person_overview`` on the distribution copy: one row per person with
    a Rede, a Beitrag, a Stimme or a Mandat, pooled as on the Personenseiten
    (``collect_abgeordnete``), so the table and a page say the same. DIP keeps a
    record of its own for many holders of an office; one that no speaker fits stays
    a person of the registry but gets no row here."""
    conn.execute(
        "CREATE TABLE person_overview (name TEXT NOT NULL, zusammenschluss TEXT, wahlperioden TEXT, speeches INTEGER NOT NULL, "
        "speeches_in_sprechrolle INTEGER NOT NULL, contributions INTEGER NOT NULL, votes_cast INTEGER NOT NULL, "
        "votes_absent INTEGER NOT NULL, abweichungen INTEGER NOT NULL, first_date TEXT, last_date TEXT, mdb_id TEXT, "
        "person_id TEXT PRIMARY KEY NOT NULL REFERENCES persons(id))"
    )
    deviations = dict(conn.execute(
        "SELECT m.person_id, COUNT(DISTINCT vm.vote_id) FROM vote_members vm JOIN mps m ON m.id = vm.mp_id "
        "WHERE vm.abweichung = 1 GROUP BY m.person_id"))
    rows = []
    for mp in collect_abgeordnete(conn)[0]:
        if not (mp["speeches"] or mp["contribution_count"] or mp["votes"] or mp["mandates"] or mp["is_mdb"]):
            continue
        tally = mp["vote_tally"]
        days = sorted(unit["date"] for unit in (*mp["speeches"], *mp["contribution_links"], *mp["votes"]) if unit["date"])
        rows.append((
            mp["name"], mp["party"], " ".join(map(str, mp["mandate_wahlperioden"])) or None,
            mp["speech_count"], sum(1 for speech in mp["speeches"] if speech["sprechrolle"]), mp["contribution_count"],
            tally["yes"] + tally["no"] + tally["abstain"], tally["absent"], deviations.get(mp["id"], 0),
            days[0] if days else None, days[-1] if days else None,
            " ".join(sorted({mandate["mdb_id"] for mandate in mp["mandates"] or ()})) or None, mp["id"],
        ))
    rows.sort(key=lambda row: (row[0], row[-1]))
    conn.executemany(f"INSERT INTO person_overview VALUES ({', '.join('?' * 13)})", rows)


def _write_speech_overview(conn: sqlite3.Connection) -> None:
    """Create ``speech_overview`` on the distribution copy, from ``person_overview``:
    one row per Rede, without its text. ``zusammenschluss`` is the one the Rede
    counts for (ADR 0001), ``zugehoerigkeit`` the speaker's own on that day; the
    Wahlperiode joins too, because two of them share the day of a changeover."""
    conn.execute(
        "CREATE TABLE speech_overview (date TEXT, wahlperiode INTEGER, document_number TEXT, page INTEGER, top_id TEXT, heading TEXT, "
        "name TEXT, zusammenschluss TEXT, zugehoerigkeit TEXT, sprechrolle TEXT, char_count INTEGER, "
        "person_id TEXT REFERENCES persons(id), agenda_item_id TEXT REFERENCES agenda_items(id), "
        "speech_id TEXT PRIMARY KEY NOT NULL REFERENCES speeches(id))"
    )
    conn.execute(
        f"""
        INSERT INTO speech_overview
        SELECT p.date, {_wahlperiode_sql("p")}, p.document_number, s.page, ai.top_id,
               CASE WHEN length(ai.heading) > {OVERVIEW_HEADING_CHARS}
                    THEN substr(ai.heading, 1, {OVERVIEW_HEADING_CHARS - 1}) || '…' ELSE NULLIF(ai.heading, '') END,
               o.name, {derive.ZUSAMMENSCHLUSS_SQL}, zp.name, s.sprechrolle, s.char_count, m.person_id, s.agenda_item_id, s.id
        FROM speeches s
        JOIN protocols p ON p.id = s.protocol_id
        LEFT JOIN agenda_items ai ON ai.id = s.agenda_item_id
        LEFT JOIN mps m ON m.id = s.mp_id
        LEFT JOIN parties pa ON pa.id = m.party_id
        LEFT JOIN person_overview o ON o.person_id = m.person_id
        LEFT JOIN mdb_zugehoerigkeiten z ON z.mdb_id = o.mdb_id AND z.wahlperiode = {_wahlperiode_sql("p")}
             AND z.valid_from <= p.date AND (z.valid_until IS NULL OR p.date < z.valid_until)
        LEFT JOIN parties zp ON zp.id = z.party_id
        ORDER BY {_wahlperiode_sql("p")}, {_sitting_number_sql("p")}, ai.item_index, s.sequence, s.id
        """
    )


def _write_vote_member_overview(conn: sqlite3.Connection) -> None:
    """Create ``vote_member_overview`` on the distribution copy, from
    ``person_overview``: one row per person and namentliche Abstimmung. The key
    says that nobody has two Stimmen in one; persons wrongly joined would."""
    conn.execute(
        "CREATE TABLE vote_member_overview (date TEXT, wahlperiode INTEGER, topic TEXT, title TEXT, inverted INTEGER, name TEXT NOT NULL, "
        "zusammenschluss TEXT, vote TEXT, abweichung INTEGER, vote_id TEXT NOT NULL REFERENCES votes(id), "
        "person_id TEXT NOT NULL REFERENCES persons(id), PRIMARY KEY (vote_id, person_id))"
    )
    conn.execute(
        f"""
        INSERT INTO vote_member_overview
        SELECT v.date, {_wahlperiode_sql("p")}, v.topic, v.title, v.inverted, o.name, pa.name, vm.vote, vm.abweichung, v.id, o.person_id
        FROM vote_members vm
        JOIN votes v ON v.id = vm.vote_id
        JOIN mps m ON m.id = vm.mp_id
        JOIN person_overview o ON o.person_id = m.person_id
        LEFT JOIN protocols p ON p.id = v.protocol_id
        LEFT JOIN parties pa ON pa.id = vm.party_id
        ORDER BY v.date, CAST(v.id AS INTEGER), v.id, o.name, o.person_id
        """
    )


def _share(withheld: int, stored: int) -> float | None:
    """Withheld own words as a share of all own words of Reden, stored or withheld."""
    total = withheld + stored
    return round(withheld / total, 4) if total else None


#: The ``withheld_units.would_be`` values whose own words N9 counts as withheld
#: words of Reden: a would-be Rede, an undecided unit (``dip.WOULD_BE_REDE``) and
#: the rest of a Rede counted where it begins (``own_words``), the words the
#: share's denominator, ``speeches``, holds for a stored Rede. A Rede zu Protokoll
#: is stored in ``contributions``, not ``speeches``, so it is in neither part.
N9_WORDS_WOULD_BE: tuple[str, ...] = (*dip.WOULD_BE_REDE, dip.WOULD_BE_OWN_WORDS)


def _withheld_coverage(conn: sqlite3.Connection) -> dict[str, Any]:
    """N9 (ADR 0005): how much of the Reden is withheld, by own words. Stored
    words are the whitespace tokens of ``speeches.text``, the count
    ``withheld_units.word_count`` uses. A withheld unit counts as a withheld
    Rede only where it would be one (``dip.WOULD_BE_REDE``, owner decision
    2026-12-14), and its words only where ``N9_WORDS_WOULD_BE`` holds its
    ``would_be``. The other speakers' turns inside a withheld unit
    (``withheld_turns``) count by the same rule where the unit's entry reads
    them (``would_be`` not NULL): a nested whole Rede is a withheld Rede of its
    own Fraktion; an unread turn is in no figure. ``units`` lists every withheld
    unit, whatever it would be, for the manifest and a release's cap;
    ``unit_count`` is their number. ``nested_reden`` lists the nested turns
    counted as withheld Reden, for the manifest and a release's changelog, so
    ``unit_rede_count`` plus its length is the sum of ``reden_withheld``.
    ``sittings`` holds the stored and withheld words of every stored sitting,
    for the table ``sitting_coverage``."""
    sittings_by_year: dict[str, int] = {}
    for year, n in conn.execute("SELECT substr(date, 1, 4), COUNT(*) FROM protocols GROUP BY 1"):
        sittings_by_year[str(year or "unbekannt")] = int(n)
    stored: dict[tuple[str, str], list[int]] = {}
    stored_by_protocol: dict[str, int] = {}
    for year, fraktion, number, text in conn.execute(
        "SELECT substr(p.date, 1, 4), s.fraktion, p.document_number, s.text FROM speeches s JOIN protocols p ON p.id = s.protocol_id"
    ):
        words = len(dip.WORD_RE.findall(text or ""))
        cell = stored.setdefault((str(year or "unbekannt"), fraktion or "(keine)"), [0, 0])
        cell[0] += 1
        cell[1] += words
        stored_by_protocol[number] = stored_by_protocol.get(number, 0) + words
    withheld: dict[tuple[str, str], list[int]] = {}
    sittings: dict[str, dict[str, Any]] = {}
    units = []
    has_table = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'withheld_units'").fetchone()
    # require_current_schema (open_checked_store) has refused a store without withheld_units.would_be
    # or withheld_turns.would_be.
    counted = []
    for year, number, date_text, fraktion, words, rede_id, reason, would_be in conn.execute(
        "SELECT substr(p.date, 1, 4), p.document_number, p.date, w.fraktion, w.word_count, w.rede_id, w.reason, w.would_be "
        "FROM withheld_units w JOIN protocols p ON p.id = w.protocol_id"
    ) if has_table else ():
        units.append({"document_number": number, "rede_id": rede_id, "reason": reason, "would_be": would_be})
        counted.append((year, number, date_text, fraktion, words, would_be))
    # A whole Rede of another speaker nested in a withheld unit, and the rest of it, where
    # the unit's entry reads them so (withheld_turns.would_be): a withheld Rede of its own
    # speaker and Fraktion, as the report's withheld_rede_count counts it.
    counted += conn.execute(
        "SELECT substr(p.date, 1, 4), p.document_number, p.date, t.fraktion, t.word_count, t.would_be "
        "FROM withheld_turns t JOIN protocols p ON p.id = t.protocol_id WHERE t.would_be IS NOT NULL"
    ).fetchall() if has_table else []
    for year, number, date_text, fraktion, words, would_be in counted:
        if would_be not in N9_WORDS_WOULD_BE:
            continue
        rede = int(would_be in dip.WOULD_BE_REDE)
        # The label persist gives a stored Rede of the same Sitzung (speeches.fraktion),
        # so a WP 20 "Die Linke" after the Fraktion ended meets Gruppe Die Linke's words.
        label = derive.speech_zusammenschluss({"fraktion": fraktion}, {"dokumentnummer": number, "datum": date_text}) or "(keine)"
        cell = withheld.setdefault((str(year or "unbekannt"), label), [0, 0])
        cell[0] += rede
        cell[1] += int(words)
        row = sittings.setdefault(number, {"document_number": number, "date": date_text, "reden_withheld": 0, "words_withheld": 0})
        row["reden_withheld"] += rede
        row["words_withheld"] += int(words)
    by_year = []
    for year in sorted(sittings_by_year):
        reden = sum(v[0] for (y, _f), v in stored.items() if y == year)
        words = sum(v[1] for (y, _f), v in stored.items() if y == year)
        held = sum(v[0] for (y, _f), v in withheld.items() if y == year)
        held_words = sum(v[1] for (y, _f), v in withheld.items() if y == year)
        by_year.append({"year": year, "sittings": sittings_by_year[year], "reden_stored": reden, "reden_withheld": held,
                        "words_stored": words, "words_withheld": held_words, "share": _share(held_words, words)})
    by_fraktion = [
        {"year": year, "fraktion": label, "reden_withheld": cell[0], "words_withheld": cell[1],
         "words_stored": stored.get((year, label), [0, 0])[1], "share": _share(cell[1], stored.get((year, label), [0, 0])[1])}
        for (year, label), cell in sorted(withheld.items())
    ]
    by_sitting = [
        {**row, "words_stored": stored_by_protocol.get(number, 0), "share": _share(row["words_withheld"], stored_by_protocol.get(number, 0))}
        for number, row in sorted(sittings.items(), key=lambda item: _document_number_order(item[0]))
    ]
    all_sittings = [
        {"document_number": number, "protocol_id": protocol_id, "date": date_text, "words_stored": stored_by_protocol.get(number, 0),
         "words_withheld": sittings[number]["words_withheld"] if number in sittings else 0}
        for number, protocol_id, date_text in conn.execute("SELECT document_number, id, date FROM protocols ORDER BY id")
    ]
    units.sort(key=lambda unit: (_document_number_order(unit["document_number"]), unit["rede_id"]))
    # Erased Beiträge (ADR 0007): listed by key for the release, in no share (a
    # Beitrag is no Rede, and the share is of Reden's own words).
    has_erased = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'withheld_contributions'").fetchone()
    beitraege = sorted(
        ({"document_number": number, "rede_id": rede_id, "reason": reason} for number, rede_id, reason in conn.execute(
            "SELECT p.document_number, w.rede_id, w.reason FROM withheld_contributions w JOIN protocols p ON p.id = w.protocol_id"
        )) if has_erased else (),
        key=lambda unit: (_document_number_order(unit["document_number"]), unit["rede_id"]))
    return {"by_year": by_year, "by_fraktion": by_fraktion, "by_sitting": by_sitting, "sittings": all_sittings, "units": units,
            "unit_count": len(units), "unit_rede_count": sum(unit["would_be"] in dip.WOULD_BE_REDE for unit in units),
            "beitraege": beitraege,
            "nested_reden": [{"document_number": turn["document_number"], "rede_id": turn["rede_id"], "marker": turn["marker"]}
                             for turn in (_nested_reden(conn) if has_table else [])]}


def _cut_coverage(conn: sqlite3.Connection) -> dict[str, Any]:
    """The cut Protokoll files (E16) and what DIP lists after each cut, per
    Wahlperiode and per sitting, read from the store: the manifest, DATA.md and
    the Daten page give these figures, so none is typed into a document. A
    sitting DIP has not indexed (``xml_cut_unplaced_reden`` NULL) has no count:
    its ``reden`` and ``zu_protokoll`` are None, and the Wahlperiode counts it
    in ``unindexed`` and its sums leave it out. ``unplaced_reden`` above 0 makes
    a sitting's ``reden`` a floor (``protocol_cut.unplaced``)."""
    rows = conn.execute(
        "SELECT p.document_number, p.date, p.xml_final_announced, p.xml_last_rede_id, p.sitting_end_corrected, "
        "json_extract(p.xml_header_json, '$.sitzung_end'), p.xml_cut_unplaced_reden, "
        "(SELECT COUNT(*) FROM unprinted_contributions u WHERE u.protocol_id = p.id AND u.kind = 'rede'), "
        "(SELECT COUNT(*) FROM unprinted_contributions u WHERE u.protocol_id = p.id AND u.kind = 'zu_protokoll') "
        "FROM protocols p WHERE p.xml_cut = 1"
    ).fetchall()
    by_sitting = sorted(
        ({"document_number": number, "date": date_text, "announced": announced, "last_rede_id": last_rede,
          "reden": None if unplaced is None else int(reden), "zu_protokoll": None if unplaced is None else int(written),
          "unplaced_reden": unplaced, "sitting_end_corrected": corrected, "xml_sitting_end": xml_end}
         for number, date_text, announced, last_rede, corrected, xml_end, unplaced, reden, written in rows),
        key=lambda row: _document_number_order(row["document_number"]))
    by_wp: dict[str, dict[str, Any]] = {}
    for row in by_sitting:
        wp = _protocol_wahlperiode(row["document_number"])
        cell = by_wp.setdefault(wp, {"wp": wp, "sittings": 0, "unindexed": 0, "reden": 0, "zu_protokoll": 0,
                                     "unplaced_reden": 0})
        cell["sittings"] += 1
        if row["unplaced_reden"] is None:
            cell["unindexed"] += 1
            continue
        cell["reden"] += row["reden"]
        cell["zu_protokoll"] += row["zu_protokoll"]
        cell["unplaced_reden"] += row["unplaced_reden"]
    by_wahlperiode = [cell for _wp, cell in sorted(by_wp.items(), key=lambda item: (not item[0].isdigit(), int(item[0]) if item[0].isdigit() else 0))]
    return {"by_wahlperiode": by_wahlperiode, "by_sitting": by_sitting}


# Each column's DATA.md licence layer must fit the source tag datenstand.json
# ships for it, so the two files never give one column different terms.
def _check_license_layers(manifest_tables: list[dict[str, Any]], dictionary: dict[str, Any]) -> None:
    for table in manifest_tables:
        for column in table["columns"]:
            layer = dictionary[table["name"]]["columns"][column["name"]]["layer"]
            if column["source"] not in LICENSE_LAYER_SOURCES[layer]:
                raise RuntimeError(
                    f"export: data dictionary licence layer {layer} for {table['name']}.{column['name']} "
                    f"contradicts its manifest source tag {column['source']}"
                )


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\r\n", "<br>").replace("\r", "<br>").replace("\n", "<br>")


# An embedded document's headings move down one level so they nest under the
# codebook's sections and DATA.md keeps a single H1. Lines inside a fenced
# code block are code, not headings, and stay as written.
def _demote_headings(text: str) -> str:
    lines, fence = [], None
    for line in text.rstrip().split("\n"):
        marker = re.match(r"^(`{3,}|~{3,})", line)
        if marker and (fence is None or marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence)):
            fence = None if fence else marker.group(1)
        elif fence is None:
            line = re.sub(r"^(#{1,5}) ", r"#\1 ", line)
        lines.append(line)
    return "\n".join(lines)


# DATA.md quotes LICENSE-DATA.md from its first "## " heading on; the file's
# own preamble, which says what the file is, stays out.
def _license_notice(text: str) -> str:
    start = re.search(r"^## ", text, flags=re.MULTILINE)
    if start is None:
        raise RuntimeError(f"export: {CODEBOOK_INPUT_FILES['license']} has no \"## \" section to embed in DATA.md")
    return _demote_headings(text[start.start():])


def citation_repository_url(citation: str) -> str:
    """The `repository-code` of CITATION.cff: the repository whose releases hold the data."""
    match = re.search(r'^repository-code:\s*"?(https://[^"\s]+?)/?"?\s*$', citation, flags=re.MULTILINE)
    if match is None:
        raise RuntimeError(f"export: {CODEBOOK_INPUT_FILES['citation']} has no https:// repository-code, which DATA.md names for a release")
    return match[1]


def _export_label(manifest: dict[str, Any]) -> str:
    return "lokaler Export" if manifest["tag"] == "local" else f"Release {manifest['tag']}"


# What a suffix on the cited revision means (DATA.md and the Daten page).
REVISION_SUFFIX_NOTE = (
    "Zusatz `-dirty-<Hash>`: versionierte Dateien wichen vom Commit ab, der Hash bezeichnet diese Änderungen; "
    "Zusatz `-unverified`: ob sie abwichen, ließ sich nicht prüfen. Ein Release trägt immer die reine Commit-ID"
)


def _export_revision(manifest: dict[str, Any]) -> str:
    return manifest.get("commit") or "unbekannt"


# DATA.md names the latest stored sitting, not the build time: the build time
# lives in datenstand.json, so equal inputs give equal DATA.md bytes.
def _latest_sitting(manifest: dict[str, Any]) -> str:
    dates = [row["date_to"] for row in manifest["coverage"]["wahlperioden"] if row["date_to"]]
    return max(dates) if dates else "unbekannt"


# The operator's licence text on one line, closed by exactly one full stop even
# when the text already ends in one (the real short string does).
def _license_line_text(text: str) -> str:
    line = " ".join(text.split())
    if not line:
        return "keiner; es gelten die geschichteten Quellenbedingungen unten."
    return line if line.endswith(".") else line + "."


def _codebook_header(manifest: dict[str, Any]) -> list[str]:
    lines = [
        "# DATA — Datenwörterbuch dieses Exports", "",
        f"Export: {_export_label(manifest)}; letzte gespeicherte Sitzung: {_latest_sitting(manifest)}. Erzeugungszeitpunkt: `generated_at` in `datenstand.json`.",
        f"Build-Revision und Quellenrevision der beigefügten Methoden: `{_export_revision(manifest)}` ({REVISION_SUFFIX_NOTE}).",
        f"Exportformat: {manifest['export_format']}; Store-Schema: {manifest['store_schema']}; Schlüsselversion: {manifest['key_version']}.",
        f"Generation: `{manifest['generation']}`; Eingabehash: `{manifest['inputs_hash']}`; Quell-SHA-256: `{manifest['source_sha256']}`.", "",
        f"Schema-SHA-256: `{manifest['schema_hash']}`. Lizenzhinweis (der Kurzstring aus `LICENSE-DATA.md`, sofern `--data-license` oder `$OPEN_PARLAMENT_DATA_LICENSE` keinen anderen setzt): {_license_line_text(manifest['license'])}", "",
        "## Dateien und Verwendung", "",
        f"Alle folgenden Dateien gehören zu dieser Generation. `datenstand.json` liegt {'eine Ebene darüber' if manifest['tag'] == 'local' else 'im Release neben ihnen'} und enthält auch den SHA-256 von `DATA.md`. Das Codebook enthält keinen eigenen Hash.",
        "SQLite ist maßgeblich: CSV bildet NULL und die leere Zeichenfolge beide als leeres Feld ab. UTF-8, Kopfzeile, Komma als Trennzeichen, minimale Anführungszeichen, LF als Zeilenende. Text einschließlich Zeilenumbrüchen und führender Formelzeichen bleibt unverändert; Tabellenkalkulationen als Text importieren: beim bloßen Öffnen per Doppelklick wertet eine Tabellenkalkulation Zellen, die mit `=`, `+`, `-` oder `@` beginnen, als Formel aus (etwa DIP-Titel, die mit „- “ beginnen), und die Dateien entschärfen solchen Quelltext nicht. Ein Zeichen, das sich nicht als UTF-8 kodieren lässt (ein einzelnes Surrogat aus der Quelle), steht in der CSV als „?“; die Datei verzeichnet dann im Manifest `replacements` > 0.", "",
        "| Datei | Art | Zeilen | Bytes | SHA-256 |", "| --- | --- | ---: | ---: | --- |",
    ]
    for file in manifest["files"]:
        lines.append(f"| [{file['name']}]({file['name']}) | {file['kind']} | {file.get('rows', '—')} | {file['bytes']} | `{file['sha256']}` |")
    lines += ["", "## Eingaben", "", "Die mit diesem Build gelesenen Dateien sind durch ihre Bytes identifiziert:", ""]
    for path, digest in manifest["codebook_inputs"].items():
        lines.append(f"- `{path}`: `{digest}`")
    return lines


def _codebook_coverage(coverage: dict[str, Any]) -> list[str]:
    lines = ["", "## Gespeicherte Abdeckung je Wahlperiode", "",
             "Beobachtungen aus genau dieser SQLite-Datei; keine Erwerbs- oder Vollständigkeitsbescheinigung. Wahlperiode aus der Protokollnummer, nicht aus dem Datum. Nicht zuordenbare Datensätze stehen unter unbekannt. Erwartete Sitzungszahlen und Erwerbsvollständigkeit je Wahlperiode: **unbekannt**. Fehlende Stimmen beweisen keine abstimmungsfreie Sitzung.", ""]
    if coverage["wahlperioden"]:
        lines += ["| WP | Sitzungen | Von | Bis | TOPs | Reden | Weitere Beiträge | Abstimmungen | Stimmen |",
                  "| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
        for row in coverage["wahlperioden"]:
            lines.append("| " + " | ".join(str(row[key]) if row[key] is not None else "unbekannt" for key in ("wp", "sittings", "date_from", "date_to", *COVERAGE_COUNT_TABLES)) + " |")
    else:
        lines.append("Leerer Datenbestand: keine gespeicherten Sitzungen oder zuordenbaren Datensätze.")
    bausteine = "; ".join(f"{BAUSTEINE_LABELS[key]} {value}" for key, value in coverage["bausteine"].items()) or "keine"
    lines += ["", f"Separater Build-Kontext (nicht WP-Abdeckung): Katalog {coverage['catalog_count']}, Dossiers {coverage['dossier_count']}; Bausteine: {_md_cell(bausteine)}.",
              f"In diesem Snapshot nachgewiesen: {coverage['synthetic_rede_ids']} synthetische Rede-IDs; {coverage['conflicting_votes']} Person/Abstimmung-Paare mit widersprüchlichen Stimmen."]
    return lines + _codebook_withheld(coverage)


def _pct(share: float | None) -> str:
    return "unbekannt" if share is None else f"{share * 100:.2f} %"


def _cut_count(count: int | None, *, floor: bool, open_: bool) -> str:
    """A count of DIP entries after the cut as DATA.md and the Daten page print
    it: "offen" where DIP has indexed none of the sittings, "mindestens N" where
    some are not indexed or a cut leaves DIP Reden unplaced, else N. An open
    count is None."""
    return "offen" if open_ else f"mindestens {count}" if floor else str(count)


def _codebook_cut(coverage: dict[str, Any]) -> list[str]:
    """The cut Protokoll files (E16) per Wahlperiode and per sitting, from the
    manifest's ``coverage.cut_protocols``: generated, so the figures follow
    every cut Thursday the store holds."""
    cut = coverage.get("cut_protocols") or {"by_wahlperiode": [], "by_sitting": []}
    lines = ["", "### Abgebrochene Protokolldateien", "",
             "Eine **abgebrochene Protokolldatei** ist eine Protokoll-XML, die als Erstausgabe vor dem Ende ihrer Sitzung "
             "endet und nicht durch die endgültige ersetzt wurde (`protocols.xml_cut = 1`; „Abgebrochene "
             "Protokolldateien“ unter den Methoden). Die Zahlen sind DIP-Aktivitäten im nicht gedruckten Teil "
             "(`unprinted_contributions`): Reden nach der letzten gedruckten Rede und zu Protokoll gegebene Reden, denen "
             "keine gespeicherte entspricht. Sie stehen in keiner Zählung. „mindestens“: DIP nennt an der Stelle des "
             "Abbruchs Reden, die sich weder davor noch danach legen lassen (`protocols.xml_cut_unplaced_reden`), oder "
             "eine Sitzung der Zeile hat DIP noch nicht erfasst; „offen“: DIP hat die Sitzung noch nicht erfasst, keine "
             "Zahl ist bekannt. „Ende laut PDF“ nennt das Sitzungsende, das die "
             "geprüfte Liste `scripts/reviewed_end_times.json` aus dem gedruckten Protokoll übernimmt, mit dem der Datei in "
             "Klammern; „–“: keine Korrektur.", ""]
    if not cut["by_sitting"]:
        return lines + ["In diesem Datenbestand endet keine Protokolldatei vorzeitig."]
    lines += ["| WP | Sitzungen | Reden laut DIP nicht gedruckt | zu Protokoll gegebene Reden nicht gedruckt |",
              "| --- | ---: | ---: | ---: |"]
    for row in cut["by_wahlperiode"]:
        open_ = row["unindexed"] == row["sittings"]
        sittings = f"{row['sittings']} ({row['unindexed']} von DIP noch nicht erfasst)" if row["unindexed"] else str(row["sittings"])
        reden = _cut_count(row["reden"], floor=bool(row["unindexed"] or row["unplaced_reden"]), open_=open_)
        written = _cut_count(row["zu_protokoll"], floor=bool(row["unindexed"]), open_=open_)
        lines.append(f"| {row['wp']} | {sittings} | {reden} | {written} |")
    lines += ["", "| Sitzung | Datum | Letzte gedruckte Rede | Reden nicht gedruckt | zu Protokoll nicht gedruckt | "
              "Endgültiger Bericht angekündigt für | Ende laut PDF |",
              "| --- | --- | --- | ---: | ---: | --- | --- |"]
    for row in cut["by_sitting"]:
        open_ = row["unplaced_reden"] is None
        end = (f"{row['sitting_end_corrected']} (Datei {row['xml_sitting_end'] or 'ohne Zeit'})"
               if row.get("sitting_end_corrected") else "–")
        reden = _cut_count(row["reden"], floor=bool(row["unplaced_reden"]), open_=open_)
        written = _cut_count(row["zu_protokoll"], floor=False, open_=open_)
        lines.append(f"| {row['document_number']} | {row['date'] or 'unbekannt'} | {_md_cell(row['last_rede_id'] or 'unbekannt')} | "
                     f"{reden} | {written} | {row['announced'] or 'unbekannt'} | {end} |")
    return lines


def _codebook_withheld(coverage: dict[str, Any]) -> list[str]:
    """N9 (ADR 0005): coverage by sittings and by Reden, the withheld share by
    own words per year, Fraktion and sitting, and the sittings kept out."""
    withheld = coverage.get("withheld") or {"by_year": [], "by_fraktion": [], "by_sitting": []}
    # A coverage without the count (no withheld_units table) holds no unit.
    unit_count = withheld.get("unit_count", 0)
    rede_count = sum(row["reden_withheld"] for row in withheld["by_year"])
    # A whole Rede nested in a unit is no unit of its own: the headline counts the
    # units that are Reden and the nested Reden apart (owner decision 2026-12-14).
    unit_reden = withheld.get("unit_rede_count", 0)
    nested_reden = rede_count - unit_reden
    nested_text = (f", dazu {nested_reden} {'ganze Rede eines anderen Redners' if nested_reden == 1 else 'ganze Reden anderer Redner'} darin"
                   if nested_reden else "")
    lines = ["", "## Abdeckung nach Jahr und zurückgehaltene Reden", "",
             "**Zurückgehaltene Einheit:** eine Einheit, meist eine Rede, auch ein Beitrag, die der Parser wegen eines "
             "Beitrags eines anderen Redners nicht eindeutig lesen kann, oder eine Einheit auf der geprüften Liste "
             "(`scripts/reviewed_units.json`). `withheld_units.would_be` sagt, was sie wäre: eine Rede (`speech`), noch "
             "ungeprüft und vielleicht eine Rede (`unreviewed`, ADR 0004), ein Beitrag (`beitrag`), eine Rede zu Protokoll "
             "(`zu_protokoll`), ein Verfahrensschritt (`procedural`) oder der Rest einer Rede, die an anderer Stelle "
             "beginnt und dort zählt (`own_words`). Als zurückgehaltene Rede zählt eine Einheit nur mit `speech` oder "
             "`unreviewed`, dazu jede ganze Rede eines anderen Redners darin, die der Eintrag der geprüften Liste als "
             "solche liest (`withheld_turns.would_be` `speech`). "
             f"Dieser Datenbestand hält {unit_count} {'Einheit' if unit_count == 1 else 'Einheiten'} zurück, "
             f"davon {unit_reden} {'Rede' if unit_reden == 1 else 'Reden'}{nested_text}. Die Sitzung bleibt mit allen übrigen Reden, "
             "Tagesordnungspunkten und Abstimmungen erhalten; die Einheit steht mit Grund und Text in `withheld_units` "
             "(die Reden und Beiträge anderer Redner darin in `withheld_turns`; zu entfernten Texten siehe unten) und in keiner "
             "Zählung, weder als Rede noch als Beitrag noch für eine Person oder Fraktion. Eine Sitzung mit einer "
             "zurückgehaltenen Einheit, gleich was sie wäre, ist für Reden nicht vollständig erfasst.", "",
             "**Auf Verlangen entfernt (ADR 0007):** Auf ein Lösch- oder Widerspruchsverlangen nach DSGVO ist der Text "
             "einer Einheit entfernt: Sie steht mit Grund `erased`, Redner, Seite und Zahlen, aber ohne Wortlaut in "
             "`withheld_units` (eine Rede, die Beiträge anderer Redner darin ohne Wortlaut in `withheld_turns`) oder in "
             "`withheld_contributions` (ein Beitrag), und in keiner Zählung. Die Begründung nennt nur ein Aktenzeichen. "
             "Eine veröffentlichte Version bleibt unverändert; der Text fehlt ab der nächsten.", "",
             "Anteil = zurückgehaltene eigene Wörter / (eigene Wörter gespeicherter Reden + zurückgehaltene eigene "
             "Wörter); Wörter sind durch Leerraum getrennte Tokens. Zurückgehaltene Wörter sind die eigenen Wörter der "
             "Einheiten mit `speech`, `unreviewed` oder `own_words`, denn nur diese wären Wörter einer Rede in "
             "`speeches`; eine Rede zu Protokoll steht in `contributions` und zählt in keinem Teil. Eine ganze Rede "
             "eines anderen Redners in einer zurückgehaltenen Einheit zählt mit ihren Wörtern für dessen Fraktion, wo "
             "der Eintrag sie als Rede liest, samt ihrem Rest (`withheld_turns.would_be` `own_words`); andere Beiträge "
             "darin zählen nicht mit. `speeches.sequence` ist die Stelle der Rede im "
             "Tagesordnungspunkt; eine zurückgehaltene Einheit hinterlässt dort eine Lücke.", ""]
    if withheld["by_year"]:
        lines += ["| Jahr | Sitzungen | Reden gespeichert | Reden zurückgehalten | Wörter gespeichert | Wörter zurückgehalten | Anteil |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for row in withheld["by_year"]:
            lines.append(f"| {row['year']} | {row['sittings']} | {row['reden_stored']} | {row['reden_withheld']} | "
                         f"{row['words_stored']} | {row['words_withheld']} | {_pct(row['share'])} |")
    else:
        lines.append("Leerer Datenbestand: keine gespeicherten Sitzungen.")
    if withheld["by_fraktion"]:
        lines += ["", "Nach Jahr und Fraktion (nur Zeilen mit zurückgehaltenen Wörtern von Reden; Fraktion wie gedruckt, "
                  "vereinheitlicht):", "",
                  "| Jahr | Fraktion | Reden zurückgehalten | Wörter zurückgehalten | Wörter gespeichert | Anteil |",
                  "| --- | --- | ---: | ---: | ---: | ---: |"]
        for row in withheld["by_fraktion"]:
            lines.append(f"| {row['year']} | {_md_cell(row['fraktion'])} | {row['reden_withheld']} | {row['words_withheld']} | "
                         f"{row['words_stored']} | {_pct(row['share'])} |")
        lines += ["", "Je Sitzung mit zurückgehaltenen Wörtern von Reden:", "",
                  "| Sitzung | Datum | Reden zurückgehalten | Wörter zurückgehalten | Wörter gespeichert | Anteil |",
                  "| --- | --- | ---: | ---: | ---: | ---: |"]
        for row in withheld["by_sitting"]:
            lines.append(f"| {row['document_number']} | {row['date'] or 'unbekannt'} | {row['reden_withheld']} | "
                         f"{row['words_withheld']} | {row['words_stored']} | {_pct(row['share'])} |")
    else:
        lines += ["", "In diesem Datenbestand ist keine Rede zurückgehalten."]
    lines += _codebook_cut(coverage)
    excluded = coverage.get("excluded") or []
    lines += ["", "### Ausgeschlossene Sitzungen", "",
              "Eine Sitzung bleibt nur ganz draußen, wenn ihre Quelle fehlerhaft ist oder sich ein Fehler nicht auf einzelne "
              "Reden eingrenzen lässt; die beiden „wartet“-Gründe nennen Sitzungen auf dem Rückweg.", ""]
    if excluded:
        lines += ["| Sitzung | Grund | Erläuterung |", "| --- | --- | --- |"]
        for row in excluded:
            lines.append(f"| {row['document_number']} | {_md_cell(EXCLUSION_REASONS.get(row['reason'], row['reason']))} | {_md_cell(row['reason_detail'])} |")
    else:
        lines.append("Keine.")
    return lines


# A column referencing persons.id may hold a key a later generation retired
# into person_aliases (docs/stable-ids.md); say so per table.
def _codebook_alias_line(table: dict[str, Any]) -> str:
    if table["name"] == "person_aliases":
        return "Aliasauflösung: diese Tabelle ist die Aliasliste; `id` ist eine zurückgezogene Personenkennung, `person_id` ihr Ziel; ist das Ziel selbst zurückgezogen, steht es wieder in `id` (Kette)."
    if table["name"] == "persons":
        return ("Aliasauflösung: `id` ist eine ausgestellte Personenkennung; eine zurückgezogene Kennung bleibt hier als Zeile stehen "
                "und verweist über `person_aliases.id → person_id`, wiederholt bis zu einer Kennung außerhalb von `person_aliases.id`, auf die fortgeführte. Aktuelle Personen sind die Zeilen, deren `id` "
                "nicht in `person_aliases.id` steht.")
    person_columns = [column["name"] for column in table["columns"] if column["fk"] == "persons.id"]
    if not person_columns:
        return "Aliasauflösung: entfällt, keine Spalte verweist auf `persons.id`."
    return (f"Aliasauflösung: {', '.join('`' + name + '`' for name in person_columns)} "
            f"{'verweist' if len(person_columns) == 1 else 'verweisen'} auf `persons.id`; "
            "früher ausgestellte Kennungen vor generationsübergreifenden Joins über `person_aliases.id → person_id` auflösen, wiederholt, bis die Kennung nicht mehr in `person_aliases.id` steht.")


def _codebook_tables(tables: list[dict[str, Any]], dictionary: dict[str, Any]) -> list[str]:
    lines = ["", "## Tabellen und Spalten", "", "Typen, NOT-NULL-Deklarationen, Primärschlüssel und Fremdschlüssel stammen aus dem tatsächlichen SQLite-Schema. NOT NULL = nein beschreibt die Deklaration, nicht die beobachteten Werte.", ""]
    for table in tables:
        entry = dictionary[table["name"]]
        lines += [f"### `{table['name']}`", "", entry["meaning"], "",
                  f"Zeilen: {table['rows']}. Deklarierter stabiler Schlüssel: {', '.join('`' + key + '`' for key in table['stable_keys']) or 'keiner'}. {_codebook_alias_line(table)}", "",
                  "| Spalte | Bedeutung | Einheit / Darstellung | SQLite-Typ | NOT NULL | PK | FK | Quelle im Detail | Lizenzschicht |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for column in table["columns"]:
            meta = entry["columns"][column["name"]]
            values = [f"`{column['name']}`", meta["meaning"], meta["unit"], column["type"], "ja" if column["notnull"] else "nein", "ja" if column["pk"] else "nein", column["fk"] or "—", meta["source"], meta["license"]]
            lines.append("| " + " | ".join(_md_cell(value) for value in values) + " |")
        lines.append("")
    return lines


def _codebook_recipes(manifest: dict[str, Any]) -> list[str]:
    cut = [recipe["id"] for recipe in manifest["recipes"] if re.search(r"\bLIMIT \d+;?\s*$", recipe["sql"])]
    whole = [recipe["id"] for recipe in manifest["recipes"] if recipe["id"] not in cut]
    extent = []
    if cut:
        extent.append(f"Mit einem SQL-`LIMIT` enden {', '.join(cut)}: Ihre CSV enthält nur die obersten Zeilen, eine kurze oder leere belegt deshalb keine Nullwerte in der Gesamtpopulation.")
    if whole:
        extent.append(f"Alle Zeilen ihrer Abfrage enthält die CSV von {', '.join(whole)}.")
    lines = ["", "## Veröffentlichte SQL-Rezepte", "",
             "Die CSVs sind die Ergebnislisten der SQL-Rezepte, keine Rohdatenauszüge. Jede enthält alle SQL-Spalten in Projektionsreihenfolge, auch die im HTML nicht gezeigten. "
             + "".join(sentence + " " for sentence in extent)
             + "Ohne Treffer enthält die Datei dennoch ihre Kopfzeile. Die folgende Spaltenreihenfolge ist die maschinelle.", ""]
    files = {file["name"]: file for file in manifest["files"]}
    for recipe in manifest["recipes"]:
        file = files[recipe["file"]]
        lines += [f"### {recipe['id']}: {recipe['title']}", "", f"[{file['name']}]({file['name']}): {file['rows']} Zeilen; SHA-256 `{file['sha256']}`.", "",
                  "Spalten in SQL-Reihenfolge:", ""]
        for name in recipe["columns"]:
            lines.append(f"- `{name}`: {recipe['column_definitions'][name]}")
        if recipe.get("method"):
            lines += ["", recipe["method"]]
        if recipe.get("caveat"):
            lines += ["", recipe["caveat"]]
        if recipe["empty_reason"]:
            lines += ["", f"Leeres Ergebnis: {recipe['empty_reason'].rstrip('.')}."]
        lines += ["", "```sql", recipe["sql"], "```", ""]
    return lines


def export_citation(manifest: dict[str, Any]) -> str:
    """How DATA.md, and the text of the release that carries it, cite an export."""
    return (f"{ATTRIBUTION_NAME}, {_export_label(manifest)}, Revision {_export_revision(manifest)}, Generation {manifest['generation']}, "
            f"letzte gespeicherte Sitzung {_latest_sitting(manifest)}")


def _citation_reference(manifest: dict[str, Any], citation: str) -> list[str]:
    """What DATA.md says about an immutable reference. A release export is built
    before its release exists (the release script creates it from this export),
    so the tag and the repository are named, not a download URL."""
    if manifest["tag"] == "local":
        return ["Eine unveränderliche Downloadreferenz wurde diesem Export nicht mitgegeben; beim Zitieren die tatsächlich archivierte Release-Referenz ergänzen. Dieser Export besitzt keinen Versions-DOI."]
    tag = release_version.tag_for(manifest["tag"])
    return [f"Referenz: der Git-Tag `{tag}` im Repository {citation_repository_url(citation)}. Dieser Export ist für das Release „Daten {manifest['tag']}“ dieses Tags bestimmt, "
            "das seine Dateien veröffentlicht; nach der Regel des Projekts wird ein Release nicht nachträglich geändert (die Plattform erzwingt das nicht). "
            "Dieser Export besitzt keinen Versions-DOI."]


def _codebook_sources_and_citation(manifest: dict[str, Any], license_doc: str, citation: str) -> list[str]:
    path = CODEBOOK_INPUT_FILES["license"]
    return ["## Quellen, Bedingungen und Transformationen", "",
            f"Lizenz- und Transformationshinweis aus `{path}` dieser Build-Eingabe (ADR `docs/adr/0003-licences-and-impressum.md`), wörtlich ab seinem ersten Abschnitt („Short string“), Überschriften eine Ebene tiefer; der Kurzstring ist deutsch, die übrigen Abschnitte sind englisch. Die vollständige Datei liegt diesem Export als `{LICENSE_FILE_NAME}` bei:", "",
            _license_notice(license_doc), "",
            "Für die Weiterverbreitung der namentlichen Abstimmungsdaten und der MdB-Stammdaten liegt keine ausdrückliche Erlaubnis des Bundestages vor (ADR 0003).", "",
            *confidential_requests.SECTION, "",
            "## Diesen Export zitieren", "",
            f"{export_citation(manifest)}. SQLite-Datei und ihren SHA-256 aus der Dateiliste mit angeben.",
            *_citation_reference(manifest, citation), ""]


#: Where docs/data-methods.md takes the review's figures, generated at export.
VOTE_LINK_REVIEW_MARKER = "<!-- vote-link-review: generated at export from scripts/reviewed_vote_links.json -->"


#: The source of the sample the review drew; a later sheet holds links of sittings added since.
VOTE_LINK_SAMPLE_SOURCE = "sheet 2026-11-21"
#: The source of the links reviewed when the rule began to read the Drucksachen a
#: Plenarprotokoll only prints: links of old sittings, not of sittings added since.
VOTE_LINK_PRINTED_SOURCE = "sheet 2026-12-23"
#: The sources of the links a corrected source error made in old sittings
#: (docs/source-errors.md), each with the reason DATA.md gives for them.
VOTE_LINK_CORRECTED_SOURCES = {
    "source-errors E23": "Als der Parser die Überschriften las, die einige Protokolle an ungewöhnlicher Stelle drucken",
    "source-errors E24": "Als die Drucksachennummer einer Abstimmung berichtigt war, die bundestag.de mit doppelter Wahlperiode druckt",
    "source-errors E25": "Als der Parser Abschnitte teilte, in denen die XML mehrere Debatten unter einem Tagesordnungspunkt führt",
}


def vote_link_review_paragraph(entries: list[reviewed_vote_links.Entry]) -> str:
    """The figures of the vote-link review as DATA.md states them: the sample
    reviewed from the sheet, its verdicts, the patterns the rule handles, the
    links the rule change added, those a corrected source error added
    (``VOTE_LINK_CORRECTED_SOURCES``), those reviewed for sittings added later and
    those reviewed for the printed Drucksachen, all counted from the entries."""
    sheet = [entry for entry in entries if entry.source == VOTE_LINK_SAMPLE_SOURCE]
    printed = [entry for entry in entries if entry.source == VOTE_LINK_PRINTED_SOURCE]
    later = [entry for entry in entries if entry.source.startswith("sheet ")
             and entry.source not in (VOTE_LINK_SAMPLE_SOURCE, VOTE_LINK_PRINTED_SOURCE)]
    right = sum(1 for entry in sheet if entry.verdict == "right")
    wrong = len(sheet) - right
    by_pattern = Counter(entry.pattern for entry in sheet if entry.action == "rule")
    added = sum(1 for entry in entries if entry.source == "plan vote-pr-c")
    ruled = sum(by_pattern.values())
    patterns = ", ".join(f"{pattern} {count}" for pattern, count in sorted(by_pattern.items()))
    text = (f"Vor der Veröffentlichung wurden {len(sheet)} Verknüpfungen einer Stichprobe einzeln gegen Protokoll und DIP "
            f"geprüft, gelesen von KI-Agenten (Claude Sonnet): {right} richtig, {wrong} falsch.")
    if ruled:
        share = "Alle" if ruled == wrong else f"{ruled} der"
        text += (f" {share} {wrong} falschen gehen auf {len(by_pattern)} Muster zurück, die die Regel seither behandelt "
                 f"({patterns}; Muster A: eine umfassende Drucksache wie das Haushaltsgesetz, B: ein Geschäftsordnungsantrag, "
                 "C: eine angrenzende DIP-Vorgangsposition, D: ein eigener Abschnitt für den Aufruf).")
    if added:
        text += (f" Die Regeländerung band {added} Verknüpfungen neu, die nicht als Zeile in der Stichprobe standen; "
                 "jede wurde im Protokoll gelesen und ist als richtig geprüft.")
    for source, reason in VOTE_LINK_CORRECTED_SOURCES.items():
        corrected = [entry for entry in entries if entry.source == source]
        if corrected:
            corrected_right = sum(1 for entry in corrected if entry.verdict == "right")
            links = "wurde 1 neue Verknüpfung" if len(corrected) == 1 else f"wurden {len(corrected)} neue Verknüpfungen"
            text += (f" {reason}, {links} geprüft, gelesen von einem KI-Agenten (Claude Opus): "
                     f"{corrected_right} richtig, {len(corrected) - corrected_right} falsch.")
    if later:
        later_right = sum(1 for entry in later if entry.verdict == "right")
        text += (f" Für später hinzugekommene Sitzungen wurden {len(later)} Verknüpfungen ebenso geprüft, gelesen von einem "
                 f"KI-Agenten (Claude Opus): {later_right} richtig, {len(later) - later_right} falsch")
        unmade = sum(1 for entry in later if entry.action == "rule")
        text += f"; die Regel stellt {unmade} davon nicht mehr her." if unmade else "."
    if printed:
        printed_right = sum(1 for entry in printed if entry.verdict == "right")
        text += (f" Als die Regel auch die im Protokoll nur gedruckten Drucksachen las, wurden {len(printed)} Verknüpfungen "
                 "früherer Sitzungen geprüft, die sie neu herstellte oder für die eine Prüfung noch fehlte; ein KI-Agent "
                 "(Claude Opus) las die Belege, die Projektleitung bestätigte die Urteile: "
                 f"{printed_right} richtig, {len(printed) - printed_right} falsch.")
    dropped = sum(1 for entry in entries if entry.action == "drop")
    flagged = sum(1 for entry in entries if entry.action == "flag")
    if dropped or flagged:
        removed = f"ist 1 Verknüpfung entfernt" if dropped == 1 else f"sind {dropped} Verknüpfungen entfernt"
        marked = "ist 1 markiert" if flagged == 1 else f"sind {flagged} markiert"
        text += f" Als Einzelfall {removed}, als nicht sicher geprüft {marked} (`vote_link_reviews`)."
    return text


def _methods_with_vote_link_review(methods: str, vote_links_text: str) -> str:
    if methods.count(VOTE_LINK_REVIEW_MARKER) != 1:
        raise RuntimeError(f"export: {CODEBOOK_INPUT_FILES['methods']} must hold the line {VOTE_LINK_REVIEW_MARKER} once")
    try:
        entries = reviewed_vote_links.parse(vote_links_text, CODEBOOK_INPUT_FILES["vote_links"])
    except reviewed_vote_links.ReviewedVoteLinksError as exc:
        raise RuntimeError(f"export: {exc}") from exc
    return methods.replace(VOTE_LINK_REVIEW_MARKER, vote_link_review_paragraph(entries))


def _render_codebook(manifest: dict[str, Any], dictionary: dict[str, Any], inputs: CodebookInputs) -> str:
    lines = [
        *_codebook_header(manifest),
        *_codebook_coverage(manifest["coverage"]),
        *_codebook_tables(manifest["tables"], dictionary),
        _demote_headings(_methods_with_vote_link_review(inputs.methods, inputs.vote_links)),
        *_codebook_recipes(manifest),
        *_codebook_sources_and_citation(manifest, inputs.license, inputs.citation),
    ]
    return "\n".join(lines)


# Build the distribution copy, the CSVs and datenstand.json from the build
# store. Called once per build, from main(), after the store and the MP
# identity mapping are final; render_site() and the page never open the build
# store themselves (eng addendum: "the page ... never opens the build store").
#
# Layout of exports_dir (published):
#   datenstand.json          the manifest; replaced last, the only pointer a
#                            reader needs to follow
#   g-<inputs_hash[:12]>/    one generation's files, renamed in complete; the
#                            previous one is deleted only after datenstand.json
#                            points at the new one
#     DATA.md               snapshot codebook
#     LICENSE-DATA.md        the data licence, the bytes the codebook input hashed
#     recipe-<id>-<tag>.csv  SQL results, including hidden IDs in SQL order
# The lock, the store copies, the temp files and the generation being built
# live in export_work_dir(exports_dir), on the same file system.
def export_distribution_data(
    database_path: Path,
    exports_dir: Path,
    *,
    recipes: tuple[dict[str, Any], ...] = RECIPES,
    mp_lookup: dict[str, str] | None = None,
    readiness: dict[str, str] | None = None,
    catalog_count: int = 0,
    dossier_count: int = 0,
    tag: str = "local",
    license_text: str = "",
    issues_url: str | None = None,
    commit: str | None = None,
    force: bool = False,
    excluded_sittings: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
) -> dict[str, Any]:
    """``excluded_sittings``: the entries of coverage-exclusions.json (number,
    reason, detail), counted as nicht erfasst (ausgeschlossen)."""
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise DataExportUnavailable(
            f"data export needs SQLite 3.35+ (found {sqlite3.sqlite_version}); "
            "upgrade Python or run the export on another machine"
        )
    # The tag ends every file name of the generation.
    if not EXPORT_FILE_NAME_RE.fullmatch(tag):
        raise RuntimeError(f"export: tag {tag!r} cannot be part of a file name")
    # A release cites its revision, so it must be one anyone can check out: a
    # bare commit id, and the authored inputs (untracked files do not move the
    # revision) tracked and equal to that commit.
    if tag != "local":
        if not build_revision.is_release_revision(commit):
            raise RuntimeError(f"export: release {tag} needs a clean, known build revision (got {commit or 'none'})")
        problem = build_revision.authored_inputs_problem(REPO_ROOT, tuple(CODEBOOK_INPUT_FILES.values()))
        if problem:
            raise RuntimeError(f"export: release {tag} needs its authored inputs committed: {problem}")

    source = open_checked_store(database_path)
    try:
        pulse_store.require_current_speech_rules(source)
        # Without the file the seat tables are empty and every Stimme is back under
        # the group its roll-call page lists (E4), while DATA.md describes the correction.
        if tag != "local" and source.execute("SELECT 1 FROM mdb_stammdaten_stand").fetchone() is None:
            raise RuntimeError(
                f"export: release {tag} needs the MdB-Stammdaten, and this store was built without them. Fix: an online build "
                "with --enrich mdb-stammdaten, or restore mdb-stammdaten.* to the store's private directory and run --offline --repersist"
            )
    finally:
        source.close()
    has_page_ids = set((mp_lookup or {}).values())
    readiness = readiness or {}

    exports_dir.mkdir(parents=True, exist_ok=True)
    work_dir = export_work_dir(exports_dir)
    # Through ensure_private_dir, parent first: a symlinked or foreign private
    # directory is refused before anything is created in it.
    registry.ensure_private_dir(work_dir.parent)
    registry.ensure_private_dir(work_dir)
    if work_dir.stat().st_dev != exports_dir.stat().st_dev:
        raise RuntimeError(f"export: {work_dir} and {exports_dir} must be on one file system (the generation is renamed into place)")
    with _export_lock(work_dir):
        # Only the lock holder may sweep: a second build sweeping before it
        # fails on the lock would delete the first build's in-flight files.
        _sweep_stale_work(work_dir)
        previous = _read_previous_manifest(exports_dir)
        stat = database_path.stat()
        source_sha256 = _source_sha256(database_path, stat, previous)
        codebook = _read_codebook_inputs()
        recipes_hash = _recipes_hash(recipes)
        inputs_hash = _inputs_hash(
            source_sha256=source_sha256,
            recipes_hash=recipes_hash,
            export_format=EXPORT_FORMAT,
            tag=tag,
            license_text=license_text,
            issues_url=issues_url,
            catalog_count=catalog_count,
            dossier_count=dossier_count,
            readiness=readiness,
            excluded_sittings=excluded_sittings,
            commit=commit,
            codebook_sha256=codebook.sha256,
        )

        if not force and _manifest_reusable(previous, exports_dir, inputs_hash=inputs_hash, export_format=EXPORT_FORMAT, recipes=recipes):
            print("export: reused data/exports (unchanged)", file=sys.stderr)
            return previous  # type: ignore[return-value]

        if previous is not None:
            print("export: manifest invalid or stale, re-exporting", file=sys.stderr)

        started = time.monotonic()
        generation = f"g-{inputs_hash[:12]}"
        scratch = Path(tempfile.mkdtemp(dir=work_dir, prefix="export-"))
        gen_dir = scratch / generation
        gen_dir.mkdir()
        published = exports_dir / generation
        aside = scratch / "replaced"
        swapped = committed = False
        try:
            manifest = _run_export(
                database_path=database_path,
                gen_dir=gen_dir,
                scratch_dir=scratch,
                recipes=recipes,
                has_page_ids=has_page_ids,
                readiness=readiness,
                catalog_count=catalog_count,
                dossier_count=dossier_count,
                excluded_sittings=excluded_sittings,
                tag=tag,
                license_text=license_text,
                issues_url=issues_url,
                commit=commit,
                source_sha256=source_sha256,
                source_stat=stat,
                recipes_hash=recipes_hash,
                inputs_hash=inputs_hash,
                generation=generation,
                codebook=codebook,
            )

            # Publish only what the site's own validator accepts on the next run.
            validate_manifest(manifest, "new export", subject="the export's new datenstand.json", recipes=recipes)
            manifest_tmp_path = scratch / "datenstand.json"
            manifest_tmp_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            # A forced re-export of unchanged inputs names the published
            # generation again: set it aside for the two renames, not for the
            # whole export.
            if published.exists():
                published.replace(aside)
            gen_dir.replace(published)
            swapped = True
            manifest_tmp_path.replace(exports_dir / "datenstand.json")
            committed = True
        except sqlite3.Error as exc:
            # backup()/DROP COLUMN/VACUUM INTO fail with sqlite3 errors on a
            # locked or corrupt store or a full disk; surface them through the
            # CLI's clean "error:" path instead of a traceback.
            raise RuntimeError(f"export: distribution copy failed: {exc}") from exc
        finally:
            if swapped and not committed:
                # The new generation is in place but the manifest still names
                # the previous one: take the new generation out again, so the
                # old manifest never sits over new files.
                shutil.rmtree(published, ignore_errors=True)
            if aside.exists() and not published.exists():
                aside.replace(published)
            shutil.rmtree(scratch, ignore_errors=True)

        for old_dir in exports_dir.glob("g-*"):
            if old_dir.name != generation:
                shutil.rmtree(old_dir, ignore_errors=True)

        sqlite_file = manifest["files"][0]
        elapsed = time.monotonic() - started
        print(
            f"export: distribution copy {format_size_de(sqlite_file['unpacked_bytes'])} -> "
            f"{format_size_de(sqlite_file['bytes'])} gz in {elapsed:.1f} s",
            file=sys.stderr,
        )
        return manifest


# The part of export_distribution_data that actually writes bytes, split out
# so the lock/skip-rule/cleanup logic above stays readable.
def _run_export(
    *,
    database_path: Path,
    gen_dir: Path,
    scratch_dir: Path,
    recipes: tuple[dict[str, Any], ...],
    has_page_ids: set[str],
    readiness: dict[str, str],
    catalog_count: int,
    dossier_count: int,
    excluded_sittings: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    tag: str,
    license_text: str,
    issues_url: str | None,
    commit: str | None,
    source_sha256: str,
    source_stat: os.stat_result,
    recipes_hash: str,
    inputs_hash: str,
    generation: str,
    codebook: CodebookInputs,
) -> dict[str, Any]:
    dist_fd, dist_name = tempfile.mkstemp(dir=scratch_dir, prefix="dist-", suffix=".sqlite")
    os.close(dist_fd)
    dist_path = Path(dist_name)
    dist_path.unlink()  # backup() needs a fresh (non-existent or empty) target
    vacuum_fd, vacuum_name = tempfile.mkstemp(dir=scratch_dir, prefix="vacuum-", suffix=".sqlite")
    os.close(vacuum_fd)
    vacuum_path = Path(vacuum_name)
    vacuum_path.unlink()  # VACUUM INTO requires the target to not exist

    dist_conn = sqlite_open.create_database(dist_path)
    dist_conn.isolation_level = None
    dist_conn.row_factory = sqlite3.Row
    source_conn = sqlite_open.open_readonly(database_path)
    try:
        source_conn.backup(dist_conn)
    except sqlite3.Error:
        dist_conn.close()
        raise
    finally:
        source_conn.close()
    # The manifest's source hash was taken from the file as it was before the
    # copy; a store swapped in meanwhile would be published under that hash.
    after = database_path.stat()
    if (after.st_ino, after.st_size, after.st_mtime_ns) != (source_stat.st_ino, source_stat.st_size, source_stat.st_mtime_ns):
        dist_conn.close()
        raise RuntimeError("export: the build store changed while it was copied; re-run the export")
    # An erased unit's words must not ship (ADR 0007). The export never runs the
    # store gate, so it reads the gate's own query on the copy it will publish.
    erased_text = pulse_store.erased_rows_with_text(dist_conn)
    if erased_text:
        dist_conn.close()
        raise RuntimeError("export: erased units hold text in the build store (ADR 0007): " + "; ".join(erased_text)
                           + ". Rebuild with --offline --repersist; never publish this store.")
    # A stored Rede or Beitrag keeps its text, so an erased unit also among them
    # would ship, and any withheld Rede among them would count (ADR 0005). The
    # gate's two queries, on the copy this publishes (TODOS (v)).
    also_counted = pulse_store.erased_beitraege_also_counted(dist_conn)
    if also_counted:
        dist_conn.close()
        raise RuntimeError("export: erased Beiträge are also stored as counted (in speeches or contributions) in the build "
                           "store (ADR 0007): " + "; ".join(also_counted)
                           + ". Rebuild with --offline --repersist; never publish this store.")
    also_counted = pulse_store.withheld_reden_also_counted(dist_conn)
    if also_counted:
        dist_conn.close()
        raise RuntimeError("export: withheld Reden are also stored as counted in the build store (ADR 0005, ADR 0007): "
                           + "; ".join(also_counted) + ". Rebuild with --offline --repersist; never publish this store.")

    try:
        # The Fakt der Woche tables stay in the build store (Q5,
        # docs/plans/v1-scope-review.md). Child tables first; a store the facts
        # engine never wrote has none. VACUUM INTO below leaves no dropped page.
        for table in reversed(facts.FACTS_TABLES):
            dist_conn.execute(f"DROP TABLE IF EXISTS {table}")
        # Direct exports and older SQLite stores may not have been migrated.
        if "paragraphs_json" in {row["name"] for row in dist_conn.execute("PRAGMA table_info(speeches)")}:
            dist_conn.execute("ALTER TABLE speeches DROP COLUMN paragraphs_json")
        dist_conn.execute(
            "CREATE TABLE mp_canonical (mp_id TEXT PRIMARY KEY NOT NULL REFERENCES mps(id), canonical_id TEXT NOT NULL REFERENCES persons(id), has_page INTEGER NOT NULL, accented_name TEXT)"
        )
        # Read from the copy, not the source: another build may have replaced
        # the store since, and the mapping must match the rows it points at.
        mp_rows = [
            (mp_id, canonical_id, 1 if canonical_id in has_page_ids else 0)
            for mp_id, canonical_id in dist_conn.execute("SELECT id, person_id FROM mps ORDER BY id")
        ]
        dist_conn.executemany("INSERT INTO mp_canonical(mp_id, canonical_id, has_page) VALUES (?, ?, ?)", mp_rows)
        _write_accented_names(dist_conn)
        # Counted once, for this table and for the manifest.
        withheld_coverage = _withheld_coverage(dist_conn)
        excluded_coverage = _excluded_coverage(excluded_sittings)
        _write_sitting_coverage(dist_conn, withheld_coverage.pop("sittings"), excluded_coverage)
        _write_person_overview(dist_conn)
        _write_speech_overview(dist_conn)
        _write_vote_member_overview(dist_conn)
        violations = dist_conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(f"export: distribution copy has foreign-key violations: {[tuple(row) for row in violations[:3]]}")
        # Only the CREATE statements feed the hash; iter_tables() would also
        # COUNT(*) every table, which the final snapshot pass does once anyway.
        create_statements = sorted(
            str(row[0] or "")
            for row in dist_conn.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND substr(name, 1, 7) != 'sqlite_'"
            )
        )
        schema_hash = hashlib.sha256("\n".join(create_statements).encode("utf-8")).hexdigest()
        dist_conn.execute(
            "CREATE TABLE datenstand (tag TEXT PRIMARY KEY NOT NULL, export_format INTEGER, license TEXT, schema_hash TEXT, source_sha256 TEXT)"
        )
        dist_conn.execute(
            "INSERT INTO datenstand(tag, export_format, license, schema_hash, source_sha256) VALUES (?, ?, ?, ?, ?)",
            (tag, EXPORT_FORMAT, license_text, schema_hash, source_sha256),
        )
        dist_conn.execute(f"PRAGMA user_version = {int(EXPORT_FORMAT)}")
        vacuum_target = str(vacuum_path).replace("'", "''")
        dist_conn.execute(f"VACUUM INTO '{vacuum_target}'")
    finally:
        dist_conn.close()
    dist_path.unlink()

    snapshot_conn = sqlite_open.open_readonly(vacuum_path)
    snapshot_conn.row_factory = sqlite3.Row
    try:
        tables_info = iter_tables(snapshot_conn)
        dictionary = _load_data_dictionary(codebook.dictionary, tables_info)
        snapshot_conn.create_function(
            "REGEXP", 2, lambda pattern, value: bool(re.search(pattern, value)) if value is not None else False
        )
        synthetic_rede_ids = int(
            snapshot_conn.execute(
                "SELECT COUNT(*) FROM speeches WHERE rede_id REGEXP '^[0-9]+:[0-9]+:[0-9]+$'"
            ).fetchone()[0]
        )
        # A Rede that rule 5 (6c) split out of the <rede> it was printed in.
        split_rede_ids = int(
            snapshot_conn.execute(
                "SELECT COUNT(*) FROM speeches WHERE rede_id REGEXP '^[^:]+:[0-9]+$'"
            ).fetchone()[0]
        )
        conflicting_votes = int(
            snapshot_conn.execute(
                """
                SELECT COUNT(*) FROM (
                  SELECT mc.canonical_id, vm.vote_id
                  FROM vote_members vm
                  JOIN mp_canonical mc ON mc.mp_id = vm.mp_id
                  GROUP BY mc.canonical_id, vm.vote_id
                  HAVING COUNT(DISTINCT vm.vote) > 1
                )
                """
            ).fetchone()[0]
        )

        unpacked_bytes = vacuum_path.stat().st_size
        unpacked_sha256 = _hash_file(vacuum_path)
        sqlite_name = f"open-parlament-{tag}.sqlite.gz"
        sqlite_path = gen_dir / sqlite_name
        with vacuum_path.open("rb") as source_file, sqlite_path.open("wb") as target_file:
            gz = gzip.GzipFile(filename="", mode="wb", fileobj=target_file, compresslevel=6, mtime=0)
            try:
                shutil.copyfileobj(source_file, gz)
            finally:
                gz.close()
        sqlite_sha256 = _hash_file(sqlite_path)

        files: list[dict[str, Any]] = [
            {
                "name": sqlite_name,
                "kind": "sqlite",
                "bytes": sqlite_path.stat().st_size,
                "unpacked_bytes": unpacked_bytes,
                "sha256": sqlite_sha256,
                "unpacked_sha256": unpacked_sha256,
            }
        ]
        for table in tables_info:
            if table["name"] in TABLES_WITHOUT_CSV:
                continue
            # Every listed table must have its CSV (validate_manifest checks),
            # so a name that cannot be a file name fails the export.
            if not DATA_TABLE_NAME_RE.fullmatch(table["name"]):
                raise RuntimeError(f"export: table {table['name']!r} has no safe CSV file name")
            csv_name = f"{table['name']}-{tag}.csv.gz"
            csv_path = gen_dir / csv_name
            row_count, replacements = _write_csv(snapshot_conn, table["name"], table["columns"], csv_path)
            if replacements:
                print(f"export: {table['name']}: {replacements} values had unencodable characters", file=sys.stderr)
            id_columns = [
                column["name"]
                for column in table["columns"]
                if column["pk"] or column["name"] == "id" or column["name"].endswith("_id")
            ]
            files.append(
                {
                    "name": csv_name,
                    "kind": "table_csv",
                    "bytes": csv_path.stat().st_size,
                    "rows": row_count,
                    "sha256": _hash_file(csv_path),
                    "id_columns": id_columns,
                    "replacements": replacements,
                }
            )
            print(f"export: {csv_name} {row_count} rows {format_size_de(csv_path.stat().st_size)}", file=sys.stderr)

        manifest_tables = [
            {
                "name": table["name"],
                "rows": table["row_count"],
                "sql": table["sql"],
                "columns": [
                    {
                        "name": column["name"],
                        "type": column["type"],
                        "pk": column["pk"],
                        "notnull": column["notnull"],
                        "fk": next(
                            (
                                f"{fk['to_table']}.{fk['to_column']}"
                                for fk in table["foreign_keys"]
                                if fk["from"] == column["name"]
                            ),
                            None,
                        ),
                        "source": column_source(table["name"], column["name"]),
                    }
                    for column in table["columns"]
                ],
                "foreign_keys": table["foreign_keys"],
                "stable_keys": [column["name"] for column in sorted(table["columns"], key=lambda col: col["pk"]) if column["pk"]],
            }
            for table in tables_info
        ]
        _check_license_layers(manifest_tables, dictionary)

        stammdaten_row = snapshot_conn.execute("SELECT stand, sha256 FROM mdb_stammdaten_stand").fetchone()
        stammdaten_source = {"stand": stammdaten_row["stand"], "sha256": stammdaten_row["sha256"]} if stammdaten_row else None
        recipe_rows: list[dict[str, Any]] = []
        for recipe in recipes:
            try:
                cursor = snapshot_conn.execute(recipe["sql"])
                columns = [column[0] for column in cursor.description]
                rows = [dict(row) for row in cursor.fetchall()]
            except sqlite3.Error as exc:
                raise RuntimeError(f"export: recipe {recipe['id']} failed: {exc}") from exc
            definitions = {column["name"]: column["meaning"] for column in recipe["columns"]}
            missing = set(columns) - definitions.keys()
            if missing:
                raise RuntimeError(f"export: recipe {recipe['id']} missing output definitions: {', '.join(sorted(missing))}")
            csv_name = f"recipe-{recipe['id']}-{tag}.csv"
            csv_path = gen_dir / csv_name
            replacements = _write_recipe_csv(csv_path, columns, rows)
            if replacements:
                print(f"export: recipe {recipe['id']}: {replacements} values had unencodable characters", file=sys.stderr)
            files.append({"name": csv_name, "kind": "recipe_csv", "bytes": csv_path.stat().st_size,
                          "rows": len(rows), "sha256": _hash_file(csv_path), "replacements": replacements})
            empty_reason = None
            if not rows:
                depends_on = recipe.get("depends_on")
                if depends_on and readiness.get(depends_on, "unavailable") == "unavailable":
                    empty_reason = f"nicht erfasst (Baustein nicht aktiviert): baue mit --enrich {depends_on}."
                else:
                    empty_reason = "keine Daten in diesem Build"
                print(f"export: recipe {recipe['id']}: 0 rows ({empty_reason})", file=sys.stderr)
            else:
                print(f"export: recipe {recipe['id']}: {len(rows)} rows", file=sys.stderr)
            recipe_rows.append(
                {
                    "id": recipe["id"],
                    "title": recipe["title"],
                    "sql": recipe["sql"],
                    "columns": columns,
                    "column_definitions": {name: definitions[name] for name in columns},
                    "caveat": recipe_caveat(recipe, stammdaten_source),
                    "method": recipe.get("method"),
                    "file": csv_name,
                    "rows": rows,
                    "empty_reason": empty_reason,
                }
            )

        protocols_count = int(snapshot_conn.execute("SELECT COUNT(*) FROM protocols").fetchone()[0])
        first_protocol = snapshot_conn.execute(
            "SELECT document_number, date FROM protocols ORDER BY date ASC, document_number ASC LIMIT 1"
        ).fetchone()
        last_protocol = snapshot_conn.execute(
            "SELECT document_number, date FROM protocols ORDER BY date DESC, document_number DESC LIMIT 1"
        ).fetchone()
        votes_count = int(snapshot_conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0])
        vote_members_count = int(snapshot_conn.execute("SELECT COUNT(*) FROM vote_members").fetchone()[0])
        relationships_count = sum(len(table["foreign_keys"]) for table in tables_info)
        total_rows = sum(table["row_count"] for table in tables_info)
        wahlperioden = _snapshot_coverage(snapshot_conn)
        cut_coverage = _cut_coverage(snapshot_conn)
    finally:
        snapshot_conn.close()
    vacuum_path.unlink()

    coverage_labels = {"ready": "erfasst", "partial": "teilweise erfasst", "unavailable": "nicht erfasst"}
    manifest: dict[str, Any] = {
        "export_format": EXPORT_FORMAT,
        "store_schema": pulse_store.SCHEMA_VERSION,
        "key_version": KEY_VERSION,
        "codebook_inputs": codebook.sha256,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "commit": commit,
        "tag": tag,
        "license": license_text,
        "issues_url": issues_url,
        "transformation": "speeches.paragraphs_json entfernt (Duplikat von speeches.text, SQLite >= 3.35); "
                          "die Tabellen zum Fakt der Woche entfernt",
        "source_mtime_ns": source_stat.st_mtime_ns,
        "source_bytes": source_stat.st_size,
        "source_sha256": source_sha256,
        "recipes_hash": recipes_hash,
        "inputs_hash": inputs_hash,
        "generation": generation,
        "schema_hash": schema_hash,
        "csv": {
            "encoding": "utf-8",
            "header": True,
            "null": "",
            "quoting": "minimal",
            "authoritative": "sqlite",
        },
        "files": files,
        "protocols": {
            "count": protocols_count,
            "first": first_protocol["document_number"] if first_protocol else None,
            "last": last_protocol["document_number"] if last_protocol else None,
            "from": first_protocol["date"] if first_protocol else None,
            "to": last_protocol["date"] if last_protocol else None,
        },
        # The MdB-Stammdaten file the seat tables come from; None without one (C1).
        "stammdaten": stammdaten_source,
        "tables": manifest_tables,
        "relationships": relationships_count,
        "total_rows": total_rows,
        "votes": {"count": votes_count, "members": vote_members_count},
        "recipes": recipe_rows,
        "coverage": {
            "catalog_count": catalog_count,
            "dossier_count": dossier_count,
            "bausteine": {
                feature_id: coverage_labels.get(readiness.get(feature_id, "unavailable"), "nicht erfasst")
                for feature_id in ("votes", "aw-profiles", "mp-roster")
            },
            "synthetic_rede_ids": synthetic_rede_ids,
            "split_rede_ids": split_rede_ids,
            "conflicting_votes": conflicting_votes,
            "excluded": excluded_coverage,
            "wahlperioden": wahlperioden,
            # N9 (ADR 0005): the withheld share by own words, per year, per
            # Fraktion and year, and per sitting with a withheld Rede.
            "withheld": withheld_coverage,
            # The cut Protokoll files (E16): what DIP lists after each cut, per
            # Wahlperiode and per sitting (protocols.xml_cut, unprinted_contributions).
            "cut_protocols": cut_coverage,
        },
        # Every withheld Rede by key, so a release names the ones it adds (D5, D9).
        "withheld_reden": withheld_coverage.pop("units"),
        # Every erased Beitrag by key (ADR 0007, D10), for the same reason.
        "withheld_beitraege": withheld_coverage.pop("beitraege"),
        # Every nested turn counted as a withheld Rede, by its unit's key and its
        # marker, so a release names an edited turns reading (ADR 0005, D9).
        "withheld_nested_reden": withheld_coverage.pop("nested_reden"),
    }
    # The bytes _read_codebook_inputs hashed, so the listed sha256 equals
    # codebook_inputs["LICENSE-DATA.md"], which a release checks against its
    # commit. Before DATA.md, whose file table lists it.
    license_path = gen_dir / LICENSE_FILE_NAME
    license_path.write_bytes(codebook.license.encode("utf-8"))
    files.append({"name": license_path.name, "kind": "license", "bytes": license_path.stat().st_size,
                  "sha256": _hash_file(license_path)})
    codebook_path = gen_dir / "DATA.md"
    codebook_path.write_text(_render_codebook(manifest, dictionary, codebook), encoding="utf-8")
    files.append({"name": codebook_path.name, "kind": "codebook", "bytes": codebook_path.stat().st_size,
                  "sha256": _hash_file(codebook_path)})
    return manifest


# Fetch a manifest published at a URL (--data-manifest https://...): stdlib
# urllib, a 10 s timeout, no retries. Only ever called outside --offline. The
# body is capped so a misbehaving host cannot turn the build into an unbounded
# read (a real manifest holds every recipe row, about 1.5 MB with r7).
MAX_REMOTE_MANIFEST_BYTES = 32 * 1024 * 1024


def load_remote_manifest(url: str, *, timeout: float = 10.0) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (operator-provided URL)
            payload = response.read(MAX_REMOTE_MANIFEST_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"error: could not fetch --data-manifest {url}: {exc}") from exc
    if len(payload) > MAX_REMOTE_MANIFEST_BYTES:
        raise RuntimeError(
            f"error: --data-manifest {url} exceeds {MAX_REMOTE_MANIFEST_BYTES // (1024 * 1024)} MB; refusing to parse it"
        )
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"error: --data-manifest {url} did not return valid JSON: {exc}") from exc


# "14.09.2026, 23:02 MESZ" plus the ISO string for <time datetime>. Falls back
# to UTC with an explicit label when the platform has no IANA tz database.
def format_datenstand_timestamp(generated_at: str) -> tuple[str, str]:
    try:
        parsed = datetime.fromisoformat(generated_at)
    except ValueError:
        return generated_at, generated_at
    try:
        localized = parsed.astimezone(ZoneInfo("Europe/Berlin"))
        label = "MESZ" if localized.dst() else "MEZ"
    except ZoneInfoNotFoundError:
        localized = parsed.astimezone(timezone.utc)
        label = "UTC"
    display = f"{localized:%d.%m.%Y}, {localized:%H:%M} {label}"
    return display, localized.isoformat()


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
        slug = bill_slug({"vorgang_id": value})
        return f"bills/{slug}.html" if slug in bill_slugs else None
    return None


def _truncate(text: str, limit: int) -> tuple[str, str | None]:
    if len(text) <= limit:
        return text, None
    return text[: limit - 1].rstrip() + "…", text


# The URL of one file of a data release (unescaped). GitHub serves a release's
# files flat, so the g-<hash> folder they have on disk is not part of it.
def release_file_href(data_base_url: str, name: str) -> str:
    return f"{data_base_url}{name}"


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
    href = release_file_href(data_base_url, sqlite_file["name"])
    csv_files = [file for file in manifest["files"] if file["kind"] == "table_csv"]
    (codebook,) = [file for file in manifest["files"] if file["kind"] == "codebook"]
    (license_file,) = [file for file in manifest["files"] if file["kind"] == "license"]
    codebook_link = (
        f'<p><a href="{pulse_html.esc(release_file_href(data_base_url, codebook["name"]))}">Datenwörterbuch (DATA.md)</a>'
        f' &middot; <a href="{pulse_html.esc(release_file_href(data_base_url, license_file["name"]))}">Datenlizenz ({pulse_html.esc(license_file["name"])})</a></p>'
    )
    csv_rows = "".join(
        f"""
        <li class="file">
          <a href="{pulse_html.esc(release_file_href(data_base_url, file['name']))}">{pulse_html.esc(file['name'])}</a>
          <span>{pulse_html.esc(format_size_de(file['bytes']))}</span>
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
        link = f'<a href="{pulse_html.esc(release_file_href(data_base_url, license_file["name"]))}">{name}</a>'
        escaped = pulse_html.esc(license_text)
        license_line = (escaped.replace(name, link, 1) if name in escaped else f"{escaped} ({link})") + (
            ' &middot; <a href="sources.html#lizenz">Lizenzschichten</a>'
        )
    else:
        license_line = '<a href="sources.html#lizenz">Lizenzhinweis: siehe Quellen und Methode</a>'
    return f"""
      <div class="download-panel">
        <span class="eyebrow">Rohdaten &middot; Release {pulse_html.esc(manifest['tag'])}</span>
        <a class="button primary" href="{pulse_html.esc(href)}">SQLite herunterladen ({pulse_html.esc(format_size_de(sqlite_file['bytes']))})</a>
        <p class="file-meta">{pulse_html.esc(sqlite_file['name'])} &middot; {pulse_html.esc(format_size_de(sqlite_file['bytes']))} gepackt / {pulse_html.esc(format_size_de(sqlite_file['unpacked_bytes']))} entpackt</p>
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
    display, iso = format_datenstand_timestamp(manifest["generated_at"])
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
        share = _share(held_words, stored_words) or 0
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
        f"{pulse_html.esc(BAUSTEINE_LABELS[key])}: {pulse_html.esc(value)}" for key, value in coverage["bausteine"].items()
    )
    provenance_bits = [f"Exportformat {manifest['export_format']}"]
    if manifest.get("commit"):
        provenance_bits.append(f"Commit {manifest['commit']}")
        if not build_revision.is_release_revision(manifest["commit"]):
            provenance_bits.append(REVISION_SUFFIX_NOTE.replace("`", ""))
    provenance_line = " &middot; ".join(pulse_html.esc(bit) for bit in provenance_bits)
    source = manifest.get("stammdaten")
    if source:
        stammdaten_line = (f"Sitzzahlen: MdB-Stammdaten des Bundestages, Stand {stammdaten_stand_day(source)} &middot; sha256 "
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
        recipe = RECIPES_BY_ID[recipe_row["id"]]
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
        caveat_text = recipe_caveat(recipe, manifest.get("stammdaten"))
        caveat = f'<p class="caveat">{pulse_html.esc(caveat_text)}</p>' if caveat_text else ""
        excerpt = ""
        if recipe.get("excerpt") and rows:
            excerpt = (f'<p class="caveat">Auszug: {pulse_html.format_int(min(recipe["excerpt"], len(rows)))} von {pulse_html.format_int(len(rows))} Zeilen, '
                       f'{len(visible_columns)} von {len(columns)} Spalten.{" Die CSV enthält alle." if data_base_url is not None else ""}</p>')
        title_id = f"recipe-{pulse_html.esc(recipe_row['id'])}-title"
        csv_link = (
            f'<p><a href="{pulse_html.esc(release_file_href(data_base_url, recipe_row["file"]))}">Ergebnis als CSV</a></p>'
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
        <pre tabindex="0" role="region" aria-label="Codebeispiel: Shell (sqlite3)"><code>curl -LO {pulse_html.esc(release_file_href(data_base_url, manifest['files'][0]['name']))}
gunzip {pulse_html.esc(manifest['files'][0]['name'])}
sqlite3 -header -column {pulse_html.esc(manifest['files'][0]['name'].removesuffix('.gz'))}</code></pre>
        <p>Python (stdlib):</p>
        <pre tabindex="0" role="region" aria-label="Codebeispiel: Python (stdlib)"><code>import gzip, shutil, sqlite3, urllib.request
url = "{pulse_html.esc(release_file_href(data_base_url, manifest['files'][0]['name']))}"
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
        <span class="eyebrow">{_recipe_count_word().capitalize()} Abfragen</span>
        <h2>Rezepte</h2>
        <p class="lede">Diese {_recipe_count_word()} SQL-Abfragen laufen bei jedem Build gegen die Verteilkopie; ihre Ergebniszeilen, bei langen Ergebnissen ein Auszug, stehen rechts daneben.{run_it_yourself}</p>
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
        Diese Seite ist statisch aus der Verteilkopie der SQLite-Datenbank erzeugt. Sie führt keine SQL-Abfragen im Browser aus. <a href="sources.html">Quellen und Methode</a> · <a href="index.html">Start</a>{f' · <a href="{pulse_html.esc(safe_issues_url(manifest.get("issues_url")))}">{issues_link_label(safe_issues_url(manifest.get("issues_url")) or "")}</a>' if safe_issues_url(manifest.get("issues_url")) else ''} {pulse_html.render_legal_links(depth=0)}
      </footer>
    </main>
  </div>
  {pulse_html.page_scripts(features)}
  {recipe_copy_runtime_script()}
</body>
</html>
"""


# Fallback for database.html when there is no manifest to render from. In a
# build (main) that means export_distribution_data raised DataExportUnavailable
# (old SQLite), and `reason` names it; only a direct render_site call with no
# store and no export reaches the default.
def render_database_unavailable_page(features: Selection, *, reason: str | None = None) -> str:
    body = reason or (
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
    <main class="panel">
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


# ---------------------------------------------------------------------------
# PAGE: index.html - direct routes to the latest available sitting and week
# ---------------------------------------------------------------------------


def render_landing_page(
    entries: list[dict[str, Any]],
    *,
    database_page_href: str | None = None,
    data_stand: str | None = None,
    downloads: bool = False,
    features: Selection | None = None,
    today: date | datetime | None = None,
    week: tuple[int, int] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    """Homepage periods use the same generated entries and selection as puls.html."""
    features = features or publication_selection()
    today = resolve_today(today)
    selected_week, weeks = select_pulse_week(entries, week)
    esc = pulse_html.esc
    recovery = '<a class="home-action" href="overview.html">Sitzungen ansehen &rarr;</a>'
    if entries:
        latest = max(entries, key=entry_sort_key)
        protocol = entry_protocol(latest)
        datum = protocol.get("datum")
        dated = pulse_html.format_date(datum) if pulse_html.iso_week_key(datum) else ""
        sitting = f"""
          <p class="home-meta">Zuletzt verfügbar · Protokoll {esc(sitting_label(latest))}</p>
          <p>{time_html(datum, dated) if dated else 'Sitzungsdatum nicht verfügbar'}</p>
          <p>Tagesordnung, Reden und vorliegende Abstimmungen der zuletzt verfügbaren Sitzung.</p>
          <a class="home-action" href="{esc(dossier_href(latest))}">Sitzungsprotokoll öffnen &rarr;</a>"""
    else:
        sitting = f'<p>Noch kein Sitzungsprotokoll verfügbar</p>{recovery}'

    week_heading = "Ausgewählte Woche" if week is not None else "Wochenübersicht"
    if selected_week is None:
        weekly = f'<p>Noch keine Woche auswertbar</p>{recovery}'
    else:
        week_entries = weeks[selected_week]
        monday = date.fromisocalendar(*selected_week, 1)
        sunday = monday + timedelta(days=6)
        period = " – ".join(time_html(d.isoformat(), pulse_html.format_date(d.isoformat())) for d in (monday, sunday))
        share = coverage.week(selected_week)
        running = monday <= today <= sunday
        count = share.sittings(len(week_entries))
        if share.complete:
            count += " bisher erfasst" if running else " erfasst"
        elif running:
            count += ", Woche läuft"
        earlier = [key for key in weeks if key < selected_week]
        comparison = bool(earlier and pulse_html.week_span(max(earlier), selected_week) <= pulse_html.MAX_WEEK_GAP)
        description = "Themen und Redeanteile der ausgewählten Woche" if week is not None else "Themen und Redeanteile der zuletzt erfassten Woche"
        if comparison:
            description += ", mit Vergleich zur vorherigen erfassten Woche"
        action = "Wochenübersicht und Vergleich öffnen" if comparison else "Wochenübersicht öffnen"
        undated = len(entries) - sum(len(bucket) for bucket in weeks.values())
        missing = f'<p class="home-meta">{pulse_html.format_count(undated, "Sitzung", "Sitzungen")} ohne Datum nicht berücksichtigt</p>' if undated else ""
        weekly = f"""
          <p class="home-meta">{esc(pulse_html.week_label(selected_week))} · {esc(count)}</p>
          <p>{period}</p>
          <p>{esc(description)}.</p>
          {missing}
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
        data = f'<li><h3><a href="{esc(database_page_href)}">Daten</a></h3><p>{"Downloads, " if downloads else ""}Datenstand{"" if downloads else ", Schema"} und {_recipe_count_word()} geprüfte SQL-Abfragen zu Personen, Reden, Vorgängen, Abstimmungen und Ausschüssen.</p>{meta}</li>'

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
        <section aria-labelledby="selected-week"><h2 id="selected-week">{week_heading}</h2>{weekly}</section>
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
    <footer>Statischer Prototyp · open-parlament. Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung. Datenquellen und Methode sind unter <a href="sources.html">Quellen</a> dokumentiert {pulse_html.render_legal_links(depth=0)}</footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


# ---------------------------------------------------------------------------
# PAGE: puls.html - "Was der Bundestag in KW 24/2026 verhandelt hat"
#
# The week radar: one ISO sitting week (the newest dated one, or --week), its
# agenda items ranked by speech count with the DIP Vorgang titles as names and
# a receipt on every row, then the Wochenvergleich band against the previous
# sitting week. Design record:
# docs/designs/puls-wochenradar.md.
# ---------------------------------------------------------------------------


# How many returning procedures the Wochenvergleich band lists before it stops.
RETURNING_LIMIT = 5


# The comparison uses sums, either for whole weeks or shared weekdays.
def week_figure(value: float) -> str:
    return pulse_html.format_int(int(round(value)))


# ---------------------------------------------------------------------------
# The "Wochenvergleich" band under the radar.
#
# Five cards, all of them plain aggregates over the dossiers of two sitting
# weeks: the volume pulse with a 12-week sparkline, the shift in each fraction's
# share of speaking, the mix of business types, the procedures that came back
# from an earlier week, and the week's roll-call votes. Every row that names a
# sitting links to the agenda item it came from, so each number stays one click
# from its source. Without a comparison week the band still shows the current
# week's Wochenpuls, Redeanteil and votes, just without deltas or a sparkline.
# ---------------------------------------------------------------------------
def render_votes_card(stats: dict[str, Any], newest_href: str) -> str:
    """The week's roll-call votes, counted by vote id across every sitting.

    Rendered in both band states and gated client-side through
    id="abstimmungen" stays an external deep-link target.
    """
    count = int(stats.get("vote_count") or 0)
    if count:
        sentence = (
            f"{pulse_html.format_count(count, 'namentliche Abstimmung', 'namentliche Abstimmungen')} in "
            f"{pulse_html.format_count(int(stats.get('vote_top_count') or 0), 'Tagesordnungspunkt', 'Tagesordnungspunkten')}"
            " dieser Woche"
        )
        rows = []
        for label, page_path, first_index, n in stats.get("vote_sittings") or []:
            anchor = f"top-{pulse_html.esc(first_index)}" if first_index is not None else "sitting-votes"
            href = f"protocols/{pulse_html.esc(Path(page_path).name)}#{anchor}"
            rows.append(
                f'<li class="vote-row"><a href="{href}">{pulse_html.esc(label)} · '
                f"{pulse_html.format_count(n, 'Abstimmung', 'Abstimmungen')}</a></li>"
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


# ---------------------------------------------------------------------------
# PAGE: votes/index.html - every roll-call vote across every sitting
#
# The rows are read here; render/pages/votes_archive.py draws them, and site.js
# filters them.
# ---------------------------------------------------------------------------


def _vote_procedure_type(
    vote: dict[str, Any], item: dict[str, Any] | None, sitting_documents: dict[str, Any]
) -> str:
    """The DIP type of the first of the vote's Drucksachen its TOP links; else of the
    first the sitting links under any TOP (``derive.report_drucksachen``, the map the
    committee line reads, D4), which also serves a vote under no TOP; else "–"."""
    numbers = {str(number) for number in vote.get("document_numbers") or []}
    for doc in ((item or {}).get("api") or {}).get("linked_drucksachen") or []:
        if str(doc.get("dokumentnummer")) in numbers and doc.get("drucksachetyp"):
            return str(doc["drucksachetyp"])
    for raw in vote.get("document_numbers") or []:
        doc = sitting_documents.get(derive.canonical_document_number(raw))
        if doc and doc.get("drucksachetyp"):
            return str(doc["drucksachetyp"])
    return "–"


def _fraction_position(fraction: dict[str, Any], inverted: bool = False) -> str | None:
    # The "Ja-Mehrheit" chip needs Ja from more than half of the votes cast
    # (Ja + Nein + Enthaltung): a Mehrheitsvotum of Ja alone would also match a
    # plurality (40 Ja, 35 Nein, 25 Enthaltungen). That is a stricter test than
    # the Mehrheitsvotum, not a second definition of it: a Zusammenschluss with
    # no Mehrheitsvotum (a tie, or nobody voted) has no position and no chip.
    # For rejection recommendations, Nein support uses the same >50% test.
    counts = fraction.get("counts") or {}
    if inverted:
        position = derive.fraction_position(counts, True)
        if position == "für den Antrag":
            yes, no, abstain = (int(counts.get(key) or 0) for key in derive.MAJORITY_KEYS)
            return position if no > yes + abstain else "geteilt"
        return position
    leading = derive.majority_vote(counts)
    if leading != "yes":
        return leading
    yes, no, abstain = (int(counts.get(key) or 0) for key in derive.MAJORITY_KEYS)
    return "yes" if yes > no + abstain else "tie"


def _vote_id_sort_key(vote_id: Any) -> tuple[int, str]:
    # bundestag.de roll-call ids are integers of varying width; compare them
    # numerically so "10" sorts after "9" on the same date.
    text = str(vote_id or "")
    return (int(text), "") if text.isdigit() else (-1, text)


def vote_panel_href(vote: Mapping[str, Any], document_number: str | None) -> str | None:
    """The vote's own panel (D9), on the dossier the build writes for the sitting
    under the same slug (report_paths), from a page one directory down."""
    if not document_number:
        return None
    _, page_path, _ = report_paths(Path(), document_number)
    return f"../protocols/{page_path.name}#{votes_feature.vote_anchor_id(vote)}"


def read_law_votes(database_path: Path) -> votes_feature.LinkedVotes:
    """The stored votes for the Gesetzesvorhaben pages; empty without a store file
    (``main`` refuses an offline render without one)."""
    if not database_path.exists():
        return votes_feature.LinkedVotes()
    conn = facts.open_readonly(database_path)
    try:
        return votes_feature.linked_votes(conn)
    finally:
        conn.close()


def votes_archive_rows(database_path: Path) -> list[dict[str, Any]]:
    """Every roll-call vote in the store, one row per vote id (A4 slice 1).

    The store is read once (``votes_feature.stored_votes``) and each vote runs
    through the rules the dossier panel runs (plan R5): ``derive.merge_fractions``
    and ``_fraction_position``, ``_vote_procedure_type``, ``politikfelder.shown``
    on the stored tags, and the item's links through
    ``votes_feature.document_source_links``. The Abweichler count and the outcome
    are the persisted ``votes.abweichler_count`` and ``votes.application_result``,
    written with the derive functions the panel calls. With no store
    file the archive is empty; ``main`` refuses an
    offline render without a store before any page is written."""
    if not database_path.exists():
        return []
    conn = facts.open_readonly(database_path)
    try:
        stored = votes_feature.stored_votes(conn)
    finally:
        conn.close()
    rows = []
    for entry in stored:
        vote, item = entry.vote, entry.item
        fraction_positions = {
            fraction["name"]: position
            for fraction in derive.merge_fractions(vote.get("fractions"))
            if (position := _fraction_position(fraction, vote.get("inverted") is True)) is not None
        }
        rows.append({
            "vote": vote,
            "politikfelder": politikfelder.shown(entry.tagging),
            "document_links": votes_feature.document_source_links(item) if item else {},
            "document_chambers": votes_feature.document_source_chambers(item) if item else {},
            "fraction_positions": fraction_positions,
            "procedure_type": _vote_procedure_type(vote, item, entry.sitting_documents),
            "abweichler": vote["abweichler_count"],
            "href": vote_panel_href(vote, entry.document_number),
            "month": _month_label(vote.get("date")),
        })
    return sorted(
        rows,
        key=lambda row: (row["vote"].get("date") or "", _vote_id_sort_key(row["vote"].get("id"))),
        reverse=True,
    )


def _month_label(date_iso: str | None) -> str:
    match = re.match(r"(\d{4})-(\d{2})", date_iso or "")
    if not match:
        return "Unbekanntes Datum"
    year, month = match.groups()
    if not 1 <= int(month) <= 12:
        return "Unbekanntes Datum"
    return facts.month_display(f"{year}-{month}")


def newest_sitting(database_path: Path) -> render_shell.Sitting | None:
    """The store's newest Sitzung, for a page's Stand line; None without a store
    or without a dated protocol. Of two on one day, the higher number."""
    if not database_path.exists():
        return None
    conn = facts.open_readonly(database_path)
    try:
        dated = conn.execute("SELECT document_number, date FROM protocols WHERE document_number IS NOT NULL AND date IS NOT NULL").fetchall()
    finally:
        conn.close()
    # The day alone: persist takes a date with a time behind it, the Stand line does not.
    sittings = [render_shell.Sitting(number, day[:10]) for number, day in dated]
    return max(sittings, key=lambda sitting: (sitting.date, document_sort_key(sitting.number)), default=None)


def write_votes_archive_page(output_dir: Path, rows: list[dict[str, Any]], newest: render_shell.Sitting | None) -> dict[str, Any]:
    index_path = output_dir / "votes" / "index.html"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(votes_archive.page(rows, newest), encoding="utf-8")
    return {"count": len(rows), "index_path": index_path}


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
        f"{pulse_html.week_label(week)}: {share.ratio()}"
        for week, share in coverage.incomplete_weeks(points[0]["week"], points[-1]["week"])
        if week not in compared
    ]
    if not gaps:
        return ""
    more = f" und {len(gaps) - COVERAGE_WEEKS_SHOWN} weitere" if len(gaps) > COVERAGE_WEEKS_SHOWN else ""
    text = f"Nicht jede Sitzung hat ein Dossier: {'; '.join(gaps[:COVERAGE_WEEKS_SHOWN])}{more}."
    return f'\n          <p class="week-note">{pulse_html.esc(text)}</p>'


def render_week_comparison_section(
    comparison: dict[str, Any] | None,
    weeks: dict[tuple[int, int], list[dict[str, Any]]],
    current_week: tuple[int, int] | None,
    *,
    current_stats: dict[str, Any] | None = None,
    features: Selection | None = None,
    returning: list[dict[str, Any]] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    votes_card = ""
    if current_stats is not None and current_week is not None and features is not None and "votes" in features:
        newest = weeks[current_week][-1]
        votes_card = render_votes_card(current_stats, f"protocols/{pulse_html.esc(Path(newest['page_path']).name)}")

    if not comparison:
        note = (
            "Für einen Wochenvergleich braucht es zwei Wochen mit Sitzung, die höchstens "
            f"{pulse_html.MAX_WEEK_GAP} Wochen auseinanderliegen. In den erzeugten Auswertungen "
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
            figures_where = f"in den Werten aus {pulse_html.week_label(current_week)}"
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
          {week_cut_note(weeks[current_week], f"in den Anteilen aus {pulse_html.week_label(current_week)}", "dieser Woche")}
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


# ---------------------------------------------------------------------------
# Build clock and week selection for puls.html.
#
# The homepage and puls.html describe periods using the same build clock
# ("Auswertung vom", "vor N Wochen", running vs. past week). The clock is
# injectable so tests and CI builds are reproducible: --today, else the
# SOURCE_DATE_EPOCH convention (UTC, reproducible-builds.org), else the wall
# clock at call time. --week pins the sitting week instead of "newest".
# ---------------------------------------------------------------------------


def resolve_today(value: date | datetime | None = None, *, environ: dict[str, str] | None = None) -> date:
    """The build date: an explicit value, else SOURCE_DATE_EPOCH (UTC), else today."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    env = os.environ if environ is None else environ
    epoch = env.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            return datetime.fromtimestamp(int(epoch), tz=timezone.utc).date()
        except (ValueError, OverflowError, OSError) as exc:
            raise ValueError(f"SOURCE_DATE_EPOCH must be an integer Unix timestamp, got {epoch!r}") from exc
    return date.today()


def parse_iso_date_arg(value: str) -> date:
    """argparse converter for --today (YYYY-MM-DD only; fromisoformat alone
    accepts more forms from Python 3.11 on, and the grammar must not depend
    on the interpreter)."""
    text = value.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise argparse.ArgumentTypeError(f"--today expects YYYY-MM-DD, got {value!r}")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--today expects YYYY-MM-DD, got {value!r}") from exc


def parse_iso_week_arg(value: str) -> tuple[int, int]:
    """argparse converter for --week (YYYY-WW, ISO week)."""
    match = re.fullmatch(r"(\d{4})-W?(\d{1,2})", value.strip())
    if not match:
        raise argparse.ArgumentTypeError(f"--week expects YYYY-WW (ISO week), got {value!r}")
    year, week = int(match.group(1)), int(match.group(2))
    try:
        date.fromisocalendar(year, week, 1)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--week {value!r} is not a valid ISO week") from exc
    return (year, week)


def select_pulse_week(
    entries: list[dict[str, Any]],
    week: tuple[int, int] | None = None,
) -> tuple[tuple[int, int] | None, dict[tuple[int, int], list[dict[str, Any]]]]:
    """The sitting week puls.html shows: `week` if given, else the newest dated week.

    Raises ValueError, listing the available weeks, when `week` is not in the
    archive - callers check this before any output is written.
    """
    weeks = pulse_html.group_entries_by_week(entries)
    if week is not None:
        if week not in weeks:
            available = ", ".join(f"{y}-{w:02d}" for y, w in sorted(weeks)) or "keine"
            raise ValueError(f"--week {week[0]}-{week[1]:02d} ist nicht im Archiv; vorhanden: {available}")
        return week, weeks
    return (max(weeks) if weeks else None), weeks


def unknown_week_error(week: tuple[int, int] | None, protocols: list[dict[str, Any]]) -> str | None:
    """An error message when `week` is not among the protocols' sitting weeks, else None."""
    if week is None:
        return None
    known = {
        key for key in (pulse_html.iso_week_key(protocol.get("datum")) for protocol in protocols) if key is not None
    }
    if week in known:
        return None
    available = ", ".join(f"{y}-{w:02d}" for y, w in sorted(known)) or "keine"
    return f"--week {week[0]}-{week[1]:02d} ist nicht im Archiv; vorhanden: {available}"


def reject_unknown_week(week: tuple[int, int] | None, protocols: list[dict[str, Any]], *, note: str = "") -> bool:
    """Print the --week error for main() and say whether to stop (exit 2)."""
    week_error = unknown_week_error(week, protocols)
    if not week_error:
        return False
    print(f"error: {week_error}{note}", file=sys.stderr)
    return True


# ---------------------------------------------------------------------------
# puls.html: the week radar.
#
# One sitting week, topics first, receipts on every row (design record:
# docs/designs/puls-wochenradar.md). The data layer lives in
# render_html (week_stats, week_topic_rows, topic_identity); the
# helpers below only turn those rows into markup. Every clause that depends on
# the build clock takes `today` explicitly so the page is reproducible.
# ---------------------------------------------------------------------------


def time_html(datum: Any, text: str) -> str:
    """`<time datetime>` around `text` when `datum` is an ISO date, else the bare text."""
    iso = str(datum or "")[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
        return f'<time datetime="{iso}">{pulse_html.esc(text)}</time>'
    return pulse_html.esc(text)


def entry_protocol(entry: dict[str, Any]) -> dict[str, Any]:
    """The DIP protocol record inside a built dossier entry, or {}."""
    return ((entry.get("report") or {}).get("protocol")) or {}


def sitting_label(entry: dict[str, Any]) -> str:
    """"21/84", or the page stem when the DIP record has no dokumentnummer."""
    return pulse_html.sitting_number(entry)


def dossier_href(entry: dict[str, Any]) -> str:
    return f"protocols/{Path(entry['page_path']).name}"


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
    label = pulse_html.week_label(week)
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

    age = pulse_html.week_span(week, pulse_html.iso_week_key(today.isoformat())) if today > sunday else 0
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
        parts.append(f"Sitzung {number} ({pulse_html.week_label(week)})")
    elif len(earlier_weeks) == 1:
        week_text = pulse_html.week_label(next(iter(earlier_weeks)))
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
        head = f"In Sitzung {number} ({pulse_html.week_label(week)})"
    elif len(found_in) == 1:
        head = pulse_html.cut_sittings_head(list(missing), f"aus {pulse_html.week_label(next(iter(found_in)))}")
    else:
        head = pulse_html.cut_sittings_head(list(missing), "früherer Wochen")
    sentence = (f"{head} endet die Protokolldatei vorzeitig; was danach aufgerufen wurde, ist bei DIP noch nicht "
                "vollständig erfasst und kann in den Angaben „Fortgesetzt“ fehlen.")
    return f'<p class="week-note week-cut">{pulse_html.esc(sentence)}</p>'


def render_front_page(
    entries: list[dict[str, Any]],
    database_href: str | None = None,
    features: Selection | None = None,
    *,
    today: date | datetime | None = None,
    week: tuple[int, int] | None = None,
    vorgang_cache: dict[str, Any] | None = None,
    sitzungskalender_cache: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    features = features or publication_selection()
    today = resolve_today(today)
    selected_week, weeks = select_pulse_week(entries, week)
    if not entries:
        return render_pulse_shell(features, "Es wurden noch keine Sitzungen erzeugt.")

    # Sittings without a usable date cannot be placed in a week. They are left
    # out with a warning; the page only exists when at least one dated sitting
    # remains, and the header says how many were skipped.
    undated = [entry for entry in entries if pulse_html.iso_week_key(entry_protocol(entry).get("datum")) is None]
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
    earlier = [key for key in sorted(weeks) if key < selected_week]
    comparison = None
    if earlier and pulse_html.week_span(earlier[-1], selected_week) <= pulse_html.MAX_WEEK_GAP:
        comparison = pulse_html.week_comparison(stats, pulse_html.week_stats(earlier[-1], weeks[earlier[-1]]))

    header = week_header_facts(stats, week_entries, selected_week, today, coverage, is_newest=selected_week == max(weeks))
    if header["warning"]:
        print(header["warning"], file=sys.stderr)
    if not stats["speech_count"]:
        print(
            f"warning: [puls] {pulse_html.week_label(selected_week)}: keine Reden extrahiert "
            "(leere Eingabe oder Extraktion), Abruf prüfen",
            file=sys.stderr,
        )
    formats = len(radar["formats"])
    remaining = sum(n for _document, _page, n in radar["remaining"])
    log = (
        f"[puls] {pulse_html.week_label(selected_week)}: "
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
        coverage=coverage,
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


# ---------------------------------------------------------------------------
# PAGES: bills/index.html and bills/bill-*.html - "Gesetzesvorhaben"
#
# These pages are derived data: nothing is fetched here. collect_bill_pages()
# walks the dossiers that were already built and reassembles them by legislative
# procedure (DIP "Vorgang") instead of by sitting, so one bill's documents,
# plenary appearances, speakers and roll-call votes end up on a single page.
# Public bill pages are always generated, including an honest empty state.
# ---------------------------------------------------------------------------


# Return the first of the given values that is non-empty after stripping.
def first_value(*values: Any) -> str:
    for value in values:
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


# De-duplicate strings while preserving order.
def unique_values(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip() if value is not None else ""
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


# De-duplicate dicts by a tuple of key fields while preserving order. Used to
# collapse the same document / position / vote seen across several sittings.
def unique_records(records: list[dict[str, Any]], keys: tuple[str, ...]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    result: list[dict[str, Any]] = []
    for record in records:
        key = tuple(record.get(k) for k in keys)
        if key not in seen:
            seen.add(key)
            result.append(record)
    return result


# Same-day order of a bill's timeline events, latest step highest. A Drucksache
# dated on the sitting day is filed before the debate it belongs to, the sitting's
# Plenarprotokoll only records the day, a roll-call vote happens inside its
# Beratung, and the Gesetzesbeschluss follows the final Beratung. A kind not
# listed ranks by where the event came from (BILL_EVENT_ORIGIN_RANK), so an
# unfamiliar Vorgangsposition still outranks a Drucksache of the same day.
BILL_STEP_RANK = {
    "Plenarprotokoll": 0,
    "Gesetzentwurf": 10,
    "Antrag": 10,
    "Unterrichtung": 10,
    "Stellungnahme": 12,
    "Entschließungsantrag": 14,
    "Änderungsantrag": 14,
    "Beschlussempfehlung": 16,
    "Beschlussempfehlung und Bericht": 16,
    "Bericht": 16,
    "Namentliche Abstimmung": 25,
    "Feststellung der Tagesordnung": 28,
    "Protokollerklärung/Begleiterklärung zum Vermittlungsverfahren": 29,
    "Beratung": 30,
    "Beratung und Ausschussüberweisung": 30,
    "Plenarberatung": 30,
    "1. Beratung": 30,
    "2. Beratung": 32,
    "3. Beratung": 34,
    "Zurückverweisung an die Ausschüsse": 36,
    "Zurückverweisung an die Ausschüsse in 2./3. Beratung": 36,
    "Gesetzesbeschluss": 40,
}
#: DIP words a Geschäftsordnungsantrag by its aim ("… auf Absetzung von der TO");
#: every one is dealt with before the Beratung it is about.
GESCHAEFTSORDNUNG_RANK = 28
BILL_EVENT_ORIGIN_RANK = {"document": 10, "vote": 25, "position": 30}


# File name for a bill's detail page, e.g. "bill-315678.html".
def bill_slug(bill: dict[str, Any]) -> str:
    identity = first_value(bill.get("vorgang_id"), bill.get("primary_document"), bill.get("title"), "bill")
    return "bill-" + slugify_document_number(identity)


# The Vorgänge on an agenda item that are not Gesetzgebungen, one row each with
# the Drucksachen DIP links to it. Sharing an agenda item is all they have in
# common with a Gesetzgebung there: nothing here says one accompanies another.
def _related_vorgaenge(positions: list[dict[str, Any]], linked_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for position in positions:
        vorgang_id = str(position.get("vorgang_id") or "")
        if not vorgang_id or derive.is_gesetzgebung(position):
            continue
        row = rows.setdefault(
            vorgang_id,
            {
                "vorgang_id": vorgang_id,
                "type": first_value(position.get("vorgangstyp"), "Vorgang"),
                "title": first_value(position.get("titel")),
                "documents": [],
            },
        )
        row["documents"].extend(
            {"dokumentnummer": doc.get("dokumentnummer"), "drucksachetyp": doc.get("drucksachetyp"), "url": doc.get("url")}
            for doc in linked_docs
            if str(doc.get("vorgang_id") or "") == vorgang_id
        )
    for row in rows.values():
        row["documents"] = unique_records(row["documents"], ("dokumentnummer", "url"))
    return list(rows.values())


# Re-index the built dossiers by legislative procedure.
#
# Every Gesetzgebung DIP records in one of the sittings gets a record, whether or
# not a Tagesordnungspunkt lists it.
#
# Input: the dossier entries of this build, the stored votes (read_law_votes) and
# the folder of the staged DIP lists; a caller that needs no vote lists or no
# Drucksachen leaves them out. Output: one normalised bill record per procedure,
# sorted newest activity first, ready for render_bills_index and
# render_bill_detail.
def collect_bill_pages(
    detail_entries: list[dict[str, Any]],
    mp_lookup: dict[str, str] | None = None,
    votes: votes_feature.LinkedVotes = votes_feature.LinkedVotes(),
    dip_bulk_dir: Path | None = None,
) -> list[dict[str, Any]]:
    bills: dict[str, dict[str, Any]] = {}
    speaker_counts: dict[str, dict[str, dict[str, Any]]] = {}
    seen_speeches: dict[str, set[str]] = {}
    item_votes: dict[str, set[str]] = {}
    # Vorgang id of a law -> the votes on an Entschließungsantrag to it.
    entschliessung_votes: dict[str, set[str]] = {}
    # id(event) -> where it came from, for BILL_EVENT_ORIGIN_RANK; kept out of
    # the event itself because bills.json publishes the whole record.
    event_origin: dict[int, str] = {}

    def add_event(bill: dict[str, Any], origin: str, event: dict[str, Any]) -> None:
        bill["events"].append(event)
        event_origin[id(event)] = origin

    def step_rank(event: dict[str, Any]) -> int:
        kind = str(event.get("kind") or "")
        if kind.startswith("Geschäftsordnungsantrag"):
            return GESCHAEFTSORDNUNG_RANK
        rank = BILL_STEP_RANK.get(kind)
        return rank if rank is not None else BILL_EVENT_ORIGIN_RANK[event_origin[id(event)]]

    def bill_record(key: str, vorgang_id: str, title: str, vorgangstyp: str) -> dict[str, Any]:
        return bills.setdefault(
            key,
            {
                "id": key,
                "vorgang_id": vorgang_id,
                "title": title,
                "type": vorgangstyp,
                "primary_document": "",
                "introduced_by": [],
                "latest_date": "",
                "latest_step": "",
                "protocol_refs": [],
                "documents": [],
                "positions": [],
                "related": [],
                "events": [],
                "votes": [],
                "entschliessung_votes": [],
                "other_votes": [],
            },
        )

    def add_documents(bill: dict[str, Any], docs: list[dict[str, Any]], fallback_date: str | None, fallback_title: str | None) -> None:
        bill["documents"].extend(docs)
        bill["introduced_by"].extend(origin for doc in docs for origin in (doc.get("urheber") or []))
        if not bill.get("primary_document"):
            bill["primary_document"] = first_value(*(doc.get("dokumentnummer") for doc in docs))
        for doc in docs:
            add_event(
                bill,
                "document",
                {
                    "date": first_value(doc.get("datum"), fallback_date),
                    "kind": first_value(doc.get("drucksachetyp"), "Drucksache"),
                    "title": first_value(doc.get("titel"), fallback_title),
                    "source": _document_citation(doc) if doc.get("dokumentnummer") else "",
                    "url": doc.get("url"),
                },
            )

    # Walk every dossier, every agenda item, every DIP position within it.
    for entry in detail_entries:
        report = entry["report"]
        protocol = report.get("protocol") or {}
        protocol_href = f"../protocols/{entry['page_path'].name}"
        # key -> name and pages of its positions on this sitting's Tagesordnungspunkte.
        item_steps: dict[str, list[tuple[str, tuple[int, int] | None]]] = {}
        dip_positions = {
            str(position.get("id")): position
            for position in (report.get("api_records") or {}).get("vorgangspositionen") or []
            if isinstance(position, dict)
        }
        for position in dip_positions.values():
            if position.get("vorgangstyp") == derive.ENTSCHLIESSUNGSANTRAG:
                for law in derive.entschliessungsantrag_laws(position):
                    entschliessung_votes.setdefault(law, set()).update(votes.of_vorgang.get(str(position.get("vorgang_id")), []))
        items = report.get("agenda_items") or []
        # The store's rule for which item a position was debated at (agenda_item_positions).
        for item, positions in zip(items, vote_links.item_positions(items)):
            linked_docs = (item.get("api") or {}).get("linked_drucksachen") or []
            # What else is on this agenda item next to its Gesetzgebungen:
            # Entschließungsanträge, Anträge and the like. DIP has no field for the
            # Gesetzgebung one of them belongs to when an item bundles several
            # procedures (only the title of an Entschließungsantrag names it), so
            # each Gesetzgebung page lists them as the other Vorgänge of the same
            # item, not as its own companions.
            related = _related_vorgaenge(positions, linked_docs)
            # A position is one step of a procedure (first reading, committee
            # report, ...). Collect the documents that belong to this procedure,
            # adding the position's own source document when DIP did not link it.
            for position in positions:
                vorgang_id = str(position.get("vorgang_id") or "")
                position_docs = [doc for doc in linked_docs if str(doc.get("vorgang_id") or "") == vorgang_id]
                source = position.get("source") or {}
                if source.get("dokumentnummer") and not any(
                    doc.get("dokumentnummer") == source.get("dokumentnummer") for doc in position_docs
                ):
                    position_docs.append(
                        {
                            "vorgang_id": vorgang_id,
                            "vorgangsposition_id": position.get("id"),
                            "vorgangsposition": position.get("vorgangsposition"),
                            "titel": position.get("titel"),
                            "dokumentnummer": source.get("dokumentnummer"),
                            "drucksachetyp": position.get("dokumentart") or position.get("vorgangsposition"),
                            "datum": protocol.get("datum"),
                            "url": source.get("pdf_url"),
                            "urheber": [],
                        }
                    )
                # Skip anything that is not a Gesetzgebung.
                if not derive.is_gesetzgebung(position):
                    continue

                # Identity for the bill: the DIP Vorgang id when present, else a
                # document number, else the title. Records for the same key
                # collected across several sittings are merged into one bill.
                fallback_key = first_value(
                    vorgang_id,
                    *(doc.get("dokumentnummer") for doc in position_docs),
                    position.get("titel"),
                )
                key = f"vorgang:{fallback_key}"
                bill = bill_record(
                    key,
                    vorgang_id,
                    first_value(position.get("titel"), item.get("heading"), "Unbenannter Vorgang"),
                    first_value(position.get("vorgangstyp"), "Gesetzgebung"),
                )
                bill["related"].extend(row for row in related if row["vorgang_id"] != vorgang_id)
                bill["title"] = first_value(bill.get("title"), position.get("titel"), item.get("heading"))
                bill["type"] = first_value(position.get("vorgangstyp"), bill.get("type"))
                bill["positions"].append(position)
                raw_position = dip_positions.get(str(position.get("id")), {})
                item_steps.setdefault(key, []).append((str(position.get("vorgangsposition") or ""), _page_span(raw_position)))

                # A "Plenarstelle": where in which sitting this bill was debated.
                # href points at the agenda-item anchor inside the dossier page.
                ref = {
                    "protocol_number": protocol.get("dokumentnummer"),
                    "protocol_date": protocol.get("datum"),
                    "protocol_title": protocol.get("titel"),
                    "top_id": item.get("top_id"),
                    "heading": item.get("heading"),
                    "href": f"{protocol_href}#top-{source_index(item.get('index'))}",
                    "speech_count": item.get("xml_speech_count") or 0,
                }
                bill["protocol_refs"].append(ref)
                # Timeline entries ("Verlauf" on the detail page): one per linked
                # document, plus one for the plenary debate itself.
                add_documents(bill, position_docs, protocol.get("datum"), position.get("titel"))
                add_event(
                    bill,
                    "position",
                    {
                        "date": protocol.get("datum"),
                        "kind": first_value(position.get("vorgangsposition"), "Plenarberatung"),
                        "title": first_value(position.get("titel"), item.get("heading")),
                        "source": f"BT-PlPr. {protocol.get('dokumentnummer')} · {item.get('top_id')}",
                        "url": ref["href"],
                        "details": position_details(raw_position),
                    }
                )

                # The item's roll-call votes; which of them are on this bill is
                # decided below, from the store's vote_proceedings.
                item_votes.setdefault(key, set()).update(
                    votes.of_item.get((str(protocol.get("id")), source_index(item.get("index"))), [])
                )

                # Tally who spoke about this bill and how much, keyed by the
                # person the store bound the speech to, else by name+party (two
                # namesakes of one party would otherwise share one row and one
                # link). External ids are kept so the detail page can link
                # the speaker to their Abgeordnete profile.
                speaker_bucket = speaker_counts.setdefault(key, {})
                for sequence, speech in enumerate(item.get("xml_speakers") or [], start=1):
                    # The carried source position (rule 8); a hand-built report may lack it.
                    # The reviewed speaker, as on the protocol page: a shared
                    # Redner-ID's occurrences are tallied under their own person.
                    rede_id = speech_rede_id(protocol.get("id"), source_index(item.get("index")), speech.get("sequence") or sequence, speech.get("rede_id"))
                    speech_href = f"{protocol_href}#{pulse_html.speech_anchor(item, speech, sequence - 1)}"
                    # Several DIP positions can repeat the same bill's agenda item.
                    seen = seen_speeches.setdefault(key, set())
                    if speech_href in seen:
                        continue
                    seen.add(speech_href)
                    speaker = registry.corrected_speaker(speech.get("speaker") or {}, protocol.get("id"), rede_id)
                    name = derive.speaker_display_name(speaker)
                    party = pulse_html.speaker_party(speaker, protocol)
                    occurrence_id = speech_occurrence_id(protocol.get("id"), rede_id)
                    person_id = (mp_lookup or {}).get(occurrence_id)
                    speaker_key = f"person:{person_id}" if person_id else f"{name}|{party}"
                    entry_count = speaker_bucket.setdefault(
                        speaker_key,
                        {"name": name, "party": party, "speech_count": 0, "char_count": 0, "speeches": []},
                    )
                    entry_count["occurrence_id"] = occurrence_id
                    entry_count["speech_count"] += 1
                    entry_count["speeches"].append({
                        "href": speech_href,
                        "protocol_number": protocol.get("dokumentnummer"),
                        "protocol_date": protocol.get("datum"),
                        "source_page": speech.get("source_page"),
                    })
                    entry_count["char_count"] += int(speech.get("char_count") or 0)
                    # Keep the speaker's external ids so the bill page can link to
                    # their Abgeordnete profile.
                    profile = speaker.get("abgeordnetenwatch") or {}
                    if profile.get("id") and not entry_count.get("aw_id"):
                        entry_count["aw_id"] = profile.get("id")
                        entry_count["aw_match"] = profile.get("match")
                    if speaker.get("xml_redner_id") and not entry_count.get("xml_redner_id"):
                        entry_count["xml_redner_id"] = speaker.get("xml_redner_id")

        # The readings DIP records in this sitting that no Tagesordnungspunkt lists.
        # Which Reden belong to one is not known, so none is counted. A Nachtrag
        # carries the name of the step it adds to and follows it.
        unassigned: dict[str, list[dict[str, Any]]] = {}
        for position in dip.law_positions_without_item(report):
            unassigned.setdefault(f"vorgang:{position['vorgang_id']}", []).append(position)
        for key, positions in unassigned.items():
            positions.sort(key=lambda position: bool(position.get("nachtrag")))
            bill = bill_record(key, str(positions[0]["vorgang_id"]), first_value(positions[0].get("titel"), "Unbenannter Vorgang"), "Gesetzgebung")
            for position in positions:
                bill["positions"].append(dip.compact_position(position))
                pages = _printed_pages([position])
                add_event(
                    bill,
                    "position",
                    {
                        "date": protocol.get("datum"),
                        "kind": first_value(position.get("vorgangsposition"), "Plenarberatung"),
                        "title": first_value(position.get("titel")),
                        "source": f"BT-PlPr. {protocol.get('dokumentnummer')}{f', {pages}' if pages else ''}",
                        "url": (position.get("fundstelle") or {}).get("pdf_url"),
                        "details": position_details(position),
                    },
                )
            readings = [position for position in positions if _is_separate_reading(position, item_steps.get(key, []))]
            if readings:
                bill["protocol_refs"].append({
                    "protocol_number": protocol.get("dokumentnummer"),
                    "protocol_date": protocol.get("datum"),
                    "protocol_title": protocol.get("titel"),
                    "top_id": None,
                    "heading": None,
                    "href": protocol_href,
                    "speech_count": None,
                    "without_item": True,
                    "steps": unique_values([position.get("vorgangsposition") for position in readings]),
                    "pages": _printed_pages(readings),
                })

    # A law on no Tagesordnungspunkt has no linked Drucksachen; the staged DIP
    # lists hold them by Vorgang.
    undocumented = {bill["vorgang_id"]: bill for bill in bills.values() if bill["vorgang_id"] and not bill["documents"]}
    if undocumented and dip_bulk_dir is not None:
        for vorgang_id, docs in dip_cache.bulk_vorgang_drucksachen(dip_bulk_dir, undocumented).items():
            add_documents(undocumented[vorgang_id], docs, None, undocumented[vorgang_id]["title"])
        unnamed = sum(not bill["documents"] for bill in undocumented.values())
        if unnamed:
            print(f"warning: [bills] {unnamed} Gesetzesvorhaben have no Drucksachen, because the lists in {dip_bulk_dir} do not name them. "
                  "Fix: run scripts/prefetch_dip_bulk.py --drucksachen for their Wahlperiode, or accept the empty lists", file=sys.stderr)

    # Second pass: de-duplicate the accumulated lists, sort the timeline, and
    # derive the "latest step / latest date" shown on the index cards.
    for key, bill in bills.items():
        bill["documents"] = unique_records(bill["documents"], ("vorgang_id", "dokumentnummer", "url"))
        bill["positions"] = unique_records(bill["positions"], ("id", "vorgang_id", "vorgangsposition"))
        bill["related"] = unique_records(bill["related"], ("vorgang_id",))
        bill["protocol_refs"] = unique_records(bill["protocol_refs"], ("protocol_number", "top_id", "heading"))
        # No Tagesordnungspunkt of a stored sitting lists it: its Reden are unknown, not none.
        bill["without_item"] = all(ref.get("without_item") for ref in bill["protocol_refs"])
        # A vote is on this bill when the store links it to its Vorgang, wherever
        # it was called; the votes on an Entschließungsantrag to it and the other
        # votes of its agenda items are listed apart.
        own = set(votes.of_vorgang.get(bill["vorgang_id"], []))
        beside = entschliessung_votes.get(bill["vorgang_id"], set()) - own
        bill["votes"] = law_vote_rows(votes, own)
        bill["entschliessung_votes"] = law_vote_rows(votes, beside)
        bill["other_votes"] = law_vote_rows(votes, item_votes.get(key, set()) - own - beside)
        for vote in bill["votes"]:
            add_event(
                bill,
                "vote",
                {
                    "date": vote["date"],
                    "kind": "Namentliche Abstimmung",
                    "title": vote["title"],
                    "source": f"BT-PlPr. {vote['protocol_number']}" if vote["protocol_number"] else "",
                    "url": vote["href"],
                    "vote_id": vote["id"],
                },
            )
        bill["introduced_by"] = unique_values(bill["introduced_by"])
        bill["slug"] = bill_slug(bill)
        bill["speakers"] = sorted(
            speaker_counts.get(key, {}).values(),
            key=lambda speaker: (int(speaker.get("speech_count") or 0), int(speaker.get("char_count") or 0)),
            reverse=True,
        )
        for speaker in bill["speakers"]:
            speaker["speeches"].sort(key=lambda ref: str(ref.get("protocol_date") or ""), reverse=True)
        # Two votes of one day can share a title (an Änderungsantrag, the law), and
        # the Einzelpläne of a Haushaltsgesetz are steps of one name on one TOP.
        bill["events"] = unique_records(bill["events"], ("date", "kind", "title", "source", "vote_id", "details"))
        # On a date tie the procedurally later step leads (BILL_STEP_RANK); the
        # stable sort keeps insertion order among equal ranks.
        bill["events"].sort(key=lambda event: (str(event.get("date") or ""), step_rank(event)), reverse=True)
        latest = bill["events"][0] if bill["events"] else {}
        bill["latest_date"] = first_value(latest.get("date"), *(ref.get("protocol_date") for ref in bill["protocol_refs"]))
        bill["latest_step"] = first_value(latest.get("kind"), "Erfasst")

    # Published order: newest first, then title A-Z, then id. The overview
    # script's default sort breaks date ties by this rank (data-rank), so the
    # list does not reshuffle when the script runs.
    by_title = sorted(bills.values(), key=lambda bill: (_title_sort_key(bill.get("title")), str(bill.get("id") or "")))
    return sorted(by_title, key=lambda bill: str(bill.get("latest_date") or ""), reverse=True)


def _page_span(position: Mapping[str, Any]) -> tuple[int, int] | None:
    """First and last page of a raw Vorgangsposition, None when DIP gives none."""
    source = position.get("fundstelle") or {}
    try:
        return int(source["anfangsseite"]), int(source["endseite"])
    except (KeyError, TypeError, ValueError):
        return None


def _printed_pages(positions: list[dict[str, Any]]) -> str:
    """"S. 27594A–27602D" for raw positions of one sitting, overlapping page ranges
    joined, the others listed; "" when DIP gives no page."""
    ranges: list[list[tuple[int, str]]] = []
    for position in sorted((p for p in positions if _page_span(p)), key=lambda p: (_page_span(p), str(p["fundstelle"].get("anfangsquadrant") or ""))):
        source = position["fundstelle"]
        start, end = _page_span(position)
        first, last = (start, str(source.get("anfangsquadrant") or "")), (end, str(source.get("endquadrant") or ""))
        if ranges and first[0] <= ranges[-1][1][0]:
            ranges[-1][1] = max(ranges[-1][1], last)
        else:
            ranges.append([first, last])
    labels = [f"{first[0]}{first[1]}" + (f"–{last[0]}{last[1]}" if last != first else "") for first, last in ranges]
    return f"S. {', '.join(labels)}" if labels else ""


def _is_separate_reading(position: Mapping[str, Any], item_steps: list[tuple[str, tuple[int, int] | None]]) -> bool:
    """Whether a raw position no Tagesordnungspunkt lists is a Beratung of its own:
    not a referral, a Geschäftsordnungsantrag or a Nachtrag, and not a step printed
    where this law already stands on a Tagesordnungspunkt of the sitting
    (``item_steps``: name and pages of its positions there). A 3. Beratung follows
    the 2. under the same item: DIP puts it on that item's last page, or pages later
    where a roll call was counted first. Only a Haushaltsgesetz, whose 2. Beratung
    goes by Einzelplan, has an item of its own for the 3."""
    step = str(position.get("vorgangsposition") or "")
    if position.get("nachtrag") or not re.match(r"\d\.|Beratung", step):
        return False
    names = [name for name, _span in item_steps]
    if step.startswith("3.") and any(name.startswith("2.") for name in names) and not any("Einzelpl" in name for name in names):
        return False
    pages = _page_span(position)
    return pages is None or not any(span and span[0] <= pages[0] <= span[1] for _name, span in item_steps)


def _is_record(value: Any) -> bool:
    return isinstance(value, dict)


def position_details(position: Mapping[str, Any]) -> tuple[str, ...]:
    """What DIP records about one step of a Vorgang besides its name and page, one
    line each: every decision, the committees of an Überweisung, and DIP's note.
    ``position`` is the raw Vorgangsposition; the store keeps none of the three."""
    lines = [f"In DIP als {label} geführt" for field, label in (("nachtrag", "Nachtrag"), ("fortsetzung", "Fortsetzung")) if position.get(field)]
    for decision in filter(_is_record, position.get("beschlussfassung") or []):
        # DIP puts some notes in brackets of its own: "(zu Artikel 125c GG)".
        note = str(decision.get("abstimm_ergebnis_bemerkung") or "").strip()
        note = re.sub(r"^\(([^()]*)\)$", r"\1", note)
        text = ", ".join(str(part) for part in (decision.get("beschlusstenor"), decision.get("abstimmungsart"), decision.get("mehrheit"), note) if part)
        if decision.get("dokumentnummer"):
            text += f" ({decision['dokumentnummer']})"
        if decision.get("seite"):
            text += f", S. {decision['seite']}"
        lines.append(f"Beschluss laut DIP: {text}")
    committees = []
    for referral in filter(_is_record, position.get("ueberweisung") or []):
        marks = ", ".join(part for part in ("federführend" if referral.get("federfuehrung") else "", str(referral.get("ueberweisungsart") or "")) if part)
        committees.append(f"{referral.get('ausschuss') or 'Ausschuss nicht erfasst'}{f' ({marks})' if marks else ''}")
    if committees:
        lines.append(f"Ausschüsse laut DIP: {'; '.join(committees)}")
    note = " ".join(str(position.get("abstract") or "").split())
    if note:
        lines.append(f"Vermerk in DIP: {note}")
    return tuple(lines)


def law_vote_rows(votes: votes_feature.LinkedVotes, vote_ids: Iterable[str]) -> list[dict[str, Any]]:
    """The stored votes ``vote_ids`` with the link to their panel, newest first."""
    rows = [{**votes.votes[vote_id], "href": vote_panel_href(votes.votes[vote_id], votes.votes[vote_id]["protocol_number"])}
            for vote_id in vote_ids]
    return sorted(rows, key=lambda vote: (vote["date"] or "", _vote_id_sort_key(vote["id"])), reverse=True)


def _title_sort_key(title: Any) -> list[Any]:
    """Approximates Intl.Collator('de', {sensitivity: 'base', numeric: true})."""
    text = "".join(ch for ch in unicodedata.normalize("NFD", str(title or "")) if not unicodedata.combining(ch)).casefold()
    # Digit runs compare by length then digits: numeric order without int(), which
    # refuses very long runs.
    return [(0, len(part.lstrip("0")), part.lstrip("0")) if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", text) if part]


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


# Base sheet shared by the bill, Abgeordnete and vote pages (abgeordnete_styles
# and the vote archive extend it). Bill-only rules belong in bill_page_styles().
def bill_styles() -> str:
    return """
    :root {
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --blue:#174ea6;
      --green:#0f766e;
      --amber:#9a5a00;
    }
    * { box-sizing:border-box; }
    body {
      margin:0;
      font-family:Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color:var(--ink);
      background:var(--paper);
      letter-spacing:0;
    }
    a { color:var(--blue); text-decoration:none; }
    a:hover { text-decoration:underline; }
    .shell { max-width:1280px; margin:0 auto; padding:26px 22px; }
    """ + pulse_html.global_header_styles() + """
    .page-header {
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:22px;
      align-items:end;
      padding-bottom:20px;
      border-bottom:1px solid var(--line);
    }
    .local-nav { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:10px; }
    .local-nav a, .source-link {
      display:inline-flex;
      align-items:center;
      min-height:30px;
      padding:4px 9px;
      border:1px solid var(--line);
      border-radius:6px;
      background:#fff;
      font-size:13px;
      font-weight:650;
    }
    h1 { margin:0; font-size:34px; line-height:1.1; }
    h2 { margin:0; font-size:21px; line-height:1.25; }
    h3 { margin:0; font-size:14px; line-height:1.25; }
    p { margin:7px 0 0; color:var(--muted); line-height:1.45; }
    .eyebrow, .metric span, .field span {
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }
    .follow-summary {
      display:grid;
      gap:3px;
      min-width:190px;
      padding:12px 14px;
      border:1px solid var(--line);
      border-radius:8px;
      background:#fff;
    }
    .follow-summary strong { font-size:24px; }
    .summary-grid {
      display:grid;
      grid-template-columns:repeat(4, minmax(0,1fr));
      gap:10px;
      margin-top:16px;
    }
    .metric, .field {
      border:1px solid var(--line);
      border-radius:8px;
      background:#fff;
      padding:11px 12px;
    }
    .metric strong, .field strong { display:block; margin-top:4px; font-size:21px; overflow-wrap:anywhere; }
    .content-grid, .speaker-list, .doc-list {
      display:grid;
      gap:12px;
      margin-top:18px;
    }
    .panel {
      border:1px solid var(--line);
      border-radius:8px;
      background:var(--panel);
      padding:16px;
    }
    .bill-meta {
      display:flex;
      flex-wrap:wrap;
      gap:8px;
      margin-top:10px;
    }
    .badge {
      display:inline-flex;
      align-items:center;
      min-height:24px;
      padding:3px 8px;
      border:1px solid var(--line);
      border-radius:999px;
      background:#fbfcfd;
      color:#333a45;
      font-size:12px;
      white-space:nowrap;
    }
    .actions { display:flex; flex-wrap:wrap; gap:8px; justify-content:flex-end; }
    .open-button {
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:34px;
      padding:5px 12px;
      border:1px solid #bdd0ea;
      border-radius:6px;
      background:#eef5ff;
      color:var(--blue);
      font:inherit;
      font-size:13px;
      font-weight:750;
      cursor:pointer;
    }
    .content-grid {
      grid-template-columns:minmax(0,1fr) 360px;
      align-items:start;
    }
    .field-grid {
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:10px;
      margin-top:14px;
    }
    .speaker-row, .doc-row {
      display:grid;
      grid-template-columns:120px minmax(0,1fr) minmax(120px,.45fr);
      gap:10px;
      padding-bottom:10px;
      border-bottom:1px solid #eef1f5;
      font-size:13px;
    }
    .speaker-row:last-child, .doc-row:last-child { border-bottom:0; padding-bottom:0; }
    .speaker-row em, .doc-row em {
      color:var(--muted);
      font-style:normal;
      overflow-wrap:anywhere;
    }
    footer { padding-top:24px; color:var(--muted); font-size:12px; }
    @media (max-width: 900px) {
      .page-header, .content-grid { grid-template-columns:1fr; }
      .actions { justify-content:flex-start; }
      .summary-grid, .field-grid { grid-template-columns:1fr 1fr; }
      .speaker-row, .doc-row { grid-template-columns:1fr; gap:4px; }
    }
    @media (max-width: 640px) {
      .shell { padding:18px 14px; }
      h1 { font-size:28px; }
      .summary-grid, .field-grid { grid-template-columns:1fr; }
    }
"""



def bill_page_styles() -> str:
    """Bill-only refinements; the shared MP/vote base sheet stays independent."""
    return bill_styles() + """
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
        counts = " · ".join((
            # A law always has a Drucksache: with none stored, the count is unknown, not 0.
            *((pulse_html.format_count(len(bill["documents"]), "Dokument", "Dokumente"),) if bill.get("documents") else ()),
            pulse_html.format_count(len(bill.get("protocol_refs") or []), "Beratung im Plenum", "Beratungen im Plenum"),
            pulse_html.format_count(len(bill.get("votes") or []), "namentliche Abstimmung", "namentliche Abstimmungen"),
            *((pulse_html.format_count(len(bill["entschliessung_votes"]), "Abstimmung über einen Entschließungsantrag dazu",
                                       "Abstimmungen über Entschließungsanträge dazu"),) if bill.get("entschliessung_votes") else ()),
            *(("kein Tagesordnungspunkt zugeordnet",) if bill.get("without_item") else ()),
        ))
        rows.append(f"""
        <article class="bill-result" data-bill-row data-rank="{index}" data-id="{pulse_html.esc(bill['id'])}"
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
          <p class="bill-coverage">Die Liste zeigt Vorhaben aus den hier ausgewerteten Sitzungen, nicht alle Gesetzesvorhaben.</p>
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


def _is_bundesrat_document(doc: dict[str, Any]) -> bool:
    return pulse_html.document_chamber(doc) == "BR"


def _document_citation(doc: dict[str, Any]) -> str:
    number = str(doc.get("dokumentnummer") or "").strip()
    kind = str(doc.get("drucksachetyp") or doc.get("dokumentart") or "")
    protocol = "plenarprotokoll" in kind.lower() or bool(re.match(r"PlPr\.?\s", number, re.I))
    if protocol:
        number = re.sub(r"^PlPr\.?\s+", "", number, flags=re.I)
    chamber = pulse_html.document_chamber(doc)
    if chamber:
        return f"{chamber}-{'PlPr.' if protocol else 'Drs.'} {number}"
    return f"{'Plenarprotokoll' if protocol else 'Drucksache'} {number} (Kammer nicht erfasst)"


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
    periods = {wahlperiode_of({"dokumentnummer": ref.get("protocol_number")}) for ref in bill.get("protocol_refs") or []}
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
            details = "".join(f'<p class="bill-step-fact">{pulse_html.esc(line)}</p>' for line in event.get("details") or ())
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
        numbers = ", ".join(str(doc.get("dokumentnummer")) for doc in row.get("documents") or [] if doc.get("dokumentnummer"))
        related.append(f'<li><strong>{pulse_html.esc(row.get("title") or "Ohne Titel")}</strong><p>{pulse_html.esc(row.get("type") or "")}{" · " + pulse_html.esc(numbers) if numbers else ""}</p></li>')
    related_html = (
        '<h3>Weitere Vorgänge zu diesem Tagesordnungspunkt</h3>'
        '<p>Diese Vorgänge wurden am selben Tagesordnungspunkt beraten. Sie sind nicht automatisch Änderungen dieses Vorhabens.</p>'
        f'<ul class="bill-related">{"".join(related)}</ul>'
    ) if related else ""

    speakers = []
    for speaker in bill.get("speakers") or []:
        href = pulse_html.mp_page_href(
            {"abgeordnetenwatch": {"id": speaker.get("aw_id"), "match": speaker.get("aw_match")},
             "occurrence_id": speaker.get("occurrence_id"), "xml_redner_id": speaker.get("xml_redner_id")},
            mp_lookup, "../abgeordnete/",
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
            page = pulse_html.source_page_text(ref.get("source_page"))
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
    source_link = f' · <a href="{pulse_html.esc(_bill_event_href(latest["url"]))}">Quelle öffnen</a>' if latest.get("url") else ""
    authors = pulse_html.esc(", ".join(bill.get("introduced_by") or []) or "nicht erfasst")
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
          <p>{debates_intro}</p>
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
          <p>Urheber der verknüpften Dokumente: {authors}.</p>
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


# ---------------------------------------------------------------------------
# PAGES: abgeordnete/index.html and abgeordnete/<id>.html - "Abgeordnete"
#
# The MP area is assembled in three steps:
#   1. ingest_mdb_roster()    - pull the full MdB roster from DIP /person into
#                               the staged store (inside the rebuild, followed by
#                               person_registry.reconcile), so the list is complete
#                               rather than limited to people seen in sittings
#   2. collect_abgeordnete()  - read the store back and pool the records of each
#                               person (mps.person_id) into one profile
#   3. render/write functions - emit the roster page and one profile per person
#
# MP pages are public; only full-roster acquisition is operator-controlled.
# ---------------------------------------------------------------------------


def land_office_wahlperioden(person: Mapping[str, Any]) -> set[int]:
    """Wahlperioden in which DIP records the person only in a Land-government
    office: a ``person_roles`` entry with a ``bundesland`` and no Fraktion, and no
    Fraktion role in the same Wahlperiode. DIP lists a person under every
    Wahlperiode of any office while ``funktion`` names only the latest one, so
    Olaf Scholz (Erster Bürgermeister in Hamburg in WP 18/19) is listed for WP 18
    with ``funktion`` MdB. A Land office excludes a Bundestag seat; a federal
    minister's role has no ``bundesland`` and is left alone.

    ``wahlperiode_nummer`` counts only as a list of ints (DIP's shape). A role
    holding anything else (a bare number, a string, a bool) is unreadable, so
    nothing is cut: a misread Fraktion role could drop a real MdB period."""
    land: set[int] = set()
    fraktion: set[int] = set()
    for role in person.get("person_roles") or []:
        if not isinstance(role, Mapping):
            continue
        raw = role.get("wahlperiode_nummer")
        if raw is None:
            raw = []
        if not isinstance(raw, list) or any(type(n) is not int for n in raw):
            return set()
        numbers = set(raw)
        if role.get("fraktion"):
            fraktion |= numbers
        elif role.get("bundesland"):
            land |= numbers
    return land - fraktion


def ingest_mdb_roster(
    client: dip.ApiClient,
    store: Any,
    *,
    wahlperioden: Sequence[int],
    profile_resolver: Any | None = None,
) -> dict[str, int]:
    """Fetch the MdBs of each legislative period in ``wahlperioden`` from DIP
    /person and upsert one is_mdb=1 row per person, optionally enriched with
    abgeordnetenwatch biographical data. It gives each MdB a biography and a
    page; who sits today is read from the roll calls (_current_members).

    A person listed in several periods is one row whose ``wahlperiode`` is the
    JSON list of them, so a WP 18 leaver keeps a roster row and a page.
    ``is_mdb`` stays the roster-source flag (biography authority, ever_mdb); it
    does not mean "member now"."""
    stats = {"fetched": 0, "mdb": 0, "enriched": 0, "skipped_no_id": 0, "superseded": 0}
    if store is None:
        return stats
    members: dict[str, dict[str, Any]] = {}
    for wahlperiode in sorted(set(wahlperioden)):
        persons = client.list_all("/person", {"f.wahlperiode": wahlperiode})
        stats["fetched"] += len(persons)
        for person in persons:
            compact = dip.compact_person(person)
            funktion = compact.get("funktion") or []
            if not derive.is_mdb_funktion(funktion):
                continue
            if wahlperiode in land_office_wahlperioden(person):
                continue
            if not canonical_dip_person_id(compact.get("id")):
                # A DIP person is identified by its id alone; without one, every
                # such row would share one name-party:Unbekannt record.
                stats["skipped_no_id"] += 1
                continue
            member = members.setdefault(str(compact["id"]), {"wahlperioden": set()})
            member["wahlperioden"].add(wahlperiode)
            # Periods run oldest first, so the newest period's record names the
            # person and their Fraktion.
            member["compact"] = compact
    successors = registry.dip_successors()
    listed = {canonical_dip_person_id(key) for key in members}
    for superseded in sorted(listed & successors.keys()):
        if successors[superseded] not in listed:
            # The reviewed entry names a record the roster no longer lists beside
            # the old one: the entry needs a new review (scripts/person_corrections.json).
            print(f"warning: [roster] DIP person {superseded} is listed but its successor "
                  f"{successors[superseded]} (dip_successors) is not", file=sys.stderr)
    now = pulse_store.utc_now()
    pulse_store.initialize(store)
    with store:
        for member in members.values():
            compact = member["compact"]
            funktion = compact.get("funktion") or []
            # A re-issued record is persisted as matching evidence, not as an MdB
            # of its own (upsert_mp; dip_successors).
            stats["superseded" if canonical_dip_person_id(compact["id"]) in successors else "mdb"] += 1
            fraktion_list = compact.get("fraktion") or []
            fraktion = fraktion_list[0] if fraktion_list else None
            party_name = derive.zusammenschluss(fraktion)
            party_id = pulse_store.upsert_party(store, party_name, now)
            display_name = (
                pulse_store.clean(compact.get("titel"))
                or pulse_store.clean(f"{compact.get('vorname') or ''} {compact.get('nachname') or ''}")
                or "Unbekannt"
            )

            profile_url = aw_id = aw_match = birth_year = gender = profession = wahlkreis = bundesland = None
            if profile_resolver is not None:
                profile = profile_resolver.resolve(
                    first_name=compact.get("vorname"),
                    last_name=compact.get("nachname"),
                    fraktion=fraktion,
                )
                if profile:
                    profile_url = profile.get("url")
                    aw_id = profile.get("id")
                    aw_match = profile.get("match")
                    birth_year = profile.get("year_of_birth")
                    gender = profile.get("sex")
                    profession = profile.get("profession")
                    bio = profile_resolver.fetch_bio(profile.get("id"))
                    if bio:
                        wahlkreis = bio.get("wahlkreis")
                        bundesland = bio.get("bundesland")
                    stats["enriched"] += 1

            pulse_store.upsert_mp(
                store,
                now=now,
                display_name=display_name,
                party_id=party_id,
                identity_key=pulse_store.mp_identity(
                    aw_politician_id=aw_id, aw_match=aw_match, dip_person_id=compact.get("id")
                ),
                dip_person_id=compact.get("id"),
                occurrence_id=roster_occurrence_id(compact.get("id")),
                title=compact.get("titel"),
                function=funktion,
                wahlperiode=json.dumps(sorted(member["wahlperioden"])),
                profile_url=profile_url,
                birth_year=birth_year,
                gender=gender,
                profession=profession,
                wahlkreis=wahlkreis,
                bundesland=bundesland,
                aw_politician_id=aw_id,
                aw_match=aw_match,
                person_roles_json=pulse_store.dumps(funktion) if funktion else None,
                is_mdb=True,
            )
    if stats["skipped_no_id"]:
        print(f"warning: [roster] {stats['skipped_no_id']} DIP persons with an MdB function have no id and were skipped", file=sys.stderr)
    return stats


# --- Identity consolidation -------------------------------------------------
#
# The same person can arrive from three directions with different keys: the DIP
# roster (dip_person_id), a protocol speaker (xml_redner_id) and an
# abgeordnetenwatch profile (aw_politician_id). The store holds them as separate
# mps rows; person_registry.reconcile decides which rows are the same human being
# and writes the result to mps.person_id.


def _parse_listish(value: Any) -> list[Any]:
    """Parse the list-shaped TEXT columns (function/wahlperiode/person_roles),
    which may be stored as JSON or as a Python list repr (e.g. "['MdB']")."""
    if not value:
        return []
    text = str(value).strip()
    for candidate in (text, text.replace("'", '"')):
        try:
            parsed = json.loads(candidate)
            return parsed if isinstance(parsed, list) else [parsed]
        except (json.JSONDecodeError, ValueError):
            continue
    return [text]


def has_abgeordnete_page(mp: dict[str, Any]) -> bool:
    """A current or former MdB and a person the registry gives a page (both in
    ``has_page``), or anyone who spoke or contributed in a sitting (so cross-links
    from protocol and bill speaker lists never dangle, even for ministers)."""
    return bool(
        mp.get("is_mdb")
        or mp.get("has_page")
        or (mp.get("speech_count") or 0) > 0
        or (mp.get("contribution_count") or 0) > 0
    )


def alias_superseded_dip_keys(lookup: dict[str, str]) -> None:
    """Let a speaker link that still carries a re-issued DIP id reach the
    successor's page: every key ``mp_keys`` gives the successor (``dip:<id>``,
    and ``dip:<id>:<partition>`` for a record in a reviewed partition) gets the
    same key under the old id (mp_keys reads the old id as the successor's)."""
    for superseded, successor in registry.dip_successors().items():
        plain, partitioned = f"dip:{successor}", f"dip:{successor}:"
        for key in [key for key in lookup if key == plain or key.startswith(partitioned)]:
            lookup[f"dip:{superseded}{key[len(plain):]}"] = lookup[key]


#: How many unmatched MdB ids or roll-call names the build log names. A full build
#: leaves 10 ids and 3 names; a build of a few sittings leaves most of the Bundestag's ids.
UNMATCHED_MANDATES_LISTED = 40


def _named(names: list[str]) -> str:
    """The first ``UNMATCHED_MANDATES_LISTED`` names, and how many more there are."""
    more = len(names) - UNMATCHED_MANDATES_LISTED
    return ", ".join(names[:UNMATCHED_MANDATES_LISTED]) + (f" and {more} more" if more > 0 else "")


def log_unmatched_voters(totals: Mapping[str, Any]) -> None:
    """Name the roll-call names that fit no single MdB of the MdB-Stammdaten
    (``person_registry.match_rows``, pass 4): an MdB who entered after the Stand, a
    namesake, or a surname changed since the first day of a ``mdb_zugehoerigkeiten``
    row, which keeps that day's name. Without a file there are none."""
    names = totals["voters_unmatched"]
    if names:
        print(f"roll-call names: {len(names)} fit no single MdB of the MdB-Stammdaten: {_named(names)}", file=sys.stderr)


def log_contradicted_dip_persons(totals: Mapping[str, Any]) -> None:
    """Name the speakers that DIP's activities give two DIP persons or another one
    than their own DIP record, or whose DIP person they also give to another speaker
    (``person_registry.match_rows``, pass 5). That pass joins them with nobody until a
    reviewed entry says who is who; what the other passes joined stays."""
    names = totals["dip_contradicted"]
    if names:
        print(f"DIP persons: {len(names)} speaker{'s' if len(names) > 1 else ''} not joined through DIP's activities, which contradict each other or the speaker's own DIP record "
              f"(review: dip_successors or same_person): {_named(names)}", file=sys.stderr)


def _collect_mandates(
    conn: sqlite3.Connection, rows: list[dict[str, Any]], person_of: Mapping[str, str],
) -> tuple[dict[str, list[dict[str, Any]]], str | None]:
    """Each person's Mandate from the MdB-Stammdaten (``mdb_zugehoerigkeiten``),
    newest first, and the Stand of the file; None without a loaded file. ``rows``
    are the current ``mps`` records (``registry.mandate_owners`` decides who an
    MdB id is).

    The store holds Zugehörigkeiten only. A Mandat is the unbroken run of them
    under one MdB id and Wahlperiode, oldest first. Ends are exclusive, as stored."""
    stand = conn.execute("SELECT stand FROM mdb_stammdaten_stand").fetchone()
    names: dict[str, list[str]] = {}
    mandates: dict[str, list[dict[str, Any]]] = {}
    for mdb_id, name, wahlperiode, party, valid_from, valid_until in conn.execute(
        "SELECT z.mdb_id, z.name, z.wahlperiode, p.name, z.valid_from, z.valid_until "
        "FROM mdb_zugehoerigkeiten z JOIN parties p ON p.id = z.party_id "
        "ORDER BY z.mdb_id, z.wahlperiode, z.valid_from"
    ):
        names.setdefault(mdb_id, []).append(name)
        held = mandates.setdefault(mdb_id, [])
        if not held or (held[-1]["wahlperiode"], held[-1]["valid_until"]) != (wahlperiode, valid_from):
            held.append({"mdb_id": mdb_id, "wahlperiode": wahlperiode, "valid_from": valid_from, "valid_until": None,
                         "zugehoerigkeiten": []})
        held[-1]["valid_until"] = valid_until
        held[-1]["zugehoerigkeiten"].append({"party": party, "valid_from": valid_from, "valid_until": valid_until})
    owners = registry.mandate_owners(rows, person_of, names)
    if names:
        unmatched = [f"{mdb_id} {spellings[-1]}" for mdb_id, spellings in names.items() if mdb_id not in owners]
        print(f"mandates: {len(owners)} of {len(names)} MdB ids matched to a person"
              + (f"; {len(unmatched)} unmatched: {_named(unmatched)}" if unmatched else ""), file=sys.stderr)
    by_person: dict[str, list[dict[str, Any]]] = {}
    for mdb_id, person_id in owners.items():
        by_person.setdefault(person_id, []).extend(mandates[mdb_id])
    for held in by_person.values():
        held.sort(key=lambda mandate: (mandate["wahlperiode"], mandate["valid_from"]), reverse=True)
    return by_person, stand[0] if stand else None


def _roll_call_members(conn: sqlite3.Connection, wahlperiode: int, person_of: Mapping[str, str]) -> tuple[set[str], str | None]:
    """The persons on the newest namentliche Abstimmung of ``wahlperiode``, and its
    day; nobody and None before the first one. Its list names every MdB of that day,
    those who cast no vote too. A list that is shorter than the totals the page
    states is passed over: it would make the missing MdBs former ones."""
    for vote_id, day, number, stated in conn.execute(
        "SELECT v.id, v.date, p.document_number, v.yes_count + v.no_count + v.abstain_count + v.absent_count "
        "FROM votes v JOIN protocols p ON p.id = v.protocol_id "
        "WHERE v.date IS NOT NULL ORDER BY v.date DESC, LENGTH(v.id) DESC, v.id DESC"
    ):
        if _protocol_wahlperiode(number) != str(wahlperiode):
            continue
        listed = [person_of[row[0]] for row in conn.execute("SELECT mp_id FROM vote_members WHERE vote_id = ?", (vote_id,))]
        if listed and len(listed) == stated:
            return set(listed), day
    return set(), None


def _current_members(
    conn: sqlite3.Connection, person_of: Mapping[str, str], mandates: Mapping[str, list[dict[str, Any]]],
    stand: str | None, roster: Mapping[str, set[int]],
) -> tuple[set[str], dict[str, Any] | None]:
    """Who sits in the Bundestag today, and what says so: the one definition of a
    current MdB. It is the list of the newest namentliche Abstimmung of the newest
    Wahlperiode. Before the first one: the open Mandate of the MdB-Stammdaten, and
    whom DIP lists as MdB without an entry there; without an open Mandat, whom DIP
    lists. ``mandates`` and ``roster`` (DIP's Wahlperioden as MdB) are by person."""
    periods = {int(period) for (number,) in conn.execute("SELECT document_number FROM protocols")
               if (period := _protocol_wahlperiode(number)).isdigit()}
    periods.update(mandate["wahlperiode"] for held in mandates.values() for mandate in held)
    periods.update(number for numbers in roster.values() for number in numbers)
    if not periods:
        return set(), None
    newest = max(periods)
    voters, day = _roll_call_members(conn, newest, person_of)
    if voters:
        return voters, {"source": "roll_call", "wahlperiode": newest, "date": day}
    seated = {person for person, held in mandates.items()
              if any(mandate["wahlperiode"] == newest and mandate["valid_until"] is None for mandate in held)}
    listed = {person for person, numbers in roster.items() if newest in numbers}
    if seated and stand:
        return seated | (listed - mandates.keys()), {"source": "stammdaten", "wahlperiode": newest, "date": stand[:10]}
    return listed, {"source": "dip", "wahlperiode": newest, "date": None} if listed else None


def _latest_zugehoerigkeit(
    mandates: list[dict[str, Any]], stand: str | None, last_vote: tuple[str, str, str] | None,
) -> str | None:
    """The Fraktion or Gruppe a person belonged to last, or "fraktionslos": that of
    the last day the MdB-Stammdaten prove (the end of the last Mandat, the Stand
    while it is open), or of ``last_vote`` (day, vote id, party) when that is later.
    None without either."""
    if mandates and stand:
        last = mandates[0]["zugehoerigkeiten"][-1]
        # An end is the first day the file no longer covers.
        if not last_vote or (last_vote[0] < last["valid_until"] if last["valid_until"] else last_vote[0] <= stand[:10]):
            return last["party"]
    return last_vote[2] if last_vote else None


def collect_abgeordnete(conn: sqlite3.Connection) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Read MPs with party, speeches, and roll-call votes for the Abgeordnete
    pages. The store already settled who is the same Person (``mps.person_id``,
    written by ``registry.reconcile``): the DIP roster row carries the bio, the
    protocol-speaker rows the speeches, and this pools every record of a person
    into one entry. Returns the pooled MPs and a lookup from every occurrence
    binding (speech, roster, roll-call vote member), person key and unambiguous external id to the page id, so
    speaker lists can link without dangling. One grouped query each avoids N+1.

    Matching does not run here; see ``person_registry.reconcile`` for the join
    rules and which of them are durable."""
    # One query per relation, then grouped in Python - flat queries beat
    # a per-MP query (N+1) by a wide margin at roster size.
    base = conn.execute(
        f"""
        SELECT m.id, m.display_name, m.title, m.function, m.wahlperiode,
               m.profile_url, m.birth_year, m.gender, m.profession,
               m.wahlkreis, m.bundesland, m.aw_politician_id,
               m.aw_match, m.person_roles_json,
               m.is_mdb, m.dip_person_id, m.xml_redner_id, m.identity_key, pr.partition, pr.evidence_json,
               p.name AS party
        FROM mps m
        LEFT JOIN parties p ON m.party_id = p.id
        LEFT JOIN person_records pr ON pr.id = m.id
        """
    ).fetchall()
    rows = [dict(r) for r in base]
    mps_row_ids = {row["id"] for row in rows}

    # All speeches with their protocol and agenda-item context, newest sitting
    # first. Feeds the "Reden im Bundestag" list on a profile page.
    speeches_by_mp: dict[str, list[dict[str, Any]]] = {}
    for row in conn.execute(
        """
        SELECT s.mp_id, s.rede_id, s.page, s.char_count, s.snippet, s.sequence,
               s.fraktion, s.sprechrolle,
               p.document_number, p.date AS protocol_date,
               ai.heading, ai.item_index
        FROM speeches s
        JOIN protocols p ON s.protocol_id = p.id
        LEFT JOIN agenda_items ai ON s.agenda_item_id = ai.id
        WHERE s.mp_id IS NOT NULL
        ORDER BY p.date DESC, s.sequence ASC
        """
    ).fetchall():
        speeches_by_mp.setdefault(row["mp_id"], []).append(
            {
                "rede_id": row["rede_id"],
                "page": row["page"],
                "char_count": row["char_count"] or 0,
                "snippet": row["snippet"],
                "document_number": row["document_number"],
                "date": row["protocol_date"],
                "heading": row["heading"],
                "item_index": row["item_index"],
                "fraktion": row["fraktion"],
                "sprechrolle": row["sprechrolle"],
            }
        )

    # Beiträge that are no Rede (Kurzintervention, Frage, Antwort ...) per MP and
    # kind: shown beside the Reden on a profile page, never added to them.
    contributions_by_mp: dict[str, dict[str, int]] = {}
    for row in conn.execute(
        "SELECT mp_id, kind, COUNT(*) AS n FROM contributions WHERE mp_id IS NOT NULL GROUP BY mp_id, kind"
    ).fetchall():
        contributions_by_mp.setdefault(row["mp_id"], {})[row["kind"]] = row["n"]

    # What DIP lists in the part a cut Protokoll file does not print (E16), per
    # MP and kind: named on a profile page, never added to its counts.
    unprinted_by_mp: dict[str, list[tuple[str, str, str]]] = {}
    for row in conn.execute(
        "SELECT u.mp_id, u.kind, p.document_number, p.date FROM unprinted_contributions u "
        "JOIN protocols p ON p.id = u.protocol_id WHERE u.mp_id IS NOT NULL ORDER BY p.date, p.document_number, u.id"
    ):
        unprinted_by_mp.setdefault(row["mp_id"], []).append((row["kind"], row["document_number"], row["date"] or ""))
    # Cut sittings that may hold more of anyone's: DIP has not indexed them
    # (NULL, "unindexed") or lists Reden at the cut that it cannot place.
    open_cuts = [
        (row["document_number"], row["date"] or "", row["xml_cut_unplaced_reden"] is None)
        for row in conn.execute(
            "SELECT document_number, date, xml_cut_unplaced_reden FROM protocols "
            "WHERE xml_cut = 1 AND (xml_cut_unplaced_reden IS NULL OR xml_cut_unplaced_reden > 0)"
        )
    ]

    contribution_links_by_mp: dict[str, list[dict[str, Any]]] = {}
    for row in conn.execute(
        "SELECT c.id, c.mp_id, c.kind, c.fraktion, c.sprechrolle, p.document_number, p.date "
        "FROM contributions c JOIN protocols p ON p.id=c.protocol_id "
        "WHERE c.mp_id IS NOT NULL ORDER BY p.date DESC, c.sequence, c.id"
    ):
        contribution_links_by_mp.setdefault(row["mp_id"], []).append(dict(row))

    # All roll-call votes cast by an MP, newest first. Feeds the "Namentliche
    # Abstimmungen" list and the participation tally.
    # The newest one that gives a Fraktion is a sign of the latest Zugehörigkeit.
    votes_by_mp: dict[str, list[dict[str, Any]]] = {}
    last_vote_by_mp: dict[str, tuple[str, str, str]] = {}
    for row in conn.execute(
        """
        SELECT vm.mp_id, vm.vote, v.id AS vote_id, v.date, v.title, v.topic, v.detail_url,
               p.document_number, pa.name AS party
        FROM vote_members vm
        JOIN votes v ON vm.vote_id = v.id
        LEFT JOIN parties pa ON pa.id = vm.party_id
        LEFT JOIN protocols p ON p.id = v.protocol_id
        WHERE vm.mp_id IS NOT NULL
        ORDER BY v.date DESC
        """
    ).fetchall():
        votes_by_mp.setdefault(row["mp_id"], []).append(
            {
                "vote_id": row["vote_id"],
                "vote": row["vote"],
                "date": row["date"],
                "title": row["title"],
                "topic": row["topic"],
                "detail_url": row["detail_url"],
                "document_number": row["document_number"],
            }
        )
        if row["date"] and row["party"] not in (None, "Unbekannt"):
            vote = (row["date"], row["vote_id"], row["party"])
            last_vote_by_mp[row["mp_id"]] = max(vote, last_vote_by_mp.get(row["mp_id"], vote))

    assignments = {row["id"]: row["person_id"] for row in conn.execute("SELECT id, person_id FROM mps")}
    mandates_by_person, mandates_stand = _collect_mandates(conn, rows, assignments)
    # The DIP roster's periods of each person as an MdB.
    roster_by_person: dict[str, set[int]] = {}
    for row in rows:
        if row["is_mdb"]:
            roster_by_person.setdefault(assignments[row["id"]], set()).update(
                int(number) for number in _parse_listish(row["wahlperiode"]) if str(number).isdigit())
    members_today, membership_basis = _current_members(conn, assignments, mandates_by_person, mandates_stand, roster_by_person)
    current_person_ids = set(assignments.values())
    page_eligible = set()
    for namespace in ("speech", "contribution"):
        page_eligible.update(row[0] for row in conn.execute(
            "SELECT DISTINCT person_id FROM person_bindings WHERE id >= ? AND id < ?", _prefix_range(key_prefix(namespace))))
    historical = []
    for record in conn.execute("SELECT * FROM person_records ORDER BY id"):
        evidence = json.loads(record["evidence_json"])
        person_id = registry.resolve(conn, record["person_id"])
        if registry.roster_member(evidence):
            page_eligible.add(person_id)
        # A record with no mps row is stale evidence. It keeps a page only for a
        # person this build has no current record of, or as the biography a
        # stale roster partner pools into its live person; a stale record of a
        # person with current records stays off the page (the source no longer
        # supports its name, party or link key; docs/stable-ids.md). The emptied
        # record of a shared Redner-ID keeps none: it was several people, and each
        # has a person of their own.
        if (record["id"] not in assignments and not registry.on_shared_id(record)
                and (person_id not in current_person_ids or registry.is_stale_roster_partner(evidence))):
            evidence.update(id=record["id"], identity_key=record["identity_key"], is_mdb=False, partition=record["partition"])
            historical.append(evidence)
            assignments[record["id"]] = person_id
    rows.extend(row for row in historical if assignments[row["id"]] in page_eligible)
    components = {}
    for row in rows:
        components.setdefault(assignments[row["id"]], []).append(row)

    mps: list[dict[str, Any]] = []
    lookup: dict[str, str] = {}
    # Collapse each bucket into a single MP record: the roster row wins for the
    # biography fields, speeches and votes are pooled from every member row.
    for members in components.values():
        # Prefer roster, then speaker biography over roll-call attributes, then
        # the source key (mps.id is a hash); Daten recipes r1/r3 pick their row
        # in the same order (REPRESENTATIVE_SQL). The page key still comes from
        # the registry.
        members.sort(key=lambda r: (0 if r["is_mdb"] else 1 if r.get("xml_redner_id") else 2, r["identity_key"]))
        cid = assignments[members[0]["id"]]

        def first(field: str) -> Any:
            for r in members:
                if r.get(field) not in (None, ""):
                    return r[field]
            return None

        # Pool speeches from every row of this person, newest first.
        merged_speeches: list[dict[str, Any]] = []
        for r in members:
            merged_speeches.extend(speeches_by_mp.get(r["id"], []))
        merged_speeches.sort(key=lambda s: (s.get("date") or ""), reverse=True)

        contribution_counts: dict[str, int] = {}
        for r in members:
            for kind, n in contributions_by_mp.get(r["id"], {}).items():
                contribution_counts[kind] = contribution_counts.get(kind, 0) + n

        # Pool votes, de-duplicated by vote id (the same vote can be reachable
        # through more than one row), then tally the directions for the header.
        merged_votes: list[dict[str, Any]] = []
        seen_votes: set[Any] = set()
        for r in members:
            for vote in votes_by_mp.get(r["id"], []):
                if vote["vote_id"] in seen_votes:
                    continue
                seen_votes.add(vote["vote_id"])
                merged_votes.append(vote)
        tally = {"yes": 0, "no": 0, "abstain": 0, "absent": 0}
        for vote in merged_votes:
            key = (vote["vote"] or "").lower()
            if key in tally:
                tally[key] += 1

        # The sides a Person spoke for in Reden and Beiträge, most first (a
        # Bundesminister: Bundesregierung), and whether the protocols record a
        # Mandat: a Rede or Beitrag that counts for a Zusammenschluss (ADR 0001,
        # derive.ZUSAMMENSCHLUSS_SQL: no Sprechrolle, the Fraktion, else the
        # party of the record) or a namentliche Abstimmung, which only MdBs cast.
        spoken = [
            (unit, r)
            for r in members
            for unit in (*speeches_by_mp.get(r["id"], []), *contribution_links_by_mp.get(r["id"], []))
        ]
        roster_wahlperioden = sorted(roster_by_person.get(cid, ()))
        # A profile page with unprinted rows also names the open cut sittings of
        # the Wahlperioden the person belongs to, and calls its count a floor.
        unprinted_rows = [unit for r in members for unit in unprinted_by_mp.get(r["id"], [])]
        unprinted = None
        if unprinted_rows:
            dated = {number: day for _kind, number, day in unprinted_rows}
            periods = {_protocol_wahlperiode(number) for number in dated}
            periods.update(_protocol_wahlperiode(unit["document_number"]) for unit, _ in spoken)
            periods.update(_protocol_wahlperiode(vote["document_number"]) for vote in merged_votes if vote["document_number"])
            periods.update(map(str, roster_wahlperioden))
            open_here = [cut for cut in open_cuts if _protocol_wahlperiode(cut[0]) in periods]
            dated.update((number, day) for number, day, _unindexed in open_here)
            unprinted = {
                "rede": sum(1 for kind, _n, _d in unprinted_rows if kind == "rede"),
                "zu_protokoll": sum(1 for kind, _n, _d in unprinted_rows if kind == "zu_protokoll"),
                "sittings": sorted(dated, key=lambda number: (dated[number], number)),
                "floor": bool(open_here),
                "unindexed": sorted(number for number, _day, unindexed in open_here if unindexed),
            }
        sprechrollen = Counter(unit["sprechrolle"] for unit, _ in spoken if unit.get("sprechrolle"))
        spoken_as_mdb = [
            unit for unit, r in spoken
            if not unit.get("sprechrolle") and (unit.get("fraktion") or r.get("party")) not in (None, "Unbekannt")
        ]
        # The accents another printing adds to the heading, read like the
        # recipes' label: from mps rows, and from stale evidence only when the
        # person has no row.
        shown = first("display_name")
        if any(r["id"] in votes_by_mp and r["display_name"] == shown for r in members):
            shown = registry.given_name_first(shown)  # a roll call prints "surname, given name"
        printings = [name for r in ([r for r in members if r["id"] in mps_row_ids] or members)
                     for name in registry.printed_names(r)]
        is_mdb = any(r["is_mdb"] for r in members)
        mandat_in_protocols = bool(merged_votes or spoken_as_mdb)
        # The Wahlperioden of a proven Mandat. The MdB-Stammdaten name every MdB, so
        # DIP's list, which counts some offices too, stands in only without them.
        held = mandates_by_person.get(cid) or []
        mandate_wahlperioden = {mandate["wahlperiode"] for mandate in held}
        mandate_wahlperioden.update(
            int(period) for vote in merged_votes if (period := _protocol_wahlperiode(vote["document_number"])).isdigit())
        if mandates_stand is None:
            mandate_wahlperioden.update(roster_wahlperioden)
        membership = None
        if cid in members_today:
            membership = "current"
        elif membership_basis and mandate_wahlperioden:
            # Whoever may sit in the Bundestag by now is no former MdB: someone with a
            # sign of a Mandat after the day of the basis, and where DIP alone is the
            # basis, someone it does not list (it leaves out MdBs in some offices).
            since = membership_basis["date"]
            days = [mandate["valid_from"] for mandate in held] + [unit["date"] or "" for unit in spoken_as_mdb]
            if (bool(roster_wahlperioden) if since is None else all(day <= since for day in days)):
                membership = "former"
        mp = {
            "id": cid,
            "has_page": cid in page_eligible or membership is not None,  # a row of the list links to a page
            "sprechrollen": [derive.SPRECHROLLE_LABELS.get(side, side) for side, _ in sprechrollen.most_common()],
            "mandat_in_protocols": mandat_in_protocols,
            "name": registry.clean_mp_name(registry.accented_label(shown, printings) or shown),
            "party": _latest_zugehoerigkeit(
                held, mandates_stand, max((last_vote_by_mp[r["id"]] for r in members if r["id"] in last_vote_by_mp), default=None),
            ) or first("party"),
            "title": first("title"),
            "function": _parse_listish(first("function")),
            # DIP counts offices in this list too, so only an MdB's record gives it.
            "wahlperioden": next((listed for r in members if (r["is_mdb"] or r.get("ever_mdb"))
                                  and (listed := _parse_listish(r.get("wahlperiode")))), []),
            "person_roles": _parse_listish(first("person_roles_json")),
            "profile_url": first("profile_url"),
            "birth_year": first("birth_year"),
            "gender": first("gender"),
            "profession": first("profession"),
            "wahlkreis": first("wahlkreis"),
            "bundesland": first("bundesland"),
            "aw_politician_id": first("aw_politician_id"),
            "is_mdb": is_mdb,
            "roster_wahlperioden": roster_wahlperioden,
            # "current", "former", or null: no Mandat since WP 18 is proven, or it is
            # unknown whether it lasts. The basis is what says who sits today.
            "membership": membership,
            "membership_basis": membership_basis,
            "mandate_wahlperioden": sorted(mandate_wahlperioden),
            # null: a Mandat is known, but no MdB-Stammdaten entry is matched (or no
            # file is loaded); []: nothing here says the person ever held one.
            "mandates": held or (None if is_mdb or mandat_in_protocols else []),
            "mandates_stand": mandates_stand,
            "speech_count": len(merged_speeches),
            "total_chars": sum(s["char_count"] for s in merged_speeches),
            "speeches": merged_speeches,
            "contribution_counts": dict(sorted(contribution_counts.items())),
            "contribution_links": [c for r in members for c in contribution_links_by_mp.get(r["id"], [])],
            "contribution_count": sum(contribution_counts.values()),
            "unprinted": unprinted,
            "votes": merged_votes,
            "vote_tally": tally,
        }
        mps.append(mp)
        # Only persons that get a page contribute to the link lookup.
        if has_abgeordnete_page(mp):
            for r in members:
                for key in registry.mp_keys(r):
                    lookup[key] = cid

    key_owners = {}
    for row in rows:
        for key in registry.mp_keys(row):
            key_owners.setdefault(key, set()).add(assignments[row["id"]])
    lookup = {key: owner for key, owner in lookup.items() if len(key_owners[key]) == 1}
    alias_superseded_dip_keys(lookup)
    page_ids = {mp["id"] for mp in mps if has_abgeordnete_page(mp)}
    for binding in conn.execute("SELECT id, person_id FROM person_bindings"):
        if binding["person_id"] in page_ids:
            lookup[binding["id"]] = binding["person_id"]
    for person_id in page_ids:
        lookup[person_id] = person_id
    # Every retired or moved key resolves to the person its records are on now:
    # first through the durable alias chain, then through the guess that may have
    # moved that survivor's records.
    current = {registry.resolve(conn, row["home_person_id"]): row["person_id"]
               for row in conn.execute("SELECT DISTINCT home_person_id, person_id FROM person_records")}
    aliases = {}
    for row in conn.execute("SELECT id FROM person_aliases"):
        survivor = registry.resolve(conn, row["id"])
        aliases[row["id"]] = current.get(survivor, survivor)
    for home, person in current.items():
        if home != person:
            aliases.setdefault(home, person)
    # Person keys become file names under abgeordnete/; a store edited or damaged
    # since its last validation must not write outside it or over the index.
    aliases = {key: target for key, target in aliases.items() if key not in page_ids}  # a live page is never overwritten by a redirect
    folded: dict[str, str] = {}
    for key in (*page_ids, *aliases):
        if not registry.valid_person_key(key):
            raise registry.RegistryError(f"Invalid person key {key!r} in the build store; restore the build-store backup")
        if folded.setdefault(key.casefold(), key) != key:
            raise registry.RegistryError(f"Person keys {folded[key.casefold()]!r} and {key!r} differ only by case; restore the build-store backup")
    aliases_of: dict[str, list[str]] = {}
    for alias, target in aliases.items():
        aliases_of.setdefault(target, []).append(alias)
    for mp in mps:
        mp["aliases"] = sorted(aliases_of.get(mp["id"], ()))
    # Stable, useful order: most speeches first, then alphabetical.
    mps.sort(key=lambda mp: (-(mp["speech_count"] or 0), str(mp["name"]).lower()))
    return mps, lookup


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
      // "Angezeigt" counts the rows on screen: rows of the former-MdB section
      // count only while it is open.
      const updateCount = () => {
        const formerShown = formerSection && formerSection.open ? formerVisible : 0;
        if (counter) counter.textContent = String(visible + formerShown + rednerVisible);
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
              <td class="num">{pulse_html.esc(mp.get('speech_count') or 0)}</td>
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
    parties = sorted({mp["party"] for mp in listed if mp.get("party")})
    fraktionen = [party for party in parties
                  if party not in derive.NO_ZUSAMMENSCHLUSS and party not in (derive.GRUPPE_DIE_LINKE, derive.GRUPPE_BSW)]
    party_chips = "".join(
        f'<button class="party-chip" type="button" data-party-filter="{pulse_html.esc(party)}">{pulse_html.esc(party)}</button>'
        for party in parties
    )
    rows = []
    for mp in listed:
        rows.append(
            f"""
            <tr data-mp-row data-party="{pulse_html.esc(mp.get('party') or '')}" data-search="{pulse_html.esc(_mp_search_key(mp))}">
              <td><a href="{mp['id']}.html">{pulse_html.esc(mp.get('name'))}</a>{_mp_party_line(mp)}</td>
              <td class="mp-party-col">{pulse_html.esc(mp.get('party') or '—')}</td>
              <td>{pulse_html.esc(_location_label(mp))}</td>
              <td class="num">{pulse_html.esc(mp.get('speech_count') or 0)}</td>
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
              <td class="num">{pulse_html.esc(mp.get('speech_count') or 0)}</td>
            </tr>
            """
        )
    redner_section = (
        '<section class="redner-group" id="weitere-redner">'
        "<h2>Weitere Rednerinnen und Redner</h2>"
        "<p>Hier stehen die übrigen Seiten von Personen, die im Plenum gesprochen haben, etwa von Vertreterinnen und Vertretern der "
        "Bundesregierung oder des Bundesrates. Auch ein Mitglied des Bundestages kann hier stehen, wenn offen ist, ob sein Mandat besteht, "
        "zum Beispiel weil es nach der letzten namentlichen Abstimmung begann. Druckt das Plenarprotokoll zu "
        "einer Rede keine oder eine andere Redner-ID, kann hier eine weitere Seite zu jemandem stehen, der auch oben in einer der Listen "
        "steht.</p>"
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
    membership_origin = f"Mitgliedschaft und Fraktion aus {membership_sources}; " if membership_sources else ""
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
        <span class="eyebrow">Angezeigt</span>
        <strong data-mp-count>{pulse_html.esc(len(listed) + len(redner))}</strong>
      </div>
    </header>
    <section class="summary-grid">
      <div class="metric"><span>Abgeordnete</span><strong>{pulse_html.esc(len(listed))}</strong></div>
      <div class="metric"><span>Fraktionen</span><strong>{pulse_html.esc(len(fraktionen))}</strong></div>
      <div class="metric"><span>Mit Reden</span><strong>{pulse_html.esc(with_speeches)}</strong></div>
      <div class="metric"><span>Reden gesamt</span><strong>{pulse_html.esc(total_speeches)}</strong></div>
    </section>
    {coverage_note}{notices}
    <div class="filter-bar">
      <input type="search" data-mp-search placeholder="Nach Name, Wahlkreis oder Bundesland suchen…" aria-label="Abgeordnete suchen">
      <div class="party-filters" role="group" aria-label="Nach Fraktion filtern">{party_chips}</div>
    </div>
    {'<table class="mp-table"><thead><tr><th>Name</th><th class="mp-party-col">Fraktion</th><th>Wahlkreis / Bundes&shy;land</th><th class="num">Reden</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table>' if rows else '<p class="mp-empty">Noch keine Abgeordnetendaten veröffentlicht. Bei einem kontrollierten Update kann der vollständige DIP-Kader mit <code>--enrich mp-roster</code> ergänzt werden.</p>'}
    {former_section}
    {redner_section}
    <footer>Personenstammdaten aus der DIP-API; {membership_origin}Wahlkreis, Bundesland, Geburtsjahr und Beruf von abgeordnetenwatch.de (CC0). <a href="../sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=1)}</footer>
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
    """The eyebrow of a Personenseite outside both lists of MdBs. A page kept only by
    registry evidence (no Rede, no Beitrag) does not call its Person a Redner."""
    parts = (["Redner"] if has_spoken(mp) else []) + redner_details(mp)
    return " · ".join(parts) or "Keine Reden erfasst"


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
        f"<strong>{pulse_html.esc(counts[kind])}</strong></div>"
        for kind in speech_kinds.CONTRIBUTION_KINDS
        if counts.get(kind)
    )
    links = "".join(
        f'<li><a href="../protocols/plenarprotokoll-{slugify_document_number(c["document_number"])}.html#{pulse_html.esc(c["id"])}">'
        f'BT-PlPr. {pulse_html.esc(c["document_number"])} · {pulse_html.esc(speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0]))}</a></li>'
        for c in mp.get("contribution_links") or []
    )
    return (
        '<section class="panel">'
        "<h2>Weitere Beiträge (keine Reden)</h2>"
        "<p>Zwischenfragen, schriftliche Beiträge, Kurzinterventionen, Erwiderungen, mündliche Erklärungen, Ansprachen sowie Fragen und Antworten zählen gesondert.</p>"
        f'<div class="field-grid">{fields}</div><ul>{links}</ul>'
        "</section>"
    )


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
        f"Quelle: MdB-Stammdaten des Deutschen Bundestages, Stand {stand}. Erfasst ab der {V1_FIRST_WAHLPERIODE}. Wahlperiode; "
        "Änderungen nach diesem Stand fehlen."
    ]
    if any(len(mandate["zugehoerigkeiten"]) > 1 for mandate in mandates):
        notes.append("Am Tag eines Wechsels zählt die neue Zugehörigkeit.")
    held = {str(mandate["wahlperiode"]) for mandate in mandates}
    voted = {_protocol_wahlperiode(vote["document_number"]) for vote in mp.get("votes") or [] if vote.get("document_number")}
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
    (``_protocol_wahlperiode``), never read off the date: a constituent day lies
    in two. ``count`` words a group's size for its summary."""
    groups: dict[str, list[tuple[dict[str, Any], str]]] = {}
    for entry, row in entries:
        groups.setdefault(_protocol_wahlperiode(entry.get("document_number")), []).append((entry, row))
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


def person_coverage_text(mp: dict[str, Any], coverage: sitting_coverage.SittingCoverage) -> str:
    """What a Personenseite's counts leave out: one sentence per Wahlperiode of
    the person with a Sitzung without a Dossier, newest first. Their Wahlperioden
    are those the page shows: of a Rede, Beitrag, Stimme or Mandat, and the ones
    the Überblick lists. A page with none speaks of the whole covered range."""
    units = [unit for key in ("speeches", "contribution_links", "votes") for unit in mp.get(key) or []]
    periods = {_protocol_wahlperiode(unit.get("document_number")) for unit in units}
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
        profile_source = "abgeordnetenwatch.de" if (urlparse(profile_href).hostname or "").endswith("abgeordnetenwatch.de") else "Bundestag"
        profile_link = (
            f'<a class="source-link" href="{pulse_html.esc(profile_href)}" target="_blank" rel="noopener">'
            f"{profile_source}-Profil ↗</a>"
        )

    # "Überblick" grid: only fields that actually exist in the data are shown -
    # the page never invents a placeholder biography.
    overview_fields = []
    if mp.get("birth_year"):
        overview_fields.append(f'<div class="field"><span>Geburtsjahr</span><strong>{pulse_html.esc(mp["birth_year"])}</strong></div>')
    if mp.get("profession"):
        overview_fields.append(f'<div class="field"><span>Beruf</span><strong>{pulse_html.esc(mp["profession"])}</strong></div>')
    if mp.get("bundesland"):
        overview_fields.append(f'<div class="field"><span>Bundesland</span><strong>{pulse_html.esc(mp["bundesland"])}</strong></div>')
    wahlperioden = ", ".join(str(w) for w in (mp.get("wahlperioden") or []))
    if wahlperioden:
        overview_fields.append(f'<div class="field"><span>Wahlperioden</span><strong>{pulse_html.esc(wahlperioden)}</strong></div>')
    # Committees only when DIP carries roles beyond plain "MdB".
    committees = [r for r in (mp.get("person_roles") or []) if str(r).strip().lower() != "mdb"]
    if committees:
        overview_fields.append(f'<div class="field"><span>Funktionen</span><strong>{pulse_html.esc(", ".join(str(c) for c in committees))}</strong></div>')
    if not overview_fields and not mp.get("mandates"):
        overview_fields.append('<div class="field"><span>Hinweis</span><strong>Keine weiteren Stammdaten verfügbar.</strong></div>')

    # Without a field the panel says there is nothing more, which the Mandate below would contradict.
    overview = (
        f'<section class="panel"><h2>Überblick</h2><div class="field-grid">{"".join(overview_fields)}</div></section>'
        if overview_fields else ""
    )
    sources = "Stammdaten aus der DIP-API und abgeordnetenwatch.de"
    if mp.get("mandates"):
        sources += ", Mandate und Zugehörigkeiten aus den MdB-Stammdaten des Deutschen Bundestages"
    if mp.get("votes"):
        sources += ", namentliche Abstimmungen von bundestag.de"

    speeches = []
    for speech in mp.get("speeches") or []:
        slug = slugify_document_number(speech.get("document_number") or "")
        href = f"../protocols/plenarprotokoll-{slug}.html"
        page = f'S. {speech["page"]}' if speech.get("page") else ""
        heading = pulse_html.esc(speech.get("heading") or "Tagesordnungspunkt")
        snippet = pulse_html.esc((speech.get("snippet") or "").strip())
        speeches.append((speech,
            '<li class="speech-row">'
            f'<span class="meta"><a href="{pulse_html.esc(href)}">BT-PlPr. {pulse_html.esc(speech.get("document_number"))}</a><br>{pulse_html.esc(speech.get("date") or "")} · {pulse_html.esc(page)}</span>'
            f'<span><strong>{heading}</strong>{("<br>" + snippet) if snippet else ""}</span>'
            "</li>"
        ))

    votes = []
    for vote in mp.get("votes") or []:
        direction = (vote.get("vote") or "").lower()
        label = {"yes": "Ja", "no": "Nein", "abstain": "Enthalten", "absent": "nicht abgegeben"}.get(direction, vote.get("vote") or "—")
        title = pulse_html.esc(vote.get("title") or vote.get("topic") or "Namentliche Abstimmung")
        if vote.get("detail_url"):
            title = (
                f'<a href="{pulse_html.esc(pulse_html.source_url(vote.get("detail_url"), "bundestag-roll-call"))}">{title}</a>'
            )
        votes.append((vote,
            '<li class="vote-row">'
            f'<time>{pulse_html.esc(vote.get("date") or "")}</time>'
            f'<span>{title}</span>'
            f'<span class="badge vote-badge {pulse_html.esc(direction)}">{pulse_html.esc(label)}</span>'
            "</li>"
        ))
    speech_groups = _wahlperiode_groups(speeches, lambda reden: pulse_html.format_count(len(reden), "Rede", "Reden"))
    vote_groups = _wahlperiode_groups(votes, _vote_group_count)

    tally = mp.get("vote_tally") or {}
    participation = tally.get("yes", 0) + tally.get("no", 0) + tally.get("abstain", 0)
    # An MdB is shown as one and a former MdB as a former one (CONTEXT.md,
    # Personenseite); everyone else is a Redner with the Sprechrolle they spoke in.
    membership, party = mp.get("membership"), mp.get("party")
    index_link = '<a href="index.html">Alle Abgeordnete</a>'
    if membership:
        role_metrics = (
            f'<div class="metric"><span>{"Fraktion" if membership == "current" else "Fraktion zuletzt"}</span><strong>{pulse_html.esc(party or "—")}</strong></div>'
            f'<div class="metric"><span>Wahlkreis</span><strong>{pulse_html.esc(mp.get("wahlkreis") or "—")}</strong></div>'
        )
        if membership == "current":
            eyebrow, back_links = party or "Fraktion unbekannt", index_link
        else:
            eyebrow = "Früheres Mitglied des Bundestages" + (f" · zuletzt {party}" if party else "")
            back_links = f'<a href="index.html#fruehere-abgeordnete">Frühere Abgeordnete</a>{index_link}'
    else:
        eyebrow = redner_label(mp)
        # The Fraktion the protocols record, where nothing says who sits today.
        role_metrics = f'<div class="metric"><span>Fraktion</span><strong>{pulse_html.esc(party)}</strong></div>' if mp.get("mandat_in_protocols") and party else ""
        back_links = ('<a href="index.html#weitere-redner">Weitere Rednerinnen und Redner</a>' if has_spoken(mp) else "") + index_link
    if mp.get("sprechrollen"):
        role_metrics += f'<div class="metric"><span>Sprechrolle</span><strong>{pulse_html.esc(", ".join(mp["sprechrollen"]))}</strong></div>'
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
        <span class="eyebrow">{pulse_html.esc(eyebrow)}</span>
        <h1>{pulse_html.esc(mp.get('name'))}</h1>
        <p>{sources} sowie alle in den erfassten Plenarprotokollen erkannten Reden.</p>
      </div>
      <div class="actions">{profile_link}</div>
    </header>
    <section class="summary-grid">
      {role_metrics}
      <div class="metric"><span>Reden</span><strong>{pulse_html.esc(mp.get('speech_count') or 0)}</strong></div>
      <div class="metric"><span>Namentliche Abstimmungen</span><strong>{pulse_html.esc(participation)}</strong></div>
    </section>
    {coverage_note}{notices}
    <div class="content-grid">
      <main>
        {overview}
        {render_mandates_section(mp)}
        <section class="panel">
          <h2>Reden im Bundestag</h2>
          {unprinted_note}
          {speech_groups or '<ul class="doc-list"><li>In den bisher erfassten Plenarprotokollen wurden keine Reden erkannt.</li></ul>'}
        </section>
        {render_contributions_panel(mp)}
      </main>
      <aside>
        <section class="panel">
          <h2>Namentliche Abstimmungen</h2>
          {vote_groups or '<ul class="doc-list"><li>Keine namentlichen Abstimmungen erfasst.</li></ul>'}
        </section>
      </aside>
    </div>
    <footer>Diese Seite zeigt nur Angaben aus den genannten Quellen. <a href="index.html">Alle Abgeordnete</a> · <a href="../sources.html">Quellen und Methode</a> {pulse_html.render_legal_links(depth=1)}</footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
"""


# Write the Abgeordnete area: profile pages, the roster index and
# data/abgeordnete.json. Called through features/abgeordnete.py.
def _write_person_page(abg_dir: Path, key: Any, text: str) -> None:
    """Write ``abgeordnete/<key>.html`` without trusting the caller: the key is
    checked again (a filename, no path), whatever already sits at the target (a
    symlink above all) is removed first, and the file is created with
    O_EXCL|O_NOFOLLOW, so the write cannot land outside abg_dir."""
    if not registry.valid_person_key(key):
        raise registry.RegistryError(f"Invalid person key {key!r} for a page under {abg_dir}; restore the build-store backup")
    _write_new_file(abg_dir / f"{key}.html", text)


def _write_new_file(path: Path, text: str) -> None:
    """Replace ``path`` by a new regular file, never writing through a link there."""
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


def write_abgeordnete_pages(
    output_dir: Path,
    mps: list[dict[str, Any]],
    features: Selection | None = None,
    publication_domains: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> dict[str, Any]:
    features = features or publication_selection()
    abg_dir = output_dir / "abgeordnete"
    abg_dir.mkdir(parents=True, exist_ok=True)
    # The stale-page sweep and every page write below happen in this directory;
    # an abgeordnete/ that is a link out of the output tree is refused first.
    if abg_dir.resolve() != output_dir.resolve() / "abgeordnete":
        raise registry.RegistryError(f"{abg_dir} resolves outside {output_dir}; person pages are not written through it")
    # Detail pages for MdBs and for anyone who actually spoke (so cross-links from
    # protocol/bill speaker lists never dangle, even for ministers/guests).
    detail_mps = [mp for mp in mps if has_abgeordnete_page(mp)]
    expected_pages = {f"{key}.html" for mp in detail_mps for key in [mp["id"]] + mp.get("aliases", [])}
    for stale_page in abg_dir.glob("*.html"):
        if stale_page.name != "index.html" and stale_page.name not in expected_pages:
            stale_page.unlink()
    for mp in detail_mps:
        _write_person_page(abg_dir, mp["id"], render_abgeordnete_detail(mp, features, publication_domains, coverage))
    for mp in detail_mps:
        for alias in mp.get("aliases", []):
            target = pulse_html.esc(f"{mp['id']}.html")
            _write_person_page(abg_dir, alias, f'<!doctype html><html lang="de"><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={target}"><link rel="canonical" href="{target}"><title>Person</title><a href="{target}">Zur Person</a></html>')
    _write_new_file(abg_dir / "index.html", render_abgeordnete_index(mps, features, publication_domains, coverage))
    data_path = output_dir / "data" / "abgeordnete.json"
    data_path.write_text(json.dumps(mps, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    listed = sum(1 for mp in mps if mp.get("membership") == "current")
    return {"count": listed, "detail_count": len(detail_mps), "index_path": abg_dir / "index.html"}


# ---------------------------------------------------------------------------
# PAGE: overview.html - "Sitzungen"
#
# The archive landing page: rich cards for the sittings that actually got a
# dossier in this build.
# ---------------------------------------------------------------------------


def _excluded_sitting_date(value: Any) -> str:
    """The date cell of an excluded sitting. The record is hand-editable and its
    loader does not check the date, so anything but a real ISO day is named as
    such; ``format_date`` alone would cut "2014-03-13xyz" to a valid day."""
    if value is None or value == "":
        return "Datum nicht angegeben"
    shown = pulse_html.format_date(value) if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) else ""
    return f'<time datetime="{value}">{shown}</time>' if shown else "Datum ungültig"


def _excluded_sittings_list(entries: Collection[dict[str, Any]]) -> str:
    """The sittings of the exclusion record with number, date and reason, newest
    first (DESIGN.md, Lists); "" without one, since an empty record does not
    mean that no sitting is missing."""
    if not entries:
        return ""
    numbered = sorted(
        ((normalized_document_number(entry.get("document_number")), entry) for entry in entries),
        key=lambda pair: _document_number_order(pair[0]), reverse=True,
    )
    rows = "".join(
        f"""
        <li data-excluded-sitting="{pulse_html.esc(number)}">
          <div class="excluded-head">{_excluded_sitting_date(entry.get("date"))} <span>Sitzung {pulse_html.esc(number)}</span></div>
          <div>{pulse_html.esc(EXCLUSION_REASONS[entry["reason"]])}</div>
          <div class="muted">{pulse_html.esc(entry["reason_detail"])}</div>
        </li>"""
        for number, entry in numbered
    )
    summary = pulse_html.format_count(len(numbered), "ausgeschlossene Sitzung", "ausgeschlossene Sitzungen")
    absent = "Diese Sitzung steht" if len(numbered) == 1 else "Diese Sitzungen stehen"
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


def render_overview(
    protocols: list[dict[str, Any]],
    detail_entries: list[dict[str, Any]],
    bill_count: int = 0,
    database_page_href: str | None = None,
    features: Selection | None = None,
    excluded_sittings: Collection[dict[str, Any]] = (),
) -> str:
    features = features or publication_selection()
    # One card per generated dossier, grouped by Wahlperiode: title linking to
    # the dossier page, the four headline metrics from the validation summary, a
    # preview of the four busiest agenda items, and the source links
    # (XML/PDF) plus a warning count when extraction flagged something.
    cards_by_period: dict[str, list[str]] = {}
    database_page_link = (
        f'<a href="{pulse_html.esc(database_page_href)}">Daten</a>' if database_page_href else ""
    )
    database_footer_link = f" · {database_page_link}" if database_page_link else ""
    for entry in detail_entries:
        report = entry["report"]
        protocol = report.get("protocol") or {}
        summary = report.get("validation_summary") or {}
        items = report.get("agenda_items") or []
        top_preview = []
        for item in sorted(items, key=lambda i: int(i.get("xml_speech_count") or 0), reverse=True)[:4]:
            label, title = pulse_html.listed_label_and_title(item)
            top_preview.append(
                "<li>"
                f"<span>{pulse_html.esc(label)}</span>"
                f"<strong>{pulse_html.esc(pulse_html.short(title, 110))}</strong>"
                f"<em>{pulse_html.esc(item.get('xml_speech_count'))} Reden</em>"
                "</li>"
            )
        warnings = report.get("warnings") or []
        warning_html = ""
        if warnings:
            warning_label = "Warnung" if len(warnings) == 1 else "Warnungen"
            warning_html = f'<span class="warn">{pulse_html.esc(str(len(warnings)))} {warning_label}</span>'
        source_links = []
        for label, key in (("XML", "xml_url"), ("PDF", "pdf_url")):
            safe_url = pulse_html.safe_href(protocol.get(key))
            if safe_url:
                source_links.append(f'<a href="{pulse_html.esc(safe_url)}">{label}</a>')

        # The Wahlperiode comes from the number, as in the store, not from DIP's field.
        cards_by_period.setdefault(_protocol_wahlperiode(protocol.get("dokumentnummer")), []).append(
            f"""
            <article class="session-card">
              <div class="session-main">
                <div>
                  <span class="eyebrow">BT-PlPr. {pulse_html.esc(protocol.get('dokumentnummer'))}</span>
                  <h4><a href="protocols/{pulse_html.esc(entry['page_path'].name)}">{pulse_html.esc(protocol.get('titel'))}</a></h4>
                  <p>{pulse_html.esc(protocol.get('datum'))}{pulse_html.distributed_phrase(protocol)}</p>
                </div>
                <a class="open-button" href="protocols/{pulse_html.esc(entry['page_path'].name)}">Öffnen</a>
              </div>
              <div class="metrics">
                <div><span>TOPs</span><strong>{pulse_html.esc(summary.get('xml_top_count'))}</strong></div>
                <div><span>Reden</span><strong>{pulse_html.esc(summary.get('xml_speech_count'))}</strong></div>
                <div><span>Drucksachen</span><strong>{pulse_html.sitting_document_count(items)}</strong></div>
                <div><span>Personen</span><strong>{pulse_html.esc(summary.get('unique_person_ids'))}</strong></div>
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
    total = pulse_html.format_int(len(detail_entries))
    count_line = ""
    if periods:
        noun = "Sitzung" if len(detail_entries) == 1 else "Sitzungen"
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
    latest = protocols[0] if protocols else {}
    generated_latest = detail_entries[0]["report"].get("protocol", {}) if detail_entries else {}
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
      grid-template-columns:repeat(4, minmax(90px,1fr));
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
          <strong>{pulse_html.esc(latest.get('dokumentnummer', ''))}</strong>
          <em>{pulse_html.esc(latest.get('datum', ''))}</em>
        </div>
      </div>
    </header>
    <section class="summary-band">
      <div><span>API-Sitzungen</span><strong>{pulse_html.esc(len(protocols))}</strong></div>
      <div><span>Erzeugte Dossiers</span><strong>{pulse_html.esc(len(detail_entries))}</strong></div>
      <div><span>Verfolgte Gesetzesvorhaben</span><strong>{pulse_html.esc(bill_count)}</strong></div>
      <div><span>Zuletzt erzeugt</span>
        <strong>{pulse_html.esc(generated_latest.get('dokumentnummer', ''))}</strong>
        <em>{pulse_html.esc(generated_latest.get('datum', ''))}</em>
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
    {_excluded_sittings_list(excluded_sittings)}
    {session_groups}
    <footer>
      Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung. <a href="puls.html">Wochenübersicht</a> · <a href="bills/index.html">Gesetzesvorhaben</a> · <a href="abgeordnete/index.html">Abgeordnete</a>{database_footer_link} · <a href="sources.html">Quellen</a> {pulse_html.render_legal_links(depth=0)}
    </footer>
  </div>
  {pulse_html.page_scripts(features)}
</body>
</html>
    """


# ---------------------------------------------------------------------------
# PAGE: sources.html - "Quellen und Methode"
#
# The transparency page: which official sources are used, how each visible
# feature is derived from them, and what is deliberately excluded. Mostly static
# editorial copy inside the template; the only generated part is the table of
# sittings produced in this build.
# ---------------------------------------------------------------------------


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


def render_sources_page(
    entries: list[dict[str, Any]],
    database_href: str | None = None,
    database_page_href: str | None = None,
    features: Selection | None = None,
    publication_manifest: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> str:
    features = features or publication_selection()
    latest = entries[0]["report"].get("protocol", {}) if entries else {}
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
        <strong>{pulse_html.esc(latest.get('dokumentnummer', ''))}</strong>
        <em>{pulse_html.esc(latest.get('datum', ''))}</em>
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
            <p>Tagesordnungspunkte, Redetext, Redner, Seitenangaben und die Drucksachen, die unter einem Tagesordnungspunkt verlinkt oder in seinen Überschriftszeilen gedruckt sind, werden aus dem offiziellen XML-Protokoll gelesen. Bei sieben der 13 Reden der 18. Wahlperiode, die das XML in zwei Teilen druckt, stammt die Seite aus DIP. Bei 482 Reden, für die das XML keine oder eine falsche Seite druckt, stammt sie aus der amtlichen PDF des Protokolls.</p>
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
            <p>Dokumentnummern werden aus Protokoll-Links extrahiert und mit DIP-Positionen abgeglichen. PDF-Links erscheinen, wenn der offizielle Datensatz sie enthält.</p>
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


# ---------------------------------------------------------------------------
# data/features.json: the publication manifest and the export-metadata readiness.
# ---------------------------------------------------------------------------


def _publication_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_publication_manifest(
    *,
    root: Path,
    protocols: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    abg_mps: list[dict[str, Any]],
    bill_count: int,
    enrichments: EnrichmentSelection | None,
    summary_mode: str,
    acquisition_attempted: bool,
    development_output: bool,
    previous_manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate validated schema-v2 facts after acquisition has finished."""
    now = _publication_timestamp()
    selected = set(enrichments.ids if enrichments is not None else ())
    reports = [entry.get("report") or {} for entry in entries]
    previous_domains = (previous_manifest or {}).get("domains") or {}

    def previous_time(domain: str, field: str) -> str | None:
        value = (previous_domains.get(domain) or {}).get(field)
        return str(value) if value else None
    agenda_items = [item for report in reports for item in (report.get("agenda_items") or [])]
    entry_by_number = {
        normalized_document_number((entry.get("report") or {}).get("protocol", {}).get("dokumentnummer")): entry
        for entry in entries
    }
    dossier_items = []
    for protocol in protocols:
        document_number = normalized_document_number(protocol.get("dokumentnummer"))
        entry = entry_by_number.get(document_number)
        if entry:
            dossier_items.append(
                publication.DossierItem(
                    document_number=document_number,
                    presentation_state="ready",
                    report_path=entry["report_path"].relative_to(root).as_posix(),
                    page_path=entry["page_path"].relative_to(root).as_posix(),
                )
            )
        else:
            reasons = tuple(protocol.get("dossier_failure_reasons") or ())
            dossier_items.append(
                publication.DossierItem(
                    document_number=document_number,
                    presentation_state="unavailable" if reasons else "not_requested",
                    failure_reasons=reasons,
                )
            )

    vote_records = sum(len(list(derive.iter_report_votes(report))) for report in reports)
    profile_targets = len(abg_mps) + sum(len(item.get("xml_speakers") or []) for item in agenda_items)
    profile_records = sum(1 for mp in abg_mps if mp.get("profile_url")) + sum(
        1
        for item in agenda_items
        for speech in (item.get("xml_speakers") or [])
        if ((speech.get("speaker") or {}).get("abgeordnetenwatch") or {}).get("url")
    )
    for report in reports:
        for _, vote in derive.iter_report_votes(report):
            for member in vote.get("members") or []:
                profile_targets += 1
                if (member.get("abgeordnetenwatch") or {}).get("url"):
                    profile_records += 1
    roster_records = sum(1 for mp in abg_mps if mp.get("is_mdb"))
    summary_records = sum(1 for item in agenda_items if usable_llm_summary(item.get("llm_summary")))
    summary_eligible = max(summary_records, sum(
        1
        for item in agenda_items
        if sum(
            1
            for speech in (item.get("xml_speakers") or [])
            if speech.get("text") or speech.get("paragraphs")
        )
        >= 3
    ))

    def optional_domain(domain: str, source: str, records: int, selected_id: str) -> publication.DomainFacts:
        # Selected is a configuration; requested is something this run did. An
        # offline render selects the default enrichments too but fetches nothing.
        requested = selected_id in selected and acquisition_attempted
        cached = records > 0 and not requested
        state = publication.AcquisitionState.COMPLETE if requested or cached else publication.AcquisitionState.NOT_REQUESTED
        return publication.DomainFacts(
            domain=domain,
            acquisition_state=state,
            source=source,
            records=records,
            reused=records if cached else 0,
            acquired_at=now if requested and acquisition_attempted and records else None,
            attempted_at=now if requested and acquisition_attempted else None,
            attempted=requested and acquisition_attempted,
        )

    def aggregate_report_domain(
        domain: str,
        source: str,
        records: int,
        selected_id: str,
    ) -> publication.DomainFacts:
        raw_facts = [
            ((report.get("acquisition") or {}).get(domain) or {})
            for report in reports
            if ((report.get("acquisition") or {}).get(domain) or {})
        ]
        if not raw_facts:
            if domain == "summaries":
                requested = summary_mode != "off"
                generated = records if requested and acquisition_attempted else 0
                reused_count = records - generated
                return publication.DomainFacts(
                    domain=domain,
                    acquisition_state=(
                        publication.AcquisitionState.COMPLETE
                        if requested or records
                        else publication.AcquisitionState.NOT_REQUESTED
                    ),
                    source=source,
                    records=records,
                    reused=reused_count,
                    acquired_at=now if generated else None,
                    attempted_at=now if requested and acquisition_attempted else None,
                    attempted=requested and acquisition_attempted,
                    counters={
                        "eligible": summary_eligible,
                        "generated": generated,
                        "omitted": max(0, summary_eligible - records),
                        "failed": 0,
                        "fallbacks": 0,
                    },
                )
            return optional_domain(domain, source, records, selected_id)

        states = [str(fact.get("acquisition_state")) for fact in raw_facts]
        aggregate_records = sum(int(fact.get("records") or 0) for fact in raw_facts)
        reused = sum(int(fact.get("reused") or 0) for fact in raw_facts)
        rejected = sum(int(fact.get("rejected") or 0) for fact in raw_facts)
        reasons = tuple(
            dict.fromkeys(
                reason
                for fact in raw_facts
                for reason in (fact.get("failure_reasons") or [])
            )
        )
        if all(state == "not_requested" for state in states):
            state = publication.AcquisitionState.NOT_REQUESTED
        elif any(state in {"partial", "failed"} for state in states) or len(set(states)) > 1:
            state = (
                publication.AcquisitionState.PARTIAL
                if aggregate_records
                else publication.AcquisitionState.FAILED
            )
            if state is publication.AcquisitionState.FAILED and not reasons:
                reasons = ("source_unavailable",)
        else:
            state = publication.AcquisitionState.COMPLETE

        acquired_times = sorted(str(fact["acquired_at"]) for fact in raw_facts if fact.get("acquired_at"))
        attempted_times = sorted(str(fact["attempted_at"]) for fact in raw_facts if fact.get("attempted_at"))
        source_times = sorted(str(fact["source_updated_at"]) for fact in raw_facts if fact.get("source_updated_at"))
        counters: dict[str, int] = {}
        if domain == "summaries":
            counters = {
                key: sum(int(fact.get(key) or 0) for fact in raw_facts)
                for key in ("eligible", "generated", "omitted", "failed", "fallbacks")
            }
        return publication.DomainFacts(
            domain=domain,
            acquisition_state=state,
            source=source,
            records=aggregate_records,
            reused=reused,
            rejected=rejected,
            failure_reasons=reasons,
            acquired_at=acquired_times[0] if acquired_times else None,
            attempted_at=attempted_times[-1] if attempted_times else None,
            source_updated_at=source_times[0] if source_times else None,
            attempted=bool(attempted_times),
            counters=counters,
        )

    catalog_state = publication.AcquisitionState.COMPLETE if protocols else publication.AcquisitionState.FAILED
    catalog_reasons = () if protocols else ("empty_required_dataset",)
    version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    domains = (
        publication.DomainFacts(
            domain="catalog",
            acquisition_state=catalog_state,
            source="bundestag-dip",
            records=len(protocols),
            reused=len(protocols) if protocols and not acquisition_attempted else 0,
            failure_reasons=catalog_reasons,
            acquired_at=(now if acquisition_attempted and protocols else previous_time("catalog", "acquired_at")),
            attempted_at=now if acquisition_attempted else None,
            attempted=acquisition_attempted,
        ),
        publication.DomainFacts(
            domain="dossiers",
            acquisition_state=(publication.AcquisitionState.COMPLETE if entries else publication.AcquisitionState.NOT_REQUESTED),
            source="bundestag-xml",
            records=len(entries),
            reused=len(entries) if not acquisition_attempted else 0,
            acquired_at=(now if acquisition_attempted and entries else previous_time("dossiers", "acquired_at")),
            attempted_at=now if acquisition_attempted and entries else None,
            attempted=acquisition_attempted and bool(entries),
            items=tuple(dossier_items),
        ),
        aggregate_report_domain("votes", "bundestag-roll-call", vote_records, "votes"),
        aggregate_report_domain("profiles", "abgeordnetenwatch", profile_records, "aw-profiles"),
        (
            publication.DomainFacts(
                domain="roster",
                acquisition_state=publication.AcquisitionState.COMPLETE,
                source="bundestag-dip",
                records=roster_records,
                reused=roster_records if "mp-roster" not in selected else 0,
                acquired_at=(
                    now
                    if "mp-roster" in selected and acquisition_attempted
                    else previous_time("roster", "acquired_at")
                ),
                attempted_at=now if "mp-roster" in selected and acquisition_attempted else None,
                attempted="mp-roster" in selected and acquisition_attempted,
            )
            if roster_records
            else publication.DomainFacts(
                domain="roster",
                acquisition_state=(
                    publication.AcquisitionState.FAILED
                    if "mp-roster" in selected and acquisition_attempted
                    else publication.AcquisitionState.NOT_REQUESTED
                ),
                source="bundestag-dip",
                records=0,
                failure_reasons=(
                    ("empty_required_dataset",)
                    if "mp-roster" in selected and acquisition_attempted
                    else ()
                ),
                attempted_at=now if "mp-roster" in selected and acquisition_attempted else None,
                attempted="mp-roster" in selected and acquisition_attempted,
            )
        ),
        publication.DomainFacts(
            domain="bills",
            acquisition_state=publication.AcquisitionState.COMPLETE,
            source="derived-dip",
            records=bill_count,
        ),
        aggregate_report_domain(
            "summaries",
            "llm-with-bundestag-citations",
            summary_records,
            "summaries",
        ),
    )
    return publication.manifest(
        generated_at=now,
        version=version,
        development_output=development_output,
        domains=domains,
    )


def derive_feature_readiness(
    entries: list[dict[str, Any]],
    abg_mps: list[dict[str, Any]],
    *,
    bill_count: int,
) -> dict[str, str]:
    """Summarize acquired coverage for export metadata, never for UI gating."""
    reports = [entry.get("report") or {} for entry in entries]
    agenda_items = [item for report in reports for item in (report.get("agenda_items") or [])]
    vote_items = sum(len(list(derive.iter_report_votes(report))) for report in reports)
    summary_items = sum(1 for item in agenda_items if usable_llm_summary(item.get("llm_summary")))
    profile_targets = len(abg_mps)
    profile_count = sum(1 for mp in abg_mps if mp.get("profile_url"))
    for item in agenda_items:
        for speech in item.get("xml_speakers") or []:
            profile_targets += 1
            if ((speech.get("speaker") or {}).get("abgeordnetenwatch") or {}).get("url"):
                profile_count += 1
    for report in reports:
        for _, vote in derive.iter_report_votes(report):
            for member in vote.get("members") or []:
                profile_targets += 1
                if (member.get("abgeordnetenwatch") or {}).get("url"):
                    profile_count += 1

    def coverage(present: int, total: int) -> str:
        if present <= 0:
            return "unavailable"
        return "ready" if total > 0 and present >= total else "partial"

    bills_state = "ready" if bill_count else "unavailable"
    return {
        "votes": coverage(vote_items, len(agenda_items)),
        "summaries": coverage(summary_items, len(agenda_items)),
        "aw-profiles": coverage(profile_count, profile_targets),
        "mp-pages": "ready" if abg_mps else "unavailable",
        "mp-roster": "ready" if any(mp.get("is_mdb") for mp in abg_mps) else "unavailable",
        "bills": bills_state,
        "dev-view": "ready",
    }


# ---------------------------------------------------------------------------
# Site assembly
# ---------------------------------------------------------------------------


def build_sitting_coverage(
    entries: list[dict[str, Any]], catalog: facts.SittingCatalog | None, today: date
) -> sitting_coverage.SittingCoverage:
    """Which Sitzungen since the first covered Wahlperiode have a Dossier in this
    build. ``entries`` is the list the store is rebuilt from. ``catalog`` is the
    authoritative one or None; one that lists no Sitzung says nothing either."""
    dossiers = []
    for protocol in map(entry_protocol, entries):
        number = normalized_document_number(protocol.get("dokumentnummer"))
        dossiers.append((number, wahlperiode_of(protocol), pulse_html._parse_datum(protocol.get("datum"))))
    if catalog is None or not catalog.sittings:
        return sitting_coverage.SittingCoverage.build(dossiers, None, today)
    listed = []
    for sitting in catalog.sittings:
        number = sitting["document_number"]
        wahlperiode = facts.wahlperiode(number)
        if wahlperiode >= V1_FIRST_WAHLPERIODE:
            listed.append((number, wahlperiode, pulse_html._parse_datum(sitting["date"])))
    # fetched_at is UTC; the day shown is the one in Berlin.
    _display, fetched = format_datenstand_timestamp(str(catalog.fetched_at or ""))
    return sitting_coverage.SittingCoverage.build(
        dossiers, listed, today, catalog_day=pulse_html.format_date(fetched)
    )


# Write every page of the site that is not a per-sitting dossier.
#
# By the time this runs, all data work is done: `entries` are the built dossiers,
# `abg_mps`/`mp_lookup` come from the store, and nothing here touches the
# network. Returns the path of index.html, which main() prints on stdout.
def render_site(
    *,
    output_dir: Path,
    database_path: Path,
    protocols: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    abg_mps: list[dict[str, Any]],
    mp_lookup: dict[str, str],
    features: Selection | None = None,
    enrichments: EnrichmentSelection | None = None,
    summary_mode: str = "reuse",
    acquisition_attempted: bool = False,
    include_dev_view: bool = False,
    today: date | datetime | None = None,
    week: tuple[int, int] | None = None,
    manifest: dict[str, Any] | None = None,
    data_base_url: str | None = None,
    data_export_error: str | None = None,
    bill_slugs: set[str] | None = None,
    authoritative_catalog: bool = False,
    catalog_full_fetched_at: str | None = None,
    vorgang_cache: dict[str, Any] | None = None,
    operator: dict[str, str] | None = None,
) -> Path:
    # Publication is intentionally independent from update-time enrichments.
    # Keep the argument for one release so external callers do not break, but
    # never let a reduced enrichment selection remove visitor-facing pages.
    features = publication_selection()
    # Every page below treats entries[0] and protocols[0] as the current pulse, so
    # both lists must run newest sitting first. The offline render does not do that
    # on its own: it walks cached dossiers in glob order, where the slug 20-100
    # sorts ahead of 21-84 and a 2023 sitting wins the pulse. Sorting protocols is
    # a guard rather than a fix, because every caller happens to sort already and
    # the DIP catalog arrives newest-first, but that ordering is undocumented.
    entries = sorted(entries, key=entry_sort_key, reverse=True)
    protocols = sorted(protocols, key=protocol_sort_key, reverse=True)
    today = resolve_today(today)

    # Before the first page that links them; older copies go after the last page.
    render_static.write(output_dir)

    # Every protocol document number this build actually produced a dossier
    # for - the join key resolve_entity_link uses
    # to decide whether a "document" citation gets a link at all.
    document_numbers = {
        entry["report"]["protocol"].get("dokumentnummer")
        for entry in entries
        if entry.get("report") and entry["report"].get("protocol")
    }
    document_numbers.discard(None)

    previous_manifest = None
    previous_manifest_path = output_dir / "data" / "features.json"
    if previous_manifest_path.is_file():
        try:
            previous_manifest = publication.validate_manifest(
                json.loads(previous_manifest_path.read_text(encoding="utf-8"))
            )
        except (OSError, json.JSONDecodeError, publication.PublicationStateError):
            # Legacy or damaged manifests never control the new publication;
            # they simply cannot contribute trusted acquisition timestamps.
            previous_manifest = None

    # The download link on the other pages ("SQLite herunterladen") points at the
    # distribution copy of the release, never at a file in data/, which is never
    # uploaded. Without a release address there is no link.
    database_href = None
    if manifest is not None and data_base_url is not None:
        database_href = release_file_href(data_base_url, manifest["files"][0]["name"])
    # database.html carries content exactly when a manifest exists (an export
    # from this build, or a --data-manifest override), so that is what the
    # in-page "Daten" links key on.
    database_page_href = "database.html" if manifest is not None else None
    data_stand = None
    if manifest is not None:
        stand_display, _ = format_datenstand_timestamp(manifest["generated_at"])
        data_stand = f"Stand {stand_display} · {pulse_html.format_int(manifest['protocols']['count'])} Protokolle"

    # The raw catalog as JSON. It is also what load_cached_protocols() reads back
    # for an --offline render, and what completeness is judged against. Only a
    # build that fetched the whole DIP catalog may write it: an offline render
    # holds the cache plus dossier-derived protocols, and rewriting the file
    # from that would turn a partial list into an "authoritative" one.
    catalog_path = output_dir / "data" / facts.CATALOG_FILENAME
    if authoritative_catalog:
        dip.write_text_atomic(
            catalog_path,
            json.dumps(
                catalog_payload(protocols, full_fetched_at=catalog_full_fetched_at),
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
        )
    coverage = build_sitting_coverage(entries, facts.load_sitting_catalog(catalog_path), today)
    components = {
        component.feature.id: component
        for component in feature_loader.load(features, include_dev_view=include_dev_view)
    }
    component_context = {
        "selection": features,
        "entries": entries,
        "abg_mps": abg_mps,
        "mp_lookup": mp_lookup,
        "collect_bill_pages": collect_bill_pages,
        "write_bill_pages": write_bill_pages,
        "read_law_votes": read_law_votes,
        "write_abgeordnete_pages": write_abgeordnete_pages,
        "database_path": database_path,
        "document_numbers": document_numbers,
        "bill_slugs": bill_slugs or set(),
        "vorgang_cache": vorgang_cache,
        "coverage": coverage,
    }
    # Visitor-facing areas are always present. They render honest empty states
    # when the corresponding enrichment data has not been acquired yet.
    bill_output = components["bills"].write_pages(output_dir, component_context)
    publication_manifest = build_publication_manifest(
        root=output_dir,
        protocols=protocols,
        entries=entries,
        abg_mps=abg_mps,
        bill_count=int(bill_output["count"]),
        enrichments=enrichments,
        summary_mode=summary_mode,
        acquisition_attempted=acquisition_attempted,
        development_output=include_dev_view,
        previous_manifest=previous_manifest,
    )
    component_context["publication_domains"] = publication_manifest["domains"]
    abg_output = components["mp-pages"].write_pages(output_dir, component_context)
    print(
        f"abgeordnete: {abg_output['count']} gelistet, "
        f"{abg_output['detail_count']} Profilseiten",
        file=sys.stderr,
    )
    # The archive reads the store, not the reports (A4 slice 1).
    votes_output = write_votes_archive_page(output_dir, votes_archive_rows(database_path), newest_sitting(database_path))
    print(f"abstimmungen: {votes_output['count']} im Archiv", file=sys.stderr)
    # Pages the site no longer builds: an output directory rendered before the
    # cut still holds them, and a rebuild must leave the same tree a fresh one does.
    shutil.rmtree(output_dir / "fakt", ignore_errors=True)
    # Likewise the specimen page of an earlier build with the dev view.
    shutil.rmtree(output_dir / "dev", ignore_errors=True)
    for cut_page in ("api-sitzungen.html", "settings.html"):
        (output_dir / cut_page).unlink(missing_ok=True)
    # The core pages. Each render_* call below owns exactly one output file.
    index_path = output_dir / "index.html"
    pulse_path = output_dir / "puls.html"
    overview_path = output_dir / "overview.html"
    sources_path = output_dir / "sources.html"
    bundestag_path = output_dir / "bundestag.html"
    database_page_path = output_dir / "database.html"
    feature_manifest_path = output_dir / "data" / "features.json"
    feature_manifest_path.write_text(
        json.dumps(publication_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    index_path.write_text(
        render_landing_page(
            entries,
            database_page_href=database_page_href,
            data_stand=data_stand,
            downloads=database_href is not None,
            features=features,
            today=today,
            week=week,
            coverage=coverage,
        ),
        encoding="utf-8",
    )
    pulse_path.write_text(
        render_front_page(
            entries, database_href=database_href, features=features, today=today, week=week,
            vorgang_cache=vorgang_cache,
            sitzungskalender_cache=sitzungskalender.load_cache(output_dir),
            coverage=coverage,
        ),
        encoding="utf-8",
    )
    week_radar_feed.write(
        output_dir, entries, today=today, week=week, vorgang_cache=vorgang_cache, dossier_href_for=dossier_href
    )
    overview_path.write_text(
        render_overview(
            protocols,
            entries,
            bill_count=int(bill_output["count"]),
            database_page_href=database_page_href,
            features=features,
            excluded_sittings=load_coverage_exclusions(output_dir),
        ),
        encoding="utf-8",
    )
    bundestag_path.write_text(bundestag.page(), encoding="utf-8")
    sources_path.write_text(
        render_sources_page(
            entries,
            database_href=database_href,
            database_page_href=database_page_href,
            features=features,
            publication_manifest=publication_manifest,
            coverage=coverage,
        ),
        encoding="utf-8",
    )
    if manifest is not None:
        database_page_path.write_text(
            render_database_page(
                manifest,
                data_base_url=data_base_url,
                mp_lookup=mp_lookup,
                document_numbers=document_numbers,
                bill_slugs=bill_slugs or set(),
                features=features,
            ),
            encoding="utf-8",
        )
    else:
        database_page_path.write_text(
            render_database_unavailable_page(features, reason=data_export_error),
            encoding="utf-8",
        )
    (output_dir / "impressum.html").write_text(impressum.page(operator), encoding="utf-8")
    # Without a manifest the Daten page offers no downloads (no store, a failed
    # export), so the privacy page names no download host either.
    (output_dir / "datenschutz.html").write_text(
        datenschutz.page(operator, data_base_url=data_base_url if manifest is not None else None),
        encoding="utf-8",
    )
    if include_dev_view:
        render_specimen.write(output_dir)
    render_static.prune(output_dir)
    if not include_dev_view:
        publication.validate_publication_directory(output_dir)
    return index_path


# ---------------------------------------------------------------------------
# Update-time enrichment resolution and legacy feature compatibility
#
# The old feature vocabulary remains readable for one release. New configuration
# uses `enrich` / --enrich and affects network-backed acquisition only; the
# publication selection is fixed separately by publication_selection().
# ---------------------------------------------------------------------------


# Accept "a,b", ["a", "b"] and nested lists alike.
def _split_feature_tokens(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [token.strip() for token in value.split(",") if token.strip()]
    if isinstance(value, (list, tuple)):
        tokens: list[str] = []
        for item in value:
            tokens.extend(_split_feature_tokens(item))
        return tokens
    raise FeatureError(f"Ungültige Baustein-Konfiguration: {value!r}")


# Enrichments an online update acquires unless an operator vetoes them. Votes
# are here because a build that silently skips them records every sitting as
# "not requested" and leaves the store without the newest roll calls.
DEFAULT_ENRICHMENTS: tuple[str, ...] = ("votes",)

# Order in which sources speak, lowest first; shown by --explain-config.
ENRICHMENT_PRECEDENCE = (
    "built-in default < features.json < features.local.json < --features-file < "
    "OPEN_PARLAMENT_ENRICHMENTS < --enrich / --vote-scan-pages N > 0; "
    "a veto (--no-votes, --vote-scan-pages 0, a '-votes' entry, legacy 'disable') "
    "beats every default and every layer below it, and --no-votes beats all of them"
)


# Build the final Selection for this run, then let features.resolve() close it
# over dependencies and validate it.
def resolve_from_args(args: argparse.Namespace, *, root: Path) -> EnrichmentSelection:
    """Resolve operator acquisition as one ordered, provenance-carrying stream."""
    current: set[str] = set()
    operations: list[tuple[str, str, str]] = []
    # Ids an operator explicitly switched off. A default never re-adds one; a
    # later explicit add lifts the veto again (later layers win).
    vetoed: set[str] = set()

    def validate_id(value: str, source: str) -> tuple[str, ...]:
        if value == "all":
            return tuple(ENRICHMENT_REGISTRY)
        if value not in ENRICHMENT_REGISTRY:
            choices = ", ".join(ENRICHMENT_REGISTRY)
            raise FeatureError(
                f"ERROR [invalid-enrichment]: {value!r} from {source}. "
                f"Valid values: {choices}, all. Fix: use --list-capabilities. "
                "Docs: README.md#operator-controls"
            )
        return (value,)

    def veto(token: str, source: str) -> None:
        # A "-id" entry of an enrich list. Unlike the legacy disable key it is
        # validated: a mistyped veto must not silently leave the default on.
        for value in validate_id(token[1:], source):
            remove([value], source)

    def replace(values: Any, source: str) -> None:
        tokens = _split_feature_tokens(values)
        previous = sorted(current)
        current.clear()
        for value in previous:
            operations.append(("overridden", value, source))
        for token in tokens:
            if token.startswith("-"):
                veto(token, source)
                continue
            for value in validate_id(token.lstrip("+"), source):
                current.add(value)
                vetoed.discard(value)
                operations.append(("replace", value, source))

    def add(values: Any, source: str) -> None:
        for token in _split_feature_tokens(values):
            if token.startswith("-"):
                veto(token, source)
                continue
            for value in validate_id(token.lstrip("+"), source):
                current.add(value)
                vetoed.discard(value)
                operations.append(("add", value, source))

    def remove(values: Any, source: str) -> None:
        for token in _split_feature_tokens(values):
            raw = token[1:] if token.startswith("-") else token
            if raw not in ENRICHMENT_REGISTRY:
                continue
            current.discard(raw)
            vetoed.add(raw)
            operations.append(("remove", raw, source))

    def load_config(path: Path, *, replace_enrich: bool) -> None:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise FeatureError(
                f"ERROR [invalid-enrichment-config]: {path}: {exc}. "
                "Fix: use a JSON object with an enrich array. Docs: README.md#operator-controls"
            ) from exc
        if not isinstance(payload, dict):
            raise FeatureError(f"ERROR [invalid-enrichment-config]: {path} must contain a JSON object")
        if "enrich" in payload:
            (replace if replace_enrich else add)(payload["enrich"], str(path))
        if "features" in payload:
            legacy = [token for token in _split_feature_tokens(payload["features"]) if token in ENRICHMENT_REGISTRY or token == "all"]
            replace(legacy, f"{path} (legacy features)")
        add([token for token in _split_feature_tokens(payload.get("enable")) if token in ENRICHMENT_REGISTRY], f"{path} (legacy enable)")
        remove(payload.get("disable"), f"{path} (legacy disable)")

    repository_config = root / "features.json"
    if repository_config.exists():
        load_config(repository_config, replace_enrich=True)
    local_config = root / "features.local.json"
    if local_config.exists():
        load_config(local_config, replace_enrich=True)
    if getattr(args, "features_file", None):
        load_config(Path(args.features_file), replace_enrich=True)

    legacy_env = _split_feature_tokens(os.environ.get("OPEN_PARLAMENT_FEATURES"))
    if legacy_env:
        replace([token for token in legacy_env if token in ENRICHMENT_REGISTRY or token == "all"], "OPEN_PARLAMENT_FEATURES")
    add(os.environ.get("OPEN_PARLAMENT_ENRICHMENTS"), "OPEN_PARLAMENT_ENRICHMENTS")

    if getattr(args, "features", None):
        tokens = [token for token in _split_feature_tokens(args.features) if token in ENRICHMENT_REGISTRY or token == "all"]
        replace(tokens, "--features")
    add([value for value in (getattr(args, "enable", None) or []) if value in ENRICHMENT_REGISTRY], "--enable")
    remove(getattr(args, "disable", None), "--disable")
    if getattr(args, "no_roster", False):
        remove(("mp-roster",), "--no-roster")
    if getattr(args, "no_abgeordnetenwatch", False):
        remove(("aw-profiles",), "--no-abgeordnetenwatch")

    add(getattr(args, "enrich", None), "--enrich")
    scan_pages = getattr(args, "vote_scan_pages", None)
    if scan_pages is not None and scan_pages > 0:
        add(("votes",), "--vote-scan-pages")
    elif scan_pages == 0:
        remove(("votes",), "--vote-scan-pages 0")
    # Defaults come last, so a config file that lists other enrichments (a
    # replacement of the set) cannot silently turn them off. Only a veto can.
    for default in DEFAULT_ENRICHMENTS:
        if default not in current and default not in vetoed:
            current.add(default)
            operations.append(("add", default, "default"))
    # --no-votes is the operator's last word: it beats --enrich votes and
    # --vote-scan-pages N > 0 given on the same command line.
    if getattr(args, "no_votes", False):
        remove(("votes",), "--no-votes")
    return EnrichmentSelection(frozenset(current), tuple(operations))


# Mirror the resolved selection back onto the argparse namespace, so the parts of
# the pipeline that still read the old flags stay consistent with it. Disabling
# "votes" this way also skips the (slow) roll-call scraping.
def apply_to_args(args: argparse.Namespace, selection: EnrichmentSelection) -> None:
    args.no_roster = "mp-roster" not in selection
    args.no_abgeordnetenwatch = "aw-profiles" not in selection
    if "votes" in selection:
        default_pages = BACKFILL_VOTE_SCAN_PAGES if getattr(args, "backfill_incomplete", False) else 30
        args.vote_scan_pages = default_pages if getattr(args, "vote_scan_pages", None) is None else args.vote_scan_pages
    else:
        args.vote_scan_pages = 0


def warn_deprecated_feature_configuration(args: argparse.Namespace, *, root: Path) -> None:
    """Keep old commands working for one release while teaching the new model."""
    used = []
    if getattr(args, "features", None):
        used.append("--features")
    if getattr(args, "enable", None):
        used.append("--enable")
    if getattr(args, "disable", None):
        used.append("--disable")
    if os.environ.get("OPEN_PARLAMENT_FEATURES"):
        used.append("OPEN_PARLAMENT_FEATURES")
    if getattr(args, "no_roster", False):
        used.append("--no-roster")
    if getattr(args, "no_abgeordnetenwatch", False):
        used.append("--no-abgeordnetenwatch")
    config_paths = [root / "features.json", root / "features.local.json"]
    if getattr(args, "features_file", None):
        config_paths.append(Path(args.features_file))
    for path in config_paths:
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, list) or (isinstance(payload, dict) and {"features", "enable", "disable"}.intersection(payload)):
            used.append(path.name)
    if used:
        print(
            "warning: "
            + ", ".join(used)
            + " is deprecated and will be removed in 0.6.0. "
            "Public sections are fixed; use --enrich for optional acquisition, "
            "--summary-mode for AI generation, or --include-dev-view for developer output.",
            file=sys.stderr,
        )


# Capability introspection exits before touching the network or output tree.
def print_capability_table(selection: EnrichmentSelection) -> None:
    print("Feste öffentliche Bereiche")
    print("  Wochenübersicht, Sitzungen, Gesetzesvorhaben, Abgeordnete, Quellen")
    print("\nOptionale Datenerfassung")
    for enrichment_id, enrichment in ENRICHMENT_REGISTRY.items():
        state = "ausgewählt" if enrichment_id in selection else "nicht ausgewählt"
        print(f"  {enrichment_id:<14} {state:<20} {enrichment.rebuild_hint}")
    print("\nKI-Zusammenfassungen")
    print("  --summary-mode reuse|off|auto|required (Standard: reuse)")
    print("\nEntwicklung")
    print("  --include-dev-view (nur mit separatem --output-dir)")


def print_effective_config(selection: EnrichmentSelection, args: argparse.Namespace) -> None:
    print("Effective operator configuration (no network or writes)")
    print(f"summary_mode={getattr(args, 'summary_mode', 'reuse')} source=--summary-mode/default")
    print(f"include_dev_view={str(bool(getattr(args, 'include_dev_view', False))).lower()} source=--include-dev-view/default")
    print(f"precedence={ENRICHMENT_PRECEDENCE}")
    if not selection.ids:
        print("enrichments=(none) source=resolved configuration")
    else:
        for enrichment_id in sorted(selection.ids):
            winners = [source for action, value, source in selection.provenance if value == enrichment_id and action in {"add", "replace"}]
            print(f"enrichment={enrichment_id} source={winners[-1] if winners else 'default'}")
    for action, enrichment_id, source in selection.provenance:
        print(f"operation={action} enrichment={enrichment_id} source={source}")


# ---------------------------------------------------------------------------
# Command line and entry point
# ---------------------------------------------------------------------------


# A leading "scheme:" as a browser reads it: a letter, then letters, digits, "+",
# "-" or "." up to the first colon. A "/" before the colon makes it a path.
_LEADING_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")


# --data-base-url only decides where download links point. Absolute only for
# https://, http:// or a leading /; any other scheme: is a build-time error
# (F3.1) rather than a silently broken or unsafe href, and so is anything a
# browser would read as a different URL than the one named here: a backslash,
# whitespace or control characters (browsers strip or drop them), a query or a
# fragment (the links append a path to the base) and a port that is no number.
def resolve_data_base_url(value: str) -> str:
    # A value with an "@", a query, a fragment or a non-ASCII character (urlsplit
    # quotes the netloc for a full-width at-sign, which is no separator) may hold
    # credentials or a token, which no message may print.
    private = not value.isascii() or any(char in value for char in "@?#")
    shown = "(shown without the value: it may hold credentials or a token)" if private else repr(value)
    # Browsers read a backslash as "/", so "/\host/" leaves the site while
    # urlsplit sees no host and datenschutz.html would name none.
    if "\\" in value:
        raise ValueError(f"--data-base-url {shown} contains a backslash")
    if any(char.isspace() or unicodedata.category(char) in ("Cc", "Cf", "Cs", "Zl", "Zp") for char in value):
        raise ValueError(f"--data-base-url {shown} contains whitespace or a control character")
    if "?" in value or "#" in value:
        raise ValueError(f"--data-base-url {shown} contains a query or fragment; the download links append a path to the base")
    scheme = _LEADING_SCHEME_RE.match(value)
    if scheme and not (scheme.group(1).lower() in ("https", "http") and value[scheme.end():].startswith("//")):
        raise ValueError(
            f"--data-base-url {shown} uses an unsupported scheme; use https://, http://, a leading / or a relative path"
        )
    if scheme or value.startswith("/"):
        # A host part (also a protocol-relative "//host/") must parse and be
        # non-empty: datenschutz.html names it as the download host.
        try:
            parsed = urllib.parse.urlsplit(value)
            host = parsed.hostname
            parsed.port  # a port that is no number or past 65535 raises here
        except ValueError as exc:
            # urlsplit's text can quote the whole netloc, credentials included, so
            # it goes only where the value may show, and the chain drops it too.
            reason = f": {exc}" if not private else ""
            raise ValueError(f"--data-base-url {shown} is not a valid URL{reason}") from None
        if host is None and (value.startswith("//") or not value.startswith("/")):
            raise ValueError(f"--data-base-url {shown} names no host")
        # Every download href would carry them; the value is not echoed.
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("--data-base-url contains credentials (user:password@); remove them")
    return value if value.endswith("/") else value + "/"


# Nothing else notices download links to files no release has: the upload script
# checks only links within the site. A release's files end in its version and lie
# in a folder named data-<version>, so the address and the manifest must agree.
# The address itself is not shown (resolve_data_base_url says why).
def require_release_address(data_base_url: str, tag: object) -> None:
    if not release_version.is_version(tag):
        raise ValueError(
            "--data-base-url needs a data release, but this build describes a local export, whose files are nowhere online. "
            "Add --data-manifest with the release's datenstand.json, or leave the address out (option and "
            "$OPEN_PARLAMENT_DATA_BASE_URL): the pages then offer no downloads"
        )
    folder = release_version.tag_for(tag)
    if not f"/{data_base_url}".endswith(f"/{folder}/"):
        raise ValueError(f"--data-base-url does not end in {folder}/, the folder of the release this build describes")


def is_url(value: str) -> bool:
    return bool(re.match(r"^https?://", value))


# The "Datenfehler melden (GitHub)" footer link may come from a --data-manifest that
# the operator fetched from elsewhere, so it gets the same scheme discipline
# as --data-base-url: https://, http://, mailto: or a site-relative path.
_ISSUES_URL_RE = re.compile(r"^(https?://|mailto:|/)")


def safe_issues_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    return value if _ISSUES_URL_RE.match(value) else None


def issues_link_label(url: str) -> str:
    """The footer link text: "(GitHub)" only for an https://github.com URL, as
    --data-issues-url also takes a mailto: address or a site-relative path."""
    try:
        parts = urllib.parse.urlsplit(url)
        github = parts.scheme == "https" and parts.hostname == "github.com"
    except ValueError:
        github = False
    return "Datenfehler melden (GitHub)" if github else "Datenfehler melden"


# What the page and render_site read from a manifest. A --data-manifest
# override is operator input, so a wrong-shaped file fails here with one
# named error instead of a KeyError somewhere inside render_site().
_MANIFEST_REQUIRED: tuple[tuple[str, type | tuple[type, ...]], ...] = (
    ("export_format", int),
    ("tag", str),
    ("generated_at", str),
    ("generation", str),
    ("files", list),
    ("protocols", dict),
    ("tables", list),
    ("relationships", int),
    ("total_rows", int),
    ("votes", dict),
    ("recipes", list),
    ("coverage", dict),
)


# The Daten page shows each recipe's SQL next to its rows and offers it for
# copying, so an override must carry exactly this build's recipes: the rows
# came from the manifest's SQL, and showing any other SQL beside them (local or
# tampered, sqlite3 dot-commands included) would misstate where they came from.
# Titles are display copy the page takes from RECIPES, so they are not compared
# here (recipes_hash does include them: a title edit re-exports DATA.md).
def _manifest_recipe_problems(recipes: list[Any], expected_recipes: tuple[dict[str, Any], ...] = RECIPES) -> list[str]:
    if not all(
        isinstance(r, dict)
        and isinstance(r.get("id"), str)
        and isinstance(r.get("rows"), list)
        and all(isinstance(row, dict) for row in r["rows"])
        and (r.get("empty_reason") is None or isinstance(r.get("empty_reason"), str))
        for r in recipes
    ):
        return ["recipes[] entries need id, rows (a list of objects) and empty_reason (text or null)"]
    problems = []
    by_id = {recipe["id"]: recipe for recipe in expected_recipes}
    for index, recipe in enumerate(recipes):
        local = by_id.get(recipe["id"])
        if local is None:
            problems.append(f"recipes[{index}] id {recipe['id']!r} is not a recipe of this build")
        elif recipe.get("sql") != local["sql"]:
            problems.append(
                f"recipes[{index}] ({recipe['id']}) SQL differs from this build's; export the data with this version of the code"
            )
    ids = [recipe["id"] for recipe in recipes]
    expected = [recipe["id"] for recipe in expected_recipes]
    if not problems and ids != expected:
        problems.append(f"recipes ids {ids} differ from this build's {expected}")
    return problems


# `subject` names the manifest in errors; by default it is the --data-manifest
# argument, the only place an operator supplies one. The exporter passes the
# recipes it ran, which tests may replace; the page checks against this build's.
def validate_manifest(
    manifest: Any, source: str, *, subject: str | None = None, recipes: tuple[dict[str, Any], ...] = RECIPES
) -> dict[str, Any]:
    subject = subject or f"--data-manifest {source}"
    if not isinstance(manifest, dict):
        raise RuntimeError(f"error: {subject} is not a JSON object")
    problems = []
    for key, expected in _MANIFEST_REQUIRED:
        if key not in manifest:
            problems.append(f"missing {key}")
        elif not isinstance(manifest[key], expected) or (expected is int and isinstance(manifest[key], bool)):
            problems.append(f"{key} is not {getattr(expected, '__name__', expected)}")
    files = manifest.get("files")
    if isinstance(files, list):
        if not files:
            problems.append("files is empty")
        for index, entry in enumerate(files):
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not isinstance(entry.get("bytes"), int):
                problems.append(f"files[{index}] needs name and bytes")
                break
            if "/" in entry["name"] or "\\" in entry["name"] or entry["name"] in ("", ".", ".."):
                problems.append(f"files[{index}].name {entry['name']!r} is not a plain file name")
                break
        if files and isinstance(files[0], dict) and not all(k in files[0] for k in ("unpacked_bytes", "sha256")):
            problems.append("files[0] needs unpacked_bytes and sha256")
    generation = manifest.get("generation")
    if isinstance(generation, str) and not re.fullmatch(r"g-[0-9a-f]{12}", generation):
        problems.append(f"generation {generation!r} is not g-<12 hex>")
    for key in ("protocols", "votes", "coverage"):
        value = manifest.get(key)
        if isinstance(value, dict) and key == "protocols" and "count" not in value:
            problems.append("protocols.count missing")
        if isinstance(value, dict) and key == "votes" and not all(k in value for k in ("count", "members")):
            problems.append("votes.count/members missing")
        if isinstance(value, dict) and key == "coverage" and not all(
            k in value for k in ("catalog_count", "dossier_count", "bausteine")
        ):
            problems.append("coverage.catalog_count/dossier_count/bausteine missing")
    if isinstance(manifest.get("tables"), list) and not all(
        isinstance(t, dict) and isinstance(t.get("name"), str) and isinstance(t.get("columns"), list) for t in manifest["tables"]
    ):
        problems.append("tables[] entries need name and columns")
    if isinstance(manifest.get("recipes"), list):
        problems.extend(_manifest_recipe_problems(manifest["recipes"], recipes))
    if manifest.get("export_format") != EXPORT_FORMAT:
        problems.append(f"export_format {manifest.get('export_format')!r} is not the current format {EXPORT_FORMAT}")
    elif isinstance(files, list):
        problems += _manifest_inventory_problems(manifest, files)
    if problems:
        raise RuntimeError(f"error: {subject} is not a usable Daten manifest: " + "; ".join(problems))
    return manifest


# The typed file inventory and the references into it. Every file is named,
# typed and hashed; the recipes and tables point at exactly the CSVs listed.
def _manifest_inventory_problems(manifest: dict[str, Any], files: list[Any]) -> list[str]:
    problems: list[str] = []
    inventory: dict[str, dict[str, Any]] = {}
    kinds: dict[str, list[str]] = {"sqlite": [], "table_csv": [], "recipe_csv": [], "codebook": [], "license": []}
    for index, entry in enumerate(files):
        if not isinstance(entry, dict):
            continue
        name, kind = entry.get("name"), entry.get("kind")
        if not isinstance(name, str) or not EXPORT_FILE_NAME_RE.fullmatch(name):
            problems.append(f"files[{index}].name is not a plain file name")
            continue
        if name in inventory:
            problems.append(f"duplicate files name {name}")
        inventory[name] = entry
        if not isinstance(kind, str) or kind not in kinds:
            problems.append(f"files[{index}].kind unsupported: {kind!r}")
            continue
        kinds[kind].append(name)
        for key in (("bytes", "rows") if kind in ("table_csv", "recipe_csv") else ("bytes",)):
            if type(entry.get(key)) is not int or entry[key] < 0:
                problems.append(f"files[{index}].{key} must be a nonnegative integer")
        if not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            problems.append(f"files[{index}].sha256 must be a SHA-256 hex digest")
    if len(kinds["sqlite"]) != 1 or not files or not isinstance(files[0], dict) or files[0].get("kind") != "sqlite":
        problems.append("files needs exactly one sqlite, first")
    elif type(files[0].get("unpacked_bytes")) is not int or files[0]["unpacked_bytes"] < 0:
        problems.append("files[0].unpacked_bytes must be a nonnegative integer")
    if kinds["codebook"] != ["DATA.md"]:
        problems.append("codebook needs exactly one typed DATA.md")
    if kinds["license"] != [LICENSE_FILE_NAME]:
        problems.append(f"license needs exactly one typed {LICENSE_FILE_NAME}")
    recipe_refs, recipe_ids = set(), set()
    for index, recipe in enumerate(manifest.get("recipes", []) if isinstance(manifest.get("recipes"), list) else []):
        if not isinstance(recipe, dict):
            continue
        recipe_id, reference = recipe.get("id"), recipe.get("file")
        if isinstance(recipe_id, str):
            if recipe_id in recipe_ids:
                problems.append(f"duplicate recipe id {recipe_id}")
            recipe_ids.add(recipe_id)
        if not isinstance(reference, str) or reference not in inventory or inventory[reference].get("kind") != "recipe_csv":
            problems.append(f"recipes[{index}].file needs a recipe_csv reference")
        else:
            if reference in recipe_refs:
                problems.append(f"duplicate recipe_csv reference {reference}")
            recipe_refs.add(reference)
            if isinstance(recipe.get("rows"), list) and inventory[reference].get("rows") != len(recipe["rows"]):
                problems.append(f"recipes[{index}].file rows mismatch")
        columns = recipe.get("columns")
        if not isinstance(columns, list) or not columns or not all(isinstance(name, str) for name in columns) or len(set(columns)) != len(columns):
            problems.append(f"recipes[{index}].columns needs unique column names")
    if set(kinds["recipe_csv"]) != recipe_refs:
        problems.append("dangling recipe_csv inventory entry")
    tables = manifest.get("tables")
    if isinstance(tables, list):
        expected_tables = {table["name"] for table in tables if isinstance(table, dict)
                           and isinstance(table.get("name"), str) and table["name"] not in TABLES_WITHOUT_CSV}
        # Release labels can be supplied independently of asset filenames.
        csv_tables = [name.partition("-")[0] for name in kinds["table_csv"] if name.endswith(".csv.gz")]
        if set(csv_tables) != expected_tables or len(csv_tables) != len(kinds["table_csv"]) or len(csv_tables) != len(expected_tables):
            problems.append("table_csv inventory does not match tables")
    return problems


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-key", help="DIP API key. Prefer DIP_API_KEY for local use.")
    parser.add_argument("--enable", metavar="ID", action="append", default=[], help="Deprecated compatibility alias; use --enrich.")
    parser.add_argument("--disable", metavar="ID", action="append", default=[], help="Deprecated compatibility veto for update enrichments.")
    parser.add_argument("--features", help="Deprecated compatibility selection; published website areas are always included.")
    parser.add_argument("--features-file", type=Path, help="Enrichment JSON file; legacy feature keys are deprecated.")
    parser.add_argument("--list-features", action="store_true", help="Deprecated alias for --list-capabilities.")
    parser.add_argument(
        "--list-capabilities",
        action="store_true",
        help="List fixed public areas, optional acquisitions, summary modes, and developer output; then exit.",
    )
    parser.add_argument(
        "--explain-config",
        action="store_true",
        help="Print effective operator configuration with provenance; then exit without network access or writes.",
    )
    parser.add_argument(
        "--enrich",
        metavar="ID",
        action="append",
        default=[],
        help=(
            "Update-time data enrichment: votes, aw-profiles, mp-roster, mdb-stammdaten, or all; repeatable. "
            "votes is on by default (turn it off with --no-votes). A config file's enrich list "
            "replaces earlier config layers but never removes a default; only a veto does "
            "(see --explain-config for the precedence)."
        ),
    )
    parser.add_argument(
        "--without-stammdaten",
        action="store_true",
        help=(
            "Rebuild the store although no MdB-Stammdaten file is cached and the store was built with one: "
            "every re-filed Stimme goes back under the group its roll-call page lists and the seat counts stay "
            "empty. Without it such a rebuild refuses. A cached file is still used; cannot be combined with "
            "--enrich mdb-stammdaten."
        ),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help=(
            "Acquire only the newest N Bundestag protocols of --protocol-wahlperiode (0 = no cap). "
            "The catalog itself is always fetched whole: completeness is judged against it."
        ),
    )
    parser.add_argument(
        "--detail-limit",
        type=int,
        default=5,
        help="Number of fetched protocols to enrich into detailed dossier pages. Use 0 for every fetched protocol, or -1 for none.",
    )
    parser.add_argument(
        "--document-number",
        action="append",
        default=[],
        help=(
            "Acquire only this protocol, e.g. 21/84 (repeatable). The catalog and every cached dossier "
            "are kept; only the named sittings are refreshed."
        ),
    )
    parser.add_argument(
        "--dossier-document-number",
        action="append",
        default=[],
        help=(
            "Specific protocol document number to generate or regenerate as a dossier "
            "without restricting the catalog. Can be repeated."
        ),
    )
    parser.add_argument("--output-dir", type=Path, default=Path(".context/site"))
    parser.add_argument(
        "--include-dev-view",
        action="store_true",
        help="Include developer-only dossier payloads. Requires a non-public output directory.",
    )
    parser.add_argument(
        "--validate-publication",
        type=Path,
        metavar="DIR",
        help="Validate an existing ordinary publication directory and exit without network access or writes.",
    )
    parser.add_argument(
        "--today",
        type=parse_iso_date_arg,
        default=None,
        help=(
            "Build date for puls.html (YYYY-MM-DD). Default: SOURCE_DATE_EPOCH (UTC) when set, "
            "else the current date. Pin it for reproducible builds."
        ),
    )
    parser.add_argument(
        "--week",
        type=parse_iso_week_arg,
        default=None,
        help="Sitting week for puls.html as ISO YYYY-WW (e.g. 2026-24). Default: the newest dated week.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help=(
            "Render the site only from cached files in OUTPUT_DIR/data. "
            "No DIP, XML, roll-call, abgeordnetenwatch, or LLM API requests are made."
        ),
    )
    parser.add_argument(
        "--fetch-xml",
        action="store_true",
        help=(
            "Download the Plenarprotokoll XML of every cached report that has none in OUTPUT_DIR/data/xml/ "
            "(public bundestag.de files, no API key), then exit. --offline --repersist re-reads Reden and "
            "Beiträge from those files. Reports built before they were kept need this once."
        ),
    )
    parser.add_argument(
        "--repersist",
        action="store_true",
        help=(
            "With --offline: persist every cached report into a fresh SQLite store (roster rows kept) and "
            "swap it in only when all of them persisted, so fixes that derive values at persist time apply "
            "without a network. Reden and Beiträge are first re-read from the cached XML in OUTPUT_DIR/data/xml/ "
            "(see --fetch-xml). Any failure exits 1 and leaves the previous store untouched; a store whose "
            "content would not change (timestamps aside) is left as it is."
        ),
    )
    parser.add_argument(
        "--database-path",
        type=Path,
        help="SQLite graph store path. Defaults to OUTPUT_DIR/data/open-parlament.sqlite.",
    )
    parser.add_argument(
        "--backfill-incomplete",
        action="store_true",
        help=(
            "Acquire exactly the sittings the last build left missing or not fully acquired (the list every build "
            "prints under 'incomplete'), ignoring --limit and --detail-limit. Every other cached dossier is kept."
        ),
    )
    parser.add_argument(
        "--exclude-document-number",
        action="append",
        default=[],
        metavar="DOCUMENT_NUMBER",
        help=(
            "Keep this sitting out of the build (repeatable), whatever the parser says: it is not fetched, "
            "reported or stored. Add a number only after a review of its source: the sitting is recorded in "
            "OUTPUT_DIR/data/coverage-exclusions.json and counted as nicht erfasst (ausgeschlossen). "
            "Every later run, online or offline, keeps a recorded sitting out without the flag. "
            "A source refusal of an unlisted sitting without a cached report still stops the build before the store is replaced. "
            "Needs an online run; a number DIP does not list is refused."
        ),
    )
    parser.add_argument(
        "--exclusion-reason",
        choices=sorted(EXCLUSION_REASONS),
        help="Why the sittings of --exclude-document-number stay out (required with it): " + "; ".join(
            f"{code}: {text}" for code, text in EXCLUSION_REASONS.items()) + ". Recorded with each sitting.",
    )
    parser.add_argument(
        "--exclusion-detail",
        metavar="TEXT",
        help="The defect in one sentence, recorded with each sitting of --exclude-document-number (required with it).",
    )
    parser.add_argument(
        "--include-document-number",
        action="append",
        default=[],
        metavar="DOCUMENT_NUMBER",
        help=(
            "Take this sitting off the exclusion record (repeatable): the run treats it like any other sitting, "
            "and it leaves OUTPUT_DIR/data/coverage-exclusions.json. Needs an online run."
        ),
    )
    parser.add_argument(
        "--person-limit",
        type=int,
        default=0,
        help="Number of distinct person records to fetch for each detailed dossier. Use 0 for all seen person records.",
    )
    parser.add_argument(
        "--summary-mode",
        choices=("reuse", "auto", "required", "off"),
        default="reuse",
        help=(
            "How to handle per-TOP LLM summaries. The default reuses existing summaries "
            "and does not call an LLM API. Use auto or required to regenerate them."
        ),
    )
    parser.add_argument(
        "--refresh-summaries",
        dest="summary_mode",
        action="store_const",
        const="auto",
        help="Regenerate LLM summaries with the configured provider. Equivalent to --summary-mode auto.",
    )
    parser.add_argument(
        "--summary-provider",
        choices=("auto", "anthropic", "gemini"),
        default="auto",
        help="LLM provider for summaries. Auto keeps Anthropic as the default when both provider keys are set.",
    )
    parser.add_argument("--anthropic-api-key", help="Anthropic API key. Prefer ANTHROPIC_API_KEY for local use.")
    parser.add_argument(
        "--gemini-api-key",
        help="Google Gemini API key. Prefer GEMINI_API_KEY or GOOGLE_API_KEY for local use.",
    )
    parser.add_argument(
        "--summary-model",
        help=(
            "Comma-separated provider model IDs to try for summaries. "
            "Defaults depend on --summary-provider."
        ),
    )
    parser.add_argument(
        "--summary-max-calls",
        type=int,
        default=25,
        help="Hard limit for LLM HTTP requests in auto/required mode (default 25; 0 disables calls).",
    )
    parser.add_argument(
        "--summary-timeout",
        type=float,
        default=60,
        help="Timeout in seconds for each summary-provider request (default 60).",
    )
    parser.add_argument(
        "--vote-scan-pages",
        type=int,
        default=None,
        help=(
            "Roll-call list pages scanned per sitting (default 30, with --backfill-incomplete 200: votes are "
            "acquired by default; each scan stops at the sitting's date). "
            "0 turns vote acquisition off, like --no-votes. A sitting whose date lies beyond the "
            "window is recorded as partial (scan_budget_exhausted); raise this to reach older sittings."
        ),
    )
    parser.add_argument(
        "--no-votes",
        action="store_true",
        help="Skip roll-call vote acquisition for this update (cached votes and their state are kept).",
    )
    parser.add_argument(
        "--roll-call-list-id",
        help=(
            "Bundestag roll-call vote filterlist id. "
            f"Defaults to {dip.ROLL_CALL_LIST_ID_ENV} or {dip.DEFAULT_ROLL_CALL_LIST_ID}."
        ),
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=None,
        help=(
            "Delay in seconds between DIP API requests (default 0; with --backfill-incomplete "
            f"{BACKFILL_SLEEP_SECONDS}, so a run of hundreds of sittings stays under DIP's bot protection)."
        ),
    )
    parser.add_argument(
        "--no-abgeordnetenwatch",
        action="store_true",
        help="Deprecated compatibility veto for --enrich aw-profiles.",
    )
    parser.add_argument(
        "--abgeordnetenwatch-cache",
        type=Path,
        help="Cache file for resolved abgeordnetenwatch profiles. Defaults to OUTPUT_DIR/data/abgeordnetenwatch-cache.json.",
    )
    parser.add_argument(
        "--abgeordnetenwatch-sleep",
        type=float,
        default=None,
        help="Minimum delay in seconds between abgeordnetenwatch API requests (default 2.0: its fair-use limit is 30 requests a minute).",
    )
    parser.add_argument(
        "--roster-wahlperiode",
        type=int,
        action="append",
        default=None,
        help=(
            "Legislative period whose full MdB roster is fetched from DIP /person for the Abgeordnete pages "
            f"(repeatable; default every period from {V1_FIRST_WAHLPERIODE} to the catalog's newest). "
            "The Abgeordnete index reads who sits today from the newest roll call, and from the newest "
            "period of this roster only while there is none."
        ),
    )
    parser.add_argument(
        "--protocol-wahlperiode",
        type=int,
        default=0,
        help=(
            "Acquire only sittings of this legislative period: --limit counts its newest protocols, "
            "--backfill-incomplete acquires only its gaps (default 0: every period)."
        ),
    )
    parser.add_argument(
        "--no-roster",
        action="store_true",
        help="Deprecated compatibility veto for --enrich mp-roster.",
    )
    parser.add_argument(
        "--data-base-url",
        default=None,
        help=(
            "Address of the data release the download links point to (or $OPEN_PARLAMENT_DATA_BASE_URL). "
            "It must end in data-<version>/, the version of --data-manifest or --data-tag; "
            "scripts/publish_release.py prints it. Without it the pages offer no downloads. Absolute only "
            "for https://, http:// or a leading /. No credentials, query, fragment or whitespace."
        ),
    )
    parser.add_argument(
        "--data-manifest",
        default=None,
        help=(
            "Path or URL of the datenstand.json the Daten page renders from. Defaults to "
            "OUTPUT_DIR/data/exports/datenstand.json (or $OPEN_PARLAMENT_DATA_MANIFEST). "
            "A URL is an explicit opt-in fetch and is rejected under --offline. While an override is "
            "given the local export is skipped unless --force-export is passed."
        ),
    )
    parser.add_argument(
        "--force-export",
        action="store_true",
        help="Re-run the Daten export even when its inputs are unchanged, or when --data-manifest would skip it.",
    )
    parser.add_argument(
        "--data-tag",
        default=None,
        help=(
            "Tag of the Daten export, which ends every file name of it (default: local). A release tag "
            "(scripts/publish_release.py passes it) also requires a clean, committed checkout."
        ),
    )
    parser.add_argument(
        "--data-license",
        default=None,
        help="Licence string recorded in the Daten manifest (or $OPEN_PARLAMENT_DATA_LICENSE). Default: the short string of LICENSE-DATA.md.",
    )
    parser.add_argument(
        "--operator-file",
        default=None,
        help=(
            "Local JSON file with the operator's name, address, e-mail, hosting and supervisory authority for "
            "impressum.html and datenschutz.html (or $OPEN_PARLAMENT_OPERATOR_FILE). Keep it outside git; "
            "docs/project-documentation.md shows its shape. Without it those values render as marked placeholders; "
            "an empty value is an error, not 'without it'."
        ),
    )
    parser.add_argument(
        "--data-issues-url",
        default=None,
        help="Optional URL for the 'Datenfehler melden' link on the Daten page (or $OPEN_PARLAMENT_DATA_ISSUES_URL); https://, http://, mailto: or a leading / only. docs/project-documentation.md gives the GitHub form URL that pre-fills the page.",
    )
    args = parser.parse_args()
    if args.sleep is None:
        args.sleep = BACKFILL_SLEEP_SECONDS if args.backfill_incomplete else 0.0
    # The tag ends every export file name and is shown as "Release <tag>".
    if args.data_tag is not None and args.data_tag != "local" and not release_version.is_version(args.data_tag):
        parser.error(f"--data-tag {args.data_tag!r} is neither 'local' nor a release version (YYYY.MM.DD[.N]; scripts/publish_release.sh --next-version)")
    # A release tag means "export this release": with another manifest rendered
    # instead, nothing carries the tag, and an older release-tagged export left
    # in OUTPUT_DIR would pass as this one.
    if args.data_tag not in (None, "local") and args.data_manifest:
        parser.error(f"--data-tag {args.data_tag} exports a release; it cannot be combined with --data-manifest, which skips the export")
    if args.vote_scan_pages is not None and args.vote_scan_pages < 0:
        parser.error("--vote-scan-pages must be 0 (off) or a positive number of list pages")
    if args.backfill_incomplete and args.document_number:
        parser.error("--backfill-incomplete cannot be combined with --document-number: it acquires the sittings the last build listed as incomplete")
    if args.repersist and not args.offline:
        parser.error(
            "--repersist re-persists the cached reports and needs --offline; "
            "an online update already rebuilds the store from every cached report"
        )
    if args.backfill_incomplete and args.offline:
        parser.error("--backfill-incomplete needs the network: an --offline build acquires nothing")
    if args.include_document_number and (args.offline or args.fetch_xml):
        parser.error("--include-document-number takes a sitting back into an online build; it cannot be combined with --offline or --fetch-xml")
    if args.exclude_document_number and (args.offline or args.fetch_xml):
        parser.error(
            "--exclude-document-number records a sitting in the exclusion list from an online build; "
            "it cannot be combined with --offline or --fetch-xml, which read the list but never write it"
        )
    if args.exclude_document_number and not (args.exclusion_reason and (args.exclusion_detail or "").strip()):
        parser.error("--exclude-document-number needs --exclusion-reason and --exclusion-detail: the record says why a sitting is missing")
    if (args.exclusion_reason or args.exclusion_detail) and not args.exclude_document_number:
        parser.error("--exclusion-reason and --exclusion-detail only describe the sittings of --exclude-document-number")
    both = {normalized_document_number(n) for n in args.include_document_number} & {
        normalized_document_number(n) for n in args.exclude_document_number
    }
    if both:
        parser.error(f"--exclude-document-number and --include-document-number both name {', '.join(sorted(both))}")
    if args.fetch_xml and (args.offline or args.repersist or args.backfill_incomplete):
        parser.error(
            "--fetch-xml downloads the missing XML files and exits; run --offline --repersist as a second command"
        )
    if args.offline and args.data_manifest and is_url(args.data_manifest):
        parser.error(f"--offline cannot fetch --data-manifest {args.data_manifest} over the network; pass a local path")
    return args


def data_manifest_source(args: argparse.Namespace) -> str | None:
    return getattr(args, "data_manifest", None) or os.environ.get("OPEN_PARLAMENT_DATA_MANIFEST")


# Dossiers are written before run_data_pipeline produces the manifest that every
# other page's "Daten" link keys on, so their footer predicts it from the
# export's own condition: a manifest override, or a persisted store to export.
# The one miss is an export that raises DataExportUnavailable (old SQLite);
# database.html is then the fallback page, which says exactly that.
def dossier_database_page_href(args: argparse.Namespace, database_path: Path) -> str | None:
    if data_manifest_source(args) or database_path.exists():
        return "../database.html"
    return None


# The operator file (O1 A): name, postal address, e-mail and hosting details
# for impressum.html and datenschutz.html, from a local JSON file outside git.
# The keys below, flattened with a dot for the nested objects, are also the
# data-operator-missing field names.
OPERATOR_FIELDS = ("name", "street", "postal_code", "city", "email")
OPERATOR_OBJECTS = {
    "hosting": ("provider", "address", "privacy_url", "log_retention"),
    "supervisory_authority": ("name", "url"),
}
OPERATOR_URL_FIELDS = ("hosting.privacy_url", "supervisory_authority.url")
OPERATOR_MAX_LENGTH = 300
# A real operator file is under 1 KiB; the cap keeps a wrong path (a log, a
# database, /dev/zero) from filling memory.
OPERATOR_FILE_MAX_BYTES = 64 * 1024
# "?", "&", "%" and "=" stay out of the local part: the address becomes a mailto:
# link, where they would add header parameters (?cc=, &bcc=) or escapes.
_OPERATOR_EMAIL_RE = re.compile(r"[^@\s<>\"'(),;:\\\[\]?&%=]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+")


class OperatorFileError(ValueError):
    """The operator file is unreadable or malformed; the message names the path."""


def _operator_url(value: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(value)
        host = parsed.hostname
        render_href(value)  # what the page refuses to link, the file may not hold
    except ValueError:  # "https://[::1" and other malformed hosts
        return False
    return (
        parsed.scheme == "https" and bool(host) and not parsed.username and not parsed.password
        and not re.search(r"\s", value)
    )


def load_operator(path: Path) -> dict[str, str]:
    """The operator's values, flattened (``hosting.provider``); absent fields
    are left out and render as placeholders. Raises OperatorFileError. No
    message echoes a value from the file."""

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        # The last of two equal keys would silently win (a pasted-twice email).
        seen: set[str] = set()
        for key, _value in pairs:
            if key in seen:
                raise OperatorFileError(f"--operator-file {path}: the field {key!r} appears twice")
            seen.add(key)
        return dict(pairs)

    try:
        # stat first: opening a FIFO would block, and /dev/zero never ends.
        if not stat_module.S_ISREG(path.stat().st_mode):
            raise OperatorFileError(f"--operator-file {path} is not a regular file")
        with path.open("rb") as handle:
            data = handle.read(OPERATOR_FILE_MAX_BYTES + 1)
        if len(data) > OPERATOR_FILE_MAX_BYTES:
            raise OperatorFileError(f"--operator-file {path} is larger than {OPERATOR_FILE_MAX_BYTES // 1024} KiB")
        raw = json.loads(data.decode("utf-8"), object_pairs_hook=no_duplicates)
    except OperatorFileError:
        raise
    except OSError as exc:
        raise OperatorFileError(f"--operator-file {path} cannot be read: {exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise OperatorFileError(f"--operator-file {path} is not UTF-8: {exc.reason} at byte {exc.start}") from exc
    except json.JSONDecodeError as exc:
        raise OperatorFileError(f"--operator-file {path} is not valid JSON: {exc.msg} (line {exc.lineno})") from exc
    except ValueError as exc:  # an integer past Python's 4300-digit limit
        raise OperatorFileError(f"--operator-file {path} is not valid JSON: {exc}") from exc
    except RecursionError as exc:
        raise OperatorFileError(f"--operator-file {path} is nested too deeply") from exc
    if not isinstance(raw, dict):
        raise OperatorFileError(f"--operator-file {path} must hold a JSON object, not {type(raw).__name__}")
    known = set(OPERATOR_FIELDS) | set(OPERATOR_OBJECTS)
    unknown = sorted(str(key) for key in raw if key not in known)
    if unknown:
        raise OperatorFileError(f"--operator-file {path}: unknown field(s) {', '.join(unknown)}")
    values: dict[str, Any] = {field: raw[field] for field in OPERATOR_FIELDS if field in raw}
    for name, fields in OPERATOR_OBJECTS.items():
        if name not in raw:
            continue
        if not isinstance(raw[name], dict):
            raise OperatorFileError(f"--operator-file {path}: {name} must be an object with {', '.join(fields)}")
        extra = sorted(str(key) for key in raw[name] if key not in fields)
        if extra:
            raise OperatorFileError(f"--operator-file {path}: unknown field(s) {', '.join(f'{name}.{key}' for key in extra)}")
        values.update({f"{name}.{field}": raw[name][field] for field in fields if field in raw[name]})
    operator: dict[str, str] = {}
    for field, value in values.items():
        if not isinstance(value, str):
            raise OperatorFileError(f"--operator-file {path}: {field} must be a string")
        value = value.strip()
        if not value:
            continue  # an empty value is a missing one
        if len(value) > OPERATOR_MAX_LENGTH:
            raise OperatorFileError(f"--operator-file {path}: {field} is longer than {OPERATOR_MAX_LENGTH} characters")
        # Cs: a lone surrogate from a JSON escape cannot be written as UTF-8.
        if any(unicodedata.category(char) in ("Cc", "Cf", "Cs", "Zl", "Zp") for char in value):
            raise OperatorFileError(f"--operator-file {path}: {field} contains a control character")
        if field == "email" and not _OPERATOR_EMAIL_RE.fullmatch(value):
            raise OperatorFileError(f"--operator-file {path}: email is not an e-mail address")
        if field in OPERATOR_URL_FIELDS and not _operator_url(value):
            raise OperatorFileError(f"--operator-file {path}: {field} must be an https:// URL without credentials")
        operator[field] = value
    return operator


# CLI > env; neither set means no operator data (placeholders). A path that
# is set but cannot be read stops the build (D3 A): a typo must not publish an
# Impressum without its address. Set to an empty value stops it too: an unset CI
# secret expands to "", and "not set" would build placeholder legal pages with
# exit 0, so only None counts as not set.
def resolve_operator(args: argparse.Namespace) -> dict[str, str] | None:
    raw = getattr(args, "operator_file", None)
    source = "--operator-file"
    if raw is None:
        raw = os.environ.get("OPEN_PARLAMENT_OPERATOR_FILE")
        source = "$OPEN_PARLAMENT_OPERATOR_FILE"
    if raw is None:
        return None
    if not str(raw).strip():
        raise OperatorFileError(
            f"{source} is set but empty (an unset CI secret expands to nothing). "
            "Fix: name the operator file, or unset it for placeholder pages"
        )
    return load_operator(Path(raw))


# The default --data-license: the blockquote under "## Short string" in
# LICENSE-DATA.md, so the string is written once.
def default_license_text() -> str:
    path = REPO_ROOT / CODEBOOK_INPUT_FILES["license"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"default licence string: cannot read {path}: {exc}") from exc
    try:
        return license_short_string(text, str(path))
    except RuntimeError as exc:
        raise RuntimeError(f"{exc}; pass --data-license") from exc


def license_short_string(text: str, source: str = CODEBOOK_INPUT_FILES["license"]) -> str:
    """The blockquote under "## Short string" of a LICENSE-DATA.md text; raises
    RuntimeError naming ``source`` when there is none."""
    section = re.search(r"^## Short string[ \t]*\n(.*?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL)
    quoted = [line[1:].strip() for line in section.group(1).splitlines() if line.startswith(">")] if section else []
    short = " ".join(part for part in quoted if part)
    if not short:
        raise RuntimeError(f'default licence string: {source} has no blockquote under "## Short string"')
    return short


# CLI > env > default, read in the layer that actually runs the build (not in
# parse_args itself), per the DX addendum. getattr() throughout: main() must
# keep working against the pre-existing test stub that mocks parse_args() with
# a bare SimpleNamespace lacking these attributes.
def resolve_data_export_options(args: argparse.Namespace) -> tuple[str | None, str | None, str, str | None]:
    base_url_raw = getattr(args, "data_base_url", None) or os.environ.get("OPEN_PARLAMENT_DATA_BASE_URL") or None
    manifest_raw = data_manifest_source(args)
    license_text = getattr(args, "data_license", None) or os.environ.get("OPEN_PARLAMENT_DATA_LICENSE") or default_license_text()
    issues_url = getattr(args, "data_issues_url", None) or os.environ.get("OPEN_PARLAMENT_DATA_ISSUES_URL")
    issues_url = (issues_url or "").strip() or None
    if issues_url and safe_issues_url(issues_url) is None:
        raise ValueError(f"--data-issues-url {issues_url!r} must start with https://, http://, mailto: or /")
    return base_url_raw, manifest_raw, license_text, issues_url


# A release tag means "export this release": a manifest override skips the export,
# so nothing would carry the tag. (--data-manifest with a tag is refused by
# parse_args; the variable is only read here.)
def refuse_release_beside_manifest_override(tag: str, manifest_raw: str | None) -> None:
    if tag != "local" and manifest_raw:
        raise RuntimeError(f"--data-tag {tag} exports a release, but $OPEN_PARLAMENT_DATA_MANIFEST skips the export; unset it")


# What run_data_pipeline would refuse about the data options, asked at the head of
# main() so a typo in --data-base-url, --data-issues-url or the tag ends the run
# before a whole online update is spent. getattr() throughout, as in
# resolve_data_export_options.
def validate_data_export_options(args: argparse.Namespace) -> None:
    base_url_raw, manifest_raw, _license_text, _issues_url = resolve_data_export_options(args)
    tag = getattr(args, "data_tag", None) or "local"
    refuse_release_beside_manifest_override(tag, manifest_raw)
    if base_url_raw:
        data_base_url = resolve_data_base_url(base_url_raw)
        if not manifest_raw:  # run_data_pipeline asks once the manifest is read
            require_release_address(data_base_url, tag)


# The cited build revision of this checkout (scripts/build_revision.py): a
# 12-digit commit id, <commit>-dirty-<hash> when tracked files differ from it,
# <commit>-unverified[-<hash>] when git could not say. Untracked files are not
# counted; a release export checks its authored inputs separately.
def resolve_commit() -> str | None:
    return build_revision.resolve_commit(REPO_ROOT)


# D1A/D3A: the Fakt der Woche engine sits between the finalised store and the
# export. It runs on every build, online and --offline, computes every fact in
# memory and writes the three tables only when they changed - so an --offline
# rebuild of an unchanged store leaves the store's mtime alone and the export's
# skip rule still holds. A metric whose SQL raises a FactsError aborts the
# build naming the metric (FactsError is a RuntimeError, which main() reports).
def run_facts_engine(
    database_path: Path,
    entries: list[dict[str, Any]],
    catalog: facts.SittingCatalog | None,
    today: date | None = None,
    *,
    stamp: StoreStamp | None = None,
) -> dict[str, Any]:
    """Compute the facts for a store no rebuild staged in this build. They are
    computed read-only; a changed snapshot is written into a staged copy that
    replaces the store, so the published store never has a write (or SQLite's
    rollback journal) beside it. ``stamp`` is the store ``entries`` were read
    beside: another one in its place raises StoreReplacedError."""
    database_path = Path(database_path).resolve()
    with registry.writer_lock(database_path):
        if stamp is not None:
            stamp.require_unchanged()
        store = facts.open_readonly(database_path)
        try:
            pulse_store.require_build_store(store, database_path)
            pulse_store.require_current_schema(store)
            report = facts.compute_and_store(
                store,
                facts.ALL_REGISTRY,
                facts.completeness_from_entries(entries),
                catalog=catalog,
                built=facts.built_sources(store),
                today=today,
                write=lambda snapshot: _write_facts_staged(database_path, snapshot),
            )
        finally:
            store.close()
        if stamp is not None:
            stamp.renew()
        return report


def _write_facts_staged(database_path: Path, snapshot: Mapping[str, list[list[Any]]]) -> None:
    """``facts.write_snapshot`` into a staged copy of the store, checked and
    swapped in; the caller holds the writer lock."""
    temp_path = _staged_store_path(database_path)
    try:
        source = facts.open_readonly(database_path)
        staged = pulse_store.connect(temp_path)
        try:
            source.backup(staged)
            facts.write_snapshot(staged, snapshot)
            staged.commit()
            if staged.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("facts: the staged store failed integrity_check")
        finally:
            staged.close()
            source.close()
        _replace_store(database_path, temp_path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


# Runs the export step (unless the store does not exist) and
# resolves which manifest the Daten page renders from: the manifest this build
# just wrote, or an explicit --data-manifest override (local file or, outside
# --offline, a URL). Bills are collected once here for the coverage numbers
# and link resolution; render_site's own bills component re-collects them to
# write the actual bill pages.
def run_data_pipeline(
    *,
    args: argparse.Namespace,
    output_dir: Path,
    database_path: Path,
    entries: list[dict[str, Any]],
    protocols: list[dict[str, Any]],
    abg_mps: list[dict[str, Any]],
    mp_lookup: dict[str, str],
    catalog: facts.SittingCatalog | None,
    facts_report: dict[str, Any] | None = None,
    stamp: StoreStamp | None = None,
) -> tuple[dict[str, Any] | None, str | None, set[str], str | None]:
    base_url_raw, manifest_raw, license_text, issues_url = resolve_data_export_options(args)
    data_base_url = resolve_data_base_url(base_url_raw) if base_url_raw else None
    tag = getattr(args, "data_tag", None) or "local"
    # Before the facts engine writes its tables: a refusal here wastes nothing.
    refuse_release_beside_manifest_override(tag, manifest_raw)
    refuse_release_with_unlisted_dip_typed_reden(tag, entries)
    bills = collect_bill_pages(entries, mp_lookup)
    bill_slugs = {bill["slug"] for bill in bills}
    readiness = derive_feature_readiness(entries, abg_mps, bill_count=len(bills))

    # Before the export: the engine writes the store the export hashes and
    # copies (the export itself leaves the facts tables out). A rebuild in this
    # build already computed them for the same entries, catalog and date and
    # hands over its report; only ``None`` (no rebuild ran) computes them here.
    if database_path.exists():
        if facts_report is None:
            facts_report = run_facts_engine(
                database_path,
                entries,
                catalog,
                today=resolve_today(getattr(args, "today", None)),
                stamp=stamp,
            )
        for line in format_incomplete_report(
            facts_report,
            output_dir=output_dir,
            catalog_protocols=protocols,
            vote_scan_pages=30 if getattr(args, "vote_scan_pages", None) is None else int(args.vote_scan_pages),
        ):
            print(line, file=sys.stderr)

    manifest: dict[str, Any] | None = None
    data_export_error: str | None = None
    force_export = bool(getattr(args, "force_export", False))
    # A --data-manifest override replaces whatever this build would export, so
    # the export only runs when its result is used or explicitly forced.
    if manifest_raw and not force_export:
        print("export: skipped (--data-manifest overrides the manifest; pass --force-export to export anyway)", file=sys.stderr)
    elif database_path.exists():
        exports_dir = output_dir / "data" / "exports"
        if stamp is not None:
            stamp.require_unchanged()  # with ``facts_report`` handed in, nothing above has looked
        try:
            manifest = export_distribution_data(
                database_path,
                exports_dir,
                mp_lookup=mp_lookup,
                readiness=readiness,
                catalog_count=len(protocols),
                dossier_count=len(entries),
                excluded_sittings=load_coverage_exclusions(output_dir),
                license_text=license_text,
                issues_url=issues_url,
                tag=tag,
                commit=resolve_commit(),
                force=force_export,
            )
        except DataExportUnavailable as exc:
            if tag != "local":
                raise RuntimeError(f"release {tag} was not exported: {exc}") from exc
            data_export_error = str(exc)
            print(f"error: {exc}", file=sys.stderr)
    elif tag != "local":
        raise RuntimeError(f"release {tag} was not exported: there is no store at {database_path}")

    if manifest_raw:
        if is_url(manifest_raw):
            manifest = validate_manifest(load_remote_manifest(manifest_raw), manifest_raw)
        else:
            manifest = validate_manifest(json.loads(Path(manifest_raw).read_text(encoding="utf-8")), manifest_raw)
    if manifest is not None and data_base_url is not None:
        require_release_address(data_base_url, manifest["tag"])
    return manifest, data_export_error, bill_slugs, data_base_url


# Entry point: run the whole build and print the path of the generated
# index.html on stdout (everything else this script says goes to stderr).
#
# Two paths through this function:
#   --offline -> render from the cached JSON in OUTPUT_DIR/data only, no network
#   default   -> fetch from DIP, build dossiers, persist, then render
def open_checked_store(database_path: Path) -> sqlite3.Connection:
    """The build store opened read-only after the refusals every read path shares:
    a distribution copy (``require_build_store``) and an old schema. The
    connection is closed again when one raises."""
    store = facts.open_readonly(database_path)
    try:
        pulse_store.require_build_store(store, database_path)
        pulse_store.require_current_schema(store)
    except BaseException:
        store.close()
        raise
    return store


def main() -> int:
    try:
        return _build()
    except StoreReplacedError as exc:
        print(f"ERROR [store replaced]: {exc}", file=sys.stderr)
    except registry.RegistryError as exc:  # another writer holds the lock, or it cannot be taken
        print(f"error: {exc}", file=sys.stderr)
    return 1


def _build() -> int:
    # Reads .env so DIP_API_KEY and the LLM keys can live outside the shell.
    dip.load_local_env()
    args = parse_args()
    args.include_dev_view = bool(getattr(args, "include_dev_view", False))
    args.summary_mode = getattr(args, "summary_mode", "reuse")
    # The reviewed list is read and checked before any sitting is touched: a
    # malformed file stops the run here, never halfway through a build.
    try:
        reviewed_units.load()
    except reviewed_units.ReviewedUnitsError as exc:
        print(f"ERROR [reviewed-units]: {exc}. Fix: repair scripts/reviewed_units.json (docs/adr/0005-withhold-refused-reden.md), then re-run.", file=sys.stderr)
        return 1
    # Likewise the reviewed vote links, whose drops and flags act at persist.
    try:
        reviewed_vote_links.in_force()
    except reviewed_vote_links.ReviewedVoteLinksError as exc:
        print(f"ERROR [reviewed-vote-links]: {exc}. Fix: repair scripts/reviewed_vote_links.json (docs/plans/vote-pr-c.md, section 4), then re-run.", file=sys.stderr)
        return 1
    # And the corrected end times: a malformed file must not count as a refusal of every sitting.
    try:
        reviewed_end_times.in_force()
    except reviewed_end_times.ReviewedEndTimesError as exc:
        print(f"ERROR [reviewed-end-times]: {exc}. Fix: repair scripts/reviewed_end_times.json (docs/plans/cut-protocols.md, step 3b), then re-run.", file=sys.stderr)
        return 1

    if getattr(args, "validate_publication", None):
        try:
            publication.validate_publication_directory(args.validate_publication)
        except publication.PublicationStateError as exc:
            print(f"ERROR [invalid-publication]: {exc}", file=sys.stderr)
            return 1
        print(f"validated: {args.validate_publication}")
        return 0

    if getattr(args, "fetch_xml", False):
        if not coverage_exclusions_readable(args.output_dir):
            return 1
        output_dir = args.output_dir
        try:
            entries = without_recorded_exclusions(output_dir, load_existing_detail_entries(output_dir, load_cached_protocols(output_dir)))
        except CachedReportError as exc:
            print(f"ERROR [cached input]: {exc}. {fix_sentence(cached_report_fix(exc))}", file=sys.stderr)
            return 1
        fetched, failed = fetch_missing_xml(output_dir, entries, pacer=dip.XmlPacer())
        print(f"fetch-xml: {fetched} fetched, {failed} failed, {len(entries) - fetched - failed} already cached", file=sys.stderr)
        if not failed:
            print("fetch-xml: next, run --offline --repersist to re-read Reden and Beiträge from it.", file=sys.stderr)
        return 1 if failed else 0

    # Resolve update-time enrichments before doing any network work.
    root = REPO_ROOT
    try:
        enrichments = resolve_from_args(args, root=root)
    except FeatureError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if getattr(args, "without_stammdaten", False) and "mdb-stammdaten" in enrichments:
        print("error: --without-stammdaten rebuilds without the MdB-Stammdaten and --enrich mdb-stammdaten fetches them; "
              "pass one of the two", file=sys.stderr)
        return 2
    if getattr(args, "list_features", False):
        print("warning: --list-features is deprecated; use --list-capabilities. Removal: 0.6.0.", file=sys.stderr)
        print_capability_table(enrichments)
        return 0
    if getattr(args, "list_capabilities", False):
        print_capability_table(enrichments)
        return 0
    if getattr(args, "explain_config", False):
        warn_deprecated_feature_configuration(args, root=root)
        print_effective_config(enrichments, args)
        return 0
    # Every path below reads the hand-editable exclusion record (D2); a typo in
    # it stops here, naming the file and its shape. The listing and
    # --explain-config modes above do not read it, so it does not block them.
    if not coverage_exclusions_readable(args.output_dir):
        return 1
    # Everything below renders pages: --validate-publication, the listing modes
    # and --fetch-xml have returned, so a stale $OPEN_PARLAMENT_OPERATOR_FILE
    # does not block them. A mistyped operator path stops here, naming the path,
    # and so does a bad data option, not after the fetch and the persist.
    try:
        operator = resolve_operator(args)
    except OperatorFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        validate_data_export_options(args)
    except (ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    warn_deprecated_feature_configuration(args, root=root)
    apply_to_args(args, enrichments)
    features = publication_selection()
    if args.include_dev_view and args.output_dir.resolve() == Path(".context/site").resolve():
        print(
            "ERROR [unsafe-dev-output]: --include-dev-view cannot write to the ordinary publication directory. "
            "Fix: add --output-dir .context/site-dev. Docs: README.md#developer-output",
            file=sys.stderr,
        )
        return 2
    # The puls.html clock is resolved once, before any file is written, so a bad
    # SOURCE_DATE_EPOCH fails here and both render paths share one value. Tests
    # stub parse_args with a bare namespace, hence getattr.
    pulse_week = getattr(args, "week", None)
    try:
        build_today = resolve_today(getattr(args, "today", None))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    # Import addon modules only after this module and the renderer are fully loaded.
    components = {
        component.feature.id: component
        for component in feature_loader.load(features, include_dev_view=args.include_dev_view)
    }

    # Every visitor-facing output directory exists in every publication.
    output_dir = args.output_dir
    (output_dir / "protocols").mkdir(parents=True, exist_ok=True)
    (output_dir / "data").mkdir(parents=True, exist_ok=True)
    if "bills" in features:
        (output_dir / "bills").mkdir(parents=True, exist_ok=True)
    if "mp-pages" in features:
        (output_dir / "abgeordnete").mkdir(parents=True, exist_ok=True)
    database_path = args.database_path or output_dir / sqlite_open.STORE_RELATIVE
    # Before the first cache, catalog or report is read: every write below checks
    # that the store these reads belong to is still the one in place.
    stamp = StoreStamp(database_path, output_dir)
    # The Vorgang cache the Politikfelder are derived from, loaded once per
    # build; an online build fills it before it persists.
    try:
        vorgang_cache = politikfelder.load_cache(output_dir)
        # The Antrag texts a vote's "Worum es geht" quotes ride along in memory.
        vorgang_cache[antrag_text.CACHE_NAMESPACE] = antrag_text.load_cache(output_dir)
    except politikfelder.CacheLoadError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # Explicit replay upgrades an old schema. Store consumers, including the
    # offline render, require current persisted rules; an online rebuild can
    # repair the rules from accepted source inputs.
    if not getattr(args, "repersist", False) and database_path.exists():
        previous = None
        try:
            # Opening is inside: a directory or an unreadable file at the store
            # path fails here (or at the first query), not as a traceback.
            previous = open_checked_store(database_path)
            if args.offline:
                pulse_store.require_current_speech_rules(previous)
                # The render applies the corrections file to the pages without a
                # reconcile, so an applied partition missing from it stops here.
                registry.require_applied_partitions(previous)
        except sqlite3.Error as exc:
            print(f"error: the store {database_path} cannot be read ({exc}); it is left as it is", file=sys.stderr)
            return 1
        except (RuntimeError, registry.RegistryError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        finally:
            if previous is not None:
                previous.close()

    # --- offline render ----------------------------------------------------
    # Re-render every page from what is already on disk. Useful for iterating on
    # the HTML/CSS in this file without spending API calls or waiting on DIP.
    if args.offline:
        protocols = load_cached_protocols(output_dir)
        if not protocols:
            print(
                f"error: No cached protocols found in {output_dir / 'data'}. "
                "Run an online update first.",
                file=sys.stderr,
            )
            return 1

        # --repersist: apply what persist derives from the cached reports (the
        # render alone never does). All or nothing: any failure leaves the
        # previous store untouched and the run stops before anything is rendered.
        cached_entries: list[dict[str, Any]] | None = None
        rebuilt_facts: dict[str, Any] | None = None
        if getattr(args, "repersist", False):
            try:
                cached_entries, rebuilt = repersist_cached_reports(
                    output_dir, database_path, protocols, preserve_roster=True,
                    today=resolve_today(getattr(args, "today", None)),
                    vorgang_cache=vorgang_cache,
                    without_stammdaten=getattr(args, "without_stammdaten", False),
                    stamp=stamp,
                )
            except derive.SprechrolleError as exc:
                print(exc, file=sys.stderr)
                return 1
            except CachedReportError as exc:
                print(
                    f"ERROR [repersist]: {exc}. The previous store is untouched. "
                    + (f"{fix_sentence(exc.fix)} " if exc.fix else f"{cached_report_fix(exc)}, or repair the report in place; then re-run. ")
                    + "Docs: README.md#re-persist-the-cached-reports",
                    file=sys.stderr,
                )
                return 1
            except DatabaseRebuildError as exc:
                print(
                    f"ERROR [repersist]: {exc}. The previous store is untouched. "
                    "Fix: resolve the cause named above (a missing cached report is restored, not deleted), then re-run. "
                    "Docs: docs/stable-ids.md",
                    file=sys.stderr,
                )
                return 1
            rebuilt_facts = rebuilt.facts_report
            print(
                f"repersist: {len(cached_entries)} cached reports persisted; "
                + ("store replaced" if rebuilt.replaced else "store content unchanged, file kept"),
                file=sys.stderr,
            )

        if cached_entries is None:
            try:
                cached_entries = without_recorded_exclusions(output_dir, load_existing_detail_entries(output_dir, protocols))
            except CachedReportError as exc:
                print(f"ERROR [cached input]: {exc}. {fix_sentence(cached_report_fix(exc))}", file=sys.stderr)
                return 1
            warn_unparsed_reports(cached_entries)
            # The store may have been rebuilt without writing these reports back
            # (validate_store_gate --persist-only): the panels must match it, so
            # they are filed from the file the store was built with, read once.
            try:
                cached_stammdaten = read_cached_stammdaten(database_path)
            except derive.StammdatenError as exc:
                print(f"ERROR [cached input]: The cached MdB-Stammdaten cannot be read: {exc}. "
                      "Fix: refresh the file with --enrich mdb-stammdaten, or remove it and rebuild the store "
                      "with --offline --repersist --without-stammdaten; then re-run.", file=sys.stderr)
                return 1
            mismatch = stammdaten_store_mismatch(database_path, cached_stammdaten)
            if mismatch:
                print(f"ERROR [cached input]: {mismatch}", file=sys.stderr)
                return 1
            try:
                refile_entries_from(cached_entries, cached_stammdaten)
            except DatabaseRebuildError as exc:
                print(f"ERROR [cached input]: {exc}. Fix: refresh the file with --enrich mdb-stammdaten, or remove it "
                      "and rebuild the store with --offline --repersist --without-stammdaten; then re-run.", file=sys.stderr)
                return 1
        # --week must name a week with a cached dossier (the catalog lists every
        # protocol back to 1949; only dossiers can be rendered). Check it before
        # any dossier page is regenerated so a typo leaves the output untouched.
        if reject_unknown_week(pulse_week, [entry["report"].get("protocol") or {} for entry in cached_entries]):
            return 2
        # F7 (A4): the pages read the store, so an offline render needs one;
        # --repersist has just built it. Refused before any page or store is
        # written; the output directories already exist, and the cache loads
        # above may have moved a corrupt cache aside. A lost store is restored,
        # not rebuilt: a rebuild allocates person keys anew and, with no store to
        # carry it over, keeps no MdB roster (_read_roster_rows).
        if not database_path.exists():
            print(
                f"error: no store at {database_path}; the offline render reads it. "
                "Fix: if a store was there before, restore it from a backup (docs/stable-ids.md, \"Backup and recovery\"): "
                "a rebuilt store issues its person keys anew, so person keys and page URLs can change. "
                "Otherwise build one: --offline --repersist builds it from the cached reports without the MdB roster; "
                "an online update with --enrich mp-roster fetches the roster too.",
                file=sys.stderr,
            )
            return 1

        abg_mps: list[dict[str, Any]] = []
        mp_lookup: dict[str, str] = {}
        # The MP pages are read out of the existing store; the roster fetch is
        # skipped because it would need the network. Read only: the published
        # store is written by a staged rebuild alone.
        store = open_checked_store(database_path)
        try:
            coverage_gap = store_coverage_gap(store, cached_entries, excluded=recorded_exclusions(output_dir))
            if coverage_gap:
                print(f"error: {coverage_gap} {CONCURRENT_UPDATE_NOTE}", file=sys.stderr)
                return 1
            if "mp-pages" in features:
                component_context = {
                    "selection": features,
                    "collect_abgeordnete": collect_abgeordnete,
                }
                components["mp-pages"].after_persist(store, component_context)
                abg_mps = component_context["abg_mps"]
                mp_lookup = component_context["mp_lookup"]
        finally:
            store.close()

        try:
            validate_cached_kinds(cached_entries)
        except CachedReportError as exc:
            # The message names its own remedy (re-read the cached XML).
            print(f"ERROR [cached input]: {exc}", file=sys.stderr)
            return 1
        with stamp.locked():
            if not getattr(args, "repersist", False):
                write_classification_diagnostics(output_dir, cached_entries)
            entries = rebuild_cached_detail_pages(
                output_dir,
                protocols,
                mp_lookup,
                features,
                cached_entries=cached_entries,
                include_dev_view=args.include_dev_view,
                database_page_href=dossier_database_page_href(args, database_path),
                vorgang_cache=vorgang_cache,
            )
        log_politikfelder_summary(database_path, vorgang_cache)
        log_seat_crosscheck(database_path)
        try:
            manifest, data_export_error, bill_slugs, data_base_url = run_data_pipeline(
                args=args,
                output_dir=output_dir,
                database_path=database_path,
                entries=entries,
                protocols=protocols,
                abg_mps=abg_mps,
                mp_lookup=mp_lookup,
                # The cached catalog on its own, never the protocols above: those
                # also hold dossier-derived entries, which prove nothing about
                # what DIP lists.
                catalog=facts.load_sitting_catalog(output_dir / "data" / facts.CATALOG_FILENAME),
                facts_report=rebuilt_facts,
                stamp=stamp,
            )
        except PIPELINE_ERRORS as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        # Dossier pages are regenerated from the cached JSON reports, then the
        # rest of the site is rendered around them.
        stamp.require_unchanged()
        index_path = render_site(
            output_dir=output_dir,
            database_path=database_path,
            protocols=protocols,
            entries=entries,
            abg_mps=abg_mps,
            mp_lookup=mp_lookup,
            features=features,
            enrichments=enrichments,
            summary_mode=args.summary_mode,
            acquisition_attempted=False,
            include_dev_view=args.include_dev_view,
            today=build_today,
            week=pulse_week,
            manifest=manifest,
            data_base_url=data_base_url,
            data_export_error=data_export_error,
            bill_slugs=bill_slugs,
            vorgang_cache=vorgang_cache,
            operator=operator,
        )
        print(f"offline: rendered {len(entries)} cached dossiers", file=sys.stderr)
        print(index_path)
        return 0

    # --- online build ------------------------------------------------------
    api_key = args.api_key or os.environ.get("DIP_API_KEY")
    if not api_key:
        print("error: Provide a DIP API key via --api-key or DIP_API_KEY.", file=sys.stderr)
        return 1

    # The abgeordnetenwatch resolver caches every lookup to disk and throttles
    # itself, because that API rate-limits aggressively.
    profile_resolver = None
    if not args.no_abgeordnetenwatch:
        cache_path = args.abgeordnetenwatch_cache or output_dir / "data" / "abgeordnetenwatch-cache.json"
        profile_resolver = aw.AbgeordnetenwatchResolver(
            cache_path=cache_path,
            sleep_seconds=args.abgeordnetenwatch_sleep,
        )

    # One per run: after DIP_FAILURE_LIMIT failed DIP requests in a row, no
    # sitting or later step asks DIP again (a3-pilot.md, 2026-10-23).
    dip_breaker = dip.DipBreaker()
    client = dip.ApiClient(api_key=api_key, sleep_seconds=args.sleep, breaker=dip_breaker)
    xml_pacer = dip.XmlPacer()  # one dserver window budget for the whole run
    # One roll-call list page cache per build: every sitting reads the same
    # pages from the top, so only the first one pays for them.
    roll_call_page_cache: dict[str, str] = {}
    # One DIP /person record per person (D5): a backfill meets the same MdBs in
    # hundreds of sittings. Filled from and saved to the cross-run DIP caches
    # (dip_cache) once the catalog names the newest Wahlperiode.
    person_cache: dict[str, dict[str, Any]] = {}
    vorgang_drucksachen_cache: dict[str, dict[str, Any]] = {}
    dip_request_cache: dip_cache.DipCache | None = None
    try:
        # Step 1: the catalog, then the subset of it that gets a dossier.
        # --dossier-document-number can add sittings to the dossier list without
        # changing the catalog; the second protocols_for_detail_pages() call
        # re-filters that combined list for a usable XML URL.
        protocol_wahlperiode = args.protocol_wahlperiode if args.protocol_wahlperiode > 0 else None
        # The whole catalog, whatever narrows the acquisition below.
        protocols, catalog_full_fetched_at = fetch_catalog(client, output_dir)
        dip_request_cache = dip_cache.DipCache.load(
            output_dir, newest_wahlperiode=max(filter(None, map(wahlperiode_of, protocols)), default=None)
        )
        person_cache.update(dip_request_cache.persons)
        vorgang_drucksachen_cache.update(dip_request_cache.vorgang_drucksachen)
        dip_request_cache.persons, dip_request_cache.vorgang_drucksachen = person_cache, vorgang_drucksachen_cache
        # D2: the exclusion list is the record plus this run's flag, minus what the
        # run takes back. A listed sitting is skipped before acquisition, whatever
        # the parser would say: no fetch, no report, no store row.
        included = {normalized_document_number(n) for n in getattr(args, "include_document_number", [])}
        listed = {
            normalized_document_number(entry.get("document_number")) for entry in load_coverage_exclusions(output_dir)
        } | {normalized_document_number(n) for n in getattr(args, "exclude_document_number", [])}
        listed -= included
        if getattr(args, "backfill_incomplete", False):
            kept = [p for p in protocols if normalized_document_number(p.get("dokumentnummer")) not in listed]
            try:
                stored_entries = load_existing_detail_entries(output_dir, protocols, excluded=listed)
                # Without the excluded sittings: a damaged file of one does not stop the run.
                replaced, deferred = replaced_cut_files(output_dir, stored_entries, kept)
            except CachedReportError as exc:
                print(f"ERROR [cached input]: {exc}. {fix_sentence(backfill_report_fix(exc))}", file=sys.stderr)
                return 1
            acquisition_scope, waiting, vote_only, structural, withheld = incomplete_sitting_protocols(
                stored_entries,
                kept,
                votes=args.vote_scan_pages != 0,
                scan_pages=args.vote_scan_pages,
                wahlperiode=protocol_wahlperiode,
                replaced=replaced,
            )
            for line in backfill_scope_lines(protocols, stored_entries, acquisition_scope, protocol_wahlperiode):
                print(line, file=sys.stderr)
            if structural:
                print(
                    f"[backfill] leaving {len(structural)} sitting(s) a rescan at these settings cannot fix: roll-call "
                    "votes no agenda item claims (they need a better match rule), or a scan that already used "
                    f"{args.vote_scan_pages} pages (raise --vote-scan-pages).",
                    file=sys.stderr,
                )
            # --dossier-document-number fetches its sittings whatever the selection says.
            deferred -= {normalized_document_number(n) for n in args.dossier_document_number}
            for line in unacquirable_lines(
                withheld, stored_entries, replaced, acquisition_scope, deferred, also_left=[*structural, *vote_only]
            ):
                print(line, file=sys.stderr)
            if vote_only:
                print(
                    f"[backfill] skipping {len(vote_only)} sitting(s) held back only by votes: votes are off "
                    "(--no-votes, --vote-scan-pages 0 or a -votes entry). Fix: add --enrich votes.",
                    file=sys.stderr,
                )
            print(
                f"[backfill] {len(acquisition_scope)} incomplete or missing sitting(s) to acquire"
                + (
                    f"; {len(waiting)} not acquirable yet (DIP has no XML): "
                    + ", ".join(normalized_document_number(p.get("dokumentnummer")) for p in waiting)
                    if waiting
                    else ""
                ),
                file=sys.stderr,
            )
        else:
            acquisition_scope = select_acquisition_protocols(
                protocols, args.document_number, args.limit, protocol_wahlperiode
            )
        detail_limit = None if (args.document_number or getattr(args, "backfill_incomplete", False)) else args.detail_limit
        detail_protocols = protocols_for_detail_pages(acquisition_scope, detail_limit)
        protocols, detail_protocols = add_explicit_dossier_protocols(
            client,
            protocols,
            detail_protocols,
            args.dossier_document_number,
        )
        detail_protocols = protocols_for_detail_pages(detail_protocols, None)
        # The catalog is complete by now (--dossier-document-number may have added
        # a sitting to it): a number no sitting carries is a typo, and recording
        # nothing for it would let the run pass as if the sitting were excluded.
        listed_in_catalog = {normalized_document_number(p.get("dokumentnummer")) for p in protocols}
        unknown_flags = sorted(
            {normalized_document_number(n) for n in getattr(args, "exclude_document_number", [])} - listed_in_catalog
        )
        if unknown_flags:
            print(
                f"error: --exclude-document-number names no sitting DIP lists: {', '.join(repr(n) for n in unknown_flags)}. "
                "Fix: use the document number as the catalog prints it (for example 21/7); no dossier or store was written.",
                file=sys.stderr,
            )
            return 2
        excluded_protocols = [p for p in protocols if normalized_document_number(p.get("dokumentnummer")) in listed]
        for protocol in excluded_protocols:
            protocol["dossier_failure_reasons"] = ["excluded"]
        detail_protocols = [p for p in detail_protocols if normalized_document_number(p.get("dokumentnummer")) not in listed]
        # What this run acquires is one scope; what the store keeps is another.
        # Every cached dossier of the catalog stays, whatever the acquisition
        # was narrowed to, and only the acquired sittings are refreshed.
        try:
            existing_entries = [
                entry for entry in load_existing_detail_entries(output_dir, protocols, excluded=listed)
                if normalized_document_number((entry["report"].get("protocol") or {}).get("dokumentnummer")) not in listed
            ]
        except CachedReportError as exc:
            fix = backfill_report_fix(exc) if getattr(args, "backfill_incomplete", False) else cached_report_fix(exc)
            print(f"ERROR [cached input]: {exc}. {fix_sentence(fix)}", file=sys.stderr)
            return 1
        # --week must name a week this build will actually hold; check it against
        # the dossier catalog (plus the cached dossiers that stay in the
        # archive) now, before any dossier is written.
        if reject_unknown_week(
            pulse_week,
            [*detail_protocols, *(entry["report"].get("protocol") or {} for entry in existing_entries)],
        ):
            return 2
        abg_mps: list[dict[str, Any]] = []
        mp_lookup: dict[str, str] = {}
        # One catalog for the staged rebuild's facts and the data pipeline, so the
        # rebuild's facts report is handed over instead of computed twice.
        catalog = facts.sitting_catalog(protocols, authoritative=True, fetched_at=dip.utc_now())
        rebuilt_facts: dict[str, Any] | None = None
        try:
            # Step 2: build the selected dossiers. Each one writes its own JSON
            # report and HTML page as a side effect.
            generated_entries = build_dossiers_with_progress(
                detail_protocols,
                load_existing=lambda protocol: load_existing_report(output_dir, protocol),
                build_dossier=lambda protocol, existing_report: write_report_and_page(
                    protocol=protocol,
                    output_dir=output_dir,
                    api_key=api_key,
                    sleep=args.sleep,
                    person_limit=args.person_limit,
                    vote_scan_pages=args.vote_scan_pages,
                    roll_call_list_id=args.roll_call_list_id,
                    summary_mode=args.summary_mode,
                    summary_provider=args.summary_provider,
                    anthropic_api_key=args.anthropic_api_key,
                    gemini_api_key=args.gemini_api_key,
                    summary_model=args.summary_model,
                    summary_max_calls=args.summary_max_calls,
                    summary_timeout=args.summary_timeout,
                    existing_report=existing_report,
                    profile_resolver=profile_resolver,
                    features=features,
                    include_dev_view=args.include_dev_view,
                    database_page_href=dossier_database_page_href(args, database_path),
                    roll_call_page_cache=roll_call_page_cache,
                    person_cache=person_cache,
                    xml_pacer=xml_pacer,
                    vorgang_cache=vorgang_cache,
                    vorgang_drucksachen_cache=vorgang_drucksachen_cache,
                    save_dip_caches=dip_request_cache.save,
                    dip_breaker=dip_breaker,
                    stamp=stamp,
                ),
            )
            # Step 3: persist everything into a freshly rebuilt SQLite store,
            # then read it back for the MP pages. The dossier pages are written
            # a second time afterwards because mp_lookup only exists now, and it
            # is what makes speaker names in them link to MP profiles.
            entries = merge_detail_entries(protocols, existing_entries, generated_entries)
            # A sitting whose refresh failed keeps its cached report: re-read a kept pre-A1
            # one from its cached XML, and persist none that is still pre-A1.
            try:
                reparse_cached_xml(output_dir, unparsed_reports(entries), profiles_from=entries)
                require_parsed_reports(entries)
            except CachedReportError as exc:
                print(
                    f"ERROR [persist]: {exc}. The previous store is untouched "
                    "(Dossiers wurden bereits geschrieben, puls.html nicht). "
                    + fix_sentence(backfill_report_fix(exc) if getattr(args, "backfill_incomplete", False)
                                   else cached_report_fix(exc)),
                    file=sys.stderr,
                )
                return 1
            # A dossier of the requested week can still have failed to build;
            # say so instead of letting the renderer's ValueError escape.
            if reject_unknown_week(
                pulse_week,
                [entry["report"].get("protocol") or {} for entry in entries],
                note=" (Dossiers wurden bereits geschrieben, puls.html nicht)",
            ):
                return 2
            refresh_vorgang_cache(client, entries, vorgang_cache, output_dir, stamp=stamp)
            if "mdb-stammdaten" in enrichments:
                # Before the staged rebuild, which reads the cached file.
                stammdaten.refresh(database_path, since_wahlperiode=V1_FIRST_WAHLPERIODE)

            roster_wahlperioden = roster_periods(args, protocols)

            def ingest_roster(staged: sqlite3.Connection) -> None:
                stats = ingest_mdb_roster(client, staged, wahlperioden=roster_wahlperioden, profile_resolver=profile_resolver)
                print(
                    f"roster: {stats['mdb']} MdBs of {stats['fetched']} persons "
                    f"(WP {', '.join(str(n) for n in roster_wahlperioden)}), {stats['enriched']} enriched",
                    file=sys.stderr,
                )

            try:
                rebuilt_facts = rebuild_database_from_entries(
                    database_path,
                    entries,
                    preserve_roster="mp-roster" not in enrichments,
                    catalog=catalog,
                    roster_ingest=ingest_roster if "mp-roster" in enrichments else None,
                    today=resolve_today(getattr(args, "today", None)),
                    vorgang_cache=vorgang_cache,
                    excluded_document_numbers=listed,
                    without_stammdaten=getattr(args, "without_stammdaten", False),
                    dip_bulk_dir=output_dir / "data" / dip_cache.BULK_DIRNAME,
                    stamp=stamp,
                ).facts_report
            except derive.SprechrolleError as exc:
                print(exc, file=sys.stderr)
                return 1
            except DatabaseRebuildError as exc:
                print(
                    f"ERROR [rebuild]: {exc}. The previous store is untouched and nothing was persisted. "
                    "Fix: resolve the cause named above (after a roster outage, re-run once the API answers).",
                    file=sys.stderr,
                )
                return 1
            # Only now, with the store swapped: a run that stops before this leaves
            # the record naming what the store still holds, so no render sees an
            # excluded sitting beside counts that include it. Its later readers, the
            # Daten export and the list on overview.html, run after the swap.
            with stamp.locked():
                update_coverage_exclusions(
                    output_dir, excluded_protocols, [*existing_entries, *generated_entries], included=included,
                    reason=getattr(args, "exclusion_reason", None), reason_detail=getattr(args, "exclusion_detail", None)
                )
                # Read only: the published store is written by a staged rebuild alone.
                store = open_checked_store(database_path)
                try:
                    # The rebuild persisted exactly these entries; the check holds
                    # the same invariant the offline render refuses on.
                    coverage_gap = store_coverage_gap(store, entries, excluded=listed)
                    if coverage_gap:
                        print(f"error: {coverage_gap}", file=sys.stderr)
                        return 1
                    if "mp-pages" in features:
                        abg_mps, mp_lookup = collect_abgeordnete(store)
                finally:
                    store.close()
                database_page_href = dossier_database_page_href(args, database_path)
                entries = [
                    write_report_files(
                        entry["report"],
                        output_dir,
                        mp_lookup,
                        features,
                        include_dev_view=args.include_dev_view,
                        database_page_href=database_page_href,
                        vorgang_cache=vorgang_cache,
                    )
                    for entry in entries
                ]
                write_classification_diagnostics(output_dir, entries)
        # Always flush the profile cache and report resolver statistics, even
        # when the build failed partway through - the cache is what keeps the
        # next run from re-hitting the rate-limited API.
        finally:
            if profile_resolver is not None:
                profile_resolver.save()
                stats = profile_resolver.stats
                print(
                    "abgeordnetenwatch: "
                    f"{stats['ext_id']} via id, {stats['name']} via name, "
                    f"{stats['unresolved']} unresolved "
                    f"({stats['api_calls']} API calls, {stats['throttled']} retried, "
                    f"{stats['errors']} errors)",
                    file=sys.stderr,
                )
    except dip.DipError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    # A refused new sitting (build_dossiers_with_progress).
    except derive.SprechrolleError as exc:
        print(exc if str(exc).startswith("ERROR [") else f"error: {exc}", file=sys.stderr)
        return 1
    except reviewed_units.ReviewedUnitsError as exc:
        print(f"ERROR [reviewed-units]: {exc}. The previous store is untouched. Fix: correct the entry named above in "
              "scripts/reviewed_units.json (docs/adr/0005-withhold-refused-reden.md), then re-run.", file=sys.stderr)
        return 1
    except reviewed_end_times.ReviewedEndTimesError as exc:
        print(f"ERROR [reviewed-end-times]: {exc}. The previous store is untouched. Fix: correct or delete the entry "
              "named above, then re-run.", file=sys.stderr)
        return 1

    # Step 4: export the Daten distribution files, then render the rest of the
    # site around the dossiers.
    log_politikfelder_summary(database_path, vorgang_cache)
    log_seat_crosscheck(database_path)
    sitzungskalender.refresh_if_due(output_dir)
    try:
        manifest, data_export_error, bill_slugs, data_base_url = run_data_pipeline(
            args=args,
            output_dir=output_dir,
            database_path=database_path,
            entries=entries,
            protocols=protocols,
            abg_mps=abg_mps,
            mp_lookup=mp_lookup,
            catalog=catalog,
            facts_report=rebuilt_facts,
            stamp=stamp,
        )
    except PIPELINE_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    stamp.require_unchanged()
    index_path = render_site(
        output_dir=output_dir,
        database_path=database_path,
        protocols=protocols,
        entries=entries,
        abg_mps=abg_mps,
        mp_lookup=mp_lookup,
        features=features,
        enrichments=enrichments,
        summary_mode=args.summary_mode,
        acquisition_attempted=True,
        include_dev_view=args.include_dev_view,
        today=build_today,
        week=pulse_week,
        manifest=manifest,
        data_base_url=data_base_url,
        data_export_error=data_export_error,
        bill_slugs=bill_slugs,
        authoritative_catalog=True,
        catalog_full_fetched_at=catalog_full_fetched_at,
        vorgang_cache=vorgang_cache,
        operator=operator,
    )
    print(index_path)
    summary, failing = acquisition_summary_lines(
        [*detail_protocols, *excluded_protocols],
        dip_stopped=dip_breaker.last_error if dip_breaker.consecutive >= dip_breaker.limit else None,
    )
    for line in summary:
        print(line, file=sys.stderr)
    return 1 if failing else 0


if __name__ == "__main__":
    raise SystemExit(main())
